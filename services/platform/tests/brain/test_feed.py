"""Pobieranie danych na żywo: tylko zamknięte świece, bez cichych dziur, błąd nie psuje reszty."""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.brain._impl import feed
from goatcash.brain._impl.feed import FeedError, LiveFeed
from goatcash.brain._impl.live import HOUR_MS, MINUTE_MS, last_closed, opportunities

D = Decimal
DAY = 24 * HOUR_MS
NOW = 20_000 * DAY + 5 * HOUR_MS + 30 * MINUTE_MS + 2_000  # 2 s po pełnej minucie
SYMBOLS = ("BTC-USDT", "ETH-USDT")


def candle(ts: int, price: float = 100.0, confirm: str = "1") -> list[str]:
    return [str(ts), str(price), str(price + 1), str(price - 1), str(price), "9", "9", "9", confirm]


class Exchange:
    """Atrapa OKX i Bybit: świece z pełnych minut i godzin do chwili `now`."""

    def __init__(self) -> None:
        self.now = NOW
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.fail: set[str] = set()
        self.price = 100.0
        self.first = 0
        self.stable = "0.9998"
        self.status: list[dict[str, str]] = []

    def clock(self) -> int:
        return self.now

    async def fetch(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        self.calls.append((url, params))
        await asyncio.sleep(0)
        if url in self.fail or params.get("instId") in self.fail:
            raise TimeoutError("giełda milczy")
        if url == feed.BYBIT_TICKERS:
            rows = [{"symbol": "BTCUSDT", "turnover24h": "7000"}, {"symbol": "XUSDT"}]
            return {"retCode": 0, "result": {"list": rows}}
        return {"code": "0", "data": self._okx(url, params)}

    def _okx(self, url: str, params: dict[str, str]) -> list[Any]:
        if url == feed.OKX_INSTRUMENTS:
            return [instrument("BTC"), instrument("ETH")]
        if url == feed.OKX_TICKERS:
            return [{"instId": "BTC-USDT-SWAP", "volCcy24h": "50", "last": "100"}]
        if url == feed.OKX_TICKER:
            return [{"last": self.stable}]
        if url == feed.OKX_STATUS:
            return self.status
        if url == feed.OKX_FUNDING:
            return [
                {"fundingTime": str(NOW + 1), "fundingRate": "0.5"},  # jeszcze nieznana
                {"fundingTime": str(NOW - 5), "fundingRate": "0.0002", "realizedRate": "0.0003"},
                {"fundingTime": str(NOW - 9), "fundingRate": "0.0001", "realizedRate": ""},
            ]
        width = MINUTE_MS if params["bar"] == "1m" else HOUR_MS
        limit = int(params["limit"])
        assert limit <= (100 if url == feed.OKX_HISTORY else 300)  # limity OKX
        newest = self.now // width * width  # bieżąca świeca, jeszcze otwarta
        if url == feed.OKX_HISTORY:
            newest = min(newest, int(params["after"]) - width)
        times = [newest - i * width for i in range(limit)]
        return [
            candle(t, self.price, "1" if t + width <= self.now else "0")
            for t in times
            if t >= self.first
        ]


def instrument(coin: str, **change: Any) -> dict[str, Any]:
    return {
        "instId": f"{coin}-USDT-SWAP",
        "state": "live",
        "ctType": "linear",
        "ctVal": "0.01",
        "ctMult": "1",
        "ctValCcy": coin,
        "tickSz": "0.1",
        "lotSz": "0.1",
        "minSz": "0.5",
        "listTime": "1600000000000",
    } | change


def okx(*data: Any) -> dict[str, Any]:
    return {"code": "0", "data": list(data)}


def times(live: LiveFeed, symbol: str, hours: bool = False) -> list[int]:
    snap = live.snapshot()
    return (snap.hours if hours else snap.minutes)[symbol]["ts_ms"].to_list()


def test_first_refresh_loads_whole_windows_without_gaps() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    assert not live.ready()
    asyncio.run(live.refresh())
    assert live.ready()
    assert live.errors == 0
    for symbol in SYMBOLS:
        for hours, width, rows in (
            (False, MINUTE_MS, feed.KEEP["1m"]),
            (True, HOUR_MS, feed.KEEP["1H"]),
        ):
            last = last_closed(NOW, width)
            assert times(live, symbol, hours) == [last - i * width for i in reversed(range(rows))]
    snap = live.snapshot()
    assert snap.now_ms == NOW
    assert [i.symbol for i in snap.instruments] == list(SYMBOLS)
    assert snap.stable == (D("0.9998"), NOW)
    assert snap.turnover == {"BTC-USDT": (D(5000), D(7000)), "ETH-USDT": (None, None)}
    # stawka z przyszłości odpada, a przed rozliczoną idzie faktyczna
    assert snap.funding["BTC-USDT"].rows() == [(NOW - 9, 0.0001), (NOW - 5, 0.0003)]


def test_next_minute_asks_only_for_what_is_missing() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    ex.calls.clear()
    ex.now += MINUTE_MS
    ex.price = 200.0  # giełda „poprawia” także stare świece
    assert not live.ready()
    asyncio.run(live.refresh())
    assert live.ready()
    assert sorted((u, p.get("instId"), p.get("limit")) for u, p in ex.calls) == [
        (feed.OKX_CANDLES, "BTC-USDT-SWAP", "4"),
        (feed.OKX_CANDLES, "ETH-USDT-SWAP", "4"),
        (feed.OKX_TICKER, "USDC-USDT", None),
        (feed.OKX_STATUS, None, None),
    ]
    frame = live.snapshot().minutes["BTC-USDT"]
    assert frame.height == feed.KEEP["1m"]
    assert frame["close"][-2:].to_list() == [100.0, 200.0]  # stara świeca bez zmian
    assert frame["known_at_ms"][-2:].to_list() == [NOW, NOW + MINUTE_MS]
    ex.calls.clear()
    asyncio.run(live.refresh())  # ta sama minuta: świece już są
    assert [u for u, _ in ex.calls] == [feed.OKX_TICKER]


def status(**change: str) -> dict[str, str]:
    return {"state": "ongoing", "serviceType": "5", "env": "1", "title": "Przerwa"} | change


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([], False),
        ([status()], True),
        ([status(state="pre_open")], True),
        ([status(state="scheduled")], False),
        ([status(state="completed")], False),
        ([status(state="canceled")], False),
        ([status(env="2")], False),  # konto demo
        ([status(state="completed"), status()], True),
    ],
)
def test_outage_is_only_a_stop_of_normal_trading(
    rows: list[dict[str, str]], expected: bool
) -> None:
    assert feed.parse_outage(okx(*rows)) is expected


