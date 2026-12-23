"""Podgląd statusu jakości danych (DQ) w panelu administratora (karta E6, zakres pkt 9).

Ustalenie audytu końcowego rozmowy 02 (21.12.2026, F12): „Panel administratora (API): lista
użytkowników, blokada konta, globalny kill switch bota, podgląd statusu DQ”. Kill switch
należy do bota (E14-3, krok M7 Mózgu AI); podgląd DQ jest tutaj.

Tylko aktywne instrumenty; kolejność (najgorsze najpierw) już w SQL, więc limit wierszy nie
ucina najgorszych (recenzja R1, R2). Źródło: tabela `dq_status` (proces `ingest` zapisuje stan
każdego instrumentu i zbioru danych), z `instruments` i `assets`. Konto bazy procesu `api`
(`goatcash_api`) ma już `SELECT` na tych tabelach (`infra/compose/staging/ensure-api-role.sh`);
połączenie tylko do odczytu i z limitem czasu zapytania, jak `marketdata.PostgresReader` (bez
zmian w module `marketdata`).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, LiteralString, Protocol

import psycopg

STATEMENT_TIMEOUT_MS = 5_000
MAX_ROWS = 1_000
SEVERITY = {"down": 0, "stale": 1, "degraded": 2, "ok": 3}

_DQ_ROWS: LiteralString = """
SELECT i.exchange, i.symbol, i.kind, a.symbol, q.symbol, s.dataset, s.status, s.completeness,
       s.last_ts, s.updated_at
FROM dq_status s
JOIN instruments i ON i.instrument_id = s.instrument_id
JOIN assets a ON a.asset_id = i.base_asset_id
JOIN assets q ON q.asset_id = i.quote_asset_id
WHERE i.active
ORDER BY CASE s.status WHEN 'down' THEN 0 WHEN 'stale' THEN 1 WHEN 'degraded' THEN 2 ELSE 3 END,
         i.exchange, i.symbol, i.kind, s.dataset
LIMIT %(limit)s
"""


@dataclass(frozen=True, slots=True)
class DqRow:
    exchange: str
    symbol: str
    kind: str
    base: str
    quote: str
    dataset: str
    status: str
    completeness: float | None
    last_ts: datetime | None
    updated_at: datetime


class DqReader(Protocol):
    def dq_rows(self) -> list[DqRow]: ...


def ordered(rows: Sequence[DqRow]) -> list[DqRow]:
    """Najgorsze najpierw (down, stale, degraded, ok), potem giełda, instrument i zbiór."""
    return sorted(
        rows,
        key=lambda r: (SEVERITY.get(r.status, -1), r.exchange, r.symbol, r.kind, r.dataset),
    )


@dataclass(slots=True)
class InMemoryDqReader:
    rows: list[DqRow]

    def dq_rows(self) -> list[DqRow]:
        return ordered(self.rows)


class PostgresDqReader:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect

    @classmethod
    def from_url(cls, url: str) -> PostgresDqReader:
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

    def dq_rows(self) -> list[DqRow]:
        with self._connect() as conn:
            rows = conn.execute(_DQ_ROWS, {"limit": MAX_ROWS}).fetchall()
        return ordered(
            [
                DqRow(
                    exchange=str(r[0]),
                    symbol=str(r[1]),
                    kind=str(r[2]),
                    base=str(r[3]),
                    quote=str(r[4]),
                    dataset=str(r[5]),
                    status=str(r[6]),
                    completeness=None if r[7] is None else float(r[7]),
                    last_ts=r[8],
                    updated_at=r[9],
                )
                for r in rows
            ]
        )


def dq_from_env() -> DqReader | None:
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresDqReader.from_url(url)
