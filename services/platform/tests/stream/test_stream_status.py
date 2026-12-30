"""Pliki stanu dla panelu „Mózg AI: dane na żywo” (krok M1, decyzja M39).

Prawdziwa kaseta ze staging przechodzi przez `Collector` jak w procesie `stream`; plik stanu
ma mieć ostatnie świece, arkusz, kontrakty i likwidacje zgodne z wiadomościami kasety
(liczonymi niezależnie od parserów), a zapis ma być atomowy i odporny na błąd dysku.
"""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

from goatcash.brain._impl.news import MAX_ITEMS as MAX_ROWS_READ_BY_BRAIN
from goatcash.brain._impl.tape import TapeError, read_tape
from goatcash.stream._impl import news as news_mod
from goatcash.stream._impl.archive import DiskUsage, RawArchive
from goatcash.stream._impl.news import NewsCollector, NewsItem, NewsSource, keep_news
from goatcash.stream._impl.parse import BYBIT_SPOT_URL, OKX_BUSINESS_URL
from goatcash.stream._impl.runner import Collector
from goatcash.stream._impl.status import write_json_atomic
from goatcash.stream.api import (
    FLOW,
    TAPE_FILE,
    Cassette,
    Feed,
    Kline,
    Liquidation,
    MinuteTape,
    Output,
    iter_archive,
    run,
)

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


