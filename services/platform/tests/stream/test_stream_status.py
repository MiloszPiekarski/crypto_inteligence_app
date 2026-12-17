"""Pliki stanu dla panelu „Mózg AI: dane na żywo” (krok M1, decyzja M39).

Prawdziwa kaseta ze staging przechodzi przez `Collector` jak w procesie `stream`; plik stanu
ma mieć ostatnie świece, arkusz, kontrakty i likwidacje zgodne z wiadomościami kasety
(liczonymi niezależnie od parserów), a zapis ma być atomowy i odporny na błąd dysku.
"""

from __future__ import annotations

import asyncio
import gzip
import json
from pathlib import Path
from typing import Any, cast

import pytest

from goatcash.stream._impl import news as news_mod
from goatcash.stream._impl.archive import DiskUsage, RawArchive
from goatcash.stream._impl.news import NewsCollector, NewsItem, NewsSource, keep_news
from goatcash.stream._impl.parse import BYBIT_SPOT_URL, OKX_BUSINESS_URL
from goatcash.stream._impl.runner import Collector
from goatcash.stream._impl.status import write_json_atomic
from goatcash.stream.api import Cassette, Feed, iter_archive

FIXTURE = Path(__file__).parent / "fixtures" / "kaseta-staging-20261217b.jsonl.gz"
MIN = 60_000


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def test_stream_status_matches_cassette(tmp_path: Path) -> None:  # noqa: PLR0912
    cassette = Cassette.loads(gzip.decompress(FIXTURE.read_bytes()).decode("utf-8"))
    pairs = tuple(p for p in cassette.pairs if p != "USDC-USDT")
    feed = Feed(symbols=pairs)
    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    first = cassette.messages[0].received_at_ms
    last = cassette.messages[-1].received_at_ms
    collector = Collector(feed, archive, lambda: first)
    for message in cassette.messages:
        collector.on_message(message.url)(message.raw, message.received_at_ms)
    collector.pipeline.flush(last + 2 * MIN)
    stats = collector.minute_stats(last + 2 * MIN)
    collector.write_status(last + 2 * MIN, stats)
    status = cast(dict[str, Any], json.loads((tmp_path / "status" / "stream.json").read_text()))

    assert status["pairs"] == list(pairs)
    per_url = {c["url"]: c for c in status["connections"]}
    counted: dict[str, int] = {}
    for m in cassette.messages:
        counted[m.url] = counted.get(m.url, 0) + 1
    assert {u: c["messages_last_minute"] for u, c in per_url.items() if u in counted} == counted
    assert all(c["messages_total"] == c["messages_last_minute"] for c in per_url.values())

    # ostatnia zamknięta świeca 1 min spot liczona wprost z JSON kasety
    expected_close: dict[tuple[str, str], tuple[int, float]] = {}
    for m in cassette.messages:
        if not m.raw.startswith("{"):
            continue
        msg = cast(dict[str, Any], json.loads(m.raw))
        if m.url == OKX_BUSINESS_URL and msg.get("arg", {}).get("channel") == "candle1m":
            for row in msg.get("data", []):
                if row[8] == "1":
                    key = ("okx", msg["arg"]["instId"])
                    expected_close[key] = max(
                        expected_close.get(key, (0, 0.0)), (int(row[0]), float(row[4]))
                    )
        elif m.url == BYBIT_SPOT_URL and str(msg.get("topic", "")).startswith("kline.1."):
            for row in msg.get("data", []):
                if row["confirm"]:
                    key = ("bybit", msg["topic"].split(".")[2].replace("USDT", "-USDT"))
                    expected_close[key] = max(
                        expected_close.get(key, (0, 0.0)), (int(row["start"]), float(row["close"]))
                    )
    markets = {(r["exchange"], r["symbol"]): r for r in status["markets"]}
    for key, (ts, close) in expected_close.items():
        if key[1] in pairs:
            assert markets[key]["candle_ts_ms"] == ts
            assert markets[key]["close"] == pytest.approx(close)
    for exchange in ("okx", "bybit"):
        for symbol in pairs:
            row = markets[(exchange, symbol)]
            assert row["spread_bps"] >= 0
            assert row["funding_rate"] is not None
            assert row["open_interest"] is not None
            assert abs(row["mid"] / row["close"] - 1) < 0.01
    assert status["latency_p99_ms"] is not None


def test_status_write_is_atomic_and_tolerates_disk_errors(tmp_path: Path) -> None:
    path = tmp_path / "status" / "x.json"
    assert write_json_atomic(path, {"a": 1})
    assert json.loads(path.read_text()) == {"a": 1}
    assert not (tmp_path / "status" / "x.json.tmp").exists()
    (tmp_path / "plik").write_text("")
    assert not write_json_atomic(tmp_path / "plik" / "x.json", {"a": 1})  # katalog to plik


def test_news_status_lists_recent_items_newest_first(tmp_path: Path) -> None:
    rss = b"""<?xml version="1.0"?><rss version="2.0"><channel>
    <item><title>Pierwszy</title><link>https://a/1</link><guid>1</guid></item>
    <item><title>Drugi</title><link>https://a/2</link><guid>2</guid></item>
    </channel></rss>"""

    async def fetch(_url: str, _params: dict[str, str]) -> bytes:
        return rss

    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    collector = NewsCollector(archive, (NewsSource("wydawca", "rss", "https://rss"),))
    stop = asyncio.Event()

    async def once() -> None:
        task = asyncio.create_task(
            keep_news(collector, fetch, stop=stop, now_ms=lambda: 1_000, interval_s=60)
        )
        await asyncio.sleep(0.05)
        stop.set()
        await task

    asyncio.run(once())
    status = json.loads((tmp_path / "status" / "news.json").read_text())
    assert [i["title"] for i in status["recent"]] == ["Drugi", "Pierwszy"]
    assert status["recent"][0]["url"] == "https://a/2"
    assert status["new_items"] == {"wydawca": 2}


def test_lone_surrogate_in_title_does_not_stop_news(tmp_path: Path) -> None:
    """Recenzja M39, uwaga 2: samotny surogat w tytule ogłoszenia (JSON giełdy) nie może
    zatrzymać zapisu archiwum ani pliku stanu."""
    rss = b"""<?xml version="1.0"?><rss version="2.0"><channel>
    <item><title>OK</title><link>https://a/1</link><guid>1</guid></item>
    </channel></rss>"""

    def okx(data: bytes, source: str, received_at_ms: int) -> list[NewsItem]:
        del data
        return [NewsItem(source, "x1", "A\ud800B", "https://a/2", None, "", "", received_at_ms)]

    async def fetch(_url: str, _params: dict[str, str]) -> bytes:
        return rss

    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    collector = NewsCollector(archive, (NewsSource("wydawca", "rss", "https://rss"),))
    stop = asyncio.Event()
    news_mod.PARSERS["rss"], original = okx, news_mod.PARSERS["rss"]
    try:

        async def once() -> None:
            task = asyncio.create_task(
                keep_news(collector, fetch, stop=stop, now_ms=lambda: 1_000, interval_s=60)
            )
            await asyncio.sleep(0.05)
            stop.set()
            await task

        asyncio.run(once())
    finally:
        news_mod.PARSERS["rss"] = original
    status = json.loads((tmp_path / "status" / "news.json").read_text())
    assert status["recent"][0]["title"] == "A?B"
    rows = [r for p in tmp_path.rglob("*.jsonl.gz") for r in iter_archive(p)]
    assert len(rows) == 1
