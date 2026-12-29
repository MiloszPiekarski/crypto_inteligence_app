"""Zasady wobec osób: karta zdarzenia o konkretnej osobie (E10a, „Uzupełnienia agenta”;
Fundamenty, „Zasady dotyczące osób i plotek”; bramka G10a `events-persons`).

1. Zdarzenie o osobie (prezes, założyciel, polityk) trafia do użytkowników dopiero po
   potwierdzeniu w **co najmniej dwóch niezależnych wiarygodnych źródłach** (`verify`
   z `about_person=True`: komunikat „oficjalny” samej osoby albo jej firmy nie wystarcza).
   Wcześniej wpływa tylko na ostrożność Risk Governora (`Caution`, bez treści dla ludzi).
2. Karta opisuje zdarzenie **wyłącznie kategorią** ze stałego słownika (`CATEGORY_TEXT`)
   i nazwą podmiotu z **rejestru podmiotów** (`org_names`), nigdy imieniem osoby, zarzutem ani
   szczegółem. Żadne pole karty nie pochodzi z tekstu newsów: nazwa źródła i właściciel są
   z **rejestru źródeł** (`SourceInfo`), aktywa tylko z uniwersum.
3. Każdy fakt ma odnośnik do źródła: karta ma co najmniej dwa źródła różnych właścicieli
   (właściciel z rejestru, nie z wiadomości), wiarygodne, bez oznak przejęcia konta, z adresem
   `https://` w domenie tego źródła. Bez tego karty nie ma (zostaje `Caution`).

Ochrona w głąb: nazwa podmiotu z rejestru, która zawiera słowo z imienia lub nazwiska osoby
(po usunięciu diakrytyków, także odmiana: wspólne pierwsze `_STEM` litery), albo znaki spoza
pisma łacińskiego, daje stałe „podmiot powiązany”.

Decyzja asystenta (zgoda ogólna właściciela 16.12.2026, recenzja
`docs/recenzje/E10a-zasady-wobec-osob.md`): adres odnośnika może zawierać tytuł artykułu
(cytat cudzej publikacji, nie tekst platformy); panel pokazuje nazwę źródła jako tekst
odnośnika, a adres tylko w `href`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Literal
from urllib.parse import urlsplit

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
        "kryzys_reputacyjny": "Kryzys reputacyjny kierownictwa: {org}",
        "zmiana_kierownictwa": "Zmiana w kierownictwie: {org}",
        "postepowanie_prawne": "Postępowanie prawne dotyczące kierownictwa: {org}",
        "ryzyko_kluczowej_osoby": "Ryzyko utraty kluczowej osoby: {org}",
        "zdrowie_lub_niedostepnosc": "Czasowa niedostępność kluczowej osoby: {org}",
    }
)
GENERIC_ORG = "podmiot powiązany"
MIN_SOURCES = 2
MAX_URL = 500
_STEM = 4
_UNREGISTERED = "\x00niezarejestrowane:"  # właściciel dementi spoza rejestru (nigdy wspólny)
_HOST = re.compile(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?")


@dataclass(frozen=True, slots=True)
class SourceInfo:
    """Wpis rejestru źródeł: nazwa do wyświetlenia, właściciel (redakcja, firma), domeny
    i podmioty, za które źródło wypowiada się oficjalnie (konto fundacji, firmy)."""

    name: str
    owner: str
    domains: tuple[str, ...]
    official_for: tuple[str, ...] = ()  # podmioty, za które źródło mówi oficjalnie


@dataclass(frozen=True, slots=True)
class PersonEvent:
    """Zdarzenie o osobie. `person` i `details` służą tylko do kontroli i nigdy nie trafiają
    do karty; `entity` to identyfikator podmiotu w rejestrze (np. z mapy powiązań)."""

    event_id: str
    person: str
    entity: str | None
    category: PersonCategory
    details: str = ""
    assets: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SourceRef:
    source: str  # identyfikator źródła w rejestrze
    name: str  # nazwa z rejestru (tekst odnośnika)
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


# Litery łacińskie, których NFKD nie rozkłada na literę bazową i znak łączący.
_LATIN_FOLD = str.maketrans(
    {"ł": "l", "ø": "o", "đ": "d", "ħ": "h", "\u0131": "i", "ŀ": "l", "ŧ": "t", "ð": "d", "ß": "ss",
     "æ": "ae", "œ": "oe", "þ": "th"}
)  # fmt: skip


def _fold(text: str) -> str:
    """Do porównań: NFKD bez znaków łączących (diakrytyki), małe litery, litery bez rozkładu
    zamienione na bazowe („Łasica” = „Lasica”, „Ørsted” = „Orsted”)."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return plain.translate(_LATIN_FOLD)


def _words(text: str) -> list[str]:
    """Słowa (litery i cyfry; podkreślnik i inne znaki rozdzielają)."""
    out: list[str] = []
    cur: list[str] = []
    for c in _fold(text):
        if c.isalnum():
            cur.append(c)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def _latin(text: str) -> bool:
    """Tylko litery pisma łacińskiego (z diakrytykami), cyfry i zwykła interpunkcja."""
    for c in unicodedata.normalize("NFKD", text):
        if unicodedata.combining(c) or not c.isalpha():
            continue
        if "LATIN" not in unicodedata.name(c, ""):
            return False
    return True


