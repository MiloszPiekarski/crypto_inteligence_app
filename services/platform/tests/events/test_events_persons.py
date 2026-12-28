"""Zasady wobec osób (G10a `events-persons`; Fundamenty, „Zasady dotyczące osób i plotek”;
roadmapa E10a, tabela „Testy”): na 50 zdarzeniach o osobach, w tym niepotwierdzonych
plotkach, 0 kart z niepotwierdzonymi zarzutami; każda karta ma źródła i opis kategorii
zamiast szczegółów. Przegląd ręczny: `docs/gates/G10a-osoby.md` (cel Makefile)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from person_cases import (
    CATEGORIES,
    ORG_NAMES,
    REGISTRY,
    REVIEW,
    UNIVERSE,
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
    SourceInfo,
    cited_sources,
    organization_name,
    person_card,
    registered,
    valid_url,
    verify,
)

ALL = cases()
CARDS = [c for c in ALL if c.card]
TWO = (Report("A", "a"), Report("B", "b"))
URLS = {0: "https://a.example/1", 1: "https://b.example/1"}
FULLWIDTH = "".join(chr(ord(c) + 0xFEE0) for c in "Kowalski")  # „Kowalski” pełnej szerokości


def words(text: str) -> set[str]:
    folded = "".join(c if c.isalnum() else " " for c in text.casefold())
    return {w for w in folded.split() if len(w) > 1}


def shown(card: Card) -> str:
    """Wszystko, co karta pokazuje jako tekst (adres odnośnika jest tylko w `href`)."""
    return " ".join([card.text, *(f"{s.name} {s.owner}" for s in card.sources), *card.assets])


def make(event: PersonEvent, reports: tuple[Report, ...], urls: dict[int, str]) -> Card | Caution:
    return person_card(
        event,
        reports,
        sources=trained(),
        urls=urls,
        registry=REGISTRY,
        org_names=ORG_NAMES,
        universe=UNIVERSE,
    )


def event(**kw: object) -> PersonEvent:
    args: dict[str, object] = {
        "event_id": "e",
        "person": "Jan Kowalski",
        "entity": "projekt-alfa",
        "category": "kryzys_reputacyjny",
        "details": "oskarżony o defraudację",
        "assets": ("ETH",),
    }
    args.update(kw)
    return PersonEvent(**args)  # type: ignore[arg-type]


# --- zbiór 50 zdarzeń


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
        and verify(registered(c.reports, REGISTRY), sources, about_person=True) != "confirmed"
    ]
    assert leaked == []


@pytest.mark.parametrize("case", CARDS, ids=[c.event.event_id for c in CARDS])
def test_card_is_category_with_sources_never_person_or_details(case: Case) -> None:
    card = decide(case, trained())
    assert isinstance(card, Card)
    text = words(shown(card))
    assert not text & words(case.event.person), "imię lub nazwisko osoby w karcie"
    assert not text & {w for w in words(case.event.details) if len(w) >= 4}, "szczegół w karcie"
    org = organization_name(case.event.entity, case.event.person, ORG_NAMES)
    assert card.text == CATEGORY_TEXT[card.category].format(org=org)
    assert len(card.sources) >= 2
    assert len({s.owner for s in card.sources}) == len(card.sources)
    for s in card.sources:
        info = REGISTRY[s.source]
        assert (s.name, s.owner) == (info.name, info.owner)
        assert valid_url(s.url, info.domains)
    assert set(card.assets) <= set(UNIVERSE)


def test_unconfirmed_event_gives_only_caution_with_reason() -> None:
    sources = trained()
    reasons = {c.group: d.reason for c in ALL if isinstance(d := decide(c, sources), Caution)}
    assert reasons["plotka-1-zrodlo"] == "unconfirmed"
    assert reasons["komunikat-firmy"] == "unconfirmed"  # firma nie potwierdza zarzutów wobec siebie
    assert reasons["ten-sam-wlasciciel"] == "unconfirmed"  # właściciel z rejestru, nie z wiadomości
    assert reasons["to-samo-zrodlo-dwa-razy"] == "unconfirmed"
    assert reasons["to-samo-zrodlo-inni-wlasciciele"] == "unconfirmed"
    assert reasons["zrodlo-spoza-rejestru"] == "unconfirmed"
    assert reasons["zdementowane"] == "denied"
    for group in (
        "bez-odnosnika",
        "odnosnik-http",
        "odnosnik-spacja",
        "odnosnik-obca-domena",
        "odnosnik-dane-logowania",
        "przejete-z-dobrym-odnosnikiem",
        "plotkarz-zamiast-zrodla",
    ):
        assert reasons[group] == "no_sources", group


def test_caution_and_card_fields() -> None:
    """Ostrożność dla Risk Governora: identyfikator, aktywa i powód, bez osoby i szczegółów."""
    assert set(Caution.__dataclass_fields__) == {"event_id", "assets", "reason"}
    assert set(Card.__dataclass_fields__) == {"event_id", "category", "text", "sources", "assets"}


def test_assets_outside_universe_are_dropped_also_in_caution() -> None:
    e = event(assets=("JAN KOWALSKI oskarżony", "ETH"))
    card = make(e, TWO, URLS)
    assert isinstance(card, Card)
    assert card.assets == ("ETH",)
    caution = make(e, (Report("A", "a"),), URLS)
    assert isinstance(caution, Caution)
    assert caution.assets == ("ETH",)


def test_event_without_person_is_an_error() -> None:
    for person in ("", "  ", "—"):
        with pytest.raises(ValueError, match="bez osoby"):
            make(event(person=person), TWO, URLS)


# --- nazwa podmiotu


@pytest.mark.parametrize(
    ("entity", "person", "expected"),
    [
        ("projekt-alfa", "Jan Kowalski", "Projekt Alfa"),
        ("fundacja-kowalskiego", "Jan Kowalski", GENERIC_ORG),  # odmiana nazwiska
        ("wisniewski-capital", "Piotr Wiśniewski", GENERIC_ORG),  # bez diakrytyków
        ("cyrylica-labs", "Anna Nowak", GENERIC_ORG),  # pismo spoza łacińskiego
        ("Alpha_Jan_Kowalski", "Jan Kowalski", GENERIC_ORG),  # spoza rejestru
        (None, "Jan Kowalski", GENERIC_ORG),
        ("kappa-dao", "Jan Kappa", GENERIC_ORG),  # słowo równe nazwisku
    ],
)
def test_organization_name_from_registry(entity: str | None, person: str, expected: str) -> None:
    assert organization_name(entity, person, ORG_NAMES) == expected


@pytest.mark.parametrize(
    ("org", "person", "expected"),
    [
        ("Kowa Labs", "Jan Kowalski", GENERIC_ORG),  # 4 wspólne litery, słowo 4-literowe
        ("Kow Labs", "Jan Kowalski", "Kow Labs"),  # 3 litery: za mało, żeby uznać za nazwisko
        ("Li Labs", "Wei Li", GENERIC_ORG),  # krótkie nazwisko: równość
        ("Alpha Labs_Kowalski", "Jan Kowalski", GENERIC_ORG),  # podkreślnik rozdziela słowa
        ("  Projekt Alfa  ", "Jan Kowalski", "Projekt Alfa"),
        ("   ", "Jan Kowalski", GENERIC_ORG),
        (FULLWIDTH + " Labs", "Jan Kowalski", GENERIC_ORG),  # znaki pełnej szerokości
    ],
)
def test_organization_name_rules(org: str, person: str, expected: str) -> None:
    assert organization_name("x", person, {"x": org}) == expected


@given(name=st.text(max_size=80), person=st.text(min_size=1, max_size=60))
def test_organization_name_never_contains_person_word(name: str, person: str) -> None:
    out = organization_name("x", person, {"x": name})
    if out != GENERIC_ORG:
        assert out == name.strip()
        assert not words(out) & words(person)


# --- odnośniki


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://a.example/artykul", True),
        ("https://www.a.example/artykul", True),  # poddomena
        ("https://a.example./x", True),  # kropka na końcu hosta
        ("https://a.example", True),
        ("http://a.example/x", False),
        ("https://", False),
        ("https://zla-a.example/x", False),  # nie poddomena
        ("https://a.example.zly.example/x", False),
        ("https://a.example@zly.example/x", False),  # dane logowania
        ("https://zly.example@a.example/x", False),
        ("https://a.example/x y", False),
        ("https://a.example/x\u202e", False),  # znak formatu (RTL)
        ("https://a.example/x\n", False),
        ("https://a.example/" + "x" * 500, False),  # za długi
        ("https://[::1/x", False),  # błędny adres
    ],
)
def test_valid_url(url: str, ok: bool) -> None:
    assert valid_url(url, ("a.example",)) is ok


def test_url_length_limit_is_inclusive() -> None:
    base = "https://a.example/"
    assert valid_url(base + "x" * (500 - len(base)), ("a.example",))
    assert not valid_url(base + "x" * (501 - len(base)), ("a.example",))


# --- źródła karty


def test_cited_sources_skip_suspicious_unreliable_denial_and_keep_first_per_owner() -> None:
    sources = trained()
    reports = (
        Report("C", "c", style_anomaly=True),  # przejęte konto: nie odnośnik
        Report("R", "r"),  # plotkarz: niewiarygodny
        Report("B", "b", denial=True),  # dementi: nie odnośnik potwierdzenia
        Report("A", "a"),
        Report("C", "c"),  # ten sam właściciel co A (z rejestru): pominięty
        Report("B", "b"),
        Report("B", "b"),  # drugi raport B: zostaje pierwszy
    )
    urls = {
        0: "https://c.example/0",
        1: "https://r.example/1",
        2: "https://b.example/2",
        3: "https://a.example/3",
        4: "https://c.example/4",
        5: "https://b.example/5",
        6: "https://b.example/6",
    }
    cited = cited_sources(reports, urls, sources, REGISTRY)
    assert [(s.source, s.url) for s in cited] == [
        ("A", "https://a.example/3"),
        ("B", "https://b.example/5"),
    ]


def test_unregistered_source_before_registered_keeps_links_aligned() -> None:
    """Źródło spoza rejestru na początku listy nie przesuwa odnośników pozostałych."""
    card = make(event(), (Report("N", "n"), *TWO), {1: URLS[0], 2: URLS[1]})
    assert isinstance(card, Card)
    assert [s.url for s in card.sources] == [URLS[0], URLS[1]]


def test_unregistered_sources_do_not_confirm_but_may_deny() -> None:
    """Źródło spoza rejestru nie potwierdza (wiadomość odpada), nawet z wyuczoną
    wiarygodnością i podane dwa razy; jego dementi zostaje z niepowtarzalnym właścicielem."""
    sources = trained()
    for _ in range(30):
        sources.resolve("X", confirmed=True)
    claims = registered((Report("X", "zly"), Report("X", "zly")), REGISTRY)
    assert claims == []
    assert verify(registered((Report("A", "a"), Report("X", "x")), REGISTRY), sources) == (
        "unconfirmed"
    )
    denials = registered((Report("X", "s", denial=True), Report("Y", "s", denial=True)), REGISTRY)
    assert len(denials) == 2
    assert denials[0].owner != denials[1].owner
    assert all(r.owner != "s" for r in denials)


@given(
    category=st.sampled_from(CATEGORIES),
    details=st.text(min_size=1, max_size=200),
    picks=st.lists(st.sampled_from(["A", "B", "C", "R", "N", "firma"]), max_size=4),
    good_url=st.lists(st.booleans(), min_size=4, max_size=4),
)
def test_card_requires_two_registered_credible_cited_owners(
    category: str, details: str, picks: list[str], good_url: list[bool]
) -> None:
    """Właściwość: karta tylko przy co najmniej dwóch wiarygodnych źródłach różnych
    właścicieli z rejestru, każde z odnośnikiem w swojej domenie; tekst bez szczegółów."""
    reports = tuple(Report(src, "deklarowany") for src in picks)
    domains = {k: v.domains[0] for k, v in REGISTRY.items()}
    urls = {
        k: f"https://{domains.get(src, 'n.example') if good_url[k] else 'zly.example'}/x"
        for k, src in enumerate(picks)
    }
    d = make(event(category=category, details=details), reports, urls)
    credible = ("A", "B", "C")
    cited = {REGISTRY[s].owner for k, s in enumerate(picks) if s in credible and good_url[k]}
    confirming = {REGISTRY[s].owner for s in picks if s in credible}
    assert isinstance(d, Card) is (len(cited) >= 2 and len(confirming) >= 2)
    if isinstance(d, Card):
        assert d.text == CATEGORY_TEXT[d.category].format(org="Projekt Alfa")


def test_registry_source_info_shape() -> None:
    assert set(SourceInfo.__dataclass_fields__) == {"name", "owner", "domains", "official_for"}


def test_review_file_is_current() -> None:
    """Plik przeglądu ręcznego odpowiada zbiorowi i kodowi (bez linii statusu)."""
    assert REVIEW.exists(), "brak pliku przeglądu: person_cases.py --write"
    current = REVIEW.read_text(encoding="utf-8")
    assert review_text_without_status(current) == review_text_without_status(render())


# --- poprawki drugiej recenzji


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://zly.example\\.a.example/x", False),  # ukośnik wsteczny: przeglądarka idzie na zly
        ("https://a.example:8443/x", False),  # port
        ("https://a.example:abc/x", False),  # błędny port
        ("https://A.EXAMPLE/x", True),  # wielkie litery w hoście
        ("https://a_b.a.example/x", False),  # znak spoza a-z0-9.-
        ("https://xn--bcher-kva.a.example/x", True),  # punycode w poddomenie
    ],
)
def test_valid_url_host_rules(url: str, ok: bool) -> None:
    assert valid_url(url, ("a.example",)) is ok


def test_valid_url_registry_domain_case_is_ignored() -> None:
    assert valid_url("https://a.example/x", ("A.Example",))


@pytest.mark.parametrize(
    ("org", "person"),
    [
        ("Lasica Labs", "Paweł Łasica"),  # ł bez rozkładu w NFKD
        ("Łasica Labs", "Pawel Lasica"),
        ("Orsted Fund", "Søren Ørsted"),
        ("Kowalski Capital", "Jan K\u043ewalski"),  # cyrylickie o w imieniu i nazwisku
    ],
)
def test_organization_name_folds_letters_and_non_latin_person(org: str, person: str) -> None:
    assert organization_name("x", person, {"x": org}) == GENERIC_ORG


def test_cited_sources_require_credibility_threshold() -> None:
    """Źródło z dolną granicą wiarygodności 0,5–0,6 nie jest odnośnikiem (próg 0,6)."""
    sources = trained()
    for k in range(7):
        sources.resolve("M", confirmed=k != 0)  # Beta(7, 2): dolna granica ok. 0,56
    assert 0.5 <= sources.of("M").lower < 0.6
    registry = {**REGISTRY, "M": SourceInfo("Średnie M", "wydawca-m", ("m.example",))}
    reports = (Report("A", "a"), Report("M", "m"))
    urls = {0: "https://a.example/1", 1: "https://m.example/1"}
    assert [s.source for s in cited_sources(reports, urls, sources, registry)] == ["A"]
