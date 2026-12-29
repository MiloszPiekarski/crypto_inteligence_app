"""Proces zbierania `run` i archiwum surowe (krok M1, decyzja M30; bramka G20a)."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import threading
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from goatcash.stream import __main__ as cli
from goatcash.stream._impl.archive import ArchiveWriteError, DiskUsage
from goatcash.stream._impl.runner import (
    FLOW_MS,
    RUN_URL,
    Collector,
    is_book_message,
    percentile,
)
from goatcash.stream._impl.transport import Connector
from goatcash.stream.api import Feed, RawArchive, iter_archive, run

OKX_PUB = "wss://ws.okx.com:443/ws/v5/public"
OKX_BIZ = "wss://ws.okx.com:443/ws/v5/business"
HOUR = 3_600_000


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def only(directory: Path) -> Path:
    (path,) = directory.glob("*.jsonl.gz")
    return path


def test_archive_rotates_by_exchange_and_hour_and_reads_back(tmp_path: Path) -> None:
    arch = RawArchive(tmp_path, disk_usage=plenty, run_id="7")
    arch.add("okx", OKX_BIZ, 1_000, '{"a":1}')
    arch.add("okx", OKX_BIZ, HOUR + 5, '{"a":2}')
    arch.add("bybit", "wss://b", 2_000, '{"b":1}')
    arch.flush(10_000, force=True)
    arch.add("okx", OKX_BIZ, 3_000, '{"a":3}')  # drugi człon gzip w tym samym pliku
    arch.flush(30_000, force=True)
    first = tmp_path / "okx" / "1970-01-01" / "00.7.jsonl.gz"
    assert [r[2] for r in iter_archive(first)] == ['{"a":1}', '{"a":3}']
    assert [r[1] for r in iter_archive(tmp_path / "okx" / "1970-01-01" / "01.7.jsonl.gz")] == [
        HOUR + 5
    ]
    assert (
        next(iter(iter_archive(tmp_path / "bybit" / "1970-01-01" / "00.7.jsonl.gz")))[0]
        == "wss://b"
    )
    assert arch.stats.records == 4
    assert arch.stats.bytes_written > 0


def test_archive_flush_interval(tmp_path: Path) -> None:
    arch = RawArchive(tmp_path, flush_s=10, disk_usage=plenty)
    arch.add("okx", OKX_BIZ, 1_000, "x")
    arch.flush(1_000)
    arch.add("okx", OKX_BIZ, 2_000, "y")
    arch.flush(5_000)  # przed upływem 10 s: bez zapisu
    assert len(list(iter_archive(only(tmp_path / "okx" / "1970-01-01")))) == 1
    arch.flush(11_001)
    assert len(list(iter_archive(only(tmp_path / "okx" / "1970-01-01")))) == 2


def test_new_process_writes_new_file_and_reader_skips_truncated_tail(tmp_path: Path) -> None:
    """Awaria w trakcie zapisu zostawia ucięty człon: odczyt zwraca wszystko przed nim,
    a proces po restarcie pisze do nowego pliku (nie dopisuje za uszkodzeniem)."""
    first = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    first.add("okx", OKX_BIZ, 1_000, "a")
    first.flush(1_000, force=True)
    path = tmp_path / "okx" / "1970-01-01" / "00.1.jsonl.gz"
    member = gzip.compress(b'{"url":"u","received_at_ms":2,"raw":"b"}\n')
    with path.open("ab") as handle:
        handle.write(member[: len(member) // 2])  # ucięty człon
    assert [r[2] for r in iter_archive(path)] == ["a"]
    path.write_bytes(path.read_bytes() + member)  # ktoś dopisał za uszkodzeniem
    assert [r[2] for r in iter_archive(path)] == ["a"]  # bez wyjątku, bez śmieci
    second = RawArchive(tmp_path, disk_usage=plenty, run_id="2")
    second.add("okx", OKX_BIZ, 3_000, "c")
    second.flush(3_000, force=True)
    assert [r[2] for r in iter_archive(tmp_path / "okx" / "1970-01-01" / "00.2.jsonl.gz")] == ["c"]


def test_failed_write_keeps_only_that_buffer_and_retries(tmp_path: Path) -> None:
    arch = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    (tmp_path / "bybit").write_text("plik zamiast katalogu")  # zapis bybit się nie uda
    arch.add("okx", OKX_BIZ, 1_000, "o")
    arch.add("bybit", "wss://b", 1_000, "b")
    with pytest.raises(ArchiveWriteError):
        arch.flush(1_000, force=True)
    assert [r[2] for r in iter_archive(only(tmp_path / "okx" / "1970-01-01"))] == ["o"]
    assert arch.stats.write_errors == 1
    assert arch.stats.buffered_bytes > 0
    (tmp_path / "bybit").unlink()
    arch.flush(2_000, force=True)
    assert [r[2] for r in iter_archive(only(tmp_path / "bybit" / "1970-01-01"))] == ["b"]
    assert arch.stats.buffered_bytes == 0


def test_flush_async_writes_in_thread_while_loop_keeps_adding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kompresja i fsync poza pętlą zdarzeń: fsync czeka, aż pętla doda nowy wiersz; gdyby
    zapis blokował pętlę, zdarzenie nigdy by nie przyszło (uwaga koordynatora przy #543)."""
    arch = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    loop_ran = threading.Event()
    seen: list[bool] = []
    real_fsync = os.fsync

    def gated_fsync(fd: int) -> None:
        seen.append(loop_ran.wait(timeout=10))
        real_fsync(fd)

    monkeypatch.setattr(os, "fsync", gated_fsync)

    async def main() -> None:
        arch.add("okx", OKX_BIZ, 1_000, "a")
        flushing = asyncio.create_task(arch.flush_async(1_000, force=True))
        await asyncio.sleep(0)  # zapis ruszył w wątku z partią ["a"]
        arch.add("okx", OKX_BIZ, 1_500, "b")  # pętla działa w trakcie zapisu
        loop_ran.set()
        await flushing

    asyncio.run(main())
    assert seen == [True]
    path = only(tmp_path / "okx" / "1970-01-01")
    assert [r[2] for r in iter_archive(path)] == ["a"]
    assert arch.stats.flush_ms_max > 0
    arch.flush(2_000, force=True)
    assert [r[2] for r in iter_archive(path)] == ["a", "b"]
    assert arch.stats.buffered_bytes == 0


