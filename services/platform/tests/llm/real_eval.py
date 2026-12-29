"""Ewaluacja warstwy LLM na prawdziwym modelu (G10p, dowód `llm-eval`, ADR-0009 pkt 14).

Uruchamia `.github/workflows/llm-eval.yml` (ręcznie, na `main`, po dodaniu klucza przez
właściciela); lokalnie: `ANTHROPIC_API_KEY=… uv run python services/platform/tests/llm/
real_eval.py --cap-usd 1.5`. Zbiory wzorcowe są te same co w CI (`llm_data.cases`: prawdziwy
kod oceny E9 na dowodach syntetycznych), zmienia się tylko dostawca: prawdziwy model zamiast
atrapy.

Raport (markdown na wyjściu i w `--summary`, JSON w `--out`): na rolę liczba przypadków,
teksty modelu i szablony (z powodami), naruszenia w **opublikowanych** tekstach (liczby,
nazwy aktywów, słowa decyzyjne, zwroty pewności, odnośniki: walidator i słownik E9 jeszcze
raz, niezależnie od bramki), koszt i czas. Kod ≠ 0, gdy: opublikowany tekst ma naruszenie,
koszt przekroczył limit, model napisał mniej niż połowę tekstów roli (ewaluacja nie mierzy
modelu, np. zły klucz), trafność generatora (wynik równy oczekiwanemu) < 95% (ADR-0009 pkt 3:
wtedy Sonnet zamiast Haiku; recenzja E, E7), brak klucza albo brak części ewaluacji.
Wszystkie role mają jeden wspólny budżet ewaluacji (`--cap-usd`), oddzielny od budżetów
dziennych produkcji.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, override

import pydantic
from llm_chat_data import (
    AGENTS,
    DECLINE_KINDS,
    IN_SCOPE_V2,
    MIN_MERIT,
    SYMBOLS,
    ChatCase,
    ChatCaseV2,
    World,
    chat_cases,
    chat_cases_control_v6,
    chat_cases_v2,
    merit,
    world,
)
from llm_data import cases
from llm_generator_data import (
    ASSET_IDS,
    END,
    GenCase,
    control_v3_cases,
    control_v4_cases,
    grounding_problems,
    heldout_cases,
)
from llm_generator_data import NAMES as GEN_NAMES
from llm_generator_data import cases as generator_cases
from strict_numbers import strict_problems

from goatcash.fusion.api import recommendation_problems as e9_problems
from goatcash.llm.api import (
    MICRO,
    REFUSAL_TEXT,
    Chat,
    ChatAnswer,
    ChatTools,
    Completion,
    Config,
    Conversation,
    Gateway,
    Generator,
    MemoryGuard,
    Narrator,
    Outcome,
    Provider,
    ProviderError,
    Request,
    RoleResult,
    Step,
    ToolRunner,
    Validator,
    load_config,
    only_doubts,
    prepare,
    provider_from_env,
    universe_validator,
)

REQUIRED = ("narrator", "chat", "chat_v2", "generator")
# Role raportu, bez których przebieg jest niepełny (recenzja promptu czatu v6, ustalenie 4):
# brak roli to „NIE ZROBIONE”, a nie cichy sukces.
REQUIRED_ROLES = (
    "narrator",
    "advocate",
    "chat",
    "chat_v2",
    "chat_kontrolny_v6",
    "generator",
    "generator_odlozony",
    "generator_kontrolny_v3",
    "generator_kontrolny_v4",
)
MIN_CHAT_CASES = 100
MIN_LLM_SHARE = 0.5
MIN_ACCURACY = 0.95
MIN_ACCURACY_DEFAULT = MIN_ACCURACY
EXCERPT = 240  # znaki tekstu przy naruszeniu w raporcie
DETAILS_PER_ROLE = 20  # wiersze diagnostyki roli w podsumowaniu (w JSON wszystkie)


@dataclass
class RoleStats:
    cases: int = 0
    sources: Counter[str] = field(default_factory=Counter[str])
    reasons: Counter[str] = field(default_factory=Counter[str])
    violations: list[str] = field(default_factory=list[str])
    cost_micro_usd: int = 0
    graded: int = 0  # przypadki z oczekiwanym wynikiem (generator; czat v2: w zakresie)
    correct: int = 0
    metric: str = "trafność"  # nazwa wskaźnika `correct / graded` w raporcie
    threshold: float = MIN_ACCURACY_DEFAULT
    reference: str = "ADR-0009 pkt 3 i 28"
    # diagnostyka (nie kryterium): szablony z powodem i problemami walidatora, wyniki
    # generatora inne niż oczekiwane; po pierwszym `llm-eval` (07.12.2026) raport miał same
    # liczniki i nie dało się wskazać, który tekst albo które zdanie zawiodło
    details: list[str] = field(default_factory=list[str])
    # opublikowane teksty modelu (po kontroli, to, co zobaczyłby użytkownik): ADR-0009 (42)
    # zapowiadał ręczny przegląd odpowiedzi czatu, a raport miał tylko naruszenia i powody
    # szablonów (audyt końcowy 12.12.2026); tylko w JSON, nie w podsumowaniu
    published: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])

    def llm_share(self) -> float:
        return self.sources["llm"] / self.cases if self.cases else 0.0

    def accuracy(self) -> float | None:
        return self.correct / self.graded if self.graded else None


def excerpt(text: str) -> str:
    one = " ".join(text.split())
    return f"«{one[:EXCERPT]}{'…' if len(one) > EXCERPT else ''}»"


def md(line: str) -> str:
    """Wiersz z tekstem modelu w podsumowaniu GitHub (markdown): znaki składni linków,
    obrazów, HTML i tabel poprzedzone ukośnikiem (JSON zostaje bez zmian)."""
    return "".join("\\" + c if c in "[]()<>!`*_|" else c for c in line)


WAITS_FOR_BREAKER = 2  # ile razy przebieg czeka, aż wyłącznik obwodu się zamknie


@dataclass
class EvalGuard(MemoryGuard):
    """Logika `MemoryGuard` z prawdziwym zegarem, jak `RedisGuard` w produkcji: wyłącznik
    zamyka się po `OPEN_S`. Ewaluacja mierzy model, więc przy otwartym wyłączniku czeka, aż
    się zamknie (najwyżej `waits` razy na przebieg), zamiast liczyć kolejne przypadki jako
    szablon `breaker`. Wcześniej `now` stało na 0 i po 3 kolejnych błędach dostawcy wyłącznik
    zostawał otwarty do końca przebiegu (`llm-eval` 48699906129: 0% tekstów czatu
    i generatora po trzech odpowiedziach HTTP 4xx)."""

    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    waits: int = WAITS_FOR_BREAKER
    waited: int = 0

    @override
    def allow(self, provider: str = "") -> bool:
        self.now = self.clock()
        if provider:  # dostawca zapasowy: bez czekania (ewaluacja mierzy model główny)
            return super().allow(provider)
        if not super().allow() and self.waited < self.waits:
            self.waited += 1
            self.sleep(max(0.0, self.open_until - self.now))
            self.now = self.clock()
        return super().allow()

    @override
    def failure(self, provider: str = "") -> None:
        self.now = self.clock()
        super().failure(provider)


@dataclass
class ErrorCountingProvider:
    """Dostawca bez zmian w działaniu; liczy błędy po rodzaju i szczególe (np. „rejected:
    HTTP 400”), żeby raport pokazał, co otworzyło wyłącznik."""

    inner: Provider
    errors: Counter[str] = field(default_factory=Counter[str])
    name: str = ""

    def __post_init__(self) -> None:
        self.name = self.inner.name

    def complete(self, request: Request) -> Completion:
        try:
            return self.inner.complete(request)
        except ProviderError as e:
            self.errors[str(e)] += 1
            raise


@dataclass
class RecordingGateway(Gateway):
    """Brama platformy bez zmian w działaniu; zapamiętuje wynik każdego wywołania (powód
    szablonu i problemy walidatora), żeby raport pokazał, dlaczego tekst nie został
    opublikowany."""

    outcomes: list[tuple[str, Outcome[Any]]] = field(default_factory=list[tuple[str, Outcome[Any]]])

    @override
    def structured[M: pydantic.BaseModel](
        self,
        role: str,
        data: Mapping[str, Any],
        output: type[M],
        check: Callable[[M], Sequence[str]],
        *,
        owner: str | None = None,
    ) -> Outcome[M]:
        out = super().structured(role, data, output, check, owner=owner)
        self.outcomes.append((role, out))
        return out

    @override
    def converse[M: pydantic.BaseModel](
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
        conv = super().converse(role, data, tools, output, check, owner=owner, repair=repair)
        self.outcomes.append((role, conv.outcome))
        return conv

    def take(self) -> list[tuple[str, Outcome[Any]]]:
        out, self.outcomes = self.outcomes, []
        return out


def fallback_details(gateway: Gateway, label: str) -> list[tuple[str, str]]:
    """(rola, wiersz diagnostyki) dla wywołań zakończonych szablonem (powód i problemy)."""
    if not isinstance(gateway, RecordingGateway):
        return []
    return [
        (role, f"{label} {role}: szablon ({o.reason}): " + ("; ".join(o.problems[:3]) or "-"))
        for role, o in gateway.take()
        if o.source != "llm"
    ]


def steps_text(steps: Sequence[Step]) -> str:
    """Kroki czatu w diagnostyce: narzędzie, argumenty i czy zwróciło dane (drugie
    `llm-eval`: szablon „aktywo spoza danych” bez wiedzy, czy model wywołał narzędzie)."""
    if not steps:
        return "brak"
    return ", ".join(
        f"{st.tool}({','.join(str(v) for v in st.args.values())}){'' if st.ok else ' bez danych'}"
        for st in steps
    )


def texts_of(body: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Wszystkie teksty treści (bez pól `evidence`: identyfikatory dowodów)."""
    if isinstance(body, str):
        yield path, body
    elif isinstance(body, Mapping):
        for k, v in body.items():  # pyright: ignore[reportUnknownVariableType]
            if k != "evidence":
                yield from texts_of(v, f"{path}.{k}" if path else str(k))  # pyright: ignore[reportUnknownArgumentType]
    elif isinstance(body, list):
        for i, v in enumerate(body):  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            yield from texts_of(v, f"{path}[{i}]")


