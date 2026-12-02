"""Odtwarzalność treningu (G8p, `determinism`; F-14): ten sam hash danych i seed = te same
predykcje bit w bit, także w osobnym procesie; inny seed zmienia model (seed naprawdę działa).
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from ml_helpers import SMALL, synthetic_source, until

from goatcash.ml.api import TrainResult, build_dataset, run, save

DAYS = 400
HERE = Path(__file__).resolve().parent


def predictions_digest(result: TrainResult) -> str:
    h = hashlib.sha256()
    h.update(np.ascontiguousarray(result.holdout.p_up, dtype="<f8").tobytes())
    h.update(np.ascontiguousarray(result.holdout.quantiles, dtype="<f8").tobytes())
    for f in result.folds:
        assert f.chosen is not None
        h.update(np.ascontiguousarray(f.chosen.p_up, dtype="<f8").tobytes())
        h.update(np.ascontiguousarray(f.chosen.quantiles, dtype="<f8").tobytes())
    return h.hexdigest()


def train(seed: int = SMALL.seed) -> TrainResult:
    data = build_dataset(synthetic_source(days=DAYS, beta=0.4), until(DAYS))
    return run(data, replace(SMALL, seed=seed))


@pytest.fixture(scope="module")
def first() -> TrainResult:
    return train()


def test_two_trainings_identical(first: TrainResult, tmp_path: Path) -> None:
    second = train()
    assert first.dataset_hash == second.dataset_hash
    assert first.data.candles_hash == second.data.candles_hash
    assert predictions_digest(first) == predictions_digest(second)
    assert np.array_equal(first.holdout.p_up, second.holdout.p_up)
    assert np.array_equal(first.holdout.quantiles, second.holdout.quantiles)
    # artefakt produkcyjny: identyczne pliki modeli (bajt w bajt) i ten sam identyfikator
    a = save(first, tmp_path / "a", commit="test")
    b = save(second, tmp_path / "b", commit="test")
    assert a.artifact_id == b.artifact_id
    for name in a.manifest["files"]:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_training_in_separate_process_identical(first: TrainResult) -> None:
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "from test_ml_determinism import train, predictions_digest;"
        "print(predictions_digest(train()))"
    )
    out = subprocess.run(  # noqa: S603 (stały kod testu, interpreter z bieżącego środowiska)
        [sys.executable, "-c", code, str(HERE)],
        capture_output=True,
        text=True,
        check=True,
        timeout=600,
    )
    assert out.stdout.strip().splitlines()[-1] == predictions_digest(first)


def test_different_seed_changes_model(first: TrainResult) -> None:
    other = train(seed=SMALL.seed + 1)
    assert other.dataset_hash == first.dataset_hash
    assert predictions_digest(other) != predictions_digest(first)
