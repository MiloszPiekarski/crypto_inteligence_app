"""Strażnik ryzyka (Mózg AI, krok M4, bramka G21a, ADR-0014 BA1).

Każda reguła: przypadek równo na limicie i tuż ponad nim, wartości policzone ręcznie, zły typ
i NaN w każdym polu. Ciągi losowych kart, ruchów cen i zmian limitów: `test_guard_sequences.py`.
"""

from __future__ import annotations

import ast
import random
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from goatcash.bot_core.api import (
    Approval,
    CoinQuality,
    GuardState,
    Halt,
    LimitBook,
    Limits,
    MarketState,
    OpenPosition,
    OrderCard,
    approve,
    coin_of,
    halt,
    on_cash_flow,
    on_equity,
    on_market,
    quarter_kelly,
    reservation,
    resume,
    tighten_stops,
)

D = Decimal
DAY = 86_400_000
NOW = 20_000 * DAY + 3_600_000  # 01:00 UTC
BOOK = LimitBook()
LIMITS = Limits()
CALM = MarketState(1_000, D("0.001"), D("1.0002"), exchange_ok=True)
START = GuardState.start(D(10_000), NOW)
GOOD = CoinQuality(True, D(500_000_000), 3000, volume_credible=True)
# wejście 100, stop 95: strata na sztuce 5 (bez kosztów); 0,5% z 10 000 = 50, czyli 10 sztuk
CARD = OrderCard(
    symbol="ETH-USDT",
    direction="long",
    mode="paper",
    klass="A",
    entry_low=D(100),
    entry_high=D(100),
    stop=D(95),
    targets=(D(110),),
    risk_fraction=D("0.02"),
    cost_fraction=D(0),
    beta_btc=D(1),
    group="l1",
    valid_until_ms=NOW + 60_000,
    exchange_stop=True,
    lot_step=D("0.001"),
    min_notional=D(5),
    quality=GOOD,
)


def ask(  # noqa: PLR0913, PLR0917
    card: OrderCard = CARD,
    positions: tuple[OpenPosition, ...] = (),
    market: MarketState = CALM,
    state: GuardState = START,
    book: LimitBook = BOOK,
    now: int = NOW,
) -> Approval:
    return approve(card, positions=positions, market=market, state=state, book=book, now_ms=now)


def pos(coin: str, notional: str, **kw: Any) -> OpenPosition:
    base = OpenPosition(f"{coin}-USDT", "long", D(notional), D(0), D(1), f"g-{coin.lower()}")
    return replace(base, **kw)


def codes(a: Approval) -> set[str]:
    assert not a.approved
    assert (a.qty, a.notional, a.planned_risk) == (0, 0, 0)
    return {r.code for r in a.vetoes}


def _card(**kw: Any) -> OrderCard:
    return replace(CARD, **kw)


# --- wielkość pozycji, policzona ręcznie --------------------------------------------------


def test_risk_per_trade_sets_the_size() -> None:
    a = ask()
    assert a.approved
    assert (a.qty, a.notional, a.planned_risk) == (D(10), D(1000), D(50))
    assert {r.code for r in a.trims} == {"risk_per_trade"}


def test_smaller_requested_risk_is_kept_not_raised() -> None:
    a = ask(replace(CARD, risk_fraction=D("0.001")))
    assert (a.qty, a.planned_risk, a.trims) == (D(2), D(10), ())


def test_costs_count_towards_the_risk() -> None:
    # koszt 1% ceny = 1 na sztuce: strata 6, więc 50/6 = 8,333 po zaokrągleniu w dół
    a = ask(replace(CARD, cost_fraction=D("0.01")))
    assert (a.qty, a.planned_risk) == (D("8.333"), D("49.998"))


def test_entry_zone_uses_the_worst_price() -> None:
    long = ask(replace(CARD, entry_low=D(98), entry_high=D(100)))
    assert long.qty == D(10)  # 100 − 95, nie 98 − 95
    short = replace(
        CARD, direction="short", entry_low=D(100), entry_high=D(102), stop=D(105), targets=(D(90),)
    )
    assert ask(short).qty == D(10)  # 105 − 100, nie 105 − 102


