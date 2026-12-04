"""G11p / F-23: strategia-pułapka nie ma dostępu do przyszłej ceny (błąd silnika w 100%
przypadków), a dane widziane przez strategię = `MarketView(as_of=t)`.

Każda pułapka próbuje w losowej chwili decyzji (Hypothesis) sięgnąć po dane z przyszłości
inną drogą; każdy przebieg musi skończyć się `LookAheadError` z silnika. Osobno: bufor
strategii w chwili t jest dokładnie widokiem `MarketView(as_of=t)` (świece zamknięte ≤ t),
a zmiana świec po chwili t nie zmienia niczego, co silnik zrobił przed t.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence

import polars as pl
import pytest
from bt_helpers import PAIR, T0, H, random_bars, source
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    AssessmentPoint,
    AssessmentThreshold,
    BuyAndHold,
    Candle,
    DecisionContext,
    EmaCross,
    InMemoryAssessmentSource,
    Target,
    simulate,
)
from goatcash.backtest.api import Costs as CostsCfg
from goatcash.backtest.api import run_backtest as run
from goatcash.features.api import LookAheadError, MarketView, Pair, RefBar

BARS = random_bars(5, 24 * 30)
START = T0 + 24 * 5 * H
END = T0 + 24 * 30 * H
STEPS = (END - START) // H


class Trap:
    """Strategia, która w kroku `step` wykonuje `cheat(ctx)` (do tego czasu kup i trzymaj)."""

    warmup_bars = 0

    def __init__(self, step: int, cheat: Callable[[DecisionContext], object]) -> None:
        self.step = step
        self.cheat = cheat
        self.calls = 0

    def decide(self, ctx: DecisionContext) -> Target | None:
        self.calls += 1
        if self.calls - 1 == self.step:
            self.cheat(ctx)
        return "long"


def _candles(bars: list[RefBar]) -> list[Candle]:
    return [Candle(b.ts_ms, b.open, b.high, b.low, b.close, b.volume) for b in bars]


def _run_trap(trap: Trap, assessments: Sequence[AssessmentPoint] = ()) -> None:
    candles = _candles(BARS)
    first = next(i for i, c in enumerate(candles) if c.ts_ms >= START)
    simulate(
        candles,
        first,
        trap,
        start_ms=START,
        costs=CostsCfg(),
        capital=1000.0,
        assessments=assessments,
    )


STEP = st.integers(0, STEPS - 1)


@settings(max_examples=200, deadline=None)
@given(step=STEP, k=st.integers(0, 24 * 40))
def test_trap_future_candle(step: int, k: int) -> None:
    """Świeca zamykająca się po chwili decyzji (k = 0: świeca, której otwarcie jest ceną
    wykonania tej decyzji, jeszcze niezamknięta)."""
    trap = Trap(step, lambda ctx: ctx.candle(ctx.as_of_ms + k * H))
    with pytest.raises(LookAheadError):
        _run_trap(trap)
    assert trap.calls == step + 1


@settings(max_examples=200, deadline=None)
@given(step=STEP, k=st.integers(0, 24 * 40))
def test_trap_index_beyond_known(step: int, k: int) -> None:
    """Indeks za ostatnią znaną świecą (zamknięcie i otwarcie następnej)."""
    which = random.Random(k).choice(["close", "open", "high", "low", "ts"])
    trap = Trap(step, lambda ctx: getattr(ctx, which)[len(ctx.close) + k])
    with pytest.raises(LookAheadError):
        _run_trap(trap)


@settings(max_examples=200, deadline=None)
@given(step=STEP, dt=st.integers(1, 24 * 40 * H))
def test_trap_future_view(step: int, dt: int) -> None:
    """Widok świec z chwili po decyzji (także o 1 ms później)."""
    trap = Trap(step, lambda ctx: ctx.bars(ctx.as_of_ms + dt))
    with pytest.raises(LookAheadError):
        _run_trap(trap)


@settings(max_examples=200, deadline=None)
@given(step=STEP, dt=st.integers(1, 24 * 40 * H))
def test_trap_future_assessment(step: int, dt: int) -> None:
    """Ocena łączna z chwili po decyzji (dane ocen istnieją także w przyszłości)."""
    points = [AssessmentPoint(START + i * H, START + i * H + 300_000, 0.6) for i in range(STEPS)]
    trap = Trap(step, lambda ctx: ctx.assessment(ctx.as_of_ms + dt))
    with pytest.raises(LookAheadError):
        _run_trap(trap, points)


class _FutureSource:
    """Źródło, które dokłada świecę spoza widoku (błąd źródła danych)."""

    def __init__(self, bars: list[RefBar], extra: int) -> None:
        self._bars = bars
        self._extra = extra

    def pairs(self) -> Sequence[Pair]:
        return [PAIR]

    def ref_bars(
        self, pair: Pair, *, close_until_ms: int, known_at_ms: int | None
    ) -> Sequence[RefBar]:
        ok = [b for b in self._bars if b.ts_ms + H <= close_until_ms]
        nxt = close_until_ms - H + self._extra * H
        return [*ok, RefBar(nxt, 1.0, 1.0, 1.0, 1.0, 1.0, nxt)]


@settings(max_examples=50, deadline=None)
@given(extra=st.integers(1, 100))
def test_trap_source_with_future_candle(extra: int) -> None:
    with pytest.raises(LookAheadError):
        run(
            _FutureSource(BARS, extra),
            PAIR,
            start_ms=START,
            end_ms=END - 24 * H,
            strategy=BuyAndHold(),
        )


def test_trap_assessment_source_known_after_end() -> None:
    class Late(InMemoryAssessmentSource):
        def assessment_points(
            self, pair: Pair, *, since_ms: int, known_until_ms: int
        ) -> Sequence[AssessmentPoint]:
            return [AssessmentPoint(known_until_ms - H, known_until_ms + 1, 0.9)]

    with pytest.raises(LookAheadError):
        run(
            source(BARS),
            PAIR,
            start_ms=START,
            end_ms=END,
            strategy=AssessmentThreshold(),
            assessments=Late({}),
        )


class Recorder:
    """Zapisuje bufor kontekstu w wybranych krokach i ocenę zwróconą przez kontekst."""

    warmup_bars = 0

    def __init__(self, steps: set[int]) -> None:
        self.steps = steps
        self.calls = 0
        self.seen: list[tuple[int, pl.DataFrame, list[float], AssessmentPoint | None]] = []

    def decide(self, ctx: DecisionContext) -> Target | None:
        if self.calls in self.steps:
            self.seen.append((ctx.as_of_ms, ctx.bars(), list(ctx.close[:]), ctx.assessment()))
        self.calls += 1
        return None


@settings(max_examples=30, deadline=None)
@given(
    steps=st.sets(st.integers(0, STEPS - 1), min_size=1, max_size=8),
    gaps=st.sets(st.integers(24 * 3, 24 * 30 - 1), max_size=20),
    seed=st.integers(0, 1000),
)
def test_context_equals_market_view(steps: set[int], gaps: set[int], seed: int) -> None:
    """Bufor w chwili t = `MarketView(source, as_of=t).bars(pair)` (także z lukami w danych,
    które przesuwają indeksy), ocena = najnowsza znana w t, nie starsza niż 2 h (wzorzec:
    przegląd listy w teście)."""
    bars = random_bars(seed, 24 * 30, gaps=tuple(sorted(gaps)))
    rnd = random.Random(seed)
    points = [
        AssessmentPoint(START + i * H, START + i * H + rnd.choice([1, 300_000, 2 * H]), 0.5)
        for i in range(-3, STEPS)
        if rnd.random() < 0.7
    ]
    rnd.shuffle(points)  # kolejność źródła bez znaczenia
    candles = _candles(bars)
    first = next(i for i, c in enumerate(candles) if c.ts_ms >= START)
    rec = Recorder(steps)
    simulate(
        candles,
        first,
        rec,
        start_ms=START,
        costs=CostsCfg(),
        capital=1000.0,
        assessments=points,
    )
    src = source(bars)
    assert len(rec.seen) == len({s for s in steps if s < len(candles) - first})
    for as_of, df, closes, got in rec.seen:
        want = MarketView(src, as_of=as_of).bars(PAIR)
        assert df.equals(want)
        assert closes == want["close"].to_list()
        known = [p for p in points if p.known_at_ms <= as_of and p.as_of_ms <= as_of]
        best = max(known, key=lambda p: (p.as_of_ms, p.known_at_ms), default=None)
        if best is not None and as_of - best.as_of_ms > 2 * H:
            best = None
        assert got == best


@settings(max_examples=40, deadline=None)
@given(cut=st.integers(24 * 6, 24 * 29), seed=st.integers(0, 1000))
def test_future_changes_do_not_change_the_past(cut: int, seed: int) -> None:
    """Dane A i B równe do świecy `cut` (wyłącznie), dalej inne: kapitał na zamknięciach
    świec przed `cut` i transakcje zamknięte przed `cut` identyczne (EMA z SL i TP)."""
    a = random_bars(seed, 24 * 30, vol=0.012)
    b = a[:cut] + random_bars(seed + 1, 24 * 30, vol=0.012)[cut:]
    cfg = EmaCross(fast=5, slow=13, stop_loss=0.02, take_profit=0.03)
    ra = run(source(a), PAIR, start_ms=START, end_ms=END, strategy=cfg).run
    rb = run(source(b), PAIR, start_ms=START, end_ms=END, strategy=cfg).run
    cut_ms = T0 + cut * H
    n = sum(1 for t in ra.times_ms if t <= cut_ms)
    assert ra.equity[:n] == rb.equity[:n]
    done_a = [t for t in ra.trades if t.exit_bar_ms < cut_ms]
    done_b = [t for t in rb.trades if t.exit_bar_ms < cut_ms]
    assert done_a == done_b
    assert len(ra.trades) > 0
