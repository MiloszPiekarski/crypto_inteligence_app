"""Dopasowanie parametrów agentów na historii znanej w chwili dopasowania (roadmapa E7, zakres 6).

Każda funkcja dostaje panel obcięty do chwili dopasowania T i używa wyłącznie wierszy, których
wynik (zwrot 24 h) był znany w T: `as_of + 24 h ≤ T` (zwroty w panelu obciętym do T są NaN
dalej). Kalibracja walk-forward wywołuje je dla kolejnych T, a parametry produkcyjne powstają
z całej historii do granicy danych.

- Trend: regresja logistyczna wzrostu w 24 h na zmiennych `trend_design` (od wersji 1.1.0
  sześć zmiennych, z odchyleniem od filtru Kalmana, Donchianem i momentum), wszystkie godziny
  i pary (prognozy nakładają się, co nie obciąża oszacowania współczynników).
- Ryzyko: mnożniki kwantyli c_p = kwantyl empiryczny z = r_24h / σ_24h prognoz rozliczonych
  przed T (σ z `risk_forecast`), c_es = średnia z poniżej c_q05; przy < 200 prognozach
  rozkład normalny.
- Reżim: HMM (Baum-Welch) na obserwacjach co 24 h o 00:00 UTC wszystkich par, stany
  przenumerowane według etykiet (`label_states`), częstość wzrostów w stanie
  f_j = (Σ w_j y + 1) / (Σ w_j + 2), w = przewidywany rozkład stanu na następne 24 h z filtru
  w tym samym oknie co agent (prognozy o 00:00 UTC rozliczone przed T).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from goatcash.agents._impl.agents import (
    NORMAL_RISK,
    AgentSpec,
    kalman_deviation,
    label_states,
    regime_observations,
    trend_design,
)
from goatcash.agents._impl.hmm import fit_hmm, permute
from goatcash.agents._impl.logistic import fit_logistic
from goatcash.agents._impl.panel import DAY_MS, FloatArray, Panel
from goatcash.agents._impl.params import RegimeParams, RiskParams, TrendParams
from goatcash.features.api import FEATURE_NAMES

MIN_RISK_SAMPLES = 200


def fit_trend(panel: Panel, spec: AgentSpec) -> TrendParams:
    xs: list[FloatArray] = []
    ys: list[np.ndarray] = []
    for pair in sorted(panel.histories):
        hist = panel.histories[pair]
        if hist.n == 0:
            continue
        dev, _ = kalman_deviation(hist, float(spec.hp("kalman_q_over_r")))
        x = trend_design(hist.features, dev)
        fwd = hist.forward_log_returns()
        ok = np.all(np.isfinite(x), axis=1) & np.isfinite(fwd)
        xs.append(x[ok])
        ys.append(fwd[ok] > 0)
    if not xs:
        raise ValueError("trend: brak danych do dopasowania")
    x_all = np.concatenate(xs)
    y_all = np.concatenate(ys).astype(np.bool_)
    return TrendParams(fit_logistic(x_all, y_all, float(spec.hp("c"))))


def risk_params(z: Sequence[float]) -> RiskParams:
    values = np.asarray([v for v in z if math.isfinite(v)], dtype=np.float64)
    if values.shape[0] < MIN_RISK_SAMPLES:
        return NORMAL_RISK
    levels = [0.05, 0.25, 0.50, 0.75, 0.95]
    q = np.quantile(values, levels, method="linear")
    tail = values[values <= q[0]]
    return RiskParams(
        (float(q[0]), float(q[1]), float(q[2]), float(q[3]), float(q[4])),
        float(np.mean(tail)),
        int(values.shape[0]),
    )


def daily_rows(panel: Panel) -> tuple[list[int], FloatArray, FloatArray]:
    """Wiersze o 00:00 UTC wszystkich par na wspólnym kalendarzu.

    Zwraca: dni (as_of w ms), cechy (T, P, 19) i zwroty 24 h (T, P) (NaN poza danymi pary
    albo gdy wynik nieznany w panelu).
    """
    pairs = [p for p in sorted(panel.histories) if panel.histories[p].n > 0]
    if not pairs:
        return [], np.empty((0, 0, len(FEATURE_NAMES))), np.empty((0, 0))
    first = min(panel.histories[p].first_as_of_ms for p in pairs)
    start = -(-first // DAY_MS) * DAY_MS
    end = (panel.as_of_ms // DAY_MS) * DAY_MS
    days = list(range(start, end + 1, DAY_MS))
    feats = np.full((len(days), len(pairs), len(FEATURE_NAMES)), math.nan)
    fwd = np.full((len(days), len(pairs)), math.nan)
    for j, pair in enumerate(pairs):
        hist = panel.histories[pair]
        returns = hist.forward_log_returns()
        for k, day in enumerate(days):
            i = hist.index_at(day)
            if i >= 0:
                feats[k, j] = hist.features[i]
                fwd[k, j] = returns[i]
    return days, feats, fwd


def regime_prototypes(points: FloatArray) -> FloatArray:
    """Średnie startowe EM, po jednej na reżim (kolejność `REGIMES`), z kwantyli danych.

    Zwrot: kwantyle 0,15 / 0,5 / 0,85; zmienność: 0,25 (spokój) i 0,85 (zmienność).
    trend_up = (wysoki zwrot, niska zmienność), trend_down = (niski, niska), range = (środek,
    niska), high_volatility = (środek, wysoka), crisis = (niski, wysoka).
    """
    r_lo, r_mid, r_hi = (float(v) for v in np.quantile(points[:, 0], [0.15, 0.5, 0.85]))
    v_lo, v_hi = (float(v) for v in np.quantile(points[:, 1], [0.25, 0.85]))
    return np.array([[r_hi, v_lo], [r_lo, v_lo], [r_mid, v_lo], [r_mid, v_hi], [r_lo, v_hi]])


def fit_regime(
    panel: Panel, spec: AgentSpec, *, seeds: tuple[int, ...] = (0, 1, 2), max_iter: int = 200
) -> RegimeParams:
    days, feats, fwd = daily_rows(panel)
    if not days:
        raise ValueError("regime: brak danych do dopasowania")
    t_len, p_len, _ = feats.shape
    raw, mask = regime_observations(feats.reshape(t_len * p_len, -1), (0.0, 0.0), (1.0, 1.0))
    mask = mask.reshape(t_len, p_len)
    raw = raw.reshape(t_len, p_len, 2)
    pts = raw[mask]
    obs_mean = (float(np.mean(pts[:, 0])), float(np.mean(pts[:, 1])))
    obs_scale = (float(np.std(pts[:, 0])), float(np.std(pts[:, 1])))
    obs = (raw - np.asarray(obs_mean)) / np.asarray(obs_scale)
    obs[~mask] = 0.0
    n_states = int(spec.hp("n_states"))
    result = fit_hmm(
        obs, mask, n_states, seeds=seeds, max_iter=max_iter, init_means=regime_prototypes(obs[mask])
    )
    model = permute(result.model, label_states(result.model.means, result.model.covars))
    steps = int(spec.hp("steps"))
    min_observed = int(spec.hp("min_observed"))
    start = model.stationary()
    weights: FloatArray = np.zeros(n_states)
    ups: FloatArray = np.zeros(n_states)
    for k in range(t_len):
        lo = max(0, k - steps + 1)
        alpha = model.filter_batch(obs[lo : k + 1], mask[lo : k + 1], start)
        enough = mask[k] & (np.sum(mask[lo : k + 1], axis=0) >= min_observed) & np.isfinite(fwd[k])
        if not np.any(enough):
            continue
        predicted: FloatArray = alpha[-1][enough] @ model.transmat
        y = (fwd[k][enough] > 0).astype(np.float64)
        weights += np.sum(predicted, axis=0)
        ups += predicted.T @ y
    p_up_state = tuple(float(v) for v in (ups + 1.0) / (weights + 2.0))
    return RegimeParams(
        hmm=model,
        obs_mean=obs_mean,
        obs_scale=obs_scale,
        p_up_state=p_up_state,
        loglik=result.loglik,
        n_obs=int(np.sum(mask)),
    )
