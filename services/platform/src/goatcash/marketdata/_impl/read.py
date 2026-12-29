"""Odczyt danych rynkowych dla API tylko do odczytu (roadmapa E6, ścieżka pracy, ADR-0008).

Źródłem jest cena referencyjna `candles_ref` (mediana giełd, E4) w jednym kwotowaniu
uniwersum (decyzja D5 z 28.11.2026: bez parametru kwotowania w API). Interwały (decyzja
D3): `1h` wprost z `candles_ref`, `4h` i `1d` liczone z pełnych okresów świec 1 h
(okres UTC wyrównany do północy: 4 albo 24 świece). Okres z brakującą świecą 1 h nie jest
zwracany: brak danych jest widoczny jako brak świecy, a nie jako świeca z niepełnych danych.

Dwie implementacje o tym samym zachowaniu: w pamięci (testy, Schemathesis bez Dockera)
i w Postgresie (proces `api`); test `make api-db-test` porównuje je na tych samych danych.
Kolejność: aktywa rosnąco po symbolu, świece od najnowszej. Paginacja kursorowa: kursor
to ostatni element poprzedniej strony (symbol albo początek świecy), bez przesunięć OFFSET.
"""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, LiteralString, Protocol, cast
from uuid import UUID

import psycopg

from goatcash.common.api import SocketWatchdog
from goatcash.marketdata._impl.dq import DATASET as DQ_DATASET
from goatcash.marketdata._impl.refprice import RefCandle
from goatcash.marketdata._impl.types import HOUR_MS, datetime_to_ms, ms_to_datetime

ApiTimeframe = Literal["1h", "4h", "1d"]
# Liczba świec 1 h w pełnym okresie interwału.
HOURS: dict[ApiTimeframe, int] = {"1h": 1, "4h": 4, "1d": 24}
DQ_ORDER = ("ok", "degraded", "stale", "down")  # od najlepszego; przegląd pokazuje najgorszy
PUBLIC_ID_PREFIX = "goatcash:asset:"


def asset_public_id(symbol: str) -> UUID:
    """Publiczny identyfikator aktywa: md5 z prefiksu i symbolu (migracja 0005).

    Wyliczany z symbolu (kolumna generowana w bazie), więc migracja w dół i ponownie
    w górę daje te same identyfikatory, a numeracja wewnętrzna `asset_id` nie wychodzi
    na zewnątrz. To nie jest zabezpieczenie (identyfikator jest publiczny).
    """
    digest = hashlib.md5((PUBLIC_ID_PREFIX + symbol).encode(), usedforsecurity=False)
    return UUID(digest.hexdigest())


@dataclass(frozen=True, slots=True)
class AssetInfo:
    public_id: UUID
    symbol: str
    name: str


@dataclass(frozen=True, slots=True)
class Bar:
    """Świeca ceny referencyjnej interwału (początek okresu w ms UTC)."""

    ts_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@dataclass(frozen=True, slots=True)
class OverviewRow:
    asset: AssetInfo
    ts_ms: int  # początek ostatniej świecy 1 h
    close: Decimal
    close_24h_ago: Decimal | None  # zamknięcie świecy sprzed 24 h (brak świecy = None)
    volume_24h: Decimal | None  # suma 24 ostatnich świec, tylko gdy są wszystkie
    dq_status: str | None  # najgorszy status DQ giełd pary (brak wpisów = None)


class MarketReader(Protocol):
    def list_assets(self, after: str | None, limit: int) -> list[AssetInfo]:
        """Aktywa rosnąco po symbolu, po symbolu `after` (wyłącznie)."""
        ...

    def get_asset(self, public_id: UUID) -> AssetInfo | None: ...

    def candles(
        self, public_id: UUID, timeframe: ApiTimeframe, before_ms: int | None, limit: int
    ) -> list[Bar]:
        """Świece od najnowszej, o początku przed `before_ms` (wyłącznie)."""
        ...

    def overview(self) -> list[OverviewRow]: ...


def period_start(ts_ms: int, timeframe: ApiTimeframe) -> int:
    span = HOURS[timeframe] * HOUR_MS
    return ts_ms - ts_ms % span


