"""Eksperyment kroku S7 „przewaga 2” (decyzja S22; raport: docs/praca/raport-sygnaly-s7.md).

Odtworzenie (dane nie są w repo):

    uv run python ml/sygnaly/dane_s7.py --out dane
    uv run python ml/sygnaly/eksperyment_s7.py --data dane --out wynik.json

Dane: kontrakty wieczyste USD-M Binance (20 par, świece 1 h od 2022-01), wolumen agresorów,
indeks premii (basis), funding, metryki co 5 min (open interest, proporcje long/short),
DVOL z Deribit. Wszystkie cechy są point-in-time: decyzja w chwili `as_of` = zamknięcie
świecy `ts` (ts + 1 h); metryki 5 min od chwili pomiaru + 5 min, funding od rozliczenia,
DVOL od zamknięcia świecy; wejście na otwarciu następnej świecy (etykieta z
`goatcash.signals.api.label`, ta sama funkcja co w produkcji, koszty 0,3% na transakcję).

Rodziny (każda z walidacją walk-forward co 91 dni od 2023-01-01, trening tylko na etykietach
znanych 24 h przed początkiem walidacji, kalibracja na ostatnich 20% czasu treningu):

- `bariery`: model trzech barier (cel przed stopem) z nowymi cechami, long i short;
- `zdarzenia`: reguła zdarzenia (kaskada likwidacji: duży ruch i spadek OI; przegrzanie
  kontraktów: wysoki funding, OI i proporcja long) i meta-model, czy wejść (meta-labeling);
- `carry`: kup spot i sprzedaj kontrakt na 7 dni (funding i zmiana basis po kosztach
  czterech stron);
- `ranking`: para lepsza albo gorsza od średniej 20 par w 7 dni (rynek neutralny).

Pewność: kalibracja izotoniczna i jej dolna granica Wilsona (90%, jednostronnie), żeby
„60%” znaczyło co najmniej 60% także przy małych blokach. Wynik sygnałów liczony polityką
z produkcji: jedna transakcja na parę naraz, najwyżej 3 w jednym kierunku. Strażnik (S8,
S20): n ≥ 30, trafność ≥ 60% i ≥ średnia pewność − 5 pp, wynik netto > 0, ≥ 6 miesięcy
z sygnałami i dodatni wynik w ≥ 60% z nich.
"""

from __future__ import annotations

import argparse
import itertools
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score

from goatcash.signals.api import HOUR_MS, TP, BarrierSpec, Side, calendar_month, label

DAY = 86_400_000
FIRST_FOLD = 1_672_531_200_000  # 2023-01-01
FOLD_DAYS = 91
STEP_HOURS = 4
COST_SIDE = 0.0015  # prowizja 0,1% + poślizg 0,05% na stronę (S6)
WILSON_Z = 1.2816  # 90% jednostronnie
THRESHOLDS = (0.6, 0.65, 0.7, 0.75)
MAX_PER_SIDE = 3
SEED = 20261214
VARIANTS = ((24, 1.0), (48, 1.0), (168, 1.0), (24, 0.5))
TUNE = {"trials": 0}
BIG_TRAIN = 50_000  # od tylu wierszy drzewa mogą mieć 31 liści
MIN_EVAL = 100  # najmniej wierszy oceny (strojenie, wynik poza próbą)
MIN_SEGMENT = 400  # najkrótszy ciągły odcinek świec do etykiet
MIN_TRAIN = 300
MIN_FIT = 200
MIN_CAL = 50
GATE_N = 30  # strażnik S8, S20
GATE_HIT = 0.60
GATE_SLACK = 0.05
GATE_MONTHS = 6
GATE_MONTHS_POS = 0.6
MIN_T = 3
CASCADE_Z = 2.0  # ruch 4 h w odchyleniach standardowych
CASCADE_OI = -0.02  # spadek OI w 4 h (zamykane pozycje)
HEAT_Z = 1.0
OVERSOLD_OI_Z = 0.5  # --optuna N: strojenie wewnątrz foldu treningowego
CARRY_H = 168
CARRY_LONG_H = 720  # 30 dni: koszt czterech stron rozłożony na dłuższy funding
RANK_H = 168
# S8 (decyzja S25): carry zleceniami z limitem (maker): spot 0,1% i kontrakt 0,02% na stronę,
# bez poślizgu (zlecenie czeka w arkuszu); wejście i wyjście w ciągu godziny po decyzji.
MAKER_SPOT = 0.001
MAKER_PERP = 0.0002
CARRY_COST_TAKER = 4 * COST_SIDE
CARRY_COST_MAKER = 2 * MAKER_SPOT + 2 * MAKER_PERP


