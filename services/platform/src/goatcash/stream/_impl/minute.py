"""Agregaty minutowe ze strumienia (krok M1, karta E20, punkt 1; tabele `trades_agg_1m`,
`orderbook_top` z migracji v0001, rozszerzane w PR a2).

Minuta [t, t + 60 s) należy do znacznika `exchange_ts` transakcji (czas giełdy), nie do czasu
odbioru: ta sama transakcja trafia do tej samej minuty bez względu na opóźnienie sieci.
Minuta jest zamykana, gdy przyjdzie transakcja z późniejszej minuty albo gdy upłynie
`grace_ms` po jej końcu (zegar odbioru, `flush`). Transakcja z już zamkniętej minuty nie
zmienia zapisanego agregatu (dane raz wydane są niezmienne, jak zapis przed faktem): liczy
się ją jako spóźnioną (zdarzenie kontroli jakości `late_trade`). Duplikat (ten sam
`trade_id` w tej samej minucie) jest pomijany i liczony.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from goatcash.stream._impl.book import BookFlow, BookMetrics
from goatcash.stream._impl.types import MINUTE_MS, Trade

DEFAULT_GRACE_MS = 2_000


def minute_of(ts_ms: int) -> int:
    return ts_ms - ts_ms % MINUTE_MS


@dataclass(frozen=True, slots=True)
class TradeMinute:
    """Agregat transakcji jednej minuty jednej pary."""

    exchange: str
    symbol: str
    ts_ms: int  # początek minuty
    trades: int
    buy_volume: Decimal  # transakcje z agresorem kupującym, w walucie bazowej
    sell_volume: Decimal
    vwap: Decimal | None
    max_trade_size: Decimal
    last_received_at_ms: int  # czas odbioru ostatniej transakcji minuty


@dataclass(slots=True)
class _Open:
    ts_ms: int
    ids: set[str] = field(default_factory=set[str])
    trades: int = 0
    buy: Decimal = Decimal(0)
    sell: Decimal = Decimal(0)
    notional: Decimal = Decimal(0)
    max_size: Decimal = Decimal(0)
    last_received: int = 0


class TradeMinuteAggregator:
    """Agregator transakcji jednej pary na jednej giełdzie."""

    def __init__(self, exchange: str, symbol: str, grace_ms: int = DEFAULT_GRACE_MS) -> None:
        self.exchange = exchange
        self.symbol = symbol
        self.grace_ms = grace_ms
        self._open: _Open | None = None
        self._closed_until = -1  # minuty < tej granicy są zamknięte
        self.late = 0
        self.duplicates = 0

    def add(self, trade: Trade) -> list[TradeMinute]:
        """Dodaj transakcję; zwraca minuty zamknięte przez tę transakcję (0 albo 1)."""
        if trade.exchange != self.exchange or trade.symbol != self.symbol:
            raise ValueError("transakcja innej pary albo giełdy")
        minute = minute_of(trade.exchange_ts_ms)
        # Spóźniona: starsza niż minuta otwarta albo niż już zamknięte (także minuta bez
        # transakcji między zamkniętą a otwartą; recenzja M1 a1, uwaga 5).
        if minute < (self._open.ts_ms if self._open is not None else self._closed_until):
            self.late += 1
            return []
        closed: list[TradeMinute] = []
        if self._open is not None and minute > self._open.ts_ms:
            closed.append(self._close())
        if self._open is None:
            self._open = _Open(ts_ms=minute)
        current = self._open
        if trade.trade_id in current.ids:
            self.duplicates += 1
            return closed
        current.ids.add(trade.trade_id)
        current.trades += 1
        if trade.taker_side == "buy":
            current.buy += trade.size
        else:
            current.sell += trade.size
        current.notional += trade.price * trade.size
        current.max_size = max(current.max_size, trade.size)
        current.last_received = max(current.last_received, trade.received_at_ms)
        return closed

    def flush(self, now_received_ms: int) -> list[TradeMinute]:
        """Zamknij otwartą minutę, gdy minęło `grace_ms` od jej końca (zegar odbioru)."""
        if (
            self._open is not None
            and now_received_ms >= self._open.ts_ms + MINUTE_MS + self.grace_ms
        ):
            return [self._close()]
        return []

    def _close(self) -> TradeMinute:
        current = self._open
        assert current is not None  # noqa: S101 (wywołania tylko przy otwartej minucie)
        volume = current.buy + current.sell
        result = TradeMinute(
            exchange=self.exchange,
            symbol=self.symbol,
            ts_ms=current.ts_ms,
            trades=current.trades,
            buy_volume=current.buy,
            sell_volume=current.sell,
            vwap=current.notional / volume if volume > 0 else None,
            max_trade_size=current.max_size,
            last_received_at_ms=current.last_received,
        )
        self._closed_until = current.ts_ms + MINUTE_MS
        self._open = None
        return result


@dataclass(frozen=True, slots=True)
class BookMinute:
    """Arkusz w minucie: stan na ostatniej próbce minuty i średnie z próbek (co ~1 s)."""

    exchange: str
    symbol: str
    ts_ms: int  # początek minuty
    last: BookMetrics
    mean_spread_bps: Decimal
    mean_imbalance_1: Decimal
    samples: int
    # czas odbioru ostatniej próbki minuty (M43; `None`, gdy próbki nie miały czasu odbioru)
    last_received_at_ms: int | None = None
    # suma przepływu między kolejnymi migawkami, których druga należy do minuty (M43)
    flow: BookFlow | None = None
    flow_pairs: int = 0


class BookMinuteSampler:
    """Zbiera próbki metryk arkusza (co sekundę) i wydaje minutę po jej końcu."""

    def __init__(self, exchange: str, symbol: str, grace_ms: int = DEFAULT_GRACE_MS) -> None:
        self.exchange = exchange
        self.symbol = symbol
        self.grace_ms = grace_ms
        self._minute: int | None = None
        self._samples: list[BookMetrics] = []
        self._received: int | None = None
        self._flows: list[BookFlow] = []
        self._closed_until = -1  # minuty < tej granicy są zamknięte (jak w agregatorze transakcji)
        self.late = 0

    def sample(
        self,
        metrics: BookMetrics,
        received_ms: int | None = None,
        flow: BookFlow | None = None,
    ) -> list[BookMinute]:
        """Dodaj próbkę (minuta wg czasu giełdy z metryk); zwraca zamkniętą minutę, jeśli była.

        Próbka z minuty już zamkniętej (także przez `flush` po spóźnionej wiadomości arkusza)
        jest liczona jako spóźniona i pomijana, więc minuta nigdy nie powstaje drugi raz
        (recenzja M38, uwaga 2).
        """
        minute = minute_of(metrics.exchange_ts_ms)
        if minute < (self._minute if self._minute is not None else self._closed_until):
            self.late += 1
            return []
        closed: list[BookMinute] = []
        if self._minute is not None and minute > self._minute:
            closed.append(self._close())
        if self._minute is None:
            self._minute = minute
        self._samples.append(metrics)
        if received_ms is not None and (self._received is None or received_ms > self._received):
            self._received = received_ms
        if flow is not None:
            self._flows.append(flow)
        return closed

    def flush(self, now_received_ms: int) -> list[BookMinute]:
        """Wydaj minutę, gdy minęło `grace_ms` od jej końca, a nowa próbka nie przyszła
        (martwy arkusz albo cisza): ostatnia minuta nie ginie (recenzja M1 a1)."""
        if self._minute is not None and now_received_ms >= self._minute + MINUTE_MS + self.grace_ms:
            return [self._close()]
        return []

    def _close(self) -> BookMinute:
        assert self._minute is not None  # noqa: S101
        assert self._samples  # noqa: S101
        n = len(self._samples)
        result = BookMinute(
            exchange=self.exchange,
            symbol=self.symbol,
            ts_ms=self._minute,
            last=self._samples[-1],
            mean_spread_bps=sum((m.spread_bps for m in self._samples), Decimal(0)) / n,
            mean_imbalance_1=sum((m.imbalance_1 for m in self._samples), Decimal(0)) / n,
            samples=n,
            last_received_at_ms=self._received,
            flow=_sum_flows(self._flows) if self._flows else None,
            flow_pairs=len(self._flows),
        )
        self._closed_until = self._minute + MINUTE_MS
        self._minute = None
        self._samples = []
        self._received = None
        self._flows = []
        return result


def _sum_flows(flows: list[BookFlow]) -> BookFlow:
    return BookFlow(
        bid_removed=sum((f.bid_removed for f in flows), Decimal(0)),
        ask_removed=sum((f.ask_removed for f in flows), Decimal(0)),
        bid_added=sum((f.bid_added for f in flows), Decimal(0)),
        ask_added=sum((f.ask_added for f in flows), Decimal(0)),
    )
