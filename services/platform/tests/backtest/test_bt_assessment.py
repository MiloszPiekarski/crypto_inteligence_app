"""Strategia „sygnał oceny łącznej E9 z progiem” (E11, zakres w ścieżce pracy, punkt 2).

Oceny znane w chwili decyzji t: `as_of ≤ t` i zapis `known_at ≤ t`, nie starsze niż 2 h
(reguła API E9); najnowsza = największe `as_of`, przy remisie później zapisana. Dane: oceny
zapisane w odwrotnej kolejności i oceny zapisane po chwili decyzji (lekcje E9), żeby mutacja
reguły wyboru albo czasu zapisu zmieniała transakcje.
"""

from __future__ import annotations

import pytest
from bt_helpers import PAIR, T0, H, source
from pydantic import ValidationError

from goatcash.backtest.api import (
    AssessmentPoint,
    AssessmentThreshold,
    Costs,
    InMemoryAssessmentSource,
    Run,
    run_backtest,
)
from goatcash.features.api import RefBar

N = 12
BARS = [
    RefBar(T0 + i * H, 100.0 + i, 101.0 + i, 99.0 + i, 100.5 + i, 1.0, T0 + (i + 1) * H)
    for i in range(N)
]
FREE = Costs(taker_fee=0.0, slippage=0.0)


def _run(points: list[AssessmentPoint], cfg: AssessmentThreshold | None = None) -> Run:
    return run_backtest(
        source(BARS),
        PAIR,
        start_ms=T0 + 2 * H,
        end_ms=T0 + N * H,
        strategy=cfg or AssessmentThreshold(),
        costs=FREE,
        assessments=InMemoryAssessmentSource({PAIR: points}),
    ).run


def at(i: int) -> int:
    return T0 + i * H


def test_threshold_hysteresis_and_trades_by_hand() -> None:
    """Oceny (as_of, zapis 5 min później, p_up): godz. 2: 0,60; 4: 0,52; 6: 0,49; 8: 0,56.
    Decyzja w t widzi ocenę zapisaną ≤ t, więc ocena z godz. 2 (zapis 2:05) działa od
    decyzji w godz. 3: wejście na otwarciu godz. 3 (103); 0,52 → bez zmiany; 0,49 (zapis 6:05)
    → wyjście na otwarciu godz. 7 (107); 0,56 (zapis 8:05) → wejście w godz. 9 (109),
    w godz. 11 ocena z 8:00 ma 3 h → wyjście sygnałem na otwarciu godz. 11 (111,0). Oceny
    starsze niż 2 h wygasają: ocena z godz. 4
    w decyzji o 7:00 ma 3 h, a ocena z 6:00 jest już znana (6:05)."""
    five = 300_000
    pts = [
        AssessmentPoint(at(8), at(8) + five, 0.56),
        AssessmentPoint(at(6), at(6) + five, 0.49),
        AssessmentPoint(at(4), at(4) + five, 0.52),
        AssessmentPoint(at(2), at(2) + five, 0.60),
    ]
    # między ocenami (np. godz. 5, 9–11 bez nowych ocen) ocena ma ≤ 2 h, potem wygasa:
    # decyzje 3, 4, 5, 6 (oceny 2:00, 2:00 wiek 2 h, 4:00, 4:00), 7 (6:00), 8 (6:00 wiek 2 h),
    # 9 (8:00), 10 (8:00 wiek 2 h), 11 (brak: wiek 3 h → brak pozycji)
    run = _run(pts)
    got = [
        (t.entry_bar_ms, t.entry_price, t.exit_bar_ms, t.exit_price, t.exit_reason)
        for t in run.trades
    ]
    assert got == [
        (at(3), 103.0, at(7), 107.0, "signal"),
        (at(9), 109.0, at(11), 111.0, "signal"),
    ]
    # decyzje bez aktualnej oceny: godz. 2 (ocena z 2:00 zapisana dopiero 2:05) i godz. 11
    assert run.decisions_without_assessment == 2
    assert run.decisions == N - 2


def test_assessment_written_after_decision_is_not_used() -> None:
    """Ocena z as_of = t zapisana 1 ms po t nie istnieje dla decyzji w t."""
    pts = [AssessmentPoint(at(3), at(3) + 1, 0.9)]
    run = _run(pts)
    assert run.trades[0].entry_bar_ms == at(4)


def test_backdated_assessment_used_from_as_of() -> None:
    """Drugi audyt E11, U9: ocena zapisana przed swoim `as_of` (zapis w godz. 1, as_of
    w godz. 3) jest ujawniana dopiero od as_of (warstwa silnika: max(zapis, as_of) ≤ t), bez
    błędu drugiej warstwy (kontekst odrzuca ocenę z as_of po chwili decyzji)."""
    pts = [AssessmentPoint(at(3), at(1), 0.9)]
    run = _run(pts)
    assert run.trades[0].entry_bar_ms == at(3)
    assert run == _run([AssessmentPoint(at(3), at(3), 0.9)])


def test_latest_by_as_of_with_reverse_order_and_tie() -> None:
    """Dwie oceny znane od tej samej chwili (godz. 3): starsza 0,9 i nowsza 0,4, podane
    odwrotnie: decyzja bierze nowszą (brak wejścia). Remis as_of: bierze później zapisaną."""
    pts = [AssessmentPoint(at(3), at(3), 0.4), AssessmentPoint(at(2), at(3), 0.9)]
    assert _run(pts).trades == ()
    pts = [AssessmentPoint(at(3), at(3) + 2, 0.9), AssessmentPoint(at(3), at(3) + 1, 0.4)]
    assert _run(pts).trades[0].entry_bar_ms == at(4)
    pts = [AssessmentPoint(at(3), at(3) + 1, 0.4), AssessmentPoint(at(3), at(3) + 2, 0.9)]
    assert _run(pts).trades[0].entry_bar_ms == at(4)


def test_stale_and_null_assessment_mean_no_position() -> None:
    """Ocena sprzed 2 h jest aktualna, sprzed 2 h i 1 ms nie; `p_up` null = brak kierunku."""
    pts = [AssessmentPoint(at(2), at(2), 0.9)]
    run = _run(pts)
    # wejście w godz. 2, wyjście w godz. 5 (ocena ma wtedy 3 h)
    assert [(t.entry_bar_ms, t.exit_bar_ms) for t in run.trades] == [(at(2), at(5))]
    assert run.decisions_without_assessment == N - 2 - 3
    pts = [AssessmentPoint(at(2), at(2), 0.9), AssessmentPoint(at(3), at(3), None)]
    run = _run(pts)
    assert [(t.entry_bar_ms, t.exit_bar_ms) for t in run.trades] == [(at(2), at(3))]


def test_thresholds_inclusive() -> None:
    """Progi włącznie: p_up = 0,55 → wejście, p_up = 0,50 → wyjście (domyślne progi)."""
    pts = [AssessmentPoint(at(3), at(3), 0.55), AssessmentPoint(at(5), at(5), 0.5)]
    run = _run(pts)
    assert [(t.entry_bar_ms, t.exit_bar_ms) for t in run.trades] == [(at(3), at(5))]


def test_thresholds_validated() -> None:
    with pytest.raises(ValidationError):
        AssessmentThreshold(enter_above=0.5, exit_below=0.5)
    with pytest.raises(ValidationError):
        AssessmentThreshold(enter_above=1.0)
    cfg = AssessmentThreshold(enter_above=0.95, exit_below=0.2)
    pts = [AssessmentPoint(at(i), at(i), 0.9) for i in range(N)]
    assert _run(pts, cfg).trades == ()
