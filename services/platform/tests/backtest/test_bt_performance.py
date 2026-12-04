"""G11p: 1 aktywo, świece 1 h, 3 lata ≤ 10 s (każda z 3 strategii referencyjnych i strategia
oceny E9 z oceną co godzinę), razem z wczytaniem przez `MarketView` i porównaniem
z kup-i-trzymaj. Czas mierzony zegarem ściennym; wynik wypisany do logu bramki."""

from __future__ import annotations

import time

import pytest
from bt_helpers import PAIR, T0, H, random_bars, source

from goatcash.backtest.api import (
    AssessmentPoint,
    AssessmentThreshold,
    BuyAndHold,
    EmaCross,
    InMemoryAssessmentSource,
    StrategyConfig,
    run_backtest,
)

LIMIT_S = 10.0
YEARS3 = 3 * 365 * 24 + 24  # 3 lata z dniem przestępnym (2024): 26 304 świece
HIST = 24 * 30
BARS = random_bars(42, HIST + YEARS3, vol=0.01)
START = T0 + HIST * H
END = START + YEARS3 * H
POINTS = InMemoryAssessmentSource(
    {
        PAIR: [
            AssessmentPoint(
                START + i * H, START + i * H + 300_000, 0.5 + 0.1 * ((i // 50) % 2 - 0.4)
            )
            for i in range(YEARS3)
        ]
    }
)


@pytest.mark.parametrize(
    "cfg",
    [
        BuyAndHold(),
        EmaCross(),
        EmaCross(stop_loss=0.03, take_profit=0.06),
        AssessmentThreshold(),
    ],
    ids=["buy_and_hold", "ema_cross", "ema_cross_sl_tp", "assessment_threshold"],
)
def test_three_years_within_limit(cfg: StrategyConfig) -> None:
    t = time.perf_counter()
    res = run_backtest(
        source(BARS), PAIR, start_ms=START, end_ms=END, strategy=cfg, assessments=POINTS
    )
    elapsed = time.perf_counter() - t
    print(f"{cfg.type}: {res.bars} świec, {len(res.run.trades)} transakcji, {elapsed:.2f} s")
    assert res.bars == YEARS3
    assert res.missing_bars == 0
    assert elapsed <= LIMIT_S
