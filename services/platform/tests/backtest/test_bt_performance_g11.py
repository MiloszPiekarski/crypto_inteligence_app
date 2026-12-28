"""G11: 1 aktywo, świece 1 h, 5 lat ≤ 10 s (tabela „Testy” karty E11, „Wydajność”) dla 5
strategii referencyjnych (kup i trzymaj, przecięcie EMA, RSI, stały SL/TP, rebalans co
godzinę) i strategii z wszystkimi blokami DSL; razem z wczytaniem przez `MarketView`,
porównaniem z kup-i-trzymaj, raportem per reżim i eksportem CSV. Czas zegarem ściennym,
wynik w logu bramki (pomiar do decyzji o trybie wektorowym, E11-6)."""

from __future__ import annotations

import time

import pytest
from bt_helpers import PAIR, T0, H, random_bars, source

from goatcash.backtest.api import (
    BuyAndHold,
    EmaCross,
    Exits,
    Limits,
    Rebalance,
    Rsi,
    StrategyConfig,
    VolatilityTarget,
    equity_csv,
    regime_report,
    run_backtest,
    trades_csv,
)

LIMIT_S = 10.0
YEARS5 = 5 * 365 * 24 + 24  # 5 lat z jednym dniem przestępnym: 43 824 świece
HIST = 24 * 60
BARS = random_bars(43, HIST + YEARS5, vol=0.01)
START = T0 + HIST * H
END = START + YEARS5 * H

CASES: list[tuple[str, StrategyConfig, dict[str, object]]] = [
    ("buy_and_hold", BuyAndHold(), {}),
    ("ema_cross", EmaCross(), {}),
    ("rsi", Rsi(), {}),
    ("fixed_sl_tp", BuyAndHold(), {"exits": Exits(stop_loss=0.05, take_profit=0.1)}),
    ("rebalance_1h", Rebalance(weight=0.5, every_hours=1), {}),
    (
        "rsi_all_blocks",
        Rsi(direction="long_short"),
        {
            "exits": Exits(stop_loss=0.03, trailing_stop=0.05, max_hold_hours=72),
            "sizing": VolatilityTarget(lookback=720),
            "limits": Limits(max_exposure=0.8, max_drawdown_stop=0.9),
        },
    ),
]


@pytest.mark.parametrize(("name", "cfg", "kw"), CASES, ids=[c[0] for c in CASES])
def test_five_years_within_limit(name: str, cfg: StrategyConfig, kw: dict[str, object]) -> None:
    t = time.perf_counter()
    res = run_backtest(
        source(BARS), PAIR, start_ms=START, end_ms=END, strategy=cfg,
        **kw,  # type: ignore[arg-type]
    )  # fmt: skip
    regimes = regime_report(res)
    trades_csv(res)
    equity_csv(res)
    elapsed = time.perf_counter() - t
    print(f"{name}: {res.bars} świec, {len(res.run.trades)} transakcji, {elapsed:.2f} s")
    assert res.bars == YEARS5
    assert res.missing_bars == 0
    assert sum(r.hours for r in regimes) == YEARS5
    assert elapsed <= LIMIT_S
