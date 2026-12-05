"""Wskaźniki na wykres ceny (E12b): EMA 20 i 50, wstęgi Bollingera 20/2, RSI 14.

Te same wyrażenia co cechy `fs-1p` (`_ema`, `_bands`, `_rsi` z `compute.py`), więc w projekcie
jest jedna definicja każdego wskaźnika (lekcja E9); cechy trzymają wartości względne
(`ema_20_dist`, `bb_pctb_20`), a wykres potrzebuje poziomów ceny. Test zgodności z `fs-1p`
i z TA-Lib: `tests/features/test_indicators.py`.

Reguły jak w `fs-1p`: rekurencja startuje od początku ciągłego odcinka świec (po luce od
nowa), wartość przed końcem okna wskaźnika to `None` (brak danych jest jawny).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import polars as pl

from goatcash.features._impl.compute import _K, _bands, _ema, _rsi  # pyright: ignore[reportPrivateUsage]

EMA_FAST = 20
EMA_SLOW = 50
BB_N = 20
BB_K = 2.0
RSI_N = 14
# Okno wskaźnika: liczba kolejnych świec do pierwszej wartości (RSI: n zmian = n + 1 świec).
WINDOWS = {
    "ema_20": EMA_FAST,
    "ema_50": EMA_SLOW,
    "bb_middle": BB_N,
    "bb_upper": BB_N,
    "bb_lower": BB_N,
    "rsi_14": RSI_N + 1,
}


@dataclass(frozen=True, slots=True)
class IndicatorPoint:
    ts_ms: int
    ema_20: float | None
    ema_50: float | None
    bb_middle: float | None
    bb_upper: float | None
    bb_lower: float | None
    rsi_14: float | None


def _exprs() -> list[pl.Expr]:
    c = pl.col("close")
    mid, _sd, width = _bands(BB_N, BB_K)
    raw = {
        "ema_20": _ema(c, EMA_FAST),
        "ema_50": _ema(c, EMA_SLOW),
        "bb_middle": mid,
        "bb_upper": mid + width,
        "bb_lower": mid - width,
        "rsi_14": _rsi(RSI_N),
    }
    k = pl.col(_K)
    return [
        pl.when(k >= WINDOWS[name] - 1).then(expr).otherwise(None).alias(name)
        for name, expr in raw.items()
    ]


def indicator_series(bars: Sequence[tuple[int, float]], step_ms: int) -> list[IndicatorPoint]:
    """Wskaźniki dla świec `(ts_ms, close)` rosnąco, o stałym kroku `step_ms`.

    Odcinek ciągły = kolejne świece co `step_ms`; po luce wskaźniki startują od nowa."""
    if not bars:
        return []
    frame = pl.DataFrame(
        {"ts": [b[0] for b in bars], "close": [b[1] for b in bars]},
        schema={"ts": pl.Int64, "close": pl.Float64},
    )
    if not frame["ts"].is_sorted() or frame["ts"].n_unique() != frame.height:
        raise ValueError("świece muszą być rosnąco i bez powtórzeń")
    marked = frame.with_columns(
        (pl.col("ts").diff() != step_ms).fill_null(value=True).cum_sum().alias("_run")
    )
    out: list[IndicatorPoint] = []
    for run in marked.partition_by("_run", maintain_order=True):
        computed = run.with_columns(pl.int_range(pl.len(), dtype=pl.Int64).alias(_K)).select(
            "ts", *_exprs()
        )
        for row in computed.iter_rows(named=True):
            values = {
                name: None if row[name] is None or row[name] != row[name] else float(row[name])
                for name in WINDOWS
            }
            out.append(IndicatorPoint(ts_ms=int(row["ts"]), **values))
    return out
