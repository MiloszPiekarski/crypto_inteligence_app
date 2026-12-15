"""Funding i open interest (E19c, S4): stronicowanie Bybit i OKX na atrapie API, zapis od
ostatniej wartości, błąd jednej pary nie zatrzymuje reszty, zapis na Postgresie."""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.marketdata._impl.derivatives import (
    BACKFILL_DAYS,
    DAY_MS,
    FUNDING_HISTORY_DAYS,
    HOUR_MS,
    BybitDerivatives,
    DerivativesJob,
    OkxDerivatives,
    Point,
    PostgresDerivativesStore,
)

NOW = 1_765_000_000_000 // HOUR_MS * HOUR_MS


def bybit_api(funding: list[tuple[int, str]], oi: list[tuple[int, str]]) -> Any:
    """Atrapa Bybit: odpowiedzi jak v5 (najnowsze pierwsze, filtr startTime/endTime, limit)."""
    calls: list[tuple[str, dict[str, str]]] = []

    def call(method: str, p: dict[str, str]) -> dict[str, Any]:
        calls.append((method, p))
        start, end, limit = int(p["startTime"]), int(p["endTime"]), int(p["limit"])
        if method == "publicGetV5MarketFundingHistory":
            rows = [{"fundingRateTimestamp": str(t), "fundingRate": v} for t, v in funding]
            key = "fundingRateTimestamp"
        else:
            rows = [{"timestamp": str(t), "openInterest": v} for t, v in oi]
            key = "timestamp"
        rows = [r for r in rows if start <= int(r[key]) <= end]
        rows.sort(key=lambda r: -int(r[key]))
        return {"retCode": 0, "result": {"list": rows[:limit]}}

    call.calls = calls  # type: ignore[attr-defined]
    return call


def test_bybit_pages_back_to_since() -> None:
    funding = [(NOW - i * 8 * HOUR_MS, f"0.000{i % 9}") for i in range(500)]
    oi = [(NOW - i * HOUR_MS, str(1000 + i)) for i in range(450)]
    api = bybit_api(funding, oi)
    src = BybitDerivatives(api)
    since = NOW - 300 * 8 * HOUR_MS
    f = src.funding("BTC", since, NOW)
    assert [p.ts_ms for p in f] == sorted(t for t, _ in funding if t >= since)
    assert f[-1] == Point(NOW, 0.0)
    o = src.open_interest("BTC", NOW - 400 * HOUR_MS, NOW)
    assert len(o) == 401
    assert o[0] == Point(NOW - 400 * HOUR_MS, 1400.0)
    assert all(p["category"] == "linear" and p["symbol"] == "BTCUSDT" for _, p in api.calls)


def test_okx_funding_pages_and_oi_snapshot() -> None:
    hist = [(NOW - i * 8 * HOUR_MS, f"0.0001{i}") for i in range(250)]

    def call(method: str, p: dict[str, str]) -> dict[str, Any]:
        assert p["instId"] == "ETH-USDT-SWAP"
        if method == "publicGetPublicOpenInterest":
            return {"code": "0", "data": [{"oi": "5", "oiCcy": "123.5", "ts": str(NOW + 5)}]}
        after = int(p.get("after", str(NOW + 1)))
        rows = [
            {"fundingTime": str(t), "fundingRate": v, "realizedRate": v}
            for t, v in hist
            if t < after
        ]
        return {"code": "0", "data": rows[: int(p["limit"])]}

    src = OkxDerivatives(call)
    since = NOW - 200 * 8 * HOUR_MS
    f = src.funding("ETH", since, NOW)
    assert len(f) == 201
    assert f[0].ts_ms == since
    # chwila pomiaru z odpowiedzi giełdy, nie pełna godzina (audyt, ustalenie 17)
    assert src.open_interest("ETH", NOW - HOUR_MS, NOW + 30 * 60_000) == [Point(NOW + 5, 123.5)]
    assert src.open_interest("ETH", NOW + 6, NOW + 30 * 60_000) == []  # ten pomiar już zapisany


