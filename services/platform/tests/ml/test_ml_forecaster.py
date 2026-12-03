"""Agent `ml_forecaster` (G8p, `forecaster`): Evidence v1, point-in-time, integralność artefaktu.

Agent to `MlForecasterAgent` z rejestru E7 (`goatcash.agents.api`, lista „Po G7p”, punkt 2):
dowód jako model `Evidence` (Pydantic, reguły spoza schematu) i dokument kontraktu.

- Każdy dowód (wiele chwil, wszystkie pary, także chwile w środku godziny) przechodzi
  JSON Schema kontraktu z `packages/contracts` (z kontrolą formatów: uuid, date-time) oraz
  reguły spoza schematu (data_cutoff ≤ as_of, kwantyle niemalejące, p_up w [0,01; 0,99]).
- Replay: dowód z danych obciętych do t (źródło bez świec zamkniętych po t) = dowód z pełnych
  danych w chwili t (bez `evidence_id`), w 200 chwilach (połowa na pełnej godzinie).
- Artefakt: pliki tekstowe z SHA-256 w manifeście; zmieniony plik, podmieniony manifest albo
  brak pliku = odmowa wczytania. Predykcje z wczytanego artefaktu = predykcje modelu z pamięci.
"""

from __future__ import annotations

import json
import math
import random
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from jsonschema import Draft202012Validator, FormatChecker
from ml_helpers import PAIRS, SMALL, T0, H, synthetic_source, until

from goatcash.agents.api import (
    InsufficientDataError,
    MlForecasterAgent,
    load_registry,
    validate_evidence,
)
from goatcash.features.api import InMemoryRefSource, MarketView, Pair, RefBar, features_at
from goatcash.ml.api import (
    AGENT_NAME,
    QUANTILE_LEVELS,
    Artifact,
    ArtifactIntegrityError,
    TrainResult,
    build_dataset,
    load,
    predict_one,
    run,
    save,
)
from goatcash.ml.api import InsufficientDataError as MlInsufficientDataError

