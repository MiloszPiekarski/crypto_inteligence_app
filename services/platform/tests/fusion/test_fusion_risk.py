"""Ocena ryzyka: tabela przypadków reguł 100% zgodna (G9p, check `risk-rules`; F-16).

Dwie niezależne kontrole wobec prawdziwego `config/risk.yaml`:
1. **tabela pisana ręcznie** (każda reguła osobno, pary, granice progów, braki wejść)
   z oczekiwanym poziomem i listą powodów w kolejności reguł;
2. **wszystkie kombinacje** (DQ 5 × reżim 4 × VaR 4 × niezgoda 4 = 320) wobec osobno
   zapisanego opisu reguł z karty E9 i decyzji P5 (krytyczne: DQ stale/down, panika;
   zwykłe: DQ degraded, brak DQ, brak reżimu, VaR > próg, brak VaR, niezgoda > próg, brak
   niezgody; wysokie przy ≥ 1 krytycznym albo ≥ 2 zwykłych, podwyższone przy 1 zwykłym).
"""

from __future__ import annotations

import itertools
from typing import Any

import pytest
import yaml
from fu_helpers import RULES

from goatcash.fusion.api import LEVELS, RiskInputs, assess_risk, load_rules, parse_rules

TH = {"var_95": 0.06, "disagreement_js": 0.03}
LOW, ELEVATED, HIGH = "niskie", "podwyższone", "wysokie"

# (dq, reżim, VaR, JS) → (poziom, powody)
TABLE: list[tuple[str | None, str | None, float | None, float | None, str, tuple[str, ...]]] = [
    ("ok", "range", 0.03, 0.01, LOW, ()),
    ("ok", "trend_up", 0.06, 0.03, LOW, ()),  # równe progom: nie „powyżej”
    ("ok", "high_volatility", 0.0599, 0.0299, LOW, ()),
    ("degraded", "range", 0.03, 0.01, ELEVATED, ("dq_obnizona",)),
    ("stale", "range", 0.03, 0.01, HIGH, ("dq_niedostepne",)),
    ("down", "range", 0.03, 0.01, HIGH, ("dq_niedostepne",)),
    (None, "range", 0.03, 0.01, ELEVATED, ("dq_nieznana",)),
    ("ok", "crisis", 0.03, 0.01, HIGH, ("panika",)),
    ("ok", None, 0.03, 0.01, ELEVATED, ("rezim_brak",)),
    ("ok", "range", 0.0601, 0.01, ELEVATED, ("var_wysoki",)),
    ("ok", "range", None, 0.01, ELEVATED, ("var_brak",)),
    ("ok", "range", 0.03, 0.0301, ELEVATED, ("niezgoda_wysoka",)),
    ("ok", "range", 0.03, None, ELEVATED, ("niezgoda_brak",)),
    ("ok", "range", 0.07, 0.04, HIGH, ("var_wysoki", "niezgoda_wysoka")),
    ("degraded", "range", 0.07, 0.01, HIGH, ("dq_obnizona", "var_wysoki")),
    ("degraded", "crisis", 0.03, 0.01, HIGH, ("dq_obnizona", "panika")),
    (
        "down",
        "crisis",
        0.07,
        0.04,
        HIGH,
        ("dq_niedostepne", "panika", "var_wysoki", "niezgoda_wysoka"),
    ),
    (None, None, None, None, HIGH, ("dq_nieznana", "rezim_brak", "var_brak", "niezgoda_brak")),
    ("ok", None, None, 0.01, HIGH, ("rezim_brak", "var_brak")),
    ("ok", "trend_down", 0.03, 0.01, LOW, ()),
    ("ok", "crisis", 0.07, 0.04, HIGH, ("panika", "var_wysoki", "niezgoda_wysoka")),
    ("degraded", None, 0.03, 0.01, HIGH, ("dq_obnizona", "rezim_brak")),
    ("ok", "range", 1.5, 0.01, ELEVATED, ("var_wysoki",)),
    ("ok", "range", 0.0, 0.0, LOW, ()),
]


