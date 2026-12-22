"""Jakość oceny: AUC, ECE, kalibracja Platta i raport z regułą twórcy obok
(G18: „lepiej niż sama reguła twórcy; ECE ≤ 0,1”), niezależne przypadki = twórcy."""

from __future__ import annotations

import itertools
import math
import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from goatcash.onchain._impl.calibration import Case, auc, ece, fit_platt, quality_report


@given(st.lists(st.tuples(st.integers(0, 5), st.integers(0, 1)), min_size=2, max_size=30))
def test_auc_matches_pairwise_definition(rows: list[tuple[int, int]]) -> None:
    labels = [y for _, y in rows]
    if len(set(labels)) < 2:
        return
    pos = [s for s, y in rows if y]
    neg = [s for s, y in rows if not y]
    brute = sum(
        1.0 if p > n else 0.5 if p == n else 0.0 for p, n in itertools.product(pos, neg)
    ) / (len(pos) * len(neg))
    assert auc([float(s) for s, _ in rows], labels) == pytest.approx(brute)


def test_auc_needs_both_classes() -> None:
    with pytest.raises(ValueError, match="obu klas"):
        auc([1.0, 2.0], [1, 1])


def test_ece_reference() -> None:
    assert ece([0.0, 1.0], [0, 1]) == 0
    assert ece([0.9] * 10, [1] * 5 + [0] * 5) == pytest.approx(0.4)


def test_platt_recovers_logistic_parameters() -> None:
    rng = random.Random(3)
    scores = [rng.uniform(0, 100) for _ in range(20000)]
    labels = [int(rng.random() < 1 / (1 + math.exp(-(4 * s / 100 - 2)))) for s in scores]
    p = fit_platt(scores, labels)
    assert p.a == pytest.approx(4, abs=0.25)
    assert p.b == pytest.approx(-2, abs=0.15)


def dataset(informative: bool, n: int = 800, seed: int = 1) -> list[Case]:
    rng = random.Random(seed)
    out: list[Case] = []
    for i in range(n):
        creator = f"c{i // 2}"  # po dwa tokeny na twórcę
        risk = rng.random()
        label = int(rng.random() < 0.15 + 0.7 * risk)
        score = 100 * risk if informative else rng.uniform(0, 100)
        rule = int(rng.random() < (0.3 + 0.4 * label if not informative else 0.5))
        out.append(Case(f"m{i}", creator, i, score, rule, label))
    return out


def test_report_passes_when_score_is_informative() -> None:
    r = quality_report(dataset(True), bootstrap=200)
    assert r.passes, r.reasons
    assert r.independent_cases == 400
    assert r.cases == 800
    assert r.auc_score > r.auc_creator_rule
    assert r.auc_diff_ci90[0] > 0
    assert r.ece_test <= 0.1


def test_report_fails_when_only_creator_rule_works() -> None:
    r = quality_report(dataset(False), bootstrap=200)
    assert not r.passes
    assert any("reguła twórcy" in x for x in r.reasons)


def test_report_flags_too_few_cases() -> None:
    r = quality_report(dataset(True, n=200), bootstrap=50)
    assert any("za mało" in x for x in r.reasons)
