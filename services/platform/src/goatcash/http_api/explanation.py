"""„Dlaczego?”: wyjaśnienie prognozy `ml_forecaster` z faktów dowodu (rozszerzenie E8, G8p2).

Wyjaśnienie nie jest liczone w API: worker liczy SHAP razem z prognozą (te same cechy
w chwili `as_of`) i zapisuje top 5 w `facts` dowodu (`goatcash.ml.api.shap_facts`), a API
tylko je odczytuje i układa w strukturę. Dowód bez kompletu faktów SHAP (np. sprzed
rozszerzenia) albo z niespójną sumą = brak wyjaśnienia (404), nigdy wyjaśnienie częściowe.
Pokazujemy tylko wyjaśnienie aktualnego dowodu (`MAX_AGE` jak ocena E9).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import datetime

from goatcash.agents.api import Evidence as StoredEvidence
from goatcash.features.api import FS_1P
from goatcash.http_api.assessment import DISCLAIMER, MAX_AGE
from goatcash.http_api.schemas import ForecastExplanation, ShapContribution, ShapPart
from goatcash.ml.api import AGENT_NAME, FACT_PREFIX, SPACES, TOP_K, Target

HORIZON = "1d"
ML_AGENT = AGENT_NAME
DESCRIPTIONS = {f.name: f.description for f in FS_1P}
NOTE = (
    "Udziały cech (wartości Shapleya) pokazują, jak każda cecha przesunęła wynik modelu "
    "względem wartości bazowej: dodatni udział w kierunku podnosi szansę wzrostu, ujemny ją "
    "obniża. Kierunek jest wyjaśniany w skali logitu przed kalibracją, więc udziały nie "
    "sumują się do pokazanej szansy wzrostu; mediana zwrotu 24 h w skali zwrotu "
    "logarytmicznego. Wyjaśnienie opisuje działanie modelu, nie przyczyny ruchu ceny."
)


def _number(facts: Mapping[str, object], key: str) -> float | None:
    v = facts.get(key)
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
        return None
    return float(v)


def shap_part(facts: Mapping[str, object], target: Target) -> ShapPart | None:
    """Część wyjaśnienia z faktów; None, gdy faktów brak albo są niespójne."""
    p = FACT_PREFIX[target]
    base, rest = _number(facts, f"{p}_base"), _number(facts, f"{p}_rest")
    if base is None or rest is None:
        return None
    top: list[ShapContribution] = []
    for rank in range(1, TOP_K + 1):
        feature = facts.get(f"{p}_{rank}_feature")
        contribution = _number(facts, f"{p}_{rank}_contrib")
        if not isinstance(feature, str) or feature not in DESCRIPTIONS or contribution is None:
            return None
        top.append(
            ShapContribution(
                rank=rank,
                feature=feature,
                description=DESCRIPTIONS[feature],
                contribution=contribution,
                value=_number(facts, f"{p}_{rank}_value"),
            )
        )
    magnitudes = [abs(c.contribution) for c in top]
    if magnitudes != sorted(magnitudes, reverse=True) or len({c.feature for c in top}) != TOP_K:
        return None
    output = base + math.fsum(c.contribution for c in top) + rest
    return ShapPart(space=SPACES[target], base=base, output=output, rest=rest, top=top)  # pyright: ignore[reportArgumentType]


def build(evidence: StoredEvidence, now: datetime) -> ForecastExplanation | None:
    """Wyjaśnienie z ostatniego dowodu `ml_forecaster`; None = brak aktualnego wyjaśnienia."""
    if evidence.agent.name != AGENT_NAME or evidence.horizon != HORIZON:
        return None
    if evidence.as_of < now - MAX_AGE:
        return None
    facts: Mapping[str, object] = evidence.facts
    direction, median = shap_part(facts, "direction"), shap_part(facts, "q50")
    if direction is None or median is None:
        return None
    return ForecastExplanation(
        asset=evidence.asset,
        horizon=HORIZON,
        as_of=evidence.as_of,
        evidence_id=evidence.evidence_id,
        model_version=evidence.model_version,
        p_up=evidence.p_up,
        direction=direction,
        median=median,
        note=NOTE,
        disclaimer=DISCLAIMER,
    )
