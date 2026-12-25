# Wzorce niezależne z bibliotek bez plików typów (arch, statsmodels, scikit-learn): ich API
# jest dla pyright nieznane, więc w tym pliku wyłączamy reguły o nieznanych typach.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
"""Wartości referencyjne liczone niezależnie dla metod agentów (bramka G7p, testy obowiązkowe).

| Metoda | Wzorzec niezależny |
| --- | --- |
| GARCH(1,1): rekurencja σ², prognoza 24 h, estymacja | pakiet `arch`, pętla ręczna |
| EWMA | `arch.EWMAVariance`, pętla ręczna |
| VaR 95%, CVaR 95% | wzór zamknięty (`scipy.stats.norm`), Monte Carlo |
| HMM: filtr (forward) | rachunek ręczny (2 stany, 3 obserwacje), filtr Hamiltona `statsmodels` |
| HMM: Baum-Welch | wiarygodność nie maleje; odzyskanie parametrów znanego modelu |
| regresja logistyczna | `statsmodels.Logit` (Newton), ręczny Newton z karą L2 |
| kNN | `sklearn.neighbors` (drzewo KD, inny algorytm), pętla ręczna |

Tolerancje: obliczenia deterministyczne (rekurencje, filtry, wzory) 1e-12 względnie albo
bezwzględnie; estymacja numeryczna (optymalizacja dwóch różnych programów) do zbieżności
optymalizatora: parametry 1e-4, log-wiarygodność 1e-6 względnie.
"""

from __future__ import annotations

import math
import warnings
from typing import Any

import numpy as np
import pytest
import statsmodels.api as sm  # pyright: ignore[reportMissingTypeStubs]
from ag_helpers import BTC, ETH, SOL, T0, H, bars_from_returns, noise_returns, source, spec
from arch.univariate import GARCH, EWMAVariance, Normal, ZeroMean  # pyright: ignore[reportMissingTypeStubs]
from scipy.optimize import approx_fprime
from scipy.stats import norm
from sklearn.neighbors import NearestNeighbors

from goatcash.agents._impl.garch import garch_nll_grad
from goatcash.agents.api import (
    NORMAL_ES,
    NORMAL_MULTIPLIERS,
    GaussianHMM,
    Panel,
    backcast,
    ewma_next_variance,
    ewma_variance,
    find_analogs,
    fit_garch,
    fit_hmm,
    fit_logistic,
    garch_variance,
    nearest,
    risk_params,
    sigmoid,
)
from goatcash.features.api import MarketView

ARCH_TOL = 1e-12


