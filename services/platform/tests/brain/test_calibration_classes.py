"""Kalibracja, meta-labeling i klasy (krok M3; tabela G20c: izotoniczna = scikit-learn do
1e-9, Venn-Abers = pakiet venn-abers (przedziały identyczne), meta-labeling AUC ≥ 0,8 na
danych z regułą i ≤ 0,55 na szumie, klasy: przypadki brzegowe 100% zgodne)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sklearn.isotonic import IsotonicRegression  # pyright: ignore[reportMissingTypeStubs]
from sklearn.metrics import roc_auc_score  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from venn_abers import VennAbers  # pyright: ignore[reportMissingTypeStubs]

from goatcash.brain._impl.classes import classify
from goatcash.brain.api import (
    Assessment,
    Isotonic,
    MetaLabeler,
    VennAbersCalibrator,
    auc,
)


@settings(max_examples=100, deadline=None)
@given(
    pairs=st.lists(
        st.tuples(st.integers(0, 40), st.floats(-5, 5, allow_nan=False)), min_size=2, max_size=60
    ),
    probe=st.lists(st.floats(-5, 45, allow_nan=False), min_size=1, max_size=10),
)
def test_isotonic_equals_sklearn(pairs: list[tuple[int, float]], probe: list[float]) -> None:
    x = [float(a) for a, _ in pairs]
    y = [b for _, b in pairs]
    ours = Isotonic.fit(x, y).predict(probe)
    ref = IsotonicRegression(out_of_bounds="clip").fit(x, y)  # pyright: ignore[reportUnknownMemberType]
    want: npt.NDArray[np.float64] = np.asarray(ref.predict(probe), dtype=float)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    assert np.allclose(ours, want, atol=1e-9, rtol=0)


def test_venn_abers_equals_package() -> None:
    rng = np.random.default_rng(0)
    s = np.round(rng.uniform(0, 1, 300), 3)
    y = (rng.uniform(0, 1, 300) < s).astype(np.int64)
    ours = VennAbersCalibrator.fit(s.tolist(), y.tolist())
    va = VennAbers()
    va.fit(np.c_[1 - s, s], y)  # pyright: ignore[reportUnknownMemberType]
    test = np.array([0.05, 0.2, 0.5, 0.731, 0.9, 0.999])
    probs, p01 = va.predict_proba(np.c_[1 - test, test])  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    for i, t in enumerate(test):
        p0, p1 = ours.interval(float(t))
        assert (p0, p1) == pytest.approx((float(p01[i][0]), float(p01[i][1])), abs=1e-12)  # pyright: ignore[reportUnknownArgumentType]
        assert ours.probability(float(t)) == pytest.approx(float(probs[i][1]), abs=1e-12)  # pyright: ignore[reportUnknownArgumentType]


def test_auc_equals_sklearn_with_ties() -> None:
    rng = np.random.default_rng(1)
    s = np.round(rng.normal(0, 1, 500), 1)
    y = (rng.uniform(0, 1, 500) < 0.5 + 0.2 * np.tanh(s)).astype(np.int64)
    want = float(roc_auc_score(y, s))  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
    assert auc(s, y) == pytest.approx(want, abs=1e-12)


def test_meta_labeling_learns_rule_and_not_noise() -> None:
    rng = np.random.default_rng(2)
    x = rng.normal(0, 1, size=(6_000, 5))
    rule = ((x[:, 2] > 0) & (x[:, 4] > -0.5)).astype(np.int64)  # „ufaj, gdy…”
    flip = rng.uniform(0, 1, 6_000) < 0.1
    y = np.where(flip, 1 - rule, rule).astype(np.int64)
    meta = MetaLabeler(seed=1).fit(x[:4_000], y[:4_000])
    assert auc(meta.score(x[4_000:]), y[4_000:]) >= 0.8
    noise = rng.integers(0, 2, 6_000).astype(np.int64)
    meta = MetaLabeler(seed=1).fit(x[:4_000], noise[:4_000])
    assert auc(meta.score(x[4_000:]), noise[4_000:]) <= 0.55


def a(  # noqa: PLR0913
    lower: float = 0.2,
    agree: int = 18,
    known: bool = True,
    similar: int = 250,
    healthy: bool = True,
    *,
    hit: float | None = None,
) -> Assessment:
    return Assessment(lower, agree, known, similar, healthy, hit)


@pytest.mark.parametrize(
    ("case", "klass"),
    [
        (a(), "A"),
        (a(agree=17), "A"),
        (a(agree=16), "B"),  # 16/20 < 17 → B
        (a(agree=14), "B"),
        (a(agree=13), "Obserwacja"),
        (a(similar=200), "A"),
        (a(similar=199), "B"),  # 199 < 200 → B
        (a(similar=100), "B"),
        (a(similar=99), "Obserwacja"),
        (a(lower=0.15), "A"),
        (a(lower=0.1499), "B"),
        (a(lower=1e-9), "B"),
        (a(lower=0.0), "Obserwacja"),  # dolna granica = 0: W1 wymaga > 0
        (a(lower=-0.01), "Obserwacja"),
        (a(known=False), "Obserwacja"),
        (a(healthy=False), "B"),
        (a(hit=0.85), "A"),  # alarm w powodach, klasa bez zmian
    ],
)
def test_class_edges(case: Assessment, klass: str) -> None:
    assert classify(case).klass == klass


def test_reasons_and_alarm() -> None:
    v = classify(a(lower=0.0, agree=10, known=False, similar=5, hit=0.9))
    assert v.klass == "Obserwacja"
    assert len(v.reasons) == 5
    assert any("trafność" in r for r in v.reasons)
    assert classify(a()).reasons == ()
