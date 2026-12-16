"""Proces `python -m goatcash.stream run`: zbieranie danych na żywo (krok M1, decyzja M30).

Wszystkie połączenia z `Feed` (OKX public i business, Bybit spot i linear) działają naraz.
Każda wiadomość:
1. trafia do archiwum surowego (`RawArchive`), z wyjątkiem kanałów arkusza (te jako migawka
   20 poziomów co sekundę z lokalnego arkusza),
2. przechodzi przez `Pipeline` (parsery, arkusze, agregaty minutowe, kontrola jakości).
Prośby `Pipeline` o ponowną subskrypcję arkusza idą do kolejek wysyłki połączeń. Co minutę
w logu jeden wiersz JSON ze statystykami (wiadomości na adres, luki arkusza, błędy, opóźnienie
p50 i p99, strumienie nieświeże, zapisane bajty, wolne miejsce): to są liczby do raportu
tygodnia G20a. Heartbeat w /tmp co 10 s dla healthchecka Compose.

`paused` (zmienna `GOATCASH_STREAM_PAUSED=1` albo `GOATCASH_INGEST_PAUSED=1`): proces żyje
i odświeża heartbeat, ale nie łączy się z giełdami (test Compose w CI, awaryjne wstrzymanie).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import signal
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from goatcash.stream._impl.archive import RawArchive
from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.parse import BYBIT_SPOT_URL, OKX_PUBLIC_URL
from goatcash.stream._impl.replay import Pipeline
from goatcash.stream._impl.transport import Connector, run_connection, wall_clock_ms

LOG = logging.getLogger("goatcash.stream")
HEARTBEAT = Path("/tmp/goatcash-stream.heartbeat")  # noqa: S108 (tmpfs kontenera)
BOOK_URLS = {OKX_PUBLIC_URL: "okx", BYBIT_SPOT_URL: "bybit"}
BOOK_SNAPSHOT_MS = 1_000
STATS_MS = 60_000


def exchange_of(url: str) -> str:
    return "okx" if "okx" in url else "bybit"


def is_book_message(raw: str) -> bool:
    """Wiadomość kanału arkusza (OKX `books`, Bybit `orderbook.50`) bez parsowania JSON."""
    return '"channel":"books"' in raw.replace(" ", "") or '"topic":"orderbook.' in raw


def percentile(values: list[int], q: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


class Collector:
    """Stan procesu: archiwum, potok, kolejki wysyłki i liczniki do statystyk minutowych."""

    def __init__(self, feed: Feed, archive: RawArchive, clock_ms: Callable[[], int]) -> None:
        self.feed = feed
        self.archive = archive
        self.clock_ms = clock_ms
        self.pipeline = Pipeline(feed, start_ms=clock_ms())
        self.outboxes: dict[str, asyncio.Queue[str]] = {}
        self.messages: Counter[str] = Counter()
        self._last_book_ms = 0

    def on_message(self, url: str) -> Callable[[str, int], None]:
        exchange = exchange_of(url)

        def handle(raw: str, received_at_ms: int) -> None:
            self.messages[url] += 1
            if not is_book_message(raw):
                self.archive.add(exchange, url, received_at_ms, raw)
            self.pipeline.handle(url, raw, received_at_ms)
            if self.pipeline.requests:
                for target, text in self.pipeline.requests:
                    self.outboxes.setdefault(target, asyncio.Queue()).put_nowait(text)
                self.pipeline.requests.clear()

        return handle

    def on_connect(self, url: str) -> Callable[[], None] | None:
        exchange = BOOK_URLS.get(url)
        if exchange is None:
            return None  # połączenie bez arkusza: nie ruszamy arkuszy giełdy
        return lambda: self.pipeline.reset_books(exchange)

    def snapshot_books(self, now_ms: int) -> None:
        """Migawki górnych 20 poziomów gotowych arkuszy do archiwum (co sekundę)."""
        if now_ms - self._last_book_ms < BOOK_SNAPSHOT_MS:
            return
        self._last_book_ms = now_ms
        for exchange, symbol, ts, bids, asks in self.pipeline.top_books():
            self.archive.add_book(
                exchange,
                symbol,
                ts,
                now_ms,
                [(str(p), str(s)) for p, s in bids],
                [(str(p), str(s)) for p, s in asks],
            )

    def minute_stats(self, now_ms: int) -> dict[str, object]:
        out = self.pipeline.drain()
        stats: dict[str, object] = {
            "event": "stream_stats",
            "ts_ms": now_ms,
            "messages": dict(self.messages),
            "candles": len(out.candles),
            "trade_minutes": len(out.trade_minutes),
            "book_minutes": len(out.book_minutes),
            "liquidations": len(out.liquidations),
            "dq_events": Counter(e.kind for e in out.dq_events),
            "book_gaps": {f"{e}:{s}": n for (e, s), n in out.book_gaps.items()},
            "book_dropped": sum(out.book_dropped.values()),
            "parse_errors": dict(out.parse_errors),
            "exchange_errors": out.exchange_errors[:5],
            "latency_p50_ms": percentile(out.latencies_ms, 0.5),
            "latency_p99_ms": percentile(out.latencies_ms, 0.99),
            "stale": [":".join(k) for k in self.pipeline.freshness.stale(now_ms)],
            "archive_records": self.archive.stats.records,
            "archive_bytes_written": self.archive.stats.bytes_written,
            "archive_dropped_book": self.archive.stats.dropped_book,
            "archive_dropped_all": self.archive.stats.dropped_all,
            "disk_free": round(self.archive.stats.free_fraction, 4),
        }
        self.messages.clear()
        return stats


async def _ticker(
    collector: Collector, stop: asyncio.Event, heartbeat: Path, tick_s: float
) -> None:
    last_stats = collector.clock_ms()
    while not stop.is_set():
        now = collector.clock_ms()
        heartbeat.touch()
        collector.snapshot_books(now)
        collector.pipeline.flush(now)
        collector.archive.flush(now)
        if now - last_stats >= STATS_MS:
            last_stats = now
            stats = collector.minute_stats(now)
            LOG.info(json.dumps(stats, default=str, ensure_ascii=False))
            if collector.archive.stats.free_fraction < collector.archive.book_min_free:
                LOG.error("stream: mało miejsca na dysku (%.1f%% wolnego)", stats["disk_free"])
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=tick_s)
    collector.archive.flush(collector.clock_ms(), force=True)


async def run(  # noqa: PLR0913
    feed: Feed,
    archive: RawArchive,
    connector: Connector,
    *,
    stop: asyncio.Event | None = None,
    paused: bool = False,
    heartbeat: Path = HEARTBEAT,
    clock_ms: Callable[[], int] = wall_clock_ms,
    tick_s: float = 1.0,
) -> Collector:
    """Zbieraj do `stop` (SIGTERM, SIGINT albo zdarzenie z testu)."""
    stop = stop or asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError, RuntimeError):  # Windows, wątek testu
            loop.add_signal_handler(sig, stop.set)
    collector = Collector(feed, archive, clock_ms)
    if paused:
        LOG.info("stream: wstrzymany (GOATCASH_STREAM_PAUSED=1), bez połączeń z giełdami")
        while not stop.is_set():
            heartbeat.touch()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=10)
        return collector
    LOG.info("stream: start, %d par, archiwum %s", len(feed.symbols), archive.root)
    tasks: list[asyncio.Task[object]] = [
        asyncio.create_task(_ticker(collector, stop, heartbeat, tick_s))
    ]
    for conn in feed.connections():
        tasks.append(
            asyncio.create_task(
                run_connection(
                    conn,
                    collector.on_message(conn.url),
                    stop,
                    connector,
                    outbox=collector.outboxes.setdefault(conn.url, asyncio.Queue()),
                    on_connect=collector.on_connect(conn.url),
                    clock_ms=clock_ms,
                )
            )
        )
    await stop.wait()
    done, pending = await asyncio.wait(tasks, timeout=40)
    for task in pending:
        task.cancel()
    for task in done:
        if task.exception() is not None:
            LOG.error("stream: zadanie zakończone wyjątkiem %r", task.exception())
    return collector


def run_from_args(out: Path, pairs: int | None, paused: bool) -> int:
    from goatcash.stream._impl.transport import aiohttp_connector  # noqa: PLC0415

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    feed = Feed.from_universe(limit=pairs)
    asyncio.run(run(feed, RawArchive(out), aiohttp_connector(), paused=paused))
    return 0
