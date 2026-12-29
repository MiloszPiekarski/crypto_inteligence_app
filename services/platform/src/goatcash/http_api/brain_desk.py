"""Ekran biurka Mózgu AI dla administratora (E21b, BA8; `docs/mozg-ai/zespol-i-ekran.md`).

`GET /v1/admin/brain/desk`: co robi mózg, wirtualny kapitał i pozycje, ostatnie okazje z powodem
odmowy i głosami agentów, limity, wyniki strategii, ostatnie prośby.
`POST /v1/admin/brain/requests`: prośba o zatrzymanie albo mniejsze ryzyko. Wykonuje ją mózg;
odpowiedź 202 znaczy tylko „zapisana”. Wznowienia i podniesienia limitu API nie ma.
`GET /v1/admin/brain/decisions`: dziennik z jednej doby po walucie i rodzaju.
`GET /v1/admin/brain/decisions/{seq}`: jedna decyzja policzona od nowa z zapisanego wejścia.
`GET /v1/admin/brain/week`: raport tygodnia (praca, okazje, powody odmów, wynik, zespół).

Wszystkie wymagają roli `admin` z bazy i silnego logowania. Baza widziana osobnym kontem
`goatcash_desk` (`GOATCASH_DESK_DATABASE_URL`, hasło w `GOATCASH_DESK_DATABASE_PASSWORD`).
Okazje z trybu cienia nie są sygnałami, dlatego nie ma ich w publicznym API.
"""

from __future__ import annotations

import logging
import os
from typing import Annotated, Any, Literal, Protocol
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import Field, ValidationError

from goatcash.brain.api import (
    MAX_BACK,
    MAX_SPAN_MS,
    AlreadyWaitingError,
    DeskScreen,
    RegimeName,
    RequestKind,
    SearchBusyError,
    Show,
    TooOftenError,
    UnreadableEntryError,
    unreadable,
)
from goatcash.http_api.account import Store
from goatcash.http_api.admin import Admin
from goatcash.http_api.auth import limited
from goatcash.http_api.errors import responses
from goatcash.http_api.schemas import Model

log = logging.getLogger("goatcash.api.brain_desk")
router = APIRouter(prefix="/admin/brain", tags=["admin"])
UNAVAILABLE = "Ekran Mózgu AI jest chwilowo niedostępny."
BUSY = "Poprzednie szukanie jeszcze trwa. Spróbuj za kilka sekund."
WAITING = "Taka prośba już czeka na wykonanie."
TOO_OFTEN = "Ryzyko można zmniejszyć najwyżej 3 razy na dobę."
MAX_MS = 4_102_444_800_000  # rok 2100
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
    all: DeskResult | None = Field(
        description="puste = wpisu z wynikiem nie da się odczytać; sumy z reszty nie podajemy"
    )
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


class DeskLight(Model):
    name: Literal["data", "regime", "exchange", "risk"]
    state: Literal["ok", "warn", "bad", "unknown"]
    text: str


class DeskAllowed(Model):
    family: str
    direction: Direction


class DeskWeatherNow(Model):
    name: RegimeName
    since_ms: Millis
    from_start: bool = Field(description="trwa od początku pokazywanych 7 dni albo dłużej")
    steady: bool = Field(description="fałsz = nazwa chwiejna, mózg ryzykuje o połowę mniej")
    allowed: list[DeskAllowed]


class DeskWeatherPart(Model):
    name: RegimeName | Literal["unknown", "off"] = Field(description="off = brak decyzji")
    from_ms: Millis
    to_ms: Millis


class DeskWeather(Model):
    now: DeskWeatherNow | None
    history: list[DeskWeatherPart] = Field(description="ostatnie 7 dni, od najstarszych")


class BrainDesk(Model):
    now_ms: Millis
    status: Literal["empty", "down", "stopped", "guarded", "working"]
    text: str
    last_cycle_ms: Millis | None
    stopped: DeskStopped | None
    money: DeskMoney | None
    idle: list[str] = Field(description="dlaczego ostatni cykl nie otworzył pozycji")
    lights: list[DeskLight]
    weather: DeskWeather
    chances: list[DeskChance]
    team: list[DeskTeam]
    limits: list[DeskLimit]
    requests: list[DeskRequest]


