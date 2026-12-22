"""Dzienne archiwum Parquet z archiwum surowego (krok M1, decyzja M38; bramka G20a).

Główny test idzie ścieżką produkcyjną: prawdziwa kaseta ze staging przechodzi przez
`Collector` (ten sam kod co proces `stream`: archiwum surowe, migawki arkusza co 1 s
i derywatów co minutę), potem `compact_day` czyta archiwum i zapisuje tabele. Wartości
sprawdzamy niezależnie od parserów: transakcje liczone wprost z JSON kasety, metryki arkusza
z ostatniej migawki minuty, świece porównane ze świecami potoku na żywo (wymóg G20a:
historia i dane na żywo dają te same cechy). Testy syntetyczne pilnują granic dnia, flagi
kontroli jakości z rozgrzewką, czasu derywatów, ostatniej ceny w minucie, błędów dnia
i pokrycia (recenzja M38: mutacje, które wcześniej przechodziły).
"""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import polars as pl
import pytest

from goatcash.stream._impl.archive import BOOK_URL_PREFIX, DiskUsage, RawArchive
from goatcash.stream._impl.compact import (
    TABLES,
    VERSION,
    compact_day,
    compact_pending,
    day_feed,
    done_days,
    is_done,
    pending_days,
    prune_raw,
    read_table,
)
from goatcash.stream._impl.minute import BookMinuteSampler
from goatcash.stream._impl.parse import BYBIT_LINEAR_URL, BYBIT_SPOT_URL, OKX_BUSINESS_URL
from goatcash.stream._impl.replay import Pipeline
from goatcash.stream._impl.runner import DERIV_URL_PREFIX, RUN_URL, Collector
from goatcash.stream.api import Cassette, Feed, book_metrics, iter_archive

FIXTURE = Path(__file__).parent / "fixtures" / "kaseta-staging-20261217b.jsonl.gz"
MIN = 60_000
DAY = 86_400_000
D0 = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
D1 = D0 + DAY
DAY0 = date(2026, 12, 1)
DAY1 = date(2026, 12, 2)
BYBIT = Feed(symbols=("BTC-USDT",), stables=(), exchanges=("bybit",))


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def collect(root: Path) -> tuple[Cassette, Feed, Collector]:
    cassette = Cassette.loads(gzip.decompress(FIXTURE.read_bytes()).decode("utf-8"))
    pairs = tuple(p for p in cassette.pairs if p != "USDC-USDT")
    feed = Feed(symbols=pairs)
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    first = cassette.messages[0].received_at_ms
    collector = Collector(feed, archive, lambda: first)
    collector.write_run_header(first)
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


def _trade_receive_times(cassette: Cassette) -> dict[tuple[str, str, int], int]:
    """(giełda, para, minuta) → najpóźniejszy odbiór wiadomości z transakcją tej minuty."""
    received_of: dict[tuple[str, str, int], int] = {}
    for m in cassette.messages:
        if not m.raw.startswith("{"):
            continue
        msg = cast(dict[str, Any], json.loads(m.raw))
        rows_: list[tuple[str, str, int]] = []
        if m.url == OKX_BUSINESS_URL and msg.get("arg", {}).get("channel") == "trades-all":
            rows_ = [("okx", t["instId"], int(t["ts"])) for t in msg.get("data", [])]
        elif m.url == BYBIT_SPOT_URL and str(msg.get("topic", "")).startswith("publicTrade."):
            rows_ = [
                ("bybit", t["s"].replace("USDT", "-USDT"), t["T"]) for t in msg.get("data", [])
            ]
        for ex, sym, ts in rows_:
            key = (ex, sym, ts - ts % MIN)
            received_of[key] = max(received_of.get(key, 0), m.received_at_ms)
    return received_of


Snaps = dict[tuple[str, str, int], list[tuple[int, list[list[str]], list[list[str]]]]]
Flows = dict[tuple[str, str, int], list[tuple[float, float, float, float]]]


