"""Pomysł na koncie papierowym (BA7): zlecenia konta godzina po godzinie = zlecenia backtestu."""

from __future__ import annotations

import math
import random
from dataclasses import replace

import pytest

from goatcash.backtest.api import (
    TEMPLATES,
    AssessmentPoint,
    AssessmentThreshold,
    BuyAndHold,
    Costs,
    EmaCross,
    Exits,
    FixedFraction,
    InMemoryAssessmentSource,
    Limits,
    Rebalance,
    Rsi,
    run_backtest,
)
from goatcash.brain._impl.idea import Idea, IdeaError, PaperAccount, check, orders_of, paper_account
from goatcash.features.api import InMemoryRefSource, Pair, RefBar

H = 3_600_000
T0 = 1_735_689_600_000  # 1.01.2025
PAIR = Pair("BTC", "USDT")
WARMUP, HOURS = 760, 260
START, END = T0 + WARMUP * H, T0 + (WARMUP + HOURS) * H


def candles(seed: int, n: int = WARMUP + HOURS, drift: float = 0.0) -> list[RefBar]:
    """Bardzo zmienny rynek z lukami na otwarciu, żeby trafiać w SL, TP i trailing stop."""
    rnd = random.Random(seed)
    out: list[RefBar] = []
    price = 100.0
    for i in range(n):
        o = price * math.exp(rnd.gauss(0, 0.015))
        price = o * math.exp(rnd.gauss(drift, 0.02))
        hi = max(o, price) * math.exp(abs(rnd.gauss(0, 0.01)))
        lo = min(o, price) * math.exp(-abs(rnd.gauss(0, 0.01)))
        out.append(RefBar(T0 + i * H, o, hi, lo, price, 1.0, T0 + (i + 1) * H))
    return out


def scores(seed: int) -> InMemoryAssessmentSource:
    rnd = random.Random(seed)
    points = [
        AssessmentPoint(
            T0 + i * H, T0 + i * H + rnd.choice((60_000, H + 1)), rnd.uniform(0.4, 0.65)
        )
        for i in range(WARMUP + HOURS)
    ]
    return InMemoryAssessmentSource({PAIR: points})


def account(
    idea: Idea, bars: list[RefBar], k: int, points: InMemoryAssessmentSource
) -> PaperAccount:
    """Konto w chwili otwarcia godziny `k`: źródło ma tylko świece już zamknięte."""
    return paper_account(
        idea,
        InMemoryRefSource({PAIR: bars[:k]}),
        started_ms=START,
        hour_ms=bars[k].ts_ms,
        open_price=bars[k].open,
        assessments=points,
    )


IDEAS = {
    **{
        t.id: Idea(PAIR, t.strategy, t.exits, t.sizing, t.limits)
        for t in TEMPLATES
        if not isinstance(t.strategy, Rebalance)
    },
    "ema-obie-strony-sl-tp": Idea(
        PAIR,
        EmaCross(fast=3, slow=8, direction="long_short"),
        Exits(stop_loss=0.03, take_profit=0.04, trailing_stop=0.03),
        FixedFraction(fraction=0.7),
    ),
    "krotka-czas-wylacznik": Idea(
        PAIR,
        Rsi(period=5, oversold=40, overbought=60, direction="long_short"),
        Exits(max_hold_hours=5, trailing_stop=0.02),
        limits=Limits(max_drawdown_stop=0.1),
    ),
    "ocena-z-tp": Idea(PAIR, AssessmentThreshold(), Exits(take_profit=0.02, stop_loss=0.02)),
}


@pytest.mark.parametrize("name", sorted(IDEAS))
@pytest.mark.parametrize("seed", [1, 2])
def test_hour_by_hour_the_account_makes_the_backtest_orders(name: str, seed: int) -> None:
    """Zlecenia raz pokazane nie zmieniają się ani nie znikają, a na końcu są te same co
    w backteście z panelu. Zlecenie z decyzji jest widoczne już w godzinie decyzji."""
    idea, bars, points = IDEAS[name], candles(seed), scores(seed)
    full = run_backtest(
        InMemoryRefSource({PAIR: bars}),
        PAIR,
        start_ms=START,
        end_ms=END,
        strategy=idea.strategy,
        assessments=points,
        exits=idea.exits,
        sizing=idea.sizing,
        limits=idea.limits,
    ).run
    expected = orders_of(full)
    for k in range(WARMUP, WARMUP + HOURS):
        got = account(idea, bars, k, points)
        now = bars[k].ts_ms
        intrabar = {"stop_loss", "take_profit", "trailing_stop", "liquidation"}
        assert got.orders == tuple(
            o for o in expected if o.ts_ms < now or (o.ts_ms == now and o.reason not in intrabar)
        )
    assert expected


