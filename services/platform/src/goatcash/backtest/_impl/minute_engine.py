"""Silnik zdarzeniowy na minutach (Mózg AI, krok M2, decyzja M47).

Strategia dostaje zdarzenia w kolejności chwili, od której są znane (`known_at_ms`), i odpowiada
zleceniami; ten sam interfejs posłuży procesowi na żywo (M4–M7). Rozliczenia w księdze
`bot_core.PositionBook` (`Decimal`), prowizje z `FeeTable`, wypełnienia z `fills`.

Zasady (karta M2, G20b):
- **Brak zaglądania w przyszłość:** świeca minuty `t` jest znana od `known_at_ms` (dane na żywo:
  czas odbioru; archiwum: `t + 65 s`, decyzja M44). Strategia widzi tylko zdarzenia znane do
  chwili decyzji, a jej zlecenie działa od `chwila decyzji + latency_ms`.
- **Market** wypełnia się na otwarciu pierwszej minuty zaczynającej się nie wcześniej niż
  aktywacja zlecenia: cena odniesienia = otwarcie, odległość z arkusza tej pary znanego przed
  aktywacją (`book_1m`) albo z prawa pierwiastka (parametry pary), prowizja taker. Część, której
  arkusz nie przyjął, przepada (IOC) i jest liczona w `unfilled`.
- **Stop** (market po przekroczeniu): uruchamia dotknięcie w minucie po aktywacji, cena
  odniesienia = gorsza ze stopu i otwarcia (luka), potem poślizg jak przy market.
- **Limit** wypełnia się po cenie limitu z prowizją maker, gdy cena minuty przejdzie przez limit.
- **reduce_only:** zlecenie tylko zmniejsza pozycję; przy płaskiej pozycji (albo w tę samą
  stronę) czeka, a większe od pozycji jest przycinane do niej.
- **OCO:** zlecenia z tą samą grupą `oco` anulują się nawzajem po wypełnieniu jednego. Gdy
  w jednej minucie uruchomiłby się stop i limit z tej samej grupy, wygrywa stop („świeca
  z obiema barierami = stop”).
- **Funding** z archiwum rozliczany w chwili zdarzenia na otwartej pozycji kontraktu.
- **Okna krachów** (decyzja M13): odległość wypełnienia ×10.
"""

from __future__ import annotations

import heapq
import itertools
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Literal, Protocol

from goatcash.backtest._impl.fills import (
    BookLevels,
    limit_fills,
    market_fill_from_book,
    market_fill_sqrt,
    stop_reference,
)
from goatcash.bot_core.api import FeeTable, Fill, Instrument, PositionBook

MINUTE_MS = 60_000
ARCHIVE_KNOWN_AFTER_MS = MINUTE_MS + 5_000  # decyzja M44
ZERO = Decimal(0)
OrderKind = Literal["market", "limit", "stop"]
Side = Literal["buy", "sell"]


@dataclass(frozen=True, slots=True)
class Bar:
    instrument: Instrument
    ts_ms: int  # początek minuty
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal  # waluta bazowa
    known_at_ms: int

    @classmethod
    def archived(  # noqa: PLR0913, PLR0917
        cls,
        instrument: Instrument,
        ts_ms: int,
        open_: Decimal,
        high: Decimal,
        low: Decimal,
        close: Decimal,
        volume: Decimal,
    ) -> Bar:
        """Świeca z archiwum REST: znana od `ts + 65 s` (decyzja M44)."""
        return cls(
            instrument, ts_ms, open_, high, low, close, volume, ts_ms + ARCHIVE_KNOWN_AFTER_MS
        )


@dataclass(frozen=True, slots=True)
class BookEvent:
    instrument: Instrument
    levels: BookLevels
    known_at_ms: int


@dataclass(frozen=True, slots=True)
class FundingEvent:
    instrument: Instrument
    ts_ms: int  # chwila rozliczenia (i znajomości) stawki
    rate: Decimal
    mark: Decimal

    @property
    def known_at_ms(self) -> int:
        return self.ts_ms


Event = Bar | BookEvent | FundingEvent


@dataclass(frozen=True, slots=True)
class SqrtParams:
    """Parametry modelu bez arkusza dla pary (z mediany `book_1m` i historii)."""

    half_spread: Decimal
    sigma_daily: Decimal
    daily_volume: Decimal  # waluta kwotowania


@dataclass(frozen=True, slots=True)
class Order:
    instrument: Instrument
    side: Side
    kind: OrderKind
    qty: Decimal
    price: Decimal | None = None  # limit albo stop
    oco: str | None = None
    reduce_only: bool = False  # tylko zmniejsza pozycję (nigdy jej nie otwiera ani nie odwraca)
    tag: str = ""


@dataclass(slots=True)
class _Live:
    id: int
    order: Order
    active_from_ms: int


@dataclass(frozen=True, slots=True)
class ExecutedFill:
    order_id: int
    tag: str
    fill: Fill
    model: str  # "book", "sqrt" albo "limit"
    unfilled_qty: Decimal


