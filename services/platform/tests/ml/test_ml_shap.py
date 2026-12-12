"""Wyjaśnienie prognozy SHAP (roadmapa E8, rozszerzenie 07.12.2026, bramka G8p2, F-40).

- **Addytywność** (`shap-additivity`): wartość bazowa + suma udziałów = surowy wynik modelu
  (logit kierunku, zwrot logarytmiczny mediany i każdego z 7 kwantyli) na ≥ 1000 wierszach
  prawdziwego zbioru, w tym z brakami cech; dodatkowo właściwość na losowych wierszach
  (Hypothesis).
- **Wartości referencyjne** (`shap-reference`): dokładne wartości Shapleya z definicji
  (suma po wszystkich podzbiorach cech, v(S) = oczekiwany wynik drzew przy znanych cechach S,
  nieznane cechy uśrednione wagami pokrycia węzłów; Lundberg i in. 2018, alg. 1),
  niezależna implementacja na zrzucie drzew (`dump_model`), oraz jedno drzewo przeliczone
  ręcznie.
- **Determinizm** (`shap-determinism`): ten sam zbiór i seed = te same udziały bit w bit,
  także po zapisie i wczytaniu artefaktu.
- **Point-in-time** (`shap-pit`): fakty SHAP z danych obciętych do t = z pełnych danych w t,
  zmiana danych po t nie zmienia wyjaśnienia.
- **Dowód** (`shap-evidence`): top 5 w `facts` dowodu `ml_forecaster` zgodne z Evidence v1,
  kolejność po |udziale|, base + top 5 + reszta = wynik modelu.
"""

from __future__ import annotations

import itertools
import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import lightgbm as lgb
import numpy as np
import numpy.typing as npt
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from jsonschema import Draft202012Validator, FormatChecker
from ml_helpers import PAIRS, SMALL, H, synthetic_source, until

from goatcash.agents.api import MlForecasterAgent, load_registry, validate_evidence
from goatcash.features.api import InMemoryRefSource, MarketView, RefBar, features_at
from goatcash.ml.api import (
    QUANTILE_LEVELS,
    TARGETS,
    Artifact,
    Contribution,
    Explanation,
    Target,
    TrainResult,
    build_dataset,
    explain,
    explain_rows,
    load,
    raw_output,
    run,
    save,
    shap_facts,
    shap_matrix,
)

FloatArray = npt.NDArray[np.float64]
DAYS = 400
TOL = 1e-9  # kryterium G8p2: ≤ 1e-6; obliczenia w podwójnej precyzji dają ~1e-12
ROOT = Path(__file__).resolve().parents[4]
SCHEMA = json.loads(
    (ROOT / "packages" / "contracts" / "evidence" / "evidence.v1.schema.json").read_text("utf-8")
)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


@pytest.fixture(scope="module")
def source() -> InMemoryRefSource:
    return synthetic_source(days=DAYS, beta=0.4)


@pytest.fixture(scope="module")
def trained(source: InMemoryRefSource) -> TrainResult:
    return run(build_dataset(source, until(DAYS)), SMALL)


@pytest.fixture(scope="module")
def artifact(trained: TrainResult, tmp_path_factory: pytest.TempPathFactory) -> Artifact:
    path = tmp_path_factory.mktemp("artefakt-shap")
    save(trained, path, commit="0123456789abcdef")
    return load(path)


def rows(trained: TrainResult, artifact: Artifact) -> FloatArray:
    data = trained.data
    idx = [data.feature_names.index(n) for n in artifact.feature_names]
    return np.ascontiguousarray(data.X[:, idx])


def boosters(artifact: Artifact) -> list[lgb.Booster]:
    return [artifact.models.direction.booster, *artifact.models.quantiles.boosters]


# --- addytywność (shap-additivity) ---------------------------------------------------------