def test_every_service_but_five_stops_trading() -> None:
    services = [*map(str, range(12)), "99", "nowy"]
    stops = {s for s in services if feed.parse_outage(okx(status(serviceType=s)))}
    assert stops == {"1", "2", "3", "4", "5", "8", "9", "99", "nowy"}


def test_recorded_status_is_no_outage_and_garbage_is_an_error() -> None:
    folder = Path(__file__).resolve().parents[1] / "stream/fixtures"
    text = (folder / "okx-system-status-completed-20261219.json").read_text(encoding="utf-8")
    recorded = json.loads(text)
    assert feed.parse_outage(recorded) is False
    going = {r["title"]: feed.parse_outage(okx(r | {"state": "ongoing"})) for r in recorded["data"]}
    assert {t for t, stops in going.items() if stops} == {
        "Trading Server Migration - Phase 2",
        "Trading Server Migration (Overall)",
    }
    assert len(going) > 2  # reszta to kopiowanie transakcji
    broken: dict[str, Any] = {"code": "50001", "data": []}
    for bad in (okx("x"), okx({"state": "ongoing"}), broken):
        with pytest.raises(feed.FeedError):
            feed.parse_outage(bad)


def test_status_is_asked_once_a_minute_and_an_error_keeps_the_last_answer() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    ex.status = [status()]
    asyncio.run(live.refresh())
    ex.now += 3_000  # ponowienie w tej samej minucie: limit giełdy to jedno pytanie na 5 s
    asyncio.run(live.refresh())
    assert [u for u, _ in ex.calls].count(feed.OKX_STATUS) == 1
    ex.fail = {feed.OKX_STATUS}
    ex.now += MINUTE_MS
    asyncio.run(live.refresh())
    assert live.snapshot().outage == (True, NOW)