def test_the_ideas_exercise_every_kind_of_exit() -> None:
    reasons: set[str] = set()
    for idea in IDEAS.values():
        for seed in (1, 2):
            run = idea.run(
                InMemoryRefSource({PAIR: candles(seed)}), START, END, assessments=scores(seed)
            )
            reasons |= {o.reason for o in orders_of(run)}
    assert reasons >= {"entry", "signal", "stop_loss", "take_profit", "trailing_stop", "time_limit"}
    assert "drawdown_stop" in reasons


def test_position_and_equity_by_hand() -> None:
    bars = [replace(b, open=100.0, high=100.0, low=100.0, close=100.0) for b in candles(1)]
    k = WARMUP + 3
    bars[k] = replace(bars[k], open=110.0)
    idea = Idea(PAIR, BuyAndHold(), costs=Costs(taker_fee=0.001, slippage=0.0), capital=1_001.0)
    got = account(idea, bars, k, scores(1))
    assert got.position == pytest.approx(10.0)  # 1001 = 10 sztuk po 100 i prowizja 1
    assert got.equity == pytest.approx(1_100 * 0.999)
    quantity = 1_001 / (100 * 1.002)
    assert got.equity_double_costs == pytest.approx(quantity * 110 * 0.998)
    (order,) = got.orders
    assert (order.ts_ms, order.action, order.price) == (START, "buy", 100.0)


def test_the_open_hour_is_only_its_opening_price() -> None:
    """Trwająca godzina, choćby była już częściowo w źródle, nie zdradza dołka ani zamknięcia."""
    idea = IDEAS["ema-obie-strony-sl-tp"]
    bars, points = candles(1), scores(1)
    for k in range(WARMUP, WARMUP + HOURS, 7):
        early = paper_account(
            idea,
            InMemoryRefSource({PAIR: bars}),
            started_ms=START,
            hour_ms=bars[k].ts_ms,
            open_price=bars[k].open,
            assessments=points,
        )
        assert early == account(idea, bars, k, points)
    flat = [replace(b, open=100.0, high=100.0, low=100.0, close=100.0) for b in bars]
    stop = Idea(PAIR, BuyAndHold(), Exits(stop_loss=0.03), costs=Costs(taker_fee=0, slippage=0))
    assert account(stop, flat, WARMUP + 3, points).equity == pytest.approx(10_000)


def test_short_position_is_negative() -> None:
    idea = IDEAS["ema-obie-strony-sl-tp"]
    bars, points = candles(1), scores(1)
    seen = {
        (got.orders[-1].action, got.position < 0)
        for k in range(WARMUP, WARMUP + HOURS)
        if (got := account(idea, bars, k, points)).position
    }
    assert seen == {("buy", False), ("sell", True)}


def test_account_waits_for_the_previous_hour() -> None:
    """Bez świecy poprzedniej godziny decyzja byłaby inna niż w backteście."""
    bars = candles(1)
    idea = IDEAS["przeciecie-ema"]
    k = WARMUP + 5
    for closed in (bars[: k - 1], []):
        with pytest.raises(IdeaError, match="nie jest jeszcze zapisana"):
            paper_account(
                idea,
                InMemoryRefSource({PAIR: closed}),
                started_ms=START,
                hour_ms=bars[k].ts_ms,
                open_price=bars[k].open,
            )
    with pytest.raises(IdeaError, match="jeszcze nie działa"):
        account(idea, bars, WARMUP - 1, scores(1))


def flat_then(change: float) -> InMemoryRefSource:
    """Rynek stoi, w ostatniej godzinie zmienia się o `change`."""
    bars = [replace(b, open=100.0, high=100.0, low=100.0, close=100.0) for b in candles(1)]
    last = 100.0 * (1 + change)
    bars[-1] = replace(bars[-1], high=max(100.0, last), low=min(100.0, last), close=last)
    return InMemoryRefSource({PAIR: bars})


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        (0.01, None),
        (0.005, "zysk znika przy podwojonych kosztach"),
        (0.0, "strategia straciła w backteście"),
    ],
)
def test_only_ideas_that_survive_double_costs_get_an_account(
    change: float, refusal: str | None
) -> None:
    """Koszt wejścia i wyjścia: 0,3%, podwojony 0,6%."""
    idea = Idea(PAIR, BuyAndHold(), costs=Costs(taker_fee=0.001, slippage=0.0005))
    got = check(idea, flat_then(change), START, END)
    assert got.refusal == refusal
    assert got.doubled.final_capital < got.normal.final_capital


def test_idea_without_trades_is_refused() -> None:
    idea = Idea(PAIR, EmaCross())
    assert check(idea, flat_then(0.0), START, END).refusal == (
        "w backteście nie było ani jednej transakcji"
    )


def test_double_costs_may_exceed_the_panel_limit() -> None:
    idea = Idea(PAIR, BuyAndHold(), costs=Costs(taker_fee=0.01, slippage=0.01))
    got = check(idea, flat_then(0.0), START, END)
    assert got.doubled.final_capital == pytest.approx(10_000 * (0.98 / 1.02) ** 2)


def test_rebalance_is_refused() -> None:
    with pytest.raises(IdeaError, match="rebalans"):
        Idea(PAIR, Rebalance())