def test_additivity_on_dataset_rows(trained: TrainResult, artifact: Artifact) -> None:
    x = rows(trained, artifact)
    assert x.shape[0] >= 1000
    assert np.isnan(x).any(), "zbiór powinien mieć braki cech (rozgrzewka): test ścieżki NaN"
    for booster in boosters(artifact):
        contrib = shap_matrix(booster, x)
        out = raw_output(booster, x)
        err = np.abs(contrib.sum(axis=1) - out)
        assert float(err.max()) <= TOL
    # Logit kierunku to naprawdę logit prawdopodobieństwa modelu przed kalibracją.
    direction = artifact.models.direction
    p_raw = direction.raw(x)
    logit = raw_output(direction.booster, x)
    np.testing.assert_allclose(1.0 / (1.0 + np.exp(-logit)), p_raw, rtol=0, atol=1e-12)


def test_explanation_objects_are_additive(trained: TrainResult, artifact: Artifact) -> None:
    x = rows(trained, artifact)[:1000]
    for target in TARGETS:
        for ex in explain_rows(artifact, x, target):
            total = ex.base + math.fsum(c.contribution for c in ex.contributions)
            assert abs(total - ex.output) <= TOL
            top = math.fsum(c.contribution for c in ex.top())
            assert abs(ex.base + top + ex.rest() - ex.output) <= TOL


@settings(max_examples=200, deadline=None)
@given(data=st.data())
def test_additivity_property_random_rows(artifact: Artifact, data: st.DataObject) -> None:
    k = len(artifact.feature_names)
    value = st.one_of(
        st.floats(min_value=-1e3, max_value=1e3, allow_nan=False, allow_infinity=False),
        st.just(math.nan),
    )
    row = np.array([data.draw(st.lists(value, min_size=k, max_size=k))], dtype=np.float64)
    for booster in boosters(artifact):
        contrib = shap_matrix(booster, row)
        assert abs(float(contrib.sum()) - float(raw_output(booster, row)[0])) <= TOL


# --- wartości referencyjne (shap-reference) ------------------------------------------------

Node = Mapping[str, Any]


def _goes_left(node: Node, v: float) -> bool:
    """Decyzja w węźle LightGBM (`decision_type` `<=`, obsługa braków jak w bibliotece)."""
    assert node["decision_type"] == "<="
    missing = node["missing_type"]
    if math.isnan(v):
        if missing == "NaN":
            return bool(node["default_left"])
        v = 0.0  # bez braków w uczeniu LightGBM traktuje NaN jak 0
    if missing == "Zero" and v == 0.0:
        return bool(node["default_left"])
    return v <= float(node["threshold"])


def _cover(node: Node) -> float:
    return float(node["leaf_count"] if "leaf_value" in node else node["internal_count"])


def _expected(node: Node, x: Sequence[float], known: frozenset[int]) -> float:
    """E[f(x) | x_S]: znane cechy prowadzą ścieżką, nieznane = średnia ważona pokryciem."""
    if "leaf_value" in node:
        return float(node["leaf_value"])
    left, right = node["left_child"], node["right_child"]
    feat = int(node["split_feature"])
    if feat in known:
        return _expected(left if _goes_left(node, x[feat]) else right, x, known)
    cl, cr = _cover(left), _cover(right)
    return (cl * _expected(left, x, known) + cr * _expected(right, x, known)) / (cl + cr)


def exact_shapley(booster: lgb.Booster, x: Sequence[float]) -> tuple[list[float], float]:
    """Wartości Shapleya z definicji: φ_i = Σ_S |S|!(M−|S|−1)!/M! · (v(S + i) − v(S))."""
    trees = [t["tree_structure"] for t in booster.dump_model()["tree_info"]]  # pyright: ignore[reportUnknownMemberType]
    m = len(x)

    def v(known: frozenset[int]) -> float:
        return math.fsum(_expected(t, x, known) for t in trees)

    cache = {
        frozenset(s): v(frozenset(s))
        for r in range(m + 1)
        for s in itertools.combinations(range(m), r)
    }
    phi: list[float] = []
    for i in range(m):
        others = [j for j in range(m) if j != i]
        total = 0.0
        for r in range(m):
            weight = math.factorial(r) * math.factorial(m - r - 1) / math.factorial(m)
            for s in itertools.combinations(others, r):
                fs = frozenset(s)
                total += weight * (cache[fs | {i}] - cache[fs])
        phi.append(total)
    return phi, cache[frozenset()]


