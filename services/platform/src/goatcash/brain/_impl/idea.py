"""Pomysł na koncie papierowym (BA7, ADR-0014 BA-16): strategia z generatora działa dalej na żywo.

Konto nie ma własnego silnika. Co godzinę odtwarza strategię tym samym backtestem co panel, od
chwili włączenia konta do teraz, więc zlecenia na koncie i w backteście nie mogą się rozjechać.
Bieżąca godzina jest znana tylko z ceny otwarcia: tyle wystarcza, żeby zlecenie z decyzji
pojawiło się od razu. SL, TP i trailing stop z tej godziny pojawiają się po jej zamknięciu.

Na konto trafia tylko pomysł, który zarobił w backteście także przy podwojonej prowizji i poślizgu
(`check`). To warunek wstępu, a nie dowód przewagi: wynik konta jest wirtualny.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from goatcash.backtest.api import (
    AssessmentSource,
    Costs,
    ExitReason,
    Exits,
    Limits,
    Rebalance,
    Run,
    Sizing,
    StrategyConfig,
    run_backtest,
)
from goatcash.features.api import Pair, RefBar, RefCandleSource
from goatcash.marketdata.api import HOUR_MS

# Wyjścia w trakcie godziny: przed jej zamknięciem nie wiadomo, które było pierwsze.
INTRABAR: frozenset[ExitReason] = frozenset(
    {"stop_loss", "take_profit", "trailing_stop", "liquidation"}
)


class IdeaError(ValueError):
    """Pomysłu nie da się prowadzić na koncie papierowym."""


@dataclass(frozen=True, slots=True)
class Idea:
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
            raise IdeaError("rebalans zmienia wielkość pozycji w trakcie: konto go nie prowadzi")

    def run(
        self,
        source: RefCandleSource,
        start_ms: int,
        end_ms: int,
        *,
        assessments: AssessmentSource | None = None,
        double_costs: bool = False,
    ) -> Run:
        costs = self.costs
        if double_costs:
            # bez walidacji: podwojony koszt może przekroczyć limit pola w panelu
            costs = Costs.model_construct(
                taker_fee=2 * costs.taker_fee, slippage=2 * costs.slippage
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
        ).run


@dataclass(frozen=True, slots=True)
class Check:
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


def check(
    idea: Idea,
    source: RefCandleSource,
    start_ms: int,
    end_ms: int,
    *,
    assessments: AssessmentSource | None = None,
) -> Check:
    normal, doubled = (
        idea.run(source, start_ms, end_ms, assessments=assessments, double_costs=twice)
        for twice in (False, True)
    )
    return Check(idea.capital, normal, doubled)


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
    orders: tuple[PaperOrder, ...]
    position: float  # ilość aktywa: > 0 długa, < 0 krótka
    equity: float  # po kosztach, gdyby pozycję zamknąć teraz
    equity_double_costs: float


def orders_of(run: Run, *, open_hour_ms: int | None = None) -> tuple[PaperOrder, ...]:
    """Zlecenia przebiegu. Zamknięcie na końcu testu to rozliczenie, nie zlecenie.
    `open_hour_ms`: trwająca godzina, z której nie znamy jeszcze wyjść w trakcie."""
    out: list[PaperOrder] = []
    for t in run.trades:
        first, last = ("buy", "sell") if t.side == "long" else ("sell", "buy")
        out.append(
            PaperOrder(
                t.entry_bar_ms, first, True, t.quantity, t.entry_price, t.entry_fill, "entry"
            )
        )
        unknown = t.exit_bar_ms == open_hour_ms and t.exit_reason in INTRABAR
        if t.exit_reason != "end_of_test" and not unknown:
            out.append(
                PaperOrder(
                    t.exit_bar_ms, last, False, t.quantity, t.exit_price, t.exit_fill, t.exit_reason
                )
            )
    return tuple(out)


class _WithOpenHour:
    """Świece ze źródła i trwająca godzina, z której znamy tylko cenę otwarcia."""

    def __init__(self, source: RefCandleSource, pair: Pair, hour_ms: int, price: float) -> None:
        self._source, self._pair = source, pair
        self._bar = RefBar(hour_ms, price, price, price, price, 0.0, hour_ms)

    def pairs(self) -> Sequence[Pair]:
        return self._source.pairs()

    def ref_bars(
        self, pair: Pair, *, close_until_ms: int, known_at_ms: int | None
    ) -> Sequence[RefBar]:
        hour = self._bar.ts_ms
        closed = self._source.ref_bars(
            pair, close_until_ms=min(close_until_ms, hour), known_at_ms=known_at_ms
        )
        now = pair == self._pair and close_until_ms >= hour + HOUR_MS
        return [*closed, self._bar] if now else closed


def paper_account(  # noqa: PLR0913
    idea: Idea,
    source: RefCandleSource,
    *,
    started_ms: int,
    hour_ms: int,
    open_price: float,
    assessments: AssessmentSource | None = None,
) -> PaperAccount:
    """Stan konta w godzinie zaczynającej się w `hour_ms`, z ceną jej otwarcia."""
    if hour_ms < started_ms:
        raise IdeaError("konto jeszcze nie działa")
    closed = source.ref_bars(idea.pair, close_until_ms=hour_ms, known_at_ms=None)
    if not closed or closed[-1].ts_ms != hour_ms - HOUR_MS:
        # decyzja bez tej świecy byłaby inna niż w backteście, który ją zobaczy
        raise IdeaError("poprzednia godzina nie jest jeszcze zapisana")
    live = _WithOpenHour(source, idea.pair, hour_ms, open_price)
    end = hour_ms + HOUR_MS
    run = idea.run(live, started_ms, end, assessments=assessments)
    doubled = idea.run(live, started_ms, end, assessments=assessments, double_costs=True)
    orders = orders_of(run, open_hour_ms=hour_ms)
    position = 0.0
    if orders and orders[-1].opens:
        position = orders[-1].quantity if orders[-1].action == "buy" else -orders[-1].quantity
    return PaperAccount(orders, position, run.final_capital, doubled.final_capital)