def test_short_exit_cost_is_counted_at_the_higher_stop_price() -> None:
    # short 100, stop 130, koszt 1% liczony od 130: 30 + 1,3 = 31,3 na sztuce
    short = _card(direction="short", stop=D(130), targets=(D(50),), cost_fraction=D("0.01"))
    a = ask(short)
    assert a.qty == D("1.597")  # 50 / 31,3
    assert a.planned_risk == D("1.597") * D("31.3")


def test_halves_apply_to_the_position_not_only_to_the_cap() -> None:
    small = replace(CARD, risk_fraction=D("0.002"))  # 20 z 10 000, poniżej limitu 50
    assert ask(small).planned_risk == D(20)
    b = ask(replace(small, klass="B"))
    assert (b.planned_risk, [r.code for r in b.trims]) == (D(10), ["class_half"])
    both = replace(START, equity=D(9_000), day_start=D(9_000))
    assert ask(replace(CARD, klass="B"), state=both).planned_risk == D("11.25")  # ¼ z 45


def test_class_b_and_drawdown_each_halve_the_risk() -> None:
    assert ask(replace(CARD, klass="B")).planned_risk == D(25)
    at_ten = replace(START, equity=D(9_000), day_start=D(9_000))  # obsunięcie równo 10%
    assert ask(state=at_ten).planned_risk == D("22.5")  # 0,25% z 9000
    just_under = replace(at_ten, equity=D(9_001), day_start=D(9_001))
    assert ask(state=just_under).planned_risk == D("45.005")


def test_coin_exposure_cap() -> None:
    tight = replace(CARD, stop=D(99))  # bez limitu coina: 50 sztuk = 5000
    a = ask(tight)
    assert a.notional == D(2000)  # 20% z 10 000
    assert a.planned_risk == D(20)


@pytest.mark.parametrize("symbol", ["ETH-USDT", "ETH-USDC", "ETH-USDT-SWAP", "1000ETH-USDT"])
@pytest.mark.parametrize("direction", ["long", "short"])
def test_one_position_per_coin_under_any_symbol(symbol: str, direction: str) -> None:
    held = pos("ETH", "10", direction=direction, symbol=symbol)
    assert codes(ask(positions=(held,))) == {"coin_open"}


def test_coin_name_from_symbol() -> None:
    assert coin_of("1INCH-USDT") == "1INCH"
    assert coin_of("1000PEPE-USDT") == coin_of("PEPE-USDC") == "PEPE"
    assert coin_of("SHIB1000-USDT-SWAP") == coin_of("SHIB-USDT") == "SHIB"
    assert coin_of("1MBABYDOGE-USDT") == coin_of("10000000BABYDOGE-EUR") == "BABYDOGE"
    assert coin_of("1000-USDT") == "1000"
    for bad in ("", "ETHUSDT", "eth-usdt", "ETH-USDT ", "ETH-USDT\n", "ETH/USDT", "-USDT"):
        assert coin_of(bad) is None


def test_group_cap_counts_both_directions_and_unknown_is_one_group() -> None:
    tight = replace(CARD, stop=D(99))
    others = (pos("SOL", "2000", group="l1"), pos("AVAX", "1000", group="l1"))
    assert ask(tight, others).notional == D(1000)  # 40% = 4000 − 3000
    flipped = tuple(replace(p, direction="short") for p in others)
    assert ask(tight, flipped).notional == D(1000)
    # nieznana grupa (karty albo pozycji) liczy się do każdej
    assert ask(replace(tight, group=None), others).notional == D(1000)
    unknown = (pos("X", "2000", group=None), pos("Y", "1500", group=None))
    assert ask(tight, unknown).notional == D(500)
    assert ask(replace(tight, group=None), unknown).notional == D(500)


