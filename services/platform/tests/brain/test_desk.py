"""Biurko papierowe: te same wypełnienia co w badaniach, wynik co do grosza (BA4)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from test_decision_engine import MIN, NOW, OPP, one
from test_labels_scanners import bars_of, random_rows

from goatcash.bot_core.api import GuardState
from goatcash.brain._impl import desk as desk_module
from goatcash.brain._impl.desk import Closed, Desk, Late, Minute, Rate, Trade, accept, advance
from goatcash.brain._impl.journal import canonical, encode
from goatcash.brain._impl.labels import Candidate, Exits, FundingRates, MinuteBars, label_r
from goatcash.brain._impl.results import by_strategy

D = Decimal
ETH = "ETH-USDT"
GUARD = GuardState.start(D(10_000), NOW)
Bars = list[tuple[float, float, float, float]]


def order(**kw: object) -> Desk:
    """Biurko z jednym zleceniem: 5 sztuk, limit 100, stop 95, cel 110."""
    opened = accept(Desk(D(10_000)), [one()])
    trade = replace(opened.trades[0], **{"next_ms": NOW, **kw})  # type: ignore[arg-type]
    return replace(opened, trades=(trade,))


def candle(  # noqa: PLR0913, PLR0917
    i: int, o: str, h: str, low: str, c: str, symbol: str = ETH
) -> Minute:
    return Minute(symbol, NOW + i * MIN, D(o), D(h), D(low), D(c))


def play(
    desk: Desk, *bars: Minute, rates: tuple[Rate, ...] = (), guard: GuardState = GUARD
) -> tuple[Desk, list[Closed]]:
    """Minuta po minucie, jak na żywo."""
    done: list[Closed] = []
    for bar in bars:
        now = bar.ts_ms + MIN
        known = tuple(r for r in rates if r.ts_ms <= now)
        desk, closed, _ = advance(desk, (bar,), known, guard, now)
        done += closed
    return desk, done


FILL = candle(0, "101", "102", "99", "100")


# --- ręcznie policzone --------------------------------------------------------------------


def test_target_by_hand() -> None:
    desk, (done,) = play(order(), FILL, candle(1, "100", "111", "100", "110"))
    # 5 × 10 − 5 × (100 × 0,0002 + 110 × 0,0002) = 50 − 0,21
    assert (done.end, done.price, done.costs, done.net) == ("target", 110, D("0.21"), D("49.79"))
    assert done.net_r == D("49.79") / 25
    assert (desk.cash, desk.trades, desk.equity()) == (D("10049.79"), (), D("10049.79"))


def test_stop_and_gap_by_hand() -> None:
    _, (done,) = play(order(), FILL, candle(1, "98", "99", "95", "97"))
    assert (done.end, done.price, done.net) == ("stop", 95, D(-25) - D("0.48"))
    _, (gap,) = play(order(), FILL, candle(1, "90", "99", "89", "97"))
    assert (gap.end, gap.price, gap.net) == ("stop", 90, D(-50) - D("0.46"))


def test_short_by_hand() -> None:
    short = order(direction="short", stop=D(105), first_stop=D(105), target=D(90))
    fill = candle(0, "99", "101", "98", "100")
    _, (done,) = play(short, fill, candle(1, "99", "100", "89", "91"))
    assert (done.end, done.net) == ("target", D(50) - 5 * (D("0.02") + D("0.018")))
    _, (lost,) = play(short, fill, candle(1, "107", "108", "100", "101"))
    assert (lost.end, lost.price, lost.net) == ("stop", 107, D(-35) - 5 * (D("0.02") + D("0.0856")))


def test_touch_is_not_a_fill_nor_a_target() -> None:
    desk, done = play(order(), candle(0, "101", "102", "100", "101"))
    assert (done, desk.trades[0].opened_ms, desk.equity()) == ([], None, 10_000)
    desk, done = play(order(), FILL, candle(1, "100", "110", "100", "109"))
    assert done == []
    assert desk.trades[0].opened_ms == NOW


def test_target_in_the_fill_minute_does_not_count_but_the_stop_does() -> None:
    desk, done = play(order(), candle(0, "101", "120", "99", "118"))
    assert (done, len(desk.trades)) == ([], 1)
    _, (stopped,) = play(order(), candle(0, "101", "120", "95", "118"))
    assert (stopped.end, stopped.price) == ("stop", 95)


def test_order_expires_after_its_window() -> None:
    quiet = [candle(i, "101", "102", "101", "101") for i in range(61)]
    desk, done = play(order(), *quiet[:60])
    assert (done, len(desk.trades)) == ([], 1)
    desk, (gone,) = play(order(), *quiet)
    assert (gone.end, gone.price, gone.net, desk.equity()) == ("expired", None, 0, 10_000)


def test_time_limit_counts_from_the_fill() -> None:
    late = [candle(0, "101", "102", "101", "101"), candle(1, "101", "102", "99", "101")]
    rest = [candle(i, "101", "102", "100", "102") for i in range(2, 6)]
    desk, done = play(order(max_minutes=3), *late, rest[0])
    assert (done, len(desk.trades)) == ([], 1)
    _, (done_,) = play(order(max_minutes=3), *late, *rest[:2])
    assert (done_.end, done_.at_ms, done_.price) == ("time", NOW + 3 * MIN, 102)
    _, (at_once,) = play(order(max_minutes=1), candle(0, "101", "102", "99", "101"))
    assert (at_once.end, at_once.price) == ("time", 101)


def test_funding_by_hand_and_paid_once() -> None:
    rates = (Rate(ETH, NOW, D("0.01")), Rate(ETH, NOW + MIN, D("0.001")))
    bars = [FILL, candle(1, "102", "103", "101", "102"), candle(2, "102", "103", "101", "102")]
    desk, _ = play(order(), *bars, rates=rates)
    # stawka z minuty wypełnienia się nie liczy, następna raz: 5 × 102 × 0,001
    assert desk.trades[0].funding == D("-0.51")
    short = order(direction="short", stop=D(105), first_stop=D(105), target=D(90))
    up = replace(bars[0], high=D(102))
    assert play(short, up, *bars[1:], rates=rates)[0].trades[0].funding == D("0.51")


HOUR = 60 * MIN


def _over_the_hour(*rates: Rate, close: bool) -> tuple[Desk, list[Closed]]:
    """Pozycja przez pełną godzinę: wypełnienie minutę przed, dwie minuty po."""
    start = order(next_ms=NOW + HOUR - MIN, valid_until_ms=NOW + 2 * HOUR)
    top = "111" if close else "103"
    bars = [candle(59, "101", "102", "99", "100"), candle(60, "102", "103", "101", "102")]
    return play(start, *bars, candle(61, "103", top, "101", "103"), rates=rates)


def test_funding_known_later_costs_the_same() -> None:
    """Recenzja U1: spóźniona stawka ginęła razem z zamkniętą transakcją."""
    rate = Rate(ETH, NOW + HOUR, D("0.01"))
    on_time, (done,) = _over_the_hour(rate, close=True)
    assert done.trade.funding == D("-5.1")  # 5 × 102 × 0,01
    assert on_time.owed == ()
    # jeszcze otwarta: liczy się otwarcie godziny rozliczenia (102), nie bieżącej minuty
    still, _ = _over_the_hour(close=False)
    desk, _ = play(still, candle(62, "104", "105", "103", "104"), rates=(rate,))
    assert desk.trades[0].funding == D("-5.1")
    # już zamknięta: korekta
    early, (gone,) = _over_the_hour(close=True)
    assert (gone.trade.funding, len(early.owed)) == (0, 1)
    settled, closed, late = advance(early, (), (rate,), GUARD, NOW + HOUR + 10 * MIN)
    assert (closed, late) == ((), (Late(1, NOW + HOUR, D("-5.1")),))
    assert (settled.cash, settled.owed) == (on_time.cash, ())
    # druga kopia tej samej stawki nic nie zmienia, a po 12 h przestajemy czekać
    assert advance(settled, (), (rate,), GUARD, NOW + HOUR + 11 * MIN)[0] == settled
    given_up = advance(early, (), (), GUARD, NOW + 13 * HOUR)[0]
    assert (given_up.owed, given_up.cash) == ((), early.cash)


def test_rates_out_of_order_are_all_paid() -> None:
    """Recenzja W6: późniejsza stawka, poznana wcześniej, kasowała wcześniejsze rozliczenie."""
    start = order(next_ms=NOW + HOUR - MIN, valid_until_ms=NOW + 2 * HOUR)
    bars = [candle(i, "101", "102", "99", "100") for i in range(59, 122)]
    first, second = Rate(ETH, NOW + HOUR, D("0.01")), Rate(ETH, NOW + 2 * HOUR, D("0.02"))
    desk, _ = play(start, *bars, rates=(second,))
    assert desk.trades[0].funding == D("-10.1")
    desk, _ = play(desk, candle(122, "100", "101", "99", "100"), rates=(first, second))
    assert desk.trades[0].funding == D("-15.15")
    # to samo po zamknięciu
    closed, (_,) = play(desk, candle(123, "100", "111", "99", "110"))
    assert closed.owed == ()
    early, (_,) = play(start, *bars, candle(122, "100", "111", "99", "110"))
    now = NOW + 2 * HOUR + 5 * MIN
    late, _, one = advance(early, (), (second,), GUARD, now)
    done, _, two = advance(late, (), (first, second), GUARD, now + MIN)
    assert [x.amount for x in (*one, *two)] == [D("-10.1"), D("-5.05")]
    assert done.owed == ()


def test_equity_is_what_closing_now_would_leave() -> None:
    desk, _ = play(order(), candle(0, "101", "102", "99", "102"))
    assert desk.equity() == D(10_000) + 10 - 5 * (D("0.02") + 102 * D("0.0008"))
    (seen,) = desk.positions()
    assert (seen.notional, seen.planned_risk) == (510, 25)


# --- strażnik -----------------------------------------------------------------------------


def test_stop_cancels_orders_and_keeps_positions_unless_told_to_close() -> None:
    desk, (gone,) = play(order().stopped(NOW, flatten=False), FILL)
    assert (gone.end, gone.net, desk.trades) == ("cancelled", 0, ())
    opened, _ = play(order(), FILL)
    after = candle(1, "101", "102", "99", "101")
    soft = opened.stopped(NOW + MIN, flatten=False)
    assert len(play(soft, after)[0].trades) == 1
    # drugie, ostrzejsze zatrzymanie działa od swojej chwili
    _, (closed,) = play(soft.stopped(NOW + MIN, flatten=True), after)
    assert (closed.end, closed.price) == ("flatten", 101)
    # minuta sprzed zatrzymania gra po staremu: nie znamy przyszłości
    assert len(play(opened.stopped(NOW + MIN + 1, flatten=True), after)[0].trades) == 1
    # zlecenie wypełnione w minucie zatrzymania: nie wiadomo, co było pierwsze, więc przepada
    _, (gone,) = play(order().stopped(NOW + 100, flatten=False), FILL)
    assert gone.end == "cancelled"
    # wypełnione minutę wcześniej już jest pozycją i zamyka je dopiero rozkaz zamknięcia
    hard = order().stopped(NOW + MIN, flatten=True)
    _, (closed,) = play(hard, FILL, after)
    assert (closed.end, closed.at_ms) == ("flatten", NOW + MIN)


def test_trade_without_candles_for_a_day_is_given_up() -> None:
    """Recenzja U4: coin zniknął z giełdy, a pozycja blokowałaby handel bez końca."""
    opened, _ = play(order(), FILL)
    last = NOW + MIN + 24 * 60 * MIN
    assert advance(opened, (), (), GUARD, last, (ETH,)) == (opened, (), ())
    assert advance(opened, (), (), GUARD, last + 1, ("X",)) == (opened, (), ())
    desk, (lost,), _ = advance(opened, (), (), GUARD, last + 1, (ETH,))
    assert (lost.end, lost.price, lost.at_ms) == ("gap", 100, NOW + MIN)
    assert (desk.trades, desk.cash) == ((), D(10_000) - 5 * (D("0.02") + D("0.08")))
    _, (never,), _ = advance(order(), (), (), GUARD, last, (ETH,))
    assert (never.end, never.price) == ("gap", None)


@pytest.mark.parametrize(
    ("kw", "close", "want"),
    [
        ({}, "104", D("99.5")),
        (
            {"direction": "short", "stop": D(105), "first_stop": D(105), "target": D(90)},
            "98",
            D("101.5"),
        ),
    ],
)
def test_anomaly_tightens_the_stop_once(kw: dict[str, object], close: str, want: Decimal) -> None:
    alarm = replace(GUARD, anomaly_until_ms=NOW + 60 * MIN)
    first = candle(0, "100", "104", "97", close)
    opened = order(**kw, opened_ms=NOW - MIN)
    desk, _ = play(opened, first, guard=alarm)
    assert (desk.trades[0].stop, desk.trades[0].first_stop) == (want, kw.get("stop", D(95)))
    again, _ = play(desk, candle(1, "100", "101", "99.9", "100"), guard=alarm)
    assert again.trades[0].stop == want
    calm = replace(GUARD, anomaly_until_ms=NOW)
    assert play(opened, first, guard=calm)[0].trades[0].stop == kw.get("stop", D(95))


# --- dane ---------------------------------------------------------------------------------


def test_missing_minutes_end_the_trade_as_unknown() -> None:
    _, (hole,) = play(order(), FILL, candle(3, "104", "105", "103", "104"))
    assert (hole.end, hole.price) == ("gap", 104)
    _, (never,) = play(order(), candle(2, "90", "91", "89", "90"))
    assert (never.end, never.price, never.net) == ("gap", None, 0)


def test_the_same_minute_twice_changes_nothing() -> None:
    desk, _ = play(order(), FILL)
    assert play(desk, FILL) == (desk, [])
    assert advance(desk, (), (), GUARD, NOW + MIN) == (desk, (), ())
    assert play(desk, replace(FILL, symbol="BTC-USDT")) == (desk, [])


def test_bad_data_is_refused() -> None:
    desk = order()
    with pytest.raises(ValueError, match="przyszłości"):
        advance(desk, (FILL,), (), GUARD, NOW + MIN - 1)
    with pytest.raises(ValueError, match="przyszłości"):
        advance(desk, (), (Rate(ETH, NOW + 1, D(0)),), GUARD, NOW)
    with pytest.raises(ValueError, match="dwie różne świece"):
        advance(desk, (FILL, replace(FILL, close=D("99.5"))), (), GUARD, NOW + MIN)
    with pytest.raises(ValueError, match="dwie różne stawki"):
        advance(desk, (), (Rate(ETH, NOW, D(0)), Rate(ETH, NOW, D(1))), GUARD, NOW + MIN)
    for prices in (
        ("0", "1", "0", "1"),
        ("5", "4", "3", "4"),
        ("5", "6", "5.5", "6"),
        ("NaN",) * 4,
    ):
        with pytest.raises(ValueError, match="świec"):
            candle(0, *prices)
    with pytest.raises(ValueError, match="świec"):
        replace(FILL, ts_ms=NOW + 1)


def test_only_accepted_cards_reach_the_desk() -> None:
    good, refused = one(), one(replace(OPP, quality=replace(OPP.quality, volume_24h_usd=D(1))))
    assert not refused.accepted
    desk = accept(Desk(D(1)), [refused, good, good])
    assert [t.number for t in desk.trades] == [1, 2]
    assert desk.next_number == 3


# --- wyjście na raty (BA-18) ----------------------------------------------------------------

# 5 sztuk po 100, stop 95, pierwszy cel 105 (2 sztuki), cel 110
RATES = {"scale_at": D(105), "scale_qty": D(2)}


def test_scaling_out_by_hand() -> None:
    """Pierwsza część: 2 × 5 = 10 zysku, koszty 2 × (100 + 105) × 0,0002 = 0,082. Zamknięcie
    104,5 daje stop 99,5; reszta 3 × −0,5 = −1,5, koszty 3 × (100 × 0,0002 + 99,5 × 0,0008)."""
    opened, _ = play(order(**RATES), FILL, candle(1, "101", "105", "100", "104"))
    assert opened.trades[0].qty == 5  # dotknięcie to jeszcze nie cel
    scaled, _ = play(opened, candle(2, "104", "105.01", "103", "104.5"))
    (trade,) = scaled.trades
    assert (trade.qty, trade.stop, trade.banked) == (3, D("99.5"), D("9.918"))
    assert (trade.position().planned_risk, trade.position().notional) == (15, D("313.5"))  # 3/5
    assert scaled.equity() == 10_000 + D("9.918") + D("13.5") - 3 * (D("0.02") + D("0.0836"))
    _, (done,) = play(scaled, candle(3, "101", "101", "99.5", "100"))
    costs = D("0.082") + 3 * (D("0.02") + D("0.0796"))
    assert (done.end, done.price, done.costs) == ("stop", D("99.5"), costs)
    assert done.net == 10 - D("1.5") - costs
    assert done.net_r == done.net / 25  # R z całej pozycji z karty


def test_trailing_stop_never_goes_back_and_starts_next_minute() -> None:
    desk, _ = play(
        order(**RATES),
        FILL,
        # w minucie pierwszego celu dołek 96 jest nad starym stopem: nowy działa od następnej
        candle(1, "101", "109", "96", "108"),
        candle(2, "108", "108", "104", "105"),
    )
    assert desk.trades[0].stop == 103
    desk, _ = play(desk, candle(3, "105", "109.5", "104", "109"))
    assert desk.trades[0].stop == 104


def test_both_targets_in_one_minute() -> None:
    _, (done,) = play(order(**RATES), FILL, candle(1, "101", "111", "100", "110"))
    assert (done.end, done.price, done.trade.qty) == ("target", 110, 3)
    assert done.net == 2 * 5 + 3 * 10 - done.costs


def test_stop_wins_over_the_first_target_in_the_same_minute() -> None:
    _, (done,) = play(order(**RATES), FILL, candle(1, "101", "106", "95", "105"))
    assert (done.end, done.trade.scaled, done.trade.qty) == ("stop", False, 5)


def test_short_scales_out_the_other_way() -> None:
    short = order(
        direction="short",
        stop=D(105),
        first_stop=D(105),
        target=D(90),
        scale_at=D(95),
        scale_qty=D(2),
    )
    desk, _ = play(
        short, candle(0, "99", "101", "98", "100"), candle(1, "99", "100", "94.9", "95.5")
    )
    assert (desk.trades[0].qty, desk.trades[0].stop) == (3, D("100.5"))
    desk, _ = play(desk, candle(2, "95.5", "99", "95", "98"))
    assert desk.trades[0].stop == D("100.5")


def test_funding_known_later_uses_the_size_from_that_hour() -> None:
    """Rozliczenie, gdy było 5 sztuk; stawka poznana, gdy zostały 3."""
    bars = [candle(i, "100", "101", "99", "100") for i in range(61)]
    bars[-1] = candle(60, "100", "105.5", "99", "104")
    desk, _ = play(order(**RATES, valid_until_ms=NOW + 120 * MIN), *bars)
    (trade,) = desk.trades
    assert trade.qty == 3
    (hour,) = trade.hours
    assert hour.signed_qty == 5
    now = NOW + 62 * MIN
    rate = Rate(ETH, hour.ts_ms, D("0.001"))
    after, _, _ = advance(desk, (candle(61, "104", "104", "103", "104"),), (rate,), GUARD, now)
    assert after.trades[0].funding == -D("0.001") * 100 * 5


def test_smallest_position_only_trails() -> None:
    """Jednego kroku ilości nie da się podzielić: nic się nie zamyka, a stop i tak idzie."""
    whole = order(**{**RATES, "scale_qty": D(0)})
    desk, _ = play(whole, FILL, candle(1, "101", "106", "100", "105"))
    assert (desk.trades[0].qty, desk.trades[0].banked, desk.trades[0].stop) == (5, 0, 100)


def test_anomaly_after_the_first_target_moves_the_trailing_stop_once() -> None:
    desk, _ = play(order(**RATES), FILL, candle(1, "101", "106", "100", "106"))
    anomaly = replace(GUARD, anomaly_until_ms=NOW + 10 * MIN)
    desk, _ = play(desk, candle(2, "106", "107", "105", "106"), guard=anomaly)
    assert (desk.trades[0].stop, desk.trades[0].tightened) == (D("103.5"), True)
    desk, (done,) = play(desk, candle(3, "106", "107", "103", "106"), guard=anomaly)
    assert (done.end, by_strategy(done)) == ("stop", False)


def test_trailed_stop_is_still_the_plan() -> None:
    _, (done,) = play(
        order(**RATES),
        FILL,
        candle(1, "101", "106", "100", "106"),
        candle(2, "106", "106", "100", "102"),
    )
    assert (done.end, done.trade.stop, by_strategy(done)) == ("stop", 101, True)


@pytest.mark.parametrize(
    ("qty", "lot", "half"), [("5", "1", "2"), ("5", "0.1", "2.5"), ("1", "1", "0"), ("7", "2", "2")]
)
def test_card_with_two_targets_scales_out(qty: str, lot: str, half: str) -> None:
    card = one()
    assert card.approval is not None
    card = replace(
        card,
        order=replace(card.order, targets=(D(105), D(110)), lot_step=D(lot)),
        approval=replace(card.approval, qty=D(qty)),
    )
    (trade,) = accept(Desk(D(10_000)), [card]).trades
    assert (trade.scale_at, trade.scale_qty, trade.target) == (D(105), D(half), D(110))
    assert (trade.qty, trade.first_qty) == (D(qty), D(qty))


# --- zgodność z badaniami -----------------------------------------------------------------


@settings(max_examples=300, deadline=None)
@given(
    seed=st.integers(0, 100_000),
    long=st.booleans(),
    target_r=st.sampled_from([1.0, 1.5, 2.0]),
    offset=st.sampled_from([-0.01, -0.003, 0.0, 0.003]),
    window=st.sampled_from([1, 5, 30]),
    rate=st.sampled_from([0.0, 0.0001, -0.002]),
    exits=st.sampled_from(["single", "scaled"]),
)
def test_desk_equals_the_research_label(  # noqa: PLR0913, PLR0917
    seed: int,
    long: bool,
    target_r: float,
    offset: float,
    window: int,
    rate: float,
    exits: Exits,
) -> None:
    """Ta sama okazja na tych samych świecach: biurko minuta po minucie i etykieta naraz."""
    rows: Bars = random_rows(seed)
    raw = bars_of(rows)
    bars = MinuteBars(np.arange(len(rows)) * MIN + NOW, raw.open, raw.high, raw.low, raw.close)
    ref = round(rows[1][3] * (1 + (offset if long else -offset)), 2)
    dist = round(ref * 0.02, 2)
    stop = round(ref - dist if long else ref + dist, 2)
    cand = Candidate("t", "long" if long else "short", NOW + 2 * MIN - 500, ref, stop, target_r, 20)
    paid = FundingRates(np.arange(0, 60, 7) * MIN + NOW, np.full(9, rate))
    label = label_r(bars, cand, funding=paid, entry_mode="limit", fill_minutes=window, exits=exits)
    entry, first = D(repr(ref)), D(repr(stop))
    target = entry + D(repr(target_r)) * (entry - first)
    start = order(
        direction=cand.side,
        entry=entry,
        stop=first,
        first_stop=first,
        target=target,
        scale_at=(entry + target) / 2 if exits == "scaled" else None,
        scale_qty=D("2.5") if exits == "scaled" else D(0),
        next_ms=NOW + 2 * MIN,
        valid_until_ms=NOW + (2 + window) * MIN,
        max_minutes=20,
    )
    minutes = [
        Minute(ETH, NOW + i * MIN, *(D(repr(float(p))) for p in row)) for i, row in enumerate(rows)
    ]
    rates = tuple(Rate(ETH, int(t), D(repr(rate))) for t in paid.ts)
    desk, done = play(start, *minutes[2:], rates=rates)
    if label.reason == "unknown":
        assert (done, len(desk.trades)) == ([], 1)
        return
    (got,) = done
    if label.reason == "unfilled":
        assert (got.end, got.net) == ("expired", 0)
        return
    assert (got.end, got.trade.opened_ms, got.at_ms) == (
        label.reason,
        label.entry_ms,
        label.exit_ms,
    )
    assert float(got.price or 0) == pytest.approx(label.exit, abs=1e-9)
    want = label.r_gross - label.cost_r + label.funding_r
    assert float(got.net_r) == pytest.approx(want, abs=1e-9)
    # wszystkie minuty naraz (po przerwie w pracy) dają ten sam wynik
    batch, at_once, _ = advance(start, minutes, rates, GUARD, NOW + len(rows) * MIN)
    assert (replace(batch, owed=()), list(at_once)) == (replace(desk, owed=()), done)


def test_golden_desk_needs_a_new_engine_version() -> None:
    """Zmiana reguł biurka zmienia wyniki wzorca: wpisz nowy odcisk do `desk.DESK_RULES`."""
    seen: list[object] = []
    ends: set[str] = set()
    scaled: set[str] = set()
    for seed in range(240):
        rows = random_rows(seed)
        long = seed % 2 == 0
        entry = D(repr(round(rows[0][3], 2)))
        if seed % 6 == 5:  # limit daleko od ceny: nigdy się nie wypełni
            entry *= D("0.5") if long else D(2)
        gap = (entry / 50).quantize(D("0.01")) * (1 if long else -1)
        desk = order(
            direction="long" if long else "short",
            entry=entry,
            stop=entry - gap,
            first_stop=entry - gap,
            target=entry + 2 * gap,
            scale_at=entry + gap if seed % 3 == 0 else None,
            scale_qty=D(2) if seed % 3 == 0 else D(0),
            valid_until_ms=NOW + 8 * MIN,
            max_minutes=8 if seed % 9 == 0 else 20,
        )
        bars = [
            Minute(ETH, NOW + i * MIN, *(D(repr(float(p))) for p in row))
            for i, row in enumerate(rows)
            if seed % 7 != 3 or i != 9
        ]
        guard = GUARD
        if seed % 5 == 1:
            desk = desk.stopped(NOW + (seed % 9) * MIN, flatten=seed % 2 == 0)
        if seed % 4 == 2:
            guard = replace(guard, anomaly_until_ms=NOW + 6 * MIN)
        rates = tuple(Rate(ETH, NOW + i * MIN, D("0.0003")) for i in range(0, 60, 11))
        desk, done = play(desk, *bars, rates=rates, guard=guard)
        ends |= {c.end for c in done}
        scaled |= {c.end for c in done if c.trade.scaled}
        seen.append([encode(desk), encode(tuple(done))])
    assert ends == {"target", "stop", "time", "expired", "cancelled", "flatten", "gap"}
    assert {"target", "stop", "time"} <= scaled
    digest = hashlib.sha256(canonical(seen).encode()).hexdigest()[:12]
    assert digest == desk_module.DESK_RULES, json.dumps(digest)


def test_trade_fields_come_from_the_card() -> None:
    card = one()
    (trade,) = accept(Desk(D(1)), [card]).trades
    assert isinstance(trade, Trade)
    assert card.approval is not None
    assert (trade.qty, trade.planned_risk) == (card.approval.qty, card.approval.planned_risk)
    assert (trade.next_ms, trade.valid_until_ms) == (card.enter_from_ms, card.order.valid_until_ms)
    assert (trade.exchange, trade.market, trade.family) == (card.exchange, card.market, card.family)