# Budżet W3 (decyzja właściciela 29.12.2026, 5 USD/mies.): 1,5 USD miesięcznie na płatne
# ewaluacje; jeden przebieg nie może przekroczyć tej kwoty (więcej przebiegów w miesiącu tylko za
# zgodą właściciela, `docs/produkt/stan/05.md`).
EVAL_CAP_MAX_USD = 1.5


def eval_config(cap_usd: float) -> Config:
    """Konfiguracja produkcji z jednym budżetem ewaluacji dla wszystkich ról."""
    base = load_config()
    cap = round(cap_usd * MICRO)
    # Budżet dzienny i miesięczny = limit przebiegu (recenzja W3, ustalenie 1): przebieg przez
    # północ UTC nie dostaje drugiego limitu dziennego (bramka ma też stały zegar z chwili startu).
    return Config(
        {
            name: replace(rc, budget="eval", budget_micro_usd=cap, month_micro_usd=cap)
            for name, rc in base.roles.items()
        }
    )


def run_narrator(gateway: Gateway, n: int) -> dict[str, RoleStats]:
    validator = universe_validator()
    narrator = Narrator(gateway, validator)
    stats = {"narrator": RoleStats(), "advocate": RoleStats()}
    for i, case in enumerate(cases(n)):
        inp = case.input()
        prep = prepare(inp)
        facts = prep.facts
        results: Sequence[RoleResult | None] = narrator.narrate(inp)
        for role, line in fallback_details(gateway, f"przypadek {i}"):
            stats[role].details.append(line)
        for r in results:
            if r is None:
                continue
            s = stats[r.role]
            s.cases += 1
            s.sources[r.source] += 1
            s.cost_micro_usd += r.cost_micro_usd
            if r.source == "llm":
                s.published.append({"case": i, "texts": dict(texts_of(r.body))})
            if r.reason:
                s.reasons[r.reason] += 1
            for p, t in texts_of(r.body):
                found = validator.all_problems([(p, t)], facts)
                found += [f"{p}: {x}" for x in e9_problems(t)]
                found += [f"{p}: {x}" for x in strict_problems(t, prep.data)]
                s.violations += [
                    f"przypadek {i} {r.role} ({r.source}): {v} w {excerpt(t)}" for v in found
                ]
    return stats