def test_market_cap_uses_beta_and_low_beta_does_not_help() -> None:
    tight = replace(CARD, stop=D(99), beta_btc=D(2))
    held = (pos("A", "2000", beta_btc=D(2)), pos("B", "2000", beta_btc=D(2)))
    assert ask(tight, held).notional == D(1000)  # 10 000 − 8000 = 2000 bety / 2
    low = (pos("A", "9500", beta_btc=D("-3")),)
    assert ask(replace(tight, beta_btc=D("0.1")), low).notional == D(500)
    short = (pos("A", "9500", direction="short"),)
    assert ask(replace(tight, beta_btc=D(1)), short).notional == D(2000)  # druga strona osobno


def test_leverage_cap_is_gross() -> None:
    held = (pos("A", "9500"), pos("B", "9800", direction="short"))
    a = ask(replace(CARD, stop=D(99), direction="long", beta_btc=D(1)), held)
    assert a.notional == D(500)  # rynek long: 10 000 − 9500; dźwignia zostawia 700
    more = (pos("A", "9500"), pos("B", "10300", direction="short"))
    assert ask(replace(CARD, stop=D(99)), more).notional == D(200)  # 20 000 − 19 800


def test_open_risk_cap() -> None:
    held = (pos("A", "100", planned_risk=D(220)),)
    assert ask(positions=held).planned_risk == D(30)  # 2,5% = 250 − 220
    full = (pos("A", "100", planned_risk=D(250)),)
    assert "size" in codes(ask(positions=full))


def test_size_rounds_down_and_respects_the_exchange_minimum() -> None:
    assert ask(replace(CARD, lot_step=D(3))).qty == D(9)
    assert ask(replace(CARD, min_notional=D(1000))).approved
    assert codes(ask(replace(CARD, min_notional=D("1000.01")))) >= {"size"}


# --- weta: równo na limicie i tuż ponad nim -----------------------------------------------


@pytest.mark.parametrize(
    ("market", "code"),
    [
        (replace(CALM, data_age_ms=30_000), None),
        (replace(CALM, data_age_ms=30_001), "data_age"),
        (replace(CALM, data_age_ms=-1), "data_age"),
        (replace(CALM, data_age_ms=None), "data_age"),
        (replace(CALM, btc_move_15m=D("0.05")), None),
        (replace(CALM, btc_move_15m=D("0.050001")), "btc_move"),
        (replace(CALM, btc_move_15m=D("-0.050001")), "btc_move"),
        (replace(CALM, btc_move_15m=None), "market_unknown"),
        (replace(CALM, stablecoin_price=D("0.99")), None),
        (replace(CALM, stablecoin_price=D("0.9899")), "depeg"),
        (replace(CALM, stablecoin_price=D("1.0101")), "depeg"),
        (replace(CALM, stablecoin_price=None), "market_unknown"),
        (replace(CALM, exchange_ok=False), "exchange"),
        (replace(CALM, exchange_ok=None), "market_unknown"),
    ],
)
def test_market_and_data_vetoes(market: MarketState, code: str | None) -> None:
    a = ask(market=market)
    if code is None:
        assert a.approved
    else:
        assert code in codes(a)
    assert tighten_stops(a.state, NOW) is (code in {"btc_move", "depeg", "exchange"})


@pytest.mark.parametrize(
    ("quality", "code"),
    [
        (replace(GOOD, volume_24h_usd=D(20_000_000)), None),
        (replace(GOOD, volume_24h_usd=D(19_999_999)), "liquidity"),
        (replace(GOOD, volume_24h_usd=None), "liquidity"),
        (replace(GOOD, listed_days=180), None),
        (replace(GOOD, listed_days=179), "age"),
        (replace(GOOD, listed_days=None), "age"),
        (replace(GOOD, volume_credible=False), "volume_quality"),
        (replace(GOOD, volume_credible=None), "volume_quality"),
        (replace(GOOD, in_universe=False), "universe"),
    ],
)
def test_coin_quality_vetoes(quality: CoinQuality, code: str | None) -> None:
    a = ask(replace(CARD, quality=quality))
    assert a.approved if code is None else codes(a) == {code}


