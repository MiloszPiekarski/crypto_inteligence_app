"""Proces `python -m goatcash.stream run`: zbieranie danych na żywo (krok M1, decyzja M30).

Wszystkie połączenia z `Feed` (OKX public i business, Bybit spot i linear) działają naraz.
Każda wiadomość:
1. trafia do archiwum surowego (`RawArchive`), z wyjątkiem kanałów arkusza (te jako migawka
   20 poziomów co sekundę z lokalnego arkusza),
2. przechodzi przez `Pipeline` (parsery, arkusze, agregaty minutowe, kontrola jakości).
Prośby `Pipeline` o ponowną subskrypcję arkusza idą do kolejek wysyłki połączeń. Co minutę
w logu jeden wiersz JSON ze statystykami (wiadomości na adres, luki arkusza, błędy, opóźnienie
p50 i p99, strumienie nieświeże, zapisane bajty, wolne miejsce): to są liczby do raportu
tygodnia G20a.

Odporność na pracę bez nadzoru (recenzja `docs/recenzje/mozg-ai-m1-a2-0.md`):
- heartbeat w /tmp (healthcheck Compose) jest odświeżany tylko wtedy, gdy każda giełda
  przysłała coś w ostatnich `FLOW_MS`, więc „żyje, ale nic nie zbiera” jest widoczne jako
  `unhealthy`;
- gdy którekolwiek zadanie (połączenie albo zegar) skończy się przed `stop`, proces zapisuje
  bufory i kończy się kodem 1, a Docker (`restart: unless-stopped`) uruchamia go od nowa;
  zapis archiwum nieudany `FLUSH_FAILURES_FATAL` razy z rzędu kończy proces tak samo;
- po zerwaniu połączenia arkusze giełdy są unieważniane od razu (bez migawek zamrożonego
  arkusza z bieżącym czasem odbioru), a stare prośby o ponowną subskrypcję są odrzucane.

`paused` (zmienna `GOATCASH_STREAM_PAUSED=1` albo `GOATCASH_INGEST_PAUSED=1`): proces żyje
i odświeża heartbeat, ale nie łączy się z giełdami (test Compose w CI, awaryjne wstrzymanie).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import signal
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import cast

from goatcash.stream._impl.archive import ArchiveWriteError, RawArchive
from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.parse import BYBIT_LINEAR_URL, BYBIT_SPOT_URL, OKX_PUBLIC_URL
from goatcash.stream._impl.replay import Output, Pipeline
from goatcash.stream._impl.status import (
    STATUS_DIR,
    STREAM_FILE,
    VERSION,
    LiveStatus,
    write_json_atomic,
)
from goatcash.stream._impl.sysmeter import SysMeter
from goatcash.stream._impl.tape import TAPE_FILE, MinuteTape
from goatcash.stream._impl.transport import Connector, run_connection, wall_clock_ms

LOG = logging.getLogger("goatcash.stream")
HEARTBEAT = Path("/tmp/goatcash-stream.heartbeat")  # noqa: S108 (tmpfs kontenera)
BOOK_URLS = {OKX_PUBLIC_URL: "okx", BYBIT_SPOT_URL: "bybit"}
BOOK_SNAPSHOT_MS = 1_000
STATS_MS = 60_000
STATS_URL = "stats:minute"  # statystyki minutowe także w archiwum (raport 7 dni, G20a)
RUN_URL = "meta:run"  # pierwszy wiersz uruchomienia: pary procesu (kompaktacja, M38)
DERIV_URL_PREFIX = "deriv1m:"  # migawka funding, OI, mark i indeksu co minutę
FLOW_MS = 90_000
FLUSH_FAILURES_FATAL = 6
SHUTDOWN_S = 2.0  # potem anulujemy: odebrane wiadomości są już w buforze archiwum


def exchange_of(url: str) -> str:
    return "okx" if "okx" in url else "bybit"


def is_book_message(raw: str) -> bool:
    """Dane kanału arkusza (OKX `books`, Bybit `orderbook.50`) bez parsowania JSON.

    Potwierdzenia i błędy subskrypcji arkusza (bez `action`) zostają w archiwum.
    """
    compact = raw.replace(" ", "")
    if '"channel":"books"' in compact:
        return '"action":' in compact
    return '"topic":"orderbook.' in compact


def percentile(values: list[int], q: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


class Collector:
    """Stan procesu: archiwum, potok, kolejki wysyłki i liczniki do statystyk minutowych."""

    def __init__(
        self,
        feed: Feed,
        archive: RawArchive,
        clock_ms: Callable[[], int],
        status_dir: Path | None = None,
    ) -> None:
        self.feed = feed
        # pliki stanu dla panelu (M39): osobny wolumen tylko do odczytu w api
        self.status_dir = status_dir if status_dir is not None else archive.root / STATUS_DIR
        self.archive = archive
        self.clock_ms = clock_ms
        self.pipeline = Pipeline(feed, start_ms=clock_ms())
        self.outboxes: dict[str, asyncio.Queue[str]] = {}
        self.loop_lag_ms_max = 0.0  # najdłuższe spóźnienie taktu od ostatnich statystyk
        self.messages: Counter[str] = Counter()
        self.started_ms = clock_ms()
        self.last_message_ms: dict[str, int] = {}
        self.failed: str | None = None
        self.meter = SysMeter()
        self._last_book_ms = 0
        self.live = LiveStatus()  # podgląd dla panelu (decyzja M39)
        self.tape = MinuteTape()  # ostatnia godzina dla agentów Mózgu AI (BA6)

    def on_message(self, url: str) -> Callable[[str, int], None]:
        exchange = exchange_of(url)

        def handle(raw: str, received_at_ms: int) -> None:
            self.messages[url] += 1
            self.last_message_ms[exchange] = received_at_ms
            # Bybit `tickers` kontraktów co 100 ms na parę: jak arkusz, tylko migawka co minutę
            bybit_derivative = url == BYBIT_LINEAR_URL and '"topic":"tickers.' in raw.replace(
                " ", ""
            )
            if not (is_book_message(raw) or bybit_derivative):
                self.archive.add(exchange, url, received_at_ms, raw)
            self.pipeline.handle(url, raw, received_at_ms)
            if self.pipeline.requests:
                for target, text in self.pipeline.requests:
                    self.outboxes.setdefault(target, asyncio.Queue()).put_nowait(text)
                self.pipeline.requests.clear()

        return handle

    def on_connect(self, url: str) -> Callable[[], None] | None:
        """Nowe połączenie z arkuszem: stare prośby o ponowną subskrypcję są nieaktualne."""
        if url not in BOOK_URLS:
            return None  # połączenie bez arkusza: nie ruszamy arkuszy giełdy
        outbox = self.outboxes.setdefault(url, asyncio.Queue())

        def connected() -> None:
            while not outbox.empty():
                outbox.get_nowait()

        return connected

    def on_disconnect(self, url: str) -> Callable[[], None] | None:
        """Zerwane połączenie z arkuszem: arkusze giełdy nieważne do nowej migawki."""
        exchange = BOOK_URLS.get(url)
        if exchange is None:
            return None
        return lambda: self.pipeline.reset_books(exchange)

    def flowing(self, now_ms: int) -> bool:
        """Czy każda giełda przysłała coś w ostatnich `FLOW_MS` (albo proces dopiero ruszył)."""
        if now_ms - self.started_ms < FLOW_MS:
            return True
        return all(
            now_ms - self.last_message_ms.get(ex, -FLOW_MS - 1) <= FLOW_MS
            for ex in self.feed.exchanges
        )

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

    def write_run_header(self, now_ms: int) -> None:
        """Pary i stablecoiny tego uruchomienia na początku archiwum każdej giełdy, żeby
        kompaktacja dnia znała pary z chwili zbierania, a nie z bieżącego uniwersum."""
        header = json.dumps(
            {"symbols": list(self.feed.symbols), "stables": list(self.feed.stables)}
        )
        for exchange in self.feed.exchanges:
            self.archive.add(exchange, RUN_URL, now_ms, header)

    def snapshot_derivatives(self, now_ms: int) -> None:
        """Stan funding, OI, mark i indeksu każdego kontraktu do archiwum (co minutę)."""
        for exchange, symbol, state in self.pipeline.derivative_snapshots():
            record = {"symbol": symbol, **state}
            self.archive.add(
                exchange, DERIV_URL_PREFIX + exchange, now_ms, json.dumps(record, default=str)
            )

    def status(self, now_ms: int, stats: dict[str, object]) -> dict[str, object]:
        """Stan do panelu: połączenia, opóźnienie, procesor, rynki i likwidacje (M39)."""
        per_minute = cast(dict[str, int], stats.get("messages", {}))
        return {
            "version": VERSION,
            "ts_ms": now_ms,
            "started_ms": self.started_ms,
            "pairs": list(self.feed.symbols),
            "stables": list(self.feed.stables),
            "connections": [
                {
                    "url": url,
                    "exchange": exchange_of(url),
                    "messages_last_minute": per_minute.get(url, 0),
                    "messages_total": self.live.messages_total.get(url, 0),
                    "last_message_ms": self.last_message_ms.get(exchange_of(url)),
                }
                for url in sorted({c.url for c in self.feed.connections(self.feed.exchanges)})
            ],
            "latency_p50_ms": stats.get("latency_p50_ms"),
            "latency_p99_ms": stats.get("latency_p99_ms"),
            "process_cpu_pct": stats.get("process_cpu_pct"),
            "host_cpu_pct": stats.get("host_cpu_pct"),
            "rss_mb": stats.get("rss_mb"),
            "disk_free": stats.get("disk_free"),
            "stale": stats.get("stale"),
            "markets": self.live.markets(
                self.pipeline.top_books(1), self.pipeline.derivative_snapshots()
            ),
            "liquidations_total": dict(self.live.liquidations_total),
            "liquidations_recent": list(self.live.liquidations),
        }

    def write_status(self, now_ms: int, stats: dict[str, object]) -> None:
        """Plik stanu dla panelu; żaden błąd podglądu nie zatrzymuje zbierania (recenzja M39)."""
        try:
            status = self.status(now_ms, stats)
        except Exception:
            LOG.exception("stan: budowa pliku stanu nieudana")
            return
        write_json_atomic(self.status_dir / STREAM_FILE, status)

    def write_tape(self, now_ms: int) -> None:
        """Minuty dla agentów; jak plik stanu, żaden błąd nie zatrzymuje zbierania."""
        try:
            document = self.tape.document(now_ms, self.started_ms)
        except Exception:
            LOG.exception("agenci: budowa pliku minut nieudana")
            return
        write_json_atomic(self.status_dir / TAPE_FILE, document)

    def _update_tape(self, out: Output, now_ms: int) -> None:
        try:
            self.tape.update(out, self.pipeline.derivative_snapshots(), now_ms)
        except Exception:
            LOG.exception("agenci: minuta niedopisana")

    def minute_stats(self, now_ms: int) -> dict[str, object]:
        out = self.pipeline.drain()
        self.live.update(out, self.messages)
        self._update_tape(out, now_ms)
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
            "archive_dropped_backlog": self.archive.stats.dropped_backlog,
            "archive_write_errors": self.archive.stats.write_errors,
            "archive_buffered_bytes": self.archive.stats.buffered_bytes,
            "disk_free": round(self.archive.stats.free_fraction, 4),
            "archive_flush_ms_max": round(self.archive.stats.flush_ms_max, 1),
            "loop_lag_ms_max": round(self.loop_lag_ms_max, 1),
            **self.meter.sample(),
        }
        self.messages.clear()
        self.archive.stats.flush_ms_max = 0.0
        self.loop_lag_ms_max = 0.0
        # do archiwum: raport tygodnia czyta CPU, pamięć i opóźnienia bez dostępu do logów
        self.archive.add("stats", STATS_URL, now_ms, json.dumps(stats, default=str))
        return stats


async def _ticker(
    collector: Collector, stop: asyncio.Event, heartbeat: Path, tick_s: float
) -> None:
    last_stats = collector.clock_ms()
    flush_failures = 0
    while not stop.is_set():
        now = collector.clock_ms()
        if collector.flowing(now):
            heartbeat.touch()
        collector.snapshot_books(now)
        collector.pipeline.flush(now)
        try:
            # kompresja i fsync w wątku: wolny dysk nie wstrzymuje odbioru (uwaga przy #543)
            await collector.archive.flush_async(now)
            flush_failures = 0
        except ArchiveWriteError as exc:
            flush_failures += 1
            LOG.error("stream: zapis archiwum nieudany (%d z rzędu): %s", flush_failures, exc)
            if flush_failures >= FLUSH_FAILURES_FATAL:
                raise
        # migawka derywatów i statystyki raz w każdej minucie zegara (granica minuty), nie co
        # „≥ 60 s” od poprzedniej: takt 1 s z czasem obsługi gubił co godzinę minutę siatki
        # tabeli derivatives_1m (recenzja M38, uwaga 7)
        if now // STATS_MS > last_stats // STATS_MS:
            last_stats = now
            collector.snapshot_derivatives(now)
            stats = collector.minute_stats(now)
            LOG.info(json.dumps(stats, default=str, ensure_ascii=False))
            collector.write_status(now, stats)
            collector.write_tape(now)
            if collector.archive.stats.free_fraction < collector.archive.book_min_free:
                LOG.error("stream: mało miejsca na dysku (%.1f%% wolnego)", stats["disk_free"])
        waited = time.monotonic()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=tick_s)
        if not stop.is_set():
            # spóźnienie budzenia = jak długo pętla zdarzeń była zajęta czymś innym
            lag_ms = (time.monotonic() - waited - tick_s) * 1000
            collector.loop_lag_ms_max = max(collector.loop_lag_ms_max, lag_ms)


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
    status_dir: Path | None = None,
) -> Collector:
    """Zbieraj do `stop` (SIGTERM, SIGINT albo zdarzenie z testu)."""
    stop = stop or asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError, RuntimeError):  # Windows, wątek testu
            loop.add_signal_handler(sig, stop.set)
    collector = Collector(feed, archive, clock_ms, status_dir)
    if paused:
        LOG.info("stream: wstrzymany (GOATCASH_STREAM_PAUSED=1), bez połączeń z giełdami")
        while not stop.is_set():
            heartbeat.touch()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=10)
        return collector
    LOG.info("stream: start, %d par, archiwum %s", len(feed.symbols), archive.root)
    collector.write_run_header(clock_ms())
    tasks: list[asyncio.Task[object]] = [
        asyncio.create_task(_ticker(collector, stop, heartbeat, tick_s))
    ]
    for conn in feed.connections(feed.exchanges):
        tasks.append(
            asyncio.create_task(
                run_connection(
                    conn,
                    collector.on_message(conn.url),
                    stop,
                    connector,
                    outbox=collector.outboxes.setdefault(conn.url, asyncio.Queue()),
                    on_connect=collector.on_connect(conn.url),
                    on_disconnect=collector.on_disconnect(conn.url),
                    clock_ms=clock_ms,
                )
            )
        )
    stopped = asyncio.create_task(stop.wait())
    done, _ = await asyncio.wait([*tasks, stopped], return_when=asyncio.FIRST_COMPLETED)
    early = [task for task in done if task is not stopped]
    if early:
        task = early[0]
        error = None if task.cancelled() else task.exception()
        collector.failed = f"zadanie zakończone przed stop: {error!r}"
        LOG.error("stream: %s; koniec procesu (Docker uruchomi go ponownie)", collector.failed)
        stop.set()
    await stopped
    _, pending = await asyncio.wait(tasks, timeout=SHUTDOWN_S)
    for task in pending:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    try:
        collector.archive.flush(collector.clock_ms(), force=True)
    except ArchiveWriteError as exc:
        collector.failed = collector.failed or f"ostatni zapis archiwum: {exc}"
        LOG.error("stream: %s", collector.failed)
    return collector


def run_from_args(
    out: Path, pairs: int | None, paused: bool, status_dir: Path | None = None
) -> int:
    from goatcash.stream._impl.transport import aiohttp_connector  # noqa: PLC0415

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    feed = Feed.from_universe(limit=pairs)
    collector = asyncio.run(
        run(feed, RawArchive(out), aiohttp_connector(), paused=paused, status_dir=status_dir)
    )
    return 1 if collector.failed else 0
