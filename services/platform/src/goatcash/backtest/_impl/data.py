"""Dane backtestu: świece `candles_ref` i oceny E9 (`assessments`) z bazy albo z pamięci.

Endpoint `POST /v1/backtests` (E11, PR 2) czyta dane przez `BacktestData`:
- `candles(since_ms=…)` daje źródło świec z **dolną granicą czasu** (początek historii
  rozgrzewki strategii), więc zapytanie na hypertable `candles_ref` ma obie granice `ts`
  i Timescale pomija fragmenty spoza zakresu już przy planowaniu (lekcja E9: „granice czasu
  podajemy jako stałe”; test `EXPLAIN` w `test_bt_data_db.py`);
- `assessment_points` daje oceny 24 h (`horizon = 1d`) pary z `as_of` w [since, until]
  i zapisane (`created_at`) najpóźniej w `known_until_ms`.

Odtworzenie z `known_at` czyta wersje świec `candles_ref_versions` (`CANDLES_KNOWN_SQL`).
Endpoint API nie przekazuje dziś `known_at`, więc konto `goatcash_api` nie ma SELECT na tej
tabeli (najmniejsze uprawnienia; recenzja `docs/recenzje/produkt-06-replay-recenzja.md`):
nadanie wraca razem z pierwszą ścieżką API, która odtwarza z `known_at`.

Konto procesu api (`goatcash_api`) ma SELECT na `candles_ref` i `assessments`
(`infra/compose/staging/ensure-api-role.sh`); sesja działa w trybie tylko do odczytu
z limitem zapytania 5 s jak czytniki E6, E7 i E9 (lekcja E9: każdy czytnik API ma limit).
Przekroczenie limitu (`QueryCanceled`) nie jest ponawiane.

Limit czasu backtestu obejmuje też czytanie danych (audyt E11, P2): `until(deadline)` daje
źródło, które przed zapytaniem czeka na połączenie najwyżej do `deadline`, a zapytanie
dostaje `statement_timeout` = pozostały czas (najwyżej 5 s); po przekroczeniu
`BacktestTimeoutError`, jak w pętli symulacji.
"""

from __future__ import annotations

import contextlib
import math
import os
import socket
import threading
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, LiteralString, Protocol, cast

import psycopg

from goatcash.backtest._impl.context import AssessmentPoint
from goatcash.backtest._impl.engine import (
    AssessmentSource,
    BacktestTimeoutError,
    InMemoryAssessmentSource,
)
from goatcash.features.api import InMemoryRefSource, Pair, RefBar, RefCandleSource
from goatcash.marketdata.api import HOUR_MS

STATEMENT_TIMEOUT_MS = 5000
CLIENT_MARGIN_S = 1.0  # zapas strażnika ponad limit zapytania (zgłoszenie #464)

CANDLES_SQL: LiteralString = """
SELECT r.ts, r.open, r.high, r.low, r.close, r.volume, r.ingested_at
FROM candles_ref r
JOIN assets b ON b.asset_id = r.asset_id
JOIN assets q ON q.asset_id = r.quote_asset_id
WHERE b.symbol = %(base)s AND q.symbol = %(quote)s AND r.timeframe = '1h'
  AND r.ts >= %(since)s AND r.ts <= %(last_ts)s
ORDER BY r.ts
"""

