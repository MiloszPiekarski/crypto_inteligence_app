"""Konfiguracja backtestu jako walidowany JSON (podzbiór DSL, bez kodu użytkownika) i granice
wejścia silnika."""

from __future__ import annotations

import pytest
from bt_helpers import PAIR, T0, H, random_bars, source
from pydantic import TypeAdapter, ValidationError

from goatcash.backtest.api import (
    BacktestTimeoutError,
    BuyAndHold,
    Costs,
    EmaCross,
    NoDataError,
    StrategyConfig,
    run_backtest,
)

ADAPTER: TypeAdapter[StrategyConfig] = TypeAdapter(StrategyConfig)


@pytest.mark.parametrize(
    "body",
    [
        {"type": "ema_cross", "fast": 26, "slow": 12},
        {"type": "ema_cross", "fast": 12, "slow": 12},
        {"type": "ema_cross", "fast": 1},
        {"type": "ema_cross", "stop_loss": 0},
        {"type": "ema_cross", "stop_loss": 1.0},
        {"type": "ema_cross", "take_profit": -0.1},
        {"type": "ema_cross", "fast": "12"},
        {"type": "ema_cross", "fast": 12.5},
        {"type": "ema_cross", "fast": True},
        {"type": "ema_cross", "slow": None},
        {"type": "ema_cross", "fast": 1.0},
        {"type": "ema_cross", "code": "import os"},
        {"type": "buy_and_hold", "stop_loss": 0.05},
        {"type": "assessment_threshold", "enter_above": 0.4, "exit_below": 0.5},
        {"type": "macd"},
        {"type": "rsi", "oversold": 70, "overbought": 30},
        {"type": "rsi", "period": 1},
        {"type": "rsi", "direction": "both"},
        {"type": "rebalance", "weight": 0},
        {"type": "rebalance", "weight": 1.5},
        {"type": "rebalance", "every_hours": 0},
        {"type": "rebalance", "band": 1},
        {"type": "python", "source": "print(1)"},
        {},
        {"fast": 12},
    ],
)
def test_invalid_configs_rejected(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ADAPTER.validate_python(body)


def test_json_nan_and_infinity_rejected() -> None:
    for text in (
        '{"type":"ema_cross","stop_loss":NaN}',
        '{"type":"ema_cross","take_profit":Infinity}',
    ):
        with pytest.raises(ValidationError):
            ADAPTER.validate_json(text)
    with pytest.raises(ValidationError):
        Costs.model_validate_json('{"taker_fee": NaN}')
    with pytest.raises(ValidationError):
        Costs(taker_fee=0.02)
    with pytest.raises(ValidationError):
        Costs.model_validate({"taker_fee": 0.001, "maker_fee": 0.0})


def test_valid_configs_and_defaults() -> None:
    cfg = ADAPTER.validate_json('{"type":"ema_cross","stop_loss":0.05,"take_profit":0.1}')
    assert cfg == EmaCross(fast=12, slow=26, stop_loss=0.05, take_profit=0.1)
    assert ADAPTER.validate_python({"type": "buy_and_hold"}) == BuyAndHold()
    whole = ADAPTER.validate_json('{"type":"ema_cross","fast":12.0,"slow":26.0}')
    assert whole == EmaCross()
    assert isinstance(whole, EmaCross)
    assert type(whole.fast) is int
    assert Costs() == Costs(taker_fee=0.001, slippage=0.0005)
    schema = ADAPTER.json_schema()
    assert set(schema["discriminator"]["mapping"]) == {
        "buy_and_hold",
        "ema_cross",
        "assessment_threshold",
        "rsi",
        "rebalance",
    }
    # `type` wybiera strategię, więc schemat go wymaga (choć w Pythonie ma wartość domyślną);
    # bez tego OpenAPI dopuszcza ciało, które walidacja odrzuca (znalazł to Schemathesis)
    for name in ("BuyAndHold", "EmaCross", "AssessmentThreshold"):
        assert schema["$defs"][name]["required"] == ["type"]
    with pytest.raises(ValidationError):
        ADAPTER.validate_python({"enter_above": 0.55, "exit_below": 0.5})


BARS = random_bars(1, 24 * 10)


def test_engine_rejects_bad_ranges() -> None:
    src = source(BARS)
    with pytest.raises(ValueError, match="pełnymi godzinami"):
        run_backtest(src, PAIR, start_ms=T0 + 1, end_ms=T0 + 5 * H, strategy=BuyAndHold())
    with pytest.raises(ValueError, match="po początku"):
        run_backtest(src, PAIR, start_ms=T0 + 5 * H, end_ms=T0 + 5 * H, strategy=BuyAndHold())
    with pytest.raises(ValueError, match="dodatni"):
        run_backtest(
            src, PAIR, start_ms=T0, end_ms=T0 + 5 * H, strategy=BuyAndHold(), initial_capital=0
        )
    with pytest.raises(NoDataError):
        run_backtest(
            src, PAIR, start_ms=T0 + 100 * 24 * H, end_ms=T0 + 101 * 24 * H, strategy=BuyAndHold()
        )


def test_engine_deadline() -> None:
    """Limit czasu: zegar po terminie → `BacktestTimeoutError` (sprawdzany co 512 świec)."""
    ticks = iter(range(1000))
    with pytest.raises(BacktestTimeoutError):
        run_backtest(
            source(BARS),
            PAIR,
            start_ms=T0,
            end_ms=T0 + 24 * 10 * H,
            strategy=BuyAndHold(),
            deadline=0.5,
            clock=lambda: float(next(ticks)),
        )
    res = run_backtest(
        source(BARS),
        PAIR,
        start_ms=T0,
        end_ms=T0 + 24 * 10 * H,
        strategy=BuyAndHold(),
        deadline=1e9,
    )
    assert res.bars == 240


def test_gaps_counted() -> None:
    bars = random_bars(2, 48, gaps=(10, 11, 30))
    res = run_backtest(
        source(bars), PAIR, start_ms=T0, end_ms=T0 + 48 * H, strategy=EmaCross(fast=2, slow=3)
    )
    assert (res.bars, res.missing_bars) == (45, 3)
    assert len(res.run.equity) == 46
