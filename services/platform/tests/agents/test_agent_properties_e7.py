"""Właściwości agentów E7 pełnego na danych syntetycznych (bramka G7; tabela testów E7).

- Mean Reversion: proces OU z silnym powrotem → poniżej uczciwej wartości p_up > 0,5, powyżej
  p_up < 0,5 (agent aktywny); błądzenie losowe → zwykle brak powrotu (p_up = 0,5).
- Levels: cena w kanale (odbicia od 95 i 105) → przy wsparciu p_up > 0,5, przy oporze < 0,5;
  poziomy tylko z punktów potwierdzonych przed as_of.
- baseline_persistence: częstość powtórzenia kierunku = przeliczenie ręczne; seria z trwałym
  kierunkiem → p(powtórzenie) > 0,5.
- baseline_vol: kwantyle = kwantyle empiryczne zwrotów 24 h liczone ręcznie.
- Data Quality: luki i martwy rynek blokują, skok ceny tylko flaguje.
"""

from __future__ import annotations

import math
import random
from dataclasses import replace

import numpy as np
import pytest
from ag_helpers import (
    BTC,
    T0,
    H,
    bars_from_returns,
    check_evidence,
    noise_returns,
    panel_at,
    source,
    spec,
)

from goatcash.agents.api import (
    FEATURE_INDEX,
    Agent,
    BaselinePersistenceAgent,
    BaselineVolAgent,
    DataQualityAgent,
    Evidence,
    LevelsAgent,
    MeanReversionAgent,
    Panel,
    pivot_levels,
)
from goatcash.features.api import RefBar

N = 1200


def _ou_bars(kappa: float, seed: int, n: int = N, tail: float = 0.0) -> list[RefBar]:
    """Ceny z procesu OU wokół ln 100 (σ godzinowe 0,4%); na końcu odchylenie `tail`."""
    rng = random.Random(seed)
    b = math.exp(-kappa)
    mu = math.log(100.0)
    y = mu
    out: list[float] = []
    for i in range(n):
        y = mu + (y - mu) * b + rng.gauss(0.0, 0.004)
        if i == n - 1:
            y = mu + tail
        out.append(y)
    returns = [out[0] - mu] + [out[i] - out[i - 1] for i in range(1, n)]
    return bars_from_returns(returns, seed=seed, wick=0.0005)


def _eval(agent: Agent, bars: list[RefBar]) -> Evidence:
    end = T0 + len(bars) * H
    panel = panel_at(source({BTC: bars}), end, [BTC])
    return check_evidence(agent.evaluate(panel, BTC))


def test_mean_reversion_direction_on_ou() -> None:
    """Kierunek zawsze zgodny z powrotem, gdy agent aktywny; aktywny w większości przypadków
    (warunek ADX ≤ 25 bywa niespełniony przez sam szum)."""
    agent = MeanReversionAgent(spec("mean_reversion"))
    active = 0
    for seed in range(20):
        below = _eval(agent, _ou_bars(0.15, seed, tail=-0.012))
        above = _eval(agent, _ou_bars(0.15, seed, tail=+0.012))
        for ev, up in ((below, True), (above, False)):
            assert ev.p_up is not None
            if ev.facts["active"] is True:
                active += 1
                assert float(ev.facts["half_life_hours"]) < 24
                assert (ev.p_up > 0.5) if up else (ev.p_up < 0.5)
            else:
                assert ev.p_up == 0.5
    assert active >= 32


def test_mean_reversion_random_walk_mostly_inactive() -> None:
    agent = MeanReversionAgent(spec("mean_reversion"))
    inactive = 0
    for seed in range(40):
        ev = _eval(agent, bars_from_returns(noise_returns(N, seed=seed, sigma=0.006), seed=seed))
        if ev.facts["active"] is False:
            inactive += 1
            assert ev.p_up == 0.5
    assert inactive >= 34  # test DF na 5% + warunki półokresu i ADX


@pytest.mark.parametrize("feature", ["zscore_close_168h", "rsi_14", "bb_pctb_20"])
def test_mean_reversion_nan_feature_fact_dropped(feature: str) -> None:
    """Cecha NaN w faktach (płaska cena, rozgrzewka) nie unieważnia dowodu: fakt jest pomijany,
    dowód przechodzi kontrakt Evidence v1 (agents-report 24.12.2026 padł na ValidationError)."""
    agent = MeanReversionAgent(spec("mean_reversion"))
    bars = _ou_bars(0.15, 3, tail=-0.012)
    panel = panel_at(source({BTC: bars}), T0 + len(bars) * H, [BTC])
    hist, i = panel.current(BTC)
    hist.features[i, FEATURE_INDEX[feature]] = math.nan
    ev = check_evidence(agent.evaluate(panel, BTC))
    assert feature not in ev.facts
    assert all(math.isfinite(v) for v in ev.facts.values() if isinstance(v, float))
    assert ev.p_up is not None


def _channel_bars(seed: int, n: int = N, end_at: float = 95.6) -> list[RefBar]:
    """Cena odbija się między 95 a 105 (fala trójkątna, okres 96 h, mały szum)."""
    rng = random.Random(seed)
    prices: list[float] = []
    for i in range(n):
        phase = (i % 96) / 96.0
        tri = 1.0 - 4.0 * abs(phase - 0.5)  # −1 … 1
        prices.append(100.0 + 5.0 * tri + rng.gauss(0.0, 0.15))
    prices[-1] = end_at
    logs = [math.log(p) for p in prices]
    returns = [logs[0] - math.log(100.0)] + [logs[i] - logs[i - 1] for i in range(1, n)]
    return bars_from_returns(returns, seed=seed, wick=0.0005)


