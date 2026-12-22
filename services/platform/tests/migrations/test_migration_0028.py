"""Migracja 0028 (E13, rozmowa 08): zdarzenia alertów bez reguły (`db-migration-test`, Docker).

- `kind` tylko `rule`, `group`, `digest`, `system`; zdarzenie `rule` wymaga reguły, inne nie;
- w dół (zdarzenia bez reguły usunięte, kolumna z powrotem NOT NULL) i znów w górę.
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


def test_kinds_and_rule_requirement(db_url: str) -> None:
    alembic(db_url, "0028")
    execute(db_url, """INSERT INTO "user" (id, name, email) VALUES ('u1', 'u1', 'u1@x.pl')""")
    ins = (
        "INSERT INTO alert_events (user_id, kind, triggered_at, dedup_key, payload) "
        "VALUES ('u1', %s, now(), %s, '{}')"
    )
    for kind in ("group", "digest", "system"):
        execute(db_url, ins, (kind, f"k-{kind}"))
    for kind, key in (("rule", "k-rule"), ("inne", "k-inne")):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(db_url, ins, (kind, key))


def test_downgrade_removes_rule_less_events_and_upgrade_again(db_url: str) -> None:
    alembic(db_url, "0027", down=True)
    assert execute(db_url, "SELECT count(*) FROM alert_events") == [(0,)]
    alembic(db_url, "0028")
    assert execute(
        db_url,
        "SELECT column_default FROM information_schema.columns "
        "WHERE table_name = 'alert_events' AND column_name = 'kind'",
    ) == [("'rule'::text",)]
