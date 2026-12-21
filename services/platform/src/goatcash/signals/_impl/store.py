"""Ledger sygnałów w Postgresie (ADR-0011, E19a, pkt 7 i 9; tabela `signals`, migracja 0010).

- `PostgresSignalStore` (konto `goatcash_worker`): zapis planu przed faktem (najpóźniej
  `MAX_WRITE_LAG_MS` po chwili decyzji i nie z przyszłości; inaczej `LateWriteError`),
  idempotentny po (aktywo, kwotowanie, typ, strona, as_of); lista nierozliczonych; zapis
  rozliczenia (tylko kolumny rozliczenia, jak uprawnienia konta); świece 1 h z `candles_ref`.
- `PostgresSignalReader` (konto `goatcash_api`, sesja tylko do odczytu): sygnały bieżące,
  dziennik, ostatni sygnał aktywa i rozliczenia typów dla strażnika.
- `InMemorySignalStore`: ta sama logika w pamięci (testy workera i API).
"""

from __future__ import annotations

import math
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg

from goatcash.marketdata.api import uuid7
from goatcash.signals._impl.barriers import HOUR_MS, BarrierSpec, Side
from goatcash.signals._impl.governor import Settled
from goatcash.signals._impl.paths import LiveStat
from goatcash.signals._impl.plan import Plan
from goatcash.signals._impl.settle import CLOSED, Bar, Position, Status, is_live
from goatcash.signals._impl.shadow import StoredDecision

MAX_WRITE_LAG_MS = HOUR_MS  # zapis przed faktem: do godziny po decyzji (worker co godzinę)
CONNECT_TIMEOUT_S = 5
STATEMENT_TIMEOUT_MS = 5000


class LateWriteError(ValueError):
    """Zapis po fakcie (albo z przyszłości): odrzucony."""


def _ms(dt: datetime | None) -> int | None:
    return None if dt is None else round(dt.timestamp() * 1000)


def _dt(ms: int | None) -> datetime | None:
    return None if ms is None else datetime.fromtimestamp(ms / 1000, UTC)


@dataclass(frozen=True, slots=True)
class StoredSignal:
    public_id: str
    asset: str  # symbol waluty bazowej (np. BTC)
    quote: str
    side: Side
    signal_type: str  # klucz barier, np. H24_k1
    model_version: str
    type_status: str
    as_of_ms: int
    price: float
    entry_low: float
    entry_high: float
    stop: float
    target1: float
    target2: float
    entry_valid_until_ms: int
    close_by_ms: int
    confidence: float
    expected_net: float
    status: Status = "active"
    entry_ms: int | None = None
    entry_price: float | None = None
    exit_ms: int | None = None
    exit_price: float | None = None
    net: float | None = None
    created_ms: int | None = None  # chwila zapisu w Ledgerze (dowód zapisu przed faktem)

    @property
    def closed(self) -> bool:
        return self.status in CLOSED

    def live(self, now_ms: int) -> bool:
        return is_live(self.status, self.entry_valid_until_ms, self.close_by_ms, now_ms)

    def initial(self) -> Position:
        """Stan z chwili zapisu (rozliczenie liczy się od nowa ze wszystkich świec)."""
        return Position(
            side=self.side,
            as_of_ms=self.as_of_ms,
            entry_low=self.entry_low,
            entry_high=self.entry_high,
            stop=self.stop,
            target1=self.target1,
            entry_valid_until_ms=self.entry_valid_until_ms,
            close_by_ms=self.close_by_ms,
        )

    def with_position(self, p: Position) -> StoredSignal:
        return replace(
            self,
            status=p.status,
            entry_ms=p.entry_ms,
            entry_price=p.entry_price,
            exit_ms=p.exit_ms,
            exit_price=p.exit_price,
            net=p.net,
        )

    def settled(self) -> Settled | None:
        if self.status not in {"closed_tp", "closed_sl", "closed_time"} or self.net is None:
            return None
        return Settled(hit=self.status == "closed_tp", net=self.net, confidence=self.confidence)