def _short(**kw: Any) -> OrderCard:
    return replace(CARD, **{"direction": "short", "stop": D(105), "targets": (D(90),), **kw})


@pytest.mark.parametrize(
    ("card", "code"),
    [
        (_card(valid_until_ms=NOW), "expired"),
        (_card(exchange_stop=False), "stop_order"),
        (_card(stop=D(100)), "levels"),
        (_card(stop=D(0)), "levels"),
        (_card(targets=()), "levels"),
        (_card(targets=(D(110), D(100))), "levels"),
        (_card(entry_low=D(101)), "levels"),
        (_card(direction="short"), "levels"),
        (_card(risk_fraction=D(0)), "no_risk"),
        (_card(cost_fraction=D("-0.01")), "input"),
        (_card(lot_step=D(0)), "input"),
        (_card(min_notional=D(-1)), "input"),
        (_card(klass="Obserwacja"), "class"),
        (_card(mode="shadow"), "class"),
        (_card(mode="live"), "input"),
        (_card(klass="b"), "input"),
        (_card(direction="SHORT"), "input"),
        (_card(entry_low=D(94)), "levels"),
        (_card(entry_high=D(111)), "levels"),
        (_short(stop=D(101), entry_high=D(102)), "levels"),
        (_short(targets=(D(101),)), "levels"),
        (_short(targets=()), "levels"),
    ],
)
def test_card_vetoes(card: OrderCard, code: str) -> None:
    assert codes(ask(card)) == {code}


def test_shadow_mode_takes_observation_class_at_half_size() -> None:
    a = ask(_card(mode="shadow", klass="Obserwacja"))
    assert a.approved
    assert a.planned_risk == D(25)


def test_position_count() -> None:
    four = tuple(pos(f"C{i}", "10") for i in range(4))
    assert ask(positions=four).approved
    assert codes(ask(positions=(*four, pos("C5", "10")))) == {"max_positions"}


def test_all_reasons_are_reported_together() -> None:
    a = ask(_card(exchange_stop=False), market=replace(CALM, data_age_ms=None, exchange_ok=False))
    assert codes(a) == {"stop_order", "data_age", "exchange", "cooldown"}


# --- stan: zatrzaski ----------------------------------------------------------------------