def test_flush_async_failure_puts_lines_back_before_newer_ones(tmp_path: Path) -> None:
    arch = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    (tmp_path / "bybit").write_text("plik zamiast katalogu")

    async def main() -> None:
        arch.add("bybit", "wss://b", 1_000, "1")
        flushing = asyncio.create_task(arch.flush_async(1_000, force=True))
        await asyncio.sleep(0)
        arch.add("bybit", "wss://b", 1_100, "2")  # dopisany w trakcie nieudanego zapisu
        with pytest.raises(ArchiveWriteError):
            await flushing

    asyncio.run(main())
    assert arch.stats.write_errors == 1
    (tmp_path / "bybit").unlink()
    arch.flush(2_000, force=True)
    rows = [r[2] for r in iter_archive(only(tmp_path / "bybit" / "1970-01-01"))]
    assert rows == ["1", "2"]  # kolejność odbioru zachowana
    assert arch.stats.buffered_bytes == 0


def test_flush_root_error_keeps_everything(tmp_path: Path) -> None:
    root = tmp_path / "plik"
    root.write_text("nie katalog")
    arch = RawArchive(root, disk_usage=plenty, run_id="1")
    arch.add("okx", OKX_BIZ, 1_000, "a")
    with pytest.raises(ArchiveWriteError, match="archiwum"):
        asyncio.run(arch.flush_async(1_000, force=True))
    assert arch.stats.write_errors == 1
    assert arch.stats.buffered_bytes > 0
    root.unlink()
    arch.flush(2_000, force=True)
    assert [r[2] for r in iter_archive(only(root / "okx" / "1970-01-01"))] == ["a"]


