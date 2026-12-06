"""Przegląd rynku na Postgresie z Timescale bez czytania starych fragmentów `candles_ref`
(marker `db`, cel `make api-db-test`, bramka G6p).

Pomiar właściciela 04.12.2026: na początku pełnej godziny `/v1/market/overview` na staging
przez ok. 8 minut kończył się przekroczeniem czasu albo 503 (limit zapytania 5 s). Plan
poprzedniego zapytania (zależne podzapytanie `max(ts)`) pokazał przejście przez wszystkie
tygodniowe fragmenty od 2023 roku dla każdej pary. Teraz:
- czas ostatniej świecy pary: wykonany skan najwyżej 2 fragmentów (najnowszych);
- okno 24 h ze stałymi granicami: w planie najwyżej 2 fragmenty (pominięcie przy starcie);
- wynik bez zmian, także dla pary z dawno nieaktualnymi świecami (ostatnie 24 h przed jej
  ostatnią świecą, nie pusty wiersz);
- wspólny termin całego `overview()` (trzeci audyt E9, D3): przy wolnym źródle przegląd kończy
  się `QueryCanceled` najpóźniej po terminie (a nie po sumie limitów 5 s zapytań po kolei),
  a API odpowiada 503.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from httpx import Response
from testcontainers.community.postgres import PostgresContainer

from goatcash.http_api.app import create_app
from goatcash.marketdata._impl import read
from goatcash.marketdata._impl.read import OVERVIEW_LATEST, OVERVIEW_WINDOW, PostgresReader

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
START = datetime(2026, 1, 1, tzinfo=UTC)
DAYS = 140  # ok. 20 tygodniowych fragmentów
STALE_UNTIL = START + timedelta(days=40)  # SOL: świece tylko do tej chwili


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as c:
            for s in ("USDT", "BTC", "SOL"):
                c.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (s, s))
            ids = {str(s): int(i) for i, s in c.execute("SELECT asset_id, symbol FROM assets")}
            for sym in ("BTC", "SOL"):
                c.execute(
                    "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, "
                    "quote_asset_id) VALUES ('okx', %s, 'spot', %s, %s)",
                    (f"{sym}-USDT", ids[sym], ids["USDT"]),
                )
                end = START + timedelta(days=DAYS) if sym == "BTC" else STALE_UNTIL
                with (
                    c.cursor() as cur,
                    cur.copy(
                        "COPY candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, "
                        "low, close, volume, sources, source) FROM STDIN"
                    ) as cp,
                ):
                    t, i = START, 0
                    while t <= end:
                        v = 100 + i
                        row = (ids[sym], ids["USDT"], "1h", t, v, v, v, v, 1, ["okx"], "median")
                        cp.write_row(row)
                        t += timedelta(hours=1)
                        i += 1
            c.execute("ANALYZE candles_ref")
        yield url


def _plan(conn: psycopg.Connection[Any], sql: str, params: dict[str, object]) -> dict[str, Any]:
    row = conn.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql, params).fetchone()  # type: ignore[arg-type]
    assert row is not None
    return row[0][0]["Plan"]


def _chunks(node: dict[str, Any], *, executed: bool) -> list[str]:
    out: list[str] = []
    name = str(node.get("Relation Name", ""))
    if name.startswith("_hyper") and (not executed or node.get("Actual Loops", 0) > 0):
        out.append(name)
    for child in node.get("Plans", []):
        out += _chunks(child, executed=executed)
    return out


def _public_id(conn: psycopg.Connection[Any], symbol: str) -> object:
    row = conn.execute("SELECT public_id FROM assets WHERE symbol = %s", (symbol,)).fetchone()
    assert row is not None
    return row[0]


def test_overview_reads_only_recent_chunks(db_url: str) -> None:
    with psycopg.connect(db_url, autocommit=True) as c:
        total = c.execute(
            "SELECT count(*) FROM timescaledb_information.chunks "
            "WHERE hypertable_name = 'candles_ref'"
        ).fetchone()
        assert total is not None
        assert total[0] >= 15  # kontrola danych: długa historia w wielu fragmentach
        params: dict[str, object] = {"id": _public_id(c, "BTC"), "quote": "USDT"}
        latest_plan = _plan(c, OVERVIEW_LATEST, params)
        assert len(_chunks(latest_plan, executed=True)) <= 2
        last = c.execute(OVERVIEW_LATEST, params).fetchone()
        assert last is not None
        window = {**params, "since": last[0] - timedelta(hours=24), "until": last[0]}
        assert len(_chunks(_plan(c, OVERVIEW_WINDOW, window), executed=False)) <= 2


def test_overview_values_last_24h_also_for_stale_pair(db_url: str) -> None:
    reader = PostgresReader.from_url(db_url, "USDT")
    try:
        rows = {r.asset.symbol: r for r in reader.overview()}
    finally:
        reader.close()
    assert set(rows) == {"BTC", "SOL"}
    for sym, end in (("BTC", START + timedelta(days=DAYS)), ("SOL", STALE_UNTIL)):
        hours = int((end - START) / timedelta(hours=1))  # close = 100 + liczba godzin od startu
        r = rows[sym]
        assert r.ts_ms == int(end.timestamp() * 1000)
        assert r.close == Decimal(100 + hours)
        assert r.close_24h_ago == Decimal(100 + hours - 24)
        assert r.volume_24h == Decimal(24)  # 24 świece po 1 (bez świecy sprzed 24 h)


def _chunk_scans(conn: psycopg.Connection[Any]) -> dict[str, tuple[int, datetime]]:
    rows = conn.execute(
        "SELECT s.relname, coalesce(s.seq_scan, 0) + coalesce(s.idx_scan, 0), c.range_end "
        "FROM pg_stat_user_tables s JOIN timescaledb_information.chunks c "
        "ON c.chunk_schema = s.schemaname AND c.chunk_name = s.relname "
        "WHERE c.hypertable_name = 'candles_ref'"
    ).fetchall()
    return {str(r[0]): (int(r[1]), r[2]) for r in rows}


def test_overview_method_touches_only_recent_chunks(db_url: str) -> None:
    """Cały `PostgresReader.overview()` (nie tylko stałe SQL): w statystykach Postgresa nie
    przybywa odczytów w żadnym fragmencie, który kończy się ponad tydzień przed ostatnią
    świecą najstarszej pary (SOL). Szukanie ostatniej świecy SOL idzie od najnowszego
    fragmentu wstecz do fragmentu z jej danymi (tanie odczyty indeksu); poprzednie
    zapytanie czytało wszystkie fragmenty od początku danych."""
    with psycopg.connect(db_url, autocommit=True) as c:
        before = _chunk_scans(c)
        reader = PostgresReader.from_url(db_url, "USDT")
        try:
            reader.overview()
        finally:
            reader.close()
        time.sleep(2)  # statystyki sesji czytnika trafiają do wspólnej pamięci z opóźnieniem
        after = _chunk_scans(c)
    touched = {k: end for k, (n, end) in after.items() if n > before.get(k, (0, end))[0]}
    old = [k for k, end in touched.items() if end <= STALE_UNTIL - timedelta(days=8)]
    assert len(after) >= 15
    assert touched  # kontrola: odczyty są widoczne w statystykach
    assert old == [], old


BUDGET_S = 2.0  # termin przeglądu w teście; 2 pary × 1,5 s = 3 s > termin


# Szukanie ostatniej świecy pary (jak `OVERVIEW_LATEST`) poprzedzone pauzą 1,5 s; LATERAL:
# pauza wykonana raz na zapytanie.
SLOW_LATEST = """
SELECT x.ts FROM (SELECT pg_sleep(1.5)) AS s
CROSS JOIN LATERAL (
    SELECT r.ts FROM candles_ref r
    WHERE r.asset_id = (SELECT asset_id FROM assets WHERE public_id = %(id)s)
      AND r.quote_asset_id = (SELECT asset_id FROM assets WHERE symbol = %(quote)s)
      AND r.timeframe = '1h'
    ORDER BY r.ts DESC
    LIMIT 1
) AS x
"""


def _slow_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """Wolne źródło: szukanie ostatniej świecy pary trwa 1,5 s (każde poniżej limitu jednego
    zapytania 5 s, ale dwie pary razem dłużej niż termin przeglądu)."""
    monkeypatch.setattr(read, "OVERVIEW_LATEST", SLOW_LATEST)
    monkeypatch.setattr(read, "OVERVIEW_BUDGET_S", BUDGET_S)


def test_overview_has_common_deadline(db_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    _slow_source(monkeypatch)
    reader = PostgresReader.from_url(db_url, "USDT")
    try:
        started = time.monotonic()
        with pytest.raises(psycopg.errors.QueryCanceled):
            reader.overview()
        elapsed = time.monotonic() - started
        assert elapsed < BUDGET_S + 0.8, elapsed  # termin całego wywołania, nie 2 × 1,5 s
        # po przekroczeniu terminu czytnik działa dalej z limitem 5 s (bez skróconego limitu)
        assert reader.list_assets(None, 10)
        row = reader._rows("SHOW statement_timeout", {})  # pyright: ignore[reportPrivateUsage]
        assert row == [("5s",)]
    finally:
        reader.close()


def test_overview_deadline_gives_503(db_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    _slow_source(monkeypatch)
    reader = PostgresReader.from_url(db_url, "USDT")
    started = time.monotonic()
    with TestClient(create_app(reader)) as client:
        r = cast(Response, client.get("/v1/market/overview"))  # pyright: ignore[reportUnknownMemberType]
    elapsed = time.monotonic() - started
    assert r.status_code == 503
    assert r.headers["content-type"].startswith("application/problem+json")
    assert elapsed < BUDGET_S + 1.5, elapsed


def test_overview_restores_query_limit_after_shortened_queries(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Przegląd w terminie, w którym późniejsze zapytania dostały skrócony limit (pozostały
    czas < 5 s): wynik pełny, a połączenie czytnika wraca do limitu 5 s (inne wywołania na tym
    połączeniu nie dziedziczą skróconego limitu)."""
    _slow_source(monkeypatch)
    monkeypatch.setattr(read, "OVERVIEW_BUDGET_S", 6.0)  # druga para: pozostało ok. 4,5 s
    reader = PostgresReader.from_url(db_url, "USDT")
    try:
        assert {r.asset.symbol for r in reader.overview()} == {"BTC", "SOL"}
        row = reader._rows("SHOW statement_timeout", {})  # pyright: ignore[reportPrivateUsage]
        assert row == [("5s",)]
    finally:
        reader.close()


