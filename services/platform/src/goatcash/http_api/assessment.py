"""Ocena aktywa w kontrakcie API (E9): budowa z zapisanej oceny i kontrola spójności.

Ocena z bazy trafia do użytkownika tylko wtedy, gdy każdy komunikat jest wypełnionym
szablonem tej wersji (`Templates.conforms`: znany szablon, ten sam rodzaj, tekst opisowy, bez
adresów) i wiersz ma pełną strukturę kontraktu; inaczej API traktuje ją jak brak oceny
(404 w `/assessment`, null w przeglądzie) i zapisuje błąd w logu (recenzja kont E9: U2, U3).
Informacja o braku porady (`disclaimer`) pochodzi z tych samych szablonów co komunikaty.
"""

from __future__ import annotations

import logging

from pydantic import ValidationError

from goatcash.fusion.api import StoredAssessment, load_rules, load_templates
from goatcash.http_api.schemas import (
    Assessment,
    Disagreement,
    Message,
    OverviewAssessment,
    Quantiles,
    Risk,
    RiskReason,
)

log = logging.getLogger("goatcash.api.assessment")
TEMPLATES = load_templates(r.code for r in load_rules().rules)
DISCLAIMER = TEMPLATES.disclaimer


def assessment_model(stored: StoredAssessment) -> Assessment:
    """Ocena z bazy w kontrakcie API; powody ryzyka z opisem z komunikatu o tym samym kodzie."""
    b = stored.body
    texts = {str(m["id"]): str(m["text"]) for m in b["messages"]}
    reasons = [
        RiskReason(
            code=str(r["code"]),
            severity=r["severity"],
            text=texts.get(str(r["code"]), str(r["code"])),
        )
        for r in stored.risk_reasons
    ]
    q = b["quantiles"]
    d = b["disagreement"]
    return Assessment(
        assessment_id=b["assessment_id"],
        asset=b["asset"],
        quote=b["quote"],
        horizon=b["horizon"],
        as_of=b["as_of"],
        p_up=b["p_up"],
        method=b["method"],
        source_agent=b["source_agent"],
        quantiles=None if q is None else Quantiles(**q),
        regime=b["regime"],
        risk=Risk(level=b["risk_level"], reasons=reasons),
        messages=[Message(id=m["id"], kind=m["kind"], text=m["text"]) for m in b["messages"]],
        disagreement=None if d is None else Disagreement(**d),
        missing_agents=list(b["missing_agents"]),
        evidence_ids=b["evidence_ids"],
        fusion_version=b["fusion_version"],
        rules_version=b["rules_version"],
        templates_version=b["templates_version"],
        disclaimer=DISCLAIMER,
    )


def checked_assessment(stored: StoredAssessment) -> Assessment | None:
    """Ocena do pokazania albo None, gdy nie przeszła kontroli (log błędu)."""
    try:
        for m in stored.body["messages"]:
            if not TEMPLATES.conforms(str(m["id"]), str(m["kind"]), str(m["text"])):
                raise ValueError(f"komunikat {m['id']!r} spoza szablonów")
        return assessment_model(stored)
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        log.error("ocena %s pominięta: %s", stored.body.get("assessment_id"), exc)
        return None


def overview_assessment(stored: StoredAssessment | None) -> OverviewAssessment | None:
    """Skrót oceny w przeglądzie rynku: tylko z oceny, która przeszła kontrolę."""
    if stored is None:
        return None
    full = checked_assessment(stored)
    if full is None:
        return None
    return OverviewAssessment(
        as_of=full.as_of,
        p_up=full.p_up,
        method=full.method,
        risk_level=full.risk.level,
        regime=full.regime,
    )
