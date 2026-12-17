"""Hipoteza H2 trybu cienia: short na 24 h z modelu S15 (krok S18, decyzje S34 i S35).

Cechy liczone tym samym przepisem co eksperyment S15 (`ml/sygnaly/kierunek_s15.py`, zestaw
„wszystko”); zgodność wartości pilnuje test, który uruchamia oba kody na tych samych danych
(`tests/signals/test_signals_h2.py`). Różnice wobec eksperymentu, zapisane w preregistracji
przed pierwszą decyzją (`docs/praca/preregistracja-s16.md`, erratum 2):

- wejście po otwarciu świecy godzinę po decyzji (decyzja o 06:00 UTC z danych zamkniętych do
  06:00, zapis między 06:00 a 07:00, wejście 07:00, wyjście po zamknięciu świecy 06:00 dnia
  następnego); w eksperymencie wejście było po otwarciu świecy 06:00, czego na żywo nie da
  się wykonać, bo świeca 05:00 trafia do bazy kilka minut po 06:00;
- para dostaje cechy tylko przy pełnych 744 świecach 1 h przed decyzją (eksperyment
  sprawdzał tylko świecę 168 h wcześniej), a przypadek treningowy tylko przy pełnych
  24 świecach okna wyniku.

Etykieta (jak `kierunek` w S15, strona short): wynik = −(zamknięcie wyjścia / otwarcie wejścia
− 1) − koszt (2 × 0,15%); trafienie = wynik > 0. Model: LightGBM z parametrami S15, trening
na przypadkach, których wynik był znany przed początkiem miesiąca (purging), kalibracja
izotoniczna na ostatnich 20% z nich (model z pierwszych 80%).
"""

from __future__ import annotations

import hashlib
import json
import math
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.isotonic import IsotonicRegression  # pyright: ignore[reportMissingTypeStubs]

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
DECISION_HOUR = 6
ENTRY_DELAY_H = 1
HOLD_H = 24
COST = 0.003  # 2 × 0,15% (wejście i wyjście), jak w S15
LOOKBACK_H = 744  # 31 dni świec przed decyzją (eksperyment: i ≥ 24 · 31)
TRAIN_FROM_MS = int(datetime(2019, 7, 1, tzinfo=UTC).timestamp() * 1000)
CAL_SHARE = 0.2
MIN_TRAIN = 300
SEED = 7
LGB_PARAMS: dict[str, object] = {
    "n_estimators": 300, "learning_rate": 0.03, "num_leaves": 15, "min_child_samples": 40,
    "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 1.0,
    "random_state": SEED, "verbose": -1, "n_jobs": 4,
}  # fmt: skip

CM_METRICS = (
    "AdrActCnt", "CapMVRVCur", "FeeTotNtv", "FlowInExNtv", "FlowOutExNtv", "HashRate",
    "SplyExNtv", "SplyCur", "TxCnt",
)  # fmt: skip
PRICE = ["r1", "r3", "r7", "r30", "vol7", "vol_ratio", "hi30", "lo30", "volu", "taker"]
FLOW = ["cbp24", "cbp1", "cbp_z", "fng", "fng_d7", "fng_m7", "sc1", "sc7", "sc30", "sc7_z",
        "m_cbp24", "m_cbp_z"]  # fmt: skip
ONCHAIN = ["oc_net1", "oc_net7", "oc_net_z90", "oc_exsup7", "oc_exsup30", "oc_mvrv", "oc_mvrv_z",
           "oc_adr", "oc_tx", "oc_fee_z", "oc_hash"]  # fmt: skip
M_ONCHAIN = [f"m_{c}" for c in ONCHAIN]
FEATURES = PRICE + FLOW + ONCHAIN + M_ONCHAIN  # zestaw „wszystko” z S15, ta sama kolejność
DAILY_KEYS = ["fng", "fng_d7", "fng_m7", "sc1", "sc7", "sc30", "sc7_z", "m_cbp24", "m_cbp_z",
              *M_ONCHAIN]  # fmt: skip
ONCHAIN_ASSETS = ("BTC", "ETH")
COINBASE_ASSETS = ("BTC", "ETH")

# (źródło, seria, aktywo) -> {dzień (ms, 00:00 UTC) -> wartość}; nazwy jak w `ext_daily`
Daily = Mapping[tuple[str, str, str], Mapping[int, float]]


