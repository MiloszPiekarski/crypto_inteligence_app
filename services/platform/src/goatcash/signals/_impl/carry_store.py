"""Dziennik sygnałów carry (tabela `carry_signals`, migracja 0012) i odczyt danych carry
z bazy (`funding_rates`, `premium_index`, `candles_ref`) dla workera (krok S9, decyzja S25).

Zapis przed faktem: sygnał trafia do bazy najpóźniej godzinę po chwili decyzji (CHECK
w bazie i `MAX_WRITE_LAG_MS` tutaj); pewność ≥ 0,60 i oczekiwany wynik > 0 sprawdza też baza.
Rozliczenie zamkniętego sygnału jest niezmienne (wyzwalacz w bazie).
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Literal, LiteralString, Protocol

import polars as pl
import psycopg

from goatcash.signals._impl.carry import HOUR_MS
from goatcash.signals._impl.store import (
    MAX_WRITE_LAG_MS,
    LateWriteError,
    ReconnectingConnection,
    make_connector,
)

CarryStatus = Literal["open", "closed", "invalidated"]


def _dt(ms: int | None) -> datetime | None:
    return None if ms is None else datetime.fromtimestamp(ms / 1000, UTC)


def _ms(dt: datetime | None) -> int | None:
    return None if dt is None else round(dt.timestamp() * 1000)


@dataclass(frozen=True, slots=True)
class StoredCarry:
    public_id: str
    asset: str
    quote: str
    exchange: str
    model_version: str
    type_status: str
    as_of_ms: int
    hours: int
    confidence: float
    expected_net: float
    price: float
    premium_entry: float
    status: CarryStatus = "open"
    funding_sum: float | None = None
    premium_exit: float | None = None
    net: float | None = None
    closed_ms: int | None = None
    created_ms: int | None = None

    @property
    def close_by_ms(self) -> int:
        return self.as_of_ms + self.hours * HOUR_MS


def _check(c: StoredCarry, now_ms: int) -> None:
    if now_ms - c.as_of_ms > MAX_WRITE_LAG_MS:
        raise LateWriteError("sygnał carry po fakcie: zapis później niż godzinę po decyzji")
    if not (math.isfinite(c.confidence) and c.confidence >= 0.6):  # noqa: PLR2004 (ADR-0011)
        raise ValueError("pewność poniżej 0,60")
    if not (math.isfinite(c.expected_net) and c.expected_net > 0):
        raise ValueError("oczekiwany wynik ≤ 0")


@dataclass(frozen=True, slots=True)
class StoredCarryModel:
    """Wynik treningu carry (S11, decyzja S30): `config` w formacie `carry.json`, bez plików
    artefaktu (te osobno: `model_files`, tylko worker)."""

    artifact_id: str
    manifest_sha256: str
    trained_ms: int
    config: dict[str, Any]


class CarryStore(Protocol):
    def insert(self, c: StoredCarry, *, now_ms: int) -> bool: ...

    def latest_model(self) -> StoredCarryModel | None: ...

    def model_files(self, artifact_id: str) -> dict[str, str] | None: ...

    def insert_model(self, m: StoredCarryModel, files: dict[str, str]) -> bool: ...

    def open(self) -> list[StoredCarry]: ...

    def settle(self, public_id: str, funding_sum: float, premium_exit: float, net: float,
              closed_ms: int) -> StoredCarry: ...  # fmt: skip

    def invalidate(self, public_id: str, closed_ms: int) -> StoredCarry: ...

    def history(self, limit: int) -> list[StoredCarry]: ...

    def settled_all(self) -> list[StoredCarry]: ...


class InMemoryCarryStore:
    def __init__(self) -> None:
        self.rows: dict[str, StoredCarry] = {}
        self.models: list[tuple[StoredCarryModel, dict[str, str]]] = []

    def latest_model(self) -> StoredCarryModel | None:
        if not self.models:
            return None
        return max(self.models, key=lambda m: m[0].trained_ms)[0]

    def model_files(self, artifact_id: str) -> dict[str, str] | None:
        return next((dict(f) for m, f in self.models if m.artifact_id == artifact_id), None)

    def insert_model(self, m: StoredCarryModel, files: dict[str, str]) -> bool:
        if any(x.artifact_id == m.artifact_id for x, _ in self.models):
            return False
        self.models.append((m, dict(files)))
        return True

    def insert(self, c: StoredCarry, *, now_ms: int) -> bool:
        _check(c, now_ms)
        key = (c.asset, c.quote, c.exchange, c.as_of_ms, c.hours)
        if any(
            (r.asset, r.quote, r.exchange, r.as_of_ms, r.hours) == key for r in self.rows.values()
        ):
            return False
        self.rows[c.public_id] = replace(c, created_ms=now_ms)
        return True

    def open(self) -> list[StoredCarry]:
        return sorted(
            (r for r in self.rows.values() if r.status == "open"), key=lambda r: r.as_of_ms
        )

    def _update(self, public_id: str, **kw: Any) -> StoredCarry:
        old = self.rows[public_id]
        if old.status != "open":
            raise ValueError("sygnał carry zamknięty: rozliczenie jest niezmienne")
        self.rows[public_id] = new = replace(old, **kw)
        return new

    def settle(self, public_id: str, funding_sum: float, premium_exit: float, net: float,
              closed_ms: int) -> StoredCarry:  # fmt: skip
        return self._update(public_id, status="closed", funding_sum=funding_sum,
                            premium_exit=premium_exit, net=net, closed_ms=closed_ms)  # fmt: skip

    def invalidate(self, public_id: str, closed_ms: int) -> StoredCarry:
        return self._update(public_id, status="invalidated", closed_ms=closed_ms)

    def history(self, limit: int) -> list[StoredCarry]:
        return sorted(self.rows.values(), key=lambda r: -r.as_of_ms)[:limit]

    def settled_all(self) -> list[StoredCarry]:
        return sorted((r for r in self.rows.values() if r.status == "closed"),
                      key=lambda r: r.as_of_ms)  # fmt: skip


_COLS: LiteralString = (
    "c.public_id, a.symbol, q.symbol, c.exchange, c.model_version, c.type_status, c.as_of, "
    "c.hours, c.confidence, c.expected_net, c.price, c.premium_entry, c.status, c.funding_sum, "
    "c.premium_exit, c.net, c.closed_at, c.created_at"
)
_FROM: LiteralString = (
    " FROM carry_signals c JOIN assets a ON a.asset_id = c.asset_id "
    "JOIN assets q ON q.asset_id = c.quote_asset_id"
)


def _row(r: Sequence[Any]) -> StoredCarry:
    as_of = _ms(r[6])
    assert as_of is not None  # noqa: S101 (NOT NULL w bazie)
    return StoredCarry(
        public_id=str(r[0]), asset=str(r[1]), quote=str(r[2]), exchange=str(r[3]),
        model_version=str(r[4]), type_status=str(r[5]), as_of_ms=as_of, hours=int(r[7]),
        confidence=float(r[8]), expected_net=float(r[9]), price=float(r[10]),
        premium_entry=float(r[11]), status=r[12],
        funding_sum=None if r[13] is None else float(r[13]),
        premium_exit=None if r[14] is None else float(r[14]),
        net=None if r[15] is None else float(r[15]),
        closed_ms=_ms(r[16]), created_ms=_ms(r[17]),
    )  # fmt: skip


class PostgresCarryStore:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._db = ReconnectingConnection(connect)

    @classmethod
    def from_url(cls, url: str, *, read_only: bool = False) -> PostgresCarryStore:
        return cls(make_connector(url, read_only=read_only))

    def close(self) -> None:
        """Zamknięcie połączenia (koniec procesu api; rozliczenie sygnału to `settle`)."""
        self._db.close()

    def insert(self, c: StoredCarry, *, now_ms: int) -> bool:
        _check(c, now_ms)

        def op(conn: psycopg.Connection[Any]) -> bool:
            row = conn.execute(
                "INSERT INTO carry_signals (public_id, asset_id, quote_asset_id, exchange, "
                "model_version, type_status, as_of, hours, close_by, confidence, expected_net, "
                "price, premium_entry) SELECT %(id)s, a.asset_id, q.asset_id, %(ex)s, %(model)s, "
                "%(ts)s, %(as_of)s, %(hours)s, %(close_by)s, %(conf)s, %(ev)s, %(price)s, %(prem)s "
                "FROM assets a, assets q WHERE a.symbol = %(asset)s AND q.symbol = %(quote)s "
                "ON CONFLICT (asset_id, quote_asset_id, exchange, as_of, hours) DO NOTHING "
                "RETURNING carry_id",
                {
                    "id": c.public_id,
                    "ex": c.exchange,
                    "model": c.model_version,
                    "ts": c.type_status,
                    "as_of": _dt(c.as_of_ms),
                    "hours": c.hours,
                    "close_by": _dt(c.close_by_ms),
                    "conf": c.confidence,
                    "ev": c.expected_net,
                    "price": c.price,
                    "prem": c.premium_entry,
                    "asset": c.asset,
                    "quote": c.quote,
                },
            ).fetchone()
            return row is not None

        return self._db.run(op)

    def _select(
        self, where: LiteralString, params: dict[str, Any], order: LiteralString, limit: int | None
    ) -> list[StoredCarry]:
        q: LiteralString = "SELECT " + _COLS + _FROM + " WHERE " + where + " ORDER BY " + order
        if limit is not None:
            q += " LIMIT %(limit)s"
            params = {**params, "limit": limit}
        query = q

        def op(conn: psycopg.Connection[Any]) -> list[StoredCarry]:
            return [_row(r) for r in conn.execute(query, params).fetchall()]

        return self._db.run(op)

    def open(self) -> list[StoredCarry]:
        return self._select("c.status = 'open'", {}, "c.as_of", None)

    def history(self, limit: int) -> list[StoredCarry]:
        return self._select("TRUE", {}, "c.as_of DESC", limit)

    def settled_all(self) -> list[StoredCarry]:
        return self._select("c.status = 'closed'", {}, "c.as_of", None)

    def latest_model(self) -> StoredCarryModel | None:
        def op(conn: psycopg.Connection[Any]) -> tuple[Any, ...] | None:
            return conn.execute(
                "SELECT artifact_id, manifest_sha256, trained_at, config FROM carry_models "
                "ORDER BY trained_at DESC, model_id DESC LIMIT 1"
            ).fetchone()

        r = self._db.run(op)
        if r is None:
            return None
        trained = _ms(r[2])
        assert trained is not None  # noqa: S101 (NOT NULL w bazie)
        return StoredCarryModel(str(r[0]), str(r[1]), trained, dict(r[3]))

    def model_files(self, artifact_id: str) -> dict[str, str] | None:
        def op(conn: psycopg.Connection[Any]) -> tuple[Any, ...] | None:
            return conn.execute(
                "SELECT files FROM carry_models WHERE artifact_id = %s", (artifact_id,)
            ).fetchone()

        r = self._db.run(op)
        return None if r is None else {str(k): str(v) for k, v in dict(r[0]).items()}

    def insert_model(self, m: StoredCarryModel, files: dict[str, str]) -> bool:
        def op(conn: psycopg.Connection[Any]) -> bool:
            row = conn.execute(
                "INSERT INTO carry_models (artifact_id, manifest_sha256, trained_at, config, "
                "files) VALUES (%s, %s, %s, %s::jsonb, %s::jsonb) "
                "ON CONFLICT (artifact_id) DO NOTHING RETURNING model_id",
                (m.artifact_id, m.manifest_sha256, _dt(m.trained_ms),
                 json.dumps(m.config, ensure_ascii=False), json.dumps(files)),
            ).fetchone()  # fmt: skip
            return row is not None

        return self._db.run(op)

    def _update(self, sql: LiteralString, params: dict[str, Any], public_id: str) -> StoredCarry:
        def op(conn: psycopg.Connection[Any]) -> None:
            conn.execute(sql, params)

        self._db.run(op)
        rows = self._select("c.public_id = %(id)s", {"id": public_id}, "c.as_of", 1)
        if not rows:
            raise ValueError(f"brak sygnału carry {public_id}")
        return rows[0]

    def settle(self, public_id: str, funding_sum: float, premium_exit: float, net: float,
              closed_ms: int) -> StoredCarry:  # fmt: skip
        return self._update(
            "UPDATE carry_signals SET status = 'closed', funding_sum = %(f)s, "
            "premium_exit = %(p)s, net = %(n)s, closed_at = %(at)s WHERE public_id = %(id)s",
            {"f": funding_sum, "p": premium_exit, "n": net, "at": _dt(closed_ms), "id": public_id},
            public_id,
        )

    def invalidate(self, public_id: str, closed_ms: int) -> StoredCarry:
        return self._update(
            "UPDATE carry_signals SET status = 'invalidated', closed_at = %(at)s "
            "WHERE public_id = %(id)s",
            {"at": _dt(closed_ms), "id": public_id},
            public_id,
        )


_SERIES: dict[str, LiteralString] = {
    "funding": (
        "SELECT b.symbol, (extract(epoch FROM f.ts) * 1000)::bigint, f.rate::float8 "
        "FROM funding_rates f JOIN instruments i ON i.instrument_id = f.instrument_id "
        "JOIN assets b ON b.asset_id = i.base_asset_id "
        "JOIN assets q ON q.asset_id = i.quote_asset_id "
        "WHERE i.exchange = %(ex)s AND i.kind = 'perp' AND q.symbol = %(quote)s "
        "AND b.symbol = ANY(%(bases)s) AND f.ts >= %(since)s AND f.ts <= %(until)s ORDER BY 1, 2"
    ),
    "premium": (
        "SELECT b.symbol, (extract(epoch FROM p.ts) * 1000)::bigint, p.premium "
        "FROM premium_index p JOIN instruments i ON i.instrument_id = p.instrument_id "
        "JOIN assets b ON b.asset_id = i.base_asset_id "
        "JOIN assets q ON q.asset_id = i.quote_asset_id "
        "WHERE i.exchange = %(ex)s AND i.kind = 'perp' AND q.symbol = %(quote)s "
        "AND b.symbol = ANY(%(bases)s) AND p.ts >= %(since)s AND p.ts <= %(until)s ORDER BY 1, 2"
    ),
    "closes": (
        "SELECT b.symbol, (extract(epoch FROM r.ts) * 1000)::bigint, r.close::float8 "
        "FROM candles_ref r JOIN assets b ON b.asset_id = r.asset_id "
        "JOIN assets q ON q.asset_id = r.quote_asset_id WHERE r.timeframe = '1h' "
        "AND q.symbol = %(quote)s AND b.symbol = ANY(%(bases)s) AND r.ts >= %(since)s "
        "AND r.ts <= %(until)s ORDER BY 1, 2"
    ),
}
_VALUE = {"funding": "funding", "premium": "close", "closes": "close"}


class CarryData(Protocol):
    def series(self, kind: str, bases: Sequence[str], since_ms: int, until_ms: int) -> pl.DataFrame:
        """(base, ts, wartość): funding (`funding`), premia (`close`) albo zamknięcia (`close`)."""
        ...


class PostgresCarryData:
    """Dane carry z bazy, tylko do odczytu (konto worker ma SELECT na tych tabelach)."""

    def __init__(
        self, connect: Callable[[], psycopg.Connection[Any]], *, exchange: str, quote: str
    ) -> None:
        self._db = ReconnectingConnection(connect)
        self._exchange = exchange
        self._quote = quote

    def series(self, kind: str, bases: Sequence[str], since_ms: int, until_ms: int) -> pl.DataFrame:
        params = {"ex": self._exchange, "quote": self._quote, "bases": list(bases),
                  "since": _dt(since_ms), "until": _dt(until_ms)}  # fmt: skip
        query = _SERIES[kind]

        def op(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
            return conn.execute(query, params).fetchall()

        rows = self._db.run(op)
        return pl.DataFrame(
            [(str(b), int(t), float(v)) for b, t, v in rows],
            schema=["base", "ts", _VALUE[kind]],
            orient="row",
        )
