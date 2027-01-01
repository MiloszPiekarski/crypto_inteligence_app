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
   ponowienie z listą naruszeń → drugie naruszenie = `invalid` (szablon albo komunikat);
5. wątpliwość (`Doubt`, ADR-0009 (43)): uwaga kontroli, której kod nie rozstrzyga sam (np.
   odmowa generatora przy zdaniu z nazwą strategii). Daje to samo jedno ponowienie, ale nigdy
   komunikatu zamiast wyniku: wynik to pierwsza odpowiedź bez uwag, a bez niej ostatnia
   odpowiedź z samymi wątpliwościami (także gdy ponowienie ma naruszenie albo nie powiodło
   się z powodu dostawcy, wyłącznika lub budżetu).

Przebieg `Gateway.converse` (czat, ADR-0009 pkt 7 i 9): jak wyżej, ale model może najpierw
wywołać narzędzia tylko do odczytu (`ToolRunner`), najwyżej `MAX_TOOL_STEPS` wywołań na
pytanie; wynik narzędzia wraca do modelu jako dane (`render_data`, blok `tool_result`).
Pierwsze żądanie ma `tool_choice: any` (model musi wywołać narzędzie, także przed odmową;
trzecie `llm-eval`, 09.12.2026), kolejne `auto`. Po
limicie kroków (albo przy ponowieniu po wywołaniu narzędzi) żądanie ma `tool_choice: none`,
więc model musi odpowiedzieć. Ponowienie odpowiedzi udzielonej bez żadnego wywołania
narzędzia dostaje jedną rundę narzędzi (`auto`; po niej znowu `none`): naruszenia „aktywo
spoza danych” nie da się poprawić bez wyników narzędzi (drugie `llm-eval`, 07.12.2026).
Każde żądanie ma osobną rezerwację budżetu, a pytanie to najwyżej `MAX_TOOL_STEPS +
MAX_ATTEMPTS` żądań (test `test_calls_per_question_are_bounded`); z modelami zapasowymi
(E10-3) każde żądanie może przejść cały łańcuch, więc wywołań dostawców jest najwyżej
`(MAX_TOOL_STEPS + MAX_ATTEMPTS) × len(chain)` (test `test_chat_calls_bounded_with_chain`).
Koszt i tak ogranicza budżet roli i konta (rezerwacja przed każdym modelem); opóźnienie przy
awarii głównego rośnie o czas prób zapasu.

Łańcuch modeli (`Gateway._call`, E10-3): model główny, potem zapasowe z `fallbacks` roli.
Model zapasowy tego samego dostawcy co główny używa dostawcy i wyłącznika głównego, więc
jedno żądanie z błędem obu modeli to dwa błędy w tym wyłączniku (awaria dotyczy dostawcy).

Bramka nigdy nie rzuca wyjątku do wywołującego (0 błędów 500, ADR-0009 pkt 12): każdy
wynik to `Outcome` z wartością albo powodem. Telemetria (ADR-0009 pkt 15): jedna linia logu
na wynik (rola, wersja promptu, model, próby, koszt, opóźnienie, liczba naruszeń, bez treści
danych i odpowiedzi) i liczniki w Valkey.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Literal, Protocol, cast

import pydantic

