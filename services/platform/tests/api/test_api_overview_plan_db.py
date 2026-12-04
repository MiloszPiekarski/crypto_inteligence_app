"""Przegląd rynku na Postgresie z Timescale bez czytania starych fragmentów `candles_ref`
(marker `db`, cel `make api-db-test`, bramka G6p).

Pomiar właściciela 04.12.2026: na początku pełnej godziny `/v1/market/overview` na staging
przez ok. 8 minut kończył się przekroczeniem czasu albo 503 (limit zapytania 5 s). Plan
poprzedniego zapytania (zależne podzapytanie `max(ts)`) pokazał przejście przez wszystkie
tygodniowe fragmenty od 2023 roku dla każdej pary. Teraz:
- czas ostatniej świecy pary: wykonany skan najwyżej 2 fragmentów (najnowszych);
- okno 24 h ze stałymi granicami: w planie najwyżej 2 fragmenty (pominięcie przy starcie);
- wynik bez zmian, także dla pary z dawno nieaktualnymi świecami (ostatnie 24 h przed jej
  ostatnią świecą, nie pusty wiersz).
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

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
