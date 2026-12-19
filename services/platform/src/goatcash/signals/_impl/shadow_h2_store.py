"""H2 w PostgreSQL (krok S18; migracje 0017 i 0018): odczyt nowych źródeł i modele miesięczne.

Worker korzysta z połączenia dziennika sygnałów (`PostgresSignalStore.connection`), jak tryb
cienia H1, więc liczba połączeń konta worker się nie zmienia. Wartości dzienne do decyzji na
żywo pochodzą z historii `ext_daily_values` (wartość zobaczona przed chwilą decyzji, chwila
z bazy), do treningu z `ext_daily.value` (decyzja S35).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any, cast

import numpy as np
import psycopg

from goatcash.signals._impl import h2
from goatcash.signals._impl.store import ReconnectingConnection

Daily = dict[tuple[str, str, str], dict[int, float]]


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def _day(ms: int) -> date:
    return _dt(ms).date()


def _day_ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000)


class PostgresH2Data:
    def __init__(self, db: ReconnectingConnection) -> None:
        self._db = db

    def klines(self, source: str, base: str, quote: str, since_ms: int, until_ms: int) -> h2.Klines:
        sql = (
            "SELECT (extract(epoch FROM k.ts) * 1000)::bigint, k.open, k.high, k.low, k.close, "
            "k.volume, k.taker_buy FROM ext_klines k JOIN assets a ON a.asset_id = k.asset_id "
            "WHERE k.source = %s AND a.symbol = %s AND k.quote = %s AND k.ts >= %s AND k.ts < %s "
            "ORDER BY k.ts"
        )
        args = (source, base, quote, _dt(since_ms), _dt(until_ms))
        rows = self._db.run(lambda c: c.execute(sql, args).fetchall())  # pyright: ignore[reportArgumentType]
        a = np.array(
            [[float(v) if v is not None else np.nan for v in r] for r in rows], dtype=np.float64
        ).reshape(-1, 7)
        return h2.Klines(a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5],
                         a[:, 6])  # fmt: skip

    def kline_last(self, source: str, base: str, quote: str) -> int | None:
        sql = (
            "SELECT max(k.ts) FROM ext_klines k JOIN assets a ON a.asset_id = k.asset_id "
            "WHERE k.source = %s AND a.symbol = %s AND k.quote = %s"
        )
        row = self._db.run(lambda c: c.execute(sql, (source, base, quote)).fetchone())  # pyright: ignore[reportArgumentType]
        if row is None or row[0] is None:
            return None
        return int(cast(datetime, row[0]).timestamp() * 1000)

    @staticmethod
    def _daily(rows: list[Any]) -> Daily:
        out: Daily = {}
        for src, series, asset, day, value in rows:
            out.setdefault((str(src), str(series), str(asset)), {})[_day_ms(day)] = float(value)
        return out

    def daily_current(self, since_day_ms: int) -> Daily:
        sql = "SELECT source, series, asset, day, value FROM ext_daily WHERE day >= %s"
        rows = self._db.run(lambda c: c.execute(sql, (_day(since_day_ms),)).fetchall())  # pyright: ignore[reportArgumentType]
        return self._daily(rows)

    def daily_as_of(self, since_day_ms: int, as_of_ms: int) -> Daily:
        """Stan wiedzy w chwili `as_of_ms`: ostatnia wartość dnia zobaczona przed nią."""
        sql = (
            "SELECT DISTINCT ON (source, series, asset, day) source, series, asset, day, value "
            "FROM ext_daily_values WHERE day >= %s AND seen_at < %s "
            "ORDER BY source, series, asset, day, seen_at DESC"
        )
        args = (_day(since_day_ms), _dt(as_of_ms))
        rows = self._db.run(lambda c: c.execute(sql, args).fetchall())  # pyright: ignore[reportArgumentType]
        return self._daily(rows)

    def daily_span(self, source: str) -> tuple[int, int] | None:
        sql = "SELECT min(day), max(day) FROM ext_daily WHERE source = %s"
        row = self._db.run(lambda c: c.execute(sql, (source,)).fetchone())  # pyright: ignore[reportArgumentType]
        if row is None or row[0] is None:
            return None
        return _day_ms(row[0]), _day_ms(row[1])


class PostgresModelStore:
    def __init__(self, db: ReconnectingConnection) -> None:
        self._db = db

    def model_for(
        self, hypothesis: str, version: str, month_ms: int
    ) -> tuple[int, h2.H2Model] | None:
        sql = (
            "SELECT model_id, model, calibration, features, n_fit, n_cal, sha256 "
            "FROM shadow_models WHERE hypothesis = %s AND config_version = %s AND month = %s"
        )
        args = (hypothesis, version, _day(month_ms))
        row = self._db.run(lambda c: c.execute(sql, args).fetchone())  # pyright: ignore[reportArgumentType]
        if row is None:
            return None
        cal = row[2] if isinstance(row[2], dict) else json.loads(row[2])
        feats = row[3] if isinstance(row[3], list) else json.loads(row[3])
        m = h2.H2Model(
            month_ms=month_ms,
            model=str(row[1]),
            iso_x=tuple(float(v) for v in cast(list[Any], cal["x"])),
            iso_y=tuple(float(v) for v in cast(list[Any], cal["y"])),
            n_fit=int(row[4]),
            n_cal=int(row[5]),
            features=tuple(str(f) for f in cast(list[Any], feats)),
        )
        if m.sha256 != str(row[6]):
            raise RuntimeError("shadow_models: skrót modelu niezgodny z treścią")
        return int(row[0]), m

    def insert_model(self, hypothesis: str, version: str, m: h2.H2Model) -> None:
        """Zapis raz (ON CONFLICT DO NOTHING: równoległy trening tego samego miesiąca)."""
        cal = json.dumps({"x": list(m.iso_x), "y": list(m.iso_y)})
        feats = json.dumps(list(m.features))

        def op(conn: psycopg.Connection[Any]) -> None:
            conn.execute(
                "INSERT INTO shadow_models (hypothesis, config_version, month, features, model, "
                "calibration, n_fit, n_cal, sha256) VALUES (%s, %s, %s, %s::jsonb, %s, "
                "%s::jsonb, %s, %s, %s) ON CONFLICT (hypothesis, config_version, month) "
                "DO NOTHING",
                (hypothesis, version, _day(m.month_ms), feats, m.model, cal, m.n_fit, m.n_cal,
                 m.sha256),
            )  # fmt: skip

        self._db.run(op)
