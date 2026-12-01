"""Parametry agentów dopasowane na historii (kalibracja walk-forward, roadmapa E7, zakres 6).

Artefakt parametrów (JSON) ma skrót danych, na których powstał (`data_hash`), granicę danych
(`cutoff`), wersję kodu i skrót treści każdej sekcji. Skrót sekcji trafia do
`model_version` dowodu (np. `p-1a2b3c4d5e6f7a8b`), więc dowód wskazuje dokładnie parametry,
z których powstał. Bez MLflow (ścieżka pracy): artefakt w repo albo obok, ze skrótem danych.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, cast

import numpy as np

from goatcash.agents._impl.evidence import REGIMES, content_hash
from goatcash.agents._impl.hmm import GaussianHMM
from goatcash.agents._impl.logistic import LogisticModel

PARAMS_FORMAT = 1


@dataclass(frozen=True, slots=True)
class TrendParams:
    model: LogisticModel

    def to_json(self) -> dict[str, Any]:
        m = self.model
        return {
            "mean": list(m.mean),
            "scale": list(m.scale),
            "coef": list(m.coef),
            "intercept": m.intercept,
            "n": m.n,
        }

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> TrendParams:
        return cls(
            LogisticModel(
                mean=tuple(float(v) for v in raw["mean"]),
                scale=tuple(float(v) for v in raw["scale"]),
                coef=tuple(float(v) for v in raw["coef"]),
                intercept=float(raw["intercept"]),
                n=int(raw["n"]),
            )
        )


@dataclass(frozen=True, slots=True)
class RiskParams:
    """Mnożniki kwantyli c_p i średniej straty c_es zwrotu 24 h w jednostkach σ_24h."""

    multipliers: tuple[float, float, float, float, float]  # q05, q25, q50, q75, q95
    es_multiplier: float  # E[z | z ≤ c_q05] (ujemne)
    n: int  # liczba rozliczonych prognoz, z których policzono mnożniki (0: rozkład normalny)

    def to_json(self) -> dict[str, Any]:
        return {
            "multipliers": list(self.multipliers),
            "es_multiplier": self.es_multiplier,
            "n": self.n,
        }

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> RiskParams:
        m = [float(v) for v in raw["multipliers"]]
        return cls((m[0], m[1], m[2], m[3], m[4]), float(raw["es_multiplier"]), int(raw["n"]))


@dataclass(frozen=True, slots=True)
class RegimeParams:
    """HMM w kolejności stanów `REGIMES` (stan i ma etykietę REGIMES[i]) i częstości wzrostów."""

    hmm: GaussianHMM
    obs_mean: tuple[float, float]
    obs_scale: tuple[float, float]
    p_up_state: tuple[float, ...]
    loglik: float
    n_obs: int

    def to_json(self) -> dict[str, Any]:
        return {
            "labels": list(REGIMES),
            "startprob": self.hmm.startprob.tolist(),
            "transmat": self.hmm.transmat.tolist(),
            "means": self.hmm.means.tolist(),
            "covars": self.hmm.covars.tolist(),
            "obs_mean": list(self.obs_mean),
            "obs_scale": list(self.obs_scale),
            "p_up_state": list(self.p_up_state),
            "loglik": self.loglik,
            "n_obs": self.n_obs,
        }

    @classmethod
    def from_json(cls, raw: dict[str, Any]) -> RegimeParams:
        if list(raw["labels"]) != list(REGIMES):
            raise ValueError("kolejność etykiet reżimów niezgodna z kodem")
        hmm = GaussianHMM(
            np.asarray(raw["startprob"], dtype=np.float64),
            np.asarray(raw["transmat"], dtype=np.float64),
            np.asarray(raw["means"], dtype=np.float64),
            np.asarray(raw["covars"], dtype=np.float64),
        )
        om = [float(v) for v in raw["obs_mean"]]
        os_ = [float(v) for v in raw["obs_scale"]]
        return cls(
            hmm,
            (om[0], om[1]),
            (os_[0], os_[1]),
            tuple(float(v) for v in raw["p_up_state"]),
            float(raw["loglik"]),
            int(raw["n_obs"]),
        )


@dataclass(frozen=True, slots=True)
class AgentParams:
    """Komplet parametrów agentów z jednej kalibracji (sekcja None: agent nieskalibrowany)."""

    data_hash: str
    cutoff: str
    code_version: str
    trend: TrendParams | None = None
    risk: RiskParams | None = None
    regime: RegimeParams | None = None
    experimental: dict[str, bool] = field(default_factory=dict[str, bool])

    def section_json(self, name: str) -> dict[str, Any] | None:
        section = cast(TrendParams | RiskParams | RegimeParams | None, getattr(self, name))
        return None if section is None else section.to_json()

    def section_version(self, name: str) -> str | None:
        """`model_version` dowodu: skrót treści sekcji (16 znaków SHA-256) i skrót danych."""
        raw = self.section_json(name)
        if raw is None:
            return None
        return f"p-{content_hash(raw)[:16]}-d-{self.data_hash[:12]}"

    def to_json(self) -> dict[str, Any]:
        return {
            "format": PARAMS_FORMAT,
            "data_hash": self.data_hash,
            "cutoff": self.cutoff,
            "code_version": self.code_version,
            "trend": self.section_json("trend"),
            "risk": self.section_json("risk"),
            "regime": self.section_json("regime"),
            "experimental": dict(sorted(self.experimental.items())),
        }

    def dumps(self) -> str:
        return json.dumps(self.to_json(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    @classmethod
    def loads(cls, text: str) -> AgentParams:
        raw = cast(dict[str, Any], json.loads(text))
        if raw.get("format") != PARAMS_FORMAT:
            raise ValueError(f"nieznany format parametrów: {raw.get('format')!r}")
        return cls(
            data_hash=str(raw["data_hash"]),
            cutoff=str(raw["cutoff"]),
            code_version=str(raw["code_version"]),
            trend=None if raw["trend"] is None else TrendParams.from_json(raw["trend"]),
            risk=None if raw["risk"] is None else RiskParams.from_json(raw["risk"]),
            regime=None if raw["regime"] is None else RegimeParams.from_json(raw["regime"]),
            experimental={str(k): bool(v) for k, v in raw.get("experimental", {}).items()},
        )
