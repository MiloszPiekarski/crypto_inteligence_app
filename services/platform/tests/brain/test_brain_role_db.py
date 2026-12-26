"""Mózg AI kontem `goatcash_brain` z prawdziwego `ensure-writer-role.sh brain` (ADR-0014 BA-17):
uprawnienia wystarczają do pracy i do `replay`, a poza dziennikiem konto nic nie widzi.
Marker `db` (Docker)."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import LiteralString

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

from goatcash.brain.__main__ import main
from goatcash.brain._impl.service import URL_VAR
from goatcash.brain.api import Brain, BrainLedger, Prices, Start, Stop

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)


@pytest.fixture(scope="module")
def account(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ[URL_VAR] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield writer_account(url, tmp_path_factory.mktemp("brain-role"), "brain")


def test_account_is_enough_for_the_ledger_and_replay(
    account: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    now = time.time_ns() // 1_000_000
    with psycopg.connect(account, autocommit=True) as conn:
        brain = Brain(BrainLedger(conn))
        brain.run(Start(Decimal(10_000), now))
        brain.run(Prices((), (), now))
        state = brain.stop(Stop("próba", "właściciel", flatten=True, at_ms=now))
        assert state.seq == 3
        assert state.guard.halt is not None
    monkeypatch.setenv(URL_VAR, account)
    assert main(["replay", "--head", state.digest]) == 0
    assert f"ostatnia suma {state.digest}" in capsys.readouterr().out


FORBIDDEN: tuple[LiteralString, ...] = (
    "UPDATE brain_ledger SET body = body",
    "DELETE FROM brain_ledger",
    "TRUNCATE brain_ledger",
    "INSERT INTO brain_ledger (portfolio, seq, kind, prev_digest, body, digest, created_at) "
    "VALUES ('shadow', 9, 'stop', '', '', '', now())",
    'SELECT email FROM "user"',
    "SELECT * FROM assets",
    "SELECT * FROM signals",
    "INSERT INTO notifications (event_key, channel, body) VALUES ('brief:2026-12-24', 't', 'x')",
    "INSERT INTO bot.order_intents DEFAULT VALUES",
    "UPDATE bot.kill_switches SET engaged = false",
    "SELECT api_key_enc FROM bot.exchange_connections",
    "ALTER TABLE brain_ledger DISABLE TRIGGER ALL",
    "CREATE ROLE obcy",
    "SET ROLE goatcash_app",
    "CREATE TABLE public.obca (a int)",
)


@pytest.mark.parametrize("sql", FORBIDDEN)
def test_account_can_do_nothing_else(account: str, sql: LiteralString) -> None:
    with (
        psycopg.connect(account, autocommit=True) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute(sql)


def test_at_most_three_connections(account: str) -> None:
    held = [psycopg.connect(account) for _ in range(3)]
    try:
        with pytest.raises(psycopg.OperationalError, match="too many connections"):
            psycopg.connect(account)
    finally:
        for conn in held:
            conn.close()