@dataclass(frozen=True, slots=True)
class Klines:
    """Świece 1 h rosnąco po czasie otwarcia (ms); `taker_buy` tylko Binance."""

    ts: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    taker_buy: np.ndarray

    @staticmethod
    def of(rows: Sequence[Sequence[float]]) -> Klines:
        """Z wierszy `[ts, open, high, low, close, volume, taker_buy]` (dowolna kolejność)."""
        a = np.array(sorted(rows, key=lambda r: r[0]), dtype=np.float64).reshape(-1, 7)
        return Klines(a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5],
                      a[:, 6])  # fmt: skip

    def __len__(self) -> int:
        return int(self.ts.shape[0])


# ---------------------------------------------------------------- dane dzienne (przepis S15)


def _series(daily: Daily, key: tuple[str, str, str]) -> Mapping[int, float]:
    return daily.get(key, {})


def onchain_frame(daily: Daily, asset: str) -> pl.DataFrame | None:
    """Cechy on-chain aktywa z dnia D (S15: `coinmetrics`); wiersz = dzień z jakąkolwiek
    metryką, brak metryki = NaN (jak puste pole w odpowiedzi Coin Metrics)."""
    cols = {m: _series(daily, ("coinmetrics", m, asset)) for m in CM_METRICS}
    days = sorted({d for s in cols.values() for d in s})
    if not days:
        return None
    df = pl.DataFrame(
        {"day": days, **{m: [float(cols[m].get(d, math.nan)) for d in days] for m in CM_METRICS}},
        schema={"day": pl.Int64, **dict.fromkeys(CM_METRICS, pl.Float64)},
    )
    net = (pl.col("FlowInExNtv") - pl.col("FlowOutExNtv")) / pl.col("SplyCur")
    return df.with_columns(
        net.alias("oc_net1"),
        net.rolling_sum(7).alias("oc_net7"),
        ((net - net.rolling_mean(90)) / net.rolling_std(90)).alias("oc_net_z90"),
        (pl.col("SplyExNtv") / pl.col("SplyExNtv").shift(7) - 1).alias("oc_exsup7"),
        (pl.col("SplyExNtv") / pl.col("SplyExNtv").shift(30) - 1).alias("oc_exsup30"),
        pl.col("CapMVRVCur").alias("oc_mvrv"),
        (
            (pl.col("CapMVRVCur") - pl.col("CapMVRVCur").rolling_mean(365))
            / pl.col("CapMVRVCur").rolling_std(365)
        ).alias("oc_mvrv_z"),
        (pl.col("AdrActCnt").rolling_mean(7) / pl.col("AdrActCnt").rolling_mean(30) - 1).alias(
            "oc_adr"
        ),
        (pl.col("TxCnt").rolling_mean(7) / pl.col("TxCnt").rolling_mean(30) - 1).alias("oc_tx"),
        (
            (pl.col("FeeTotNtv") - pl.col("FeeTotNtv").rolling_mean(90))
            / pl.col("FeeTotNtv").rolling_std(90)
        ).alias("oc_fee_z"),
        (pl.col("HashRate").rolling_mean(7) / pl.col("HashRate").rolling_mean(60) - 1).alias(
            "oc_hash"
        ),
    ).select(["day", *ONCHAIN])


def market_frame(daily: Daily) -> pl.DataFrame:
    """Strach i chciwość (dzień D, opublikowany o 00:00 UTC D) i stablecoiny (dzień D−1
    dostępny w dniu D); S15: `market_daily`."""
    fs = _series(daily, ("alternative", "fng", ""))
    fd = sorted(fs)
    f = pl.DataFrame(
        {"day": fd, "fng": [float(fs[d]) for d in fd]},
        schema={"day": pl.Int64, "fng": pl.Float64},
    )
    f = f.with_columns(
        (pl.col("fng") - pl.col("fng").shift(7)).alias("fng_d7"),
        pl.col("fng").rolling_mean(7).alias("fng_m7"),
    )
    ss = _series(daily, ("defillama", "stable_usd", ""))
    sd = sorted(ss)
    s = pl.DataFrame(
        {"day": sd, "sc": [float(ss[d]) for d in sd]}, schema={"day": pl.Int64, "sc": pl.Float64}
    )
    s = s.with_columns(
        (pl.col("sc") / pl.col("sc").shift(1) - 1).alias("sc1"),
        (pl.col("sc") / pl.col("sc").shift(7) - 1).alias("sc7"),
        (pl.col("sc") / pl.col("sc").shift(30) - 1).alias("sc30"),
    ).with_columns(
        ((pl.col("sc7") - pl.col("sc7").rolling_mean(180)) / pl.col("sc7").rolling_std(180)).alias(
            "sc7_z"
        ),
        (pl.col("day") + DAY_MS).alias("day"),  # wartość dnia D−1 dostępna w dniu D
    )
    return f.join(
        s.select("day", "sc1", "sc7", "sc30", "sc7_z"), on="day", how="full", coalesce=True
    ).sort("day")


