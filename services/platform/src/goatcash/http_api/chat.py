"""Czat „Zapytaj rynek”: `POST /v1/chat` (rozszerzenie 07.12.2026, ADR-0009 pkt 7–13, G10p).

Tylko dla zalogowanych (token Bearer), z limitem pytań na użytkownika, IP i sieć
(`auth.LIMITS["chat"]`, 429 z nagłówkami `RateLimit-*`). Agent czatu (`goatcash.llm.api.Chat`)
ma narzędzia tylko do odczytu nad danymi platformy (`ApiSources`: te same czytniki co
endpointy przeglądu rynku, oceny i metryk). Do modelu trafia tylko treść pytania i wyniki
narzędzi: bez identyfikatora, e-maila i nazwy użytkownika; pytanie nie jest zapisywane
(ADR-0009 pkt 10). Odpowiedź ma status, źródło (dane platformy albo wiedza ogólna), tekst,
odnośniki do dowodów, listę wywołanych narzędzi i informację o braku porady; awaria
modelu, budżet albo wyłącznik dają status `unavailable` z komunikatem, nigdy błąd 500.

Proces api: dostawca z `ANTHROPIC_API_KEY`, budżet i wyłącznik w Valkey
(`GOATCASH_VALKEY_URL`, wspólne z workerem). Bez klucza albo bez Valkey czat odpowiada
komunikatem „funkcja AI niedostępna” (brak Valkey = brak kontroli budżetu, więc bez wywołań).
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Request

from goatcash.agents.api import AnalysisReader, load_registry
from goatcash.fusion.api import AssessmentReader
from goatcash.http_api import analysis
from goatcash.http_api.assessment import DISCLAIMER, MAX_AGE, checked_assessment
from goatcash.http_api.auth import CurrentUser, limited
from goatcash.http_api.errors import responses
from goatcash.http_api.market import Reader
from goatcash.http_api.schemas import (
    ChatAnswer,
    ChatEvidence,
    ChatQuestion,
    ChatStep,
    MetricsBlock,
)
from goatcash.llm.api import (
    TOOL_LABELS,
    UNAVAILABLE_DEFAULT,
    Chat,
    Gateway,
    HourBar,
    MarketRow,
    MemoryGuard,
    MemorySeal,
    NarrationInput,
    Turn,
    ValkeyGuard,
    backups_from_env,
    load_config,
    memory_seal_from_env,
    memory_supported,
    provider_from_env,
    universe_validator,
    valkey_client,
)
from goatcash.llm.api import ChatAnswer as LlmChatAnswer
from goatcash.marketdata.api import MarketReader, asset_public_id, load_universe

log = logging.getLogger("goatcash.api.chat")
router = APIRouter(tags=["chat"])
HORIZON = "1d"
HOUR_MS = 3_600_000
MAX_ARG = 40  # argumenty kroku w odpowiedzi (z modelu: obcięte)
NOTE = (
    "Odpowiedź napisał model językowy na podstawie danych platformy zwróconych przez "
    "narzędzia tylko do odczytu (lista `steps`) albo, przy źródle `general`, z wiedzy ogólnej "
    "bez żadnych liczb. Każda liczba i nazwa aktywa w odpowiedzi jest sprawdzana z wynikami "
    "narzędzi przed pokazaniem, a zdania z liczbą spoza tych wyników są usuwane; odnośniki "
    "prowadzą do dowodów agentów. Pytania nie są zapisywane."
)


def gateway_from_env() -> Gateway:
    """Brama LLM procesu api (czat i generator): model tylko z kluczem i Valkey (budżet
    i wyłącznik wspólne z workerem)."""
    provider = provider_from_env()
    url = os.environ.get("GOATCASH_VALKEY_URL")
    if provider is not None and url:
        client = valkey_client(url, timeout_s=0.5)  # bez ponowień redis-py (#461)
        return Gateway(provider, load_config(), ValkeyGuard(client), backups=backups_from_env())
    return Gateway(None, load_config(), MemoryGuard())


def chat_from_env() -> Chat:
    """Czat procesu api (brama z `gateway_from_env`) z kontrolą świeżości historii ceny
    (zegar systemowy, #267)."""
    chat = new_chat(gateway_from_env())
    chat.now_ms = lambda: time.time_ns() // 1_000_000
    seal = memory_seal_from_env()  # zły klucz = błąd startu także przed włączeniem pamięci
    if chat.memory:
        chat.seal = seal
    return chat


def new_chat(gateway: Gateway) -> Chat:
    u = load_universe()
    agents = sorted(s.name for s in load_registry())
    return Chat(
        gateway,
        universe_validator(),
        [a.symbol for a in u.bases],
        agents,
        memory=memory_supported(gateway),
    )


def _round(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


def _block(b: MetricsBlock | None) -> dict[str, Any] | None:
    if b is None:
        return None
    return {
        "rozliczone_prognozy": b.n,
        "wystarczająco_prognoz": b.enough,
        "brier": _round(b.brier),
        "log_loss": _round(b.log_loss),
        "ece": _round(b.ece),
        "brier_punkt_odniesienia_50": _round(b.brier_baseline_50),
        "brier_punkt_odniesienia_częstość": _round(b.brier_baseline_freq),
        "pokrycie_przedziału_90": _round(b.coverage_90),
    }


class ApiSources:
    """Dane platformy dla narzędzi czatu (czytniki procesu api, tylko odczyt)."""

    def __init__(  # noqa: PLR0913, PLR0917 (czytniki jawnie)
        self,
        store: MarketReader,
        analysis_reader: AnalysisReader | None,
        assessments: AssessmentReader | None,
        now: datetime,
        names: Mapping[str, str],
        quote: str,
    ) -> None:
        self._store = store
        self._analysis = analysis_reader
        self._assessments = assessments
        self._now = now
        self._names = names
        self.quote = quote

    def market(self) -> Sequence[MarketRow]:
        latest = (
            {}
            if self._assessments is None
            else self._assessments.latest_all(HORIZON, since=self._now - MAX_AGE)
        )
        rows: list[MarketRow] = []
        for r in self._store.overview():
            stored = latest.get(r.asset.symbol)
            full = None if stored is None else checked_assessment(stored, self._now)
            change = None
            if r.close_24h_ago is not None and r.close_24h_ago > 0:
                change = float(r.close / r.close_24h_ago - 1)
            rows.append(
                MarketRow(
                    symbol=r.asset.symbol,
                    name=r.asset.name,
                    close=float(r.close),
                    change_24h=change,
                    p_up=None if full is None else full.p_up,
                    risk_level=None if full is None else full.risk.level,
                    direction=None if full is None else full.direction,
                )
            )
        return rows

    def assessment(self, symbol: str) -> NarrationInput | None:
        if self._assessments is None or self._analysis is None:
            return None
        stored = self._assessments.latest(symbol, HORIZON, since=self._now - MAX_AGE)
        if stored is None or checked_assessment(stored, self._now) is None:
            return None
        evidence = self._analysis.latest_evidence(symbol, HORIZON)
        return NarrationInput(
            stored.body, stored.risk_reasons, evidence, self._names.get(symbol, symbol)
        )

    def hourly(self, symbol: str, hours: int) -> Sequence[HourBar]:
        """Świece 1 h ceny referencyjnej (te same co `GET /v1/assets/{id}/candles`) zamknięte
        do chwili zapytania (koniec świecy ≤ teraz), rosnąco po czasie. Granica idzie do
        zapytania, a nie do filtra po odczycie (recenzja werdyktu, R8: świece z przyszłości
        przy zegarze z przeszłości zjadały limit)."""
        now_ms = int(self._now.timestamp() * 1000)
        before = now_ms - HOUR_MS + 1  # początek < before ⇔ początek + 1 h ≤ teraz
        bars = self._store.candles(asset_public_id(symbol), "1h", before, hours + 1)
        return [
            HourBar(b.ts_ms, float(b.close), float(b.high), float(b.low)) for b in reversed(bars)
        ]

    def agent_metrics(self, agent: str) -> Mapping[str, Any] | None:
        if self._analysis is None:
            return None
        m = analysis.agent_metrics(agent, self._analysis)
        return {
            "horyzont": "1 dzień",
            "minimum_prognoz": m.min_settled,
            "na_żywo": _block(m.live),
            "walk_forward": _block(m.walk_forward),
        }


def chat_dependency(request: Request) -> Chat:
    found: Chat | None = getattr(request.app.state, "chat", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Czat nie jest skonfigurowany.")
    return found


ChatAgent = Annotated[Chat, Depends(chat_dependency)]


@router.post(
    "/chat",
    summary="Czat „Zapytaj rynek”",
    operation_id="askMarket",
    responses=responses(400, 401, 403, 413, 422, 429, 503),
    dependencies=[Depends(limited("chat", login=True))],
)
def ask_market(
    body: ChatQuestion, store: Reader, chat: ChatAgent, request: Request, user: CurrentUser
) -> ChatAnswer:
    """Odpowiedź na pytanie o rynek z danych platformy (tylko dla zalogowanych, z limitem
    dziennym). Do modelu trafia wyłącznie treść pytania, bez danych konta. Nie wpisuj danych
    osobowych.

    Wyniki analizy w formie informacyjnej; to nie jest porada inwestycyjna (pole `disclaimer`).
    """
    state = request.app.state
    u = load_universe()
    sources = ApiSources(
        store,
        getattr(state, "analysis", None),
        getattr(state, "assessments", None),
        state.clock(),
        {a.symbol: a.name for a in u.bases},
        u.quote.symbol,
    )
    question = body.question.strip()
    seal = chat.seal if chat.memory else None
    history = () if seal is None else seal.open(user.user_id, body.context)
    try:
        result = chat.ask(question, sources, owner=user.user_id, history=history)
    except Exception as e:  # ostatnia ochrona: komunikat zamiast 500 (recenzja D, D1)
        log.warning("czat: nieoczekiwany błąd %s", type(e).__name__)
        result = LlmChatAnswer("unavailable", UNAVAILABLE_DEFAULT, (), (), "server", 0, 0)
    log.info(
        "czat: %s (%s), kroki %d, próby %d, usunięte naruszenia %d, koszt %.6f USD",
        result.status,
        result.source or "-",
        len(result.steps),
        result.attempts,
        len(result.removed),
        result.cost_micro_usd / 1_000_000,
    )
    return ChatAnswer(
        status=result.status,
        source=result.source if result.status == "answered" else None,
        answer=result.text,
        evidence=[
            ChatEvidence(evidence_id=cast(Any, e.evidence_id), agent=e.agent, asset=e.asset)
            for e in result.evidence
        ],
        steps=[
            ChatStep(
                tool=s.tool[:MAX_ARG],
                label=TOOL_LABELS.get(s.tool, "Nieznane narzędzie"),
                args={str(k)[:MAX_ARG]: str(v)[:MAX_ARG] for k, v in list(s.args.items())[:4]},
                ok=s.ok,
            )
            for s in result.steps
        ],
        note=NOTE,
        disclaimer=DISCLAIMER,
        context=_context(seal, user.user_id, history, question, result),
    )


def _context(
    seal: MemorySeal | None,
    owner: str,
    history: Sequence[Turn],
    question: str,
    result: LlmChatAnswer,
) -> str | None:
    """Nowy token pamięci rozmów (E10-11): poprzednie tury i ta, gdy padła odpowiedź; przy
    odmowie i niedostępności bez nowej tury (token odświeżony)."""
    if seal is None:
        return None
    turns = [*history, Turn(question, result.text)] if result.status == "answered" else history
    return seal.seal(owner, turns)