def from_plan(
    plan: Plan, *, quote: str, model_version: str, type_status: str, now_ms: int
) -> StoredSignal:
    base, _, q = plan.pair.partition("/")
    if q and q != quote:
        raise ValueError(f"para {plan.pair} spoza kwotowania {quote}")
    if not (0 <= now_ms - plan.as_of_ms <= MAX_WRITE_LAG_MS):
        raise LateWriteError("zapis sygnału po fakcie albo z przyszłości")
    return StoredSignal(
        public_id=str(uuid7(now_ms)),
        asset=base,
        quote=quote,
        side=plan.side,
        signal_type=plan.spec.key,
        model_version=model_version,
        type_status=type_status,
        as_of_ms=plan.as_of_ms,
        price=plan.price,
        entry_low=plan.entry_low,
        entry_high=plan.entry_high,
        stop=plan.stop,
        target1=plan.target1,
        target2=plan.target2,
        entry_valid_until_ms=plan.entry_valid_until_ms,
        close_by_ms=plan.close_by_ms,
        confidence=plan.confidence,
        expected_net=plan.expected_net,
        created_ms=now_ms,
    )


class SignalStore(Protocol):
    def insert(self, s: StoredSignal, *, now_ms: int) -> bool: ...
    def unsettled(self) -> list[StoredSignal]: ...
    def update(self, s: StoredSignal) -> None: ...
    def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]: ...
    def settled_of(self, signal_type: str, side: str) -> list[Settled]: ...
    def recent(self, since_ms: int) -> list[StoredSignal]: ...


class SignalReader(Protocol):
    def current(self) -> list[StoredSignal]: ...
    def history(self, limit: int) -> list[StoredSignal]: ...
    def last_closed_for(self, asset: str) -> StoredSignal | None: ...
    def settled_all(self) -> list[StoredSignal]: ...


def _check_lag(s: StoredSignal, now_ms: int) -> None:
    if not (0 <= now_ms - s.as_of_ms <= MAX_WRITE_LAG_MS):
        raise LateWriteError("zapis sygnału po fakcie albo z przyszłości")


class InMemorySignalStore:
    """Ledger w pamięci (testy): ta sama idempotencja i kontrola zapisu przed faktem."""

    def __init__(self, candles: dict[tuple[str, str], list[Bar]] | None = None) -> None:
        self.rows: dict[str, StoredSignal] = {}
        self.candles = candles if candles is not None else {}
        # stan strażnika prognoz (S14) dla testów API: (horyzont, klucz) → LiveStat
        self.guard: dict[tuple[int, str], LiveStat] = {}
        # dziennik trybu cienia (S16) dla testów API
        self.shadow: list[StoredDecision] = []
        # dziennik prognoz wahań (S27b) dla testów API: wiersze `volatility.LedgerRow`
        self.volatility: list[Any] = []
        self.quarterly: list[Any] = []  # dziennik kwartalny (S26b), LedgerEntry

    def insert(self, s: StoredSignal, *, now_ms: int) -> bool:
        _check_lag(s, now_ms)
        key = (s.asset, s.quote, s.signal_type, s.side, s.as_of_ms)
        if any(
            (r.asset, r.quote, r.signal_type, r.side, r.as_of_ms) == key for r in self.rows.values()
        ):
            return False
        self.rows[s.public_id] = s
        return True

    def unsettled(self) -> list[StoredSignal]:
        return sorted((r for r in self.rows.values() if not r.closed), key=lambda r: r.as_of_ms)

    def update(self, s: StoredSignal) -> None:
        self.rows[s.public_id] = s

    def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]:
        return [
            b
            for b in self.candles.get((asset, quote), [])
            if since_ms <= b.ts_ms and b.ts_ms + HOUR_MS <= until_ms
        ]

    def forecast_guard(self) -> dict[tuple[int, str], LiveStat]:
        """Stan strażnika prognoz (S14), jak `read_guard` dla bazy."""
        return dict(self.guard)

    def quarterly_entries(self, limit: int) -> list[Any]:
        """Dziennik kwartalny (S26b), jak `PostgresQuarterlyLedger.entries`."""
        return sorted(self.quarterly, key=lambda e: e.as_of_ms, reverse=True)[:limit]

    def volatility_rows(self, since_day: int) -> list[Any]:
        """Dziennik prognoz wahań (S27b) od `since_day`, jak `PostgresVolatilityStore.rows`."""
        return [r for r in self.volatility if r.target_day >= since_day]

    def shadow_decisions(self, hypothesis: str) -> list[StoredDecision]:
        """Decyzje trybu cienia (S16), jak `shadow_decisions` dla bazy."""
        rows = (x for x in self.shadow if x.decision.hypothesis == hypothesis)
        return sorted(rows, key=lambda x: x.decision.made_ms)

    def last_bars(self, asset: str, quote: str, until_ms: int, limit: int) -> list[Bar]:
        """Ostatnie `limit` zamkniętych świec 1 h przed `until_ms`, rosnąco (jak API)."""
        own = [b for b in self.candles.get((asset, quote), []) if b.ts_ms + HOUR_MS <= until_ms]
        return own[-limit:]

    def settled_of(self, signal_type: str, side: str) -> list[Settled]:
        rows = sorted(
            (r for r in self.rows.values() if r.signal_type == signal_type and r.side == side),
            key=lambda r: (r.exit_ms or 0, r.as_of_ms),
        )
        return [x for r in rows if (x := r.settled()) is not None]

    def recent(self, since_ms: int) -> list[StoredSignal]:
        return [r for r in self.rows.values() if not r.closed or (r.exit_ms or 0) >= since_ms]

    # odczyt (API)
    def current(self) -> list[StoredSignal]:
        return sorted((r for r in self.rows.values() if not r.closed), key=lambda r: -r.as_of_ms)

    def history(self, limit: int) -> list[StoredSignal]:
        return sorted(self.rows.values(), key=lambda r: -r.as_of_ms)[:limit]

    def last_closed_for(self, asset: str) -> StoredSignal | None:
        rows = [r for r in self.rows.values() if r.asset == asset and r.closed]
        return max(rows, key=lambda r: r.as_of_ms) if rows else None

    def settled_all(self) -> list[StoredSignal]:
        return sorted(
            (r for r in self.rows.values() if r.settled() is not None),
            key=lambda r: (r.exit_ms or 0, r.as_of_ms),
        )


