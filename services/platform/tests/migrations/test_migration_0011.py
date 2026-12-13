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
KEY = "signal:01a24613-4e00-7fe9-9d3a-299511a2fd6f:active"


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
    alembic(db_url, "0011")
    return db_url


def insert(db_url: str, key: str, body: str = "treść", channel: str = "telegram") -> None:
    execute(
        db_url,
        "INSERT INTO notifications (event_key, channel, body) VALUES (%s, %s, %s)",
        (key, channel, body),
    )


def test_valid_rows_and_unique_key(migrated: str) -> None:
    insert(migrated, KEY)
    insert(migrated, "brief:2026-12-13")
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(migrated, KEY)


@pytest.mark.parametrize(
    ("key", "body", "channel"),
    [
        ("signal:x:active", "t", "telegram"),
        ("brief:13.12.2026", "t", "telegram"),
        ("inne", "t", "telegram"),
        ("brief:2026-12-14", "", "telegram"),
        ("brief:2026-12-15", "x" * 4001, "telegram"),
        ("brief:2026-12-16", "t", "email"),
    ],
)
def test_bad_rows_rejected(migrated: str, key: str, body: str, channel: str) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        insert(migrated, key, body, channel)


def test_sent_requires_claim(migrated: str) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, "UPDATE notifications SET sent_at = now() WHERE event_key = %s", (KEY,))


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0010", down=True)
    assert execute(db_url, "SELECT to_regclass('public.notifications')")[0][0] is None
    alembic(db_url, "0011")
    assert execute(db_url, "SELECT count(*) FROM notifications")[0][0] == 0
