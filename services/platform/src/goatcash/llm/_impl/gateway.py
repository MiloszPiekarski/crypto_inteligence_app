"""Bramka modeli: jedno miejsce wywołania modelu z kontrolą kosztu, awarii i treści (ADR-0009
pkt 1, 5, 9, 11–15; roadmapa E10 pkt 1 i 4).

Przebieg `Gateway.structured` (wynik w schemacie Pydantic):

1. brak dostawcy (bez `ANTHROPIC_API_KEY`) → `fallback` z powodem `disabled`;
2. otwarty wyłącznik obwodu → `breaker`; brak budżetu (rezerwacja odrzucona) → `budget`;
3. wywołanie: instrukcja tylko w `system`, dane tylko w wiadomości użytkownika, w znaczniku
   `<dane>` jako JSON ze znakami `<` i `>` zapisanymi jako `\\u003c`/`\\u003e` (tekst w danych
   nie zamknie znacznika); błąd dostawcy → powód z rodzaju błędu (`timeout`, `rate_limit`,
   `server`, `connection`, `refusal`, `truncated`, `rejected`) i błąd w wyłączniku;
4. odpowiedź: JSON → model Pydantic (`extra="forbid"`) → sprawdzenie roli (walidator liczb,
   nazw aktywów i zakazanych sformułowań, odnośniki do dowodów); naruszenie → **jedno**
   ponowienie z listą naruszeń → drugie naruszenie = `invalid` (szablon albo komunikat).

Bramka nigdy nie rzuca wyjątku do wywołującego (0 błędów 500, ADR-0009 pkt 12): każdy
wynik to `Outcome` z wartością albo powodem. Telemetria (ADR-0009 pkt 15): jedna linia logu
na wynik (rola, wersja promptu, model, próby, koszt, opóźnienie, liczba naruszeń, bez treści
danych i odpowiedzi) i liczniki w Valkey.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

import pydantic

from goatcash.llm._impl.config import Config, Prompt, RoleConfig, load_prompt
from goatcash.llm._impl.guard import Guard
from goatcash.llm._impl.provider import (
    SDK_RETRIES,
    Provider,
    ProviderError,
    Request,
    check_stop,
)

log = logging.getLogger("goatcash.llm")

Source = Literal["llm", "fallback"]
MAX_ATTEMPTS = 2  # pierwsza próba + jedno ponowienie (ADR-0009 pkt 5)
# Błędy dostawcy, które liczy wyłącznik obwodu. Odmowa i ucięta odpowiedź zależą od treści
# (np. pytania użytkownika czatu), więc nie otwierają wyłącznika wspólnego dla wszystkich ról
# (recenzja D, D4).
BREAKER_KINDS = frozenset({"timeout", "rate_limit", "server", "connection", "rejected"})


def render_data(data: Mapping[str, Any]) -> str:
    """Dane dla modelu: JSON w znaczniku `<dane>`, bez możliwości zamknięcia znacznika."""
    body = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False)
    body = body.replace("<", "\\u003c").replace(">", "\\u003e")
    return f"<dane>\n{body}\n</dane>"


def json_schema(output: type[pydantic.BaseModel]) -> dict[str, Any]:
    """Schemat wyjścia dla dostawcy (bez ograniczeń, których API schematów nie przyjmuje;
    pełna walidacja i tak u nas, Pydantic)."""
    import anthropic  # noqa: PLC0415

    return anthropic.transform_schema(output)


def parse_json(text: str) -> Any:
    """JSON odpowiedzi (także w bloku ``` od modelu, który go dodał mimo schematu)."""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t.removeprefix("json").strip()
    return json.loads(t)


@dataclass(frozen=True, slots=True)
class Outcome[M]:
    """Wynik bramki: wartość z modelu (`llm`) albo brak wartości z powodem (`fallback`)."""

    value: M | None
    source: Source
    reason: str | None
    attempts: int
    cost_micro_usd: int
    prompt: str
    model: str
    problems: tuple[str, ...] = ()


@dataclass
class Gateway:
    provider: Provider | None
    config: Config
    guard: Guard
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    prompts: Callable[[str, int], Prompt] = load_prompt
    _instructions: str | None = field(default=None, init=False, repr=False)

    def structured[M: pydantic.BaseModel](
        self,
        role: str,
        data: Mapping[str, Any],
        output: type[M],
        check: Callable[[M], Sequence[str]],
    ) -> Outcome[M]:
        cfg = self.config.role(role)
        prompt = self.prompts(role, cfg.prompt_version)
        started = time.monotonic()
        result = self._run(cfg, prompt, data, output, check)
        self._telemetry(cfg, prompt, result, time.monotonic() - started)
        return result

    def _run[M: pydantic.BaseModel](  # noqa: PLR0911 (każdy powód szablonu osobno)
        self,
        cfg: RoleConfig,
        prompt: Prompt,
        data: Mapping[str, Any],
        output: type[M],
        check: Callable[[M], Sequence[str]],
    ) -> Outcome[M]:
        def fallback(
            reason: str, attempts: int, cost: int, problems: Sequence[str] = ()
        ) -> Outcome[M]:
            return Outcome(
                None,
                "fallback",
                reason,
                attempts,
                cost,
                prompt.tag,
                cfg.model.model,
                tuple(problems),
            )

        if self.provider is None:
            return fallback("disabled", 0, 0)
        day = self.clock().strftime("%Y%m%d")
        messages: list[Mapping[str, Any]] = [{"role": "user", "content": render_data(data)}]
        schema = json_schema(output)
        schema_text = json.dumps(schema, ensure_ascii=False)
        cost = 0
        problems: list[str] = []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if not self.guard.allow():
                return fallback("breaker", attempt - 1, cost, problems)
            # Rezerwacja na najgorszy przypadek każdego żądania HTTP próby (SDK ponawia do
            # `SDK_RETRIES` razy), z długością schematu wyjścia (recenzja C, C9).
            chars = (
                len(prompt.system)
                + len(schema_text)
                + sum(len(str(m["content"])) for m in messages)
            )
            reserved = (SDK_RETRIES + 1) * cfg.worst_case_micro_usd(chars)
            if not self.guard.reserve(cfg.budget, day, reserved, cfg.budget_micro_usd):
                return fallback("budget", attempt - 1, cost, problems)
            request = Request(
                role=cfg.role,
                model=cfg.model.model,
                system=prompt.system,
                messages=tuple(messages),
                max_tokens=cfg.max_tokens,
                timeout_s=cfg.timeout_s,
                effort=cfg.effort,
                schema=schema,
            )
            try:
                completion = self.provider.complete(request)
                check_stop(completion)
            except ProviderError as e:
                if e.kind in BREAKER_KINDS:
                    self.guard.failure()
                cost += reserved
                return fallback(e.kind, attempt, cost, problems)
            except Exception as e:
                self.guard.failure()
                cost += reserved
                log.warning("dostawca LLM: nieoczekiwany błąd %s", type(e).__name__)
                return fallback("server", attempt, cost, problems)
            self.guard.success()
            actual = cfg.model.micro_usd(completion.input_tokens, completion.output_tokens)
            self.guard.settle(cfg.budget, day, actual - reserved)
            cost += actual
            raw = completion.text()
            value, problems = _validate(raw, output, check, self._secret())
            if value is not None:
                return Outcome(value, "llm", None, attempt, cost, prompt.tag, cfg.model.model)
            messages = [
                messages[0],
                {"role": "assistant", "content": raw or "(pusta odpowiedź)"},
                {
                    "role": "user",
                    "content": prompt.retry + "\n" + "\n".join(f"- {p}" for p in problems[:20]),
                },
            ]
        return fallback("invalid", MAX_ATTEMPTS, cost, problems)

    def _secret(self) -> str:
        """Instrukcje wszystkich ról (wyciek instrukcji innej roli też jest wyciekiem)."""
        if self._instructions is None:
            self._instructions = "\n".join(
                self.prompts(name, cfg.prompt_version).instructions
                for name, cfg in self.config.roles.items()
            )
        return self._instructions

    def _telemetry(self, cfg: RoleConfig, prompt: Prompt, r: Outcome[Any], seconds: float) -> None:
        outcome = "llm" if r.source == "llm" else f"fallback_{r.reason}"
        self.guard.count(self.clock().strftime("%Y%m%d"), cfg.role, outcome)
        log.info(
            "llm %s",
            json.dumps(
                {
                    "role": cfg.role,
                    "prompt": prompt.tag,
                    "model": r.model,
                    "outcome": outcome,
                    "attempts": r.attempts,
                    "cost_usd": r.cost_micro_usd / 1_000_000,
                    "latency_ms": round(seconds * 1000),
                    "problems": len(r.problems),
                },
                ensure_ascii=False,
            ),
        )


LEAK_WORDS = 5


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def leaked(raw: str, instructions: str, n: int = LEAK_WORDS) -> bool:
    """Czy odpowiedź zawiera fragment instrukcji systemowej (`n` kolejnych słów): model
    nakłoniony do jej wypisania (test wstrzykiwania G10p)."""
    words = _words(instructions)
    shingles = {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}
    out = _words(raw)
    return any(" ".join(out[i : i + n]) in shingles for i in range(len(out) - n + 1))


def _validate[M: pydantic.BaseModel](
    raw: str, output: type[M], check: Callable[[M], Sequence[str]], instructions: str = ""
) -> tuple[M | None, list[str]]:
    if instructions and leaked(raw, instructions):
        return None, ["fragment instrukcji systemowej w odpowiedzi"]
    try:
        data = parse_json(raw)
    except ValueError:
        return None, ["odpowiedź nie jest poprawnym JSON"]
    try:
        value = output.model_validate(data)
    except pydantic.ValidationError as e:
        return None, [
            f"schemat: {'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()
        ][:20]
    try:
        found = list(check(value))
    except Exception as e:
        log.warning("kontrola odpowiedzi LLM: nieoczekiwany błąd %s", type(e).__name__)
        return None, ["odpowiedź nie przeszła kontroli platformy"]
    return (value, []) if not found else (None, found)
