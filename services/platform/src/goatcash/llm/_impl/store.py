"""Zapis i odczyt narracji (tabela `narratives`, migracja 0008; ADR-0009 pkt 6).

Worker zapisuje wynik Narratora i Adwokata diabła do oceny (konto `goatcash_worker`:
`SELECT` i `INSERT` na `narratives`); API tylko czyta (konto `goatcash_api`, `SELECT`).
Ponowny zapis do tej samej oceny i roli nic nie zmienia (`ON CONFLICT DO NOTHING`).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, LiteralString

import psycopg
from psycopg.types.json import Jsonb

from goatcash.fusion.api import direction_verdict
from goatcash.llm._impl.narrator import RoleResult

STATEMENT_TIMEOUT_MS = 5000  # jak czytniki API (E6, E7, E9)
CONNECT_TIMEOUT_S = 5
ATTEMPTS = 2
LANGUAGE = "pl"


@dataclass(frozen=True, slots=True)
class Narrated:
    """Ostatnia ocena z narracją: do decyzji, czy nowa ocena wymaga nowej narracji."""

    assessment_id: str
    as_of: datetime
    risk_level: str
    p_up: float | None
    evidence_ids: tuple[str, ...] = ()  # dowody oceny (kontrola odnośników przy odczycie)
    direction: str | None = None  # werdykt kierunku oceny (`fusion.api.direction_verdict`)


@dataclass(frozen=True, slots=True)
class StoredNarrative:
    role: str
    source: str
    body: Mapping[str, Any]
    model: str
    prompt: str
    fallback_reason: str | None
    assessment_id: str
    as_of: datetime
    created_at: datetime
    risk_level: str = ""
    p_up: float | None = None
    evidence_ids: tuple[str, ...] = ()
    direction: str | None = None


@dataclass
class InMemoryNarrativeStore:
    """Magazyn w pamięci (testy, Schemathesis): oceny opisywane po kluczu publicznym."""

    items: list[tuple[str, str, Narrated, RoleResult, datetime]] = field(
        default_factory=list[tuple[str, str, Narrated, RoleResult, datetime]]
    )  # (aktyw, horyzont, ocena, wynik, czas zapisu)

    def save(
        self,
        asset: str,
        horizon: str,
        assessment: Narrated,
        results: Sequence[RoleResult],
        now: datetime,
    ) -> int:
        saved = 0
        for r in results:
            if any(
                i[2].assessment_id == assessment.assessment_id and i[3].role == r.role
                for i in self.items
            ):
                continue
            self.items.append((asset, horizon, assessment, r, now))
            saved += 1
        return saved

    def last(self, asset: str, horizon: str) -> Narrated | None:
        own = [i[2] for i in self.items if i[0] == asset and i[1] == horizon]
        return max(own, key=lambda n: n.as_of) if own else None

    def latest(self, asset: str, horizon: str, *, since: datetime) -> list[StoredNarrative]:
        last = self.last(asset, horizon)
        if last is None or last.as_of < since:
            return []
        return [
            StoredNarrative(
                r.role,
                r.source,
                r.body,
                r.model,
                r.prompt,
                r.reason,
                a.assessment_id,
                a.as_of,
                t,
                a.risk_level,
                a.p_up,
                a.evidence_ids,
                a.direction,
            )
            for (_, _, a, r, t) in self.items
            if a.assessment_id == last.assessment_id
        ]


_INSERT: LiteralString = """
INSERT INTO narratives (assessment_id, language, body, model, prompt_version, validated,
                        role, source, fallback_reason, cost_micro_usd)
SELECT a.assessment_id, %(language)s, %(body)s, %(model)s, %(prompt)s, true,
       %(role)s, %(source)s, %(reason)s, %(cost)s
FROM assessments a WHERE a.public_id = %(assessment)s
ON CONFLICT (assessment_id, role, language) DO NOTHING
"""

_LAST: LiteralString = """
SELECT a.public_id, a.as_of, a.risk_level, a.p_up, a.method, a.source_agent,
       ARRAY(SELECT m->>'id' FROM jsonb_array_elements(a.messages) AS m) AS message_ids
FROM narratives n
JOIN assessments a ON a.assessment_id = n.assessment_id
JOIN assets b ON b.asset_id = a.asset_id
WHERE b.symbol = %(asset)s AND a.horizon = %(horizon)s AND n.language = %(language)s
  AND n.role = 'narrator' AND a.as_of <= now() + interval '5 minutes'
