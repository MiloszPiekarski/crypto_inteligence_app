"""Karta zdarzenia (E10a, „Wynik dla użytkownika: karta zdarzenia”; Fundamenty: karta
kończy się oceną z prawdopodobieństwem i warunkiem unieważnienia).

Kolejność treści: status i źródła → aktywa i waga wpływu → rozkład reakcji odpowiedników →
ile reakcji już się dokonało → ocena (scenariusz wzrostowy, spadkowy albo brak przewagi)
z warunkiem unieważnienia → ryzyko (`caution`).

**Kiedy karta pokazuje kierunek** (wszystkie warunki naraz, inaczej „brak przewagi” i sam
rozkład odpowiedników):

1. zdarzenie potwierdzone (`verify`); niepotwierdzone daje tylko ostrożność (`caution`), bez
   kierunku (roadmapa E10a, element 2);
2. model fazy reakcji dla typu zdarzenia przeszedł ocenę walk-forward (`Evaluation.
   publish_direction`: Brier lepszy od „średniego ruchu typu” i ECE ≤ 0,05; inaczej agent
   publikuje tylko rozkład, roadmapa E10a, test „Jakość prognoz reakcji”);
3. prawdopodobieństwo scenariusza co najmniej `MIN_PROBABILITY` = 60% (warunek właściciela,
   ADR-0011 pkt 2: żadna „pewność” w okolicy 50%).

Scenariusz wynika z modelu fazy reakcji: `P(kontynuacja)` ≥ 60% → kierunek szoku,
`P(kontynuacja)` ≤ 40% → odbicie (kierunek przeciwny, prawdopodobieństwo `1 − P`).
Warunek unieważnienia jest liczbą na skumulowanej nadwyżkowej stopie zwrotu (CAR) od
zdarzenia: kontynuacja wzrostu jest unieważniona, gdy CAR spadnie do 0 lub niżej (rynek
oddał cały ruch); odbicie po szoku wzrostowym, gdy CAR przekroczy ruch z okna szoku (nowe
maksimum); symetrycznie dla szoku spadkowego.

Zdarzenia o konkretnych osobach mają osobną kartę (`person_card`): `event_card` odrzuca je
błędem (`EventFacts.about_person`). Flaga „oficjalny” liczy się tylko dla źródła, które rejestr
przypisuje do podmiotu zdarzenia (`SourceInfo.official_for`); źródło spoza rejestru nie
potwierdza zdarzenia. Kierunek dopiero po oknie szoku (`EventFacts.shock_ms`), z historii
zdarzeń sprzed bieżącego, a scenariusz już unieważniony przez ruch od zdarzenia daje „brak
przewagi”. Modele językowe nie biorą udziału w ocenie (ADR-0011 pkt 5).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from goatcash.events._impl.exposure import ExposureMap
from goatcash.events._impl.memory import Distribution, priced_in
from goatcash.events._impl.person import SourceInfo, SourceRef, cited_sources, registered
from goatcash.events._impl.reaction import Evaluation, Outcome, continuation
from goatcash.events._impl.verifier import Report, Sources, Status, verify

Assessment = Literal["wzrostowy", "spadkowy", "brak_przewagi"]
MIN_PROBABILITY = 0.6


@dataclass(frozen=True, slots=True)
class EventFacts:
    """Fakty zdarzenia (z detektora, weryfikatora i ekstraktora), bez tekstu z newsów."""

    event_id: str
    kind: str
    ts_ms: int
    entities: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    assets: tuple[str, ...] = ()
    about_person: bool = False  # zdarzenie o konkretnej osobie: tylko `person_card`
    shock_ms: int = 3_600_000  # długość okna szoku (kierunek dopiero po nim)


@dataclass(frozen=True, slots=True)
class Scenario:
    assessment: Assessment
    probability: float | None  # None przy „brak przewagi”
    invalidation_car: float | None  # próg CAR unieważnienia (kierunek w `invalid_if`)
    invalid_if: Literal["below", "above"] | None


NO_EDGE = Scenario("brak_przewagi", None, None, None)


@dataclass(frozen=True, slots=True)
class EventCard:
    event_id: str
    kind: str
    status: Status
    sources: tuple[SourceRef, ...]
    exposure: tuple[tuple[str, float], ...]
    distribution: Distribution | None
    priced_in: float | None
    scenario: Scenario
    caution: bool  # niepotwierdzone zdarzenie: ostrożność Risk Governora, bez kierunku


def scenario(
    *,
    shock: float,
    p_continuation: float | None,
    evaluation: Evaluation | None,
) -> Scenario:
    """Ocena z modelu fazy reakcji (warunki 2 i 3 z nagłówku modułu)."""
    if (
        p_continuation is None
        or shock == 0
        or evaluation is None
        or not evaluation.publish_direction
    ):
        return NO_EDGE
    up = shock > 0
    if p_continuation >= MIN_PROBABILITY:
        assessment: Assessment = "wzrostowy" if up else "spadkowy"
        # kontynuacja unieważniona, gdy rynek odda cały ruch od zdarzenia
        return Scenario(assessment, p_continuation, 0.0, "below" if up else "above")
    if 1 - p_continuation >= MIN_PROBABILITY:
        assessment = "spadkowy" if up else "wzrostowy"
        # odbicie unieważnione nowym ekstremum za ruchem z okna szoku
        return Scenario(assessment, 1 - p_continuation, shock, "above" if up else "below")
    return NO_EDGE


def invalidated(sc: Scenario, realized_car: float) -> bool:
    """Scenariusz już unieważniony przez ruch od zdarzenia: kontynuacja, gdy CAR osiągnął 0
    (rynek oddał cały ruch), odbicie, gdy CAR przekroczył ruch z okna szoku."""
    if sc.invalidation_car is None or sc.invalid_if is None:
        return False
    if sc.invalidation_car == 0.0:
        return realized_car <= 0 if sc.invalid_if == "below" else realized_car >= 0
    if sc.invalid_if == "below":
        return realized_car < sc.invalidation_car
    return realized_car > sc.invalidation_car


def _official_from_registry(
    reports: Sequence[Report], registry: Mapping[str, SourceInfo], entities: Sequence[str]
) -> list[Report]:
    """Flaga „oficjalny” tylko dla źródła, które rejestr przypisuje do podmiotu zdarzenia
    (flaga z wiadomości to deklaracja, nie fakt)."""
    out: list[Report] = []
    for r in reports:
        info = registry.get(r.source)
        official = r.official and info is not None and bool(set(info.official_for) & set(entities))
        out.append(replace(r, official=official))
    return out


def event_card(  # noqa: PLR0913 (wszystko po nazwie)
    facts: EventFacts,
    *,
    reports: Sequence[Report],
    urls: Mapping[int, str],
    sources: Sources,
    registry: Mapping[str, SourceInfo],
    exposure: ExposureMap,
    dist: Distribution | None,
    realized_car: float,
    shock: float,
    now_ms: int,
    history: Sequence[Outcome],
    evaluations: Mapping[str, Evaluation],
) -> EventCard:
    """Karta zdarzenia (nie o osobie). `realized_car`: CAR od zdarzenia do `now_ms`;
    `shock`: CAR w oknie szoku (gdy okno szoku jeszcze trwa, 0: brak kierunku);
    `history`: rozstrzygnięte zdarzenia do modelu fazy reakcji; `evaluations`: ocena
    walk-forward modelu dla każdego typu zdarzenia; `registry`: rejestr źródeł (właściciel
    i domeny; niezależność liczona po właścicielu z rejestru, nie z wiadomości)."""
    if facts.about_person:
        raise ValueError("zdarzenie o osobie: karta tylko przez person_card (zasady wobec osób)")
    checked = registered(_official_from_registry(reports, registry, facts.entities), registry)
    status = verify(checked, sources)
    weights = exposure.exposure(
        entities=facts.entities, categories=facts.categories, assets=facts.assets
    )
    if now_ms < facts.ts_ms + facts.shock_ms:
        shock = 0.0  # okno szoku trwa: bez kierunku
    past = [o for o in history if o.ts_ms < facts.ts_ms]  # tylko zdarzenia sprzed bieżącego
    p = continuation(past, kind=facts.kind, shock=shock, now_ms=now_ms)
    sc = (
        scenario(
            shock=shock,
            p_continuation=None if p is None else p[0],
            evaluation=evaluations.get(facts.kind),
        )
        if status == "confirmed"
        else NO_EDGE
    )
    if invalidated(sc, realized_car):
        sc = NO_EDGE
    return EventCard(
        event_id=facts.event_id,
        kind=facts.kind,
        status=status,
        sources=tuple(cited_sources(reports, urls, sources, registry)),
        exposure=tuple(weights.items()),
        distribution=dist,
        priced_in=priced_in(realized_car, dist),
        scenario=sc,
        caution=status == "unconfirmed",
    )
