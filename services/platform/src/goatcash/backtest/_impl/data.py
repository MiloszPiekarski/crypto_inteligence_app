"""Dane backtestu: świece `candles_ref` i oceny E9 (`assessments`) z bazy albo z pamięci.

Endpoint `POST /v1/backtests` (E11, PR 2) czyta dane przez `BacktestData`:
- `candles(since_ms=…)` daje źródło świec z **dolną granicą czasu** (początek historii
  rozgrzewki strategii), więc zapytanie na hypertable `candles_ref` ma obie granice `ts`
  i Timescale pomija fragmenty spoza zakresu już przy planowaniu (lekcja E9: „granice czasu
  podajemy jako stałe”; test `EXPLAIN` w `test_bt_data_db.py`);
- `assessment_points` daje oceny 24 h (`horizon = 1d`) pary z `as_of` w [since, until]
  i zapisane (`created_at`) najpóźniej w `known_until_ms`.

Konto procesu api (`goatcash_api`) ma SELECT na `candles_ref` i `assessments`
(`infra/compose/staging/ensure-api-role.sh`); sesja działa w trybie tylko do odczytu
z limitem zapytania 5 s jak czytniki E6, E7 i E9 (lekcja E9: każdy czytnik API ma limit).
Przekroczenie limitu (`QueryCanceled`) nie jest ponawiane.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, LiteralString, Protocol, cast

import psycopg

from goatcash.backtest._impl.context import AssessmentPoint
from goatcash.backtest._impl.engine import AssessmentSource, InMemoryAssessmentSource
from goatcash.features.api import InMemoryRefSource, Pair, RefBar, RefCandleSource
from goatcash.marketdata.api import HOUR_MS

STATEMENT_TIMEOUT_MS = 5000

CANDLES_SQL: LiteralString = """
SELECT r.ts, r.open, r.high, r.low, r.close, r.volume, r.ingested_at
FROM candles_ref r
JOIN assets b ON b.asset_id = r.asset_id
JOIN assets q ON q.asset_id = r.quote_asset_id
WHERE b.symbol = %(base)s AND q.symbol = %(quote)s AND r.timeframe = '1h'
  AND r.ts >= %(since)s AND r.ts <= %(last_ts)s
  AND (%(known_at)s::timestamptz IS NULL OR r.ingested_at <= %(known_at)s::timestamptz)
ORDER BY r.ts
"""

ASSESSMENTS_SQL: LiteralString = """
SELECT a.as_of, a.created_at, a.p_up
FROM assessments a
JOIN assets b ON b.asset_id = a.asset_id
JOIN assets q ON q.asset_id = a.quote_asset_id
WHERE b.symbol = %(base)s AND q.symbol = %(quote)s AND a.horizon = '1d'
  AND a.as_of >= %(since)s AND a.as_of <= %(until)s AND a.created_at <= %(until)s
ORDER BY a.as_of, a.created_at
"""


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def _ms(value: object) -> int:
    return round(cast(datetime, value).timestamp() * 1000)


class BacktestData(Protocol):
    def candles(self, *, since_ms: int) -> RefCandleSource:
        """Źródło świec 1 h z `ts ≥ since_ms` (górną granicę daje `MarketView(as_of)`)."""
        ...

    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        """Oceny 24 h pary z `as_of` w [since, known_until], zapisane ≤ known_until."""
        ...


class InMemoryBacktestData:
    """`BacktestData` w pamięci (testy API); dolną granicę świec stosuje silnik."""

    def __init__(self, ref: InMemoryRefSource, assessments: AssessmentSource | None = None):
        self._ref = ref
        self._assessments = assessments or InMemoryAssessmentSource({})

    def candles(self, *, since_ms: int) -> RefCandleSource:
        return self._ref

    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        return [
            p
            for p in self._assessments.assessment_points(
                pair, since_ms=since_ms, known_until_ms=known_until_ms
            )
            if p.as_of_ms <= known_until_ms
        ]


class _Bounded:
    """Źródło świec z bazy ze stałą dolną granicą `ts`."""

    def __init__(self, data: PostgresBacktestData, since_ms: int) -> None:
        self._data = data
        self._since_ms = since_ms

    def pairs(self) -> Sequence[Pair]:
        raise NotImplementedError("backtest czyta jedną, znaną parę")

    def ref_bars(
        self, pair: Pair, *, close_until_ms: int, known_at_ms: int | None
    ) -> Sequence[RefBar]:
        rows = self._data.rows(
            CANDLES_SQL,
            {
                "base": pair.base,
                "quote": pair.quote,
                "since": _dt(self._since_ms),
                "last_ts": _dt(close_until_ms - HOUR_MS),
                "known_at": None if known_at_ms is None else _dt(known_at_ms),
            },
        )
        return [
            RefBar(
                ts_ms=_ms(r[0]),
                open=float(r[1]),
                high=float(r[2]),
                low=float(r[3]),
                close=float(r[4]),
                volume=float(r[5]),
                ingested_at_ms=_ms(r[6]),
            )
            for r in rows
        ]


class PostgresBacktestData:
    """`BacktestData` w Postgresie: jedno połączenie (autocommit, tylko do odczytu, limit
    zapytania 5 s), zapytania szeregowane blokadą, połączenie odtwarzane po zerwaniu."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()

    @classmethod
    def from_url(cls, url: str) -> PostgresBacktestData:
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

    def rows(self, sql: LiteralString, params: dict[str, object]) -> list[tuple[Any, ...]]:
        with self._lock:
            if self._conn is None or self._conn.closed or self._conn.broken:
                self._conn = self._connect()
            try:
                return self._conn.execute(sql, params).fetchall()
            except psycopg.errors.QueryCanceled:
                raise  # limit czasu: bez ponowienia
            except psycopg.OperationalError:
                self._conn = None
                raise

    def candles(self, *, since_ms: int) -> RefCandleSource:
        return _Bounded(self, since_ms)

    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        rows = self.rows(
            ASSESSMENTS_SQL,
            {
                "base": pair.base,
                "quote": pair.quote,
                "since": _dt(since_ms),
                "until": _dt(known_until_ms),
            },
        )
        return [
            AssessmentPoint(_ms(r[0]), _ms(r[1]), None if r[2] is None else float(r[2]))
            for r in rows
        ]

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
