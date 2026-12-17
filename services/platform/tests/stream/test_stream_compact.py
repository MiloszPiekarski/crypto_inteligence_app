"""Dzienne archiwum Parquet z archiwum surowego (krok M1, decyzja M38; bramka G20a).

Główny test idzie ścieżką produkcyjną: prawdziwa kaseta ze staging przechodzi przez
`Collector` (ten sam kod co proces `stream`: archiwum surowe, migawki arkusza co 1 s
i derywatów co minutę), potem `compact_day` czyta archiwum i zapisuje tabele. Wartości
sprawdzamy niezależnie od parserów: transakcje liczone wprost z JSON kasety, cena
środkowa z ostatniej migawki minuty, świece porównane ze świecami potoku na żywo
(wymóg G20a: historia i dane na żywo dają te same cechy).
"""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast

import polars as pl

from goatcash.stream._impl.archive import BOOK_URL_PREFIX, DiskUsage, RawArchive
from goatcash.stream._impl.compact import (
    TABLES,
    compact_day,
    compact_pending,
    is_done,
    pending_days,
    read_table,
)
from goatcash.stream._impl.parse import BYBIT_SPOT_URL, OKX_BUSINESS_URL
from goatcash.stream._impl.runner import Collector
from goatcash.stream.api import Cassette, Feed, iter_archive

FIXTURE = Path(__file__).parent / "fixtures" / "kaseta-staging-20261217b.jsonl.gz"
MIN = 60_000
DAY = 86_400_000


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def collect(root: Path) -> tuple[Cassette, Feed, Collector]:
    cassette = Cassette.loads(gzip.decompress(FIXTURE.read_bytes()).decode("utf-8"))
    pairs = tuple(p for p in cassette.pairs if p != "USDC-USDT")
    feed = Feed(symbols=pairs)
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    first = cassette.messages[0].received_at_ms
    collector = Collector(feed, archive, lambda: first)
    next_minute = first - first % MIN + MIN
    for message in cassette.messages:
        received = message.received_at_ms
        while received >= next_minute:  # zegar procesu: migawka derywatów co minutę
            collector.snapshot_derivatives(next_minute)
            next_minute += MIN
        collector.on_message(message.url)(message.raw, received)
        collector.snapshot_books(received)
    collector.snapshot_derivatives(next_minute)  # kaseta mieści się w jednej minucie
    collector.pipeline.flush(cassette.messages[-1].received_at_ms + 2 * MIN)
    archive.flush(first, force=True)
    return cassette, feed, collector


def day_of(ms: int) -> date:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).date()


