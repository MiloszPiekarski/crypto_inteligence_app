"""Przetwarzanie ciągu wiadomości tą samą ścieżką co na żywo (kasety, testy, odtworzenie).

`Pipeline` łączy parsery, lokalne arkusze, agregaty minutowe i kontrolę jakości. Proces na
żywo (PR a2) i odtworzenie kasety używają tej samej klasy, więc test na kasecie sprawdza
ścieżkę produkcyjną (specyfikacja: „jeden kod dla testów i dla rynku na żywo”).

Próbki arkusza: co `sample_ms` według czasu giełdy z wiadomości arkusza (nie zegara ściany),
żeby odtworzenie dawało te same minuty co na żywo.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from goatcash.marketdata.api import DqEvent
from goatcash.stream._impl.book import BookGapError, LocalBook
from goatcash.stream._impl.dq import FreshnessTracker, KlineChecker
from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.minute import (
    BookMinute,
    BookMinuteSampler,
    TradeMinute,
    TradeMinuteAggregator,
)
from goatcash.stream._impl.types import BookMessage, Kline, Liquidation, Ticker, Trade

DEFAULT_SAMPLE_MS = 1_000


@dataclass(slots=True)
class Output:
    """Wynik przetwarzania: rekordy do zapisu i liczniki (raport tygodnia G20a)."""

    candles: list[Kline] = field(default_factory=list[Kline])
    flagged: set[tuple[str, str, int]] = field(default_factory=set[tuple[str, str, int]])
    trade_minutes: list[TradeMinute] = field(default_factory=list[TradeMinute])
    book_minutes: list[BookMinute] = field(default_factory=list[BookMinute])
    liquidations: list[Liquidation] = field(default_factory=list[Liquidation])
    tickers: list[Ticker] = field(default_factory=list[Ticker])
    dq_events: list[DqEvent] = field(default_factory=list[DqEvent])
    book_gaps: Counter[tuple[str, str]] = field(default_factory=Counter[tuple[str, str]])
    latencies_ms: list[int] = field(default_factory=list[int])


class Pipeline:
    def __init__(self, feed: Feed, sample_ms: int = DEFAULT_SAMPLE_MS) -> None:
        self.feed = feed
        self.sample_ms = sample_ms
        self.out = Output()
        self.freshness = FreshnessTracker()
        self._books: dict[tuple[str, str], LocalBook] = {}
        self._samplers: dict[tuple[str, str], BookMinuteSampler] = {}
        self._last_sample: dict[tuple[str, str], int] = {}
        self._trades: dict[tuple[str, str], TradeMinuteAggregator] = {}
        self._checkers: dict[tuple[str, str], KlineChecker] = {}

    def reset_books(self, exchange: str) -> None:
        """Po ponownym połączeniu: arkusze giełdy czekają na nową migawkę."""
        for (ex, _), book in self._books.items():
            if ex == exchange:
                book.reset()

    def handle(self, url: str, raw: str, received_at_ms: int) -> None:
        for event in self.feed.parse(url, raw, received_at_ms):
            self.freshness.seen(event.exchange, event.symbol, received_at_ms)
            if event.exchange_ts_ms is not None:
                self.out.latencies_ms.append(received_at_ms - event.exchange_ts_ms)
            if isinstance(event, Kline):
                self._kline(event)
            elif isinstance(event, Trade):
                self._trade(event)
            elif isinstance(event, BookMessage):
                self._book(event)
            elif isinstance(event, Liquidation):
                self.out.liquidations.append(event)
            else:
                self.out.tickers.append(event)
        for agg in self._trades.values():
            self.out.trade_minutes.extend(agg.flush(received_at_ms))

    def _kline(self, kline: Kline) -> None:
        if not kline.closed:
            return
        key = (kline.exchange, kline.symbol)
        checker = self._checkers.setdefault(key, KlineChecker(*key))
        verdict = checker.check(kline)
        self.out.dq_events.extend(verdict.events)
        if verdict.accept:
            self.out.candles.append(kline)
            if verdict.flagged:
                self.out.flagged.add((kline.exchange, kline.symbol, kline.ts_ms))

    def _trade(self, trade: Trade) -> None:
        key = (trade.exchange, trade.symbol)
        agg = self._trades.setdefault(key, TradeMinuteAggregator(*key))
        self.out.trade_minutes.extend(agg.add(trade))

    def _book(self, msg: BookMessage) -> None:
        key = (msg.exchange, msg.symbol)
        book = self._books.setdefault(key, LocalBook(*key))
        try:
            book.apply(msg)
        except BookGapError:
            self.out.book_gaps[key] += 1
            return
        last = self._last_sample.get(key)
        if last is not None and msg.exchange_ts_ms - last < self.sample_ms:
            return
        metrics = book.metrics()
        if metrics is None:
            return
        self._last_sample[key] = msg.exchange_ts_ms
        sampler = self._samplers.setdefault(key, BookMinuteSampler(*key))
        self.out.book_minutes.extend(sampler.sample(metrics))