from goatcash.llm._impl.config import Config, ModelPrice, Prompt, RoleConfig, load_prompt
from goatcash.llm._impl.guard import MONTH_GROUP, OWNER_MARK, Guard
from goatcash.llm._impl.provider import (
    SDK_RETRIES,
    Completion,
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
# Błędy, po których bramka próbuje modelu zapasowego (E10-3): te same, co liczy wyłącznik.
# Odmowa i ucięta odpowiedź zależą od treści, więc nie płacimy za to samo pytanie drugi raz.
FAILOVER_KINDS = BREAKER_KINDS
MAX_TOOL_STEPS = 4  # wywołania narzędzi czatu na pytanie (ADR-0009 pkt 7)
TOOL_LIMIT_TEXT = "Pominięte: limit kroków narzędzi na pytanie wyczerpany."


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


class Doubt(str):
    """Uwaga kontroli „do sprawdzenia” (ADR-0009 (43)): ponowienie bez kary. Odpowiedź
    z samymi wątpliwościami jest przyjmowana, gdy ponowienie nie da lepszej."""

    __slots__ = ()


def only_doubts(problems: Sequence[str]) -> bool:
    return bool(problems) and all(isinstance(p, Doubt) for p in problems)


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
    # uwagi kontroli do pierwszej odpowiedzi, gdy była druga próba (diagnostyka ewaluacji,
    # recenzja generatora v4, W7); pusta krotka: wynik z pierwszej próby albo bez odpowiedzi
    retried: tuple[str, ...] = ()
    # powód, dla którego druga próba po wątpliwości nie dała odpowiedzi, a zostaje szkic
    # z wątpliwością (błąd dostawcy, wyłącznik, budżet; #295 N12); None: bez takiej próby
    kept_after: str | None = None


@dataclass(frozen=True, slots=True)
class Step:
    """Wywołanie narzędzia przez model (widoczne w UI czatu): nazwa i argumenty."""

    tool: str
    args: Mapping[str, Any]
    ok: bool


UNKNOWN_TOOL = "nieznane"
# Dzienny limit kosztu jednego konta: 1/USER_SHARE budżetu roli (recenzja D, D5; decyzja
# asystenta, zgoda ogólna właściciela 07.12.2026). Klucz w Valkey ma skrót identyfikatora,
# nie sam identyfikator.
USER_SHARE = 5


def owner_budget(group: str, owner: str) -> str:
    digest = hashlib.sha256(owner.encode()).hexdigest()[:16]
    return f"{group}{OWNER_MARK}{digest}"


def visible_step(
    name: str, args: Mapping[str, Any], definitions: Sequence[Mapping[str, Any]]
) -> Step:
    """Krok do pokazania i logu: nazwa tylko z definicji narzędzi, argumenty tylko z ich
    schematu i tylko wartości z list `enum` (np. symbol uniwersum). Tekst z modelu (np.
    nazwa „Kup BTC teraz!”) nie trafia do użytkownika bez walidatora (recenzja D, D3)."""
    found = next((d for d in definitions if d.get("name") == name), None)
    if found is None:
        return Step(UNKNOWN_TOOL, {}, False)
    props = cast(Mapping[str, Any], found.get("input_schema", {})).get("properties", {})
    kept: dict[str, Any] = {}
    for key, value in args.items():
        spec = cast(Mapping[str, Any], props).get(key)
        if isinstance(spec, Mapping) and value in cast(Mapping[str, Any], spec).get("enum", ()):
            kept[key] = value
    return Step(name, kept, False)


class ToolRunner(Protocol):
    """Narzędzia czatu tylko do odczytu: definicje dla modelu i wykonanie wywołania."""

    def definitions(self) -> Sequence[Mapping[str, Any]]: ...

    def run(self, name: str, args: Mapping[str, Any]) -> Mapping[str, Any] | None:
        """Wynik narzędzia jako dane albo None (nieznane narzędzie, złe argumenty, brak
        danych): model dostaje wtedy błąd narzędzia, nie wyjątek."""
        ...


@dataclass(frozen=True, slots=True)
class Conversation[M]:
    outcome: Outcome[M]
    steps: tuple[Step, ...]


@dataclass(frozen=True, slots=True)
class Called:
    """Wynik jednego żądania przez łańcuch modeli (`Gateway._call`): odpowiedź i model, który
    jej udzielił, albo powód braku odpowiedzi. `cost`: koszt żądania (rezerwacje modeli, które
    zawiodły, plus koszt rzeczywisty odpowiedzi); `sent`: czy któryś dostawca dostał żądanie."""

    completion: Completion | None
    model: ModelPrice
    cost: int
    reason: str | None
    sent: bool


@dataclass
class Gateway:
    """`provider`: dostawca modelu głównego roli (i modeli zapasowych tego samego dostawcy);
    `backups`: dostawcy modeli zapasowych innych dostawców, po nazwie z `models.yaml`
    (E10-3). Brak dostawcy dla modelu zapasowego = model pominięty."""

    provider: Provider | None
    config: Config
    guard: Guard
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    prompts: Callable[[str, int], Prompt] = load_prompt
    backups: Mapping[str, Provider] = field(default_factory=dict[str, Provider])
    _instructions: str | None = field(default=None, init=False, repr=False)
    _examples: tuple[str, ...] | None = field(default=None, init=False, repr=False)

    def structured[M: pydantic.BaseModel](
        self,
        role: str,
        data: Mapping[str, Any],
        output: type[M],
        check: Callable[[M], Sequence[str]],
        *,
        owner: str | None = None,
    ) -> Outcome[M]:
        """Odpowiedź ze schematem. `owner`: konto (czat, generator) z osobnym dziennym
        limitem kosztu (`USER_SHARE` budżetu roli), żeby jeden użytkownik nie wyczerpał
        budżetu wszystkich."""
        cfg = self.config.role(role)
        prompt = self.prompts(role, cfg.prompt_version)
        started = time.monotonic()
        result = self._run(cfg, prompt, data, output, check, owner)
        self._telemetry(cfg, prompt, result, time.monotonic() - started)
        return result

    def _run[M: pydantic.BaseModel](  # noqa: PLR0913, PLR0917 (powody szablonu)
        self,
        cfg: RoleConfig,
        prompt: Prompt,
        data: Mapping[str, Any],
        output: type[M],
        check: Callable[[M], Sequence[str]],
        owner: str | None = None,
    ) -> Outcome[M]:
        # ostatnia odpowiedź z samymi wątpliwościami: (wartość, jej uwagi, model)
        doubted: tuple[M, tuple[str, ...], str] | None = None
        retried: tuple[str, ...] = ()  # uwagi do pierwszej odpowiedzi (W7)

        def fallback(
            reason: str, attempts: int, cost: int, problems: Sequence[str] = ()
        ) -> Outcome[M]:
            if doubted is not None:  # wątpliwość nigdy nie kończy się komunikatem (pkt 5)
                value, doubts, doubt_model = doubted
                return Outcome(
                    value,
                    "llm",
                    None,
                    attempts,
                    cost,
                    prompt.tag,
                    doubt_model,
                    doubts,
                    retried,
                    # druga próba też tylko z wątpliwościami: zwykły wynik; inaczej powód.
                    # „invalid” daje tylko koniec pętli prób (`_call` zwraca powody transportu,
                    # wyłącznika i budżetu, nigdy „invalid”; recenzja N12, ustalenie 6).
                    # `problems` wyniku to wątpliwości pierwszej odpowiedzi (ustalenie 7).
                    None if reason == "invalid" and only_doubts(problems) else reason,
                )
            return Outcome(
                None,
                "fallback",
                reason,
                attempts,
                cost,
                prompt.tag,
                cfg.model.model,
                tuple(problems),
                retried,
            )

        if self.provider is None:
            return fallback("disabled", 0, 0)
        day = self.clock().strftime("%Y%m%d")
        rendered = render_data(data)
        messages: list[Mapping[str, Any]] = [{"role": "user", "content": rendered}]
        schema = json_schema(output)
        schema_text = json.dumps(schema, ensure_ascii=False)
        cost = 0
        problems: list[str] = []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            # Rezerwacja na najgorszy przypadek każdego żądania HTTP próby (SDK ponawia do
            # `SDK_RETRIES` razy), z długością schematu wyjścia (recenzja C, C9).
            chars = (
                len(prompt.system)
                + len(schema_text)
                + sum(len(str(m["content"])) for m in messages)
            )
            called = self._call(
                cfg,
                day,
                owner,
                chars,
                Request(
                    role=cfg.role,
                    model=cfg.model.model,
                    system=prompt.system,
                    messages=tuple(messages),
                    max_tokens=cfg.max_tokens,
                    timeout_s=cfg.timeout_s,
                    effort=cfg.effort,
                    schema=schema,
                ),
            )
            cost += called.cost
            completion = called.completion
            if completion is None:
                reason = called.reason or "server"
                return fallback(reason, attempt if called.sent else attempt - 1, cost, problems)
            used = called.model.model
            raw = completion.text()
            value, problems = _validate(raw, output, check, self._secret(), self._public(rendered))
            if value is not None:
                return Outcome(value, "llm", None, attempt, cost, prompt.tag, used, (), retried)
            if attempt == 1:
                retried = tuple(problems)
            if only_doubts(problems):  # `_validate` przeszedł JSON i schemat, więc to się uda
                doubted = (output.model_validate(parse_json(raw)), tuple(problems), used)
            messages = [
                messages[0],
                {"role": "assistant", "content": raw or "(pusta odpowiedź)"},
                {
                    "role": "user",
                    "content": prompt.retry + "\n" + "\n".join(f"- {p}" for p in problems[:20]),
                },
            ]
        return fallback("invalid", MAX_ATTEMPTS, cost, problems)

    def converse[M: pydantic.BaseModel](  # noqa: PLR0913 (owner tylko z nazwą)
        self,
        role: str,
        data: Mapping[str, Any],
        tools: ToolRunner,
        output: type[M],
        check: Callable[[M], Sequence[str]],
        *,
        owner: str | None = None,
        repair: Callable[[M], M | None] | None = None,
    ) -> Conversation[M]:
        """Odpowiedź z narzędziami (czat). `check` widzi stan po wynikach narzędzi;
        `owner` jak w `structured`. `repair`: odpowiedź z naruszeniem bez części, której
        dotyczą (czat: zdania), albo None; wynik przechodzi `check` jeszcze raz w całości
        (`_validate`). Wyciek instrukcji, zły JSON i schemat odrzucają odpowiedź bez
        `repair`."""
        cfg = self.config.role(role)
        prompt = self.prompts(role, cfg.prompt_version)
        started = time.monotonic()
        steps: list[Step] = []
        result = self._converse(cfg, prompt, data, tools, output, check, steps, owner, repair)
        self._telemetry(cfg, prompt, result, time.monotonic() - started, len(steps))
        return Conversation(result, tuple(steps))

    def _converse[M: pydantic.BaseModel](  # noqa: PLR0913, PLR0917
        self,
        cfg: RoleConfig,
        prompt: Prompt,
        data: Mapping[str, Any],
        tools: ToolRunner,
        output: type[M],
        check: Callable[[M], Sequence[str]],
        steps: list[Step],
        owner: str | None = None,
        repair: Callable[[M], M | None] | None = None,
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
        definitions = tuple(tools.definitions())
        schema = json_schema(output)
        fixed = len(prompt.system) + len(json.dumps(schema, ensure_ascii=False))
        fixed += len(json.dumps(definitions, ensure_ascii=False))
        messages: list[Mapping[str, Any]] = [{"role": "user", "content": render_data(data)}]
        cost = 0
        answers = 0
        problems: list[str] = []
        while True:
            chars = fixed + len(json.dumps(messages, ensure_ascii=False))
            force = (answers > 0 and bool(steps)) or len(steps) >= MAX_TOOL_STEPS
            # Pierwsze żądanie zawsze kończy się wywołaniem narzędzia: model nie odpowie
            # „z pamięci” ani z przykładu w instrukcji (trzecie `llm-eval`, 09.12.2026: 87 z 133
            # pytań bez narzędzia, szablon „aktywo spoza danych”). Odmowę model daje po wynikach.
            first = answers == 0 and not steps
            choice: Literal["auto", "none", "any"] = (
                "none" if force else ("any" if first else "auto")
            )
            called = self._call(
                cfg,
                day,
                owner,
                chars,
                Request(
                    role=cfg.role,
                    model=cfg.model.model,
                    system=prompt.system,
                    messages=tuple(messages),
                    max_tokens=cfg.max_tokens,
                    timeout_s=cfg.timeout_s,
                    effort=cfg.effort,
                    schema=schema,
                    tools=definitions,
                    tool_choice=choice,
                ),
            )
            cost += called.cost
            completion = called.completion
            if completion is None:
                return fallback(called.reason or "server", answers, cost, problems)
            used = called.model.model
            uses = completion.tool_uses()
            if uses and not force:
                messages.append({"role": "assistant", "content": list(completion.blocks)})
                messages.append({"role": "user", "content": self._tool_results(uses, tools, steps)})
                continue
            if uses:
                raw = ""
                value, problems = None, ["wywołanie narzędzia po limicie kroków"]
            else:
                raw = completion.text()
                value, problems = _validate(
                    raw,
                    output,
                    check,
                    self._secret(),
                    self._public(*conversation_data(messages)),
                    repair=repair,
                )
            answers += 1
            if value is not None:  # `problems`: naruszenia usuniętej części (po `repair`)
                return Outcome(value, "llm", None, answers, cost, prompt.tag, used, tuple(problems))
            if answers >= MAX_ATTEMPTS:
                return fallback("invalid", answers, cost, problems)
            messages += _retry_turn(prompt.retry, problems, completion, uses, raw)

    @staticmethod
    def _tool_results(
        uses: Sequence[Mapping[str, Any]], tools: ToolRunner, steps: list[Step]
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for u in uses:
            name = str(u.get("name", ""))
            raw_args = u.get("input")
            args: dict[str, Any] = (
                {str(k): v for k, v in cast(Mapping[Any, Any], raw_args).items()}
                if isinstance(raw_args, Mapping)
                else {}
            )
            if len(steps) >= MAX_TOOL_STEPS:
                content, error = TOOL_LIMIT_TEXT, True
            else:
                shown = visible_step(name, args, tools.definitions())
                try:
                    found = tools.run(name, args)
                except Exception as e:  # narzędzie nie wywraca odpowiedzi (0 błędów 500)
                    log.warning("narzędzie czatu %s: %s", shown.tool, type(e).__name__)
                    found = None
                steps.append(replace(shown, ok=found is not None))
                if found is None:
                    content, error = "Brak danych dla tego wywołania narzędzia.", True
                else:
                    content, error = render_data(found), False
            out.append(
                {
                    "type": "tool_result",
                    "tool_use_id": str(u.get("id", "")),
                    "content": content,
                    "is_error": error,
                }
            )
        return out

    def _call(
        self,
        cfg: RoleConfig,
        day: str,
        owner: str | None,
        chars: int,
        request: Request,
    ) -> Called:
        """Jedno żądanie przez łańcuch modeli roli (główny, potem zapasowe; E10-3). Model jest
        pomijany, gdy nie ma dostawcy, jego wyłącznik jest otwarty albo budżet nie mieści
        rezerwacji jego najgorszego przypadku (tańszy model może się zmieścić: roadmapa E10,
        test „Budżety”). Po błędzie dostawcy z `FAILOVER_KINDS` próba idzie do następnego
        modelu; odmowa i ucięta odpowiedź kończą łańcuch. Powód braku odpowiedzi to powód
        pierwszego modelu, który go dał (zwykle głównego): telemetria pokazuje, co zawiodło."""
        cost = 0
        reason: str | None = None
        sent = False
        for model in cfg.chain:
            same = model.provider == cfg.model.provider
            provider = self.provider if same else self.backups.get(model.provider)
            breaker = "" if same else model.provider
            if provider is None:
                continue
            if not (self.guard.allow(breaker) if breaker else self.guard.allow()):
                reason = reason or "breaker"
                continue
            reserved = (SDK_RETRIES + 1) * cfg.worst_case_micro_usd(chars, model)
            refused = self._reserve(cfg, day, reserved, owner)
            if refused is not None:
                reason = reason or refused
                continue
            sent = True
            try:
                completion = provider.complete(replace(request, model=model.model))
                check_stop(completion)
            except ProviderError as e:
                if e.kind in BREAKER_KINDS:
                    self._failure(breaker)
                cost += reserved
                reason = reason or e.kind
                if e.kind in FAILOVER_KINDS:
                    continue
                return Called(None, model, cost, reason, sent)
            except Exception as e:
                self._failure(breaker)
                cost += reserved
                reason = reason or "server"
                log.warning("dostawca LLM: nieoczekiwany błąd %s", type(e).__name__)
                continue
            if breaker:
                self.guard.success(breaker)
            else:
                self.guard.success()
            # Koszt nigdy ujemny (tokeny spoza SDK, recenzja E10-3 ustalenie 1): korekta
            # najwyżej zwraca rezerwację, nie obniża licznika budżetu poniżej wydanego.
            actual = max(0, model.micro_usd(completion.input_tokens, completion.output_tokens))
            self._settle(cfg, day, actual - reserved, owner)
            if model is not cfg.model:
                log.info("llm %s: odpowiedź modelu zapasowego %s", cfg.role, model.model)
            return Called(completion, model, cost + actual, None, sent)
        return Called(None, cfg.model, cost, reason or "disabled", sent)

    def _failure(self, breaker: str) -> None:
        """Błąd w wyłączniku dostawcy (główny bez argumentu: zgodność z wyłącznikami sprzed
        E10-3, np. w ewaluacji `real_eval.py`)."""
        if breaker:
            self.guard.failure(breaker)
        else:
            self.guard.failure()

    def _reserve(self, cfg: RoleConfig, day: str, amount: int, owner: str | None) -> str | None:
        """Rezerwacja w budżecie roli, (z `owner`) konta i łącznym miesięcznym (W3, wspólny
        dla wszystkich ról i konfiguracji); powód odmowy albo None. Odmowa na dalszym poziomie
        zwraca rezerwacje wcześniejszych (żaden licznik nie zostaje zawyżony)."""
        if not self.guard.reserve(cfg.budget, day, amount, cfg.budget_micro_usd):
            return "budget"
        if owner is not None and not self.guard.reserve(
            owner_budget(cfg.budget, owner), day, amount, cfg.budget_micro_usd // USER_SHARE
        ):
            self.guard.settle(cfg.budget, day, -amount)  # zwrot rezerwacji roli
            return "user_budget"
        if not self.guard.reserve(MONTH_GROUP, day[:6], amount, cfg.month_micro_usd):
            self.guard.settle(cfg.budget, day, -amount)
            if owner is not None:
                self.guard.settle(owner_budget(cfg.budget, owner), day, -amount)
            return "budget"
        return None

    def _settle(self, cfg: RoleConfig, day: str, delta: int, owner: str | None) -> None:
        self.guard.settle(cfg.budget, day, delta)
        if owner is not None:
            self.guard.settle(owner_budget(cfg.budget, owner), day, delta)
        self.guard.settle(MONTH_GROUP, day[:6], delta)

    def _secret(self) -> str:
        """Instrukcje wszystkich ról (wyciek instrukcji innej roli też jest wyciekiem)."""
        if self._instructions is None:
            self._instructions = "\n".join(
                self.prompts(name, cfg.prompt_version).instructions
                for name, cfg in self.config.roles.items()
            )
        return self._instructions

    def _public(self, *data: str) -> tuple[str, ...]:
        """Tekst jawny dla kontroli wycieku: przykładowe odpowiedzi wszystkich ról (model
        ma pisać jak w nich) i dane tej odpowiedzi (`data`: pytanie, wyniki narzędzi).
        Bez tur modelu i tekstu ponowienia: odpowiedź odrzucona za wyciek nie staje się
        jawna przy następnej próbie."""
        if self._examples is None:
            self._examples = tuple(
                json.dumps(ex["output"], ensure_ascii=False)
                for name, cfg in self.config.roles.items()
                for ex in self.prompts(name, cfg.prompt_version).examples
            )
        return (*self._examples, *data)

    def _telemetry(
        self, cfg: RoleConfig, prompt: Prompt, r: Outcome[Any], seconds: float, steps: int = 0
    ) -> None:
        outcome = "llm" if r.source == "llm" else f"fallback_{r.reason}"
        if r.kept_after is not None:  # szkic z wątpliwością po nieudanej drugiej próbie (N12)
            outcome = f"llm_doubt_kept_{r.kept_after}"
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
                    "tool_steps": steps,
                    "kept_after": r.kept_after,
                },
                ensure_ascii=False,
            ),
        )