def small_booster(objective: str, seed: int) -> tuple[lgb.Booster, FloatArray]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(600, 6))
    x[rng.random(x.shape) < 0.05] = np.nan  # braki: gałęzie domyślne
    signal = np.nan_to_num(x[:, 0]) - 0.5 * np.nan_to_num(x[:, 1]) * np.nan_to_num(x[:, 2])
    params: dict[str, Any] = {
        "objective": objective,
        "verbose": -1,
        "deterministic": True,
        "force_col_wise": True,
        "num_threads": 1,
        "seed": seed,
        "num_leaves": 8,
        "min_data_in_leaf": 10,
    }
    if objective == "binary":
        target = (signal + rng.normal(scale=0.5, size=600) > 0).astype(np.float64)
    else:
        params["alpha"] = 0.5
        target = signal + rng.normal(scale=0.5, size=600)
    booster = lgb.train(params, lgb.Dataset(x, label=target), num_boost_round=15)  # pyright: ignore[reportUnknownMemberType]
    return booster, x


@pytest.mark.parametrize(("objective", "seed"), [("binary", 1), ("quantile", 2), ("binary", 3)])
def test_lightgbm_shap_equals_exact_shapley(objective: str, seed: int) -> None:
    booster, x = small_booster(objective, seed)
    sample = x[:40]
    contrib = shap_matrix(booster, sample)
    for r in range(sample.shape[0]):
        phi, base = exact_shapley(booster, sample[r].tolist())
        np.testing.assert_allclose(contrib[r, :-1], phi, rtol=0, atol=1e-9)
        assert abs(contrib[r, -1] - base) <= 1e-9


def test_single_tree_by_hand() -> None:
    """Drzewo: x0 ≤ 0 → liść 1 (30 wierszy), x0 > 0 → (x1 ≤ 0 → 3 (10), x1 > 0 → 7 (10)).

    Pokrycie: korzeń 50, prawe poddrzewo 20. E[f] = (30·1 + 10·3 + 10·7)/50 = 2,6.
    Dla x = (1, 1): v(∅) = 2,6; v({0}) = 5; v({1}) = (30·1 + 20·7)/50 = 3,4; v({0,1}) = 7.
    φ0 = ½(5 − 2,6) + ½(7 − 3,4) = 3,0; φ1 = ½(3,4 − 2,6) + ½(7 − 5) = 1,4; 2,6 + 3 + 1,4 = 7.
    """

    def leaf(value: float, count: int) -> dict[str, Any]:
        return {"leaf_value": value, "leaf_count": count}

    tree: dict[str, Any] = {
        "decision_type": "<=",
        "missing_type": "None",
        "default_left": True,
        "split_feature": 0,
        "threshold": 0.0,
        "internal_count": 50,
        "left_child": leaf(1.0, 30),
        "right_child": {
            "decision_type": "<=",
            "missing_type": "None",
            "default_left": True,
            "split_feature": 1,
            "threshold": 0.0,
            "internal_count": 20,
            "left_child": leaf(3.0, 10),
            "right_child": leaf(7.0, 10),
        },
    }
    x = [1.0, 1.0]
    v = {s: _expected(tree, x, frozenset(s)) for s in [(), (0,), (1,), (0, 1)]}
    assert v == pytest.approx({(): 2.6, (0,): 5.0, (1,): 3.4, (0, 1): 7.0}, abs=1e-12)
    phi0 = 0.5 * (v[(0,)] - v[()]) + 0.5 * (v[(0, 1)] - v[(1,)])
    phi1 = 0.5 * (v[(1,)] - v[()]) + 0.5 * (v[(0, 1)] - v[(0,)])
    assert (phi0, phi1) == pytest.approx((3.0, 1.4), abs=1e-12)


