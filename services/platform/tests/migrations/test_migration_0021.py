"""Migracja 0021 (pełny E6, rozmowa 02): kolumny i indeksy wtyczek TOTP i passkey Better Auth
(bramka G2 `db-migration-test`, Docker).

- w górę z wierszem `two_factor`: nowe kolumny dostają wartości domyślne (zweryfikowany,
  0 złych kodów, bez blokady), indeksy `secret`, `userId` i `credentialID` są w bazie;
- w dół: kolumny i indeksy znikają, wiersz zostaje; z powrotem w górę bez błędów.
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


def indexes(db_url: str) -> set[str]:
    rows = execute(
        db_url,
        "SELECT indexname FROM pg_indexes WHERE tablename IN ('two_factor', 'passkey')",
    )
    return {r[0] for r in rows}


def tf_columns(db_url: str) -> set[str]:
    rows = execute(
        db_url,
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'two_factor'",
    )
    return {r[0] for r in rows}


NEW = {"verified", "failedVerificationCount", "lockedUntil"}
IDX = {"two_factor_secret", "two_factor_user_id", "passkey_user_id", "passkey_credential_id"}


def test_upgrade_keeps_rows_and_adds_defaults(db_url: str) -> None:
    alembic(db_url, "0020")
    execute(db_url, "INSERT INTO \"user\" (id, name, email) VALUES ('u1', 'u1', 'u1@x.test')")
    execute(
        db_url,
        'INSERT INTO two_factor (id, secret, "backupCodes", "userId") '
        "VALUES ('t1', 's', 'b', 'u1')",
    )
    assert NEW.isdisjoint(tf_columns(db_url))
    alembic(db_url, "0021")
    assert tf_columns(db_url) >= NEW
    assert indexes(db_url) >= IDX
    assert execute(
        db_url, 'SELECT verified, "failedVerificationCount", "lockedUntil" FROM two_factor'
    ) == [(True, 0, None)]


def test_downgrade_and_upgrade_again(db_url: str) -> None:
    alembic(db_url, "0020", down=True)
    assert NEW.isdisjoint(tf_columns(db_url))
    assert IDX.isdisjoint(indexes(db_url))
    assert execute(db_url, "SELECT id FROM two_factor") == [("t1",)]
    alembic(db_url, "0021")
    assert indexes(db_url) >= IDX
