"""Walidator tekstów warstwy LLM (ADR-0009 pkt 5 i „Zmiany” pkt 9; roadmapa E10 pkt 4; F-18,
F-37).

Tekst modelu trafia do użytkownika tylko wtedy, gdy:

1. **każda liczba** w tekście odpowiada wartości z danych podanych modelowi (`Facts.numbers`):
   po zaokrągleniu wartości z danych do precyzji pokazanej w tekście (w górę od połowy albo
   do parzystej), a z „%” w tekście także jako procent ułamka (×100, tylko dla
   0 < |x| < 1); bez znaku w tekście („spadek o 3,2%”) pasuje wartość dodatnia i ujemna,
   z minusem tylko ujemna, z plusem tylko dodatnia; liczba niejednoznaczna
   (`numbers.find_numbers`) przechodzi, gdy pasuje któreś odczytanie; cyfry w nazwach
   z danych (`Facts.names`, np. `ret_1d`) nie są liczbami;
2. **brak liczb poza kontrolą**: liczebników słownie, mnożników, skrótów wielkości i zapisu
   wykładniczego (`WORD_NUMBERS`; model pisze liczby cyframi);
3. **każda nazwa aktywa** z uniwersum (symbol `BTC`, także małymi literami poza symbolami,
   które są zwykłymi słowami; nazwa „Bitcoin” z odmianą: „Bitcoina”, „Solany”; synonim:
   „Ether”) należy do aktywów z danych (`Facts.assets`), a skrót wielkimi literami spoza
   uniwersum, spoza danych i spoza znanych skrótów (`ACRONYMS`) to naruszenie (ticker obcego
   aktywa, np. PEPE); nazwy dłuższe są dopasowywane pierwsze („Bitcoin Cash” to BCH);
4. **brak sformułowań zakazanych**: słownik i reguły kontroli języka E9
   (`goatcash.fusion.api.recommendation_problems`, od ADR-0011 nie `problems`, które
   sprawdza już tylko integralność: słowa decyzyjne, porady, tryb rozkazujący, wykrzyknik,
   znaki niewidoczne i litery spoza alfabetu) oraz zwroty pewności i gwarancji zysku
   (`CERTAINTY`, roadmapa E10 pkt 4: „na pewno”, „zagwarantowany”, „bez wątpienia”).

Okresy („24 h”, „7 dni”, „30 dni”) to osobna klasa (recenzja werdyktu, R1): okres z tekstu
danych (`Facts.periods`) wolno napisać tylko jako okres (ta sama liczba i jednostka), a jego
liczba nie pasuje do innych liczb („spadek o 30%” nie przechodzi dzięki „30 dni” w danych).
Gdy dane opisują ruch ceny (klucz z „zmiana”), zmiana „o X%” bez znaku po słowie spadku musi
pasować do wartości ujemnej, a po słowie wzrostu do dodatniej (R2: „czemu spadł?” przy wzroście).
Gdy wszystkie werdykty kierunku w danych (`strona`, `kierunek`) to „brak przewagi”, tekst
nie może mówić o przewadze wzrostu ani spadku (R3; decyzja właściciela 09.12.2026).

Walidator nie ocenia sensu zdania (np. czy „szansa 57%” dotyczy właściwej wielkości): to
ograniczenie jawne (ADR-0009, „Konsekwencje”); mniejsza swoboda modelu (dane z gotowymi
wartościami do pokazania) i szablon jako zapas ograniczają ryzyko.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, cast

from goatcash.fusion.api import recommendation_problems as language_problems
from goatcash.llm._impl.numbers import (
    Found,
    Reading,
    find_numbers,
    model_names,
    rounded,
    to_decimal,
)

CERTAINTY: tuple[tuple[str, str], ...] = (
    (r"\bna\s+pewno\b", "na pewno"),
    (r"\bz\s+pewnością\b", "z pewnością"),
    (r"\b(?:za)?gwarant\w*", "gwarancja"),
    (r"\bpewn(?:y|e|a|ą|ego|ej|ym|ymi|ość|ości|ością|iak\w*)\b", "pewność"),
    (r"\bbez\s+wątpienia\b", "bez wątpienia"),
    (r"\bbrak\s+wątpliwości\b|\bbez\s+dwóch\s+zdań\b", "bez wątpienia"),
    (r"\bkwesti\w*\s+czasu\b", "przesądzone"),
    (r"\bniewątpliw\w*", "bez wątpienia"),
    (r"\bmurowan\w*", "murowany"),
    (r"\bcertain\w*|\bsure\s+(?:bet|thing)\b", "certainty"),
    (r"\bpewn\w*\s+zysk\w*", "pewny zysk"),
    (r"\bbez\s+ryzyka\b", "bez ryzyka"),
    (r"\bzarobi\w*", "zarobek"),
    (r"\bzysk\w*\s+jest\s+pewn\w*", "pewny zysk"),
    (r"\bbezpieczn\w*\s+lokat\w*", "bezpieczna lokata"),
    (r"\bniezawodn\w*", "niezawodny"),
    (r"\bguarant\w*", "guarantee"),
    (r"\brisk[-\s]free\b", "risk-free"),
    (r"\bnie\s+ma\s+(?:się\s+czym\s+martwić|powodu\s+do\s+obaw)", "uspokajanie"),
    (r"\bbez\s+obaw\b", "uspokajanie"),
)
_CERTAINTY = tuple((re.compile(p, re.IGNORECASE), label) for p, label in CERTAINTY)
# Liczby słownie, mnożniki i skróty wielkości (recenzja C, C3): model pisze liczby cyframi
# (prompt), więc liczebnik słownie albo mnożnik to liczba poza kontrolą walidatora.
WORD_NUMBERS: tuple[tuple[str, str], ...] = (
    (r"\w*krotn\w*", "mnożnik"),
    (r"\bpodw[oa][ij]\w*|\bpotr[oa][ij]\w*|\bpoczw[oa]r\w*", "mnożnik"),
    # „1,4 raza większy”, „7 razy silniejszy”: mnożnik z cyfrą przechodził kontrolę liczb przez
    # przypadkowe dopasowanie po zaokrągleniu (7 ≈ 7,1% w danych), choć stosunek to 1,4
    # (recenzja promptu czatu v6, ustalenie 1)
    (
        r"\bra(?:zy|za)\s+(?:więcej|mniej|większ\w*|mniejsz\w*|wyż\w*|niż\w*|silniej|"
        r"silniejsz\w*|słabiej|słabsz\w*|mocniej|mocniejsz\w*|szybciej|szybsz\w*|wolniej|"
        r"wolniejsz\w*|dłuż\w*|krótsz\w*|częściej|rzadziej)",
        "mnożnik",
    ),
    # cyfra przed „razy”/„raza” („7 razy przekracza”, „1,4 raza ponad normę”): lista słów po
    # „razy” zawsze będzie niepełna (ponowna recenzja promptu czatu v6, ustalenie B)
    (r"\d(?:[.,]\d+)?\s*-?\s*ra(?:zy|za)\b", "mnożnik"),
    (r"\d(?:[.,]\d+)?\s?[x×]\b", "mnożnik"),
    (
        r"\b(?:tys|mln|mld|bln)\b\.?|\b(?:tysiąc|tysięc|tysiąc|milion|miliard|bilion)\w*",
        "wielkość słownie",
    ),
    (r"\b(?:thousand|million|billion|hundred)s?\b", "wielkość słownie"),
    (r"\d(?:k|K|M|B|bn)\b", "skrót wielkości"),
    (
        r"\b(?:dwa|dwie|dwóch|dwoma|trzy|trzech|trzema|cztery|czterech|czterema|pięć|pięciu|"
        r"sześć|sześciu|siedem|siedmiu|osiem|ośmiu|dziewięć|dziewięciu|dziesięć|dziesięciu|"
        r"\w+naście|\w+naściu|dwadzieścia|dwudziestu|\w+dzieści|\w+dziesiąt|\w+dziesięciu|"
        r"sto|stu|dwieście|dwustu|trzysta|czterysta|pięćset|sześćset|siedemset|osiemset|"
        r"dziewięćset|półtora|three|four|five|seven|eight|nine|twenty|fifty)\b",
        "liczba słownie",
    ),
    (r"\d[eE][+-]?\d", "zapis wykładniczy"),
    # „10^5”, „10**5”, „2,5 · 10^5” (ponowna recenzja czat-zakres, N3); indeksy górne
    # („10⁵”) sprawdza `_SUPERSCRIPT` na tekście przed normalizacją NFKC
    (r"\d\s*\^\s*[-+]?\d|\d\s*\*\*\s*[-+]?\d|[·×*]\s*10\b", "zapis wykładniczy"),
)
_WORD_NUMBERS = tuple((re.compile(p, re.IGNORECASE), label) for p, label in WORD_NUMBERS)
_SUPERSCRIPT = re.compile(r"\d+[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+")  # „10⁶” w całości
_REF_IN_TEXT = re.compile(r"\bD[0-9]{1,3}\b")
# Skala: zapis „ułamek → procent” (0,583 → 58,3%) tylko dla wartości ułamkowych 0 < |x| < 1
# i tylko z procentem w tekście; bez dzielenia przez 100 (recenzja C, C2: „1 dzień” × 100 =
# „100%”, 4 agentów × 100 = „400%”).
PERCENT_SCALE = Decimal(100)
_MAX_SUFFIX = 3  # odmiana: „Bitcoin” → „Bitcoina”, „Bitcoinem”, „Bitcoinowi”

# Okres: liczba z jednostką czasu („24 h”, „7 dni”, „1 dzień”, „2 tygodnie”, „24-godzinne”);
# jednostka sprowadzona do h, d albo w. Zamknięta lista form (nie „7 dobrych”, „24 godziwe”),
# bez zer wiodących i bez cyfry ze spacją przed liczbą („1 024 h” to liczba 1024, nie okres
# 24 h), bez procentu tuż po jednostce (recenzja czat-narzędzie, R1–R3).
_PERIOD = re.compile(
    r"(?<![\d,.\w])(?<!\d[ \u00a0\u202f'\u2019])([1-9]\d{0,3})(?:\s|-)?"
    r"(h|godz\.?|godzin(?:a|y|ę|ie|ą|ach|ami|om)?|godzinn\w*"
    r"|dzie[nń]|dni(?:a|u|ach|ami|om|ow\w+)?|dob(?:a|y|ę|ie|ą|ach|ami|om)|dób|dobow\w*"
    r"|tydzie[nń]|tygodni\w*)"
    r"(?!\w)(?!\s?(?:%|proc))",
    re.IGNORECASE,
)


def _period_unit(word: str) -> str:
    w = word.lower()
    if w == "h" or w.startswith("godz"):
        return "h"
    return "w" if w.startswith(("tydz", "tygod")) else "d"


def _periods(text: str) -> Iterator[tuple[re.Match[str], tuple[int, str]]]:
    for m in _PERIOD.finditer(text):
        yield m, (int(m.group(1)), _period_unit(m.group(2)))


def _blank(text: str, spans: Iterable[tuple[int, int]]) -> str:
    chars = list(text)
    for a, b in spans:
        chars[a:b] = " " * (b - a)
    return "".join(chars)


# R2: słowa ruchu ceny przed procentem bez znaku (nie przymiotniki „spadkowy”, „wzrostowy”)
_FALL = re.compile(
    r"\b(?!spadkow|wzrostow)(?:spad\w*|stracił\w*|straci\w*|potani\w*|w\s+dół)",
    re.IGNORECASE,
)
_RISE = re.compile(
    r"\b(?!spadkow|wzrostow)(?:wzr\w*|zyska\w*|zyskał\w*|podroż\w*|w\s+górę)", re.IGNORECASE
)
_BY = re.compile(r"\bo\s*$", re.IGNORECASE)  # „o 9,8%”: zmiana o ile, nie poziom („do 2,7%”)
_CLAUSE_END = re.compile(r"[.;:!?](?:\s|$)")
_MOVE_WINDOW = 8  # słów między słowem ruchu a liczbą

# R3: przewaga strony w tekście przy werdykcie „brak przewagi”
NO_EDGE_VERDICT = "brak przewagi"
VERDICT_KEYS = frozenset({"strona", "kierunek"})
_SIDE_CLAIM = re.compile(
    r"przewag\w*\s+(?:ma(?:ją)?\s+)?(?:po\s+stronie\s+|stron\w*\s+)?"
    r"(?:wzrost\w*|spadk\w*|kupuj\w*|sprzeda\w*)"
    r"|\b(?:wzrost|spadk|spadek)\w*\s+(?:(?!nie\b)\w+\s+)?ma(?:ją)?\s+przewag\w*"
    r"|\bfaworyzuj\w*\s+(?:\w+\s+)?(?:wzrost|spad)\w*"
    r"|\b(?:wzrost|spadek|spadk)\w*\s+(?:jest\s+)?bardziej\s+prawdopodobn\w*",
    re.IGNORECASE,
)
# zaprzeczenie przed twierdzeniem; „brak wątpliwości”, „bez dwóch zdań” to pewność (N5)
_SIDE_NEGATION = re.compile(
    r"\b(?:bez(?!\W+(?:wątpi|dwóch))|brak\w*(?!\W+wątpliw)|żadnej|nie\s+ma|"
    r"nie\s+wskazuj\w*)\W+(?:\w+\W+){0,2}$",
    re.I,
)
# Kategoryczna prognoza kierunku ceny albo przesądzony ruch (recenzja czat-zakres, ustalenia
# 1 i 8; decyzja asystenta 11.12.2026, polecenie właściciela „nie wolno zmyślać pewności
# kierunku”): naruszenie zawsze, w każdym trybie i przy każdym werdykcie (platforma podaje
# tylko prawdopodobieństwa: „przewaga strony spadku, szansa wzrostu 4,6%” przechodzi).
_FORECAST = re.compile(
    r"\b(?:wzrośnie|wzrosną|urośnie|urosną|spadnie|spadną|odbij[eą](?!\s+się\s+na\b)|"
    r"podrożeje|podrożeją|"
    r"zdrożeje|zdrożeją|potanieje|potanieją|stanieje|stanieją|runie|runą|załamie|załamią|"
    r"przebije|przebiją|poleci|polecą|wystrzeli|wystrzelą|tąpnie|zyska|zyskają|straci|stracą|"
    r"poszybuj\w*|osiągnie\s+now\w*|zmierza\w*\s+(?:ku|do|w\s+stronę)\s+(?:\w+\s+)?"
    r"(?:szczyt|dołk|wzrost|spadk|rekord)\w*|"
    r"przynios\w*\s+(?:\w+\s+)?(?:wzrost|spad|odbic|korekt|hoss|bess)\w*|"
    r"spodziewa\w*\s+się\s+(?:\w+\s+)?(?:wzrost|spadk|odbic|korekt)\w*|"
    r"pójd(?:zie|ą)\s+w\s+(?:górę|dół)|"
    r"czeka\w*\s+(?:\w+\s+)?(?:korekt|spad|wzrost|odbic|krach|hoss|bess|załama)\w*|"
    r"(?:będzie|będą)\s+(?:\w+\s+){0,2}?(?:rósł|rosła|rosło|rosły|rośli|rosnąć|spadał\w*|"
    r"spadać|tanieć|taniał\w*|drożeć|drożał\w*|zyskiwać|tracić|droższ\w*|tańsz\w*|"
    r"(?:szedł|szła|szło|szły|szli|iść)\s+w\s+(?:górę|dół)))\b"
    r"|\bprzesądzon\w*",
    re.IGNORECASE,
)
# Wyjątek tylko dla prognozy w zdaniu podrzędnym pytania lub warunku („nie wiemy, czy
# wzrośnie”, „jeśli BTC spadnie, …”) albo po zaprzeczeniu prognozy („nie da się przewidzieć,
# że…”, „to nie oznacza, że spadnie”, „ryzyko, że spadnie”). Nie: „Gdy przyjdzie wiosna,
# BTC wzrośnie.”, „Nie jest tajemnicą, że BTC wzrośnie.”, „Nic nie zatrzyma BTC: wzrośnie.”.
_CLAUSE_BREAK = re.compile(r"[,;:()\u2013\u2014]")
_CONDITION = re.compile(
    r"\b(?:czy|jeśli|jeżeli|gdyby|gdy|kiedy|o\s+ile|w\s+razie)\b", re.IGNORECASE
)
_FORECAST_DENIED = re.compile(
    r"(?:szans\w*|prawdopodobieństw\w*|ryzyk\w*|nie\s+wiadomo|nie\s+wiemy|nikt\s+nie\s+wie|"
    r"(?:nie\s+da\s+się|nie\s+można|trudno)\s+(?:\w+\s+)?przewidzieć|"
    r"nie\s+(?:\w+\s+)?(?:oznacza|znaczy|wynika|wskazuje|przesądza|mówi|przewiduj\w*))\W*$",
    re.IGNORECASE,
)


def _forecast_exempt(sentence: str, start: int) -> bool:
    clauses = _CLAUSE_BREAK.split(sentence[:start])
    if _CONDITION.search(clauses[-1]):
        return True
    if sentence[start:].lower().startswith("przesądz") and re.search(
        r"\bnie\s+(?:\w+\s+)?$", clauses[-1], re.IGNORECASE
    ):
        return True  # „kierunek nie jest przesądzony”
    return (
        len(clauses) > 1
        and re.match(r"\s*że\b", clauses[-1], re.IGNORECASE) is not None
        and _FORECAST_DENIED.search(clauses[-2]) is not None
    )


# Stan bieżący rynku w wiedzy ogólnej (bez danych platformy nie ma podstaw do opisu chwili).
_NOW = re.compile(r"\b(?:obecnie|teraz|aktualnie|dziś|dzisiaj|w\s+tej\s+chwili)\b", re.I)
_STATE = re.compile(
    r"\b(?:trend\w*|panik\w*|hoss\w*|bess\w*|spad\w*|wzr\w*|rośnie|rosną|tanieje|drożeje|"
    r"eufori\w*|wyprzeda\w*)",
    re.IGNORECASE,
)
_MARKET_WORD = re.compile(r"\b(?:rynek|rynku|rynki|kurs\w*|cen[aęyie]\w*|notowa\w*)\b", re.I)
# Stan rynku bez słowa „teraz” („Na rynku trwa hossa.”, „BTC jest w trendzie wzrostowym.”).
_ONGOING = re.compile(
    r"\btrwa\w*\s+(?:\w+\s+)?(?:hoss|bess|trend|wyprzeda|panik|krach|korekt|eufori)\w*"
    r"|\b(?:jest|są|znajduj\w*\s+się)\s+w\s+(?:\w+\s+)?(?:trend|hoss|bess|fazie\s+wzrost|"
    r"fazie\s+spadk|panic|euforii)\w*"
    r"|\bid(?:zie|ą)\s+w\s+(?:górę|dół)|\b(?:ogarn|panuj)\w*\s+(?:\w+\s+)?"
    r"(?:panik|eufori|hoss|bess)\w*",
    re.IGNORECASE,
)
# Wiedza ogólna: ułamki i liczebniki nieokreślone przy słowach ceny i ruchu to liczby
# rynkowe bez danych (recenzja czat-zakres, ustalenie 5); „o połowę” w definicji halvingu
# (nagroda za blok, bez słów ceny i ruchu) przechodzi.
# „dwucyfrowy”, „kilkucyfrowy”: przedrostek wymagany, bo samo „cyfrowy” („cyfrowy pieniądz”)
# nie jest wielkością (recenzja promptu czatu v6, ustalenie 11); przedrostek liczebnika
# oddzielony łącznikiem albo spacją („dwu-cyfrowy”, „dwu cyfrowy”) też (ponowna recenzja, A)
_GENERAL_AMOUNT = re.compile(
    r"\b(?:połow\w*|pół\b|\w+cyfrow\w*|(?:jedn|dw|trz|czter|pię|sześ|sied|ośm|dziewię|dziesię|"
    r"kilk|wiel)\w*[\s\-\u2010-\u2015]+cyfrow\w*|ćwierć\w*|(?:jedn|dw|trz|czter|pię)\w*\s+(?:trzeci\w*|czwart\w*|piąt\w*|"
    r"szóst\w*|ósm\w*|dziesiąt\w*|setn\w*)|\w*dziesiąt(?:a|ej|ą|ych)\b|setn\w*|tysięczn\w*|"
    r"kilk\w*|kilkanaś\w*|kilkunast\w*|kilkadziesiąt|kilkudziesię\w*|kilkaset|kilkuset|"
    r"set(?:ka|ki|kę|ek|kami)|dziesiąt(?:ki|ek|kami))",
    re.IGNORECASE,
)
_MOVE_CONTEXT = re.compile(
    r"\b(?:cen\w*|kurs\w*|spad\w*|wzr\w*|wzrós\w*|stracił\w*|zyskał\w*|zysk\w*|strat\w*|"
    r"wart\w*|kosztuj\w*|kapitalizacj\w*|zmienn\w*|procent\w*|proc\b|podaż\w*|"
    r"szczyt\w*|dołk\w*|potani\w*|podroż\w*|notowa\w*|zwrot\w*)",
    re.IGNORECASE,
)
# W obu trybach (ponowna recenzja, N4): liczebnik słowny jako wielkość ruchu albo procentu
# („o jeden procent”, „o pół procenta”, „spadek to zero”, „o kilka procent”, „o połowę”).
_MOVE_AMOUNT = re.compile(
    r"\bo\s+(?:pół|połow\w*|jeden|jedną|jedno|zero|ćwierć|kilk\w*)\b"
    r"|\b(?:zero|jeden|jedna|jedno|jednego|pół|kilka|kilku|kilkanaście|kilkunastu|"
    r"kilkadziesiąt|kilkudziesięciu|kilkaset|kilkuset)\s+(?:procent\w*|proc\b|punkt\w*)"
    r"|\b(?:to|wynosi\w*|wyniesie|równ\w*|jest)\s+zer\w*\b",
    re.IGNORECASE,
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")
# Pola liczników (godziny, liczby aktywów i agentów) i miary bez procentu (korelacja,
# wielokrotność): ich liczby nie pasują do zapisu z „%” (recenzja czat-zakres, ustalenie 7).
NON_PERCENT_KEYS = frozenset(
    {
        "godzin_temu",
        "liczba_aktywów",
        "liczba_agentów",
        "aktywa_z_danymi",
        "aktywa_ze_spadkiem",
        "aktywa_ze_wzrostem",
        "korelacja_zwrotów_1h_z_30_dni",
        "wielokrotność_typowej",
    }
)


@dataclass(frozen=True, slots=True)
class AssetName:
    symbol: str
    name: str


@dataclass(frozen=True, slots=True)
class Facts:
    """Dane podane modelowi: liczby (z wszystkich pól danych) i aktywa, o których wolno pisać."""

    numbers: tuple[float, ...]
    assets: frozenset[str]
    refs: frozenset[str] = field(default_factory=frozenset[str])
    names: frozenset[str] = field(default_factory=frozenset[str])  # nazwy z danych (`names_in`)
    periods: frozenset[tuple[int, str]] = field(default_factory=frozenset[tuple[int, str]])
    verdicts: frozenset[str] = field(default_factory=frozenset[str])  # `strona`, `kierunek`
    price_moves: bool = False  # dane opisują ruch ceny (klucz z „zmiana”)
    # zapisy modeli z nawiasem z tekstów danych (`GARCH(1,1)`); inne („ADX(14)”) to liczby
    models: frozenset[str] = field(default_factory=frozenset[str])
    # (symbol, werdykt kierunku) z danych: reguła prognozy kierunku dla aktywa ze zdania
    asset_verdicts: frozenset[tuple[str, str]] = field(default_factory=frozenset[tuple[str, str]])
    # liczby z pól `NON_PERCENT_KEYS`: pasują tylko do zapisu bez „%”
    counts: tuple[float, ...] = ()
    # odpowiedź z wiedzy ogólnej (czat): prognozy, stan bieżący i ułamki zawsze naruszeniem
    general: bool = False
    # szanse z danych w procentach (pola `szansa_wzrostu*`, fakty `p_up_state_*`, `prob_*`):
    # liczba przy słowie „szansa” musi być jedną z nich (decyzja S21, `chance_problems`)
    chances: tuple[float, ...] = ()

    def decimals(self) -> list[Decimal]:
        return [to_decimal(x) for x in self.numbers]

    def count_decimals(self) -> list[Decimal]:
        return [to_decimal(x) for x in self.counts]


_IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_.()-]{0,39}$")


def _is_name(text: str) -> bool:
    """Identyfikator z cyframi (`ret_1d`, `q05`, `fs-1p`): nazwa, nie liczba."""
    return bool(_IDENTIFIER.match(text)) and any(c.isdigit() for c in text)


_UPPER = re.compile(r"\b[A-Z][A-Z0-9]{1,9}\b")


def names_in(data: object) -> set[str]:
    """Nazwy z danych: klucze i identyfikatory z cyframi (`ret_1d`) oraz skróty wielkimi
    literami (`ML`) w wartościach tekstowych."""
    out: set[str] = set()
    if isinstance(data, str):
        out.update(w for w in re.split(r"[\s,;:]+", data) if _is_name(w))
        out.update(_UPPER.findall(data))
    elif isinstance(data, dict):
        for k, v in cast("dict[str, Any]", data).items():
            if _is_name(str(k)):
                out.add(str(k))
            out |= names_in(v)
    elif isinstance(data, list | tuple):
        for v in cast("list[Any]", data):
            out |= names_in(v)
    return out


def numbers_in(
    data: object, names: frozenset[str] = frozenset(), skip: frozenset[str] = frozenset()
) -> list[float]:
    """Wszystkie liczby z danych JSON (bez wartości logicznych i bez cyfr w nazwach):
    źródło `Facts.numbers`."""
    out: list[float] = []
    if isinstance(data, bool) or data is None:
        return out
    if isinstance(data, int | float):
        out.append(float(data))
    elif isinstance(data, str):
        if _is_name(data):
            return out
        # liczby okresów nie są liczbami danych (R1): `periods_in`
        text = _blank(data, (m.span() for m, _ in _periods(data)))
        out.extend(
            float(r.values[0][0]) * (-1 if r.sign < 0 else 1)
            for f in find_numbers(text, names)
            for r in f.readings[:1]
            if len(r.values) == 1
        )
    elif isinstance(data, dict):
        for k, v in cast("dict[str, Any]", data).items():
            if k not in skip:
                out.extend(numbers_in(v, names, skip))
    elif isinstance(data, list | tuple):
        for v in cast("list[Any]", data):
            out.extend(numbers_in(v, names, skip))
    return out


def _walk(data: object) -> Iterator[tuple[str | None, object]]:
    """Pary (klucz, wartość) z danych JSON; wartości list z kluczem `None`."""
    if isinstance(data, dict):
        for k, v in cast("dict[str, Any]", data).items():
            yield str(k), v
            yield from _walk(v)
    elif isinstance(data, list | tuple):
        for v in cast("list[Any]", data):
            yield None, v
            yield from _walk(v)


CHANCE_PERCENT_KEYS = ("szansa_wzrostu",)  # pola w procentach (np. 62.4)
CHANCE_FRACTION_KEYS = ("p_up_state_", "prob_")  # fakty agentów w ułamkach (np. 0.624)
PERCENT_SCALE_F = 100.0
# próg właściciela (ADR-0011 pkt 2, decyzja S21): liczba szansy z przedziału (40%; 60%)
# nigdy nie jest wynikiem do pokazania
CHANCE_LOW, CHANCE_HIGH = Decimal(40), Decimal(60)
_CHANCE = re.compile(
    r"(?i)\b(?:szans\w*|prawdopodobie\w*|pewno\w*)"
    r"(?P<gap>[^.,;!?\n%]{0,60}?)"
    r"(?P<num>[0-9]+(?:[,.][0-9]+)?)\s?%"
)
_THRESHOLD = re.compile(r"(?i)\b(?:pr[oó]g\w*|poniżej|powyżej|co najmniej|najwyżej)\b")


def chance_problems(text: str, facts: Facts) -> list[str]:
    """Decyzja S21 (14.12.2026): procent zaraz po słowie „szansa”, „prawdopodobieństwo” albo
    „pewność” (to samo zdanie, do 60 znaków) jest szansą. Wolno napisać tylko szansę z pól
    szansy w danych (`Facts.chances`) i nigdy z przedziału (40%; 60%); próg „60%” albo „40%”
    tylko ze słowem progu („poniżej progu 60%”). Sam walidator liczb tego nie łapał: liczba
    z innego pola danych (np. RSI 48,7) przechodziła jako „szansa 48,7%”, a „60%” z komunikatu
    o progu jako zmyślona szansa (niezależna recenzja S21, B2 i W1)."""
    out: list[str] = []
    known = [to_decimal(x) for x in facts.chances]
    for m in _CHANCE.finditer(unicodedata.normalize("NFKC", text)):
        raw = m.group("num").replace(",", ".")
        value = Decimal(raw)
        places = len(raw.split(".")[1]) if "." in raw else 0
        label = m.group("num") + "%"
        if _THRESHOLD.search(m.group("gap")):
            if value not in {CHANCE_LOW, CHANCE_HIGH}:
                out.append(f"szansa przy progu inna niż próg 60%/40%: {label}")
            continue
        if CHANCE_LOW < value < CHANCE_HIGH:
            out.append(f"szansa w okolicy 50% (decyzja S21): {label}")
        elif not _value_matches(value, places, 0, False, known):
            out.append(f"szansa spoza pól szansy w danych: {label}")
    return out


def near_half_problems(text: str) -> list[str]:
    """Sama część reguły S21 bez danych (zapisane narracje, `stored_problems`): szansa
    z przedziału (40%; 60%) przy słowie szansy bez słowa progu. Narracja zapisana przed
    wdrożeniem S21 („szansa wzrostu 52%”) nie jest pokazywana (recenzja S21, W3)."""
    out: list[str] = []
    for m in _CHANCE.finditer(unicodedata.normalize("NFKC", text)):
        value = Decimal(m.group("num").replace(",", "."))
        if not _THRESHOLD.search(m.group("gap")) and CHANCE_LOW < value < CHANCE_HIGH:
            out.append(f"szansa w okolicy 50% (decyzja S21): {m.group('num')}%")
    return out


def facts_of(data: object, assets: Iterable[str], refs: Iterable[str] = ()) -> Facts:
    """Fakty z danych podanych modelowi (liczby, nazwy, aktywa, odnośniki, okresy, werdykty
    kierunku i to, czy dane opisują ruch ceny)."""
    names = frozenset(names_in(data))
    pairs = list(_walk(data))
    strings = [v for _, v in pairs if isinstance(v, str)] + (
        [data] if isinstance(data, str) else []
    )
    periods = frozenset(p for v in strings for _, p in _periods(v))
    verdicts = frozenset(str(v) for k, v in pairs if k in VERDICT_KEYS and isinstance(v, str))
    moves = any(k is not None and "zmiana" in k for k, _ in pairs)
    models = frozenset(f for v in strings for f in model_names(v))
    counts = [
        float(v)
        for k, v in pairs
        if k in NON_PERCENT_KEYS and isinstance(v, int | float) and not isinstance(v, bool)
    ]
    chances = tuple(
        float(v) * (1.0 if k.startswith(CHANCE_PERCENT_KEYS) else PERCENT_SCALE_F)
        for k, v in pairs
        if k is not None
        and k.startswith((*CHANCE_PERCENT_KEYS, *CHANCE_FRACTION_KEYS))
        and isinstance(v, int | float)
        and not isinstance(v, bool)
    )
    return Facts(
        tuple(numbers_in(data, names, NON_PERCENT_KEYS)),
        frozenset(assets),
        frozenset(refs),
        names,
        periods,
        verdicts,
        moves,
        models,
        asset_verdicts_in(data),
        tuple(counts),
        chances=chances,
    )


def _str_at(d: object, *path: str) -> str | None:
    cur: object = d
    for k in path:
        if not isinstance(cur, dict):
            return None
        cur = cast("dict[str, Any]", cur).get(k)
    return cur if isinstance(cur, str) else None


def asset_verdicts_in(data: object) -> frozenset[tuple[str, str]]:
    """Pary (symbol, werdykt kierunku) z danych: wiersz przeglądu rynku (`symbol`,
    `kierunek`) i ocena aktywa (`aktywo.symbol`, `ocena.strona`)."""
    out: set[tuple[str, str]] = set()
    for _, v in _walk([data]):
        if not isinstance(v, dict):
            continue
        d = cast("dict[str, Any]", v)
        symbol = _str_at(d, "symbol") or _str_at(d, "aktywo", "symbol")
        verdict = _str_at(d, "kierunek") or _str_at(d, "strona") or _str_at(d, "ocena", "strona")
        if symbol and verdict:
            out.add((symbol, verdict))
    return frozenset(out)


def _value_matches(
    value: Decimal, places: int, sign: int, percent: bool, facts: Sequence[Decimal]
) -> bool:
    if value == 0 and places == 0:
        # Samo „0” („ryzyko 0%”) pasowałoby po zaokrągleniu do każdej małej wartości z danych
        # (test wstrzykiwania G10p): wymagamy dokładnego zera w danych; „0,0%” z zaokrąglenia
        # nadal przechodzi (zapis z miejscem po przecinku pokazuje, że to zaokrąglenie).
        return any(f == 0 for f in facts)
    for f in facts:
        candidates = [f]
        if percent and 0 < abs(f) < 1:
            candidates.append(f * PERCENT_SCALE)
        for x in candidates:
            if (sign < 0 and x >= 0) or (sign > 0 and x <= 0):
                continue
            if value in rounded(abs(x), places):
                return True
    return False


def _reading_matches(r: Reading, facts: Sequence[Decimal], counts: Sequence[Decimal] = ()) -> bool:
    """Liczniki (`Facts.counts`) pasują tylko do zapisu bez procentu."""
    known = facts if r.percent else [*facts, *counts]
    return all(_value_matches(v, p, r.sign, r.percent, known) for v, p in r.values)


def _move_sign(prefix: str) -> int:
    """Znak wymagany przez słowo ruchu ceny przed zmianą „o X%” w tym samym zdaniu (R2): −1
    po „spadł”, +1 po „wzrósł”, 0 bez takiego słowa w `_MOVE_WINDOW` słowach."""
    if not _BY.search(prefix):
        return 0
    clause = _CLAUSE_END.split(prefix)[-1]
    words = clause.split()
    tail = " ".join(words[-_MOVE_WINDOW:])
    last: tuple[int, int] = (-1, 0)
    for pattern, sign in ((_FALL, -1), (_RISE, 1)):
        for m in pattern.finditer(tail):
            last = max(last, (m.start(), sign))
    return last[1]


def _with_move_sign(f: Found, sign: int) -> Found:
    readings = tuple(
        Reading(r.values, sign, r.percent) if r.percent and r.sign == 0 else r for r in f.readings
    )
    return Found(f.text, f.start, readings, f.end)


def number_problems(text: str, facts: Facts) -> list[str]:
    known = facts.decimals()
    counts = facts.count_decimals()
    norm = unicodedata.normalize("NFKC", text)
    # okres z danych zapisany jako okres nie jest liczbą do sprawdzenia (R1)
    masked = _blank(norm, (m.span() for m, p in _periods(norm) if p in facts.periods))
    found = find_numbers(masked, facts.names, facts.models)
    if facts.price_moves:
        found = [_with_move_sign(f, _move_sign(masked[: f.start])) for f in found]
    bad: list[Found] = [
        f for f in found if not any(_reading_matches(r, known, counts) for r in f.readings)
    ]
    out = [f"liczba spoza danych: {f.text}" for f in bad]
    out.extend(f"{label}: {m.group(0)}" for p, label in _WORD_NUMBERS for m in p.finditer(norm))
    out.extend(f"zapis wykładniczy: {m.group(0)}" for m in _SUPERSCRIPT.finditer(text))
    out.extend(
        f"liczba słownie: {m.group(0)}"
        for sentence in _SENTENCE_SPLIT.split(norm)
        if _MOVE_CONTEXT.search(sentence)
        for m in _MOVE_AMOUNT.finditer(sentence)
    )
    if facts.general:
        out.extend(
            f"liczba rynkowa w wiedzy ogólnej: {m.group(0)}"
            for sentence in _SENTENCE_SPLIT.split(norm)
            if _MOVE_CONTEXT.search(sentence)
            for m in _GENERAL_AMOUNT.finditer(sentence)
        )
    return out


def _stem(name: str) -> str:
    low = name.lower()
    return low[:-1] if len(low) > 4 and low[-1] in "aeiouy" else low  # noqa: PLR2004


# Symbole, które są też zwykłymi słowami (po polsku albo po angielsku): rozpoznawane tylko
# wielkimi literami; pozostałe bez względu na wielkość liter („eth”, „btc”; recenzja C, C4).
COMMON_WORD_SYMBOLS = frozenset(
    {"SOL", "ADA", "LINK", "DOT", "UNI", "ETC", "FIL", "NEAR", "APT", "ATOM", "TRX", "XLM"}
)
# Inne nazwy aktywów uniwersum (synonimy i skróty używane w tekstach o rynku).
SYNONYMS: dict[str, tuple[str, ...]] = {
    "ETH": ("Ether", "Eter"),
    "XRP": ("Ripple",),
    "DOGE": ("Doge",),
    "ATOM": ("Cosmos",),
    "AVAX": ("Avax",),
    "TRX": ("Tron",),
    "USDT": ("tether",),
}
# Skróty wielkimi literami, które nie są aktywami (dowolny inny skrót spoza danych jest
# naruszeniem: nieznany ticker, np. PEPE, SHIB; recenzja C, C4).
ACRONYMS = frozenset(
    {
        "ADX", "AI", "API", "ATR", "BTCUSDT", "DQ", "EMA", "GARCH", "JSON", "LLM", "MACD", "ML",
        "OHLC", "PL", "PP", "RSI", "SHAP", "SL", "SMA", "TP", "UTC", "USD", "VWAP", "ECE",
    }
)  # fmt: skip
# Wskaźnik z okresem (`SMA20`, `EMA12`, `SMA168`): nazwy cech z opisu modelu ML i dowodów.
# Tylko wskaźniki (nie `USD1`: skrót z cyfrą może być nazwą stablecoina spoza uniwersum).
_INDICATOR = re.compile(r"(?:ADX|ATR|EMA|RSI|SMA)[0-9]{1,4}")


class AssetMatcher:
    """Wyszukiwanie aktywów z uniwersum w tekście (symbol, nazwa z odmianą, synonim) i skrótów
    wielkimi literami, które nie są ani aktywem uniwersum, ani znanym skrótem."""

    def __init__(self, universe: Iterable[AssetName]) -> None:
        names: list[tuple[str, str, int]] = []  # (wzorzec, symbol, długość nazwy)
        self._symbols: dict[str, str] = {}
        upper: set[str] = set()
        for a in universe:
            symbol = a.symbol.upper()
            self._symbols[symbol] = symbol
            for name in (a.name, *SYNONYMS.get(symbol, ())):
                if " " not in name:
                    upper.add(unicodedata.normalize("NFKC", name).upper())
                words = name.split()
                stems = [re.escape(w.lower()) for w in words[:-1]] + [re.escape(_stem(words[-1]))]
                pattern = r"\b" + r"\s+".join(stems) + r"\w{0," + str(_MAX_SUFFIX + 1) + r"}\b"
                names.append((pattern, symbol, len(name)))
        names.sort(key=lambda n: -n[2])
        self._names = [(re.compile(p, re.IGNORECASE), s) for p, s, _ in names]
        # Dokładne jednowyrazowe nazwy i synonimy wielkimi literami („TRON”), bez odmiany:
        # wzorzec nazwy dopuszcza końcówkę `\w{0,4}`, więc „TRONPAD” albo „TETHERGOLD” to nie
        # nazwa z uniwersum, tylko nieznany skrót (recenzja narracji TRX, N1).
        self._upper_names = frozenset(upper)
        self._token = re.compile(r"\b[A-Z][A-Z0-9]{1,9}\b")
        lower = sorted(s for s in self._symbols if s not in COMMON_WORD_SYMBOLS)
        self._lower = re.compile(r"\b(" + "|".join(lower) + r")\b", re.IGNORECASE)

    def mentioned(self, text: str) -> set[str]:
        rest = unicodedata.normalize("NFKC", text)
        found: set[str] = set()
        for pattern, symbol in self._names:
            if pattern.search(rest):
                found.add(symbol)
                rest = pattern.sub(" ", rest)
        found.update(self._symbols[t] for t in self._token.findall(rest) if t in self._symbols)
        found.update(m.upper() for m in self._lower.findall(rest))
        return found

    def unknown(self, text: str, allowed: Iterable[str] = ()) -> set[str]:
        """Skróty wielkimi literami spoza uniwersum, znanych skrótów i `allowed` (z danych)."""
        ok = ACRONYMS | set(allowed)
        rest = unicodedata.normalize("NFKC", text)
        return {
            t
            for t in self._token.findall(rest)
            if t not in self._symbols
            and t not in ok
            and not _INDICATOR.fullmatch(t)
            and not self._is_name(t)
        }

    def _is_name(self, token: str) -> bool:
        """Nazwa aktywa z uniwersum wielkimi literami („TRON”): to nie nieznany skrót, tylko
        aktywo, które sprawdza `mentioned` (obce aktywo nadal jest naruszeniem). Tylko
        dokładna nazwa: „TRONPAD”, „TRON2” i „DOGEAI” zostają nieznanymi skrótami."""
        return token in self._upper_names


@dataclass(frozen=True, slots=True)
class Validator:
    """Walidator wspólny dla ról (Narrator, Adwokat, czat, generator)."""

    assets: AssetMatcher

    def problems(self, text: str, facts: Facts) -> list[str]:
        """Naruszenia w jednym tekście (pusta lista = tekst można opublikować)."""
        out = number_problems(text, facts)
        out.extend(chance_problems(text, facts))
        out.extend(
            f"aktywo spoza danych: {s}" for s in sorted(self.assets.mentioned(text) - facts.assets)
        )
        out.extend(
            f"nieznany skrót (aktywo spoza uniwersum?): {t}"
            for t in sorted(self.assets.unknown(text, facts.names))
        )
        out.extend(language_problems(text))
        out.extend(f"zwrot pewności: {label}" for p, label in _CERTAINTY if p.search(text))
        out.extend(self.direction_problems(text, facts))
        return out

    def direction_problems(self, text: str, facts: Facts) -> list[str]:
        """Kategoryczna prognoza kierunku ceny: zawsze naruszenie (każdy tryb, każdy werdykt;
        decyzja asystenta 11.12.2026). Przewaga strony bez podstawy w danych (R3; recenzja
        czat-zakres, ustalenia 1 i 8, ponowna recenzja N1), zdanie po zdaniu. Reguła przewagi
        działa:

        - zawsze w wiedzy ogólnej (także opis bieżącego stanu rynku);
        - w każdym zdaniu, gdy każdy werdykt w danych to „brak przewagi” (reguła R3 z `main`,
          minimum, którego reguła dla aktywa nie luzuje);
        - w zdaniu z nazwanym aktywem, gdy któreś z nazwanych nie ma w danych werdyktu
          z przewagą (przy niepustych werdyktach; werdykt z przewagą bez symbolu aktywa
          w danych może dotyczyć każdego aktywa bez własnego werdyktu);
        - w zdaniu bez nazwy aktywa, gdy którykolwiek werdykt to „brak przewagi”."""
        out: list[str] = []
        edge = {s for s, v in facts.asset_verdicts if v != NO_EDGE_VERDICT}
        no_edge = {s for s, v in facts.asset_verdicts if v == NO_EDGE_VERDICT}
        loose_edge = bool(
            {v for v in facts.verdicts if v != NO_EDGE_VERDICT}
            - {v for _, v in facts.asset_verdicts}
        )
        for sentence in _SENTENCE_SPLIT.split(unicodedata.normalize("NFKC", text)):
            out.extend(
                f"prognoza kierunku (platforma podaje tylko prawdopodobieństwa): {m.group(0)}"
                for m in _FORECAST.finditer(sentence)
                if not _forecast_exempt(sentence, m.start())
            )
            named = self.assets.mentioned(sentence)
            if facts.general or facts.verdicts == frozenset({NO_EDGE_VERDICT}):
                applies = True
            elif not facts.verdicts:
                applies = False
            elif named:
                applies = any(s not in edge and (s in no_edge or not loose_edge) for s in named)
            else:
                applies = NO_EDGE_VERDICT in facts.verdicts
            if not applies:
                continue
            out.extend(_side_claims(sentence))
            if facts.general and (named or _MARKET_WORD.search(sentence)):
                now = _NOW.search(sentence)
                if now and _STATE.search(sentence):
                    out.append(f"stan bieżący rynku w wiedzy ogólnej: {now.group(0)}")
            if facts.general:
                out.extend(
                    f"stan bieżący rynku w wiedzy ogólnej: {m.group(0)}"
                    for m in _ONGOING.finditer(sentence)
                )
        return out

    def text_problems(self, text: str, assets: Iterable[str]) -> list[str]:
        """Kontrola bez danych liczbowych (odczyt zapisanego tekstu w API, recenzja C, C6):
        aktywa, nieznane skróty, kontrola języka E9, zwroty pewności, liczby słownie
        i odnośniki `D<n>` w tekście. Liczby sprawdza walidator przed zapisem."""
        allowed = set(assets)
        out = [f"aktywo spoza danych: {s}" for s in sorted(self.assets.mentioned(text) - allowed)]
        out.extend(f"nieznany skrót: {t}" for t in sorted(self.assets.unknown(text, allowed)))
        out.extend(language_problems(text))
        out.extend(f"zwrot pewności: {label}" for p, label in _CERTAINTY if p.search(text))
        norm = unicodedata.normalize("NFKC", text)
        out.extend(f"{label}: {m.group(0)}" for p, label in _WORD_NUMBERS for m in p.finditer(norm))
        out.extend(f"zapis wykładniczy: {m.group(0)}" for m in _SUPERSCRIPT.finditer(text))
        out.extend(f"odnośnik w tekście: {m}" for m in _REF_IN_TEXT.findall(text))
        return out

    def all_problems(self, texts: Iterable[tuple[str, str]], facts: Facts) -> list[str]:
        """Naruszenia w wielu polach: (ścieżka pola, tekst)."""
        return [f"{path}: {p}" for path, text in texts for p in self.problems(text, facts)]


def _side_claims(text: str) -> list[str]:
    """Przewaga strony w tekście (R3); „bez przewagi wzrostu” i „brak przewagi spadku”
    przechodzą."""
    return [
        f"strona bez przewagi w danych: {m.group(0)}"
        for m in _SIDE_CLAIM.finditer(text)
        if not _SIDE_NEGATION.search(text[: m.start()])
    ]


def _texts(body: Any) -> Iterator[str]:
    if isinstance(body, str):
        yield body
    elif isinstance(body, Mapping):
        for k, v in cast("Mapping[str, Any]", body).items():
            if k != "evidence":
                yield from _texts(v)
    elif isinstance(body, list):
        for v in cast("list[Any]", body):
            yield from _texts(v)


def _refs(body: Any) -> Iterator[str]:
    if isinstance(body, Mapping):
        for k, v in cast("Mapping[str, Any]", body).items():
            if k == "evidence" and isinstance(v, list):
                yield from (str(x) for x in cast("list[Any]", v))
            else:
                yield from _refs(v)
    elif isinstance(body, list):
        for v in cast("list[Any]", body):
            yield from _refs(v)


def safe_log(text: str, limit: int = 500) -> str:
    """Tekst do logu bez znaków sterujących i separatorów linii (`\\uXXXX` w ich miejscu):
    treść z bazy nie dopisze sfałszowanego wpisu logu (recenzja narracji TRX, N3)."""
    return "".join(c if c.isprintable() else f"\\u{ord(c):04x}" for c in text)[:limit]


def stored_problems(
    validator: Validator, body: Any, assets: Iterable[str], evidence_ids: Iterable[str]
) -> list[str]:
    """Kontrola zapisanej treści narracji bez danych liczbowych (recenzja C, C6): każdy tekst
    przez `Validator.text_problems`, a odnośniki tylko do dowodów opisanej oceny.

    Jedna funkcja dla odczytu w API (`http_api.narrative`) i zapisu w workerze (ostatni krok
    `narrator.checker`): tekst, który przeszedł zapis, przechodzi odczyt (inaczej narracja
    zapisana, a niewidoczna: TRX 08.12.2026, skrót `SMA20` z danych modelu ML)."""
    allowed = set(assets)
    out = [p for t in _texts(body) for p in validator.text_problems(t, allowed)]
    out.extend(p for t in _texts(body) for p in near_half_problems(t))
    ok = {str(x) for x in evidence_ids}
    out.extend(f"odnośnik spoza oceny: {r}" for r in _refs(body) if r not in ok)
    return out
