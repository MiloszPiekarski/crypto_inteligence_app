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
    PaperAccount,
    PaperError,
    PaperIdea,
    Rebalance,
    Rsi,
    orders_of,
    paper_account,
    paper_check,
    run_backtest,
)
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
    idea: PaperIdea, bars: list[RefBar], k: int, points: InMemoryAssessmentSource
) -> PaperAccount:
    """Konto w trakcie godziny `k`: źródło ma tylko świece już zamknięte."""
    return paper_account(
        idea,
        InMemoryRefSource({PAIR: bars[:k]}),
        started_ms=START,
        now_ms=bars[k].ts_ms + 300_000,
        assessments=points,
    )


IDEAS = {
    **{
        t.id: PaperIdea(PAIR, t.strategy, t.exits, t.sizing, t.limits)
        for t in TEMPLATES
        if not isinstance(t.strategy, Rebalance)
    },
    "ema-obie-strony-sl-tp": PaperIdea(
        PAIR,
        EmaCross(fast=3, slow=8, direction="long_short"),
        Exits(stop_loss=0.03, take_profit=0.04, trailing_stop=0.03),
        FixedFraction(fraction=0.7),
    ),
    "krotka-czas-wylacznik": PaperIdea(
        PAIR,
        Rsi(period=5, oversold=40, overbought=60, direction="long_short"),
        Exits(max_hold_hours=5, trailing_stop=0.02),
        limits=Limits(max_drawdown_stop=0.1),
    ),
    "ocena-z-tp": PaperIdea(PAIR, AssessmentThreshold(), Exits(take_profit=0.02, stop_loss=0.02)),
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
    intrabar = {"stop_loss", "take_profit", "trailing_stop", "liquidation"}
    for k in range(WARMUP, WARMUP + HOURS):
        got = account(idea, bars, k, points)
        now = bars[k].ts_ms
        assert got.until_ms == now
        assert got.orders == tuple(o for o in expected if o.ts_ms < now)
        assert [(o.action, o.opens, o.reason) for o in got.pending] == [
            (o.action, o.opens, o.reason)
            for o in expected
            if o.ts_ms == now and o.reason not in intrabar
        ]
        assert (got.run is None) == (k == WARMUP)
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
    bars[k - 1] = replace(bars[k - 1], high=110.0, close=110.0)
    idea = PaperIdea(
        PAIR, BuyAndHold(), costs=Costs(taker_fee=0.001, slippage=0.0), capital=1_001.0
    )
    got = account(idea, bars, k, scores(1))
    assert got.position == pytest.approx(10.0)  # 1001 = 10 sztuk po 100 i prowizja 1
    assert got.equity == pytest.approx(1_100 * 0.999)
    assert got.equity_double_costs == pytest.approx(
        # poślizg 0 z panelu nie zeruje próby: podwajany jest wtedy domyślny 0,05%
        1_001 / (100 * 1.001 * 1.002) * 110 * 0.999 * 0.998
    )
    (order,) = got.orders
    assert (order.ts_ms, order.action, order.price) == (START, "buy", 100.0)
    assert not got.pending


def test_new_account_has_only_a_pending_order() -> None:
    idea = PaperIdea(PAIR, BuyAndHold())
    got = account(idea, candles(1), WARMUP, scores(1))
    assert (got.orders, got.position, got.run) == ((), 0.0, None)
    assert got.equity == got.equity_double_costs == idea.capital
    assert [(o.ts_ms, o.action) for o in got.pending] == [(START, "buy")]
    early = account(idea, candles(1), WARMUP - 1, scores(1))
    assert (early.orders, early.pending, early.until_ms) == ((), (), START)
    empty = paper_account(idea, InMemoryRefSource({}), started_ms=START, now_ms=START + 1)
    assert (empty.orders, empty.pending) == ((), ())


def test_late_candle_leaves_the_account_at_the_last_stored_hour() -> None:
    """Bez świecy poprzedniej godziny decyzja byłaby inna niż w backteście, więc konto jej nie
    pokazuje, a zleceń z zamkniętych godzin nie zmienia."""
    idea, bars, points = IDEAS["ema-obie-strony-sl-tp"], candles(1), scores(1)
    for k in range(WARMUP + 2, WARMUP + HOURS):
        late = paper_account(
            idea,
            InMemoryRefSource({PAIR: bars[: k - 1]}),
            started_ms=START,
            now_ms=bars[k].ts_ms,
            assessments=points,
        )
        assert late == replace(account(idea, bars, k - 1, points), pending=())


def test_pending_order_ignores_a_candle_that_is_still_open() -> None:
    idea, bars, points = IDEAS["ema-obie-strony-sl-tp"], candles(1), scores(1)
    for k in range(WARMUP + 1, WARMUP + HOURS, 7):
        full = InMemoryRefSource({PAIR: bars})
        now = bars[k].ts_ms + H - 1
        got = paper_account(idea, full, started_ms=START, now_ms=now, assessments=points)
        assert got == account(idea, bars, k, points)


def test_short_position_is_negative() -> None:
    idea = IDEAS["ema-obie-strony-sl-tp"]
    bars, points = candles(1), scores(1)
    seen = {
        (got.orders[-1].action, got.position < 0)
        for k in range(WARMUP, WARMUP + HOURS)
        if (got := account(idea, bars, k, points)).position
    }
    assert seen == {("buy", False), ("sell", True)}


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
    idea = PaperIdea(PAIR, BuyAndHold(), costs=Costs(taker_fee=0.001, slippage=0.0005))
    got = paper_check(idea, flat_then(change), START, END)
    assert got.refusal == refusal
    assert got.doubled.final_capital < got.normal.final_capital


def test_idea_without_trades_is_refused() -> None:
    idea = PaperIdea(PAIR, EmaCross())
    assert paper_check(idea, flat_then(0.0), START, END).refusal == (
        "w backteście nie było ani jednej transakcji"
    )


def test_double_costs_may_exceed_the_panel_limit() -> None:
    idea = PaperIdea(PAIR, BuyAndHold(), costs=Costs(taker_fee=0.01, slippage=0.01))
    got = paper_check(idea, flat_then(0.0), START, END)
    assert got.doubled.final_capital == pytest.approx(10_000 * (0.98 / 1.02) ** 2)


def test_rebalance_is_refused() -> None:
    with pytest.raises(PaperError, match="rebalans"):
        PaperIdea(PAIR, Rebalance())
