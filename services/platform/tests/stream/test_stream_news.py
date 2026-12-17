"""Newsy bez LLM (krok M1, pkt 4a; decyzja M36; bramka G20a: 100% pól na kasetach).

Kasety: prawdziwa odpowiedź ogłoszeń OKX z 17.12.2026 (`fixtures/okx-announcements-20261217.json`),
przykład ogłoszeń Bybit z dokumentacji v5, RSS 2.0 i Atom według specyfikacji (CDATA z HTML,
`guid`, kategorie, daty RFC 822 i RFC 3339).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from goatcash.stream._impl.archive import DiskUsage, RawArchive, iter_archive
from goatcash.stream._impl.news import (
    MAX_BYTES,
    NewsCollector,
    NewsError,
    NewsSource,
    clean_text,
    parse_bybit_announcements,
    parse_okx_announcements,
    parse_rss,
)

FIXTURES = Path(__file__).parent / "fixtures"
RX = 1_797_500_000_000

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Wydawca</title>
<item>
  <title>Bitcoin &amp; ETF: inflows rise</title>
  <link>https://example.com/a</link>
  <guid isPermaLink="false">abc-123</guid>
  <pubDate>Wed, 16 Dec 2026 10:00:00 +0000</pubDate>
  <description><![CDATA[<p>Lead <b>tekst</b> &amp; reszta</p>]]></description>
  <category>Markets</category><category>ETF</category>
</item>
<item>
  <title>Bez guid</title>
  <link>https://example.com/b</link>
</item>
<item><description>bez tytułu, pominięty</description></item>
</channel></rss>""".encode()

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title>
<entry>
  <title>Delisting notice</title>
  <link rel="alternate" href="https://example.com/d"/>
  <id>tag:example.com,2026:d</id>
  <published>2026-12-16T09:30:00Z</published>
  <summary type="html">&lt;p&gt;We will delist XYZ&lt;/p&gt;</summary>
  <category term="announcements"/>