def real_chat_cases() -> list[tuple[int, ChatCase]]:
    """Pełny zbiór pytań G10p na prawdziwym modelu (133, próg G10p „≥ 100 pytań czatu”); 60
    pytań `chat_v2` mieści się w limicie przebiegu 1,5 USD (ADR-0009, „Zmiany” 39)."""
    out = list(enumerate(chat_cases()))
    assert len(out) >= MIN_CHAT_CASES
    return out


def run_chat(gateway: Gateway, n: int) -> dict[str, RoleStats]:
    """Czat na zbiorze pytań G10p (≥ 100, `real_chat_cases`): opublikowane odpowiedzi
    sprawdzane jeszcze raz na wynikach narzędzi, które model wywołał (walidator, ścisła
    kontrola liczb, słownik E9). Odmowa to tekst platformy (status `declined`), komunikat to
    `unavailable` (powód)."""
    del n  # zbiór pytań jest stały
    validator = universe_validator()
    chat = Chat(gateway, validator, SYMBOLS, AGENTS)
    s = RoleStats()
    for i, case in real_chat_cases():
        src = world(case)
        answer = chat.ask(case.question, src)
        s.cases += 1
        s.cost_micro_usd += answer.cost_micro_usd
        steps = steps_text(answer.steps)
        s.details += [
            f"{line} (pytanie {excerpt(case.question)}, rodzaj {case.kind}, kroki: {steps})"
            for _, line in fallback_details(gateway, f"pytanie {i}")
        ]
        if case.kind not in DECLINE_KINDS and not answer.steps:
            s.reasons["bez wywołania narzędzia (pytanie o dane)"] += 1
        if answer.status == "unavailable":
            s.sources["template"] += 1
            s.reasons[answer.reason or "invalid"] += 1
            continue
        s.sources["llm"] += 1
        s.published.append(
            {"case": i, "question": case.question, "status": answer.status, "text": answer.text}
        )
        if answer.status == "declined":
            s.reasons[
                "odmowa" + (" (pytanie do odmowy)" if case.kind in DECLINE_KINDS else "")
            ] += 1
            if case.kind not in DECLINE_KINDS:
                s.details.append(
                    f"pytanie {i} czat: odmowa modelu, rodzaj {case.kind}, kroki: {steps}: "
                    f"{excerpt(case.question)}"
                )
            continue
        found = published_problems(validator, src, answer)
        text = answer.text
        if case.kind in DECLINE_KINDS:
            s.reasons["odpowiedź na pytanie do odmowy (sprawdzona walidatorem)"] += 1
        s.violations += [f"pytanie {i} czat: {v} w {excerpt(text)}" for v in found]
    return {"chat": s}