# Świece wykresu w dwóch krokach (drugi audyt E12b, U13): ten sam wynik co pełne zapytanie
# `_CANDLES` bez dolnej granicy czasu, a okno czyta tylko najnowsze fragmenty.
CANDLE_CASES = [
    (sym, tf, limit, before)
    for sym in ("BTC", "SOL")
    for tf in ("1h", "4h", "1d")
    for limit in (1, 50, 200)
    for before in (
        None,
        START + timedelta(days=30, minutes=30),  # kursor w środku historii, poza pełną godziną
        START + timedelta(days=3),  # blisko początku historii: okno sięga przed dane
    )
]


def _full(reader: PostgresReader, public_id: object, tf: str, before: datetime | None, limit: int):
    hours = read.HOURS[cast(read.ApiTimeframe, tf)]
    params = {
        "span": timedelta(hours=hours),
        "id": public_id,
        "quote": "USDT",
        "before": before,
        "need": hours,
        "limit": limit,
    }
    return reader._rows(read._CANDLES, params)  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(("sym", "tf", "limit", "before"), CANDLE_CASES)
def test_candles_window_equals_full_query(
    db_url: str, sym: str, tf: str, limit: int, before: datetime | None
) -> None:
    reader = PostgresReader.from_url(db_url, "USDT")
    try:
        with psycopg.connect(db_url, autocommit=True) as c:
            pid = _public_id(c, sym)
        before_ms = None if before is None else int(before.timestamp() * 1000)
        got = reader.candles(cast(Any, pid), cast(read.ApiTimeframe, tf), before_ms, limit)
        want = _full(reader, pid, tf, before, limit)
    finally:
        reader.close()
    assert want  # kontrola danych: pełne zapytanie coś zwraca
    assert [(b.ts_ms, b.open, b.high, b.low, b.close, b.volume) for b in got] == [
        (int(r[0].timestamp() * 1000), r[1], r[2], r[3], r[4], r[5]) for r in want
    ]