def test_minute_stats_report_and_reset_flush_and_loop_lag(tmp_path: Path) -> None:
    collector = Collector(
        Feed(symbols=("BTC-USDT",)), RawArchive(tmp_path, disk_usage=plenty), lambda: 0
    )
    collector.archive.stats.flush_ms_max = 12.34
    collector.loop_lag_ms_max = 250.0
    stats = collector.minute_stats(60_000)
    assert (stats["archive_flush_ms_max"], stats["loop_lag_ms_max"]) == (12.3, 250.0)
    assert (collector.archive.stats.flush_ms_max, collector.loop_lag_ms_max) == (0.0, 0.0)


def test_buffer_limit_drops_instead_of_growing(tmp_path: Path) -> None:
    arch = RawArchive(tmp_path, disk_usage=plenty, max_buffer_bytes=200)
    for i in range(20):
        arch.add("okx", OKX_BIZ, i, "x" * 50)
    assert arch.stats.dropped_backlog > 0
    assert arch.stats.buffered_bytes < 200 + 120


def test_disk_guard_drops_books_then_everything(tmp_path: Path) -> None:
    free = {"v": 12}
    arch = RawArchive(tmp_path, disk_usage=lambda _: DiskUsage(100, 100 - free["v"], free["v"]))
    arch.flush(0, force=True)  # pomiar: 12% wolnego
    arch.add_book("okx", "BTC-USDT", 1, 1, [("1", "2")], [("3", "4")])
    arch.add("okx", OKX_BIZ, 1, "trade")
    assert (arch.stats.dropped_book, arch.stats.records) == (1, 1)
    free["v"] = 4
    arch.flush(100_000, force=True)
    arch.add("okx", OKX_BIZ, 2, "trade")
    assert arch.stats.dropped_all == 1


def test_book_message_detection_and_percentile() -> None:
    assert is_book_message('{"arg":{"channel":"books","instId":"BTC-USDT"},"action":"update"}')
    assert is_book_message('{"topic":"orderbook.50.BTCUSDT","type":"delta"}')
    assert not is_book_message('{"arg":{"channel":"trades-all"}}')
    # potwierdzenie subskrypcji arkusza zostaje w archiwum
    assert not is_book_message('{"event":"subscribe","arg":{"channel":"books","instId":"X"}}')
    assert percentile([], 0.5) is None
    assert percentile([5, 1, 3, 2, 4], 0.5) == 3


class FakeWs:
    """Atrapa połączenia: „PAUZA:s” czeka s sekund, „CZEKAJ” czeka na `gate()` (do 30 s)."""

    def __init__(
        self, script: list[str], sent: list[str], gate: Callable[[], bool] | None = None
    ) -> None:
        self.script = script
        self.sent = sent
        self.gate = gate

    async def send(self, text: str) -> None:
        self.sent.append(text)

    async def recv(self, timeout_s: float) -> str | None:
        while self.script and self.script[0].startswith(("PAUZA:", "CZEKAJ")):
            step = self.script.pop(0)
            if step == "CZEKAJ":
                assert self.gate is not None
                deadline = asyncio.get_running_loop().time() + 30
                while not self.gate() and asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(0.005)
            else:
                await asyncio.sleep(float(step.split(":")[1]))
        if self.script:
            await asyncio.sleep(0)
            return self.script.pop(0)
        await asyncio.sleep(timeout_s)
        raise TimeoutError


