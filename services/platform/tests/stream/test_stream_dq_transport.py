"""Kontrola jakości świec 1 min, świeżość, transport i odtworzenie kasety (krok M1, G20a)."""

from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import itertools
import json
import math
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from decimal import Decimal

import aiohttp
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL

from goatcash.stream import __main__ as cli
from goatcash.stream.api import (
    Backoff,
    Cassette,
    Connection,
    Feed,
    FreshnessTracker,
    Kline,
    KlineChecker,
    Pipeline,
    Recorded,
    RecordResult,
    StreamDqConfig,
    run_connection,
)

M = 60_000


def k(  # noqa: PLR0913
    ts: int,
    close: str = "100",
    *,
    o: str | None = None,
    h: str | None = None,
    lo: str | None = None,
    v: str = "1",
    ex_ts: int | None = None,
    rx: int | None = None,
) -> Kline:
    c = Decimal(close)
    op = Decimal(o) if o else c
    return Kline(
        "bybit",
        "BTC-USDT",
        "spot",
        ts,
        op,
        Decimal(h) if h else max(op, c),
        Decimal(lo) if lo else min(op, c),
        c,
        Decimal(v),
        True,
        ex_ts if ex_ts is not None else ts + M,
        rx if rx is not None else ts + M + 100,
    )


def kinds(checker: KlineChecker, kline: Kline) -> list[str]:
    return [e.kind for e in checker.check(kline).events]


def test_rejections_duplicates_and_gap() -> None:
    c = KlineChecker("bybit", "BTC-USDT")
    assert kinds(c, k(0)) == []
    assert kinds(c, k(M, "0")) == ["nonpositive_price"]
    assert kinds(c, k(M, "100", o="100", h="99", lo="98")) == ["ohlc_inconsistent"]
    assert kinds(c, k(M, v="-1")) == ["negative_volume"]
    assert c.check(k(0)).accept is False
    assert kinds(c, k(0)) == []
    assert kinds(c, k(0, "101")) == ["duplicate"]
    verdict = c.check(k(4 * M))
    assert verdict.accept
    (gap,) = verdict.events
    assert (gap.kind, gap.details["start_ms"], gap.details["end_ms"]) == (
        "gap_stream",
        str(M),
        str(4 * M),
    )


def test_latency_flag() -> None:
    c = KlineChecker("bybit", "BTC-USDT")
    assert kinds(c, k(0, ex_ts=M, rx=M + 30_000)) == []
    assert kinds(c, k(M, ex_ts=2 * M, rx=2 * M + 30_001)) == ["latency"]


def test_spike_and_level_shift() -> None:
    cfg = StreamDqConfig(min_window=20)  # ruch 5% > progu 0,2% i > 8σ
    c = KlineChecker("bybit", "BTC-USDT", cfg)
    price = 100.0
    for i in range(30):
        price *= 1.0001 if i % 2 else 0.9999
        assert kinds(c, k(i * M, f"{price:.6f}")) == []
    assert kinds(c, k(30 * M, f"{price * 1.05:.6f}")) == ["price_spike"]
    assert kinds(c, k(31 * M, f"{price * 1.05:.6f}")) == ["price_spike"]
    assert kinds(c, k(32 * M, f"{price * 1.05:.6f}")) == [
        "price_spike"
    ]  # trzeci z rzędu: nowy poziom
    assert kinds(c, k(33 * M, f"{price * 1.0501:.6f}")) == []


@settings(max_examples=100, deadline=None)
@given(
    st.lists(st.tuples(st.integers(0, 3), st.floats(-0.02, 0.02)), min_size=1, max_size=60),
    st.integers(1, 60),
)
def test_no_lookahead_prefix_gives_same_verdicts(steps: list[tuple[int, float]], cut: int) -> None:
    """Werdykt świecy zależy tylko od wcześniejszych: prefiks strumienia = te same werdykty."""
    klines: list[Kline] = []
    ts, price = 0, 100.0
    for skip, ret in steps:
        ts += (1 + skip) * M
        price *= math.exp(ret)
        klines.append(k(ts, f"{price:.8f}"))
    cfg = StreamDqConfig(min_window=5)

    def run(items: list[Kline]) -> list[tuple[bool, bool, tuple[str, ...]]]:
        c = KlineChecker("bybit", "BTC-USDT", cfg)
        return [(v.accept, v.flagged, tuple(e.kind for e in v.events)) for v in map(c.check, items)]

    full = run(klines)
    assert run(klines[:cut]) == full[:cut]


