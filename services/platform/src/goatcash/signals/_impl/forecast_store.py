"""Dziennik prognoz w PostgreSQL (krok S14, decyzja S32; migracja 0015).

Worker korzysta z połączenia dziennika sygnałów (`PostgresSignalStore.connection`), więc
liczba połączeń konta worker się nie zmienia; api czyta tylko `forecast_guard`. Agregaty
strażnika liczy baza (okno z indeksu po `made_at`, dni z siatki z indeksu częściowego),
a nie Python na wszystkich wierszach (recenzja S14, W4).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import psycopg

from goatcash.signals._impl.forecast_ledger import (
    ForecastRecord,
    GuardInputs,
    StoredForecast,
    WindowAgg,
)
from goatcash.signals._impl.paths import HOUR_MS, LiveStat
from goatcash.signals._impl.store import ReconnectingConnection

GUARD_STALE_MS = 3 * HOUR_MS  # starszy stan strażnika: bez liczb na żywo na stronie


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


# Siatka strażnika: kolumna `on_grid` ustawiana przez wyzwalacz przy zapisie (jak `on_grid`
# w kodzie, CHECK w migracji 0015), z indeksem częściowym `forecast_ledger_grid`.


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
        """Rozliczenie: chwilę (`settled_at`) ustawia wyzwalacz w bazie (recenzja S14, W2)."""

        def op(conn: psycopg.Connection[Any]) -> None:
            conn.execute(
                "UPDATE forecast_ledger SET status = %s, observed = %s "
                "WHERE forecast_id = %s AND status = 'open'",
                (status, observed, forecast_id),
            )

        self._db.run(op)

    def guard_inputs(self, since_ms: int) -> GuardInputs:
        """Okno `LIVE_DAYS` dni (rozliczone, `void` jak pudło) i dni z siatki strażnika."""
        win_sql = (
            "SELECT f.horizon_h, f.forecast_key, count(*), "
            "count(*) FILTER (WHERE f.status = 'hit'), "
            "count(DISTINCT (extract(epoch FROM f.made_at)::bigint / 86400)), min(f.made_at) "
            "FROM forecast_ledger f WHERE f.status <> 'open' AND f.made_at >= %s "
            "GROUP BY f.horizon_h, f.forecast_key"
        )
        grid_sql = (
            "SELECT f.horizon_h, f.forecast_key, f.made_at, count(*), "
            "count(*) FILTER (WHERE f.status = 'hit') FROM forecast_ledger f "
            "WHERE f.status <> 'open' AND f.on_grid "
            "GROUP BY f.horizon_h, f.forecast_key, f.made_at ORDER BY f.made_at"
        )
        since = _dt(since_ms)

        def op(conn: psycopg.Connection[Any]) -> tuple[list[Any], list[Any]]:
            return (
                conn.execute(win_sql, (since,)).fetchall(),
                conn.execute(grid_sql, ()).fetchall(),
            )

        win, grid = self._db.run(op)
        days: dict[tuple[int, str], list[tuple[int, int, int]]] = defaultdict(list)
        for r in grid:
            days[(int(r[0]), str(r[1]))].append((_ms(r[2]), int(r[3]), int(r[4])))
        return GuardInputs(
            window={
                (int(r[0]), str(r[1])): WindowAgg(int(r[2]), int(r[3]), int(r[4]), _ms(r[5]))
                for r in win
            },
            grid=dict(days),
        )

    def save_guard(self, stats: Mapping[tuple[int, str], LiveStat], *, now_ms: int) -> None:
        """Stan strażnika dla API: wiersze z wyniku i zerowanie pozostałych kluczy (bez liczb,
        które nie wynikają z dziennika; recenzja S14, B2), w jednej transakcji."""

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
                conn.execute(
                    "UPDATE forecast_guard SET cases = 0, hits = 0, days = 0, "
                    "first_made_at = NULL, off = false, updated_at = %s "
                    "WHERE updated_at < %s",
                    (_dt(now_ms), _dt(now_ms)),
                )

        self._db.run(op)


def read_guard(db: ReconnectingConnection, now_ms: int) -> dict[tuple[int, str], LiveStat]:
    """Stan strażnika dla API (`forecast_guard`); stan starszy niż `GUARD_STALE_MS` (worker
    stoi) bez liczb na żywo, z zachowaną flagą wyłączenia (recenzja S14, B2)."""
    rows = db.run(
        lambda c: c.execute(
            "SELECT horizon_h, forecast_key, cases, hits, days, first_made_at, off, updated_at "
            "FROM forecast_guard"
        ).fetchall()
    )
    out: dict[tuple[int, str], LiveStat] = {}
    for r in rows:
        fresh = now_ms - _ms(r[7]) <= GUARD_STALE_MS
        out[(int(r[0]), str(r[1]))] = LiveStat(
            cases=int(r[2]) if fresh else 0,
            hits=int(r[3]) if fresh else 0,
            days=int(r[4]) if fresh else 0,
            first_ms=0 if r[5] is None or not fresh else _ms(r[5]),
            off=bool(r[6]),
        )
    return out