class DeskClosed(Model):
    symbol: str
    direction: Direction
    family: str
    end: Literal["target", "stop", "time", "expired", "cancelled", "flatten", "gap"]
    price: float | None
    net: float = Field(description="wynik po kosztach w USD wirtualnych")
    net_r: float


class DeskEvent(Model):
    """Zdarzenie poza decyzją: zatrzymanie, wznowienie, limit, wpłata albo opłata po czasie."""

    source: Literal["panel", "server"] | None = None
    close_positions: bool | None = None
    limit: str | None = None
    value: float | None = None
    late: float | None = Field(None, description="opłata finansowania poznana po zamknięciu")


class DeskEntry(Model):
    seq: int
    at_ms: Millis
    from_ms: Millis = Field(description="początek, gdy wiersz obejmuje kilka minut")
    minutes: int
    kind: Literal[
        "cycle",
        "prices",
        "start",
        "cash",
        "stop",
        "restart",
        "limit",
        "reduce_risk",
        "unreadable",
    ] = Field(description="unreadable = wpis zepsuty albo z wersji o innym zapisie")
    reasons: list[str]
    chances: list[DeskChance]
    closed: list[DeskClosed]
    event: DeskEvent | None


class BrainDecisions(Model):
    entries: list[DeskEntry]
    next: int | None = Field(description="`before` następnej strony; puste = to już wszystko")


class DeskCard(Model):
    chance: DeskChance
    text: str | None = Field(description="pełny opis karty; tylko z odtworzonej decyzji")


class BrainDecision(Model):
    seq: int
    at_ms: Millis
    digest: str
    replay: Literal["same", "other_version", "different"] = Field(
        description="wynik policzenia od nowa; other_version = wpis z innej wersji silnika"
    )
    data_age_ms: int | None
    btc_move_15m: float | None
    stablecoin_price: float | None
    exchange_ok: bool | None
    regime: RegimeName | None
    equity: float
    open_positions: int
    opportunities: int
    reasons: list[str]
    cards: list[DeskCard]


class WeekSpan(Model):
    from_ms: Millis
    to_ms: Millis


class WeekReason(Model):
    code: str
    text: str
    count: int = Field(description="okazje odrzucone z tego powodu; jedna może mieć ich kilka")


class WeekEquity(Model):
    """Kapitał wirtualny razem z otwartymi pozycjami."""

    first: float
    lowest: float
    last: float


class WeekStrategy(Model):
    name: str = Field(description="rodzina i horyzont, np. breakout/1h")
    found: int
    accepted: int
    result: DeskResult | None = Field(description="puste = żadna transakcja się nie zakończyła")


class WeekTrade(Model):
    symbol: str
    direction: Direction
    family: str
    end: Literal["target", "stop", "time", "expired", "cancelled", "flatten", "gap"]
    at_ms: Millis
    net: float


class WeekAgent(Model):
    agent: str
    supports: int
    opposes: int
    neutral: int
    missing: int = Field(description="okazje, przy których agent nie miał świeżych danych")


class WeekOwner(Model):
    kind: Literal["stop", "restart", "limit", "reduce_risk", "cash"]
    count: int


class BrainWeek(Model):
    weeks_ago: int
    from_ms: Millis = Field(description="poniedziałek 00:00 UTC")
    to_ms: Millis
    finished: bool
    since_ms: Millis = Field(description="początek pracy mózgu, gdy zaczął w środku tygodnia")
    until_ms: Millis = Field(description="koniec tygodnia albo chwila odczytu")
    worked: int = Field(description="minuty z decyzją")
    expected: int = Field(description="wszystkie minuty okresu")
    outages: list[WeekSpan] = Field(description="przerwy dłuższe niż 5 minut")
    unreadable: int = Field(description="wpisy, których nie da się odczytać")
    found: int
    accepted: int
    refused: int
    late: int = Field(description="okazje zauważone dopiero po czasie, np. po przerwie w pracy")
    reasons: list[WeekReason]
    equity: WeekEquity | None
    note: str
    result: DeskResult | None = Field(
        description="transakcje zakończone w tym tygodniu; puste = wyniku nie da się odczytać"
    )
    strategies: list[WeekStrategy]
    best: WeekTrade | None
    worst: WeekTrade | None
    heard: int = Field(description="okazje, które zespół agentów zdążył ocenić")
    agents: list[WeekAgent]
    owner: list[WeekOwner]
    summary: list[str]


class BrainRequestInput(Model):
    kind: RequestKind


