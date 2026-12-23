"""Liczby w tekście po polsku i po angielsku (walidator warstwy LLM, ADR-0009 pkt 5).

Wyciągamy każdą liczbę zapisaną cyframi: ze znakiem (`+`, `-`, `−`, `–`), z separatorem
dziesiętnym (przecinek albo kropka), z separatorami tysięcy (spacja, spacja niełamiąca,
wąska spacja, apostrof, przecinek albo kropka w zapisie angielskim) i z procentem (`%`,
także po spacji, albo słowo „proc.”/„procent”). Zapis niejednoznaczny („1,234”: tysiąc
dwieście trzydzieści cztery po angielsku albo jeden i 234 tysięczne po polsku, „1 234”:
jedna liczba z separatorem tysięcy albo dwie) daje kilka **odczytań**; liczba przechodzi
walidację, gdy któreś odczytanie pasuje do danych (każda część odczytania osobno).

Nazwy z cyframi nie są liczbami tekstu tylko wtedy, gdy są nazwami **z danych** (`names`:
klucze i identyfikatory danych, np. `q05`, `ret_1d`, `fs-1p`) albo zapisem modelu z nawiasem
bez znaku i procentu (`GARCH(1,1)`, `AR(1)`); poza tym każda cyfra w tekście jest liczbą
do sprawdzenia, także sklejona z literą (`USDT250000`, `24h`), w nawiasie (`(+73%)`) i po
znaku sklejonym z literą (`BTC-73%`: minus). Znak tuż po cyfrze (`24–500%`, `3-5%`) to
separator zakresu: obie granice są osobnymi liczbami bez znaku (recenzja C, ustalenie C1).
Odczyt „dwie liczby rozdzielone spacją” nie dotyczy zapisu z grupami po 3 cyfry („9 900”
to tylko 9900; recenzja C, C2).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation

MINUS = (
    "-\u2212\u2013\u2012\ufe63\uff0d"  # łącznik, minus, półpauza, cyfrowa, mała, pełnej szerokości
)
_SEP_SPACE = " \u00a0\u202f\u2009'\u2019"  # spacja, niełamiąca, wąska niełamiąca, wąska, apostrofy
# Liczba: opcjonalny znak, cyfry z separatorami (spacje, przecinek, kropka), opcjonalny
# procent. Grupy są rozbierane w `readings`.
_NUMBER = re.compile(
    r"(?P<sign>[" + re.escape("+" + MINUS) + r"])?"
    r"(?P<body>\d+(?:(?:[" + _SEP_SPACE + r"]|[.,])\d+)*)"
    r"(?P<pct>\s?(?:%|proc\.|procent\w*|pkt\.? proc\.|p\.\s?p\.|pp\.?))?",
    re.IGNORECASE,
)
# Zapis modelu z nawiasem (GARCH(1,1), AR(1)): litera tuż przed nawiasem, w nawiasie same
# cyfry z przecinkami albo kropkami (bez znaku i procentu).
_MODEL_NAME = re.compile(r"(?<![\w])[A-Za-z][A-Za-z_]*\(\s*\d+(?:\s*[,.]\s*\d+)*\s*\)")
# Ten sam zapis ze spacją przed nawiasem („ADX (14)”): nazwą jest tylko w tekście sprawdzanym
# i tylko wtedy, gdy zapis bez spacji jest w tekście danych (`models`; ADR-0009 „Zmiany” (40)).
# W danych (`models=None`) zapis ze spacją zostaje liczbą (mniej faktów, nie więcej).
_MODEL_NAME_SPACED = re.compile(r"(?<![\w])[A-Za-z][A-Za-z_]* \(\s*\d+(?:\s*[,.]\s*\d+)*\s*\)")
_GROUPED = re.compile(r"^\d{3}(?:[.,]\d+)?$")


@dataclass(frozen=True, slots=True)
class Reading:
    """Jedno odczytanie liczby: wartości bez znaku z liczbą cyfr po przecinku i znak zapisu
    (-1 minus, +1 plus, 0 bez znaku)."""

    values: tuple[tuple[Decimal, int], ...]
    sign: int
    percent: bool


@dataclass(frozen=True, slots=True)
class Found:
    """Liczba znaleziona w tekście: zapis, początek i koniec cyfr (pozycje w tekście po NFKC)
    i wszystkie odczytania."""

    text: str
    start: int
    readings: tuple[Reading, ...]
    end: int = 0


def _dec(digits: str) -> tuple[Decimal, int] | None:
    try:
        d = Decimal(digits)
    except InvalidOperation:
        return None
    exp = d.as_tuple().exponent
    places = -exp if isinstance(exp, int) and exp < 0 else 0
    return d, places


def _plain(body: str, decimal_sep: str | None, group_seps: str) -> tuple[Decimal, int] | None:
    """Liczba z separatorami tysięcy `group_seps` i separatorem dziesiętnym `decimal_sep`;
    None, gdy zapis do tego nie pasuje (np. grupa tysięcy nie ma 3 cyfr)."""
    int_part, frac = body, ""
    if decimal_sep is not None:
        if body.count(decimal_sep) != 1:
            return None
        int_part, frac = body.split(decimal_sep)
        if not frac.isdigit():
            return None
    groups = re.split("[" + re.escape(group_seps) + "]", int_part) if group_seps else [int_part]
    if not all(g.isdigit() for g in groups):
        return None
    if len(groups) > 1 and (len(groups[0]) > 3 or any(len(g) != 3 for g in groups[1:])):  # noqa: PLR2004
        return None
    return _dec("".join(groups) + ("." + frac if frac else ""))


MAX_PIECES = 6  # kawałki rozdzielone spacją: dłuższy ciąg nie jest rozbierany na liczby
MAX_READINGS = 64  # odczytania jednego ciągu (recenzja D, D2: bez wybuchu kombinacji)
MAX_PLACES = 15  # więcej miejsc po przecinku: liczba nie odpowiada żadnej wartości z danych


def _parts(body: str) -> list[list[tuple[Decimal, int]]]:
    """Odczytania ciągu cyfr z separatorami: lista odczytań, każde = lista liczb. Ciąg
    z więcej niż `MAX_PIECES` kawałkami rozdzielonymi spacją nie jest dzielony na osobne
    liczby, a odczytań jest najwyżej `MAX_READINGS` (niewczytany ciąg = liczba niezgodna)."""
    out: list[list[tuple[Decimal, int]]] = []
    has_space = any(c in body for c in _SEP_SPACE)
    space_seps = _SEP_SPACE
    for dec_sep, groups in (
        (",", space_seps),  # polski: 1 234,5
        (".", space_seps),  # 1 234.5
        (".", "," + space_seps),  # angielski: 1,234.5
        (",", "." + space_seps),  # polski z kropką tysięcy: 1.234,5
        (None, space_seps),  # 1 234
        (None, ","),  # 1,234
        (None, "."),  # 1.234
    ):
        if dec_sep is not None and dec_sep not in body:
            continue
        v = _plain(body, dec_sep, groups)
        if v is not None:
            out.append([v])
    pieces = [p for p in re.split("[" + re.escape(_SEP_SPACE) + "]+", body) if p]
    grouped = len(pieces) > 1 and len(pieces[0]) <= 3 and all(_GROUPED.match(p) for p in pieces[1:])  # noqa: PLR2004
    if has_space and not grouped and len(pieces) <= MAX_PIECES:
        # Spacja może też rozdzielać osobne liczby („w 2 5”), ale nie w zapisie z grupami po
        # 3 cyfry („9 900” to tylko 9900).
        sub: list[list[tuple[Decimal, int]]] = [[]]
        for p in pieces:
            options = _parts(p)
            if not options:
                return out
            sub = [s + o for s in sub for o in options][:MAX_READINGS]
        out.extend(sub)
    seen: set[tuple[tuple[Decimal, int], ...]] = set()
    unique: list[list[tuple[Decimal, int]]] = []
    for r in out:
        key = tuple(r)
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique[:MAX_READINGS]


def model_form(text: str) -> str:
    """Zapis modelu z nawiasem bez odstępów, wielkimi literami („garch(1, 1)” → „GARCH(1,1)”)."""
    return re.sub(r"\s+", "", text).upper()


def model_names(text: str) -> set[str]:
    """Zapisy modeli z nawiasem w tekście (`model_form`)."""
    return {model_form(m.group(0)) for m in _MODEL_NAME.finditer(text)}


def _mask(text: str, names: frozenset[str], models: frozenset[str] | None) -> str:
    """Nazwy z danych i zapisy modeli z nawiasem zastąpione spacjami (ta sama długość).
    `models`: zapisy z nawiasem dozwolone jako nazwy (`None`: każdy taki zapis)."""

    def blank(m: re.Match[str]) -> str:
        if models is None or model_form(m.group(0)) in models:
            return " " * len(m.group(0))
        return m.group(0)

    out = _MODEL_NAME.sub(blank, text)
    if models is not None:
        out = _MODEL_NAME_SPACED.sub(blank, out)
    for name in sorted(names, key=len, reverse=True):
        if not any(c.isdigit() for c in name):
            continue
        # Nazwa przyklejona do części ułamkowej („var_95,5%”, #270) nie jest maskowana: cały
        # zapis „95,5%” idzie do kontroli liczb (ostrzej), zamiast samego „5%”.
        pattern = r"(?<![\w])" + re.escape(name) + r"(?![\w])(?![.,]\d)"
        out = re.sub(pattern, lambda m: " " * len(m.group(0)), out, flags=re.IGNORECASE)
    return out


def find_numbers(
    text: str, names: frozenset[str] = frozenset(), models: frozenset[str] | None = None
) -> list[Found]:
    """Wszystkie liczby tekstu (NFKC: cyfry pełnej szerokości i indeksy jako zwykłe cyfry);
    `names`: nazwy z danych, których cyfry nie są liczbami (np. `ret_1d`); `models`: zapisy
    modeli z nawiasem z danych (`model_names`), których cyfry nie są liczbami; `None`: każdy
    zapis z nawiasem (`GARCH(1,1)`) jest nazwą."""
    norm = _mask(unicodedata.normalize("NFKC", text), names, models)
    found: list[Found] = []
    for m in _NUMBER.finditer(norm):
        start = m.start("body")
        body = m.group("body").rstrip(".,")
        sign = m.group("sign")
        signum = 0 if sign is None else (-1 if sign in MINUS else 1)
        if sign is not None and norm[: m.start()][-1:].isdigit():
            signum = 0  # separator zakresu („24–500%”): górna granica bez znaku
        pct = m.group("pct") is not None
        readings = tuple(Reading(values=tuple(r), sign=signum, percent=pct) for r in _parts(body))
        found.append(
            Found(text=m.group(0).strip(), start=start, readings=readings, end=start + len(body))
        )
    return found


def rounded(value: Decimal, places: int) -> set[Decimal]:
    """Wartość zaokrąglona do `places` miejsc: w górę od połowy albo do parzystej (97,55 →
    97,6; 97,45 → 97,5 albo 97,4, czyli do parzystej czasem w dół), tak jak ścisła kontrola
    ewaluacji (`strict_numbers.py`) i prompty („w górę od połowy”). Zaokrąglenie w dół od
    połowy, które nie jest zaokrągleniem do parzystej (10,95 → 10,9), nie jest zapisem
    wartości z danych (ADR-0009 (39); wcześniej przepuszczane, przebieg `llm-eval`
    48647457733: „VaR 95% na poziomie 10,9%” przy `var_95` 0,1095). Wartość jest
    dziesiętna (`to_decimal`), więc błąd zapisu dwójkowego nie przesuwa połowy."""
    if places > MAX_PLACES:
        return set()
    q = Decimal(1).scaleb(-places)
    modes = (ROUND_HALF_UP, ROUND_HALF_EVEN)
    try:
        return {value.quantize(q, rounding=m) for m in modes}
    except InvalidOperation:  # wynik ponad precyzję kontekstu (recenzja D, D1)
        return set()


def to_decimal(x: float) -> Decimal:
    """Liczba z danych jako Decimal z najkrótszego zapisu (`repr`), bez błędu dwójkowego."""
    return Decimal(repr(float(x)))