def test_exact_shapley_on_production_like_booster(trained: TrainResult, artifact: Artifact) -> None:
    """Artefakt z potoku E8 ma ~15–20 cech: pełne wyliczenie (2^k podzbiorów) na cechach
    użytych w drzewach jednego modelu jest za drogie, więc porównanie na małym modelu
    o 6 cechach (wyżej) i tu tylko spójność: suma udziałów cech nieużywanych w drzewach = 0."""
    booster = artifact.models.direction.booster
    used = {
        int(n["split_feature"])
        for t in booster.dump_model()["tree_info"]  # pyright: ignore[reportUnknownMemberType]
        for n in _internal_nodes(t["tree_structure"])
    }
    x = rows(trained, artifact)[:200]
    contrib = shap_matrix(booster, x)
    for j in range(len(artifact.feature_names)):
        if j not in used:
            assert np.all(contrib[:, j] == 0.0)


def _internal_nodes(node: Node) -> list[Node]:
    if "leaf_value" in node:
        return []
    return [node, *_internal_nodes(node["left_child"]), *_internal_nodes(node["right_child"])]


# --- determinizm (shap-determinism) --------------------------------------------------------


def test_same_data_and_seed_give_identical_shap(
    source: InMemoryRefSource, trained: TrainResult, artifact: Artifact, tmp_path: Path
) -> None:
    again = run(build_dataset(source, until(DAYS)), SMALL)
    assert again.dataset_hash == trained.dataset_hash
    save(again, tmp_path, commit="0123456789abcdef")
    reloaded = load(tmp_path)
    assert reloaded.artifact_id == artifact.artifact_id
    x = rows(trained, artifact)
    for a, b in zip(boosters(artifact), boosters(reloaded), strict=True):
        assert np.array_equal(shap_matrix(a, x), shap_matrix(b, x), equal_nan=False)
    for a, b in zip(
        [trained.production.direction.booster, *trained.production.quantiles.boosters],
        boosters(artifact),
        strict=True,
    ):
        # Model z pamięci = model wczytany z pliku tekstowego (bit w bit).
        assert np.array_equal(shap_matrix(a, x), shap_matrix(b, x))


# --- point-in-time i dowód (shap-pit, shap-evidence) ---------------------------------------


def forecaster(artifact: Artifact) -> MlForecasterAgent:
    spec = next(s for s in load_registry() if s.kind == "ml")
    return MlForecasterAgent(spec, None, artifact)


def shap_part(doc: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in cast(dict[str, Any], doc["facts"]).items() if k.startswith("shap_")}


def cut_source(source: InMemoryRefSource, t: int) -> InMemoryRefSource:
    return InMemoryRefSource(
        {p: list(source.ref_bars(p, close_until_ms=t, known_at_ms=None)) for p in source.pairs()}
    )


def moments(n: int) -> list[int]:
    end = until(DAYS)
    return [end - (7 + 13 * k) * H - (0 if k % 2 == 0 else 1234) for k in range(n)]


def test_shap_facts_on_truncated_data_equal_full(
    source: InMemoryRefSource, artifact: Artifact
) -> None:
    agent = forecaster(artifact)
    checked = 0
    for k, t in enumerate(moments(60)):
        pair = PAIRS[k % len(PAIRS)]
        full = shap_part(agent.run(MarketView(source, t), pair).to_contract())
        cut = shap_part(agent.run(MarketView(cut_source(source, t), t), pair).to_contract())
        assert full, "brak faktów SHAP w dowodzie"
        assert json.dumps(full, sort_keys=True) == json.dumps(cut, sort_keys=True)
        checked += 1
    assert checked == 60


