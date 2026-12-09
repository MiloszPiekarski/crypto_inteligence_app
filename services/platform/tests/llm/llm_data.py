"""Dane wzorcowe warstwy LLM (G10p): oceny zbudowane prawdziwym kodem E9 z dowodów
syntetycznych.

**Dane są syntetyczne** (losowe dowody z ustalonym ziarnem, nie zapis rynku): ewaluacja
w CI sprawdza mechanizm (walidator, schemat, szablony, ponowienie, odporność) na nagranych
odpowiedziach atrapy dostawcy, a nie jakość tekstu prawdziwego modelu (ta: jedno
uruchomienie `llm-eval.yml` na prawdziwym modelu, ADR-0009 pkt 14). Zakres danych obejmuje
przypadki brzegowe: brak oceny kierunku (reguła awaryjna bez dowodu), ocenę dokładnie 50%,
skrajne prawdopodobieństwa, brakujących agentów, wszystkie poziomy ryzyka i aktywa
o nazwach wielowyrazowych (Bitcoin Cash, Ethereum Classic, Cosmos Hub, NEAR Protocol).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

from goatcash.agents.api import AgentRef, Evidence, Quantiles
from goatcash.fusion.api import (
    EvidenceIn,
    FusionParams,
    StoredAssessment,
    build_assessment,
    load_rules,
    load_templates,
)
from goatcash.fusion.api import payload as assessment_payload
from goatcash.llm.api import NarrationInput
from goatcash.marketdata.api import load_universe

UNIVERSE = load_universe()
QUOTE = UNIVERSE.quote.symbol
NAMES = {a.symbol: a.name for a in (*UNIVERSE.bases, UNIVERSE.quote)}
AGENTS = ("trend", "risk", "regime", "historical", "ml_forecaster")
FEATURES = (
    "ret_log_24h",
    "rsi_14",
    "vol_realized_24h",
    "ema_20_dist",
    "volume_rel_168h",
    "bb_width_20",
    "corr_btc_168h",
    "adx_14",
)
REGIMES = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
START = datetime(2026, 11, 1, tzinfo=UTC)
HOUR_MS = 3_600_000

RULES = load_rules()
TEMPLATES = load_templates(r.code for r in RULES.rules)
FUSION = FusionParams(
    data_hash="0" * 64,
    cutoff="2026-01-01T00:00:00Z",
    code_version="test",
    run="test",
    method="fusion",
    best_agent="trend",
    weights={"trend": 1.0, "historical": 0.4, "ml_forecaster": 0.7},
    iso_x=(0.0, 1.0),
    iso_y=(0.0, 1.0),
    quantile_weights={"risk": 1.0, "historical": 0.5},
    climatology=(-0.05, -0.01, 0.0, 0.01, 0.05),
    quantile_offsets={"q25-q75": 0.001, "q05-q95": 0.002},
    thresholds={"var_95": 0.05, "disagreement_js": 0.01},
    threshold_period="2025-01-01T00:00:00Z – 2026-01-01T00:00:00Z",
)
FALLBACK = replace(FUSION, method="best_agent", best_agent="regime")
# Jak na staging (params.json, 09.12.2026): żaden agent bez przewagi, ocena = częstość wzrostów
# (werdykt kierunku „brak przewagi”, decyzja właściciela 09.12.2026).
NO_EDGE = replace(FUSION, method="best_agent", best_agent="baseline_freq")


def _uuid(rng: random.Random) -> UUID:
    return UUID(int=(rng.getrandbits(128) & ~(0xF << 76)) | (0x7 << 76))


def _p(rng: random.Random, case: int) -> float:
    if case % 17 == 0:
        return 0.5
    if case % 13 == 0:
        return round(rng.choice([rng.uniform(0.02, 0.1), rng.uniform(0.9, 0.98)]), 6)
    return round(rng.uniform(0.3, 0.7), 6)


def _facts(agent: str, rng: random.Random) -> dict[str, float | int | str]:
    if agent == "trend":
        return {
            "ema_fast": round(rng.uniform(10, 90000), 2),
            "ema_slow": round(rng.uniform(10, 90000), 2),
            "slope_24h": round(rng.gauss(0, 0.01), 6),
        }
    if agent == "risk":
        return {
            "vol_24h": round(rng.uniform(0.01, 0.08), 6),
            "var_95": round(rng.uniform(0.02, 0.12), 6),
        }
    if agent == "regime":
        return {"state_prob": round(rng.uniform(0.4, 0.99), 4), "states": 5}
    if agent == "baseline_freq":
        return {"windows": rng.randint(500, 5000)}
    if agent == "historical":
        return {"neighbors": rng.choice([20, 30, 50]), "hit_rate": round(rng.uniform(0.3, 0.7), 4)}
    feats = rng.sample(FEATURES, 5)
    out: dict[str, float | int | str] = {
        "shap_dir_base": round(rng.gauss(0, 0.1), 6),
        "shap_dir_rest": round(rng.gauss(0, 0.05), 6),
    }
    for rank, f in enumerate(feats, start=1):
        out[f"shap_dir_{rank}_feature"] = f
        out[f"shap_dir_{rank}_contrib"] = round(rng.gauss(0, 0.2), 6)
        if rng.random() < 0.9:
            out[f"shap_dir_{rank}_value"] = round(rng.gauss(0, 2), 6)
    return out


def _evidence(agent: str, asset: str, as_of: datetime, rng: random.Random, case: int) -> Evidence:
    s = rng.uniform(0.01, 0.09)
    quantiles = (
        Quantiles(
            q05=-1.645 * s,
            q25=-0.674 * s,
            q50=rng.uniform(-0.3, 0.3) * s,
            q75=0.674 * s,
            q95=1.645 * s,
        )
        if agent in {"risk", "historical"}
        else None
    )
    p_up = None if agent == "risk" else _p(rng, case + len(agent))
    return Evidence(
        evidence_id=_uuid(rng),
        agent=AgentRef(name=agent, version="1.0.0"),
        model_version="lgbm-1" if agent == "ml_forecaster" else None,
        asset=asset,
        horizon="1d",
        as_of=as_of,
        data_cutoff=as_of,
        p_up=p_up,
        quantiles=quantiles,
        regime_view=rng.choice(REGIMES) if agent == "regime" else None,
        facts=_facts(agent, rng),
        invalidation="Dowód traci ważność po 24 h.",
        status="active",
    )


@dataclass(frozen=True, slots=True)
class Case:
    stored: StoredAssessment
    evidence: tuple[Evidence, ...]
    name: str

    def input(self) -> NarrationInput:
        return NarrationInput(self.stored.body, self.stored.risk_reasons, self.evidence, self.name)


def cases(n: int = 220, seed: int = 20261207) -> list[Case]:
    rng = random.Random(seed)
    bases = [a.symbol for a in UNIVERSE.bases]
    out: list[Case] = []
    for i in range(n):
        asset = bases[i % len(bases)]
        as_of = START.replace(hour=i % 24, day=1 + (i // 24) % 28)
        as_of_ms = int(as_of.timestamp() * 1000)
        params = FALLBACK if i % 11 == 5 else NO_EDGE if i % 11 == 7 else FUSION
        agents = [a for a in AGENTS if not (i % 7 == 3 and a == "historical")]  # brakujący agent
        ev = tuple(_evidence(a, asset, as_of, rng, i) for a in agents)
        if params is NO_EDGE:  # osobny generator: pozostałe przypadki bez zmian
            ev = (*ev, _evidence("baseline_freq", asset, as_of, random.Random(seed + i), i))
        items = [
            EvidenceIn(
                agent=e.agent.name,
                evidence_id=str(e.evidence_id),
                as_of_ms=as_of_ms,
                horizon="1d",
                p_up=e.p_up,
                quantiles=None if e.quantiles is None else e.quantiles.as_tuple(),
                regime_view=e.regime_view,
            )
            for e in ev
            if not (params is FALLBACK and e.agent.name == "regime" and i % 2)  # bez kierunku
        ]
        a = build_assessment(
            asset,
            as_of_ms,
            items,
            "ok" if i % 5 else "degraded",
            params=params,
            rules=RULES,
            templates=TEMPLATES,
            expected_agents=list(AGENTS),
        )
        assert a is not None
        body = assessment_payload(
            a, assessment_id=_uuid(rng), quote=QUOTE, evidence_ids=a.evidence_ids
        )
        reasons = [
            {
                "code": r.code,
                "severity": r.severity,
                "input": r.input,
                "value": r.value,
                "threshold": r.threshold,
            }
            for r in a.risk.reasons
        ]
        out.append(Case(StoredAssessment(body, reasons), ev, NAMES[asset]))
    return out