class Context:
    """Widok strategii: tylko zdarzenia znane do chwili decyzji i stan księgi."""

    def __init__(self, engine: MinuteEngine) -> None:
        self._engine = engine

    @property
    def now_ms(self) -> int:
        return self._engine.now_ms

    def bars(self, instrument: Instrument) -> Sequence[Bar]:
        return self._engine.history.get(instrument, ())

    def position(self, instrument: Instrument) -> Decimal:
        return self._engine.book.position(instrument).qty

    def open_orders(self) -> list[tuple[int, Order]]:
        return [(live.id, live.order) for live in self._engine.orders]

    def cancel(self, order_id: int) -> None:
        self._engine.orders = [o for o in self._engine.orders if o.id != order_id]

    def submit(self, order: Order) -> int:
        return self._engine.submit(order)


class EventStrategy(Protocol):
    def on_event(self, event: Event, ctx: Context) -> None: ...


@dataclass(slots=True)
class EngineResult:
    book: PositionBook
    fills: list[ExecutedFill]
    equity: list[tuple[int, Decimal]]  # (koniec minuty, kapitał po zamknięciach minut)
    unfilled_qty: Decimal
    models: dict[str, int] = field(default_factory=dict[str, int])


_KIND_RANK = {"FundingEvent": 0, "BookEvent": 1, "Bar": 2}


def order_key(event: Event) -> tuple[int, int, str, str, str, int]:
    inst = event.instrument
    ts = event.ts_ms if isinstance(event, Bar | FundingEvent) else event.known_at_ms
    rank = _KIND_RANK[type(event).__name__]
    return (event.known_at_ms, rank, inst.exchange, inst.symbol, inst.market, ts)