def _book_reference(root: Path) -> tuple[Snaps, dict[tuple[str, str, int], int], Flows]:
    """Z surowego archiwum: migawki minut, odbiór ostatniej migawki i przepływ par (M43)."""
    snaps: Snaps = defaultdict(list)
    # M43: odbiór ostatniej migawki minuty i przepływ ±1% z par kolejnych migawek (≤ 5 s)
    book_rx: dict[tuple[str, str, int], int] = {}
    flows: Flows = defaultdict(list)
    previous: dict[tuple[str, str], tuple[int, list[list[str]], list[list[str]]]] = {}
    for path in sorted(root.rglob("*.jsonl.gz")):
        for url, received, raw in iter_archive(path):
            if url.startswith(BOOK_URL_PREFIX):
                snap = cast(dict[str, Any], json.loads(raw))
                ts = int(snap["exchange_ts_ms"])
                exchange = url.removeprefix(BOOK_URL_PREFIX)
                key = (exchange, snap["symbol"], ts - ts % MIN)
                snaps[key].append((ts, snap["bids"], snap["asks"]))
                book_rx[key] = max(book_rx.get(key, 0), received)
                before = previous.get((exchange, snap["symbol"]))
                if before is not None and 0 <= received - before[0] <= 5_000:
                    flows[key].append(
                        _flow_floats(before[1], before[2], snap["bids"], snap["asks"])
                    )
                previous[exchange, snap["symbol"]] = (received, snap["bids"], snap["asks"])
    return snaps, book_rx, flows


def _flow_floats(
    prev_b: list[list[str]], prev_a: list[list[str]], b: list[list[str]], a: list[list[str]]
) -> tuple[float, float, float, float]:
    """Niezależne przeliczenie przepływu (float): wspólna granica widoczności i pasma ±1%
    od ceny środkowej poprzedniej migawki, różnice głębokości po cenach z sumy zbiorów."""
    mid = (float(prev_b[0][0]) + float(prev_a[0][0])) / 2

    def side(prev: list[list[str]], curr: list[list[str]], is_bid: bool) -> tuple[float, float]:
        edges = [float(x[-1][0]) for x in (prev, curr) if len(x) >= 20]
        before = {float(p): float(q) for p, q in prev}
        after = {float(p): float(q) for p, q in curr}
        if is_bid:
            bound = max([mid * 0.99, *edges])
            prices = [p for p in before.keys() | after.keys() if p >= bound]
        else:
            bound = min([mid * 1.01, *edges])
            prices = [p for p in before.keys() | after.keys() if p <= bound]
        diff = [(before.get(p, 0.0) - after.get(p, 0.0)) * p for p in prices]
        return sum(d for d in diff if d > 0), sum(-d for d in diff if d < 0)

    br, ba = side(prev_b, b, True)
    ar, aa = side(prev_a, a, False)
    return br, ar, ba, aa


def day_of(ms: int) -> date:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).date()


