"""Ablacje i udział Shapleya agentów (bramka G9, E9-4; karta E9, punkt 9).

- efektywność: Σ φ_i = Brier bez agentów − Brier ze wszystkimi (dokładnie i Monte Carlo);
- dwóch agentów: φ = przeliczenie ręczne ze wzoru na wartościach koalicji z niezależnych
  przebiegów walk-forward;
- agent z sygnałem (trend w danych syntetycznych) ma największy dodatni udział, a szum
  (regime: p wokół 0,5 bez związku z wynikiem) udział bliski zera;
- ablacja: pogorszenie bez agenta = Brier(bez niego) − Brier(wszyscy), punkty odniesienia
  nigdy nie są usuwane.
"""

from __future__ import annotations

import math
from functools import cache

import pytest
from fu_helpers import RULES, T0, synthetic_settlements

from goatcash.fusion._impl import ablation as ab
from goatcash.fusion._impl.ablation import ablate, final_predictions, restrict
from goatcash.fusion.api import FusionConfig, Row, build_rows, run_on_rows
from goatcash.ledger.api import DAY_MS

CFG = FusionConfig(warmup_days=120, refit_days=30)
DAYS = 360
UNTIL = T0 + DAYS * DAY_MS


@cache
def _rows() -> tuple[Row, ...]:
    return tuple(build_rows(synthetic_settlements(days=DAYS, seed=4)))


@cache
def _full() -> ab.Ablation:
    return ablate(list(_rows()), until_ms=UNTIL, rules=RULES, config=CFG)


def test_efficiency_exact() -> None:
    res = _full()
    assert res.method == "exact"
    assert set(res.agents) == {"historical", "ml_forecaster", "regime", "trend"}
    assert math.fsum(res.shapley.values()) == pytest.approx(
        res.brier_none - res.brier_all, abs=1e-12
    )


def test_signal_agent_dominates_noise() -> None:
    res = _full()
    assert res.shapley["trend"] > 0
    assert res.shapley["trend"] == max(res.shapley.values())
    assert abs(res.shapley["regime"]) < res.shapley["trend"] / 5
    assert res.delta["trend"] > 0  # bez agenta z sygnałem ocena łączna jest gorsza
    assert "## Ablacje" in ab.markdown(res)


def _value(
    rows: list[Row], keep: frozenset[str], agents: tuple[str, ...]
) -> dict[tuple[str, int], tuple[float, int]]:
    thresholds = run_on_rows(rows, until_ms=UNTIL, rules=RULES, config=CFG).thresholds
    return final_predictions(
        run_on_rows(
            restrict(rows, keep, agents),
            until_ms=UNTIL,
            rules=RULES,
            config=CFG,
            thresholds=thresholds,
        )
    )


def test_two_agents_hand_formula() -> None:
    rows = [
        Row(
            r.asset,
            r.day,
            r.ret,
            r.y,
            {k: v for k, v in r.p.items() if k not in {"regime", "ml_forecaster"}},
            dict(r.q),
            r.regime,
        )
        for r in _rows()
    ]
    res = ablate(rows, until_ms=UNTIL, rules=RULES, config=CFG)
    agents = res.agents
    assert agents == ("historical", "trend")
    empty: frozenset[str] = frozenset()
    preds = {
        c: _value(rows, c, agents)
        for c in (empty, frozenset({"historical"}), frozenset({"trend"}), frozenset(agents))
    }
    common: set[tuple[str, int]] = set(preds[empty])
    for p in preds.values():
        common &= set(p)
    keys = sorted(common)
    v = {c: math.fsum((p[k][0] - p[k][1]) ** 2 for k in keys) / len(keys) for c, p in preds.items()}
    e, h, t, both = empty, frozenset({"historical"}), frozenset({"trend"}), frozenset(agents)
    assert res.shapley["trend"] == pytest.approx(
        0.5 * ((v[e] - v[t]) + (v[h] - v[both])), abs=1e-12
    )
    assert res.shapley["historical"] == pytest.approx(
        0.5 * ((v[e] - v[h]) + (v[t] - v[both])), abs=1e-12
    )
    assert res.delta["trend"] == pytest.approx(v[h] - v[both], abs=1e-12)


def test_monte_carlo_keeps_efficiency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ab, "EXACT_MAX", 1)
    res = ablate(list(_rows()), until_ms=UNTIL, rules=RULES, config=CFG, permutations=12)
    assert res.method == "monte_carlo"
    assert math.fsum(res.shapley.values()) == pytest.approx(
        res.brier_none - res.brier_all, abs=1e-12
    )


def test_restrict_keeps_baselines() -> None:
    rows = list(_rows())[:50]
    out = restrict(rows, frozenset(), ("trend", "regime", "historical", "ml_forecaster"))
    for r in out:
        assert {"baseline_50", "baseline_freq"} <= set(r.p)
        assert not {"trend", "regime", "historical", "ml_forecaster"} & set(r.p)
        assert "risk" in r.q  # agent tylko z kwantylami nie jest kandydatem p_up
