"""Szablony komunikatów i podpowiedzi (roadmapa E9, punkt 5; F-37; `config/messages.yaml`).

Wczytanie sprawdza każdy szablon kontrolą języka (`language.problems`), a każdy wypełniony
komunikat jest sprawdzany ponownie (wartości pól nie mogą wnieść słów decyzyjnych). Każda
reguła ryzyka ma komunikat ostrzegawczy o tym samym kodzie. Liczby po polsku (przecinek),
znak minus U+2212.
"""

from __future__ import annotations

import re
import string
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, cast

import yaml

from goatcash.fusion._impl.language import problems

KINDS = ("ostrzeżenie", "podpowiedź")
HINTS = (
    "metoda_fuzja",
    "metoda_agent",
    "metoda_czestosc",
    "blisko_rzutu_moneta",
    "brak_agenta",
    "brak_oceny_kierunku",
    "scenariusze",
)
_FIELD = re.compile(r"\{[a-z0-9_]+\}")
MAX_TEXT = 500
# Ścisły format wartości każdego pola szablonu (audyt E9, D3): tekst z bazy pokazujemy tylko,
# gdy pola mają postać, jaką daje ocena (symbol, nazwy agentów, liczby po polsku), więc
# w polu nie da się przemycić dowolnego zdania. Pole spoza listy = szablon nie przechodzi.
_NUMBER = r"(?:−?[0-9]{1,4}(?:,[0-9]{1,4})?%?|–)"
_AGENT = r"[a-z][a-z0-9_]{0,39}"
FIELD_PATTERNS: Mapping[str, str] = {
    "asset": r"[A-Z0-9]{1,15}",
    "dq_status": r"(?:ok|degraded|stale|down|None)",
    "var_95": _NUMBER,
    "var_threshold": _NUMBER,
    "spread": _NUMBER,
    "p_up": _NUMBER,
    "q05": _NUMBER,
    "q95": _NUMBER,
    "agent": rf"{_AGENT}(?:, {_AGENT}){{0,9}}",
    "agents": rf"{_AGENT}(?:, {_AGENT}){{0,9}}",
}


class TemplateError(ValueError):
    """Szablon albo komunikat łamiący zasady (słowa decyzyjne, brak szablonu)."""


@dataclass(frozen=True, slots=True)
class Template:
    id: str
    kind: str
    text: str


@dataclass(frozen=True, slots=True)
class Message:
    id: str
    kind: str
    text: str


@dataclass(frozen=True, slots=True)
class Templates:
    version: int
    disclaimer: str
    by_id: Mapping[str, Template]

    def conforms(self, template_id: str, kind: str, text: str) -> bool:
        """Czy komunikat (np. odczytany z bazy) jest wypełnionym szablonem tej wersji: znany
        szablon, ten sam rodzaj, tekst = szablon z polami w ścisłym formacie
        (`FIELD_PATTERNS`), tekst opisowy. Inaczej API go nie pokazuje (recenzja E9, U2;
        audyt E9, D3: tekst z bazy nie omija kontroli języka F-37)."""
        t = self.by_id.get(template_id)
        if t is None or t.kind != kind or len(text) > MAX_TEXT:
            return False
        parts: list[str] = []
        for literal, field, _, _ in string.Formatter().parse(t.text):
            parts.append(re.escape(literal))
            if field is not None:
                if field not in FIELD_PATTERNS:
                    return False
                parts.append(FIELD_PATTERNS[field])
        pattern = "".join(parts)
        return re.fullmatch(pattern, text) is not None and not problems(text)

    def render(self, template_id: str, **values: str) -> Message:
        t = self.by_id.get(template_id)
        if t is None:
            raise TemplateError(f"brak szablonu {template_id}")
        names = {f for _, f, _, _ in string.Formatter().parse(t.text) if f}
        if names != set(values):
            raise TemplateError(f"{template_id}: pola {sorted(names)} ≠ {sorted(values)}")
        text = t.text.format(**values)
        found = problems(text)
        if found:
            raise TemplateError(f"{template_id}: komunikat nie jest opisowy: {found}")
        return Message(t.id, t.kind, text)


def parse_templates(doc: Mapping[str, Any], risk_codes: Iterable[str]) -> Templates:
    by_id: dict[str, Template] = {}
    for raw in cast(list[dict[str, Any]], doc["messages"]):
        t = Template(str(raw["id"]), str(raw["kind"]), str(raw["text"]))
        if t.id in by_id:
            raise TemplateError(f"powtórzony szablon {t.id}")
        if t.kind not in KINDS:
            raise TemplateError(f"{t.id}: zły rodzaj {t.kind!r}")
        unknown = {f for _, f, _, _ in string.Formatter().parse(t.text) if f} - set(FIELD_PATTERNS)
        if unknown:
            raise TemplateError(f"{t.id}: pola bez formatu w FIELD_PATTERNS: {sorted(unknown)}")
        found = problems(_FIELD.sub("x", t.text))
        if found:
            raise TemplateError(f"{t.id}: szablon nie jest opisowy: {found}")
        by_id[t.id] = t
    for code in risk_codes:
        if code not in by_id or by_id[code].kind != "ostrzeżenie":
            raise TemplateError(f"reguła ryzyka {code} bez komunikatu ostrzegawczego")
    for hint in HINTS:
        if hint not in by_id:
            raise TemplateError(f"brak podpowiedzi {hint}")
    disclaimer = str(doc["disclaimer"])
    if "nie jest porada inwestycyjna" not in disclaimer.lower():
        raise TemplateError("informacja o braku porady bez zdania „nie jest porada inwestycyjna”")
    return Templates(int(doc["version"]), disclaimer, by_id)


def load_templates(risk_codes: Iterable[str]) -> Templates:
    text = files("goatcash.fusion").joinpath("config/messages.yaml").read_text("utf-8")
    return parse_templates(cast(dict[str, Any], yaml.safe_load(text)), risk_codes)


def number(x: float, digits: int) -> str:
    text = f"{abs(x):.{digits}f}".replace(".", ",")
    return ("−" if x < 0 and float(text.replace(",", ".")) != 0 else "") + text


def percent(x: float, digits: int = 1) -> str:
    """Ułamek jako procent po polsku, np. 0,0321 → „3,2%”, −0,05 → „−5,0%”."""
    return number(100.0 * x, digits) + "%"
