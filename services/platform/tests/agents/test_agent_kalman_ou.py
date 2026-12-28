"""Filtr Kalmana i proces Ornsteina-Uhlenbecka na szeregach syntetycznych (bramka G7; tabela
testów E7, wiersz „Kalman i Ornstein-Uhlenbeck”: estymowane κ w przedziale ±10% od
prawdziwego, filtr zbiega do uczciwej wartości).

- OU: dokładna dyskretyzacja y_{t+1} = μ + (y_t − μ) e^{−κ} + σ_e ε, κ i ziarno losowane
  przez Hypothesis (deterministycznie), 50 000 godzin; |κ̂ − κ| ≤ 10% κ.
- Kalman: stała uczciwa wartość z szumem → estymata zbiega (błąd w granicy 4 odchyleń
  posterior); uczciwa wartość jako błądzenie losowe ze znanymi Q i R → błąd filtru zgodny
  z teoretycznym P (±10%), wzmocnienie → graniczne K; wartości = filtr statsmodels
  (UnobservedComponents, poziom lokalny) z tymi samymi Q i R po rozgrzewce.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.agents.api import fit_ou, local_level_filter, steady_state_gain


def _ou(kappa: float, n: int, seed: int, mu: float = math.log(100.0), sigma: float = 0.01):
    rng = np.random.default_rng(seed)
    b = math.exp(-kappa)
    y = np.empty(n)
    y[0] = mu
    eps = rng.normal(0.0, sigma, n)
    for t in range(1, n):
        y[t] = mu + (y[t - 1] - mu) * b + eps[t]
    return y


@settings(max_examples=25, deadline=None, derandomize=True)
@given(kappa=st.floats(0.05, 0.5), seed=st.integers(0, 2**31 - 1))
def test_ou_kappa_within_ten_percent(kappa: float, seed: int) -> None:
    fit = fit_ou(_ou(kappa, 50_000, seed))
    assert abs(fit.kappa - kappa) <= 0.10 * kappa
    assert fit.half_life == pytest.approx(math.log(2.0) / fit.kappa)
    assert fit.mean == pytest.approx(math.log(100.0), abs=0.01)
    assert fit.t_stat < -2.86  # silny powrót: test Dickeya-Fullera go wykrywa


def test_ou_random_walk_rarely_significant() -> None:
    """Błądzenie losowe: test DF na 5% odrzuca brak powrotu w ok. 5% przypadków."""
    rng = np.random.default_rng(7)
    hits = 0
    for _ in range(200):
        y = np.cumsum(rng.normal(0.0, 0.01, 336)) + math.log(100.0)
        hits += fit_ou(y).t_stat <= -2.86
    assert hits <= 20


def test_ou_gap_breaks_pairs_and_forecast_formula() -> None:
    y = _ou(0.2, 5_000, 3)
    y[100] = math.nan
    fit = fit_ou(y)
    assert fit.n == 5_000 - 1 - 2  # dwie pary z luką odpadają
    change, sd = fit.forecast(fit.mean + 0.05, 24)
    b = fit.b
    assert change == pytest.approx(-0.05 * (1 - b**24))
    assert sd == pytest.approx(fit.sigma_e * math.sqrt((1 - b**48) / (1 - b**2)))


def test_kalman_converges_to_constant_fair_value() -> None:
    rng = np.random.default_rng(11)
    fair = math.log(250.0)
    r_sd = 0.004
    y = fair + rng.normal(0.0, r_sd, 4_000)
    path = local_level_filter(y, 1e-4)
    # P w jednostkach R: odchylenie posterior = sqrt(P · R)
    post_sd = math.sqrt(float(path.variance[-1])) * r_sd
    assert abs(float(path.level[-1]) - fair) <= 4 * post_sd
    assert abs(float(np.mean(path.level[-500:])) - fair) < r_sd / 2


@pytest.mark.parametrize("q_over_r", [0.001, 0.01, 0.1, 1.0])
def test_kalman_random_walk_error_matches_theory(q_over_r: float) -> None:
    rng = np.random.default_rng(int(q_over_r * 1000) + 1)
    n, r = 60_000, 1e-5
    q = q_over_r * r
    fair = np.cumsum(rng.normal(0.0, math.sqrt(q), n))
    y = fair + rng.normal(0.0, math.sqrt(r), n)
    path = local_level_filter(y, q_over_r)
    k = steady_state_gain(q_over_r)
    assert float(path.gain[-1]) == pytest.approx(k, rel=1e-9)
    # P⁻ = P + λ, K = P⁻ / (P⁻ + 1) → P = (1 − K) P⁻ = K (w jednostkach R)
    assert float(path.variance[-1]) == pytest.approx(k, rel=1e-9)
    err = path.level[1000:] - fair[1000:]
    assert float(np.sqrt(np.mean(err**2))) == pytest.approx(math.sqrt(k * r), rel=0.10)


def test_kalman_equals_statsmodels_local_level() -> None:
    sm = pytest.importorskip("statsmodels.api")
    rng = np.random.default_rng(5)
    r, q = 4e-6, 4e-8
    y = np.cumsum(rng.normal(0.0, math.sqrt(q), 3_000)) + rng.normal(0.0, math.sqrt(r), 3_000)
    y += math.log(100.0)
    ours = local_level_filter(y, q / r).level
    mod = sm.tsa.UnobservedComponents(y, level="llevel")
    # statsmodels przechodzi na stan ustalony, gdy zmiana P < tolerancji (1e-19 bezwzględnie);
    # przy wariancjach rzędu 1e-6 zatrzymuje P za wcześnie, więc bez tej skrótowej ścieżki
    mod.ssm.tolerance = 0
    res = mod.filter([r, q])  # sigma2.irregular, sigma2.level
    ref = np.asarray(res.filtered_state[0])
    np.testing.assert_allclose(ours[500:], ref[500:], rtol=0, atol=1e-12)


def test_kalman_gap_is_prediction_only_and_causal() -> None:
    y = np.log(np.linspace(100.0, 110.0, 200))
    y[50:53] = math.nan
    full = local_level_filter(y, 0.05)
    assert full.level[50] == full.level[49] == full.level[52]
    assert full.variance[52] > full.variance[51] > full.variance[50] > full.variance[49]
    assert all(math.isnan(float(g)) for g in full.gain[50:53])
    prefix = local_level_filter(y[:120], 0.05)
    np.testing.assert_array_equal(prefix.level, full.level[:120])
