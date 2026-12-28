"""Prośby właściciela i polecenie `owner` (BA8) prawdziwymi kontami `goatcash_desk` (panel)
i `goatcash_brain` (mózg) z `ensure-writer-role.sh`. Marker `db` (Docker)."""

from __future__ import annotations

import asyncio
import os
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, LiteralString, cast
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

from goatcash.brain.__main__ import main
from goatcash.brain._impl import owner
from goatcash.brain._impl.owner import run_requests, watch_requests
from goatcash.brain._impl.service import URL_VAR, stopped
from goatcash.brain.api import (
    Brain,
    BrainLedger,
    Prices,
    ReduceRisk,
    StaleStateError,
    Start,
    State,
    Stop,
    verify,
)

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
WHO = UUID("6f0f3a6e-0000-4000-8000-000000000001")
ASK: LiteralString = "INSERT INTO brain_requests (kind, requested_by) VALUES (%s, %s)"


@pytest.fixture(scope="module")
def accounts(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, str, str]]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ[URL_VAR] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        folder = tmp_path_factory.mktemp("owner")
        yield url, writer_account(url, folder, "brain"), writer_account(url, folder, "desk")


class Desk:
    """Panel, mózg i superużytkownik (tylko do przestawiania dat w teście)."""

    def __init__(self, accounts: tuple[str, str, str]) -> None:
        self.urls = accounts
        self.admin, self.brain_conn, self.panel = (
            psycopg.connect(u, autocommit=True) for u in accounts
        )
        self.brain = Brain(BrainLedger(self.brain_conn))

    def ask(self, kind: str) -> None:
        self.panel.execute(ASK, (kind, WHO))

    def age(self, minutes: int) -> None:
        """Czekające prośby są starsze o tyle minut."""
        self.admin.execute("ALTER TABLE brain_requests DISABLE TRIGGER USER")
        self.admin.execute(
            "UPDATE brain_requests SET created_at = created_at - make_interval(mins => %s) "
            "WHERE done_at IS NULL",
            (minutes,),
        )
        self.admin.execute("ALTER TABLE brain_requests ENABLE TRIGGER USER")

    def waiting(self) -> list[int]:
        rows = self.panel.execute("SELECT id FROM brain_requests WHERE done_at IS NULL ORDER BY id")
        return [number for (number,) in rows.fetchall()]

    def outcomes(self) -> list[tuple[Any, ...]]:
        return self.panel.execute("SELECT kind, outcome FROM brain_requests ORDER BY id").fetchall()

    def state(self) -> State:
        found = self.brain.state()
        assert found is not None
        return found

    def start(self) -> None:
        self.brain.run(Start(Decimal(10_000), self.brain.now_ms()))


@pytest.fixture
def desk(accounts: tuple[str, str, str], monkeypatch: pytest.MonkeyPatch) -> Iterator[Desk]:
    monkeypatch.setenv(URL_VAR, accounts[1])
    found = Desk(accounts)
    tables = "brain_ledger, brain_evidence, brain_requests"
    for table in tables.split(", "):
        found.admin.execute(f"ALTER TABLE {table} DISABLE TRIGGER USER".encode())
    found.admin.execute(f"TRUNCATE {tables}".encode())
    for table in tables.split(", "):
        found.admin.execute(f"ALTER TABLE {table} ENABLE TRIGGER USER".encode())
    yield found
    for conn in (found.admin, found.brain_conn, found.panel):
        conn.close()


def test_stop_from_the_panel_reaches_the_ledger_once(desk: Desk) -> None:
    desk.start()
    desk.ask("stop_flatten")
    assert run_requests(desk.brain_conn) == 1
    assert run_requests(desk.brain_conn) == 0
    state = desk.state()
    assert state.seq == 2
    assert state.guard.halt is not None
    assert (state.guard.halt.by, state.guard.halt.flatten) == (f"panel:{WHO}", True)
    assert desk.outcomes() == [("stop_flatten", "done")]
    assert verify(BrainLedger(desk.brain_conn).rows("shadow")).replayed == 2


def test_stop_works_before_the_first_cycle_and_goes_first(desk: Desk) -> None:
    desk.ask("reduce_risk")
    desk.ask("stop")
    assert run_requests(desk.brain_conn) == 2
    rows = desk.panel.execute("SELECT kind FROM brain_ledger ORDER BY seq").fetchall()
    assert rows == [("start",), ("stop",), ("reduce_risk",)]
    before, after = Decimal("0.005"), desk.state().book.active.risk_per_trade
    assert after == before / 2


