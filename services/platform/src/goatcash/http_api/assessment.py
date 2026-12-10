"""Ocena aktywa w kontrakcie API (E9): budowa z zapisanej oceny i kontrola spójności.

Ocena z bazy trafia do użytkownika tylko wtedy, gdy każdy komunikat jest wypełnionym
szablonem tej wersji (`Templates.conforms`: znany szablon, ten sam rodzaj, pola w ścisłym
formacie, tekst opisowy), powody ryzyka są regułami `risk.yaml` z ich wagą i z komunikatem
ostrzegawczym o tym samym kodzie, poziom ryzyka wynika z powodów (`level_of`), adnotacje
o brakujących agentach odpowiadają `missing_agents` i wiersz ma
pełną strukturę kontraktu; inaczej API traktuje ją jak brak oceny (404 w `/assessment`, null
w przeglądzie) i zapisuje błąd w logu (recenzja kont E9: U2, U3; audyt E9: D2).
Pokazujemy tylko ocenę **aktualną**: `as_of` nie starsze niż `MAX_AGE` (2 h) względem zegara
aplikacji (drugi audyt E9, P1; decyzja właściciela 04.12.2026). Worker liczy oceny co godzinę,
więc ocena starsza niż 2 h znaczy, że oceny przestały powstawać; wtedy API mówi „brak
aktualnej oceny” (404, null w przeglądzie), zamiast pokazywać starą ocenę jako bieżącą
(zasada makiet E12a: wygasły wynik nigdy jako aktualny). Uwaga: przegląd rynku jest w cache
do końca godziny, więc ocena w nim może mieć do 3 h, zanim zniknie.
Informacja o braku porady (`disclaimer`) pochodzi z tych samych szablonów co komunikaty.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError

from goatcash.fusion.api import (
    Reason,
    StoredAssessment,
    direction_verdict,
    level_of,
    load_rules,
    load_templates,
)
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
RULES = load_rules()
TEMPLATES = load_templates(r.code for r in RULES.rules)
SEVERITY = {r.code: r.severity for r in RULES.rules}
MAX_AGE = timedelta(hours=2)


def is_current(stored: StoredAssessment, now: datetime) -> bool:
    """Czy ocena jest aktualna: `as_of` w oknie [now − MAX_AGE, now + 5 min] (ocena
    z przyszłości odrzuca już odczyt z bazy, recenzja kont E9: U1)."""
    as_of = datetime.fromisoformat(str(stored.body["as_of"]).replace("Z", "+00:00"))
    return now - MAX_AGE <= as_of.astimezone(UTC)


DISCLAIMER = TEMPLATES.disclaimer


def assessment_model(stored: StoredAssessment) -> Assessment:
    """Ocena z bazy w kontrakcie API; powody ryzyka z opisem z komunikatu o tym samym kodzie."""
    b = stored.body
    texts = {str(m["id"]): str(m["text"]) for m in b["messages"]}
    reasons = [
        RiskReason(
            code=str(r["code"]),
            severity=r["severity"],
            text=texts[str(r["code"])],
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
        direction=direction_verdict(
            b["p_up"], str(b["method"]), b["source_agent"], (str(m["id"]) for m in b["messages"])
        ),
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


def check_risk(stored: StoredAssessment) -> None:
    """Powody ryzyka = reguły `risk.yaml` (kod i waga), każdy z komunikatem ostrzegawczym
    o tym samym kodzie, ostrzeżenia tylko dla powodów, poziom = `level_of(powody)`."""
    b = stored.body
    reasons: list[Reason] = []
    for r in stored.risk_reasons:
        code, severity = str(r["code"]), r["severity"]
        if SEVERITY.get(code) != severity:
            raise ValueError(f"powód ryzyka {code!r} ({severity!r}) spoza reguł risk.yaml")
        reasons.append(Reason(code, severity, "", None, None))
    codes = [r.code for r in reasons]
    if len(set(codes)) != len(codes):
        raise ValueError("powtórzony powód ryzyka")
    warnings = sorted(str(m["id"]) for m in b["messages"] if m["kind"] == "ostrzeżenie")
    if warnings != sorted(codes):
        raise ValueError(f"ostrzeżenia {warnings} ≠ powody ryzyka {sorted(codes)}")
    if b["risk_level"] != level_of(reasons, RULES):
        raise ValueError(f"poziom ryzyka {b['risk_level']!r} niezgodny z powodami {codes}")


def check_missing_agents(stored: StoredAssessment) -> None:
    """Adnotacje „Ocena bez agenta …” = dokładnie agenci z `missing_agents` (drugi audyt E9,
    D9: przejęty worker nie może ukryć braku agenta, pomijając adnotację)."""
    b = stored.body
    shown = sorted(str(m["text"]) for m in b["messages"] if m["id"] == "brak_agenta")
    expected = sorted(
        TEMPLATES.render("brak_agenta", agent=str(a)).text for a in b["missing_agents"]
    )
    if shown != expected:
        raise ValueError(f"adnotacje o brakujących agentach ≠ missing_agents {b['missing_agents']}")


def checked_assessment(stored: StoredAssessment, now: datetime) -> Assessment | None:
    """Ocena do pokazania albo None: nieaktualna (log informacyjny) albo niezgodna z kontrolą
    (log błędu)."""
    try:
        if not is_current(stored, now):
            log.info("ocena %s nieaktualna (as_of %s)", stored.body.get("assessment_id"),
                     stored.body.get("as_of"))  # fmt: skip
            return None
        for m in stored.body["messages"]:
            if not TEMPLATES.conforms(str(m["id"]), str(m["kind"]), str(m["text"])):
                raise ValueError(f"komunikat {m['id']!r} spoza szablonów")
        check_risk(stored)
        check_missing_agents(stored)
        return assessment_model(stored)
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        log.error("ocena %s pominięta: %s", stored.body.get("assessment_id"), exc)
        return None


def overview_assessment(
    stored: StoredAssessment | None, now: datetime
) -> OverviewAssessment | None:
    """Skrót oceny w przeglądzie rynku: tylko z aktualnej oceny, która przeszła kontrolę."""
    if stored is None:
        return None
    full = checked_assessment(stored, now)
    if full is None:
        return None
    return OverviewAssessment(
        as_of=full.as_of,
        p_up=full.p_up,
        direction=full.direction,
        method=full.method,
        risk_level=full.risk.level,
        regime=full.regime,
    )
