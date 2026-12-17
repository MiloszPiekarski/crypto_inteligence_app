"""Migracja 0013 (S12a, decyzja S28): premia kontraktów kwartalnych (`db-migration-test`, Docker).

- giełda tylko `binance`, nazwa kontraktu `<PARA>USDT_RRMMDD`, ceny > 0, wygaśnięcie po `ts`;
- klucz (giełda, kontrakt, ts): drugi zapis tej samej świecy odrzucony;
- w dół i z powrotem w górę bez błędów.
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
    "INSERT INTO futures_basis (exchange, contract, asset_id, quote_asset_id, expiry, ts, spot, "
    "future, source) SELECT %(ex)s, %(c)s, a.asset_id, q.asset_id, %(exp)s, %(ts)s, %(s)s, "
    "%(f)s, 'binance' FROM assets a, assets q WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'"
)
OK = {
    "ex": "binance",
    "c": "BTCUSDT_270326",
    "exp": "2027-03-26 08:00+00",
    "ts": "2026-12-15 10:00+00",
    "s": 89000.0,
    "f": 89600.0,
}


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
    alembic(db_url, "0013")
    execute(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether') "
        "ON CONFLICT DO NOTHING",
    )
    return db_url


def test_row_checks_and_key(migrated: str) -> None:
    execute(migrated, INSERT, OK)
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, INSERT, OK)
    bad = [
        {"ex": "okx"},
        {"c": "BTC-USDT-270326"},
        {"s": 0.0},
        {"f": -1.0},
        {"exp": "2026-12-15 09:00+00", "ts": "2026-12-15 11:00+00"},
    ]
    for i, change in enumerate(bad):
        row = {**OK, "ts": f"2026-12-14 0{i}:00+00", **change}
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, INSERT, row)


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0012", down=True)
    assert execute(db_url, "SELECT to_regclass('public.futures_basis')")[0][0] is None
    alembic(db_url, "0013")
    assert execute(db_url, "SELECT count(*) FROM futures_basis")[0][0] == 0
