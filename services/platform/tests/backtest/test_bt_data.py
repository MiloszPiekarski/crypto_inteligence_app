"""Połączenie `PostgresBacktestData` bez bazy (atrapa połączenia): limit czasu zapytania
(`QueryCanceled`) nie jest ponawiany i nie zrywa połączenia; zerwane połączenie
(`OperationalError`) jest odtwarzane przy następnym zapytaniu; sesja ma limit 5 s i tryb
tylko do odczytu (lekcja E9: każdy czytnik API ma limit czasu)."""

from __future__ import annotations

from typing import Any, cast

import psycopg
import pytest

from goatcash.backtest.api import STATEMENT_TIMEOUT_MS, PostgresBacktestData


class FakeConn:
    def __init__(self, errors: list[Exception]) -> None:
        self.errors = errors
        self.closed = False
        self.broken = False
        self.calls = 0

    def execute(self, sql: str, params: object) -> FakeConn:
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
