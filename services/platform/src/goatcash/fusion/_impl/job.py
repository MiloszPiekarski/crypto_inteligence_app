"""Ocena aktywa w procesie worker (roadmapa E9; przepływ: `features.ready` → agenci → dowody →
fuzja i ocena ryzyka → `assessments` + `assessment.updated`).

Worker po zapisaniu dowodów wszystkich agentów dla (para, `as_of`) przekazuje je tutaj. Ocena
używa wyłącznie dowodów z tej samej chwili (`build_assessment`), statusu DQ pary w chwili
oceny i przypiętych parametrów fuzji; bez parametrów (przed przypięciem w repo) ocena nie
powstaje, a worker mówi o tym w logu przy starcie.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID

from goatcash.fusion._impl.assessment import (
    Assessment,
    EvidenceIn,
    FusionParams,
    build_assessment,
)
from goatcash.fusion._impl.messages import Templates
from goatcash.fusion._impl.risk import RiskRules

log = logging.getLogger("goatcash.fusion.job")


class AssessmentSink(Protocol):
    def save(  # noqa: PLR0913 (jak PostgresAssessmentStore.save)
        self,
        a: Assessment,
        *,
        quote: str,
        asset_ids: tuple[int, int],
        evidence_rows: Mapping[str, int],
        correlation_id: UUID | None,
        now_ms: int,
    ) -> bool: ...


@dataclass
class JobStats:
    saved: int = 0
    duplicates: int = 0
    no_params: int = 0
    no_evidence: int = 0
    by_level: dict[str, int] = field(default_factory=dict[str, int])


@dataclass
class AssessmentJob:
    store: AssessmentSink
    params: FusionParams | None
    rules: RiskRules
    templates: Templates
    dq_status: Callable[[str, str], str | None]
    asset_ids: Callable[[str, str], tuple[int, int]]
    expected_agents: Sequence[str]
    stats: JobStats = field(default_factory=JobStats)

    def run(  # noqa: PLR0913 (wejście oceny jawnie)
        self,
        base: str,
        quote: str,
        as_of_ms: int,
        evidence: Sequence[EvidenceIn],
        evidence_rows: Mapping[str, int],
        *,
        correlation_id: Any = None,
        now_ms: int,
    ) -> Assessment | None:
        """Ocena (para, as_of) i zapis; None, gdy ocena nie powstała (brak parametrów albo
        aktualnych dowodów)."""
        if self.params is None:
            self.stats.no_params += 1
            return None
        a = build_assessment(
            base,
            as_of_ms,
            evidence,
            self.dq_status(base, quote),
            params=self.params,
            rules=self.rules,
            templates=self.templates,
            expected_agents=self.expected_agents,
        )
        if a is None:
            self.stats.no_evidence += 1
            return None
        corr = (
            correlation_id
            if isinstance(correlation_id, UUID) or correlation_id is None
            else (UUID(str(correlation_id)))
        )
        if self.store.save(
            a,
            quote=quote,
            asset_ids=self.asset_ids(base, quote),
            evidence_rows=evidence_rows,
            correlation_id=corr,
            now_ms=now_ms,
        ):
            self.stats.saved += 1
            self.stats.by_level[a.risk.level] = self.stats.by_level.get(a.risk.level, 0) + 1
        else:
            self.stats.duplicates += 1
        return a
