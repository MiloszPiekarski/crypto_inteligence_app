"""Ocena ryzyka z reguł w YAML (roadmapa E9, ścieżka pracy, punkt 4; decyzja P5 03.12.2026).

Reguły i ich znaczenie: `goatcash/fusion/config/risk.yaml` (wersjonowane). Silnik jest
ogólny: każda reguła sprawdza jedno wejście warunkiem `in` (lista wartości, null = brak
wartości) albo `above` (ściśle powyżej progu z parametrów fuzji). Powody w kolejności reguł
w pliku; poziom z liczby powodów krytycznych i zwykłych.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, Literal, cast

import yaml

Severity = Literal["krytyczny", "zwykly"]
INPUTS = ("dq_status", "regime", "var_95", "disagreement_js")
THRESHOLD_INPUTS = ("var_95", "disagreement_js")
LEVELS = ("niskie", "podwyższone", "wysokie")


@dataclass(frozen=True, slots=True)
class Rule:
    code: str
    input: str
    values: tuple[str | None, ...] | None  # warunek `in`
    above: bool  # warunek `above`
    severity: Severity


@dataclass(frozen=True, slots=True)
class RiskRules:
    version: int
    rules: tuple[Rule, ...]
    critical_for_high: int
    regular_for_high: int
    regular_for_elevated: int


@dataclass(frozen=True, slots=True)
class RiskInputs:
    dq_status: str | None
    regime: str | None
    var_95: float | None
    disagreement_js: float | None

    def get(self, name: str) -> str | float | None:
        return cast(str | float | None, getattr(self, name))


@dataclass(frozen=True, slots=True)
class Reason:
    code: str
    severity: Severity
    input: str
    value: str | float | None
    threshold: float | None


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    level: str
    reasons: tuple[Reason, ...]
    rules_version: int


def parse_rules(doc: Mapping[str, Any]) -> RiskRules:
    if tuple(doc.get("levels", ())) != LEVELS:
        raise ValueError(f"risk.yaml: poziomy muszą być {LEVELS}")
    rules: list[Rule] = []
    codes: set[str] = set()
    for raw in cast(list[dict[str, Any]], doc["rules"]):
        code, name, severity = str(raw["code"]), str(raw["input"]), raw["severity"]
        if name not in INPUTS:
            raise ValueError(f"risk.yaml: nieznane wejście {name!r} w regule {code}")
        if severity not in ("krytyczny", "zwykly"):
            raise ValueError(f"risk.yaml: zła waga {severity!r} w regule {code}")
        if code in codes:
            raise ValueError(f"risk.yaml: powtórzony kod {code}")
        codes.add(code)
        has_in, above = "in" in raw, bool(raw.get("above", False))
        if has_in == above:
            raise ValueError(f"risk.yaml: reguła {code} musi mieć dokładnie jeden warunek")
        if above and name not in THRESHOLD_INPUTS:
            raise ValueError(f"risk.yaml: wejście {name} nie ma progu (reguła {code})")
        values = (
            tuple(None if v is None else str(v) for v in cast(list[object], raw["in"]))
            if has_in
            else None
        )
        rules.append(Rule(code, name, values, above, severity))
    return RiskRules(
        version=int(doc["version"]),
        rules=tuple(rules),
        critical_for_high=int(doc["critical_for_high"]),
        regular_for_high=int(doc["regular_for_high"]),
        regular_for_elevated=int(doc["regular_for_elevated"]),
    )


def load_rules() -> RiskRules:
    text = files("goatcash.fusion").joinpath("config/risk.yaml").read_text("utf-8")
    return parse_rules(cast(dict[str, Any], yaml.safe_load(text)))


def _matches(rule: Rule, value: str | float | None, threshold: float | None) -> bool:
    if rule.values is not None:
        if value is None:
            return None in rule.values
        return isinstance(value, str) and value in rule.values
    if value is None or isinstance(value, str) or threshold is None:
        return False
    if not math.isfinite(value) or not math.isfinite(threshold):
        raise ValueError(f"{rule.code}: wartość albo próg nieskończony")
    return value > threshold


def level_of(reasons: Sequence[Reason], rules: RiskRules) -> str:
    critical = sum(1 for r in reasons if r.severity == "krytyczny")
    regular = sum(1 for r in reasons if r.severity == "zwykly")
    if critical >= rules.critical_for_high or regular >= rules.regular_for_high:
        return LEVELS[2]
    if regular >= rules.regular_for_elevated:
        return LEVELS[1]
    return LEVELS[0]


def assess_risk(
    inputs: RiskInputs, rules: RiskRules, thresholds: Mapping[str, float]
) -> RiskAssessment:
    """Poziom ryzyka i powody; progi `var_95` i `disagreement_js` są wymagane."""
    missing = [name for name in THRESHOLD_INPUTS if name not in thresholds]
    if missing:
        raise ValueError(f"brak progów oceny ryzyka: {missing}")
    reasons: list[Reason] = []
    for rule in rules.rules:
        value = inputs.get(rule.input)
        threshold = thresholds[rule.input] if rule.above else None
        if _matches(rule, value, threshold):
            reasons.append(Reason(rule.code, rule.severity, rule.input, value, threshold))
    return RiskAssessment(level_of(reasons, rules), tuple(reasons), rules.version)