class MemoryStore:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str, str], list[Point]] = {}

    def last_ts(self, exchange: str, base: str, table: str) -> int | None:
        r = self.rows.get((exchange, base, table))
        return max(p.ts_ms for p in r) if r else None

    def first_ts(self, exchange: str, base: str, table: str) -> int | None:
        r = self.rows.get((exchange, base, table))
        return min(p.ts_ms for p in r) if r else None

    def write(self, exchange: str, base: str, table: str, points: Sequence[Point]) -> int:
        self.rows.setdefault((exchange, base, table), []).extend(points)
        return len(points)


class FakeSource:
    exchange = "bybit"

    def __init__(self) -> None:
        self.since: list[int] = []
        self.until: list[int] = []

    def funding(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        if base == "BAD":
            raise TimeoutError("giełda nie odpowiada")
        self.since.append(since_ms)
        self.until.append(now_ms)
        return [Point(now_ms - HOUR_MS, 0.0001)]

    def open_interest(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        return [Point(now_ms // HOUR_MS * HOUR_MS, 10.0)]


def test_job_backfills_then_continues_and_isolates_errors() -> None:
    src, store = FakeSource(), MemoryStore()
    job = DerivativesJob([src], store, ["BTC", "BAD", "ETH"])
    beats: list[int] = []
    res = job.run(NOW, log=lambda _: None, on_progress=lambda: beats.append(1))
    assert len(beats) == 3  # heartbeat po każdej parze
    assert res.written == 5  # BTC i ETH: funding i OI; BAD: tylko OI
    assert set(res.failed) == {"bybit:BAD:funding_rates"}
    assert src.since == [NOW - FUNDING_HISTORY_DAYS * DAY_MS] * 2  # funding: 120 dni (S10b)
    job.run(NOW + HOUR_MS, log=lambda _: None)
    assert src.since[-1] == NOW - HOUR_MS + 1  # od ostatniego zapisu


def test_job_extends_short_funding_history_once_per_process() -> None:
    """S10b: baza zaczęta z 30 dniami fundingu (S4) dostaje raz starsze rozliczenia do
    `FUNDING_HISTORY_DAYS`; kolejne przebiegi tylko od ostatniego zapisu."""
    src, store = FakeSource(), MemoryStore()
    first = NOW - BACKFILL_DAYS * DAY_MS
    store.write(
        "bybit", "BTC", "funding_rates", [Point(first, 1e-4), Point(NOW - 8 * HOUR_MS, 1e-4)]
    )
    job = DerivativesJob([src], store, ["BTC"])
    job.run(NOW, log=lambda _: None)
    # najpierw od ostatniego zapisu, potem wstecz: od granicy 120 dni do najstarszego − 1 ms
    assert src.since == [NOW - 8 * HOUR_MS + 1, NOW - FUNDING_HISTORY_DAYS * DAY_MS]
    assert src.until == [NOW, first]
    job.run(NOW + HOUR_MS, log=lambda _: None)
    assert len(src.since) == 3  # bez drugiego uzupełnienia w tym procesie
    # historia wystarczająca: bez uzupełniania
    src2, full = FakeSource(), MemoryStore()
    full.write("bybit", "BTC", "funding_rates", [Point(NOW - FUNDING_HISTORY_DAYS * DAY_MS, 1e-4)])
    DerivativesJob([src2], full, ["BTC"]).run(NOW, log=lambda _: None)
    assert len(src2.since) == 1


class PremiumSource(FakeSource):
    def __init__(self, exchange: str = "bybit") -> None:
        super().__init__()
        self.exchange = exchange
        self.premium_calls: list[tuple[int, int]] = []

    def premium(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        self.premium_calls.append((since_ms, now_ms))
        return [Point(max(since_ms, now_ms - 2 * HOUR_MS) // HOUR_MS * HOUR_MS, 1e-4)]


def test_job_extends_bybit_funding_and_premium_to_history_start() -> None:
    """S11 (decyzja S30): z `history_from_ms` funding i premia Bybit dociągane wstecz do
    początku historii świec (trening carry), raz na proces, po zapisie bieżących danych; OKX
    bez uzupełniania; giełda bez starszych danych = jedno zapytanie na proces."""
    start = NOW - 700 * DAY_MS
    src, store = PremiumSource(), MemoryStore()
    job = DerivativesJob([src], store, ["BTC"], history_from_ms=start)
    job.run(NOW, log=lambda _: None)
    # pierwszy przebieg: funding 120 dni i premia 30 dni, potem wstecz do początku historii
    assert src.since == [NOW - FUNDING_HISTORY_DAYS * DAY_MS, start]
    assert src.until[1] == NOW - HOUR_MS  # najstarszy zapis po pierwszym pobraniu, włącznie
    assert src.premium_calls[0][0] == NOW - BACKFILL_DAYS * DAY_MS
    assert src.premium_calls[1][0] == start
    job.run(NOW + HOUR_MS, log=lambda _: None)
    assert len(src.since) == 3  # bez drugiego uzupełnienia w tym procesie
    assert len(src.premium_calls) == 3
    # nowy proces: najstarszy zapis już przy początku historii, tylko bieżące dane
    store.write("bybit", "BTC", "funding_rates", [Point(start, 1e-4)])
    store.write("bybit", "BTC", "premium_index", [Point(start, 1e-4)])
    src2 = PremiumSource()
    DerivativesJob([src2], store, ["BTC"], history_from_ms=start).run(NOW, log=lambda _: None)
    assert len(src2.since) == 1
    assert len(src2.premium_calls) == 1
    # OKX: bez uzupełniania wstecz (prognoza fundingu i carry liczą się z Bybit)
    okx, mem = PremiumSource("okx"), MemoryStore()
    DerivativesJob([okx], mem, ["BTC"], history_from_ms=start).run(NOW, log=lambda _: None)
    assert len(okx.since) == 1
    assert len(okx.premium_calls) == 1


def test_premium_extension_leaves_no_gap_with_real_bybit_source() -> None:
    """Recenzja S11, W3: uzupełnienie premii wstecz do najstarszego zapisu włącznie; świeca
    tuż przed najstarszą (zamknięta w chwili najstarszej) nie może wypaść."""
    start = NOW - 60 * DAY_MS

    def call(method: str, p: dict[str, str]) -> dict[str, Any]:
        if method == "publicGetV5MarketPremiumIndexPriceKline":
            a, b = int(p["start"]), int(p["end"])
            rows = [[str(t), "0", "0", "0", "0.0001"] for t in range(a, b + 1, HOUR_MS)]
            return {"retCode": 0, "result": {"list": rows[::-1]}}
        return {"retCode": 0, "result": {"list": []}}

    store = MemoryStore()
    job = DerivativesJob([BybitDerivatives(call)], store, ["BTC"], history_from_ms=start)
    job.run(NOW, log=lambda _: None)
    ts = sorted({p.ts_ms for p in store.rows[("bybit", "BTC", "premium_index")]})
    assert ts[0] == start
    assert ts[-1] == NOW - HOUR_MS
    assert ts == list(range(start, NOW, HOUR_MS))  # bez dziur, także na styku


PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(
                "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether')"
            )
            conn.execute(
                "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
                "SELECT 'bybit', 'BTC-USDT', 'spot', b.asset_id, q.asset_id FROM assets b, "
                "assets q WHERE b.symbol = 'BTC' AND q.symbol = 'USDT'"
            )
        yield url


@pytest.mark.db
def test_postgres_store_writes_perp_rows_without_overwrite(db_url: str) -> None:
    store = PostgresDerivativesStore(psycopg.connect(db_url), "USDT")
    assert store.last_ts("bybit", "BTC", "funding_rates") is None
    pts = [Point(NOW - 8 * HOUR_MS, 0.0001), Point(NOW, 0.0002)]
    assert store.write("bybit", "BTC", "funding_rates", pts) == 2
    store.write("bybit", "BTC", "funding_rates", [Point(NOW, 0.9)])  # bez nadpisania
    store.write("bybit", "BTC", "open_interest", [Point(NOW, 1234.5)])
    assert store.last_ts("bybit", "BTC", "funding_rates") == NOW
    assert store.first_ts("bybit", "BTC", "funding_rates") == NOW - 8 * HOUR_MS
    with psycopg.connect(db_url) as conn:
        kinds = conn.execute(
            "SELECT kind FROM instruments WHERE exchange = 'bybit' AND symbol = 'BTC-USDT' "
            "ORDER BY kind"
        ).fetchall()
        assert kinds == [("perp",), ("spot",)]
        rate = conn.execute("SELECT rate FROM funding_rates ORDER BY ts DESC LIMIT 1").fetchone()
        assert rate is not None
        assert float(rate[0]) == pytest.approx(0.0002)
    with pytest.raises(ValueError, match="brak aktywa"):
        store.write("bybit", "NOPE", "funding_rates", pts)


def test_bybit_premium_closed_hourly_candles_only() -> None:
    """S9 (carry): premia ze świec 1 h Bybit, zamknięcie świecy, tylko świece zamknięte przed
    `now`, okna po 1000 świec, `ts` = początek świecy."""
    hour = 3_600_000
    t0 = 1_764_547_200_000  # pełna godzina
    candles = {t0 + i * hour: f"0.000{i % 10}" for i in range(1500)}
    calls: list[dict[str, str]] = []

    def call(method: str, p: dict[str, str]) -> dict[str, Any]:
        assert method == "publicGetV5MarketPremiumIndexPriceKline"
        calls.append(p)
        a, b = int(p["start"]), int(p["end"])
        rows = [[str(t), "0", "0", "0", v] for t, v in candles.items() if a <= t <= b]
        return {"retCode": 0, "result": {"list": sorted(rows, key=lambda r: -int(r[0]))}}

    now = t0 + 1200 * hour + 30 * 60_000  # świeca 1200 jeszcze niezamknięta
    pts = BybitDerivatives(call).premium("BTC", t0 + 5 * hour, now)
    assert pts[0].ts_ms == t0 + 5 * hour
    assert pts[-1].ts_ms == t0 + 1199 * hour  # ostatnia zamknięta
    assert len(pts) == 1195
    assert pts[3].value == pytest.approx(0.0008)  # świeca 8: „0.0008”
    assert len(calls) == 2  # dwa okna po 1000 świec


class _FlakySource(FakeSource):
    """Uzupełnianie wstecz pada raz (limit zapytań), potem działa; giełda inna niż Bybit."""

    def __init__(self, exchange: str = "bybit") -> None:
        super().__init__()
        self.exchange = exchange
        self.fail_back = True

    def funding(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        if now_ms < NOW - 8 * HOUR_MS and self.fail_back:  # zapytanie wstecz
            self.fail_back = False
            raise TimeoutError("limit zapytań")
        return super().funding(base, since_ms, now_ms)


def test_failed_extension_is_retried_and_only_for_bybit() -> None:
    """Recenzja S10b, W1' i D5': nieudane uzupełnienie wstecz wraca w kolejnym cyklu; giełdy
    inne niż Bybit (OKX ma ok. 3 miesiące) nie są uzupełniane."""
    first = NOW - BACKFILL_DAYS * DAY_MS
    for exchange, back_calls in (("bybit", 2), ("okx", 0)):
        src, store = _FlakySource(exchange), MemoryStore()
        store.write(
            exchange, "BTC", "funding_rates", [Point(first, 1e-4), Point(NOW - 8 * HOUR_MS, 1e-4)]
        )
        job = DerivativesJob([src], store, ["BTC"])
        res = job.run(NOW, log=lambda _: None)
        job.run(NOW + HOUR_MS, log=lambda _: None)
        job.run(NOW + 2 * HOUR_MS, log=lambda _: None)
        back = [u for u in src.until if u == first]  # do najstarszego włącznie (recenzja S11, W3)
        assert len(back) == max(back_calls - 1, 0), exchange  # udane wywołania wstecz
        if exchange == "bybit":
            assert any("funding_rates" in k for k in res.failed)
            assert not src.fail_back
