"""Katalog zdarzeń (M5): o ile zmieniła się cena po newsie po 1 h, 24 h i 7 dniach.

Liczy się od chwili, w której news do nas DOTARŁ: `published_ms` podaje wydawca i może się mylić.
Cena wyjścia to zamknięcie ostatniej minuty zakończonej przed dotarciem, więc nic tu nie zagląda
w przyszłość. Rodzaj zdarzenia bierze się z działu, w którym giełda sama je ogłosiła; tytułów nie
ocenia żaden model. To opis przeszłości, nie prognoza: decyzje mózgu tego nie czytają.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from types import MappingProxyType
from typing import Literal

from goatcash.brain._impl.live import DAY_MS, HOUR_MS, MINUTE_MS
from goatcash.brain._impl.news import NewsItem

Kind = Literal["delisting", "listing", "outage", "notice", "press"]
KINDS: tuple[Kind, ...] = ("delisting", "listing", "outage", "notice", "press")
HORIZONS: Mapping[str, int] = MappingProxyType(
    {"1 h": HOUR_MS, "24 h": DAY_MS, "7 dni": 7 * DAY_MS}
)
BEFORE_MS = HOUR_MS  # ruch tuż przed newsem: czy rynek wiedział wcześniej
MAX_LATE_MS = HOUR_MS  # news, który dotarł później, nie mówi już o reakcji
BTC = "BTC-USDT"

Point = tuple[str, int]  # para i chwila (pełna minuta), na którą potrzebna jest cena


@dataclass(frozen=True, slots=True)
class Happened:
    """Jeden news o jednym coinie."""

    key: str
    symbol: str
    kind: Kind
    source: str
    at_ms: int


@dataclass(frozen=True, slots=True)
class Reaction:
    """Zmiany ceny jako ułamki. Brak klucza: czas jeszcze nie minął albo nie ma ceny."""

    event: Happened
    before: float | None
    change: Mapping[str, float]
    against_btc: Mapping[str, float]  # zmiana coina minus zmiana BTC; dla samego BTC puste


@dataclass(frozen=True, slots=True)
class Summary:
    kind: Kind
    horizon: str
    count: int  # tylko zdarzenia, których okna na tym samym coinie na siebie nie zachodzą
    median: float
    up: int


def kind_of(item: NewsItem) -> Kind:
    """Dział ogłoszenia. OKX: `announcements-delistings`; Bybit: `delistings,…`."""
    if item.source == "okx-status":
        return "outage"
    if item.source not in ("okx-announcements", "bybit-announcements"):
        return "press"
    section = item.category.split(",", maxsplit=1)[0].lower()
    if "delisting" in section:
        return "delisting"
    return "listing" if section == "new_crypto" or "new-listing" in section else "notice"


def happened(
    items: Iterable[NewsItem],
    find: Callable[[str], tuple[str, ...]],
    symbols: Collection[str],
) -> list[Happened]:
    """Newsy o naszych coinach od najstarszego. Powtórzony news liczy się od pierwszego dotarcia."""
    first: dict[str, NewsItem] = {}
    for item in items:
        known = first.get(item.key)
        if known is None or item.received_ms < known.received_ms:
            first[item.key] = item
    out = [
        Happened(item.key, symbol, kind_of(item), item.source, item.received_ms)
        for item in first.values()
        if item.received_ms - item.published_ms <= MAX_LATE_MS
        for symbol in find(item.title)
        if symbol in symbols
    ]
    return sorted(out, key=lambda e: (e.at_ms, e.key, e.symbol))


def points(events: Iterable[Happened], now_ms: int) -> list[Point]:
    """Ceny potrzebne do policzenia reakcji, bez chwil, które jeszcze nie nadeszły."""
    found: set[Point] = set()
    for e in events:
        start = _minute(e.at_ms)
        for moment in (start - BEFORE_MS, start, *(start + h for h in HORIZONS.values())):
            if moment <= now_ms:
                found |= {(e.symbol, moment), (BTC, moment)}
    return sorted(found)


def react(event: Happened, prices: Mapping[Point, float]) -> Reaction:
    """`prices`: cena na daną chwilę, czyli zamknięcie minuty, która się wtedy skończyła."""
    start = _minute(event.at_ms)

    def move(symbol: str, a: int, b: int) -> float | None:
        old, new = prices.get((symbol, a)), prices.get((symbol, b))
        return None if old is None or new is None else new / old - 1.0

    change: dict[str, float] = {}
    against: dict[str, float] = {}
    for name, h in HORIZONS.items():
        coin, btc = move(event.symbol, start, start + h), move(BTC, start, start + h)
        if coin is None:
            continue
        change[name] = coin
        if event.symbol != BTC and btc is not None:
            against[name] = coin - btc
    return Reaction(event, move(event.symbol, start - BEFORE_MS, start), change, against)


def summarise(reactions: Sequence[Reaction]) -> list[Summary]:
    """Mediana ruchu względem BTC dla rodzaju i czasu. Dziesięć artykułów o jednym zdarzeniu to
    jedno zdarzenie, więc następny news o tym samym coinie liczy się dopiero po końcu okna."""
    out: list[Summary] = []
    ordered = sorted(reactions, key=lambda r: (r.event.at_ms, r.event.key))
    for kind in KINDS:
        for name, h in HORIZONS.items():
            free: dict[str, int] = {}
            moves: list[float] = []
            for r in ordered:
                e = r.event
                if e.kind != kind or name not in r.against_btc or e.at_ms < free.get(e.symbol, 0):
                    continue
                free[e.symbol] = e.at_ms + h
                moves.append(r.against_btc[name])
            if moves:
                up = sum(m > 0 for m in moves)
                out.append(Summary(kind, name, len(moves), median(moves), up))
    return out


def _minute(ms: int) -> int:
    return ms // MINUTE_MS * MINUTE_MS
