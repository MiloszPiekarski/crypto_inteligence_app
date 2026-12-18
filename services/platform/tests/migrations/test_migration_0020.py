"""Migracja 0020 (pełny E6, rozmowa 02): profil ryzyka, blokada, zgody, strażnik roli admin
(bramka G2 `db-migration-test`, Docker).

- w górę z danymi: istniejący profil zostaje (nowe kolumny NULL), zgody zapisują się z wersją,
  usunięcie użytkownika kasuje je kaskadowo, zły rodzaj zgody i za długa nazwa są odrzucane;
- strażnik roli: konto `goatcash_users` nie nadaje i nie odbiera roli `admin`, a zmienia
  `user` ↔ `pro_tester`; właściciel tabeli (migracje) nadaje `admin`;
- w dół: tabela zgód i kolumny znikają, profil zostaje; z powrotem w górę bez błędów.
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
    if url := os.environ.get("GOATCASH_TEST_MIGRATION_DB_URL"):  # pusta baza, tylko lokalnie
        yield url
        return
    with PostgresContainer(IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


def alembic(db_url: str, target: str, *, down: bool = False) -> None:
    cfg = Config(str(PLATFORM / "alembic.ini"))
    os.environ["GOATCASH_DATABASE_URL"] = db_url.replace("postgresql://", "postgresql+psycopg://")
    if down:
        command.downgrade(cfg, target)
    else:
        command.upgrade(cfg, target)


def execute(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


def columns(db_url: str) -> set[str]:
    rows = execute(
        db_url, "SELECT column_name FROM information_schema.columns WHERE table_name = 'profiles'"
    )
    return {r[0] for r in rows}


def add_user(db_url: str, user_id: str) -> None:
    execute(
        db_url,
        'INSERT INTO "user" (id, name, email) VALUES (%s, %s, %s)',
        (user_id, user_id, f"{user_id}@example.test"),
    )
    execute(
        db_url,
        "INSERT INTO profiles (user_id, public_id) VALUES (%s, gen_random_uuid())",
        (user_id,),
    )


def test_upgrade_keeps_profile_and_adds_consents(db_url: str) -> None:
    alembic(db_url, "0019")
    add_user(db_url, "u1")
    alembic(db_url, "0020")
    assert {"risk_profile", "blocked_at"} <= columns(db_url)
    assert execute(db_url, "SELECT role, risk_profile, blocked_at FROM profiles") == [
        ("user", None, None)
    ]
    execute(
        db_url,
        "INSERT INTO consents (user_id, kind, version, granted) VALUES (%s, %s, %s, %s)",
        ("u1", "prywatnosc", "2026-12-17", True),
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(
            db_url,
            "INSERT INTO consents (user_id, kind, version, granted) VALUES ('u1', 'x', 'v', true)",
        )
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(db_url, "UPDATE profiles SET display_name = repeat('a', 61)")
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(db_url, "UPDATE profiles SET risk_profile = 'hazard'")
    add_user(db_url, "u2")
    execute(
        db_url,
        "INSERT INTO consents (user_id, kind, version, granted) "
        "VALUES ('u2', 'powiadomienia', 'v', true)",
    )
    execute(db_url, "DELETE FROM \"user\" WHERE id = 'u2'")
    assert execute(db_url, "SELECT user_id FROM consents") == [("u1",)]


def test_admin_role_guard(db_url: str) -> None:
    execute(
        db_url,
        "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'goatcash_users') "
        "THEN CREATE ROLE goatcash_users; END IF; END $$",
    )
    execute(db_url, "GRANT SELECT, UPDATE (role, blocked_at) ON profiles TO goatcash_users")
    add_user(db_url, "u3")
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("SET ROLE goatcash_users")
        conn.execute("UPDATE profiles SET role = 'pro_tester' WHERE user_id = 'u3'")
        conn.execute("UPDATE profiles SET role = 'user' WHERE user_id = 'u3'")
        with pytest.raises(psycopg.errors.RaiseException):
            conn.execute("UPDATE profiles SET role = 'admin' WHERE user_id = 'u3'")
    execute(db_url, "UPDATE profiles SET role = 'admin' WHERE user_id = 'u3'")  # właściciel
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("SET ROLE goatcash_users")
        with pytest.raises(psycopg.errors.RaiseException):
            conn.execute("UPDATE profiles SET role = 'user' WHERE user_id = 'u3'")
        with pytest.raises(psycopg.errors.RaiseException):
            conn.execute("UPDATE profiles SET blocked_at = now() WHERE user_id = 'u3'")
        conn.execute("UPDATE profiles SET blocked_at = now() WHERE user_id = 'u1'")
    assert execute(db_url, "SELECT role FROM profiles WHERE user_id = 'u3'") == [("admin",)]


def test_downgrade_drops_and_upgrades_again(db_url: str) -> None:
    alembic(db_url, "0019", down=True)
    assert {"risk_profile", "blocked_at"}.isdisjoint(columns(db_url))
    assert execute(db_url, "SELECT to_regclass('consents')") == [(None,)]
    assert {r[0] for r in execute(db_url, "SELECT user_id FROM profiles")} == {"u1", "u3"}
    alembic(db_url, "0020")
    assert {"risk_profile", "blocked_at"} <= columns(db_url)
