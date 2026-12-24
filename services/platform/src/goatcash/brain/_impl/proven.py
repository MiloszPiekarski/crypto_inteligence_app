"""Klasa decyzji: A albo B tylko dla rodziny z dowodem przewagi (ADR-0014, D1).

Krok M4 powstaje przed bramką G20c, więc kolejność bramek nie chroni już przed kartą A/B bez
dowodu. Chroni `decide_class`, jedyna publiczna droga do klasy: rodzina spoza
`PROVEN_FAMILIES` dostaje Obserwację, choćby statystyka (`classes.classify`) dawała A.

Rodzina trafia na listę dopiero po części **ekonomicznej** G20c (M16; sam
`G20c.passed.json` zalicza tylko część techniczną). Wynik każdej rodziny zapisuje
`docs/gates/G20c-rodziny.json`, a test pilnuje, że lista z niego wynika. Lista jest stałą
w kodzie: bez parametru, zmiennej środowiskowej i konfiguracji.
"""

from goatcash.brain._impl.classes import Assessment, Verdict, classify
from goatcash.brain._impl.scanners import FAMILIES

PROVEN_FAMILIES: frozenset[str] = frozenset()
NOT_PROVEN = "rodzina bez dowodu przewagi (część ekonomiczna G20c)"


def decide_class(family: str, assessment: Assessment) -> Verdict:
    """Klasa karty dla rodziny setupu; bez dowodu przewagi zawsze Obserwacja."""
    if family not in FAMILIES:
        raise ValueError(f"nieznana rodzina setupu: {family}")
    verdict = classify(assessment)
    if family in PROVEN_FAMILIES:
        return verdict
    reasons = verdict.reasons if verdict.klass == "Obserwacja" else ()
    return Verdict("Obserwacja", (NOT_PROVEN, *reasons))
