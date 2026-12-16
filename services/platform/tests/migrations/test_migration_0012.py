"""Migracja 0011 (ADR-0011, E19c): kolejka powiadomień (`db-migration-test`, Docker).

- klucz zdarzenia tylko w formacie `signal:<uuid>:<status>` albo `brief:<data>`, unikalny;
- kanał tylko `telegram`, treść 1–4000 znaków, wysłane tylko po przejęciu;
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
CARRY = (
    "INSERT INTO carry_signals (public_id, asset_id, quote_asset_id, exchange, model_version, "
    "type_status, as_of, hours, close_by, confidence, expected_net, price, premium_entry) "
    "SELECT %(id)s, a.asset_id, q.asset_id, 'bybit', 'm', 'testowy', (%(as_of)s), 168, "
    "(%(as_of)s)::timestamptz + interval '168 hours', %(conf)s, %(ev)s, 100, 0.0002 "
    "FROM assets a, assets q WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'"
)
ID = "01a24613-4e00-7fe9-9d3a-299511a2fd6f"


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
    alembic(db_url, "0012")
    execute(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether') "
        "ON CONFLICT DO NOTHING",
    )
    return db_url


def add(db_url: str, *, uid: str = ID, conf: float = 0.7, ev: float = 0.001,
        as_of: str = "now()") -> None:  # fmt: skip
    sql = CARRY.replace("%(as_of)s", as_of)
    execute(db_url, sql, {"id": uid, "conf": conf, "ev": ev})


def test_valid_row_unique_key_and_immutable_after_close(migrated: str) -> None:
    add(migrated, as_of="date_trunc('hour', now())")
    with pytest.raises(psycopg.errors.UniqueViolation):
        add(migrated, uid="01a24613-4e00-7fe9-9d3a-299511a2fd70",
            as_of="date_trunc('hour', now())")  # fmt: skip
    with pytest.raises(psycopg.errors.CheckViolation):  # zamknięty bez wyniku
        execute(migrated, "UPDATE carry_signals SET status = 'closed', closed_at = now()")
    execute(
        migrated,
        "UPDATE carry_signals SET status = 'closed', funding_sum = 0.002, premium_exit = 0.0001, "
        "net = 0.0007, closed_at = now()",
    )
    with pytest.raises(psycopg.errors.RaiseException):
        execute(migrated, "UPDATE carry_signals SET net = 1")


@pytest.mark.parametrize(
    ("conf", "ev", "as_of"),
    [
        (0.59, 0.001, "now()"),
        (0.7, 0.0, "now()"),
        (0.7, float("nan"), "now()"),
        (0.7, 0.001, "now() - interval '2 hours'"),
    ],
)
def test_bad_rows_rejected(migrated: str, conf: float, ev: float, as_of: str) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        add(migrated, uid="01a24613-4e00-7fe9-9d3a-299511a2fd71", conf=conf, ev=ev, as_of=as_of)


def test_premium_range_and_notification_key(migrated: str) -> None:
    execute(
        migrated,
        "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
        "SELECT 'bybit', 'BTC-USDT', 'perp', a.asset_id, q.asset_id FROM assets a, assets q "
        "WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'",
    )
    ins = (
        "INSERT INTO premium_index (instrument_id, ts, premium, source) "
        "SELECT instrument_id, now(), %s, 'bybit' FROM instruments WHERE exchange = 'bybit'"
    )
    execute(migrated, ins, (0.0003,))
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, ins.replace("now()", "now() - interval '1 hour'"), (1.5,))
    execute(
        migrated,
        "INSERT INTO notifications (event_key, channel, body) VALUES (%s, 'telegram', 't')",
        (f"carry:{ID}:open",),
    )


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0011", down=True)
    assert execute(db_url, "SELECT to_regclass('public.carry_signals')")[0][0] is None
    assert execute(db_url, "SELECT to_regclass('public.premium_index')")[0][0] is None
    alembic(db_url, "0012")
    assert execute(db_url, "SELECT count(*) FROM carry_signals")[0][0] == 0