def aggregate(hourly: Iterable[Bar], timeframe: ApiTimeframe) -> list[Bar]:
    """Pełne okresy interwału ze świec 1 h, rosnąco; okres z brakującą świecą pominięty."""
    need = HOURS[timeframe]
    if need == 1:
        return sorted(hourly, key=lambda b: b.ts_ms)
    groups: dict[int, list[Bar]] = {}
    for bar in hourly:
        groups.setdefault(period_start(bar.ts_ms, timeframe), []).append(bar)
    result: list[Bar] = []
    for start in sorted(groups):
        bars = sorted(groups[start], key=lambda b: b.ts_ms)
        if len({b.ts_ms for b in bars}) != need:
            continue
        result.append(
            Bar(
                ts_ms=start,
                open=bars[0].open,
                high=max(b.high for b in bars),
                low=min(b.low for b in bars),
                close=bars[-1].close,
                volume=sum((b.volume for b in bars), Decimal(0)),
            )
        )
    return result


def worst_dq(statuses: Iterable[str]) -> str | None:
    found = [s for s in statuses if s in DQ_ORDER]
    return max(found, key=DQ_ORDER.index) if found else None


def overview_row(asset: AssetInfo, hourly: Sequence[Bar], dq: Iterable[str]) -> OverviewRow | None:
    """Wiersz przeglądu z rosnących świec 1 h aktywa (brak świec = brak wiersza)."""
    if not hourly:
        return None
    last = hourly[-1]
    by_ts = {b.ts_ms: b for b in hourly}
    ago = by_ts.get(last.ts_ms - 24 * HOUR_MS)
    window = [by_ts.get(last.ts_ms - i * HOUR_MS) for i in range(24)]
    volume = None
    if all(b is not None for b in window):
        volume = sum((cast(Bar, b).volume for b in window), Decimal(0))
    return OverviewRow(
        asset=asset,
        ts_ms=last.ts_ms,
        close=last.close,
        close_24h_ago=None if ago is None else ago.close,
        volume_24h=volume,
        dq_status=worst_dq(dq),
    )


class InMemoryReader:
    """`MarketReader` na liście `RefCandle` (jedno kwotowanie) i statusach DQ par."""

    def __init__(
        self,
        quote: str,
        names: dict[str, str],
        refs: Iterable[RefCandle],
        dq: dict[str, list[str]] | None = None,
    ) -> None:
        self._assets = {
            s: AssetInfo(asset_public_id(s), s, n) for s, n in sorted(names.items()) if s != quote
        }
        self._by_id = {a.public_id: a for a in self._assets.values()}
        self._hourly: dict[str, list[Bar]] = {}
        for r in refs:
            if r.quote != quote or r.timeframe != "1h" or r.base not in self._assets:
                continue
            self._hourly.setdefault(r.base, []).append(
                Bar(r.ts_ms, r.open, r.high, r.low, r.close, r.volume)
            )
        for bars in self._hourly.values():
            bars.sort(key=lambda b: b.ts_ms)
        self._dq = dq or {}

    def list_assets(self, after: str | None, limit: int) -> list[AssetInfo]:
        items = [a for s, a in self._assets.items() if after is None or s > after]
        return items[:limit]

    def get_asset(self, public_id: UUID) -> AssetInfo | None:
        return self._by_id.get(public_id)

    def candles(
        self, public_id: UUID, timeframe: ApiTimeframe, before_ms: int | None, limit: int
    ) -> list[Bar]:
        asset = self._by_id.get(public_id)
        if asset is None:
            return []
        bars = aggregate(self._hourly.get(asset.symbol, []), timeframe)
        bars = [b for b in reversed(bars) if before_ms is None or b.ts_ms < before_ms]
        return bars[:limit]

    def overview(self) -> list[OverviewRow]:
        rows = [
            overview_row(a, self._hourly.get(s, []), self._dq.get(s, []))
            for s, a in self._assets.items()
        ]
        return [r for r in rows if r is not None]


