"""Kontrola języka komunikatów (roadmapa E9, punkt 5; F-37; decyzja P7 03.12.2026).

Komunikaty są wyłącznie opisowe: bez trybu rozkazującego i bez słów decyzyjnych. Bez
analizatora morfologicznego (nowa zależność), więc kontrola to zamknięte listy i końcówki:

1. słowa decyzyjne (początki wyrazów, z bezokolicznikami i rzeczownikami): kup…/zakup…/
   dokup…/odkup…, sprzeda…/odsprzeda…/wyprzeda…, nabyw…/nabyć/nabądź…, pozby…/pozbądź…,
   wejd…/wejś…/wchod…, wyjd…/wyjś…/wychod…, zamkn…/zamyk…, otw(ó/o)rz…/otwier…, trzym…,
   inwest…/zainwest…, pozycj…, lewar…, shortow…/longow…, oraz słowa long, short, buy, sell,
   hold;
2. słowa porady: powinien…, należy, warto, radzi…, zaleca…, poleca…, rekomend…, sugeruj…,
   musisz, trzeba, możesz;
3. formy rozkazujące z zamkniętej listy (2. os. lp i lm, 1. os. lm) czasowników, które mogłyby
   pojawić się w komunikacie o rynku (sprawdź, rozważ, uważaj, poczekaj, bądź, miej, zwróć,
   zmień, zostaw, patrz, licz, skup, …);
4. końcówki trybu rozkazującego -uj, -ij, -yj, -aj (z -cie i -my; z listą wyjątków: dzisiaj,
   tutaj, rodzaj, …);
5. wykrzyknik, znaki niewidoczne (kategoria Unicode Cf, np. znak zerowej szerokości, którym
   dało się rozbić słowo „Kup” na dwie części), znaki łączące (kategoria M, zapis NFD
   „Sprawdź” jako „Sprawdz” + U+0301; tekst jest najpierw normalizowany do NFC) i litery spoza
   alfabetu łacińskiego z polskimi znakami (np. cyrylica udająca łacinę).

Każdy wyraz jest porównywany z listami także po usunięciu polskich znaków („Sprawdz”,
„Badz ostrozny”, „Zwroc uwage” są wykrywane jak formy z diakrytykami; drugi audyt E9, D5).

Ograniczenie (jawne, audyty E9): kontrola nie rozpozna formy rozkazującej ani słowa
decyzyjnego spoza list i końcówek. Przechodzą np. formy rozkazujące innych czasowników
zakończone na spółgłoskę (np. „rzuć”, „wpłać”, „zarób”, „odpuść”, „pozostań”, „bierz”),
słowa rozbite spacjami („K u p”), angielskie słowa spoza listy („stop”), peryfrazy
(„dobrze byłoby…”, „lepiej…”), zwroty bez czasownika („w górę!” bez wykrzyknika) i inne
języki niż polski i angielskie słowa z listy. Dlatego szablony pisze człowiek i sprawdza je
też drugi, niezależny słownik w teście G9p, a tekst odczytany z bazy musi być wypełnionym
szablonem z polami o ścisłym formacie (`Templates.conforms`). Informacja o braku porady jest
sprawdzana osobno (zawiera „inwestycyjna”, czyli słowo z listy 1, i nie jest komunikatem).
"""

from __future__ import annotations

import re
import unicodedata

DECISION_PREFIXES: tuple[str, ...] = (
    "kup",
    "zakup",
    "dokup",
    "odkup",
    "sprzeda",
    "odsprzeda",
    "wyprzeda",
    "nabyw",
    "nabyć",
    "nabądź",
    "pozby",
    "pozbądź",
    "wyjd",
    "wyjś",
    "wychod",
    "shortow",
    "longow",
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
DECISION_WORDS: frozenset[str] = frozenset({"long", "short", "buy", "sell", "hold"})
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
    "bądź",
    "miej",
    "zwróć",
    "zmień",
    "zostaw",
    "patrz",
    "popatrz",
    "spójrz",
    "licz",
    "skup",
    "przyjrzyj",
    "pomyśl",
    "zadzwoń",
    "wyłącz",
    "włącz",
    "zapisz",
    "pilnuj",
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
    "yj",
    "yjcie",
    "yjmy",
)
# Wyrazy z końcówką -aj/-uj/-ij, które nie są trybem rozkazującym.
NOT_IMPERATIVE: frozenset[str] = frozenset(
    {"dzisiaj", "tutaj", "zazwyczaj", "rodzaj", "kraj", "zwyczaj", "obyczaj", "skraj", "nadzwyczaj"}
)
_WORD = re.compile(r"[a-ząćęłńóśźż]+")
_ALLOWED_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyząćęłńóśźż")


_FOLD = str.maketrans("ąćęłńóśźż", "acelnoszz")


def fold(word: str) -> str:
    """Wyraz bez polskich znaków (ą → a, ł → l, …)."""
    return word.translate(_FOLD)


_DECISION_WORDS_F = frozenset(fold(w) for w in DECISION_WORDS)
_DECISION_PREFIXES_F = tuple(fold(p) for p in DECISION_PREFIXES)
_ADVICE_WORDS_F = frozenset(fold(w) for w in ADVICE_WORDS)
_ADVICE_PREFIXES_F = tuple(fold(p) for p in ADVICE_PREFIXES)
_IMPERATIVE_FORMS_F = frozenset(fold(w) for w in IMPERATIVE_FORMS)


def _visible(text: str) -> str:
    """Tekst w NFC bez znaków niewidocznych (kategoria Unicode Cf)."""
    return "".join(c for c in unicodedata.normalize("NFC", text) if unicodedata.category(c) != "Cf")


def words(text: str) -> list[str]:
    return _WORD.findall(_visible(text).lower())


def problems(text: str) -> list[str]:
    """Lista naruszeń (pusta = tekst opisowy)."""
    found: list[str] = []
    if "!" in text:
        found.append("wykrzyknik")
    if any(unicodedata.category(c) == "Cf" for c in text):
        found.append("znak niewidoczny (Unicode Cf)")
    if any(unicodedata.category(c).startswith("M") for c in unicodedata.normalize("NFC", text)):
        found.append("znak łączący (Unicode M, zapis NFD)")
    foreign = sorted({c for c in text.lower() if c.isalpha() and c not in _ALLOWED_LETTERS})
    if foreign:
        found.append(f"litery spoza alfabetu: {''.join(foreign)}")
    for w in words(text):
        f = fold(w)
        if f in _DECISION_WORDS_F or f.startswith(_DECISION_PREFIXES_F):
            found.append(f"słowo decyzyjne: {w}")
        elif f in _ADVICE_WORDS_F or f.startswith(_ADVICE_PREFIXES_F):
            found.append(f"słowo porady: {w}")
        elif f in _IMPERATIVE_FORMS_F:
            found.append(f"tryb rozkazujący: {w}")
        elif w not in NOT_IMPERATIVE and w.endswith(IMPERATIVE_ENDINGS):
            found.append(f"tryb rozkazujący (końcówka): {w}")
    return found
