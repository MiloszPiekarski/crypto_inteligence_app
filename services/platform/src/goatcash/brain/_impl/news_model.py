"""Analityk newsów (BA6, część 3): tytuł → pięć odpowiedzi modelu → rekord w bazie.

Osobny proces, bo model odpowiada wolno i czyta obcy tekst. Model wybiera wyłącznie z list, więc
żaden jego tekst nigdzie nie trafia. Budżet roli w `config/news.yaml` to 0 USD: bez decyzji
właściciela (W3) bramka nie wyśle ani jednego zapytania, nawet z kluczem w środowisku.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, cast

import yaml

from goatcash.brain._impl.news import RUNS, Answer, NewsItem, NewsRecord, combine
from goatcash.llm.api import Config, Gateway, Prompt, parse_config, parse_prompt

LOG = logging.getLogger("goatcash.brain")
ROLE = "news"


def _yaml(name: str) -> Mapping[str, Any]:
    text = files("goatcash.brain").joinpath(f"config/{name}").read_text("utf-8")
    return cast("Mapping[str, Any]", yaml.safe_load(text))


def news_config() -> Config:
    return parse_config(_yaml("news.yaml"))


def news_prompt(role: str, version: int) -> Prompt:
    prompt = parse_prompt(_yaml(f"news-prompt-v{version}.yaml"))
    if (prompt.role, prompt.version) != (role, version):
        raise ValueError(f"prompt {role}/v{version}: nagłówek {prompt.tag}")
    return prompt


@dataclass(frozen=True, slots=True)
class Analysed:
    """Rekord albo powód, dla którego go nie ma, i koszt (także nieudanej próby)."""

    record: NewsRecord | None
    reason: str
    cost_micro_usd: int


def analyse(gateway: Gateway, item: NewsItem, named: Sequence[str]) -> Analysed:
    """Pięć niezależnych odpowiedzi na to samo pytanie. Pierwszy brak odpowiedzi kończy próbę:
    rekord z mniejszej liczby odpowiedzi udawałby zgodność, której nie sprawdzono."""
    data = {
        "tytul": item.title,
        "zrodlo": item.source,
        "kategoria": item.category,
        "coiny": list(named),
    }
    allowed = frozenset(named)

    def check(answer: Answer) -> list[str]:
        extra = sorted(set(answer.coins) - allowed)
        return [f"coins: spoza listy `coiny` ({len(extra)})"] if extra else []

    answers: list[Answer] = []
    cost = 0
    for _ in range(RUNS):
        out = gateway.structured(ROLE, data, Answer, check)
        cost += out.cost_micro_usd
        if out.value is None:
            return Analysed(None, out.reason or "invalid", cost)
        answers.append(out.value)
    return Analysed(combine(answers, item, named), "", cost)


def analyse_new(
    gateway: Gateway,
    items: Sequence[NewsItem],
    find: Callable[[str], tuple[str, ...]],
    known: frozenset[str],
    save: Callable[[NewsItem, NewsRecord], None],
) -> dict[str, int]:
    """Nowe newsy o naszych coinach, od najnowszego. Zwraca liczniki do logu.

    Wyłączony model albo wyczerpany budżet kończy przebieg: następne newsy dostałyby to samo."""
    counts = {"saved": 0, "failed": 0, "cost_micro_usd": 0}
    for item in sorted(items, key=lambda i: (-i.received_ms, i.key)):
        named = find(item.title)
        if not named or item.key in known:
            continue
        done = analyse(gateway, item, named)
        counts["cost_micro_usd"] += done.cost_micro_usd
        if done.record is None:
            counts["failed"] += 1
            LOG.warning("newsy: brak rekordu (%s)", done.reason)
            if done.reason in {"disabled", "budget", "breaker"}:
                break
            continue
        save(item, done.record)
        counts["saved"] += 1
    return counts
