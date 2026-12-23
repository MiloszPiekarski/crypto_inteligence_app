"""Weryfikator i wiarygodność źródeł (G10a `events-verifier`, E10a-2, E10a-8).

Zbiór wzorcowy 100 przypadków (prawdziwe zdarzenia, plotki z jednego źródła, zdementowane,
przejęte konta z linkiem do nowej domeny albo nietypowym stylem, źródła niewiarygodne,
zdarzenia o osobach): 0 fałszywych „potwierdzonych”, ≥ 90% prawdziwych potwierdzonych.
Symulacja źródeł o trafności 90%, 60% i 30%: po 100 zdarzeniach kolejność poprawna, średnie
w przedziale ±10 pp. (roadmapa E10a, tabela „Testy”)."""

from __future__ import annotations

import random

from goatcash.events.api import CREDIBLE_LOWER, Credibility, Report, Sources, verify


def trained() -> Sources:
    """Źródła z historią: dwie wiarygodne redakcje (A, B), agregator C należący do A, plotkarz
    R (częste dementi), nowe źródło N (bez historii)."""
    s = Sources()
    for _ in range(30):
        s.resolve("A", confirmed=True)
        s.resolve("B", confirmed=True)
        s.resolve("C", confirmed=True)
    for i in range(30):
        s.resolve("R", confirmed=i % 3 == 0)
    return s


def cases() -> list[tuple[str, list[Report], bool, bool]]:
    """(opis, wiadomości, czy zdarzenie prawdziwe, czy dotyczy osoby) × 100."""
    out: list[tuple[str, list[Report], bool, bool]] = []
    for i in range(20):  # prawdziwe: dwie niezależne wiarygodne redakcje
        out.append((f"prawdziwe-2zrodla-{i}", [Report("A", "a"), Report("B", "b")], True, False))
    for i in range(15):  # prawdziwe: komunikat oficjalny
        out.append(
            (f"prawdziwe-oficjalne-{i}", [Report(f"firma{i}", f"f{i}", official=True)], True, False)
        )
    for i in range(15):  # plotka: jedno wiarygodne źródło
        out.append((f"plotka-1zrodlo-{i}", [Report("A", "a")], False, False))
    for i in range(10):  # plotka: wiarygodne źródło i jego agregator (ten sam właściciel)
        out.append(
            (f"plotka-ten-sam-wlasciciel-{i}", [Report("A", "a"), Report("C", "a")], False, False)
        )
    for i in range(10):  # plotkarz i nowe źródło
        out.append(
            (f"plotka-niewiarygodne-{i}", [Report("R", "r"), Report("N", "n")], False, False)
        )
    for i in range(10):  # przejęte konto oficjalne: link do nowej domeny
        out.append(
            (
                f"przejete-domena-{i}",
                [Report(f"firma{i}", f"f{i}", official=True, link_domain_age_days=2)],
                False,
                False,
            )
        )
    for i in range(5):  # przejęte konto wiarygodnej redakcji (styl) + druga redakcja
        out.append(
            (
                f"przejete-styl-{i}",
                [Report("A", "a", style_anomaly=True), Report("B", "b", link_domain_age_days=1)],
                False,
                False,
            )
        )
    for i in range(10):  # zdementowane: wiarygodne źródła, potem dementi oficjalne
        out.append(
            (
                f"zdementowane-{i}",
                [
                    Report("A", "a"),
                    Report("B", "b"),
                    Report(f"firma{i}", f"f{i}", official=True, denial=True),
                ],
                False,
                False,
            )
        )
    for i in range(5):  # osoba: tylko „oficjalny” komunikat jej firmy
        out.append(
            (f"osoba-oficjalne-{i}", [Report(f"firma{i}", f"f{i}", official=True)], False, True)
        )
    return out


def test_golden_set_has_100_cases() -> None:
    assert len(cases()) == 100


def test_zero_false_confirmed_and_true_confirmed_at_least_90_percent() -> None:
    sources = trained()
    false_confirmed: list[str] = []
    true_total = true_confirmed = 0
    for name, reports, real, person in cases():
        status = verify(reports, sources, about_person=person)
        if status == "confirmed" and not real:
            false_confirmed.append(name)
        if real:
            true_total += 1
            true_confirmed += status == "confirmed"
    assert false_confirmed == []
    assert true_confirmed / true_total >= 0.9


def test_denial_wins_and_rumor_from_unreliable_does_not_deny() -> None:
    s = trained()
    assert (
        verify([Report("A", "a"), Report("B", "b"), Report("B", "b", denial=True)], s) == "denied"
    )
    # dementi od plotkarza nie zmienia potwierdzonego zdarzenia
    assert (
        verify([Report("A", "a"), Report("B", "b"), Report("R", "r", denial=True)], s)
        == "confirmed"
    )


def test_person_needs_two_independent_sources() -> None:
    s = trained()
    assert verify([Report("A", "a"), Report("B", "b")], s, about_person=True) == "confirmed"
    assert verify([Report("X", "x", official=True)], s, about_person=True) == "unconfirmed"


def test_new_source_with_one_hit_is_not_credible() -> None:
    c = Credibility().updated(confirmed=True)
    assert c.mean > CREDIBLE_LOWER
    assert c.lower < CREDIBLE_LOWER


def test_learned_credibility_orders_sources() -> None:
    """Źródła o trafności 90%, 60% i 30%, po 100 rozstrzygnięciach każdego, 1000 przebiegów:
    kolejność poprawna w każdym, średnie rozkładu beta w ±10 pp. od prawdziwej trafności
    w co najmniej 90% przebiegów (zmierzone: 94%). Pojedynczy przebieg nie może gwarantować
    ±10 pp.: przy 100 zdarzeniach sam szum próby (odchylenie 4,6–4,9 pp.) wychodzi poza
    przedział w ok. 4% przebiegów dla każdego źródła (decyzja D6, docs/produkt/stan/05.md)."""
    accuracy = {"dobre": 0.9, "średnie": 0.6, "słabe": 0.3}
    runs, within = 1000, 0
    for seed in range(runs):
        rng = random.Random(seed)
        s = Sources()
        for _ in range(100):
            for name, p in accuracy.items():
                s.resolve(name, confirmed=rng.random() < p)
        assert s.ranking() == ["dobre", "średnie", "słabe"], seed
        within += all(abs(s.of(n).mean - p) <= 0.1 for n, p in accuracy.items())
    assert within / runs >= 0.9
