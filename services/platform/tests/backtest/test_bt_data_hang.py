"""Zgłoszenie #464 (test degradacji E15-6, rozmowa 09): wiszące połączenie z Postgresem nie
blokuje backtestu bez końca. Strażnik po stronie klienta zamyka gniazdo po limicie zapytania
+ zapas; zapytanie kończy się `BacktestTimeoutError` (503), blokada i połączenie są zwalniane,
kolejne zapytanie dostaje nowe połączenie. Bez Dockera: atrapa połączenia i prawdziwe gniazdo."""

from __future__ import annotations

import socket
import threading
import time
from typing import Any

import psycopg
import pytest

from goatcash.backtest._impl import data as bt_data
from goatcash.backtest._impl.data import _Session, _shutdown_socket  # pyright: ignore[reportPrivateUsage]
from goatcash.backtest.api import BacktestTimeoutError


class _Pg:
    def __init__(self, fd: int) -> None:
        self.socket = fd


class HangingConn:
    """Połączenie, którego zapytanie czeka na odpowiedź serwera, dopóki ktoś nie zamknie gniazda."""

    def __init__(self, *, hang: bool) -> None:
        self.hang = hang
        self.aborted = threading.Event()
        self.closed = False
        self.broken = False
        self.calls = 0

    def execute(self, sql: Any, params: Any = None) -> HangingConn:
        self.calls += 1
        if self.hang:
            if not self.aborted.wait(10):
                raise AssertionError("strażnik nie przerwał zapytania")
            self.broken = True
            raise psycopg.OperationalError("server closed the connection")
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        return [(1,)]

    def close(self) -> None:
        self.closed = True


def test_hanging_query_is_aborted_and_session_recovers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bt_data, "CLIENT_MARGIN_S", 0.2)
    conns = [HangingConn(hang=True), HangingConn(hang=False)]
    made: list[HangingConn] = []

    def connect() -> Any:
        c = conns[len(made)]
        made.append(c)
        return c

    session = _Session(connect, abort=lambda c: c.aborted.set())  # type: ignore[arg-type, attr-defined]
    t = time.monotonic()
    with pytest.raises(BacktestTimeoutError, match="nie odpowiada"):
        session.rows("SELECT 1", {}, None, time.monotonic)  # limit zapytania 5 s + 0,2 s
    elapsed = time.monotonic() - t
    assert 5.0 <= elapsed < 7.0  # wymaganie testu degradacji: 503 w < 7 s
    assert conns[0].closed
    assert session.lock.acquire(blocking=False)  # blokada zwolniona
    session.lock.release()
    assert session.rows("SELECT 1", {}, None, time.monotonic) == [(1,)]  # nowe połączenie
    assert len(made) == 2


def test_deadline_shortens_watchdog(monkeypatch: pytest.MonkeyPatch) -> None:
    """Przy limicie backtestu (deadline) strażnik liczy od pozostałego czasu, nie od 5 s."""
    monkeypatch.setattr(bt_data, "CLIENT_MARGIN_S", 0.1)
    conn = HangingConn(hang=True)
    session = _Session(lambda: conn, abort=lambda c: c.aborted.set())  # type: ignore[arg-type, attr-defined, return-value]
    t = time.monotonic()
    with pytest.raises(BacktestTimeoutError):
        session.rows("SELECT 1", {}, time.monotonic() + 0.5, time.monotonic)
    assert time.monotonic() - t < 2.0


def test_fast_query_cancels_watchdog() -> None:
    aborted: list[object] = []
    session = _Session(lambda: HangingConn(hang=False), abort=aborted.append)  # type: ignore[arg-type, return-value]
    assert session.rows("SELECT 1", {}, None, time.monotonic) == [(1,)]
    time.sleep(0.05)
    assert aborted == []
    assert threading.active_count() < 50


def test_shutdown_socket_ends_blocked_read() -> None:
    """Prawdziwe gniazdo: zamknięcie z innego wątku kończy blokujący odczyt (EOF), a deskryptor
    połączenia zostaje otwarty (zamyka go psycopg)."""
    a, b = socket.socketpair()
    with a, b:
        got: list[bytes] = []
        reader = threading.Thread(target=lambda: got.append(a.recv(10)))
        reader.start()
        time.sleep(0.05)
        _shutdown_socket(type("C", (), {"pgconn": _Pg(a.fileno())})())  # type: ignore[arg-type]
        reader.join(2)
        assert not reader.is_alive()
        assert got == [b""]
        assert a.fileno() != -1
        _shutdown_socket(type("C", (), {"pgconn": _Pg(-1)})())  # type: ignore[arg-type]


def test_reconnect_uses_remaining_time_as_connect_timeout() -> None:
    """Uwaga rozmowy 03 (#465): po przerwaniu zawieszonego połączenia nowe połączenie dostaje
    `connect_timeout` = pozostały czas backtestu (najmniej 2 s, najwyżej 5 s), a bez limitu
    backtestu zwykłe 5 s."""
    timeouts: list[int] = []

    def timed(t: int) -> Any:
        timeouts.append(t)
        return HangingConn(hang=False)

    session = _Session(lambda: HangingConn(hang=False), connect_timed=timed)  # type: ignore[arg-type, return-value]
    now = time.monotonic()
    assert session.rows("SELECT 1", {}, now + 3.2, time.monotonic) == [(1,)]
    session.conn = None
    session.rows("SELECT 1", {}, now + 30, time.monotonic)
    session.conn = None
    session.rows("SELECT 1", {}, now + 0.5, time.monotonic)
    assert timeouts == [4, 5, 2]
    session.conn = None
    with pytest.raises(BacktestTimeoutError):
        session.rows("SELECT 1", {}, now - 1, lambda: now)
    assert timeouts == [4, 5, 2]