def params(n: int) -> dict[str, object]:
    return {
        "objective": "binary",
        "learning_rate": 0.03,
        "num_leaves": 15 if n < BIG_TRAIN else 31,
        "min_child_samples": max(30, min(1000, n // 100)),
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.7,
        "reg_lambda": 5.0,
        "n_estimators": 300,
        "verbose": -1,
        "n_jobs": 10,
        "random_state": SEED,
    }


def tuned(x: np.ndarray, y: np.ndarray, as_of: np.ndarray, fit_i: np.ndarray) -> dict[str, object]:
    """Optuna tylko na danych treningowych foldu: dopasowanie na pierwszych 80% czasu,
    ocena log-loss na ostatnich 20% (walidacja foldu i kalibracja nie biorą udziału)."""
    base = params(fit_i.shape[0])
    if TUNE["trials"] <= 0:
        return base
    # optuna nie jest zależnością platformy: tylko przy --optuna (uv run --with optuna)
    import optuna  # noqa: PLC0415
    from sklearn.metrics import log_loss  # noqa: PLC0415

    cut = float(np.quantile(as_of[fit_i], 0.8))
    a, b = fit_i[as_of[fit_i] < cut], fit_i[as_of[fit_i] >= cut]
    if b.shape[0] < MIN_EVAL or not 0 < y[b].mean() < 1 or not 0 < y[a].mean() < 1:
        return base

    def objective(trial: optuna.Trial) -> float:
        p = base | {
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 7, 63, log=True),
            "min_child_samples": trial.suggest_int("min_child_samples", 30, 3000, log=True),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.3, 1.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 0.1, 50, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 100, 600, step=100),
        }
        m = lgb.LGBMClassifier(**p).fit(x[a], y[a])
        return float(log_loss(y[b], m.predict_proba(x[b])[:, 1]))

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=TUNE["trials"])
    return base | study.best_params


# ---------------------------------------------------------------- dane i cechy


def _grid(k: pl.DataFrame) -> pl.DataFrame:
    """Pełna siatka 1 h na parę (brakujące świece jako null, żeby przesunięcia były w czasie)."""
    parts = []
    for base, g in k.group_by("base", maintain_order=True):
        ts = np.arange(int(g["ts"].min()), int(g["ts"].max()) + HOUR_MS, HOUR_MS)
        parts.append(
            pl.DataFrame({"base": base[0], "ts": ts}).join(g, on=["base", "ts"], how="left")
        )
    return pl.concat(parts).sort("base", "ts")


