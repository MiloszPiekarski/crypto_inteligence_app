"""Forecast Ledger w Postgresie: rozliczenia (`forecast_outcomes`, migracja 0006) i ceny.

Prognozą jest wiersz `evidence` (treść i skrót zapisane przed faktem, moduł agents); Ledger
dopisuje rozliczenie po końcu horyzontu: zwrot logarytmiczny ceny referencyjnej
ln(C(as_of + h) / C(as_of)), gdzie C(t) to zamknięcie świecy 1 h kończącej się w t, metryki
pojedynczej prognozy i reżim w chwili prognozy. Rozliczenie jest jednorazowe
(`ON CONFLICT DO NOTHING` na kluczu `evidence_id`).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, LiteralString, cast

import psycopg

from goatcash.ledger._impl.ledger import Forecast, ForecastKey, Settlement, settle

HOUR = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class Outcome:
    """Rozliczenie do zapisu: `settlement` albo powód nierozliczalności (`reason`)."""

    evidence_row_id: int
    content_hash: str
    regime: str
    settlement: Settlement | None
    reason: str | None = None


class PostgresLedgerStore:
    """Ceny referencyjne do rozliczeń i zapis `forecast_outcomes` (konto `goatcash_worker`)."""

    def __init__(self, conn: psycopg.Connection[Any]) -> None:
        conn.autocommit = True
        self._conn = conn

    def closes(
        self, asset_ids: tuple[int, int], moments: Sequence[datetime]
    ) -> dict[datetime, float]:
        """Zamknięcia świec 1 h kończących się w podanych chwilach (brak świecy: brak klucza)."""
        rows = self._conn.execute(
            "SELECT ts, close FROM candles_ref WHERE asset_id = %s AND quote_asset_id = %s "
            "AND timeframe = '1h' AND ts = ANY(%s)",
            (asset_ids[0], asset_ids[1], [m - HOUR for m in moments]),
        ).fetchall()
        return {cast(datetime, ts) + HOUR: float(close) for ts, close in rows}

    def realized_return(
        self, asset_ids: tuple[int, int], as_of: datetime, due: datetime
    ) -> float | None:
        prices = self.closes(asset_ids, [as_of, due])
        start, end = prices.get(as_of), prices.get(due)
        if start is None or end is None or not start > 0 or not end > 0:
            return None
        return math.log(end / start)

    def save(self, outcomes: Sequence[Outcome], *, settled_at: datetime) -> int:
        """Zapis rozliczeń i status dowodu (`settled` albo `expired`); zwraca liczbę nowych."""
        written = 0
        with self._conn.transaction():
            for o in outcomes:
                s = o.settlement
                row = self._conn.execute(
                    "INSERT INTO forecast_outcomes (evidence_id, settled_at, outcome_up, "
                    "realized_return, brier, log_loss, pinball, covered_90, covered_50, status, "
                    "reason, regime, content_hash) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, "
                    "%s, %s, %s, %s) ON CONFLICT (evidence_id) DO NOTHING RETURNING evidence_id",
                    (
                        o.evidence_row_id,
                        settled_at,
                        None if s is None else s.outcome_up,
                        None if s is None else s.realized_return,
                        None if s is None else s.brier,
                        None if s is None else s.log_loss,
                        None if s is None else s.pinball,
                        None if s is None else s.covered_90,
                        None if s is None else s.covered_50,
                        "settled" if s is not None else "unsettleable",
                        o.reason,
                        o.regime,
                        o.content_hash,
                    ),
                ).fetchone()
                if row is not None:
                    written += 1
                self._conn.execute(
                    "UPDATE evidence SET status = %s WHERE evidence_id = %s",
                    ("settled" if s is not None else "expired", o.evidence_row_id),
                )
        return written


_SETTLED: LiteralString = """
SELECT a.name, e.agent_version, b.symbol, e.horizon, e.as_of, e.created_at, e.p_up,
       e.quantiles, f.regime, f.realized_return, e.content_hash
FROM forecast_outcomes f
JOIN evidence e ON e.evidence_id = f.evidence_id
JOIN agents a ON a.agent_id = e.agent_id
JOIN assets b ON b.asset_id = e.asset_id
WHERE f.status = 'settled' AND a.name = ANY(%(agents)s)
ORDER BY e.as_of, b.symbol, a.name
"""
_UNSETTLEABLE: LiteralString = """
SELECT count(*) FROM forecast_outcomes f JOIN evidence e ON e.evidence_id = f.evidence_id
JOIN agents a ON a.agent_id = e.agent_id WHERE f.status = 'unsettleable' AND a.name = %(agent)s
"""
QUANTILE_KEYS = ("q05", "q25", "q50", "q75", "q95")


class LedgerReader:
    """Rozliczone prognozy dla metryk API (konto `goatcash_api`, tylko odczyt).

    Metryki liczy kod Ledgera (`settle`, `compute_metrics`) z prognozy i zwrotu, więc API
    i raport walk-forward używają tych samych wzorów.
    """

    def __init__(self, rows: Callable[[LiteralString, dict[str, object]], list[tuple[Any, ...]]]):
        self._rows = rows

    def settlements(self, agents: Sequence[str]) -> list[Settlement]:
        out: list[Settlement] = []
        for row in self._rows(_SETTLED, {"agents": list(agents)}):
            name, version, asset, horizon, as_of, created, p_up, q, regime, r, digest = row
            quantiles = None if q is None else tuple(float(q[k]) for k in QUANTILE_KEYS)
            forecast = Forecast(
                key=ForecastKey(str(name), str(version), str(asset), str(horizon), _ms(as_of)),
                content_hash=str(digest),
                recorded_at_ms=_ms(created),
                p_up=None if p_up is None else float(p_up),
                quantiles=quantiles,  # type: ignore[arg-type]
                regime=str(regime),
                source="live",
            )
            out.append(settle(forecast, float(r)))
        return out

    def unsettleable(self, agent: str) -> int:
        rows = self._rows(_UNSETTLEABLE, {"agent": agent})
        return int(rows[0][0]) if rows else 0


def _ms(value: datetime) -> int:
    return round(value.astimezone(UTC).timestamp() * 1000)