def test_compacted_day_matches_live_pipeline_and_independent_counts(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    cassette, feed, collector = collect(root)
    day = day_of(cassette.messages[0].received_at_ms)
    marker = compact_day(root, out, Feed(symbols=(), stables=()), day)  # pary z nagłówka
    assert marker["pairs"] == list(feed.symbols)
    assert marker["parse_errors"] == 0
    assert marker["book_gaps"] == 0  # migawki z archiwum, nie zmiany arkusza
    assert marker["bad_lines"] == marker["bad_books"] == 0
    assert marker["damaged_files"] == []
    assert set(marker["duplicate_keys"].values()) == {0}
    assert marker["complete"] is False  # kaseta to minuta, nie doba
    assert marker["coverage"]["okx"]["runs"] == 1
    assert is_done(out, day)

    # świece: te same co w potoku na żywo (ten sam kod, inna droga danych), z flagą
    live = {
        (c.exchange, c.symbol, c.ts_ms): (
            float(c.open),
            float(c.high),
            float(c.low),
            float(c.close),
            float(c.volume),
            (c.exchange, c.symbol, c.ts_ms) in collector.pipeline.out.flagged,
        )
        for c in collector.pipeline.out.candles
    }
    stored = {
        (r["exchange"], r["symbol"], r["ts_ms"]): (
            r["open"],
            r["high"],
            r["low"],
            r["close"],
            r["volume"],
            r["flagged"],
        )
        for r in read_table(out, "candles_1m").iter_rows(named=True)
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
    # M43: czas odbioru ostatniej transakcji minuty = najpóźniejszy odbiór wiadomości z nią
    received_of = _trade_receive_times(cassette)
    stored_rx = {
        (r["exchange"], r["symbol"], r["ts_ms"]): r["last_received_at_ms"]
        for r in read_table(out, "trades_1m").iter_rows(named=True)
    }
    assert stored_rx == received_of

    # arkusz: metryki ostatniej migawki minuty i średnia spreadu liczone z surowych wierszy
    snaps, book_rx, flows = _book_reference(root)
    books = read_table(out, "book_1m")
    assert books.height == len(snaps)
    assert any(r > 0 for r in books["flow_pairs"])
    for r in books.iter_rows(named=True):
        key = (r["exchange"], r["symbol"], r["ts_ms"])
        assert r["last_received_at_ms"] == book_rx[key]
        assert r["flow_pairs"] == len(flows[key])
        if flows[key]:
            for i, name in enumerate(
                ("bid_removed_1", "ask_removed_1", "bid_added_1", "ask_added_1")
            ):
                want = sum(f[i] for f in flows[key])
                assert abs(r[name] - want) <= 1e-6 * max(want, 1.0), (key, name)
        else:
            assert r["bid_removed_1"] is None
        minute = sorted(snaps[(r["exchange"], r["symbol"], r["ts_ms"])], key=lambda x: x[0])
        _, bids, asks = minute[-1]
        mid = (float(bids[0][0]) + float(asks[0][0])) / 2
        assert abs(r["mid"] - mid) <= 1e-9 * mid
        bid_depth = sum(float(p) * float(q) for p, q in bids if float(p) >= mid * 0.99)
        ask_depth = sum(float(p) * float(q) for p, q in asks if float(p) <= mid * 1.01)
        assert abs(r["bid_depth_1"] - bid_depth) <= 1e-6 * bid_depth
        assert abs(r["ask_depth_1"] - ask_depth) <= 1e-6 * ask_depth
        spreads = [
            (float(a[0][0]) - float(b[0][0])) / ((float(a[0][0]) + float(b[0][0])) / 2) * 1e4
            for _, b, a in minute
        ]
        assert r["samples"] == len(minute)
        assert abs(r["mean_spread_bps"] - sum(spreads) / len(spreads)) <= 1e-6
        assert r["levels_bid"] == r["levels_ask"] == 20

    # derywaty: migawki dla obu giełd i obu par, funding i OI z czasem odbioru pola
    deriv = read_table(out, "derivatives_1m")
    assert {(r["exchange"], r["symbol"]) for r in deriv.iter_rows(named=True)} == {
        (e, s) for e in ("okx", "bybit") for s in feed.symbols
    }
    assert deriv["funding_rate"].null_count() == 0
    assert deriv["open_interest"].null_count() == 0
    assert deriv["funding_rate_received_ms"].null_count() == 0
    assert (deriv["open_interest_received_ms"] <= deriv["snapshot_ms"]).all()
    assert deriv["exchange_ts_ms"].null_count() == 0

    # stablecoin: ostatnia cena w minucie blisko 1
    tickers = read_table(out, "tickers_1m")
    assert tickers.height > 0
    assert tickers["received_at_ms"].null_count() == 0
    assert (tickers["received_at_ms"] >= tickers["exchange_ts_ms"] - 5_000).all()
    assert set(tickers["symbol"]) == {"USDC-USDT"}
    assert ((tickers["last"] - 1.0).abs() < 0.01).all()
    assert marker["rows"] == {t: read_table(out, t).height for t in TABLES}


def bybit_kline(ts: int, sent: int, close: str = "100") -> str:
    data = {
        "start": ts,
        "end": ts + MIN - 1,
        "interval": "1",
        "open": close,
        "close": close,
        "high": close,
        "low": close,
        "volume": "2",
        "turnover": "200",
        "confirm": True,
        "timestamp": sent,
    }
    return json.dumps({"topic": "kline.1.BTCUSDT", "data": [data], "ts": sent})


def bybit_trade(ts: int, trade_id: str) -> str:
    row = {"T": ts, "s": "BTCUSDT", "S": "Buy", "v": "1", "p": "100", "i": trade_id}
    return json.dumps({"topic": "publicTrade.BTCUSDT", "data": [row], "ts": ts})


def test_day_boundary_uses_head_and_tail_and_keeps_only_own_minutes(tmp_path: Path) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    # D−1: transakcja z czasem giełdy w D odebrana przed północą (różnica zegarów, głowa)
    archive.add("bybit", BYBIT_SPOT_URL, D0 - 50, bybit_trade(D0 + 10, "early"))
    kline_ts = D1 - 4 * MIN
    archive.add("bybit", BYBIT_SPOT_URL, D1 - 3 * MIN + 500, bybit_kline(kline_ts, D1 - 3 * MIN))
    # ostatnia minuta dnia: transakcja tuż przed północą odebrana po północy i świeca 23:59
    archive.add("bybit", BYBIT_SPOT_URL, D1 + 100, bybit_trade(D1 - 100, "a"))
    archive.add("bybit", BYBIT_SPOT_URL, D1 + 900, bybit_kline(D1 - MIN, D1 + 800))
    # następny dzień: świeca 00:00 (nie należy do D) i wiadomość po ogonie (nieczytana)
    archive.add("bybit", BYBIT_SPOT_URL, D1 + MIN + 500, bybit_kline(D1, D1 + MIN + 400))
    archive.add("bybit", BYBIT_SPOT_URL, D1 + 5 * MIN, bybit_trade(D1 + 5 * MIN - 10, "b"))
    archive.flush(D0, force=True)

    assert pending_days(root, out, BYBIT, D1 + 5 * MIN) == [date(2026, 11, 30)]
    assert pending_days(root, out, BYBIT, D1 + 10 * MIN) == [date(2026, 11, 30), DAY0]
    marker = compact_day(root, out, BYBIT, DAY0)
    candles = read_table(out, "candles_1m", [DAY0])
    assert sorted(candles["ts_ms"].to_list()) == [D1 - 4 * MIN, D1 - MIN]
    trades = read_table(out, "trades_1m", [DAY0])
    assert trades.select("ts_ms", "trades").rows() == [(D0, 1), (D1 - MIN, 1)]
    assert marker["messages"] == 1  # tylko odebrane w dniu D; głowa i ogon osobno
    assert marker["coverage"]["bybit"]["minutes_with_data"] == 1
    # następny dzień nie powtarza świecy 23:59 ani transakcji sprzed północy
    compact_day(root, out, BYBIT, DAY1)
    assert read_table(out, "candles_1m", [DAY1])["ts_ms"].to_list() == [D1]
    assert read_table(out, "trades_1m", [DAY1])["ts_ms"].to_list() == [D1 + 4 * MIN]
    assert compact_pending(root, out, BYBIT, D1 + 10 * MIN)[0]["day"] == "2026-11-30"
    assert compact_pending(root, out, BYBIT, D1 + 10 * MIN) == []  # wszystko zrobione


def test_quality_flag_uses_previous_day_like_continuous_live_process(tmp_path: Path) -> None:
    """Skok o 00:30: proces na żywo ma dobę historii, więc kompaktacja dnia też musi ją mieć
    (rozgrzewka świecami D−1), inaczej flaga zależałaby od pory dnia (recenzja M38, uwaga 1)."""
    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    messages: list[tuple[int, str]] = []
    for i in range(1440 + 40):
        ts = D0 - DAY + i * MIN
        close = "101" if ts == D0 + 30 * MIN else ("100.01" if i % 2 else "100")
        messages.append((ts + MIN + 300, bybit_kline(ts, ts + MIN + 200, close)))
    for received, raw in messages:
        archive.add("bybit", BYBIT_SPOT_URL, received, raw)
    archive.flush(D0, force=True)
    live = Pipeline(BYBIT)
    for received, raw in messages:
        live.handle(BYBIT_SPOT_URL, raw, received)
    assert ("bybit", "BTC-USDT", D0 + 30 * MIN) in live.out.flagged
    compact_day(root, out, BYBIT, DAY0)
    candles = read_table(out, "candles_1m", [DAY0])
    assert candles.filter(pl.col("flagged"))["ts_ms"].to_list() == [D0 + 30 * MIN]


def test_derivative_rows_are_known_only_after_snapshot_and_tickers_keep_last(
    tmp_path: Path,
) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    snap_ms = D0 + 5 * MIN + 400
    state = {
        "symbol": "BTC-USDT",
        "funding_rate": "0.0001",
        "open_interest": "12",
        "exchange_ts_ms": snap_ms - 900,
        "received_at_ms": snap_ms - 800,
        "funding_rate_received_ms": snap_ms - 800,
        "open_interest_received_ms": snap_ms - 30 * MIN,  # kanał OI zamilkł
    }
    archive.add("bybit", DERIV_URL_PREFIX + "bybit", snap_ms, json.dumps(state))
    # kolejność odbioru: 10 s, 50 s, spóźniona 20 s; ostatnia wg czasu giełdy to ta z 50 s
    for ts, last in (
        (D0 + 7 * MIN + 10_000, "1.0010"),
        (D0 + 7 * MIN + 50_000, "0.9990"),
        (D0 + 7 * MIN + 20_000, "1.0005"),
    ):
        data = {"symbol": "USDCUSDT", "lastPrice": last}
        raw = json.dumps({"topic": "tickers.USDCUSDT", "ts": ts, "data": data})
        archive.add("bybit", BYBIT_SPOT_URL, ts + 100, raw)
    archive.flush(D0, force=True)
    feed = Feed(symbols=("BTC-USDT",), stables=("USDC-USDT",), exchanges=("bybit",))
    compact_day(root, out, feed, DAY0)
    row = read_table(out, "derivatives_1m", [DAY0]).row(0, named=True)
    assert (row["ts_ms"], row["snapshot_ms"]) == (D0 + 5 * MIN, snap_ms)
    assert row["exchange_ts_ms"] == snap_ms - 900
    assert row["open_interest_received_ms"] == snap_ms - 30 * MIN
    assert row["funding_rate"] == pytest.approx(0.0001)
    tickers = read_table(out, "tickers_1m", [DAY0])
    assert tickers.select("ts_ms", "last").rows() == [(D0 + 7 * MIN, 0.999)]  # ostatnia


def book(ts: int, mid: int) -> str:
    bids, asks = [[str(mid - 1), "1"]], [[str(mid + 1), "1"]]
    return json.dumps({"symbol": "BTC-USDT", "exchange_ts_ms": ts, "bids": bids, "asks": asks})


def test_liquidations_are_kept_by_exchange_time_and_book_minutes_are_unique(
    tmp_path: Path,
) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    liq = {"T": D1 - 200, "s": "BTCUSDT", "S": "Buy", "v": "0.1", "p": "100"}
    raw = json.dumps({"topic": "allLiquidation.BTCUSDT", "data": [liq], "ts": D1 - 200})
    archive.add("bybit", BYBIT_LINEAR_URL, D1 + 300, raw)  # odebrana po północy, należy do D
    minute = D0 + 10 * MIN
    url = BOOK_URL_PREFIX + "bybit"
    archive.add("bybit", url, minute + 1_100, book(minute + 1_000, 200))
    archive.add("bybit", url, minute + 63_000, book(minute + 70_000, 300))
    # migawka z minuty już zamkniętej (spóźniona wiadomość arkusza): nie otwiera jej ponownie
    archive.add("bybit", url, minute + 64_000, book(minute + 2_000, 250))
    archive.flush(D0, force=True)
    marker = compact_day(root, out, BYBIT, DAY0)
    assert read_table(out, "liquidations", [DAY0])["exchange_ts_ms"].to_list() == [D1 - 200]
    books = read_table(out, "book_1m", [DAY0])
    assert books.select("ts_ms", "mid").rows() == [(minute, 200.0), (minute + MIN, 300.0)]
    assert marker["duplicate_keys"]["book_1m"] == 0


def test_book_sampler_never_reopens_closed_minute() -> None:
    sampler = BookMinuteSampler("bybit", "BTC-USDT")
    levels = ([(Decimal(99), Decimal(1))], [(Decimal(101), Decimal(1))])
    assert sampler.sample(book_metrics(*levels, D0 + 1_000)) == []
    assert [m.ts_ms for m in sampler.flush(D0 + MIN + 5_000)] == [D0]
    assert sampler.sample(book_metrics(*levels, D0 + 30_000)) == []  # ta sama minuta: spóźniona
    assert sampler.flush(D0 + 10 * MIN) == []
    assert sampler.late == 1


def test_bad_lines_are_counted_and_only_done_days_are_read(tmp_path: Path) -> None:
    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    archive.add("bybit", BYBIT_SPOT_URL, D0 + 1000, "to nie jest JSON")
    # nagłówek nie jest pierwszym wierszem uruchomienia, ale jest w pierwszych 100: liczony
    archive.add("bybit", RUN_URL, D0 + 2000, json.dumps({"symbols": ["ETH-USDT"], "stables": []}))
    # zły typ czasu w migawce derywatów dnia D+1: wiersz odrzucony i policzony
    bad = {"symbol": "BTC-USDT", "funding_rate": "0.1", "exchange_ts_ms": [1]}
    archive.add("bybit", DERIV_URL_PREFIX + "bybit", D1 + 3 * MIN, json.dumps(bad))
    archive.flush(D0, force=True)
    seen: list[dict[str, Any]] = []
    markers = compact_pending(root, out, BYBIT, D1 + 2 * DAY, on_day=seen.append)
    assert [m["day"] for m in markers] == ["2026-12-01", "2026-12-02"]
    assert seen == markers
    assert markers[0]["parse_errors"] == 1  # zła wiadomość policzona, nie przerywa dnia
    assert markers[0]["pairs"] == ["BTC-USDT", "ETH-USDT"]
    assert markers[1]["bad_lines"] == 1
    for table in TABLES:  # puste tabele z właściwym schematem
        assert pl.read_parquet(out / table / "2026-12-01.parquet").height == 0
    (out / "book_1m" / "2026-12-01.parquet").unlink()  # brak tabeli = dzień do powtórki
    assert not is_done(out, DAY0)
    assert pending_days(root, out, BYBIT, D1 + 2 * DAY) == [DAY0]
    assert read_table(out, "candles_1m").height == 0  # tylko dni ze znacznikiem


def test_exception_in_day_writes_failed_marker_and_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from goatcash.stream._impl import compact  # noqa: PLC0415

    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    archive.add("bybit", BYBIT_SPOT_URL, D0 + 1000, bybit_trade(D0 + 900, "x"))
    archive.add("bybit", BYBIT_SPOT_URL, D1 + 3 * MIN, bybit_trade(D1 + 3 * MIN - 50, "y"))
    archive.flush(D0, force=True)
    original = compact.compact_day

    def broken(root: Path, out: Path, feed: Feed, day: date, *args: Any) -> dict[str, Any]:
        if day == DAY0:
            raise ZeroDivisionError("zepsuty dzień")
        return original(root, out, feed, day, *args)

    monkeypatch.setattr(compact, "compact_day", broken)
    markers = compact_pending(root, out, BYBIT, D1 + 2 * DAY)
    assert [m["day"] for m in markers] == ["2026-12-02"]
    failed = json.loads((out / "_failed" / "2026-12-01.json").read_text())
    assert "ZeroDivisionError" in failed["error"]
    assert pending_days(root, out, BYBIT, D1 + 2 * DAY) == []  # nie w kółko


def test_read_table_without_files_has_schema(tmp_path: Path) -> None:
    frame = read_table(tmp_path, "liquidations")
    assert frame.height == 0
    assert "exchange_ts_ms" in frame.columns


def _done_day(out: Path, day: date) -> None:
    for table in TABLES:
        (out / table).mkdir(parents=True, exist_ok=True)
        (out / table / f"{day.isoformat()}.parquet").write_bytes(b"x")
    (out / "_done").mkdir(parents=True, exist_ok=True)
    (out / "_done" / f"{day.isoformat()}.json").write_text(json.dumps({"version": VERSION}))


def _run_file(directory: Path, run: str, symbols: list[str] | None) -> None:
    """Plik archiwum uruchomienia `run`; z nagłówkiem `meta:run`, gdy podano pary."""
    directory.mkdir(parents=True, exist_ok=True)
    raw = json.dumps({"symbols": symbols, "stables": []}) if symbols else "{}"
    url = RUN_URL if symbols else "wss://x"
    line = json.dumps({"url": url, "received_at_ms": D0, "raw": raw})
    (directory / f"00.{run}.jsonl.gz").write_bytes(gzip.compress((line + "\n").encode()))


def test_prune_raw_deletes_only_safe_old_days(  # noqa: PLR0915
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retencja archiwum surowego (decyzja M42, recenzja): usuwa dzień starszy niż `keep_days`
    tylko z gotowymi tabelami, z gotowym dniem następnym, bez plików dopisanych po kompaktacji
    i przy co najmniej `keep_days` nowszych dniach; nagłówki uruchomień i znacznik zostają."""
    import os  # noqa: PLC0415

    from goatcash.stream._impl import compact  # noqa: PLC0415

    root, out = tmp_path / "stream", tmp_path / "parquet"
    feed = Feed(symbols=("BTC-USDT",), stables=(), exchanges=("okx", "bybit"))
    today = date(2026, 12, 31)  # keep 3: granica 2026-12-28

    def d(n: int) -> date:
        return date(2026, 12, n)

    deletable = [d(1), d(12), d(27)]
    not_done, next_not_done, late_file, boundary = d(5), d(7), d(10), d(28)
    for exchange in ("okx", "bybit"):
        for day in [
            *deletable,
            not_done,
            next_not_done,
            d(8),
            late_file,
            boundary,
            *map(d, (29, 30, 31)),
        ]:
            _run_file(root / exchange / day.isoformat(), "5", None)
        (root / exchange / "20261201").mkdir()  # fromisoformat to przyjmuje: nie ruszamy
    _run_file(root / "okx" / d(1).isoformat(), "77", ["ETH-USDT"])  # nagłówek długiego procesu
    _run_file(root / "okx" / d(29).isoformat(), "77", None)
    (root / "news" / d(1).isoformat()).mkdir(parents=True)
    (root / "stats" / d(1).isoformat()).mkdir(parents=True)
    outside = tmp_path / "poza"
    outside.mkdir()
    (outside / "plik").write_text("x")
    (root / "okx" / "2026-11-30").symlink_to(outside)
    for day in [*deletable, next_not_done, late_file, boundary, date(2026, 11, 30)]:
        _done_day(out, day)
    marker = out / "_done" / f"{late_file.isoformat()}.json"
    old = marker.stat().st_mtime - 100
    os.utime(marker, (old, old))  # plik dnia nowszy niż znacznik: dopisany po kompaktacji

    assert prune_raw(root, out, feed, None, today) == []
    assert json.loads((out / "_retention.json").read_text())["raw_keep_days"] is None
    expected = [f"{e}/{day.isoformat()}" for e in ("bybit", "okx") for day in deletable]
    assert prune_raw(root, out, feed, 3, today, dry_run=True) == expected
    assert (root / "okx" / d(1).isoformat()).is_dir()  # próba niczego nie usuwa
    # pełny dysk: polityki nie da się zapisać, ale usuwanie i tak działa (recenzja, uwaga 3)
    (out / "_retention.json").unlink()
    (out / "_retention.json").mkdir()
    with caplog.at_level("WARNING", logger="goatcash.stream"):
        removed = prune_raw(root, out, feed, 3, today, now_ms=D0)
    assert removed == expected
    for exchange in ("okx", "bybit"):
        for day in deletable:
            assert not (root / exchange / day.isoformat()).exists()
        for day in (not_done, next_not_done, d(8), late_file, boundary):
            assert (root / exchange / day.isoformat()).is_dir(), (exchange, day)
        assert (root / exchange / "20261201").is_dir()
    assert (root / "news" / d(1).isoformat()).is_dir()
    assert (root / "stats" / d(1).isoformat()).is_dir()
    assert (outside / "plik").exists()
    assert "bez gotowych tabel Parquet" in caplog.text
    assert "dzień następny bez gotowych tabel Parquet" in caplog.text
    assert "pliki dopisane po kompaktacji" in caplog.text
    assert "zapis polityki nieudany" in caplog.text
    # nagłówek długiego procesu przeżył dzień: dalsze dni dalej znają jego pary
    assert json.loads((out / "_runs" / "okx.77.json").read_text())["symbols"] == ["ETH-USDT"]
    assert "ETH-USDT" in day_feed(root, d(29), feed, out).symbols
    # podbicie wersji: dni po retencji zostają widoczne, dni z archiwum czekają na przeliczenie
    monkeypatch.setattr(compact, "VERSION", VERSION + 1)
    assert is_done(out, d(1))
    assert not is_done(out, boundary)
    assert d(1) in done_days(out)
    monkeypatch.setattr(compact, "VERSION", VERSION)
    with pytest.raises(ValueError, match="co najmniej 2 dni"):
        prune_raw(root, out, feed, 1, today)


def test_prune_raw_keeps_window_when_clock_jumps_forward(tmp_path: Path) -> None:
    """Skok zegara w przód: bez `keep_days` nowszych katalogów dni nic nie znika."""
    root, out = tmp_path / "stream", tmp_path / "parquet"
    feed = Feed(symbols=("BTC-USDT",), stables=(), exchanges=("okx",))
    for n in (1, 2, 3):
        _run_file(root / "okx" / date(2026, 12, n).isoformat(), "5", None)
        _done_day(out, date(2026, 12, n))
    assert prune_raw(root, out, feed, 3, date(2027, 6, 1)) == []
    assert prune_raw(root, out, feed, 2, date(2027, 6, 1)) == ["okx/2026-12-01"]


def test_compact_cli_passes_retention_and_rejects_too_short(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from goatcash.stream import __main__ as cli  # noqa: PLC0415

    seen: list[tuple[object, ...]] = []

    def fake(*args: object) -> int:
        seen.append(args)
        return 0

    monkeypatch.setattr(cli, "run_compact_from_args", fake)
    base = ["compact", "--root", str(tmp_path), "--out", str(tmp_path / "p")]
    assert cli.main([*base, "--raw-keep-days", "30"]) == 0
    assert seen[-1][3:] == (30, False)
    assert cli.main([*base, "--raw-keep-days", "30", "--raw-prune-dry-run"]) == 0
    assert seen[-1][3:] == (30, True)
    assert cli.main(base) == 0
    assert seen[-1][3:] == (None, False)
    with pytest.raises(SystemExit):
        cli.main([*base, "--raw-keep-days", "1"])


def test_service_pass_compacts_then_prunes_with_configured_retention(tmp_path: Path) -> None:
    """Przebieg usługi przekazuje retencję z opcji do `prune_raw` (mutacja „None w pętli”)."""
    from goatcash.stream._impl.compact import compact_and_prune  # noqa: PLC0415

    root, out = tmp_path / "stream", tmp_path / "parquet"
    feed = Feed(symbols=("BTC-USDT",), stables=(), exchanges=("okx",))
    for n in (1, 2, 3, 4):
        _run_file(root / "okx" / date(2026, 12, n).isoformat(), "5", None)
        _done_day(out, date(2026, 12, n))
    now = int(datetime(2026, 12, 5, 12, tzinfo=UTC).timestamp() * 1000)
    compact_and_prune(root, out, feed, now, 2, False)
    assert not (root / "okx" / "2026-12-01").exists()
    assert (root / "okx" / "2026-12-03").is_dir()
    policy = json.loads((out / "_retention.json").read_text())
    assert policy == {"dry_run": False, "raw_keep_days": 2, "written_at_ms": now}


def test_book_flow_pairs_only_close_snapshots_and_receive_time(tmp_path: Path) -> None:
    """M43: para migawek odebranych > 5 s po sobie (restart, utrata arkusza) nie daje
    przepływu; czas odbioru minuty to odbiór jej ostatniej migawki."""
    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    url = BOOK_URL_PREFIX + "bybit"
    minute = D0 + 20 * MIN

    def snap(ts: int, bid_size: str) -> str:
        return json.dumps(
            {
                "symbol": "BTC-USDT",
                "exchange_ts_ms": ts,
                "bids": [["99", bid_size]],
                "asks": [["101", "1"]],
            }
        )

    archive.add("bybit", url, minute + 1_100, snap(minute + 1_000, "3"))
    archive.add("bybit", url, minute + 2_100, snap(minute + 2_000, "1"))  # ubytek 2 × 99
    archive.add("bybit", url, minute + 9_100, snap(minute + 9_000, "5"))  # przerwa 7 s: bez pary
    archive.add("bybit", url, minute + 70_000, snap(minute + 69_000, "5"))  # następna minuta
    archive.flush(D0, force=True)
    compact_day(root, out, BYBIT, DAY0)
    rows = read_table(out, "book_1m", [DAY0]).sort("ts_ms").to_dicts()
    first, second = rows
    assert (first["flow_pairs"], first["bid_removed_1"], first["bid_added_1"]) == (1, 198.0, 0.0)
    assert first["last_received_at_ms"] == minute + 9_100
    assert (second["flow_pairs"], second["bid_removed_1"]) == (0, None)  # przerwa 60,9 s
    assert second["last_received_at_ms"] == minute + 70_000


def test_read_table_fills_columns_missing_in_frozen_old_version_day(tmp_path: Path) -> None:
    """Dzień zamrożony po retencji w wersji 1 (M42) nie ma kolumn M43: dostają null, a odczyt
    wielu dni nie pada na różnicy schematów."""
    from goatcash.stream._impl.compact import SCHEMAS  # noqa: PLC0415

    out = tmp_path / "parquet"
    old_day, new_day = date(2026, 12, 1), date(2026, 12, 2)
    for table in TABLES:  # dzień jest zakończony, gdy ma wszystkie tabele
        (out / table).mkdir(parents=True)
        for day in (old_day, new_day):
            pl.DataFrame(schema=SCHEMAS[table]).write_parquet(out / table / f"{day}.parquet")
    (out / "_done").mkdir()
    old_schema = {k: v for k, v in SCHEMAS["trades_1m"].items() if k != "last_received_at_ms"}
    row = {"exchange": "okx", "symbol": "BTC-USDT", "trades": 1, "buy_volume": 1.0}
    row |= {"sell_volume": 0.0, "vwap": 100.0, "max_trade_size": 1.0}
    pl.DataFrame([{**row, "ts_ms": 1}], schema=old_schema).write_parquet(
        out / "trades_1m" / f"{old_day}.parquet"
    )
    pl.DataFrame(
        [{**row, "ts_ms": 2, "last_received_at_ms": 5}], schema=SCHEMAS["trades_1m"]
    ).write_parquet(out / "trades_1m" / f"{new_day}.parquet")
    (out / "_done" / f"{old_day}.json").write_text(json.dumps({"version": 1, "raw_pruned": True}))
    (out / "_done" / f"{new_day}.json").write_text(json.dumps({"version": VERSION}))
    table = read_table(out, "trades_1m", [old_day, new_day])
    assert table.schema == pl.Schema(SCHEMAS["trades_1m"])
    assert table.select("ts_ms", "last_received_at_ms").rows() == [(1, None), (2, 5)]