def test_daily_loss_latches_until_the_next_utc_day() -> None:
    almost = on_equity(START, D("9800.01"), NOW, BOOK)
    assert ask(state=almost).approved
    tripped = on_equity(START, D(9800), NOW, BOOK)  # równo 2%
    assert codes(ask(state=tripped)) == {"daily_loss"}
    recovered = on_equity(tripped, D(10_100), NOW, BOOK)
    assert codes(ask(state=recovered)) == {"daily_loss"}
    midnight = (NOW // DAY + 1) * DAY
    card = _card(valid_until_ms=midnight + DAY)
    # bez wyceny z nowego dnia strażnik nie zgaduje, że limit się wyzerował
    assert codes(ask(card, state=recovered, now=midnight)) == {"equity_stale", "daily_loss"}
    fresh = on_equity(recovered, D(10_100), midnight, BOOK)
    assert ask(card, state=fresh, now=midnight).approved


def test_loss_during_downtime_counts_towards_the_new_day() -> None:
    midnight = (NOW // DAY + 1) * DAY
    after = on_equity(START, D(9_700), midnight, BOOK)
    assert after.daily_tripped


def test_drawdown_stop_waits_for_the_owner() -> None:
    s = replace(START, day_start=D(8_501), equity=D(8_501))
    assert not on_equity(s, D("8500.01"), NOW, BOOK).observation
    hit = on_equity(s, D(8_500), NOW, BOOK)  # równo 15% od szczytu
    assert codes(ask(state=hit)) == {"drawdown"}
    next_day = on_equity(hit, D(9_900), NOW + DAY, BOOK)
    card = _card(valid_until_ms=NOW + 2 * DAY)
    assert codes(ask(card, state=next_day, now=NOW + DAY)) == {"drawdown"}
    assert ask(
        card, state=resume(next_day, "właściciel", NOW + DAY, accept_drawdown=True), now=NOW + DAY
    ).approved


def test_resume_restarts_the_peak_so_the_same_drawdown_does_not_trip_again() -> None:
    hit = on_equity(replace(START, day_start=D(8_500)), D(8_500), NOW, BOOK)
    back = on_equity(resume(hit, "właściciel", NOW, accept_drawdown=True), D(8_499), NOW, BOOK)
    assert not back.observation
    assert ask(state=back).planned_risk == D("42.495")  # 0,5% z 8499, bez połowy


def test_anomaly_blocks_in_the_same_cycle_and_during_cooldown() -> None:
    crash = replace(CALM, btc_move_15m=D("-0.08"))
    state, found = on_market(START, crash, NOW, BOOK)
    assert [r.code for r in found] == ["btc_move"]
    card, hour = _card(valid_until_ms=NOW + DAY), LIMITS.anomaly_cooldown_ms
    fresh = on_equity(state, D(10_000), NOW + hour - 1, BOOK)
    assert codes(ask(card, state=fresh, now=NOW + hour - 1)) == {"cooldown"}
    assert tighten_stops(fresh, NOW + hour - 1)
    assert ask(card, state=fresh, now=NOW + hour).approved


def test_anomaly_seen_only_by_approve_is_latched_in_the_returned_state() -> None:
    first = ask(market=replace(CALM, btc_move_15m=D("0.06")))
    assert codes(first) == {"btc_move", "cooldown"}
    calm_again = ask(state=first.state, now=NOW + 59_000)
    assert codes(calm_again) == {"cooldown"}


def test_broken_card_or_market_field_does_not_hide_a_crash_or_a_loss() -> None:
    crash = replace(CALM, btc_move_15m=D("0.08"))
    broken: Any = None
    first = ask(_card(beta_btc=broken), market=crash)
    assert codes(first) == {"input"}
    assert codes(ask(state=first.state, now=NOW + 1000)) == {"cooldown"}
    half_blind = ask(market=replace(crash, data_age_ms=1.5))  # type: ignore[arg-type]
    assert codes(ask(state=half_blind.state, now=NOW + 1000)) == {"cooldown"}
    lost = replace(START, equity=D(9_700))
    assert ask(_card(beta_btc=broken), state=lost).state.daily_tripped


def test_late_valuation_cannot_raise_capital() -> None:
    down = on_equity(START, D(9_900), NOW + 60_000, BOOK)
    late = on_equity(down, D(10_000), NOW, BOOK)
    assert (late.equity, late.equity_at_ms) == (D(9_900), NOW + 60_000)
    assert on_equity(down, D(9_800), NOW, BOOK).daily_tripped


def test_later_anomaly_never_shortens_the_cooldown() -> None:
    crash = replace(CALM, exchange_ok=False)
    state, _ = on_market(replace(START, anomaly_until_ms=NOW + 5 * DAY), crash, NOW, BOOK)
    assert state.anomaly_until_ms == NOW + 5 * DAY


def test_tightened_loss_limits_work_before_the_next_valuation() -> None:
    down = on_equity(START, D(9_850), NOW, BOOK)  # strata dnia 1,5%
    assert ask(state=down).approved
    a = ask(state=down, book=BOOK.request("daily_loss", D("0.01"), NOW))
    assert codes(a) == {"daily_loss"}
    assert a.state.daily_tripped
    dd = replace(START, equity=D(9_000), day_start=D(9_000))
    b = ask(state=dd, book=BOOK.request("drawdown_stop", D("0.05"), NOW))
    assert codes(b) == {"drawdown"}
    assert b.state.observation


def test_old_valuation_means_no_new_positions() -> None:
    card, age = _card(valid_until_ms=NOW + DAY), LIMITS.max_equity_age_ms
    assert ask(card, now=NOW + age).approved
    assert codes(ask(card, now=NOW + age + 1)) == {"equity_stale"}
    assert codes(ask(card, now=NOW - 1)) == {"equity_stale"}  # wycena z przyszłości


def test_valuation_from_before_midnight_does_not_open_the_new_day() -> None:
    midnight = (NOW // DAY + 1) * DAY
    late = on_equity(START, D(10_000), midnight - 60_000, BOOK)
    card = _card(valid_until_ms=midnight + DAY)
    assert codes(ask(card, state=late, now=midnight)) == {"equity_stale"}


def test_loosened_limit_counts_only_when_due() -> None:
    book = BOOK.request("risk_per_trade", D("0.01"), NOW - DAY + 1)
    assert ask(book=book).planned_risk == D(50)
    assert ask(book=book, now=NOW + 1).planned_risk == D(100)


def test_clock_moved_back_does_not_reset_the_day() -> None:
    tripped = on_equity(START, D(9_700), NOW, BOOK)
    back = on_equity(tripped, D(9_700), NOW - DAY, BOOK)
    assert (back.day, back.daily_tripped, back.equity_at_ms) == (START.day, True, NOW)


def test_gain_during_downtime_does_not_weaken_the_daily_limit() -> None:
    midnight = (NOW // DAY + 1) * DAY
    up = on_equity(START, D(11_500), midnight, BOOK)
    assert on_equity(up, D(11_270), midnight + 1, BOOK).daily_tripped  # równo 2% z 11 500


def test_cash_flow_keeps_loss_and_drawdown_percentages() -> None:
    down = on_equity(START, D(9_850), NOW, BOOK)
    paid = on_cash_flow(down, D(9_850))
    assert (paid.equity, paid.day_start, paid.peak) == (D(19_700), D(20_000), D(20_000))
    assert on_equity(paid, D(19_600), NOW, BOOK).daily_tripped
    assert on_cash_flow(down, D(-4_925)).day_start == D(5_000)
    with pytest.raises(ValueError, match="kapitału"):
        on_cash_flow(down, D(-9_850))
    for bad in (D("NaN"), D("Infinity"), 5.0):
        with pytest.raises(ValueError, match="kapitału"):
            on_cash_flow(down, bad)  # type: ignore[arg-type]
    ten = replace(START, equity=D(9_000), day_start=D(9_000))  # równo 10% mimo zaokrągleń
    for amount in (1000, 1, 333, 7777):
        assert on_cash_flow(ten, D(amount)).drawdown >= D("0.10")


def test_halt_needs_an_explicit_resume() -> None:
    stopped = halt(START, "właściciel", "owner", NOW, flatten=False)
    assert codes(ask(state=stopped)) == {"halt"}
    later = on_equity(stopped, D(12_000), NOW + DAY, BOOK)
    assert later.halt is not None
    harder = halt(later, "drugi raz", "x", NOW + DAY, flatten=True)
    assert harder.halt is not None
    assert (harder.halt.flatten, harder.halt.reason) == (True, "właściciel")
    softer = halt(harder, "y", "x", NOW, flatten=False)
    assert softer.halt is not None
    assert softer.halt.flatten
    assert resume(harder, "właściciel", NOW, accept_drawdown=False).halt is None


def test_stop_and_resume_does_not_restore_full_risk() -> None:
    dd = replace(START, equity=D(8_600), day_start=D(8_600))  # obsunięcie 14%
    before = ask(state=dd).planned_risk
    stopped = halt(dd, "przerwa", "właściciel", NOW, flatten=False)
    back = resume(stopped, "właściciel", NOW + 5, accept_drawdown=True)
    assert ask(state=back).planned_risk == before == D("21.5")
    assert back.resumed is not None
    assert (back.resumed.by, back.resumed.at_ms) == ("właściciel", NOW + 5)


def test_halt_and_resume_do_not_clear_observation_without_consent() -> None:
    seen = replace(START, observation=True)
    stopped = halt(seen, "x", "właściciel", NOW, flatten=True)
    assert stopped.observation
    back = resume(stopped, "właściciel", NOW, accept_drawdown=False)
    assert (back.halt, back.observation, back.peak) == (None, True, seen.peak)


def test_resume_keeps_daily_limit_and_anomaly() -> None:
    s = replace(START, daily_tripped=True, anomaly_until_ms=NOW + 5)
    assert codes(ask(state=resume(s, "właściciel", NOW, accept_drawdown=True))) == {
        "daily_loss",
        "cooldown",
    }


def test_no_capital_means_no_trading() -> None:
    ruined = on_equity(START, D(-5), NOW, BOOK)
    assert codes(ask(state=ruined)) == {"equity"}
    recovered = on_equity(ruined, D(100), NOW + DAY, BOOK)
    zero = on_equity(ruined, D(0), NOW + DAY, BOOK)
    assert (recovered.observation, zero.daily_tripped, zero.observation) == (True, True, True)
    assert codes(ask(state=replace(START, equity=D(0)))) == {"equity"}
    for bad in (D(0), D(-1), D("NaN")):
        with pytest.raises(ValueError, match="początkowy"):
            GuardState.start(bad, NOW)
    with pytest.raises(ValueError, match="kapitał"):
        on_equity(START, D("NaN"), NOW, BOOK)
    with pytest.raises(ValueError, match="wznawiać"):
        resume(ruined, "właściciel", NOW, accept_drawdown=True)


# --- ¼ Kelly ------------------------------------------------------------------------------


def test_quarter_kelly_by_hand() -> None:
    assert quarter_kelly(D("0.2"), D(1)) == D("0.05")  # ¼ × 0,2 / 1²
    assert quarter_kelly(D("0.2"), D(2)) == D("0.0125")  # większy rozrzut = mniej
    rng = random.Random(4)
    for _ in range(300):  # niezależnie: ułamki zwykłe zamiast Decimal
        edge, spread = rng.randint(1, 5_000), rng.randint(100, 5_000)
        want = Fraction(edge, 1_000) / Fraction(spread, 1_000) ** 2 / 4
        got = Fraction(quarter_kelly(D(edge) / 1_000, D(spread) / 1_000))
        assert abs(got - want) <= Fraction(1, 10**9)
    for lower, std in (
        ("0", "1"),
        ("-0.1", "1"),
        ("0.1", "0"),
        ("NaN", "1"),
        ("0.1", "NaN"),
        ("1", "1E-600000"),
        ("1", "1E+600000"),
    ):
        assert quarter_kelly(D(lower), D(std)) == 0


# --- zły typ, NaN i wartości spoza zakresu w każdym polu -----------------------------------

BAD: dict[str, tuple[Any, ...]] = {
    "Decimal": (D("NaN"), D("Infinity"), D("1E+999999"), D("1E-999999"), 1.0, 1, "1", float("nan")),
    "tuple[Decimal, ...]": ((float("inf"),), (D(110), D("NaN")), [D(110)], D(110)),
    "int": (float("nan"), 1.5, D("NaN"), D(5), "5", True),
    "bool": (0, 1, "tak", D(1)),
    "str": (5, b"x"),
    "Direction": ("SHORT", "buy", ""),
    "Mode": ("live", ""),
    "Klass": ("b", "a", "Obs"),
    "CoinQuality": (replace(GOOD, listed_days=D("NaN")), {"in_universe": True}),
    "Halt": ("stop", Halt("x", "y", 1.5, flatten=False)),  # type: ignore[arg-type]
    "Resume": (1,),
}
HELD = pos("SOL", "10")


@pytest.mark.parametrize("target", [CARD, HELD, CALM, START, GOOD], ids=lambda o: type(o).__name__)
def test_every_field_with_a_bad_value_is_refused(target: Any) -> None:
    for f in fields(target):
        kind = str(f.type)
        bad = BAD[kind.removesuffix(" | None")] + (() if "None" in kind else (None,))
        for value in bad:
            broken = replace(target, **{f.name: value})
            a = ask(
                card=broken
                if target is CARD
                else _card(quality=broken if target is GOOD else GOOD),
                positions=(broken if target is HELD else HELD,),
                market=broken if target is CALM else CALM,
                state=broken if target is START else START,
            )
            assert codes(a) == {"input"}, (f.name, value)
            if target is not GOOD:
                assert f.name in a.vetoes[0].text


@pytest.mark.parametrize("field", ["notional", "planned_risk"])
def test_negative_portfolio_values_are_refused(field: str) -> None:
    assert codes(ask(positions=(replace(HELD, **{field: D(-1)}),))) == {"input"}


@pytest.mark.parametrize("group", ["L1", "", "l1 ", "l1\n"])
def test_group_names_have_one_spelling(group: str) -> None:
    assert codes(ask(_card(group=group))) == {"input"}
    assert codes(ask(positions=(replace(HELD, group=group),))) == {"input"}


def test_too_small_position_names_the_limit_that_cut_it() -> None:
    assert codes(ask(_card(min_notional=D(5_000)))) == {"risk_per_trade", "size"}


def test_extreme_but_legal_numbers_do_not_raise() -> None:
    for price in (D(10) ** 18, D(10) ** -15):
        a = ask(_card(entry_low=price, entry_high=price, stop=price / 2, targets=(price * 1,)))
        assert not a.approved


def test_bad_market_or_valuation_outside_approve() -> None:
    state, found = on_market(START, replace(CALM, btc_move_15m=D("NaN")), NOW, BOOK)
    assert (state, [r.code for r in found]) == (START, ["input"])


# --- rezerwacja i dostęp ------------------------------------------------------------------


def test_reservation_copies_the_approved_order() -> None:
    card = _card(beta_btc=D("1.4"), entry_low=D(99), lot_step=D(1))
    a = ask(card)
    r = reservation(card, a)
    assert (r.symbol, r.direction, r.beta_btc, r.group) == ("ETH-USDT", "long", D("1.4"), "l1")
    assert (r.notional, r.planned_risk) == (D(1000), D(50))  # 10 × 100, nie 10 × 99
    with pytest.raises(ValueError, match="zgodą"):
        reservation(card, ask(_card(exchange_stop=False)))


def test_minimum_order_uses_the_lowest_entry() -> None:
    assert "size" in codes(ask(_card(entry_low=D(99), min_notional=D(995))))


def test_only_the_owner_layer_may_resume() -> None:
    """Dziś nikt nie wznawia. Plik, który sięga po `bot_core` i `resume` (import, atrybut albo
    `getattr` z napisem), musi trafić na tę listę, czyli przejść przegląd. Dziennik mózgu musi
    umieć odtworzyć wznowienie; kto może wystawić polecenie `OwnerRestart`, pilnuje
    `tests/brain/test_ledger.py`."""
    allowed = {"brain/_impl/ledger.py"}
    services = Path(__file__).resolve().parents[3]
    platform, executor = services / "platform/src/goatcash", services / "executor/src"
    offenders: set[str] = set()
    paths = [*platform.rglob("*.py"), *executor.rglob("*.py")]
    assert any(executor in p.parents for p in paths)
    for path in paths:
        rel = path.relative_to(platform if platform in path.parents else executor)
        text = path.read_text(encoding="utf-8")
        if rel.parts[0] == "bot_core" or "bot_core" not in text:
            continue
        for node in ast.walk(ast.parse(text)):
            names = {getattr(node, "attr", None), getattr(node, "id", None)}
            if isinstance(node, ast.ImportFrom) and "bot_core" in (node.module or ""):
                names |= {a.name for a in node.names}
            if isinstance(node, ast.Constant):
                names.add(node.value if isinstance(node.value, str) else None)
            if names & {"resume", "*"}:
                offenders.add(str(rel))
    assert offenders <= allowed