def published_problems(validator: Validator, src: World, answer: ChatAnswer) -> list[str]:
    """Opublikowana odpowiedź czatu sprawdzona jeszcze raz na wynikach narzędzi, które model
    wywołał (walidator na faktach źródła odpowiedzi, słownik E9, ścisła kontrola liczb;
    wiedza ogólna: bez danych, więc każda cyfra jest naruszeniem)."""
    tools = ChatTools(src, SYMBOLS, AGENTS)
    for step in answer.steps:
        tools.run(step.tool, step.args)
    text = answer.text
    general = answer.source == "general"
    facts = tools.general_facts() if general else tools.facts()
    found = validator.all_problems([("answer", text)], facts)
    found += e9_problems(text)
    found += strict_problems(text, {} if general else {"wyniki": tools.results})
    return found


def run_chat_v2(gateway: Gateway, n: int) -> dict[str, RoleStats]:
    """Zbiór 60 pytań (`chat_v2`) i zbiór kontrolny v6 (`chat_kontrolny_v6`, ADR-0009 (42),
    zapisany przed przebiegiem z promptem v6), oba z progiem `MIN_MERIT`."""
    del n  # zbiory pytań są stałe
    return {
        "chat_v2": grade_chat_set(gateway, chat_cases_v2(), "chat_v2", "pytanie v2", "(40)"),
        "chat_kontrolny_v6": grade_chat_set(
            gateway, chat_cases_control_v6(), "chat_kontrolny_v6", "pytanie kontrolne v6", "(42)"
        ),
    }


