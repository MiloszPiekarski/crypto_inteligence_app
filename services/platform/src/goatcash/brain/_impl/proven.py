"""Klasa decyzji: A albo B tylko dla rodziny z dowodem przewagi (ADR-0014, D1).

Krok M4 powstaje przed bramką G20c, więc kolejność bramek nie chroni już przed kartą A/B bez
dowodu. Chroni `decide_class`, jedyna publiczna droga do klasy: rodzina spoza
`PROVEN_FAMILIES` dostaje Obserwację, choćby statystyka (`classes.classify`) dawała A.

Rodzina trafia na listę dopiero po części **ekonomicznej** G20c (M16; sam
`G20c.passed.json` zalicza tylko część techniczną). Wynik każdej rodziny zapisuje
`docs/gates/G20c-rodziny.json`, a test pilnuje, że lista z niego wynika. Lista jest stałą
w kodzie: bez parametru, zmiennej środowiskowej i konfiguracji.

Wpis listy to rodzina razem z horyzontem i sposobem wejścia (`setup_key`, np.
`breakout/1h/limit`): dowód z świec godzinowych (M60) albo z wejścia po cenie rynkowej (M61)
opisuje inne transakcje i nie przenosi się na pozostałe.
"""

from typing import Literal

from goatcash.brain._impl.classes import Assessment, Verdict, classify
from goatcash.brain._impl.scanners import FAMILIES

Horizon = Literal["1m", "1h"]  # świece skanera (M60)
HORIZONS: tuple[Horizon, ...] = ("1m", "1h")
ENTRY = "limit"  # jedyny sposób wejścia silnika (M61)

PROVEN_FAMILIES: frozenset[str] = frozenset()
NOT_ASSESSED = "brak oceny modelu"
NOT_PROVEN = "rodzina bez dowodu przewagi (część ekonomiczna G20c)"


def setup_key(family: str, horizon: str) -> str:
    """Co dokładnie ma dowód: rodzina, świece skanera i sposób wejścia."""
    if family not in FAMILIES:
        raise ValueError(f"nieznana rodzina setupu: {family}")
    if horizon not in HORIZONS:
        raise ValueError(f"nieznany horyzont: {horizon}")
    return f"{family}/{horizon}/{ENTRY}"


def is_proven(family: str, horizon: str) -> bool:
    return setup_key(family, horizon) in PROVEN_FAMILIES


def decide_class(family: str, horizon: str, assessment: Assessment | None) -> Verdict:
    """Klasa karty dla setupu; bez dowodu przewagi albo bez oceny zawsze Obserwacja."""
    proven = is_proven(family, horizon)
    if assessment is None:
        return Verdict("Obserwacja", (NOT_ASSESSED,))
    verdict = classify(assessment)
    if proven:
        return verdict
    reasons = verdict.reasons if verdict.klass == "Obserwacja" else ()
    return Verdict("Obserwacja", (NOT_PROVEN, *reasons))
