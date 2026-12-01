# Wzorzec prognozy GARCH z pakietu arch (bez plików typów).
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
"""Liczby w dowodach agentów = wzór przeliczony niezależnie (bramka G7p, wartości referencyjne).

- Ryzyko: σ_24h = √(Σ prognoz wariancji na 24 h z pakietu `arch` dla parametrów GARCH z okna),
  kwantyle = σ_24h · Φ⁻¹(p) (`scipy.stats.norm`), VaR 95% = −q05, CVaR 95% = −σ_24h · c_es;
- Reżim: `p_up` = Σ_j (π_t A)_j f_j z filtru liczonego pętlą ręczną (2 wymiary, 5 stanów);
- Historyczny: `p_up` = (wzrosty + 1) / (k + 2), kwantyle = kwantyle empiryczne (numpy,
  metoda liniowa) zwrotów analogii;
- `baseline_freq`: (wzrosty + 1) / (okna + 2) policzone pętlą po zakończonych oknach 24 h.
"""

from __future__ import annotations

import math
from functools import cache

import numpy as np
import pytest
from ag_helpers import BTC, ETH, SOL, T0, H, bars_from_returns, noise_returns, source, spec
from arch.univariate import GARCH, Normal, ZeroMean
from scipy.stats import multivariate_normal, norm

from goatcash.agents.api import (
    NORMAL_RISK,
    AgentParams,
    BaselineFreqAgent,
    HistoricalAgent,
    InsufficientDataError,
    Panel,
    RegimeAgent,
    RiskAgent,
    find_analogs,
    fit_garch,
    fit_regime,
    regime_observations,
    regime_window,
)
from goatcash.features.api import MarketView, Pair, RefBar

N = 24 * 120


def _params(**sections: object) -> AgentParams:
    return AgentParams(data_hash="t", cutoff="t", code_version="t", **sections)  # type: ignore[arg-type]


@cache
def _data() -> dict[Pair, list[RefBar]]:
    rng = np.random.default_rng(3)
    out: dict[Pair, list[RefBar]] = {}
    for i, p in enumerate((BTC, ETH, SOL)):
        # GARCH(1,1), żeby oszacowanie miało α > 0 (skupienia zmienności).
        r = np.empty(N)
        s2 = 1e-6 / 0.02
        for t in range(N):
            r[t] = math.sqrt(s2) * rng.standard_normal()
            s2 = 1e-6 + 0.08 * r[t] ** 2 + 0.9 * s2
        out[p] = bars_from_returns(r.tolist(), seed=i)
    return out


def test_risk_quantiles_equal_arch_forecast_and_normal_quantiles() -> None:
    src = source(_data())
    t = T0 + N * H
    ev = RiskAgent(spec("risk"), _params(risk=NORMAL_RISK)).run(MarketView(src, t), ETH)
    closes = np.asarray([b.close for b in _data()[ETH]])
    # Okno agenta: zwroty godzinowe z ostatnich window_hours wierszy (do as_of włącznie).
    r = np.diff(np.log(closes))[-int(spec("risk").hp("window_hours")) :]
    fit = fit_garch(r)
    model = ZeroMean(r, volatility=GARCH(1, 0, 1), distribution=Normal(), rescale=False)
    var24 = float(
        np.sum(
            np.asarray(
                model.fix([fit.omega, fit.alpha, fit.beta])
                .forecast(horizon=24, reindex=False)
                .variance
            )[-1]
        )
    )
    sigma = math.sqrt(var24)
    assert ev.facts["model"] == "garch"
    assert float(ev.facts["sigma_24h"]) == pytest.approx(sigma, rel=1e-10)
    assert ev.quantiles is not None
    expected = [sigma * float(norm.ppf(p)) for p in (0.05, 0.25, 0.5, 0.75, 0.95)]
    assert list(ev.quantiles.as_tuple()) == pytest.approx(expected, rel=1e-10, abs=1e-15)
    assert float(ev.facts["var_95"]) == pytest.approx(-expected[0], rel=1e-10)
    es = -sigma * float(-norm.pdf(norm.ppf(0.05)) / 0.05)
    assert float(ev.facts["cvar_95"]) == pytest.approx(es, rel=1e-10)


def test_regime_p_up_equals_hand_filter_mixture() -> None:
    data = _data()
    src = source(data)
    t = T0 + N * H
    panel = Panel.from_view(MarketView(src, t), (BTC, ETH, SOL))
    params = fit_regime(panel, spec("regime"), seeds=(0,))
    ev = RegimeAgent(spec("regime"), _params(regime=params)).run(MarketView(src, t), SOL)
    hist, i = panel.current(SOL)
    rows = regime_window(hist, i, int(spec("regime").hp("steps")))
    obs, mask = regime_observations(rows, params.obs_mean, params.obs_scale)
    hmm = params.hmm
    alpha = hmm.stationary()
    for k in range(obs.shape[0]):  # pętla ręczna: przejście, emisja, normalizacja
        pred = alpha if k == 0 else alpha @ hmm.transmat
        if mask[k]:
            dens = np.asarray(
                [
                    multivariate_normal(mean=hmm.means[j], cov=hmm.covars[j]).pdf(obs[k])
                    for j in range(hmm.n_states)
                ]
            )
            pred = pred * dens
        alpha = pred / pred.sum()
    p_up = float((alpha @ hmm.transmat) @ np.asarray(params.p_up_state))
    assert ev.p_up == pytest.approx(p_up, abs=1e-12)
    labels = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
    assert ev.regime_view == labels[int(np.argmax(alpha))]
    for label, prob in zip(labels, alpha, strict=True):
        assert float(ev.facts[f"prob_{label}"]) == pytest.approx(float(prob), abs=1e-12)


