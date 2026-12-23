"""Generator strategii: `POST /v1/strategy-drafts` (rozszerzenie 07.12.2026, ADR-0009 pkt 8,
9 i 15, G10p).

Tylko dla zalogowanych (token Bearer), z limitem zdań na użytkownika, IP i sieć
(`auth.LIMITS["generator"]`, 429 z nagłówkami `RateLimit-*`). Do modelu trafia tylko zdanie
i obserwowana lista aktywów (bez identyfikatora, e-maila i nazwy użytkownika); zdanie nie
jest zapisywane. Odpowiedź to **podgląd**: konfiguracja E11 sprawdzona tym samym modelem co
`POST /v1/backtests` (`BacktestRequest`), lista pól z wartością domyślną albo stały tekst
odmowy lub komunikatu. Endpoint nie uruchamia backtestu i nie wykonuje niczego ze zdania:
backtest uruchamia użytkownik po obejrzeniu podglądu (osobne `POST /v1/backtests`).
"""

from __future__ import annotations

import logging
from typing import Annotated

import pydantic
from fastapi import APIRouter, Depends, HTTPException, Request

from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.auth import CurrentUser, limited
from goatcash.http_api.backtests import last_full_hour
from goatcash.http_api.chat import gateway_from_env
from goatcash.http_api.errors import responses
from goatcash.http_api.market import Reader
from goatcash.http_api.schemas import BacktestRequest, StrategyDraftAnswer, StrategySentence
from goatcash.llm.api import (
    GENERATOR_UNAVAILABLE_DEFAULT,
    INVALID_TEXT,
    BacktestDraft,
    Gateway,
    Generator,
    universe_validator,
)
from goatcash.marketdata.api import load_universe

log = logging.getLogger("goatcash.api.generator")
router = APIRouter(tags=["backtest"])
NOTE = (
    "Konfigurację przygotował model językowy ze zdania użytkownika. Każda liczba pochodzi ze "
    "zdania (pozostałe parametry mają wartości domyślne, lista `defaults`), a całość "
    "sprawdza ten sam walidator co laboratorium backtestu. Test historyczny rusza dopiero "
    "po potwierdzeniu w podglądzie. Zdania nie są zapisywane."
)


def new_generator(gateway: Gateway) -> Generator:
    u = load_universe()
    return Generator(gateway, universe_validator().assets, {a.symbol: a.name for a in u.bases})


def generator_from_env() -> Generator:
    return new_generator(gateway_from_env())


def generator_dependency(request: Request) -> Generator:
    found: Generator | None = getattr(request.app.state, "generator", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Generator nie jest skonfigurowany.")
    return found


GeneratorAgent = Annotated[Generator, Depends(generator_dependency)]


def _asset_ids(store: Reader) -> dict[str, str]:
    watched = {a.symbol for a in load_universe().bases}
    found = store.list_assets(None, 100)
    return {a.symbol: str(a.public_id) for a in found if a.symbol in watched}


@router.post(
    "/strategy-drafts",
    summary="Generator strategii (podgląd konfiguracji backtestu)",
    operation_id="draftStrategy",
    responses=responses(400, 401, 403, 413, 422, 429, 503),
    dependencies=[Depends(limited("generator", login=True))],
)
def draft_strategy(
    body: StrategySentence,
    store: Reader,
    generator: GeneratorAgent,
    request: Request,
    user: CurrentUser,
) -> StrategyDraftAnswer:
    """Zdanie po polsku → konfiguracja backtestu E11 do podglądu (tylko dla zalogowanych,
    z limitem dziennym). Backtest nie jest uruchamiany: uruchamia go użytkownik przez
    `POST /v1/backtests` z polem `request`. Nie wpisuj danych osobowych.

    Wyniki w formie informacyjnej; to nie jest porada inwestycyjna (pole `disclaimer`).
    """
    ids = _asset_ids(store)
    if not ids:
        raise HTTPException(status_code=503, detail="Brak listy aktywów w bazie.")
    end = last_full_hour(request.app.state.clock())
    try:
        result = generator.draft(body.sentence.strip(), ids, end, owner=user.user_id)
    except Exception as e:  # ostatnia ochrona: komunikat zamiast 500 (jak czat)
        log.warning("generator: nieoczekiwany błąd %s", type(e).__name__)
        result = BacktestDraft(
            "unavailable", GENERATOR_UNAVAILABLE_DEFAULT, None, (), (), "server", 0, 0
        )
    log.info(
        "generator: %s, próby %d, koszt %.6f USD",
        result.status,
        result.attempts,
        result.cost_micro_usd / 1_000_000,
    )
    status, message, invalid = result.status, result.text, list(result.invalid_fields)
    checked: BacktestRequest | None = None
    if result.request is not None:
        try:  # ten sam model co `POST /v1/backtests` (ostatnia kontrola przed podglądem)
            checked = BacktestRequest.model_validate(result.request)
        except pydantic.ValidationError as e:
            log.warning(
                "generator: konfiguracja odrzucona przez BacktestRequest: %d", e.error_count()
            )
            status, message, invalid = "invalid", INVALID_TEXT, ["request"]
    return StrategyDraftAnswer(
        status=status,
        message=message,
        request=checked,
        defaults=list(result.defaults) if checked is not None else [],
        invalid_fields=invalid,
        period_skipped=result.period_skipped if checked is not None else None,
        note=NOTE,
        disclaimer=DISCLAIMER,
    )
