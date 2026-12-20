"""Migracja 0026 (E4-7): źródło `fred` w `ext_daily` (Docker).

- po 0026: wiersz FRED przyjęty (z historią w `ext_daily_values`), nieznane źródło odrzucone,
  dotychczasowe źródła S17 bez zmian;
- w dół: wiersze FRED usunięte, ograniczenie z 0017 wraca; i znów w górę.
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
INSERT = (
    "INSERT INTO ext_daily (source, series, asset, day, value, first_value) "
    "VALUES (%s, %s, '', DATE '2026-12-18', 4.2, 4.2)"
)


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
    alembic(db_url, "0026")
    return db_url


def test_fred_accepted_with_history_and_unknown_source_rejected(migrated: str) -> None:
    execute(migrated, INSERT, ("fred", "DGS10"))
    execute(migrated, INSERT, ("defillama", "tvl_total"))
    assert execute(migrated, "SELECT count(*) FROM ext_daily_values WHERE source = 'fred'") == [
        (1,)
    ]
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, INSERT, ("ecb", "rate"))


def test_downgrade_removes_fred_and_upgrade_again(migrated: str) -> None:
    alembic(migrated, "0025", down=True)
    assert execute(migrated, "SELECT count(*) FROM ext_daily WHERE source = 'fred'") == [(0,)]
    assert execute(migrated, "SELECT count(*) FROM ext_daily WHERE source = 'defillama'") == [(1,)]
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, INSERT, ("fred", "DFF"))
    alembic(migrated, "0026")
    execute(migrated, INSERT, ("fred", "DFF"))