# --- Postgres ---

_ASSETS: LiteralString = """
SELECT a.public_id, a.symbol, a.name FROM assets a
WHERE EXISTS (
    SELECT 1 FROM instruments i JOIN assets q ON q.asset_id = i.quote_asset_id
    WHERE i.base_asset_id = a.asset_id AND q.symbol = %(quote)s
)
"""

# Okresy 4 h i 1 d: date_bin z początkiem 2000-01-01 00:00 UTC (wyrównanie do północy UTC,
# jak `period_start`); bez funkcji Timescale, więc ten sam SQL działa na czystym Postgresie.
_CANDLES: LiteralString = """
SELECT date_bin(%(span)s::interval, r.ts, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS bucket,
       (array_agg(r.open ORDER BY r.ts))[1], max(r.high), min(r.low),
       (array_agg(r.close ORDER BY r.ts DESC))[1], sum(r.volume)
FROM candles_ref r
JOIN assets a ON a.asset_id = r.asset_id
JOIN assets q ON q.asset_id = r.quote_asset_id
WHERE a.public_id = %(id)s AND q.symbol = %(quote)s AND r.timeframe = '1h'
  AND (%(before)s::timestamptz IS NULL OR r.ts < %(before)s::timestamptz)
GROUP BY bucket
HAVING count(*) = %(need)s
ORDER BY bucket DESC
LIMIT %(limit)s
"""

# Świece wykresu (drugi audyt E12b, U13) w dwóch krokach, jak przegląd rynku: bez dolnej
# granicy czasu `_CANDLES` grupuje całą historię pary od 2023 roku (dla 1 d limit 200 to
# ok. 200 dni z ok. 1400). Krok 1: ostatnia świeca 1 h przed kursorem (indeks klucza
# głównego, od najnowszego fragmentu). Krok 2: okno o stałych granicach z zapasem na luki.
# Gdy okno da mniej niż `limit` okresów (luki, początek historii), wynik liczy `_CANDLES`
# bez okna, więc odpowiedź jest zawsze taka sama jak bez okna.
CANDLES_LATEST: LiteralString = """
SELECT r.ts FROM candles_ref r
WHERE r.asset_id = (SELECT asset_id FROM assets WHERE public_id = %(id)s)
  AND r.quote_asset_id = (SELECT asset_id FROM assets WHERE symbol = %(quote)s)
  AND r.timeframe = '1h'
  AND (%(before)s::timestamptz IS NULL OR r.ts < %(before)s::timestamptz)
ORDER BY r.ts DESC
LIMIT 1
"""

CANDLES_WINDOW: LiteralString = """
SELECT date_bin(%(span)s::interval, r.ts, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS bucket,
       (array_agg(r.open ORDER BY r.ts))[1], max(r.high), min(r.low),
       (array_agg(r.close ORDER BY r.ts DESC))[1], sum(r.volume)
FROM candles_ref r
WHERE r.asset_id = (SELECT asset_id FROM assets WHERE public_id = %(id)s)
  AND r.quote_asset_id = (SELECT asset_id FROM assets WHERE symbol = %(quote)s)
  AND r.timeframe = '1h'
  AND r.ts >= %(since)s AND r.ts <= %(until)s
GROUP BY bucket
HAVING count(*) = %(need)s
ORDER BY bucket DESC
LIMIT %(limit)s
"""
EPOCH_2000 = datetime(2000, 1, 1, tzinfo=UTC)


