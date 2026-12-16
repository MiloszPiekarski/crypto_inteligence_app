"""Nowe źródła danych (S17, decyzja S35): parsery na prawdziwych odpowiedziach (próbki
z 16.12.2026 w `fixtures/external`), zadanie ingestu z atrapami źródeł, zapis punktowy w czasie.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from goatcash.marketdata._impl.external import (
    CM_METRICS,
    DAY_MS,
    HOUR_MS,
    DailyRow,
    ExternalJob,
    InMemoryExternalStore,
    binance_klines,
    coinbase_candles,
    coinmetrics,
    fear_greed,
    http_json,
    stablecoins,
)

FIX = Path(__file__).parent / "fixtures" / "external"
NOW = int(datetime(2026, 12, 16, 18, 30, tzinfo=UTC).timestamp() * 1000)


def load(name: str) -> Any:
    return json.loads((FIX / name).read_text("utf-8"))


def test_binance_klines_real_sample() -> None:
    rows = binance_klines(load("bn.json"), "BTC", NOW)
    assert len(rows) == 3
    r = rows[0]
    assert r.ts_ms == 1797292800000
    assert (r.open, r.high, r.low, r.close) == (45740.22, 45906.19, 45602.01, 45717.23)
    assert r.volume == 2135.99792
    assert r.taker_buy == 1184.6283  # pole 9: wolumen agresorów kupna (base)
    # świeca, która jeszcze trwa, nie jest zapisywana
    assert len(binance_klines(load("bn.json"), "BTC", 1797300000000 + HOUR_MS - 1)) == 2


def test_coinbase_candles_real_sample() -> None:
    rows = coinbase_candles(load("cb.json"), "BTC", NOW)
    assert [r.ts_ms for r in rows] == sorted(r.ts_ms for r in rows)  # rosnąco
    first = rows[0]  # [czas, low, high, open, close, volume]
    assert first.ts_ms == 1797292800 * 1000
    assert (first.low, first.high, first.open, first.close) == (45563.55, 45871.58, 45702.55,
                                                                45679.21)  # fmt: skip
    assert first.quote == "USD"
    assert first.taker_buy is None


def test_daily_parsers_real_samples() -> None:
    fng = fear_greed(load("fng.json"), NOW)
    assert [r.value for r in fng] == [6.0, 5.0, 6.0]
    assert all(r.day_ms % DAY_MS == 0 for r in fng)
    assert fng[0].day_ms == 1797379200 * 1000  # 16.12.2026, publikowany o 00:00 UTC
    st = stablecoins(load("stable.json"), NOW)
    assert all(r.day_ms < NOW // DAY_MS * DAY_MS for r in st)  # bez dnia, który trwa
    assert st[-1].series == "stable_usd"
    cm = coinmetrics(load("cm.json"), NOW)
    dec10 = int(datetime(2026, 12, 10, tzinfo=UTC).timestamp() * 1000)
    btc = {r.series: r.value for r in cm if r.asset == "BTC" and r.day_ms == dec10}
    assert btc["FlowInExNtv"] == 26186.96398741
    assert btc["SplyExNtv"] == 2565011.48024824
    assert set(btc) == set(CM_METRICS)
    assert {r.asset for r in cm} == {"BTC", "ETH"}
    assert all(r.day_ms < NOW // DAY_MS * DAY_MS for r in cm)


def test_invalid_rows_are_dropped() -> None:
    bad = [[0, "1", "0.5", "2", "1", "10", 0, "0", 0, "11", "0", "0"]]  # high < low, taker > vol
    assert binance_klines(bad, "BTC", NOW) == []
    assert fear_greed({"data": [{"value": "101", "timestamp": "1797292800"}]}, NOW) == []
    assert stablecoins([{"date": "1797292800", "totalCirculatingUSD": {"peggedUSD": -1}}],
                       NOW) == []  # fmt: skip
    with pytest.raises(ValueError, match="https"):
        http_json("http://example.org")


class FakeBinance:
    """`klines` od `startTime` (do 500), notowanie od `listed`."""

    def __init__(self, listed: int, now: int) -> None:
        self.listed = listed
        self.now = now
        self.calls: list[dict[str, Any]] = []

    def __call__(self, method: str, params: dict[str, Any]) -> Any:
        assert method == "publicGetKlines"
        self.calls.append(params)
        start = max(int(params["startTime"]), self.listed)
        out = []
        for i in range(500):
            t = start + i * HOUR_MS
            if t >= self.now:
                break
            out.append([t, "10", "11", "9", "10.5", "100", t + HOUR_MS - 1, "0", 1, "40", "0", "0"])
        return out


class FakeHttp:
    def __init__(self) -> None:
        self.urls: list[str] = []
        self.fail: set[str] = set()
        self.cm_value = "100"

    def __call__(self, url: str) -> Any:
        self.urls.append(url)
        host = urlparse(url).netloc
        if host in self.fail:
            raise OSError("sieć")
        if host == "api.alternative.me":
            return {"data": [{"value": "50", "timestamp": str((NOW // DAY_MS - k) * DAY_MS // 1000)}
                             for k in range(3)]}  # fmt: skip
        if host == "stablecoins.llama.fi":
            return [{"date": str((NOW // DAY_MS - k) * DAY_MS // 1000),
                     "totalCirculatingUSD": {"peggedUSD": 1e11}} for k in range(3)]  # fmt: skip
        if host == "community-api.coinmetrics.io":
            return {"data": [{"asset": "btc", "time": datetime.fromtimestamp(
                (NOW // DAY_MS - 2) * DAY_MS / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%S.000000000Z"),
                "TxCnt": self.cm_value}]}  # fmt: skip
        if host == "api.exchange.coinbase.com":
            q = parse_qs(urlparse(url).query)
            s = int(datetime.fromisoformat(q["start"][0]).timestamp())
            e = int(datetime.fromisoformat(q["end"][0]).timestamp())
            return [[t, 9, 11, 10, 10.5, 5] for t in range(e, s - 1, -3600)]
        raise AssertionError(url)


def test_job_backfills_in_pages_and_resumes() -> None:
    start = NOW // HOUR_MS * HOUR_MS - 3000 * HOUR_MS
    store = InMemoryExternalStore()
    bn = FakeBinance(listed=start + 100 * HOUR_MS, now=NOW // HOUR_MS * HOUR_MS)
    http = FakeHttp()
    job = ExternalJob(store, ["BTC"], binance=bn, fetch=http, history_from_ms=start,
                      binance_pages=4, coinbase_pages=5)  # fmt: skip
    r = job.run(NOW, log=lambda _: None)
    assert r.failed == {}
    assert r.klines["binance:BTC"] == 2000  # 4 strony po 500, od notowania pary
    assert min(k[3] for k in store.klines if k[0] == "binance") == start + 100 * HOUR_MS
    assert r.klines["coinbase:BTC"] == 1500  # 5 okien po 300
    r = job.run(NOW, log=lambda _: None)  # kolejny cykl: od ostatniej zapisanej świecy
    assert r.klines["binance:BTC"] == 900
    assert bn.calls[4]["startTime"] == str(start + 2100 * HOUR_MS)
    last = NOW // HOUR_MS * HOUR_MS - HOUR_MS
    assert store.last_kline("binance", "BTC", "USDT") == last  # tylko zamknięte świece
    assert job.run(NOW, log=lambda _: None).klines["binance:BTC"] == 0
    assert len(bn.calls) == 6  # bez zapytania, gdy nie ma nowej zamkniętej świecy
    assert all(k[3] + HOUR_MS <= NOW for k in store.klines)


def test_daily_point_in_time_and_revisions() -> None:
    store = InMemoryExternalStore()
    http = FakeHttp()
    job = ExternalJob(store, [], binance=None, fetch=http, coinbase_pages=0)
    r = job.run(NOW, log=lambda _: None)
    assert r.daily == {"alternative": 3, "defillama": 2, "coinmetrics": 1}
    http.cm_value = "120"  # poprawka Coin Metrics
    r = job.run(NOW, log=lambda _: None)
    assert r.revised["coinmetrics"] == 1
    assert r.daily["coinmetrics"] == 0
    (v,) = [v for k, v in store.daily.items() if k[0] == "coinmetrics"]
    assert v == (120.0, 100.0, True)  # bieżąca, pierwsza, poprawiona
    cm = [u for u in http.urls if "coinmetrics" in u]
    assert "start_time=" in cm[-1]
    days = (NOW // DAY_MS - 2) * DAY_MS - 30 * DAY_MS  # ponowne pobranie 30 dni (poprawki)
    want = datetime.fromtimestamp(days / 1000, UTC).strftime("%Y-%m-%d")
    assert parse_qs(urlparse(cm[-1]).query)["start_time"] == [want]


def test_one_source_failing_does_not_stop_others() -> None:
    store = InMemoryExternalStore()
    http = FakeHttp()
    http.fail = {"stablecoins.llama.fi", "api.exchange.coinbase.com"}

    def broken(method: str, params: dict[str, Any]) -> Any:
        raise RuntimeError("451")

    logs: list[str] = []
    job = ExternalJob(store, ["BTC", "ETH"], binance=broken, fetch=http,
                      history_from_ms=NOW - 10 * HOUR_MS)  # fmt: skip
    r = job.run(NOW, log=logs.append)
    assert set(r.failed) == {"binance:BTC", "binance:ETH", "coinbase:BTC", "coinbase:ETH",
                             "defillama"}  # fmt: skip
    assert r.daily == {"alternative": 3, "coinmetrics": 1}
    assert any("BŁĄD" in x for x in logs)


def test_inmemory_daily_keeps_first_value() -> None:
    s = InMemoryExternalStore()
    row = DailyRow("alternative", "fng", "", 0, 10.0)
    assert s.write_daily([row]) == (1, 0)
    assert s.write_daily([row]) == (0, 0)
    assert s.write_daily([DailyRow("alternative", "fng", "", 0, 11.0)]) == (0, 1)
    assert s.daily[("alternative", "fng", "", 0)] == (11.0, 10.0, True)
