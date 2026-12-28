"""Limit czasu po stronie klienta dla połączeń psycopg (zgłoszenie #464).

`statement_timeout` liczy serwer. Przy wiszącym połączeniu (proces bazy zamrożony, TCP nadal
potwierdzane) zapytanie czekałoby bez końca. Strażnik zamyka wtedy gniazdo z innego wątku,
a oczekiwanie na odpowiedź kończy się `psycopg.OperationalError`.

Wspólne dla odczytu rynku (`marketdata`, #465) i danych backtestu (`backtest`, #457);
wcześniej dwie kopie tego samego mechanizmu (uzgodnienie rozmów 03 i 06, 22.12.2026).
"""

from __future__ import annotations

import contextlib
import os
import socket
import threading
from typing import Any

import psycopg


def shutdown_socket(conn: psycopg.Connection[Any]) -> None:
    """Zamyka gniazdo połączenia (oba kierunki); połączenie już zamknięte: nic nie robi.

    Kopia deskryptora (`os.dup`) przez `socket.socket(fileno=…)`: rodzina gniazda (TCP albo
    gniazdo uniksowe) jest rozpoznawana z deskryptora, a zamknięcie kopii nie zamyka
    deskryptora libpq."""
    try:
        sock = socket.socket(fileno=os.dup(conn.pgconn.socket))
    except (OSError, psycopg.Error):
        return
    with contextlib.suppress(OSError), sock:
        sock.shutdown(socket.SHUT_RDWR)


class SocketWatchdog:
    """Kontekst: jeśli praca na połączeniu trwa dłużej niż `seconds`, zamyka jego gniazdo.

    `fired` mówi, czy strażnik zadziałał (wtedy `OperationalError` z bloku to limit czasu,
    a nie zwykłe zerwanie połączenia)."""

    def __init__(self, conn: psycopg.Connection[Any], seconds: float) -> None:
        self._event = threading.Event()
        self._conn = conn
        self._timer = threading.Timer(seconds, self._fire)
        self._timer.daemon = True

    @property
    def fired(self) -> bool:
        return self._event.is_set()

    def _fire(self) -> None:
        self._event.set()
        shutdown_socket(self._conn)

    def __enter__(self) -> SocketWatchdog:
        self._timer.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._timer.cancel()
