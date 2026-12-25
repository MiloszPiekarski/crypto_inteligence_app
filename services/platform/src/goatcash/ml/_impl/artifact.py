"""Artefakt modelu `ml_forecaster` (roadmapa E8, zakres 6 ścieżki pracy).

Katalog z plikami tekstowymi, bez pickle (wczytanie obcego pickle wykonuje dowolny kod):

- `direction.txt` i `q05.txt` … `q95.txt`: modele LightGBM w formacie tekstowym;
- `manifest.json`: hash świec i zbioru, wersja `fs-1p`, lista cech, granica danych `until`,
  seed, liczba wątków, commit, wersje bibliotek, parametry, progi kalibracji izotonicznej,
  poprawki CQR i SHA-256 każdego pliku modelu.

Identyfikator artefaktu (`artifact_id`, w dowodzie jako `model_version`) = pierwsze 16 znaków
SHA-256 kanonicznego JSON manifestu. Wczytanie sprawdza SHA-256 każdego pliku względem
manifestu i, gdy podano oczekiwany identyfikator, sam manifest: zmieniony plik = odmowa.
"""

from __future__ import annotations

import hashlib
import json
import platform
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, cast

import lightgbm as lgb
import numpy as np

from goatcash.ml._impl.labels import horizon_name
from goatcash.ml._impl.models import (
    BASE_PARAMS,
    P_MAX,
    P_MIN,
    QUANTILE_LEVELS,
    DirectionModel,
    Isotonic,
    QuantileModel,
    level_key,
)
from goatcash.ml._impl.pipeline import Models, TrainResult

FORMAT = 1
AGENT_NAME = "ml_forecaster"
AGENT_VERSION = "0.1.0"
MANIFEST = "manifest.json"
LIBRARIES = ("lightgbm", "numpy", "scikit-learn", "scipy", "polars")


class ArtifactIntegrityError(ValueError):
    """Plik artefaktu niezgodny z manifestem albo manifest niezgodny z oczekiwanym ID."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def library_versions() -> dict[str, str]:
    out = {name: metadata.version(name) for name in LIBRARIES}
    out["python"] = platform.python_version()
    return out


@dataclass(frozen=True, slots=True)
class Artifact:
    manifest: Mapping[str, Any]
    models: Models

    @property
    def manifest_sha256(self) -> str:
        """Pełny SHA-256 kanonicznego manifestu (przypięcie w repo)."""
        return _sha256(canonical(self.manifest))

    @property
    def artifact_id(self) -> str:
        """Pierwsze 16 znaków `manifest_sha256` (nazwa katalogu, wersja modelu w dowodach)."""
        return self.manifest_sha256[:16]

    @property
    def horizon(self) -> str:
        """Horyzont modelu z manifestu ("4h", "1d" albo "7d")."""
        return str(self.manifest.get("horizon", "1d"))

    @property
    def feature_names(self) -> tuple[str, ...]:
        return tuple(cast(list[str], self.manifest["feature_names"]))


def build_manifest(result: TrainResult, *, commit: str) -> dict[str, Any]:
    plan = result.plan
    q = result.production.quantiles
    iso = result.production.direction.isotonic
    return {
        "format": FORMAT,
        "agent": AGENT_NAME,
        "agent_version": AGENT_VERSION,
        "horizon": horizon_name(result.data.horizon_hours),
        "feature_set": "fs-1p",
        "fs_version": result.data.fs_version,
        "feature_names": list(result.data.feature_names),
        "rejected_features": dict(sorted(result.data.rejected.items())),
        "pairs": [str(p) for p in result.data.pairs],
        "candles_hash": result.data.candles_hash,
        "dataset_hash": result.dataset_hash,
        "until_ms": result.data.until_ms,
        "holdout_start_ms": plan.holdout_start_ms,
        "embargo_ms": plan.embargo_ms,
        "seed": result.config.seed,
        "threads": result.config.threads,
        "commit": commit,
        "versions": library_versions(),
        "direction_params": dict(result.direction_params),
        "quantile_params": dict(result.quantile_params),
        "base_params": dict(BASE_PARAMS),
        "num_boost_round": result.config.rounds,
        "quantile_levels": list(QUANTILE_LEVELS),
        "conformal_offsets": dict(q.offsets),
        "isotonic": {"x": iso.x.tolist(), "y": iso.y.tolist()},
        "p_clip": [P_MIN, P_MAX],
    }


def _files(models: Models) -> dict[str, bytes]:
    files = {"direction.txt": models.direction.booster.model_to_string().encode()}
    for level, booster in zip(QUANTILE_LEVELS, models.quantiles.boosters, strict=True):
        files[f"{level_key(level)}.txt"] = booster.model_to_string().encode()
    return files


def save(result: TrainResult, directory: Path, *, commit: str) -> Artifact:
    directory.mkdir(parents=True, exist_ok=True)
    files = _files(result.production)
    manifest = build_manifest(result, commit=commit)
    manifest["files"] = {name: _sha256(data) for name, data in sorted(files.items())}
    for name, data in files.items():
        (directory / name).write_bytes(data)
    (directory / MANIFEST).write_bytes(canonical(manifest))
    return load(directory)


def load(directory: Path, *, expected_id: str | None = None) -> Artifact:
    """Artefakt z katalogu. `expected_id`: przypięty identyfikator (16 znaków hex) albo pełny
    SHA-256 manifestu (64 znaki); sprawdzany zaraz po wczytaniu manifestu, przed plikami
    modelu (parser LightGBM dostaje tylko bajty zgodne z przypiętym manifestem)."""
    raw: object = json.loads((directory / MANIFEST).read_bytes())
    if not isinstance(raw, dict):
        raise ArtifactIntegrityError("manifest nie jest obiektem JSON")
    manifest = cast(dict[str, Any], raw)
    if expected_id is not None:
        full = _sha256(canonical(manifest))
        if len(expected_id) not in (16, 64) or full[: len(expected_id)] != expected_id:
            raise ArtifactIntegrityError(
                f"manifest {full[: len(expected_id)]} ≠ oczekiwany {expected_id}"
            )
    if manifest.get("format") != FORMAT or manifest.get("agent") != AGENT_NAME:
        raise ArtifactIntegrityError("nieznany format artefaktu")
    listed_raw: object = manifest.get("files")
    if not isinstance(listed_raw, dict):
        raise ArtifactIntegrityError("brak listy plików w manifeście")
    listed = cast(dict[str, object], listed_raw)
    expected_files = {"direction.txt", *(f"{level_key(lv)}.txt" for lv in QUANTILE_LEVELS)}
    if set(listed) != expected_files or not all(isinstance(d, str) for d in listed.values()):
        raise ArtifactIntegrityError("lista plików w manifeście niezgodna z modelem")
    texts: dict[str, str] = {}
    for name, digest in listed.items():
        data = (directory / name).read_bytes()
        if _sha256(data) != digest:
            raise ArtifactIntegrityError(f"{name}: SHA-256 niezgodny z manifestem")
        texts[name] = data.decode()
    iso = cast(dict[str, list[float]], manifest["isotonic"])
    direction = DirectionModel(
        booster=lgb.Booster(model_str=texts["direction.txt"]),
        isotonic=Isotonic(np.asarray(iso["x"]), np.asarray(iso["y"])),
    )
    quantiles = QuantileModel(
        boosters=tuple(
            lgb.Booster(model_str=texts[f"{level_key(lv)}.txt"]) for lv in QUANTILE_LEVELS
        ),
        offsets=cast(dict[str, float], manifest["conformal_offsets"]),
    )
    return Artifact(manifest=manifest, models=Models(direction, quantiles))