_COLUMNS = (
    "s.public_id, a.symbol, q.symbol, s.side, s.signal_type, s.model_version, s.type_status, "
    "s.as_of, s.price, s.entry_low, s.entry_high, s.stop, s.target1, s.target2, "
    "s.entry_valid_until, s.close_by, s.confidence, s.expected_net, s.status, s.entry_at, "
    "s.entry_price, s.exit_at, s.exit_price, s.net, s.created_at"
)
_FROM = (
    "FROM signals s JOIN assets a ON a.asset_id = s.asset_id "
    "JOIN assets q ON q.asset_id = s.quote_asset_id"
)


def _row(r: Sequence[Any]) -> StoredSignal:
    return StoredSignal(
        public_id=str(r[0]),
        asset=str(r[1]),
        quote=str(r[2]),
        side=r[3],
        signal_type=str(r[4]),
        model_version=str(r[5]),
        type_status=str(r[6]),
        as_of_ms=_ms(r[7]) or 0,
        price=float(r[8]),
        entry_low=float(r[9]),
        entry_high=float(r[10]),
        stop=float(r[11]),
        target1=float(r[12]),
        target2=float(r[13]),
        entry_valid_until_ms=_ms(r[14]) or 0,
        close_by_ms=_ms(r[15]) or 0,
        confidence=float(r[16]),
        expected_net=float(r[17]),
        status=r[18],
        entry_ms=_ms(r[19]),
        entry_price=None if r[20] is None else float(r[20]),
        exit_ms=_ms(r[21]),
        exit_price=None if r[22] is None else float(r[22]),
        net=None if r[23] is None else float(r[23]),
        created_ms=_ms(r[24]),
    )


