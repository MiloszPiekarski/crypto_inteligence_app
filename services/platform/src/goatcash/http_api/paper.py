"""Konta papierowe strategii (Mózg AI BA7, ADR-0014 BA-16).

`POST /v1/me/paper-accounts` sprawdza strategię backtestem przy zwykłych i podwojonych kosztach
i dopiero wtedy ją zapisuje z chwilą startu. Konto to zapisana strategia (`strategies.definition`,
klucz `paper`), a jego stan jest za każdym razem odtwarzany ze świec tym samym silnikiem, więc nie
ma osobnej księgi, którą można by zmienić. Usuwa się je jak zapisaną strategię.

Wszystko wirtualne: ten moduł nie zna żadnej giełdy i nie składa zleceń.
"""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ConfigDict, Field, ValidationError

from goatcash.backtest.api import (
    AssessmentThreshold,
    Costs,
    PaperError,
    PaperIdea,
    PaperOrder,
    StrategyConfig,
    data_start_ms,
    paper_account,
    paper_check,
)
from goatcash.features.api import Pair
from goatcash.http_api import backtests
from goatcash.http_api.account import GONE, Owned, Store
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.auth import CurrentUser, limited
from goatcash.http_api.errors import responses
from goatcash.http_api.market import Reader, asset_model, from_ms
from goatcash.http_api.schemas import (
    BACKTEST_MAX_DAYS,
    MAX_TRADES_LISTED,
    Asset,
    BacktestRequest,
    EquityPoint,
    Model,
    PaperBacktest,
    PaperDefinition,
    StrategyName,
    Symbol,
    Timestamp,
)
from goatcash.marketdata.api import HOUR_MS
from goatcash.users.api import MAX_STRATEGIES, StoredStrategy, TooManyError, UnknownUserError

log = logging.getLogger("goatcash.api.paper")
LABEL = "wirtualne, bez dowodu przewagi"
router = APIRouter(prefix="/me", tags=["account"])


