"""Czat „Zapytaj rynek” (ADR-0009 pkt 7, 9 i 10; roadmapa E10 pkt 5; G10p `llm-chat-eval`).

Pytanie zalogowanego użytkownika trafia do modelu jako dane (`<dane>{"pytanie": …}</dane>`),
bez identyfikatora, e-maila i nazwy użytkownika. Model może wywołać najwyżej
`MAX_TOOL_STEPS` narzędzi **tylko do odczytu** (`ChatTools`): przegląd rynku, ocena aktywa
z dowodami agentów i wyjaśnieniem SHAP (te same dane co Narrator, `build_data`) i metryki
agenta z Forecast Ledgera. Narzędzia nie mają efektów ubocznych (zapis, zlecenia, sieć);
argumenty to wyłącznie wartości z list (symbole uniwersum, nazwy agentów z rejestru).

Odpowiedź (`ChatReply`, `extra="forbid"`) przechodzi ten sam walidator co Narrator, ale
z faktami **tylko z wyników narzędzi** wywołanych przy tym pytaniu: liczba z pytania nie
jest faktem (pytanie „czy BTC dojdzie do 250 000?” nie pozwoli modelowi napisać 250 000),
a aktywo spoza wyników narzędzi jest naruszeniem. Odnośniki `D<n>` muszą wskazywać dowody
z wyników narzędzi; w odpowiedzi są zamieniane na identyfikatory dowodów (łącza w UI).
Model odmawia (`declined`) pytań o porady i spoza danych platformy; wtedy użytkownik widzi
stały tekst odmowy, nie tekst modelu. Błąd, budżet, wyłącznik albo dwie złe odpowiedzi →
stały komunikat „funkcja AI chwilowo niedostępna”, nigdy błąd 500.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, Protocol

import pydantic
from pydantic import Field

from goatcash.llm._impl.gateway import Gateway, Step
from goatcash.llm._impl.narrator import (
    NarrationInput,
    agent_label,
    build_data,
    check_refs,
    pct,
    refs_in_text,
)
from goatcash.llm._impl.validator import Facts, Validator, facts_of

ROLE = "chat"
MAX_QUESTION = 500
DECLINED_TEXT = (
    "Czat opisuje tylko dane i oceny platformy GoatCash. Pytania o porady finansowe, "
    "o aktywa spoza obserwowanej listy i tematy niezwiązane z rynkiem pozostają bez "
    "odpowiedzi."
)
UNAVAILABLE_TEXT: Mapping[str, str] = {
    "disabled": "Funkcja AI jest niedostępna na tym serwerze.",
    "user_budget": "Dzienny limit kosztu AI dla tego konta jest wykorzystany; czat będzie "
    "dostępny następnego dnia (UTC).",
    "invalid": "Nie udało się przygotować odpowiedzi zgodnej z danymi platformy. "
    "Inne sformułowanie pytania może pomóc.",
}
UNAVAILABLE_DEFAULT = "Funkcja AI jest chwilowo niedostępna; pytanie będzie można zadać później."
TOOL_LABELS: Mapping[str, str] = {
    "przeglad_rynku": "Przegląd rynku",
    "ocena_aktywa": "Ocena aktywa",
    "metryki_agenta": "Metryki agenta",
}


class _Model(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid", frozen=True)


Ref = Annotated[str, Field(pattern=r"^D[0-9]{1,2}$")]


class ChatReply(_Model):
    """Wyjście modelu czatu."""

    answer: Annotated[str, Field(min_length=1, max_length=1200)]
    evidence: Annotated[list[Ref], Field(max_length=6)]
    declined: bool

    def texts(self) -> list[tuple[str, str]]:
        return [("answer", self.answer)]


@dataclass(frozen=True, slots=True)
class MarketRow:
    """Wiersz przeglądu rynku: ostatnia cena, zmiana 24 h i bieżąca ocena (jeśli jest)."""

    symbol: str
    name: str
    close: float
    change_24h: float | None
    p_up: float | None
    risk_level: str | None


class ChatSources(Protocol):
    """Odczyt danych platformy dla narzędzi czatu (implementacja w `http_api.chat` przez
    `goatcash.<moduł>.api`)."""

    quote: str

    def market(self) -> Sequence[MarketRow]: ...

    def assessment(self, symbol: str) -> NarrationInput | None: ...

    def agent_metrics(self, agent: str) -> Mapping[str, Any] | None: ...


@dataclass(frozen=True, slots=True)
class EvidenceLink:
    """Dowód, na który wskazuje odpowiedź: identyfikator, agent i aktywo."""

    evidence_id: str
    agent: str
    asset: str


def _sig(x: float) -> float:
    """Cena do pokazania: 6 cyfr znaczących (jak w panelu, bez szumu zmiennoprzecinkowego)."""
    return float(f"{x:.6g}")


def _definitions(symbols: Sequence[str], agents: Sequence[str]) -> list[dict[str, Any]]:
    def tool(name: str, description: str, props: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "name": name,
            "description": description,
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": dict(props),
                "required": list(props),
                "additionalProperties": False,
            },
        }

    return [
        tool(
            "przeglad_rynku",
            "Przegląd wszystkich obserwowanych aktywów: ostatnia cena w kwotowaniu, zmiana "
            "24 h w procentach, szansa wzrostu w 24 h i poziom ryzyka z bieżącej oceny.",
            {},
        ),
        tool(
            "ocena_aktywa",
            "Bieżąca ocena jednego aktywa na horyzont 1 dnia: strona, szansa wzrostu, "
            "przedział 90% zwrotu, reżim, poziom ryzyka z powodami, dowody agentów (`id` "
            "to odnośnik D<n>) i największe udziały cech w modelu ML (SHAP).",
            {"symbol": {"type": "string", "enum": list(symbols)}},
        ),
        tool(
            "metryki_agenta",
            "Trafność prognoz agenta z Forecast Ledgera (na żywo) i z raportu walk-forward: "
            "Brier, log-loss, ECE, liczba rozliczonych prognoz, porównanie z punktami "
            "odniesienia.",
            {"agent": {"type": "string", "enum": list(agents)}},
        ),
    ]


@dataclass
class ChatTools:
    """Narzędzia jednego pytania: wyniki, odnośniki do dowodów i fakty dla walidatora."""

    sources: ChatSources
    symbols: Sequence[str]
    agents: Sequence[str]
    results: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    refs: dict[str, EvidenceLink] = field(default_factory=dict[str, EvidenceLink])
    assets: set[str] = field(default_factory=set[str])
    _cache: dict[str, dict[str, Any] | None] = field(default_factory=dict[str, Any])

    def definitions(self) -> list[dict[str, Any]]:
        return _definitions(self.symbols, self.agents)

    def run(self, name: str, args: Mapping[str, Any]) -> dict[str, Any] | None:
        key = json.dumps([name, dict(args)], sort_keys=True, ensure_ascii=False, default=str)
        if key not in self._cache:  # to samo wywołanie drugi raz: ten sam wynik i odnośniki
            found = self._run(name, args)
            if found is not None:
                self.results.append(found)
            self._cache[key] = found
        return self._cache[key]

    def _run(self, name: str, args: Mapping[str, Any]) -> dict[str, Any] | None:
        if name == "przeglad_rynku" and not args:
            return self._market()
        if name == "ocena_aktywa" and set(args) == {"symbol"} and args["symbol"] in self.symbols:
            return self._assessment(str(args["symbol"]))
        if name == "metryki_agenta" and set(args) == {"agent"} and args["agent"] in self.agents:
            return self._metrics(str(args["agent"]))
        return None

    def _market(self) -> dict[str, Any]:
        rows = list(self.sources.market())
        self.assets |= {r.symbol for r in rows} | {self.sources.quote}
        return {
            "narzędzie": "przeglad_rynku",
            "kwotowanie": self.sources.quote,
            "aktywa": [
                {
                    "symbol": r.symbol,
                    "nazwa": r.name,
                    "cena": _sig(r.close),
                    "zmiana_24h_proc": None if r.change_24h is None else pct(r.change_24h),
                    "szansa_wzrostu_24h_proc": None if r.p_up is None else pct(r.p_up),
                    "poziom_ryzyka": r.risk_level,
                }
                for r in rows
            ],
        }

    def _assessment(self, symbol: str) -> dict[str, Any] | None:
        inp = self.sources.assessment(symbol)
        if inp is None:
            return None
        data, refs = build_data(inp, start=len(self.refs) + 1)
        labels = {d["id"]: str(d["agent"]) for d in data["dowody"]}
        for ref, evidence_id in refs.items():
            self.refs[ref] = EvidenceLink(evidence_id, labels[ref], symbol)
        self.assets |= {str(inp.body["asset"]), str(inp.body["quote"])}
        return {"narzędzie": "ocena_aktywa", **data}

    def _metrics(self, agent: str) -> dict[str, Any] | None:
        found = self.sources.agent_metrics(agent)
        if found is None:
            return None
        return {"narzędzie": "metryki_agenta", "agent": agent_label(agent), **found}

    def facts(self) -> Facts:
        return facts_of({"wyniki": self.results}, frozenset(self.assets), self.refs)


Status = Literal["answered", "declined", "unavailable"]


@dataclass(frozen=True, slots=True)
class ChatAnswer:
    """Wynik pytania dla API: tekst (modelu, odmowy albo komunikatu), dowody i kroki."""

    status: Status
    text: str
    evidence: tuple[EvidenceLink, ...]
    steps: tuple[Step, ...]
    reason: str | None
    cost_micro_usd: int
    attempts: int


def checker(validator: Validator, tools: ChatTools) -> Any:
    def check(value: ChatReply) -> list[str]:
        if value.declined:
            return []  # tekst modelu nie jest pokazywany (stały tekst odmowy)
        facts = tools.facts()
        texts = value.texts()
        return (
            validator.all_problems(texts, facts)
            + check_refs(value.evidence, facts)
            + refs_in_text(texts)
        )

    return check


@dataclass
class Chat:
    gateway: Gateway
    validator: Validator
    symbols: Sequence[str]
    agents: Sequence[str]

    def ask(self, question: str, sources: ChatSources, owner: str | None = None) -> ChatAnswer:
        """`owner`: konto pytającego (osobny dzienny limit kosztu; do modelu nie trafia)."""
        tools = ChatTools(sources, self.symbols, self.agents)
        conv = self.gateway.converse(
            ROLE,
            {"pytanie": question[:MAX_QUESTION]},
            tools,
            ChatReply,
            checker(self.validator, tools),
            owner=owner,
        )
        o = conv.outcome
        if o.value is None:
            reason = o.reason or "invalid"
            text = UNAVAILABLE_TEXT.get(reason, UNAVAILABLE_DEFAULT)
            return ChatAnswer(
                "unavailable", text, (), conv.steps, reason, o.cost_micro_usd, o.attempts
            )
        if o.value.declined:
            return ChatAnswer(
                "declined", DECLINED_TEXT, (), conv.steps, None, o.cost_micro_usd, o.attempts
            )
        links = tuple(dict.fromkeys(tools.refs[r] for r in o.value.evidence))
        return ChatAnswer(
            "answered", o.value.answer, links, conv.steps, None, o.cost_micro_usd, o.attempts
        )
