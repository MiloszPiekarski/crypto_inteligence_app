"""Silnik zdarzeniowy backtestu (roadmapa E11, ścieżka pracy, punkt 1; F-22, F-23).

Przebieg (decyzje asystenta, zgoda ogólna właściciela 04.12.2026; karta E11, D3):

1. Świece pary wczytane raz przez `MarketView(as_of=koniec testu)` (jedyne wejście danych
   rynkowych, ta sama semantyka co cechy i agenci), od początku historii potrzebnej
   strategii (`warmup_bars` świec przed początkiem testu).
2. Dla każdej świecy testu [t, t + 1 h), po kolei:
   a. decyzja w chwili t: strategia dostaje `DecisionContext` ze świecami zamkniętymi
      najpóźniej w t i ocenami znanymi w t;
   b. wykonanie zmiany pozycji na otwarciu świecy (cena `open`);
   c. przy otwartej pozycji SL i TP na high/low świecy, najpierw SL (świeca, która dotyka
      obu poziomów, jest rozliczona jako SL); przy luce przez SL wypełnienie po cenie
      otwarcia, TP zawsze po cenie TP;
   d. ujawnienie świecy (dopisanie do bufora strategii) i kapitał na zamknięciu.
3. Na koniec testu otwarta pozycja jest zamykana po ostatnim zamknięciu (z kosztami).

Krzywa kapitału i metryki obejmują okres z danymi: od otwarcia pierwszej świecy w zakresie
testu do zamknięcia ostatniej (audyt E11, P1: przy danych zaczynających się po `start`
CAGR i czas obsunięcia z nominalnego zakresu opisywałyby okres bez danych). Luki w środku
zakresu są liczone w `missing_bars` i opisane w wyniku API.

Pozycje tylko długie, cały kapitał, ilość ułamkowa. Koszty: każde wypełnienie po cenie
z poślizgiem (kupno ·(1 + s), sprzedaż ·(1 − s)) i z prowizją taker od wartości.
Porównanie z kup-i-trzymaj: ten sam przebieg ze strategią kup i trzymaj i tymi samymi kosztami.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from goatcash.backtest._impl.config import Costs, EmaCross, StrategyConfig
from goatcash.backtest._impl.context import (
    ASSESSMENT_MAX_AGE_MS,
    AssessmentPoint,
    Candle,
    DecisionContext,
    Tape,
)
from goatcash.backtest._impl.metrics import Metrics, compute
from goatcash.backtest._impl.strategies import (
    FLAT,
    LONG,
    AssessmentThresholdStrategy,
    BuyAndHoldStrategy,
    Strategy,
    build_strategy,
)
from goatcash.features.api import LookAheadError, MarketView, Pair, RefCandleSource
from goatcash.marketdata.api import HOUR_MS

ExitReason = Literal["signal", "stop_loss", "take_profit", "end_of_test"]
DEADLINE_EVERY = 512  # co ile świec silnik sprawdza limit czasu


class BacktestTimeoutError(RuntimeError):
    """Backtest przekroczył limit czasu (`deadline`)."""


class NoDataError(ValueError):
    """Brak świec pary w zakresie testu."""


class AssessmentSource(Protocol):
    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        """Oceny łączne E9 pary z `as_of ≥ since_ms`, zapisane najpóźniej w `known_until_ms`."""
        ...


class InMemoryAssessmentSource:
    def __init__(self, points: dict[Pair, Sequence[AssessmentPoint]]) -> None:
        self._points = points

    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        return [
            p
            for p in self._points.get(pair, [])
            if p.as_of_ms >= since_ms and p.known_at_ms <= known_until_ms
        ]


@dataclass(frozen=True, slots=True)
class Trade:
    """Zamknięta transakcja. `*_bar_ms` = początek świecy wypełnienia; `*_price` = cena rynkowa
    (otwarcie, SL, TP albo ostatnie zamknięcie), `*_fill` = cena z poślizgiem."""

    entry_bar_ms: int
    entry_price: float
    entry_fill: float
    exit_bar_ms: int
    exit_price: float
    exit_fill: float
    exit_reason: ExitReason
    quantity: float
    cost: float  # gotówka wydana na wejście (z prowizją)
    proceeds: float  # gotówka z wyjścia (po prowizji)

    @property
    def pnl(self) -> float:
        return self.proceeds - self.cost

    @property
    def ret(self) -> float:
        return self.proceeds / self.cost - 1.0


@dataclass(frozen=True, slots=True)
class Run:
    """Przebieg jednej strategii: krzywa kapitału (pierwszy punkt: otwarcie pierwszej świecy
    w zakresie testu, potem zamknięcie każdej świecy testu), transakcje, metryki."""

    times_ms: tuple[int, ...]
    equity: tuple[float, ...]
    trades: tuple[Trade, ...]
    metrics: Metrics
    decisions: int
    decisions_without_assessment: int | None  # tylko strategia oceny E9

    @property
    def final_capital(self) -> float:
        return self.equity[-1]


@dataclass(frozen=True, slots=True)
class BacktestResult:
    pair: Pair
    start_ms: int
    end_ms: int
    strategy: StrategyConfig
    costs: Costs
    initial_capital: float
    run: Run
    benchmark: Run  # kup i trzymaj z tymi samymi kosztami
    bars: int  # świece w zakresie testu
    missing_bars: int  # godziny zakresu bez świecy (przed danymi, luki, po danych)
    history_bars: int  # świece historii przed początkiem testu (rozgrzewka wskaźników)
    history_needed: int  # świece historii, których potrzebuje strategia (`warmup_bars`)
    data_start_ms: int  # otwarcie pierwszej świecy w zakresie (początek krzywej i metryk)
    data_end_ms: int  # zamknięcie ostatniej świecy w zakresie (koniec krzywej i metryk)


def _candles(view: MarketView, pair: Pair, since_ms: int) -> list[Candle]:
    df = view.bars(pair)
    out: list[Candle] = []
    for ts, o, h, lo, c, v in zip(
        df["ts"].to_list(),
        df["open"].to_list(),
        df["high"].to_list(),
        df["low"].to_list(),
        df["close"].to_list(),
        df["volume"].to_list(),
        strict=True,
    ):
        if ts >= since_ms:
            out.append(Candle(int(ts), float(o), float(h), float(lo), float(c), float(v)))
    return out


@dataclass(slots=True)
class _Open:
    entry_bar_ms: int
    entry_price: float
    entry_fill: float
    quantity: float
    cost: float
    stop: float | None
    take: float | None


def simulate(  # noqa: PLR0913 (wejście symulacji jawnie; kroki 2a–2d w jednej pętli)
    candles: Sequence[Candle],
    first: int,
    strategy: Strategy,
    *,
    start_ms: int,
    costs: Costs,
    capital: float,
    stop_loss: float | None = None,
    take_profit: float | None = None,
    assessments: Sequence[AssessmentPoint] = (),
    deadline: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> Run:
    """Przebieg strategii po świecach `candles[first:]` (świece `[:first]` to historia)."""
    tape = Tape()
    for c in candles[:first]:
        tape.reveal(c)
    reveal = sorted(assessments, key=lambda a: (max(a.known_at_ms, a.as_of_ms), a.as_of_ms))
    ai = 0
    fee, slip = costs.taker_fee, costs.slippage
    cash = capital
    pos: _Open | None = None
    times: list[int] = [start_ms]
    equity: list[float] = [capital]
    trades: list[Trade] = []
    held = 0

    def close(p: _Open, bar_ms: int, price: float, reason: ExitReason) -> float:
        fill = price * (1 - slip)
        proceeds = p.quantity * fill * (1 - fee)
        trades.append(
            Trade(
                p.entry_bar_ms,
                p.entry_price,
                p.entry_fill,
                bar_ms,
                price,
                fill,
                reason,
                p.quantity,
                p.cost,
                proceeds,
            )
        )
        return proceeds

    for k in range(first, len(candles)):
        c = candles[k]
        t = c.ts_ms
        if deadline is not None and (k - first) % DEADLINE_EVERY == 0 and clock() > deadline:
            raise BacktestTimeoutError("backtest przekroczył limit czasu")
        while ai < len(reveal) and max(reveal[ai].known_at_ms, reveal[ai].as_of_ms) <= t:
            tape.reveal_assessment(reveal[ai])
            ai += 1
        target = strategy.decide(DecisionContext(tape, t, in_position=pos is not None))
        if target == LONG and pos is None:
            fill = c.open * (1 + slip)
            qty = cash / (fill * (1 + fee))
            pos = _Open(
                t,
                c.open,
                fill,
                qty,
                cash,
                None if stop_loss is None else c.open * (1 - stop_loss),
                None if take_profit is None else c.open * (1 + take_profit),
            )
            cash = 0.0
        elif target == FLAT and pos is not None:
            cash += close(pos, t, c.open, "signal")
            pos = None
        if pos is not None:
            held += 1
            if pos.stop is not None and c.low <= pos.stop:
                cash += close(pos, t, min(c.open, pos.stop), "stop_loss")
                pos = None
            elif pos.take is not None and c.high >= pos.take:
                cash += close(pos, t, pos.take, "take_profit")
                pos = None
        tape.reveal(c)
        times.append(t + HOUR_MS)
        equity.append(cash if pos is None else pos.quantity * c.close)
    if pos is not None:
        last = candles[-1]
        cash += close(pos, last.ts_ms, last.close, "end_of_test")
        equity[-1] = cash
    n = len(candles) - first
    without = (
        strategy.without_assessment if isinstance(strategy, AssessmentThresholdStrategy) else None
    )
    return Run(
        times_ms=tuple(times),
        equity=tuple(equity),
        trades=tuple(trades),
        metrics=compute(times, equity, [tr.pnl for tr in trades], exposure=held / n if n else 0),
        decisions=n,
        decisions_without_assessment=without,
    )


def history_start_ms(strategy: StrategyConfig, start_ms: int) -> int:
    """Początek danych potrzebnych testowi: `start` minus historia rozgrzewki strategii."""
    return start_ms - build_strategy(strategy).warmup_bars * HOUR_MS


def run_backtest(  # noqa: PLR0913 (konfiguracja backtestu jawnie)
    source: RefCandleSource,
    pair: Pair,
    *,
    start_ms: int,
    end_ms: int,
    strategy: StrategyConfig,
    costs: Costs | None = None,
    initial_capital: float = 10_000.0,
    assessments: AssessmentSource | None = None,
    known_at_ms: int | None = None,
    deadline: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> BacktestResult:
    """Backtest strategii na parze w zakresie [start, end) (pełne godziny UTC, ms)."""
    if start_ms % HOUR_MS or end_ms % HOUR_MS:
        raise ValueError("granice testu muszą być pełnymi godzinami")
    if end_ms <= start_ms:
        raise ValueError("koniec testu musi być po początku")
    if not initial_capital > 0:
        raise ValueError("kapitał początkowy musi być dodatni")
    costs = costs or Costs()
    impl = build_strategy(strategy)
    history_ms = history_start_ms(strategy, start_ms)
    candles = _candles(MarketView(source, as_of=end_ms, known_at=known_at_ms), pair, history_ms)
    first = next((i for i, c in enumerate(candles) if c.ts_ms >= start_ms), len(candles))
    if first == len(candles):
        raise NoDataError(f"brak świec {pair} w zakresie testu")
    points: Sequence[AssessmentPoint] = ()
    if assessments is not None:
        points = assessments.assessment_points(
            pair, since_ms=start_ms - ASSESSMENT_MAX_AGE_MS, known_until_ms=end_ms
        )
        for p in points:
            if p.known_at_ms > end_ms:
                raise LookAheadError(f"{pair}: ocena {p.as_of_ms} zapisana po końcu testu")
    stops = strategy if isinstance(strategy, EmaCross) else None
    data_start_ms = candles[first].ts_ms
    common = {"start_ms": data_start_ms, "costs": costs, "capital": initial_capital}
    run = simulate(
        candles,
        first,
        impl,
        stop_loss=None if stops is None else stops.stop_loss,
        take_profit=None if stops is None else stops.take_profit,
        assessments=points,
        deadline=deadline,
        clock=clock,
        **common,  # pyright: ignore[reportArgumentType]
    )
    benchmark = simulate(
        candles,
        first,
        BuyAndHoldStrategy(),
        deadline=deadline,
        clock=clock,
        **common,  # pyright: ignore[reportArgumentType]
    )
    bars = len(candles) - first
    return BacktestResult(
        pair=pair,
        start_ms=start_ms,
        end_ms=end_ms,
        strategy=strategy,
        costs=costs,
        initial_capital=initial_capital,
        run=run,
        benchmark=benchmark,
        bars=bars,
        missing_bars=(end_ms - start_ms) // HOUR_MS - bars,
        history_bars=first,
        history_needed=impl.warmup_bars,
        data_start_ms=data_start_ms,
        data_end_ms=candles[-1].ts_ms + HOUR_MS,
    )
