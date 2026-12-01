"""Właściwości agentów na danych syntetycznych (bramka G7p, kryterium dosłownie z testy.md 3a).

- **Trend wzrostowy → `p_up` > 0,5** (agent Trend i agent Historyczny): agent skalibrowany na
  historii z trwałymi trendami (decyzja właściciela 1.12.2026: kryterium sprawdza mechanizm na
  syntetycznej historii; parametry z prawdziwych danych są raportowane osobno, uczciwie);
  symetrycznie trend spadkowy → `p_up` < 0,5.
- **Skok zmienności → szersze kwantyle** (agenci z kwantylami: Ryzyko, Historyczny) **i zmiana
  reżimu** (agent Reżim: przed skokiem reżim spokojny, po skoku `high_volatility` albo `crisis`).
- **Analogie tylko sprzed `as_of`** z odstępem równym horyzontowi (agent Historyczny): każda
  analogia ma wynik znany w chwili oceny (`as_of_analogii + 24 h ≤ as_of`).
- **Stabilność etykiet reżimów** po ponownym dopasowaniu HMM (inne ziarna, dłuższa historia).

Każdy wytworzony dowód przechodzi walidację schematem Evidence v1 (`check_evidence`).
Przykłady Hypothesis deterministyczne (derandomize): bramka na `main` daje zawsze ten sam wynik.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Sequence
from functools import cache

import numpy as np
from ag_helpers import (
    BTC,
    DAY,
    ETH,
    SOL,
    T0,
    H,
    analog_violations,
    bars_from_returns,
    check_evidence,
    noise_returns,
    real_series_source,
    source,
    spec,
    trending_returns,
)
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from goatcash.agents.api import (
    NORMAL_RISK,
    AgentParams,
    HistoricalAgent,
    Panel,
    RegimeAgent,
    RegimeParams,
    RiskAgent,
    TrendAgent,
    find_analogs,
    fit_regime,
    fit_trend,
)
from goatcash.features.api import InMemoryRefSource, MarketView, Pair, RefBar

PROPS = settings(
    max_examples=25,
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
TRAIN_PAIRS = (BTC, ETH, Pair("DOGE", "USDT"))
TRAIN_HOURS = 24 * 360
# Historia reżimów większa (6 par × 720 dni ≈ 4300 obserwacji dobowych; na prawdziwych danych
# ok. 28 tys.): na ok. 1000 obserwacjach EM z różnych startów trafiał w różne maksima lokalne.
REGIME_PAIRS = tuple(Pair(f"R{i}", "USDT") for i in range(6))
REGIME_HOURS = 24 * 720
CALM = ("trend_up", "trend_down", "range")
WILD = ("high_volatility", "crisis")


def _params(**sections: object) -> AgentParams:
    return AgentParams(data_hash="test", cutoff="test", code_version="test", **sections)  # type: ignore[arg-type]


# ---------------------------------------------------------------- historia do kalibracji


@cache
def trend_history() -> dict[Pair, list[RefBar]]:
    """Historia z trwałymi trendami (3 pary), na której Trend i Historyczny uczą się momentum."""
    return {
        p: bars_from_returns(trending_returns(TRAIN_HOURS, seed=100 + i), seed=100 + i)
        for i, p in enumerate(TRAIN_PAIRS)
    }


@cache
def trend_params() -> AgentParams:
    src = source(trend_history())
    panel = Panel.from_view(MarketView(src, T0 + TRAIN_HOURS * H), TRAIN_PAIRS)
    return _params(trend=fit_trend(panel, spec("trend")))


def regime_returns(n: int, seed: int, segment: int = 240) -> list[float]:
    """Odcinki po 10 dni: spokojne z trendem w górę, w dół, bez trendu, zmienne i panika."""
    rng = random.Random(seed)
    states = [(0.0012, 0.004), (-0.0012, 0.004), (0.0, 0.004), (0.0, 0.016), (-0.004, 0.024)]
    out: list[float] = []
    mu, sigma = states[2]
    for i in range(n):
        if i % segment == 0:
            mu, sigma = states[rng.randrange(len(states))]
        out.append(rng.gauss(mu, sigma))
    return out


@cache
def regime_history() -> dict[Pair, list[RefBar]]:
    return {
        p: bars_from_returns(regime_returns(REGIME_HOURS, seed=300 + i), seed=300 + i)
        for i, p in enumerate(REGIME_PAIRS)
    }


@cache
def regime_params(seeds: tuple[int, ...] = (0, 1, 2), hours: int = REGIME_HOURS) -> RegimeParams:
    src = source({p: b[:hours] for p, b in regime_history().items()})
    panel = Panel.from_view(MarketView(src, T0 + hours * H), REGIME_PAIRS)
    return fit_regime(panel, spec("regime"), seeds=seeds)


def _with_tail(
    history: dict[Pair, list[RefBar]], pair: Pair, returns: Sequence[float], seed: int
) -> tuple[InMemoryRefSource, int]:
    """Historia uczenia + nowa para z podanymi zwrotami po jej końcu; zwraca źródło i koniec."""
    hours = max((len(b) for b in history.values()), default=TRAIN_HOURS)
    start = T0 + hours * H
    data = dict(history)
    data[pair] = bars_from_returns(returns, start_ms=start, seed=seed)
    return source(data), start + len(returns) * H


# ---------------------------------------------------------------- trend → p_up


@settings(PROPS, max_examples=100)
@given(
    seed=st.integers(0, 10_000),
    drift=st.floats(0.001, 0.002),
    sigma=st.floats(0.0005, 0.003),
    up=st.booleans(),
)
def test_trend_agent_uptrend_p_up_above_half(
    seed: int, drift: float, sigma: float, up: bool
) -> None:
    """Idealny trend (tabela testów E7): dryf dominuje nad szumem, ruch dryfu w 24 h
    ≥ 1,6 odchylenia szumu z 24 h (drift · 24 / (σ · √24) ≥ 0,001 · √24 / 0,003). Przy słabszym
    dryfie losowa ścieżka „trendu” potrafi skończyć się odbiciem, a wtedy wskaźniki trendu
    (nachylenie EMA 50 z 24 h) słusznie pokazują inny kierunek (pomiar 1.12.2026: 0 błędów
    na 400 idealnych trendach, błędy przy dryfie 0,0008 i σ 0,004)."""
    sign = 1.0 if up else -1.0
    returns = noise_returns(24 * 30, seed=seed, sigma=sigma) + noise_returns(
        24 * 20, seed=seed + 1, sigma=sigma, drift=sign * drift
    )
    src, end = _with_tail({}, SOL, returns, seed)
    agent = TrendAgent(spec("trend"), trend_params())
    ev = check_evidence(agent.run(MarketView(src, end), SOL))
    assert ev.p_up is not None
    if up:
        assert ev.p_up > 0.5
    else:
        assert ev.p_up < 0.5


def test_historical_agent_trend_direction_statistical() -> None:
    """Agent Historyczny (kNN) to metoda statystyczna: kierunek trendu trafia zwykle, nie zawsze.

    Kryterium „trend wzrostowy → p_up > 0,5” dotyczy agenta Trend (test wyżej, każdy przykład);
    tu sprawdzamy dodatkowo, że analogie z historii z trwałymi trendami dają właściwy kierunek
    w co najmniej 80% z 40 ustalonych scenariuszy (pomiar 1.12.2026: 93–97%).
    """
    hits = 0
    total = 0
    for seed in range(20):
        for up in (True, False):
            sign = 1.0 if up else -1.0
            returns = noise_returns(24 * 30, seed=seed, sigma=0.006) + noise_returns(
                24 * 20, seed=seed + 1, sigma=0.006, drift=sign * 0.0012
            )
            src, end = _with_tail(trend_history(), SOL, returns, seed)
            agent = HistoricalAgent(spec("historical"), None, (*TRAIN_PAIRS, SOL))
            ev = check_evidence(agent.run(MarketView(src, end), SOL))
            assert ev.p_up is not None
            hits += (ev.p_up > 0.5) == up
            total += 1
    assert total == 40
    assert hits / total >= 0.8, hits


# ---------------------------------------------------------------- skok zmienności


def _width(q: tuple[float, ...]) -> float:
    return q[4] - q[0]


def garch_then_jump(seed: int, n: int, factor: float, after: int) -> list[float]:
    """Zwroty z procesu GARCH(1,1) (skupienia zmienności jak na rynku), potem `after` godzin
    skoku: |r| = factor · σ_bezwarunkowe · (1 + |z|), znaki naprzemienne (skok zrealizowany)."""
    rng = random.Random(seed)
    omega, alpha, beta = 1e-6, 0.08, 0.9
    s2 = omega / (1 - alpha - beta)
    out: list[float] = []
    for _ in range(n):
        r = math.sqrt(s2) * rng.gauss(0, 1)
        out.append(r)
        s2 = omega + alpha * r * r + beta * s2
    sd = math.sqrt(omega / (1 - alpha - beta))
    out += [(-1) ** k * factor * sd * (1 + abs(rng.gauss(0, 1))) for k in range(after)]
    return out


@PROPS
@given(seed=st.integers(0, 10_000), factor=st.floats(2.0, 8.0), after=st.integers(6, 72))
def test_risk_agent_vol_jump_widens_quantiles(seed: int, factor: float, after: int) -> None:
    jump_at = 1200
    returns = garch_then_jump(seed, jump_at, factor, after)
    src = source({SOL: bars_from_returns(returns, seed=seed)})
    agent = RiskAgent(spec("risk"), _params(risk=NORMAL_RISK))
    before = check_evidence(agent.run(MarketView(src, T0 + jump_at * H), SOL))
    later = check_evidence(agent.run(MarketView(src, T0 + (jump_at + after) * H), SOL))
    assert before.quantiles is not None
    assert later.quantiles is not None
    assert _width(later.quantiles.as_tuple()) > _width(before.quantiles.as_tuple())
    assert float(later.facts["var_95"]) > float(before.facts["var_95"])
    assert float(later.facts["cvar_95"]) > float(later.facts["var_95"]) > 0


def _calm_then_jump(seed: int, factor: float, days_after: int) -> tuple[list[float], int]:
    calm = noise_returns(24 * 40, seed=seed, sigma=0.004)
    wild = noise_returns(24 * days_after, seed=seed + 1, sigma=0.004 * factor)
    return calm + wild, len(calm)


@PROPS
@given(seed=st.integers(0, 10_000), factor=st.floats(4.0, 8.0), days_after=st.integers(2, 5))
def test_regime_agent_vol_jump_changes_regime(seed: int, factor: float, days_after: int) -> None:
    returns, jump_at = _calm_then_jump(seed, factor, days_after)
    src, end = _with_tail(regime_history(), SOL, returns, seed)
    start = T0 + REGIME_HOURS * H
    agent = RegimeAgent(spec("regime"), _params(regime=regime_params()))
    before = check_evidence(agent.run(MarketView(src, start + jump_at * H), SOL))
    after = check_evidence(agent.run(MarketView(src, end), SOL))
    assert before.regime_view in CALM
    assert after.regime_view in WILD
    assert before.regime_view != after.regime_view


@PROPS
@given(seed=st.integers(0, 10_000), factor=st.floats(4.0, 8.0), days_after=st.integers(2, 5))
def test_historical_agent_vol_jump_widens_quantiles(
    seed: int, factor: float, days_after: int
) -> None:
    returns, jump_at = _calm_then_jump(seed, factor, days_after)
    src, end = _with_tail(regime_history(), SOL, returns, seed)
    start = T0 + REGIME_HOURS * H
    agent = HistoricalAgent(spec("historical"), None, (*REGIME_PAIRS, SOL))
    before = check_evidence(agent.run(MarketView(src, start + jump_at * H), SOL))
    after = check_evidence(agent.run(MarketView(src, end), SOL))
    assert before.quantiles is not None
    assert after.quantiles is not None
    assert _width(after.quantiles.as_tuple()) > _width(before.quantiles.as_tuple())


# ---------------------------------------------------------------- analogie tylko sprzed as_of


REAL_PAIRS = (BTC, ETH, SOL, Pair("DOGE", "USDT"), Pair("APT", "USDT"))


def _real_first() -> int:
    src = real_series_source()
    return min(
        b.ts_ms
        for p in src.pairs()
        for b in src.ref_bars(p, close_until_ms=2**62, known_at_ms=None)
    )


def test_historical_analogs_only_before_as_of() -> None:
    """60 losowych chwil (ziarno stałe) na prawdziwych danych, połowa na pełnej godzinie."""
    first = _real_first()
    rng = random.Random(7)
    counts: Counter[str] = Counter()
    agent = HistoricalAgent(spec("historical"), None, REAL_PAIRS)
    for k in range(60):
        if k % 2 == 0:
            t = first + rng.randint(50 * 24, 82 * 24) * H
        else:
            t = rng.randint(first + 50 * 24 * H, first + 82 * 24 * H)
        counts["full" if t % H == 0 else "any"] += 1
        ev = check_evidence(agent.run(MarketView(real_series_source(), t), rng.choice(REAL_PAIRS)))
        assert analog_violations(ev) == [], t
    assert counts["full"] >= 30
    assert counts["any"] >= 25


def test_find_analogs_on_untruncated_panel_uses_only_known_outcomes() -> None:
    """Druga warstwa ochrony (audyt E7, mutacja „analogia kończąca się po as_of” przeżyła):
    agent dostaje panel obcięty do as_of, więc zwrot analogii z przyszłości jest NaN; tu panel
    jest pełny (do końca danych), a chwila oceny i leży w środku. Wynik analogii musi być znany
    w chwili oceny: as_of analogii + 24 h ≤ as_of oceny, mimo że panel zna już przyszłe ceny."""
    src = real_series_source()
    pairs = sorted(src.pairs())
    first = _real_first()
    full = Panel.from_view(MarketView(src, first + 82 * DAY), pairs)
    agent_spec = spec("historical")
    rng = random.Random(11)
    checked = 0
    for _ in range(40):
        pair = rng.choice(pairs)
        hist = full.history(pair)
        i = rng.randint(50 * 24, 80 * 24)
        if not math.isfinite(float(hist.close[i])):
            continue
        t = hist.as_of_ms(i)
        found = find_analogs(full, pair, i, agent_spec)
        assert max(found.as_of_ms) + DAY <= t, (pair, t)
        checked += 1
    assert checked >= 30


# ---------------------------------------------------------------- stabilność etykiet reżimów


def _views(
    params: RegimeParams, src: InMemoryRefSource, moments: Sequence[int]
) -> list[str | None]:
    agent = RegimeAgent(spec("regime"), _params(regime=params))
    out: list[str | None] = []
    for t in moments:
        out.append(check_evidence(agent.run(MarketView(src, t), REGIME_PAIRS[1])).regime_view)
    return out


def test_regime_labels_stable_after_refit() -> None:
    base = regime_params()
    other_seeds = regime_params(seeds=(3, 4, 5))
    shorter = regime_params(hours=REGIME_HOURS - 24 * 90)
    src = source(regime_history())
    moments = [T0 + d * DAY for d in range(200, 720, 5)]
    ref = _views(base, src, moments)
    for refit in (other_seeds, shorter):
        got = _views(refit, src, moments)
        agree = sum(a == b for a, b in zip(ref, got, strict=True)) / len(ref)
        assert agree >= 0.9, agree
    # Etykiety po średniej i wariancji: dwie największe wariancje = zmienne reżimy.
    var = base.hmm.covars[:, 0, 0]
    labels = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
    wild = {labels[int(i)] for i in np.argsort(-var)[:2]}
    assert wild == {"high_volatility", "crisis"}
    mu = base.hmm.means[:, 0]
    assert mu[labels.index("trend_up")] > mu[labels.index("range")] > mu[labels.index("trend_down")]
    assert mu[labels.index("crisis")] < mu[labels.index("high_volatility")]
    assert math.isfinite(base.loglik)