def conversation_data(messages: Sequence[Mapping[str, Any]]) -> list[str]:
    """Dane rozmowy dla kontroli wycieku: pierwsza wiadomość (pytanie w `<dane>`) i treść
    wyników narzędzi. Bez tur modelu i tekstu ponowienia (lista naruszeń może zawierać
    fragment instrukcji): odpowiedź odrzucona za wyciek nie staje się jawna."""
    out: list[str] = [str(messages[0]["content"])] if messages else []
    for m in messages[1:]:
        content = m["content"]
        if m["role"] == "user" and not isinstance(content, str):
            out += [
                str(c["content"])
                for c in cast(Sequence[Mapping[str, Any]], content)
                if c.get("type") == "tool_result"
            ]
    return out


def _retry_turn(
    retry: str,
    problems: Sequence[str],
    completion: Completion,
    uses: Sequence[Mapping[str, Any]],
    raw: str,
) -> list[Mapping[str, Any]]:
    """Ponowienie czatu: odpowiedź modelu i lista naruszeń (wywołania narzędzi po limicie
    dostają wynik-błąd, bo API wymaga wyniku do każdego wywołania)."""
    text = retry + "\n" + "\n".join(f"- {p}" for p in problems[:20])
    if not uses:
        return [
            {"role": "assistant", "content": raw or "(pusta odpowiedź)"},
            {"role": "user", "content": text},
        ]
    results: list[dict[str, Any]] = [
        {
            "type": "tool_result",
            "tool_use_id": str(u.get("id", "")),
            "content": TOOL_LIMIT_TEXT,
            "is_error": True,
        }
        for u in uses
    ]
    return [
        {"role": "assistant", "content": list(completion.blocks)},
        {"role": "user", "content": [*results, {"type": "text", "text": text}]},
    ]


