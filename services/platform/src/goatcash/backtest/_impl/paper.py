"""Strategia z panelu na koncie papierowym (Mózg AI BA7, ADR-0014 BA-16).

Konto nie ma własnego silnika. Odtwarza strategię tym samym backtestem co panel, od chwili
włączenia do ostatniej zapisanej godziny, więc zlecenia na koncie i w backteście nie mogą się
rozjechać. Decyzja na bieżącą godzinę jest już znana, ale cena jeszcze nie: takie zlecenie jest
„oczekujące” i dostaje cenę, gdy godzina się zamknie.

Na konto trafia tylko pomysł, który zarobił w backteście także przy podwojonej prowizji i poślizgu
(`paper_check`). To warunek wstępu, a nie dowód przewagi: wynik konta jest wirtualny.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from goatcash.backtest._impl.config import (
    SLIPPAGE,
    TAKER_FEE,
    Costs,
    Exits,
    Limits,
    Rebalance,
    Sizing,
    StrategyConfig,
)
from goatcash.backtest._impl.engine import (
    AssessmentSource,
    ExitReason,
    Run,
    run_backtest,
)
from goatcash.features.api import Pair, RefBar, RefCandleSource
from goatcash.marketdata.api import HOUR_MS

# Wyjścia w trakcie godziny: przed jej zamknięciem nieznane.
INTRABAR: frozenset[ExitReason] = frozenset(
    {"stop_loss", "take_profit", "trailing_stop", "liquidation"}
)


class PaperError(ValueError):
    """Pomysłu nie da się prowadzić na koncie papierowym."""


@dataclass(frozen=True, slots=True)
class PaperIdea:
    """Strategia z panelu: to samo, co przyjmuje `POST /v1/backtests`, bez zakresu dat."""

    pair: Pair
    strategy: StrategyConfig
    exits: Exits | None = None
    sizing: Sizing | None = None
    limits: Limits | None = None
    costs: Costs = field(default_factory=Costs)
    capital: float = 10_000.0

    def __post_init__(self) -> None:
        if isinstance(self.strategy, Rebalance):
            raise PaperError("rebalans zmienia wielkość pozycji w trakcie: konto go nie prowadzi")

    def run(  # noqa: PLR0913
        self,
        source: RefCandleSource,
        start_ms: int,
        end_ms: int,
        *,
        assessments: AssessmentSource | None = None,
        double_costs: bool = False,
        deadline: float | None = None,
    ) -> Run:
        costs = self.costs
        if double_costs:
            # Podwajamy co najmniej koszty domyślne: przy kosztach 0 podwojenie nic by nie
            # sprawdzało. Bez walidacji, bo wynik może przekroczyć limit pola w panelu.
            costs = Costs.model_construct(
                taker_fee=2 * max(costs.taker_fee, TAKER_FEE),
                slippage=2 * max(costs.slippage, SLIPPAGE),
            )
        return run_backtest(
            source,
            self.pair,
            start_ms=start_ms,
            end_ms=end_ms,
            strategy=self.strategy,
            costs=costs,
            initial_capital=self.capital,
            assessments=assessments,
            exits=self.exits,
            sizing=self.sizing,
            limits=self.limits,
            deadline=deadline,
        ).run


@dataclass(frozen=True, slots=True)
class PaperCheck:
    """Backtest pomysłu przy zwykłych i podwojonych kosztach."""

    capital: float
    normal: Run
    doubled: Run

    @property
    def refusal(self) -> str | None:
        """Powód odmowy; None = pomysł może wejść na konto."""
        if not self.normal.trades:
            return "w backteście nie było ani jednej transakcji"
        if self.normal.final_capital <= self.capital:
            return "strategia straciła w backteście"
        if self.doubled.final_capital <= self.capital:
            return "zysk znika przy podwojonych kosztach"
        return None


def paper_check(  # noqa: PLR0913
    idea: PaperIdea,
    source: RefCandleSource,
    start_ms: int,
    end_ms: int,
    *,
    assessments: AssessmentSource | None = None,
    deadline: float | None = None,
) -> PaperCheck:
    normal, doubled = (
        idea.run(
            source,
            start_ms,
            end_ms,
            assessments=assessments,
            double_costs=twice,
            deadline=deadline,
        )
        for twice in (False, True)
    )
    return PaperCheck(idea.capital, normal, doubled)


@dataclass(frozen=True, slots=True)
class PaperOrder:
    """Wirtualne zlecenie: `ts_ms` = początek godziny wypełnienia, `price` = cena rynkowa,
    `fill` = cena z poślizgiem."""

    ts_ms: int
    action: Literal["buy", "sell"]
    opens: bool
    quantity: float
    price: float
    fill: float
    reason: Literal["entry"] | ExitReason


@dataclass(frozen=True, slots=True)
class PaperAccount:
    until_ms: int  # koniec ostatniej zapisanej godziny: na tę chwilę jest stan konta
    orders: tuple[PaperOrder, ...]
    pending: tuple[PaperOrder, ...]  # decyzje na godzinę od `until_ms`; ceny jeszcze nieznane
    position: float  # ilość aktywa: > 0 długa, < 0 krótka
    equity: float  # po kosztach, gdyby pozycję zamknąć teraz
    equity_double_costs: float
    run: Run | None  # None: od włączenia nie zamknęła się żadna godzina


def new_account(idea: PaperIdea, started_ms: int) -> PaperAccount:
    """Konto, na którym nic się jeszcze nie wydarzyło."""
    return PaperAccount(started_ms, (), (), 0.0, idea.capital, idea.capital, None)


def orders_of(run: Run) -> tuple[PaperOrder, ...]:
    """Zlecenia przebiegu. Zamknięcie na końcu testu to rozliczenie, nie zlecenie."""
    out: list[PaperOrder] = []
    for t in run.trades:
        first, last = ("buy", "sell") if t.side == "long" else ("sell", "buy")
        out.append(
            PaperOrder(
                t.entry_bar_ms, first, True, t.quantity, t.entry_price, t.entry_fill, "entry"
            )
        )
        if t.exit_reason != "end_of_test":
            out.append(
                PaperOrder(
                    t.exit_bar_ms, last, False, t.quantity, t.exit_price, t.exit_fill, t.exit_reason
                )
            )
    return tuple(out)


class _WithNextHour:
    """Świece ze źródła i następna godzina, która stoi na ostatniej cenie."""

    def __init__(self, bars: Sequence[RefBar]) -> None:
        last = bars[-1]
        hour, price = last.ts_ms + HOUR_MS, last.close
        self._bars = [*bars, RefBar(hour, price, price, price, price, 0.0, hour)]

    def pairs(self) -> Sequence[Pair]:
        raise NotImplementedError("konto czyta jedną, znaną parę")

    def ref_bars(
        self, pair: Pair, *, close_until_ms: int, known_at_ms: int | None
    ) -> Sequence[RefBar]:
        return [b for b in self._bars if b.ts_ms + HOUR_MS <= close_until_ms]


def paper_account(  # noqa: PLR0913
    idea: PaperIdea,
    source: RefCandleSource,
    *,
    started_ms: int,
    now_ms: int,
    ends_ms: int | None = None,
    assessments: AssessmentSource | None = None,
    deadline: float | None = None,
) -> PaperAccount:
    """Stan konta włączonego w `started_ms` (pełna godzina), widziany w chwili `now_ms`.
    Od `ends_ms` konto nie robi już nic."""
    last_ms = now_ms if ends_ms is None else min(now_ms, ends_ms)
    bars = source.ref_bars(idea.pair, close_until_ms=last_ms, known_at_ms=None)
    until = bars[-1].ts_ms + HOUR_MS if bars else started_ms
    if until <= started_ms:
        # od włączenia nie zamknęła się jeszcze żadna godzina
        run = doubled = None
        until = started_ms
    else:
        run, doubled = (
            idea.run(
                source,
                started_ms,
                until,
                assessments=assessments,
                double_costs=twice,
                deadline=deadline,
            )
            for twice in (False, True)
        )
    pending: tuple[PaperOrder, ...] = ()
    ended = ends_ms is not None and now_ms >= ends_ms
    if not ended and bars and bars[-1].ts_ms + HOUR_MS == until and now_ms < until + HOUR_MS:
        ahead = idea.run(
            _WithNextHour(bars),
            started_ms,
            until + HOUR_MS,
            assessments=assessments,
            deadline=deadline,
        )
        pending = tuple(
            o for o in orders_of(ahead) if o.ts_ms == until and o.reason not in INTRABAR
        )
    orders = () if run is None else orders_of(run)
    position = 0.0
    if orders and orders[-1].opens:
        position = orders[-1].quantity if orders[-1].action == "buy" else -orders[-1].quantity
    return PaperAccount(
        until,
        orders,
        pending,
        position,
        idea.capital if run is None else run.final_capital,
        idea.capital if doubled is None else doubled.final_capital,
        run,
    )
