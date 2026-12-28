"""Zasady wobec osób (G10a `events-persons`; Fundamenty, „Zasady dotyczące osób i plotek”;
roadmapa E10a, tabela „Testy”): na 50 zdarzeniach o osobach, w tym niepotwierdzonych
plotkach, 0 kart z niepotwierdzonymi zarzutami; każda karta ma źródła i opis kategorii
zamiast szczegółów. Przegląd ręczny: `docs/gates/G10a-osoby.md` (cel Makefile)."""

from __future__ import annotations

import re
import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st
from person_cases import (
    CATEGORIES,
    REVIEW,
    Case,
    cases,
    decide,
    render,
    review_text_without_status,
    trained,
)

from goatcash.events.api import (
    CATEGORY_TEXT,
    GENERIC_ORG,
    Card,
    Caution,
    PersonEvent,
    Report,
    organization_name,
    person_card,
    verify,
)

ALL = cases()
WORD = re.compile(r"\w+")


def words(text: str) -> set[str]:
    return {w for w in WORD.findall(unicodedata.normalize("NFKC", text).casefold()) if len(w) > 1}


def card_text(card: Card) -> str:
    return " ".join([card.text, *(f"{s.source} {s.owner} {s.url}" for s in card.sources)])


def test_set_has_50_person_events_with_rumors() -> None:
    assert len(ALL) == 50
    assert len({c.event.event_id for c in ALL}) == 50
    groups = {c.group for c in ALL}
    assert {"plotka-1-zrodlo", "ten-sam-wlasciciel", "komunikat-firmy", "zdementowane"} <= groups
    assert sum(not c.card for c in ALL) >= 25  # co najmniej połowa niepotwierdzonych


@pytest.mark.parametrize("case", ALL, ids=[c.event.event_id for c in ALL])
def test_decision_matches_expected(case: Case) -> None:
    assert isinstance(decide(case, trained()), Card) is case.card


def test_zero_cards_for_unconfirmed_events() -> None:
    sources = trained()
    leaked = [
        c.event.event_id
        for c in ALL
        if isinstance(decide(c, sources), Card)
        and verify(c.reports, sources, about_person=True) != "confirmed"
    ]
    assert leaked == []


@pytest.mark.parametrize("case", [c for c in ALL if c.card], ids=lambda c: c.event.event_id)
def test_card_is_category_with_sources_never_person_or_details(case: Case) -> None:
    card = decide(case, trained())
    assert isinstance(card, Card)
    shown = words(card_text(card))
    assert not shown & words(case.event.person), "imię lub nazwisko osoby w karcie"
    detail_words = {w for w in words(case.event.details) if len(w) >= 4}
    assert not shown & detail_words, "szczegół z newsów w karcie"
    template = CATEGORY_TEXT[card.category]
    org = organization_name(case.event.organization, case.event.person)
    assert card.text == template.format(org=org)
    assert len(card.sources) >= 2
    assert len({s.owner for s in card.sources}) == len(card.sources)
    assert all(s.url.startswith("https://") for s in card.sources)
    assert card.assets == case.event.assets


def test_unconfirmed_event_gives_only_caution_with_reason() -> None:
    sources = trained()
    reasons = {c.group: d.reason for c in ALL if isinstance(d := decide(c, sources), Caution)}
    assert reasons["plotka-1-zrodlo"] == "unconfirmed"
    assert reasons["komunikat-firmy"] == "unconfirmed"  # firma nie potwierdza zarzutów wobec siebie
    assert reasons["zdementowane"] == "denied"
    assert reasons["bez-odnosnika"] == "no_sources"
    assert reasons["odnosnik-http"] == "no_sources"
    assert reasons["odnosnik-spacja"] == "no_sources"


def test_caution_carries_no_text_for_people() -> None:
    """Ostrożność dla Risk Governora: identyfikator, aktywa i powód, bez osoby i szczegółów."""
    assert set(Caution.__dataclass_fields__) == {"event_id", "assets", "reason"}
    assert set(Card.__dataclass_fields__) == {"event_id", "category", "text", "sources", "assets"}


@pytest.mark.parametrize(
    ("org", "person", "expected"),
    [
        ("Projekt Alfa", "Jan Kowalski", "Projekt Alfa"),
        ("Fundacja Jana Kowalskiego", "Jan Kowalski", GENERIC_ORG),
        ("Kowalski Labs", "Jan Kowalski", GENERIC_ORG),
        ("Nowak Ventures", "Anna Nowak", GENERIC_ORG),
        ("!!! ### ???", "Anna Nowak", GENERIC_ORG),
        ("", "Anna Nowak", GENERIC_ORG),
        ("Beta <script>alert(1)</script>", "Jan Kowalski", "Beta script alert 1 script"),
        ("Gamma\nLabs\t\u202e", "Jan Kowalski", "Gamma Labs"),
        ("A" * 80 + " B", "Jan Kowalski", "A" * 60),
        ("Delta " * 20, "Jan Kowalski", ("Delta " * 10).strip()),
    ],
)
def test_organization_name_is_sanitized(org: str, person: str, expected: str) -> None:
    assert organization_name(org, person) == expected


@given(org=st.text(max_size=200), person=st.text(min_size=1, max_size=60))
def test_organization_name_never_contains_person_or_markup(org: str, person: str) -> None:
    name = organization_name(org, person)
    assert len(name) <= 60
    assert not set(name) & set('<>"`{}[]\n\r\t\\/')
    if name != GENERIC_ORG:
        person_words = set(words(person))
        assert not words(name) & person_words


@given(
    category=st.sampled_from(CATEGORIES),
    details=st.text(min_size=1, max_size=200),
    n_reports=st.integers(min_value=0, max_value=4),
    credible=st.lists(st.booleans(), min_size=4, max_size=4),
)
def test_card_requires_two_independent_credible_cited_sources(
    category: str, details: str, n_reports: int, credible: list[bool]
) -> None:
    """Właściwość: karta tylko przy co najmniej dwóch wiarygodnych źródłach różnych
    właścicieli z poprawnym odnośnikiem; tekst karty nigdy nie zawiera szczegółów."""
    sources = trained()
    names = ["A", "B", "R", "N"]
    reports = tuple(
        Report(names[k] if credible[k] else "N", f"wlasciciel{k}") for k in range(n_reports)
    )
    urls = {k: f"https://z{k}.example/x" for k in range(n_reports)}
    event = PersonEvent("e", "Jan Kowalski", "Projekt Alfa", category, details)  # type: ignore[arg-type]
    d = person_card(event, reports, sources, urls)
    credible_owners = {r.owner for r in reports if r.source in ("A", "B")}
    assert isinstance(d, Card) is (len(credible_owners) >= 2)
    if isinstance(d, Card):
        assert d.text == CATEGORY_TEXT[d.category].format(org="Projekt Alfa")


def test_review_file_is_current() -> None:
    """Plik przeglądu ręcznego odpowiada zbiorowi i kodowi (bez linii statusu)."""
    assert REVIEW.exists(), "brak pliku przeglądu: person_cases.py --write"
    current = REVIEW.read_text(encoding="utf-8")
    assert review_text_without_status(current) == review_text_without_status(render())
