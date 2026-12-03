"""Właściwości fuzji (G9p, check `fusion-properties`; Hypothesis).

Kryterium G9p: zgodni agenci → wynik po tej samej stronie; agent z wagą 0 bez wpływu; wynik
w [0, 1]. Interpretacja (decyzja właściciela 03.12.2026, P2, karta E9): „ta sama strona”
dotyczy rdzenia σ(Σ w logit p) z wagami ≥ 0 bez wyrazu wolnego; wynik końcowy po kalibracji
izotonicznej jest w [0,01; 0,99] i niemalejący względem rdzenia (kalibracja może przesunąć go
przez 0,5, bo częstość wzrostów ≠ 0,5). Agent bez wagi w walk-forward: zmiana jego prognoz
nie zmienia żadnej oceny fuzji.
"""

from __future__ import annotations

import itertools
from dataclasses import replace

import numpy as np
from fu_helpers import RULES, synthetic_settlements
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from goatcash.fusion.api import (
    W_MAX,
    FusionConfig,
    FusionModel,
    build_rows,
    fit_calibration,
    fit_pool,
    pool,
    run_fusion,
)
from goatcash.ledger.api import DAY_MS, Settlement

AGENTS = ["a", "b", "c", "d", "e"]
probs = st.floats(0.0, 1.0, allow_nan=False)
weights_st = st.dictionaries(st.sampled_from(AGENTS), st.floats(0.0, W_MAX), max_size=5)
SETTINGS = settings(max_examples=400, deadline=None)
# Bliżej 0,5 niż 1e-9 wynik σ(z) przy z rzędu 1e-16 nie jest odróżnialny od 0,5 w float64
# (ograniczenie arytmetyki, nie fuzji); dowody agentów nie mają takiej rozdzielczości.
EPS = 1e-9


@SETTINGS
@given(
    ps=st.dictionaries(st.sampled_from(AGENTS), st.floats(0.5 + EPS, 1.0), min_size=1),
    weights=weights_st,
)
def test_agreeing_up_gives_up(ps: dict[str, float], weights: dict[str, float]) -> None:
    present = sum(w for a, w in weights.items() if a in ps)
    assume(present > 1e-3)
    assert pool(ps, weights) > 0.5


@SETTINGS
@given(
    ps=st.dictionaries(st.sampled_from(AGENTS), st.floats(0.0, 0.5 - EPS), min_size=1),
    weights=weights_st,
)
def test_agreeing_down_gives_down(ps: dict[str, float], weights: dict[str, float]) -> None:
    present = sum(w for a, w in weights.items() if a in ps)
    assume(present > 1e-3)
    assert pool(ps, weights) < 0.5


@SETTINGS
@given(ps=st.dictionaries(st.sampled_from(AGENTS), st.just(0.5), min_size=1), weights=weights_st)
def test_all_neutral_gives_half(ps: dict[str, float], weights: dict[str, float]) -> None:
    assert pool(ps, weights) == 0.5


@SETTINGS
@given(ps=st.dictionaries(st.sampled_from(AGENTS), probs), weights=weights_st, extra=probs)
def test_zero_weight_agent_has_no_effect(
    ps: dict[str, float], weights: dict[str, float], extra: float
) -> None:
    base = pool(ps, weights)
    # agent z wagą 0 (z dowodem) i agent spoza wag (z dowodem) nie zmieniają wyniku
    assert pool({**ps, "zero": extra}, {**weights, "zero": 0.0}) == base
    assert pool({**ps, "outside": extra}, weights) == base


@SETTINGS
@given(ps=st.dictionaries(st.sampled_from(AGENTS), probs), weights=weights_st)
def test_core_in_unit_interval(ps: dict[str, float], weights: dict[str, float]) -> None:
    assert 0.0 <= pool(ps, weights) <= 1.0


@SETTINGS
@given(
    ps=st.dictionaries(st.sampled_from(AGENTS), st.floats(0.01, 0.98), min_size=1),
    weights=weights_st,
    bump=st.floats(0.001, 0.01),
)
def test_core_monotone_in_each_agent(
    ps: dict[str, float], weights: dict[str, float], bump: float
) -> None:
    higher = {a: min(p + bump, 0.99) for a, p in ps.items()}
    assert pool(higher, weights) >= pool(ps, weights)


@settings(max_examples=60, deadline=None)
@given(
    core=st.lists(st.floats(0.0, 1.0), min_size=5, max_size=60),
    seed=st.integers(0, 1000),
    probe=st.lists(st.floats(-1.0, 2.0), min_size=2, max_size=20),
)
def test_final_in_bounds_and_monotone(core: list[float], seed: int, probe: list[float]) -> None:
    rng = np.random.default_rng(seed)
    y = [int(v) for v in rng.integers(0, 2, len(core))]
    x, yy = fit_calibration(core, y)
    model = FusionModel({}, x, yy)
    values = [model.calibrate(v) for v in sorted(probe)]
    assert all(0.01 <= v <= 0.99 for v in values)
    assert all(b >= a for a, b in itertools.pairwise(values))


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 10_000), k=st.integers(1, 4))
def test_fitted_weights_within_bounds(seed: int, k: int) -> None:
    rng = np.random.default_rng(seed)
    z = rng.normal(0.0, 2.0, (200, k))
    y = rng.integers(0, 2, 200).astype(np.int8)
    w = fit_pool(z, y)
    assert len(w) == k
    assert all(0.0 <= v <= W_MAX for v in w)


def _flip_agent(settlements: list[Settlement], agent: str) -> list[Settlement]:
    out: list[Settlement] = []
    for s in settlements:
        if s.forecast.key.agent == agent and s.forecast.p_up is not None:
            out.append(replace(s, forecast=replace(s.forecast, p_up=1.0 - s.forecast.p_up)))
        else:
            out.append(s)
    return out


def test_unselected_agent_has_no_effect_on_walk_forward() -> None:
    """Agent `regime` (szum) nie przechodzi reguły P1, więc odwrócenie jego `p_up` nie
    zmienia żadnej oceny fuzji ani wyboru agentów."""
    data = synthetic_settlements(days=400, seed=1)
    cfg = FusionConfig(warmup_days=120, refit_days=30)
    a = run_fusion(data, until_ms=data[-1].forecast.key.as_of_ms + DAY_MS, rules=RULES, config=cfg)
    assert all("regime" not in f.selected for f in a.folds)
    flipped = _flip_agent(data, "regime")
    b = run_fusion(
        flipped, until_ms=data[-1].forecast.key.as_of_ms + DAY_MS, rules=RULES, config=cfg
    )
    assert [s.fused for s in a.scored] == [s.fused for s in b.scored]
    assert [f.selected for f in a.folds] == [f.selected for f in b.folds]
    assert [r.p["regime"] for r in build_rows(data)] != [r.p["regime"] for r in build_rows(flipped)]
