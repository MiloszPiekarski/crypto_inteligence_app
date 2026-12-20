"""Historia świec 1 min z REST do Parquet (krok M1, PR b1, decyzja M32; bramka G20a).

Atrapy giełd odtwarzają semantykę stronicowania z dokumentacji: OKX `history-candles`
(`after` = rekordy starsze, od najnowszego, do 100, `confirm`), Bybit `kline` (`start` i `end`
włącznie, od najnowszego, do 1000). Wynik porównujemy z niezależnie policzonym zbiorem minut.
"""

from __future__ import annotations

import asyncio
import bisect
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.stream import __main__ as cli
from goatcash.stream._impl.archive import DiskUsage
from goatcash.stream._impl.history import (
    BYBIT_KLINE_URL,
    OKX_HISTORY_URL,
    OKX_INSTRUMENTS_URL,
    History,
    HistoryError,
    HistoryStats,
    Pacer,
    Series,
    fetch_bybit_month,
    fetch_okx_month,
    http_fetch,
    keep_history,
    month_start,
    months_desc,
    okx_futures,
    read_months,
    save_manifest,
)

MIN = 60_000
T0 = month_start(2020, 1)


def price(ts: int) -> float:
    return 100 + (ts // MIN) % 97 / 10


class FakeExchanges:
    """Dane: instrument → posortowane czasy otwarcia świec."""

    def __init__(self, okx: dict[str, list[int]], bybit: dict[str, list[int]], now: int) -> None:
        self.okx = okx
        self.bybit = bybit
        self.now = now
        self.calls: list[tuple[str, dict[str, str]]] = []

    async def fetch(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        self.calls.append((url, params))
        await asyncio.sleep(0)
        if url == OKX_HISTORY_URL:
            return self._okx(params)
        if url == OKX_INSTRUMENTS_URL:
            assert params == {"instType": "FUTURES"}
            data = [
                {"instId": i, "instFamily": i.rsplit("-", 1)[0]}
                for i in self.okx
                if i[-6:].isdigit()
            ]
            data.append({"instId": "BTC-USD_UM_XPERP-310912", "instFamily": "BTC-USD_UM_XPERP"})
            return {"code": "0", "data": data}
        assert url == BYBIT_KLINE_URL
        return self._bybit(params)

    def _okx(self, p: dict[str, str]) -> dict[str, Any]:
        times = self.okx.get(p["instId"])
        if times is None:
            return {"code": "51001", "msg": "Instrument ID does not exist", "data": []}
        hi = bisect.bisect_left(times, int(p["after"]))
        chosen = times[max(0, hi - int(p["limit"])) : hi][::-1]
        data = [
            [
                str(t),
                str(price(t)),
                str(price(t) + 1),
                str(price(t) - 1),
                str(price(t)),
                "7",  # vol: spot = baza, SWAP = kontrakty
                "3",  # volCcy: baza
                "300",
                "1" if t + MIN <= self.now else "0",
            ]
            for t in chosen
            if t <= self.now
        ]
        return {"code": "0", "msg": "", "data": data}

    def _bybit(self, p: dict[str, str]) -> dict[str, Any]:
        key = f"{p['category']}:{p['symbol']}"
        times = self.bybit.get(key)
        if times is None:
            return {"retCode": 10001, "retMsg": "params error: symbol invalid", "result": {}}
        lo = bisect.bisect_left(times, int(p["start"]))
        hi = bisect.bisect_right(times, int(p["end"]))
        chosen = times[lo:hi][-int(p["limit"]) :][::-1]
        rows = [
            [str(t), str(price(t)), str(price(t) + 1), str(price(t) - 1), str(price(t)), "5", "50"]
            for t in chosen
            if t <= self.now
        ]
        return {"retCode": 0, "retMsg": "OK", "result": {"list": rows}}


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


@st.composite
def minute_sets(draw: st.DrawFn) -> tuple[list[int], int, int, int]:
    span = draw(st.integers(1, 2500))
    present = draw(st.lists(st.integers(0, span + 200), unique=True, max_size=2700))
    start = T0 + draw(st.integers(0, 100)) * MIN
    times = sorted(T0 + m * MIN for m in present)
    end = start + span * MIN
    closed_before = start + draw(st.integers(-5, span + 5)) * MIN + draw(st.integers(0, MIN - 1))
    return times, start, end, closed_before


def expected(times: list[int], start: int, end: int, closed_before: int) -> list[int]:
    return [t for t in times if start <= t < end and t + MIN <= closed_before]


@settings(max_examples=60, deadline=None)
@given(minute_sets())
def test_okx_and_bybit_pages_return_exactly_the_closed_minutes(
    case: tuple[list[int], int, int, int],
) -> None:
    times, start, end, closed_before = case
    fake = FakeExchanges({"BTC-USDT": times}, {"spot:BTCUSDT": times}, now=closed_before)
    okx = asyncio.run(
        fetch_okx_month(fake.fetch, Series("okx", "spot", "BTC-USDT"), start, end, closed_before)
    )
    bybit = asyncio.run(
        fetch_bybit_month(
            fake.fetch, Series("bybit", "spot", "BTC-USDT"), start, end, closed_before
        )
    )
    want = expected(times, start, end, closed_before)
    assert [r[0] for r in okx] == want
    assert [r[0] for r in bybit] == want
    assert all(r[1] == price(r[0]) for r in okx + bybit)


def test_okx_perp_base_volume_is_volccy_not_contracts() -> None:
    fake = FakeExchanges({"BTC-USDT-SWAP": [T0], "BTC-USDT": [T0]}, {}, now=T0 + 10 * MIN)
    perp = asyncio.run(
        fetch_okx_month(fake.fetch, Series("okx", "perp", "BTC-USDT"), T0, T0 + MIN, T0 + 9 * MIN)
    )
    spot = asyncio.run(
        fetch_okx_month(fake.fetch, Series("okx", "spot", "BTC-USDT"), T0, T0 + MIN, T0 + 9 * MIN)
    )
    assert (perp[0][5], spot[0][5], perp[0][6]) == (3.0, 7.0, 300.0)


def test_months_desc_covers_each_month_once() -> None:
    now = month_start(2020, 3) + 5 * 86_400_000
    months = list(months_desc((2019, 11), now))
    assert [m for m, _, _ in months] == ["2020-03", "2020-02", "2020-01", "2019-12", "2019-11"]
    assert all(e == s2 for (_, _, e), (_, s2, _) in zip(months[1:], months, strict=False))


def run_pass(history: History, fake: FakeExchanges, series: list[Series]) -> None:
    fetchers = {"okx": fake.fetch, "bybit": fake.fetch}
    asyncio.run(history.run_pass(fetchers, series, lambda: fake.now))


def test_pass_writes_months_manifest_listing_and_resumes(tmp_path: Path) -> None:
    now = month_start(2020, 3) + 2 * 86_400_000 + 30_000  # 3 marca, 00:00:30
    spot_listed = T0 + 9 * 86_400_000
    perp_listed = month_start(2020, 2) + 4 * 86_400_000
    later = now + 2 * 3600_000  # atrapa zna też przyszłe minuty, oddaje tylko do `now`
    spot = [t for t in range(spot_listed, later, MIN) if t != spot_listed + 500 * MIN]  # 1 luka
    perp = list(range(perp_listed, later, MIN))
    fake = FakeExchanges({"BTC-USDT": spot, "BTC-USDT-SWAP": perp}, {"spot:BTCUSDT": spot}, now=now)
    series = [
        Series("okx", "spot", "BTC-USDT"),
        Series("okx", "perp", "BTC-USDT"),
        Series("bybit", "spot", "BTC-USDT"),
        Series("bybit", "perp", "BTC-USDT"),  # nieznana para w atrapie
    ]
    history = History(tmp_path, since=(2019, 8), disk_usage=plenty)
    run_pass(history, fake, series)

    closed = now - 2 * MIN
    for item, times in ((series[0], spot), (series[1], perp), (series[2], spot)):
        frame = read_months(item.directory(tmp_path))
        assert frame["ts_ms"].to_list() == [t for t in times if t + MIN <= closed]
        assert frame["fetched_at_ms"].unique().to_list() == [now]
    assert history.stats.unknown == {"bybit:perp:BTC-USDT"}

    okx_spot = json.loads((series[0].directory(tmp_path) / "manifest.json").read_text())
    jan = okx_spot["months"]["2020-01"]
    assert jan["complete"] is True
    assert jan["missing_minutes"] == 1
    assert jan["starts_after_month_start"] is True
    assert okx_spot["months"]["2020-03"]["complete"] is False
    # pusty miesiąc z jednego przebiegu nie jest jeszcze „przed notowaniem” (chwilowo pusta
    # odpowiedź zatrzymała historię OKX na 2023, audyt 19.12.2026): ponowne pytanie
    assert "listed_after" not in okx_spot
    assert okx_spot["months"]["2019-12"] == okx_spot["months"]["2019-12"] | {
        "rows": 0,
        "complete": False,
        "empty_checks": 1,
    }
    # drugi przebieg potwierdza: trzy puste miesiące z rzędu przed styczniem = notowanie od
    # stycznia, starszych już nie pytamy
    fake.now = now + 3600_000
    run_pass(history, fake, series)
    okx_spot = json.loads((series[0].directory(tmp_path) / "manifest.json").read_text())
    assert okx_spot["listed_after"] == "2019-10"
    assert okx_spot["months"]["2019-12"]["complete"] is True
    perp_manifest = json.loads((series[1].directory(tmp_path) / "manifest.json").read_text())
    assert perp_manifest["listed_after"] == "2019-11"
    fake.now = now

    # trzeci przebieg: zamknięte miesiące bez zapytań, bieżący odświeżony
    fake.calls.clear()
    fake.now = now + 2 * 3600_000
    run_pass(history, fake, series)
    months_asked = {(u, p.get("instId", p.get("symbol"))) for u, p in fake.calls}
    assert months_asked  # bieżący miesiąc
    okx_after = [int(p["after"]) for u, p in fake.calls if u == OKX_HISTORY_URL]
    assert min(okx_after) >= month_start(2020, 3)
    frame = read_months(series[0].directory(tmp_path))
    # ostatnia świeca zamknięta przed marginesem 2 min (koniec świecy <= now - 2 min)
    assert frame["ts_ms"].max() == (fake.now - 2 * MIN) // MIN * MIN - MIN


def test_disk_guard_skips_writes(tmp_path: Path) -> None:
    now = T0 + 3 * 86_400_000
    fake = FakeExchanges({"BTC-USDT": list(range(T0, now, MIN))}, {}, now=now)
    history = History(tmp_path, since=(2020, 1), disk_usage=lambda _: DiskUsage(100, 95, 5))
    run_pass(history, fake, [Series("okx", "spot", "BTC-USDT")])
    assert history.stats.skipped_disk == 1
    assert fake.calls == []
    assert not list(tmp_path.rglob("*.parquet"))


def test_exchange_errors_are_isolated_and_stop_after_limit(tmp_path: Path) -> None:
    now = month_start(2020, 3) + 86_400_000
    good = list(range(T0, now, MIN))
    fake = FakeExchanges({"BTC-USDT": good}, {}, now=now)

    async def blocked(_url: str, _params: dict[str, str]) -> dict[str, Any]:
        raise HistoryError("HTTP 403 kraj zablokowany")

    calls = {"n": 0}

    async def counting(url: str, params: dict[str, str]) -> dict[str, Any]:
        calls["n"] += 1
        return await blocked(url, params)

    history = History(tmp_path, since=(2010, 1), disk_usage=plenty, max_consecutive_errors=5)
    asyncio.run(
        history.run_pass(
            {"okx": fake.fetch, "bybit": counting},
            [Series("okx", "spot", "BTC-USDT"), Series("bybit", "spot", "BTC-USDT")],
            lambda: now,
        )
    )
    assert calls["n"] == 5  # Bybit przerwany po 5 błędach z rzędu
    assert history.stats.errors == 5
    assert read_months(Series("okx", "spot", "BTC-USDT").directory(tmp_path)).height > 0


def test_bad_row_format_is_a_history_error(tmp_path: Path) -> None:
    async def broken(_url: str, _params: dict[str, str]) -> dict[str, Any]:
        return {"code": "0", "data": [["nie-liczba", "1"]]}

    history = History(tmp_path, since=(2020, 1), disk_usage=plenty)
    with pytest.raises(HistoryError):
        asyncio.run(
            history.update_series_month(
                broken, Series("okx", "spot", "BTC-USDT"), "2020-01", T0, T0 + MIN, T0 + 9 * MIN
            )
        )


class FakeResponse:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status = status
        self.body = body

    async def text(self) -> str:
        return str(self.body)

    async def json(self, content_type: str | None = None) -> dict[str, Any]:
        del content_type
        return self.body


class FakeSession:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses

    @asynccontextmanager
    async def get(self, url: str, params: dict[str, str]) -> AsyncGenerator[FakeResponse]:
        del url, params
        yield self.responses.pop(0)


def test_http_fetch_retries_429_and_5xx_but_not_403() -> None:
    slept: list[float] = []

    async def sleep(s: float) -> None:
        slept.append(s)

    stats = HistoryStats()
    ok: dict[str, Any] = {"code": "0", "data": []}
    session = FakeSession([FakeResponse(429, {}), FakeResponse(502, {}), FakeResponse(200, ok)])
    fetch = http_fetch(session, Pacer(1000.0), stats, sleep=sleep)
    assert asyncio.run(fetch("u", {})) == ok
    assert (stats.requests, slept) == (3, [1.0, 2.0])

    session = FakeSession([FakeResponse(403, {"error": "kraj"})])
    fetch = http_fetch(session, Pacer(1000.0), stats, sleep=sleep)
    with pytest.raises(HistoryError, match="403"):
        asyncio.run(fetch("u", {}))
    assert stats.requests == 4

    busy = {"retCode": 10006, "retMsg": "Too many visits"}
    session = FakeSession([FakeResponse(200, busy), FakeResponse(200, {"retCode": 0})])
    fetch = http_fetch(session, Pacer(1000.0), stats, sleep=sleep)
    assert asyncio.run(fetch("u", {})) == {"retCode": 0}


def test_pacer_limits_rate_and_calls_heartbeat() -> None:
    beats: list[int] = []

    async def main() -> float:
        pacer = Pacer(50.0, on_wait=lambda: beats.append(1))
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        for _ in range(11):
            await pacer.wait()
        return loop.time() - t0

    assert asyncio.run(main()) >= 0.19  # 10 odstępów po 20 ms
    assert len(beats) == 11


def test_cli_history_validates_since(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, bool]] = []
    roots: list[Path | None] = []

    def fake(
        _out: Path,
        _pairs: int | None,
        since: str,
        paused: bool,
        news_root: Path | None,
        _status_dir: Path | None,
    ) -> int:
        seen.append((since, paused))
        roots.append(news_root)
        return 0

    monkeypatch.setattr(cli, "run_history_from_args", fake)
    monkeypatch.setenv("GOATCASH_INGEST_PAUSED", "1")
    assert cli.main(["history", "--out", "/x", "--since", "2021-03"]) == 0
    assert seen == [("2021-03", True)]
    assert roots == [None]
    assert cli.main(["history", "--out", "/x", "--news-root", "/d"]) == 0
    assert roots[-1] == Path("/d")
    with pytest.raises(SystemExit):
        cli.main(["history", "--out", "/x", "--since", "2021-13"])


def test_series_of_a_month_are_fetched_in_parallel(tmp_path: Path) -> None:
    """Opóźnienie sieci nie może ograniczać tempa: 4 serie z odpowiedzią po 50 ms naraz."""
    now = T0 + 86_400_000 // 2
    times = list(range(T0, now, MIN))
    names = ["BTC-USDT", "ETH-USDT", "SOL-USDT", "XRP-USDT"]
    fake = FakeExchanges(dict.fromkeys(names, times), {}, now=now)
    active = {"now": 0, "max": 0}

    async def slow(url: str, params: dict[str, str]) -> dict[str, Any]:
        active["now"] += 1
        active["max"] = max(active["max"], active["now"])
        await asyncio.sleep(0.05)
        active["now"] -= 1
        return await fake.fetch(url, params)

    history = History(tmp_path, since=(2020, 1), disk_usage=plenty, parallel=4)
    asyncio.run(
        history.run_pass({"okx": slow}, [Series("okx", "spot", n) for n in names], lambda: now)
    )
    assert active["max"] == 4
    for name in names:
        frame = read_months(Series("okx", "spot", name).directory(tmp_path))
        assert frame.height == len([t for t in times if t + MIN <= now - 2 * MIN])


def test_dated_futures_are_discovered_and_fetched_first(tmp_path: Path) -> None:
    """Kontrakty z datą wygaśnięcia OKX (decyzja M34): wyszukiwane na początku przebiegu,
    świece od notowania (wcześniejsze puste miesiące kończą serię), wolumen bazy z volCcy."""
    now = month_start(2020, 3) + 86_400_000
    listed = month_start(2020, 2) + 3 * 86_400_000
    future = list(range(listed, now, MIN))
    spot = list(range(T0, now, MIN))
    fake = FakeExchanges({"BTC-USD-200327": future, "BTC-USDT": spot}, {}, now=now)
    found = asyncio.run(okx_futures(fake.fetch, ["BTC"]))
    assert found == [Series("okx", "future", "BTC-USD-200327")]
    assert found[0].instrument == "BTC-USD-200327"

    history = History(tmp_path, since=(2019, 10), disk_usage=plenty)
    stop = asyncio.Event()
    directory = Series("okx", "future", "BTC-USD-200327").directory(tmp_path)

    def has_listing() -> bool:
        manifest = directory / "manifest.json"
        return manifest.exists() and "listed_after" in json.loads(manifest.read_text())

    async def main() -> None:
        async def discover() -> list[Series]:
            return await okx_futures(fake.fetch, ["BTC"])

        task = asyncio.create_task(
            keep_history(
                history,
                [Series("okx", "spot", "BTC-USDT")],
                {"okx": fake.fetch},
                stop=stop,
                now_ms=lambda: now,
                heartbeat=tmp_path / "hb",
                cycle_s=0.05,
                discover=discover,
            )
        )
        # pusty miesiąc potwierdza dopiero drugi przebieg (reguła z audytu 19.12.2026)
        for _ in range(500):
            if history.stats.months_written >= 4 and has_listing():
                break
            await asyncio.sleep(0.01)
        stop.set()
        await task

    asyncio.run(main())
    frame = read_months(directory)
    assert frame["ts_ms"].to_list() == [t for t in future if t + MIN <= now - 2 * MIN]
    assert frame["volume_base"].unique().to_list() == [3.0]  # volCcy, nie kontrakty
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["listed_after"] == "2019-11"  # 01.2020, 12.2019 i 11.2019 puste


def test_bybit_rejects_dated_futures() -> None:
    fake = FakeExchanges({}, {}, now=T0)
    with pytest.raises(HistoryError):
        asyncio.run(fetch_bybit_month(fake.fetch, Series("bybit", "future", "X"), T0, T0 + MIN, T0))


def test_pass_logs_progress_after_each_month(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    now = month_start(2020, 2) + 86_400_000
    fake = FakeExchanges({"BTC-USDT": list(range(T0, now, MIN))}, {}, now=now)
    history = History(tmp_path, since=(2020, 1), disk_usage=plenty)
    with caplog.at_level("INFO", logger="goatcash.stream.history"):
        run_pass(history, fake, [Series("okx", "spot", "BTC-USDT")])
    progress = [
        json.loads(r.getMessage()) for r in caplog.records if "history_month" in r.getMessage()
    ]
    assert [p["month"] for p in progress] == ["2020-02", "2020-01"]
    assert progress[-1]["rows_written"] > progress[0]["rows_written"]


def test_current_month_refresh_fetches_only_new_minutes_and_keeps_old(tmp_path: Path) -> None:
    """Restart albo kolejny przebieg: bieżący miesiąc dociąga minuty po ostatniej zapisanej,
    a plik ma komplet (17.12.2026 każde wdrożenie pobierało cały miesiąc od nowa)."""
    now = month_start(2020, 1) + 3 * 86_400_000
    later = now + 2 * 3600_000
    times = list(range(T0, later + 3600_000, MIN))
    fake = FakeExchanges({"BTC-USDT": times}, {}, now=now)
    series = [Series("okx", "spot", "BTC-USDT")]
    history = History(tmp_path, since=(2020, 1), disk_usage=plenty)
    run_pass(history, fake, series)
    first_calls = len(fake.calls)
    fake.calls.clear()
    fake.now = later
    run_pass(history, fake, series)
    assert len(fake.calls) <= 3
    assert len(fake.calls) < first_calls / 10
    frame = read_months(series[0].directory(tmp_path))
    assert frame["ts_ms"].to_list() == [t for t in times if t + MIN <= later - 2 * MIN]
    assert frame["ts_ms"].n_unique() == frame.height


def test_dated_futures_get_their_own_pass_before_other_series(tmp_path: Path) -> None:
    now = month_start(2020, 3) + 86_400_000
    fake = FakeExchanges(
        {"BTC-USD-200327": list(range(T0, now, MIN)), "BTC-USDT": list(range(T0, now, MIN))},
        {},
        now=now,
    )
    history = History(tmp_path, since=(2020, 1), disk_usage=plenty)
    stop = asyncio.Event()

    async def main() -> None:
        async def discover() -> list[Series]:
            return await okx_futures(fake.fetch, ["BTC"])

        task = asyncio.create_task(
            keep_history(
                history,
                [Series("okx", "spot", "BTC-USDT")],
                {"okx": fake.fetch},
                stop=stop,
                now_ms=lambda: now,
                heartbeat=tmp_path / "hb",
                cycle_s=60,
                discover=discover,
            )
        )
        while history.stats.months_written < 6:
            await asyncio.sleep(0.01)
        stop.set()
        await task

    asyncio.run(main())
    ids = [p.get("instId") for _, p in fake.calls if "instId" in p]
    last_future = max(i for i, x in enumerate(ids) if x == "BTC-USD-200327")
    first_spot = min(i for i, x in enumerate(ids) if x == "BTC-USDT")
    assert last_future < first_spot  # cała historia kontraktu przed parami


def test_bybit_dated_futures_discovery_and_inverse_volume(tmp_path: Path) -> None:
    """Decyzja M37: kontrakty kwartalne Bybit (liniowe i odwrotne); w odwrotnych `volume`
    jest w USD, a `turnover` w monecie, więc wolumen bazy to `turnover`."""
    from goatcash.stream._impl.history import (  # noqa: PLC0415
        BYBIT_INSTRUMENTS_URL,
        bybit_futures,
        discover_futures,
    )

    listing = {
        "linear": [
            {"symbol": "BTCUSDT", "contractType": "LinearPerpetual", "baseCoin": "BTC"},
            {"symbol": "BTC-27MAR20", "contractType": "LinearFutures", "baseCoin": "BTC"},
            {"symbol": "DOGE-27MAR20", "contractType": "LinearFutures", "baseCoin": "DOGE"},
        ],
        "inverse": [
            {"symbol": "BTCUSD", "contractType": "InversePerpetual", "baseCoin": "BTC"},
            {"symbol": "BTCUSDH20", "contractType": "InverseFutures", "baseCoin": "BTC"},
        ],
    }
    now = T0 + 86_400_000
    times = list(range(T0, now, MIN))
    fake = FakeExchanges({}, {"linear:BTC-27MAR20": times, "inverse:BTCUSDH20": times}, now=now)

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        if url == BYBIT_INSTRUMENTS_URL:
            return {"retCode": 0, "result": {"list": listing[params["category"]]}}
        return await fake.fetch(url, params)

    found = asyncio.run(bybit_futures(fetch, ["BTC", "ETH"]))
    assert found == [
        Series("bybit", "future", "BTC-27MAR20", "linear"),
        Series("bybit", "future", "BTCUSDH20", "inverse"),
    ]
    assert found[0].instrument == "BTC-27MAR20"  # bez zamiany myślników jak dla par
    linear = asyncio.run(fetch_bybit_month(fetch, found[0], T0, T0 + 2 * MIN, now))
    inverse = asyncio.run(fetch_bybit_month(fetch, found[1], T0, T0 + 2 * MIN, now))
    assert (linear[0][5], linear[0][6]) == (5.0, 50.0)  # volume = baza, turnover = kwota
    assert (inverse[0][5], inverse[0][6]) == (50.0, 5.0)  # odwrotnie

    async def blocked(_url: str, _params: dict[str, str]) -> dict[str, Any]:
        raise HistoryError("HTTP 403")

    async def okx_listing(url: str, params: dict[str, str]) -> dict[str, Any]:
        return {"code": "0", "data": [{"instId": "BTC-USD-200327", "instFamily": "BTC-USD"}]}

    both = asyncio.run(discover_futures({"okx": okx_listing, "bybit": blocked}, ["BTC"]))
    assert both == [Series("okx", "future", "BTC-USD-200327")]  # Bybit zablokowany, OKX jest


def test_momentarily_empty_month_does_not_stop_older_history(tmp_path: Path) -> None:
    """Audyt 19.12.2026: jedna chwilowo pusta odpowiedź OKX zatrzymała historię wszystkich serii
    OKX na 2023. Pusty miesiąc z pierwszego przebiegu jest pytany ponownie, a starsze miesiące
    są dalej pobierane."""
    now = month_start(2020, 3) + 2 * 86_400_000
    spot = list(range(month_start(2019, 10), now, MIN))
    blackout = (month_start(2020, 1), month_start(2020, 2))

    class Flaky(FakeExchanges):
        empty = True

        def _okx(self, p: dict[str, str]) -> dict[str, Any]:
            if self.empty and blackout[0] < int(p["after"]) <= blackout[1]:
                return {"code": "0", "data": [], "msg": ""}  # chwilowo pusto
            return super()._okx(p)

    fake = Flaky({"BTC-USDT": spot}, {}, now=now)
    series = [Series("okx", "spot", "BTC-USDT")]
    history = History(tmp_path, since=(2019, 10), disk_usage=plenty)
    run_pass(history, fake, series)
    manifest = json.loads((series[0].directory(tmp_path) / "manifest.json").read_text())
    assert "listed_after" not in manifest
    assert manifest["months"]["2020-01"]["complete"] is False
    assert manifest["months"]["2019-12"]["rows"] > 0  # starsze miesiące pobrane mimo dziury
    fake.empty = False
    fake.now = now + 3600_000
    run_pass(history, fake, series)
    frame = read_months(series[0].directory(tmp_path))
    jan = [t for t in spot if blackout[0] <= t < blackout[1]]
    assert set(jan) <= set(frame["ts_ms"].to_list())


def test_old_manifest_with_listing_from_one_empty_answer_is_repaired(tmp_path: Path) -> None:
    """Manifesty z serwera sprzed poprawki: `listed_after` i puste „pełne” miesiące są
    unieważniane, więc historia OKX sprzed 2023 zostanie pobrana."""
    now = month_start(2020, 3) + 2 * 86_400_000
    spot = list(range(month_start(2019, 11), now, MIN))
    fake = FakeExchanges({"BTC-USDT": spot}, {}, now=now)
    series = Series("okx", "spot", "BTC-USDT")
    save_manifest(
        series.directory(tmp_path),
        {
            "listed_after": "2020-01",
            "months": {"2020-01": {"rows": 0, "complete": True, "fetched_at_ms": now}},
        },
    )
    history = History(tmp_path, since=(2019, 11), disk_usage=plenty)
    run_pass(history, fake, [series])
    manifest = json.loads((series.directory(tmp_path) / "manifest.json").read_text())
    assert manifest["rules"] == 2
    assert "listed_after" not in manifest
    assert manifest["months"]["2019-11"]["rows"] > 0
    frame = read_months(series.directory(tmp_path))
    assert frame["ts_ms"].min() == spot[0]