def _same_name(a: str, b: str) -> bool:
    """To samo słowo albo jego odmiana („kowalski”, „kowalskiego”): równe albo wspólne
    pierwsze `_STEM` litery przy słowach od `_STEM` liter. Ostrożnie: podobne nazwisko w nazwie
    podmiotu też daje nazwę ogólną (lepiej ukryć podmiot niż ujawnić osobę)."""
    if a == b:
        return True
    return min(len(a), len(b)) >= _STEM and a[:_STEM] == b[:_STEM]


def organization_name(entity: str | None, person: str, org_names: Mapping[str, str]) -> str:
    """Nazwa podmiotu z rejestru albo `GENERIC_ORG` (podmiot spoza rejestru, nazwa spoza
    pisma łacińskiego albo podobna do imienia lub nazwiska osoby)."""
    name = org_names.get(entity, "") if entity is not None else ""
    if not name.strip() or not _latin(name) or not _latin(person):
        return GENERIC_ORG  # osoba spoza pisma łacińskiego: porównanie niepewne (homoglify)
    person_words = _words(person)
    if any(_same_name(o, p) for o in _words(name) for p in person_words):
        return GENERIC_ORG
    return name.strip()


def valid_url(url: str, domains: Sequence[str]) -> bool:
    """Adres odnośnika: `https://`, host w domenie źródła (domena albo jej poddomena), host
    tylko ze znaków `a-z0-9.-`, bez portu i danych logowania, bez ukośnika wstecznego
    (przeglądarki czytają go jak `/`), białych znaków i znaków sterujących, najwyżej
    `MAX_URL` znaków."""
    if (
        len(url) > MAX_URL
        or "\\" in url
        or any(c.isspace() or unicodedata.category(c).startswith("C") for c in url)
    ):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    netloc = parts.netloc.lower().rstrip(".")
    if parts.scheme != "https" or not _HOST.fullmatch(netloc):
        return False  # w netloc tylko host: bez portu, danych logowania i innych znaków
    return any(netloc == d.lower() or netloc.endswith("." + d.lower()) for d in domains)


def registered(reports: Sequence[Report], registry: Mapping[str, SourceInfo]) -> list[Report]:
    """Wiadomości do weryfikacji: właściciel z rejestru, nie z wiadomości. Źródło spoza
    rejestru nie potwierdza zdarzenia (jego wiadomość odpada), ale jego dementi zostaje
    (z własnym, niepowtarzalnym właścicielem): dementi działa tylko w ostrożną stronę."""
    out: list[Report] = []
    for i, r in enumerate(reports):
        info = registry.get(r.source)
        if info is not None:
            out.append(replace(r, owner=info.owner))
        elif r.denial:
            out.append(replace(r, owner=f"{_UNREGISTERED}{i}"))
    return out


def cited_sources(
    reports: Sequence[Report],
    urls: Mapping[int, str],
    sources: Sources,
    registry: Mapping[str, SourceInfo],
) -> list[SourceRef]:
    """Źródła karty: z rejestru, wiarygodne, bez oznak przejęcia, nie dementi, z adresem
    w domenie źródła; jedno na właściciela z rejestru (pierwsze w kolejności wiadomości).
    `reports` to oryginalna lista (indeksy jak w `urls`), nie wynik `registered`."""
    out: dict[str, SourceRef] = {}
    for i, r in enumerate(reports):
        info = registry.get(r.source)
        url = urls.get(i, "")
        if (
            info is None
            or r.denial
            or suspicious(r)
            or sources.of(r.source).lower < CREDIBLE_LOWER
            or not valid_url(url, info.domains)
            or info.owner in out
        ):
            continue
        out[info.owner] = SourceRef(r.source, info.name, info.owner, url)
    return list(out.values())


def person_card(  # noqa: PLR0913 (wszystko po nazwie)
    event: PersonEvent,
    reports: Sequence[Report],
    *,
    sources: Sources,
    urls: Mapping[int, str],
    registry: Mapping[str, SourceInfo],
    org_names: Mapping[str, str],
    universe: Sequence[str],
) -> Card | Caution:
    """Karta zdarzenia o osobie albo sygnał ostrożności. `urls[i]` to adres wiadomości
    `reports[i]` (brak adresu: wiadomość nie może być odnośnikiem karty)."""
    if not _words(event.person):
        raise ValueError("zdarzenie o osobie bez osoby: nie da się sprawdzić karty")
    assets = tuple(a for a in event.assets if a in universe)
    status = verify(registered(reports, registry), sources, about_person=True)
    if status != "confirmed":
        return Caution(event.event_id, assets, status)
    cited = cited_sources(reports, urls, sources, registry)  # `urls` po indeksach `reports`
    if len(cited) < MIN_SOURCES:
        return Caution(event.event_id, assets, "no_sources")
    org = organization_name(event.entity, event.person, org_names)
    text = CATEGORY_TEXT[event.category].format(org=org)
    return Card(event.event_id, event.category, text, tuple(cited), assets)
