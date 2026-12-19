"""Migracja 0022 (S25, decyzja S45): kontrakty Deribit w `futures_basis` (Docker).

- po 0022: Binance jak w 0013, Deribit z nazwą `BTC-26MAR27` / `ETH-5JUN27`; nazwy jednej
  giełdy nie przechodzą pod drugą, inne giełdy i inne waluty Deribit odrzucone;
- w dół: wiersze Deribit usunięte, Binance zostają, ograniczenie 0013 wraca; i znów w górę.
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
    "future, source) SELECT %(ex)s, %(c)s, a.asset_id, q.asset_id, %(exp)s, %(ts)s, 89000, "
    "89600, %(ex)s FROM assets a, assets q WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'"
)
EXP = "2027-03-26 08:00+00"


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


def row(ex: str, c: str, hour: int) -> dict[str, str]:
    return {"ex": ex, "c": c, "exp": EXP, "ts": f"2026-12-15 {hour:02d}:00+00"}


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0022")
    execute(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether') "
        "ON CONFLICT DO NOTHING",
    )
    return db_url


def test_both_exchanges_and_names(migrated: str) -> None:
    execute(migrated, INSERT, row("binance", "BTCUSDT_270326", 1))
    execute(migrated, INSERT, row("deribit", "BTC-26MAR27", 1))
    execute(migrated, INSERT, row("deribit", "ETH-5JUN27", 2))
    bad = [
        ("okx", "BTC-26MAR27"),
        ("deribit", "BTCUSDT_270326"),  # nazwa Binance pod Deribit
        ("binance", "BTC-26MAR27"),  # nazwa Deribit pod Binance
        ("deribit", "SOL-26MAR27"),
        ("deribit", "BTC-PERPETUAL"),
        ("deribit", "BTC-26MAR27-90000-C"),  # opcja
    ]
    for i, (ex, c) in enumerate(bad):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, INSERT, row(ex, c, 10 + i))


def test_down_removes_deribit_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0021", down=True)
    got = execute(db_url, "SELECT exchange, contract FROM futures_basis ORDER BY contract")
    assert got == [("binance", "BTCUSDT_270326")]
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(db_url, INSERT, row("deribit", "BTC-26MAR27", 3))
    alembic(db_url, "0022")
    execute(db_url, INSERT, row("deribit", "BTC-26MAR27", 3))
