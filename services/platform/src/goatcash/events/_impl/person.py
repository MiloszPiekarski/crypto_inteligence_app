"""Zasady wobec osób: karta zdarzenia o konkretnej osobie (E10a, „Uzupełnienia agenta”;
Fundamenty, „Zasady dotyczące osób i plotek”; bramka G10a `events-persons`).

1. Zdarzenie o osobie (prezes, założyciel, polityk) trafia do użytkowników dopiero po
   potwierdzeniu w **co najmniej dwóch niezależnych wiarygodnych źródłach** (`verify`
   z `about_person=True`: komunikat „oficjalny” samej osoby albo jej firmy nie wystarcza).
   Wcześniej wpływa tylko na ostrożność Risk Governora (`Caution`, bez treści dla ludzi).
2. Karta opisuje zdarzenie **wyłącznie kategorią** ze stałego słownika (`CATEGORY_TEXT`) i nazwą
   podmiotu (spółki, protokołu), nigdy imieniem osoby, zarzutem ani szczegółem. Tekst z newsów
   (`details`) nie trafia do karty w żadnej postaci.
3. Każdy fakt ma odnośnik do źródła: karta ma co najmniej dwa źródła z adresem `https://`,
   każde od innego właściciela, wiarygodne i bez oznak przejęcia konta. Bez tego karty nie ma
   (zostaje `Caution`).

Nazwa podmiotu pochodzi z newsów, więc jest traktowana jak niezaufany tekst: tylko litery,
cyfry, spacja i znaki `.-&'`, najwyżej `MAX_ORG` znaków; nazwa pusta po oczyszczeniu albo
zawierająca słowo z imienia i nazwiska osoby (np. „Fundacja Jana Kowalskiego”) jest zastępowana
stałym „powiązanego podmiotu”.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from goatcash.events._impl.verifier import CREDIBLE_LOWER, Report, Sources, suspicious, verify

PersonCategory = Literal[
    "kryzys_reputacyjny",
    "zmiana_kierownictwa",
    "postepowanie_prawne",
    "ryzyko_kluczowej_osoby",
    "zdrowie_lub_niedostepnosc",
]
CATEGORY_TEXT: Mapping[PersonCategory, str] = MappingProxyType(
    {
        "kryzys_reputacyjny": "Kryzys reputacyjny kierownictwa {org}",
        "zmiana_kierownictwa": "Zmiana w kierownictwie {org}",
        "postepowanie_prawne": "Postępowanie prawne dotyczące kierownictwa {org}",
        "ryzyko_kluczowej_osoby": "Ryzyko utraty kluczowej osoby w {org}",
        "zdrowie_lub_niedostepnosc": "Czasowa niedostępność kluczowej osoby w {org}",
    }
)
GENERIC_ORG = "powiązanego podmiotu"
MAX_ORG = 60
MIN_SOURCES = 2
MAX_URL = 500
_STEM = 4
_ORG_CHARS = re.compile(r"[^\w .\-&']", re.UNICODE)
_SPACES = re.compile(r"\s+")
_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class PersonEvent:
    """Zdarzenie o osobie z newsów. `person` i `details` służą tylko do kontroli i nigdy nie
    trafiają do karty."""

    event_id: str
    person: str
    organization: str
    category: PersonCategory
    details: str = ""
    assets: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SourceRef:
    source: str
    owner: str
    url: str


@dataclass(frozen=True, slots=True)
class Card:
    """Karta dla użytkowników: kategoria, podmiot, źródła i aktywa; bez osoby i szczegółów."""

    event_id: str
    category: PersonCategory
    text: str
    sources: tuple[SourceRef, ...]
    assets: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Caution:
    """Niepotwierdzone zdarzenie o osobie: tylko sygnał ostrożności dla Risk Governora."""

    event_id: str
    assets: tuple[str, ...]
    reason: Literal["unconfirmed", "denied", "no_sources"]


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(unicodedata.normalize("NFKC", text).casefold()) if len(w) > 1}


def organization_name(organization: str, person: str) -> str:
    """Nazwa podmiotu do karty (oczyszczona) albo `GENERIC_ORG` (zasady w nagłówku)."""
    norm = unicodedata.normalize("NFKC", organization)
    clean = _SPACES.sub(" ", _ORG_CHARS.sub(" ", norm)).strip(" .-&'")
    if len(clean) > MAX_ORG:
        clean = clean[:MAX_ORG].rsplit(" ", 1)[0].strip(" .-&'")
    if not _WORD.search(clean):
        return GENERIC_ORG
    name = _words(person)
    if any(_same_name(o, n) for o in _words(clean) for n in name):
        return GENERIC_ORG
    return clean


def _same_name(a: str, b: str) -> bool:
    """To samo słowo albo jego odmiana („Kowalski”, „Kowalskiego”): wspólne pierwsze
    `_STEM` litery przy słowach od `_STEM` liter. Ostrożnie: podobne nazwisko w nazwie firmy
    też daje nazwę ogólną (lepiej ukryć nazwę podmiotu niż ujawnić osobę)."""
    if a == b:
        return True
    return min(len(a), len(b)) >= _STEM and a[:_STEM] == b[:_STEM]


def _valid_url(url: str) -> bool:
    """Adres odnośnika: `https://`, bez białych znaków i znaków sterujących, najwyżej
    `MAX_URL` znaków. Panel pokazuje nazwę źródła jako tekst odnośnika, nie sam adres
    (adres może zawierać tytuł artykułu)."""
    return (
        url.startswith("https://")
        and len(url) > len("https://")
        and len(url) <= MAX_URL
        and not any(c.isspace() or unicodedata.category(c).startswith("C") for c in url)
    )


def _cited(reports: Sequence[Report], urls: Mapping[int, str], sources: Sources) -> list[SourceRef]:
    """Źródła karty: wiarygodne, bez oznak przejęcia, nie dementi, z adresem https; jedno na
    właściciela (pierwsze w kolejności wiadomości)."""
    out: dict[str, SourceRef] = {}
    for i, r in enumerate(reports):
        url = urls.get(i, "")
        if (
            r.denial
            or suspicious(r)
            or sources.of(r.source).lower < CREDIBLE_LOWER
            or not _valid_url(url)
            or r.owner in out
        ):
            continue
        out[r.owner] = SourceRef(r.source, r.owner, url)
    return list(out.values())


def person_card(
    event: PersonEvent,
    reports: Sequence[Report],
    sources: Sources,
    urls: Mapping[int, str],
) -> Card | Caution:
    """Karta zdarzenia o osobie albo sygnał ostrożności. `urls[i]` to adres wiadomości
    `reports[i]` (brak adresu: wiadomość nie może być odnośnikiem karty)."""
    status = verify(reports, sources, about_person=True)
    if status != "confirmed":
        return Caution(event.event_id, event.assets, status)
    cited = _cited(reports, urls, sources)
    if len(cited) < MIN_SOURCES:
        return Caution(event.event_id, event.assets, "no_sources")
    org = organization_name(event.organization, event.person)
    text = CATEGORY_TEXT[event.category].format(org=org)
    return Card(event.event_id, event.category, text, tuple(cited), event.assets)