@pytest.mark.parametrize("seed", range(5))
def test_levels_support_and_resistance_reactions(seed: int) -> None:
    agent = LevelsAgent(spec("levels"))
    low = _eval(agent, _channel_bars(seed, end_at=95.4))
    high = _eval(agent, _channel_bars(seed, end_at=104.6))
    assert low.facts["mode"] == "support"
    assert high.facts["mode"] == "resistance"
    assert low.p_up is not None
    assert low.p_up > 0.5
    assert high.p_up is not None
    assert high.p_up < 0.5
    assert int(low.facts["support_touches"]) > 5


def test_pivots_need_confirmation_after_as_of() -> None:
    """Szczyt w ostatnich `w` godzinach (bez potwierdzenia) nie jest poziomem."""
    lh = np.log(np.array([100.0, 101, 102, 103, 104, 110, 104, 103, 102, 101, 100, 120.0]))
    ll = lh - 0.001
    w = 2
    levels = pivot_levels(lh, ll, 0, len(lh) - 1, w, 1e-6)
    tops = [round(math.exp(lv.log_price), 3) for lv in levels]
    assert 110.0 in tops
    assert 120.0 not in tops  # ostatnia świeca: brak w świec po niej


def test_baseline_persistence_hand_formula_and_direction() -> None:
    rng = random.Random(1)
    returns: list[float] = []
    sign = 1.0
    for i in range(N):
        if i % 240 == 0 and rng.random() < 0.5:
            sign = -sign
        returns.append(rng.gauss(sign * 0.001, 0.004))
    bars = bars_from_returns(returns, seed=1)
    ev = _eval(BaselinePersistenceAgent(spec("baseline_persistence")), bars)
    close = np.array([b.close for b in bars])
    y = np.log(close)
    same = n = 0
    for i in range(24, len(y) - 24):
        back, fwd = y[i] - y[i - 24], y[i + 24] - y[i]
        if back != 0 and fwd != 0:
            n += 1
            same += (back > 0) == (fwd > 0)
    assert ev.facts["n_windows"] == n
    assert ev.facts["n_same_direction"] == same
    p_same = (same + 1) / (n + 2)
    assert p_same > 0.5
    last = y[-1] - y[-25]
    assert ev.p_up == pytest.approx(p_same if last > 0 else 1 - p_same, abs=1e-15)


def test_baseline_persistence_neutral_without_last_direction() -> None:
    """1.1.0: zmiana ceny w ostatnich 24 h dokładnie 0 (gruby krok notowań) albo brak ceny
    sprzed 24 h daje dowód neutralny z powodem w faktach, a nie brak dowodu (luka w G7)."""
    rng = random.Random(2)
    returns = [rng.gauss(0.0, 0.004) for _ in range(N)]
    bars = bars_from_returns(returns, seed=2)
    c = bars[-25].close
    flat = replace(bars[-1], close=c, high=max(bars[-1].high, c), low=min(bars[-1].low, c))
    ev = _eval(BaselinePersistenceAgent(spec("baseline_persistence")), [*bars[:-1], flat])
    assert ev.p_up == 0.5
    assert ev.facts["no_direction"] == "brak zmiany ceny w ostatnich 24 h"
    assert ev.facts["last_24h_log_return"] == 0.0
    assert int(ev.facts["n_windows"]) >= 720

    gap = [*bars[:-25], *bars[-24:]]  # brak świecy dokładnie 24 h przed bieżącą
    panel = panel_at(source({BTC: gap}), bars[-1].ts_ms + H, [BTC])
    ev_gap = check_evidence(
        BaselinePersistenceAgent(spec("baseline_persistence")).evaluate(panel, BTC)
    )
    assert ev_gap.p_up == 0.5
    assert ev_gap.facts["no_direction"] == "brak ceny sprzed 24 h"
    assert "last_24h_log_return" not in ev_gap.facts


def test_baseline_vol_hand_quantiles() -> None:
    bars = bars_from_returns(noise_returns(N, seed=4, sigma=0.01), seed=4)
    ev = _eval(BaselineVolAgent(spec("baseline_vol")), bars)
    y = np.log(np.array([b.close for b in bars]))
    fwd = y[24:] - y[:-24]
    q = np.quantile(fwd, [0.05, 0.25, 0.5, 0.75, 0.95], method="linear")
    assert ev.p_up is None
    assert ev.quantiles is not None
    assert list(ev.quantiles.as_tuple()) == pytest.approx(list(q), abs=1e-15)


def _hist(bars: list[RefBar]):
    end = T0 + len(bars) * H
    panel: Panel = panel_at(source({BTC: bars}), end, [BTC])
    return panel.current(BTC)


def test_data_quality_rules() -> None:
    dq = DataQualityAgent()
    good = bars_from_returns(noise_returns(800, seed=2, sigma=0.005), seed=2)
    assert dq.check(*_hist(good)).ok
    gaps = [b for k, b in enumerate(good) if k not in {790, 792, 794}]
    v = dq.check(*_hist(gaps))
    assert not v.ok
    assert v.missing_24h == 3
    dead = [
        *good[:770],
        *(
            RefBar(b.ts_ms, b.open, b.high, b.low, b.close, 0.0, b.ingested_at_ms)
            for b in good[770:]
        ),
    ]
    v = dq.check(*_hist(dead))
    assert not v.ok
    assert "wolumen" in v.reasons[0]
    jump = noise_returns(800, seed=2, sigma=0.005)
    jump[-1] = 0.2
    v = dq.check(*_hist(bars_from_returns(jump, seed=2)))
    assert v.ok
    assert v.flags
    assert v.last_return_sigma is not None
    assert v.last_return_sigma > 12