def candles_window_start(latest: datetime, hours: int, limit: int) -> datetime:
    """Początek okna: okres ostatniej świecy (może być niepełny) i `limit` pełnych okresów
    przed nim, plus zapas ćwierci limitu na luki (okres z luką nie jest pełny)."""
    span = timedelta(hours=hours)
    bucket = EPOCH_2000 + ((latest - EPOCH_2000) // span) * span
    return bucket - (limit + limit // 4 + 1) * span


# Przegląd rynku (E6) w dwóch krokach, żeby Timescale pomijał stare fragmenty (chunki)
# `candles_ref` (pomiar właściciela 04.12.2026 i plan zapytania: poprzednie zapytanie z zależnym
# podzapytaniem `max(ts)` przechodziło przez wszystkie tygodniowe fragmenty od 2023 roku dla
# każdej pary i o pełnej godzinie przekraczało limit 5 s):
# 1. czas ostatniej świecy 1 h pary: `ORDER BY ts DESC LIMIT 1` (indeks klucza głównego,
#    uporządkowane przeglądanie fragmentów od najnowszego);
# 2. świece z okna [ostatnia − 24 h, ostatnia] ze stałymi granicami (pomijanie fragmentów
#    przy starcie zapytania).
OVERVIEW_LATEST: LiteralString = """
SELECT r.ts FROM candles_ref r
WHERE r.asset_id = (SELECT asset_id FROM assets WHERE public_id = %(id)s)
  AND r.quote_asset_id = (SELECT asset_id FROM assets WHERE symbol = %(quote)s)
  AND r.timeframe = '1h'
ORDER BY r.ts DESC
LIMIT 1
"""

OVERVIEW_WINDOW: LiteralString = """
SELECT r.ts, r.open, r.high, r.low, r.close, r.volume
FROM candles_ref r
WHERE r.asset_id = (SELECT asset_id FROM assets WHERE public_id = %(id)s)
  AND r.quote_asset_id = (SELECT asset_id FROM assets WHERE symbol = %(quote)s)
  AND r.timeframe = '1h'
  AND r.ts >= %(since)s AND r.ts <= %(until)s
ORDER BY r.ts
"""

_DQ: LiteralString = """
SELECT s.status FROM dq_status s
JOIN instruments i ON i.instrument_id = s.instrument_id
JOIN assets a ON a.asset_id = i.base_asset_id
JOIN assets q ON q.asset_id = i.quote_asset_id
WHERE a.public_id = %(id)s AND q.symbol = %(quote)s AND s.dataset = %(dataset)s
"""


_PAIR_DQ: LiteralString = """
SELECT s.status FROM dq_status s
JOIN instruments i ON i.instrument_id = s.instrument_id
JOIN assets a ON a.asset_id = i.base_asset_id
JOIN assets q ON q.asset_id = i.quote_asset_id
WHERE a.symbol = %(base)s AND q.symbol = %(quote)s AND s.dataset = %(dataset)s
"""


def pair_dq_status(conn: psycopg.Connection[Any], base: str, quote: str) -> str | None:
    """Najgorszy status DQ świec 1 h giełd pary (jak przegląd rynku); brak wpisów = None.

    Dla oceny ryzyka E9 (proces worker, konto `goatcash_worker` z SELECT na `dq_status`,
    `instruments` i `assets`).
    """
    rows = conn.execute(_PAIR_DQ, {"base": base, "quote": quote, "dataset": DQ_DATASET}).fetchall()
    return worst_dq(str(r[0]) for r in rows)


def _ms(value: object) -> int:
    return datetime_to_ms(cast(datetime, value))


STATEMENT_TIMEOUT_MS = 5000  # limit jednego zapytania (opcja połączenia; rola api ma ten sam)
# Wspólny termin całego przeglądu rynku (trzeci audyt E9, D3; lekcja E11: „limit obejmuje
# każdy etap wywołania”): przegląd to 1 + 3 × liczba par zapytań po kolei, każde do 5 s, więc
# bez wspólnego terminu wywołanie mogło trwać ok. 60 s (pomiar właściciela 04.12.2026).
OVERVIEW_BUDGET_S = 10.0
SET_TIMEOUT_SQL: LiteralString = "SELECT set_config('statement_timeout', %s, false)"
# Limit po stronie klienta (#464, test degradacji E15-6): `statement_timeout` liczy serwer, więc
# gdy proces bazy albo pośrednik przestaje odpowiadać na otwartym połączeniu (TCP potwierdzane),
# odczyt czekał bez końca, a z nim wszystkie wywołania czekające na blokadę. Strażnik zamyka
# gniazdo po limicie zapytania plus zapas, co kończy oczekiwanie `OperationalError` (503 w API);
# czytnik odtwarza połączenie przy następnym wywołaniu. Czekanie na blokadę ma ten sam limit,
# więc równoległe wywołanie dostaje 503, zamiast stać za zawieszonym zapytaniem.
CLIENT_MARGIN_S = 1.0
# Wspólny limit jednego wywołania: czekanie na blokadę, nawiązanie połączenia i zapytanie.
CALL_LIMIT_S = STATEMENT_TIMEOUT_MS / 1000 + CLIENT_MARGIN_S
LOCK_WAIT_S = CALL_LIMIT_S
MIN_CONNECT_S = 2  # najkrótszy `connect_timeout`, jaki libpq przyjmuje (sekundy, całkowite)


def _overview_timeout() -> psycopg.errors.QueryCanceled:
    """Przekroczony termin przeglądu: ten sam błąd co limit zapytania (503 w API)."""
    return psycopg.errors.QueryCanceled("przegląd rynku przekroczył limit czasu całego wywołania")


# Pula połączeń czytnika (E15, beta10 rozmowy 09, 25.12.2026: przy jednym połączeniu z blokadą
# wszystkie odczyty rynku szły po kolei i p95 rosło do sekund przy ok. 100 żądaniach/s). Budżet
# konta `goatcash_api` to CONNECTION LIMIT 34 (`ensure-api-role.sh`): poza tą pulą proces api
# trzyma po jednym połączeniu w 9 innych czytnikach, api działa w `WEB_CONCURRENCY` (2) procesach
# (E15 N3, 28.12.2026), a backtest-worker tym samym kontem ma 2; 2 × (6 + 9) + 2 + 2 = 34 (test
# budżetu: `tests/marketdata/test_read_pool.py`).
POOL_SIZE = 6
API_ROLE_CONNECTION_LIMIT = 34


class PostgresReader:
    """`MarketReader` w Postgresie: pula do `POOL_SIZE` połączeń (autocommit, tylko do odczytu).

    Konto procesu api (`goatcash_api`) ma tylko SELECT na tabelach rynkowych (konto
    `infra/compose/staging/ensure-api-role.sh`); sesja dodatkowo działa z
    `default_transaction_read_only`. Każde wywołanie bierze jedno miejsce w puli (semafor)
    i jedno połączenie na wyłączność; połączenia powstają leniwie, wracają do puli po udanym
    wywołaniu, a po błędzie połączenia są zamykane i odtwarzane przy następnym wywołaniu.

    Przegląd rynku (`overview`) ma wspólny termin `OVERVIEW_BUDGET_S` (10 s) na wszystkie swoje
    zapytania: każde kolejne dostaje `statement_timeout` = pozostały czas (najwyżej 5 s),
    a po terminie przegląd kończy się `QueryCanceled` (503 w API, jak przy limicie zapytania).
    Zmiana limitu, zapytanie i powrót do 5 s idą na połączeniu wziętym na wyłączność, więc inne
    wywołania nie dostają skróconego limitu.

    Limit po stronie klienta (#464): strażnik zamyka gniazdo, gdy serwer nie odpowiada dłużej
    niż limit zapytania plus `CLIENT_MARGIN_S`; całe wywołanie (czekanie na miejsce w puli, nowe
    połączenie, zapytanie) mieści się w `CALL_LIMIT_S`. Przekroczenie kończy się
    `OperationalError` (503).
    """

    def __init__(
        self,
        connect: Callable[[int], psycopg.Connection[Any]],
        quote: str,
        pool_size: int = POOL_SIZE,
    ) -> None:
        """`connect(timeout_s)`: nowe połączenie z `connect_timeout` = `timeout_s` sekund."""
        if pool_size < 1:
            raise ValueError("pool_size musi być ≥ 1")
        self._connect = connect
        self._quote = quote
        self._slots = threading.BoundedSemaphore(pool_size)
        self._idle: list[psycopg.Connection[Any]] = []
        self._mu = threading.Lock()  # chroni `_idle` i `_closed` (krótko, bez zapytań)
        self._closed = False

    @classmethod
    def from_url(cls, url: str, quote: str) -> PostgresReader:
        dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)

        def connect(timeout_s: int) -> psycopg.Connection[Any]:
            return psycopg.connect(
                dsn,
                autocommit=True,
                connect_timeout=timeout_s,
                options="-c default_transaction_read_only=on"
                f" -c statement_timeout={STATEMENT_TIMEOUT_MS}",
            )

        return cls(connect, quote)

    def _acquire(self, deadline: float | None, call_end: float) -> None:
        """Miejsce w puli do końca limitu wywołania (z `deadline` przeglądu krócej)."""
        if deadline is None:
            if not self._slots.acquire(timeout=max(0.0, call_end - time.monotonic())):
                raise psycopg.OperationalError("czytnik danych rynkowych zajęty (limit czasu)")
        elif not self._slots.acquire(timeout=max(0.0, min(deadline, call_end) - time.monotonic())):
            raise _overview_timeout()

    def _take_idle(self) -> psycopg.Connection[Any] | None:
        """Wolne, sprawne połączenie z puli (zerwane zamyka i pomija) albo None."""
        while True:
            with self._mu:
                if not self._idle:
                    return None
                conn = self._idle.pop()
            if not (conn.closed or conn.broken):
                return conn
            conn.close()

    def _give_back(self, conn: psycopg.Connection[Any]) -> None:
        with self._mu:
            if not self._closed and not (conn.closed or conn.broken):
                self._idle.append(conn)
                return
        conn.close()

    def _connect_within(self, call_end: float) -> psycopg.Connection[Any]:
        """Nowe połączenie najpóźniej do `call_end` (limit #464 obejmuje też nawiązanie).

        `connect_timeout` libpq liczy się osobno dla każdego adresu hosta (np. `localhost`:
        IPv4 i IPv6), więc przy zamrożonym serwerze nawiązanie trwało jego wielokrotność
        (CI #529: 10 s zamiast 5 s). Nawiązanie idzie w osobnym wątku, a wywołanie czeka
        najwyżej do `call_end`; połączenie nawiązane po terminie wątek sam zamyka."""
        left = call_end - time.monotonic()
        result: list[psycopg.Connection[Any]] = []
        error: list[BaseException] = []
        mu = threading.Lock()
        abandoned = False

        def run() -> None:
            try:
                conn = self._connect(max(MIN_CONNECT_S, math.floor(left)))
            except BaseException as exc:  # przekazany do wywołującego
                error.append(exc)
                return
            with mu:
                if not abandoned:
                    result.append(conn)
                    return
            conn.close()

        worker = threading.Thread(target=run, name="marketdata-connect", daemon=True)
        worker.start()
        worker.join(max(0.0, call_end - time.monotonic()))
        with mu:
            if result:
                return result[0]
            if not error:
                abandoned = True
                raise psycopg.OperationalError("nawiązanie połączenia z bazą przekroczyło limit")
        raise error[0]

    def _rows(
        self, sql: LiteralString, params: dict[str, object], deadline: float | None = None
    ) -> list[tuple[Any, ...]]:
        """Zapytanie na połączeniu z puli; z `deadline` (`time.monotonic()`) limit zapytania
        = pozostały czas (najwyżej 5 s), a po terminie `QueryCanceled` bez zapytania."""
        call_end = time.monotonic() + CALL_LIMIT_S
        self._acquire(deadline, call_end)
        try:
            timeout_ms = STATEMENT_TIMEOUT_MS
            if deadline is not None:
                left_ms = math.floor((deadline - time.monotonic()) * 1000)
                if left_ms <= 0:
                    raise _overview_timeout()
                timeout_ms = min(left_ms, STATEMENT_TIMEOUT_MS)
            conn = self._take_idle()
            if conn is None:
                left_s = math.floor(call_end - time.monotonic())
                if left_s < MIN_CONNECT_S:
                    raise psycopg.OperationalError("za mało czasu na nowe połączenie z bazą")
                conn = self._connect_within(call_end)
            shorter = timeout_ms < STATEMENT_TIMEOUT_MS
            watchdog = SocketWatchdog(
                conn,
                max(0.0, min(timeout_ms / 1000 + CLIENT_MARGIN_S, call_end - time.monotonic())),
            )
            try:
                with watchdog:
                    if shorter:
                        conn.execute(SET_TIMEOUT_SQL, (str(timeout_ms),))
                    try:
                        rows = conn.execute(sql, params).fetchall()
                    finally:
                        if shorter and not conn.broken:
                            conn.execute(SET_TIMEOUT_SQL, (str(STATEMENT_TIMEOUT_MS),))
            except psycopg.OperationalError as err:
                conn.close()
                if watchdog.fired:
                    raise psycopg.OperationalError(
                        "baza nie odpowiedziała w limicie czasu klienta"
                    ) from err
                raise
            except BaseException:
                self._give_back(conn)  # np. błąd SQL: połączenie sprawne (autocommit)
                raise
            self._give_back(conn)
            return rows
        finally:
            self._slots.release()

    def close(self) -> None:
        """Zamyka wolne połączenia; zajęte zamkną się przy oddaniu do puli."""
        with self._mu:
            self._closed = True
            idle, self._idle = self._idle, []
        for conn in idle:
            conn.close()

    def list_assets(
        self, after: str | None, limit: int, deadline: float | None = None
    ) -> list[AssetInfo]:
        rows = self._rows(
            _ASSETS + " AND (%(after)s::text IS NULL OR a.symbol > %(after)s::text) "
            "ORDER BY a.symbol LIMIT %(limit)s",
            {"quote": self._quote, "after": after, "limit": limit},
            deadline,
        )
        return [AssetInfo(cast(UUID, r[0]), str(r[1]), str(r[2])) for r in rows]

    def get_asset(self, public_id: UUID) -> AssetInfo | None:
        rows = self._rows(
            _ASSETS + " AND a.public_id = %(id)s", {"quote": self._quote, "id": public_id}
        )
        return (
            None
            if not rows
            else AssetInfo(cast(UUID, rows[0][0]), str(rows[0][1]), str(rows[0][2]))
        )

    def candles(
        self, public_id: UUID, timeframe: ApiTimeframe, before_ms: int | None, limit: int
    ) -> list[Bar]:
        before = None if before_ms is None else ms_to_datetime(before_ms)
        params: dict[str, object] = {
            "span": timedelta(hours=HOURS[timeframe]),
            "id": public_id,
            "quote": self._quote,
            "before": before,
            "need": HOURS[timeframe],
            "limit": limit,
        }
        latest = self._rows(CANDLES_LATEST, params)
        if not latest:
            return []
        until = cast(datetime, latest[0][0])
        since = candles_window_start(until, HOURS[timeframe], limit)
        rows = self._rows(CANDLES_WINDOW, {**params, "since": since, "until": until})
        if len(rows) < limit:  # luki albo początek historii: pełne zapytanie bez okna
            rows = self._rows(_CANDLES, params)
        return [Bar(_ms(r[0]), r[1], r[2], r[3], r[4], r[5]) for r in rows]

    def overview(self) -> list[OverviewRow]:
        deadline = time.monotonic() + OVERVIEW_BUDGET_S  # wspólny termin wszystkich zapytań
        result: list[OverviewRow] = []
        for asset in self.list_assets(None, 10_000, deadline):
            params: dict[str, object] = {"id": asset.public_id, "quote": self._quote}
            latest = self._rows(OVERVIEW_LATEST, params, deadline)
            hourly: list[Bar] = []
            if latest:
                until = cast(datetime, latest[0][0])
                window = {**params, "since": until - timedelta(hours=24), "until": until}
                hourly = [
                    Bar(_ms(r[0]), r[1], r[2], r[3], r[4], r[5])
                    for r in self._rows(OVERVIEW_WINDOW, window, deadline)
                ]
            dq = [str(r[0]) for r in self._rows(_DQ, {**params, "dataset": DQ_DATASET}, deadline)]
            row = overview_row(asset, hourly, dq)
            if row is not None:
                result.append(row)
        return result