def book(action: str, seq: int, prev: int, ts: int) -> str:
    return json.dumps(
        {
            "arg": {"channel": "books", "instId": "BTC-USDT"},
            "action": action,
            "data": [
                {
                    "bids": [["99", "1"]],
                    "asks": [["101", "2"]],
                    "ts": str(ts),
                    "seqId": seq,
                    "prevSeqId": prev,
                }
            ],
        }
    )


class BookSpyArchive(RawArchive):
    """Archiwum liczące migawki arkusza, żeby atrapa giełdy czekała na zdarzenie, nie na czas."""

    books: int = 0

    def add_book(  # noqa: PLR0913, PLR0917
        self,
        exchange: str,
        symbol: str,
        exchange_ts_ms: int,
        received_at_ms: int,
        bids: list[tuple[str, str]],
        asks: list[tuple[str, str]],
    ) -> None:
        super().add_book(exchange, symbol, exchange_ts_ms, received_at_ms, bids, asks)
        self.books += 1


def test_run_archives_messages_book_snapshots_and_resubscribes(tmp_path: Path) -> None:
    """Cały proces na atrapie: surowe wiadomości w archiwum (bez arkusza), migawki arkusza,
    prośba o ponowną subskrypcję po luce wysłana tym samym połączeniem."""
    sent: dict[str, list[str]] = {}
    trade = json.dumps(
        {
            "arg": {"channel": "trades-all", "instId": "BTC-USDT"},
            "data": [{"tradeId": "1", "px": "100", "sz": "1", "side": "buy", "ts": "1000"}],
        }
    )
    scripts = {
        # migawka, czekanie na migawkę arkusza w archiwum, potem luka w numeracji. Zdarzenie,
        # nie czas: „PAUZA:0.1” nie wystarczała, gdy wolny zapis (`fsync` w wątku) opóźniał
        # takt, a luka unieważniała arkusz przed migawką (PR #558, `assert snaps`; odtworzone
        # z `fsync` opóźnionym o 0,15 s)
        OKX_PUB: [book("snapshot", 1, -1, 1_000), "CZEKAJ", book("update", 5, 3, 1_100)],
        OKX_BIZ: [trade],
    }
    clock = {"t": 0}

    def now() -> int:
        clock["t"] += 700
        return clock["t"]

    arch = BookSpyArchive(tmp_path / "arch", disk_usage=plenty)

    @asynccontextmanager
    async def connector(url: str) -> AsyncGenerator[FakeWs]:
        yield FakeWs(scripts.get(url, []), sent.setdefault(url, []), gate=lambda: arch.books > 0)

    async def main() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(
            run(
                Feed(symbols=("BTC-USDT",), exchanges=("okx",)),
                arch,
                connector,
                stop=stop,
                heartbeat=tmp_path / "hb",
                clock_ms=now,
                tick_s=0.01,
            )
        )

        # Czekamy na zdarzenie, nie na czas: archiwum robi `fsync` w pętli zdarzeń, więc na
        # wolnym dysku CI (`pytest -n auto`) 0,3 s nie wystarczało na lukę i ponowną subskrypcję
        # (main 6711ca8, job 160345149025; odtworzone z `fsync` opóźnionym o 0,15 s).
        def resubscribed() -> bool:
            ops = [json.loads(t).get("op") for t in sent.get(OKX_PUB, [])]
            return ops.count("subscribe") >= 2 and "unsubscribe" in ops

        loop = asyncio.get_running_loop()
        deadline = loop.time() + 30
        while not resubscribed() and not task.done() and loop.time() < deadline:
            await asyncio.sleep(0.01)
        stop.set()
        collector = await task
        assert resubscribed(), "brak ponownej subskrypcji po luce w ciągu 30 s"
        assert collector.pipeline.out.book_gaps[("okx", "BTC-USDT")] == 1

    asyncio.run(main())
    rows = [r for p in (tmp_path / "arch").rglob("*.jsonl.gz") for r in iter_archive(p)]
    urls = [u for u, _, _ in rows]
    assert OKX_BIZ in urls  # transakcja dosłownie
    assert OKX_PUB not in urls  # surowe zmiany arkusza nie trafiają do archiwum
    snaps = [json.loads(raw) for u, _, raw in rows if u == "book20:okx"]
    assert snaps
    assert snaps[0]["bids"] == [["99", "1"]]
    ops = [json.loads(t).get("op") for t in sent[OKX_PUB]]
    assert ops.count("subscribe") >= 2  # subskrypcja przy połączeniu i ponowna po luce
    assert "unsubscribe" in ops
    assert (tmp_path / "hb").exists()


