"""Połączenie `PostgresBacktestData` bez bazy (atrapa połączenia): limit czasu zapytania
(`QueryCanceled`) nie jest ponawiany i nie zrywa połączenia; zerwane połączenie
(`OperationalError`) jest odtwarzane przy następnym zapytaniu; sesja ma limit 5 s i tryb
tylko do odczytu (lekcja E9: każdy czytnik API ma limit czasu); limit czasu backtestu
obejmuje czekanie na połączenie i zapytanie (`until(deadline)`, audyt E11, P2)."""

from __future__ import annotations

import threading
import time
from typing import Any, cast

import psycopg
import pytest

from goatcash.backtest.api import (
    SET_TIMEOUT_SQL,
    STATEMENT_TIMEOUT_MS,
    BacktestTimeoutError,
    PostgresBacktestData,
)


class FakeConn:
    def __init__(self, errors: list[Exception]) -> None:
        self.errors = errors
        self.closed = False
        self.broken = False
        self.calls = 0
        self.log: list[tuple[str, object]] = []

    def execute(self, sql: str, params: object) -> FakeConn:
        self.log.append((sql, params))
        if sql == SET_TIMEOUT_SQL:
            return self
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        return [(1,)]

    def close(self) -> None:
        self.closed = True


def _data(conns: list[FakeConn]) -> tuple[PostgresBacktestData, list[int]]:
    made: list[int] = []

    def connect() -> psycopg.Connection[Any]:
        made.append(1)
        return cast(psycopg.Connection[Any], conns[len(made) - 1])

    return PostgresBacktestData(connect), made


def test_query_canceled_not_retried() -> None:
    conn = FakeConn([psycopg.errors.QueryCanceled("limit")])
    data, made = _data([conn])
    with pytest.raises(psycopg.errors.QueryCanceled):
        data.rows("SELECT 1", {})
    assert conn.calls == 1  # bez ponowienia
    assert data.rows("SELECT 1", {}) == [(1,)]
    assert len(made) == 1  # to samo połączenie


def test_broken_connection_replaced() -> None:
    first = FakeConn([psycopg.OperationalError("zerwane")])
    second = FakeConn([])
    data, made = _data([first, second])
    with pytest.raises(psycopg.OperationalError):
        data.rows("SELECT 1", {})
    assert data.rows("SELECT 1", {}) == [(1,)]
    assert len(made) == 2
    data.close()
    assert second.closed


def test_session_options(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def fake_connect(dsn: str, **kwargs: object) -> FakeConn:
        seen.update(kwargs, dsn=dsn)
        return FakeConn([])

    monkeypatch.setattr(psycopg, "connect", fake_connect)
    data = PostgresBacktestData.from_url("postgresql+psycopg://u@h/db")
    assert data.rows("SELECT 1", {}) == [(1,)]
    assert seen["dsn"] == "postgresql://u@h/db"
    assert seen["autocommit"] is True
    options = str(seen["options"])
    assert "-c default_transaction_read_only=on" in options
    assert f"-c statement_timeout={STATEMENT_TIMEOUT_MS}" in options
    assert STATEMENT_TIMEOUT_MS == 5000


class Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _limited(conn: FakeConn, *, left: float) -> tuple[PostgresBacktestData, Clock]:
    clock = Clock(100.0)
    data = PostgresBacktestData(lambda: cast(psycopg.Connection[Any], conn), clock=clock)
    return data.until(clock.now + left), clock


def test_deadline_passed_no_query() -> None:
    conn = FakeConn([])
    data, _ = _limited(conn, left=0.0)
    with pytest.raises(BacktestTimeoutError):
        data.rows("SELECT 1", {})
    assert conn.log == []


def test_deadline_shortens_statement_timeout_and_restores() -> None:
    conn = FakeConn([])
    data, _ = _limited(conn, left=1.2349)
    assert data.rows("SELECT 1", {"a": 1}) == [(1,)]
    assert conn.log == [
        (SET_TIMEOUT_SQL, ("1234",)),
        ("SELECT 1", {"a": 1}),
        (SET_TIMEOUT_SQL, (str(STATEMENT_TIMEOUT_MS),)),
    ]


def test_deadline_far_keeps_session_timeout() -> None:
    conn = FakeConn([])
    data, _ = _limited(conn, left=STATEMENT_TIMEOUT_MS / 1000 + 1)
    assert data.rows("SELECT 1", {}) == [(1,)]
    assert conn.log == [("SELECT 1", {})]


def test_shortened_timeout_becomes_backtest_timeout() -> None:
    conn = FakeConn([psycopg.errors.QueryCanceled("limit")])
    data, _ = _limited(conn, left=0.5)
    with pytest.raises(BacktestTimeoutError):
        data.rows("SELECT 1", {})
    assert conn.log[-1] == (SET_TIMEOUT_SQL, (str(STATEMENT_TIMEOUT_MS),))  # przywrócony
    assert data.rows("SELECT 1", {}) == [(1,)]  # to samo połączenie dalej działa


def test_waiting_for_connection_counts_to_deadline() -> None:
    """Drugi backtest czeka na wspólne połączenie najwyżej do swojego limitu."""
    conn = FakeConn([])
    base = PostgresBacktestData(lambda: cast(psycopg.Connection[Any], conn))
    data = base.until(time.monotonic() + 0.3)
    hold = threading.Event()
    done = threading.Event()

    def busy() -> None:
        with base._session.lock:  # pyright: ignore[reportPrivateUsage]
            hold.set()
            done.wait(5)

    t = threading.Thread(target=busy)
    t.start()
    hold.wait(5)
    began = time.monotonic()
    try:
        with pytest.raises(BacktestTimeoutError):
            data.rows("SELECT 1", {})
        assert time.monotonic() - began < 1.0
    finally:
        done.set()
        t.join()
    assert conn.log == []
    assert base.until(time.monotonic() + 1).rows("SELECT 1", {}) == [(1,)]