def btc_frame(btc: Klines, cb_btc: Klines, daily: Daily) -> pl.DataFrame:
    """Wskaźniki ogólnorynkowe z BTC (S15: `btc_market`): premia Coinbase ze średniej 24 h
    przed 06:00 i jej z-score wobec 30 dni, on-chain BTC z dnia D−1."""
    bn = pl.DataFrame({"ts": btc.ts, "close": btc.close})
    cb = pl.DataFrame({"ts": cb_btc.ts, "cb_close": cb_btc.close})
    j = (
        bn.join(cb, on="ts", how="left")
        .sort("ts")
        .with_columns((pl.col("cb_close") / pl.col("close") - 1).alias("prem"))
    )
    # okno [D−1 06:00, D 06:00): świece o początku od 06:00 dnia D−1 do 05:00 dnia D
    j = j.with_columns(((pl.col("ts") - DECISION_HOUR * HOUR_MS) // DAY_MS * DAY_MS + DAY_MS)
                       .alias("day"))  # fmt: skip
    d = j.group_by("day").agg(pl.col("prem").mean().alias("m_cbp24")).sort("day")
    d = d.with_columns(
        (
            (pl.col("m_cbp24") - pl.col("m_cbp24").rolling_mean(30, min_samples=20))
            / pl.col("m_cbp24").rolling_std(30, min_samples=20)
        ).alias("m_cbp_z")
    )
    oc = onchain_frame(daily, "BTC")
    if oc is None:
        return d.with_columns(*(pl.lit(None, pl.Float64).alias(c) for c in M_ONCHAIN))
    oc = oc.with_columns((pl.col("day") + DAY_MS).alias("day")).rename(
        {c: f"m_{c}" for c in ONCHAIN}
    )
    return d.join(oc, on="day", how="full", coalesce=True).sort("day")


def daily_rows(frame: pl.DataFrame) -> dict[int, dict[str, float]]:
    """Dzień (ms) -> wartości; brak (null) = NaN."""
    out: dict[int, dict[str, float]] = {}
    for r in frame.iter_rows(named=True):
        out[int(r["day"])] = {
            k: (math.nan if v is None else float(v)) for k, v in r.items() if k != "day"
        }
    return out


@dataclass(frozen=True, slots=True)
class DailyContext:
    """Dane dzienne potrzebne cechom: wspólne dla par (`market`) i on-chain BTC/ETH."""

    market: dict[int, dict[str, float]]
    onchain: dict[str, dict[int, dict[str, float]]]


def daily_context(btc: Klines, cb_btc: Klines, daily: Daily) -> DailyContext:
    mk = market_frame(daily).join(btc_frame(btc, cb_btc, daily), on="day", how="full",
                                  coalesce=True).sort("day")  # fmt: skip
    oc: dict[str, dict[int, dict[str, float]]] = {}
    for a in ONCHAIN_ASSETS:
        f = onchain_frame(daily, a)
        oc[a] = {} if f is None else daily_rows(f)
    return DailyContext(daily_rows(mk), oc)


# ---------------------------------------------------------------- cechy pary (przepis S15)


def _nanmean(x: np.ndarray) -> float:
    with warnings.catch_warnings():  # okno bez premii: NaN, jak w S15
        warnings.simplefilter("ignore", RuntimeWarning)
        return float(np.nanmean(x))


def _nanstd(x: np.ndarray) -> float:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return float(np.nanstd(x))


@dataclass(frozen=True, slots=True)
class PairData:
    """Świece pary i premia Coinbase (dla BTC i ETH) w tablicach jak w S15."""

    base: str
    kl: Klines
    pos: dict[int, int]
    lr: np.ndarray
    prem: np.ndarray | None

    @staticmethod
    def of(base: str, kl: Klines, cb: Klines | None) -> PairData:
        c = kl.close
        lr = np.diff(np.log(c), prepend=np.nan)
        prem = None
        if cb is not None:
            cbmap = dict(zip(cb.ts.tolist(), cb.close.tolist(), strict=True))
            prem = np.array(
                [cbmap.get(int(t), math.nan) / cc - 1 for t, cc in zip(kl.ts, c, strict=True)]
            )
        pos = {int(t): k for k, t in enumerate(kl.ts)}
        return PairData(base, kl, pos, lr, prem)


def features_at(p: PairData, t: int, ctx: DailyContext) -> dict[str, float] | None:
    """Cechy pary w chwili decyzji `t` (pełna godzina) ze świec zamkniętych do `t`; None bez
    pełnych `LOOKBACK_H` świec przed `t` albo przy zerowej zmienności (S15: `cases`)."""
    last = p.pos.get(t - HOUR_MS)
    if last is None:
        return None
    i = last + 1  # indeks świecy decyzji (na żywo jeszcze jej nie ma)
    if i < LOOKBACK_H or int(p.kl.ts[i - LOOKBACK_H]) != t - LOOKBACK_H * HOUR_MS:
        return None  # luka w świecach: bez decyzji (decyzja S35)
    c, h, lo = p.kl.close, p.kl.high, p.kl.low
    vol, tb, lr = p.kl.volume, p.kl.taker_buy, p.lr
    win = lr[i - 168 : i]
    sigma = float(np.std(win, ddof=1))
    if not sigma > 0:
        return None
    if not (vol[i - 24 : i].sum() > 0 and vol[i - 720 : i].sum() > 0):
        return None  # bez obrotu log wolumenu nie istnieje (recenzja S18, D8; w S15 nie było)
    feat: dict[str, float] = {
        "r1": math.log(c[i - 1] / c[i - 25]),
        "r3": math.log(c[i - 1] / c[i - 73]),
        "r7": math.log(c[i - 1] / c[i - 169]),
        "r30": math.log(c[i - 1] / c[i - 721]),
        "vol7": sigma * math.sqrt(24),
        "vol_ratio": sigma / float(np.std(lr[i - 720 : i], ddof=1)),
        "hi30": c[i - 1] / float(h[i - 720 : i].max()) - 1,
        "lo30": c[i - 1] / float(lo[i - 720 : i].min()) - 1,
        "volu": math.log(vol[i - 24 : i].sum() / (vol[i - 720 : i].sum() / 30)),
        "taker": float(tb[i - 24 : i].sum() / max(vol[i - 24 : i].sum(), 1e-12)),
    }
    if p.prem is not None:
        feat["cbp24"] = _nanmean(p.prem[i - 24 : i])
        feat["cbp1"] = float(p.prem[i - 1])
        p30 = p.prem[i - 720 : i]
        sd = _nanstd(p30)
        feat["cbp_z"] = (feat["cbp24"] - _nanmean(p30)) / sd if sd > 0 else math.nan
    else:
        feat["cbp24"] = feat["cbp1"] = feat["cbp_z"] = math.nan
    day = t - t % DAY_MS
    m = ctx.market.get(day, {})
    for k in DAILY_KEYS:
        feat[k] = m.get(k, math.nan)
    ocr = ctx.onchain.get(p.base, {}).get(day - DAY_MS, {})  # on-chain dnia D−1
    for k in ONCHAIN:
        feat[k] = ocr.get(k, math.nan)
    return feat


def vector(feat: Mapping[str, float]) -> np.ndarray:
    return np.array([feat[k] for k in FEATURES], dtype=np.float64)


def label_at(p: PairData, t: int) -> tuple[int, float] | None:
    """(trafienie, wynik po kosztach) shortu: wejście po otwarciu świecy `t + ENTRY_DELAY_H`,
    wyjście po zamknięciu świecy `t + ENTRY_DELAY_H + HOLD_H − 1`; None bez pełnego okna."""
    j = p.pos.get(t + ENTRY_DELAY_H * HOUR_MS)
    if j is None or j + HOLD_H > len(p.kl):
        return None
    if int(p.kl.ts[j + HOLD_H - 1]) != t + (ENTRY_DELAY_H + HOLD_H - 1) * HOUR_MS:
        return None
    ret = float(p.kl.close[j + HOLD_H - 1] / p.kl.open[j] - 1)
    net = -ret - COST
    return int(net > 0), net


def decision_times(start_ms: int, end_ms: int) -> list[int]:
    """Chwile decyzji (06:00 UTC) w [start, end)."""
    first = start_ms - start_ms % DAY_MS + DECISION_HOUR * HOUR_MS
    if first < start_ms:
        first += DAY_MS
    return list(range(first, end_ms, DAY_MS))


@dataclass(frozen=True, slots=True)
class Cases:
    t: np.ndarray
    base: np.ndarray
    x: np.ndarray
    y: np.ndarray
    net: np.ndarray


def training_cases(pairs: Sequence[PairData], ctx: DailyContext, until_ms: int) -> Cases:
    """Przypadki treningowe od `TRAIN_FROM_MS`, których wynik był znany przed `until_ms`
    (koniec okna wyniku ≤ `until_ms`: purging)."""
    last_t = until_ms - (ENTRY_DELAY_H + HOLD_H) * HOUR_MS
    ts: list[int] = []
    bs: list[str] = []
    xs: list[np.ndarray] = []
    ys: list[int] = []
    ns: list[float] = []
    for p in pairs:
        for t in decision_times(TRAIN_FROM_MS, last_t + 1):
            f = features_at(p, t, ctx)
            if f is None:
                continue
            lab = label_at(p, t)
            if lab is None:
                continue
            ts.append(t)
            bs.append(p.base)
            xs.append(vector(f))
            ys.append(lab[0])
            ns.append(lab[1])
    order = np.lexsort((np.array(bs), np.array(ts)))  # po czasie, potem po parze
    x = np.vstack(xs) if xs else np.empty((0, len(FEATURES)))
    return Cases(np.array(ts, dtype=np.int64)[order], np.array(bs)[order], x[order],
                 np.array(ys, dtype=np.int64)[order], np.array(ns)[order])  # fmt: skip


# ---------------------------------------------------------------- model


@dataclass(frozen=True, slots=True)
class H2Model:
    """Model miesiąca: LightGBM (tekst modelu) i kalibracja izotoniczna (punkty schodków)."""

    month_ms: int  # początek miesiąca (00:00 UTC dnia 1.); trening na wynikach znanych przed nim
    model: str
    iso_x: tuple[float, ...]
    iso_y: tuple[float, ...]
    n_fit: int
    n_cal: int
    features: tuple[str, ...] = tuple(FEATURES)

    @property
    def sha256(self) -> str:
        body = json.dumps(
            {"month": self.month_ms, "model": self.model, "iso_x": self.iso_x,
             "iso_y": self.iso_y, "features": self.features},
            sort_keys=True, separators=(",", ":"),
        )  # fmt: skip
        return hashlib.sha256(body.encode()).hexdigest()

    def predict(self, x: np.ndarray) -> np.ndarray:
        """Skalibrowana pewność shortu (jak `IsotonicRegression(out_of_bounds="clip")`)."""
        if tuple(self.features) != tuple(FEATURES):
            raise ValueError("model H2: inna lista cech niż w kodzie")
        raw = lgb.Booster(model_str=self.model).predict(x)
        return np.interp(np.asarray(raw, dtype=np.float64), self.iso_x, self.iso_y)


def month_start(ms: int) -> int:
    d = datetime.fromtimestamp(ms / 1000, UTC)
    return int(datetime(d.year, d.month, 1, tzinfo=UTC).timestamp() * 1000)


def fit_month(cases: Cases, month_ms: int) -> H2Model | None:
    """Model na miesiąc od `month_ms`: przypadki z wynikiem znanym przed `month_ms`, rosnąco
    po czasie; LightGBM na pierwszych 80%, kalibracja izotoniczna na ostatnich 20% (S15:
    `walk_forward`). None przy mniej niż `MIN_TRAIN` przypadkach."""
    end = cases.t + (ENTRY_DELAY_H + HOLD_H) * HOUR_MS
    tr = np.where((end <= month_ms) & (cases.t >= TRAIN_FROM_MS))[0]
    if tr.shape[0] < MIN_TRAIN:
        return None
    tr = tr[np.argsort(cases.t[tr], kind="stable")]
    cut = int(tr.shape[0] * (1 - CAL_SHARE))
    fit, cal = tr[:cut], tr[cut:]
    clf = lgb.LGBMClassifier(**LGB_PARAMS)  # pyright: ignore[reportArgumentType]
    clf.fit(cases.x[fit], cases.y[fit])  # pyright: ignore[reportUnknownMemberType]
    raw = cast(np.ndarray, clf.predict_proba(cases.x[cal]))[:, 1]
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)
    iso.fit(raw, cases.y[cal])  # pyright: ignore[reportUnknownMemberType]
    xs = cast(np.ndarray, iso.X_thresholds_)  # pyright: ignore[reportUnknownMemberType]
    ys = cast(np.ndarray, iso.y_thresholds_)  # pyright: ignore[reportUnknownMemberType]
    return H2Model(
        month_ms=month_ms,
        model=clf.booster_.model_to_string(),
        iso_x=tuple(float(v) for v in xs.tolist()),
        iso_y=tuple(float(v) for v in ys.tolist()),
        n_fit=int(fit.shape[0]),
        n_cal=int(cal.shape[0]),
    )