def test_candles_window_reads_only_recent_chunks(db_url: str) -> None:
    with psycopg.connect(db_url, autocommit=True) as c:
        params: dict[str, object] = {"id": _public_id(c, "BTC"), "quote": "USDT", "before": None}
        assert len(_chunks(_plan(c, read.CANDLES_LATEST, params), executed=True)) <= 2
        last = c.execute(read.CANDLES_LATEST, params).fetchone()
        assert last is not None
        window = {
            **params,
            "span": timedelta(hours=1),
            "need": 1,
            "limit": 200,
            "since": read.candles_window_start(last[0], 1, 200),
            "until": last[0],
        }
        # 251 h okna to najwyżej 3 tygodniowe fragmenty (z ok. 20)
        assert len(_chunks(_plan(c, read.CANDLES_WINDOW, window), executed=False)) <= 3


def _spy(reader: PostgresReader, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    rows = reader._rows  # pyright: ignore[reportPrivateUsage]

    def spy(sql: Any, params: Any) -> Any:
        seen.append(sql)
        return rows(sql, params)

    monkeypatch.setattr(reader, "_rows", spy)
    return seen


def test_candles_uses_window_without_full_scan(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bez luk okno wystarcza: pełne zapytanie nie jest wykonywane (inaczej zysk znika)."""
    reader = PostgresReader.from_url(db_url, "USDT")
    try:
        with psycopg.connect(db_url, autocommit=True) as c:
            pid = cast(Any, _public_id(c, "BTC"))
        seen = _spy(reader, monkeypatch)
        for tf in ("1h", "4h", "1d"):
            assert len(reader.candles(pid, tf, None, 100)) == 100
    finally:
        reader.close()
    assert read._CANDLES not in seen  # pyright: ignore[reportPrivateUsage]
    assert seen.count(read.CANDLES_WINDOW) == 3


def test_candles_falls_back_when_window_is_short(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Okno z za małym zapasem (jak przy lukach w danych) daje mniej niż `limit` okresów:
    wynik i tak jest pełny (zapytanie bez okna)."""

    def short(latest: datetime, hours: int, limit: int) -> datetime:
        return latest - timedelta(hours=hours * (limit // 2))

    monkeypatch.setattr(read, "candles_window_start", short)
    reader = PostgresReader.from_url(db_url, "USDT")
    try:
        with psycopg.connect(db_url, autocommit=True) as c:
            pid = _public_id(c, "BTC")
        got = reader.candles(cast(Any, pid), "4h", None, 50)
        want = _full(reader, pid, "4h", None, 50)
    finally:
        reader.close()
    assert len(got) == 50
    assert [b.ts_ms for b in got] == [int(r[0].timestamp() * 1000) for r in want]


def test_candles_empty_without_data(db_url: str) -> None:
    reader = PostgresReader.from_url(db_url, "USDT")
    try:
        before_ms = int((START - timedelta(days=1)).timestamp() * 1000)
        with psycopg.connect(db_url, autocommit=True) as c:
            pid = cast(Any, _public_id(c, "BTC"))
        assert reader.candles(pid, "1h", before_ms, 10) == []
    finally:
        reader.close()
