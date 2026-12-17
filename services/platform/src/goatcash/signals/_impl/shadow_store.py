"""Dziennik trybu cienia w PostgreSQL (krok S16, decyzja S34; migracja 0016).

Worker korzysta z połączenia dziennika sygnałów (`PostgresSignalStore.connection`), więc
liczba połączeń konta worker się nie zmienia; api czyta tę samą tabelę (SELECT), bo jest
mała (jedna decyzja H1 na tydzień) i strona liczy z niej stan testu tą samą funkcją co
worker (`sprt_state`).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast

import psycopg

from goatcash.signals._impl.shadow import (
    ENTRY_DELAY_H,
    Leg,
    Pick,
    ShadowDecision,
    StoredDecision,
)
from goatcash.signals._impl.store import ReconnectingConnection


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _json(x: Any) -> list[dict[str, Any]]:
    v = json.loads(x) if isinstance(x, str | bytes) else x
    return cast(list[dict[str, Any]], v or [])


def _row(r: Sequence[Any]) -> StoredDecision:
    picks = tuple(Pick(str(p["asset"]), str(p["side"]), float(p["score"])) for p in _json(r[6]))
    excluded = tuple(str(a) for a in cast(list[Any], _json(r[10])))
    hyp = str(r[1])
    d = ShadowDecision(
        hyp, str(r[2]), _ms(r[3]), int(r[4]), float(r[5]), picks, excluded,
        delay_h=ENTRY_DELAY_H.get(hyp, 0), model_id=None if r[11] is None else int(r[11]),
    )  # fmt: skip
    legs = tuple(
        Leg(str(x["asset"]), str(x["side"]), float(x["entry"]), float(x["exit"]),
            float(x["ret"]))
        for x in _json(r[9])
    )  # fmt: skip
    return StoredDecision(d, int(r[0]), str(r[7]), None if r[8] is None else float(r[8]), legs)


def decisions(db: ReconnectingConnection, hypothesis: str) -> list[StoredDecision]:
    """Decyzje hipotezy rosnąco po chwili decyzji (worker i api)."""
    sql = (
        "SELECT decision_id, hypothesis, config_version, made_at, hold_h, cost, picks, status, "
        "net, legs, excluded, model_id FROM shadow_ledger WHERE hypothesis = %s ORDER BY made_at"
    )
    rows = db.run(lambda c: c.execute(sql, (hypothesis,)).fetchall())  # pyright: ignore[reportArgumentType]
    return [_row(r) for r in rows]


class PostgresShadowStore:
    def __init__(self, db: ReconnectingConnection) -> None:
        self._db = db

    def insert_decision(self, d: ShadowDecision, *, now_ms: int) -> bool:
        """Zapis w godzinie decyzji; chwilę zapisu (`created_at`) ustawia baza, a CHECK
        odrzuca zapis poza godziną decyzji (`now_ms` służy tylko magazynowi w pamięci)."""
        del now_ms
        picks = json.dumps([{"asset": p.asset, "side": p.side, "score": p.score}
                            for p in d.picks])  # fmt: skip
        excluded = json.dumps(list(d.excluded))

        def op(conn: psycopg.Connection[Any]) -> bool:
            cur = conn.execute(
                "INSERT INTO shadow_ledger (hypothesis, config_version, made_at, hold_h, cost, "
                "picks, excluded, model_id) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s) "
                "ON CONFLICT (hypothesis, made_at) DO NOTHING RETURNING decision_id",
                (
                    d.hypothesis,
                    d.version,
                    _dt(d.made_ms),
                    d.hold_h,
                    d.cost,
                    picks,
                    excluded,
                    d.model_id,
                ),
            )
            return cur.fetchone() is not None

        return self._db.run(op)

    def decisions(self, hypothesis: str) -> list[StoredDecision]:
        return decisions(self._db, hypothesis)

    def settle_decision(
        self, decision_id: int, status: str, net: float | None, legs: Sequence[Leg]
    ) -> None:
        """Rozliczenie: chwilę (`settled_at`) ustawia wyzwalacz w bazie."""
        body = (
            None
            if status == "void"
            else json.dumps([{"asset": x.asset, "side": x.side, "entry": x.entry,
                              "exit": x.exit, "ret": x.ret} for x in legs])
        )  # fmt: skip

        def op(conn: psycopg.Connection[Any]) -> None:
            conn.execute(
                "UPDATE shadow_ledger SET status = %s, net = %s, legs = %s::jsonb "
                "WHERE decision_id = %s AND status = 'open'",
                (status, net, body, decision_id),
            )

        self._db.run(op)
