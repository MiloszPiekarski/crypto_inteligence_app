"""#464: limit czasu po stronie klienta w `PostgresReader` (wiszący serwer, Docker).

Serwer bazy zostaje zamrożony (`docker pause`): procesy Postgresa stoją, a jądro dalej
potwierdza TCP, czyli dokładnie przypadek z testu degradacji E15-6, w którym
`statement_timeout` (liczony przez serwer) nie działa. Oczekiwane:

- zapytanie na zamrożonym serwerze kończy się `OperationalError` (503 w API) w czasie
  limitu zapytania plus zapas klienta, a nie wisi;
- równoległe wywołanie, które czeka na blokadę czytnika, też dostaje `OperationalError`
  w tym samym limicie, zamiast stać za zawieszonym zapytaniem;
- po odmrożeniu czytnik sam odtwarza połączenie i odpowiada;
- zapytanie dłuższe niż limit serwera dostaje jak dotąd `QueryCanceled` od serwera (strażnik
  klienta nie przerywa go wcześniej).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator

import psycopg
import pytest
from testcontainers.community.postgres import PostgresContainer

from goatcash.marketdata._impl.read import (
    CALL_LIMIT_S,
    PostgresReader,
)

pytestmark = pytest.mark.db

PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
LIMIT_S = CALL_LIMIT_S
SLACK_S = 1.5  # zamknięcie gniazda i obsługa błędu


@pytest.fixture(scope="module")
def pg() -> Iterator[PostgresContainer]:
    with PostgresContainer(PG_IMAGE, driver=None) as container:
        yield container


def _reader(pg: PostgresContainer) -> PostgresReader:
    return PostgresReader.from_url(pg.get_connection_url(), "USDT")


def _one(reader: PostgresReader) -> list[tuple[object, ...]]:
    return reader._rows("SELECT 1", {})  # pyright: ignore[reportPrivateUsage]


def test_hung_server_gives_error_within_client_limit(pg: PostgresContainer) -> None:
    reader = _reader(pg)
    assert _one(reader) == [(1,)]
    docker = pg.get_wrapped_container()
    results: dict[str, tuple[str, float]] = {}

    def call(name: str) -> None:
        start = time.monotonic()
        try:
            _one(reader)
            results[name] = ("ok", time.monotonic() - start)
        except psycopg.OperationalError:
            results[name] = ("error", time.monotonic() - start)

    docker.pause()
    try:
        first = threading.Thread(target=call, args=("first",))
        first.start()
        time.sleep(0.2)  # drugie wywołanie czeka na blokadę za pierwszym
        second = threading.Thread(target=call, args=("second",))
        second.start()
        first.join(LIMIT_S + 10)
        second.join(LIMIT_S + 10)
    finally:
        docker.unpause()
    assert results["first"][0] == "error"
    assert results["first"][1] < LIMIT_S + SLACK_S
    assert results["second"][0] == "error"
    assert results["second"][1] < LIMIT_S + SLACK_S
    # po odmrożeniu: nowe połączenie bez restartu procesu
    assert _one(reader) == [(1,)]
    reader.close()


def test_server_timeout_still_applies(pg: PostgresContainer) -> None:
    reader = _reader(pg)
    start = time.monotonic()
    with pytest.raises(psycopg.errors.QueryCanceled):
        reader._rows("SELECT pg_sleep(30)", {})  # pyright: ignore[reportPrivateUsage]
    assert time.monotonic() - start < LIMIT_S
    assert _one(reader) == [(1,)]
    reader.close()
