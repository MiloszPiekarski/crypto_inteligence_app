"""Migracja 0026 (E13, rozmowa 08): alerty użytkowników (`db-migration-test`, Docker).

- zdarzenie alertu dostaje właściciela z reguły (także dla wierszy sprzed migracji);
- warunek reguły musi być obiektem z polem `type`, wyciszenie 1 min–7 dni;
- stan reguły, ustawienia (ciche godziny parą), kody Telegrama (tylko skrót SHA-256);
- wysłane dostarczenie ma czas wysłania; kanał ma język `pl` albo `en`;
- w dół i z powrotem w górę bez błędów.
Marker `migration`.
"""

from __future__ import annotations

import os
import uuid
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


def test_upgrade_backfills_owner_and_constraints(db_url: str) -> None:
    alembic(db_url, "0025")
    execute(db_url, """INSERT INTO "user" (id, name, email) VALUES ('u1', 'u1', 'u1@x.pl')""")
    rule = execute(
        db_url,
        "INSERT INTO alert_rules (public_id, user_id, condition) VALUES (%s, 'u1', %s) "
        "RETURNING alert_rule_id",
        (uuid.uuid4(), '{"type": "regime"}'),
    )[0][0]
    execute(
        db_url,
        "INSERT INTO alert_events (alert_rule_id, triggered_at, dedup_key, payload) "
        "VALUES (%s, now(), 'k-1', '{}')",
        (rule,),
    )
    alembic(db_url, "0026")
    assert execute(db_url, "SELECT user_id, messages FROM alert_events") == [("u1", {})]

    def bad(sql: str, params: Any = None) -> None:
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(db_url, sql, params)

    bad(
        "INSERT INTO alert_rules (public_id, user_id, condition) VALUES (%s, 'u1', '[1]')",
        (uuid.uuid4(),),
    )
    bad(
        "INSERT INTO alert_rules (public_id, user_id, condition) VALUES (%s, 'u1', '{\"op\": 1}')",
        (uuid.uuid4(),),
    )
    bad(
        "INSERT INTO alert_rules (public_id, user_id, condition, cooldown) "
        "VALUES (%s, 'u1', '{\"type\": \"flip\"}', interval '10 seconds')",
        (uuid.uuid4(),),
    )
    bad("INSERT INTO alert_settings (user_id, quiet_from) VALUES ('u1', 22)")
    bad("INSERT INTO alert_settings (user_id, hourly_limit) VALUES ('u1', 0)")
    bad(
        "INSERT INTO telegram_link_codes (code_hash, user_id, expires_at) "
        "VALUES ('123456', 'u1', now() + interval '10 minutes')"
    )
    bad("INSERT INTO alert_cursor (name, value) VALUES ('inne', 1)")
    channel = execute(
        db_url,
        "INSERT INTO notification_channels (public_id, user_id, kind, address, verified) "
        "VALUES (%s, 'u1', 'telegram', '1', true) RETURNING channel_id",
        (uuid.uuid4(),),
    )[0][0]
    bad(
        "INSERT INTO notification_channels (public_id, user_id, kind, address, language) "
        "VALUES (%s, 'u1', 'email', 'a@b', 'de')",
        (uuid.uuid4(),),
    )
    event = execute(db_url, "SELECT alert_event_id FROM alert_events")[0][0]
    bad(
        "INSERT INTO deliveries (alert_event_id, channel_id, status) VALUES (%s, %s, 'sent')",
        (event, channel),
    )
    execute(
        db_url, "INSERT INTO alert_settings (user_id, quiet_from, quiet_to) VALUES ('u1', 22, 7)"
    )
    execute(
        db_url,
        "INSERT INTO telegram_link_codes (code_hash, user_id, expires_at) "
        "VALUES (%s, 'u1', now() + interval '10 minutes')",
        ("a" * 64,),
    )
    execute(db_url, """DELETE FROM "user" WHERE id = 'u1'""")  # kaskada: dane użytkownika
    for table in ("alert_settings", "telegram_link_codes", "alert_events", "notification_channels"):
        assert execute(db_url, f"SELECT count(*) FROM {table}") == [(0,)]  # noqa: S608


def test_user_alert_data_not_readable_by_readonly(db_url: str) -> None:
    alembic(db_url, "0026")
    for table in (
        "alert_rules",
        "alert_events",
        "alert_rule_state",
        "alert_settings",
        "telegram_link_codes",
        "notification_channels",
        "deliveries",
    ):
        rows = execute(
            db_url, "SELECT has_table_privilege('goatcash_readonly', %s, 'SELECT')", (table,)
        )
        assert rows == [(False,)], table


def test_downgrade_and_upgrade_again(db_url: str) -> None:
    alembic(db_url, "0025", down=True)
    names = {r[0] for r in execute(db_url, "SELECT tablename FROM pg_tables")}
    assert "alert_settings" not in names
    assert "alert_rule_state" not in names
    assert execute(
        db_url, "SELECT has_table_privilege('goatcash_readonly', 'alert_rules', 'SELECT')"
    ) == [(True,)]  # stan sprzed migracji
    alembic(db_url, "0026")
    names = {r[0] for r in execute(db_url, "SELECT tablename FROM pg_tables")}
    assert {"alert_settings", "alert_rule_state", "telegram_link_codes", "alert_cursor"} <= names