def test_compacted_day_matches_live_pipeline_and_independent_counts(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    cassette, feed, collector = collect(root)
    day = day_of(cassette.messages[0].received_at_ms)
    marker = compact_day(root, out, feed, day)
    assert marker["parse_errors"] == 0
    assert marker["exchange_errors"] == 0
    assert marker["book_gaps"] == 0  # migawki z archiwum, nie zmiany arkusza
    assert marker["bad_lines"] == marker["bad_books"] == 0
    assert marker["damaged_files"] == []
    assert is_done(out, day)

    # świece: te same co w potoku na żywo (ten sam kod, inna droga danych)
    live = {
        (c.exchange, c.symbol, c.ts_ms): (float(c.open), float(c.close), float(c.volume))
        for c in collector.pipeline.out.candles
    }
    candles = read_table(out, "candles_1m")
    stored = {
        (r["exchange"], r["symbol"], r["ts_ms"]): (r["open"], r["close"], r["volume"])
        for r in candles.iter_rows(named=True)
    }
    assert live
    assert stored == live

    # transakcje: liczba na minutę liczona wprost z JSON kasety (bez parserów modułu)
    expected: dict[tuple[str, str, int], set[str]] = defaultdict(set)
    for m in cassette.messages:
        if not m.raw.startswith("{"):
            continue  # "pong"
        msg = cast(dict[str, Any], json.loads(m.raw))
        if m.url == OKX_BUSINESS_URL and msg.get("arg", {}).get("channel") == "trades-all":
            for t in msg.get("data", []):
                key = ("okx", t["instId"], int(t["ts"]) - int(t["ts"]) % MIN)
                expected[key].add(t["tradeId"])
        elif m.url == BYBIT_SPOT_URL and str(msg.get("topic", "")).startswith("publicTrade."):
            for t in msg.get("data", []):
                symbol = t["s"].replace("USDT", "-USDT")
                expected[("bybit", symbol, t["T"] - t["T"] % MIN)].add(t["i"])
    trades = {
        (r["exchange"], r["symbol"], r["ts_ms"]): r["trades"]
        for r in read_table(out, "trades_1m").iter_rows(named=True)
    }
    assert expected
    assert trades == {k: len(v) for k, v in expected.items()}

    # arkusz: cena środkowa z ostatniej migawki minuty, liczona z surowego wiersza archiwum
    last_snap: dict[tuple[str, str, int], tuple[int, float]] = {}
    for path in sorted(root.rglob("*.jsonl.gz")):
        for url, _, raw in iter_archive(path):
            if url.startswith(BOOK_URL_PREFIX):
                snap = cast(dict[str, Any], json.loads(raw))
                ts = int(snap["exchange_ts_ms"])
                mid = (float(snap["bids"][0][0]) + float(snap["asks"][0][0])) / 2
                key = (url.removeprefix(BOOK_URL_PREFIX), snap["symbol"], ts - ts % MIN)
                if key not in last_snap or ts >= last_snap[key][0]:
                    last_snap[key] = (ts, mid)
    books = read_table(out, "book_1m")
    assert books.height == len(last_snap)
    for r in books.iter_rows(named=True):
        ts, mid = last_snap[(r["exchange"], r["symbol"], r["ts_ms"])]
        assert abs(r["mid"] - mid) <= 1e-9 * mid
        assert r["samples"] >= 1
        assert r["levels_bid"] == r["levels_ask"] == 20

    # derywaty: migawki co minutę dla obu giełd i obu par, funding i OI obecne
    deriv = read_table(out, "derivatives_1m")
    assert {(r["exchange"], r["symbol"]) for r in deriv.iter_rows(named=True)} == {
        (e, s) for e in ("okx", "bybit") for s in feed.symbols
    }
    assert deriv["funding_rate"].null_count() == 0
    assert deriv["open_interest"].null_count() == 0

    # stablecoin: ostatnia cena w minucie blisko 1
    tickers = read_table(out, "tickers_1m")
    assert tickers.height > 0
    assert set(tickers["symbol"]) == {"USDC-USDT"}
    assert ((tickers["last"] - 1.0).abs() < 0.01).all()
    assert marker["rows"] == {t: read_table(out, t).height for t in TABLES}


def test_day_boundary_uses_tail_of_next_day_and_keeps_only_own_minutes(tmp_path: Path) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    day = date(2026, 12, 1)
    d0 = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
    d1 = d0 + DAY
    archive = RawArchive(root, disk_usage=plenty, run_id="1")

    def kline(ts: int, sent: int) -> str:
        data = {
            "start": ts,
            "end": ts + MIN - 1,
            "interval": "1",
            "open": "100",
            "close": "100",
            "high": "101",
            "low": "99",
            "volume": "2",
            "turnover": "200",
            "confirm": True,
            "timestamp": sent,
        }
        return json.dumps({"topic": "kline.1.BTCUSDT", "data": [data], "ts": sent})

    def trade(ts: int, trade_id: str) -> str:
        row = {"T": ts, "s": "BTCUSDT", "S": "Buy", "v": "1", "p": "100", "i": trade_id}
        return json.dumps({"topic": "publicTrade.BTCUSDT", "data": [row], "ts": ts})

    archive.add("bybit", BYBIT_SPOT_URL, d1 - 3 * MIN + 500, kline(d1 - 4 * MIN, d1 - 3 * MIN))
    # ostatnia minuta dnia: transakcja tuż przed północą odebrana po północy i świeca 23:59
    archive.add("bybit", BYBIT_SPOT_URL, d1 + 100, trade(d1 - 100, "a"))
    archive.add("bybit", BYBIT_SPOT_URL, d1 + 900, kline(d1 - MIN, d1 + 800))
    # następny dzień: świeca 00:00 (nie należy do D) i wiadomość po ogonie (nieczytana)
    archive.add("bybit", BYBIT_SPOT_URL, d1 + MIN + 500, kline(d1, d1 + MIN + 400))
    archive.add("bybit", BYBIT_SPOT_URL, d1 + 5 * MIN, trade(d1 + 5 * MIN - 10, "b"))
    archive.flush(d0, force=True)
    feed = Feed(symbols=("BTC-USDT",), stables=(), exchanges=("bybit",))

    assert pending_days(root, out, feed, d1 + 5 * MIN) == []  # ogon jeszcze niezapisany
    assert pending_days(root, out, feed, d1 + 10 * MIN) == [day]
    marker = compact_day(root, out, feed, day)
    candles = read_table(out, "candles_1m", [day])
    assert sorted(candles["ts_ms"].to_list()) == [d1 - 4 * MIN, d1 - MIN]
    trades = read_table(out, "trades_1m", [day])
    assert trades.select("ts_ms", "trades").rows() == [(d1 - MIN, 1)]
    assert marker["messages"] == 4  # piąta wiadomość jest po ogonie
    assert compact_pending(root, out, feed, d1 + 10 * MIN) == []  # dzień już zrobiony


def test_pending_skips_done_days_and_recompacts_after_damage(tmp_path: Path) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    day = date(2026, 12, 1)
    d0 = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    archive.add("okx", OKX_BUSINESS_URL, d0 + 1000, "to nie jest JSON")
    archive.flush(d0, force=True)
    feed = Feed(symbols=("BTC-USDT",), stables=(), exchanges=("okx",))
    seen: list[dict[str, Any]] = []
    markers = compact_pending(root, out, feed, d0 + 2 * DAY, on_day=seen.append)
    assert [m["day"] for m in markers] == ["2026-12-01"]
    assert seen == markers
    assert markers[0]["parse_errors"] == 1  # zła wiadomość policzona, nie przerywa dnia
    for table in TABLES:  # puste tabele z właściwym schematem
        assert pl.read_parquet(out / table / "2026-12-01.parquet").height == 0
    (out / "book_1m" / "2026-12-01.parquet").unlink()  # brak tabeli = dzień do powtórki
    assert not is_done(out, day)
    assert pending_days(root, out, feed, d0 + 2 * DAY) == [day]


def test_read_table_without_files_has_schema(tmp_path: Path) -> None:
    frame = read_table(tmp_path, "liquidations")
    assert frame.height == 0
    assert "exchange_ts_ms" in frame.columns
