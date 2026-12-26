"""Wyniki biurka: zwykłe koszty i koszty ×2, przeliczone ręcznie (BA3)."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from test_decision_engine import MIN, NOW
from test_desk import ETH, FILL, candle, order, play
from test_ledger import story

from goatcash.brain._impl.desk import Closed, Desk, Owed, Rate
from goatcash.brain._impl.results import (
    ENOUGH_TRADES,
    FEW,
    FRAGILE,
    SIGNATURE,
    by_strategy,
    closed_trades,
    double_cost,
    report,
)

D = Decimal
NONE = Desk(D(10_000))


def one_trade(price_after: str, *rates: Rate) -> Closed:
    after = candle(1, "100", price_after, "99.9", "100")
    return play(order(max_minutes=2), FILL, after, rates=rates)[1][0]


def test_double_cost_by_hand_with_funding_untouched() -> None:
    done = one_trade("111", Rate(ETH, NOW + MIN, D("0.001")))
    # zysk 50; funding −5 × 100 × 0,001 = −0,50; koszty 5 × (100 + 110) × 0,0002 = 0,21
    assert (done.net, double_cost(done)) == (D("49.29"), D("49.08"))
    stop = play(order(), FILL, candle(1, "98", "99", "95", "97"))[1][0]
    # −25; koszty 5 × (100 × 0,0002 + 95 × 0,0008) = 0,48
    assert (stop.net, double_cost(stop)) == (D("-25.48"), D("-25.96"))


def test_double_cost_equals_a_replay_with_doubled_rates() -> None:
    bars = (FILL, candle(1, "98", "99", "95", "97"))
    normal = play(order(), *bars)[1][0]
    t = normal.trade
    doubled = play(order(maker=2 * t.maker, taker=2 * t.taker), *bars)[1][0]
    assert double_cost(normal) == doubled.net


def test_double_cost_covers_both_parts_of_a_scaled_trade() -> None:
    """Podwojenie stawek od początku daje to samo co odjęcie kosztów obu części."""
    plan = {"scale_at": D(105), "scale_qty": D(2)}
    bars = (FILL, candle(1, "101", "106", "100", "105"), candle(2, "105", "105", "99", "100"))
    normal = play(order(**plan), *bars)[1][0]
    t = normal.trade
    assert t.scaled
    doubled = play(order(**plan, maker=2 * t.maker, taker=2 * t.taker), *bars)[1][0]
    assert double_cost(normal) == doubled.net


def test_profit_that_dies_at_double_cost_is_marked() -> None:
    # koniec czasu po 100,15: 0,75 zysku i 0,5006 kosztów
    thin = play(order(max_minutes=2), FILL, candle(1, "100", "101", "99.9", "100.15"))[1][0]
    got = report([thin], NONE)["all"]
    assert (got["net"], got["net_double_cost"], got["note"]) == ("0.25", "-0.25", FRAGILE)
    solid = report([one_trade("111")], NONE)["all"]
    assert (solid["net"], solid["net_double_cost"], solid["note"]) == ("49.79", "49.58", None)
    lost = report([play(order(), FILL, candle(1, "90", "99", "89", "97"))[1][0]], NONE)["all"]
    assert lost["note"] is None


def test_report_is_signed_and_separates_what_the_guard_ended() -> None:
    target = one_trade("111")
    gap = play(order(), FILL, candle(3, "104", "105", "103", "104"))[1][0]
    unfilled = play(order(), candle(2, "101", "102", "101", "101"))[1][0]
    moved = play(order(stop=D(98), tightened=True), FILL, candle(1, "99", "99", "97", "98"))[1][0]
    assert [by_strategy(t) for t in (target, gap, moved)] == [True, False, False]
    doc = report([target, gap, unfilled, moved], NONE)
    assert doc["label"] == SIGNATURE
    part = doc["strategies"]["breakout/1h"]
    assert part == doc["all"]
    assert part["ends"] == {"gap": 2, "stop": 1, "target": 1}
    assert (part["trades"], part["plan_trades"], part["outside_plan"]) == (3, 1, 2)
    assert (part["plan_mean_r"], part["plan_mean_r_double_cost"]) == ("1.992", "1.983")
    # luka: +20 − 5 × (0,02 + 104 × 0,0008) = 19,484; przesunięty stop: −10 − 0,492
    assert (part["outside_plan_net"], part["outside_plan_mean_r"]) == ("8.99", "0.180")
    assert part["closed_net"] == "58.78"
    empty = report([], NONE)
    assert (empty["all"]["plan_mean_r"], empty["all"]["net"], empty["strategies"]) == (
        None,
        "0.00",
        {},
    )


def test_open_loss_is_not_hidden_behind_a_closed_profit() -> None:
    """Recenzja U7."""
    waiting = order().trades
    opened = play(
        order(qty=D(50), first_qty=D(50), stop=D(50)), FILL, candle(1, "95", "96", "94", "94")
    )[0]
    desk = replace(opened, trades=(*waiting, *opened.trades), owed=(Owed(9, ETH, ()),))
    doc = report([one_trade("111")], desk)
    assert doc["funding_unsettled"] == 1
    part = doc["all"]
    # 50 × (94 − 100) − 50 × (0,02 + 94 × 0,0008)
    assert (part["closed_net"], part["open_positions"], part["open_net"]) == (
        "49.79",
        1,
        "-304.76",
    )
    assert (part["net"], part["net_double_cost"]) == ("-254.97", "-259.94")


def test_mean_r_that_dies_at_double_cost_and_small_samples_are_marked() -> None:
    thin = play(order(max_minutes=2), FILL, candle(1, "100", "101", "99.9", "100.15"))[1][0]
    lost = play(order(), FILL, candle(3, "90", "91", "89", "90"))[1][0]  # luka w danych
    part = report([thin, lost], NONE)["all"]
    assert (part["plan_mean_r"], part["plan_note"], part["note"]) == ("0.010", FRAGILE, None)
    assert part["warning"] == FEW
    assert report([thin] * ENOUGH_TRADES, NONE)["all"]["warning"] is None


def test_closed_trades_come_from_the_ledger() -> None:
    rows = story()
    assert closed_trades(rows) == []
