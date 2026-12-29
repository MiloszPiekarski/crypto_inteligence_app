"""Konfiguracja ról (`config/models.yaml`) i prompty (`prompts/<rola>/vN.yaml`) (ADR-0009 pkt 3
i 4; roadmapa E10 pkt 1 i 2).

Prompt to plik YAML: `instructions` (instrukcja systemowa, bez danych użytkownika i bez
wartości z danych), `retry` (dopisek przy jedynym ponowieniu, z listą naruszeń walidatora)
i `examples` (przykładowe dane i odpowiedź; test sprawdza, że każdy przykład przechodzi
schemat i walidator, więc prompt nie uczy modelu tego, czego walidator nie przepuści).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, cast

import yaml

MICRO = 1_000_000
CHARS_PER_TOKEN = 2.5  # ostrożnie dla polskiego (nowy tokenizer liczy więcej tokenów)


@dataclass(frozen=True, slots=True)
class ModelPrice:
    model: str
    provider: str
    input_usd_per_mtok: float
    output_usd_per_mtok: float
    max_prompt_tokens: int

    def micro_usd(self, input_tokens: int, output_tokens: int) -> int:
        """Koszt w mikrodolarach (w górę: nigdy mniej niż rzeczywisty)."""
        usd = input_tokens * self.input_usd_per_mtok + output_tokens * self.output_usd_per_mtok
        return math.ceil(usd)  # (tokeny × USD/1 mln tokenów) = mikrodolary


# Budżet LLM W3 (decyzja właściciela 29.12.2026: „Budżet 5 USD tak”, miesięcznie, wszystkie
# wywołania prawdziwych modeli): 3,5 USD na staging i produkcję (wszystkie role w bramce, także
# analityk newsów Mózgu AI) i 1,5 USD na płatne ewaluacje (`llm-eval`, limit w `real_eval.py`).
# Konfiguracja bez `budget_usd_per_month` dostaje ten limit domyślnie, więc żadna rola go nie
# omija; wyższa wartość w pliku jest błędem wczytania (zmiana W3 = decyzja właściciela).
MONTH_USD_DEFAULT = 3.5


@dataclass(frozen=True, slots=True)
class RoleConfig:
    role: str
    model: ModelPrice
    prompt_version: int
    budget: str
    budget_micro_usd: int
    max_tokens: int
    timeout_s: float
    effort: str
    # Modele zapasowe w kolejności (E10-3, roadmapa E10 pkt 1 „kolejność zapasowa”): bramka
    # próbuje ich po błędzie dostawcy, otwartym wyłączniku albo braku budżetu na droższy model.
    fallbacks: tuple[ModelPrice, ...] = ()
    # Łączny limit miesięczny wszystkich ról (W3, decyzja właściciela 29.12.2026): wspólny
    # licznik w Valkey dla każdej konfiguracji, także analityka newsów Mózgu AI.
    month_micro_usd: int = round(MONTH_USD_DEFAULT * 1_000_000)

    def __post_init__(self) -> None:
        """Limit W3 pilnowany także poza `parse_config` (np. `replace` w kodzie)."""
        if not 0 <= self.month_micro_usd <= round(MONTH_USD_DEFAULT * 1_000_000):
            raise ValueError(f"rola {self.role}: month_micro_usd {self.month_micro_usd} poza W3")

    @property
    def chain(self) -> tuple[ModelPrice, ...]:
        """Model główny i zapasowe, w kolejności prób."""
        return (self.model, *self.fallbacks)

    def worst_case_micro_usd(self, prompt_chars: int, model: ModelPrice | None = None) -> int:
        tokens_in = math.ceil(prompt_chars / CHARS_PER_TOKEN)
        return (model or self.model).micro_usd(tokens_in, self.max_tokens)


@dataclass(frozen=True, slots=True)
class Prompt:
    role: str
    version: int
    instructions: str
    retry: str
    examples: tuple[Mapping[str, Any], ...]

    @property
    def tag(self) -> str:
        return f"{self.role}/v{self.version}"

    @property
    def system(self) -> str:
        """Instrukcja systemowa z przykładami (dane przykładu w znaczniku `<dane>` jak dane
        prawdziwe, odpowiedź jako JSON)."""
        parts = [self.instructions]
        for i, ex in enumerate(self.examples, start=1):
            data = json.dumps(ex["data"], ensure_ascii=False)
            output = json.dumps(ex["output"], ensure_ascii=False)
            parts.append(f"Przykład {i}.\n<dane>\n{data}\n</dane>\nOdpowiedź:\n{output}")
        return "\n\n".join(parts)


@dataclass(frozen=True, slots=True)
class Config:
    roles: Mapping[str, RoleConfig]

    def role(self, name: str) -> RoleConfig:
        return self.roles[name]


PROVIDERS = frozenset({"anthropic", "openai_compat"})  # dostawcy, których bramka umie wołać


def parse_config(doc: Mapping[str, Any]) -> Config:
    models: dict[str, ModelPrice] = {}
    for name, raw in cast(Mapping[str, Mapping[str, Any]], doc["models"]).items():
        if str(raw["provider"]) not in PROVIDERS:  # literówka = model zawsze pomijany
            raise ValueError(f"models.yaml: model {name} ma nieznanego dostawcę {raw['provider']}")
        models[name] = ModelPrice(
            model=name,
            provider=str(raw["provider"]),
            input_usd_per_mtok=float(raw["input_usd_per_mtok"]),
            output_usd_per_mtok=float(raw["output_usd_per_mtok"]),
            max_prompt_tokens=int(raw["max_prompt_tokens"]),
        )
    budgets = {k: float(v) for k, v in cast(Mapping[str, Any], doc["budgets_usd_per_day"]).items()}
    month_usd = float(doc.get("budget_usd_per_month", MONTH_USD_DEFAULT))
    if not 0 <= month_usd <= MONTH_USD_DEFAULT:
        raise ValueError(
            f"models.yaml: budget_usd_per_month {month_usd} poza [0, {MONTH_USD_DEFAULT}] (W3)"
        )
    roles: dict[str, RoleConfig] = {}
    for name, raw in cast(Mapping[str, Mapping[str, Any]], doc["roles"]).items():
        budget = str(raw["budget"])
        if budget not in budgets:
            raise ValueError(f"models.yaml: rola {name} ma nieznany budżet {budget}")
        if str(raw["model"]) not in models:
            raise ValueError(f"models.yaml: rola {name} ma nieznany model {raw['model']}")
        fallbacks = [str(m) for m in cast(Sequence[Any], raw.get("fallbacks") or ())]
        for m in fallbacks:
            if m not in models:
                raise ValueError(f"models.yaml: rola {name} ma nieznany model zapasowy {m}")
        if len({str(raw["model"]), *fallbacks}) != 1 + len(fallbacks):
            raise ValueError(f"models.yaml: rola {name} powtarza model w łańcuchu zapasowym")
        roles[name] = RoleConfig(
            role=name,
            model=models[str(raw["model"])],
            prompt_version=int(raw["prompt"]),
            budget=budget,
            budget_micro_usd=round(budgets[budget] * MICRO),
            max_tokens=int(raw["max_tokens"]),
            timeout_s=float(raw["timeout_s"]),
            effort=str(raw["effort"]),
            fallbacks=tuple(models[m] for m in fallbacks),
            month_micro_usd=round(month_usd * MICRO),
        )
    return Config(roles=roles)


def load_config() -> Config:
    text = files("goatcash.llm").joinpath("config/models.yaml").read_text("utf-8")
    return parse_config(cast(Mapping[str, Any], yaml.safe_load(text)))


def parse_prompt(doc: Mapping[str, Any]) -> Prompt:
    examples = cast(Sequence[Mapping[str, Any]], doc.get("examples") or ())
    return Prompt(
        role=str(doc["role"]),
        version=int(doc["version"]),
        instructions=str(doc["instructions"]).strip(),
        retry=str(doc["retry"]).strip(),
        examples=tuple(examples),
    )


def load_prompt(role: str, version: int) -> Prompt:
    path = files("goatcash.llm").joinpath(f"prompts/{role}/v{version}.yaml")
    prompt = parse_prompt(cast(Mapping[str, Any], yaml.safe_load(path.read_text("utf-8"))))
    if (prompt.role, prompt.version) != (role, version):
        raise ValueError(f"prompt {role}/v{version}: nagłówek {prompt.role}/v{prompt.version}")
    return prompt
