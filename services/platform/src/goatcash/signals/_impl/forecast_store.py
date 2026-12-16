"""Dziennik prognoz w PostgreSQL (krok S14, decyzja S32; migracja 0015).

Worker korzysta z połączenia dziennika sygnałów (`PostgresSignalStore.connection`), więc
liczba połączeń konta worker się nie zmienia; api czyta tylko `forecast_guard`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import psycopg

from goatcash.signals._impl.forecast_ledger import (
    DAY_MS,
    THIN_DAYS,
    ForecastRecord,
    StoredForecast,
)
from goatcash.signals._impl.paths import LiveStat
from goatcash.signals._impl.store import ReconnectingConnection


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


_COLS = (
    "f.forecast_id, a.symbol, q.symbol, f.horizon_h, f.forecast_key, f.level, f.made_at, "
    "f.price, f.low, f.high, f.regime, f.macro, f.shown, f.status, f.observed"
)
_FROM = (
    "FROM forecast_ledger f JOIN assets a ON a.asset_id = f.asset_id "
    "JOIN assets q ON q.asset_id = f.quote_asset_id"
)


def _row(r: Sequence[Any]) -> StoredForecast:
    rec = ForecastRecord(
        asset=str(r[1]),
        quote=str(r[2]),
        horizon_h=int(r[3]),
        key=str(r[4]),
        level=float(r[5]),
        made_ms=_ms(r[6]),
        price=float(r[7]),
        low=None if r[8] is None else float(r[8]),
        high=None if r[9] is None else float(r[9]),
        regime=str(r[10]),
        macro=bool(r[11]),
        shown=bool(r[12]),
    )
    return StoredForecast(rec, int(r[0]), str(r[13]), None if r[14] is None else float(r[14]))


# Siatka strażnika w SQL (jak `on_grid`): decyzja o 00:00 UTC i numer dnia od 1970-01-01
# podzielny przez krok siatki horyzontu.
_GRID = " OR ".join(  # `%%`: modulo w zapytaniu z parametrami psycopg
    f"(f.horizon_h = {h} AND extract(epoch FROM f.made_at)::bigint %% {DAY_MS // 1000} = 0 "
    f"AND (extract(epoch FROM f.made_at)::bigint / {DAY_MS // 1000}) %% {d} = 0)"
    for h, d in THIN_DAYS.items()
)


class PostgresForecastStore:
    def __init__(self, db: ReconnectingConnection) -> None:
        self._db = db

    def insert_forecasts(self, rs: Sequence[ForecastRecord], *, now_ms: int) -> int:
        if not rs:
            return 0

        def op(conn: psycopg.Connection[Any]) -> int:
            n = 0
            with conn.transaction():
                for r in rs:
                    cur = conn.execute(
                        "INSERT INTO forecast_ledger (asset_id, quote_asset_id, horizon_h, "
                        "forecast_key, level, made_at, price, low, high, regime, macro, shown) "
                        "SELECT a.asset_id, q.asset_id, %(h)s, %(k)s, %(lv)s, %(m)s, %(p)s, "
                        "%(lo)s, %(hi)s, %(rg)s, %(mc)s, %(sh)s "
                        "FROM assets a, assets q WHERE a.symbol = %(a)s AND q.symbol = %(q)s "
                        "ON CONFLICT (asset_id, quote_asset_id, horizon_h, forecast_key, made_at) "
                        "DO NOTHING RETURNING forecast_id",
                        {
                            "h": r.horizon_h,
                            "k": r.key,
                            "lv": r.level,
                            "m": _dt(r.made_ms),
                            "p": r.price,
                            "lo": r.low,
                            "hi": r.high,
                            "rg": r.regime,
                            "mc": r.macro,
                            "sh": r.shown,
                            "a": r.asset,
                            "q": r.quote,
                        },
                    )
                    n += cur.fetchone() is not None
            return n

        return self._db.run(op)

    def open_forecasts(self, due_before_ms: int) -> list[StoredForecast]:
        sql = (
            f"SELECT {_COLS} {_FROM} WHERE f.status = 'open' "
            "AND f.made_at + make_interval(hours => f.horizon_h) <= %s ORDER BY f.made_at"
        )
        until = _dt(due_before_ms)
        rows = self._db.run(lambda c: c.execute(sql, (until,)).fetchall())  # pyright: ignore[reportArgumentType]
        return [_row(r) for r in rows]

    def settle_forecast(self, forecast_id: int, status: str, observed: float | None) -> None:
        def op(conn: psycopg.Connection[Any]) -> None:
            conn.execute(
                "UPDATE forecast_ledger SET status = %s, observed = %s, settled_at = now() "
                "WHERE forecast_id = %s AND status = 'open'",
                (status, observed, forecast_id),
            )

        self._db.run(op)

    def settled_forecasts(self, since_ms: int) -> list[StoredForecast]:
        sql = (
            f"SELECT {_COLS} {_FROM} WHERE f.status <> 'open' "
            f"AND (f.made_at >= %s OR {_GRID}) ORDER BY f.made_at"
        )
        since = _dt(since_ms)
        rows = self._db.run(lambda c: c.execute(sql, (since,)).fetchall())  # pyright: ignore[reportArgumentType]
        return [_row(r) for r in rows]

    def save_guard(self, stats: Mapping[tuple[int, str], LiveStat], *, now_ms: int) -> None:
        def op(conn: psycopg.Connection[Any]) -> None:
            with conn.transaction():
                for (h, k), s in stats.items():
                    conn.execute(
                        "INSERT INTO forecast_guard (horizon_h, forecast_key, cases, hits, days, "
                        "first_made_at, off, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (horizon_h, forecast_key) DO UPDATE SET cases = "
                        "EXCLUDED.cases, hits = EXCLUDED.hits, days = EXCLUDED.days, "
                        "first_made_at = EXCLUDED.first_made_at, off = EXCLUDED.off, "
                        "updated_at = EXCLUDED.updated_at",
                        (h, k, s.cases, s.hits, s.days, _dt(s.first_ms) if s.cases else None,
                         s.off, _dt(now_ms)),
                    )  # fmt: skip

        self._db.run(op)


def read_guard(db: ReconnectingConnection) -> dict[tuple[int, str], LiveStat]:
    """Stan strażnika dla API (`forecast_guard`)."""
    rows = db.run(
        lambda c: c.execute(
            "SELECT horizon_h, forecast_key, cases, hits, days, first_made_at, off "
            "FROM forecast_guard"
        ).fetchall()
    )
    return {
        (int(r[0]), str(r[1])): LiveStat(
            cases=int(r[2]),
            hits=int(r[3]),
            days=int(r[4]),
            first_ms=0 if r[5] is None else _ms(r[5]),
            off=bool(r[6]),
        )
        for r in rows
    }
