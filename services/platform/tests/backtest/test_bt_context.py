"""Kontekst decyzji (`DecisionContext`, `Prefix`, `Tape`): dane tylko do chwili decyzji,
dostęp do wcześniejszych chwil zgodny z widokiem, błędy bufora (druga warstwa ochrony F-23:
kontekst sam sprawdza, że silnik nie ujawnił mu przyszłości)."""

from __future__ import annotations

import math

import pytest
from bt_helpers import T0, H

from goatcash.backtest.api import (
    AssessmentPoint,
    Candle,
    DecisionContext,
    Prefix,
    Tape,
    cagr,
    drawdowns,
    sortino,
)
from goatcash.features.api import LookAheadError


def _tape(n: int, *, skip: tuple[int, ...] = ()) -> Tape:
    t = Tape()
    for i in range(n):
        if i not in skip:
            t.reveal(Candle(T0 + i * H, 10.0 + i, 11.0 + i, 9.0 + i, 10.5 + i, 1.0))
    return t


def test_prefix_bounds() -> None:
    data = [1.0, 2.0, 3.0, 4.0]
    p = Prefix(data, 3)
    assert len(p) == 3
    assert (p[0], p[-1], p[-3]) == (1.0, 3.0, 1.0)
    assert p[:] == [1.0, 2.0, 3.0]
    assert p[1:10] == [2.0, 3.0]
    with pytest.raises(LookAheadError):
        p[3]
    with pytest.raises(IndexError):
        p[-4]
    assert list(p) == [1.0, 2.0, 3.0]  # iteracja kończy się na prefiksie


def test_tape_order_enforced() -> None:
    t = _tape(3)
    with pytest.raises(ValueError, match="nie po kolei"):
        t.reveal(Candle(T0, 1, 1, 1, 1, 1))


def test_context_rejects_future_in_buffer() -> None:
    """Bufor ze świecą zamykającą się po chwili decyzji albo z oceną nieznaną w tej chwili:
    kontekst się nie tworzy (silnik z błędem kolejności ujawniania zostałby zatrzymany)."""
    t = _tape(5)
    DecisionContext(t, T0 + 5 * H, in_position=False)
    with pytest.raises(LookAheadError):
        DecisionContext(t, T0 + 5 * H - 1, in_position=False)
    t.reveal_assessment(AssessmentPoint(T0 + 4 * H, T0 + 5 * H + 1, 0.6))
    with pytest.raises(LookAheadError):
        DecisionContext(t, T0 + 5 * H, in_position=False)


def test_candle_lookup_and_gaps() -> None:
    ctx = DecisionContext(_tape(6, skip=(2,)), T0 + 6 * H, in_position=True)
    assert ctx.in_position
    c = ctx.candle(T0 + 3 * H)
    assert c == Candle(T0 + 3 * H, 13.0, 14.0, 12.0, 13.5, 1.0)
    assert ctx.candle(T0 + 2 * H) is None  # luka
    assert ctx.candle(T0 - H) is None  # przed danymi
    assert ctx.candle(T0 + 5 * H) is not None  # ostatnia zamknięta (6:00)


def test_bars_at_earlier_moment() -> None:
    ctx = DecisionContext(_tape(6), T0 + 6 * H, in_position=False)
    assert ctx.bars()["ts"].to_list() == [T0 + i * H for i in range(6)]
    assert ctx.bars(T0 + 3 * H)["ts"].to_list() == [T0, T0 + H, T0 + 2 * H]
    assert ctx.bars(T0 + 3 * H - 1)["ts"].to_list() == [T0, T0 + H]


def test_assessment_at_earlier_moment_scans_known_only() -> None:
    """Ocena z wcześniejszej chwili: tylko znane w tej chwili (zapis i as_of), najnowsza po
    as_of, potem po zapisie; dwie w odwrotnej kolejności."""
    t = _tape(5)
    a1 = AssessmentPoint(T0 + 2 * H, T0 + 2 * H + 5, 0.55)
    a2 = AssessmentPoint(T0 + 3 * H, T0 + 4 * H, 0.65)  # zapisana godzinę po as_of
    a0 = AssessmentPoint(T0 + H, T0 + H, 0.45)
    for a in (a1, a2, a0):
        t.reveal_assessment(a)
    ctx = DecisionContext(t, T0 + 5 * H, in_position=False)
    assert ctx.assessment() == a2  # wiek dokładnie 2 h: aktualna
    assert ctx.assessment(T0 + 4 * H) == a2
    assert ctx.assessment(T0 + 4 * H - 1) == a1  # a2 jeszcze niezapisana
    assert ctx.assessment(T0 + 3 * H + 1) == a1
    assert ctx.assessment(T0 + 2 * H + 4) == a0  # a1 zapisana 5 ms po as_of
    assert ctx.assessment(T0 + H - 1) is None
    later = DecisionContext(t, T0 + 5 * H + 1, in_position=False)
    assert later.assessment() is None  # a2 ma 2 h i 1 ms


def test_metric_edges() -> None:
    assert sortino([]) is None
    assert sortino([0.1, 0.2]) is None  # brak strat: odchylenie w dół 0
    assert cagr([1.0, 1e300], 720) is None  # przekroczenie zakresu float
    assert drawdowns([100.0, 110.0, 99.0, 120.0]) == pytest.approx([0.0, 0.0, -0.1, 0.0])
    assert math.isclose(drawdowns([5.0])[0], 0.0)
