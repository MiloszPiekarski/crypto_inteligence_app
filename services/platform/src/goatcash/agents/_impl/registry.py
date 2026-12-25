"""Rejestr agentów z YAML (roadmapa E7, zakres 1) i budowa agentów z parametrami kalibracji."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any, cast

import yaml

from goatcash.agents._impl.agents import (
    AGENT_CLASSES,
    HORIZON,
    TREND_WIDTH,
    Agent,
    AgentSpec,
    HistoricalAgent,
    MlForecasterAgent,
    TrendAgent,
)
from goatcash.agents._impl.evidence import content_hash
from goatcash.agents._impl.params import AgentParams
from goatcash.features.api import FEATURE_NAMES, Pair
from goatcash.ml import api as ml

REGISTRY_VERSION = 1
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


def hyperparameters_hash(name: str, version: str, kind: str, raw: Mapping[str, Any]) -> str:
    """Skrót tego, co zmienia wynik agenta poza kodem: rodzaj, cechy i hiperparametry."""
    return content_hash(
        {
            "name": name,
            "version": version,
            "kind": kind,
            "required_features": list(raw["required_features"]),
            "hyperparameters": dict(raw["hyperparameters"]),
        }
    )[:16]


def parse_registry(text: str) -> tuple[AgentSpec, ...]:
    raw = cast(dict[str, Any], yaml.safe_load(text))
    if raw.get("version") != REGISTRY_VERSION:
        raise ValueError(f"nieznana wersja rejestru: {raw.get('version')!r}")
    specs: list[AgentSpec] = []
    for entry in cast(list[dict[str, Any]], raw["agents"]):
        name, version, kind = str(entry["name"]), str(entry["version"]), str(entry["kind"])
        if not _NAME.match(name) or not _SEMVER.match(version):
            raise ValueError(f"zła nazwa albo wersja agenta: {name} {version}")
        if kind not in AGENT_CLASSES:
            raise ValueError(f"{name}: nieznany rodzaj {kind}")
        unknown = set(entry["required_features"]) - set(FEATURE_NAMES)
        if unknown:
            raise ValueError(f"{name}: cechy spoza fs-1p: {sorted(unknown)}")
        expected = hyperparameters_hash(name, version, kind, entry)
        if entry["hyperparameters_hash"] != expected:
            raise ValueError(
                f"{name} {version}: skrót hiperparametrów {entry['hyperparameters_hash']} ≠ "
                f"{expected} (zmiana hiperparametrów wymaga nowej wersji agenta)"
            )
        hp = cast(dict[str, int | float], entry["hyperparameters"])
        specs.append(
            AgentSpec(
                name=name,
                version=version,
                kind=kind,
                calibrated=bool(entry["calibrated"]),
                description=" ".join(str(entry["description"]).split()),
                horizons=tuple(str(h) for h in entry["horizons"]),
                required_features=tuple(str(f) for f in entry["required_features"]),
                hyperparameters=hp,
                hyperparameters_hash=expected,
            )
        )
    names = [s.name for s in specs]
    if len(set(names)) != len(names):
        raise ValueError("powtórzona nazwa agenta w rejestrze")
    return tuple(specs)


def _config_text(name: str) -> str | None:
    path = files("goatcash.agents").joinpath(f"config/{name}")
    return path.read_text("utf-8") if path.is_file() else None


def load_params() -> AgentParams | None:
    """Parametry z kalibracji walk-forward (`config/params.json`); None przed kalibracją."""
    text = _config_text("params.json")
    return None if text is None else AgentParams.loads(text)


def load_walkforward_report() -> dict[str, Any] | None:
    """Raport walk-forward z kalibracji (`config/walkforward.json`); None przed kalibracją."""
    text = _config_text("walkforward.json")
    return None if text is None else cast(dict[str, Any], json.loads(text))


def load_ml_walkforward() -> dict[str, Any] | None:
    """Wynik walk-forward `ml_forecaster` (`config/ml_walkforward.json`, z przebiegu
    `fusion-report`, decyzja właściciela 03.12.2026, P10); None przed przypięciem."""
    text = _config_text("ml_walkforward.json")
    return None if text is None else cast(dict[str, Any], json.loads(text))


# Model ML (E8): artefakt nie jest w obrazie (kilka MB plików modeli), tylko na wolumenie
# serwera (`/srv/goatcash/models/ml_forecaster/<id>`, w kontenerze worker tylko do odczytu).
# Który artefakt jest zaufany, mówi plik `config/ml_forecaster.json` w repo (przypięty
# identyfikator i pełny SHA-256 manifestu po przebiegu `ml-report.yml`); wczytanie sprawdza
# SHA-256 manifestu przed plikami modelu, potem SHA-256 plików (zmieniony albo podmieniony
# artefakt = agent wyłączony z powodem).
ML_ARTIFACT_DIR_ENV = "GOATCASH_ML_ARTIFACT_DIR"
ML_ARTIFACT_DIR_DEFAULT = "/models/ml_forecaster"


_ID = re.compile(r"[0-9a-f]{16}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class MlConfig:
    artifact_id: str | None  # None: brak przypiętego artefaktu (agent wyłączony)
    experimental: bool | None  # z raportu G8p (ECE > 0,05); None przed raportem
    # Pełny SHA-256 manifestu (64 znaki hex, zaczyna się od `artifact_id`): przy przypięciu
    # w repo wymagany, bo 16 znaków to tylko 64 bity (podrobienie manifestu o tym samym
    # skrócie = drugi przeciwobraz 2^64); None tylko przy ręcznej weryfikacji samym ID.
    manifest_sha256: str | None = None


def load_ml_config(name: str = "ml_forecaster") -> MlConfig:
    """Przypięcie artefaktu agenta ML `name` z `config/<name>.json` (E8 pełne: także
    `ml_forecaster_4h` i `ml_forecaster_7d`)."""
    fname = f"{name}.json"
    text = _config_text(fname)
    if text is None:
        return MlConfig(None, None)
    raw = cast(dict[str, Any], json.loads(text))
    art = raw.get("artifact_id")
    sha = raw.get("manifest_sha256")
    exp = raw.get("experimental")
    if art is None:
        if sha is not None:
            raise ValueError(f"{fname}: manifest_sha256 bez artifact_id")
        return MlConfig(None, None if exp is None else bool(exp))
    if not _ID.fullmatch(str(art)):
        raise ValueError(f"{fname}: zły identyfikator artefaktu {art!r}")
    if not _SHA256.fullmatch(str(sha)) or not str(sha).startswith(str(art)):
        raise ValueError(
            f"{fname}: manifest_sha256 musi mieć 64 znaki hex i zaczynać się od"
            f" artifact_id (jest {sha!r})"
        )
    return MlConfig(str(art), None if exp is None else bool(exp), str(sha))


def load_ml_artifact(
    config: MlConfig | None = None, directory: Path | None = None, name: str = "ml_forecaster"
) -> tuple[ml.Artifact | None, str]:
    """Przypięty artefakt modelu ML z wolumenu albo (None, powód wyłączenia agenta).

    Nigdy nie rzuca: każdy błąd artefaktu wyłącza tylko agenta ML (z powodem), a nie
    cały worker z agentami E7, cechami i outboxem."""
    cfg = config if config is not None else load_ml_config(name)
    if cfg.artifact_id is None:
        return None, f"brak przypiętego artefaktu modelu ML (config/{name}.json)"
    if not _ID.fullmatch(cfg.artifact_id):
        return None, f"zły identyfikator artefaktu modelu ML: {cfg.artifact_id!r}"
    if cfg.manifest_sha256 is not None and not (
        _SHA256.fullmatch(cfg.manifest_sha256) and cfg.manifest_sha256.startswith(cfg.artifact_id)
    ):
        return None, f"zły SHA-256 manifestu modelu ML: {cfg.manifest_sha256!r}"
    root = directory or Path(os.environ.get(ML_ARTIFACT_DIR_ENV, ML_ARTIFACT_DIR_DEFAULT))
    path = root / cfg.artifact_id
    if not (path / "manifest.json").is_file():
        return None, f"brak artefaktu modelu ML {cfg.artifact_id} w {root}"
    try:
        return ml.load(path, expected_id=cfg.manifest_sha256 or cfg.artifact_id), ""
    except Exception as exc:  # każdy błąd: agent wyłączony z powodem, worker działa dalej
        return None, f"artefakt modelu ML {cfg.artifact_id} odrzucony: {exc!r}"[:500]


def load_ml_artifacts(
    specs: Sequence[AgentSpec], directory: Path | None = None
) -> dict[str, tuple[ml.Artifact | None, str]]:
    """Artefakty wszystkich agentów ML z rejestru (każdy z własnym przypięciem)."""
    return {
        s.name: load_ml_artifact(None, directory, s.name)
        for s in specs
        if s.kind == MlForecasterAgent.kind
    }


def load_registry() -> tuple[AgentSpec, ...]:
    """Rejestr z pliku w pakiecie (działa także z obrazu)."""
    text = files("goatcash.agents").joinpath("config/agents.yaml").read_text("utf-8")
    return parse_registry(text)


@dataclass(frozen=True, slots=True)
class AgentSet:
    agents: tuple[Agent, ...]
    disabled: Mapping[str, str]  # nazwa → powód (np. brak parametrów kalibracji)
    # agenci z horyzontem innym niż 24 h (E8 pełne): fuzja ich nie czyta, więc ocena ich
    # nie oczekuje
    other_horizons: frozenset[str] = frozenset()

    def by_name(self, name: str) -> Agent:
        for agent in self.agents:
            if agent.name == name:
                return agent
        raise KeyError(name)

    def expected(self) -> tuple[str, ...]:
        """Agenci, których dowodów oczekuje ocena E9 (`expected_agents`): aktywni w kolejności
        rejestru i wyłączeni przy starcie (posortowani), np. `ml_forecaster` bez artefaktu albo
        agent skalibrowany bez parametrów. Wyłączony agent nie ma dowodu, więc ocena ma
        adnotację „Ocena bez agenta …” (trzeci audyt E9, P1: wcześniej worker przekazywał tylko
        aktywnych i brak wyłączonego agenta był niewidoczny)."""
        active = tuple(a.name for a in self.agents if a.name not in self.other_horizons)
        return active + tuple(sorted(set(self.disabled) - self.other_horizons))


def _ml_agent(
    spec: AgentSpec,
    params: AgentParams | None,
    ml_artifacts: Mapping[str, tuple[ml.Artifact | None, str]] | None,
    ml_artifact: ml.Artifact | None,
    ml_missing: str,
) -> Agent | str:
    """Agent ML z jego przypiętym artefaktem albo powód wyłączenia."""
    if ml_artifacts is not None and spec.name in ml_artifacts:
        art, missing = ml_artifacts[spec.name]
    elif spec.name == "ml_forecaster":
        art, missing = ml_artifact, ml_missing
    else:
        art, missing = None, f"brak artefaktu modelu ML (config/{spec.name}.json)"
    if art is None:
        return missing
    if art.horizon != spec.horizons[0]:
        return f"artefakt {art.artifact_id} ma horyzont {art.horizon}, agent {spec.horizons[0]}"
    return MlForecasterAgent(spec, params, art)


def build_agents(  # noqa: PLR0913 (artefakty ML: wspólny i per agent)
    specs: Sequence[AgentSpec],
    params: AgentParams | None,
    universe: Sequence[Pair],
    *,
    ml_artifact: ml.Artifact | None = None,
    ml_missing: str = "brak artefaktu modelu ML",
    ml_artifacts: Mapping[str, tuple[ml.Artifact | None, str]] | None = None,
) -> AgentSet:
    """Agenci z rejestru; skalibrowani bez parametrów i model ML bez artefaktu są wyłączeni
    (z powodem), nie zgadywani."""
    agents: list[Agent] = []
    disabled: dict[str, str] = {}
    other = frozenset(s.name for s in specs if s.horizons != (HORIZON,))
    for spec in specs:
        if spec.kind == MlForecasterAgent.kind:
            built = _ml_agent(spec, params, ml_artifacts, ml_artifact, ml_missing)
            if isinstance(built, str):
                disabled[spec.name] = built
            else:
                agents.append(built)
            continue
        if spec.calibrated and (params is None or params.section_json(spec.kind) is None):
            disabled[spec.name] = "brak parametrów kalibracji"
            continue
        if spec.kind == TrendAgent.kind and params is not None and params.trend is not None:
            width = len(params.trend.model.coef)
            if width != TREND_WIDTH:
                disabled[spec.name] = (
                    f"parametry kalibracji z innej wersji agenta ({width} zmienne regresji,"
                    f" wersja {spec.version} ma {TREND_WIDTH}); potrzebna ponowna kalibracja"
                )
                continue
        cls = AGENT_CLASSES[spec.kind]
        if cls is HistoricalAgent:
            agents.append(HistoricalAgent(spec, params, universe))
        else:
            agents.append(cls(spec, params))
    return AgentSet(tuple(agents), disabled, other)
