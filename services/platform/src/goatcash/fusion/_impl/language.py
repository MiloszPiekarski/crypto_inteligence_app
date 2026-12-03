"""Kontrola języka komunikatów (roadmapa E9, punkt 5; F-37; decyzja P7 03.12.2026).

Komunikaty są wyłącznie opisowe: bez trybu rozkazującego i bez słów decyzyjnych. Bez
analizatora morfologicznego (nowa zależność), więc kontrola to zamknięte listy i końcówki:

1. słowa decyzyjne (początki wyrazów): kup…, sprzeda…, wejd…/wejś…/wchod…, zamkn…/zamyk…,
   otw(ó/o)rz…/otwier…, trzym…, inwest…/zainwest…, pozycj…, lewar…, long, short;
2. słowa porady: powinien…, należy, warto, radzi…, zaleca…, poleca…, rekomend…, sugeruj…,
   musisz, trzeba, możesz;
3. formy rozkazujące z zamkniętej listy (2. os. lp i lm, 1. os. lm) czasowników, które mogłyby
   pojawić się w komunikacie o rynku (sprawdź, rozważ, uważaj, poczekaj, …);
4. końcówki trybu rozkazującego -uj/-ujcie/-ujmy, -ij/-ijcie/-ijmy, -aj/-ajcie/-ajmy
   (z listą wyjątków: dzisiaj, tutaj, rodzaj, …);
5. wykrzyknik.

Ograniczenie (jawne): kontrola nie rozpozna formy rozkazującej spoza list i końcówek
(np. rzadkiego czasownika z końcówką -ź); dlatego obejmuje każdy szablon, a test słownikowy
ma przykłady pozytywne i negatywne. Informacja o braku porady jest sprawdzana osobno
(zawiera „inwestycyjna”, czyli słowo z listy 1, i nie jest komunikatem).
"""

from __future__ import annotations

import re

DECISION_PREFIXES: tuple[str, ...] = (
    "kup",
    "sprzeda",
    "wejd",
    "wejś",
    "wchod",
    "zamkn",
    "zamyk",
    "otwórz",
    "otworz",
    "otwier",
    "trzym",
    "inwest",
    "zainwest",
    "pozycj",
    "lewar",
)
DECISION_WORDS: frozenset[str] = frozenset({"long", "short"})
ADVICE_PREFIXES: tuple[str, ...] = (
    "powinien",
    "powinn",
    "radzi",
    "radzę",
    "zaleca",
    "zalecę",
    "poleca",
    "rekomend",
    "sugeruj",
)
ADVICE_WORDS: frozenset[str] = frozenset({"należy", "warto", "musisz", "trzeba", "możesz"})
_VERBS: tuple[str, ...] = (
    "sprawdź",
    "zobacz",
    "rozważ",
    "pamiętaj",
    "uważaj",
    "czekaj",
    "poczekaj",
    "obserwuj",
    "unikaj",
    "ustaw",
    "zrealizuj",
    "zabezpiecz",
    "wyjdź",
    "zagraj",
    "graj",
    "postaw",
    "zwiększ",
    "zmniejsz",
    "ogranicz",
    "działaj",
    "reaguj",
    "skorzystaj",
    "przemyśl",
    "kliknij",
    "weź",
    "daj",
    "zrób",
    "idź",
    "przejdź",
    "zostań",
    "zacznij",
    "przestań",
    "wybierz",
    "dokup",
    "odczekaj",
    "zaczekaj",
    "wstrzymaj",
    "porównaj",
    "śledź",
)
IMPERATIVE_FORMS: frozenset[str] = frozenset(
    form for verb in _VERBS for form in (verb, verb + "cie", verb + "my")
)
IMPERATIVE_ENDINGS: tuple[str, ...] = (
    "uj",
    "ujcie",
    "ujmy",
    "ij",
    "ijcie",
    "ijmy",
    "aj",
    "ajcie",
    "ajmy",
)
# Wyrazy z końcówką -aj/-uj/-ij, które nie są trybem rozkazującym.
NOT_IMPERATIVE: frozenset[str] = frozenset(
    {"dzisiaj", "tutaj", "zazwyczaj", "rodzaj", "kraj", "zwyczaj", "obyczaj", "skraj", "nadzwyczaj"}
)
_WORD = re.compile(r"[a-ząćęłńóśźż]+")


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def problems(text: str) -> list[str]:
    """Lista naruszeń (pusta = tekst opisowy)."""
    found: list[str] = []
    if "!" in text:
        found.append("wykrzyknik")
    for w in words(text):
        if w in DECISION_WORDS or w.startswith(DECISION_PREFIXES):
            found.append(f"słowo decyzyjne: {w}")
        elif w in ADVICE_WORDS or w.startswith(ADVICE_PREFIXES):
            found.append(f"słowo porady: {w}")
        elif w in IMPERATIVE_FORMS:
            found.append(f"tryb rozkazujący: {w}")
        elif w not in NOT_IMPERATIVE and w.endswith(IMPERATIVE_ENDINGS):
            found.append(f"tryb rozkazujący (końcówka): {w}")
    return found
