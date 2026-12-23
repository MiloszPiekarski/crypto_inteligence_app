"""Klient Valkey budżetu LLM (#461, degradacja G15): jawnie bez ponowień redis-py i z limitem
czasu gniazda i połączenia, więc przy niedostępnym albo wiszącym Valkey rezerwacja budżetu
kończy się szybko odmową (szablon). Lokalnie (zamknięty port, zerwane i wiszące połączenie)
domyślny klient redis-py 8.1 też nie ponawiał; opóźnienia 4–10 s z #461 odtwarza Toxiproxy
w teście rozmowy 09 (`make degradation-test`), więc tu sprawdzamy konfigurację klienta
i czas przy wiszącym serwerze."""

from __future__ import annotations

import socket
import threading
import time
from typing import Any

from goatcash.llm.api import ValkeyGuard, valkey_client


def test_client_has_no_retries_and_timeouts() -> None:
    client: Any = valkey_client("redis://127.0.0.1:1/0", timeout_s=0.5)
    kw: dict[str, Any] = client.connection_pool.connection_kwargs
    retry: Any = kw["retry"]
    assert retry._retries == 0
    assert type(retry._backoff).__name__ == "NoBackoff"
    assert (kw["socket_timeout"], kw["socket_connect_timeout"]) == (0.5, 0.5)


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_refused_connection_fails_fast() -> None:
    guard = ValkeyGuard(valkey_client(f"redis://127.0.0.1:{_closed_port()}/0", timeout_s=0.5))
    started = time.monotonic()
    assert guard.reserve("chat", "20261221", 100, 1000) is False
    assert not guard.allow()
    assert time.monotonic() - started < 1.0


def test_hanging_server_fails_within_timeout() -> None:
    """Serwer przyjmuje połączenie i milczy: jedno wywołanie trwa ok. `timeout_s`, nie
    wielokrotność (domyślnie redis-py ponawia do 10 razy)."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(16)
    conns: list[socket.socket] = []
    stop = threading.Event()

    def accept() -> None:
        srv.settimeout(0.1)
        while not stop.is_set():
            try:
                conns.append(srv.accept()[0])
            except OSError:
                continue

    t = threading.Thread(target=accept, daemon=True)
    t.start()
    try:
        port = srv.getsockname()[1]
        guard = ValkeyGuard(valkey_client(f"redis://127.0.0.1:{port}/0", timeout_s=0.3))
        started = time.monotonic()
        assert guard.reserve("chat", "20261221", 100, 1000) is False
        assert time.monotonic() - started < 1.0
    finally:
        stop.set()
        t.join(1)
        for c in conns:
            c.close()
        srv.close()