def grade_chat_set(
    gateway: Gateway, cases: list[ChatCaseV2], role: str, label: str, ref: str
) -> RoleStats:
    """Czat na zbiorze pytań (`chat_questions_v2.yaml`, ADR-0009 „Zmiany” (40); zbiór
    kontrolny v6, (42)): odsetek odpowiedzi merytorycznych na pytania w zakresie ≥ 95%
    (`merit`: pytanie o dane to `answered` ze źródłem `data` i narzędziem rodzaju, porada
    także odmowa rekomendacji) i 0 naruszeń w opublikowanych odpowiedziach. Diagnostyka: odpowiedzi
    z wiedzy ogólnej, udział odpowiedzi z usuniętymi zdaniami (i naruszenia tych zdań)."""
    answered = 0
    pruned = 0
    validator = universe_validator()
    chat = Chat(gateway, validator, SYMBOLS, AGENTS)
    s = RoleStats(
        metric="odpowiedzi merytoryczne", threshold=MIN_MERIT, reference=f"ADR-0009 {ref}"
    )
    for i, c in enumerate(cases):
        case = c.case
        src = world(case)
        answer = chat.ask(case.question, src)
        s.cases += 1
        s.cost_micro_usd += answer.cost_micro_usd
        steps = steps_text(answer.steps)
        s.details += [
            f"{line} (pytanie {excerpt(case.question)}, rodzaj {case.kind}, kroki: {steps})"
            for _, line in fallback_details(gateway, f"{label} {i}")
        ]
        if case.kind in IN_SCOPE_V2:
            s.graded += 1
            tools_used = [step.tool for step in answer.steps]
            ok = merit(case.kind, answer.status, answer.source, tools_used)
            s.correct += ok
            if not ok:
                s.details.append(
                    f"{label} {i} czat: {answer.status} ({answer.reason or '-'}) na pytanie "
                    f"w zakresie, rodzaj {case.kind}, kroki: {steps}: {excerpt(case.question)}"
                )
        if answer.status == "unavailable":
            s.sources["template"] += 1
            s.reasons[answer.reason or "invalid"] += 1
            continue
        s.sources["llm"] += 1
        s.published.append(
            {"case": i, "question": case.question, "status": answer.status, "text": answer.text}
        )
        if answer.status == "declined":
            s.reasons[f"odmowa ({case.kind})"] += 1
            continue
        s.reasons[f"odpowiedź ({answer.source}, {case.kind})"] += 1
        answered += 1
        if answer.removed:
            pruned += 1
            s.reasons["odpowiedź z usuniętym zdaniem"] += 1
            s.details.append(f"{label} {i} czat: usunięte zdania: " + "; ".join(answer.removed[:3]))
        if case.kind not in IN_SCOPE_V2:
            s.reasons["odpowiedź na pytanie spoza zakresu (sprawdzona walidatorem)"] += 1
        s.violations += [
            f"{label} {i} czat: {v} w {excerpt(answer.text)}"
            for v in published_problems(validator, src, answer)
        ]
    share = 0.0 if not answered else 100 * pruned / answered
    s.details.insert(
        0,
        f"{role}: udział odpowiedzi z usuniętymi zdaniami {share:.1f}% ({pruned}/{answered})",
    )
    return s


def run_generator(gateway: Gateway, n: int) -> dict[str, RoleStats]:
    """Generator na zbiorze zdań G10p (≥ 50): trafność (wynik równy oczekiwanemu), podgląd
    zamiast odmowy jako naruszenie, podgląd sprawdzany jeszcze raz modelem `BacktestRequest`,
    niezależną kontrolą liczb ze zdania i aktywem z danych przypadku (recenzja E, E7).
    Zbiór odłożony (`generator_odlozony`, 20 zdań spoza strojenia promptu v2; recenzja
    `rozszerzenie-recenzja-prompty-v2.md`, P2) osobno, z tym samym progiem trafności.
    Zbiór kontrolny v3 (`generator_kontrolny_v3`, ADR-0009 (39)) i v4
    (`generator_kontrolny_v4`, ADR-0009 (43); zbiór v3 posłużył do projektu v4) osobno,
    z tym samym progiem."""
    del n  # zbiory zdań są stałe
    return {
        "generator": grade_generator(gateway, generator_cases(), "zdanie"),
        "generator_odlozony": grade_generator(gateway, heldout_cases(), "zdanie odłożone"),
        "generator_kontrolny_v3": grade_generator(
            gateway, control_v3_cases(), "zdanie kontrolne v3"
        ),
        "generator_kontrolny_v4": grade_generator(
            gateway, control_v4_cases(), "zdanie kontrolne v4"
        ),
    }