class _Connection:
    """Jedno połączenie współdzielone przez wątki, odtwarzane raz po zerwaniu."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()

    def run[R](self, op: Callable[[psycopg.Connection[Any]], R]) -> R:
        with self._lock:
            for attempt in (1, 2):
                try:
                    if self._conn is None or self._conn.closed:
                        self._conn = self._connect()
                    return op(self._conn)
                except psycopg.errors.QueryCanceled:
                    raise
                except (psycopg.OperationalError, psycopg.InterfaceError):
                    self._conn = None
                    if attempt == 2:  # noqa: PLR2004
                        raise
        raise RuntimeError("nieosiągalne")  # pragma: no cover

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None


def _connector(url: str, *, read_only: bool) -> Callable[[], psycopg.Connection[Any]]:
    dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)
    options = f"-c statement_timeout={STATEMENT_TIMEOUT_MS}"
    if read_only:
        options = "-c default_transaction_read_only=on " + options

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(
            dsn, autocommit=True, connect_timeout=CONNECT_TIMEOUT_S, options=options
        )

    return connect


class PostgresSignalStore:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._db = _Connection(connect)

    @classmethod
    def from_url(cls, url: str) -> PostgresSignalStore:
        return cls(_connector(url, read_only=False))

    def insert(self, s: StoredSignal, *, now_ms: int) -> bool:
        _check_lag(s, now_ms)
        if not (math.isfinite(s.confidence) and s.confidence >= 0.6):  # noqa: PLR2004 (ADR-0011)
            raise ValueError("pewność poniżej 0,60")

        def op(conn: psycopg.Connection[Any]) -> bool:
            row = conn.execute(
                "INSERT INTO signals (public_id, asset_id, quote_asset_id, side, signal_type, "
                "model_version, type_status, as_of, price, entry_low, entry_high, stop, "
                "target1, target2, entry_valid_until, close_by, confidence, expected_net) "
                "SELECT %(id)s, a.asset_id, q.asset_id, %(side)s, %(type)s, %(model)s, "
                "%(tstatus)s, %(as_of)s, %(price)s, %(el)s, %(eh)s, %(stop)s, %(t1)s, %(t2)s, "
                "%(valid)s, %(close_by)s, %(conf)s, %(ev)s "
                "FROM assets a, assets q WHERE a.symbol = %(asset)s AND q.symbol = %(quote)s "
                "ON CONFLICT (asset_id, quote_asset_id, signal_type, side, as_of) DO NOTHING "
                "RETURNING signal_id",
                {
                    "id": s.public_id,
                    "side": s.side,
                    "type": s.signal_type,
                    "model": s.model_version,
                    "tstatus": s.type_status,
                    "as_of": _dt(s.as_of_ms),
                    "price": s.price,
                    "el": s.entry_low,
                    "eh": s.entry_high,
                    "stop": s.stop,
                    "t1": s.target1,
                    "t2": s.target2,
                    "valid": _dt(s.entry_valid_until_ms),
                    "close_by": _dt(s.close_by_ms),
                    "conf": s.confidence,
                    "ev": s.expected_net,
                    "asset": s.asset,
                    "quote": s.quote,
                },
            ).fetchone()
            if row is not None:
                return True
            known = conn.execute(
                "SELECT count(*) FROM assets WHERE symbol IN (%s, %s)", (s.asset, s.quote)
            ).fetchone()
            if known is None or int(known[0]) < 2:  # noqa: PLR2004
                raise ValueError(f"brak aktywa {s.asset} albo {s.quote} w assets")
            return False  # ten sam klucz już zapisany (idempotencja)

        return self._db.run(op)

    def unsettled(self) -> list[StoredSignal]:
        sql = f"SELECT {_COLUMNS} {_FROM} WHERE s.status IN ('active', 'open') ORDER BY s.as_of"
        return [_row(r) for r in self._db.run(lambda c: c.execute(sql).fetchall())]  # pyright: ignore[reportArgumentType]

    def update(self, s: StoredSignal) -> None:
        def op(conn: psycopg.Connection[Any]) -> None:
            conn.execute(
                "UPDATE signals SET status = %(status)s, entry_at = %(entry_at)s, "
                "entry_price = %(entry_price)s, exit_at = %(exit_at)s, "
                "exit_price = %(exit_price)s, net = %(net)s "
                "WHERE public_id = %(id)s AND status IN ('active', 'open')",
                {
                    "status": s.status,
                    "entry_at": _dt(s.entry_ms),
                    "entry_price": s.entry_price,
                    "exit_at": _dt(s.exit_ms),
                    "exit_price": s.exit_price,
                    "net": s.net,
                    "id": s.public_id,
                },
            )

        self._db.run(op)

    def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]:
        """Zamknięte świece 1 h `[since, until)` (koniec świecy ≤ until), rosnąco."""

        def op(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
            return conn.execute(
                "SELECT r.ts, r.open, r.high, r.low, r.close FROM candles_ref r "
                "JOIN assets a ON a.asset_id = r.asset_id "
                "JOIN assets q ON q.asset_id = r.quote_asset_id "
                "WHERE a.symbol = %(a)s AND q.symbol = %(q)s AND r.timeframe = '1h' "
                "AND r.ts >= %(since)s AND r.ts + interval '1 hour' <= %(until)s ORDER BY r.ts",
                {"a": asset, "q": quote, "since": _dt(since_ms), "until": _dt(until_ms)},
            ).fetchall()

        return [
            Bar(_ms(r[0]) or 0, float(r[1]), float(r[2]), float(r[3]), float(r[4]))
            for r in self._db.run(op)
        ]

    @property
    def connection(self) -> _Connection:
        """Połączenie dziennika (dziennik prognoz S14 korzysta z tego samego)."""
        return self._db

    def last_bars(self, asset: str, quote: str, until_ms: int, limit: int) -> list[Bar]:
        """Ostatnie `limit` zamkniętych świec 1 h przed `until_ms` (koniec ≤ until), rosnąco:
        te same świece co wykres przyszłości w API w godzinie decyzji (krok S14)."""

        def op(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
            return conn.execute(
                "SELECT r.ts, r.open, r.high, r.low, r.close FROM candles_ref r "
                "JOIN assets a ON a.asset_id = r.asset_id "
                "JOIN assets q ON q.asset_id = r.quote_asset_id "
                "WHERE a.symbol = %(a)s AND q.symbol = %(q)s AND r.timeframe = '1h' "
                "AND r.ts + interval '1 hour' <= %(until)s ORDER BY r.ts DESC LIMIT %(n)s",
                {"a": asset, "q": quote, "until": _dt(until_ms), "n": int(limit)},
            ).fetchall()

        rows = [
            Bar(_ms(r[0]) or 0, float(r[1]), float(r[2]), float(r[3]), float(r[4]))
            for r in self._db.run(op)
        ]
        return rows[::-1]

    def recent(self, since_ms: int) -> list[StoredSignal]:
        """Nierozliczone i zamknięte od `since_ms` (kolejka powiadomień ze stanu bazy)."""
        sql = (
            f"SELECT {_COLUMNS} {_FROM} WHERE s.status IN ('active', 'open') "
            "OR s.exit_at >= %s ORDER BY s.as_of"
        )
        since = _dt(since_ms)
        return [_row(r) for r in self._db.run(lambda c: c.execute(sql, (since,)).fetchall())]  # pyright: ignore[reportArgumentType]

    def settled_all(self) -> list[StoredSignal]:
        sql = (
            f"SELECT {_COLUMNS} {_FROM} WHERE s.status IN ('closed_tp', 'closed_sl', "
            "'closed_time') ORDER BY s.exit_at, s.as_of"
        )
        return [_row(r) for r in self._db.run(lambda c: c.execute(sql).fetchall())]  # pyright: ignore[reportArgumentType]

    def settled_of(self, signal_type: str, side: str) -> list[Settled]:
        def op(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
            return conn.execute(
                "SELECT status, net, confidence FROM signals WHERE signal_type = %s AND side = %s "
                "AND status IN ('closed_tp', 'closed_sl', 'closed_time') "
                "ORDER BY exit_at, as_of",
                (signal_type, side),
            ).fetchall()

        return [
            Settled(hit=r[0] == "closed_tp", net=float(r[1]), confidence=float(r[2]))
            for r in self._db.run(op)
        ]

    def close(self) -> None:
        self._db.close()


class PostgresSignalReader:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._db = _Connection(connect)

    @classmethod
    def from_url(cls, url: str) -> PostgresSignalReader:
        return cls(_connector(url, read_only=True))

    @property
    def connection(self) -> _Connection:
        """Połączenie odczytu (stan strażnika prognoz S14 czyta tym samym)."""
        return self._db

    def _select(self, where: str, params: Sequence[Any] = (), tail: str = "") -> list[StoredSignal]:
        sql = f"SELECT {_COLUMNS} {_FROM} {where} {tail}"
        return [_row(r) for r in self._db.run(lambda c: c.execute(sql, params).fetchall())]  # pyright: ignore[reportArgumentType]

    def current(self) -> list[StoredSignal]:
        return self._select("WHERE s.status IN ('active', 'open')", (), "ORDER BY s.as_of DESC")

    def history(self, limit: int) -> list[StoredSignal]:
        return self._select("", (), "ORDER BY s.as_of DESC LIMIT %s" % int(limit))  # noqa: UP031 (int)

    def last_closed_for(self, asset: str) -> StoredSignal | None:
        rows = self._select(
            "WHERE a.symbol = %s AND s.status NOT IN ('active', 'open')",
            (asset,),
            "ORDER BY s.as_of DESC LIMIT 1",
        )
        return rows[0] if rows else None

    def settled_all(self) -> list[StoredSignal]:
        return self._select(
            "WHERE s.status IN ('closed_tp', 'closed_sl', 'closed_time')",
            (),
            "ORDER BY s.exit_at, s.as_of",
        )

    def close(self) -> None:
        self._db.close()


def spec_of(key: str) -> BarrierSpec:
    h, k = key[1:].split("_k")
    return BarrierSpec(int(h), float(k))


# Wspólne połączenie i konektor dla dziennika carry (`carry_store`, krok S9).
ReconnectingConnection = _Connection
make_connector = _connector
