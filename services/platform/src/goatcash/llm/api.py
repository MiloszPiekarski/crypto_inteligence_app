"""Publiczny interfejs modułu llm (rozszerzenie 07.12.2026, ADR-0009, bramka G10p)."""

from __future__ import annotations

import os
from collections.abc import Mapping

from goatcash.llm._impl.config import (
    MICRO,
    Config,
    ModelPrice,
    Prompt,
    RoleConfig,
    load_config,
    load_prompt,
    parse_config,
    parse_prompt,
)
from goatcash.llm._impl.gateway import Gateway, Outcome, json_schema, parse_json, render_data
from goatcash.llm._impl.guard import (
    FAILURES_TO_OPEN,
    OPEN_S,
    Guard,
    MemoryGuard,
    Valkey,
    ValkeyGuard,
    budget_key,
)
from goatcash.llm._impl.job import (
    EVERY_H,
    BackgroundNarrations,
    NarrationJob,
    NarrativeStore,
    due,
    narrated,
)
from goatcash.llm._impl.narrator import (
    AGENT_LABELS,
    BASELINES,
    REGIME_LABELS,
    Counterpoint,
    Driver,
    NarrationInput,
    Narrative,
    Narrator,
    Prepared,
    RoleResult,
    build_data,
    checker,
    prepare,
    side_of,
    template_counterpoint,
    template_narrative,
)
from goatcash.llm._impl.numbers import Found, Reading, find_numbers, rounded, to_decimal
from goatcash.llm._impl.provider import (
    SDK_RETRIES,
    AnthropicProvider,
    Completion,
    ErrorKind,
    Provider,
    ProviderError,
    QueueProvider,
    Request,
    check_stop,
    text_completion,
)
from goatcash.llm._impl.store import (
    InMemoryNarrativeStore,
    Narrated,
    PostgresNarrativeStore,
    StoredNarrative,
)
from goatcash.llm._impl.validator import (
    ACRONYMS,
    CERTAINTY,
    COMMON_WORD_SYMBOLS,
    SYNONYMS,
    WORD_NUMBERS,
    AssetMatcher,
    AssetName,
    Facts,
    Validator,
    facts_of,
    names_in,
    number_problems,
    numbers_in,
)

API_KEY_ENV = "ANTHROPIC_API_KEY"


def provider_from_env(env: Mapping[str, str] | None = None) -> Provider | None:
    """Dostawca Anthropic, gdy jest klucz; bez klucza warstwa LLM jest wyłączona (szablony,
    ADR-0009 pkt 13). Wartość klucza nie jest nigdzie logowana."""
    key = (os.environ if env is None else env).get(API_KEY_ENV, "").strip()
    return AnthropicProvider(key) if key else None


def universe_validator() -> Validator:
    """Walidator z nazwami aktywów uniwersum (20 baz i kwotowanie)."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415

    u = load_universe()
    names = [AssetName(a.symbol, a.name) for a in (*u.bases, u.quote)]
    return Validator(AssetMatcher(names))


__all__ = [
    "ACRONYMS",
    "AGENT_LABELS",
    "API_KEY_ENV",
    "BASELINES",
    "CERTAINTY",
    "COMMON_WORD_SYMBOLS",
    "EVERY_H",
    "FAILURES_TO_OPEN",
    "MICRO",
    "OPEN_S",
    "REGIME_LABELS",
    "SDK_RETRIES",
    "SYNONYMS",
    "WORD_NUMBERS",
    "AnthropicProvider",
    "AssetMatcher",
    "AssetName",
    "BackgroundNarrations",
    "Completion",
    "Config",
    "Counterpoint",
    "Driver",
    "ErrorKind",
    "Facts",
    "Found",
    "Gateway",
    "Guard",
    "InMemoryNarrativeStore",
    "MemoryGuard",
    "ModelPrice",
    "Narrated",
    "NarrationInput",
    "NarrationJob",
    "Narrative",
    "NarrativeStore",
    "Narrator",
    "Outcome",
    "PostgresNarrativeStore",
    "Prepared",
    "Prompt",
    "Provider",
    "ProviderError",
    "QueueProvider",
    "Reading",
    "Request",
    "RoleConfig",
    "RoleResult",
    "StoredNarrative",
    "Validator",
    "Valkey",
    "ValkeyGuard",
    "budget_key",
    "build_data",
    "check_stop",
    "checker",
    "due",
    "facts_of",
    "find_numbers",
    "json_schema",
    "load_config",
    "load_prompt",
    "names_in",
    "narrated",
    "number_problems",
    "numbers_in",
    "parse_config",
    "parse_json",
    "parse_prompt",
    "prepare",
    "provider_from_env",
    "render_data",
    "rounded",
    "side_of",
    "template_counterpoint",
    "template_narrative",
    "text_completion",
    "to_decimal",
    "universe_validator",
]
