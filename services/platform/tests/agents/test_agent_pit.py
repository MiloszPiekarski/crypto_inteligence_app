"""Brak zaglądania w przyszłość agentów (bramka G7p; tabela testów E7, „Point-in-time”).

Dla 200 losowych chwil t (ziarno stałe, połowa dokładnie na pełnej godzinie, połowa dowolnie):
dowód każdego z 10 agentów (od E7 pełnego) z danych **obciętych do t** (źródło bez świec
zamkniętych po t, jak replay)
= dowód z **pełnych danych** w chwili t (panel całej historii obcięty do t, droga kalibracji
walk-forward), bit w bit (tekst JSON treści), albo w obu przypadkach brak dowodu. Dane:
prawdziwa cena referencyjna z kaset E4 (5 par × 2000 h, z lukami giełd), parametry agentów
stałe (dopasowane na tych danych). Do tego: zmiana danych po t nie zmienia dowodu w t
i mutacje (panel nieobcięty, wynik analogii nieznany w t) są wykrywane.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from functools import cache

import numpy as np
import pytest
from ag_helpers import (
    BTC,
    ETH,
    SOL,
    H,
    analog_violations,
    check_evidence,
    real_series_source,
    source,
    spec,
)

from goatcash.agents._impl import agents as agents_impl
from goatcash.agents.api import (
    NORMAL_RISK,
    Agent,
    AgentParams,
    Evidence,
    InsufficientDataError,
    PairHistory,
    Panel,
    build_agents,
    fit_regime,
    fit_trend,
    load_registry,
)
from goatcash.features.api import InMemoryRefSource, MarketView, Pair, RefBar

PAIRS = (BTC, ETH, SOL, Pair("DOGE", "USDT"), Pair("APT", "USDT"))
N_MOMENTS = 200


@cache
def _bars() -> dict[Pair, list[RefBar]]:
    src = real_series_source()
    return {p: list(src.ref_bars(p, close_until_ms=2**62, known_at_ms=None)) for p in PAIRS}


@cache
def _bounds() -> tuple[int, int]:
    ts = [b.ts_ms for bars in _bars().values() for b in bars]
    return min(ts), max(ts) + H


@cache
def _full_panel() -> Panel:
    _, end = _bounds()
    return Panel.from_view(MarketView(source(_bars()), end), PAIRS)


@cache
def _params() -> AgentParams:
    panel = _full_panel()
    return AgentParams(
        data_hash="pit",
        cutoff="pit",
        code_version="pit",
        trend=fit_trend(panel, spec("trend")),
        risk=NORMAL_RISK,
        regime=fit_regime(panel, spec("regime"), seeds=(0,)),
    )


def _agents() -> tuple[Agent, ...]:
    built = build_agents(load_registry(), _params(), PAIRS)
    # E8: model ML bez artefaktu jest wyłączony z powodem (testy agenta ML: tests/ml).
    assert set(built.disabled) == {"ml_forecaster", "ml_forecaster_4h", "ml_forecaster_7d"}
    # E7 pełne: + mean_reversion, levels, 2 punkty odniesienia, derivatives (bez danych
    # derywatów w kasetach: brak dowodu w obu drogach)
    assert len(built.agents) == 11
    return built.agents


def _truncated(t: int, bars: Mapping[Pair, Sequence[RefBar]] | None = None) -> InMemoryRefSource:
    """Źródło tylko ze świecami zamkniętymi najpóźniej w t (dane obcięte do t)."""
    data = bars if bars is not None else _bars()
    return source({p: [b for b in bs if b.ts_ms + H <= t] for p, bs in data.items()})


def _text(ev: Evidence | None) -> str | None:
    return None if ev is None else json.dumps(ev.content(), sort_keys=True)


def _evaluate(agent: Agent, panel: Panel, pair: Pair) -> Evidence | None:
    try:
        return check_evidence(agent.evaluate(panel, pair))
    except InsufficientDataError:
        return None


def _moments() -> list[tuple[int, Pair]]:
    """200 losowych chwil (ziarno stałe): połowa dokładnie na pełnej godzinie (przypadek na
    żywo, lekcja audytu E5), połowa dowolnie, także w środku godziny; pary losowo."""
    first, end = _bounds()
    lo_h, hi_h = 30 * 24, (end - first) // H
    rng = random.Random(20261201)
    out: list[tuple[int, Pair]] = []
    for k in range(N_MOMENTS):
        if k % 2 == 0:
            t = first + rng.randint(lo_h, hi_h) * H
        else:
            t = rng.randint(first + lo_h * H, end)
        out.append((t, rng.choice(PAIRS)))
    return out


def _check_moment(t: int, pair: Pair, counts: Counter[str]) -> list[str]:
    replay = Panel.from_view(MarketView(_truncated(t), t), PAIRS)
    full = _full_panel().until(t)
    diffs: list[str] = []
    for agent in _agents():
        a = _evaluate(agent, replay, pair)
        b = _evaluate(agent, full, pair)
        counts["evidence" if a is not None else "no_evidence"] += 1
        if _text(a) != _text(b):
            diffs.append(agent.name)
    return diffs


def test_replay_truncated_equals_full_data() -> None:
    counts: Counter[str] = Counter()
    failures: list[tuple[int, str, list[str]]] = []
    for t, pair in _moments():
        counts["full_hour" if t % H == 0 else "inside_hour"] += 1
        diffs = _check_moment(t, pair, counts)
        if diffs:
            failures.append((t, str(pair), diffs))
    assert failures == []
    # Przypadki brzegowe policzone jawnie (pełne godziny) i test nie przechodzi „na pustych”.
    assert counts["full_hour"] >= N_MOMENTS // 2
    assert counts["inside_hour"] >= N_MOMENTS // 2 - 5
    assert counts["evidence"] >= N_MOMENTS * 6 * 0.8, counts


def test_run_from_marketview_equals_evaluate() -> None:
    first, _ = _bounds()
    for h in (52 * 24, 60 * 24 + 7, 80 * 24):
        t = first + h * H
        view = MarketView(_truncated(t), t)
        for agent in _agents():
            if agent.name == "derivatives":  # bez danych derywatów w kasetach: brak dowodu
                with pytest.raises(InsufficientDataError):
                    agent.run(view, ETH)
                continue
            ran = check_evidence(agent.run(view, ETH))
            assert _text(ran) == _text(agent.evaluate(Panel.from_view(view, PAIRS), ETH))


def test_future_data_does_not_change_evidence() -> None:
    first, end = _bounds()
    t = first + 60 * 24 * H
    rng = random.Random(7)
    changed = {
        p: [
            replace(
                b,
                close=b.close * (1 + rng.uniform(-0.05, 0.05)),
                high=b.high * 1.06,
                low=b.low * 0.94,
            )
            if b.ts_ms + H > t
            else b
            for b in bars
        ]
        for p, bars in _bars().items()
    }
    a = Panel.from_view(MarketView(source(_bars()), end), PAIRS).until(t)
    b = Panel.from_view(MarketView(source(changed), end), PAIRS).until(t)
    for agent in _agents():
        for pair in PAIRS:
            assert _text(_evaluate(agent, a, pair)) == _text(_evaluate(agent, b, pair)), agent.name


# ---------------------------------------------------------------- mutacje


def _mutant_moments() -> list[tuple[int, Pair]]:
    first, _ = _bounds()
    return [(first + h * H, p) for h in range(40 * 24, 80 * 24, 97) for p in (BTC, ETH)]


def test_mutation_untruncated_panel_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    # Mutacja: `Panel.until` zapomina obciąć historii (agent widzi dane po t).
    def leaky_until(self: Panel, t_ms: int) -> Panel:
        return Panel(t_ms, self.histories)

    monkeypatch.setattr(Panel, "until", leaky_until)
    counts: Counter[str] = Counter()
    detected = sum(bool(_check_moment(t, p, counts)) for t, p in _mutant_moments())
    assert detected > 0


def test_mutation_analog_outcome_unknown_at_as_of_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    # Mutacja: analogie bez odstępu równego horyzontowi i z „wynikiem” liczonym z ostatniej
    # znanej ceny, gdy prawdziwy wynik nie był jeszcze znany. Test analogii musi to wykryć.
    original: Callable[[PairHistory, int], np.ndarray] = PairHistory.forward_log_returns

    def lenient(self: PairHistory, steps: int = 24) -> np.ndarray:
        out = original(self, steps)
        last = self.close[-1]
        tail = np.isnan(out) & np.isfinite(self.close)
        out[tail] = np.log(last / self.close[tail])
        return out

    monkeypatch.setattr(PairHistory, "forward_log_returns", lenient)
    monkeypatch.setattr(agents_impl, "HORIZON_MS", 0)
    first, _ = _bounds()
    t = first + 60 * 24 * H
    agent = next(a for a in _agents() if a.name == "historical")
    ev = agent.run(MarketView(_truncated(t), t), ETH)
    assert analog_violations(ev) != []  # test analogii (test_agent_properties) to wykrywa
    assert ev.facts  # dowód powstał, więc tylko test analogii może to wykryć
