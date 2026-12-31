"""Newsy w decyzjach mózgu (BA6, część 3): rekord zdarzenia i wstrzymanie coina.

Tu nie ma modelu językowego: proces decyzji czyta z bazy gotowe rekordy, a analizuje je osobny
proces (`news_model`). Tytuł newsa jest obcym tekstem i może kłamać, więc o wstrzymaniu rozstrzyga
kod, a skutek jest zawsze ograniczony: najwyżej 5 coinów, najwyżej 6 h, tylko zakaz wejścia.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Any, Literal, cast

import pydantic
from pydantic import Field

from goatcash.brain._impl.decision import (
    EVENT_NAMES,
    MAX_HOLD_MS,
    MAX_HOLDS,
    HoldEvent,
    NewsHold,
)
from goatcash.brain._impl.tape import TapeError, read_bytes

NEWS_VERSION = "news-1"
RUNS, AGREE = 5, 4  # pięć odpowiedzi modelu; zgodność to co najmniej cztery
MIN_STRENGTH = 2
MAX_ITEMS, MAX_TITLE = 200, 300
CLOCK_MS = 60_000

Event = Literal[
    "hack",
    "outage",
    "delisting",
    "depeg",
    "listing",
    "regulation",
    "macro",
    "flows",
    "technology",
    "partnership",
    "market",
    "other",
]
Lean = Literal["up", "down", "none"]
Trust = Literal["official", "press"]
# Wiarygodność źródła podaje kod, nigdy model. Giełda mówi o sobie; redakcja opisuje innych.
TRUST: Mapping[str, Trust] = MappingProxyType(
    {
        "okx-announcements": "official",
        "okx-status": "official",
        "bybit-announcements": "official",
        "coindesk": "press",
        "cointelegraph": "press",
        "theblock": "press",
        "decrypt": "press",
    }
)
# Nazwy, pod którymi prasa pisze o coinie, a których nie ma na liście par.
ALSO: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {"ATOM": ("Cosmos",), "ETH": ("Ether",), "XRP": ("Ripple", "XRPL")}
)
# skróty, które w tytułach znaczą też co innego: grupy hakerów „APT”, urząd „DOT”
UNCLEAR = frozenset({"APT", "DOT"})


class _Model(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid", frozen=True, strict=True)


class NewsRecord(_Model):
    """Pięć odpowiedzi modelu w jednym rekordzie. `None` = odpowiedzi były niezgodne."""

    version: Literal["news-1"] = NEWS_VERSION
    trust: Trust
    coins: Annotated[tuple[str, ...], Field(max_length=20)]
    event: Event | None
    lean: Lean | None
    strength: Annotated[int, Field(ge=1, le=3)]
    urgent: bool | None
    agree: Annotated[int, Field(ge=0, le=RUNS)]  # tyle odpowiedzi było identycznych co do zdarzenia


@dataclass(frozen=True, slots=True)
class NewsItem:
    source: str
    title: str
    category: str
    published_ms: int  # chwila dotarcia, gdy źródło nie podaje publikacji
    received_ms: int

    @property
    def key(self) -> str:
        """Ten sam tytuł z tego samego źródła to ten sam news, także po restarcie."""
        return hashlib.sha256(f"{self.source}\n{self.title}".encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Known:
    """Zapisany rekord razem z chwilą publikacji."""

    published_ms: int
    record: NewsRecord


# --- plik ze zbierania newsów ---------------------------------------------------------------


def read_items(path: Path, now_ms: int) -> tuple[NewsItem, ...]:
    """Newsy z pliku `stream`. Zepsuty wiersz odpada sam, zepsuty plik to `TapeError`."""
    data = read_bytes(path)
    try:
        raw: Any = json.loads(data)
        rows = cast("list[Any]", raw["recent"])
        if type(rows) is not list:
            raise TypeError
    except (ValueError, TypeError, LookupError, RecursionError) as exc:
        raise TapeError("zepsuty plik z newsami") from exc
    found: dict[str, NewsItem] = {}
    for row in rows[:MAX_ITEMS]:
        item = parse_item(row, now_ms)
        if item is not None:
            found.setdefault(item.key, item)
    return tuple(found.values())


def parse_item(row: Any, now_ms: int) -> NewsItem | None:
    """Wpis z pliku stanu albo z archiwum; `None`, gdy nie da się mu ufać."""
    if type(row) is not dict:
        return None
    doc = cast("dict[str, Any]", row)
    source, title = doc.get("source"), doc.get("title")
    received, published = doc.get("received_at_ms"), doc.get("published_ms")
    if type(source) is not str or source not in TRUST or type(title) is not str:
        return None
    if type(received) is not int or not 0 < received <= now_ms + CLOCK_MS:
        return None
    if type(published) is not int or not 0 < published <= received:
        published = received
    text = one_line(title)
    if not text:
        return None
    return NewsItem(
        source, text, one_line(str(doc.get("category") or ""))[:100], published, received
    )


def one_line(text: str) -> str:
    """Bez znaków sterujących i niewidocznych (także odwracających kierunek pisma)."""
    clean = "".join(c if c.isprintable() else " " for c in text)
    return " ".join(clean.split())[:MAX_TITLE]


# --- coin w tytule --------------------------------------------------------------------------


def coin_finder(names: Mapping[str, str]) -> Callable[[str], tuple[str, ...]]:
    """`names`: skrót → nazwa z naszej listy par. Zwraca funkcję: tytuł → pary w tytule.

    Nazwa pasuje najdłuższa („Bitcoin Cash” to nie Bitcoin). Skrót liczy się tylko wielkimi
    literami, bo „near” i „link” to też zwykłe słowa. Gdy to nie wystarcza (`UNCLEAR` albo cały
    tytuł wielkimi literami), skrót musi mieć znak „$” albo parę: „$DOT”, „DOT/USDT”, „NEARUSDT”."""
    full = {name.lower(): base for base, name in names.items()}
    full |= {name.lower(): base for base in names for name in ALSO.get(base, ())}
    by_name = "|".join(re.escape(n) for n in sorted(full, key=len, reverse=True))
    by_ticker = "|".join(re.escape(b) for b in names)
    # „Ether.fi” to osobna firma, a nie Ethereum
    name_re = re.compile(rf"(?<!\w)({by_name})(?!\w|[.-]fi\b)", re.IGNORECASE)
    ticker_re = re.compile(rf"(?<!\w)(\$?)({by_ticker})([/-]?USDT?)?(?!\w)")

    def find(title: str) -> tuple[str, ...]:
        found = {full[m.lower()] for m in name_re.findall(title)}
        shouting = title.upper() == title
        for mark, base, pair in ticker_re.findall(name_re.sub(" ", title)):
            if mark or pair or not (shouting or base in UNCLEAR):
                found.add(base)
        return tuple(sorted(f"{base}-USDT" for base in found))

    return find


# --- wstrzymanie ----------------------------------------------------------------------------


def hold_event(record: NewsRecord) -> HoldEvent | None:
    """Zdarzenie, które wstrzymuje coina, albo nic. Każda niezgodność modelu znaczy „nic”."""
    if record.lean != "down" or record.urgent is not True or record.strength < MIN_STRENGTH:
        return None
    return next((e for e in EVENT_NAMES if e == record.event and record.agree >= AGREE), None)


def choose_holds(
    known: Sequence[Known], universe: Collection[str], now_ms: int
) -> tuple[tuple[NewsHold, ...], int]:
    """Wstrzymania na teraz i ile coinów się nie zmieściło. Coin raz: decyduje najnowszy news,
    a przy nadmiarze pierwszeństwo mają mocniejsze, potem nowsze."""
    best: dict[str, tuple[int, int, NewsHold]] = {}
    ours = frozenset(universe)
    for k in known:
        event, start = hold_event(k.record), k.published_ms
        if event is None or not start <= now_ms < start + MAX_HOLD_MS:
            continue
        for symbol in ours.intersection(k.record.coins):
            hold = NewsHold(symbol, event, start, start + MAX_HOLD_MS)
            entry = (k.record.strength, start, hold)
            if symbol not in best or (start, event) > (best[symbol][1], best[symbol][2].event):
                best[symbol] = entry
    ranked = sorted(best.values(), key=lambda e: (-e[0], -e[1], e[2].symbol))
    kept = sorted((h for _, _, h in ranked[:MAX_HOLDS]), key=lambda h: h.symbol)
    return tuple(kept), max(0, len(ranked) - MAX_HOLDS)


# --- pięć odpowiedzi → rekord ---------------------------------------------------------------


class Answer(_Model):
    """Jedna odpowiedź modelu: wyłącznie wybory z list, żadnego własnego tekstu."""

    coins: Annotated[list[str], Field(max_length=20)]
    event: Event
    lean: Lean
    strength: Literal[1, 2, 3]
    urgent: bool


def combine(answers: Sequence[Answer], item: NewsItem, named: Sequence[str]) -> NewsRecord:
    """`named`: pary, które kod sam znalazł w tytule; innych coinów rekord nie przyjmie."""
    if len(answers) != RUNS:
        raise ValueError(f"potrzeba {RUNS} odpowiedzi, jest {len(answers)}")

    events: Counter[Event] = Counter(a.event for a in answers)
    leans: Counter[Lean] = Counter(a.lean for a in answers)
    (event, count), (lean, leaning) = events.most_common(1)[0], leans.most_common(1)[0]
    urgent = sum(a.urgent for a in answers)
    return NewsRecord(
        trust=TRUST[item.source],
        coins=tuple(s for s in sorted(named) if sum(s in a.coins for a in answers) >= AGREE),
        event=event if count >= AGREE else None,
        lean=lean if leaning >= AGREE else None,
        strength=sorted((a.strength for a in answers), reverse=True)[AGREE - 1],
        urgent=None if RUNS - AGREE < urgent < AGREE else urgent >= AGREE,
        agree=count,
    )