def test_freshness_includes_never_seen_and_market() -> None:
    f = FreshnessTracker()
    f.expect([("bybit", "SOL-USDT", "spot")], start_ms=0)
    f.seen("okx", "BTC-USDT", "spot", 1_000)
    f.seen("okx", "ETH-USDT", "spot", 20_000)
    f.seen("okx", "BTC-USDT", "spot", 500)  # starsza wiadomość nie cofa czasu
    f.seen("okx", "BTC-USDT", "perp", 31_000)  # likwidacja z kontraktu nie odświeża spot
    assert f.stale(31_001) == [("bybit", "SOL-USDT", "spot"), ("okx", "BTC-USDT", "spot")]
    assert f.is_fresh("okx", "ETH-USDT", "spot", 31_001)
    assert not f.is_fresh("bybit", "BTC-USDT", "spot", 0)


def test_stablecoin_tick_moves_are_not_spikes() -> None:
    """USDC-USDT: zwrot 0 w większości minut, ruch o jeden krok ceny nie jest skokiem."""
    c = KlineChecker("bybit", "USDC-USDT")
    flagged = 0
    for i in range(3_000):
        close = "1.0001" if (i // 100) % 2 else "1.0000"
        flagged += c.check(k(i * M, close)).flagged
    assert flagged == 0
    assert kinds(c, k(3_000 * M, "0.9900")) == ["price_spike"]  # depeg 1% w minutę: oznaczony


def test_spike_after_gap_scales_with_minutes() -> None:
    cfg = StreamDqConfig(min_window=20, min_abs_return=0.0)
    c = KlineChecker("bybit", "BTC-USDT", cfg)
    price = 100.0
    for i in range(40):
        price *= 1.001 if i % 2 else 0.999
        c.check(k(i * M, f"{price:.6f}"))
    # ruch 0,9% po 100 minutach dziury mieści się w √100 · 8σ (σ ≈ 0,1%), więc to nie skok
    verdict = c.check(k(140 * M, f"{price * 1.009:.6f}"))
    assert [e.kind for e in verdict.events] == ["gap_stream"]


# --- transport ---


class FakeWs:
    def __init__(self, script: list[str | type[TimeoutError] | None], sent: list[str]) -> None:
        self.script = script
        self.sent = sent

    async def send(self, text: str) -> None:
        self.sent.append(text)

    async def recv(self, timeout_s: float) -> str | None:
        await asyncio.sleep(0)
        if not self.script:
            return None
        item = self.script.pop(0)
        if item is TimeoutError:
            raise TimeoutError
        return item  # type: ignore[return-value]


def test_reconnect_resubscribes_pings_and_stamps_receive_time() -> None:
    sent: list[str] = []
    sessions: list[list[str | type[TimeoutError] | None]] = [
        ["a", TimeoutError, "b", None],  # wiadomość, cisza (ping), wiadomość, zamknięcie
        ["c", TimeoutError, TimeoutError, TimeoutError],  # cisza ponad max_idle: ponowne łączenie
        ["d"],
    ]
    clock = iter(range(0, 10**9, 10_000))
    got: list[tuple[str, int]] = []
    stop = asyncio.Event()
    connects: list[int] = []

    @asynccontextmanager
    async def connector(url: str) -> AsyncGenerator[FakeWs]:
        if not sessions:
            stop.set()
        yield FakeWs(sessions.pop(0) if sessions else [], sent)

    def on_message(raw: str, rx: int) -> None:
        got.append((raw, rx))

    async def no_sleep(_: float) -> None:
        return None

    conn = Connection("wss://x", ("SUB",), "PING", ping_interval_s=1, max_idle_s=25)
    stats = asyncio.run(
        run_connection(
            conn,
            on_message,
            stop,
            connector,
            on_connect=lambda: connects.append(1),
            clock_ms=lambda: next(clock),
            sleep=no_sleep,
            backoff=Backoff(base_s=0),
        )
    )
    assert [m for m, _ in got] == ["a", "b", "c", "d"]
    assert all(rx2 > rx1 for (_, rx1), (_, rx2) in itertools.pairwise(got))
    assert sent.count("SUB") == stats.connects == len(connects) >= 3
    assert "PING" in sent
    assert stats.idle_timeouts == 1


def test_backoff_grows_caps_and_resets() -> None:
    b = Backoff(base_s=1, max_s=8)
    delays = [b.next_delay() for _ in range(6)]
    assert all(0.5 * min(8, 2**i) <= d <= min(8, 2**i) for i, d in enumerate(delays))
    b.reset()
    assert b.next_delay() <= 1


# --- kaseta i ścieżka odtworzenia ---


def test_cassette_roundtrip_and_pipeline() -> None:
    okx_pub = "wss://ws.okx.com:443/ws/v5/public"
    okx_biz = "wss://ws.okx.com:443/ws/v5/business"
    bybit_spot = "wss://stream.bybit.com/v5/public/spot"

    def book(  # noqa: PLR0913, PLR0917
        action: str, bids: list[list[str]], asks: list[list[str]], seq: int, prev: int, ts: int
    ) -> str:
        return json.dumps(
            {
                "arg": {"channel": "books", "instId": "BTC-USDT"},
                "action": action,
                "data": [
                    {"bids": bids, "asks": asks, "ts": str(ts), "seqId": seq, "prevSeqId": prev}
                ],
            }
        )

    msgs = [
        Recorded(okx_pub, 1_000, book("snapshot", [["99", "1"]], [["101", "2"]], 1, -1, 900)),
        Recorded(okx_pub, 2_000, book("update", [["99.5", "3"]], [], 2, 1, 1_900)),
        Recorded(okx_pub, 61_500, book("update", [], [["100.5", "1"]], 3, 2, 61_000)),
        Recorded(okx_pub, 62_000, book("update", [], [], 9, 7, 61_900)),  # luka
        Recorded(
            okx_biz,
            62_100,
            json.dumps(
                {
                    "arg": {"channel": "trades-all", "instId": "BTC-USDT"},
                    "data": [{"tradeId": "1", "px": "100", "sz": "2", "side": "buy", "ts": "10"}],
                }
            ),
        ),
        Recorded(
            okx_biz,
            130_000,
            json.dumps(
                {
                    "arg": {"channel": "trades-all", "instId": "BTC-USDT"},
                    "data": [
                        {"tradeId": "2", "px": "101", "sz": "1", "side": "sell", "ts": "125000"}
                    ],
                }
            ),
        ),
        Recorded(
            bybit_spot,
            130_100,
            json.dumps(
                {
                    "topic": "kline.1.BTCUSDT",
                    "type": "snapshot",
                    "ts": 120_050,
                    "data": [
                        {
                            "start": 60_000,
                            "open": "1",
                            "close": "2",
                            "high": "2",
                            "low": "1",
                            "volume": "3",
                            "confirm": True,
                        }
                    ],
                }
            ),
        ),
    ]
    cassette = Cassette("2026-12-16T00:00:00+00:00", "test", ("BTC-USDT",), tuple(msgs))
    again = Cassette.loads(cassette.dumps())
    assert again == cassette
    pipe = Pipeline(Feed(symbols=("BTC-USDT",)))
    for m in again.messages:
        pipe.handle(m.url, m.raw, m.received_at_ms)
    out = pipe.out
    assert [(m.ts_ms, m.trades, m.buy_volume) for m in out.trade_minutes] == [(0, 1, Decimal(2))]
    # minuta 0: dwie próbki; minuta 60 s wydana przez `flush` (arkusz martwy po luce)
    assert [(b.ts_ms, b.samples) for b in out.book_minutes] == [(0, 2), (60_000, 1)]
    assert out.book_gaps[("okx", "BTC-USDT")] == 1
    assert [json.loads(t)["op"] for _, t in pipe.requests] == ["unsubscribe", "subscribe"]
    assert [(c.exchange, c.ts_ms) for c in out.candles] == [("bybit", 60_000)]
    assert out.latencies_ms
    assert min(out.latencies_ms) >= 0
    with pytest.raises(ValueError, match="pusta"):
        Cassette.loads("")


# --- wiersz poleceń ---


def test_cli_record_prints_gzip_base64_with_digest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:

    fake = Cassette("t", "n", ("BTC-USDT",), (Recorded("wss://x", 1, "{}"),))
    results = [
        RecordResult(fake, {"wss://x": 1, "wss://y": 3}, {}),
        RecordResult(fake, {"wss://x": 1, "wss://y": 0}, {"wss://y": "WSServerHandshakeError"}),
    ]

    async def fake_record(*_: object, **__: object) -> RecordResult:
        return results.pop(0)

    monkeypatch.setattr(cli, "record", fake_record)
    assert cli.main(["record", "--seconds", "1", "--pairs", "1", "--out", "-"]) == 0
    out = capsys.readouterr().out.splitlines()
    begin, end = out.index("---BEGIN-CASSETTE---"), out.index("---END-CASSETTE---")
    assert all(len(line) <= 76 for line in out[begin + 1 : end])
    packed = base64.b64decode("".join(out[begin + 1 : end]))
    assert hashlib.sha256(packed).hexdigest() in out[0]
    assert Cassette.loads(gzip.decompress(packed).decode()) == fake
    # adres bez żadnej wiadomości z danymi = kaseta niekompletna, kod ≠ 0
    assert cli.main(["record", "--seconds", "1", "--pairs", "1", "--out", "-"]) == 1
    for bad in (["--seconds", "700"], ["--pairs", "0"], ["--pairs", "21"]):
        with pytest.raises(SystemExit):
            cli.main(["record", *bad, "--out", "-"])


def test_gap_then_deltas_counts_one_gap_and_recovers() -> None:
    """Luka, 100 odrzuconych zmian, nowa migawka: jedna luka, jedna prośba, arkusz gotowy."""
    url = "wss://ws.okx.com:443/ws/v5/public"

    def book(action: str, seq: int, prev: int) -> str:
        return json.dumps(
            {
                "arg": {"channel": "books", "instId": "BTC-USDT"},
                "action": action,
                "data": [
                    {
                        "bids": [["99", "1"]],
                        "asks": [["101", "1"]],
                        "ts": str(seq),
                        "seqId": seq,
                        "prevSeqId": prev,
                    }
                ],
            }
        )

    pipe = Pipeline(Feed(symbols=("BTC-USDT",)))
    pipe.handle(url, book("snapshot", 1, -1), 1)
    pipe.handle(url, book("update", 5, 3), 2)  # luka
    for n in range(100):
        pipe.handle(url, book("update", 6 + n, 5 + n), 3 + n)
    pipe.handle(url, book("snapshot", 200, -1), 200)
    pipe.handle(url, book("update", 201, 200), 201)
    key = ("okx", "BTC-USDT")
    assert pipe.out.book_gaps[key] == 1
    assert pipe.out.book_dropped[key] == 100
    assert len(pipe.requests) == 2
    assert pipe.book_ready(*key)


def test_bad_message_and_exchange_error_do_not_stop_pipeline() -> None:
    url = "wss://ws.okx.com:443/ws/v5/business"
    pipe = Pipeline(Feed(symbols=("BTC-USDT",)), start_ms=0)
    pipe.handle(url, "nie json", 1)
    pipe.handle(url, json.dumps({"event": "error", "code": "60018", "msg": "brak instrumentu"}), 2)
    pipe.handle(
        url,
        json.dumps(
            {
                "arg": {"channel": "trades-all", "instId": "BTC-USDT"},
                "data": [{"tradeId": "1", "px": "1", "sz": "1", "side": "buy", "ts": "3"}],
            }
        ),
        3,
    )
    assert pipe.out.parse_errors[url] == 1
    assert len(pipe.out.exchange_errors) == 1
    assert ("okx", "USDC-USDT", "spot") in pipe.freshness.stale(40_000)


def test_handshake_error_reconnects_and_outbox_is_sent() -> None:
    sent: list[str] = []
    attempts: list[int] = []
    stop = asyncio.Event()
    outbox: asyncio.Queue[str] = asyncio.Queue()

    @asynccontextmanager
    async def connector(url: str) -> AsyncGenerator[FakeWs]:
        attempts.append(1)
        if len(attempts) == 1:
            info = aiohttp.RequestInfo(
                URL("wss://x"), "GET", CIMultiDictProxy(CIMultiDict[str]()), URL("wss://x")
            )
            raise aiohttp.WSServerHandshakeError(
                request_info=info, history=(), status=403, message="geo"
            )
        outbox.put_nowait("RESUB")
        stop.set() if len(attempts) >= 2 else None
        yield FakeWs(["x"], sent)

    async def no_sleep(_: float) -> None:
        return None

    stats = asyncio.run(
        run_connection(
            Connection("wss://x", ("SUB",), "PING"),
            lambda raw, rx: None,
            stop,
            connector,
            outbox=outbox,
            sleep=no_sleep,
            backoff=Backoff(base_s=0),
        )
    )
    assert stats.errors == 1
    assert len(attempts) == 2
    assert sent.count("SUB") == 1


FAULTS = ("gap", "dup", "zero", "negvol", "ohlc", "spike", "latency")


@st.composite
def faulty_series(draw: st.DrawFn) -> tuple[list[float], dict[int, tuple[str, float]]]:
    """Spokojny spacer ceny (kroki ≤ 0,01%) i błędy wstrzyknięte co najmniej 4 minuty od siebie,
    po 30 minutach rozbiegu okna skoków."""
    n = draw(st.integers(60, 120))
    steps = draw(st.lists(st.floats(-1e-4, 1e-4), min_size=n, max_size=n))
    prices = [100.0]
    for s in steps[1:]:
        prices.append(prices[-1] * (1 + s))
    positions = draw(st.lists(st.integers(30, n - 7), min_size=1, max_size=6, unique=True))
    chosen: list[int] = []
    for p in sorted(positions):
        if not chosen or p - chosen[-1] >= 8:
            chosen.append(p)
    faults: dict[int, tuple[str, float]] = {}
    for p in chosen:
        kind = draw(st.sampled_from(FAULTS))
        size = {
            "gap": float(draw(st.integers(1, 5))),
            "spike": draw(st.sampled_from([0.3, 0.5, 0.8, 1.2, 1.5, 3.0])),
            "latency": float(draw(st.integers(30_001, 600_000))),
        }.get(kind, 0.0)
        faults[p] = (kind, size)
    return prices, faults


@settings(max_examples=250, deadline=None, derandomize=True, database=None)
@given(faulty_series())
def test_dq_detects_every_injected_fault_without_false_alarms(
    case: tuple[list[float], dict[int, tuple[str, float]]],
) -> None:
    """G20a: kontrola jakości wykrywa 100% wstrzykniętych dziur, duplikatów, absurdalnych cen
    i opóźnień > 30 s (≥ 200 przypadków losowych), a czyste minuty nie dają zdarzeń."""
    prices, faults = case
    c = KlineChecker("bybit", "BTC-USDT", StreamDqConfig(min_window=20))
    skip_until = -1
    gap_start: int | None = None
    for i, price in enumerate(prices):
        ts = i * M
        if i < skip_until:
            continue
        close = f"{price:.6f}"
        kind, size = faults.get(i, ("", 0.0))
        if kind == "gap":
            skip_until = i + int(size)
            gap_start = ts
            continue
        if gap_start is not None:  # pierwsza świeca po dziurze
            verdict = c.check(k(ts, close))
            gaps = [e for e in verdict.events if e.kind == "gap_stream"]
            assert [(g.details["start_ms"], g.details["end_ms"]) for g in gaps] == [
                (str(gap_start), str(ts))
            ]
            gap_start = None
            continue
        pre = {
            "dup": (k((i - 1) * M, f"{price * 1.001:.6f}"), "duplicate"),
            "zero": (k(ts, "0"), "nonpositive_price"),
            "negvol": (k(ts, close, v="-1"), "negative_volume"),
            "ohlc": (
                k(ts, close, o=close, h=f"{price * 0.99:.6f}", lo=f"{price * 0.98:.6f}"),
                "ohlc_inconsistent",
            ),
        }.get(kind)
        if pre is not None:  # błędna wiadomość przed poprawną świecą tej samej minuty
            assert pre[1] in kinds(c, pre[0])
        if kind == "spike":
            assert "price_spike" in kinds(c, k(ts, f"{price * size:.6f}"))
            continue
        if kind == "latency":
            assert "latency" in kinds(c, k(ts, close, ex_ts=ts + M, rx=ts + M + int(size)))
            continue
        assert kinds(c, k(ts, close)) == [], (i, kind)  # czysta minuta: bez zdarzeń