</entry>
</feed>"""

BYBIT = {
    "retCode": 0,
    "retMsg": "OK",
    "result": {
        "total": 735,
        "list": [
            {
                "title": "New Listing: Arbitrum (ARB) — Deposit, Trade and Stake ARB",
                "description": "Bybit is excited to announce the listing of ARB!",
                "type": {"title": "New Listings", "key": "new_crypto"},
                "tags": ["Spot", "Spot Listings"],
                "url": "https://announcements.bybit.com/en-US/article/new-listing-arb/",
                "dateTimestamp": 1679045608000,
                "publishTime": 1679045609000,
            }
        ],
    },
    "time": 1679415136117,
}


LAUGHS = (
    '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa">'
    + "".join(f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(9))
    + "]><rss><channel><item><title>&j;</title></item></channel></rss>"
).encode()


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def test_rss_fields_are_complete_and_clean() -> None:
    first, second = parse_rss(RSS, "wydawca", RX)
    assert first.title == "Bitcoin & ETF: inflows rise"
    assert (first.item_id, first.url) == ("abc-123", "https://example.com/a")
    assert first.published_ms == 1_797_415_200_000  # 16.12.2026 10:00 UTC
    assert first.summary == "Lead tekst & reszta"
    assert first.category == "Markets,ETF"
    assert first.received_at_ms == RX
    assert second.item_id == "https://example.com/b"  # bez guid: link
    assert second.published_ms is None


def test_atom_fields() -> None:
    (entry,) = parse_rss(ATOM, "blog", RX)
    assert (entry.title, entry.url, entry.item_id) == (
        "Delisting notice",
        "https://example.com/d",
        "tag:example.com,2026:d",
    )
    assert entry.published_ms == 1_797_413_400_000
    assert entry.summary == "We will delist XYZ"
    assert entry.category == "announcements"


def test_real_okx_announcements_cassette() -> None:
    data = (FIXTURES / "okx-announcements-20261217.json").read_bytes()
    raw = json.loads(data)["data"][0]["details"]
    items = parse_okx_announcements(data, "okx-announcements", RX)
    assert len(items) == len(raw) == 20
    for item, row in zip(items, raw, strict=True):
        assert item.title == row["title"].strip()  # prawdziwe tytuły mają spacje na końcu
        assert item.url == item.item_id == row["url"]
        assert item.published_ms == int(row["pTime"])
        assert item.category == row["annType"]
        assert item.category  # typ ogłoszenia OKX (np. announcements-delistings)


def test_bybit_announcements_docs_example() -> None:
    (item,) = parse_bybit_announcements(json.dumps(BYBIT).encode(), "bybit-announcements", RX)
    assert item.title.startswith("New Listing: Arbitrum")
    assert item.published_ms == 1_679_045_609_000  # publishTime przed dateTimestamp
    assert item.category == "new_crypto,Spot,Spot Listings"
    assert item.summary == "Bybit is excited to announce the listing of ARB!"


@pytest.mark.parametrize(
    "data",
    [
        b"<rss><channel><item><title>urwany",
        b"<html><body>Just a moment...</body></html>",  # strona Cloudflare zamiast RSS
        b"x" * (MAX_BYTES + 1),
        LAUGHS,  # rozwinięcie encji wykładniczo: expat ≥ 2.4 przerywa zamiast zjeść pamięć
    ],
)
def test_bad_feeds_raise_news_error(data: bytes) -> None:
    with pytest.raises(NewsError):
        parse_rss(data, "zle", RX)


def test_announcement_errors_raise_news_error() -> None:
    with pytest.raises(NewsError):
        parse_okx_announcements(b'{"code":"50011","msg":"Too many"}', "okx", RX)
    with pytest.raises(NewsError):
        parse_bybit_announcements(b'{"retCode":10006}', "bybit", RX)
    with pytest.raises(NewsError):
        parse_okx_announcements(b"[1,2]", "okx", RX)


def test_clean_text_limits_and_strips() -> None:
    assert clean_text("<a href='x'>A</a>\n\n  b &lt;c&gt;") == "A b <c>"
    assert clean_text("x" * 2000, 10) == "x" * 10
    assert clean_text(None) == ""


def test_collector_archives_new_items_once_and_isolates_source_errors(tmp_path: Path) -> None:
    sources = (
        NewsSource("wydawca", "rss", "https://rss"),
        NewsSource("zepsuty", "rss", "https://zly"),
        NewsSource("bybit-announcements", "bybit", "https://bybit", (("locale", "en-US"),)),
    )
    calls: list[tuple[str, dict[str, str]]] = []

    async def fetch(url: str, params: dict[str, str]) -> bytes:
        calls.append((url, params))
        if url == "https://zly":
            raise NewsError("HTTP 403")
        return RSS if url == "https://rss" else json.dumps(BYBIT).encode()

    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    collector = NewsCollector(archive, sources)
    clock = iter(range(RX, RX + 100))

    def now() -> int:
        return next(clock)

    asyncio.run(collector.poll(fetch, now))
    asyncio.run(collector.poll(fetch, now))  # drugi cykl: te same wpisy, nic nowego
    assert dict(collector.new_items) == {"wydawca": 2, "bybit-announcements": 1}
    assert dict(collector.errors) == {"zepsuty": 2}
    assert ("https://bybit", {"locale": "en-US"}) in calls
    rows = [r for p in (tmp_path / "news").rglob("*.jsonl.gz") for r in iter_archive(p)]
    assert sorted(u for u, _, _ in rows) == [
        "news:bybit-announcements",
        "news:wydawca",
        "news:wydawca",
    ]
    record: dict[str, Any] = json.loads(next(raw for u, _, raw in rows if u == "news:wydawca"))
    assert set(record) == {
        "source",
        "id",
        "title",
        "url",
        "published_ms",
        "summary",
        "category",
        "received_at_ms",
    }
