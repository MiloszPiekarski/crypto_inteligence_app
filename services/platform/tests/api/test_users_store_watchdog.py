"""Magazyn kont przy wiszącym połączeniu z Postgresem (#464, test degradacji E15-6).

Pośrednik TCP między magazynem a bazą: po „zamrożeniu” przyjmuje dane i nic nie oddaje (TCP
potwierdzane, odpowiedzi brak, jak zamrożony proces bazy). `statement_timeout` liczy serwer,
więc bez limitu po stronie klienta zapytanie czekałoby bez końca, z blokadą jedynego połączenia.
Wymagania: zapytanie kończy się `OperationalError` (API: 503) po limicie wątku nadzorującego,
zapytania czekające na blokadę dostają błąd po `LOCK_TIMEOUT_S`, a po odmrożeniu magazyn działa
bez restartu (nowe połączenie).
"""

from __future__ import annotations

import contextlib
import os
import socket
import threading
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from test_api_account_db import db_url  # noqa: F401  # pyright: ignore[reportUnusedImport]

from goatcash.users._impl.store import LOCK_TIMEOUT_S, PostgresAccountStore

pytestmark = pytest.mark.db


class FreezingProxy:
    """Pośrednik TCP; `frozen` = dane od klienta są czytane i wyrzucane, nic nie wraca."""

    def __init__(self, host: str, port: int) -> None:
        self.target = (host, port)
        self.frozen = threading.Event()
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(16)
        self.port = int(self.srv.getsockname()[1])
        self.socks: list[socket.socket] = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self.srv.accept()
            except OSError:
                return
            upstream = socket.create_connection(self.target)
            self.socks += [client, upstream]
            threading.Thread(target=self._pipe, args=(client, upstream), daemon=True).start()
            threading.Thread(target=self._pipe, args=(upstream, client), daemon=True).start()

    def _pipe(self, src: socket.socket, dst: socket.socket) -> None:
        while True:
            try:
                data = src.recv(65536)
            except OSError:
                return
            if not data:
                return
            if self.frozen.is_set():
                continue  # TCP potwierdzane, odpowiedzi brak
            try:
                dst.sendall(data)
            except OSError:
                return

    def close(self) -> None:
        self.srv.close()
        for s in self.socks:
            with contextlib.suppress(OSError):
                s.close()


@pytest.fixture
def proxied(db_url: str) -> Iterator[tuple[FreezingProxy, str]]:  # noqa: F811
    parts = urlsplit(db_url)
    proxy = FreezingProxy(parts.hostname or "127.0.0.1", parts.port or 5432)
    netloc = parts.netloc.rsplit("@", 1)
    host = f"127.0.0.1:{proxy.port}"
    url = urlunsplit(parts._replace(netloc=f"{netloc[0]}@{host}" if len(netloc) == 2 else host))
    yield proxy, url
    proxy.close()


def _select(conn: psycopg.Connection[Any]) -> int:
    row = conn.execute("SELECT 1").fetchone()
    assert row is not None
    return int(row[0])


def _timed_error(store: PostgresAccountStore) -> float:
    start = time.monotonic()
    with pytest.raises(psycopg.OperationalError):
        store._run(_select)  # pyright: ignore[reportPrivateUsage]
    return time.monotonic() - start


def test_hanging_connection_ends_with_error_and_store_recovers(
    proxied: tuple[FreezingProxy, str],
) -> None:
    proxy, url = proxied
    base = PostgresAccountStore.from_url(url, os.environ.get("PGPASSWORD"))
    connect = base._connect  # pyright: ignore[reportPrivateUsage]
    store = PostgresAccountStore(connect, watchdog_s=3.0)
    assert store._run(_select) == 1  # pyright: ignore[reportPrivateUsage]
    proxy.frozen.set()
    hung: list[float] = []
    holder = threading.Thread(target=lambda: hung.append(_timed_error(store)), daemon=True)
    holder.start()
    time.sleep(0.3)
    # zapytanie czekające na blokadę: błąd po LOCK_TIMEOUT_S, przed końcem wiszącego
    waited = _timed_error(store)
    holder.join(10)
    assert waited < LOCK_TIMEOUT_S + 0.7
    # zapytanie na wiszącym połączeniu: błąd po limicie wątku nadzorującego (3 s), nie wisi
    assert hung
    assert 2.5 < hung[0] < 4.5
    # po odmrożeniu: nowe połączenie, bez restartu (ponowne łączenie przy zamrożeniu ogranicza
    # `connect_timeout`)
    proxy.frozen.clear()
    assert store._run(_select) == 1  # pyright: ignore[reportPrivateUsage]


def test_default_watchdog_bounded() -> None:
    from goatcash.users._impl.store import STATEMENT_TIMEOUT_MS, WATCHDOG_S  # noqa: PLC0415

    assert STATEMENT_TIMEOUT_MS / 1000 < WATCHDOG_S <= 15
