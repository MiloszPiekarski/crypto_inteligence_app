"""Kontrola tekstów: integralność (wszystkie teksty) i rekomendacje (tylko modele językowe).

**Od ADR-0011 (13.12.2026, decyzja S12):** `problems` sprawdza wyłącznie integralność tekstu
(punkt 5 niżej: znaki niewidoczne, znaki łączące, litery spoza alfabetu). Słowa „kup”,
„sprzedaj”, „zamknij” i tryb rozkazujący są dozwolone w komunikatach, na stronie i w planach
transakcji z silnika sygnałów. Pełna dawna kontrola (punkty 1–5) zostaje jako
`recommendation_problems` i działa tylko na tekstach modeli językowych (Narrator, Adwokat,
czat, generator): model językowy nie wydaje rekomendacji sam z siebie, „kup / sprzedaj”
pochodzi wyłącznie z silnika sygnałów (ADR-0011, pkt 5).

Dawna kontrola komunikatów (roadmapa E9, punkt 5; F-37; decyzja P7 03.12.2026). Bez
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
   dało się rozbić słowo „Kup” na dwie części), znaki łączące, które po normalizacji zostają
   osobnym znakiem (kategoria M), litery spoza alfabetu łacińskiego z polskimi znakami (np.
   cyrylica udająca łacinę, litera pełnej szerokości U+FF2B) w tekście przed normalizacją i po niej.
   Symbole (kategoria So), które w NFKC dają literę („Ⓚ”, „™”, „ⓘ”), nie są zgłaszane same
   w sobie: po NFKC stają się literami i słowo „Ⓚup” jest wykrywane jako „kup”, a znak towarowy
   przy nazwie biblioteki albo ikona informacji w interfejsie (E12b) przechodzą.

Wyrazy i litery są liczone na tekście po normalizacji **NFKC** (bez znaków Cf): zapis NFD
„Sprawdź” jako „Sprawdz” + U+0301 daje „Sprawdź” i jest wykrywany jak forma z listy, „Ⓚup”
daje „Kup”, a znak łączący, który skleja się z ostatnią literą w literę spoza alfabetu
(„Kup” + U+0301 = „Ku” + „ṕ”), jest zgłaszany jako litera spoza alfabetu (trzeci audyt E9,
D5: wcześniej litery liczone przed normalizacją, więc oba przypadki przechodziły).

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
    # audyt rozszerzenia 12.12.2026: „wczoraj” odrzucało całą odpowiedź czatu
    | {"wczoraj", "przedwczoraj"}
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
    """Tekst w NFKC bez znaków niewidocznych (kategoria Unicode Cf); znaki Cf są usuwane przed
    normalizacją, żeby nie rozdzielały znaku łączącego od litery."""
    return unicodedata.normalize(
        "NFKC", "".join(c for c in text if unicodedata.category(c) != "Cf")
    )


def words(text: str) -> list[str]:
    return _WORD.findall(_visible(text).lower())


def _foreign_letters(text: str) -> list[str]:
    return sorted({c for c in text.lower() if c.isalpha() and c not in _ALLOWED_LETTERS})


def integrity_problems(text: str) -> list[str]:
    """Naruszenia integralności tekstu (pusta lista = tekst czysty): znaki niewidoczne,
    znaki łączące po normalizacji, litery spoza alfabetu łacińskiego z polskimi znakami."""
    found: list[str] = []
    if any(unicodedata.category(c) == "Cf" for c in text):
        found.append("znak niewidoczny (Unicode Cf)")
    visible = _visible(text)
    if any(unicodedata.category(c).startswith("M") for c in visible):
        found.append("znak łączący (Unicode M, zapis NFD)")
    foreign = sorted(set(_foreign_letters(text)) | set(_foreign_letters(visible)))
    if foreign:
        found.append(f"litery spoza alfabetu: {''.join(foreign)}")
    return found


def problems(text: str) -> list[str]:
    """Kontrola tekstu komunikatów i strony od ADR-0011: tylko integralność."""
    return integrity_problems(text)


def recommendation_problems(text: str) -> list[str]:
    """Pełna kontrola tekstów modeli językowych (pusta lista = tekst opisowy): integralność,
    wykrzyknik, słowa decyzyjne, słowa porady i tryb rozkazujący (ADR-0011, pkt 5)."""
    found = integrity_problems(text)
    if "!" in text:
        found.insert(0, "wykrzyknik")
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
