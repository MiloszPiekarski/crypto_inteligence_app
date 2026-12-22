"""Zespół kwantylowy (krok M3; tabela G20c: pokrycie kwantyli w przedziale dwumianowym 99,9%
na danych o znanym rozkładzie, 0 krzyżujących się kwantyli, zgodność = ręczne przeliczenie,
szum bez przewagi i wbudowana przewaga według zasady 8)."""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt
import pytest

from goatcash.brain.api import EnsembleConfig, EnsemblePrediction, QuantileEnsemble

Z999 = 3.29  # dwustronny przedział 99,9%


FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]


def data(n: int, seed: int, edge: bool) -> tuple[FloatArray, FloatArray, IntArray]:
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, size=(n, 3))
    noise = rng.normal(0, 1, size=n)
    y: FloatArray = (np.where(x[:, 0] > 0, 0.8, -0.8) if edge else 0.0) + noise
    periods: IntArray = (np.arange(n) // 200).astype(np.int64)
    return x, y, periods


def test_quantile_coverage_within_binomial_band_and_no_crossing() -> None:
    x, y, periods = data(12_000, 1, edge=True)
    xt, yt, _ = data(6_000, 2, edge=True)
    ens = QuantileEnsemble(EnsembleConfig(n_models=4, rounds=150, seed=3)).fit(x, y, periods)
    pred = ens.predict(xt)
    assert bool(np.all(np.diff(pred.quantiles, axis=-1) >= 0))  # 0 krzyżujących się
    lo, mid, hi = pred.band()
    n = len(yt)
    for level, q in ((0.10, lo), (0.50, mid), (0.90, hi)):
        rate = float(np.mean(yt <= q))
        half = Z999 * math.sqrt(level * (1 - level) / n) + 0.02  # + błąd estymacji modelu
        assert abs(rate - level) <= half, (level, rate)
    # model średniej odtwarza warunkową średnią ±0,8 (szum σ = 1)
    true_mean = np.where(xt[:, 0] > 0, 0.8, -0.8)
    assert float(np.mean(np.abs(pred.mean - true_mean))) < 0.15


def test_agreement_and_spread_equal_manual_recompute() -> None:
    q = np.array(
        [
            [[-1.0, 0.2, 1.0], [-1.0, -0.1, 1.0]],
            [[-1.0, 0.3, 1.0], [-1.0, 0.0, 1.0]],
            [[-1.0, -0.5, 1.0], [-1.0, 0.4, 1.0]],
        ]
    )
    pred = EnsemblePrediction(q, np.zeros(2))
    assert pred.agreement().tolist() == [2, 1]  # mediany > 0: (0,2; 0,3) i (0,4)
    assert pred.spread() == pytest.approx([np.std([0.2, 0.3, -0.5]), np.std([-0.1, 0.0, 0.4])])


def test_noise_has_no_agreement_and_built_in_edge_has_full_agreement() -> None:
    cfg = EnsembleConfig(n_models=20, rounds=60, seed=5)
    x, y, periods = data(6_000, 7, edge=False)
    xt, _, _ = data(2_000, 8, edge=False)
    noise = QuantileEnsemble(cfg).fit(x, y, periods).predict(xt)
    agree = noise.agreement()
    # bez przewagi: mediany zestawów rozrzucone wokół zera, rzadko wszystkie 20 po jednej stronie
    assert float(np.count_nonzero(agree == 20)) / agree.size < 0.2
    assert abs(float(np.mean(noise.medians))) < 0.1
    x, y, periods = data(6_000, 9, edge=True)
    xt, _, _ = data(2_000, 10, edge=True)
    edge = QuantileEnsemble(cfg).fit(x, y, periods).predict(xt)
    agree = edge.agreement()
    pos, neg = agree[xt[:, 0] > 0.5], agree[xt[:, 0] < -0.5]
    assert np.count_nonzero(pos == 20) / pos.size > 0.9
    assert np.count_nonzero(neg == 0) / neg.size > 0.9


def test_deterministic_with_same_seed() -> None:
    x, y, periods = data(2_000, 11, edge=True)
    cfg = EnsembleConfig(n_models=3, rounds=30, seed=1)
    a = QuantileEnsemble(cfg).fit(x, y, periods).predict(x[:50])
    b = QuantileEnsemble(cfg).fit(x, y, periods).predict(x[:50])
    assert np.array_equal(a.quantiles, b.quantiles)
    assert np.array_equal(a.mean, b.mean)