class MinuteEngine:
    def __init__(  # noqa: PLR0913
        self,
        fees: FeeTable,
        *,
        latency_ms: int = 500,
        cash: Decimal = ZERO,
        sqrt_params: dict[Instrument, SqrtParams] | None = None,
        crash_windows: Iterable[tuple[int, int]] = (),
        book_max_age_ms: int = 2 * MINUTE_MS,
        history_limit: int | None = None,
        equity_every_ms: int = MINUTE_MS,
    ) -> None:
        if latency_ms < 0:
            raise ValueError("opóźnienie nie może być ujemne")
        self.fees = fees
        self.latency_ms = latency_ms
        self.book = PositionBook(cash=cash)
        self.sqrt_params = sqrt_params or {}
        self.crash_windows = list(crash_windows)
        self.book_max_age_ms = book_max_age_ms
        # długie przebiegi (lata minut): ograniczona historia w pamięci, kapitał rzadziej
        self.history_limit = history_limit
        if equity_every_ms < MINUTE_MS or equity_every_ms % MINUTE_MS:
            raise ValueError("odstęp zapisu kapitału: wielokrotność minuty")
        self.equity_every_ms = equity_every_ms
        self.now_ms = 0
        self.orders: list[_Live] = []
        self.history: dict[Instrument, deque[Bar]] = {}
        self.books: dict[Instrument, BookEvent] = {}
        self.fills: list[ExecutedFill] = []
        self.unfilled = ZERO
        self.models: dict[str, int] = {}
        self._ids = itertools.count(1)

    def submit(self, order: Order) -> int:
        if order.qty <= 0:
            raise ValueError("ilość zlecenia musi być dodatnia")
        if order.kind != "market" and (order.price is None or order.price <= 0):
            raise ValueError(f"zlecenie {order.kind} wymaga dodatniej ceny")
        live = _Live(next(self._ids), order, self.now_ms + self.latency_ms)
        self.orders.append(live)
        return live.id

    def _crash(self, ts_ms: int) -> bool:
        return any(start <= ts_ms < end for start, end in self.crash_windows)

    def _market_price(
        self, live: _Live, reference: Decimal, ts_ms: int
    ) -> tuple[Decimal, Decimal, str]:
        """(cena, wypełniona ilość, model) zlecenia market/stop wokół ceny odniesienia."""
        order = live.order
        notional = order.qty * reference
        crash = self._crash(ts_ms)
        known = self.books.get(order.instrument)
        if known is not None and live.active_from_ms - known.known_at_ms <= self.book_max_age_ms:
            lv = known.levels
            levels = BookLevels(
                reference,
                lv.spread_bps,
                lv.bid_depth_05,
                lv.ask_depth_05,
                lv.bid_depth_1,
                lv.ask_depth_1,
            )
            result = market_fill_from_book(order.side, notional, levels, crash=crash)
        else:
            params = self.sqrt_params.get(order.instrument)
            if params is None:
                raise KeyError(f"brak arkusza i parametrów modelu bez arkusza: {order.instrument}")
            result = market_fill_sqrt(
                order.side,
                notional,
                reference,
                half_spread=params.half_spread,
                sigma_daily=params.sigma_daily,
                daily_volume=params.daily_volume,
                crash=crash,
            )
        qty = order.qty if result.unfilled == 0 else order.qty * result.filled / notional
        return result.price, qty, result.model

    def _execute(self, live: _Live, price: Decimal, qty: Decimal, model: str, ts_ms: int) -> None:
        order = live.order
        liquidity: Literal["maker", "taker"] = "maker" if order.kind == "limit" else "taker"
        unfilled = order.qty - qty
        self.unfilled += unfilled
        self.models[model] = self.models.get(model, 0) + 1
        if qty > 0:
            inst = order.instrument
            fee = self.fees.fee(inst.exchange, inst.market, liquidity, qty * price)
            fill = Fill(inst, ts_ms, order.side, qty, price, fee, liquidity)
            self.book.apply_fill(fill)
            self.fills.append(ExecutedFill(live.id, order.tag, fill, model, unfilled))
        self.orders = [
            o
            for o in self.orders
            if o.id != live.id and (order.oco is None or o.order.oco != order.oco)
        ]

    def _on_bar(self, bar: Bar) -> None:
        """Wypełnienia w minucie `bar` dla zleceń aktywnych przed jej początkiem."""
        candidates = [
            o
            for o in self.orders
            if o.order.instrument == bar.instrument and o.active_from_ms <= bar.ts_ms
        ]
        # najpierw market (na otwarciu), potem stopy przed limitami (obie bariery = stop)
        rank = {"market": 0, "stop": 1, "limit": 2}
        for live in sorted(candidates, key=lambda o: (rank[o.order.kind], o.id)):
            if live not in self.orders:  # anulowane przez OCO w tej minucie
                continue
            order = live.order
            if order.reduce_only:
                pos = self.book.position(order.instrument).qty
                closable = (pos > 0 and order.side == "sell") or (pos < 0 and order.side == "buy")
                if not closable:
                    continue  # nie ma czego zmniejszać: zlecenie czeka (np. na wejście)
                if order.qty > abs(pos):
                    order = replace(order, qty=abs(pos))
                    live.order = order
            if order.kind == "market":
                price, qty, model = self._market_price(live, bar.open, bar.ts_ms)
                self._execute(live, price, qty, model, bar.ts_ms)
            elif order.kind == "stop":
                assert order.price is not None  # noqa: S101
                ref = stop_reference(order.side, order.price, bar.open, bar.low, bar.high)
                if ref is not None:
                    price, qty, model = self._market_price(live, ref, bar.ts_ms)
                    self._execute(live, price, qty, model, bar.ts_ms)
            else:
                assert order.price is not None  # noqa: S101
                if limit_fills(order.side, order.price, bar.low, bar.high):
                    self._execute(live, order.price, order.qty, "limit", bar.ts_ms)

    @staticmethod
    def _ordered(events: Iterable[Event], *, presorted: bool) -> Iterator[tuple[int, Event]]:
        if presorted:
            last: tuple[int, int, str, str, str, int] | None = None
            for event in events:
                key = order_key(event)
                if last is not None and key < last:
                    raise ValueError(f"zdarzenia nie są posortowane: {key} po {last}")
                last = key
                yield key[0], event
            return
        counter = itertools.count()
        heap = [(*order_key(e), next(counter), e) for e in events]
        heapq.heapify(heap)
        while heap:
            item = heapq.heappop(heap)
            yield item[0], item[-1]

    def run(
        self,
        events: Iterable[Event],
        strategy: EventStrategy,
        on_minute_end: Callable[[int], None] | None = None,
        *,
        presorted: bool = False,
    ) -> EngineResult:
        """Przepuść zdarzenia (w dowolnej kolejności) w kolejności `known_at_ms`.

        Remis chwili poznania rozstrzyga stały klucz (rodzaj: funding, arkusz, świeca; potem
        instrument i minuta), nie kolejność wejścia: na żywo i w backteście ta sama kolejność.
        `presorted`: zdarzenia już w tej kolejności (np. lata minut z Parquet, leniwie):
        bez kopca i bez trzymania wszystkich w pamięci; zła kolejność to błąd."""
        ctx = Context(self)
        equity: list[tuple[int, Decimal]] = []
        marks: dict[Instrument, Decimal] = {}
        for known, event in self._ordered(events, presorted=presorted):
            self.now_ms = known
            if isinstance(event, Bar):
                # wypełnienia minuty dzieją się w niej, czyli przed jej poznaniem przez strategię
                self._on_bar(event)
                hist = self.history.get(event.instrument)
                if hist is None:
                    hist = self.history[event.instrument] = deque(maxlen=self.history_limit)
                hist.append(event)
                marks[event.instrument] = event.close
                end = event.ts_ms + MINUTE_MS
                if end % self.equity_every_ms == 0:
                    equity.append((end, self.book.equity(marks)))
                if on_minute_end is not None:
                    on_minute_end(end)
            elif isinstance(event, BookEvent):
                self.books[event.instrument] = event
            elif event.instrument.market == "perp":
                self.book.apply_funding(event.instrument, event.rate, event.mark)
            strategy.on_event(event, ctx)
        return EngineResult(self.book, self.fills, equity, self.unfilled, dict(self.models))