def _garch_series(
    n: int, seed: int, omega: float = 1e-6, alpha: float = 0.08, beta: float = 0.9
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    r = np.empty(n)
    s2 = omega / (1 - alpha - beta)
    for t in range(n):
        r[t] = math.sqrt(s2) * rng.standard_normal()
        s2 = omega + alpha * r[t] ** 2 + beta * s2
    return r


def _quiet(fn: Any) -> Any:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return fn()


# ---------------------------------------------------------------- GARCH i EWMA


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_garch_recursion_equals_arch_and_hand_loop(seed: int) -> None:
    r = _garch_series(1200, seed)
    omega, alpha, beta = 2e-6, 0.07, 0.9
    ours = garch_variance(r, omega, alpha, beta, backcast(r))
    model = ZeroMean(r, volatility=GARCH(1, 0, 1), distribution=Normal(), rescale=False)
    ref = np.asarray(model.fix([omega, alpha, beta]).conditional_volatility) ** 2
    assert np.max(np.abs(ours - ref) / ref) < ARCH_TOL
    bc = backcast(r)
    assert bc == pytest.approx(float(model.volatility.backcast(r)), rel=ARCH_TOL)
    hand = []
    prev_r2, prev_s2 = bc, bc
    for x in r:
        s2 = omega + alpha * prev_r2 + beta * prev_s2
        hand.append(s2)
        prev_r2, prev_s2 = x * x, s2
    assert np.max(np.abs(ours - np.asarray(hand)) / ours) < ARCH_TOL


@pytest.mark.parametrize("seed", [4, 5])
def test_ewma_equals_arch_and_hand_loop(seed: int) -> None:
    r = _garch_series(800, seed)
    ours = ewma_variance(r, 0.94)
    ref = (
        np.asarray(
            ZeroMean(r, volatility=EWMAVariance(0.94), distribution=Normal(), rescale=False)
            .fix([])
            .conditional_volatility
        )
        ** 2
    )
    assert np.max(np.abs(ours - ref) / ref) < ARCH_TOL
    hand = [backcast(r)]
    for x in r[:-1]:
        hand.append(0.94 * hand[-1] + 0.06 * x * x)
    assert np.max(np.abs(ours - np.asarray(hand)) / ours) < ARCH_TOL


@pytest.mark.parametrize("seed", [4, 5])
def test_ewma_next_variance_equals_arch_forecast_and_hand_loop(seed: int) -> None:
    """Audyt E7 (D1): prognoza wariancji na następną godzinę, z której agent Ryzyko liczy
    σ24 EWMA = √(24 σ²_(n+1)): wzorzec `arch` (forecast, horyzont 1) i pętla ręczna."""
    r = _garch_series(800, seed)
    ours = ewma_next_variance(r, 0.94)
    fit = ZeroMean(r, volatility=EWMAVariance(0.94), distribution=Normal(), rescale=False).fix([])
    ref = float(np.asarray(fit.forecast(horizon=1, reindex=False).variance)[-1, 0])
    assert abs(ours - ref) / ref < ARCH_TOL
    hand = backcast(r)
    for x in r:
        hand = 0.94 * hand + 0.06 * x * x
    assert abs(ours - hand) / hand < ARCH_TOL


@pytest.mark.parametrize("seed", [6, 7, 8, 9])
def test_garch_estimate_matches_arch(seed: int) -> None:
    r = _garch_series(1000, seed)
    fit = fit_garch(r)
    scale = float(np.std(r))
    res = _quiet(
        lambda: ZeroMean(
            r / scale, volatility=GARCH(1, 0, 1), distribution=Normal(), rescale=False
        ).fit(disp="off", options={"ftol": 1e-12})
    )
    p = np.asarray(res.params)
    assert fit.converged
    assert fit.alpha == pytest.approx(float(p[1]), abs=1e-4)
    assert fit.beta == pytest.approx(float(p[2]), abs=1e-4)
    assert fit.omega / scale**2 == pytest.approx(float(p[0]), rel=1e-3)
    arch_loglik = float(res.loglikelihood) - r.shape[0] * math.log(scale)
    assert fit.loglik >= arch_loglik - 1e-6 * abs(arch_loglik)


def test_garch_forecast_24h_equals_arch() -> None:
    r = _garch_series(1500, 11)
    fit = fit_garch(r)
    model = ZeroMean(r, volatility=GARCH(1, 0, 1), distribution=Normal(), rescale=False)
    fixed = model.fix([fit.omega, fit.alpha, fit.beta])
    ref = np.asarray(fixed.forecast(horizon=24, reindex=False).variance)[-1]
    assert fit.next_variance(r) == pytest.approx(float(ref[0]), rel=1e-12)
    assert fit.horizon_variance(r, 24) == pytest.approx(float(np.sum(ref)), rel=1e-12)


def test_garch_gradient_matches_finite_differences() -> None:
    r = _garch_series(600, 12) / 0.01
    bc = backcast(r)
    theta = np.array([0.05, 0.08, 0.85])
    _, g = garch_nll_grad(r, theta, bc)

    def nll(t: np.ndarray) -> float:
        return garch_nll_grad(r, t, bc)[0]

    num = np.asarray(approx_fprime(theta, nll, 1e-7), dtype=np.float64)
    assert np.max(np.abs(g - num) / np.abs(num)) < 1e-4


def test_garch_recovers_known_parameters() -> None:
    r = _garch_series(30_000, 13, omega=2e-6, alpha=0.1, beta=0.85)
    fit = fit_garch(r)
    assert fit.alpha == pytest.approx(0.1, abs=0.02)
    assert fit.beta == pytest.approx(0.85, abs=0.03)


def test_garch_rejects_short_or_flat_input() -> None:
    with pytest.raises(ValueError, match="100"):
        fit_garch(np.zeros(50))
    with pytest.raises(ValueError, match="zerowa"):
        fit_garch(np.zeros(500))


# ---------------------------------------------------------------- VaR i CVaR


def test_normal_multipliers_var_cvar_closed_form() -> None:
    for (_, p), c in zip(
        ((0, 0.05), (0, 0.25), (0, 0.5), (0, 0.75), (0, 0.95)), NORMAL_MULTIPLIERS, strict=True
    ):
        assert c == pytest.approx(float(norm.ppf(p)), abs=1e-15)
    z = float(norm.ppf(0.05))
    assert (
        pytest.approx(-math.exp(-z * z / 2) / math.sqrt(2 * math.pi) / 0.05, rel=1e-14) == NORMAL_ES
    )
    rng = np.random.default_rng(14)
    sample = rng.standard_normal(2_000_000)
    q05 = np.quantile(sample, 0.05)
    assert float(np.mean(sample[sample <= q05])) == pytest.approx(NORMAL_ES, rel=5e-3)


def test_risk_params_empirical_quantiles_and_tail_mean() -> None:
    rng = np.random.default_rng(15)
    z = rng.standard_t(4, size=5000)
    params = risk_params(z.tolist())
    q = np.quantile(z, [0.05, 0.25, 0.5, 0.75, 0.95], method="linear")
    assert params.multipliers == tuple(float(v) for v in q)
    tail = sorted(v for v in z if v <= q[0])
    assert params.es_multiplier == pytest.approx(math.fsum(tail) / len(tail), rel=1e-12)
    assert params.n == 5000
    assert risk_params([0.1] * 199).n == 0  # za mało prognoz: rozkład normalny


# ---------------------------------------------------------------- HMM


def _norm_pdf(x: float, mu: float, var: float) -> float:
    return math.exp(-((x - mu) ** 2) / (2 * var)) / math.sqrt(2 * math.pi * var)


def test_hmm_forward_hand_computed_two_states() -> None:
    model = GaussianHMM(
        startprob=np.array([0.6, 0.4]),
        transmat=np.array([[0.9, 0.1], [0.2, 0.8]]),
        means=np.array([[0.0], [2.0]]),
        covars=np.array([[[1.0]], [[4.0]]]),
    )
    obs = [0.5, 3.0, -1.0]
    # Ręcznie: α_0 ∝ π · b(o_0); α_k ∝ (α_{k−1} A) · b(o_k).
    a = [0.6 * _norm_pdf(0.5, 0, 1), 0.4 * _norm_pdf(0.5, 2, 4)]
    a = [v / sum(a) for v in a]
    expected = [a]
    for o in obs[1:]:
        pred = [a[0] * 0.9 + a[1] * 0.2, a[0] * 0.1 + a[1] * 0.8]
        a = [pred[0] * _norm_pdf(o, 0, 1), pred[1] * _norm_pdf(o, 2, 4)]
        a = [v / sum(a) for v in a]
        expected.append(a)
    got = model.filter(np.asarray(obs)[:, None], np.ones(3, dtype=bool))
    assert np.max(np.abs(got - np.asarray(expected))) < 1e-15
    # Brakująca obserwacja: tylko przejście.
    got_missing = model.filter(np.asarray(obs)[:, None], np.array([True, False, True]))
    pred = np.asarray(expected[0]) @ model.transmat
    assert got_missing[1] == pytest.approx(pred, abs=1e-15)


@pytest.mark.parametrize("k", [2, 3])
def test_hmm_filter_equals_statsmodels_hamilton_filter(k: int) -> None:
    rng = np.random.default_rng(20 + k)
    y = np.concatenate([rng.normal(0, 1, 80), rng.normal(1.5, 3, 60), rng.normal(-1, 0.5, 60)])
    if k == 2:
        transmat = np.array([[0.95, 0.05], [0.1, 0.9]])
        means, variances = [0.0, 1.5], [1.0, 9.0]
        sm_trans = [transmat[0, 0], transmat[1, 0]]
    else:
        transmat = np.array([[0.9, 0.06, 0.04], [0.05, 0.9, 0.05], [0.02, 0.08, 0.9]])
        means, variances = [0.0, 1.5, -1.0], [1.0, 9.0, 0.25]
        sm_trans = [transmat[i, j] for j in range(k - 1) for i in range(k)]
    mod = sm.tsa.MarkovRegression(y, k_regimes=k, trend="c", switching_variance=True)
    params = np.asarray([*sm_trans, *means, *variances])
    ref = np.asarray(mod.filter(params).filtered_marginal_probabilities)
    model = GaussianHMM(
        startprob=np.full(k, 1.0 / k),
        transmat=transmat,
        means=np.asarray(means)[:, None],
        covars=np.asarray(variances)[:, None, None],
    )
    got = model.filter(y[:, None], np.ones(y.shape[0], dtype=bool), start=model.stationary())
    assert np.max(np.abs(got - ref)) < 1e-12
    assert model.stationary() @ transmat == pytest.approx(model.stationary(), abs=1e-15)


def _simulate_hmm(model: GaussianHMM, n: int, p: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = np.empty((n, p, model.means.shape[1]))
    for j in range(p):
        s = rng.choice(model.n_states, p=model.startprob)
        for t in range(n):
            out[t, j] = rng.multivariate_normal(model.means[s], model.covars[s])
            s = rng.choice(model.n_states, p=model.transmat[s])
    return out


TRUE_HMM = GaussianHMM(
    startprob=np.full(3, 1 / 3),
    transmat=np.array([[0.9, 0.05, 0.05], [0.05, 0.9, 0.05], [0.05, 0.05, 0.9]]),
    means=np.array([[-2.0, 0.0], [0.0, 2.0], [2.0, -1.0]]),
    covars=np.array([np.eye(2) * 0.3, np.eye(2) * 0.5, np.eye(2) * 0.2]),
)


def test_baum_welch_monotone_and_recovers_known_model() -> None:
    obs = _simulate_hmm(TRUE_HMM, 400, 4, seed=30)
    mask = np.ones(obs.shape[:2], dtype=bool)
    mask[::17, 1] = False  # braki obserwacji
    fit = fit_hmm(obs, mask, 3, seeds=(0, 1), max_iter=300)
    steps = np.diff(np.asarray(fit.logliks))
    assert np.all(steps > -1e-7 * abs(fit.loglik))  # EM nie zmniejsza wiarygodności
    order = np.argsort(fit.model.means[:, 0])
    assert fit.model.means[order] == pytest.approx(TRUE_HMM.means, abs=0.15)
    assert np.diag(fit.model.transmat[np.ix_(order, order)]) == pytest.approx(
        np.diag(TRUE_HMM.transmat), abs=0.05
    )


# ---------------------------------------------------------------- regresja logistyczna


def _logistic_data(n: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3)) * np.array([1.0, 2.0, 0.5]) + np.array([0.1, -0.2, 0.3])
    logit = 0.2 + x @ np.array([0.8, -0.4, 1.5])
    y = rng.random(n) < 1 / (1 + np.exp(-logit))
    return x, y


def test_logistic_unpenalized_equals_statsmodels_logit() -> None:
    x, y = _logistic_data(3000, 40)
    model = fit_logistic(x, y, c=1e12)
    z = (x - np.asarray(model.mean)) / np.asarray(model.scale)
    ref = np.asarray(sm.Logit(y.astype(float), sm.add_constant(z)).fit(disp=0, tol=1e-12).params)
    assert model.intercept == pytest.approx(float(ref[0]), abs=1e-5)
    assert model.coef == pytest.approx(tuple(float(v) for v in ref[1:]), abs=1e-5)


def test_logistic_l2_equals_hand_newton() -> None:
    x, y = _logistic_data(500, 41)
    c = 0.05
    model = fit_logistic(x, y, c=c)
    z = np.column_stack(
        [np.ones(x.shape[0]), (x - np.asarray(model.mean)) / np.asarray(model.scale)]
    )
    yy = y.astype(float)
    w = np.zeros(4)
    penalty = np.diag([0.0, 1.0, 1.0, 1.0])  # wyraz wolny bez kary
    for _ in range(50):  # Newton: ½‖w‖² + C Σ log-loss
        p = 1 / (1 + np.exp(-(z @ w)))
        grad = penalty @ w + c * z.T @ (p - yy)
        hess = penalty + c * (z.T * (p * (1 - p))) @ z
        w = w - np.linalg.solve(hess, grad)
    assert model.intercept == pytest.approx(float(w[0]), abs=1e-6)
    assert model.coef == pytest.approx(tuple(float(v) for v in w[1:]), abs=1e-6)
    assert sigmoid(800.0) == 1.0
    assert sigmoid(-800.0) == pytest.approx(0.0, abs=1e-300)


# ---------------------------------------------------------------- kNN


def test_knn_equals_sklearn_kd_tree_and_hand_loop() -> None:
    rng = np.random.default_rng(50)
    library = rng.normal(size=(3000, 18))
    order_key = np.arange(3000, dtype=np.int64)
    for _ in range(20):
        q = rng.normal(size=18)
        ours = nearest(library, q, 50, order_key)
        nn = NearestNeighbors(n_neighbors=50, algorithm="kd_tree").fit(library)
        dist, idx = nn.kneighbors(q[None, :])
        assert ours.tolist() == idx[0].tolist()
        d = np.sqrt(np.sum((library[ours] - q) ** 2, axis=1))
        assert np.max(np.abs(d - dist[0])) < 1e-12
        hand = sorted(
            range(3000), key=lambda j: (sum((library[j, c] - q[c]) ** 2 for c in range(18)), j)
        )
        assert ours.tolist() == hand[:50]


def test_knn_ties_broken_by_order_key() -> None:
    library = np.zeros((5, 2))
    key = np.array([40, 10, 30, 20, 0], dtype=np.int64)
    assert nearest(library, np.zeros(2), 3, key).tolist() == [4, 1, 3]


def test_find_analogs_equals_brute_force_over_panel() -> None:
    n = 24 * 80
    data = {
        p: bars_from_returns(noise_returns(n, seed=i), start_ms=T0 + i * 24 * H, seed=i)
        for i, p in enumerate((BTC, ETH, SOL))
    }
    src = source(data)
    historical = spec("historical")
    t = T0 + 75 * 24 * H + 13 * H
    panel = Panel.from_view(MarketView(src, t), (BTC, ETH, SOL))
    hist, i = panel.current(ETH)
    got = find_analogs(panel, ETH, i, historical)
    cols = [list(historical.required_features).index(f) for f in historical.required_features]
    from goatcash.agents.api import FEATURE_INDEX  # noqa: PLC0415

    idx = [FEATURE_INDEX[f] for f in historical.required_features]
    query = hist.features[i, idx][cols]
    rows: list[tuple[float, int, str, float, np.ndarray]] = []
    for p, h in panel.histories.items():
        fwd = h.forward_log_returns()
        for j in range(h.n):
            when = h.as_of_ms(j)
            if (t - when) % (24 * H) or when + 24 * H > t:
                continue
            vec = h.features[j, idx]
            if not np.all(np.isfinite(vec)) or not math.isfinite(float(fwd[j])):
                continue
            rows.append((0.0, when, p.base, float(fwd[j]), vec))
    lib = np.asarray([r[4] for r in rows])
    mean, std = lib.mean(axis=0), lib.std(axis=0)
    zq = (query - mean) / std
    scored = sorted(
        ((float(np.sum(((r[4] - mean) / std - zq) ** 2)), r[1], r[2], r[3]) for r in rows),
        key=lambda x: (x[0], x[1], x[2]),
    )[: int(historical.hp("k"))]
    assert got.library_size == len(rows)
    assert got.as_of_ms == [s[1] for s in scored]
    assert got.bases == [s[2] for s in scored]
    assert got.returns.tolist() == [s[3] for s in scored]
    assert all(w + 24 * H <= t for w in got.as_of_ms)


def test_trend_design_equals_hand_formula() -> None:
    """Audyt E7 (D3): zmienne regresji Trendu liczone ręcznie z cech fs-1p:
    x1 = ema_20_dist / σ24, x2 = ema_50_slope_24h / σ24, x3 = ADX14 / 100 · znak(x2);
    od 1.1.0 (E7 pełne): x4 = odchylenie od filtru Kalmana / σ24, x5 = Donchian − 0,5,
    x6 = ret_log_168h / (σ24 · √7); σ24 ≤ 0 albo NaN → wiersz NaN."""
    import random  # noqa: PLC0415

    from goatcash.agents.api import FEATURE_INDEX, trend_design  # noqa: PLC0415
    from goatcash.features.api import FEATURE_NAMES  # noqa: PLC0415

    rng = random.Random(3)
    rows: list[list[float]] = []
    for k in range(200):
        row = [rng.uniform(-1.0, 1.0) for _ in FEATURE_NAMES]
        row[FEATURE_INDEX["adx_14"]] = rng.uniform(5.0, 60.0)
        row[FEATURE_INDEX["vol_realized_24h"]] = rng.uniform(0.001, 0.1) if k % 10 else 0.0
        rows.append(row)
    devs = [rng.uniform(-0.05, 0.05) for _ in rows]
    got = trend_design(np.asarray(rows), np.asarray(devs))
    for row, dev, x in zip(rows, devs, got, strict=True):
        vol = row[FEATURE_INDEX["vol_realized_24h"]]
        if vol <= 0:
            assert all(math.isnan(float(v)) for v in x)
            continue
        dist = row[FEATURE_INDEX["ema_20_dist"]]
        slope = row[FEATURE_INDEX["ema_50_slope_24h"]]
        adx = row[FEATURE_INDEX["adx_14"]]
        sign = 1.0 if slope > 0 else (-1.0 if slope < 0 else 0.0)
        don = row[FEATURE_INDEX["donchian_pos_168h"]]
        mom = row[FEATURE_INDEX["ret_log_168h"]]
        hand = [
            dist / vol,
            slope / vol,
            adx / 100.0 * sign,
            dev / vol,
            don - 0.5,
            mom / (vol * math.sqrt(7.0)),
        ]
        assert [float(v) for v in x] == pytest.approx(hand, rel=1e-15, abs=1e-15)