DAYS = 400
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
def artifact_dir(trained: TrainResult, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("artefakt")
    save(trained, path, commit="0123456789abcdef")
    return path


@pytest.fixture(scope="module")
def artifact(artifact_dir: Path) -> Artifact:
    return load(artifact_dir)


def forecaster(artifact: Artifact) -> MlForecasterAgent:
    spec = next(s for s in load_registry() if s.kind == "ml")
    return MlForecasterAgent(spec, None, artifact)


def evidence(artifact: Artifact, view: MarketView, pair: Pair) -> dict[str, Any]:
    return forecaster(artifact).run(view, pair).to_contract()


def contract_errors(doc: dict[str, Any]) -> list[str]:
    return [str(e.message) for e in VALIDATOR.iter_errors(doc)]  # pyright: ignore[reportUnknownMemberType]


def ms(text: str) -> int:
    return round(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000)


def instants(n: int, seed: int) -> list[tuple[Pair, int]]:
    rng = random.Random(seed)
    out: list[tuple[Pair, int]] = []
    for k in range(n):
        hour = T0 + rng.randint(30 * 24, DAYS * 24 - 1) * H
        offset = 0 if k % 2 == 0 else rng.randint(1, H - 1)
        out.append((PAIRS[k % len(PAIRS)], hour + offset))
    return out


def test_evidence_matches_contract_v1(source: InMemoryRefSource, artifact: Artifact) -> None:
    agent = forecaster(artifact)
    docs = [agent.run(MarketView(source, t), pair).to_contract() for pair, t in instants(150, 1)]
    assert len(docs) == 150
    for doc in docs:
        assert contract_errors(doc) == []
        validate_evidence(doc)  # walidator workera E7 (blokada publikacji dowodu)
        assert doc["agent"] == {"name": AGENT_NAME, "version": "0.1.0"}
        assert doc["horizon"] == "1d"
        assert doc["model_version"] == artifact.artifact_id
        assert ms(doc["data_cutoff"]) <= ms(doc["as_of"])
        assert ms(doc["data_cutoff"]) == ms(doc["as_of"]) - ms(doc["as_of"]) % H
        q = doc["quantiles"]
        values = [q["q05"], q["q25"], q["q50"], q["q75"], q["q95"]]
        assert values == sorted(values)
        facts = doc["facts"]
        assert q["q05"] <= facts["q10_ret_24h"] <= q["q25"]
        assert q["q75"] <= facts["q90_ret_24h"] <= q["q95"]
        assert 0.01 <= doc["p_up"] <= 0.99
        assert facts["commit"] == "0123456789ab"
        assert uuid.UUID(doc["evidence_id"]).version == 7


def test_contract_rejects_broken_evidence(source: InMemoryRefSource, artifact: Artifact) -> None:
    # Kontrola walidatora (mutacje dowodu): schemat naprawdę odrzuca błędy.
    doc = evidence(artifact, MarketView(source, until(DAYS) - 10 * H), PAIRS[0])
    quantiles = dict(doc["quantiles"])
    del quantiles["q50"]
    broken: list[dict[str, Any]] = [
        {**doc, "horizon": "24h"},
        {**doc, "p_up": 1.2},
        {**doc, "quantiles": quantiles},
        {**doc, "facts": {}},
        {**doc, "evidence_id": "nie-uuid"},
    ]
    for bad in broken:
        assert contract_errors(bad)


def cut_source(source: InMemoryRefSource, t: int) -> InMemoryRefSource:
    return InMemoryRefSource(
        {p: list(source.ref_bars(p, close_until_ms=t, known_at_ms=None)) for p in source.pairs()}
    )


def without_id(doc: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in doc.items() if k != "evidence_id"}


def test_replay_on_truncated_data_equals_full(
    source: InMemoryRefSource, artifact: Artifact
) -> None:
    agent = forecaster(artifact)
    points = instants(200, seed=2)
    assert sum(1 for _, t in points if t % H == 0) == 100
    for pair, t in points:
        full = agent.run(MarketView(source, t), pair)
        cut = agent.run(MarketView(cut_source(source, t), t), pair)
        assert full.content_hash() == cut.content_hash()
        assert json.dumps(without_id(full.to_contract()), sort_keys=True) == json.dumps(
            without_id(cut.to_contract()), sort_keys=True
        )


def test_future_data_change_does_not_change_evidence(
    source: InMemoryRefSource, artifact: Artifact
) -> None:
    t = until(DAYS) - 40 * H
    agent = forecaster(artifact)
    before = agent.run(MarketView(source, t), PAIRS[1])
    changed = {
        p: [
            b
            if b.ts_ms + H <= t
            else RefBar(
                b.ts_ms, b.open * 2, b.high * 2, b.low * 2, b.close * 2, b.volume, b.ingested_at_ms
            )
            for b in source.ref_bars(p, close_until_ms=2**62, known_at_ms=None)
        ]
        for p in source.pairs()
    }
    after = agent.run(MarketView(InMemoryRefSource(changed), t), PAIRS[1])
    assert before.content_hash() == after.content_hash()


def test_missing_last_candle_gives_no_evidence(
    source: InMemoryRefSource, artifact: Artifact
) -> None:
    t = until(DAYS) - 30 * H
    bars = {
        p: [
            b
            for b in source.ref_bars(p, close_until_ms=2**62, known_at_ms=None)
            if b.ts_ms != t - H
        ]
        for p in source.pairs()
    }
    with pytest.raises(InsufficientDataError, match="brak świecy"):
        forecaster(artifact).run(MarketView(InMemoryRefSource(bars), t), PAIRS[0])


def test_loaded_artifact_predicts_like_memory(trained: TrainResult, artifact: Artifact) -> None:
    x = trained.data.X[-500:]
    mem, disk = trained.production, artifact.models
    assert np.array_equal(mem.direction.p_up(x), disk.direction.p_up(x))
    assert np.array_equal(mem.quantiles.predict(x), disk.quantiles.predict(x))
    m = artifact.manifest
    assert m["dataset_hash"] == trained.dataset_hash
    assert m["candles_hash"] == trained.data.candles_hash
    assert m["seed"] == SMALL.seed
    assert m["commit"] == "0123456789abcdef"
    assert m["quantile_levels"] == list(QUANTILE_LEVELS)
    assert set(m["versions"]) >= {"lightgbm", "numpy", "scikit-learn", "python"}


def _copy(src: Path, dst: Path) -> Path:
    dst.mkdir()
    for f in src.iterdir():
        (dst / f.name).write_bytes(f.read_bytes())
    return dst


def test_tampered_model_file_refused(artifact_dir: Path, tmp_path: Path) -> None:
    bad = _copy(artifact_dir, tmp_path / "zly")
    # Zmiana poprawna składniowo i tej samej długości (jedna cyfra pierwszego liścia; plik
    # LightGBM zawiera rozmiary bloków drzew): bez SHA-256 wczytałby się po cichu inny model.
    text = (bad / "q50.txt").read_text()
    start = text.index("leaf_value=") + len("leaf_value=")
    end = text.index(" ", start)
    pos = max(i for i in range(start, end) if text[i].isdigit())
    digit = "1" if text[pos] != "1" else "2"
    (bad / "q50.txt").write_text(text[:pos] + digit + text[pos + 1 :])
    with pytest.raises(ArtifactIntegrityError, match=r"q50\.txt"):
        load(bad)


def test_tampered_manifest_refused_with_expected_id(
    artifact_dir: Path, artifact: Artifact, tmp_path: Path
) -> None:
    bad = _copy(artifact_dir, tmp_path / "manifest")
    manifest = json.loads((bad / "manifest.json").read_text())
    manifest["conformal_offsets"]["q10-q90"] = 0.0
    (bad / "manifest.json").write_text(json.dumps(manifest))
    assert load(bad).artifact_id != artifact.artifact_id  # bez oczekiwanego ID: inny artefakt
    with pytest.raises(ArtifactIntegrityError, match="oczekiwany"):
        load(bad, expected_id=artifact.artifact_id)
    assert load(artifact_dir, expected_id=artifact.artifact_id).artifact_id == artifact.artifact_id


@pytest.mark.parametrize(
    ("manifest", "message"),
    [("[]", "nie jest obiektem"), ('"x"', "nie jest obiektem")],
    ids=["lista", "napis"],
)
def test_manifest_not_an_object_refused(
    artifact_dir: Path, tmp_path: Path, manifest: str, message: str
) -> None:
    bad = _copy(artifact_dir, tmp_path / "typ")
    (bad / "manifest.json").write_text(manifest)
    with pytest.raises(ArtifactIntegrityError, match=message):
        load(bad)


def test_manifest_files_not_a_mapping_refused(artifact_dir: Path, tmp_path: Path) -> None:
    bad = _copy(artifact_dir, tmp_path / "files")
    manifest = json.loads((bad / "manifest.json").read_text())
    manifest["files"] = sorted(manifest["files"])
    (bad / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ArtifactIntegrityError, match="brak listy plików"):
        load(bad)


def test_expected_id_checked_before_model_files(artifact_dir: Path, tmp_path: Path) -> None:
    """Zły skrót manifestu = odmowa przed czytaniem plików modelu (parser LightGBM nie dostaje
    bajtów spoza przypiętego manifestu)."""
    bad = _copy(artifact_dir, tmp_path / "kolejnosc")
    for name in ("direction.txt", "q50.txt"):
        (bad / name).unlink()
    with pytest.raises(ArtifactIntegrityError, match="oczekiwany"):
        load(bad, expected_id="0" * 64)


def test_missing_model_file_refused(artifact_dir: Path, tmp_path: Path) -> None:
    bad = _copy(artifact_dir, tmp_path / "brak")
    manifest = json.loads((bad / "manifest.json").read_text())
    del manifest["files"]["q95.txt"]
    (bad / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ArtifactIntegrityError, match="lista plików"):
        load(bad)


def test_artifact_has_no_pickle(artifact_dir: Path) -> None:
    names = sorted(f.name for f in artifact_dir.iterdir())
    assert names == sorted(
        [
            "manifest.json",
            "direction.txt",
            *(f"q{round(lv * 100):02d}.txt" for lv in QUANTILE_LEVELS),
        ]
    )
    for f in artifact_dir.iterdir():
        f.read_bytes().decode("utf-8")  # tylko tekst


def test_at_least_half_of_features_required(artifact: Artifact) -> None:
    # `metody.md`, sekcja 5: mniej niż połowa cech z wartością = brak dowodu (jawny stan;
    # audyt E8, M26). Granica liczona z liczby cech artefaktu: ⌈n/2⌉ wystarcza, o jedną mniej nie.
    names = artifact.feature_names
    need = (len(names) + 1) // 2
    enough = dict.fromkeys(names[:need], 0.0)
    assert predict_one(artifact, enough).features_with_value == need
    too_few = {n: (0.0 if i < need - 1 else math.nan) for i, n in enumerate(names)}
    with pytest.raises(MlInsufficientDataError, match="za mało cech"):
        predict_one(artifact, too_few)


def test_agent_equals_ml_inference(source: InMemoryRefSource, artifact: Artifact) -> None:
    # Agent E7 (panel z MarketView) = rdzeń inferencji `ml` na cechach z `features_at`.
    agent = forecaster(artifact)
    for pair, t in instants(40, seed=3):
        view = MarketView(source, t)
        ev = agent.run(view, pair)
        fv = features_at(view, pair)
        values = {n: fv.values[n] if fv.statuses[n] == "ok" else float("nan") for n in fv.values}
        pred = predict_one(artifact, values)
        assert ev.p_up == pred.p_up
        assert ev.quantiles is not None
        assert ev.quantiles.as_tuple() == tuple(pred.contract_quantiles().values())
        assert ev.facts["q10_ret_24h"] == pred.level(0.10)
        assert ev.model_version == artifact.artifact_id
