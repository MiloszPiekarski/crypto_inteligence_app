"""Migracja 0009 (rozszerzenie 07.12.2026, G6p2): kolumny `alg` i `crv` w `jwks` dla wtyczki
`jwt` Better Auth (bramka G2 `db-migration-test`, Docker).

- w górę z kluczem w tabeli: istniejący wiersz zostaje, nowe kolumny są NULL, a nowy klucz
  zapisuje się z `alg` i `crv`;
- w dół: kolumny znikają, klucze zostają; z powrotem w górę bez błędów.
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
        db_url, "SELECT column_name FROM information_schema.columns WHERE table_name = 'jwks'"
    )
    return {r[0] for r in rows}


def test_upgrade_keeps_keys_and_adds_nullable_columns(db_url: str) -> None:
    alembic(db_url, "0008")
    assert {"alg", "crv"}.isdisjoint(columns(db_url))
    execute(
        db_url,
        'INSERT INTO jwks (id, "publicKey", "privateKey", "createdAt") VALUES (%s, %s, %s, now())',
        ("k1", "pub", "priv"),
    )
    alembic(db_url, "0009")
    assert {"alg", "crv"} <= columns(db_url)
    assert execute(db_url, "SELECT id, alg, crv FROM jwks") == [("k1", None, None)]
    execute(
        db_url,
        'INSERT INTO jwks (id, "publicKey", "privateKey", "createdAt", alg, crv) '
        "VALUES (%s, %s, %s, now(), %s, %s)",
        ("k2", "pub", "priv", "EdDSA", "Ed25519"),
    )
    assert execute(db_url, "SELECT alg, crv FROM jwks WHERE id = 'k2'") == [("EdDSA", "Ed25519")]


def test_downgrade_drops_columns_keeps_keys_and_upgrades_again(db_url: str) -> None:
    alembic(db_url, "0008", down=True)
    assert {"alg", "crv"}.isdisjoint(columns(db_url))
    assert {r[0] for r in execute(db_url, "SELECT id FROM jwks")} == {"k1", "k2"}
    alembic(db_url, "0009")
    assert {"alg", "crv"} <= columns(db_url)
