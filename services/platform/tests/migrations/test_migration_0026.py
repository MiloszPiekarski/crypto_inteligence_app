"""Migracja 0026 (S26b): dziennik kontraktów z datą wygaśnięcia `quarterly_ledger` (Docker).

- wpis zapisany najpóźniej 2 h po cenach i przed wygaśnięciem, tylko jako otwarty;
- jeden wpis na kontrakt;
- rozliczenie: wynik z cenami wyjścia albo `void` bez cen, chwila rozliczenia z bazy (po
  wygaśnięciu); po rozliczeniu bez zmian; treść wpisu się nie zmienia;
- w dół i znów w górę.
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
    "INSERT INTO quarterly_ledger (exchange, contract, base, contract_type, expiry_at, as_of, "
    "spot, future, days, locked, annual, cost, status, created_at) VALUES ('binance', %(k)s, "
    "'BTC', 'linear', %(e)s, %(a)s, 100000, 103000, 60, 0.0273, 0.166, 0.0027, %(st)s, %(c)s) "
    "RETURNING entry_id"
)
SETTLE = (
    "UPDATE quarterly_ledger SET status = %(st)s, spot_exit = %(s)s, future_exit = %(f)s, "
    "realized = %(r)s WHERE entry_id = %(id)s"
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


def insert(
    db: str, contract: str, *, created: str = "2026-01-01 01:10+00",
    expiry: str = "2026-03-02 08:00+00", status: str = "open",
) -> int:  # fmt: skip
    args = {"k": contract, "e": expiry, "a": "2026-01-01 01:00+00", "c": created, "st": status}
    return int(execute(db, INSERT, args)[0][0])


def test_entry_written_before_fact(migrated: str) -> None:
    insert(migrated, "BTCUSDT_260302")
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(migrated, "BTCUSDT_260302")
    with pytest.raises(psycopg.errors.CheckViolation):  # zapis 3 h po cenach
        insert(migrated, "ETHUSDT_260302", created="2026-01-01 04:00+00")
    with pytest.raises(psycopg.errors.CheckViolation):  # zapis przed cenami
        insert(migrated, "ETHUSDT_260303", created="2026-01-01 00:30+00")
    with pytest.raises(psycopg.errors.CheckViolation):  # wygaśnięcie przed cenami
        insert(migrated, "ETHUSDT_260304", expiry="2026-01-01 00:00+00")
    with pytest.raises(psycopg.errors.RaiseException):  # zapis od razu rozliczony
        insert(migrated, "ETHUSDT_260305", status="void")


def test_settlement_once_and_content_frozen(migrated: str) -> None:
    i = insert(migrated, "SOLUSDT_260302")
    with pytest.raises(psycopg.errors.RaiseException):  # treść wpisu się nie zmienia
        execute(migrated, "UPDATE quarterly_ledger SET locked = 0.5 WHERE entry_id = %s", (i,))
    with pytest.raises(psycopg.errors.CheckViolation):  # wynik bez cen wyjścia
        execute(migrated, SETTLE, {"st": "settled", "s": None, "f": None, "r": 0.02, "id": i})
    execute(migrated, SETTLE, {"st": "settled", "s": 110000, "f": 110050, "r": 0.0268, "id": i})
    row = execute(
        migrated,
        "SELECT status, realized, settled_at >= expiry_at FROM quarterly_ledger "
        "WHERE entry_id = %s",
        (i,),
    )
    assert row == [("settled", 0.0268, True)]
    with pytest.raises(psycopg.errors.RaiseException):  # rozliczony się nie zmienia
        execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": i})
    j = insert(migrated, "ADAUSDT_260302")
    with pytest.raises(psycopg.errors.CheckViolation):  # void z wynikiem
        execute(migrated, SETTLE, {"st": "void", "s": 1.0, "f": 1.0, "r": 0.01, "id": j})
    execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": j})
    k = insert(migrated, "XRPUSDT_270302", expiry="2027-03-02 08:00+00")
    with pytest.raises(psycopg.errors.CheckViolation):  # rozliczenie przed wygaśnięciem
        execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": k})


def test_down_and_up(migrated: str) -> None:
    alembic(migrated, "0025", down=True)
    assert execute(migrated, "SELECT to_regclass('quarterly_ledger')") == [(None,)]
    alembic(migrated, "0026")
    assert execute(migrated, "SELECT count(*) FROM quarterly_ledger") == [(0,)]