ORDER BY a.as_of DESC, a.assessment_id DESC
LIMIT 1
"""

_LATEST: LiteralString = """
WITH last AS (
    SELECT a.assessment_id, a.public_id, a.as_of, a.risk_level, a.p_up, a.method,
           a.source_agent,
           ARRAY(SELECT m->>'id' FROM jsonb_array_elements(a.messages) AS m) AS message_ids,
           -- publiczne identyfikatory dowodów oceny (jak odczyt ocen E9)
           ARRAY(SELECT e.public_id FROM unnest(a.evidence_ids) AS u(id)
                 JOIN evidence e ON e.evidence_id = u.id) AS evidence_ids
    FROM narratives n
    JOIN assessments a ON a.assessment_id = n.assessment_id
    JOIN assets b ON b.asset_id = a.asset_id
    WHERE b.symbol = %(asset)s AND a.horizon = %(horizon)s AND n.language = %(language)s
      AND a.as_of >= %(since)s AND a.as_of <= now() + interval '5 minutes'
    ORDER BY a.as_of DESC, a.assessment_id DESC
    LIMIT 1
)
SELECT n.role, n.source, n.body, n.model, n.prompt_version, n.fallback_reason,
       last.public_id, last.as_of, n.created_at, last.risk_level, last.p_up, last.evidence_ids,
       last.method, last.source_agent, last.message_ids
FROM narratives n JOIN last ON last.assessment_id = n.assessment_id
WHERE n.language = %(language)s
ORDER BY n.role
"""


class PostgresNarrativeStore:
    """Zapis (worker) i odczyt (API) narracji; jedno połączenie, odtwarzane po zerwaniu."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()

    @classmethod
    def from_url(cls, url: str, *, read_only: bool) -> PostgresNarrativeStore:
        dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)
        options = f"-c statement_timeout={STATEMENT_TIMEOUT_MS}"
        if read_only:
            options += " -c default_transaction_read_only=on"

        def connect() -> psycopg.Connection[Any]:
            return psycopg.connect(
                dsn, autocommit=True, connect_timeout=CONNECT_TIMEOUT_S, options=options
            )

        return cls(connect)

    def _run[T](self, work: Callable[[psycopg.Connection[Any]], T]) -> T:
        with self._lock:
            for attempt in range(1, ATTEMPTS + 1):
                try:
                    if self._conn is None or self._conn.closed:
                        self._conn = self._connect()
                    return work(self._conn)
                except psycopg.errors.QueryCanceled:
                    raise
                except psycopg.OperationalError:
                    self._conn = None
                    if attempt == ATTEMPTS:
                        raise
        raise RuntimeError("nieosiągalne")  # pragma: no cover

    def save(
        self,
        asset: str,
        horizon: str,
        assessment: Narrated,
        results: Sequence[RoleResult],
        now: datetime,
    ) -> int:
        del asset, horizon, now  # ocena wskazuje aktyw i horyzont; czas zapisu z bazy

        def work(c: psycopg.Connection[Any]) -> int:
            saved = 0
            with c.transaction():
                for r in results:
                    cur = c.execute(
                        _INSERT,
                        {
                            "language": LANGUAGE,
                            "body": Jsonb(r.body),
                            "model": r.model,
                            "prompt": r.prompt,
                            "role": r.role,
                            "source": r.source,
                            "reason": r.reason,
                            "cost": r.cost_micro_usd,
                            "assessment": assessment.assessment_id,
                        },
                    )
                    saved += cur.rowcount
            return saved

        return self._run(work)

    def last(self, asset: str, horizon: str) -> Narrated | None:
        params = {"asset": asset, "horizon": horizon, "language": LANGUAGE}
        row = self._run(lambda c: c.execute(_LAST, params).fetchone())
        if row is None:
            return None
        p_up = None if row[3] is None else float(row[3])
        return Narrated(
            str(row[0]),
            row[1],
            str(row[2]),
            p_up,
            direction=direction_verdict(p_up, str(row[4]), row[5], row[6] or ()),
        )

    def latest(self, asset: str, horizon: str, *, since: datetime) -> list[StoredNarrative]:
        params = {"asset": asset, "horizon": horizon, "language": LANGUAGE, "since": since}
        rows = self._run(lambda c: c.execute(_LATEST, params).fetchall())
        return [
            StoredNarrative(
                str(r[0]),
                str(r[1]),
                dict(r[2]),
                str(r[3]),
                str(r[4]),
                None if r[5] is None else str(r[5]),
                str(r[6]),
                r[7],
                r[8],
                str(r[9]),
                None if r[10] is None else float(r[10]),
                tuple(str(x) for x in (r[11] or ())),
                direction_verdict(
                    None if r[10] is None else float(r[10]), str(r[12]), r[13], r[14] or ()
                ),
            )
            for r in rows
        ]

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
