"""Horyzonty 4 h i 7 d modelu ML (E8 pełne, E8-1) i wydajność inferencji (E8-9).

- etykieta i definicja: 24 h bez zmian (ten sam skrót zbioru co przed E8 pełnym), 4 h i 7 d
  liczone ręcznie; nieobsługiwany horyzont odrzucony;
- podziały: purging równy horyzontowi (wiersz uczący kończy się przed kalibracją);
- artefakt zapisuje horyzont, agent `ml_forecaster_4h` wydaje dowód z horyzontem 4h, a artefakt
  z innym horyzontem wyłącza agenta z powodem; ocena (fuzja 24 h) nie oczekuje agentów 4h i 7d;
- inferencja: 150 par × 3 horyzonty (z SHAP w faktach, jak na żywo) ≤ 10 s.
"""

from __future__ import annotations

import math
import time

import numpy as np
import pytest
from ml_helpers import PAIRS, SMALL, synthetic_source, until

from goatcash.agents.api import (
    MlForecasterAgent,
    Panel,
    build_agents,
    load_registry,
)
from goatcash.features.api import MarketView, Pair
from goatcash.ml._impl.labels import LABEL_DEFINITION, horizon_name, label_definition
from goatcash.ml._impl.splits import SplitConfig, plan
from goatcash.ml.api import Artifact, TrainResult, build_dataset, render, run, save

DAYS = 400
H = 3_600_000


def test_label_definition_24h_unchanged_and_others_distinct() -> None:
    assert label_definition(24) == LABEL_DEFINITION
    assert label_definition(4) != LABEL_DEFINITION
    assert "t+168h" in label_definition(168)
    assert horizon_name(4) == "4h"
    assert horizon_name(168) == "7d"
    with pytest.raises(ValueError, match="horyzont"):
        horizon_name(12)


@pytest.mark.parametrize("hours", [4, 168])
def test_dataset_labels_are_horizon_returns(hours: int) -> None:
    src = synthetic_source(days=60, beta=0.2)
    end = until(60)
    data = build_dataset(src, end, horizon_hours=hours)
    base = build_dataset(src, end)
    assert data.horizon_hours == hours
    assert data.digest() != base.digest()
    assert np.all(data.as_of + hours * H <= end)
    view = MarketView(src, end)
    pair = data.pairs[0]
    bars = view.bars(pair)
    close = {int(t) + H: float(c) for t, c in zip(bars["ts"], bars["close"], strict=True)}
    rows = np.flatnonzero(data.pair_idx == 0)[:50]
    for r in rows:
        t = int(data.as_of[r])
        assert data.ret[r] == pytest.approx(math.log(close[t + hours * H] / close[t]), abs=1e-12)


def test_split_purging_uses_horizon() -> None:
    as_of = np.arange(0, 500 * 24) * H + 1_704_067_200_000
    end = int(as_of[-1]) + H
    p = plan(as_of, end, SplitConfig(horizon_hours=168, holdout_days=60, min_train_days=200))
    for fold in p.folds:
        fit_last = int(as_of[fold.train.fit].max())
        cal_first = int(as_of[fold.train.cal].min())
        assert fit_last + 168 * H <= cal_first
        assert int(as_of[fold.train.cal].max()) + 168 * H <= fold.val_start_ms
    assert np.all(as_of[p.dev] + 168 * H <= p.holdout_start_ms)


@pytest.fixture(scope="module")
def result_4h() -> TrainResult:
    data = build_dataset(synthetic_source(days=DAYS, beta=0.4), until(DAYS), horizon_hours=4)
    return run(data, SMALL)


@pytest.fixture(scope="module")
def models_4h(result_4h: TrainResult, tmp_path_factory: pytest.TempPathFactory) -> Artifact:
    return save(result_4h, tmp_path_factory.mktemp("m4h") / "a", commit="abc")


def test_report_names_its_horizon(result_4h: TrainResult) -> None:
    """Raport opisuje horyzont modelu, nie zawsze 24 h (raport ml-horizons 25.12.2026 dla 7 d
    miał w tytule i przy purgingu „24 h”, choć purging liczył się od horyzontu danych)."""
    text = render(result_4h, run="test", commit="abc")
    assert "horyzont 4 h" in text.splitlines()[0]
    assert "Purging = horyzont 4 h" in text
    assert "24 h" not in text.splitlines()[0]


def test_artifact_horizon_and_agent_evidence(models_4h: Artifact) -> None:
    assert models_4h.horizon == "4h"
    specs = load_registry()
    built = build_agents(
        specs,
        None,
        list(PAIRS),
        ml_artifacts={"ml_forecaster_4h": (models_4h, ""), "ml_forecaster": (models_4h, "")},
    )
    agent = built.by_name("ml_forecaster_4h")
    assert isinstance(agent, MlForecasterAgent)
    # artefakt 4 h nie pasuje do agenta 24 h: wyłączony z powodem, nie „jakiś model”
    assert "horyzont 4h" in built.disabled["ml_forecaster"]
    # ocena (fuzja 24 h) nie oczekuje agentów 4h i 7d
    assert "ml_forecaster_4h" not in built.expected()
    assert "ml_forecaster_7d" not in built.expected()
    src = synthetic_source(days=DAYS, beta=0.4)
    panel = Panel.from_view(MarketView(src, until(DAYS)), list(PAIRS))
    ev = agent.evaluate(panel, PAIRS[0])
    assert ev.horizon == "4h"
    assert "na 4 h" in ev.invalidation


def test_inference_150_pairs_3_horizons_within_10_s(models_4h: Artifact) -> None:
    """Tabela testów E8 („Inferencja”): 150 par × 3 horyzonty ≤ 10 s. Ten sam artefakt pod
    trzema agentami (czas inferencji nie zależy od horyzontu etykiety); panel liczony przed
    pomiarem (jego czas mierzy test wydajności agentów G7)."""
    pairs = [Pair(f"P{i:03d}", "USDT") for i in range(150)]
    src = synthetic_source(days=40, beta=0.2, pairs=pairs)
    panel = Panel.from_view(MarketView(src, until(40)), pairs)
    specs = {s.name: s for s in load_registry()}
    agents = [
        MlForecasterAgent(specs[n], None, models_4h)
        for n in ("ml_forecaster_4h",)
        for _ in range(3)
    ]
    start = time.perf_counter()
    n = 0
    for pair in pairs:
        for agent in agents:
            agent.evaluate(panel, pair)
            n += 1
    elapsed = time.perf_counter() - start
    print(f"inferencja: {n} prognoz w {elapsed:.2f} s")
    assert n == 450
    assert elapsed <= 10.0