def test_historical_p_up_and_quantiles_from_analogs() -> None:
    src = source(
        {
            p: bars_from_returns(noise_returns(N, seed=i), seed=i)
            for i, p in enumerate((BTC, ETH, SOL))
        }
    )
    t = T0 + N * H
    panel = Panel.from_view(MarketView(src, t), (BTC, ETH, SOL))
    ev = HistoricalAgent(spec("historical"), None, (BTC, ETH, SOL)).evaluate(panel, ETH)
    analogs = find_analogs(panel, ETH, panel.current(ETH)[1], spec("historical"))
    k = len(analogs.returns)
    ups = sum(1 for x in analogs.returns if x > 0)
    assert k == int(spec("historical").hp("k"))
    assert ev.p_up == (ups + 1) / (k + 2)
    assert ev.quantiles is not None
    ref = np.percentile(analogs.returns, [5, 25, 50, 75, 95], method="linear")
    assert list(ev.quantiles.as_tuple()) == pytest.approx(ref.tolist(), abs=1e-15)
    assert ev.facts["k"] == k
    assert ev.facts["n_up"] == ups


@pytest.mark.parametrize("drift", [0.0, 0.0004, -0.0003])
def test_baseline_freq_equals_counting_loop(drift: float) -> None:
    bars = (
        _data()[BTC]
        if drift == 0.0
        else bars_from_returns(noise_returns(N, seed=9, sigma=0.01, drift=drift), seed=9)
    )
    src = source({BTC: bars})
    t = T0 + N * H
    ev = BaselineFreqAgent(spec("baseline_freq")).run(MarketView(src, t), BTC)
    closes = [b.close for b in bars]
    ups = windows = 0
    for i in range(len(closes) - 24):  # okno i → i + 24 zakończone przed as_of
        windows += 1
        ups += math.log(closes[i + 24] / closes[i]) > 0
    assert ev.facts["n_windows"] == windows
    assert ev.facts["n_up"] == ups
    assert ev.p_up == (ups + 1) / (windows + 2)
    if drift:
        assert ups * 2 != windows  # przypadek, w którym poprawka Laplace'a zmienia wynik


def test_no_evidence_without_candle_closed_at_as_of() -> None:
    """Brak świecy w ostatniej godzinie (luka, opóźniony ingest) = brak dowodu każdego agenta,
    nigdy dowód ze starszych danych."""
    data = _data()
    gap = {p: [b for b in bars if b.ts_ms != T0 + (N - 1) * H] for p, bars in data.items()}
    src = source(gap)
    t = T0 + N * H
    panel = Panel.from_view(MarketView(src, t), (BTC, ETH, SOL))
    params = _params(risk=NORMAL_RISK, regime=fit_regime(panel, spec("regime"), seeds=(0,)))
    agents = [
        RiskAgent(spec("risk"), params),
        RegimeAgent(spec("regime"), params),
        HistoricalAgent(spec("historical"), None, (BTC, ETH, SOL)),
        BaselineFreqAgent(spec("baseline_freq")),
    ]
    for agent in agents:
        with pytest.raises(InsufficientDataError, match="brak świecy"):
            agent.evaluate(panel, ETH)
        # Godzinę wcześniej świeca jest, więc dowód powstaje (test nie przechodzi „na pustych”).
        agent.evaluate(panel.until(t - H), ETH)


def test_risk_sees_move_across_gap_and_waits_24h_after_gap() -> None:
    """Spadek ceny w czasie luki (3 h bez świec) wchodzi do GARCH jako jeden zwrot; w ciągu
    24 h po luce agent Ryzyko nie wydaje dowodu (uwaga recenzji automatycznej do PR E7)."""
    base = noise_returns(N, seed=21, sigma=0.004)
    crash = list(base)
    gap_end = N - 30
    crash[gap_end] = -0.10  # zwrot godziny po luce: spadek o ok. 10% w czasie luki
    removed = {T0 + h * H for h in range(gap_end - 3, gap_end)}  # 3 godziny bez świec
    with_crash = [b for b in bars_from_returns(crash, seed=21) if b.ts_ms not in removed]
    without = [b for b in bars_from_returns(base, seed=21) if b.ts_ms not in removed]
    agent = RiskAgent(spec("risk"), _params(risk=NORMAL_RISK))
    soon = T0 + (gap_end + 5) * H
    with pytest.raises(InsufficientDataError, match="luka"):
        agent.run(MarketView(source({ETH: with_crash}), soon), ETH)
    later = T0 + (gap_end + 26) * H
    a = agent.run(MarketView(source({ETH: with_crash}), later), ETH)
    b = agent.run(MarketView(source({ETH: without}), later), ETH)
    assert float(a.facts["sigma_24h"]) > 1.5 * float(b.facts["sigma_24h"])
