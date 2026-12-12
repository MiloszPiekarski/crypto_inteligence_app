"""Niezależna, ściślejsza kontrola liczb w opublikowanych tekstach (ewaluacja G10p; recenzja C,
ustalenie C8).

Kryterium „0 niezgodnych liczb” liczone samym walidatorem platformy byłoby spełnione
z definicji (tekst modelu jest publikowany tylko wtedy, gdy walidator go przepuścił). Ta
kontrola jest napisana osobno, bez kodu `goatcash.llm` i ostrzej:

- liczba w tekście = ciąg cyfr (z grupami tysięcy po 3 cyfry po spacji i z przecinkiem albo
  kropką dziesiętną); każdy taki ciąg musi być wartością z danych w jednostce wyświetlanej:
  ta sama wartość po zaokrągleniu do pokazanej liczby miejsc albo, tylko dla ułamka
  0 < |x| < 1 i tylko z „%” w tekście, ta sama wartość razy 100;
- znak nie jest porównywany (to robi walidator), stałe nie mają wyjątków;
- cyfry w słowie z literami są pomijane tylko wtedy, gdy całe słowo jest kluczem albo
  wartością tekstową z danych (np. `ret_1d`): nazwa z danych w granicach słowa, także przy
  nawiasie albo łączniku („(rsi_14)”, „rsi_14-dniowy”); zapis „RSI(14)” nazwą z danych nie jest;
- okres z tekstu danych („7 dni”, „24 h”) nie daje liczby danych: w tekście wolno go napisać
  tylko jako okres z tą samą liczbą i jednostką (godziny, dni, tygodnie; także w odmianie
  i z łącznikiem: „1 dnia”, „24-godzinne”, „7-dniowy”), a nie jako procent (recenzja
  werdyktu 09.12.2026, R1: „spadek o 30%” dzięki „30 dni”; trzecie `llm-eval`, 09.12.2026:
  „horyzoncie 1 dnia” przy „1 dzień” w danych był liczbą spoza danych);
- zapis z nawiasem ze spacją przed nawiasem („ADX (14)”) jest tym samym zapisem co „ADX(14)”:
  przechodzi tylko wtedy, gdy „ADX(14)” jest w tekście danych (ADR-0009 „Zmiany” (40); ta
  sama zamknięta lista form co walidator platformy, test w `test_llm_chat_prune.py`).
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from typing import Any

_NUM = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")
_WORD = re.compile(r"[\w\-()]+")
_SPACED_PAREN = re.compile(r"(?<![\w])([A-Za-z][A-Za-z_]*) \((?=\s*\d)")
# zapis modelu z nawiasem w tekście danych („GARCH(1,1)”): jego cyfry nie są wartościami
_MODEL = re.compile(r"(?<![\w])[A-Za-z][A-Za-z_]*\(\s*\d+(?:\s*[,.]\s*\d+)*\s*\)")
# Zamknięta lista form jednostki, bez zer wiodących, bez cyfry ze spacją przed liczbą
# („1 024 h” to 1024) i bez procentu tuż po jednostce (recenzja czat-narzędzie, R1–R3).
_PERIOD = re.compile(
    r"(?<![\d.,\w])(?<!\d[ \u00a0\u202f'\u2019])([1-9]\d{0,3})(?:\s|-)?"
    r"(h|godz\.?|godzin(?:a|y|ę|ie|ą|ach|ami|om)?|godzinn\w*"
    r"|dzie[nń]|dni(?:a|u|ach|ami|om|ow\w+)?|dob(?:a|y|ę|ie|ą|ach|ami|om)|dób|dobow\w*"
    r"|tydzie[nń]|tygodni\w*)"
    r"(?!\w)(?!\s?(?:%|proc))",
    re.IGNORECASE,
)


def _unit(word: str) -> str:
    w = word.lower()
    if w == "h" or w.startswith("godz"):
        return "h"
    if w.startswith(("tydz", "tygod")):
        return "w"
    return "d"


def _period(m: re.Match[str]) -> tuple[int, str]:
    return int(m.group(1)), _unit(m.group(2))


def _leaves(data: Any) -> Iterator[Any]:
    if isinstance(data, Mapping):
        for k, v in data.items():  # pyright: ignore[reportUnknownVariableType]
            yield str(k)  # pyright: ignore[reportUnknownArgumentType]
            yield from _leaves(v)
    elif isinstance(data, list | tuple):
        for v in data:  # pyright: ignore[reportUnknownVariableType]
            yield from _leaves(v)
    else:
        yield data


def _decimal(token: str) -> Decimal:
    t = re.sub(r"[ \u00a0\u202f]", "", token).replace(",", ".")
    return Decimal(t)


def _places(token: str) -> int:
    m = re.search(r"[.,](\d+)$", token)
    grouped = re.search(r"[ \u00a0\u202f]\d{3}$", token)
    return len(m.group(1)) if m and not grouped else 0


def periods(data: Any) -> set[tuple[int, str]]:
    """Okresy z tekstów danych jako (liczba, jednostka): `(7, "d")` z „7 dni”."""
    return {
        _period(m)
        for leaf in _leaves(data)
        if isinstance(leaf, str)
        for m in _PERIOD.finditer(leaf)
    }


def allowed(data: Any) -> tuple[list[Decimal], set[str]]:
    """Wartości z danych (liczby i liczby z wolnego tekstu poza okresami) i słowa z cyframi
    (nazwy)."""
    values: list[Decimal] = []
    names: set[str] = set()
    for leaf in _leaves(data):
        if isinstance(leaf, bool) or leaf is None:
            continue
        if isinstance(leaf, int | float):
            values.append(Decimal(repr(float(leaf))))
        elif isinstance(leaf, str):
            for w in _WORD.findall(leaf):
                if re.search(r"[A-Za-z]", w) and re.search(r"\d", w):
                    names.add(w.lower())
            if not (re.fullmatch(r"[A-Za-z][\w.\-()]*", leaf) and re.search(r"\d", leaf)):
                text = _MODEL.sub(" ", _PERIOD.sub(" ", leaf))
                values += [_decimal(t) for t in _NUM.findall(text)]
    return values, names


def _matches(value: Decimal, places: int, percent: bool, values: list[Decimal]) -> bool:
    q = Decimal(1).scaleb(-places)
    for v in values:
        for x in (v, v * 100) if percent and 0 < abs(v) < 1 else (v,):
            for mode in (ROUND_HALF_UP, ROUND_HALF_EVEN):
                if abs(x).quantize(q, rounding=mode) == value:
                    return True
    return False


def strict_problems(text: str, data: Any) -> list[str]:
    values, names = allowed(data)
    known = periods(data)
    masked = _PERIOD.sub(lambda m: " " if _period(m) in known else m.group(0), text)
    masked = _SPACED_PAREN.sub(r"\1(", masked)
    # Nazwa z danych jest szukana jako całe słowo (granice `\w`), a nie jako ciąg `_WORD`
    # tekstu: `_WORD` łapie też nawiasy, więc „(corr_btc_168h)” nie równało się kluczowi
    # `corr_btc_168h` i cyfry nazwy liczyły się jako liczba (pierwsze `llm-eval`, 07.12.2026).
    # Zapis modelu z nawiasem („RSI(14)”) dalej nie jest nazwą z danych, więc jego cyfry są
    # liczbami (ostrzej niż walidator platformy, ustalenie C8).
    for name in sorted(names, key=len, reverse=True):
        pattern = r"(?<![\w])" + re.escape(name) + r"(?![\w])"
        masked = re.sub(pattern, " ", masked, flags=re.IGNORECASE)
    out: list[str] = []
    for m in _NUM.finditer(masked):
        token = m.group(0)
        rest = masked[m.end() : m.end() + 2]
        percent = rest.lstrip().startswith("%") or rest.lstrip().startswith("p")
        if not _matches(_decimal(token), _places(token), percent, values):
            out.append(f"ścisła kontrola: liczba spoza danych: {token}")
    return out