class PaperAccountInput(Model):
    """Strategia do prowadzenia na koncie papierowym: `request` jak w `POST /v1/backtests`."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    name: StrategyName
    request: BacktestRequest


class PaperOrderOut(Model):
    ts: Timestamp = Field(description="początek godziny wypełnienia")
    action: Literal["buy", "sell"]
    opens: bool = Field(description="true: otwiera pozycję; false: zamyka")
    quantity: float | None = Field(description="null: zlecenie oczekujące")
    price: float | None = Field(description="cena rynkowa; null: zlecenie oczekujące")
    fill: float | None = Field(description="cena z poślizgiem; null: zlecenie oczekujące")
    reason: str = Field(description="entry albo powód wyjścia jak w backteście")


class PaperAccountOut(Model):
    id: UUID
    name: str
    asset: Asset
    quote: Symbol
    strategy: StrategyConfig
    costs: Costs
    started_at: Timestamp
    until: Timestamp = Field(description="stan po ostatniej zapisanej godzinie")
    initial_capital: float
    equity: float = Field(description="kapitał po kosztach, gdyby pozycję zamknąć teraz")
    equity_double_costs: float = Field(description="to samo przy podwojonych kosztach")
    position: float = Field(description="ilość aktywa: > 0 długa, < 0 krótka, 0 brak")
    orders: list[PaperOrderOut] = Field(description="ostatnie zlecenia, od najstarszego")
    orders_total: int
    pending: list[PaperOrderOut] = Field(
        description="decyzje na trwającą godzinę; cena będzie znana po jej zamknięciu"
    )
    curve: list[EquityPoint] = Field(description="kapitał dziennie (o północy UTC i na końcu)")
    backtest: PaperBacktest
    label: str = LABEL
    disclaimer: str = DISCLAIMER


def _idea(symbol: str, body: BacktestRequest) -> PaperIdea:
    try:
        return PaperIdea(
            Pair(symbol, backtests.quote_symbol()),
            body.strategy,
            body.exits,
            body.sizing,
            body.limits,
            body.costs,
            body.initial_capital,
        )
    except PaperError as exc:
        raise HTTPException(422, f"Konto papierowe: {exc}.") from exc


@router.post(
    "/paper-accounts",
    summary="Włączenie strategii na koncie papierowym",
    operation_id="createPaperAccount",
    status_code=201,
    responses=responses(400, 401, 403, 404, 409, 413, 422, 429, 503),
    dependencies=[Depends(limited("backtest", login=True))],
)
def create_paper_account(
    body: PaperAccountInput, store: Reader, user: CurrentUser, accounts: Store, request: Request
) -> PaperAccountOut:
    """Strategia wchodzi na konto tylko z zyskiem w backteście, także przy podwojonych kosztach
    (inaczej 422 z powodem). Rusza od następnej pełnej godziny, bez wstecznych transakcji. Konto
    jest wirtualne: żadne zlecenie nie trafia na giełdę."""
    asked = body.request
    asset = backtests.tested_asset(asked, store, request)
    idea = _idea(asset.symbol, asked)
    deadline = time.monotonic() + backtests.TIME_LIMIT_S
    source = backtests.data(request).until(deadline)
    start_ms, end_ms = backtests.ms(asked.start), backtests.ms(asked.end)
    with backtests.running(request, asset):
        got = paper_check(
            idea,
            source.candles(since_ms=data_start_ms(asked.strategy, start_ms, asked.sizing)),
            start_ms,
            end_ms,
            assessments=source if isinstance(asked.strategy, AssessmentThreshold) else None,
            deadline=deadline,
        )
    if got.refusal is not None:
        raise HTTPException(
            422,
            f"Konto papierowe: {got.refusal}. Kapitał {idea.capital:.2f} → "
            f"{got.normal.final_capital:.2f}, przy podwojonych kosztach "
            f"{got.doubled.final_capital:.2f}.",
        )
    paper = PaperDefinition(
        asset_id=asked.asset_id,
        started_at=backtests.last_full_hour(request.app.state.clock()) + timedelta(hours=1),
        initial_capital=asked.initial_capital,
        exits=asked.exits,
        sizing=asked.sizing,
        limits=asked.limits,
        backtest=PaperBacktest(
            start=asked.start,
            end=asked.end,
            trades=len(got.normal.trades),
            final_capital=got.normal.final_capital,
            final_capital_double_costs=got.doubled.final_capital,
        ),
    )
    definition = asked.model_dump(mode="json", include={"strategy", "costs"})
    definition["paper"] = paper.model_dump(mode="json")
    try:
        saved = accounts.create_strategy(user.user_id, body.name, definition)
    except TooManyError as exc:
        raise HTTPException(409, f"Najwyżej {MAX_STRATEGIES} zapisanych strategii.") from exc
    except UnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    return _state(saved, store, request)


@router.get(
    "/strategies/{strategy_id}/paper",
    summary="Stan konta papierowego strategii",
    operation_id="getPaperAccount",
    responses=responses(401, 403, 404, 422, 429, 503),
    dependencies=[Depends(limited("backtest", login=True))],
)
def get_paper_account(strategy: Owned, store: Reader, request: Request) -> PaperAccountOut:
    """Zlecenia, pozycja i kapitał od włączenia konta, odtworzone ze świec 1 h tym samym silnikiem
    co backtest. Poprawka świecy przez giełdę zmienia też wynik tej godziny. 404, gdy strategia nie
    działa na koncie papierowym."""
    return _state(strategy, store, request)


def _state(saved: StoredStrategy, store: Reader, request: Request) -> PaperAccountOut:
    if "paper" not in saved.definition:
        raise HTTPException(404, "Strategia nie działa na koncie papierowym.")
    try:
        paper = PaperDefinition.model_validate(saved.definition["paper"])
        started_ms = backtests.ms(paper.started_at)
        body = BacktestRequest(
            asset_id=paper.asset_id,
            start=paper.started_at,
            end=paper.started_at + timedelta(hours=1),
            strategy=saved.definition["strategy"],
            costs=saved.definition["costs"],
            initial_capital=paper.initial_capital,
            exits=paper.exits,
            sizing=paper.sizing,
            limits=paper.limits,
        )
    except ValidationError as exc:
        log.warning("konto papierowe z nieaktualną definicją")
        raise HTTPException(404, "Zapis konta jest z nieobsługiwanej wersji.") from exc
    asset = store.get_asset(body.asset_id)
    if asset is None:
        raise HTTPException(404, "Aktywo konta papierowego nie jest już obsługiwane.")
    deadline = time.monotonic() + backtests.TIME_LIMIT_S
    source = backtests.data(request).until(deadline)
    now_ms = backtests.ms(request.app.state.clock())
    with backtests.running(request, asset):
        got = paper_account(
            _idea(asset.symbol, body),
            source.candles(since_ms=data_start_ms(body.strategy, started_ms, body.sizing)),
            started_ms=started_ms,
            # jak długi może być backtest, tak długo działa konto
            now_ms=min(now_ms, started_ms + BACKTEST_MAX_DAYS * 24 * HOUR_MS),
            assessments=source if isinstance(body.strategy, AssessmentThreshold) else None,
            deadline=deadline,
        )
    return PaperAccountOut(
        id=saved.public_id,
        name=saved.name,
        asset=asset_model(asset),
        quote=backtests.quote_symbol(),
        strategy=body.strategy,
        costs=body.costs,
        started_at=paper.started_at,
        until=from_ms(got.until_ms),
        initial_capital=body.initial_capital,
        equity=got.equity,
        equity_double_costs=got.equity_double_costs,
        position=got.position,
        orders=[_order(o) for o in got.orders[-MAX_TRADES_LISTED:]],
        orders_total=len(got.orders),
        pending=[_order(o, pending=True) for o in got.pending],
        curve=backtests.curve(got.run, daily=True) if got.run is not None else [],
        backtest=paper.backtest,
    )


def _order(o: PaperOrder, *, pending: bool = False) -> PaperOrderOut:
    return PaperOrderOut(
        ts=from_ms(o.ts_ms),
        action=o.action,
        opens=o.opens,
        quantity=None if pending else o.quantity,
        price=None if pending else o.price,
        fill=None if pending else o.fill,
        reason=o.reason,
    )