def _z(col: str, n: int) -> pl.Expr:
    c = pl.col(col)
    return (
        (c - c.rolling_mean(n, min_samples=n // 2)) / c.rolling_std(n, min_samples=n // 2)
    ).over("base")


def _rank(col: str) -> pl.Expr:
    return (pl.col(col).rank("average") / pl.col(col).count()).over("as_of")


def build_panel(data: Path) -> pl.DataFrame:
    k = _grid(pl.read_parquet(data / "klines.parquet"))
    prem = pl.read_parquet(data / "premium.parquet").select(
        "base", "ts", pl.col("close").alias("prem")
    )
    k = k.join(prem, on=["base", "ts"], how="left").with_columns(
        (pl.col("ts") + HOUR_MS).alias("as_of")
    )
    lc = pl.col("close").log()
    k = k.with_columns(
        *[(lc - lc.shift(h)).over("base").alias(f"ret_{h}h") for h in (1, 4, 24, 72, 168)],
        (lc - lc.shift(1)).over("base").alias("r1"),
        (pl.col("taker_buy_volume") / pl.col("volume")).alias("tbr"),
        pl.col("quote_volume").log1p().alias("lqv"),
        (pl.col("quote_volume") / pl.col("count")).log1p().alias("ltsize"),
    )
    k = k.with_columns(
        pl.col("r1").rolling_std(24, min_samples=12).over("base").alias("vol_24h"),
        pl.col("r1").rolling_std(168, min_samples=84).over("base").alias("vol_168h"),
        ((pl.col("tbr") * 2 - 1) * pl.col("quote_volume")).alias("cvd1"),
        (pl.col("high").log() - pl.col("low").log()).alias("hl1"),
    )
    for h in (4, 24, 72):
        k = k.with_columns(
            (
                pl.col("cvd1").rolling_sum(h, min_samples=h // 2)
                / pl.col("quote_volume").rolling_sum(h, min_samples=h // 2)
            )
            .over("base")
            .alias(f"ofi_{h}h")
        )
    k = k.with_columns(
        (pl.col("ret_4h") / (pl.col("vol_168h") * 2)).alias("ret_4h_z"),
        (pl.col("ret_24h") / (pl.col("vol_168h") * np.sqrt(24))).alias("ret_24h_z"),
        (pl.col("ret_168h") / (pl.col("vol_168h") * np.sqrt(168))).alias("ret_168h_z"),
        (pl.col("vol_24h") / pl.col("vol_168h")).alias("vol_ratio"),
        (lc - pl.col("high").log().rolling_max(168, min_samples=84)).over("base").alias("dd_168h"),
        (lc - pl.col("low").log().rolling_min(168, min_samples=84)).over("base").alias("du_168h"),
        _z("lqv", 720).alias("vol_z_30d"),
        _z("ltsize", 720).alias("tsize_z_30d"),
        _z("ofi_24h", 720).alias("ofi_24h_z"),
        pl.col("prem").rolling_mean(24, min_samples=12).over("base").alias("prem_24h"),
        _z("prem", 720).alias("prem_z_30d"),
        (pl.col("prem") - pl.col("prem").shift(24)).over("base").alias("prem_chg_24h"),
        pl.col("hl1").rolling_mean(24, min_samples=12).over("base").alias("hl_24h"),
        (pl.col("as_of") // HOUR_MS % 24).alias("hour"),
        ((pl.col("as_of") // DAY + 3) % 7).alias("dow"),
    )

    # funding (od chwili rozliczenia)
    f = pl.read_parquet(data / "funding.parquet").sort("base", "ts")
    fparts = []
    for _base, grp in f.group_by("base", maintain_order=True):
        g = grp.sort("ts").with_columns(pl.from_epoch("ts", "ms").alias("dt"))
        g = g.with_columns(
            pl.col("funding").rolling_sum_by("dt", "7d").alias("fr_7d"),
            pl.col("funding").rolling_sum_by("dt", "1d").alias("fr_1d"),
            pl.col("funding").rolling_mean_by("dt", "30d").alias("fr_m30"),
        ).drop("dt")
        g = g.with_columns(
            (
                (pl.col("funding") - pl.col("fr_m30"))
                / pl.col("funding").rolling_std(90, min_samples=30)
            ).alias("fr_z_30d")
        )
        fparts.append(g.rename({"ts": "f_avail", "funding": "fr_last"}).drop("fr_m30"))
    fj = pl.concat(fparts).sort("f_avail")
    k = k.sort("as_of").join_asof(
        fj,
        left_on="as_of",
        right_on="f_avail",
        by="base",
        strategy="backward",
        tolerance=9 * HOUR_MS,
    )

    # metryki 5 min (od pomiaru + 5 min)
    m = (
        pl.read_parquet(data / "metrics.parquet")
        .with_columns((pl.col("ts") + 300_000).alias("m_avail"))
        .drop("ts")
        .sort("m_avail")
    )
    k = k.join_asof(
        m,
        left_on="as_of",
        right_on="m_avail",
        by="base",
        strategy="backward",
        tolerance=HOUR_MS,
    ).sort("base", "ts")
    loi = pl.col("sum_open_interest_value").log()
    k = k.with_columns(
        *[(loi - loi.shift(h)).over("base").alias(f"oi_chg_{h}h") for h in (1, 4, 24, 168)],
        pl.col("count_long_short_ratio").log().alias("ls_acc"),
        pl.col("sum_toptrader_long_short_ratio").log().alias("ls_top"),
        pl.col("sum_taker_long_short_vol_ratio").log().alias("taker_ls"),
    )
    k = k.with_columns(
        ((loi - loi.rolling_mean(720, min_samples=360)) / loi.rolling_std(720, min_samples=360))
        .over("base")
        .alias("oi_z_30d"),
        _z("ls_acc", 720).alias("ls_acc_z_30d"),
        _z("ls_top", 720).alias("ls_top_z_30d"),
        (pl.col("ls_top") - pl.col("ls_acc")).alias("smart_vs_crowd"),
        (pl.col("ls_acc") - pl.col("ls_acc").shift(24)).over("base").alias("ls_acc_chg_24h"),
        pl.col("taker_ls").rolling_mean(4, min_samples=2).over("base").alias("taker_ls_4h"),
        (pl.col("oi_chg_24h") - pl.col("ret_24h")).alias("oi_vs_price_24h"),
    )

    # DVOL (BTC, ETH) od zamknięcia świecy
    d = pl.read_parquet(data / "dvol.parquet").with_columns(
        (pl.col("ts") + HOUR_MS).alias("d_avail")
    )
    for cur in ("BTC", "ETH"):
        g = (
            d.filter(pl.col("currency") == cur)
            .sort("d_avail")
            .with_columns(
                (pl.col("dvol") - pl.col("dvol").shift(24)).alias(f"dvol_{cur}_chg_24h"),
            )
            .select("d_avail", pl.col("dvol").alias(f"dvol_{cur}"), f"dvol_{cur}_chg_24h")
        )
        k = (
            k.sort("as_of")
            .join_asof(
                g, left_on="as_of", right_on="d_avail", strategy="backward", tolerance=3 * HOUR_MS
            )
            .drop("d_avail")
        )
    k = k.sort("base", "ts")

    # kontekst BTC i rangi przekrojowe
    btc = k.filter(pl.col("base") == "BTC").select(
        "as_of",
        pl.col("ret_24h").alias("btc_ret_24h"),
        pl.col("ret_168h").alias("btc_ret_168h"),
        pl.col("vol_168h").alias("btc_vol_168h"),
        pl.col("ofi_24h").alias("btc_ofi_24h"),
        pl.col("fr_7d").alias("btc_fr_7d"),
    )
    k = k.join(btc, on="as_of", how="left").with_columns(
        (pl.col("dvol_BTC") / 100 - pl.col("btc_vol_168h") * np.sqrt(24 * 365)).alias("btc_vrp"),
        (pl.col("ret_24h") - pl.col("btc_ret_24h")).alias("rel_btc_24h"),
        (pl.col("ret_168h") - pl.col("btc_ret_168h")).alias("rel_btc_168h"),
    )
    xs = ("ret_24h", "ret_168h", "ofi_24h", "fr_7d", "oi_chg_24h", "ls_acc", "prem", "vol_z_30d")
    k = k.with_columns([_rank(c).alias(f"xs_{c}") for c in xs])
    return k.drop("f_avail", "m_avail").sort("base", "ts")


FEATURES = [
    *[f"ret_{h}h" for h in (1, 4, 24, 72, 168)],
    "ret_4h_z", "ret_24h_z", "ret_168h_z", "vol_24h", "vol_168h", "vol_ratio",
    "dd_168h", "du_168h", "vol_z_30d", "tsize_z_30d", "hl_24h",
    "tbr", "ofi_4h", "ofi_24h", "ofi_72h", "ofi_24h_z",
    "prem", "prem_24h", "prem_z_30d", "prem_chg_24h",
    "fr_last", "fr_1d", "fr_7d", "fr_z_30d",
    "oi_chg_1h", "oi_chg_4h", "oi_chg_24h", "oi_chg_168h", "oi_z_30d",
    "ls_acc", "ls_top", "ls_acc_z_30d", "ls_top_z_30d", "smart_vs_crowd", "ls_acc_chg_24h",
    "taker_ls", "taker_ls_4h", "oi_vs_price_24h",
    "dvol_BTC", "dvol_BTC_chg_24h", "dvol_ETH", "dvol_ETH_chg_24h", "btc_vrp",
    "btc_ret_24h", "btc_ret_168h", "btc_vol_168h", "btc_ofi_24h", "btc_fr_7d",
    "rel_btc_24h", "rel_btc_168h",
    *[f"xs_{c}" for c in ("ret_24h", "ret_168h", "ofi_24h", "fr_7d", "oi_chg_24h", "ls_acc",
                          "prem", "vol_z_30d")],
    "hour", "dow",
]  # fmt: skip


# ---------------------------------------------------------------- etykiety


def barrier_labels(k: pl.DataFrame, spec: BarrierSpec, side: Side) -> pl.DataFrame:
    """Etykiety trzech barier na ciągłych odcinkach świec (bez przechodzenia przez lukę)."""
    out = []
    for base, g in k.filter(pl.col("close").is_not_null()).group_by("base", maintain_order=True):
        ts = g["ts"].to_numpy()
        n = ts.shape[0]
        outcome = np.full(n, -1, dtype=np.int8)
        net = np.full(n, np.nan)
        known = np.full(n, -1, dtype=np.int64)
        cuts = [0, *(np.nonzero(np.diff(ts) != HOUR_MS)[0] + 1).tolist(), n]
        for a, b in itertools.pairwise(cuts):
            if b - a < MIN_SEGMENT:
                continue
            lab = label(
                ts[a:b],
                g["open"].to_numpy()[a:b],
                g["high"].to_numpy()[a:b],
                g["low"].to_numpy()[a:b],
                g["close"].to_numpy()[a:b],
                spec=spec,
                side=side,
            )
            outcome[a:b], net[a:b], known[a:b] = lab.outcome, lab.net, lab.known_ms
        out.append(
            pl.DataFrame({"base": base[0], "ts": ts, "outcome": outcome, "net": net,
                          "known": known})
        )  # fmt: skip
    return pl.concat(out)


def carry_labels(
    k: pl.DataFrame, data: Path, hours: int = CARRY_H, cost: float = CARRY_COST_TAKER
) -> pl.DataFrame:
    """Kup spot i sprzedaj kontrakt na `hours` godzin od otwarcia świecy po decyzji:
    suma fundingu rozliczonego w (wejście, wyjście] + (premia przy wejściu − premia przy
    wyjściu) − koszty czterech stron (spot i kontrakt, wejście i wyjście)."""
    f = pl.read_parquet(data / "funding.parquet")
    out = []
    for base, grp in k.group_by("base", maintain_order=True):
        g = grp.sort("ts")
        ts = g["ts"].to_numpy()
        fb = f.filter(pl.col("base") == base[0]).sort("ts")
        ft, fv = fb["ts"].to_numpy(), fb["funding"].to_numpy()
        cum = np.concatenate([[0.0], np.cumsum(fv)])
        entry = ts + HOUR_MS
        exit_ = entry + hours * HOUR_MS
        a = np.searchsorted(ft, entry, side="right")
        b = np.searchsorted(ft, exit_, side="right")
        fsum = cum[b] - cum[a]
        j = np.searchsorted(ts, exit_ - HOUR_MS)
        ok = (j < ts.shape[0]) & (ts[np.minimum(j, ts.shape[0] - 1)] == exit_ - HOUR_MS)
        prem_exit = np.where(ok, g["prem"].to_numpy()[np.minimum(j, ts.shape[0] - 1)], np.nan)
        prem_entry = g["prem"].to_numpy()  # premia na zamknięciu świecy decyzji ≈ wejście
        net = fsum + (prem_entry - prem_exit) - cost
        valid = ok & np.isfinite(net) & (exit_ <= (ft[-1] if ft.shape[0] else 0))
        out.append(
            pl.DataFrame({
                "base": base[0], "ts": ts,
                "outcome": np.where(valid, (net > 0).astype(np.int8), -1).astype(np.int8),
                "net": np.where(valid, net, np.nan),
                "known": np.where(valid, exit_, -1),
            })
        )  # fmt: skip
    return pl.concat(out)


def rank_labels(k: pl.DataFrame, side: Side, hours: int = RANK_H) -> pl.DataFrame:
    """Zwrot pary względem średniej par w RANK_H godzin (od otwarcia po decyzji) minus koszt
    dwóch transakcji (para i koszyk zabezpieczający, cztery strony); long: para lepsza od
    średniej, short: gorsza."""
    g = k.select("base", "ts", "open").sort("base", "ts")
    g = g.with_columns(
        (pl.col("open").shift(-(hours + 1)).log() - pl.col("open").shift(-1).log())
        .over("base")
        .alias("fwd")
    )
    g = g.with_columns((pl.col("fwd") - pl.col("fwd").mean().over("ts")).alias("rel"))
    sign = 1.0 if side == "long" else -1.0
    net = sign * pl.col("rel") - 4 * COST_SIDE
    return g.select(
        "base",
        "ts",
        pl.when(pl.col("rel").is_null()).then(-1).otherwise((net > 0).cast(pl.Int8))
        .cast(pl.Int8).alias("outcome"),
        net.alias("net"),
        pl.when(pl.col("rel").is_null()).then(-1)
        .otherwise(pl.col("ts") + (hours + 1) * HOUR_MS).alias("known"),
    )  # fmt: skip


# ---------------------------------------------------------------- model i ocena


@dataclass
class Cal:
    iso: IsotonicRegression
    levels: np.ndarray
    lower: np.ndarray

    def __call__(self, s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        p = self.iso.predict(s)
        return p, np.interp(p, self.levels, self.lower)


def calibrate(score: np.ndarray, y: np.ndarray) -> Cal:
    """Izotoniczna kalibracja i dolna granica Wilsona każdego bloku (monotoniczna)."""
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(score, y)
    fitted = np.round(iso.predict(score), 12)
    levels, inv = np.unique(fitted, return_inverse=True)
    n = np.bincount(inv).astype(float)
    k = np.bincount(inv, weights=y).astype(float)
    ph = k / n
    z2 = WILSON_Z**2
    lo = (ph + z2 / (2 * n) - WILSON_Z * np.sqrt(ph * (1 - ph) / n + z2 / (4 * n * n))) / (
        1 + z2 / n
    )
    return Cal(iso, levels, np.maximum.accumulate(lo))


def walk_forward(
    x: np.ndarray, y: np.ndarray, as_of: np.ndarray, known: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    p_iso = np.full(as_of.shape[0], np.nan)
    p_low = np.full(as_of.shape[0], np.nan)
    start = FIRST_FOLD
    while start < int(as_of.max()):
        end = start + FOLD_DAYS * DAY
        tr = np.nonzero((known > 0) & (known + DAY <= start))[0]
        te = np.nonzero((as_of >= start) & (as_of < end))[0]
        if tr.shape[0] >= MIN_TRAIN and te.shape[0] > 0 and 0 < y[tr].mean() < 1:
            cut = float(np.quantile(as_of[tr], 0.8))
            fit_i = tr[(as_of[tr] < cut) & (known[tr] <= cut)]
            cal_i = tr[as_of[tr] >= cut]
            if fit_i.shape[0] >= MIN_FIT and 0 < y[fit_i].mean() < 1 and cal_i.shape[0] >= MIN_CAL:
                prm = tuned(x, y, as_of, fit_i)
                model = lgb.LGBMClassifier(**prm).fit(x[fit_i], y[fit_i])
                cal = calibrate(model.predict_proba(x[cal_i])[:, 1], y[cal_i])
                p_iso[te], p_low[te] = cal(model.predict_proba(x[te])[:, 1])
        start = end
    return p_iso, p_low


def simulate(
    base: np.ndarray, as_of: np.ndarray, p: np.ndarray, known: np.ndarray, th: float
) -> np.ndarray:
    """Polityka z produkcji (`policy_mask`): jedna transakcja na parę naraz, najwyżej
    MAX_PER_SIDE naraz, w tej samej chwili pierwszeństwo wyższej pewności (audyt W4)."""
    order = np.lexsort((-p, as_of))
    busy: dict[str, int] = {}
    taken = np.zeros(as_of.shape[0], dtype=bool)
    for i in order:
        if not p[i] >= th:
            continue
        t = int(as_of[i])
        open_now = [b for b, until in busy.items() if until > t]
        if busy.get(base[i], 0) > t or len(open_now) >= MAX_PER_SIDE:
            continue
        busy[base[i]] = int(known[i])
        taken[i] = True
    return taken


def gate_stats(
    sel: np.ndarray, p: np.ndarray, hit: np.ndarray, net: np.ndarray, as_of: np.ndarray
) -> dict[str, object]:
    n = int(sel.sum())
    if n == 0:
        return {"n": 0, "pass": False}
    months = calendar_month(as_of[sel])  # miesiące kalendarzowe UTC (audyt D3)
    by = pl.DataFrame({"m": months, "r": net[sel]}).group_by("m").agg(pl.col("r").sum())
    hr, mp, mn = float(hit[sel].mean()), float(p[sel].mean()), float(net[sel].mean())
    mpos = int((by["r"] > 0).sum())
    sd = float(net[sel].std(ddof=1)) if n > 1 else 0.0
    ok = (
        n >= GATE_N
        and hr >= GATE_HIT
        and hr >= mp - GATE_SLACK
        and mn > 0
        and by.height >= GATE_MONTHS
        and mpos >= GATE_MONTHS_POS * by.height
    )
    return {
        "n": n,
        "hit": round(hr, 4),
        "mean_p": round(mp, 4),
        "mean_net": round(mn, 5),
        "t": round(mn / (sd / np.sqrt(n)), 2) if n >= MIN_T and sd > 0 else None,
        "months": by.height,
        "months_pos": mpos,
        "pass": bool(ok),
    }


def evaluate(  # noqa: PLR0913 (opcje rodziny jako argumenty nazwane)
    panel: pl.DataFrame,
    lab: pl.DataFrame,
    *,
    rows: pl.Expr | None = None,
    decision_every: int = STEP_HOURS,
    barrier: bool = True,
    features: list[str] | None = None,
) -> dict[str, object]:
    df = panel.join(lab, on=["base", "ts"], how="inner").filter(
        (pl.col("outcome") >= 0) & pl.col("close").is_not_null()
    )
    df = df.filter((pl.col("as_of") // HOUR_MS) % decision_every == 0)
    if rows is not None:
        df = df.filter(rows)
    df = df.sort("as_of")
    x = df.select(features or FEATURES).to_numpy().astype(np.float64)
    # bariery: sukces = cel przed stopem; carry i ranking: wynik netto > 0
    y = (df["outcome"].to_numpy() == (TP if barrier else 1)).astype(np.int8)
    as_of = df["as_of"].to_numpy()
    known = df["known"].to_numpy()
    net = df["net"].to_numpy()
    base = df["base"].to_numpy()
    p_iso, p_low = walk_forward(x, y, as_of, known)
    ev = np.isfinite(p_iso)
    res: dict[str, object] = {"n_candidates": int(df.height), "n_oos": int(ev.sum())}
    if ev.sum() < MIN_EVAL:
        return res
    res |= {
        "base_rate": round(float(y[ev].mean()), 4),
        "auc": round(float(roc_auc_score(y[ev], p_iso[ev])), 4) if 0 < y[ev].mean() < 1 else None,
        "brier": round(float(np.mean((p_iso[ev] - y[ev]) ** 2)), 5),
        "brier_base": round(float(np.mean((y[ev].mean() - y[ev]) ** 2)), 5),
        "all_oos": gate_stats(ev, np.where(ev, p_iso, 0), y, net, as_of),
    }
    # reguła bez modelu (każdy kandydat) polityką z produkcji
    every = simulate(base[ev], as_of[ev], np.ones(int(ev.sum())), known[ev], 0.5)
    res["rule_policy"] = gate_stats(every, np.zeros(every.shape), y[ev], net[ev], as_of[ev])
    for kind, p in (("iso", p_iso), ("wilson", p_low)):
        table = {}
        for th in THRESHOLDS:
            taken = simulate(base[ev], as_of[ev], p[ev], known[ev], th)
            table[str(th)] = gate_stats(taken, p[ev], y[ev], net[ev], as_of[ev])
        res[kind] = table
    return res


def events(kind: str) -> pl.Expr:
    if kind == "kaskada_long":  # likwidacje longów: duży spadek i spadek OI → odbicie
        return (pl.col("ret_4h_z") < -CASCADE_Z) & (pl.col("oi_chg_4h") < CASCADE_OI)
    if kind == "kaskada_short":  # likwidacje shortów: duży wzrost i spadek OI → cofnięcie
        return (pl.col("ret_4h_z") > CASCADE_Z) & (pl.col("oi_chg_4h") < CASCADE_OI)
    if kind == "przegrzanie_short":  # tłum na longach, drogi funding, OI rośnie
        return (
            (pl.col("fr_z_30d") > HEAT_Z)
            & (pl.col("oi_z_30d") > HEAT_Z)
            & (pl.col("ret_168h_z") > HEAT_Z)
        )
    if kind == "wyprzedanie_long":  # tłum na shortach, ujemny funding po spadkach
        return (
            (pl.col("fr_7d") < 0)
            & (pl.col("ret_168h_z") < -HEAT_Z)
            & (pl.col("oi_z_30d") > OVERSOLD_OI_Z)
        )
    raise ValueError(kind)


CARRY_FEATURES = (
    "fr_last", "fr_1d", "fr_7d", "fr_z_30d", "prem", "prem_24h", "prem_z_30d", "prem_chg_24h",
    "xs_fr_7d", "xs_prem", "btc_fr_7d", "vol_24h", "vol_168h", "ret_24h", "ret_168h",
)  # fmt: skip


def run_s8(panel: pl.DataFrame, data: Path, run: Callable[..., None]) -> None:
    """Krok S8 (decyzja S25): carry zleceniami rynkowymi i z limitem (7, 14, 30 dni), ranking
    i trzy bariery na 14 i 30 dni (decyzja raz na dobę)."""
    for hours in (CARRY_H, 336, CARRY_LONG_H):
        for kind, cost in (("taker", CARRY_COST_TAKER), ("maker", CARRY_COST_MAKER)):
            lab = carry_labels(panel, data, hours, cost)
            run(f"carry_{kind}_{hours}h", lab, decision_every=8, barrier=False)
    for hours in (336, 720):
        for side in ("long", "short"):
            lab = rank_labels(panel, side, hours)
            run(f"ranking_{hours}h_{side}", lab, decision_every=24, barrier=False)
        spec = BarrierSpec(hours, 1.0)
        for side in ("long", "short"):
            run(f"bariery_{spec.key}_{side}", barrier_labels(panel, spec, side), decision_every=24)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--chronos", type=Path, help="cechy z chronos_s7.py (base, as_of, chr_*)")
    ap.add_argument("--optuna", type=int, default=0, help="liczba prób strojenia w foldzie")
    ap.add_argument("--s8", action="store_true", help="krok S8: carry z limitem, 14–30 dni")
    ap.add_argument(
        "--carry-only-features",
        action="store_true",
        help="S8: model carry tylko na fundingu i basis (dane dostępne na żywo z jednej giełdy)",
    )
    a = ap.parse_args()
    TUNE["trials"] = a.optuna
    t0 = time.time()
    panel = build_panel(a.data)
    feats = list(FEATURES)
    if a.chronos:
        chr_ = pl.read_parquet(a.chronos)
        panel = panel.join(chr_, on=["base", "as_of"], how="left")
        feats += [c for c in chr_.columns if c.startswith("chr_")]
    if a.carry_only_features:
        feats = [*CARRY_FEATURES]
    cov = {c: round(float(panel[c].is_not_null().mean()), 3) for c in feats}
    print(f"panel {panel.shape} ({time.time() - t0:.0f} s)", flush=True)
    results: dict[str, object] = {"features": feats, "coverage": cov}
    only = set(filter(None, a.only.split(",")))

    def run(name: str, lab: pl.DataFrame, **kw: object) -> None:
        if only and not any(name.startswith(o) for o in only):
            return
        r = evaluate(panel, lab, features=feats, **kw)  # type: ignore[arg-type]
        results[name] = r
        best = {
            k: v for k, v in r.items() if k in ("n_oos", "base_rate", "auc", "brier", "brier_base")
        }
        print(name, json.dumps(best), json.dumps(r.get("wilson", {}).get("0.6", {})),
              f"({time.time() - t0:.0f} s)", flush=True)  # fmt: skip
        a.out.write_text(json.dumps(results, indent=1), encoding="utf-8")

    if a.s8:
        run_s8(panel, a.data, run)
        print(f"koniec ({time.time() - t0:.0f} s)", flush=True)
        return 0
    for h, kk in VARIANTS:
        spec = BarrierSpec(h, kk)
        for side in ("long", "short"):
            lab = barrier_labels(panel, spec, side)
            run(f"bariery_{spec.key}_{side}", lab)
            for ev, ev_side in (
                ("kaskada_long", "long"),
                ("kaskada_short", "short"),
                ("przegrzanie_short", "short"),
                ("wyprzedanie_long", "long"),
            ):
                if ev_side == side:
                    run(f"zdarzenia_{ev}_{spec.key}", lab, rows=events(ev), decision_every=1)
    for hours in (CARRY_H, CARRY_LONG_H):
        lab = carry_labels(panel, a.data, hours)
        run(f"carry_{hours}h", lab, decision_every=8, barrier=False)
    for side in ("long", "short"):
        run(f"ranking_168h_{side}", rank_labels(panel, side), decision_every=24, barrier=False)
    print(f"koniec ({time.time() - t0:.0f} s)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