# Odtworzenie „jak wiedzieliśmy wtedy” (`known_at`): dla każdej świecy wersja z największą
# chwilą zapisu ≤ `known_at` z historii `candles_ref_versions` (migracja 0024, E4-16), jak
# w cechach (`features/_impl/pgstore.py`, `_REF_BARS_KNOWN`), plus dolna granica `since`.
# Bieżące `candles_ref` z filtrem `ingested_at ≤ known_at` gubiło świece poprawione po
# `known_at` (luka zamiast starej wersji) i rozjeżdżało backtest z cechami
# (uwaga rozmowy 03, #407; rozmowa 06).
CANDLES_KNOWN_SQL: LiteralString = """
SELECT DISTINCT ON (v.ts) v.ts, v.open, v.high, v.low, v.close, v.volume, v.version_at
FROM candles_ref_versions v
JOIN assets b ON b.asset_id = v.asset_id
JOIN assets q ON q.asset_id = v.quote_asset_id
WHERE b.symbol = %(base)s AND q.symbol = %(quote)s AND v.timeframe = '1h'
  AND v.ts >= %(since)s AND v.ts <= %(last_ts)s AND v.version_at <= %(known_at)s
ORDER BY v.ts, v.version_at DESC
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

SET_TIMEOUT_SQL: LiteralString = "SELECT set_config('statement_timeout', %s, false)"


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

    def until(self, deadline: float) -> BacktestData:
        """To samo źródło z limitem czasu czytania (`time.monotonic()` ≤ `deadline`)."""
        ...


class InMemoryBacktestData:
    """`BacktestData` w pamięci (testy API); dolną granicę świec stosuje silnik."""

    def __init__(self, ref: InMemoryRefSource, assessments: AssessmentSource | None = None):
        self._ref = ref
        self._assessments = assessments or InMemoryAssessmentSource({})

    def candles(self, *, since_ms: int) -> RefCandleSource:
        return self._ref

    def until(self, deadline: float) -> BacktestData:
        return self  # w pamięci czytanie nie czeka; limit pilnuje pętla symulacji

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
        params: dict[str, object] = {
            "base": pair.base,
            "quote": pair.quote,
            "since": _dt(self._since_ms),
            "last_ts": _dt(close_until_ms - HOUR_MS),
        }
        if known_at_ms is None:
            rows = self._data.rows(CANDLES_SQL, params)
        else:
            params["known_at"] = _dt(known_at_ms)
            rows = self._data.rows(CANDLES_KNOWN_SQL, params)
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


def _shutdown_socket(conn: psycopg.Connection[Any]) -> None:
    """Zamyka gniazdo połączenia z innego wątku: oczekiwanie na odpowiedź serwera kończy się
    `OperationalError` (zgłoszenie #464)."""
    try:
        sock = socket.socket(fileno=os.dup(conn.pgconn.socket))
    except (OSError, psycopg.Error):
        return
    with contextlib.suppress(OSError), sock:
        sock.shutdown(socket.SHUT_RDWR)


class _Session:
    """Jedno połączenie (autocommit, tylko do odczytu, limit zapytania 5 s), zapytania
    szeregowane blokadą, połączenie odtwarzane po zerwaniu.

    Limit po stronie klienta (zgłoszenie #464, test degradacji E15-6): `statement_timeout`
    liczy serwer, więc przy wiszącym połączeniu (proces bazy zamrożony, TCP potwierdzane)
    zapytanie czekałoby bez końca, trzymając blokadę i miejsce backtestu. Strażnik
    (`threading.Timer`) po limicie zapytania + `CLIENT_MARGIN_S` zamyka gniazdo; zapytanie
    kończy się `BacktestTimeoutError` (503), połączenie jest odtwarzane przy następnym."""

    def __init__(
        self,
        connect: Callable[[], psycopg.Connection[Any]],
        abort: Callable[[psycopg.Connection[Any]], None] = _shutdown_socket,
        connect_timed: Callable[[int], psycopg.Connection[Any]] | None = None,
    ) -> None:
        self.connect = connect
        self.abort = abort
        # połączenie z `connect_timeout` = pozostały czas backtestu (uwaga rozmowy 03, #465:
        # po przerwaniu zawieszonego połączenia nowe łączyłoby się z serwerem jeszcze 5 s)
        self.connect_timed = connect_timed
        self.conn: psycopg.Connection[Any] | None = None
        self.lock = threading.Lock()

    def rows(
        self,
        sql: LiteralString,
        params: dict[str, object],
        deadline: float | None,
        clock: Callable[[], float],
    ) -> list[tuple[Any, ...]]:
        if deadline is None:
            self.lock.acquire()
        elif not self.lock.acquire(timeout=max(0.0, deadline - clock())):
            raise BacktestTimeoutError("backtest przekroczył limit czasu (czekanie na bazę)")
        try:
            if self.conn is None or self.conn.closed or self.conn.broken:
                left_s = None if deadline is None else deadline - clock()
                if left_s is not None and left_s <= 0:
                    raise BacktestTimeoutError("backtest przekroczył limit czasu")
                if left_s is not None and self.connect_timed is not None:
                    # libpq przyjmuje najmniej 2 s; całość i tak pilnuje limit poniżej
                    self.conn = self.connect_timed(max(2, min(5, math.ceil(left_s))))
                else:
                    self.conn = self.connect()
            timeout_ms = STATEMENT_TIMEOUT_MS
            if deadline is not None:
                left_ms = math.floor((deadline - clock()) * 1000)
                if left_ms <= 0:
                    raise BacktestTimeoutError("backtest przekroczył limit czasu")
                timeout_ms = left_ms  # powyżej limitu sesji zostaje 5 s (`_execute`)
            return self._execute(sql, params, timeout_ms)
        finally:
            self.lock.release()

    def _execute(
        self, sql: LiteralString, params: dict[str, object], timeout_ms: int
    ) -> list[tuple[Any, ...]]:
        if self.conn is None or self.conn.closed or self.conn.broken:
            self.conn = self.connect()
        conn = self.conn
        shorter = timeout_ms < STATEMENT_TIMEOUT_MS
        fired = threading.Event()

        def watchdog() -> None:
            fired.set()
            self.abort(conn)

        timer = threading.Timer(timeout_ms / 1000 + CLIENT_MARGIN_S, watchdog)
        timer.daemon = True
        timer.start()
        try:
            if shorter:
                conn.execute(SET_TIMEOUT_SQL, (str(timeout_ms),))
            try:
                return conn.execute(sql, params).fetchall()
            finally:
                if shorter and not conn.broken:
                    conn.execute(SET_TIMEOUT_SQL, (str(STATEMENT_TIMEOUT_MS),))
        except psycopg.errors.QueryCanceled:
            if shorter:  # limit backtestu, nie limit zapytania
                raise BacktestTimeoutError("backtest przekroczył limit czasu (zapytanie)") from None
            raise  # limit czasu zapytania: bez ponowienia
        except psycopg.OperationalError:
            self.conn = None
            if fired.is_set():  # wiszące połączenie zamknięte przez strażnika
                with contextlib.suppress(psycopg.Error):
                    conn.close()
                raise BacktestTimeoutError(
                    "baza nie odpowiada (limit po stronie klienta)"
                ) from None
            raise
        finally:
            timer.cancel()

    def close(self) -> None:
        with self.lock:
            if self.conn is not None:
                self.conn.close()
                self.conn = None


class PostgresBacktestData:
    """`BacktestData` w Postgresie: wspólna sesja (`_Session`) dla wszystkich wywołań;
    `until(deadline)` daje widok tej samej sesji z limitem czasu czytania."""

    def __init__(
        self,
        connect: Callable[[], psycopg.Connection[Any]],
        *,
        deadline: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        session: _Session | None = None,
    ) -> None:
        self._session = session or _Session(connect)
        self._deadline = deadline
        self._clock = clock

    @classmethod
    def from_url(cls, url: str) -> PostgresBacktestData:
        dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)

        def connect_timed(timeout_s: int) -> psycopg.Connection[Any]:
            return psycopg.connect(
                dsn,
                autocommit=True,
                connect_timeout=timeout_s,
                # bez przygotowanych zapytań: plan zawsze dla konkretnych granic czasu, więc
                # Timescale pomija fragmenty spoza zakresu (plan ogólny skanuje wszystkie;
                # psycopg przygotowuje zapytanie po 5 wykonaniach; drugi audyt E11, U11)
                prepare_threshold=None,
                options="-c default_transaction_read_only=on"
                f" -c statement_timeout={STATEMENT_TIMEOUT_MS}",
            )

        return cls(
            lambda: connect_timed(5),
            session=_Session(lambda: connect_timed(5), connect_timed=connect_timed),
        )

    def until(self, deadline: float) -> PostgresBacktestData:
        return PostgresBacktestData(
            self._session.connect, deadline=deadline, clock=self._clock, session=self._session
        )

    def rows(self, sql: LiteralString, params: dict[str, object]) -> list[tuple[Any, ...]]:
        return self._session.rows(sql, params, self._deadline, self._clock)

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
        self._session.close()