def test_tape_for_agents_matches_cassette(tmp_path: Path) -> None:
    """Obrót kupujących i sprzedających każdej pełnej minuty policzony wprost z JSON kasety,
    a plik przechodzi ścisły odczyt mózgu."""
    cassette = Cassette.loads(gzip.decompress(FIXTURE.read_bytes()).decode("utf-8"))
    pairs = tuple(p for p in cassette.pairs if p != "USDC-USDT")
    collector = Collector(
        Feed(symbols=pairs), RawArchive(tmp_path, disk_usage=plenty, run_id="1"), lambda: 1
    )
    for message in cassette.messages:
        collector.on_message(message.url)(message.raw, message.received_at_ms)
    now = cassette.messages[-1].received_at_ms + 2 * MIN
    collector.pipeline.flush(now)
    collector.minute_stats(now)
    collector.write_tape(now)
    tape = read_tape(tmp_path / "status", now)

    expected: dict[tuple[str, str], dict[int, list[float]]] = {}
    seen: set[tuple[str, str, str]] = set()

    def add(exchange: str, symbol: str, trade: tuple[str, int, str, str]) -> None:
        number, at, side, size = trade
        if (exchange, symbol, number) in seen:
            return
        seen.add((exchange, symbol, number))
        minute = expected.setdefault((exchange, symbol), {}).setdefault(at // MIN * MIN, [0, 0])
        minute[side.lower() == "sell"] += float(size)

    for m in cassette.messages:
        if not m.raw.startswith("{"):
            continue
        msg = cast(dict[str, Any], json.loads(m.raw))
        if msg.get("arg", {}).get("channel") == "trades-all" or (
            msg.get("arg", {}).get("channel") == "trades"
        ):
            for t in msg.get("data", []):
                add("okx", t["instId"], (t["tradeId"], int(t["ts"]), t["side"], t["sz"]))
        elif m.url == BYBIT_SPOT_URL and str(msg.get("topic", "")).startswith("publicTrade."):
            for t in msg["data"]:
                symbol = t["s"].replace("USDT", "-USDT")
                add("bybit", symbol, (t["i"], int(t["T"]), t["S"], t["v"]))
    checked = 0
    for key, minutes in expected.items():
        got = dict(tape.pairs[key].flow)
        for ts, (buy, sell) in minutes.items():
            assert got[ts][:2] == pytest.approx((buy, sell)), (key, ts)
            checked += 1
    assert checked >= 2 * len(pairs)
    for exchange in ("okx", "bybit"):
        for symbol in pairs:
            pair = tape.pairs[exchange, symbol]
            assert [ts for ts, _ in pair.contracts] == [now]
            assert any(row[FLOW.index("imbalance")] is not None for _, row in pair.flow)


def _candle(volume: str, ts_ms: int) -> Kline:
    one = Decimal(1)
    return Kline(
        "okx", "ETH-USDT", "spot", ts_ms, one, one, one, one, Decimal(volume), True, None, ts_ms
    )


def test_silence_is_not_zero_and_old_rows_leave() -> None:
    """Zero tylko przy świecy bez obrotu; świeca z obrotem bez transakcji = milczący kanał."""
    tape = MinuteTape()
    base = 100 * MIN
    tape.update(Output(candles=[_candle("0", base), _candle("7", base + MIN)]), [], base + 2 * MIN)
    state = {"open_interest": Decimal(5), "open_interest_received_ms": base}
    for at in (base + 5 * MIN, base + 6 * MIN):
        tape.update(Output(), [("okx", "ETH-USDT", state)], at)
    (pair,) = tape.document(base + 6 * MIN, 1)["pairs"]
    assert pair["flow"] == [[base, 0.0, 0.0, None, None, None]]
    # OI bez wiadomości od ponad 5 minut jest nieznane
    assert pair["contracts"] == [
        [base + 5 * MIN, None, 5.0, None, None],
        [base + 6 * MIN, None, None, None, None],
    ]
    tape.update(Output(), [], base + 66 * MIN)
    (pair,) = tape.document(base + 66 * MIN, 1)["pairs"]
    assert (pair["flow"], len(pair["contracts"])) == ([], 2)


def test_only_dollar_liquidations_are_counted() -> None:
    tape = MinuteTape()
    base = 100 * MIN

    def liq(exchange: str, side: Any, unit: Any) -> Liquidation:
        return Liquidation(
            exchange, "ETH-USDT", side, Decimal(2000), Decimal(3), unit, base + 5, base + 9
        )

    tape.update(
        Output(
            liquidations=[
                liq("bybit", "long", "base"),
                liq("bybit", "long", "base"),
                liq("bybit", "short", "base"),
                liq("okx", "long", "contracts"),
            ]
        ),
        [],
        base + MIN,
    )
    (pair,) = tape.document(base + MIN, 1)["pairs"]
    assert (pair["exchange"], pair["liquidations"]) == ("bybit", [[base, 12_000.0, 6_000.0]])


def test_message_from_the_future_does_not_silence_the_tape() -> None:
    """Chwilę podaje giełda. Mózg odrzuca cały plik z przyszłą minutą, więc taśma jej nie trzyma."""
    tape = MinuteTape()
    base = 1_000 * MIN
    tape.update(
        Output(candles=[_candle("0", base + 360 * MIN), _candle("0", base)]), [], base + MIN
    )
    (pair,) = tape.document(base + MIN, 1)["pairs"]
    assert [row[0] for row in pair["flow"]] == [base]


def test_running_collector_writes_the_tape_every_minute(tmp_path: Path) -> None:
    """Prawdziwa pętla procesu, a nie samo `write_tape`: bez pliku milczy 7 z 12 agentów."""
    clock = [1_000 * MIN + 30_000]

    class Silent:
        def connect(self, _url: str) -> Any:
            raise OSError("bez sieci")

    async def body() -> None:
        stop = asyncio.Event()
        work = asyncio.create_task(
            run(
                Feed(symbols=("BTC-USDT",)),
                RawArchive(tmp_path, disk_usage=plenty, run_id="1"),
                Silent().connect,
                stop=stop,
                heartbeat=tmp_path / "hb",
                clock_ms=lambda: clock[0],
                tick_s=0.01,
                status_dir=tmp_path / "status",
            )
        )
        await asyncio.sleep(0.05)  # pętla najpierw widzi minutę 1000, żeby było co zmienić
        for minute in (1_001, 1_002):
            clock[0] = minute * MIN + 100
            for _ in range(300):
                await asyncio.sleep(0.01)
                with contextlib.suppress(TapeError):
                    if read_tape(tmp_path / "status", clock[0]).ts_ms == clock[0]:
                        break
            assert read_tape(tmp_path / "status", clock[0]).ts_ms == clock[0]
        stop.set()
        await work

    asyncio.run(body())


def test_tape_failure_does_not_stop_the_collector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = Collector(
        Feed(symbols=("ETH-USDT",)), RawArchive(tmp_path, disk_usage=plenty, run_id="1"), lambda: 1
    )

    def broken(*_: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(MinuteTape, "update", broken)
    monkeypatch.setattr(MinuteTape, "document", broken)
    assert collector.minute_stats(MIN)["event"] == "stream_stats"
    collector.write_tape(MIN)
    assert not (tmp_path / "status" / TAPE_FILE).exists()


def test_status_write_is_atomic_and_tolerates_disk_errors(tmp_path: Path) -> None:
    path = tmp_path / "status" / "x.json"
    assert write_json_atomic(path, {"a": 1})
    assert json.loads(path.read_text()) == {"a": 1}
    assert not (tmp_path / "status" / "x.json.tmp").exists()
    (tmp_path / "plik").write_text("")
    assert not write_json_atomic(tmp_path / "plik" / "x.json", {"a": 1})  # katalog to plik


def test_news_status_lists_recent_items_newest_first(tmp_path: Path) -> None:
    rss = b"""<?xml version="1.0"?><rss version="2.0"><channel>
    <item><title>Pierwszy</title><link>https://a/1</link><guid>1</guid>
    <pubDate>Thu, 01 Jan 1970 00:00:01 GMT</pubDate></item>
    <item><title>Drugi</title><link>https://a/2</link><guid>2</guid>
    <pubDate>Thu, 01 Jan 1970 00:00:02 GMT</pubDate></item>
    </channel></rss>"""

    async def fetch(_url: str, _params: dict[str, str]) -> bytes:
        return rss

    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    collector = NewsCollector(archive, (NewsSource("wydawca", "rss", "https://rss"),))
    stop = asyncio.Event()

    async def once() -> None:
        task = asyncio.create_task(
            keep_news(collector, fetch, stop=stop, now_ms=lambda: 5_000, interval_s=60)
        )
        await asyncio.sleep(0.05)
        stop.set()
        await task

    asyncio.run(once())
    status = json.loads((tmp_path / "status" / "news.json").read_text())
    assert [i["title"] for i in status["recent"]] == ["Drugi", "Pierwszy"]
    assert status["recent"][0]["url"] == "https://a/2"
    assert status["new_items"] == {"wydawca": 2}


def test_restart_does_not_push_fresh_press_news_out_of_the_status(tmp_path: Path) -> None:
    """Recenzja analityka newsów, uwaga 2: po restarcie wszystkie wpisy są nowe, a 50 ogłoszeń
    ostatniej giełdy wypierało z pliku całą prasę i własny najnowszy wpis."""
    now = 1_800_000_000_000

    def many(count: int, step_ms: int) -> Any:  # wołane jak parsery źródeł
        def parse(data: bytes, source: str, received_at_ms: int) -> list[NewsItem]:
            del data
            at = received_at_ms
            return [  # jak w źródłach: najnowszy pierwszy
                NewsItem(source, str(i), f"{source} {i}", "", at - i * step_ms, "", "", at)
                for i in range(count)
            ]

        return parse

    async def fetch(_url: str, _params: dict[str, str]) -> bytes:
        return b""

    kept = dict(news_mod.PARSERS)
    news_mod.PARSERS.update(rss=many(30, 60_000), bybit=many(50, 1_000))
    try:
        sources = (NewsSource("prasa", "rss", ""), NewsSource("gielda", "bybit", ""))
        archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
        collector = NewsCollector(archive, sources)
        for _ in range(3):
            asyncio.run(collector.poll(fetch, lambda: now))
    finally:
        news_mod.PARSERS.update(kept)
    rows = collector.latest()
    for source in ("prasa", "gielda"):
        titles = [r["title"] for r in rows if r["source"] == source]
        assert titles == [f"{source} {i}" for i in range(news_mod.RECENT_PER_SOURCE)]
    ages = [now - cast(int, r["published_ms"]) for r in rows]
    assert ages == sorted(ages)
    assert len(news_mod.SOURCES) * news_mod.RECENT_PER_SOURCE <= MAX_ROWS_READ_BY_BRAIN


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
