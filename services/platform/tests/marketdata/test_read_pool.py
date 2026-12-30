"""Pula połączeń `PostgresReader` (E15, beta10 rozmowy 09, 25.12.2026).

Przy jednym połączeniu z blokadą odczyty rynku szły po kolei (p95 w sekundach przy ok. 100
żądaniach/s). Testy bez bazy (atrapa połączenia) sprawdzają:

- do `POOL_SIZE` wywołań naraz idzie równolegle, a więcej nigdy (limit połączeń);
- połączenia są używane ponownie, zerwane zamykane i odtwarzane, sprawne po błędzie SQL
  wracają do puli;
- wywołanie, które nie dostanie miejsca w puli w limicie `CALL_LIMIT_S`, dostaje
  `OperationalError` (503 w API), jak dawniej przy blokadzie;
- pula mieści się w budżecie konta `goatcash_api` (CONNECTION LIMIT w `ensure-api-role.sh`)
  razem z innymi czytnikami procesu api.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest

from goatcash.marketdata._impl import read
from goatcash.marketdata._impl.read import (
    API_ROLE_CONNECTION_LIMIT,
    POOL_SIZE,
    PostgresReader,
)

ROOT = Path(__file__).resolve().parents[4]


class FakeCursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


def _ok(conn: FakeConn, sql: str) -> list[tuple[Any, ...]]:
    return [(1,)]


Behaviour = Callable[["FakeConn", str], list[tuple[Any, ...]]]


class FakeConn:
    def __init__(self, behaviour: Behaviour) -> None:
        self.closed = False
        self.broken = False
        self._behaviour = behaviour

    def execute(self, sql: str, params: object = None) -> FakeCursor:
        return FakeCursor(self._behaviour(self, sql))

    def close(self) -> None:
        self.closed = True

    @property
    def pgconn(self) -> Any:  # strażnik (#464) przy atrapie nie ma gniazda do zamknięcia
        raise psycopg.OperationalError("atrapa bez gniazda")


class Factory:
    """`connect(timeout_s)` z licznikiem połączeń; `behaviour(conn, sql)` zwraca wiersze."""

    def __init__(self, behaviour: Behaviour = _ok) -> None:
        self.made: list[FakeConn] = []
        self._behaviour = behaviour

    def __call__(self, timeout_s: int) -> psycopg.Connection[Any]:
        conn = FakeConn(self._behaviour)
        self.made.append(conn)
        return cast(psycopg.Connection[Any], conn)

    def open(self) -> int:
        return sum(not c.closed for c in self.made)


def _one(reader: PostgresReader) -> list[tuple[Any, ...]]:
    return reader._rows("SELECT 1", {})  # pyright: ignore[reportPrivateUsage]


def test_calls_run_in_parallel_up_to_pool_size_and_never_more() -> None:
    lock = threading.Lock()
    state = {"now": 0, "peak": 0, "calls": 0}
    barrier = threading.Barrier(POOL_SIZE, timeout=3)

    def behaviour(conn: FakeConn, sql: str) -> list[tuple[Any, ...]]:
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
            state["calls"] += 1
            first = state["calls"] <= POOL_SIZE
        try:
            # Pierwsze POOL_SIZE wywołań musi trwać naraz: przy jednym połączeniu z blokadą
            # bariera by się nie doczekała (BrokenBarrierError po 3 s).
            if first:
                barrier.wait()
            time.sleep(0.02)
            return [(1,)]
        finally:
            with lock:
                state["now"] -= 1

    factory = Factory(behaviour)
    reader = PostgresReader(factory, "USDT")
    results: list[object] = []
    threads = [
        threading.Thread(target=lambda: results.append(_one(reader))) for _ in range(POOL_SIZE * 3)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert results == [[(1,)]] * (POOL_SIZE * 3)
    assert not barrier.broken
    assert state["peak"] == POOL_SIZE
    assert len(factory.made) == POOL_SIZE  # połączenia wróciły do puli i zostały użyte ponownie
    reader.close()
    assert factory.open() == 0


def test_sequential_calls_reuse_one_connection() -> None:
    factory = Factory()
    reader = PostgresReader(factory, "USDT")
    for _ in range(20):
        assert _one(reader) == [(1,)]
    assert len(factory.made) == 1


def test_broken_connection_is_closed_and_replaced() -> None:
    fail = {"next": True}

    def behaviour(conn: FakeConn, sql: str) -> list[tuple[Any, ...]]:
        if fail["next"]:
            fail["next"] = False
            conn.broken = True
            raise psycopg.OperationalError("zerwane")
        return [(1,)]

    factory = Factory(behaviour)
    reader = PostgresReader(factory, "USDT")
    with pytest.raises(psycopg.OperationalError):
        _one(reader)
    assert factory.made[0].closed
    assert _one(reader) == [(1,)]
    assert len(factory.made) == 2


def test_connection_broken_while_idle_is_skipped() -> None:
    factory = Factory()
    reader = PostgresReader(factory, "USDT")
    _one(reader)
    factory.made[0].broken = True  # np. restart bazy między wywołaniami
    assert _one(reader) == [(1,)]
    assert factory.made[0].closed
    assert len(factory.made) == 2


def test_sql_error_returns_healthy_connection_to_pool() -> None:
    def behaviour(conn: FakeConn, sql: str) -> list[tuple[Any, ...]]:
        if sql == "BAD":  # błąd SQL (ProgrammingError); QueryCanceled to OperationalError
            raise psycopg.errors.InsufficientPrivilege("brak uprawnień")
        return [(1,)]

    factory = Factory(behaviour)
    reader = PostgresReader(factory, "USDT")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        reader._rows("BAD", {})  # pyright: ignore[reportPrivateUsage]
    assert _one(reader) == [(1,)]
    assert len(factory.made) == 1
    assert not factory.made[0].closed


def test_full_pool_gives_operational_error_within_call_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(read, "CALL_LIMIT_S", 0.3)
    reader = PostgresReader(Factory(), "USDT", pool_size=1)
    slots = reader._slots  # pyright: ignore[reportPrivateUsage]
    assert slots.acquire(timeout=1)  # jedyne miejsce zajęte przez „inne wywołanie”
    start = time.monotonic()
    with pytest.raises(psycopg.OperationalError, match="zajęty"):
        _one(reader)
    assert time.monotonic() - start < 1.0
    slots.release()
    monkeypatch.setattr(read, "CALL_LIMIT_S", 6.0)
    assert _one(reader) == [(1,)]


def test_close_closes_idle_and_returned_connections() -> None:
    release = threading.Event()

    def behaviour(conn: FakeConn, sql: str) -> list[tuple[Any, ...]]:
        if sql == "SLOW":
            release.wait(5)
        return [(1,)]

    factory = Factory(behaviour)
    reader = PostgresReader(factory, "USDT")
    slow = threading.Thread(
        target=lambda: reader._rows("SLOW", {})  # pyright: ignore[reportPrivateUsage]
    )
    slow.start()  # połączenie 0 zajęte
    time.sleep(0.05)
    _one(reader)  # połączenie 1 wraca do puli jako wolne
    reader.close()
    assert factory.made[1].closed  # wolne połączenie zamknięte od razu
    assert not factory.made[0].closed
    release.set()
    slow.join(5)
    assert factory.open() == 0  # zajęte zamknięte przy oddaniu


def test_pool_size_must_be_positive() -> None:
    with pytest.raises(ValueError, match="pool_size"):
        PostgresReader(Factory(), "USDT", pool_size=0)


def test_pool_fits_api_role_connection_budget() -> None:
    """Procesy api (`WEB_CONCURRENCY` w compose) × (pula + po jednym połączeniu na każdy inny
    czytnik z `GOATCASH_DATABASE_URL`) + backtest-worker tym samym kontem (czytnik rynku i dane
    backtestu po jednym połączeniu) + zapas 2 (odtwarzanie, ręczna diagnostyka) ≤ CONNECTION
    LIMIT konta `goatcash_api` (E15 N3, 28.12.2026: drugi proces api)."""
    script = (ROOT / "infra/compose/staging/ensure-api-role.sh").read_text()
    limits = re.findall(r"CONNECTION LIMIT (\d+)", script)
    assert limits == [str(API_ROLE_CONNECTION_LIMIT)]
    api_dir = ROOT / "services/platform/src/goatcash/http_api"
    readers = sum(
        p.read_text().count('os.environ.get("GOATCASH_DATABASE_URL")') for p in api_dir.glob("*.py")
    )
    assert readers >= 2  # sanity: wzorzec dalej pasuje do kodu
    others = readers - 1  # bez samego czytnika rynku
    compose = (ROOT / "infra/compose/staging/compose.yaml").read_text()
    found = re.findall(r'WEB_CONCURRENCY: "(\d+)"', compose)
    assert len(found) == 1  # tylko usługa api
    workers = int(found[0])
    assert workers >= 2
    backtest_worker = 2
    assert workers * (POOL_SIZE + others) + backtest_worker + 2 <= API_ROLE_CONNECTION_LIMIT


def test_slow_connect_is_bounded_by_call_limit_and_late_connection_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """libpq liczy `connect_timeout` per adres hosta (CI #529: 10 s przy `localhost`): całe
    nawiązanie mieści się w `CALL_LIMIT_S`, a połączenie nawiązane po terminie jest zamykane."""
    monkeypatch.setattr(read, "CALL_LIMIT_S", 0.4)
    monkeypatch.setattr(read, "MIN_CONNECT_S", 0)
    made = threading.Event()
    late: list[FakeConn] = []

    def slow(timeout_s: int) -> psycopg.Connection[Any]:
        time.sleep(1.0)
        conn = FakeConn(_ok)
        late.append(conn)
        made.set()
        return cast(psycopg.Connection[Any], conn)

    reader = PostgresReader(slow, "USDT")
    start = time.monotonic()
    with pytest.raises(psycopg.OperationalError, match="przekroczyło limit"):
        _one(reader)
    assert time.monotonic() - start < 0.8
    assert made.wait(3)
    time.sleep(0.05)
    assert late[0].closed


def test_connect_error_is_propagated() -> None:
    def fail(timeout_s: int) -> psycopg.Connection[Any]:
        raise psycopg.OperationalError("odmowa połączenia")

    with pytest.raises(psycopg.OperationalError, match="odmowa"):
        _one(PostgresReader(fail, "USDT"))


def _writer_role_limits(script: str) -> dict[str, int]:
    """CONNECTION LIMIT kont z `ensure-writer-role.sh`: domyślny `CONNLIMIT` przed `case`
    i nadpisania w gałęziach kont (lista kont z komunikatu użycia skryptu)."""
    usage = re.search(r"ensure-writer-role\.sh ([a-z|]+) sha-", script)
    assert usage is not None
    kinds = usage.group(1).split("|")
    default = re.search(r"^CONNLIMIT=(\d+)$", script, re.MULTILINE)
    assert default is not None
    limits = dict.fromkeys(kinds, int(default.group(1)))
    current: str | None = None
    for line in script.splitlines():
        branch = re.fullmatch(r"  ([a-z]+)\)", line)
        if branch:
            current = branch.group(1)
            continue
        found = re.fullmatch(r"\s+CONNLIMIT=(\d+)", line)
        if found:
            assert current in limits, current
            limits[current] = int(found.group(1))
    return limits


def test_role_limits_fit_compose_max_connections() -> None:
    """Warunek rozmowy 01 (28.12.2026, drugi proces api): suma CONNECTION LIMIT wszystkich kont,
    liczona z `ensure-api-role.sh` i `ensure-writer-role.sh`, mieści się w `max_connections`
    z compose minus połączenia zastrzeżone dla superużytkownika (domyślne 3, compose ich nie
    zmienia)."""
    staging = ROOT / "infra/compose/staging"
    api = [
        int(x)
        for x in re.findall(r"CONNECTION LIMIT (\d+)", (staging / "ensure-api-role.sh").read_text())
    ]
    assert api == [API_ROLE_CONNECTION_LIMIT]
    writers = _writer_role_limits((staging / "ensure-writer-role.sh").read_text())
    assert set(writers) >= {
        "ingest",
        "worker",
        "users",
        "panel",
        "alerts",
        "learning",
        "brain",
        "news",
        "desk",
    }
    compose = (staging / "compose.yaml").read_text()
    max_conn = re.findall(r"^\s*- max_connections=(\d+)$", compose, re.MULTILINE)
    assert len(max_conn) == 1
    assert "superuser_reserved_connections" not in compose
    reserved = 3
    assert api[0] + sum(writers.values()) <= int(max_conn[0]) - reserved