@pytest.mark.parametrize("minutes", [3, 298, 299, 300, 450, 5_000])
def test_break_is_filled_without_a_hole(minutes: int) -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    ex.now += minutes * MINUTE_MS
    ex.calls.clear()
    asyncio.run(live.refresh())
    assert live.errors == 0
    pages = sum(
        u == feed.OKX_HISTORY and p["bar"] == "1m" and p["instId"].startswith("BTC")
        for u, p in ex.calls
    )
    needed = 0 if minutes < 300 else min(minutes, feed.KEEP["1m"])
    assert pages == -(-needed // 100)
    got = times(live, "BTC-USDT")
    assert got[-1] == last_closed(ex.now, MINUTE_MS)
    assert len(got) == feed.KEEP["1m"]
    assert {b - a for a, b in pairwise(got)} == {MINUTE_MS}


def test_slow_data_is_refreshed_at_its_own_pace() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    counts: list[tuple[int, int]] = []
    for _ in range(10):
        ex.calls.clear()
        ex.now += MINUTE_MS
        asyncio.run(live.refresh())
        urls = [u for u, _ in ex.calls]
        counts.append((urls.count(feed.BYBIT_TICKERS), urls.count(feed.OKX_FUNDING)))
        assert feed.OKX_INSTRUMENTS not in urls
    assert [i for i, (t, _) in enumerate(counts, 1) if t] == [5, 10]
    assert [i for i, (_, f) in enumerate(counts, 1) if f] == [10]


def test_funding_is_asked_again_right_after_a_settlement() -> None:
    """Rozliczenie o pełnej godzinie: stawka ma być, zanim zamknie się minuta rozliczenia."""
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    ex.now = NOW + 25 * MINUTE_MS
    asyncio.run(live.refresh())
    asked: list[int] = []
    for _ in range(9):
        ex.calls.clear()
        ex.now += MINUTE_MS
        asyncio.run(live.refresh())
        if feed.OKX_FUNDING in [u for u, _ in ex.calls]:
            asked.append(ex.now // MINUTE_MS % 60)
    assert asked == [1]


def test_late_funding_is_asked_every_minute_until_it_comes() -> None:
    """Recenzja U1: między :01 a :11 nikt nie pytał o stawkę podaną z opóźnieniem."""
    ex = Exchange()
    hour = (NOW // HOUR_MS + 1) * HOUR_MS
    known = [hour - 8 * HOUR_MS, hour - 16 * HOUR_MS]

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        body = await ex.fetch(url, params)
        if url != feed.OKX_FUNDING:
            return body
        rows = [{"fundingTime": str(t), "fundingRate": "0.01"} for t in known]
        return {"code": "0", "data": rows}

    live = LiveFeed(fetch, SYMBOLS, ex.clock)
    ex.now = hour - 5 * MINUTE_MS + 2_000
    asked: list[int] = []
    for _ in range(12):
        ex.calls.clear()
        asyncio.run(live.refresh())
        if feed.OKX_FUNDING in [u for u, _ in ex.calls]:
            asked.append((ex.now - hour) // MINUTE_MS)
        if ex.now > hour + 3 * MINUTE_MS and len(known) == 2:
            known.insert(0, hour)
        ex.now += MINUTE_MS
    assert asked == [-5, 0, 1, 2, 3, 4]


def test_hanging_pairs_do_not_starve_the_funding_of_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recenzja X4: pięć wiszących par zajmowało co minutę wszystkie miejsca."""
    monkeypatch.setattr(feed, "SLOW_BUDGET_S", 0.05)
    ex = Exchange()
    symbols = tuple(f"C{i}-USDT" for i in range(12))
    stuck = {f"C{i}-USDT-SWAP" for i in range(feed.PARALLEL)}

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        if url == feed.OKX_FUNDING and params["instId"] in stuck:
            await asyncio.sleep(3600)
        return await ex.fetch(url, params)

    live = LiveFeed(fetch, symbols, ex.clock)
    for _ in range(2):
        asyncio.run(live.refresh())
        ex.now += MINUTE_MS
    assert set(live.snapshot().funding) == set(symbols[feed.PARALLEL :])


def test_followed_pair_gets_minutes_and_funding_only() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, ("BTC-USDT",), ex.clock)
    live.follow({"ETH-USDT", "BTC-USDT"})
    asyncio.run(live.refresh())
    snap = live.snapshot()
    assert set(snap.minutes) == {"BTC-USDT", "ETH-USDT"}
    assert (set(snap.hours), set(snap.funding)) == ({"BTC-USDT"}, {"BTC-USDT", "ETH-USDT"})
    assert [i.symbol for i in snap.instruments] == ["BTC-USDT"]
    ex.fail = {"ETH-USDT-SWAP"}
    ex.now += MINUTE_MS
    asyncio.run(live.refresh())
    assert live.ready()  # zniknięty coin nie opóźnia decyzji


def test_one_silent_source_leaves_the_rest_working() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    ex.now += 5 * MINUTE_MS
    ex.fail = {"ETH-USDT-SWAP", feed.OKX_TICKER, feed.BYBIT_TICKERS}
    asyncio.run(live.refresh())
    assert live.errors == 3
    assert not live.ready()
    snap = live.snapshot()
    assert times(live, "BTC-USDT")[-1] == last_closed(ex.now, MINUTE_MS)
    assert times(live, "ETH-USDT")[-1] == last_closed(NOW, MINUTE_MS)
    assert snap.stable == (D("0.9998"), NOW)  # stara chwila: strażnik widzi wiek
    ex.fail = set()
    ex.now += MINUTE_MS
    asyncio.run(live.refresh())  # nieudane pobranie obrotu powtarza się od razu
    assert live.ready()
    assert feed.BYBIT_TICKERS in [u for u, _ in ex.calls[-8:]]


def test_history_page_without_progress_is_an_error() -> None:
    ex = Exchange()

    async def stuck(url: str, params: dict[str, str]) -> dict[str, Any]:
        if url == feed.OKX_HISTORY and params["bar"] == "1m":
            assert sum(p is params for _, p in ex.calls) == 0
            ex.calls.append((url, params))
            return okx(candle(last_closed(NOW, MINUTE_MS)))
        return await ex.fetch(url, params)

    live = LiveFeed(stuck, ("BTC-USDT",), ex.clock)
    asyncio.run(live.refresh())
    assert times(live, "BTC-USDT") == []
    assert live.errors == 1


def test_first_version_of_a_candle_stays() -> None:
    first = feed.parse_candles(okx(candle(TS, 100.0)), MINUTE_MS, NOW)
    later = feed.parse_candles(okx(candle(TS, 200.0)), MINUTE_MS, NOW + 5)
    empty = pl.DataFrame(schema=feed.CANDLE_SCHEMA)
    frame = feed.append_new(feed.append_new(empty, first, 10), later, 10)
    assert frame.rows() == [(TS, 100.0, 101.0, 99.0, 100.0, NOW)]


def test_interrupted_history_is_not_saved_with_a_hole() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, ("BTC-USDT",), ex.clock)
    seen = 0
    real = ex.fetch

    async def flaky(url: str, params: dict[str, str]) -> dict[str, Any]:
        nonlocal seen
        if url == feed.OKX_HISTORY and params["bar"] == "1m":
            seen += 1
            if seen == 4:
                raise TimeoutError
        return await real(url, params)

    live = LiveFeed(flaky, ("BTC-USDT",), ex.clock)
    asyncio.run(live.refresh())
    assert times(live, "BTC-USDT") == []
    asyncio.run(live.refresh())
    assert len(times(live, "BTC-USDT")) == feed.KEEP["1m"]


def test_young_pair_gets_as_much_history_as_exists() -> None:
    ex = Exchange()
    ex.first = last_closed(NOW, MINUTE_MS) - 250 * MINUTE_MS
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    assert len(times(live, "BTC-USDT")) == 251
    assert live.errors == 0


def test_cancel_stops_the_refresh() -> None:
    async def hang(_url: str, _params: dict[str, str]) -> dict[str, Any]:
        await asyncio.sleep(3_600)
        return {}

    async def run() -> None:
        live = LiveFeed(hang, SYMBOLS, lambda: NOW)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(live.refresh(), 0.01)
        assert live.errors == 0

    asyncio.run(run())


# --- parsowanie ---------------------------------------------------------------------------

TS = last_closed(NOW, MINUTE_MS)


def test_open_candle_is_skipped_and_order_is_from_the_oldest() -> None:
    body = okx(candle(TS + MINUTE_MS, confirm="0"), candle(TS), candle(TS - MINUTE_MS))
    rows = feed.parse_candles(body, MINUTE_MS, NOW)
    assert [r[0] for r in rows] == [TS - MINUTE_MS, TS]
    assert rows[-1] == (TS, 100.0, 101.0, 99.0, 100.0, NOW)


def _candle(**change: str) -> list[str]:
    row = candle(TS)
    for name, value in change.items():
        row[{"ts": 0, "o": 1, "h": 2, "low": 3, "c": 4}[name]] = value
    return row


@pytest.mark.parametrize(
    "row",
    [
        _candle(ts=str(TS + 1)),
        _candle(h="99.5"),
        _candle(low="100.5"),
        _candle(low="0"),
        _candle(low="-1"),
        _candle(h="inf"),
        _candle(c="nan"),
        _candle(h="nan"),
        _candle(low="nan"),
        _candle(o="x"),
        candle(TS)[:8],
        candle(TS + MINUTE_MS),  # „zamknięta” świeca, która jeszcze trwa
        None,
    ],
)
def test_impossible_candle_refuses_the_whole_answer(row: Any) -> None:
    with pytest.raises(FeedError):
        feed.parse_candles(okx(row, candle(TS - MINUTE_MS)), MINUTE_MS, NOW)


@pytest.mark.parametrize(
    "body",
    [{}, {"code": "50011", "msg": "Too Many Requests"}, {"code": "0"}, {"code": "0", "data": {}}],
)
def test_error_answer_is_an_error(body: dict[str, Any]) -> None:
    with pytest.raises(FeedError):
        feed.parse_candles(body, MINUTE_MS, NOW)
    with pytest.raises(FeedError):
        feed.parse_bybit_turnover({"retCode": 10006} | body, SYMBOLS)


def test_instrument_sizes_are_in_coins() -> None:
    body = okx(instrument("ETH", ctMult="2"), instrument("BTC"), instrument("DOGE"))
    btc, eth = feed.parse_instruments(body, SYMBOLS)
    assert (btc.symbol, btc.price_step, btc.lot_step, btc.min_lot) == (
        "BTC-USDT",
        D("0.1"),
        D("0.001"),
        D("0.005"),
    )
    assert (eth.lot_step, eth.min_lot) == (D("0.002"), D("0.010"))
    assert (btc.exchange, btc.market, btc.listed_ms) == ("okx", "perp", 1_600_000_000_000)


def test_suspended_inverse_or_unknown_contracts_are_left_out() -> None:
    body = okx(instrument("BTC", state="suspend"), instrument("ETH", ctType="inverse"))
    assert feed.parse_instruments(body, SYMBOLS) == []
    (young,) = feed.parse_instruments(okx(instrument("BTC", listTime="")), SYMBOLS)
    assert young.listed_ms is None


@pytest.mark.parametrize(
    "change",
    [
        {"ctVal": "0"},
        {"tickSz": ""},
        {"lotSz": "NaN"},
        {"minSz": "-1"},
        {"ctValCcy": "USDT"},
        {"listTime": "x"},
    ],
)
def test_wrong_contract_size_is_refused(change: dict[str, str]) -> None:
    with pytest.raises(FeedError):
        feed.parse_instruments(okx(instrument("BTC", **change)), SYMBOLS)


@pytest.mark.parametrize("bad", ["", "nan", "-1", "x", None])
def test_missing_turnover_is_missing_not_zero(bad: str | None) -> None:
    row = {"instId": "BTC-USDT-SWAP", "volCcy24h": bad, "last": "100"}
    assert feed.parse_okx_turnover(okx(row)) == {}
    body = {"retCode": 0, "result": {"list": [{"symbol": "BTCUSDT", "turnover24h": bad}]}}
    assert feed.parse_bybit_turnover(body, SYMBOLS) == {}


def test_wrong_funding_is_refused() -> None:
    for row in ({"fundingTime": "1"}, {"fundingTime": "x", "fundingRate": "0"}, None):
        with pytest.raises(FeedError):
            feed.parse_funding(okx(row))


# --- stare i dziurawe dane (recenzja R1, R5, R6) ------------------------------------------


def test_only_the_last_candle_of_a_page_is_new() -> None:
    """R1: cała strona historii przychodzi naraz, ale tylko ostatnia świeca to okazja na teraz."""
    rng = np.random.default_rng(3)
    walk = 100 * np.exp(np.cumsum(rng.standard_t(3, 200_000) * 0.002))

    class Moving(Exchange):
        def _okx(self, url: str, params: dict[str, str]) -> list[Any]:
            rows = super()._okx(url, params)
            if url not in {feed.OKX_CANDLES, feed.OKX_HISTORY}:
                return rows
            out: list[Any] = []
            for r in rows:
                i = (int(r[0]) - NOW) // MINUTE_MS + 150_000
                o, c = float(walk[i - 1]), float(walk[i])
                high, low = max(o, c) * 1.0005, min(o, c) * 0.9995
                out.append([r[0], str(o), str(high), str(low), str(c), "9", "9", "9", r[8]])
            return out

    seen = 0
    for start in range(40):
        ex = Moving()
        ex.now = NOW + start * 7 * MINUTE_MS
        live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
        for pause in (0, 4 * MINUTE_MS):  # start procesu, potem przerwa 4 min
            ex.now += pause
            asyncio.run(live.refresh())
            snap = live.snapshot()
            for o in opportunities(snap)[0]:
                width = MINUTE_MS if o.horizon == "1m" else HOUR_MS
                assert o.decided_ms == last_closed(snap.now_ms, width) + width
                seen += 1
    assert seen > 0


def test_data_that_cannot_be_refreshed_becomes_unknown() -> None:
    """R5: obrót, instrumenty i funding sprzed awarii nie mogą udawać aktualnych."""
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    ex.fail = {feed.OKX_TICKERS, feed.OKX_INSTRUMENTS, feed.OKX_FUNDING}
    ex.now += 15 * MINUTE_MS
    asyncio.run(live.refresh())
    assert live.snapshot().turnover
    ex.now += MINUTE_MS
    asyncio.run(live.refresh())
    assert not live.snapshot().turnover
    assert live.snapshot().instruments
    ex.now += 3 * HOUR_MS
    assert live.snapshot().instruments == ()
    ex.fail = set()
    asyncio.run(live.refresh())
    snap = live.snapshot()
    assert (len(snap.instruments), len(snap.turnover)) == (2, 2)


def test_instruments_are_checked_every_hour_and_failed_funding_at_once() -> None:
    ex = Exchange()
    live = LiveFeed(ex.fetch, SYMBOLS, ex.clock)
    ex.fail = {feed.OKX_FUNDING}
    asyncio.run(live.refresh())
    ex.calls.clear()
    ex.fail = set()
    ex.now += MINUTE_MS
    asyncio.run(live.refresh())
    assert [u for u, _ in ex.calls].count(feed.OKX_FUNDING) == 2
    assert feed.OKX_INSTRUMENTS not in [u for u, _ in ex.calls]
    ex.now += HOUR_MS
    asyncio.run(live.refresh())
    assert feed.OKX_INSTRUMENTS in [u for u, _ in ex.calls]


def test_hours_around_a_hole_stay_for_the_regime() -> None:
    """Jedna brakująca godzina nie może odebrać mózgowi trzech tygodni historii."""
    ex = Exchange()
    lost = last_closed(NOW, HOUR_MS) - 50 * HOUR_MS

    async def holey(url: str, params: dict[str, str]) -> dict[str, Any]:
        body = await ex.fetch(url, params)
        if params.get("bar") == "1H":
            body["data"] = [r for r in body["data"] if int(r[0]) != lost]
        return body

    live = LiveFeed(holey, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    got = times(live, "BTC-USDT", hours=True)
    assert len(got) == feed.KEEP["1H"]
    assert lost not in got
    # nowa godzina przed kolejną próbą całego okna: dopisana, okno zostaje
    ex.now += 30 * MINUTE_MS
    asyncio.run(live.refresh())
    now = times(live, "BTC-USDT", hours=True)
    assert now == [*got[1:], got[-1] + HOUR_MS]


def test_hole_in_the_candles_is_repaired_or_cut_off() -> None:
    """R6: skaner liczy okna po wierszach, więc nie dostaje świec z dziurą."""
    ex = Exchange()
    skipped: set[int] = set()

    async def holey(url: str, params: dict[str, str]) -> dict[str, Any]:
        body = await ex.fetch(url, params)
        if params.get("bar") == "1m" and params["instId"] == "BTC-USDT-SWAP":
            body["data"] = [r for r in body["data"] if int(r[0]) not in skipped]
        return body

    live = LiveFeed(holey, SYMBOLS, ex.clock)
    asyncio.run(live.refresh())
    lost = last_closed(NOW, MINUTE_MS) + 2 * MINUTE_MS
    skipped.add(lost)
    ex.now += 3 * MINUTE_MS
    asyncio.run(live.refresh())
    assert live.snapshot().minutes["BTC-USDT"].height == 0  # całe okno od nowa
    assert not live.ready()
    asyncio.run(live.refresh())  # giełda nadal nie zna tej świecy
    assert times(live, "BTC-USDT") == [lost + MINUTE_MS]
    assert live.snapshot().minutes["ETH-USDT"].height == feed.KEEP["1m"]
    skipped.clear()
    ex.now += MINUTE_MS
    asyncio.run(live.refresh())
    got = times(live, "BTC-USDT")
    assert {b - a for a, b in pairwise(got)} == {MINUTE_MS}
    assert len(got) < 5
    ex.now += HOUR_MS  # po godzinie pełne okno, bo giełda już zna brakującą świecę
    asyncio.run(live.refresh())
    assert live.snapshot().minutes["BTC-USDT"].height == feed.KEEP["1m"]
    ex.calls.clear()
    asyncio.run(live.refresh())
    assert feed.OKX_HISTORY not in [u for u, _ in ex.calls]
