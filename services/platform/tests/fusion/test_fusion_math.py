"""Matematyka fuzji zgodna z ręcznym przeliczeniem do 1e-9 (G9p, check `fusion-math`).

Wzorce liczone niezależnie od kodu modułu:
- rdzeń σ(Σ w logit p) przy całkowitych wagach = O / (1 + O), O = Π (p / (1 − p))^w, w ułamkach
  dokładnych (`Fraction`); przy wagach niecałkowitych w `Decimal` (50 cyfr, własne ln i exp);
- dopasowanie wag = scikit-learn `LogisticRegression` bez wyrazu wolnego i kary (gdy optimum
  jest dodatnie) oraz warunki KKT przy ograniczeniu w ≥ 0;
- kalibracja = `IsotonicRegression` ze scikit-learn;
- niezgoda: rozrzut = `statistics.pstdev`, JS dla dwóch agentów = kwadrat odległości
  Jensena-Shannona ze `scipy.spatial.distance.jensenshannon` (podstawa 2), dla więcej agentów
  wzór w `Decimal`;
- mediana ważona: definicja liczona pętlą na ułamkach; korekta conformal: statystyka pozycyjna
  liczona pętlą jak w E8.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterator
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.spatial.distance import jensenshannon  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from sklearn.isotonic import IsotonicRegression  # pyright: ignore[reportMissingTypeStubs]
from sklearn.linear_model import LogisticRegression  # pyright: ignore[reportMissingTypeStubs]

from goatcash.fusion.api import (
    W_MAX,
    FusionModel,
    apply_offsets,
    binary_entropy,
    disagreement,
    fit_calibration,
    fit_pool,
    logit,
    mean_log_loss,
    median_quantiles,
    pool,
    weighted_median,
)

TOL = 1e-9


@pytest.fixture(autouse=True, scope="module")
def precise_decimal() -> Iterator[None]:
    """Wzorce w Decimal z 50 cyframi tylko w tym module (globalny kontekst Decimal zmieniał
    wynik testu reguł DQ z `marketdata` w tym samym procesie)."""
    with localcontext(prec=50):
        yield


def exact_pool(ps: dict[str, Fraction], weights: dict[str, int]) -> Fraction:
    odds = Fraction(1)
    for a, w in weights.items():
        if a in ps:
            odds *= (ps[a] / (1 - ps[a])) ** w
    return odds / (1 + odds)


CASES: list[tuple[dict[str, Fraction], dict[str, int]]] = [
    ({"a": Fraction(7, 10), "b": Fraction(2, 5)}, {"a": 1, "b": 2}),  # 28/55
    ({"a": Fraction(1, 2)}, {"a": 3}),  # 1/2
    ({"a": Fraction(9, 10), "b": Fraction(1, 10)}, {"a": 1, "b": 1}),  # znoszą się: 1/2
    ({"a": Fraction(3, 5), "b": Fraction(11, 20), "c": Fraction(13, 20)}, {"a": 2, "b": 0, "c": 1}),
    ({"a": Fraction(1, 5)}, {"a": 1, "b": 4}),  # b bez dowodu: bez składnika
    ({}, {"a": 2}),  # nikt nie ma dowodu: 1/2
    ({"a": Fraction(99, 100), "b": Fraction(3, 100)}, {"a": 2, "b": 1}),
]


@pytest.mark.parametrize(("ps", "weights"), CASES)
def test_pool_matches_exact_fraction(ps: dict[str, Fraction], weights: dict[str, int]) -> None:
    got = pool({a: float(p) for a, p in ps.items()}, {a: float(w) for a, w in weights.items()})
    assert abs(got - float(exact_pool(ps, weights))) < TOL


def test_pool_hand_value_28_over_55() -> None:
    # logit 0,7 + 2·logit 0,4 = ln(7/3 · 4/9) = ln(28/27) → σ = 28/55
    assert abs(pool({"a": 0.7, "b": 0.4}, {"a": 1.0, "b": 2.0}) - 28 / 55) < TOL


def dec_ln(x: Decimal) -> Decimal:
    return x.ln()


def dec_pool(ps: dict[str, float], weights: dict[str, float]) -> Decimal:
    z = Decimal(0)
    for a, w in weights.items():
        if a in ps:
            p = Decimal(ps[a])
            z += Decimal(w) * dec_ln(p / (1 - p))
    return 1 / (1 + (-z).exp())


@settings(max_examples=300, deadline=None)
@given(
    ps=st.dictionaries(
        st.sampled_from(["a", "b", "c", "d"]), st.floats(0.01, 0.99), min_size=0, max_size=4
    ),
    weights=st.dictionaries(
        st.sampled_from(["a", "b", "c", "d"]), st.floats(0.0, W_MAX), min_size=0, max_size=4
    ),
)
def test_pool_matches_decimal_reference(ps: dict[str, float], weights: dict[str, float]) -> None:
    assert abs(pool(ps, weights) - float(dec_pool(ps, weights))) < TOL


def test_logit_clipped_at_edges() -> None:
    """p obcięte do [1e-6, 1 − 1e-6]: logit(0) = ln(1e-6 / (1 − 1e-6)); wartości wewnątrz
    przedziału (np. 1e-4) nie są obcinane."""
    assert abs(logit(0.0) - math.log(1e-6 / (1 - 1e-6))) < TOL
    assert abs(logit(1.0) + math.log(1e-6 / (1 - 1e-6))) < TOL
    assert abs(logit(1e-4) - math.log(1e-4 / (1 - 1e-4))) < TOL
    assert abs(logit(0.25) - math.log(1 / 3)) < TOL


def _data(seed: int, true_w: tuple[float, ...], n: int = 4000) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    z = rng.normal(0.0, 1.0, (n, len(true_w)))
    p = 1.0 / (1.0 + np.exp(-(z @ np.asarray(true_w))))
    y = (rng.random(n) < p).astype(np.int8)
    return z, y


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_fit_matches_sklearn_without_intercept(seed: int) -> None:
    z, y = _data(seed, (0.8, 0.3, 1.2))
    w = fit_pool(z, y)
    ref = LogisticRegression(fit_intercept=False, C=np.inf, tol=1e-12, max_iter=10_000)
    ref.fit(z, y)  # pyright: ignore[reportUnknownMemberType]
    expected = np.asarray(ref.coef_, dtype=np.float64)[0]  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    assert np.all(expected > 0)
    assert np.max(np.abs(np.asarray(w) - expected)) < 1e-5
    assert mean_log_loss(z, y, w) <= mean_log_loss(z, y, expected) + 1e-12


def test_fit_respects_non_negativity_kkt() -> None:
    """Agent z ujemną zależnością dostaje wagę 0; KKT: gradient ≥ 0 przy w = 0, ≈ 0 przy w > 0."""
    z, y = _data(5, (0.9, -0.7))
    w = np.asarray(fit_pool(z, y))
    assert w[1] == 0.0
    assert 0 < w[0] < W_MAX
    s = 2.0 * y - 1.0
    t = s * (z @ w)
    grad = -(z.T @ (s / (1.0 + np.exp(t)))) / z.shape[0]
    assert abs(grad[0]) < 1e-6
    assert grad[1] >= -1e-9
    # bez ograniczenia (sklearn) waga byłaby ujemna
    ref = LogisticRegression(fit_intercept=False, C=np.inf, tol=1e-12, max_iter=10_000)
    ref.fit(z, y)  # pyright: ignore[reportUnknownMemberType]
    assert np.asarray(ref.coef_)[0][1] < 0  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]


def test_mean_log_loss_matches_decimal() -> None:
    z = np.array([[0.3, -1.0], [2.0, 0.5], [-0.4, 0.1]])
    y = np.array([1, 0, 1], dtype=np.int8)
    w = (0.7, 1.3)
    total = Decimal(0)
    for zi, yi in zip(z, y, strict=True):
        m = Decimal(float(zi[0])) * Decimal(w[0]) + Decimal(float(zi[1])) * Decimal(w[1])
        p = 1 / (1 + (-m).exp())
        total += -(p.ln() if yi == 1 else (1 - p).ln())
    assert abs(mean_log_loss(z, y, w) - float(total / 3)) < TOL


def test_calibration_matches_sklearn_isotonic_and_clip() -> None:
    rng = np.random.default_rng(3)
    core = rng.random(500)
    y = (rng.random(500) < core).astype(np.int8)
    x, yy = fit_calibration(list(core), list(y))
    model = FusionModel({}, x, yy)
    ref = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
    ref.fit(core, y.astype(np.float64))  # pyright: ignore[reportUnknownMemberType]
    probe = np.linspace(-0.1, 1.1, 301)
    raw: np.ndarray[Any, np.dtype[np.float64]] = np.asarray(ref.predict(probe), dtype=np.float64)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    expected = np.clip(raw, 0.01, 0.99)
    got = np.array([model.calibrate(float(v)) for v in probe])
    assert np.max(np.abs(got - expected)) < TOL


def test_calibration_of_constant_core_is_frequency() -> None:
    """Bez agentów z wagą rdzeń = 0,5 zawsze, kalibracja = częstość wzrostów fragmentu."""
    y = [1, 0, 0, 1, 0]
    x, yy = fit_calibration([0.5] * len(y), y)
    assert abs(FusionModel({}, x, yy).predict({"a": 0.9}) - 0.4) < TOL


def test_disagreement_hand_values() -> None:
    d = disagreement([0.2, 0.8])
    assert d is not None
    assert abs(d.spread - 0.3) < TOL
    # H(0,5) − H(0,2) = 1 − 0,7219280948873623
    h02 = -(0.2 * math.log2(0.2) + 0.8 * math.log2(0.8))
    assert abs(d.js - (1 - h02)) < TOL
    same = disagreement([0.6, 0.6, 0.6])
    assert same is not None
    assert abs(same.js) < TOL
    assert same.spread == 0.0
    assert disagreement([0.7]) is None
    assert disagreement([]) is None
    assert binary_entropy(0.0) == 0.0
    assert binary_entropy(1.0) == 0.0


@settings(max_examples=200, deadline=None)
@given(st.floats(0.001, 0.999), st.floats(0.001, 0.999))
def test_js_two_agents_matches_scipy(p: float, q: float) -> None:
    d = disagreement([p, q])
    assert d is not None
    ref = float(jensenshannon([p, 1 - p], [q, 1 - q], base=2)) ** 2  # pyright: ignore[reportUnknownArgumentType]
    assert abs(d.js - ref) < TOL
    assert abs(d.spread - statistics.pstdev([p, q])) < TOL


def dec_h(p: float) -> Decimal:
    x = Decimal(p)
    out = Decimal(0)
    for v in (x, 1 - x):
        if v > 0:
            out -= v * v.ln() / Decimal(2).ln()
    return out


@settings(max_examples=200, deadline=None)
@given(st.lists(st.floats(0.0, 1.0), min_size=2, max_size=6))
def test_js_many_agents_matches_decimal(ps: list[float]) -> None:
    d = disagreement(ps)
    assert d is not None
    mean = sum((Decimal(p) for p in ps), Decimal(0)) / len(ps)
    ref = dec_h(float(mean)) - sum((dec_h(p) for p in ps), Decimal(0)) / len(ps)
    assert abs(d.js - max(float(ref), 0.0)) < TOL
    assert abs(d.spread - statistics.pstdev(ps)) < TOL


def brute_median(values: list[float], weights: list[Fraction]) -> float:
    total = sum((w for w in weights if w > 0), Fraction(0))
    for v in sorted(set(values)):
        below = sum(
            (w for x, w in zip(values, weights, strict=True) if x <= v and w > 0), Fraction(0)
        )
        if 2 * below >= total:
            return v
    raise AssertionError


def test_weighted_median_hand_values() -> None:
    assert weighted_median([1.0, 2.0, 3.0], [1.0, 1.0, 1.0]) == 2.0
    assert weighted_median([1.0, 2.0], [1.0, 1.0]) == 1.0  # dolna mediana
    assert weighted_median([1.0, 2.0, 3.0], [1.0, 0.0, 3.0]) == 3.0
    assert weighted_median([5.0, -1.0], [2.0, 1.0]) == 5.0
    with pytest.raises(ValueError, match="dodatnich wag"):
        weighted_median([1.0], [0.0])


@settings(max_examples=300, deadline=None)
@given(
    st.lists(st.tuples(st.integers(-50, 50), st.integers(0, 6)), min_size=1, max_size=7).filter(
        lambda xs: any(w > 0 for _, w in xs)
    )
)
def test_weighted_median_matches_definition(items: list[tuple[int, int]]) -> None:
    values = [v / 10 for v, _ in items]
    weights = [Fraction(w) for _, w in items]
    assert weighted_median(values, [float(w) for w in weights]) == brute_median(values, weights)


def test_median_quantiles_and_offsets_hand() -> None:
    qs = {
        "risk": (-0.05, -0.02, 0.0, 0.02, 0.05),
        "ml_forecaster": (-0.04, -0.01, 0.001, 0.01, 0.04),
        "historical": (-0.09, -0.03, 0.01, 0.03, 0.09),
    }
    # wagi 1, 2, 0: historical pominięty, przy każdym poziomie ml_forecaster ma ponad połowę wag
    got = median_quantiles(qs, {"risk": 1.0, "ml_forecaster": 2.0, "historical": 0.0})
    assert got == qs["ml_forecaster"]
    # wagi równe: dolna mediana = mniejsza z dwóch wartości każdego poziomu
    eq = median_quantiles(qs, {"risk": 1.0, "ml_forecaster": 1.0})
    assert eq == (-0.05, -0.02, 0.0, 0.01, 0.04)
    assert median_quantiles(qs, {"historical": 0.0}) is None
    adj = apply_offsets((-0.04, -0.01, 0.001, 0.01, 0.04), {"q25-q75": 0.002, "q05-q95": 0.005})
    assert adj == pytest.approx((-0.045, -0.012, 0.001, 0.012, 0.045), abs=1e-15)
    # ujemna korekta (przedział za szeroki) i porządkowanie
    neg = apply_offsets((-0.01, -0.001, 0.0, 0.001, 0.01), {"q25-q75": -0.002, "q05-q95": 0.0})
    assert neg == tuple(sorted((-0.01, 0.001, 0.0, -0.001, 0.01)))
