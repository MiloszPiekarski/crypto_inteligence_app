"""Ekran biurka Mózgu AI dla administratora (E21b, BA8; `docs/mozg-ai/zespol-i-ekran.md`).

`GET /v1/admin/brain/desk`: co robi mózg, wirtualny kapitał i pozycje, ostatnie okazje z powodem
odmowy i głosami agentów, limity, wyniki strategii, ostatnie prośby.
`POST /v1/admin/brain/requests`: prośba o zatrzymanie albo mniejsze ryzyko. Wykonuje ją mózg;
odpowiedź 202 znaczy tylko „zapisana”. Wznowienia i podniesienia limitu API nie ma.

Oba wymagają roli `admin` z bazy i silnego logowania. Baza widziana osobnym kontem
`goatcash_desk` (`GOATCASH_DESK_DATABASE_URL`, hasło w `GOATCASH_DESK_DATABASE_PASSWORD`).
Okazje z trybu cienia nie są sygnałami, dlatego nie ma ich w publicznym API.
"""

from __future__ import annotations

import logging
import os
from typing import Annotated, Any, Literal, Protocol
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field

from goatcash.brain.api import AlreadyWaitingError, DeskScreen, RequestKind, TooOftenError
from goatcash.http_api.account import Store
from goatcash.http_api.admin import Admin
from goatcash.http_api.auth import limited
from goatcash.http_api.errors import responses
from goatcash.http_api.schemas import Model

log = logging.getLogger("goatcash.api.brain_desk")
router = APIRouter(prefix="/admin/brain", tags=["admin"])
UNAVAILABLE = "Ekran Mózgu AI jest chwilowo niedostępny."
WAITING = "Taka prośba już czeka na wykonanie."
TOO_OFTEN = "Ryzyko można zmniejszyć najwyżej 3 razy na dobę."
WRITE_LIMIT = [Depends(limited("account", login=True))]

Direction = Literal["long", "short"]
Millis = Annotated[int, Field(ge=0, description="chwila w ms od 1970 (UTC)")]


class DeskStopped(Model):
    at_ms: Millis
    source: Literal["panel", "server"]
    close_positions: bool


class DeskResult(Model):
    """Wynik po kosztach w USD wirtualnych; `*_double_cost` = przy dwa razy wyższych kosztach."""

    ends: dict[str, int]
    net: float
    net_double_cost: float
    note: str | None
    trades: int
    closed_net: float
    open_positions: int
    open_net: float
    outside_plan: int
    outside_plan_net: float
    outside_plan_mean_r: float | None
    plan_trades: int
    plan_mean_r: float | None
    plan_mean_r_double_cost: float | None
    plan_note: str | None
    warning: str | None


class DeskStrategy(DeskResult):
    name: str = Field(description="rodzina i horyzont, np. breakout/1h")


class DeskPosition(Model):
    symbol: str
    direction: Direction
    family: str
    opened_ms: Millis | None = Field(description="puste = zlecenie czeka na cenę wejścia")
    entry: float
    price: float | None
    stop: float
    target: float
    value: float
    result: float | None = Field(description="wynik, gdyby zamknąć teraz, po kosztach")


class DeskMoney(Model):
    equity: float
    peak: float
    note: str
    all: DeskResult
    strategies: list[DeskStrategy]
    positions: list[DeskPosition]


class DeskReading(Model):
    agent: str
    lean: Literal["up", "down", "none", "caution"]
    value: float
    unit: str
    strength: float = Field(ge=0, description="ile razy przekroczony próg uwagi; to nie szansa")
    source: str
    as_of_ms: Millis
    text: str


class DeskVote(DeskReading):
    stance: Literal["supports", "opposes", "neutral"]


class DeskMissing(Model):
    agent: str
    reason: str


class DeskSkeptic(Model):
    agent: str | None
    text: str
    against: int
    unknown: list[str]


class DeskVotes(Model):
    schema_version: Literal[1]
    team_version: str
    symbol: str
    direction: Direction
    as_of_ms: Millis
    votes: list[DeskVote]
    missing: list[DeskMissing]
    skeptic: DeskSkeptic


