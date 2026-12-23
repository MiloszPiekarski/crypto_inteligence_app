"""Przetwarzanie ciągu wiadomości tą samą ścieżką co na żywo (kasety, testy, odtworzenie).

`Pipeline` łączy parsery, lokalne arkusze, agregaty minutowe i kontrolę jakości. Proces na
żywo (PR a2) i odtworzenie kasety używają tej samej klasy, więc test na kasecie sprawdza
ścieżkę produkcyjną (specyfikacja: „jeden kod dla testów i dla rynku na żywo”).

Próbki arkusza: co `sample_ms` według czasu giełdy z wiadomości arkusza (nie zegara ściany),
żeby odtworzenie dawało te same minuty co na żywo.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from goatcash.marketdata.api import DqEvent
from goatcash.stream._impl.book import BookGapError, BookNotReadyError, LocalBook
from goatcash.stream._impl.dq import FreshnessTracker, KlineChecker
from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.minute import (
    BookMinute,
    BookMinuteSampler,
    TradeMinute,
    TradeMinuteAggregator,
)
from goatcash.stream._impl.parse import bybit_book_resubscribe, okx_book_resubscribe
from goatcash.stream._impl.types import (
    BookMessage,
    Derivative,
    ExchangeError,
    Kline,
    Liquidation,
    ParseError,
    Ticker,
    Trade,
)

DEFAULT_SAMPLE_MS = 1_000
LOG = logging.getLogger("goatcash.stream")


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
    book_dropped: Counter[tuple[str, str]] = field(default_factory=Counter[tuple[str, str]])
    parse_errors: Counter[str] = field(default_factory=Counter[str])
    exchange_errors: list[str] = field(default_factory=list[str])
    latencies_ms: list[int] = field(default_factory=list[int])


class Pipeline:
    """Parsery → arkusze, agregaty, kontrola jakości; prośby o ponowną subskrypcję w `requests`.

    Błąd formatu wiadomości (`ParseError`) i błąd giełdy (`ExchangeError`, np. odrzucona
    subskrypcja pary, której nie ma na giełdzie) nie przerywają połączenia: są liczone
    i logowane, a reszta strumienia płynie dalej (recenzja M1 a1, uwaga 3).
    """

    def __init__(
        self, feed: Feed, sample_ms: int = DEFAULT_SAMPLE_MS, start_ms: int | None = None
    ) -> None:
        self.feed = feed
        self.sample_ms = sample_ms
        self.out = Output()
        self.freshness = FreshnessTracker()
        if start_ms is not None:
            self.freshness.expect(
                ((ex, sym, "spot") for ex in feed.exchanges for sym in feed.all_symbols), start_ms
            )
        self.requests: list[tuple[str, str]] = []  # (adres, tekst) do wysłania przez transport
        self._books: dict[tuple[str, str], LocalBook] = {}
        self.derivatives: dict[tuple[str, str], dict[str, object]] = {}
        self._samplers: dict[tuple[str, str], BookMinuteSampler] = {}
        self._last_sample: dict[tuple[str, str], int] = {}
        self._trades: dict[tuple[str, str], TradeMinuteAggregator] = {}
        self._checkers: dict[tuple[str, str], KlineChecker] = {}

    def drain(self) -> Output:
        """Oddaj zebrane wyniki i zacznij od pustych (proces na żywo co minutę: pamięć stała)."""
        out, self.out = self.out, Output()
        return out

    def top_books(
        self, n: int = 20
    ) -> list[tuple[str, str, int, list[tuple[Decimal, Decimal]], list[tuple[Decimal, Decimal]]]]:
        """Górne `n` poziomów gotowych arkuszy: (giełda, para, czas giełdy, bidy, aski)."""
        result: list[
            tuple[str, str, int, list[tuple[Decimal, Decimal]], list[tuple[Decimal, Decimal]]]
        ] = []
        for (exchange, symbol), book in sorted(self._books.items()):
            ts = book.last_ts
            if book.ready and ts is not None:
                bids, asks = book.top(n)
                result.append((exchange, symbol, ts, bids, asks))
        return result

    def book_ready(self, exchange: str, symbol: str) -> bool:
        """Czy arkusz pary ma migawkę i ciągłość (wejście strażnika ryzyka, krok M4)."""
        book = self._books.get((exchange, symbol))
        return book is not None and book.ready

    def reset_books(self, exchange: str) -> None:
        """Po ponownym połączeniu: arkusze giełdy czekają na nową migawkę."""
        for (ex, _), book in self._books.items():
            if ex == exchange:
                book.reset()

    def handle(self, url: str, raw: str, received_at_ms: int) -> None:
        try:
            events = self.feed.parse(url, raw, received_at_ms)
        except ParseError as exc:
            self.out.parse_errors[url] += 1
            LOG.warning("%s: wiadomość odrzucona (%s)", url, exc)
            events = []
        except ExchangeError as exc:
            self.out.exchange_errors.append(f"{url}: {exc}")
            LOG.warning("%s: błąd giełdy (%s)", url, exc)
            events = []
        for event in events:
            market = "perp" if isinstance(event, Liquidation) else event.market
            self.freshness.seen(event.exchange, event.symbol, market, received_at_ms)
            # Opóźnienie tylko tam, gdzie czas giełdy to czas wysłania: w `Derivative` to czas
            # danych (OKX `funding-rate` co 30–90 s z `ts` obliczenia stawki: pozorne 50 s
            # w kasecie ze staging 17.12.2026), więc zawyżałby p99 raportu G20a.
            if event.exchange_ts_ms is not None and not isinstance(event, Derivative):
                self.out.latencies_ms.append(received_at_ms - event.exchange_ts_ms)
            if isinstance(event, Kline):
                self._kline(event)
            elif isinstance(event, Trade):
                self._trade(event)
            elif isinstance(event, BookMessage):
                self._book(event)
            elif isinstance(event, Liquidation):
                self.out.liquidations.append(event)
            elif isinstance(event, Derivative):
                self._derivative(event)
            else:
                self.out.tickers.append(event)
        self.flush(received_at_ms)

    def _derivative(self, event: Derivative) -> None:
        """Stan kontraktu: pola z wiadomości nadpisują poprzednie (delta Bybit, osobne kanały
        OKX); `None` nie kasuje znanej wartości."""
        state = self.derivatives.setdefault((event.exchange, event.symbol), {})
        for name in (
            "funding_rate",
            "next_funding_ms",
            "open_interest",
            "mark_price",
            "index_price",
        ):
            value = getattr(event, name)
            if value is not None:
                state[name] = value
                # czas odbioru każdego pola osobno: zamilknięcie kanału OI przy żywym fundingu
                # widać po starym `open_interest_received_ms` (recenzja M38, uwaga 7)
                state[f"{name}_received_ms"] = event.received_at_ms
        state["exchange_ts_ms"] = event.exchange_ts_ms
        state["received_at_ms"] = event.received_at_ms

    def losses(self) -> dict[str, int]:
        """Zdarzenia pominięte przez agregaty minutowe od startu (znacznik dnia M38)."""
        return {
            "trades_late": sum(a.late for a in self._trades.values()),
            "trades_duplicates": sum(a.duplicates for a in self._trades.values()),
            "book_samples_late": sum(s.late for s in self._samplers.values()),
        }

    def derivative_snapshots(self) -> list[tuple[str, str, dict[str, object]]]:
        """(giełda, para, stan) kontraktów, które dostały co najmniej jedną wiadomość."""
        return [(e, s, dict(state)) for (e, s), state in sorted(self.derivatives.items())]

    def flush(self, now_received_ms: int) -> None:
        """Zamknij minuty, których czas minął (wołane po każdej wiadomości i z zegara)."""
        for agg in self._trades.values():
            self.out.trade_minutes.extend(agg.flush(now_received_ms))
        for sampler in self._samplers.values():
            self.out.book_minutes.extend(sampler.flush(now_received_ms))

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
        except BookNotReadyError:
            self.out.book_dropped[key] += 1
            return
        except BookGapError as exc:
            self.out.book_gaps[key] += 1
            LOG.warning("%s", exc)
            url, texts = (
                okx_book_resubscribe(msg.symbol)
                if msg.exchange == "okx"
                else bybit_book_resubscribe(msg.symbol)
            )
            self.requests.extend((url, text) for text in texts)
            return
        last = self._last_sample.get(key)
        if last is not None and msg.exchange_ts_ms - last < self.sample_ms:
            return
        metrics = book.metrics()
        if metrics is None:
            return
        self._last_sample[key] = msg.exchange_ts_ms
        sampler = self._samplers.setdefault(key, BookMinuteSampler(*key))
        self.out.book_minutes.extend(sampler.sample(metrics, msg.received_at_ms))
