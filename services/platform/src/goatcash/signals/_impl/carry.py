"""Carry: kup spot i sprzedaj kontrakt wieczysty (krok S9, decyzja S25).

Transakcja rynkowo neutralna: wynik = suma fundingu rozliczonego w czasie trzymania (krótka noga
kontraktu go dostaje, gdy jest dodatni) + spadek premii kontraktu względem indeksu (basis)
− koszty czterech stron zleceniami z limitem (spot 0,1%, kontrakt 0,02% na stronę). Model
przewiduje, czy wynik po kosztach będzie dodatni (`docs/praca/raport-sygnaly-s8.md`).

Cechy są liczone tą samą funkcją przy treningu i na żywo (`carry_panel`), wyłącznie z danych
znanych w chwili decyzji `as_of`: funding od chwili rozliczenia, premia i ceny zamknięcia od
zamknięcia świecy 1 h (świeca `ts` zamknięta w `ts + 1 h ≤ as_of`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import polars as pl

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
CARRY_HOURS = 168
DECISION_EVERY_H = 8  # decyzja o 00:00, 08:00 i 16:00 UTC
MAKER_SPOT = 0.001
MAKER_PERP = 0.0002
CARRY_COST = 2 * MAKER_SPOT + 2 * MAKER_PERP  # cztery strony zleceniami z limitem
BTC = "BTC"
# Mniejszy model niż typy barier (artefakt w repo, plik < 500 KB): 150 drzew po 15 liści.
PARAMS: dict[str, object] = {
    "objective": "binary",
    "learning_rate": 0.05,
    "num_leaves": 15,
    "min_child_samples": 500,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "n_estimators": 150,
    "verbose": -1,
    "random_state": 20261215,
}
# Świeżość przewagi (recenzja S9, B1): carry zależy od poziomu fundingu (2023–2024 wysoki,
# 2025–2026 bliski zera), więc typ działa tylko, gdy także w ostatnich 12 miesiącach testu
# miał co najmniej RECENT_MIN_N sygnałów z trafnością ≥ 60% i wynikiem po kosztach > 0.
RECENT_DAYS = 365
RECENT_MIN_N = 10
RECENT_MIN_HIT = 0.60


def recent_ok(recent: dict[str, float | int]) -> bool:
    return (
        int(recent.get("n", 0)) >= RECENT_MIN_N
        and float(recent.get("hit_rate", 0.0)) >= RECENT_MIN_HIT
        and float(recent.get("mean_net", 0.0)) > 0
    )


POLICY = (
    "jedna transakcja carry na parę naraz, najwyżej 3 naraz, pierwszeństwo wyższej pewności "
    "(jak na żywo); decyzja co 8 h; próg 0,60; koszty zleceń z limitem 0,24% za cztery strony; "
    "ostrożna kalibracja (dolna granica Wilsona); miesiące kalendarzowe UTC"
)
# Wersja sposobu liczenia cech: model wytrenowany innym kodem cech się nie wczyta (S11; zmiana
# 15.12.2026: rangi bez par z brakiem danych, recenzja S9, D6).
FEATURES_VERSION = "2026-12-15"
FEATURES: tuple[str, ...] = (
    "fr_last", "fr_1d", "fr_7d", "fr_z_30d", "prem", "prem_24h", "prem_z_30d", "prem_chg_24h",
    "xs_fr_7d", "xs_prem", "btc_fr_7d", "vol_24h", "vol_168h", "ret_24h", "ret_168h",
)  # fmt: skip


def _funding_features(
    out: dict[str, np.ndarray], j: int, t: int, ft: np.ndarray, fv: np.ndarray
) -> None:
    """Funding rozliczony najpóźniej w chwili decyzji `t`."""
    k = int(np.searchsorted(ft, t, side="right"))
    if k == 0:
        return
    out["fr_last"][j] = fv[k - 1]
    out["fr_1d"][j] = fv[np.searchsorted(ft, t - DAY_MS, side="right") : k].sum()
    out["fr_7d"][j] = fv[np.searchsorted(ft, t - 7 * DAY_MS, side="right") : k].sum()
    m30 = fv[np.searchsorted(ft, t - 30 * DAY_MS, side="right") : k]
    last90 = fv[max(0, k - 90) : k]
    if last90.shape[0] >= 30 and m30.shape[0] > 0:  # noqa: PLR2004
        sd = float(last90.std(ddof=1))
        if sd > 0:
            out["fr_z_30d"][j] = (fv[k - 1] - float(m30.mean())) / sd


def _premium_features(
    out: dict[str, np.ndarray], j: int, t: int, pt: np.ndarray, pv: np.ndarray
) -> None:
    """Premia ze świec zamkniętych najpóźniej w chwili decyzji (ts + 1 h ≤ t), siatka 1 h."""
    e = int(np.searchsorted(pt, t - HOUR_MS, side="right"))
    if e == 0 or pt[e - 1] != t - HOUR_MS:
        return
    out["prem"][j] = pv[e - 1]
    w24 = pv[max(0, e - 24) : e]
    if w24.shape[0] >= 12:  # noqa: PLR2004
        out["prem_24h"][j] = float(w24.mean())
    w720 = pv[max(0, e - 720) : e]
    if w720.shape[0] >= 360:  # noqa: PLR2004
        sd = float(w720.std(ddof=1))
        if sd > 0:
            out["prem_z_30d"][j] = (pv[e - 1] - float(w720.mean())) / sd
    if e > 24 and pt[e - 25] == t - 25 * HOUR_MS:  # noqa: PLR2004
        out["prem_chg_24h"][j] = pv[e - 1] - pv[e - 25]


def _price_features(
    out: dict[str, np.ndarray], j: int, t: int, ct: np.ndarray, cv: np.ndarray
) -> None:
    """Zwroty i zmienność z logarytmów zamknięć świec zamkniętych najpóźniej w chwili `t`."""
    e = int(np.searchsorted(ct, t - HOUR_MS, side="right"))
    if e == 0 or ct[e - 1] != t - HOUR_MS:
        return
    for h, key in ((24, "ret_24h"), (168, "ret_168h")):
        if e > h and ct[e - 1 - h] == t - (h + 1) * HOUR_MS:
            out[key][j] = cv[e - 1] - cv[e - 1 - h]
    r = np.diff(cv[max(0, e - 169) : e])
    for h, key in ((24, "vol_24h"), (168, "vol_168h")):
        w = r[-h:]
        if w.shape[0] >= h // 2:
            out[key][j] = float(w.std(ddof=1))


def _per_pair(
    base: str, as_ofs: np.ndarray, fund: pl.DataFrame, prem: pl.DataFrame, close: pl.DataFrame
) -> dict[str, np.ndarray]:
    """Cechy jednej pary w chwilach `as_ofs` (rosnąco); NaN, gdy brak danych."""
    n = as_ofs.shape[0]
    out = {k: np.full(n, np.nan) for k in FEATURES if not k.startswith(("xs_", "btc_"))}
    f = fund.filter(pl.col("base") == base).sort("ts")
    ft, fv = f["ts"].to_numpy(), f["funding"].to_numpy()
    p = prem.filter(pl.col("base") == base).sort("ts")
    pt, pv = p["ts"].to_numpy(), p["close"].to_numpy()
    c = close.filter(pl.col("base") == base).sort("ts")
    ct, cv = c["ts"].to_numpy(), np.log(c["close"].to_numpy())
    for j, t in enumerate(as_ofs.tolist()):
        _funding_features(out, j, int(t), ft, fv)
        _premium_features(out, j, int(t), pt, pv)
        _price_features(out, j, int(t), ct, cv)
    return out


def carry_panel(
    bases: Sequence[str],
    as_ofs: Sequence[int],
    funding: pl.DataFrame,
    premium: pl.DataFrame,
    closes: pl.DataFrame,
) -> pl.DataFrame:
    """Cechy carry dla każdej pary i chwili decyzji (wiersz = para, as_of). Wejście:
    `funding` (base, ts, funding), `premium` (base, ts, close), `closes` (base, ts, close);
    `ts` w ms UTC (funding: chwila rozliczenia, świece: początek)."""
    t = np.asarray(sorted(set(as_ofs)), dtype=np.int64)
    frames: list[pl.DataFrame] = []
    for base in bases:
        cols = _per_pair(base, t, funding, premium, closes)
        frames.append(pl.DataFrame({"base": base, "as_of": t, **cols}))
    # Recenzja S9, D6: brak danych to NaN, a `rank()` w polars traktuje NaN jako największe
    # i `count()` je liczy; jako null brak nie przesuwa rang pozostałych par (S11).
    panel = pl.concat(frames).with_columns(pl.col("fr_7d", "prem").fill_nan(None))
    panel = panel.with_columns(
        (pl.col("fr_7d").rank("average") / pl.col("fr_7d").count()).over("as_of").alias("xs_fr_7d"),
        (pl.col("prem").rank("average") / pl.col("prem").count()).over("as_of").alias("xs_prem"),
    )
    btc = panel.filter(pl.col("base") == BTC).select("as_of", pl.col("fr_7d").alias("btc_fr_7d"))
    return panel.join(btc, on="as_of", how="left").select("base", "as_of", *FEATURES)


def carry_labels(  # noqa: PLR0913 (dane i parametry transakcji)
    bases: Sequence[str],
    as_ofs: Sequence[int],
    funding: pl.DataFrame,
    premium: pl.DataFrame,
    *,
    hours: int = CARRY_HOURS,
    cost: float = CARRY_COST,
) -> pl.DataFrame:
    """Wynik transakcji otwartej w `as_of` i zamkniętej w `as_of + hours`: funding rozliczony
    w (wejście, wyjście] + (premia przy wejściu − premia przy wyjściu) − koszty; znany
    w chwili wyjścia. Brak premii albo fundingu do wyjścia = wynik nieznany (NaN)."""
    rows: list[tuple[str, int, int, float]] = []
    for base in bases:
        f = funding.filter(pl.col("base") == base).sort("ts")
        ft, fv = f["ts"].to_numpy(), f["funding"].to_numpy()
        cum = np.concatenate([[0.0], np.cumsum(fv)])
        p = premium.filter(pl.col("base") == base).sort("ts")
        pos = dict(zip(p["ts"].to_list(), p["close"].to_list(), strict=True))
        for t in as_ofs:
            exit_ = t + hours * HOUR_MS
            p_in, p_out = pos.get(t - HOUR_MS), pos.get(exit_ - HOUR_MS)
            if p_in is None or p_out is None or ft.shape[0] == 0 or ft[-1] < exit_:
                rows.append((base, t, exit_, np.nan))
                continue
            a = int(np.searchsorted(ft, t, side="right"))
            b = int(np.searchsorted(ft, exit_, side="right"))
            rows.append((base, t, exit_, float(cum[b] - cum[a] + (p_in - p_out) - cost)))
    return pl.DataFrame(rows, schema=["base", "as_of", "known", "net"], orient="row")


@dataclass(frozen=True, slots=True)
class CarryPlan:
    """Plan carry dla pary: wejście w chwili decyzji, zamknięcie po `hours` godzinach."""

    base: str
    as_of_ms: int
    hours: int
    confidence: float  # skalibrowana szansa wyniku po kosztach > 0
    expected_net: float  # oczekiwany wynik po kosztach (na nominał jednej nogi)
    price: float  # cena spot (zamknięcie świecy decyzji)
    premium: float  # premia kontraktu przy wejściu

    @property
    def close_by_ms(self) -> int:
        return self.as_of_ms + self.hours * HOUR_MS


def settle_carry(
    as_of_ms: int, hours: int, premium_in: float, funding: pl.DataFrame, premium: pl.DataFrame
) -> tuple[float, float, float] | None:
    """(suma fundingu, premia przy wyjściu, wynik netto) po zamknięciu; None, gdy brak danych
    do chwili wyjścia (rozliczenie poczeka). `funding` i `premium` jednej pary."""
    exit_ = as_of_ms + hours * HOUR_MS
    f = funding.sort("ts")
    if f.height == 0 or int(f["ts"].to_numpy().max()) < exit_:
        return None
    p_out_row = premium.filter(pl.col("ts") == exit_ - HOUR_MS)
    if p_out_row.height == 0:
        return None
    window = f.filter((pl.col("ts") > as_of_ms) & (pl.col("ts") <= exit_))
    fsum = float(window["funding"].sum())
    p_out = float(p_out_row["close"][0])
    return fsum, p_out, fsum + (premium_in - p_out) - CARRY_COST
