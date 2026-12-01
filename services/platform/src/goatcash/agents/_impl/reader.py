"""Odczyt dowodów i rozliczeń dla API (roadmapa E7, zakres 5: endpointy odczytu).

`AnalysisReader`: ostatnie dowody agentów dla aktywa i rozliczone prognozy agentów (metryki
liczy kod Ledgera w API). W procesie api: Postgres przez konto `goatcash_api` (sesja tylko do
odczytu); w testach: dane w pamięci.
"""

from __future__ import annotations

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


class PostgresAnalysisReader:
    """Jedno połączenie tylko do odczytu, odtwarzane po zerwaniu (jak `PostgresReader` E6)."""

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
                options="-c default_transaction_read_only=on -c statement_timeout=5000",
            )

        return cls(connect)

    def _rows(self, sql: LiteralString, params: dict[str, object]) -> list[tuple[Any, ...]]:
        with self._lock:
            if self._conn is None or self._conn.closed or self._conn.broken:
                self._conn = self._connect()
            conn = self._conn
        try:
            return conn.execute(sql, params).fetchall()
        except psycopg.OperationalError:
            with self._lock:
                if self._conn is conn:
                    self._conn = None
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
