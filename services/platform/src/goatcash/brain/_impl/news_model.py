"""Analityk newsów (BA6, część 3): tytuł → pięć odpowiedzi modelu → rekord w bazie.

Osobny proces, bo model odpowiada wolno i czyta obcy tekst. Model wybiera wyłącznie z list, więc
żaden jego tekst nigdzie nie trafia. Budżet roli w `config/news.yaml` to 0 USD, więc
bramka nie wyśle ani jednego zapytania, nawet z kluczem w środowisku. Usługa: `news_cli`.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from importlib.resources import files
from typing import Any, cast

import psycopg
import yaml

from goatcash.brain._impl.news import RUNS, Answer, NewsItem, NewsRecord, combine
from goatcash.brain._impl.store import known_news, save_news
from goatcash.llm.api import Config, Gateway, Prompt, parse_config, parse_prompt

LOG = logging.getLogger("goatcash.brain")
ROLE = "news"
DAY_MS = 86_400_000
MAX_TRIES = 2  # na news; potem zostaje bez rekordu, żeby nie płacić za niego w kółko
# Dłużej niż okno licznika błędów w bramce (600 s): wyłącznik jest wspólny z Narratorem i czatem,
# a pojedynczy błąd na okno nigdy go nie otworzy.
REST_MS = 15 * 60_000
TITLE_FAULT = frozenset({"invalid", "refusal", "truncated"})  # zależą od tytułu, nie od dostawcy
NOT_ASKED = frozenset({"disabled", "budget", "breaker"})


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


@dataclass(slots=True)
class Pass:
    """Wynik jednego przebiegu. `stopped`: powód, dla którego następne newsy nie miały sensu."""

    saved: int = 0
    failed: list[str] = field(default_factory=list[str])  # klucze newsów bez rekordu
    cost_micro_usd: int = 0
    stopped: str = ""


def analyse_new(  # noqa: PLR0913
    gateway: Gateway,
    items: Sequence[NewsItem],
    find: Callable[[str], tuple[str, ...]],
    known: frozenset[str],
    save: Callable[[NewsItem, NewsRecord], None],
    *,
    go_on: Callable[[], bool] = lambda: True,
) -> Pass:
    """Nowe newsy o naszych coinach, od najnowszego. `go_on` pyta przed każdym newsem.

    Błąd, który nie zależy od tytułu (wyłączony model, budżet, awaria dostawcy), kończy przebieg:
    następne newsy dostałyby to samo."""
    done = Pass()
    for item in sorted(items, key=lambda i: (-i.received_ms, i.key)):
        named = find(item.title)
        if not named or item.key in known:
            continue
        if not go_on():
            break
        result = analyse(gateway, item, named)
        done.cost_micro_usd += result.cost_micro_usd
        if result.record is None:
            LOG.warning("newsy: brak rekordu (%s)", result.reason)
            if result.reason not in NOT_ASKED:
                done.failed.append(item.key)
            if result.reason not in TITLE_FAULT:
                done.stopped = result.reason
                break
            continue
        save(item, result.record)
        done.saved += 1
    return done


class Analyst:
    """Pamięć między przebiegami: co już zapisane, co dwa razy się nie udało i do kiedy czekać."""

    def __init__(self, gateway: Gateway, find: Callable[[str], tuple[str, ...]]) -> None:
        self._gateway, self._find = gateway, find
        self._done: set[str] = set()
        self._tries: Counter[str] = Counter()
        self._rest_until = 0

    def waiting(self, items: Sequence[NewsItem], now_ms: int) -> list[NewsItem]:
        """Newsy do oceny. Starszy niż doba nic już nie zmieni, więc nic nie kosztuje."""
        if now_ms < self._rest_until:
            return []
        return [
            i
            for i in items
            if now_ms - i.published_ms < DAY_MS
            and i.key not in self._done
            and self._tries[i.key] < MAX_TRIES
            and self._find(i.title)
        ]

    def run(
        self,
        conn: psycopg.Connection,
        waiting: Sequence[NewsItem],
        clock: Callable[[], int],
        go_on: Callable[[], bool],
    ) -> Pass:
        """Baza jest pytana przed modelem, więc jej awaria nic nie kosztuje."""
        known = known_news(conn, [i.key for i in waiting])
        self._done |= known

        def save(item: NewsItem, record: NewsRecord) -> None:
            self._tries[item.key] += 1  # zapłacone, więc nieudany zapis też jest próbą
            save_news(conn, item, record)
            self._done.add(item.key)

        done = analyse_new(self._gateway, waiting, self._find, known, save, go_on=go_on)
        self._tries.update(done.failed)
        if done.stopped:
            self._rest_until = clock() + REST_MS
        return done