class BrainRequestSaved(Model):
    saved: Literal[True] = True


class DeskSource(Protocol):
    def read(self) -> dict[str, Any]: ...
    def ask(self, kind: RequestKind, who: UUID) -> None: ...
    def decisions(
        self, from_ms: int, to_ms: int, show: Show, symbol: str | None, before: int | None
    ) -> dict[str, Any]: ...
    def decision(self, seq: int) -> dict[str, Any] | None: ...
    def week(self, back: int) -> dict[str, Any]: ...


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


def _entry(entry: dict[str, Any]) -> DeskEntry:
    try:
        return DeskEntry.model_validate(entry)
    except ValidationError:  # np. nazwa z innej wersji silnika: jeden wiersz, a nie cały dzień
        return DeskEntry.model_validate(unreadable(entry["seq"], entry["at_ms"]))


@router.get(
    "/decisions",
    summary="Dziennik decyzji Mózgu AI (administrator)",
    description="Wpisy z okresu do 25 h, od najnowszych. Minuty bez okazji z tym samym powodem są "
    "jednym wierszem.",
    operation_id="adminBrainDecisions",
    responses=responses(400, 401, 403, 422, 429, 503),
)
def decisions(  # noqa: PLR0913, PLR0917
    _admin: Admin,
    source: Source,
    from_ms: Annotated[int, Query(ge=0, le=MAX_MS)],
    to_ms: Annotated[int, Query(ge=0, le=MAX_MS)],
    show: Show = "chances",
    symbol: Annotated[str | None, Query(pattern=r"^[A-Z0-9]{1,15}-USDT$")] = None,
    before: Annotated[int | None, Query(ge=1, le=2**53)] = None,
) -> BrainDecisions:
    if not 0 < to_ms - from_ms <= MAX_SPAN_MS:
        raise HTTPException(400, "Dziennik pokazuje najwyżej jedną dobę naraz.")
    try:
        found = source.decisions(from_ms, to_ms, show, symbol, before)
        return BrainDecisions(entries=[_entry(e) for e in found["entries"]], next=found["next"])
    except SearchBusyError as exc:
        raise HTTPException(503, BUSY) from exc
    except Exception as exc:
        log.warning("dziennik mózgu: odczyt nieudany (%s)", type(exc).__name__)
        raise HTTPException(503, UNAVAILABLE) from exc


@router.get(
    "/decisions/{seq}",
    summary="Jedna decyzja Mózgu AI policzona od nowa (administrator)",
    description="Dane wejściowe, karty i wynik odtworzenia z zapisanego wejścia. Nic nie zapisuje.",
    operation_id="adminBrainDecision",
    responses=responses(401, 403, 404, 422, 429, 503),
)
def decision(
    _admin: Admin, source: Source, seq: Annotated[int, Path(ge=1, le=2**53)]
) -> BrainDecision:
    try:
        found = source.decision(seq)
        got = None if found is None else BrainDecision.model_validate(found)
    except SearchBusyError as exc:
        raise HTTPException(503, BUSY) from exc
    except (UnreadableEntryError, ValidationError) as exc:
        raise HTTPException(422, "Tego wpisu nie da się odczytać w tej wersji aplikacji.") from exc
    except Exception as exc:
        log.warning("dziennik mózgu: wpis nieodczytany (%s)", type(exc).__name__)
        raise HTTPException(503, UNAVAILABLE) from exc
    if got is None:
        raise HTTPException(404, "Nie ma decyzji z tym numerem.")
    return got


@router.get(
    "/week",
    summary="Raport tygodnia Mózgu AI (administrator)",
    description="Praca, okazje i powody odmów, wynik wirtualnych transakcji i głosy agentów z "
    "jednego tygodnia (od poniedziałku, UTC). Liczby z dziennika, bez modelu językowego.",
    operation_id="adminBrainWeek",
    responses=responses(401, 403, 422, 429, 503),
)
def week(
    _admin: Admin,
    source: Source,
    back: Annotated[int, Query(ge=0, le=MAX_BACK, description="0 = ten tydzień")] = 0,
) -> BrainWeek:
    try:
        return BrainWeek.model_validate(source.week(back))
    except SearchBusyError as exc:
        raise HTTPException(503, BUSY) from exc
    except Exception as exc:
        log.warning("raport mózgu: odczyt nieudany (%s)", type(exc).__name__)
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
