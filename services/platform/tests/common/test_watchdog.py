"""Wspólny strażnik czasu połączeń psycopg (`goatcash.common.api`, zgłoszenie #464).

Bez bazy: deskryptor „połączenia” to jedna strona pary gniazd uniksowych, więc widać, czy
strażnik zamknął gniazdo (druga strona dostaje koniec strumienia), i że działa także dla
gniazda innego niż TCP (wcześniejsza kopia w marketdata zakładała AF_INET)."""

from __future__ import annotations

import socket
import time
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import psycopg
import pytest

from goatcash.common.api import SocketWatchdog, shutdown_socket


@pytest.fixture
def pair() -> Iterator[tuple[socket.socket, socket.socket]]:
    ours, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    peer.settimeout(2.0)
    try:
        yield ours, peer
    finally:
        ours.close()
        peer.close()


def _conn(sock: socket.socket) -> psycopg.Connection[Any]:
    return _conn_fd(sock.fileno())


def test_shutdown_socket_ends_the_stream_and_keeps_the_descriptor(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    ours, peer = pair
    shutdown_socket(_conn(ours))
    assert peer.recv(1) == b""  # koniec strumienia: oczekiwanie na odpowiedź się kończy
    assert ours.fileno() >= 0  # deskryptor libpq nie został zamknięty (zamknięta tylko kopia)


def test_shutdown_socket_on_closed_connection_does_nothing() -> None:
    sock = socket.socket()
    fd = sock.fileno()
    sock.close()
    shutdown_socket(_conn_fd(fd))  # bez wyjątku


def _conn_fd(fd: int) -> psycopg.Connection[Any]:
    return cast("psycopg.Connection[Any]", SimpleNamespace(pgconn=SimpleNamespace(socket=fd)))


def test_watchdog_fires_after_the_limit(pair: tuple[socket.socket, socket.socket]) -> None:
    ours, peer = pair
    with SocketWatchdog(_conn(ours), 0.05) as watchdog:
        assert peer.recv(1) == b""  # zamknięte przez strażnika, nie przez nas
    assert watchdog.fired


def test_watchdog_does_not_fire_when_work_ends_in_time(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    ours, peer = pair
    with SocketWatchdog(_conn(ours), 0.2) as watchdog:
        pass
    time.sleep(0.3)
    assert not watchdog.fired
    ours.sendall(b"x")
    assert peer.recv(1) == b"x"  # gniazdo nadal działa
