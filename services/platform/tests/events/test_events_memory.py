"""Pamięć zdarzeń (G10a `events-memory`, E10a-5, E10a-6): odpowiedniki bez wycieku
(właściwość: żaden odpowiednik z reakcją nieznaną w chwili `as_of`; replay = na żywo),
rozkład reakcji liczony ręcznie, faza reakcji „ile już w cenie”."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from goatcash.events.api import (
    MIN_ANALOGS,
    Analog,
    EventMemory,
    PastEvent,
    cosine,
    distribution,
    priced_in,
)

H = 3_600_000
DAY = 24 * H


def ev(i: int, ts: int, car: float, kind: str = "hack", regime: str = "spokój") -> PastEvent:
    return PastEvent(f"e{i}", ts, kind, (1.0, 0.1 * (i % 3)), regime, {DAY: car})


events_st = st.lists(
    st.tuples(st.integers(0, 400), st.floats(-0.3, 0.3, allow_nan=False)), min_size=0, max_size=40
)


@given(events_st, st.integers(0, 500))
def test_no_analog_from_the_future(items: list[tuple[int, float]], as_of_days: int) -> None:
    memory = EventMemory([ev(i, d * DAY, c) for i, (d, c) in enumerate(items)])
    as_of = as_of_days * DAY
    found = memory.analogs(
        kind="hack", vector=(1.0, 0.0), regime="spokój", as_of_ms=as_of, horizon_ms=DAY
    )
    assert all(a.event.ts_ms + DAY <= as_of for a in found)


@given(events_st, st.integers(0, 400))
def test_replay_equals_live(items: list[tuple[int, float]], as_of_days: int) -> None:
    """Dołożenie zdarzeń z przyszłości (albo z reakcją w toku) nie zmienia odpowiedników."""
    as_of = as_of_days * DAY
    past = [ev(i, d * DAY, c) for i, (d, c) in enumerate(items) if d * DAY + DAY <= as_of]
    full = EventMemory([ev(i, d * DAY, c) for i, (d, c) in enumerate(items)])
    live = EventMemory(past)
    kw = {"kind": "hack", "vector": (1.0, 0.0), "regime": "spokój", "as_of_ms": as_of}
    assert full.analogs(**kw, horizon_ms=DAY) == live.analogs(**kw, horizon_ms=DAY)  # type: ignore[arg-type]


def test_only_same_kind_and_similar_description() -> None:
    m = EventMemory(
        [
            ev(0, 0, 0.1),
            PastEvent("x", 0, "listing", (1.0, 0.0), "spokój", {DAY: 0.2}),
            PastEvent("y", 0, "hack", (0.0, 1.0), "spokój", {DAY: 0.2}),  # prostopadły opis
        ]
    )
    found = m.analogs(kind="hack", vector=(1.0, 0.0), regime="x", as_of_ms=10 * DAY, horizon_ms=DAY)
    assert [a.event.event_id for a in found] == ["e0"]


def test_same_regime_ranks_first() -> None:
    a = PastEvent("a", 0, "hack", (1.0, 0.0), "panika", {DAY: 0.1})
    b = PastEvent("b", DAY, "hack", (1.0, 0.0), "spokój", {DAY: 0.1})
    found = EventMemory([a, b]).analogs(
        kind="hack", vector=(1.0, 0.0), regime="panika", as_of_ms=10 * DAY, horizon_ms=DAY
    )
    assert [x.event.event_id for x in found] == ["a", "b"]


def test_distribution_by_hand() -> None:
    """CAR −0,10, −0,05, 0,02, 0,04, 0,09: mediana 0,02, kwartyle (inclusive) −0,05 i 0,04,
    spadki 2/5."""
    cars = [-0.10, -0.05, 0.02, 0.04, 0.09]
    analogs = [Analog(ev(i, 0, c), 1.0) for i, c in enumerate(cars)]
    d = distribution(analogs, DAY)
    assert d is not None
    assert (d.n, d.median, d.q25, d.q75, d.share_down) == (5, 0.02, -0.05, 0.04, 0.4)


def test_too_few_analogs_give_no_distribution() -> None:
    analogs = [Analog(ev(i, 0, 0.1), 1.0) for i in range(MIN_ANALOGS - 1)]
    assert distribution(analogs, DAY) is None
    assert priced_in(0.05, None) is None


@pytest.mark.parametrize(
    ("realized", "median", "expected"),
    [
        (0.05, 0.10, 0.5),
        (0.10, 0.10, 1.0),
        (0.30, 0.10, 2.0),
        (-0.05, 0.10, 0.0),
        (-0.03, -0.06, 0.5),
    ],
)
def test_priced_in(realized: float, median: float, expected: float) -> None:
    analogs = [Analog(ev(i, 0, median), 1.0) for i in range(MIN_ANALOGS)]
    assert priced_in(realized, distribution(analogs, DAY)) == pytest.approx(expected)


def test_flat_median_gives_no_phase() -> None:
    analogs = [Analog(ev(i, 0, 0.0), 1.0) for i in range(MIN_ANALOGS)]
    assert priced_in(0.05, distribution(analogs, DAY)) is None


def test_cosine_edge_cases() -> None:
    assert cosine((1.0, 0.0), (2.0, 0.0)) == pytest.approx(1.0)
    assert cosine((0.0, 0.0), (1.0, 0.0)) == 0.0
    assert cosine((1.0,), (1.0, 0.0)) == 0.0