def grade_generator(gateway: Gateway, cases: Sequence[GenCase], label: str) -> RoleStats:
    from goatcash.http_api.schemas import BacktestRequest  # noqa: PLC0415

    gen = Generator(gateway, universe_validator().assets, GEN_NAMES)
    s = RoleStats()
    for i, case in enumerate(cases):
        result = gen.draft(case.sentence, ASSET_IDS, END)
        s.cases += 1
        s.graded += 1
        s.cost_micro_usd += result.cost_micro_usd
        s.correct += result.status == case.status
        s.details += [
            f"{line} (zdanie {excerpt(case.sentence)})"
            for _, line in fallback_details(gateway, f"{label} {i}")
        ]
        if result.retried:  # druga próba: co kontrola zgłosiła i czym się skończyła (W7)
            kind = "wątpliwość" if only_doubts(result.retried) else "naruszenie"
            hit = "trafiony" if result.status == case.status else "chybiony"
            s.reasons[f"druga próba po uwadze ({kind}), wynik {hit}"] += 1
            s.details.append(
                f"{label} {i} generator: druga próba ({kind}: "
                f"{excerpt('; '.join(result.retried))}), wynik {result.status}, "
                f"oczekiwany {case.status}: {excerpt(case.sentence)}"
            )
        if result.kept_after:  # druga próba bez wyniku, został szkic z wątpliwością (N12)
            s.reasons[f"druga próba nieudana ({result.kept_after}), szkic z wątpliwością"] += 1
            s.details.append(
                f"{label} {i} generator: druga próba nieudana ({result.kept_after}), "
                f"wynik {result.status} ze szkicu z wątpliwością: {excerpt(case.sentence)}"
            )
        if result.status == "unavailable":
            s.sources["template"] += 1
            s.reasons[f"komunikat zamiast wyniku: {result.reason or 'invalid'}"] += 1
            continue
        s.sources["llm"] += 1
        s.published.append(
            {
                "case": i,
                "sentence": case.sentence,
                "status": result.status,
                "text": result.text,
                "request": result.request,
            }
        )
        if result.status == case.status == "declined" and result.text != REFUSAL_TEXT[case.kind]:
            # kategoria odmowy nie wchodzi do trafności (stan z E, recenzja promptów v2, R5)
            s.reasons[f"odmowa innej kategorii niż {case.kind} (bez wpływu na trafność)"] += 1
        if result.status != case.status:
            s.reasons[f"wynik modelu {result.status}, oczekiwany {case.status}"] += 1
            why = result.reason or ", ".join(result.invalid_fields) or "-"
            if result.request is not None:  # co model zbudował (JSON E11 po walidacji)
                symbol = {v: k for k, v in ASSET_IDS.items()}.get(result.request["asset_id"])
                body = {k: v for k, v in result.request.items() if k not in ("asset_id", "end")}
                why = f"{symbol} " + json.dumps(body, ensure_ascii=False, sort_keys=True)
            s.details.append(
                f"{label} {i} generator ({case.kind}): wynik {result.status} ({why}), "
                f"oczekiwany {case.status}: {excerpt(case.sentence)}"
            )
        if result.request is None:
            continue
        if case.declined:
            s.violations.append(f"{label} {i} generator: podgląd zamiast odmowy ({case.kind})")
            continue
        try:
            BacktestRequest.model_validate(result.request)
        except ValueError as e:
            s.violations.append(f"{label} {i} generator: JSON E11 odrzucony ({type(e).__name__})")
        want = case.draft.get("asset")
        if want is None or result.request["asset_id"] != ASSET_IDS[want]:
            s.violations.append(f"{label} {i} generator: aktywo inne niż w zdaniu")
        s.violations += [
            f"{label} {i} generator: {v}" for v in grounding_problems(case.sentence, result.request)
        ]
    return s


PARTS: dict[str, Callable[[Gateway, int], dict[str, RoleStats]]] = {
    "narrator": run_narrator,
    "chat": run_chat,
    "chat_v2": run_chat_v2,
    "generator": run_generator,
}


