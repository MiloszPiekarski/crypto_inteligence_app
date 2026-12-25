"""Czytnik dowodów API z limitem czasu po stronie klienta (#464, test degradacji E15-6).

Połączenie, na którym serwer przestaje odpowiadać (TCP żyje, dane nie wracają), symulujemy
parą gniazd: `execute` czeka na dane z gniazda, którego druga strona milczy. Strażnik po
`CALL_LIMIT_S` zamyka gniazdo, wywołanie kończy się `OperationalError` (503 w API) w limicie,
a czytnik odtwarza połączenie przy następnym wywołaniu.
"""

from __future__ import annotations

import socket
import time
from typing import Any, cast

import psycopg
import pytest

from goatcash.agents._impl import reader as reader_mod
from goatcash.agents._impl.reader import PostgresAnalysisReader


class _Pg:
    def __init__(self, fd: int) -> None:
        self.socket = fd


class _HangingConn:
    """Połączenie, którego `execute` czeka na odpowiedź serwera, która nie przychodzi."""

    def __init__(self) -> None:
        self.ours, self.server = socket.socketpair()
        self.pgconn = _Pg(self.ours.fileno())
        self.closed = False
        self.broken = False

    def execute(self, *_: object) -> Any:
        data = self.ours.recv(1)  # serwer milczy; kończy to dopiero zamknięcie gniazda
        if not data:
            self.broken = True
            raise psycopg.OperationalError("połączenie zamknięte")
        raise AssertionError("nieoczekiwana odpowiedź")

    def close(self) -> None:
        self.closed = True
        self.ours.close()
        self.server.close()


class _OkConn:
    closed = False
    broken = False

    def execute(self, *_: object) -> Any:
        class _Cur:
            def fetchall(self) -> list[tuple[Any, ...]]:
                return [(1,)]

        return _Cur()

    def close(self) -> None:
        self.closed = True


def test_hanging_server_ends_within_client_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reader_mod, "CALL_LIMIT_S", 0.3)
    conns: list[Any] = [_HangingConn(), _OkConn()]
    reader = PostgresAnalysisReader(lambda: conns.pop(0))
    start = time.monotonic()
    with pytest.raises(psycopg.OperationalError, match="limit klienta"):
        reader.unsettleable("trend")
    assert time.monotonic() - start < 2.0
    # następne wywołanie: nowe połączenie, bez restartu procesu
    assert reader.unsettleable("trend") == 1


def test_fast_query_not_interrupted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reader_mod, "CALL_LIMIT_S", 0.3)
    reader = PostgresAnalysisReader(lambda: cast(Any, _OkConn()))
    for _ in range(5):
        assert reader.unsettleable("trend") == 1
    time.sleep(0.5)  # strażnik anulowany: nic nie zamyka połączenia po czasie
    assert reader.unsettleable("trend") == 1
