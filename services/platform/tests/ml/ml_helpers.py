"""Wspólne narzędzia testów ml (E8, G8p): syntetyczne świece z sygnałem i bez, konfiguracja.

Sygnał (G8p: „na danych z wbudowanym sygnałem AUC > 0,6”): zwroty godzinowe z momentum
24 h, r_t = β · (r_{t−1} + … + r_{t−24}) / 24 + σ ε_t. Przyszły zwrot 24 h zależy wtedy od
zwrotu z ostatnich 24 h, który model widzi jako cechę `ret_log_24h` z `fs-1p` (i pośrednio
w EMA, MACD, RSI). Szum: ten sam generator z β = 0 (błądzenie losowe).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from goatcash.features.api import InMemoryRefSource, Pair, RefBar
from goatcash.marketdata.api import HOUR_MS
from goatcash.ml.api import GRID, SplitConfig, TrainConfig

H = HOUR_MS
DAY = 24 * H
T0 = 1_672_531_200_000  # 2023-01-01T00:00:00Z
BTC = Pair("BTC", "USDT")
ETH = Pair("ETH", "USDT")
SOL = Pair("SOL", "USDT")
PAIRS: tuple[Pair, ...] = (BTC, ETH, SOL)

# Lekka konfiguracja testów: krótsze okna, 2 kombinacje siatki, mniej drzew.
SMALL_SPLIT = SplitConfig(holdout_days=60, min_train_days=120, val_days=60)
SMALL = TrainConfig(split=SMALL_SPLIT, grid=GRID[:2], threads=2, rounds=60)


def momentum_bars(  # noqa: PLR0913 (parametry serii testowej)
    hours: int,
    *,
    seed: int,
    beta: float,
    sigma: float = 0.01,
    start_ms: int = T0,
    price: float = 100.0,
) -> list[RefBar]:
    rng = np.random.default_rng(seed)
    eps = rng.standard_normal(hours)
    r = np.zeros(hours)
    window = 0.0
    for t in range(hours):
        r[t] = beta * window / 24 + sigma * eps[t]
        window += r[t] - (r[t - 24] if t >= 24 else 0.0)
    wick = np.abs(rng.standard_normal((hours, 2))) * sigma / 3
    volume = rng.uniform(10, 1000, hours)
    bars: list[RefBar] = []
    close = price
    for t in range(hours):
        open_ = close
        close = open_ * math.exp(float(r[t]))
        ts = start_ms + t * H
        bars.append(
            RefBar(
                ts_ms=ts,
                open=open_,
                high=max(open_, close) * (1 + float(wick[t, 0])),
                low=min(open_, close) * (1 - float(wick[t, 1])),
                close=close,
                volume=float(volume[t]),
                ingested_at_ms=ts + H + 60_000,
            )
        )
    return bars


def synthetic_source(
    *, days: int, beta: float, seed: int = 0, pairs: Sequence[Pair] = PAIRS
) -> InMemoryRefSource:
    return InMemoryRefSource(
        {
            pair: momentum_bars(days * 24, seed=seed * 100 + k, beta=beta)
            for k, pair in enumerate(pairs)
        }
    )


def until(days: int) -> int:
    return T0 + days * DAY
