"""Odczyt dowodów i rozliczeń dla API (roadmapa E7, zakres 5: endpointy odczytu).

`AnalysisReader`: ostatnie dowody agentów dla aktywa i rozliczone prognozy agentów (metryki
liczy kod Ledgera w API). W procesie api: Postgres przez konto `goatcash_api` (sesja tylko do
odczytu); w testach: dane w pamięci.
"""

from __future__ import annotations

import socket
import threading
from collections.abc import Callable, Sequence
from typing import Any, LiteralString, Protocol

import psycopg

from goatcash.agents._impl.evidence import Evidence
from goatcash.agents._impl.pgstore import EvidenceReader
from goatcash.ledger.api import LedgerReader, Settlement


class AnalysisReader(Protocol):
    def latest_evidence(self, asset: str, horizon: str | None) -> list[Evidence]: ...

    def settlements(self, agents: Sequence[str]) -> list[Settlement]: ...

    def unsettleable(self, agent: str) -> int: ...


class InMemoryAnalysisReader:
    def __init__(
        self,
        evidence: Sequence[Evidence] = (),
        settlements: Sequence[Settlement] = (),
        unsettleable: dict[str, int] | None = None,
    ) -> None:
        self._evidence = list(evidence)
        self._settlements = list(settlements)
        self._unsettleable = dict(unsettleable or {})

    def latest_evidence(self, asset: str, horizon: str | None) -> list[Evidence]:
        latest: dict[tuple[str, str], Evidence] = {}
        for ev in self._evidence:
            if ev.asset != asset or (horizon is not None and ev.horizon != horizon):
                continue
            key = (ev.agent.name, ev.horizon)
            if key not in latest or ev.as_of > latest[key].as_of:
                latest[key] = ev
        return [latest[k] for k in sorted(latest)]

    def settlements(self, agents: Sequence[str]) -> list[Settlement]:
        names = set(agents)
        return [s for s in self._settlements if s.forecast.key.agent in names]

    def unsettleable(self, agent: str) -> int:
        return self._unsettleable.get(agent, 0)


STATEMENT_TIMEOUT_MS = 5000
# Limit po stronie klienta (#464, test degradacji E15-6; ten sam wzorzec co #465 w
# `marketdata/_impl/read.py`): `statement_timeout` liczy serwer, więc gdy proces bazy albo
# pośrednik przestaje odpowiadać na otwartym połączeniu (TCP potwierdzane), odczyt czekał bez
# końca, a z nim każde wywołanie na tym połączeniu. Strażnik zamyka gniazdo po limicie zapytania
# plus zapas: oczekiwanie kończy się `OperationalError` (503 w API), a czytnik odtwarza
# połączenie przy następnym wywołaniu.
CLIENT_MARGIN_S = 1.0
CALL_LIMIT_S = STATEMENT_TIMEOUT_MS / 1000 + CLIENT_MARGIN_S


class _Watchdog:
    """Zamyka gniazdo połączenia, jeśli praca na nim trwa dłużej niż `seconds`."""

    def __init__(self, conn: psycopg.Connection[Any], seconds: float) -> None:
        self.fired = False
        self._conn = conn
        self._timer = threading.Timer(seconds, self._fire)
        self._timer.daemon = True

    def _fire(self) -> None:
        self.fired = True
        try:
            fd = self._conn.pgconn.socket
            dup = socket.fromfd(fd, socket.AF_INET, socket.SOCK_STREAM)
            try:
                dup.shutdown(socket.SHUT_RDWR)
            finally:
                dup.close()
        except (OSError, psycopg.Error):
            pass  # połączenie już zamknięte: nie ma czego przerywać

    def __enter__(self) -> _Watchdog:
        self._timer.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._timer.cancel()


class PostgresAnalysisReader:
    """Jedno połączenie tylko do odczytu, odtwarzane po zerwaniu (jak `PostgresReader` E6);
    każde zapytanie z limitem po stronie klienta (`CALL_LIMIT_S`, #464)."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()
        self._evidence = EvidenceReader(self._rows)
        self._ledger = LedgerReader(self._rows)

    @classmethod
    def from_url(cls, url: str) -> PostgresAnalysisReader:
        dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)

        def connect() -> psycopg.Connection[Any]:
            return psycopg.connect(
                dsn,
                autocommit=True,
                connect_timeout=5,
                options="-c default_transaction_read_only=on"
                f" -c statement_timeout={STATEMENT_TIMEOUT_MS}",
            )

        return cls(connect)

    def _rows(self, sql: LiteralString, params: dict[str, object]) -> list[tuple[Any, ...]]:
        with self._lock:
            if self._conn is None or self._conn.closed or self._conn.broken:
                self._conn = self._connect()
            conn = self._conn
        watchdog = _Watchdog(conn, CALL_LIMIT_S)
        try:
            with watchdog:
                return conn.execute(sql, params).fetchall()
        except psycopg.OperationalError as err:
            with self._lock:
                if self._conn is conn:
                    self._conn = None
                    conn.close()
            if watchdog.fired:
                raise psycopg.OperationalError(
                    f"baza nie odpowiada dłużej niż {CALL_LIMIT_S:.0f} s (limit klienta)"
                ) from err
            raise

    def latest_evidence(self, asset: str, horizon: str | None) -> list[Evidence]:
        return self._evidence.latest(asset, horizon)

    def settlements(self, agents: Sequence[str]) -> list[Settlement]:
        return self._ledger.settlements(agents)

    def unsettleable(self, agent: str) -> int:
        return self._ledger.unsettleable(agent)

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
