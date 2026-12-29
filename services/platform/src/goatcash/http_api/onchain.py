"""Skaner tokenów Solana (E18, rozmowa 11): ocena ryzyka 0–100 dla tokenu pump.fun.

`GET /v1/onchain/tokens/{mint}`: wynik skanu (posiadacze bez infrastruktury, grupy powiązanych
portfeli, wpływ sprzedaży, historia twórcy, ocena z jawnymi wagami) i dowód `OnChainRisk`.
Tylko dla zalogowanych: każdy nowy skan kosztuje kredyty RPC, więc jest dzienny limit na konto
(odczyt z cache go nie zużywa). Bez klucza RPC: 503 (nie udajemy wyniku). Moduł wyłącznie
informacyjny: bez handlu i bez przycisku „kup”.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Request, Response
from pydantic import Field

from goatcash.http_api.auth import CurrentUser
from goatcash.http_api.errors import responses
from goatcash.http_api.schemas import Model
from goatcash.onchain.api import (
    BudgetExceededError,
    BusyError,
    DailyLimitError,
    DecodeError,
    EvidenceError,
    InvalidMintError,
    NotConfiguredError,
    RpcError,
    RpcUnavailableError,
    ScanService,
    TransportError,
    onchain_risk_evidence,
    service_from_env,
)

# Chwilowa niedostępność skanu (dostawca RPC, budżet kredytów, kolejka, limit czasu): 503
# z Retry-After, bez szczegółów błędu (recenzja PR 2, W1); limit konta nie jest zużyty.
UNAVAILABLE = (
    BudgetExceededError,
    BusyError,
    DecodeError,
    RpcError,
    RpcUnavailableError,
    TransportError,
    TimeoutError,
)
RETRY_AFTER_S = 60

router = APIRouter(tags=["onchain"])
log = logging.getLogger("goatcash.http_api.onchain")

Mint = Annotated[
    str,
    Path(
        pattern=r"^[1-9A-HJ-NP-Za-km-z]{32,44}$",
        description="adres mintu tokena Solana (base58)",
    ),
]


class OnchainHolder(Model):
    owner: str
    share: float = Field(ge=0, le=1, description="udział w całej podaży")
    kind: str = Field(description="wallet: portfel; program: nieznane konto programu")
    fresh: bool | None = Field(description="krótka historia portfela; null: nie sprawdzono")
    acquired: str | None = Field(description="buy, transfer albo null (nie sprawdzono)")
    operator: int | None = Field(description="numer grupy powiązanych portfeli")


class OnchainOperator(Model):
    index: int = Field(ge=0)
    wallets: int = Field(ge=1)
    share: float = Field(ge=0, le=1)
    sell_drop: float | None = Field(
        description="spadek ceny przy sprzedaży całej grupy naraz (pula x·y = k)"
    )
    edge_kinds: list[str] = Field(description="rodzaje powiązań: same_tx, common_funder, transfer")


class OnchainScan(Model):
    mint: str
    cached: bool = Field(description="wynik z pamięci podręcznej (nie zużył limitu)")
    remaining_today: int = Field(ge=0, description="nowe skany pozostałe dziś na koncie")
    evidence: dict[str, Any] = Field(description="dowód OnChainRisk v1 (onchain_risk.v1)")
    holders: list[OnchainHolder]
    operators: list[OnchainOperator]
    notes: list[str]
    disclaimer: str


def _service(request: Request) -> ScanService:
    state = request.app.state
    service: ScanService | None = getattr(state, "onchain", None)
    if service is None:
        service = service_from_env()
        # Liczniki skanera są w pamięci procesu (onchain/_impl/service.py): przy kilku procesach
        # api (`WEB_CONCURRENCY`, E15 N3) każdy dostaje część limitów, więc suma po procesach
        # ich nie przekracza. Cache i „jeden skan naraz na adres” zostają na proces.
        workers = max(1, int(getattr(state, "api_workers", 1)))
        service.max_concurrent = max(1, service.max_concurrent // workers)
        service.max_waiting = max(1, service.max_waiting // workers)
        service.daily_per_account = max(1, service.daily_per_account // workers)
        service.daily_global = max(1, service.daily_global // workers)
        state.onchain = service
    return service


@router.get(
    "/onchain/tokens/{mint}",
    summary="Skan tokenu Solana: ocena ryzyka 0–100",
    operation_id="getOnchainToken",
    responses=responses(401, 403, 422, 429, 503),
)
async def get_onchain_token(
    mint: Mint, request: Request, response: Response, user: CurrentUser
) -> OnchainScan:
    """Ocena ryzyka tokenu pump.fun z odczytu łańcucha (wagi jawne; dopóki `calibrated` jest
    fałszem, nieskalibrowane). Skan niepełny nigdy nie jest oznaczony jako niskie ryzyko.
    Ocena nie jest prawdopodobieństwem ani pewnością. To nie jest porada inwestycyjna."""
    service = _service(request)
    try:
        got = await service.scan(mint, user.user_id)
    except NotConfiguredError:
        raise HTTPException(
            status_code=503, detail="Skaner Solana nie jest skonfigurowany."
        ) from None
    except DailyLimitError as e:
        raise HTTPException(
            status_code=429,
            detail=f"Dzienny limit skanów ({e.limit}, {e.scope}) wyczerpany.",
            headers={"Retry-After": str(e.retry_after_s)},
        ) from None
    except InvalidMintError:
        raise HTTPException(status_code=422, detail="To nie jest mint tokena SPL.") from None
    except UNAVAILABLE as e:
        log.warning("onchain: skan niedostępny (%s)", type(e).__name__)
        raise HTTPException(
            status_code=503,
            detail="Skaner chwilowo niedostępny; spróbuj za minutę.",
            headers={"Retry-After": str(RETRY_AFTER_S)},
        ) from None
    result = got.result
    # `remaining_today` dotyczy jednej osoby (recenzja PR 2, D3; jak `account.py`)
    response.headers["Cache-Control"] = "no-store"
    try:
        evidence = onchain_risk_evidence(result)
    except EvidenceError as e:  # dowód niezgodny ze schematem nie wychodzi na zewnątrz
        log.warning("onchain: dowód odrzucony: %s", e)
        raise HTTPException(status_code=503, detail="Skan nie dał poprawnego wyniku.") from None
    return OnchainScan(
        mint=result.mint,
        cached=got.from_cache,
        remaining_today=service.remaining(user.user_id),
        evidence=evidence,
        holders=[
            OnchainHolder(
                owner=h.owner,
                share=min(1.0, h.share),
                kind=h.kind,
                fresh=h.fresh,
                acquired=h.acquired,
                operator=h.operator,
            )
            for h in result.holders
        ],
        operators=[
            OnchainOperator(
                index=o.index,
                wallets=len(o.wallets),
                share=min(1.0, o.share),
                sell_drop=o.sell_drop,
                edge_kinds=sorted({e.kind for e in o.edges}),
            )
            for o in result.operators[:10]
        ],
        notes=result.notes,
        disclaimer=result.disclaimer,
    )
