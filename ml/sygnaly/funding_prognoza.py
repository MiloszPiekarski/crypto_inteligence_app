"""Prognoza fundingu w kolejnym rozliczeniu (krok S10b, decyzja S27).

Pytanie: ile wyniesie funding kontraktu wieczystego w następnym rozliczeniu i czy będzie dodatni
(płacą kupujący kontrakt) albo ujemny (płacą sprzedający). Prognoza z danych znanych w chwili
ostatniego rozliczenia: stawka ostatnia f_i i jej stan (koszyk):
`ujemny` f < 0, `niski` 0 ≤ f < 0,01%, `bazowy` f = 0,01% (stawka bazowa Bybit), `wysoki` > 0,01%.

- **Przedział (conformal, Mondrian w koszykach):** f_(i+1) ∈ f_i + [q_lo, q_hi], kwantyle zmiany
  f_(i+1) − f_i z przypadków tego samego koszyka o wyniku znanym przed chwilą prognozy
  (ostatnie 90 dni). Poziomy 90 i 95%.
- **Znak:** p = częstość f_(i+1) > 0 w tych samych przypadkach kalibracji; prognoza „dodatni”,
  gdy p ≥ 0,5, inaczej „nie dodatni”; obiecana pewność = max(p, 1 − p) zaokrąglona w dół do
  5 pkt proc. Pomiar: odsetek trafionych prognoz znaku osobno dla każdego obiecanego poziomu
  (`by_level`): obietnica zmienia się w czasie, a średnia trafność ze wszystkich poziomów
  ukrywałaby, że wyższe obietnice trafiały rzadziej, niż obiecywały.

Sprawdzenie walk-forward od 2024-01-01 według rozliczeń (wynik f_(i+1) znany w chwili
rozliczenia i + 1); jak w S10a: pokrycie, pokrycie według lat, liczba miesięcy i dolna
granica 95% przedziału z bootstrapu bloków 3 miesięcy (pary i kolejne rozliczenia są zależne).

Użycie: `uv run python ml/sygnaly/funding_prognoza.py --funding funding.parquet --out wynik.json
[--config services/platform/src/goatcash/signals/config/funding.json]`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import polars as pl

DAY = 86_400_000
START = 1_704_067_200_000  # 2024-01-01
CAL_DAYS = 90  # okno kalibracji: 90 dni (wybrane z 90/180/365/730 na tym samym teście, raport S10b)
MIN_CAL = 300
BASE_RATE = 1e-4  # stawka bazowa Bybit na 8 h (0,01%)
LEVELS = (0.9, 0.95)
BUCKETS = ("ujemny", "niski", "bazowy", "wysoki")
BOOT_BLOCK_MONTHS = 3
BOOT_REPS = 2000
BOOT_SEED = 20261215


def bucket_of(f: np.ndarray) -> np.ndarray:
    """Koszyk stawki ostatniej: 0 ujemny, 1 niski, 2 bazowy (= 0,01% z dokładnością 1e-9), 3."""
    base = np.isclose(f, BASE_RATE, rtol=0.0, atol=1e-9)
    return np.where(f < 0, 0, np.where(base, 2, np.where(f < BASE_RATE, 1, 3)))


def cases(f: pl.DataFrame) -> pl.DataFrame:
    """Przypadki (para, rozliczenie i): stawka f_i, następna f_(i+1), chwila wyniku (rozliczenie
    i + 1), koszyk f_i. Tylko kolejne rozliczenia odległe o 8 h (jak w produkcji)."""
    d = f.sort("base", "ts").with_columns(
        pl.col("funding").shift(-1).over("base").alias("next"),
        pl.col("ts").shift(-1).over("base").alias("known"),
    )
    d = d.drop_nulls(["next", "known"]).rename({"ts": "t", "funding": "last"})
    d = d.filter(pl.col("known") - pl.col("t") == INTERVAL_MS)
    b = bucket_of(d["last"].to_numpy())
    return d.select("base", "t", "known", "last", "next").with_columns(pl.Series("bucket", b))


def calibration_mask(t: np.ndarray, known: np.ndarray, now: int) -> np.ndarray:
    """Przypadki znane najpóźniej w chwili `now`, z ostatnich `CAL_DAYS` dni."""
    return (known <= now) & (t >= now - CAL_DAYS * DAY)


MAX_SIGN_LEVEL = 0.95  # „100% pewności” nie obiecujemy (recenzja S10b, W3)
INTERVAL_MS = 8 * 3_600_000  # tylko rozliczenia co 8 h (produkcja też; recenzja S10b, W1)


def sign_level(p: float) -> float:
    """Obiecana pewność prognozy znaku: max(p, 1 − p) w dół do 5 pkt proc., najwyżej 95%."""
    return min(math.floor(max(p, 1 - p) * 20 + 1e-9) / 20, MAX_SIGN_LEVEL)


def block_bootstrap_low(hits: np.ndarray, months: np.ndarray) -> float:
    um = np.unique(months)
    blocks = [um[i : i + BOOT_BLOCK_MONTHS] for i in range(0, um.shape[0], BOOT_BLOCK_MONTHS)]
    k = np.array([hits[np.isin(months, b)].sum() for b in blocks], dtype=np.float64)
    n = np.array([np.isin(months, b).sum() for b in blocks], dtype=np.float64)
    rng = np.random.default_rng(BOOT_SEED)
    pick = rng.integers(0, len(blocks), size=(BOOT_REPS, len(blocks)))
    return float(np.quantile(k[pick].sum(axis=1) / n[pick].sum(axis=1), 0.025))


def _summary(hits: np.ndarray, years: np.ndarray, months: np.ndarray) -> dict[str, object]:
    return {
        "cases": int(hits.shape[0]),
        "coverage": round(float(hits.mean()), 4),
        "by_year": {y: round(float(hits[years == y].mean()), 4) for y in sorted(set(years))},
        "months": int(np.unique(months).shape[0]),
        "ci_low": round(block_bootstrap_low(hits, months), 4),
    }


def walk_forward(df: pl.DataFrame) -> dict[str, object]:
    t = df["t"].to_numpy()
    known = df["known"].to_numpy()
    last = df["last"].to_numpy()
    nxt = df["next"].to_numpy()
    bucket = df["bucket"].to_numpy()
    resid = nxt - last
    stamp = t.astype("datetime64[ms]")
    years = (stamp.astype("datetime64[Y]").astype(int) + 1970).astype(str)
    months = stamp.astype("datetime64[M]").astype(int)
    hits: dict[int, dict[str, list[np.ndarray]]] = {b: {} for b in range(len(BUCKETS))}
    idx: dict[int, list[np.ndarray]] = {b: [] for b in range(len(BUCKETS))}
    promised: dict[int, list[float]] = {b: [] for b in range(len(BUCKETS))}
    for now in np.unique(t[t >= START]):
        m = calibration_mask(t, known, int(now))
        sel = t == now
        for b in range(len(BUCKETS)):
            cal = m & (bucket == b)
            test = sel & (bucket == b)
            if not test.any() or cal.sum() < MIN_CAL:
                continue
            idx[b].append(np.flatnonzero(test))
            r = resid[cal]
            for a in LEVELS:
                lo, hi = np.quantile(r, [(1 - a) / 2, 1 - (1 - a) / 2])
                ok = (nxt[test] >= last[test] + lo) & (nxt[test] <= last[test] + hi)
                hits[b].setdefault(f"przedzial_{a}", []).append(ok)
            p = float((nxt[cal] > 0).mean())
            say_pos = p >= 0.5  # noqa: PLR2004
            hits[b].setdefault("znak", []).append((nxt[test] > 0) == say_pos)
            promised[b].extend([sign_level(p)] * int(test.sum()))
    out: dict[str, object] = {}
    for b, name in enumerate(BUCKETS):
        if not idx[b]:
            continue
        ii = np.concatenate(idx[b])
        res = {k: _summary(np.concatenate(v), years[ii], months[ii]) for k, v in hits[b].items()}
        lv = np.array(promised[b])
        sign_hits = np.concatenate(hits[b]["znak"])
        res["znak"]["promised_mean"] = round(float(lv.mean()), 4)  # type: ignore[index]
        res["znak"]["by_level"] = {  # type: ignore[index]
            str(level): _summary(
                sign_hits[lv == level], years[ii][lv == level], months[ii][lv == level]
            )
            for level in sorted(set(lv.tolist()))
            if (lv == level).sum() >= MIN_CAL
        }
        out[name] = res
    return out


def final_config(df: pl.DataFrame, now: int) -> dict[str, dict[str, object]]:
    """Kwantyle zmiany i częstość dodatniego znaku na koniec danych (procedura testu)."""
    t = df["t"].to_numpy()
    known = df["known"].to_numpy()
    last = df["last"].to_numpy()
    nxt = df["next"].to_numpy()
    bucket = df["bucket"].to_numpy()
    m = calibration_mask(t, known, now)
    qs = sorted(
        {round((1 - a) / 2, 4) for a in LEVELS} | {round(1 - (1 - a) / 2, 4) for a in LEVELS}
    )
    out: dict[str, dict[str, object]] = {}
    for b, name in enumerate(BUCKETS):
        mb = m & (bucket == b)
        if mb.sum() < MIN_CAL:
            continue
        r = nxt[mb] - last[mb]
        p = float((nxt[mb] > 0).mean())
        out[name] = {
            "calibration_cases": int(mb.sum()),
            "quantiles_change": {str(q): float(np.quantile(r, q)) for q in qs},
            "p_positive": round(p, 4),
            "sign_level": sign_level(p),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--funding", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args()
    f = pl.read_parquet(a.funding).cast({"ts": pl.Int64}).sort("base", "ts")
    df = cases(f)
    end = int(f["ts"].max())  # ostatnie znane rozliczenie
    last = dt.datetime.fromtimestamp(end / 1000, dt.UTC).date().isoformat()
    wf = walk_forward(df)
    a.out.write_text(
        json.dumps({"period": {"from": "2024-01-01", "to": last}, "walk_forward": wf}, indent=1)
        + "\n",
        encoding="utf-8",
    )
    fc = final_config(df, end)
    for name, v in wf.items():
        print(name, fc.get(name, {}).get("sign_level"))
        for k, e in v.items():  # type: ignore[union-attr]
            print("  ", k, e["coverage"], min(e["by_year"].values()), e["ci_low"], e["cases"])
        for lvl, e in v["znak"]["by_level"].items():  # type: ignore[index]
            print(
                "     znak", lvl, e["coverage"], min(e["by_year"].values()), e["ci_low"], e["cases"]
            )
    if a.config is not None:
        cfg = {
            "source": "ml/sygnaly/funding_prognoza.py (funding Bybit z publicznego API; "
            "sprawdzenie walk-forward: docs/praca/raport-sygnaly/funding-prognoza.json)",
            "exchange": "bybit",
            "period": {"from": "2024-01-01", "to": last},
            "calibration_days": CAL_DAYS,
            "min_calibration_cases": MIN_CAL,
            "interval_hours": INTERVAL_MS // 3_600_000,
            "max_sign_level": MAX_SIGN_LEVEL,
            "base_rate": BASE_RATE,
            "note": (
                "quantiles_change, p_positive i sign_level w koszykach to stan na koniec "
                "danych (raport); produkcja liczy je na żywo z funding_rates tą samą procedurą "
                "(recenzja S10b, B1), a z konfiguracji bierze tylko pomiar walk-forward procedury."
            ),
            "buckets": list(BUCKETS),
            # pomiar wszystkich stanów (recenzja S10b, D4'); kalibracja końcowa tylko do raportu
            "by_bucket": {n: {**fc.get(n, {}), "walk_forward": wf[n]} for n in BUCKETS if n in wf},
        }
        a.config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
