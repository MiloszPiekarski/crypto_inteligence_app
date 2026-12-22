"""Migawki aktywów dla ewaluatora alertów z bazy (roadmapa E13, zakres 2; decyzja D3 w
`docs/produkt/stan/08.md`): najnowsza ocena E9 (`assessments`, horyzont 1d: reżim, p_up,
niezgoda, powody ryzyka → anomalia) i najnowsza godzinowa cena referencyjna (`candles_ref`).

Bez nowej grupy konsumentów strumienia w czasie pomiaru G20a: przebieg workera czyta stan
bazy (koszt jednego zapytania na przebieg). Poziomy agenta poziomów i Indeks Gotowości jeszcze
nie istnieją w bazie (E7, E9 pełne): reguły `level` i `index` czekają na dane (bez zmian
stanu, ewaluator pomija brak danych).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, LiteralString, cast

import psycopg

from goatcash.alerts._impl.evaluator import Snapshot
from goatcash.alerts._impl.rules import ANOMALY_REASONS

HORIZON = "1d"  # fusion HORIZON (ocena dzienna E9)

_SNAPSHOTS: LiteralString = """
SELECT a.symbol, p.ts, p.close, x.as_of, x.p_up, x.regime, x.disagreement, x.risk_reasons
FROM assets a
LEFT JOIN LATERAL (
    SELECT c.ts, c.close FROM candles_ref c
    WHERE c.asset_id = a.asset_id AND c.timeframe = '1h'
    ORDER BY c.ts DESC LIMIT 1
) p ON true
LEFT JOIN LATERAL (
    SELECT s.as_of, s.p_up, s.regime, s.disagreement, s.risk_reasons FROM assessments s
    WHERE s.asset_id = a.asset_id AND s.horizon = %(horizon)s
      AND s.as_of <= now() + interval '5 minutes'
    ORDER BY s.as_of DESC LIMIT 1
) x ON true
WHERE p.ts IS NOT NULL OR x.as_of IS NOT NULL
ORDER BY a.symbol
"""


def _ms(t: datetime | None) -> int | None:
    return None if t is None else int(t.astimezone(UTC).timestamp() * 1000)


def _anomaly(reasons: Any) -> bool | None:
    if not isinstance(reasons, list):
        return None
    codes: set[str] = set()
    for r in cast(list[Any], reasons):
        code = cast(dict[str, Any], r).get("code") if isinstance(r, dict) else r
        if isinstance(code, str):
            codes.add(code)
    return bool(codes & ANOMALY_REASONS)


def _js(raw: Any) -> float | None:
    if isinstance(raw, dict):
        v = cast(dict[str, Any], raw).get("js")
        return float(v) if isinstance(v, int | float) else None
    return None


class PostgresSnapshotSource:
    """Konto workera: SELECT na `assets`, `candles_ref`, `assessments` (ma je już od E7, E9)."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None

    def snapshots(self) -> list[Snapshot]:
        if self._conn is None or self._conn.closed:
            self._conn = self._connect()
            self._conn.autocommit = True
        out: list[Snapshot] = []
        for r in self._conn.execute(_SNAPSHOTS, {"horizon": HORIZON}).fetchall():
            price_ms, as_of_ms = _ms(r[1]), _ms(r[3])
            times = [x for x in (price_ms, as_of_ms) if x is not None]
            at = max(times)
            out.append(
                Snapshot(
                    asset=str(r[0]),
                    at_ms=at,
                    price=None if r[2] is None else float(r[2]),
                    regime=None if r[5] is None else str(r[5]),
                    p_up=None if r[4] is None else float(r[4]),
                    disagreement=_js(r[6]),
                    anomaly=_anomaly(r[7]),
                )
            )
        return out

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