class DeskChance(Model):
    id: str
    at_ms: Millis
    symbol: str
    direction: Direction
    family: str
    horizon: str
    klass: Literal["A", "B", "Obserwacja"]
    entry: float
    stop: float
    target: float
    accepted: bool
    reasons: list[str]
    votes: DeskVotes | None = Field(description="puste = agenci nie zdążyli albo zawiedli")


class DeskTeam(Model):
    symbol: str
    as_of_ms: Millis
    readings: list[DeskReading]
    missing: list[DeskMissing]


class DeskLimit(Model):
    name: str
    used: float
    cap: float


class DeskRequest(Model):
    kind: RequestKind
    at_ms: Millis
    done_ms: Millis | None
    outcome: Literal["done", "expired", "superseded"] | None


class BrainDesk(Model):
    now_ms: Millis
    status: Literal["empty", "down", "stopped", "guarded", "working"]
    text: str
    last_cycle_ms: Millis | None
    stopped: DeskStopped | None
    money: DeskMoney | None
    idle: list[str] = Field(description="dlaczego ostatni cykl nie otworzył pozycji")
    chances: list[DeskChance]
    team: list[DeskTeam]
    limits: list[DeskLimit]
    requests: list[DeskRequest]


class BrainRequestInput(Model):
    kind: RequestKind


class BrainRequestSaved(Model):
    saved: Literal[True] = True


class DeskSource(Protocol):
    def read(self) -> dict[str, Any]: ...
    def ask(self, kind: RequestKind, who: UUID) -> None: ...


def desk_from_env() -> DeskSource | None:
    url = os.environ.get("GOATCASH_DESK_DATABASE_URL")
    if not url:
        return None
    return DeskScreen.from_url(url, os.environ.get("GOATCASH_DESK_DATABASE_PASSWORD"))


def _source(request: Request, response: Response) -> DeskSource:
    response.headers["Cache-Control"] = "no-store"
    found: DeskSource | None = getattr(request.app.state, "brain_desk", None)
    if found is None:
        raise HTTPException(503, UNAVAILABLE)
    return found


Source = Annotated[DeskSource, Depends(_source)]


@router.get(
    "/desk",
    summary="Ekran Mózgu AI (administrator)",
    description="Co robi mózg, wirtualny kapitał, okazje z głosami agentów, limity i prośby. "
    "Okazje z trybu cienia nie są sygnałami.",
    operation_id="adminBrainDesk",
    responses=responses(401, 403, 429, 503),
)
def desk(_admin: Admin, source: Source) -> BrainDesk:
    try:
        return BrainDesk.model_validate(source.read(), from_attributes=True)
    except Exception as exc:  # baza, limit czasu albo zepsuty wpis: 503 bez szczegółów
        log.warning("ekran mózgu: odczyt nieudany (%s)", type(exc).__name__)
        raise HTTPException(503, UNAVAILABLE) from exc


@router.post(
    "/requests",
    status_code=202,
    summary="Prośba do Mózgu AI: zatrzymaj albo zmniejsz ryzyko (administrator)",
    description="Zapisuje prośbę; wykonuje ją mózg. Wznowienia i podniesienia limitu API nie ma.",
    operation_id="adminBrainRequest",
    responses=responses(400, 401, 403, 409, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def ask(
    body: BrainRequestInput, admin: Admin, accounts: Store, source: Source
) -> BrainRequestSaved:
    who = accounts.profile(admin.user_id).public_id
    if who is None:
        raise HTTPException(503, UNAVAILABLE)
    try:
        source.ask(body.kind, who)
    except AlreadyWaitingError as exc:
        raise HTTPException(409, WAITING) from exc
    except TooOftenError as exc:
        raise HTTPException(409, TOO_OFTEN) from exc
    except Exception as exc:
        log.warning("prośba do mózgu: niezapisana (%s)", type(exc).__name__)
        raise HTTPException(503, UNAVAILABLE) from exc
    log.info("prośba do mózgu zapisana: %s", body.kind)
    return BrainRequestSaved()
