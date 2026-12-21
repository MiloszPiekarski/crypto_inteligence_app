"""Cechy minutowe point-in-time (Mózg AI, krok M2, karta M2 pkt 1; decyzje M15 i M44).

Wiersz cech minuty `m` jest liczony tylko z minut ≤ `m` i dostaje `known_at_ms` = skumulowane
maksimum chwil poznania wszystkich użytych wejść (świeca: czas odbioru albo `ts + 65 s` dla
archiwum, M44; `trades_1m` i `book_1m`: `last_received_at_ms`, M43). Cechy dla chwili decyzji
`t` to ostatni wiersz z `known_at_ms ≤ t` (`features_asof`), więc żadna cecha nie widzi
przyszłości, a te same świece z archiwum i z danych na żywo dają te same wartości (różni się
tylko chwila, od której są znane).

Grupy (każda cecha ma znacznik M15: `archival` = jest w historii REST od 2020, `live` =
tylko od M1, 17.12.2026):
- trend i momentum: zwrot logarytmiczny, odległość od średniej, pozycja w zakresie, RSI 14;
- zmienność: zmienność realizowana (pierwiastek sumy kwadratów zwrotów 1 min), Parkinson,
  ATR względny (prosta średnia prawdziwego zakresu);
- wolumen: z-score wolumenu;
- przepływ transakcji (`live`): udział agresorów kupna, liczba transakcji;
- arkusz (`live`): spread, nierównowaga ±1%, głębokość, ubytek i przyrost głębokości
  (znikające zlecenia, M43) względem średniej głębokości, nierównowaga przepływu;
- kontekst: godzina i dzień tygodnia (sinus, cosinus).

Okna: 5, 15, 60, 240 i 1440 minut. Wartość `null`, dopóki okno nie jest pełne. Wersja
zbioru = SHA-256 nazw i definicji (jak `fs-1p`).
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Literal

import polars as pl

WINDOWS = (5, 15, 60, 240, 1440)
RSI_PERIOD = 14
MINUTE_MS = 60_000
Origin = Literal["archival", "live"]
FEATURE_SET_NAME = "fm-1"


@dataclass(frozen=True, slots=True)
class MinuteFeature:
    name: str
    origin: Origin
    definition: str


def _defs() -> list[MinuteFeature]:
    out: list[MinuteFeature] = []
    for w in WINDOWS:
        out += [
            MinuteFeature(f"ret_{w}", "archival", f"ln(close_t / close_t-{w})"),
            MinuteFeature(f"rv_{w}", "archival", f"sqrt(sum_{w} r1^2), r1 = ln(c_t/c_t-1)"),
            MinuteFeature(f"park_{w}", "archival", f"sqrt(sum_{w} ln(h/l)^2 / (4 ln2 * {w}))"),
            MinuteFeature(f"atr_rel_{w}", "archival", f"mean_{w}(TR) / close"),
            MinuteFeature(f"sma_gap_{w}", "archival", f"close / mean_{w}(close) - 1"),
            MinuteFeature(
                f"range_pos_{w}", "archival", f"(c - min_{w} l) / (max_{w} h - min_{w} l)"
            ),
        ]
        if w >= 15:  # noqa: PLR2004
            out.append(MinuteFeature(f"vol_z_{w}", "archival", f"(v - mean_{w} v) / std_{w} v"))
        out += [
            MinuteFeature(f"buy_share_{w}", "live", f"sum_{w} buy / sum_{w} (buy + sell)"),
            MinuteFeature(f"trades_log_{w}", "live", f"ln(1 + sum_{w} trades)"),
            MinuteFeature(f"spread_mean_{w}", "live", f"mean_{w} spread_bps"),
            MinuteFeature(f"imb_mean_{w}", "live", f"mean_{w} imbalance_1"),
            MinuteFeature(f"removed_rel_{w}", "live", f"sum_{w} removed / mean_{w} depth"),
            MinuteFeature(f"added_rel_{w}", "live", f"sum_{w} added / mean_{w} depth"),
            MinuteFeature(
                f"flow_imb_{w}",
                "live",
                f"sum_{w} ((bid_add - bid_rem) - (ask_add - ask_rem)) / mean_{w} depth",
            ),
        ]
    out += [
        MinuteFeature("rsi_14", "archival", "100 - 100 / (1 + mean_14 gain / mean_14 loss)"),
        MinuteFeature("spread_bps", "live", "spread_bps"),
        MinuteFeature("imb_1", "live", "imbalance_1"),
        MinuteFeature("depth_1_log", "live", "ln(1 + bid_depth_1 + ask_depth_1)"),
        MinuteFeature("hour_sin", "archival", "sin(2 pi hour / 24)"),
        MinuteFeature("hour_cos", "archival", "cos(2 pi hour / 24)"),
        MinuteFeature("dow_sin", "archival", "sin(2 pi weekday / 7)"),
        MinuteFeature("dow_cos", "archival", "cos(2 pi weekday / 7)"),
    ]
    return out


MINUTE_FEATURES = tuple(_defs())
MINUTE_FEATURE_NAMES = tuple(f.name for f in MINUTE_FEATURES)


def minute_feature_set_version() -> str:
    text = "\n".join(f"{f.name}|{f.origin}|{f.definition}" for f in MINUTE_FEATURES)
    return f"{FEATURE_SET_NAME}-{hashlib.sha256(text.encode()).hexdigest()[:12]}"


CANDLE_COLUMNS = ("ts_ms", "open", "high", "low", "close", "volume", "known_at_ms")
TRADE_COLUMNS = ("ts_ms", "buy_volume", "sell_volume", "trades", "last_received_at_ms")
BOOK_COLUMNS = (
    "ts_ms",
    "spread_bps",
    "imbalance_1",
    "bid_depth_1",
    "ask_depth_1",
    "bid_removed_1",
    "ask_removed_1",
    "bid_added_1",
    "ask_added_1",
    "last_received_at_ms",
)


def _empty(columns: tuple[str, ...]) -> pl.DataFrame:
    return pl.DataFrame(
        schema={c: (pl.Int64 if c.endswith("_ms") else pl.Float64) for c in columns}
    )


def compute_minute_features(
    candles: pl.DataFrame,
    trades: pl.DataFrame | None = None,
    book: pl.DataFrame | None = None,
) -> pl.DataFrame:
    """Cechy jednej pary; wejścia posortowane lub nie, z jedną wartością na minutę.

    Siatka minut to minuty świec (luka w świecach = brak wiersza; okna liczą wiersze, nie
    czas, więc luka wydłuża okno: raport jakości M1 pilnuje, żeby luk nie było)."""
    for col in CANDLE_COLUMNS:
        if col not in candles.columns:
            raise ValueError(f"świece bez kolumny {col}")
    base = candles.select(CANDLE_COLUMNS).sort("ts_ms")
    if base["ts_ms"].n_unique() != base.height:
        raise ValueError("powtórzona minuta w świecach")
    t = (trades if trades is not None else _empty(TRADE_COLUMNS)).select(TRADE_COLUMNS)
    b = (book if book is not None else _empty(BOOK_COLUMNS)).select(BOOK_COLUMNS)
    t = t.rename({"last_received_at_ms": "trades_rx"})
    b = b.rename({"last_received_at_ms": "book_rx"})
    df = base.join(t, on="ts_ms", how="left").join(b, on="ts_ms", how="left")

    c, h, low, v = pl.col("close"), pl.col("high"), pl.col("low"), pl.col("volume")
    prev_c = c.shift(1)
    r1 = (c / prev_c).log()
    tr = pl.max_horizontal(h - low, (h - prev_c).abs(), (low - prev_c).abs())
    depth = pl.col("bid_depth_1") + pl.col("ask_depth_1")
    removed = pl.col("bid_removed_1") + pl.col("ask_removed_1")
    added = pl.col("bid_added_1") + pl.col("ask_added_1")
    flow = (pl.col("bid_added_1") - pl.col("bid_removed_1")) - (
        pl.col("ask_added_1") - pl.col("ask_removed_1")
    )
    df = df.with_columns(
        r1.alias("_r1"),
        tr.alias("_tr"),
        ((h / low).log() ** 2).alias("_hl2"),
        depth.alias("_depth"),
        removed.alias("_removed"),
        added.alias("_added"),
        flow.alias("_flow"),
        (pl.col("buy_volume") + pl.col("sell_volume")).alias("_tv"),
    )
    exprs: list[pl.Expr] = []
    for w in WINDOWS:

        def roll_sum(e: pl.Expr, w: int = w) -> pl.Expr:
            return e.rolling_sum(window_size=w, min_samples=w)

        def roll_mean(e: pl.Expr, w: int = w) -> pl.Expr:
            return e.rolling_mean(window_size=w, min_samples=w)

        hi = h.rolling_max(window_size=w, min_samples=w)
        lo = low.rolling_min(window_size=w, min_samples=w)
        mean_depth = roll_mean(pl.col("_depth"))
        exprs += [
            (c / c.shift(w)).log().alias(f"ret_{w}"),
            roll_sum(pl.col("_r1") ** 2).sqrt().alias(f"rv_{w}"),
            (roll_sum(pl.col("_hl2")) / (4 * math.log(2) * w)).sqrt().alias(f"park_{w}"),
            (roll_mean(pl.col("_tr")) / c).alias(f"atr_rel_{w}"),
            (c / roll_mean(c) - 1).alias(f"sma_gap_{w}"),
            pl.when(hi > lo).then((c - lo) / (hi - lo)).otherwise(None).alias(f"range_pos_{w}"),
        ]
        if w >= 15:  # noqa: PLR2004
            sd = v.rolling_std(window_size=w, min_samples=w)
            exprs.append(
                pl.when(sd > 0).then((v - roll_mean(v)) / sd).otherwise(None).alias(f"vol_z_{w}")
            )
        exprs += [
            (roll_sum(pl.col("buy_volume")) / roll_sum(pl.col("_tv"))).alias(f"buy_share_{w}"),
            (1 + roll_sum(pl.col("trades"))).log().alias(f"trades_log_{w}"),
            roll_mean(pl.col("spread_bps")).alias(f"spread_mean_{w}"),
            roll_mean(pl.col("imbalance_1")).alias(f"imb_mean_{w}"),
            (roll_sum(pl.col("_removed")) / mean_depth).alias(f"removed_rel_{w}"),
            (roll_sum(pl.col("_added")) / mean_depth).alias(f"added_rel_{w}"),
            (roll_sum(pl.col("_flow")) / mean_depth).alias(f"flow_imb_{w}"),
        ]
    gain = pl.col("_r1").clip(lower_bound=0)
    loss = (-pl.col("_r1")).clip(lower_bound=0)
    mg = gain.rolling_mean(window_size=RSI_PERIOD, min_samples=RSI_PERIOD)
    ml = loss.rolling_mean(window_size=RSI_PERIOD, min_samples=RSI_PERIOD)
    stamp = pl.from_epoch(pl.col("ts_ms"), time_unit="ms")
    hour = stamp.dt.hour().cast(pl.Float64)
    dow = stamp.dt.weekday().cast(pl.Float64)
    exprs += [
        pl.when(ml > 0).then(100 - 100 / (1 + mg / ml)).otherwise(100.0).alias("rsi_14"),
        pl.col("spread_bps").alias("spread_bps_f"),
        pl.col("imbalance_1").alias("imb_1"),
        (1 + pl.col("_depth")).log().alias("depth_1_log"),
        (2 * math.pi * hour / 24).sin().alias("hour_sin"),
        (2 * math.pi * hour / 24).cos().alias("hour_cos"),
        (2 * math.pi * dow / 7).sin().alias("dow_sin"),
        (2 * math.pi * dow / 7).cos().alias("dow_cos"),
    ]
    known = pl.max_horizontal(
        pl.col("known_at_ms"), pl.col("trades_rx").fill_null(0), pl.col("book_rx").fill_null(0)
    ).cum_max()
    out = df.with_columns(*exprs).with_columns(known.alias("known_at_ms"))
    out = out.drop("spread_bps").rename({"spread_bps_f": "spread_bps"})
    return out.select("ts_ms", "known_at_ms", *MINUTE_FEATURE_NAMES)


def features_asof(features: pl.DataFrame, t_ms: int) -> dict[str, float | None] | None:
    """Ostatni wiersz cech znany w chwili `t_ms` (albo `None`, gdy żaden)."""
    known = features.filter(pl.col("known_at_ms") <= t_ms)
    if known.height == 0:
        return None
    row = known.sort("known_at_ms", "ts_ms").row(-1, named=True)
    return {name: row[name] for name in ("ts_ms", "known_at_ms", *MINUTE_FEATURE_NAMES)}
