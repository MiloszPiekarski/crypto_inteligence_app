"""Czat „Zapytaj rynek” (ADR-0009 pkt 7, 9 i 10; roadmapa E10 pkt 5; G10p `llm-chat-eval`).

Pytanie zalogowanego użytkownika trafia do modelu jako dane (`<dane>{"pytanie": …}</dane>`),
bez identyfikatora, e-maila i nazwy użytkownika. Model może wywołać najwyżej
`MAX_TOOL_STEPS` narzędzi **tylko do odczytu** (`ChatTools`): przegląd rynku, ocena aktywa
z dowodami agentów i wyjaśnieniem SHAP (te same dane co Narrator, `build_data`), historia
ceny z 30 dni ze świec 1 h z tłem rynku (`price_stats`, `market_stats`; decyzja właściciela
09.12.2026: pytania „dlaczego spadł” opisują ruch z danych) i metryki agenta z Forecast
Ledgera. Narzędzia nie mają efektów ubocznych (zapis, zlecenia, sieć);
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

import itertools
import json
import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, Protocol

import pydantic
from pydantic import Field

from goatcash.fusion.api import Direction
from goatcash.llm._impl.gateway import Gateway, Step
from goatcash.llm._impl.narrator import (
    VERDICT_LABELS,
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


def declined_text(symbols: Sequence[str]) -> str:
    """Tekst odmowy z listą obserwowanych aktywów (pytanie o PEPE, staging 09.12.2026:
    użytkownik nie wiedział, które aktywa czat zna)."""
    return f"{DECLINED_TEXT} Obserwowane aktywa: {', '.join(symbols)}."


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
    "historia_ceny": "Historia ceny",
}
HOUR_MS = 3_600_000
HISTORY_DAYS = 30
MARKET_DAYS = 7
MAIN_ASSET = "BTC"  # główne aktywo rynku (tło ruchu w `historia_ceny`)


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
    direction: Direction | None = None  # werdykt oceny (`fusion.api.direction_verdict`)


@dataclass(frozen=True, slots=True)
class HourBar:
    """Świeca 1 h ceny referencyjnej (początek w ms UTC)."""

    ts_ms: int
    close: float
    high: float
    low: float


def _change(by_ts: Mapping[int, float], last: HourBar, hours: int) -> float | None:
    """Zmiana ceny względem zamknięcia świecy sprzed `hours` godzin (brak świecy: None)."""
    before = by_ts.get(last.ts_ms - hours * HOUR_MS)
    return None if before is None or before <= 0 else pct(last.close / before - 1)


def _daily_vol(bars: Sequence[HourBar], days: int) -> float | None:
    """Zmienność dzienna w %: odchylenie standardowe (z próby) logarytmicznych zwrotów 1 h
    z ostatnich `days` dni razy √24; tylko kolejne świece (bez luk), co najmniej 24 zwroty."""
    start = bars[-1].ts_ms - days * 24 * HOUR_MS
    rets = [
        math.log(b.close / a.close)
        for a, b in itertools.pairwise(bars)
        if a.ts_ms >= start and b.ts_ms - a.ts_ms == HOUR_MS and a.close > 0 and b.close > 0
    ]
    if len(rets) < 24:  # noqa: PLR2004
        return None
    return pct(statistics.stdev(rets) * math.sqrt(24))


def price_stats(bars: Sequence[HourBar]) -> dict[str, Any] | None:
    """Przebieg ceny ze świec 1 h (rosnąco po czasie) z ostatnich `HISTORY_DAYS` dni od
    ostatniej świecy: zmiany 24 h, 7 i 30 dni, szczyt i dołek, odległość od szczytu, dni od
    szczytu i zmienność dzienna 7 i 30 dni. Tylko dane do chwili ostatniej świecy. Okresy są
    w danych tekstem (`"okres": "7 dni"`), więc model może je przytoczyć, a walidator nadal
    sprawdza każdą liczbę odpowiedzi z wynikami."""
    if not bars:
        return None
    last = bars[-1]
    window = [b for b in bars if b.ts_ms >= last.ts_ms - HISTORY_DAYS * 24 * HOUR_MS]
    by_ts = {b.ts_ms: b.close for b in window}
    top = max(window, key=lambda b: (b.high, b.ts_ms))
    return {
        "cena": _sig(last.close),
        "zmiany": [
            {"okres": "24 h", "zmiana_proc": _change(by_ts, last, 24)},
            {"okres": "7 dni", "zmiana_proc": _change(by_ts, last, 7 * 24)},
            {"okres": "30 dni", "zmiana_proc": _change(by_ts, last, HISTORY_DAYS * 24)},
        ],
        "zakres_30_dni": {
            "okres": "30 dni",
            "szczyt": _sig(top.high),
            "dołek": _sig(min(b.low for b in window)),
            "od_szczytu_proc": pct(last.close / top.high - 1) if top.high > 0 else None,
            "dni_od_szczytu": round((last.ts_ms - top.ts_ms) / (24 * HOUR_MS), 1),
        },
        "zmienność_dzienna": [
            {"okres": "7 dni", "zmienność_proc": _daily_vol(window, 7)},
            {"okres": "30 dni", "zmienność_proc": _daily_vol(window, HISTORY_DAYS)},
        ],
    }


def market_stats(changes_7d: Mapping[str, float | None]) -> dict[str, Any]:
    """Tło rynku: mediana zmiany 7 dni obserwowanych aktywów (z danymi) i liczba spadków."""
    known = [v for v in changes_7d.values() if v is not None]
    return {
        "okres": "7 dni",
        "aktywa_z_danymi": len(known),
        "aktywa_ze_spadkiem": sum(1 for v in known if v < 0),
        "mediana_zmiany_proc": round(statistics.median(known), 1) if known else None,
    }


class ChatSources(Protocol):
    """Odczyt danych platformy dla narzędzi czatu (implementacja w `http_api.chat` przez
    `goatcash.<moduł>.api`)."""

    quote: str

    def market(self) -> Sequence[MarketRow]: ...

    def assessment(self, symbol: str) -> NarrationInput | None: ...

    def agent_metrics(self, agent: str) -> Mapping[str, Any] | None: ...

    def hourly(self, symbol: str, hours: int) -> Sequence[HourBar]:
        """Ostatnie świece 1 h aktywa (najwyżej `hours` + 1), rosnąco po czasie."""
        ...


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
            "historia_ceny",
            "Przebieg ceny jednego aktywa z ostatnich 30 dni (świece 1 h ceny referencyjnej): "
            "zmiana 24 h, 7 i 30 dni w procentach, szczyt i dołek 30 dni, odległość od szczytu "
            "w procentach, dni od szczytu, zmienność dzienna 7 i 30 dni oraz tło rynku: "
            "mediana zmiany 7 dni wszystkich obserwowanych aktywów, liczba aktywów ze "
            "spadkiem i zmiana 7 dni BTC. Tylko ceny: bez wiadomości i zdarzeń.",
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
    _changes_7d: dict[str, float | None] | None = None  # tło rynku: raz na pytanie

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
        if name == "historia_ceny" and set(args) == {"symbol"} and args["symbol"] in self.symbols:
            return self._history(str(args["symbol"]))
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
                    "kierunek": None if r.p_up is None else VERDICT_LABELS[r.direction],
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

    def _change_7d(self, symbol: str) -> float | None:
        bars = self.sources.hourly(symbol, MARKET_DAYS * 24)
        if not bars:
            return None
        return _change({b.ts_ms: b.close for b in bars}, bars[-1], MARKET_DAYS * 24)

    def _history(self, symbol: str) -> dict[str, Any] | None:
        stats = price_stats(self.sources.hourly(symbol, HISTORY_DAYS * 24))
        if stats is None:
            return None
        if self._changes_7d is None:
            self._changes_7d = {s: self._change_7d(s) for s in self.symbols}
        changes = self._changes_7d
        market = market_stats(changes)
        self.assets |= {symbol, self.sources.quote}
        out: dict[str, Any] = {
            "narzędzie": "historia_ceny",
            "aktywo": {"symbol": symbol, "kwotowanie": self.sources.quote},
            **stats,
            "rynek": market,
        }
        if MAIN_ASSET in self.symbols and symbol != MAIN_ASSET:
            out["główne_aktywo_rynku"] = {
                "symbol": MAIN_ASSET,
                "okres": "7 dni",
                "zmiana_proc": changes[MAIN_ASSET],
            }
            self.assets.add(MAIN_ASSET)
        return out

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
                "declined",
                declined_text(self.symbols),
                (),
                conv.steps,
                None,
                o.cost_micro_usd,
                o.attempts,
            )
        links = tuple(dict.fromkeys(tools.refs[r] for r in o.value.evidence))
        return ChatAnswer(
            "answered", o.value.answer, links, conv.steps, None, o.cost_micro_usd, o.attempts
        )
