"""Dziennik mózgu w Postgresie (migracja 0031): porównaj i zamień, tylko dopisywanie (BA2, N2;
w dół i znów w górę).

Marker `migration` (Docker)."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import LiteralString

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.bot_core.api import CoinQuality, MarketState
from goatcash.brain.__main__ import main
from goatcash.brain._impl import store
from goatcash.brain._impl.ledger import chain_digest, execute
from goatcash.brain.api import (
    Brain,
    BrainLedger,
    ChangeLimit,
    CycleInput,
    JournalError,
    Opportunity,
    Prices,
    ReduceRisk,
    Regime,
    Row,
    StaleStateError,
    Start,
    State,
    Stop,
    verify,
)

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
INSERT: LiteralString = (
    "INSERT INTO brain_ledger (portfolio, seq, kind, prev_digest, body, digest) "
    "VALUES (%s, %s, %s, %s, %s, %s)"
)
D = Decimal
MIN = 60_000
NOW = time.time_ns() // 1_000_000  # `replay` porównuje chwile wpisów z zegarem bazy
CALM = MarketState(1_000, D("0.001"), D("1.0002"), exchange_ok=True)
OPP = Opportunity(
    exchange="okx",
    market="perp",
    symbol="ETH-USDT",
    family="breakout",
    horizon="1h",
    direction="long",
    decided_ms=NOW - 5_000,
    reference=D(100),
    stop=D(95),
    target_r=D(2),
    max_minutes=750,
    assessment=None,
    model=None,
    std_r=None,
    cost_fraction=D(0),
    beta_btc=D(1),
    group="l1",
    price_step=D("0.01"),
    lot_step=D("0.001"),
    min_notional=D(5),
    quality=CoinQuality(True, D(500_000_000), 3000, volume_credible=True),
)
STOP = Stop("test", "owner", flatten=False, at_ms=NOW)


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


def alembic(url: str, target: str, *, down: bool = False) -> None:
    os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
    cfg = Config(str(PLATFORM / "alembic.ini"))
    (command.downgrade if down else command.upgrade)(cfg, target)


@pytest.fixture
def url(server: str) -> str:
    """Pusta tabela w każdym teście; przy okazji migracja w dół i znów w górę."""
    alembic(server, "0031")
    alembic(server, "0030", down=True)
    alembic(server, "0031")
    return server


def connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, autocommit=True)


def build(state: State) -> CycleInput:
    """Cykl w następnej minucie po ostatnim."""
    now = max(NOW, state.times.at_ms, (state.times.cycle_ms // MIN + 1) * MIN)
    regime = Regime("calm_up", D("0.9"), now, "rg")
    opp = replace(OPP, decided_ms=now - 5_000)
    return CycleInput(now, regime, CALM, state.guard, state.book, state.desk.positions(), (opp,))


@pytest.fixture(autouse=True)
def far_ahead(monkeypatch: pytest.MonkeyPatch) -> None:
    """Testy zapisują wiele minut naraz, więc wyprzedzają zegar bazy."""
    monkeypatch.setattr(store, "MAX_WRITE_GAP_MS", 60 * MIN)


def put(conn: psycopg.Connection, row: Row) -> None:
    conn.execute(INSERT, (row.portfolio, row.seq, row.kind, row.prev_digest, row.body, row.digest))


def test_state_lives_only_in_the_ledger(url: str) -> None:
    with connect(url) as conn:
        brain = Brain(BrainLedger(conn))
        assert brain.state() is None
        with pytest.raises(JournalError, match="bez wpisu"):
            brain.cycle(build)
        brain.run(Start(D(10_000), NOW))
        after, output = brain.cycle(build)
        assert output.cards[0].accepted
        brain.run(Prices((), (), NOW + 1))
        brain.run(ReduceRisk("owner", NOW + 1))
        stopped = brain.stop(STOP)
    with connect(url) as conn:  # nowy proces po restarcie widzi to samo
        ledger = BrainLedger(conn)
        assert Brain(ledger).state() == stopped
        rows = list(ledger.rows("shadow"))
        assert [r.seq for r in rows] == [1, 2, 3, 4, 5]
        assert rows[1].digest == after.digest
        assert verify(rows, head=stopped.digest).state == stopped
        assert not Brain(ledger).cycle(build)[1].cards[0].accepted


def test_cycle_overtaken_by_a_stop_is_lost_with_its_approvals(url: str) -> None:
    with connect(url) as mine, connect(url) as owner:
        brain = Brain(BrainLedger(mine))
        brain.run(Start(D(10_000), NOW))

        def slow(state: State) -> CycleInput:
            Brain(BrainLedger(owner)).stop(STOP)
            return build(state)

        with pytest.raises(StaleStateError):
            brain.cycle(slow)
        state = brain.state()
        assert state is not None
        assert (state.seq, state.guard.halt is not None) == (2, True)


def test_stop_gets_through_a_busy_ledger(url: str) -> None:
    """Zatrzymanie wchodzi mimo cykli zapisujących bez przerwy; łańcuch zostaje cały."""
    with connect(url) as conn:
        Brain(BrainLedger(conn)).run(Start(D(10_000), NOW))
    halted, wrote = threading.Event(), [0, 0]

    def worker(i: int) -> None:
        with connect(url) as conn:
            brain = Brain(BrainLedger(conn))
            while not halted.is_set():
                try:
                    brain.cycle(build)
                    wrote[i] += 1
                except StaleStateError:
                    continue

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    try:
        with connect(url) as conn:
            deadline = time.monotonic() + 30
            while sum(wrote) < 10:
                assert time.monotonic() < deadline, "cykle nie zapisują"
                time.sleep(0.005)
            stopped = Brain(BrainLedger(conn)).stop(STOP)
    finally:
        halted.set()
        for t in threads:
            t.join(timeout=30)
    assert stopped.guard.halt is not None
    with connect(url) as conn:
        rows = list(BrainLedger(conn).rows("shadow"))
    done = verify(rows)
    assert len(rows) == sum(wrote) + 2
    assert done.state is not None
    assert done.state.guard.halt == stopped.guard.halt


def test_database_refuses_what_does_not_follow(url: str) -> None:
    first, state = execute("shadow", None, Start(D(10_000), NOW))
    second, _ = execute("shadow", state, STOP)
    bad = [
        (second, psycopg.errors.SerializationFailure),  # przed pierwszym
        (replace(first, digest="0" * 64), psycopg.errors.CheckViolation),
        (replace(first, body=first.body + " "), psycopg.errors.CheckViolation),
        (replace(first, kind="prices"), psycopg.errors.CheckViolation),
        (replace(first, portfolio="paper"), psycopg.errors.CheckViolation),
    ]
    with connect(url) as conn:
        for row, error in bad:
            with pytest.raises(error):
                put(conn, row)
        put(conn, first)
        gap = replace(second, seq=3)
        foreign = replace(second, prev_digest="a" * 64, digest=chain_digest("a" * 64, second.body))
        for row in (gap, foreign):
            with pytest.raises(psycopg.errors.SerializationFailure):
                put(conn, row)
        with pytest.raises(psycopg.errors.UniqueViolation):
            put(conn, first)
        put(conn, second)
        assert conn.execute("SELECT count(*) FROM brain_ledger").fetchone() == (2,)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE brain_ledger SET body = body",
        "DELETE FROM brain_ledger",
        "TRUNCATE brain_ledger",
    ],
)
def test_entries_cannot_be_changed_or_removed(url: str, sql: LiteralString) -> None:
    with connect(url) as conn:
        Brain(BrainLedger(conn)).run(Start(D(10_000), NOW))
        with pytest.raises(psycopg.errors.RaiseException, match="tylko do dopisywania"):
            conn.execute(sql)


def test_readonly_account_reads_and_cannot_write(url: str) -> None:
    with connect(url) as conn:
        Brain(BrainLedger(conn)).run(Start(D(10_000), NOW))
        conn.execute("SET ROLE goatcash_readonly")
        ledger = BrainLedger(conn)
        assert ledger.last("shadow") is not None
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            Brain(ledger).stop(STOP)


def test_replay_command(
    url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GOATCASH_DATABASE_URL", url)
    assert main(["replay"]) == 4
    assert "pusty" in capsys.readouterr().out
    with connect(url) as conn:
        brain = Brain(BrainLedger(conn))
        first = brain.run(Start(D(10_000), NOW))
        brain.cycle(build)
        assert main(["replay"]) == 0
        assert "ZGODNY: 2 wpisów, policzone od nowa 2" in capsys.readouterr().out
        assert main(["replay", "--head", first.digest]) == 1
        # czas minął po pierwszym wpisie: kod 3 i suma, od której idzie reszta
        capsys.readouterr()
        assert main(["replay", "--seconds", "-1"]) == 3
        out = capsys.readouterr().out
        assert out.startswith("CZĘŚĆ ZGODNA: 1 wpisów")
        assert f"ostatnia suma {first.digest}\n" in out
        assert main(["replay", "--seconds", "60", "--checked-to", first.digest]) == 0
        assert "policzone od nowa 1, sprawdzone wcześniej starą wersją 1" in capsys.readouterr().out
        with pytest.raises(SystemExit):
            main(["replay", "--seconds", "1", "--head", first.digest])
        # administrator bazy może wyłączyć wyzwalacz; podmianę wykrywa odtworzenie
        conn.execute("ALTER TABLE brain_ledger DISABLE TRIGGER brain_ledger_frozen")
        conn.execute(
            "UPDATE brain_ledger SET kind = 'prices' WHERE portfolio = 'shadow' AND seq = 2"
        )
    assert main(["replay"]) == 1
    assert "NIEZGODNY" in capsys.readouterr().out


def test_replay_without_database_says_so_without_the_address(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GOATCASH_DATABASE_URL", raising=False)
    assert main(["replay"]) == 2
    monkeypatch.setenv("GOATCASH_DATABASE_URL", "postgresql://konto:tajne@127.0.0.1:1/x")
    assert main(["replay"]) == 2
    assert "tajne" not in "".join(capsys.readouterr())
    assert main([]) == 2


def test_ledger_needs_autocommit(url: str) -> None:
    with psycopg.connect(url) as conn, pytest.raises(ValueError, match="autocommit"):
        BrainLedger(conn)


def test_replay_sees_a_backdated_entry(
    url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """R3: łańcuch jest poprawny, ale chwila wpisu nie zgadza się z zegarem bazy."""
    monkeypatch.setenv("GOATCASH_DATABASE_URL", url)
    day = 86_400_000
    first, state = execute("shadow", None, Start(D(10_000), NOW - 2 * day))
    loose, _ = execute(
        "shadow", state, ChangeLimit("risk_per_trade", D("0.01"), "owner", NOW - day)
    )
    with connect(url) as conn:
        put(conn, first)
        put(conn, loose)
    assert main(["replay"]) == 1
    assert "wpis 1 ma inną chwilę niż zegar bazy" in capsys.readouterr().out


def test_clock_of_the_database_decides(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """U3: chwilę polecenia podaje baza, a wpis z obcego zegara nie wchodzi."""
    monkeypatch.setattr(store, "MAX_WRITE_GAP_MS", MIN)
    now = time.time_ns() // 1_000_000
    with connect(url) as conn:
        ledger = BrainLedger(conn)
        assert abs(ledger.now_ms() - now) < 30_000
        brain = Brain(ledger)
        with pytest.raises(store.ClockError):
            brain.run(Start(D(10_000), now + 2 * MIN))
        brain.run(Start(D(10_000), ledger.now_ms()))
        state = brain.run(ReduceRisk("wła\0sciciel", now + 86_400_000))
        assert abs(state.times.at_ms - now) < 30_000
    monkeypatch.setenv("GOATCASH_DATABASE_URL", url)
    assert main(["replay"]) == 0
