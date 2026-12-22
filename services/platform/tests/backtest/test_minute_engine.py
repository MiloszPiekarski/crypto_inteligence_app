"""Silnik zdarzeniowy na minutach (krok M2, decyzja M47; bramka G20b: scenariusze policzone
ręcznie, brak zaglądania w przyszłość)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    Bar,
    BookEvent,
    BookLevels,
    Context,
    Event,
    FundingEvent,
    MinuteEngine,
    Order,
    SqrtParams,
)
from goatcash.bot_core.api import FeeRate, FeeTable, Instrument, quantize_quote

D = Decimal
M = 60_000
T0 = 1_700_000_000_000 - 1_700_000_000_000 % M
BTC = Instrument("okx", "BTC-USDT", "perp")
FEES = FeeTable(
    [FeeRate("okx", "perp", D("0.0002"), D("0.0005"), "https://www.okx.com/fees", "2026-12-20")]
)
NO_IMPACT = {BTC: SqrtParams(D(0), D(0), D(10**12))}


def bar(i: int, o: str, h: str, low: str, c: str) -> Bar:
    return Bar.archived(BTC, T0 + i * M, D(o), D(h), D(low), D(c), D(1))


@dataclass
class Script:
    """Strategia z planem: po poznaniu świecy `i` składa zlecenia z listy."""

    plan: dict[int, list[Order]]
    seen: list[int] = field(default_factory=list[int])

    def on_event(self, event: Event, ctx: Context) -> None:
        if isinstance(event, Bar):
            i = (event.ts_ms - T0) // M
            self.seen.append(i)
            for order in self.plan.get(i, []):
                ctx.submit(order)


def engine(**kwargs: object) -> MinuteEngine:
    return MinuteEngine(FEES, sqrt_params=NO_IMPACT, **kwargs)  # type: ignore[arg-type]


def test_e01_market_fills_at_open_of_first_minute_after_activation() -> None:
    """Decyzja po poznaniu minuty 0 (T0 + 65 s) + 0,5 s: minuta 1 (start T0 + 60 s) już trwa,
    więc wypełnienie na otwarciu minuty 2."""
    bars = [bar(0, "100", "101", "99", "100"), bar(1, "100", "102", "99", "101")]
    bars += [bar(2, "105", "106", "104", "105")]
    res = engine().run(bars, Script({0: [Order(BTC, "buy", "market", D(2))]}))
    (f,) = res.fills
    assert (f.fill.ts_ms, f.fill.price, f.fill.qty) == (T0 + 2 * M, D(105), D(2))
    assert f.fill.fee == D("0.105")  # 210 × 0,05%
    assert res.equity[-1] == (T0 + 3 * M, D("-0.105"))  # zamknięcie 105 = wejście


def test_e02_take_profit_limit_is_maker() -> None:
    bars = [bar(i, "100", "100", "100", "100") for i in range(3)]
    bars += [bar(3, "100", "111", "100", "110")]
    plan = {
        0: [Order(BTC, "buy", "market", D(1))],
        1: [Order(BTC, "sell", "limit", D(1), D(110), oco="x")],
    }
    res = engine().run(bars, Script(plan))
    (trip,) = res.book.trips
    assert trip.gross_pnl == D(10)
    assert trip.fees == D("0.05") + D("0.022")  # taker 100 × 0,05%, maker 110 × 0,02%
    assert res.fills[-1].model == "limit"


def test_e03_stop_gap_fills_at_worse_open() -> None:
    bars = [bar(i, "100", "100", "100", "100") for i in range(3)]
    bars += [bar(3, "90", "91", "88", "89")]  # otwarcie pod stopem 95
    plan = {0: [Order(BTC, "buy", "market", D(1))], 1: [Order(BTC, "sell", "stop", D(1), D(95))]}
    res = engine().run(bars, Script(plan))
    assert res.fills[-1].fill.price == D(90)
    assert res.book.trips[0].gross_pnl == D(-10)


def test_e04_both_barriers_in_one_minute_means_stop() -> None:
    bars = [bar(i, "100", "100", "100", "100") for i in range(3)]
    bars += [bar(3, "100", "112", "94", "105")]
    plan = {
        0: [Order(BTC, "buy", "market", D(1))],
        1: [
            Order(BTC, "sell", "limit", D(1), D(110), oco="b", tag="tp"),
            Order(BTC, "sell", "stop", D(1), D(95), oco="b", tag="sl"),
        ],
    }
    res = engine().run(bars, Script(plan))
    assert [f.tag for f in res.fills[1:]] == ["sl"]
    assert res.book.trips[0].gross_pnl == D(-5)
    assert res.book.position(BTC).qty == 0  # take profit anulowany (OCO)


def test_e05_fresh_book_used_stale_book_ignored() -> None:
    levels = BookLevels(D(100), D(0), D(0), D("1000"), D(0), D("1000"))
    bars = [bar(i, "100", "100", "100", "100") for i in range(4)]
    book = BookEvent(BTC, levels, T0 + 65_000)
    res = engine().run([*bars, book], Script({0: [Order(BTC, "buy", "market", D(5))]}))
    f = res.fills[0]
    # 500 USDT z 1 000 w ±0,5%: do 0,0025, średnio 0,00125 → 100,125
    assert (f.model, f.fill.price) == ("book", D("100.125"))
    stale = BookEvent(BTC, levels, T0 - 10 * M)
    res = engine().run([*bars, stale], Script({0: [Order(BTC, "buy", "market", D(5))]}))
    assert res.fills[0].model == "sqrt"


def test_e06_partial_fill_beyond_book_depth() -> None:
    levels = BookLevels(D(100), D(0), D(0), D("1000"), D(0), D("2000"))
    bars = [bar(i, "100", "100", "100", "100") for i in range(4)]
    res = engine().run(
        [*bars, BookEvent(BTC, levels, T0 + 65_000)],
        Script({0: [Order(BTC, "buy", "market", D(30))]}),
    )
    assert res.fills[0].fill.qty == D(20)  # 2 000 z 3 000 USDT
    assert res.unfilled_qty == D(10)


def test_e07_crash_window_multiplies_slippage() -> None:
    params = {BTC: SqrtParams(D("0.001"), D(0), D(10**9))}
    bars = [bar(i, "100", "100", "100", "100") for i in range(4)]
    plan = {0: [Order(BTC, "buy", "market", D(1))]}
    calm = MinuteEngine(FEES, sqrt_params=params).run(bars, Script(plan))
    crash = MinuteEngine(FEES, sqrt_params=params, crash_windows=[(T0, T0 + 10 * M)]).run(
        bars, Script(plan)
    )
    assert calm.fills[0].fill.price == D("100.1")
    assert crash.fills[0].fill.price == D(101)


def test_e08_funding_settles_on_open_perp_position() -> None:
    bars = [bar(i, "100", "100", "100", "100") for i in range(4)]
    funding = FundingEvent(BTC, T0 + 3 * M + 30_000, D("0.0001"), D(100))
    res = engine().run([*bars, funding], Script({0: [Order(BTC, "sell", "market", D(10))]}))
    assert res.book.position(BTC).funding == D("0.1")  # short dostaje 10 × 100 × 0,0001


def test_e09_latency_pushes_fill_to_later_minute() -> None:
    bars = [bar(i, str(100 + i), str(100 + i), str(100 + i), str(100 + i)) for i in range(5)]
    res = engine(latency_ms=70_000).run(bars, Script({0: [Order(BTC, "buy", "market", D(1))]}))
    # decyzja T0 + 65 s, aktywacja T0 + 135 s → pierwsza minuta od T0 + 180 s (nr 3)
    assert res.fills[0].fill.price == D(103)


def test_e10_validation() -> None:
    with pytest.raises(ValueError, match="opóźnienie"):
        MinuteEngine(FEES, latency_ms=-1)
    eng = engine()
    with pytest.raises(ValueError, match="ilość"):
        eng.submit(Order(BTC, "buy", "market", D(0)))
    with pytest.raises(ValueError, match="ceny"):
        eng.submit(Order(BTC, "buy", "limit", D(1)))
    bare = MinuteEngine(FEES)
    bars = [bar(i, "100", "100", "100", "100") for i in range(3)]
    with pytest.raises(KeyError, match="parametrów"):
        bare.run(bars, Script({0: [Order(BTC, "buy", "market", D(1))]}))


def test_e11_strategy_sees_events_in_known_order() -> None:
    late = Bar(BTC, T0, D(1), D(1), D(1), D(1), D(1), T0 + 10 * M)  # poznana późno
    early = Bar(BTC, T0 + M, D(1), D(1), D(1), D(1), D(1), T0 + 2 * M)
    script = Script({})
    engine().run([late, early], script)
    assert script.seen == [1, 0]


prices = st.lists(st.integers(90, 110), min_size=8, max_size=8)


@settings(max_examples=100, deadline=None)
@given(head=prices, tail_a=prices, tail_b=prices, cut=st.integers(2, 7))
def test_no_look_ahead_future_bars_do_not_change_past(
    head: list[int], tail_a: list[int], tail_b: list[int], cut: int
) -> None:
    """Strategia momentum na znanych świecach: wypełnienia przed minutą `cut` są te same bez
    względu na przyszłe ceny (ta sama historia, dwie różne przyszłości)."""

    class Momentum:
        def on_event(self, event: Event, ctx: Context) -> None:
            if not isinstance(event, Bar):
                return
            history = ctx.bars(BTC)
            if len(history) >= 2 and ctx.position(BTC) == 0 and not ctx.open_orders():
                side = "buy" if history[-1].close > history[-2].close else "sell"
                ctx.submit(Order(BTC, side, "market", D(1)))

    def run(tail: list[int]) -> list[tuple[int, Decimal]]:
        closes = head[:cut] + tail[cut:]
        bars = [bar(i, str(c), str(c + 1), str(c - 1), str(c)) for i, c in enumerate(closes)]
        res = engine().run(bars, Momentum())
        return [(f.fill.ts_ms, f.fill.price) for f in res.fills if f.fill.ts_ms < T0 + cut * M]

    assert run(tail_a) == run(tail_b)


@settings(max_examples=150, deadline=None)
@given(
    closes=st.lists(st.integers(90, 110), min_size=6, max_size=30),
    plan=st.lists(st.tuples(st.integers(0, 29), st.booleans(), st.integers(1, 5)), max_size=8),
    latency=st.sampled_from([0, 500, 70_000]),
)
def test_random_market_orders_equal_independent_recompute(
    closes: list[int], plan: list[tuple[int, bool, int]], latency: int
) -> None:
    """Losowe zlecenia market (bez kosztów): każde wypełnia się po otwarciu pierwszej minuty
    zaczynającej się nie wcześniej niż decyzja + opóźnienie; kapitał na końcu = niezależne
    przeliczenie z przepływów gotówki i ostatniego zamknięcia."""
    bars = [bar(i, str(c), str(c + 2), str(c - 2), str(c + 1)) for i, c in enumerate(closes)]
    orders: dict[int, list[Order]] = {}
    for i, buy, q in plan:
        if i < len(bars):
            orders.setdefault(i, []).append(Order(BTC, "buy" if buy else "sell", "market", D(q)))
    zero = FeeTable([FeeRate("okx", "perp", D(0), D(0), "https://www.okx.com/fees", "2026-12-20")])
    res = MinuteEngine(zero, sqrt_params=NO_IMPACT, latency_ms=latency).run(bars, Script(orders))
    cash, pos = D(0), D(0)
    expected_fills: list[tuple[int, Decimal, Decimal]] = []
    for i in sorted(orders):
        active = bars[i].known_at_ms + latency
        nxt = next((b for b in bars if b.ts_ms >= active), None)
        for o in orders[i]:
            if nxt is None:
                continue
            sign = 1 if o.side == "buy" else -1
            cash -= sign * o.qty * nxt.open
            pos += sign * o.qty
            expected_fills.append((nxt.ts_ms, nxt.open, o.qty))
    got = sorted((f.fill.ts_ms, f.fill.price, f.fill.qty) for f in res.fills)
    assert got == sorted(expected_fills)
    last_close = bars[-1].close
    # częściowe zamknięcie dzieli koszt bazowy księgi (28 cyfr): błąd < 1e-20, grosze równe
    want = cash + pos * last_close
    assert abs(res.equity[-1][1] - want) < D("1e-20")
    assert quantize_quote(res.equity[-1][1]) == quantize_quote(want)