def test_old_stop_works_but_old_reduce_risk_does_not(desk: Desk) -> None:
    desk.start()
    desk.ask("stop")
    desk.ask("reduce_risk")
    desk.age(16)
    assert run_requests(desk.brain_conn) == 1
    assert desk.outcomes() == [("stop", "done"), ("reduce_risk", "expired")]
    desk.ask("reduce_risk")
    desk.age(14)
    assert run_requests(desk.brain_conn) == 1


def test_restart_cancels_earlier_requests_only(
    desk: Desk, capsys: pytest.CaptureFixture[str]
) -> None:
    desk.start()
    desk.brain.stop(Stop("próba", "właściciel", flatten=False, at_ms=0))
    desk.ask("stop")
    assert main(["owner", "restart"]) == 1  # czeka prośba, której właściciel mógł nie widzieć
    out = capsys.readouterr().out
    (number,) = desk.waiting()
    assert f"{number}: zatrzymaj, " in out
    assert f"--drop-requests {number}." in out
    assert main(["owner", "restart", "--drop-requests", str(number + 1)]) == 1  # inny numer
    assert desk.state().guard.halt is not None
    assert desk.waiting() == [number]
    capsys.readouterr()
    assert main(["owner", "restart", "--drop-requests", str(number)]) == 0
    assert capsys.readouterr().out.startswith("Wznowiono.")
    assert desk.state().guard.halt is None
    assert run_requests(desk.brain_conn) == 0
    assert desk.outcomes() == [("stop", "superseded")]
    desk.ask("stop")  # późniejsza prośba działa
    assert run_requests(desk.brain_conn) == 1
    assert desk.state().guard.halt is not None


class Interrupted:
    """Połączenie, przy którym tuż po podanym zapytaniu dzieje się coś w innym procesie."""

    def __init__(self, conn: psycopg.Connection, after: str, event: Callable[[], object]) -> None:
        self._conn, self._after, self._event = conn, after, event
        self.happened = 0

    def execute(self, sql: Any, params: Any = None) -> Any:
        found = self._conn.execute(sql, params)
        if sql == self._after and not self.happened:
            self.happened += 1
            self._event()
        return found

    def transaction(self) -> Any:
        return self._conn.transaction()


def restart_interrupted(
    desk: Desk, after: str, event: Callable[[], object], drop: Sequence[int] = ()
) -> int:
    conn = Interrupted(desk.brain_conn, after, event)
    code, _ = owner.restart(
        desk.brain, cast(psycopg.Connection, conn), "właściciel", accept_drawdown=True, drop=drop
    )
    assert conn.happened == 1
    return code


@pytest.mark.parametrize("flatten", [False, True])
@pytest.mark.parametrize("after", ["_WAITING", "_NEW_STOP", "_DROP"])
def test_stop_that_arrives_during_restart_wins(desk: Desk, after: str, flatten: bool) -> None:
    desk.start()
    desk.brain.stop(Stop("stare", "właściciel", flatten=False, at_ms=0))

    def stop() -> None:
        with psycopg.connect(desk.urls[1], autocommit=True) as other:
            Brain(BrainLedger(other)).run(Stop("nowe", "panel", flatten, 0))

    assert restart_interrupted(desk, getattr(owner, after), stop) == 1
    halt = desk.state().guard.halt
    assert halt is not None
    assert halt.flatten is flatten


@pytest.mark.parametrize("after", ["_WAITING", "_NEW_STOP", "_DROP"])
def test_request_the_owner_did_not_see_still_stops(desk: Desk, after: str) -> None:
    desk.start()
    desk.brain.stop(Stop("stare", "właściciel", flatten=False, at_ms=0))
    desk.ask("reduce_risk")
    assert (
        restart_interrupted(
            desk, getattr(owner, after), lambda: desk.ask("stop"), drop=desk.waiting()
        )
        == 0
    )
    assert desk.state().guard.halt is None
    assert run_requests(desk.brain_conn) == 1
    assert desk.state().guard.halt is not None
    assert desk.outcomes() == [("reduce_risk", "superseded"), ("stop", "done")]


def test_request_not_yet_committed_still_stops(desk: Desk) -> None:
    desk.start()
    desk.brain.stop(Stop("stare", "właściciel", flatten=False, at_ms=0))
    with psycopg.connect(desk.urls[2]) as panel:
        panel.execute(ASK, ("stop", WHO))
        code, _ = owner.restart(
            desk.brain, desk.brain_conn, "właściciel", accept_drawdown=False, drop=()
        )
    assert code == 0
    assert run_requests(desk.brain_conn) == 1
    assert desk.state().guard.halt is not None


