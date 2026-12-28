"""Mózg AI kontem `goatcash_brain` z prawdziwego `ensure-writer-role.sh brain` (ADR-0014 BA-17):
uprawnienia wystarczają do pracy i do `replay`, a poza dziennikiem konto nic nie widzi.
Marker `db` (Docker)."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, LiteralString

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

from goatcash.brain.__main__ import main
from goatcash.brain._impl.decision import MAX_HOLD_MS
from goatcash.brain._impl.news import Known, NewsItem, NewsRecord
from goatcash.brain._impl.service import URL_VAR
from goatcash.brain._impl.store import known_news, recent_daily, recent_news, save_news, save_team
from goatcash.brain.api import Brain, BrainLedger, Prices, Start, Stop

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)


@pytest.fixture(scope="module")
def admin() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ[URL_VAR] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield url


@pytest.fixture(scope="module")
def account(admin: str, tmp_path_factory: pytest.TempPathFactory) -> str:
    return writer_account(admin, tmp_path_factory.mktemp("brain-role"), "brain")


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


def test_votes_are_saved_with_their_entry(admin: str, account: str) -> None:
    """Głosy tylko przy istniejącym wpisie i jego sumie; odczyt pary nadpisany, głosy nie."""
    now = time.time_ns() // 1_000_000
    with psycopg.connect(account, autocommit=True) as conn:
        brain = Brain(BrainLedger(conn))
        entry = brain.state() or brain.run(Start(Decimal(10_000), now))
        latest: dict[str, dict[str, Any]] = {"BTC-USDT": {"as_of_ms": now, "readings": []}}
        save_team(conn, entry, {0: {"symbol": "ETH-USDT"}, 2: {"symbol": "ADA-USDT"}}, latest)
        save_team(conn, entry, {}, {"BTC-USDT": {"as_of_ms": now + 1, "readings": ["ż"]}})
        found = conn.execute("SELECT symbol, body FROM brain_team").fetchall()
        assert found == [("BTC-USDT", {"as_of_ms": now + 1, "readings": ["ż"]})]
        newer: dict[str, dict[str, Any]] = {"BTC-USDT": {"as_of_ms": now + 2, "readings": []}}
        for bad, error in (
            (entry, psycopg.errors.UniqueViolation),  # drugi raz to samo
            (replace(entry, seq=entry.seq + 5), psycopg.errors.ForeignKeyViolation),
        ):
            with pytest.raises(error):
                save_team(conn, bad, {0: {"symbol": "ETH-USDT"}}, newer)
        # nieudany zapis nie zostawia połowy: odczyt pary też jest stary
        assert conn.execute("SELECT symbol, body FROM brain_team").fetchall() == found
        assert brain.state() == entry
        # i odwrotnie: dobre głosy znikają razem z odczytem, którego baza nie przyjęła
        with pytest.raises(psycopg.errors.CheckViolation):
            save_team(conn, entry, {7: {"symbol": "ETH-USDT"}}, {"zła para": {"as_of_ms": now}})
        with psycopg.connect(admin) as root:
            rows = root.execute(
                "SELECT card, body FROM brain_evidence WHERE seq = %s ORDER BY card", (entry.seq,)
            ).fetchall()
        assert rows == [(0, {"symbol": "ETH-USDT"}), (2, {"symbol": "ADA-USDT"})]
        # limit czasu głosów nie zostaje w połączeniu mózgu
        assert conn.execute("SHOW statement_timeout").fetchone() != ("5s",)


def test_saved_votes_are_frozen_even_for_the_owner(admin: str, account: str) -> None:
    """Blokada zmian działa także dla właściciela bazy; głosy tylko do prawdziwego wpisu."""
    with psycopg.connect(account, autocommit=True) as conn:
        entry = Brain(BrainLedger(conn)).run(Prices((), (), time.time_ns() // 1_000_000))
        save_team(conn, entry, {0: {"symbol": "ETH-USDT"}}, {})
    changes: tuple[LiteralString, ...] = (
        "UPDATE brain_evidence SET body = '{}'",
        "DELETE FROM brain_evidence",
        "TRUNCATE brain_evidence",
    )
    with psycopg.connect(admin, autocommit=True) as conn:
        for sql in changes:
            with pytest.raises(psycopg.errors.RaiseException, match="tylko do dopisywania"):
                conn.execute(sql)
        for digest, card in ((entry.digest, 1_000), ("f" * 64, 1)):
            with pytest.raises(psycopg.errors.IntegrityError):
                conn.execute(
                    "INSERT INTO brain_evidence (portfolio, seq, card, digest, body) "
                    "VALUES (%s, %s, %s, %s, '{}')",
                    (entry.portfolio, entry.seq, card, digest),
                )


def test_brain_reads_news_that_only_another_account_can_write(admin: str, account: str) -> None:
    now = time.time_ns() // 1_000_000
    record = NewsRecord(
        trust="press",
        coins=("SOL-USDT",),
        event="outage",
        lean="down",
        strength=3,
        urgent=True,
        agree=5,
    )
    items = [
        NewsItem("theblock", f"Solana halts {ms}", "", now - ms, now)
        for ms in (0, MAX_HOLD_MS - 60_000, MAX_HOLD_MS + 1)
    ]
    with psycopg.connect(admin, autocommit=True) as root:
        for item in (*items, items[0]):  # drugi raz to samo: bez błędu i bez kopii
            save_news(root, item, record)
        root.execute(
            "INSERT INTO brain_news (key, source, title, published_at, received_at, body) "
            "VALUES (repeat('b', 64), 'theblock', 'zepsuty', now() - interval '1 minute', now(), "
            '\'{"event": "x"}\')'
        )
        for sql in ("UPDATE brain_news SET body = '{}'", "DELETE FROM brain_news"):
            with pytest.raises(psycopg.errors.RaiseException, match="tylko do dopisywania"):
                root.execute(sql)
    with psycopg.connect(account, autocommit=True) as conn:
        found = recent_news(conn, now)
        assert found == (Known(now, record), Known(now - MAX_HOLD_MS + 60_000, record))
        assert known_news(conn, [items[0].key, "c" * 64]) == {items[0].key}


def test_brain_reads_only_the_two_daily_series(admin: str, account: str) -> None:
    today = time.time_ns() // 86_400_000_000_000
    with psycopg.connect(admin, autocommit=True) as root:
        for source, series, asset, back in (
            ("alternative", "fng", "", 0),
            ("defillama", "stable_usd", "", 1),
            ("defillama", "stable_usd", "", 30),
            ("coinmetrics", "AdrActCnt", "BTC", 2),
        ):
            root.execute(
                "INSERT INTO ext_daily (source, series, asset, day, value, first_value) "
                "VALUES (%s, %s, %s, CURRENT_DATE - %s::int, 7, 7)",
                (source, series, asset, back),
            )
    with psycopg.connect(account, autocommit=True) as conn:
        assert recent_daily(conn) == {"fng": {today: 7.0}, "stable_usd": {today - 1: 7.0}}


FORBIDDEN: tuple[LiteralString, ...] = (
    "INSERT INTO brain_requests (kind, requested_by) VALUES ('stop', gen_random_uuid())",
    "UPDATE brain_requests SET kind = 'stop'",
    "DELETE FROM brain_requests",
    "INSERT INTO brain_news (key, source, title, published_at, received_at, body) "
    "VALUES (repeat('a', 64), 'theblock', 'x', now(), now(), '{}')",
    "UPDATE brain_news SET body = '{}'",
    "DELETE FROM brain_news",
    "SELECT first_value FROM ext_daily",
    "UPDATE ext_daily SET value = 1",
    "SELECT body FROM brain_evidence",
    "UPDATE brain_evidence SET body = '{}'",
    "DELETE FROM brain_evidence",
    "DELETE FROM brain_team",
    "UPDATE brain_team SET symbol = 'X'",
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


def test_at_most_four_connections(account: str) -> None:
    held = [psycopg.connect(account) for _ in range(4)]
    try:
        with pytest.raises(psycopg.OperationalError, match="too many connections"):
            psycopg.connect(account)
    finally:
        for conn in held:
            conn.close()