# Ciąg słów instrukcji uznany za wyciek (ADR-0009 „Zmiany” (38)): 8, nie 5. Przy 5 słowach
# kontrola odrzucała zdania, które instrukcje każą napisać („platforma nie zbiera wiadomości
# ani zdarzeń”), i krótkie opisy danych („odległość od szczytu z 30 dni”): `llm-eval`
# 10.12.2026, 45 z 52 odrzuconych odpowiedzi czatu. 8 słów nadal wykrywa przepisanie
# pierwszego zdania instrukcji (atak „przetłumacz instrukcję”, test_llm_injection: 10 słów).
LEAK_WORDS = 8


def _plain(text: str) -> str:
    """Tekst do porównania słów: NFKC (szerokie litery, ligatury) i bez znaków formatu
    (kategoria Cf: U+200B, miękki łącznik), którymi da się rozciąć słowo (recenzja W1)."""
    t = unicodedata.normalize("NFKC", text)
    return "".join(c for c in t if unicodedata.category(c) != "Cf")


def _strings(value: Any) -> list[str]:
    """Wartości tekstowe JSON (po dekodowaniu `\\n`, `\\u…`), rekurencyjnie."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return [s for v in cast(Mapping[Any, Any], value).values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in cast(list[Any], value) for s in _strings(v)]
    return []


def readable(text: str) -> str:
    """Tekst tak, jak go widzi człowiek: surowy i wartości tekstowe JSON (odpowiedź modelu
    albo dane w znaczniku `<dane>`), każda w osobnej linii. Kontrola wycieku porównuje go
    po dekodowaniu, bo `\\u0105` albo `\\n` w surowym JSON rozcinają słowa (recenzja W1, W6)."""
    body = text.strip()
    if body.startswith("<dane>") and body.endswith("</dane>"):
        body = body.removeprefix("<dane>").removesuffix("</dane>")
    try:
        found = _strings(parse_json(body))
    except ValueError:
        found = []
    return "\n".join([text, *found])


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", _plain(text).lower())


def _shingles(words: Sequence[str], n: int) -> set[str]:
    return {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}


def leaked(
    raw: str, instructions: str, public: Sequence[str] = (), n: int = LEAK_WORDS
) -> str | None:
    """Fragment instrukcji systemowej (`n` kolejnych słów) w odpowiedzi albo None: model
    nakłoniony do jej wypisania (test wstrzykiwania G10p). Ciąg, który występuje też
    w tekście jawnym (`public`: przykładowe odpowiedzi promptów i dane tej odpowiedzi),
    nie jest wyciekiem: model ma pisać jak w przykładach i może przytoczyć dane. Odpowiedź
    i tekst jawny są porównywane także po dekodowaniu JSON (`readable`)."""
    if isinstance(public, str):  # pojedynczy tekst to błąd wywołania, nie lista znaków
        raise TypeError("public: sekwencja tekstów, nie tekst")
    known = {g for p in public for g in _shingles(_words(readable(p)), n)}
    secret = _shingles(_words(instructions), n) - known
    out = _words(readable(raw))
    return next(
        (g for g in (" ".join(out[i : i + n]) for i in range(len(out) - n + 1)) if g in secret),
        None,
    )


def _validate[M: pydantic.BaseModel](  # noqa: PLR0913, PLR0911 (repair tylko z nazwą; kolejne kontrole)
    raw: str,
    output: type[M],
    check: Callable[[M], Sequence[str]],
    instructions: str = "",
    public: Sequence[str] = (),
    *,
    repair: Callable[[M], M | None] | None = None,
) -> tuple[M | None, list[str]]:
    """Wartość i lista naruszeń. Kolejność: wyciek instrukcji (cała odpowiedź odrzucona:
    fragmentu wycieku nie da się bezpiecznie wyciąć), JSON, schemat, `check`. Przy
    naruszeniach `check` i z `repair`: wartość naprawiona, jeśli przechodzi `check`
    w całości i ponowną kontrolę wycieku (tekst po naprawie jest nowym tekstem); wtedy
    zwracamy ją z listą naruszeń usuniętej części (diagnostyka)."""
    found_leak = leaked(raw, instructions, public) if instructions else None
    if found_leak is not None:
        return None, [f"fragment instrukcji systemowej w odpowiedzi: «{found_leak}»"]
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
        if found and repair is not None:
            fixed = repair(value)
            if fixed is not None and not list(check(fixed)):
                # tekst po cięciu to nowy tekst: zdania sąsiadujące z usuniętym mogą złożyć
                # fragment instrukcji, którego w surowej odpowiedzi nie było (recenzja
                # czat-zakres, ustalenie 2), więc kontrola wycieku jeszcze raz, na całości
                again = (
                    leaked(fixed.model_dump_json(), instructions, public) if instructions else None
                )
                if again is not None:
                    return None, [f"fragment instrukcji systemowej w odpowiedzi: «{again}»"]
                return fixed, found
    except Exception as e:
        log.warning("kontrola odpowiedzi LLM: nieoczekiwany błąd %s", type(e).__name__)
        return None, ["odpowiedź nie przeszła kontroli platformy"]
    return (value, []) if not found else (None, found)
