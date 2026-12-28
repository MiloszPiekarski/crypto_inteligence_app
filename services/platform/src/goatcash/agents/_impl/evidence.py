"""Dowód agenta: model kontraktu `Evidence` v1 i zdarzenie `evidence.published` v2.

Kontrakt: `packages/contracts/evidence/evidence.v1.schema.json` (roadmapa E2, „Kontrakty”).
Model sprawdza wszystko, co sprawdza schemat, oraz reguły, których JSON Schema nie wyrazi
(tabela testów E7, „Kontrakt Evidence”: blokada publikacji dowodu):

- `data_cutoff ≤ as_of` (point-in-time);
- kwantyle niemalejące (q05 ≤ q25 ≤ q50 ≤ q75 ≤ q95);
- każda liczba skończona (NaN i ±inf nie mają zapisu w JSON);
- dowód bez `p_up` i bez kwantyli nic nie prognozuje (anyOf w schemacie).

Testy walidują każdy wytworzony dowód także schematem z `packages/contracts` (jsonschema).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import UTC, datetime
from itertools import pairwise
from typing import Annotated, Any, Literal, get_args
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from goatcash.marketdata.api import OutboxEvent, uuid7

Horizon = Literal["1h", "4h", "1d", "7d"]
EVIDENCE_HORIZONS: tuple[str, ...] = get_args(Horizon)
Regime = Literal["trend_up", "trend_down", "range", "high_volatility", "crisis"]
Status = Literal["active", "invalidated", "expired", "settled"]
REGIMES: tuple[Regime, ...] = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
QUANTILE_LEVELS: tuple[tuple[str, float], ...] = (
    ("q05", 0.05),
    ("q25", 0.25),
    ("q50", 0.50),
    ("q75", 0.75),
    ("q95", 0.95),
)
SCHEMA_VERSION = 1
EVIDENCE_PUBLISHED = "evidence.published"
EVIDENCE_PUBLISHED_VERSION = 2
_FACT_KEY = r"^[a-z][a-z0-9_]*$"
FactValue = StrictBool | StrictInt | StrictFloat | StrictStr


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class AgentRef(_Model):
    name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    version: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]


class Quantiles(_Model):
    """Kwantyle zwrotu logarytmicznego w horyzoncie."""

    q05: float
    q25: float
    q50: float
    q75: float
    q95: float

    @model_validator(mode="after")
    def _non_decreasing(self) -> Quantiles:
        values = self.as_tuple()
        if any(b < a for a, b in pairwise(values)):
            raise ValueError(f"kwantyle nie są niemalejące: {values}")
        return self

    def as_tuple(self) -> tuple[float, float, float, float, float]:
        return (self.q05, self.q25, self.q50, self.q75, self.q95)


class Evidence(_Model):
    """Dowód agenta zgodny z kontraktem `Evidence` v1."""

    evidence_id: UUID
    schema_version: Literal[1] = SCHEMA_VERSION
    agent: AgentRef
    model_version: Annotated[str, Field(min_length=1)] | None
    asset: Annotated[str, Field(pattern=r"^[A-Z0-9]{2,15}$")]
    horizon: Horizon
    as_of: AwareDatetime
    data_cutoff: AwareDatetime
    p_up: Annotated[float, Field(ge=0, le=1)] | None
    quantiles: Quantiles | None
    regime_view: Regime | None
    facts: Annotated[dict[str, FactValue], Field(min_length=1, max_length=50)]
    invalidation: Annotated[str, Field(min_length=1, max_length=500)]
    status: Status

    @field_validator("facts")
    @classmethod
    def _facts(cls, facts: dict[str, FactValue]) -> dict[str, FactValue]:
        for key, value in facts.items():
            if not re.match(_FACT_KEY, key):
                raise ValueError(f"klucz faktu {key!r} poza wzorcem {_FACT_KEY}")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"fakt {key} nie jest liczbą skończoną")
        return facts

    @model_validator(mode="after")
    def _rules(self) -> Evidence:
        if self.data_cutoff > self.as_of:
            raise ValueError("data_cutoff po as_of (zaglądanie w przyszłość)")
        if self.p_up is None and self.quantiles is None:
            raise ValueError("dowód bez p_up i bez kwantyli nic nie prognozuje")
        return self

    def to_contract(self) -> dict[str, Any]:
        """Dokument JSON kontraktu (czas w UTC z sufiksem Z)."""
        return {
            "evidence_id": str(self.evidence_id),
            "schema_version": self.schema_version,
            "agent": {"name": self.agent.name, "version": self.agent.version},
            "model_version": self.model_version,
            "asset": self.asset,
            "horizon": self.horizon,
            "as_of": iso(self.as_of),
            "data_cutoff": iso(self.data_cutoff),
            "p_up": self.p_up,
            "quantiles": None
            if self.quantiles is None
            else {k: getattr(self.quantiles, k) for k, _ in QUANTILE_LEVELS},
            "regime_view": self.regime_view,
            "facts": dict(self.facts),
            "invalidation": self.invalidation,
            "status": self.status,
        }

    def content(self) -> dict[str, Any]:
        """Treść prognozy: dokument kontraktu bez identyfikatora i statusu (zmiennych w czasie)."""
        doc = self.to_contract()
        del doc["evidence_id"], doc["status"]
        return doc

    def content_hash(self) -> str:
        """SHA-256 kanonicznego JSON treści (Forecast Ledger: zapis prognozy przed faktem)."""
        return content_hash(self.content())

    def same_content(self, other: Evidence) -> bool:
        return self.content() == other.content()


def content_hash(document: dict[str, Any]) -> str:
    text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def ms_to_dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def dt_to_ms(value: datetime) -> int:
    return round(value.timestamp() * 1000)


def evidence_published(
    evidence: Evidence, *, correlation_id: UUID | None, now_ms: int
) -> OutboxEvent:
    """Zdarzenie `evidence.published` v2 (`packages/contracts/events/`)."""
    q = evidence.quantiles
    return OutboxEvent(
        event_id=uuid7(now_ms),
        type=EVIDENCE_PUBLISHED,
        schema_version=EVIDENCE_PUBLISHED_VERSION,
        payload={
            "evidence_id": str(evidence.evidence_id),
            "agent": evidence.agent.name,
            "agent_version": evidence.agent.version,
            "asset": evidence.asset,
            "horizon": evidence.horizon,
            "as_of": iso(evidence.as_of),
            "p_up": evidence.p_up,
            "quantiles": None if q is None else {k: getattr(q, k) for k, _ in QUANTILE_LEVELS},
            "status": evidence.status,
        },
        occurred_at=ms_to_dt(now_ms),
        correlation_id=correlation_id,
    )