def test_run_paused_keeps_heartbeat_without_connections(tmp_path: Path) -> None:
    calls: list[str] = []

    @asynccontextmanager
    async def connector(url: str) -> AsyncGenerator[FakeWs]:
        calls.append(url)
        yield FakeWs([], [])

    async def main() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(
            run(
                Feed(symbols=("BTC-USDT",)),
                RawArchive(tmp_path, disk_usage=plenty),
                connector,
                stop=stop,
                paused=True,
                heartbeat=tmp_path / "hb",
            )
        )
        await asyncio.sleep(0.05)
        stop.set()
        await task

    asyncio.run(main())
    assert calls == []
    assert (tmp_path / "hb").exists()


def test_flowing_requires_recent_data_from_every_exchange(tmp_path: Path) -> None:
    clock = {"t": 0}
    collector = Collector(
        Feed(symbols=("BTC-USDT",)), RawArchive(tmp_path, disk_usage=plenty), lambda: clock["t"]
    )
    assert collector.flowing(FLOW_MS - 1)  # start: czas na pierwsze połączenia
    assert not collector.flowing(FLOW_MS + 1)  # nic nie przyszło
    collector.on_message(OKX_BIZ)("{}", FLOW_MS)
    assert not collector.flowing(FLOW_MS + 1)  # bybit milczy
    collector.on_message("wss://stream.bybit.com/v5/public/linear")("{}", FLOW_MS)
    assert collector.flowing(FLOW_MS + 1)
    assert not collector.flowing(2 * FLOW_MS + 1)


def run_until_done(tmp_path: Path, connector: Connector, archive: RawArchive) -> Collector:
    async def main() -> Collector:
        return await asyncio.wait_for(
            run(
                Feed(symbols=("BTC-USDT",), exchanges=("okx",)),
                archive,
                connector,
                heartbeat=tmp_path / "hb",
                tick_s=0.001,
            ),
            timeout=5,
        )

    return asyncio.run(main())


def test_unexpected_connection_error_ends_process_with_failure(tmp_path: Path) -> None:
    """Błąd spoza błędów sieci kończy zadanie połączenia: proces nie może trwać bez danych."""

    @asynccontextmanager
    async def connector(url: str) -> AsyncGenerator[FakeWs]:
        if url == OKX_BIZ:
            raise RuntimeError("błąd w kodzie")
        yield FakeWs([], [])

    archive = RawArchive(tmp_path / "arch", disk_usage=plenty)
    archive.add("okx", OKX_BIZ, 1, "przed awarią")
    collector = run_until_done(tmp_path, connector, archive)
    assert collector.failed is not None
    assert "RuntimeError" in collector.failed
    rows = [r for p in (tmp_path / "arch").rglob("*.jsonl.gz") for r in iter_archive(p)]
    # bufor zapisany przy wyjściu (obok nagłówka uruchomienia z parami, decyzja M38)
    assert [r[2] for r in rows if r[0] != RUN_URL] == ["przed awarią"]
    headers = [json.loads(r[2]) for r in rows if r[0] == RUN_URL]
    assert headers
    assert all(h["symbols"] == ["BTC-USDT"] for h in headers)