@pytest.mark.parametrize(("dq", "regime", "var", "js", "level", "codes"), TABLE)
def test_table_of_cases(  # noqa: PLR0913, PLR0917 (wiersz tabeli)
    dq: str | None,
    regime: str | None,
    var: float | None,
    js: float | None,
    level: str,
    codes: tuple[str, ...],
) -> None:
    got = assess_risk(RiskInputs(dq, regime, var, js), RULES, TH)
    assert got.level == level
    assert tuple(r.code for r in got.reasons) == codes
    assert got.rules_version == 1


def independent(dq: str | None, regime: str | None, var: str, js: str) -> str:
    """Reguły z karty E9 i decyzji P5, zapisane niezależnie od silnika i pliku YAML."""
    critical = int(dq in ("stale", "down")) + int(regime == "crisis")
    regular = (
        int(dq == "degraded")
        + int(dq is None)
        + int(regime is None)
        + int(var in ("above", "missing"))
        + int(js in ("above", "missing"))
    )
    if critical >= 1 or regular >= 2:
        return HIGH
    return ELEVATED if regular == 1 else LOW


VALUE = {"below": 0.5, "equal": 1.0, "above": 1.5, "missing": None}


def test_all_combinations_match_independent_rules() -> None:
    combos = list(
        itertools.product(
            ["ok", "degraded", "stale", "down", None],
            ["range", "crisis", "high_volatility", None],
            list(VALUE),
            list(VALUE),
        )
    )
    assert len(combos) == 320
    th = {"var_95": 1.0, "disagreement_js": 1.0}
    agree = 0
    for dq, regime, var, js in combos:
        got = assess_risk(RiskInputs(dq, regime, VALUE[var], VALUE[js]), RULES, th)
        assert got.level == independent(dq, regime, var, js), (dq, regime, var, js)
        assert got.level in LEVELS
        agree += 1
    assert agree == len(combos)  # 100% zgodnych


def test_committed_rules_are_loaded() -> None:
    rules = load_rules()
    assert rules.version == 1
    assert [r.code for r in rules.rules] == [
        "dq_niedostepne",
        "dq_obnizona",
        "dq_nieznana",
        "panika",
        "rezim_brak",
        "var_wysoki",
        "var_brak",
        "niezgoda_wysoka",
        "niezgoda_brak",
    ]
    assert (rules.critical_for_high, rules.regular_for_high, rules.regular_for_elevated) == (
        1,
        2,
        1,
    )


def _doc() -> dict[str, Any]:
    return {
        "version": 1,
        "levels": list(LEVELS),
        "critical_for_high": 1,
        "regular_for_high": 2,
        "regular_for_elevated": 1,
        "rules": [{"code": "x", "input": "var_95", "above": True, "severity": "zwykly"}],
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"input": "price"}, "nieznane wejście"),
        ({"severity": "duży"}, "zła waga"),
        ({"in": ["a"]}, "dokładnie jeden warunek"),
        ({"above": False}, "dokładnie jeden warunek"),
        ({"input": "regime"}, "nie ma progu"),
    ],
)
def test_invalid_rules_rejected(change: dict[str, Any], message: str) -> None:
    doc = _doc()
    doc["rules"][0].update(change)
    with pytest.raises(ValueError, match=message):
        parse_rules(doc)


def test_duplicate_code_and_levels_rejected() -> None:
    doc = _doc()
    doc["rules"].append(dict(doc["rules"][0]))
    with pytest.raises(ValueError, match="powtórzony kod"):
        parse_rules(doc)
    doc = _doc()
    doc["levels"] = ["niskie", "wysokie"]
    with pytest.raises(ValueError, match="poziomy"):
        parse_rules(doc)


def test_thresholds_required_and_finite() -> None:
    with pytest.raises(ValueError, match="brak progów"):
        assess_risk(RiskInputs("ok", "range", 0.1, 0.1), RULES, {"var_95": 0.1})
    with pytest.raises(ValueError, match="nieskończony"):
        assess_risk(RiskInputs("ok", "range", float("nan"), 0.1), RULES, TH)


def test_rules_yaml_documents_inputs_and_levels() -> None:
    from importlib.resources import files  # noqa: PLC0415

    text = files("goatcash.fusion").joinpath("config/risk.yaml").read_text("utf-8")
    doc = yaml.safe_load(text)
    assert doc["levels"] == ["niskie", "podwyższone", "wysokie"]
    assert "90. percentyl z okresu rozgrzewki" in text
