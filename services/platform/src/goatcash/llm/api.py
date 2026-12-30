"""Publiczny interfejs modułu llm (rozszerzenie 07.12.2026, ADR-0009, bramka G10p)."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping

from goatcash.llm._impl.chat import (
    DECLINED_TEXT,
    FEATURE_LABELS,
    GENERAL_TERMS,
    MAX_QUESTION,
    MEMORY_PROMPT,
    NO_NEWS_TEXT,
    PLATFORM_INFO,
    TOOL_LABELS,
    UNAVAILABLE_DEFAULT,
    UNAVAILABLE_TEXT,
    Chat,
    ChatAnswer,
    ChatReply,
    ChatSources,
    ChatTools,
    EvidenceLink,
    HourBar,
    MarketRow,
    biggest_moves,
    btc_correlation,
    declined_text,
    is_disclaimer,
    market_stats,
    memory_supported,
    price_stats,
    prune,
    sentences,
)
from goatcash.llm._impl.config import (
    MICRO,
    MONTH_USD_DEFAULT,
    Config,
    ModelPrice,
    Prompt,
    RoleConfig,
    load_config,
    load_prompt,
    parse_config,
    parse_prompt,
)
from goatcash.llm._impl.gateway import (
    FAILOVER_KINDS,
    MAX_ATTEMPTS,
    MAX_TOOL_STEPS,
    TOOL_LIMIT_TEXT,
    UNKNOWN_TOOL,
    USER_SHARE,
    Called,
    Conversation,
    Doubt,
    Gateway,
    Outcome,
    Step,
    ToolRunner,
    json_schema,
    leaked,
    only_doubts,
    owner_budget,
    parse_json,
    render_data,
    visible_step,
)
from goatcash.llm._impl.generator import (
    ASSET_MISSING_TEXT,
    FIELD_LABELS,
    INVALID_TEXT,
    MAX_SENTENCE,
    NAME_UNCLEAR_TEXT,
    PERIOD_DAYS,
    REFUSAL_TEXT,
    BacktestDraft,
    DraftContext,
    Generator,
    StrategyDraft,
    build_request,
    candle_interval,
    check_draft,
    e11_problems,
    named_strategies,
    parse_numbers,
    parse_period,
    sentence_numbers,
)
from goatcash.llm._impl.generator import UNAVAILABLE_DEFAULT as GENERATOR_UNAVAILABLE_DEFAULT
from goatcash.llm._impl.generator import UNAVAILABLE_TEXT as GENERATOR_UNAVAILABLE_TEXT
from goatcash.llm._impl.guard import (
    FAILURES_TO_OPEN,
    MONTH_GROUP,
    MONTH_TTL_S,
    OPEN_S,
    Guard,
    MemoryGuard,
    Valkey,
    ValkeyGuard,
    breaker_keys,
    budget_key,
    budget_ttl,
    valkey_client,
)
from goatcash.llm._impl.job import (
    EVERY_H,
    BackgroundNarrations,
    NarrationJob,
    NarrativeStore,
    due,
    narrated,
)
from goatcash.llm._impl.memory import (
    MEMORY_TOKEN_MAX,
    NUMBER_MASK,
    MemorySeal,
    Turn,
    key_from_text,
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
    template_counterpoint,
    template_narrative,
)
from goatcash.llm._impl.numbers import Found, Reading, find_numbers, rounded, to_decimal
from goatcash.llm._impl.openai_compat import (
    OpenAICompatProvider,
    Response,
    Transport,
    from_body,
    to_body,
    to_messages,
)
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
    safe_log,
    stored_problems,
)

API_KEY_ENV = "ANTHROPIC_API_KEY"
# Dostawca zapasowy (E10-3): adres API zgodnego z OpenAI (nie jest sekretem) i klucz (sekret:
# SOPS w środowisku, nigdy w repo). Bez obu zmiennych modele zapasowe tego dostawcy są
# pomijane, a bramka działa jak przed E10-3.
BACKUP_URL_ENV = "LLM_BACKUP_BASE_URL"
BACKUP_KEY_ENV = "LLM_BACKUP_API_KEY"
# Klucz podpisu tokenu pamięci rozmów (E10-11; sekret w SOPS, opcjonalny): bez zmiennej klucz
# jest losowy przy starcie procesu (API działa w jednym procesie).
MEMORY_KEY_ENV = "GOATCASH_CHAT_MEMORY_KEY"


def memory_seal_from_env(env: Mapping[str, str] | None = None) -> MemorySeal:
    """Pieczęć tokenu pamięci rozmów; zły klucz w zmiennej to błąd startu (`ValueError`)."""
    return MemorySeal(key_from_text((os.environ if env is None else env).get(MEMORY_KEY_ENV)))


def provider_from_env(env: Mapping[str, str] | None = None) -> Provider | None:
    """Dostawca Anthropic, gdy jest klucz; bez klucza warstwa LLM jest wyłączona (szablony,
    ADR-0009 pkt 13). Wartość klucza nie jest nigdzie logowana."""
    key = (os.environ if env is None else env).get(API_KEY_ENV, "").strip()
    return AnthropicProvider(key) if key else None


def backups_from_env(env: Mapping[str, str] | None = None) -> dict[str, Provider]:
    """Dostawcy zapasowi po nazwie z `models.yaml` (dziś jeden: `openai_compat`). Zły adres
    (nie `https://`) wyłącza dostawcę zapasowego z ostrzeżeniem bez wartości zmiennych."""
    source = os.environ if env is None else env
    url = source.get(BACKUP_URL_ENV, "").strip()
    key = source.get(BACKUP_KEY_ENV, "").strip()
    if not url or not key:
        return {}
    try:
        return {OpenAICompatProvider.name: OpenAICompatProvider(url, key)}
    except ValueError:
        logging.getLogger("goatcash.llm").warning(
            "dostawca zapasowy LLM wyłączony: %s musi zaczynać się od https://", BACKUP_URL_ENV
        )
        return {}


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
    "ASSET_MISSING_TEXT",
    "BACKUP_KEY_ENV",
    "BACKUP_URL_ENV",
    "BASELINES",
    "CERTAINTY",
    "COMMON_WORD_SYMBOLS",
    "DECLINED_TEXT",
    "EVERY_H",
    "FAILOVER_KINDS",
    "FAILURES_TO_OPEN",
    "FEATURE_LABELS",
    "FIELD_LABELS",
    "GENERAL_TERMS",
    "GENERATOR_UNAVAILABLE_DEFAULT",
    "GENERATOR_UNAVAILABLE_TEXT",
    "INVALID_TEXT",
    "MAX_ATTEMPTS",
    "MAX_QUESTION",
    "MAX_SENTENCE",
    "MAX_TOOL_STEPS",
    "MEMORY_KEY_ENV",
    "MEMORY_PROMPT",
    "MEMORY_TOKEN_MAX",
    "MICRO",
    "MONTH_GROUP",
    "MONTH_TTL_S",
    "MONTH_USD_DEFAULT",
    "NAME_UNCLEAR_TEXT",
    "NO_NEWS_TEXT",
    "NUMBER_MASK",
    "OPEN_S",
    "PERIOD_DAYS",
    "PLATFORM_INFO",
    "REFUSAL_TEXT",
    "REGIME_LABELS",
    "SDK_RETRIES",
    "SYNONYMS",
    "TOOL_LABELS",
    "TOOL_LIMIT_TEXT",
    "UNAVAILABLE_DEFAULT",
    "UNAVAILABLE_TEXT",
    "UNKNOWN_TOOL",
    "USER_SHARE",
    "WORD_NUMBERS",
    "AnthropicProvider",
    "AssetMatcher",
    "AssetName",
    "BackgroundNarrations",
    "BacktestDraft",
    "Called",
    "Chat",
    "ChatAnswer",
    "ChatReply",
    "ChatSources",
    "ChatTools",
    "Completion",
    "Config",
    "Conversation",
    "Counterpoint",
    "Doubt",
    "DraftContext",
    "Driver",
    "ErrorKind",
    "EvidenceLink",
    "Facts",
    "Found",
    "Gateway",
    "Generator",
    "Guard",
    "HourBar",
    "InMemoryNarrativeStore",
    "MarketRow",
    "MemoryGuard",
    "MemorySeal",
    "ModelPrice",
    "Narrated",
    "NarrationInput",
    "NarrationJob",
    "Narrative",
    "NarrativeStore",
    "Narrator",
    "OpenAICompatProvider",
    "Outcome",
    "PostgresNarrativeStore",
    "Prepared",
    "Prompt",
    "Provider",
    "ProviderError",
    "QueueProvider",
    "Reading",
    "Request",
    "Response",
    "RoleConfig",
    "RoleResult",
    "Step",
    "StoredNarrative",
    "StrategyDraft",
    "ToolRunner",
    "Transport",
    "Turn",
    "Validator",
    "Valkey",
    "ValkeyGuard",
    "backups_from_env",
    "biggest_moves",
    "breaker_keys",
    "btc_correlation",
    "budget_key",
    "budget_ttl",
    "build_data",
    "build_request",
    "candle_interval",
    "check_draft",
    "check_stop",
    "checker",
    "declined_text",
    "due",
    "e11_problems",
    "facts_of",
    "find_numbers",
    "from_body",
    "is_disclaimer",
    "json_schema",
    "leaked",
    "load_config",
    "load_prompt",
    "market_stats",
    "memory_seal_from_env",
    "memory_supported",
    "named_strategies",
    "names_in",
    "narrated",
    "number_problems",
    "numbers_in",
    "only_doubts",
    "owner_budget",
    "parse_config",
    "parse_json",
    "parse_numbers",
    "parse_period",
    "parse_prompt",
    "prepare",
    "price_stats",
    "provider_from_env",
    "prune",
    "render_data",
    "rounded",
    "safe_log",
    "sentence_numbers",
    "sentences",
    "stored_problems",
    "template_counterpoint",
    "template_narrative",
    "text_completion",
    "to_body",
    "to_decimal",
    "to_messages",
    "universe_validator",
    "valkey_client",
    "visible_step",
]