def test_repeated_archive_failures_end_process(tmp_path: Path) -> None:
    @asynccontextmanager
    async def connector(url: str) -> AsyncGenerator[FakeWs]:
        yield FakeWs([], [])

    (tmp_path / "arch").write_text("plik zamiast katalogu")
    archive = RawArchive(tmp_path / "arch", disk_usage=plenty, flush_s=0)
    collector = run_until_done(tmp_path, connector, archive)
    assert collector.failed is not None
    assert archive.stats.write_errors >= 6


def test_disconnect_invalidates_books_and_connect_drops_stale_requests(tmp_path: Path) -> None:
    collector = Collector(
        Feed(symbols=("BTC-USDT",), exchanges=("okx",)),
        RawArchive(tmp_path, disk_usage=plenty),
        lambda: 0,
    )
    collector.on_message(OKX_PUB)(book("snapshot", 1, -1, 1_000), 1_000)
    assert collector.pipeline.book_ready("okx", "BTC-USDT")
    on_disconnect = collector.on_disconnect(OKX_PUB)
    assert on_disconnect is not None
    assert collector.on_disconnect(OKX_BIZ) is None
    on_disconnect()
    assert not collector.pipeline.book_ready("okx", "BTC-USDT")
    assert collector.pipeline.top_books() == []
    collector.outboxes.setdefault(OKX_PUB, asyncio.Queue()).put_nowait("stara prośba")
    on_connect = collector.on_connect(OKX_PUB)
    assert on_connect is not None
    on_connect()
    assert collector.outboxes[OKX_PUB].empty()


@pytest.mark.parametrize(
    ("stream", "ingest", "paused"),
    [(None, None, False), ("1", None, True), (None, "1", True), ("0", "0", False)],
)
def test_cli_run_paused_flags(
    monkeypatch: pytest.MonkeyPatch, stream: str | None, ingest: str | None, paused: bool
) -> None:
    seen: list[bool] = []
    for name, value in (("GOATCASH_STREAM_PAUSED", stream), ("GOATCASH_INGEST_PAUSED", ingest)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    def fake_run(_out: Path, _pairs: int | None, p: bool, _status: Path | None) -> int:
        seen.append(p)
        return 0

    monkeypatch.setattr(cli, "run_from_args", fake_run)
    assert cli.main(["run", "--out", "/tmp/x"]) == 0  # noqa: S108
    assert seen == [paused]


def test_derivative_state_merges_deltas_and_is_snapshotted_not_raw(tmp_path: Path) -> None:
    """Bybit `tickers` kontraktów (co 100 ms) nie trafiają dosłownie do archiwum; stan
    z delt (bez kasowania znanych pól) zapisywany jako migawka co minutę."""
    from goatcash.stream._impl.parse import BYBIT_LINEAR_URL  # noqa: PLC0415
    from goatcash.stream._impl.runner import DERIV_URL_PREFIX  # noqa: PLC0415

    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    collector = Collector(Feed(symbols=("BTC-USDT",)), archive, lambda: 0)
    snap = {
        "topic": "tickers.BTCUSDT",
        "type": "snapshot",
        "ts": 1_000,
        "data": {"fundingRate": "0.0001", "openInterest": "5", "markPrice": "100"},
    }
    delta = {"topic": "tickers.BTCUSDT", "type": "delta", "ts": 2_000, "data": {"markPrice": "101"}}
    handle = collector.on_message(BYBIT_LINEAR_URL)
    handle(json.dumps(snap), 1_100)
    handle(json.dumps(delta), 2_100)
    collector.snapshot_derivatives(60_000)
    archive.flush(60_000, force=True)
    rows = [r for p in tmp_path.rglob("*.jsonl.gz") for r in iter_archive(p)]
    assert [u for u, _, _ in rows] == [DERIV_URL_PREFIX + "bybit"]
    state = json.loads(rows[0][2])
    assert state["symbol"] == "BTC-USDT"
    assert (state["funding_rate"], state["open_interest"], state["mark_price"]) == (
        "0.0001",
        "5",
        "101",
    )
    assert state["exchange_ts_ms"] == 2_000