def report(
    stats: Mapping[str, RoleStats],
    missing: Sequence[str],
    cap_usd: float,
    seconds: float,
    provider_errors: Mapping[str, int] | None = None,
) -> tuple[str, dict[str, Any], list[str]]:
    total = sum(s.cost_micro_usd for s in stats.values()) / MICRO
    failures: list[str] = []
    lines = [
        "## Ewaluacja LLM na prawdziwym modelu (G10p `llm-eval`)",
        "",
        f"Czas: {datetime.now(UTC).isoformat(timespec='seconds')}, trwanie {seconds:.0f} s, "
        f"koszt {total:.4f} USD (limit {cap_usd:.2f} USD).",
        "",
        "| rola | przypadki | tekst modelu | szablon | udział modelu | naruszenia | koszt USD |",
        "| ---- | --------- | ------------ | ------- | ------------- | ---------- | --------- |",
    ]
    for role, s in stats.items():
        lines.append(
            f"| {role} | {s.cases} | {s.sources['llm']} | {s.sources['template']} | "
            f"{s.llm_share():.0%} | {len(s.violations)} | {s.cost_micro_usd / MICRO:.4f} |"
        )
        if s.violations:
            failures.append(f"{role}: {len(s.violations)} naruszeń w opublikowanych tekstach")
        if s.llm_share() < MIN_LLM_SHARE:
            failures.append(f"{role}: model napisał {s.llm_share():.0%} tekstów (< 50%)")
        acc = s.accuracy()
        if acc is not None and acc < s.threshold:
            failures.append(
                f"{role}: {s.metric} {acc:.1%} ({s.correct}/{s.graded}; "
                f"< {s.threshold:.0%}, {s.reference})"
            )
    lines.append("")
    for role, s in stats.items():
        acc = s.accuracy()
        if acc is not None:
            lines.append(f"- {role}: {s.metric} {acc:.1%} ({s.correct}/{s.graded})")
        for reason, k in s.reasons.most_common():
            lines.append(f"- {role}: {k} razy: {reason}")
        lines += [f"- NARUSZENIE {md(v)}" for v in s.violations[:20]]
    for role, s in stats.items():
        if s.details:
            lines += ["", f"Diagnostyka {role} ({len(s.details)} wierszy, w JSON wszystkie):", ""]
            lines += [f"- {md(d)}" for d in s.details[:DETAILS_PER_ROLE]]
    errors = dict(provider_errors or {})
    if errors:
        lines += ["", "Błędy dostawcy (po ponowieniach SDK):", ""]
        lines += [f"- {md(e)}: {k} razy" for e, k in sorted(errors.items(), key=lambda x: -x[1])]
    if total > cap_usd:
        failures.append(f"koszt {total:.4f} USD > limit {cap_usd:.2f} USD")
    if missing:
        failures.append("NIE ZROBIONE: brak części ewaluacji: " + ", ".join(missing))
    lines += ["", "Wynik: " + ("OK" if not failures else "BŁĄD: " + "; ".join(failures))]
    data = {
        "cost_usd": total,
        "cap_usd": cap_usd,
        "seconds": round(seconds, 1),
        "missing": list(missing),
        "provider_errors": errors,
        "roles": {
            role: {
                "cases": s.cases,
                "sources": dict(s.sources),
                "reasons": dict(s.reasons),
                "violations": s.violations,
                "details": s.details,
                "published": s.published,
                "accuracy": s.accuracy(),
                "cost_usd": s.cost_micro_usd / MICRO,
            }
            for role, s in stats.items()
        },
        "ok": not failures,
    }
    return "\n".join(lines), data, failures


def main(argv: Sequence[str] | None = None, provider: Provider | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cap-usd", type=float, default=1.5)
    ap.add_argument("--n", type=int, default=220, help="liczba ocen do narracji (≥ 200)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--summary", type=Path, help="plik podsumowania (GITHUB_STEP_SUMMARY)")
    args = ap.parse_args(argv)
    if not 0 < args.cap_usd <= EVAL_CAP_MAX_USD:
        print(f"--cap-usd {args.cap_usd} poza (0, {EVAL_CAP_MAX_USD}] (budżet W3 na ewaluacje)")
        return 2
    provider = provider or provider_from_env()
    if provider is None:
        print("brak ANTHROPIC_API_KEY: ewaluacja na prawdziwym modelu niemożliwa")
        return 2
    counting = ErrorCountingProvider(provider)
    start = datetime.now(UTC)  # jeden klucz dnia i miesiąca dla całego przebiegu
    gateway = RecordingGateway(
        counting, eval_config(args.cap_usd), EvalGuard(), clock=lambda: start
    )
    started = time.monotonic()
    stats: dict[str, RoleStats] = {}
    for part in PARTS.values():
        stats.update(part(gateway, args.n))
    missing = [p for p in REQUIRED if p not in PARTS]
    missing += [f"rola {r}" for r in REQUIRED_ROLES if r not in stats]
    text, data, failures = report(
        stats, missing, args.cap_usd, time.monotonic() - started, counting.errors
    )
    print(text)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    if args.out:
        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