def test_refused_restart_drops_nothing(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    desk.start()
    desk.ask("stop")

    def stale(*_: object) -> State:
        raise StaleStateError

    with monkeypatch.context() as patch:
        patch.setattr(Brain, "run_on", stale)
        code, text = owner.restart(
            desk.brain, desk.brain_conn, "właściciel", accept_drawdown=False, drop=desk.waiting()
        )
    assert (code, "spróbuj jeszcze raz" in text) == (1, True)
    assert desk.outcomes() == [("stop", None)]


def test_every_waiting_request_must_be_named(desk: Desk) -> None:
    desk.start()
    desk.ask("reduce_risk")
    desk.ask("stop")
    numbers = desk.waiting()
    for part in ((), numbers[:1], numbers[1:]):
        code, text = owner.restart(
            desk.brain, desk.brain_conn, "właściciel", accept_drawdown=False, drop=part
        )
        assert (code, f"{numbers[0]} {numbers[1]}." in text) == (1, True)
    assert desk.waiting() == numbers


def test_limits_come_back_together_or_not_at_all(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.start()
    desk.brain.run(ReduceRisk("x", 0))
    before = desk.state().seq
    real = Brain.run_on
    calls: list[int] = []
    errors = [psycopg.OperationalError(), StaleStateError()]

    def busy(brain: Brain, state: State | None, cmd: Any) -> State:
        calls.append(1)
        if len(calls) in {3, 6}:
            raise errors.pop(0)
        return real(brain, state, cmd)

    with monkeypatch.context() as patch:
        patch.setattr(Brain, "run_on", busy)
        with pytest.raises(psycopg.OperationalError):  # awaria w połowie: żaden limit nie wraca
            owner.restore_limits(desk.brain, desk.brain_conn, "x")
        assert desk.state().seq == before
        # obcy wpis w połowie: od nowa, na nowym stanie
        assert owner.restore_limits(desk.brain, desk.brain_conn, "x")[0] == 0
    state = desk.state()
    assert (state.seq, len(state.book.pending)) == (before + 5, 5)
    # doba później limity już wróciły, więc nie ma czego przywracać
    later = desk.brain.now_ms() + 24 * 3_600_000 + 1
    with monkeypatch.context() as patch:
        patch.setattr(BrainLedger, "now_ms", lambda _: later)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
        code, text = owner.restore_limits(desk.brain, desk.brain_conn, "x")
    assert (code, ", od " in text, desk.state().seq) == (0, False, before + 5)
    assert "ryzyko jednej transakcji: 0.500%" in text


def test_limits_come_back_after_a_day(desk: Desk, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["owner", "limits", "--restore"]) == 1
    assert "dziennik jest pusty" in capsys.readouterr().out
    desk.start()
    first = desk.state().book.active
    for _ in range(2):
        desk.ask("reduce_risk")
        run_requests(desk.brain_conn)
    assert desk.state().book.active.risk_per_trade == first.risk_per_trade / 4
    assert main(["owner", "limits", "--restore"]) == 0
    out = capsys.readouterr().out
    assert "ryzyko jednej transakcji: 0.125%, od " in out
    assert out.count(", od ") == 5
    state = desk.state()
    now = desk.brain.now_ms()
    assert state.book.at(now).active.risk_per_trade == first.risk_per_trade / 4  # nie od razu
    assert state.book.at(now + 24 * 3_600_000).active == first
    assert main(["owner", "limits", "--restore"]) == 0  # powtórzenie nie przesuwa terminu
    assert desk.state().seq == state.seq
    desk.ask("reduce_risk")  # nowe obniżenie kasuje powrót
    run_requests(desk.brain_conn)
    assert desk.state().book.pending == ()
    capsys.readouterr()
    assert main(["owner", "limits"]) == 0
    assert ", od " not in capsys.readouterr().out


def test_failed_entry_leaves_the_request_waiting(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.start()
    desk.ask("stop")

    def broken(*_: object) -> State:
        raise psycopg.OperationalError

    with monkeypatch.context() as patch:
        patch.setattr(owner, "_obey", broken)
        with pytest.raises(psycopg.OperationalError):
            run_requests(desk.brain_conn)
    # wpis bez oznaczenia prośby też nie zostaje
    with monkeypatch.context() as patch:
        patch.setattr(owner, "_DONE", "SELECT %s, %s, %s, 1/0")
        with pytest.raises(psycopg.errors.DivisionByZero):
            run_requests(desk.brain_conn)
    assert (desk.state().seq, desk.outcomes()) == (1, [("stop", None)])
    assert run_requests(desk.brain_conn) == 1


def test_request_enters_despite_a_busy_ledger(desk: Desk) -> None:
    """Drugi proces cały czas dopisuje wpisy; prośba i tak wchodzi, a łańcuch jest cały."""
    desk.start()
    stop = threading.Event()

    def busy() -> None:
        with psycopg.connect(desk.urls[1], autocommit=True) as conn:
            brain = Brain(BrainLedger(conn))
            while not stop.is_set():
                try:
                    brain.run(Prices((), (), brain.now_ms()))
                except StaleStateError:
                    continue
                time.sleep(0.002)

    other = threading.Thread(target=busy)
    other.start()
    try:
        for kind in ("stop", "reduce_risk", "stop_flatten"):
            desk.ask(kind)
            assert run_requests(desk.brain_conn) == 1
    finally:
        stop.set()
        other.join()
    assert [o for _, o in desk.outcomes()] == ["done"] * 3
    state = verify(BrainLedger(desk.brain_conn).rows("shadow")).state
    assert state is not None
    assert state.guard.halt is not None


def test_two_workers_do_one_request_once(desk: Desk) -> None:
    desk.start()
    desk.ask("reduce_risk")
    done: list[int] = []

    def work() -> None:
        with psycopg.connect(desk.urls[1], autocommit=True) as conn:
            done.append(run_requests(conn))

    threads = [threading.Thread(target=work) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(done) == [0, 1]
    assert desk.state().seq == 2


def test_watcher_survives_a_lost_database(desk: Desk) -> None:
    desk.start()
    desk.ask("stop")
    tries: list[int] = []

    def connect() -> psycopg.Connection:
        tries.append(1)
        if len(tries) == 1:
            raise psycopg.OperationalError
        return psycopg.connect(desk.urls[1], autocommit=True)

    async def run() -> None:
        stop = asyncio.Event()

        async def pause(event: asyncio.Event, _seconds: float) -> bool:
            return await stopped(event, 0.01)

        task = asyncio.create_task(watch_requests(connect, stop, pause))
        for _ in range(500):
            await asyncio.sleep(0.01)
            if desk.outcomes() == [("stop", "done")]:
                break
        stop.set()
        await task

    asyncio.run(run())
    assert desk.outcomes() == [("stop", "done")]
    assert len(tries) == 2


def test_database_limits_the_requests(desk: Desk) -> None:
    desk.start()
    for i in range(3):
        desk.ask("reduce_risk")
        again = psycopg.errors.UniqueViolation if i < 2 else psycopg.errors.CheckViolation
        with pytest.raises(again):
            desk.ask("reduce_risk")
        run_requests(desk.brain_conn)
    with pytest.raises(psycopg.errors.CheckViolation, match="3 razy na dobę"):
        desk.ask("reduce_risk")
    desk.ask("stop")
    with pytest.raises(psycopg.errors.CheckViolation):
        desk.ask("restart")
    with pytest.raises(psycopg.errors.RaiseException, match="tylko raz"):
        desk.brain_conn.execute(
            "UPDATE brain_requests SET done_at = NULL, outcome = NULL, seq = NULL "
            "WHERE outcome = 'done'"
        )


FORBIDDEN: tuple[LiteralString, ...] = (
    "INSERT INTO brain_ledger (portfolio, seq, kind, prev_digest, body, digest) "
    "VALUES ('shadow', 9, 'restart', '', '', '')",
    "INSERT INTO brain_requests (kind, requested_by, created_at) "
    "VALUES ('stop', gen_random_uuid(), now())",
    "UPDATE brain_requests SET done_at = now(), outcome = 'expired'",
    "DELETE FROM brain_requests",
    "UPDATE brain_team SET body = '{}'",
    "INSERT INTO brain_evidence (portfolio, seq, card, digest, body) "
    "VALUES ('shadow', 1, 0, '', '{}')",
    'SELECT email FROM "user"',
    "SELECT * FROM assets",
    "SELECT * FROM brain_news",
    "UPDATE bot.kill_switches SET engaged = false",
    "SET ROLE goatcash_brain",
    "CREATE TABLE public.obca (a int)",
)


@pytest.mark.parametrize("sql", FORBIDDEN)
def test_panel_account_can_only_ask(desk: Desk, sql: LiteralString) -> None:
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        desk.panel.execute(sql)


def test_owner_commands_speak_plainly(
    desk: Desk, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert main(["owner", "status"]) == 0
    assert "nie zapisał żadnej decyzji" in capsys.readouterr().out
    assert main(["owner", "restart"]) == 1
    assert "dziennik jest pusty" in capsys.readouterr().out
    assert main(["owner", "stop", "--close-positions", "--reason", "przerwa"]) == 0
    out = capsys.readouterr().out
    assert "Zatrzymany od " in out
    assert "przez właściciel: przerwa." in out
    halt = desk.state().guard.halt
    assert halt is not None
    assert halt.flatten
    monkeypatch.setenv(URL_VAR, "postgresql://tajny:haslo@127.0.0.1:1/x")
    assert main(["owner", "status"]) == 2
    err = capsys.readouterr().err
    assert "OperationalError" in err
    assert "tajny" not in err
    monkeypatch.delenv(URL_VAR)
    assert main(["owner", "status"]) == 2