def test_future_change_does_not_change_explanation(
    source: InMemoryRefSource, artifact: Artifact
) -> None:
    t = until(DAYS) - 40 * H
    agent = forecaster(artifact)
    before = shap_part(agent.run(MarketView(source, t), PAIRS[2]).to_contract())
    changed = {
        p: [
            b
            if b.ts_ms + H <= t
            else RefBar(
                b.ts_ms, b.open * 3, b.high * 3, b.low * 3, b.close * 3, b.volume, b.ingested_at_ms
            )
            for b in source.ref_bars(p, close_until_ms=2**62, known_at_ms=None)
        ]
        for p in source.pairs()
    }
    after = shap_part(agent.run(MarketView(InMemoryRefSource(changed), t), PAIRS[2]).to_contract())
    assert before == after


def test_evidence_facts_hold_top5_consistent_with_model(
    source: InMemoryRefSource, artifact: Artifact
) -> None:
    agent = forecaster(artifact)
    for k, t in enumerate(moments(40)):
        pair = PAIRS[k % len(PAIRS)]
        view = MarketView(source, t)
        doc = agent.run(view, pair).to_contract()
        assert [str(e.message) for e in VALIDATOR.iter_errors(doc)] == []  # pyright: ignore[reportUnknownMemberType]
        validate_evidence(doc)
        facts = cast(dict[str, Any], doc["facts"])
        assert len(facts) <= 50
        fv = features_at(view, pair)
        values = {n: fv.values[n] if fv.statuses[n] == "ok" else math.nan for n in fv.values}
        expected = explain(artifact, values)
        # Kierunek: logit modelu = wynik wyjaśnienia, prawdopodobieństwo przed kalibracją.
        p_raw = 1.0 / (1.0 + math.exp(-expected["direction"].output))
        assert doc["p_up"] == pytest.approx(
            float(np.clip(artifact.models.direction.isotonic(np.array([p_raw]))[0], 0.01, 0.99)),
            abs=1e-12,
        )
        pairs: tuple[tuple[str, Target], ...] = (("shap_dir", "direction"), ("shap_q50", "q50"))
        for prefix, target in pairs:
            contribs = [facts[f"{prefix}_{r}_contrib"] for r in range(1, 6)]
            names = [facts[f"{prefix}_{r}_feature"] for r in range(1, 6)]
            assert len(set(names)) == 5
            assert set(names) <= set(artifact.feature_names)
            assert [abs(c) for c in contribs] == sorted((abs(c) for c in contribs), reverse=True)
            total = facts[f"{prefix}_base"] + math.fsum(contribs) + facts[f"{prefix}_rest"]
            # Niezależnie: cechy z `features_at` (jak test inferencji G8p) → wyjaśnienie.
            ex = expected[target]
            assert names == [c.feature for c in ex.top()]
            assert contribs == [c.contribution for c in ex.top()]
            assert facts[f"{prefix}_base"] == ex.base
            assert abs(total - ex.output) <= TOL
            for r, c in enumerate(ex.top(), start=1):
                key = f"{prefix}_{r}_value"
                assert (facts.get(key) == c.value) if math.isfinite(c.value) else key not in facts


def test_top_ranking_is_deterministic_on_ties() -> None:
    ex = Explanation(
        target="direction",
        base=0.1,
        output=0.1,
        contributions=tuple(
            Contribution(n, 1.0, c)
            for n, c in [("b", 0.5), ("a", -0.5), ("c", 0.0), ("d", 0.2), ("e", -0.2), ("f", 0.0)]
        ),
    )
    assert [c.feature for c in ex.top()] == ["a", "b", "d", "e", "c"]
    assert ex.rest() == 0.0
    facts = shap_facts({"direction": ex, "q50": ex})
    assert facts["shap_dir_1_feature"] == "a"
    assert facts["shap_q50_5_feature"] == "c"
    assert len(facts) == 2 * (2 + 5 * 3)


def test_nan_feature_value_is_omitted_from_facts() -> None:
    ex = Explanation(
        target="q50",
        base=0.0,
        output=1.0,
        contributions=(Contribution("x", math.nan, 1.0),),
    )
    facts = shap_facts({"direction": ex, "q50": ex})
    assert "shap_dir_1_value" not in facts
    assert facts["shap_dir_1_contrib"] == 1.0
    assert QUANTILE_LEVELS[3] == 0.50
