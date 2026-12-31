"""Newsy od pierwszego dnia, bez LLM (krok M1, pkt 4a; decyzja M36; bramka G20a).

Specyfikacja Mózgu AI: „od pierwszego kroku dane na żywo zapisują się bez przerwy”, a analityk
LLM dochodzi dopiero w M5. Proces `stream-history` co `interval_s` (5 min) pobiera:

- RSS wydawców z `fundamenty.md` (CoinDesk, Cointelegraph, The Block, Decrypt): RSS 2.0 albo
  Atom, nagłówek, link, identyfikator, czas publikacji, lead bez znaczników HTML;
- ogłoszenia giełd: OKX `GET /api/v5/support/announcements` (publiczne, typ ogłoszenia,
  np. `announcements-delistings`) i Bybit `GET /v5/announcements/index` (typ, tagi, opis).

Każdy nowy wpis (pierwszy raz widziany identyfikator źródła w tym procesie) trafia do archiwum
surowego (`news/<RRRR-MM-DD>/<GG>.<start>.jsonl.gz`, `url` = `news:<źródło>`) z `received_at`,
żeby M5 mógł policzyć reakcję cen bez zaglądania w przyszłość. Po restarcie procesu wpisy
mogą się powtórzyć: deduplikacja po (źródło, identyfikator) przy wczytywaniu (PR a2).
XML parsuje `xml.etree` (expat ≥ 2.4: ochrona przed „billion laughs”, bez encji zewnętrznych);
odpowiedź większa niż `MAX_BYTES` jest odrzucana, a treść czytana kawałkami do końca (`read(n)`
w aiohttp zwraca to, co już przyszło, więc jedno wywołanie ucinało większe kanały; recenzja
M36). Dowolny błąd jednego źródła (także zły kształt odpowiedzi) jest liczony i logowany,
nie zatrzymuje innych źródeł ani pobierania historii w tym samym procesie.

Czas zdarzenia dla M5 i PR a2 to `received_at_ms` (najwcześniejszy dla pary źródło i
identyfikator po deduplikacji); `published_ms` pochodzi od wydawcy (może być w przyszłości,
data bez strefy = UTC, Atom bez `published` daje `updated`), więc jest tylko informacją.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import html
import json
import logging
import re
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Literal, cast

from goatcash.stream._impl.archive import ArchiveWriteError, RawArchive
from goatcash.stream._impl.status import NEWS_FILE, STATUS_DIR, write_json_atomic
from goatcash.stream._impl.status import VERSION as STATUS_VERSION

LOG = logging.getLogger("goatcash.stream.news")
MAX_BYTES = 5 * 1024 * 1024
SUMMARY_CHARS = 1000
SEEN_PER_SOURCE = 5000
RECENT_PER_SOURCE = 28  # 7 źródeł × 28 mieści się w limicie wierszy czytanych przez mózg (200)
NEWS_URL_PREFIX = "news:"
ATOM = "{http://www.w3.org/2005/Atom}"
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")

SourceKind = Literal["rss", "okx", "bybit", "okx-status"]
FetchBytes = Callable[[str, dict[str, str]], Coroutine[Any, Any, bytes]]


class NewsError(ValueError):
    """Odpowiedź źródła, której nie da się odczytać (źródło pominięte w tym cyklu)."""


@dataclass(frozen=True, slots=True)
class NewsSource:
    name: str
    kind: SourceKind
    url: str
    params: tuple[tuple[str, str], ...] = ()


SOURCES: tuple[NewsSource, ...] = (
    NewsSource("coindesk", "rss", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    NewsSource("cointelegraph", "rss", "https://cointelegraph.com/rss"),
    NewsSource("theblock", "rss", "https://www.theblock.co/rss.xml"),
    NewsSource("decrypt", "rss", "https://decrypt.co/feed"),
    NewsSource("okx-announcements", "okx", "https://www.okx.com/api/v5/support/announcements"),
    # przerwy i awarie OKX (wejście „problemu giełdy” z karty M1): zaplanowane, trwające, pre_open
    NewsSource("okx-status", "okx-status", "https://www.okx.com/api/v5/system/status"),
    NewsSource(
        "bybit-announcements",
        "bybit",
        "https://api.bybit.com/v5/announcements/index",
        (("locale", "en-US"), ("limit", "50")),
    ),
)


@dataclass(frozen=True, slots=True)
class NewsItem:
    source: str
    item_id: str
    title: str
    url: str
    published_ms: int | None
    summary: str
    category: str
    received_at_ms: int

    def to_json(self) -> str:
        return json.dumps(
            {
                "source": self.source,
                "id": self.item_id,
                "title": self.title,
                "url": self.url,
                "published_ms": self.published_ms,
                "summary": self.summary,
                "category": self.category,
                "received_at_ms": self.received_at_ms,
            },
            ensure_ascii=False,
        )


def utf8_safe(text: str) -> str:
    """Tekst bez samotnych surogatów (JSON z giełdy może je mieć: `"\\ud800"`); bez tego
    zapis UTF-8 archiwum i pliku stanu padał i zatrzymywał newsy (recenzja M39, uwaga 2)."""
    return text.encode("utf-8", "replace").decode("utf-8")


def clean_text(value: str | None, limit: int = SUMMARY_CHARS) -> str:
    """Tekst bez znaczników HTML i encji, z pojedynczymi spacjami, najwyżej `limit` znaków."""
    if not value:
        return ""
    text = SPACE_RE.sub(" ", html.unescape(TAG_RE.sub(" ", value))).strip()
    return text[:limit]


def _date_ms(value: str | None) -> int | None:
    if not value:
        return None
    text = value.strip()
    try:
        moment = parsedate_to_datetime(text)  # RFC 822 (RSS 2.0)
    except (TypeError, ValueError, IndexError):
        try:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00"))  # Atom (RFC 3339)
        except ValueError:
            return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return int(moment.timestamp() * 1000)


def _item_id(*candidates: str | None) -> str:
    for candidate in candidates:
        if candidate and candidate.strip():
            return candidate.strip()
    return ""


def parse_rss(data: bytes, source: str, received_at_ms: int) -> list[NewsItem]:
    """RSS 2.0 (`channel/item`) albo Atom (`feed/entry`)."""
    if len(data) > MAX_BYTES:
        raise NewsError(f"{source}: odpowiedź {len(data)} B > {MAX_BYTES} B")
    try:
        root = ET.fromstring(data)  # noqa: S314 (expat ≥ 2.4; patrz docstring modułu)
    except ET.ParseError as exc:
        raise NewsError(f"{source}: XML ({exc})") from exc
    items: list[NewsItem] = []
    if root.tag == f"{ATOM}feed":
        for entry in root.findall(f"{ATOM}entry"):
            link = entry.find(f"{ATOM}link[@rel='alternate']")
            if link is None:
                link = entry.find(f"{ATOM}link")
            href = link.get("href", "") if link is not None else ""
            title = clean_text(entry.findtext(f"{ATOM}title"), 500)
            item_id = _item_id(entry.findtext(f"{ATOM}id"), href) or _hash(title)
            published = _date_ms(
                entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated")
            )
            summary = clean_text(
                entry.findtext(f"{ATOM}summary") or entry.findtext(f"{ATOM}content")
            )
            category_el = entry.find(f"{ATOM}category")
            category = category_el.get("term", "") if category_el is not None else ""
            items.append(
                NewsItem(source, item_id, title, href, published, summary, category, received_at_ms)
            )
        return [i for i in items if i.title]
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise NewsError(f"{source}: ani RSS 2.0, ani Atom (korzeń {root.tag!r})")
    for item in channel.findall("item"):
        title = clean_text(item.findtext("title"), 500)
        link = (item.findtext("link") or "").strip()
        item_id = _item_id(item.findtext("guid"), link) or _hash(title)
        items.append(
            NewsItem(
                source,
                item_id,
                title,
                link,
                _date_ms(item.findtext("pubDate")),
                clean_text(item.findtext("description")),
                ",".join(clean_text(c.text, 100) for c in item.findall("category") if c.text),
                received_at_ms,
            )
        )
    return [i for i in items if i.title]


def _hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_json(data: bytes, source: str) -> dict[str, Any]:
    if len(data) > MAX_BYTES:
        raise NewsError(f"{source}: odpowiedź {len(data)} B > {MAX_BYTES} B")
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise NewsError(f"{source}: JSON ({exc})") from exc
    if not isinstance(value, dict):
        raise NewsError(f"{source}: JSON nie jest obiektem")
    return cast(dict[str, Any], value)


def _int_or_none(value: object) -> int | None:
    try:
        return int(str(value)) if value not in (None, "") else None
    except ValueError:
        return None


def parse_okx_announcements(data: bytes, source: str, received_at_ms: int) -> list[NewsItem]:
    body = _load_json(data, source)
    if str(body.get("code")) != "0":
        raise NewsError(f"{source}: kod {body.get('code')} {body.get('msg')}")
    items: list[NewsItem] = []
    for page in cast(list[dict[str, Any]], body.get("data") or []):
        for row in cast(list[dict[str, Any]], page.get("details") or []):
            url = str(row.get("url") or "")
            title = clean_text(str(row.get("title") or ""), 500)
            items.append(
                NewsItem(
                    source,
                    _item_id(url) or _hash(title),
                    title,
                    url,
                    _int_or_none(row.get("pTime")),
                    "",
                    str(row.get("annType") or ""),
                    received_at_ms,
                )
            )
    return [i for i in items if i.title]


def parse_bybit_announcements(data: bytes, source: str, received_at_ms: int) -> list[NewsItem]:
    body = _load_json(data, source)
    if body.get("retCode") not in (0, "0"):
        raise NewsError(f"{source}: retCode {body.get('retCode')} {body.get('retMsg')}")
    result = cast(dict[str, Any], body.get("result") or {})
    items: list[NewsItem] = []
    for row in cast(list[dict[str, Any]], result.get("list") or []):
        url = str(row.get("url") or "")
        title = clean_text(str(row.get("title") or ""), 500)
        kind = cast(dict[str, Any], row.get("type") or {})
        tags = [str(t) for t in cast(list[object], row.get("tags") or [])]
        published = _int_or_none(row.get("publishTime")) or _int_or_none(row.get("dateTimestamp"))
        items.append(
            NewsItem(
                source,
                _item_id(url) or _hash(title),
                title,
                url,
                published,
                clean_text(str(row.get("description") or "")),
                ",".join([str(kind.get("key") or ""), *tags]).strip(","),
                received_at_ms,
            )
        )
    return [i for i in items if i.title]


def parse_okx_status(data: bytes, source: str, received_at_ms: int) -> list[NewsItem]:
    """Przerwy techniczne OKX (`/api/v5/system/status`); zmiana stanu to nowy wpis, więc
    archiwum zna przebieg: zaplanowana → trwa → po wznowieniu."""
    body = _load_json(data, source)
    if str(body.get("code")) != "0":
        raise NewsError(f"{source}: kod {body.get('code')} {body.get('msg')}")
    items: list[NewsItem] = []
    for row in cast(list[dict[str, Any]], body.get("data") or []):
        title = clean_text(str(row.get("title") or ""), 500)
        state = str(row.get("state") or "")
        begin, end = _int_or_none(row.get("begin")), _int_or_none(row.get("end"))
        key = f"{title}|{state}|{begin}|{end}|{row.get('serviceType')}"
        items.append(
            NewsItem(
                source,
                _hash(key),
                title,
                str(row.get("href") or ""),
                begin,
                clean_text(f"koniec: {end}; {row.get('scheDesc') or ''}".strip("; ")),
                f"status:{state}:typ{row.get('maintType') or ''}"
                f":usluga{row.get('serviceType') or ''}",
                received_at_ms,
            )
        )
    return [i for i in items if i.title]


PARSERS = {
    "rss": parse_rss,
    "okx": parse_okx_announcements,
    "bybit": parse_bybit_announcements,
    "okx-status": parse_okx_status,
}


@dataclass(slots=True)
class NewsCollector:
    archive: RawArchive
    sources: tuple[NewsSource, ...] = SOURCES
    seen: dict[str, OrderedDict[str, None]] = field(
        default_factory=dict[str, OrderedDict[str, None]]
    )
    new_items: Counter[str] = field(default_factory=Counter[str])
    errors: Counter[str] = field(default_factory=Counter[str])
    last_ok_ms: dict[str, int] = field(default_factory=dict[str, int])
    status_dir: Path | None = None  # pliki stanu panelu (M39); domyślnie <archiwum>/status
    # Ostatnio opublikowane wpisy do panelu (decyzja M39) i analityka newsów, osobno na źródło:
    # po restarcie wszystko jest „nowe” i 50 ogłoszeń jednej giełdy wypierało całą prasę.
    recent: dict[str, list[dict[str, object]]] = field(
        default_factory=dict[str, list[dict[str, object]]]
    )

    def _is_new(self, item: NewsItem) -> bool:
        seen = self.seen.setdefault(item.source, OrderedDict())
        if item.item_id in seen:
            return False
        seen[item.item_id] = None
        while len(seen) > SEEN_PER_SOURCE:
            seen.popitem(last=False)
        return True

    def latest(self) -> list[dict[str, object]]:
        """Ostatnie wpisy wszystkich źródeł, od najnowszej publikacji."""
        return sorted((row for rows in self.recent.values() for row in rows), key=_age)

    async def poll(self, fetch: FetchBytes, now_ms: Callable[[], int]) -> None:
        """Jeden cykl: każde źródło po kolei; błąd źródła liczony i logowany, reszta dalej."""
        for source in self.sources:
            try:
                data = await fetch(source.url, dict(source.params))
                received = now_ms()
                items = PARSERS[source.kind](data, source.name, received)
            except Exception as exc:
                self.errors[source.name] += 1
                LOG.warning("newsy: %s: %s: %s", source.name, type(exc).__name__, exc)
                continue
            for raw_item in items:
                item = replace(
                    raw_item,
                    source=utf8_safe(raw_item.source),
                    item_id=utf8_safe(raw_item.item_id),
                    title=utf8_safe(raw_item.title),
                    url=utf8_safe(raw_item.url),
                    summary=utf8_safe(raw_item.summary),
                    category=utf8_safe(raw_item.category),
                )
                if self._is_new(item):
                    self.new_items[source.name] += 1
                    self.recent.setdefault(item.source, []).append(
                        {
                            "source": item.source,
                            "title": item.title,
                            "url": item.url,
                            "published_ms": item.published_ms,
                            "received_at_ms": item.received_at_ms,
                            "category": item.category,
                        }
                    )
                    self.archive.add(
                        "news", NEWS_URL_PREFIX + source.name, item.received_at_ms, item.to_json()
                    )
            if source.name in self.recent:
                self.recent[source.name] = sorted(self.recent[source.name], key=_age)[
                    :RECENT_PER_SOURCE
                ]
            self.last_ok_ms[source.name] = received
        try:
            self.archive.flush(now_ms(), force=True)
        except ArchiveWriteError as exc:  # bufor zostaje do następnego cyklu
            self.errors["archive"] += 1
            LOG.error("newsy: zapis archiwum: %s", exc)


def http_fetch_bytes(session: Any, *, user_agent: str = "goatcash-news/1.0") -> FetchBytes:
    """GET z limitem rozmiaru; błędy sieci i HTTP jako `NewsError` (źródło pominięte)."""
    import aiohttp  # noqa: PLC0415

    async def fetch(url: str, params: dict[str, str]) -> bytes:
        chunks: list[bytes] = []
        total = 0
        try:
            async with session.get(
                url, params=params or None, headers={"User-Agent": user_agent}
            ) as resp:
                if resp.status != 200:  # noqa: PLR2004
                    raise NewsError(f"{url}: HTTP {resp.status}")
                if resp.content_length is not None and resp.content_length > MAX_BYTES:
                    raise NewsError(f"{url}: Content-Length {resp.content_length} > {MAX_BYTES}")
                while True:
                    # kawałkami: aiohttp ogranicza też rozpakowanie gzip na jedno wywołanie
                    chunk = cast(bytes, await resp.content.read(65536))
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise NewsError(f"{url}: odpowiedź > {MAX_BYTES} B")
                    chunks.append(chunk)
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise NewsError(f"{url}: {type(exc).__name__} {exc}") from exc
        return b"".join(chunks)

    return fetch


def _age(row: dict[str, object]) -> int:
    """Klucz „najnowsze pierwsze”; bez daty albo z datą z przyszłości liczy się chwila pobrania."""
    received, published = cast(int, row["received_at_ms"]), row["published_ms"]
    return -min(received, published) if isinstance(published, int) else -received


async def keep_news(
    collector: NewsCollector,
    fetch: FetchBytes,
    *,
    stop: asyncio.Event,
    now_ms: Callable[[], int],
    interval_s: float = 300.0,
) -> None:
    """Cykle co `interval_s` do `stop`; statystyki cyklu jako JSON w logu."""
    while not stop.is_set():
        await collector.poll(fetch, now_ms)
        status_dir = collector.status_dir or collector.archive.root / STATUS_DIR
        write_json_atomic(  # podgląd dla panelu: żaden błąd zapisu nie zatrzymuje newsów
            status_dir / NEWS_FILE,
            {
                "version": STATUS_VERSION,
                "ts_ms": now_ms(),
                "new_items": dict(collector.new_items),
                "errors": dict(collector.errors),
                "last_ok_ms": collector.last_ok_ms,
                "recent": collector.latest(),
            },
        )
        LOG.info(
            json.dumps(
                {
                    "event": "news_poll",
                    "ts_ms": now_ms(),
                    "new_items": dict(collector.new_items),
                    "errors": dict(collector.errors),
                    "last_ok_ms": collector.last_ok_ms,
                }
            )
        )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
