"""Język tekstów warstwy LLM (G10p `llm-language`, F-37; słownik wspólny z G9p).

Instrukcje promptów są skierowane do modelu (zawierają zakazy, więc i zakazane słowa),
a użytkownik ich nie widzi. Sprawdzamy to, co model ma naśladować i co trafia do
użytkownika: przykładowe odpowiedzi w promptach (schemat i walidator na danych przykładu),
szablony na wszystkich ocenach wzorcowych i stałe teksty modułu."""

from __future__ import annotations

from typing import Any

import pytest
from llm_data import cases

from goatcash.fusion.api import problems as e9_problems
from goatcash.llm.api import (
    Counterpoint,
    Facts,
    Narrative,
    load_config,
    load_prompt,
    numbers_in,
    prepare,
    template_counterpoint,
    template_narrative,
    universe_validator,
)

V = universe_validator()
ROLES = {"narrator": Narrative, "advocate": Counterpoint}


@pytest.mark.parametrize("role", sorted(ROLES))
def test_prompt_examples_pass_schema_and_validator(role: str) -> None:
    prompt = load_prompt(role, load_config().role(role).prompt_version)
    assert prompt.examples, "prompt bez przykładu"
    for ex in prompt.examples:
        data: dict[str, Any] = ex["data"]
        value = ROLES[role].model_validate(ex["output"])
        refs = frozenset(d["id"] for d in data.get("dowody", []))
        assets = frozenset({data["aktywo"]["symbol"], data["aktywo"]["kwotowanie"]})
        facts = Facts(tuple(numbers_in(data)), assets, refs)
        assert V.all_problems(value.texts(), facts) == []
        assert set(value.refs()) <= refs


def test_templates_use_descriptive_language_on_all_cases() -> None:
    found: list[str] = []
    for i, c in enumerate(cases()):
        prep = prepare(c.input())
        for value in (template_narrative(prep.data), template_counterpoint(prep.data)):
            assert value is not None
            for path, text in value.texts():
                found += [f"{i} {path}: {p}" for p in e9_problems(text)]
    assert found == []


def test_validator_uses_shared_e9_dictionary() -> None:
    """Każde naruszenie słownika E9 jest naruszeniem walidatora (ten sam słownik)."""
    facts = Facts((), frozenset({"BTC"}))
    for text in ("Kup teraz.", "Należy poczekać.", "Rozważ wyjście.", "Sprzedaj.", "Trzymaj."):
        assert e9_problems(text), text
        assert any(p in V.problems(text, facts) for p in e9_problems(text)), text
