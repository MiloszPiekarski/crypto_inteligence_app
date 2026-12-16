"""Proces zbierania `run` i archiwum surowe (krok M1, decyzja M30; bramka G20a)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from goatcash.stream._impl.archive import DiskUsage
from goatcash.stream._impl.runner import is_book_message, percentile
from goatcash.stream.api import Feed, RawArchive, iter_archive, run

OKX_PUB = "wss://ws.okx.com:8443/ws/v5/public"
OKX_BIZ = "wss://ws.okx.com:8443/ws/v5/business"
HOUR = 3_600_000


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def test_archive_rotates_by_exchange_and_hour_and_reads_back(tmp_path: Path) -> None:
    arch = RawArchive(tmp_path, disk_usage=plenty)
    arch.add("okx", OKX_BIZ, 1_000, '{"a":1}')
    arch.add("okx", OKX_BIZ, HOUR + 5, '{"a":2}')
    arch.add("bybit", "wss://b", 2_000, '{"b":1}')
    arch.flush(10_000, force=True)
    arch.add("okx", OKX_BIZ, 3_000, '{"a":3}')  # drugi człon gzip w tym samym pliku
    arch.flush(30_000, force=True)
    first = tmp_path / "okx" / "1970-01-01" / "00.jsonl.gz"
    assert [r[2] for r in iter_archive(first)] == ['{"a":1}', '{"a":3}']
    assert [r[1] for r in iter_archive(tmp_path / "okx" / "1970-01-01" / "01.jsonl.gz")] == [
        HOUR + 5
    ]
    assert (
        next(iter(iter_archive(tmp_path / "bybit" / "1970-01-01" / "00.jsonl.gz")))[0] == "wss://b"
    )
    assert arch.stats.records == 4
    assert arch.stats.bytes_written > 0


def test_archive_flush_interval(tmp_path: Path) -> None:
    arch = RawArchive(tmp_path, flush_s=10, disk_usage=plenty)
    arch.add("okx", OKX_BIZ, 1_000, "x")
    arch.flush(1_000)
    arch.add("okx", OKX_BIZ, 2_000, "y")
    arch.flush(5_000)  # przed upływem 10 s: bez zapisu
    assert len(list(iter_archive(tmp_path / "okx" / "1970-01-01" / "00.jsonl.gz"))) == 1
    arch.flush(11_001)
    assert len(list(iter_archive(tmp_path / "okx" / "1970-01-01" / "00.jsonl.gz"))) == 2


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
    assert percentile([], 0.5) is None
    assert percentile([5, 1, 3, 2, 4], 0.5) == 3


class FakeWs:
    def __init__(self, script: list[str], sent: list[str]) -> None:
        self.script = script
        self.sent = sent

    async def send(self, text: str) -> None:
        self.sent.append(text)

    async def recv(self, timeout_s: float) -> str | None:
        while self.script and self.script[0].startswith("PAUZA:"):
            await asyncio.sleep(float(self.script.pop(0).split(":")[1]))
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
        # migawka, czas na migawkę archiwum, potem luka w numeracji
        OKX_PUB: [book("snapshot", 1, -1, 1_000), "PAUZA:0.1", book("update", 5, 3, 1_100)],
        OKX_BIZ: [trade],
    }
    clock = {"t": 0}

    def now() -> int:
        clock["t"] += 700
        return clock["t"]

    @asynccontextmanager
    async def connector(url: str) -> AsyncGenerator[FakeWs]:
        yield FakeWs(scripts.get(url, []), sent.setdefault(url, []))

    async def main() -> None:
        stop = asyncio.Event()
        arch = RawArchive(tmp_path / "arch", disk_usage=plenty)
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
        await asyncio.sleep(0.3)
        stop.set()
        collector = await task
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
