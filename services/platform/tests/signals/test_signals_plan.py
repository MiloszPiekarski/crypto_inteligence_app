"""G19a: strateg planu transakcji i strażnik przewagi (ADR-0011, E19a pkt 5–6; S7–S10).

Plan przeliczony ręcznie (liczby w teście) i własnością (Hypothesis): nigdy sygnał
z pewnością < 0,60 ani z oczekiwanym wynikiem po kosztach ≤ 0.
"""

from __future__ import annotations

import dataclasses
import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.signals.api import (
    HOUR_MS,
    MAX_SAME_SIDE,
    MIN_CONFIDENCE,
    ROUND_TRIP_COST,
    WINDOW,
    Backtest,
    BarrierSpec,
    Plan,
    Rejected,
    Settled,
    Side,
    Status,
    make_plan,
    position_size,
    select,
    status,
    worst_entry,
)

SPEC = BarrierSpec(24, 1.0)
T = 1_765_000_800_000


def test_plan_by_hand_long() -> None:
    sigma_h = 0.01
    d = 1.0 * 0.01 * math.sqrt(24)  # 0,0489898…
    plan = make_plan(
        "ETH/USDT", "long", SPEC, as_of_ms=T, price=3000.0, sigma_h=sigma_h, confidence=0.65
    )
    assert isinstance(plan, Plan)
    assert plan.target1 == pytest.approx(3000.0 * math.exp(d), rel=1e-12)
    assert plan.stop == pytest.approx(3000.0 * math.exp(-d), rel=1e-12)
    assert plan.target2 == pytest.approx(3000.0 * math.exp(1.5 * d), rel=1e-12)
    assert plan.entry_high == 3000.0
    # w = min(0,25·σ·√4, d/10) = min(0,005, 0,0049) = d/10
    assert plan.entry_low == pytest.approx(3000.0 * math.exp(-d / 10), rel=1e-12)
    assert plan.expected_net == pytest.approx(0.65 * d - 0.35 * d - ROUND_TRIP_COST, abs=1e-12)
    assert plan.close_by_ms == T + 24 * HOUR_MS  # jak etykieta: wyjście na zamknięciu T + H
    assert plan.entry_valid_until_ms == T + 4 * HOUR_MS


def test_plan_by_hand_short_mirrors() -> None:
    plan = make_plan(
        "SOL/USDT", "short", SPEC, as_of_ms=T, price=200.0, sigma_h=0.02, confidence=0.7
    )
    assert isinstance(plan, Plan)
    assert plan.target1 < 200.0 < plan.stop
    assert plan.target2 < plan.target1
    assert plan.entry_low == 200.0
    assert plan.entry_high > 200.0


def test_below_threshold_or_negative_ev_rejected() -> None:
    low = make_plan(
        "BTC/USDT", "long", SPEC, as_of_ms=T, price=100.0, sigma_h=0.01, confidence=0.59
    )
    assert isinstance(low, Rejected)
    assert low.reason == "pewność poniżej progu"
    # pewność 0,6, ale bariery tak wąskie, że koszty zjadają wynik
    tiny = make_plan(
        "BTC/USDT", "long", SPEC, as_of_ms=T, price=100.0, sigma_h=0.0001, confidence=0.6
    )
    assert isinstance(tiny, Rejected)
    assert "≤ 0" in tiny.reason
    with pytest.raises(ValueError, match="0,60"):
        make_plan(
            "BTC/USDT",
            "long",
            SPEC,
            as_of_ms=T,
            price=100.0,
            sigma_h=0.01,
            confidence=0.9,
            min_confidence=0.55,
        )


@settings(max_examples=300, deadline=None)
@given(
    p=st.floats(0, 1),
    sigma=st.floats(1e-6, 0.2),
    price=st.floats(1e-4, 1e6),
    hours=st.integers(1, 168),
    k=st.floats(0.1, 3),
    side=st.sampled_from(["long", "short"]),
)
def test_never_signal_below_60_or_nonpositive_ev(  # noqa: PLR0913, PLR0917 (Hypothesis)
    p: float, sigma: float, price: float, hours: int, k: float, side: Side
) -> None:
    plan = make_plan(
        "X/USDT", side, BarrierSpec(hours, k), as_of_ms=T, price=price, sigma_h=sigma, confidence=p
    )
    if isinstance(plan, Plan):
        assert plan.confidence >= MIN_CONFIDENCE
        assert plan.expected_net > 0
        if side == "long":
            assert plan.stop < plan.entry_low <= plan.entry_high <= plan.target1 < plan.target2
        else:
            assert plan.target2 < plan.target1 <= plan.entry_low <= plan.entry_high < plan.stop


def test_position_size() -> None:
    # 100 / (5 + 100 · 0,003) = 18,867…: strata na stopie z kosztami = 1% kapitału
    q = position_size(10_000, 0.01, 100.0, 95.0)
    assert q == pytest.approx(100 / 5.3)
    assert q * (5 + 100 * ROUND_TRIP_COST) == pytest.approx(100.0)
    short = _plan("X/USDT", "short", 0.7)
    assert worst_entry(short) == short.entry_low  # cena decyzji, najbliżej stopu
    assert worst_entry(_plan("X/USDT", "long", 0.7)) == 100.0
    # stop bardzo blisko: ilość obcięta do kapitału (bez dźwigni)
    assert position_size(10_000, 0.01, 100.0, 99.99) == pytest.approx(100.0)
    with pytest.raises(ValueError, match="pozycji"):
        position_size(10_000, 0.01, 100.0, 100.0)


