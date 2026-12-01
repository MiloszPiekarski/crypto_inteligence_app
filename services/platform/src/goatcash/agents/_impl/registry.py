"""Rejestr agentów z YAML (roadmapa E7, zakres 1) i budowa agentów z parametrami kalibracji."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, cast

import yaml

from goatcash.agents._impl.agents import AGENT_CLASSES, Agent, AgentSpec, HistoricalAgent
from goatcash.agents._impl.evidence import content_hash
from goatcash.agents._impl.params import AgentParams
from goatcash.features.api import FEATURE_NAMES, Pair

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


def load_registry() -> tuple[AgentSpec, ...]:
    """Rejestr z pliku w pakiecie (działa także z obrazu)."""
    text = files("goatcash.agents").joinpath("config/agents.yaml").read_text("utf-8")
    return parse_registry(text)


@dataclass(frozen=True, slots=True)
class AgentSet:
    agents: tuple[Agent, ...]
    disabled: Mapping[str, str]  # nazwa → powód (np. brak parametrów kalibracji)

    def by_name(self, name: str) -> Agent:
        for agent in self.agents:
            if agent.name == name:
                return agent
        raise KeyError(name)


def build_agents(
    specs: Sequence[AgentSpec], params: AgentParams | None, universe: Sequence[Pair]
) -> AgentSet:
    """Agenci z rejestru; skalibrowani bez parametrów są wyłączeni (z powodem), nie zgadywani."""
    agents: list[Agent] = []
    disabled: dict[str, str] = {}
    for spec in specs:
        if spec.calibrated and (params is None or params.section_json(spec.kind) is None):
            disabled[spec.name] = "brak parametrów kalibracji"
            continue
        cls = AGENT_CLASSES[spec.kind]
        if cls is HistoricalAgent:
            agents.append(HistoricalAgent(spec, params, universe))
        else:
            agents.append(cls(spec, params))
    return AgentSet(tuple(agents), disabled)
