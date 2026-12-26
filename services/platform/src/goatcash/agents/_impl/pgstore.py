"""Dowody agentów w Postgresie (roadmapa E7, zakres 2; migracja 0006).

- Zapis dowodu z idempotencją po kluczu (agent, wersja agenta, aktyw, kwotowanie, horyzont,
  as_of): ten sam dowód drugi raz nic nie zmienia; inny dowód pod tym samym kluczem (inna
  treść) to błąd, nie nadpisanie. Dowód i zdarzenie `evidence.published` v2 (outbox) w jednej
  transakcji, więc zdarzenie istnieje dokładnie wtedy, gdy istnieje dowód (ADR-0003).
- Skrót treści (SHA-256, `Evidence.content_hash`) zapisany z dowodem to zapis prognozy przed
  faktem (Forecast Ledger); przy rozliczeniu treść jest odczytywana i haszowana ponownie.
- Odczyt dla API (`/v1/assets/{id}/evidence`): ostatni dowód każdego agenta dla aktywa.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, LiteralString, cast

import psycopg

from goatcash.agents._impl.agents import AgentSpec
from goatcash.agents._impl.evidence import (
    EVIDENCE_HORIZONS,
    QUANTILE_LEVELS,
    AgentRef,
    Evidence,
    Quantiles,
    evidence_published,
)
from goatcash.features.api import Pair
from goatcash.marketdata.api import OutboxEvent

HORIZON_SQL = (
    "(CASE e.horizon WHEN '1h' THEN interval '1 hour' WHEN '4h' THEN interval '4 hours' "
    "WHEN '1d' THEN interval '24 hours' ELSE interval '7 days' END)"
)

_COLUMNS: LiteralString = (
    "e.evidence_id, e.public_id, a.name, e.agent_version, e.model_version, b.symbol, q.symbol, "
    "e.asset_id, e.quote_asset_id, e.horizon, e.as_of, e.data_cutoff, e.p_up, e.quantiles, "
    "e.regime_view, e.facts, e.invalidation, e.status, e.content_hash, e.created_at"
)
_FROM: LiteralString = (
    " FROM evidence e JOIN agents a ON a.agent_id = e.agent_id "
    "JOIN assets b ON b.asset_id = e.asset_id JOIN assets q ON q.asset_id = e.quote_asset_id "
)


class EvidenceConflictError(RuntimeError):
    """Pod kluczem idempotencji jest już dowód o innej treści (prognoza nie może się zmienić)."""


@dataclass(frozen=True, slots=True)
class StoredEvidence:
    """Dowód odczytany z bazy z identyfikatorami wewnętrznymi i skrótem zapisanym przed faktem."""

    row_id: int
    evidence: Evidence
    pair: Pair
    asset_ids: tuple[int, int]
    stored_hash: str
    recorded_at: datetime
    regime: str | None = None


def _quantiles(raw: object) -> Quantiles | None:
    if raw is None:
        return None
    q = cast(Mapping[str, float], raw)
    return Quantiles(**{k: float(q[k]) for k, _ in QUANTILE_LEVELS})


def row_to_stored(row: Sequence[Any], regime: str | None = None) -> StoredEvidence:
    (
        row_id,
        public_id,
        name,
        version,
        model_version,
        base,
        quote,
        asset_id,
        quote_id,
        horizon,
        as_of,
        data_cutoff,
        p_up,
        quantiles,
        regime_view,
        facts,
        invalidation,
        status,
        content_hash,
        created_at,
    ) = row[:20]
    ev = Evidence(
        evidence_id=public_id,
        agent=AgentRef(name=str(name), version=str(version)),
        model_version=model_version,
        asset=str(base),
        horizon=horizon,
        as_of=as_of,
        data_cutoff=data_cutoff,
        p_up=None if p_up is None else float(p_up),
        quantiles=_quantiles(quantiles),
        regime_view=regime_view,
        facts=cast(dict[str, Any], facts),
        invalidation=str(invalidation),
        status=status,
    )
    return StoredEvidence(
        row_id=int(row_id),
        evidence=ev,
        pair=Pair(str(base), str(quote)),
        asset_ids=(int(asset_id), int(quote_id)),
        stored_hash=str(content_hash),
        recorded_at=created_at,
        regime=regime,
    )


class PostgresEvidenceStore:
    """Zapis i odczyt dowodów (konto procesu worker: `goatcash_worker`)."""

    def __init__(self, conn: psycopg.Connection[Any]) -> None:
        conn.autocommit = True
        self._conn = conn
        self._agent_ids: dict[str, int] = {}
        self._asset_ids: dict[str, int] = {}

    def ensure_agents(self, specs: Sequence[AgentSpec]) -> dict[str, int]:
        with self._conn.transaction():
            for spec in specs:
                row = self._conn.execute(
                    "INSERT INTO agents (name, kind, description) VALUES (%s, %s, %s) "
                    "ON CONFLICT (name) DO UPDATE SET kind = EXCLUDED.kind, "
                    "description = EXCLUDED.description, active = true RETURNING agent_id",
                    (spec.name, spec.kind, spec.description),
                ).fetchone()
                if row is None:  # pragma: no cover (RETURNING zawsze zwraca wiersz)
                    raise RuntimeError(f"{spec.name}: brak wiersza agents")
                self._agent_ids[spec.name] = int(row[0])
        return dict(self._agent_ids)

    def asset_ids(self, pair: Pair) -> tuple[int, int]:
        if pair.base not in self._asset_ids or pair.quote not in self._asset_ids:
            for aid, sym in self._conn.execute("SELECT asset_id, symbol FROM assets").fetchall():
                self._asset_ids[str(sym)] = int(aid)
        try:
            return self._asset_ids[pair.base], self._asset_ids[pair.quote]
        except KeyError as exc:
            raise KeyError(f"{pair}: brak aktywa w assets") from exc

    def save(
        self,
        evidence: Evidence,
        pair: Pair,
        *,
        correlation_id: Any = None,
        now_ms: int,
    ) -> bool:
        """Zapis dowodu i jego zdarzenia; False, gdy ten sam dowód już był zapisany."""
        return self.save_with_id(evidence, pair, correlation_id=correlation_id, now_ms=now_ms)[0]

    def save_with_id(
        self,
        evidence: Evidence,
        pair: Pair,
        *,
        correlation_id: Any = None,
        now_ms: int,
    ) -> tuple[bool, int, str]:
        """Jak `save`, plus wiersz i publiczny identyfikator dowodu w bazie (przy duplikacie:
        już zapisanego dowodu o tej samej treści; ocena E9 wskazuje dowody z bazy)."""
        if evidence.asset != pair.base:
            raise ValueError(f"dowód dla {evidence.asset}, para {pair}")
        agent_id = self._agent_ids[evidence.agent.name]
        asset_id, quote_id = self.asset_ids(pair)
        doc = evidence.to_contract()
        digest = evidence.content_hash()
        with self._conn.transaction():
            row = self._conn.execute(
                "INSERT INTO evidence (public_id, agent_id, asset_id, quote_asset_id, horizon, "
                "as_of, data_cutoff, p_up, quantiles, regime_view, facts, invalidation, status, "
                "schema_version, agent_version, model_version, content_hash) VALUES (%s, %s, %s, "
                "%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (agent_id, "
                "agent_version, asset_id, quote_asset_id, horizon, as_of) DO NOTHING "
                "RETURNING evidence_id",
                (
                    evidence.evidence_id,
                    agent_id,
                    asset_id,
                    quote_id,
                    evidence.horizon,
                    evidence.as_of,
                    evidence.data_cutoff,
                    evidence.p_up,
                    None if doc["quantiles"] is None else json.dumps(doc["quantiles"]),
                    evidence.regime_view,
                    json.dumps(doc["facts"]),
                    evidence.invalidation,
                    evidence.status,
                    evidence.schema_version,
                    evidence.agent.version,
                    evidence.model_version,
                    digest,
                ),
            ).fetchone()
            if row is None:
                existing = self._conn.execute(
                    "SELECT content_hash, evidence_id, public_id FROM evidence "
                    "WHERE agent_id = %s AND agent_version = %s "
                    "AND asset_id = %s AND quote_asset_id = %s AND horizon = %s AND as_of = %s",
                    (
                        agent_id,
                        evidence.agent.version,
                        asset_id,
                        quote_id,
                        evidence.horizon,
                        evidence.as_of,
                    ),
                ).fetchone()
                if existing is None or str(existing[0]) != digest:
                    raise EvidenceConflictError(
                        f"{evidence.agent.name} {pair} {evidence.as_of}: inna treść pod tym kluczem"
                    )
                return False, int(existing[1]), str(existing[2])
            event = evidence_published(evidence, correlation_id=correlation_id, now_ms=now_ms)
            self._add_outbox([event])
        return True, int(row[0]), str(evidence.evidence_id)

    def _add_outbox(self, events: Sequence[OutboxEvent]) -> None:
        with self._conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO event_outbox (event_id, type, schema_version, payload, occurred_at, "
                "correlation_id) VALUES (%s, %s, %s, %s, %s, %s)",
                [
                    (
                        e.event_id,
                        e.type,
                        e.schema_version,
                        json.dumps(dict(e.payload)),
                        e.occurred_at,
                        e.correlation_id,
                    )
                    for e in events
                ],
            )

    def due(self, now: datetime, *, limit: int = 2000) -> list[StoredEvidence]:
        """Aktywne dowody po końcu horyzontu, z reżimem agenta Reżim dla tej pary i chwili."""
        # Tylko stałe tekstowe (LiteralString), parametry przez %(nazwa)s: bez wstrzykiwania SQL.
        sql: LiteralString = (
            "SELECT "  # noqa: S608
            + _COLUMNS
            + ", (SELECT r.regime_view FROM evidence r JOIN agents ra ON ra.agent_id = r.agent_id "
            "WHERE ra.name = 'regime' AND r.asset_id = e.asset_id "
            "AND r.quote_asset_id = e.quote_asset_id AND r.horizon = e.horizon "
            "AND r.as_of = e.as_of ORDER BY r.agent_version DESC LIMIT 1)"
            + _FROM
            + "WHERE e.status = 'active' AND e.as_of + "
            + HORIZON_SQL
            + " <= %(now)s ORDER BY e.as_of, e.evidence_id LIMIT %(limit)s"
        )
        rows = self._conn.execute(sql, {"now": now, "limit": limit}).fetchall()
        return [row_to_stored(r, cast(str | None, r[20])) for r in rows]

    def mark(self, row_ids: Sequence[int], status: str) -> None:
        self._conn.execute(
            "UPDATE evidence SET status = %s WHERE evidence_id = ANY(%s)", (status, list(row_ids))
        )


class EvidenceReader:
    """Odczyt dowodów dla API (konto `goatcash_api`, sesja tylko do odczytu)."""

    def __init__(self, rows: Callable[[LiteralString, dict[str, object]], list[tuple[Any, ...]]]):
        self._rows = rows

    def latest(self, asset: str, horizon: str | None) -> list[Evidence]:
        """Ostatni dowód każdego agenta (i horyzontu) dla aktywa, alfabetycznie po agencie.

        Jedno trafienie w indeks `evidence_latest (asset_id, agent_id, horizon, as_of DESC)`
        na parę (agent, horyzont) zamiast `DISTINCT ON` po całej historii aktywa (migracja 0032;
        beta10 25.12.2026: 64% czasu zapytań api). Horyzonty z kontraktu Evidence v1.
        """
        # Tylko stałe tekstowe (LiteralString), parametry przez %(nazwa)s: bez wstrzykiwania SQL.
        sql: LiteralString = (
            "SELECT "  # noqa: S608
            + _COLUMNS
            + " FROM assets b JOIN agents a ON true"
            " CROSS JOIN unnest(%(horizons)s::text[]) AS h(horizon)"
            " CROSS JOIN LATERAL (SELECT * FROM evidence x WHERE x.asset_id = b.asset_id"
            " AND x.agent_id = a.agent_id AND x.horizon = h.horizon"
            " ORDER BY x.as_of DESC LIMIT 1) e"
            " JOIN assets q ON q.asset_id = e.quote_asset_id"
            " WHERE b.symbol = %(asset)s ORDER BY a.name, e.horizon"
        )
        horizons = list(EVIDENCE_HORIZONS) if horizon is None else [horizon]
        rows = self._rows(sql, {"asset": asset, "horizons": horizons})
        return [row_to_stored(r).evidence for r in rows]
