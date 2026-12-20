"""Migracja 0024 (E4-16): wersje świec ceny referencyjnej `candles_ref_versions` (Docker).

- istniejące świece `candles_ref` dostają po jednej wersji z ich `ingested_at`;
- zapis świecy dopisuje wersję z chwilą zapisu; ten sam zapis jeszcze raz nie tworzy wersji,
  zmiana wartości w kolejnej transakcji dopisuje nową, a stara zostaje bez zmian;
- dwie zmiany jednej świecy w tej samej transakcji: jedna wersja z ostatnią wartością;
- historii nie da się zmienić ani usunąć (także właściciel), rola aplikacji ma tylko odczyt,
  a mimo to jej zapis ceny dopisuje wersję (wyzwalacz z prawami właściciela);
- w dół: tabela i wyzwalacz znikają, `candles_ref` bez zmian; i znów w górę.
Marker `migration`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
UPSERT = (
    "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low, close, "
    "volume, sources, source) SELECT a.asset_id, q.asset_id, '1h', %(ts)s, %(c)s, %(c)s, %(c)s, "
    "%(c)s, 1, '{okx,bybit}', 'median' FROM assets a, assets q "
    "WHERE a.symbol = 'BTC' AND q.symbol = 'USDT' "
    "ON CONFLICT (asset_id, quote_asset_id, timeframe, ts) DO UPDATE SET "
    "open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low, close = EXCLUDED.close, "
    "ingested_at = now() "
    "WHERE (candles_ref.open, candles_ref.close) IS DISTINCT FROM (EXCLUDED.open, EXCLUDED.close)"
)
VERSIONS = "SELECT close, version_at FROM candles_ref_versions WHERE ts = %s ORDER BY version_at"
TS0 = "2026-12-01 00:00+00"
TS1 = "2026-12-01 01:00+00"
TS2 = "2026-12-01 02:00+00"


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


def alembic(db_url: str, target: str, *, down: bool = False) -> None:
    cfg = Config(str(PLATFORM / "alembic.ini"))
    os.environ["GOATCASH_DATABASE_URL"] = db_url.replace("postgresql://", "postgresql+psycopg://")
    (command.downgrade if down else command.upgrade)(cfg, target)


def execute(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0023")
    execute(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether') "
        "ON CONFLICT DO NOTHING",
    )
    # świeca sprzed migracji, zapisana z jawną chwilą
    execute(db_url, UPSERT, {"ts": TS0, "c": 100})
    execute(
        db_url, "UPDATE candles_ref SET ingested_at = '2026-12-01 01:05+00' WHERE ts = %s", (TS0,)
    )
    alembic(db_url, "0024")
    return db_url


def test_existing_candles_get_one_version(migrated: str) -> None:
    rows = execute(migrated, VERSIONS, (TS0,))
    assert len(rows) == 1
    assert float(rows[0][0]) == 100.0
    assert rows[0][1].isoformat() == "2026-12-01T01:05:00+00:00"


def test_new_value_appends_version_and_same_value_does_not(migrated: str) -> None:
    execute(migrated, UPSERT, {"ts": TS1, "c": 200})
    execute(migrated, UPSERT, {"ts": TS1, "c": 200})  # ten sam zapis: bez nowej wersji
    first = execute(migrated, VERSIONS, (TS1,))
    assert [float(r[0]) for r in first] == [200.0]
    execute(migrated, UPSERT, {"ts": TS1, "c": 201})  # poprawka w kolejnej transakcji
    rows = execute(migrated, VERSIONS, (TS1,))
    assert [float(r[0]) for r in rows] == [200.0, 201.0]
    assert rows[0] == first[0]  # stara wersja bez zmian
    current = execute(migrated, "SELECT close, ingested_at FROM candles_ref WHERE ts = %s", (TS1,))
    assert (float(current[0][0]), current[0][1]) == (201.0, rows[1][1])


def test_two_changes_in_one_transaction_keep_last_value(migrated: str) -> None:
    with psycopg.connect(migrated) as conn, conn.transaction():
        conn.execute(UPSERT, {"ts": TS2, "c": 300})  # type: ignore[arg-type]
        conn.execute(UPSERT, {"ts": TS2, "c": 301})  # type: ignore[arg-type]
    rows = execute(migrated, VERSIONS, (TS2,))
    assert [float(r[0]) for r in rows] == [301.0]


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE candles_ref_versions SET close = 0",
        "DELETE FROM candles_ref_versions",
    ],
)
def test_history_is_append_only_even_for_owner(migrated: str, sql: str) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="tylko do dopisywania"):
        execute(migrated, sql)


def test_app_role_reads_only_but_its_writes_are_versioned(migrated: str) -> None:
    with psycopg.connect(migrated) as conn, conn.transaction():
        conn.execute("SET LOCAL ROLE goatcash_app")
        conn.execute(UPSERT, {"ts": TS1, "c": 202})  # type: ignore[arg-type]
        assert conn.execute("SELECT count(*) FROM candles_ref_versions").fetchone() is not None
    assert [float(r[0]) for r in execute(migrated, VERSIONS, (TS1,))] == [200.0, 201.0, 202.0]
    for sql in (
        "INSERT INTO candles_ref_versions (asset_id, quote_asset_id, timeframe, ts, open, high, "
        "low, close, volume, sources, source, version_at) SELECT asset_id, quote_asset_id, "
        "timeframe, ts, 1, 1, 1, 1, 1, sources, source, now() FROM candles_ref LIMIT 1",
        "UPDATE candles_ref_versions SET close = 0",
        "DELETE FROM candles_ref_versions",
    ):
        with psycopg.connect(migrated) as conn, conn.transaction():
            conn.execute("SET LOCAL ROLE goatcash_app")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql)  # type: ignore[arg-type]


def test_process_role_cannot_choose_version_time(migrated: str) -> None:
    """Recenzja E4-16, ustalenie 1: konto procesu nie ustawi chwili wersji (przeszłość
    dawałaby zaglądanie w przyszłość w replay); chwilę ustawia baza."""
    with psycopg.connect(migrated) as conn, conn.transaction():
        conn.execute("SET LOCAL ROLE goatcash_app")
        conn.execute(
            UPSERT.replace("ingested_at = now()", "ingested_at = '2020-01-01 00:00+00'"),
            {"ts": TS1, "c": 250},  # type: ignore[arg-type]
        )
        (txn_now,) = conn.execute("SELECT now()").fetchone() or (None,)
    rows = execute(migrated, VERSIONS, (TS1,))
    assert (float(rows[-1][0]), rows[-1][1]) == (250.0, txn_now)
    current = execute(migrated, "SELECT ingested_at FROM candles_ref WHERE ts = %s", (TS1,))
    assert current == [(txn_now,)]


def test_downgrade_and_upgrade_again(migrated: str) -> None:
    before = execute(migrated, "SELECT ts, close FROM candles_ref ORDER BY ts")
    alembic(migrated, "0023", down=True)
    tables = execute(
        migrated, "SELECT count(*) FROM pg_tables WHERE tablename = 'candles_ref_versions'"
    )
    assert tables == [(0,)]
    assert execute(migrated, "SELECT ts, close FROM candles_ref ORDER BY ts") == before
    execute(migrated, UPSERT, {"ts": TS1, "c": 203})  # bez wyzwalacza: zapis działa
    alembic(migrated, "0024")
    assert len(execute(migrated, "SELECT 1 FROM candles_ref_versions")) == 3
    triggers = execute(
        migrated,
        "SELECT tgname FROM pg_trigger WHERE tgrelid = 'candles_ref'::regclass "
        "AND NOT tgisinternal ORDER BY 1",
    )
    assert [t for (t,) in triggers if t.startswith("candles_ref_")] == [
        "candles_ref_history",
        "candles_ref_stamp",
    ]
