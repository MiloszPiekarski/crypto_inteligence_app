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
    DECLINED_TEXT,
    UNAVAILABLE_DEFAULT,
    UNAVAILABLE_TEXT,
    ChatReply,
    Counterpoint,
    Facts,
    Narrative,
    facts_of,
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


def test_chat_prompt_examples_pass_schema_and_validator() -> None:
    """Przykłady czatu: dane = pytanie i wyniki narzędzi; fakty tylko z wyników (jak w
    `ChatTools.facts`), odmowa z `declined: true` i pustym `evidence`."""
    prompt = load_prompt("chat", load_config().role("chat").prompt_version)
    assert len(prompt.examples) >= 2
    declined = 0
    for ex in prompt.examples:
        data: dict[str, Any] = ex["data"]
        value = ChatReply.model_validate(ex["output"])
        results: list[dict[str, Any]] = data["wyniki"]
        refs = {d["id"] for r in results for d in r.get("dowody", [])}
        assets = {r["aktywo"]["symbol"] for r in results if "aktywo" in r}
        assets |= {r["aktywo"]["kwotowanie"] for r in results if "aktywo" in r}
        facts = facts_of({"wyniki": results}, assets, refs)
        if value.declined:
            declined += 1
            assert value.evidence == []
            continue
        assert V.all_problems(value.texts(), facts) == []
        assert set(value.evidence) <= refs
    assert declined >= 1


def test_generator_prompt_examples_pass_schema_and_check() -> None:
    """Przykłady generatora: szkic zgodny ze schematem i z treścią zdania (`check_draft`),
    co najmniej jedna odmowa."""
    from goatcash.llm.api import DraftContext, StrategyDraft, check_draft  # noqa: PLC0415

    prompt = load_prompt("generator", load_config().role("generator").prompt_version)
    declined = 0
    for ex in prompt.examples:
        data: dict[str, Any] = ex["data"]
        value = StrategyDraft.model_validate(ex["output"])
        symbols = [a["symbol"] for a in data["obserwowane_aktywa"]]
        ctx = DraftContext(data["zdanie"], symbols, V.assets)
        assert check_draft(value, ctx) == []
        declined += value.declined
    assert declined >= 1


def test_generator_fixed_texts_use_descriptive_language() -> None:
    from goatcash.http_api.generator import NOTE as GEN_NOTE  # noqa: PLC0415
    from goatcash.llm.api import (  # noqa: PLC0415
        FIELD_LABELS,
        GENERATOR_UNAVAILABLE_DEFAULT,
        GENERATOR_UNAVAILABLE_TEXT,
        INVALID_TEXT,
        REFUSAL_TEXT,
    )

    for text in (
        *REFUSAL_TEXT.values(),
        INVALID_TEXT,
        *FIELD_LABELS.values(),
        GENERATOR_UNAVAILABLE_DEFAULT,
        *GENERATOR_UNAVAILABLE_TEXT.values(),
        GEN_NOTE,
    ):
        assert e9_problems(text) == [], text


def test_chat_fixed_texts_use_descriptive_language() -> None:
    from goatcash.http_api.chat import NOTE  # noqa: PLC0415

    for text in (DECLINED_TEXT, UNAVAILABLE_DEFAULT, *UNAVAILABLE_TEXT.values(), NOTE):
        assert e9_problems(text) == [], text