def _plan(pair: str, side: Side, p: float) -> Plan:
    plan = make_plan(pair, side, SPEC, as_of_ms=T, price=100.0, sigma_h=0.02, confidence=p)
    assert isinstance(plan, Plan)
    return plan


def test_select_one_per_pair_and_side_limit() -> None:
    plans = [_plan(f"A{i}/USDT", "long", 0.6 + i / 100) for i in range(6)]
    plans += [_plan("A5/USDT", "short", 0.9), _plan("B/USDT", "short", 0.61)]
    chosen = select(plans, busy_pairs=["A4/USDT"])
    longs = [c for c in chosen if c.side == "long"]
    assert len(longs) == MAX_SAME_SIDE
    assert [c.pair for c in longs] == ["A3/USDT", "A2/USDT", "A1/USDT"]  # A5 zajęte przez short 0,9
    assert {c.pair for c in chosen if c.side == "short"} == {"A5/USDT", "B/USDT"}
    assert len({c.pair for c in chosen}) == len(chosen)


GOOD_WF = Backtest(n=100, hit_rate=0.62, mean_net=0.004, months=10, months_positive=7, mean_p=0.65)


def live(hits: int, n: int, net: float, p: float = 0.62) -> list[Settled]:
    return [Settled(i < hits, net, p) for i in range(n)]


@pytest.mark.parametrize(
    ("wf", "rows", "want"),
    [
        (Backtest(100, 0.59, 0.01, 10, 7, 0.6), [], Status.DISABLED),  # trafność < 60%
        (Backtest(100, 0.6, 0.01, 10, 7, 0.65), [], Status.TEST),  # równo 60%, tolerancja 0,05
        (Backtest(100, 0.7, 0.0, 10, 7, 0.65), [], Status.DISABLED),  # wynik równo 0
        (Backtest(WINDOW - 1, 0.7, 0.01, 10, 7, 0.65), [], Status.DISABLED),  # za mało przypadków
        # audyt 13.12.2026, ustalenie 2: pewność 0,82 przy trafności 0,62 = pewność zawyżona
        (Backtest(376, 0.62, 0.08, 10, 7, 0.82), [], Status.DISABLED),
        (Backtest(376, 0.62, 0.08, 10, 7), [], Status.DISABLED),  # bez średniej pewności
        (GOOD_WF, [], Status.TEST),
        # stabilność w czasie (uzupełnienie S8 po S0): short 7 dni z derywatami, 6 z 13 miesięcy
        (Backtest(376, 0.62, 0.08, 13, 6, 0.65), [], Status.DISABLED),
        (Backtest(376, 0.62, 0.08, 5, 5, 0.65), [], Status.DISABLED),  # za mało miesięcy
        (Backtest(376, 0.62, 0.08, 10, 6, 0.65), [], Status.TEST),  # równo 60% miesięcy
        (GOOD_WF, live(29, 29, 0.01), Status.TEST),  # 29 < 30 na żywo
        (GOOD_WF, live(19, 30, 0.002), Status.CONFIRMED),  # 63,3%, wynik > 0, pewność 0,62
        (GOOD_WF, live(18, 30, 0.002), Status.CONFIRMED),  # równo 60%
        (GOOD_WF, live(17, 30, 0.002, 0.6), Status.TEST),  # 56,7%: nie wyłącza, nie potwierdza
        (GOOD_WF, live(16, 30, 0.002), Status.DISABLED),  # 53,3% < 55%
        (GOOD_WF, live(19, 30, 0.002, 0.75), Status.DISABLED),  # 63,3% < 0,75 − 0,05
        (GOOD_WF, live(20, 30, 0.0), Status.DISABLED),  # wynik równo 0
    ],
)
def test_governor_table(wf: Backtest, rows: list[Settled], want: Status) -> None:
    assert status(wf, rows) is want


def test_governor_uses_last_window_for_disable() -> None:
    history = (
        live(60, 60, 0.01) + [Settled(False, -0.01, 0.62)] * WINDOW
    )  # dobra historia, złe ostatnie 30
    assert status(GOOD_WF, history) is Status.DISABLED


def test_plan_object_guards_owner_condition() -> None:
    """Recenzja, ustalenie 3: `Plan` nie powstaje z pewnością < 0,60, wynikiem ≤ 0, NaN albo
    złą kolejnością poziomów, także z pominięciem `make_plan`."""
    good = _plan("ETH/USDT", "long", 0.7)
    with pytest.raises(ValueError, match="pewnością"):
        dataclasses.replace(good, confidence=0.5)
    with pytest.raises(ValueError, match="pewnością"):
        dataclasses.replace(good, expected_net=-0.01)
    with pytest.raises(ValueError, match="NaN"):
        dataclasses.replace(good, expected_net=float("nan"))
    with pytest.raises(ValueError, match="kolejności"):
        dataclasses.replace(good, stop=good.target2 * 2)


def test_select_counts_open_signals_in_side_limit() -> None:
    """Limit S10 obejmuje sygnały już aktywne i otwarte (błąd znaleziony testem zadania)."""
    plans = [_plan(f"A{i}/USDT", "long", 0.7 - i / 100) for i in range(3)]
    assert len(select(plans, busy_sides=["long", "long"])) == 1
    assert select(plans, busy_sides=["long"] * 3) == []
    assert len(select(plans, busy_sides=["short"] * 3)) == 3
