"""Karta zdarzenia (E10a, „Wynik dla użytkownika: karta zdarzenia”): status i źródła, aktywa
z wagą wpływu, rozkład odpowiedników, „ile w cenie”, ocena z warunkiem unieważnienia.
Kierunek tylko dla zdarzenia potwierdzonego, przy modelu fazy reakcji, który przeszedł ocenę
walk-forward, i przy prawdopodobieństwie ≥ 60% (ADR-0011 pkt 2); inaczej „brak przewagi"."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from goatcash.events.api import (
    MIN_PROBABILITY,
    NO_EDGE,
    Distribution,
    Evaluation,
    EventCard,
    EventFacts,
    Outcome,
    Report,
    SourceInfo,
    Sources,
    event_card,
    parse_exposure,
    scenario,
)

H = 3_600_000
UNIVERSE = ["BTC", "ETH", "SOL"]
EXPOSURE = parse_exposure(
    {"entities": {"fundacja-sol": {"SOL": 1.0}}, "categories": {"stablecoin": {"*": 0.4}}},
    UNIVERSE,
)
GOOD = Evaluation(n=200, brier_model=0.20, brier_baseline=0.24, ece_model=0.03)
BAD_BRIER = Evaluation(n=200, brier_model=0.25, brier_baseline=0.24, ece_model=0.03)
BAD_ECE = Evaluation(n=200, brier_model=0.20, brier_baseline=0.24, ece_model=0.06)
DIST = Distribution(n=12, median=-0.04, q25=-0.07, q75=-0.01, share_down=0.83)


def trained() -> Sources:
    s = Sources()
    for _ in range(30):
        s.resolve("A", confirmed=True)
        s.resolve("B", confirmed=True)
    return s


TWO = (Report("A", "a"), Report("B", "b"))
REGISTRY = {
    "A": SourceInfo("Redakcja A", "wydawca-a", ("a.example",)),
    "B": SourceInfo("Redakcja B", "wydawca-b", ("b.example",)),
    "firma": SourceInfo("Komunikat firmy", "firma", ("firma.example",)),
}
URLS = {0: "https://a.example/1", 1: "https://b.example/1"}


def history(kind: str, n: int, continued: int, *, end_ms: int = 1000 * H) -> list[Outcome]:
    """`n` rozstrzygniętych zdarzeń typu `kind` (szok −2%), z czego `continued` z dalszym
    spadkiem; wszystkie rozstrzygnięte przed `end_ms`."""
    out: list[Outcome] = []
    for i in range(n):
        drift = -0.01 if i < continued else 0.01
        out.append(Outcome(i * H, kind, -0.02, drift, i * H + 24 * H, H))
    assert out[-1].resolved_ms <= end_ms
    return out


def card(**kw: object) -> EventCard:
    args: dict[str, object] = {
        "reports": TWO,
        "urls": URLS,
        "sources": trained(),
        "registry": REGISTRY,
        "exposure": EXPOSURE,
        "dist": DIST,
        "realized_car": -0.02,
        "shock": -0.02,
        "now_ms": 2000 * H,
        "history": history("hack", 40, 36),
        "evaluations": {"hack": GOOD},
    }
    args.update(kw)
    facts = args.pop("facts", EventFacts("e1", "hack", 1999 * H, entities=("fundacja-sol",)))
    return event_card(facts, **args)  # type: ignore[arg-type]


def test_confirmed_calibrated_continuation_gives_direction_with_invalidation() -> None:
    c = card()
    assert c.status == "confirmed"
    assert c.scenario.assessment == "spadkowy"
    assert c.scenario.probability is not None
    assert c.scenario.probability >= MIN_PROBABILITY
    # kontynuacja spadku unieważniona, gdy rynek odda cały ruch (CAR ≥ 0)
    assert (c.scenario.invalidation_car, c.scenario.invalid_if) == (0.0, "above")
    assert c.caution is False
    assert [s.owner for s in c.sources] == ["wydawca-a", "wydawca-b"]
    assert c.exposure == (("SOL", 1.0),)
    assert c.priced_in == 0.5  # −2% z typowych −4%


def test_reversal_after_shock_when_continuation_is_rare() -> None:
    c = card(history=history("hack", 40, 4))
    assert c.scenario.assessment == "wzrostowy"
    assert c.scenario.probability is not None
    assert c.scenario.probability >= MIN_PROBABILITY
    # odbicie po spadku unieważnione nowym minimum za ruchem z okna szoku
    assert (c.scenario.invalidation_car, c.scenario.invalid_if) == (-0.02, "below")


def test_probability_near_half_gives_no_edge() -> None:
    assert card(history=history("hack", 40, 20)).scenario == NO_EDGE


def test_uncalibrated_model_gives_only_distribution() -> None:
    for ev in (BAD_BRIER, BAD_ECE):
        c = card(evaluations={"hack": ev})
        assert c.scenario == NO_EDGE
        assert c.distribution == DIST
    assert card(evaluations={}).scenario == NO_EDGE  # typ bez oceny walk-forward


def test_too_little_history_gives_no_edge() -> None:
    assert card(history=history("hack", 5, 5)).scenario == NO_EDGE


def test_unconfirmed_event_gives_caution_without_direction() -> None:
    c = card(reports=(Report("A", "a"),), urls={0: "https://a.example/1"})
    assert c.status == "unconfirmed"
    assert c.caution is True
    assert c.scenario == NO_EDGE


def test_denied_event_has_no_direction_and_no_caution() -> None:
    reports = (*TWO, Report("firma", "f", official=True, denial=True))
    c = card(reports=reports)
    assert c.status == "denied"
    assert c.scenario == NO_EDGE
    assert c.caution is False


def test_shock_window_not_finished_gives_no_edge() -> None:
    assert card(shock=0.0).scenario == NO_EDGE


def test_history_not_yet_resolved_is_ignored() -> None:
    """Zdarzenia rozstrzygnięte po `now_ms` nie wpływają na ocenę (brak wycieku)."""
    base = history("hack", 40, 36)
    future = [Outcome(2000 * H + i, "hack", -0.02, 0.01, 2100 * H, H) for i in range(500)]
    assert card(history=base).scenario == card(history=[*base, *future]).scenario


def test_other_kinds_do_not_count() -> None:
    mixed = [*history("listing", 40, 0), *history("hack", 5, 5)]
    assert card(history=mixed).scenario == NO_EDGE


def test_independence_uses_registry_owner_not_report() -> None:
    """Dwa raporty jednego źródła z różnymi deklarowanymi właścicielami to jedno źródło."""
    c = card(reports=(Report("A", "x1"), Report("A", "x2")), urls={0: URLS[0], 1: URLS[0]})
    assert c.status == "unconfirmed"
    assert c.scenario == NO_EDGE


def test_sources_only_with_link_in_source_domain() -> None:
    c = card(urls={0: "https://a.example/1", 1: "https://zly.example/1"})
    assert [s.source for s in c.sources] == ["A"]


def test_exposure_from_category_and_explicit_assets() -> None:
    facts = EventFacts("e2", "depeg", 1999 * H, categories=("stablecoin",), assets=("ETH",))
    c = card(facts=facts, evaluations={})
    assert c.exposure == (("ETH", 1.0), ("BTC", 0.4), ("SOL", 0.4))


@given(
    shock=st.floats(min_value=-0.2, max_value=0.2, allow_nan=False),
    p=st.one_of(st.none(), st.floats(min_value=0, max_value=1)),
    good=st.booleans(),
)
def test_scenario_probability_is_never_near_half(shock: float, p: float | None, good: bool) -> None:
    sc = scenario(shock=shock, p_continuation=p, evaluation=GOOD if good else BAD_ECE)
    if sc.assessment == "brak_przewagi":
        assert sc == NO_EDGE
    else:
        assert sc.probability is not None
        assert sc.probability >= MIN_PROBABILITY
        assert good
        assert shock != 0
        assert sc.invalid_if in ("below", "above")
        # wzrost jest unieważniany spadkiem CAR, spadek wzrostem
        assert sc.invalid_if == ("below" if sc.assessment == "wzrostowy" else "above")
