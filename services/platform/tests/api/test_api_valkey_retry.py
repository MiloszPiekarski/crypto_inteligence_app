"""Klienci Valkey na ścieżce zapytania API bez ponowień redis-py (#461, test degradacji E15-6).

redis-py 8 domyślnie ponawia wywołanie do 10 razy z odstępami, więc przy awarii Valkey jedno
wywołanie trwało 4–10 s mimo `socket_timeout` 0,25–0,5 s, a `GET /v1/assets` 3,9–10,3 s.
Bez prawdziwego Valkey: zamknięty port (odmowa połączenia) i serwer, który przyjmuje
połączenie i nic nie odpowiada (wiszące połączenie). Każde wywołanie: jedna próba, czas
najwyżej limit gniazda z zapasem.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import redis
from api_data import reader
from fastapi.testclient import TestClient

from goatcash.http_api.app import NO_RETRY, create_app, ratelimit_from_env, valkey_from_env

LIMIT_S = 1.5  # najdłuższy limit gniazda to 0,5 s; z ponowieniami było 4–10 s


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def silent_server() -> Iterator[int]:
    """Serwer TCP, który przyjmuje połączenia i nigdy nie odpowiada."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(64)
    held: list[socket.socket] = []
    stop = threading.Event()

    def accept() -> None:
        srv.settimeout(0.1)
        while not stop.is_set():
            try:
                conn, _ = srv.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            held.append(conn)

    t = threading.Thread(target=accept, daemon=True)
    t.start()
    yield int(srv.getsockname()[1])
    stop.set()
    t.join(2)
    for c in held:
        c.close()
    srv.close()


def _timed(call: Callable[[], Any]) -> float:
    start = time.monotonic()
    with pytest.raises((redis.ConnectionError, redis.TimeoutError)):
        call()
    return time.monotonic() - start


Factory = Callable[[], Any]
CLIENTS: list[tuple[str, Factory]] = [
    ("cache", valkey_from_env),
    ("limity", ratelimit_from_env),
]


@pytest.mark.parametrize(("name", "factory"), CLIENTS)
def test_refused_connection_fails_fast(
    name: str, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOATCASH_VALKEY_URL", f"redis://127.0.0.1:{_closed_port()}/0")
    client = factory()
    assert _timed(lambda: client.get("klucz")) < LIMIT_S, name


@pytest.mark.parametrize(("name", "factory"), CLIENTS)
def test_hanging_connection_fails_after_one_timeout(
    name: str, factory: Factory, silent_server: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GOATCASH_VALKEY_URL", f"redis://127.0.0.1:{silent_server}/0")
    client = factory()
    assert _timed(lambda: client.get("klucz")) < LIMIT_S, name


def test_request_path_clients_have_no_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOATCASH_VALKEY_URL", "redis://127.0.0.1:6379/0")
    for name, factory in CLIENTS:
        client: Any = factory()
        assert client.get_retry() is NO_RETRY, name
        assert NO_RETRY.get_retries() == 0
    # słuchacz unieważnień (osobny wątek) zostaje z domyślnymi ponowieniami redis-py
    listener: Any = valkey_from_env(listener=True)
    assert listener.get_retry() is not NO_RETRY


def test_assets_answer_fast_when_valkey_hangs(
    silent_server: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail-open cache: wiszący Valkey nie spowalnia odpowiedzi z bazy (dwa wywołania cache
    na zapytanie: odczyt i zapis, każde najwyżej jeden limit 0,25 s)."""
    monkeypatch.setenv("GOATCASH_VALKEY_URL", f"redis://127.0.0.1:{silent_server}/0")
    client = TestClient(create_app(reader()))
    start = time.monotonic()
    r = client.get("/v1/assets")
    elapsed = time.monotonic() - start
    assert r.status_code == 200
    assert elapsed < 2.0
