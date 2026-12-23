"""Lokalny arkusz zleceń z kontrolą ciągłości i metryki górnych 20 poziomów (krok M1).

Żadna z giełd nie ma publicznego kanału z dokładnie 20 poziomami, więc proces utrzymuje
lokalny arkusz (OKX `books`: migawka 400 poziomów i zmiany co 100 ms; Bybit `orderbook.50`:
migawka i zmiany co 20 ms) i z niego liczy metryki górnych 20 poziomów (karta E20, M1 pkt 1).

Zasady łączenia zmian (dokumentacja obu giełd): ilość 0 usuwa poziom, inna ilość wstawia albo
zastępuje poziom; nowa migawka zastępuje cały arkusz.

Ciągłość (decyzja M25; OKX oznaczył `checksum` jako przestarzały, zawsze 0):
- OKX: zmiana musi mieć `prevSeqId` równy `seqId` poprzedniej wiadomości. Wiadomość
  „nic się nie zmieniło” ma puste listy i `prevSeqId == seqId`. Reset numeracji po
  przerwie technicznej: `seqId < prevSeqId` przy poprawnym `prevSeqId` (dozwolony).
- Bybit: numer `u` zmiany musi być większy od poprzedniego. Czy `u` rośnie zawsze o 1, ma
  potwierdzić kaseta z prawdziwego strumienia (PR a2); do tego czasu sprawdzamy tylko
  monotoniczność, a „luka” Bybit oznacza cofnięcie numeru.
Naruszenie ciągłości albo skrzyżowany arkusz (najlepszy bid ≥ najlepszy ask) unieważnia
arkusz: `BookGapError` (raz), a `Pipeline` prosi o ponowną subskrypcję kanału arkusza tej pary;
do nowej migawki kolejne zmiany są odrzucane (`BookNotReadyError`, osobny licznik).

Przepływ arkusza (decyzja M43, `book_flow`): z dwóch kolejnych migawek 20 poziomów liczymy,
ile głębokości (cena × ilość, w walucie kwotowania) zniknęło i ile przybyło w paśmie ±1% od
ceny środkowej poprzedniej migawki. Ubytek to anulowania razem z wypełnieniami (migawka nie
rozróżnia przyczyny; cecha „znikające zlecenia” odejmuje wolumen transakcji minuty). Poziom,
który wypadł poza widoczne 20 poziomów (bo przed nim pojawiły się nowe), nie jest ubytkiem:
liczymy tylko ceny w zakresie widocznym w obu migawkach.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from goatcash.stream._impl.types import BookMessage

TOP_LEVELS = 20
FLOW_BAND = Decimal("0.01")  # pasmo przepływu: ±1% od ceny środkowej poprzedniej migawki


class BookGapError(RuntimeError):
    """Arkusz stracił ciągłość albo jest niespójny: potrzebna nowa migawka (zgłaszane raz,
    przy przejściu ze stanu „gotowy” do „niegotowy”)."""


class BookNotReadyError(RuntimeError):
    """Zmiana przyszła, gdy arkusz czeka na migawkę: zmiana odrzucona (nie nowa luka)."""


@dataclass(frozen=True, slots=True)
class BookMetrics:
    """Metryki górnych `TOP_LEVELS` poziomów w jednej chwili.

    Głębokość w walucie kwotowania (suma cena × ilość) w paśmie ±0,5% i ±1% od ceny środkowej,
    tylko z poziomów w górnych 20. Nierównowaga = (bid − ask) / (bid + ask) z głębokości ±1%.
    """

    exchange_ts_ms: int
    mid: Decimal
    spread_bps: Decimal
    bid_depth_05: Decimal
    ask_depth_05: Decimal
    bid_depth_1: Decimal
    ask_depth_1: Decimal
    imbalance_1: Decimal
    levels_bid: int
    levels_ask: int


class LocalBook:
    """Arkusz jednej pary na jednej giełdzie."""

    def __init__(self, exchange: str, symbol: str) -> None:
        self.exchange = exchange
        self.symbol = symbol
        self._bids: dict[Decimal, Decimal] = {}
        self._asks: dict[Decimal, Decimal] = {}
        self._seq: int | None = None
        self._ts: int | None = None

    @property
    def last_ts(self) -> int | None:
        """Czas giełdy ostatniej nałożonej wiadomości."""
        return self._ts

    @property
    def ready(self) -> bool:
        """Czy arkusz ma migawkę i nie stracił ciągłości."""
        return self._seq is not None

    def reset(self) -> None:
        self._bids.clear()
        self._asks.clear()
        self._seq = None
        self._ts = None

    def apply(self, msg: BookMessage) -> None:
        """Nałóż wiadomość; przy utracie ciągłości czyści arkusz i zgłasza `BookGapError`."""
        if msg.exchange != self.exchange or msg.symbol != self.symbol:
            raise ValueError("wiadomość innej pary albo giełdy")
        if msg.kind == "snapshot":
            # Ta sama cena dwa razy w migawce: ostatni wpis wygrywa, jak przy zmianach.
            self._bids = {p: s for p, s in dict(msg.bids).items() if s > 0}
            self._asks = {p: s for p, s in dict(msg.asks).items() if s > 0}
            self._seq = msg.seq
            self._ts = msg.exchange_ts_ms
            self._check_crossed()
            return
        if self._seq is None:
            raise BookNotReadyError(f"{self.exchange} {self.symbol}: zmiana przed migawką")
        self._check_continuity(msg)
        for side, levels in ((self._bids, msg.bids), (self._asks, msg.asks)):
            for price, size in levels:
                if size == 0:
                    side.pop(price, None)
                else:
                    side[price] = size
        self._seq = msg.seq
        self._ts = msg.exchange_ts_ms
        self._check_crossed()

    def _check_continuity(self, msg: BookMessage) -> None:
        last = self._seq
        if self.exchange == "okx":
            if msg.prev_seq != last:
                self.reset()
                raise BookGapError(
                    f"okx {self.symbol}: prevSeqId {msg.prev_seq} ≠ ostatni seqId {last}"
                )
        elif last is not None and msg.seq <= last:
            self.reset()
            raise BookGapError(f"bybit {self.symbol}: u {msg.seq} ≤ poprzedni {last}")

    def _check_crossed(self) -> None:
        if self._bids and self._asks and max(self._bids) >= min(self._asks):
            best_bid, best_ask = max(self._bids), min(self._asks)
            self.reset()
            raise BookGapError(
                f"{self.exchange} {self.symbol}: arkusz skrzyżowany {best_bid} ≥ {best_ask}"
            )

    def top(
        self, n: int = TOP_LEVELS
    ) -> tuple[list[tuple[Decimal, Decimal]], list[tuple[Decimal, Decimal]]]:
        """Górne `n` poziomów: bidy malejąco, aski rosnąco."""
        bids = sorted(self._bids.items(), key=lambda kv: kv[0], reverse=True)[:n]
        asks = sorted(self._asks.items(), key=lambda kv: kv[0])[:n]
        return bids, asks

    def metrics(self) -> BookMetrics | None:
        """Metryki górnych 20 poziomów albo `None`, gdy arkusz nie jest gotowy lub jednostronny."""
        if self._seq is None or self._ts is None or not self._bids or not self._asks:
            return None
        bids, asks = self.top()
        return book_metrics(bids, asks, self._ts)


def book_metrics(
    bids: list[tuple[Decimal, Decimal]], asks: list[tuple[Decimal, Decimal]], ts_ms: int
) -> BookMetrics:
    """Metryki z poziomów (bidy malejąco, aski rosnąco, niepuste po obu stronach)."""
    best_bid, best_ask = bids[0][0], asks[0][0]
    mid = (best_bid + best_ask) / 2
    spread_bps = (best_ask - best_bid) / mid * Decimal(10_000)

    def depth(levels: list[tuple[Decimal, Decimal]], band: Decimal, is_bid: bool) -> Decimal:
        limit = mid * (1 - band) if is_bid else mid * (1 + band)
        total = Decimal(0)
        for price, size in levels:
            inside = price >= limit if is_bid else price <= limit
            if inside:
                total += price * size
        return total

    b05, a05 = depth(bids, Decimal("0.005"), True), depth(asks, Decimal("0.005"), False)
    b1, a1 = depth(bids, Decimal("0.01"), True), depth(asks, Decimal("0.01"), False)
    imbalance = (b1 - a1) / (b1 + a1) if b1 + a1 > 0 else Decimal(0)
    return BookMetrics(
        exchange_ts_ms=ts_ms,
        mid=mid,
        spread_bps=spread_bps,
        bid_depth_05=b05,
        ask_depth_05=a05,
        bid_depth_1=b1,
        ask_depth_1=a1,
        imbalance_1=imbalance,
        levels_bid=len(bids),
        levels_ask=len(asks),
    )


@dataclass(frozen=True, slots=True)
class BookFlow:
    """Zmiany głębokości ±1% między dwiema migawkami (waluta kwotowania)."""

    bid_removed: Decimal
    ask_removed: Decimal
    bid_added: Decimal
    ask_added: Decimal


def _side_flow(
    prev: list[tuple[Decimal, Decimal]],
    curr: list[tuple[Decimal, Decimal]],
    limit: Decimal,
    is_bid: bool,
) -> tuple[Decimal, Decimal]:
    """(ubytek, przyrost) jednej strony; poziomy uporządkowane od najlepszego."""

    def inside(price: Decimal, edge: Decimal | None) -> bool:
        if (price < limit) if is_bid else (price > limit):
            return False
        if edge is None:  # migawka ma mniej niż `TOP_LEVELS` poziomów: widać całą stronę
            return True
        return price >= edge if is_bid else price <= edge

    prev_edge = prev[-1][0] if len(prev) >= TOP_LEVELS else None
    curr_edge = curr[-1][0] if len(curr) >= TOP_LEVELS else None
    before, after = dict(prev), dict(curr)
    removed = Decimal(0)
    for price, size in before.items():
        if inside(price, curr_edge):
            removed += max(size - after.get(price, Decimal(0)), Decimal(0)) * price
    added = Decimal(0)
    for price, size in after.items():
        if inside(price, prev_edge):
            added += max(size - before.get(price, Decimal(0)), Decimal(0)) * price
    return removed, added


def book_flow(
    prev_bids: list[tuple[Decimal, Decimal]],
    prev_asks: list[tuple[Decimal, Decimal]],
    bids: list[tuple[Decimal, Decimal]],
    asks: list[tuple[Decimal, Decimal]],
) -> BookFlow:
    """Przepływ między migawkami (bidy malejąco, aski rosnąco, obie niepuste po obu stronach)."""
    mid = (prev_bids[0][0] + prev_asks[0][0]) / 2
    bid_removed, bid_added = _side_flow(prev_bids, bids, mid * (1 - FLOW_BAND), True)
    ask_removed, ask_added = _side_flow(prev_asks, asks, mid * (1 + FLOW_BAND), False)
    return BookFlow(bid_removed, ask_removed, bid_added, ask_added)
