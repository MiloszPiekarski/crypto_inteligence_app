"""Router konta: profil, obserwowane aktywa, zapisane strategie i usunięcie konta (G6p2).

Każdy endpoint wymaga tokena (`auth.current_user`); identyfikator użytkownika pochodzi tylko
z tokena. Strategia po identyfikatorze przechodzi przez `auth.require_owner` (cudza albo
nieistniejąca: 404). Odpowiedzi mają `Cache-Control: no-store` (dane jednej osoby; cache
odpowiedzi API obejmuje tylko dane rynkowe).

Usunięcie konta (`DELETE /v1/me`) kasuje wiersz `"user"`, a z nim kaskadowo sesje, konta
OAuth, profil, obserwowane, strategie i backtesty. Wymaga sesji utworzonej najwyżej
`FRESH_SESSION` temu (claim `sat`; jak `freshAge` Better Auth): skradziony token ze starej
sesji nie usunie konta. Liczniki limitów w Valkey **nie** są kasowane (recenzja B,
ustalenie 3: kasowanie pozwalało obejść limit per użytkownik pętlą „limit → usuń konto”
z tym samym tokenem); to skróty identyfikatora (pseudonimy, nie dane wprost), które wygasają
same z oknem limitu. Dane bota (`bot.*`, produkt) nie mają kaskady: konto z historią bota
dostaje 409 z opisem, dane zostają bez zmian.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError

from goatcash.http_api.auth import CurrentUser, limited, require_owner
from goatcash.http_api.errors import responses
from goatcash.http_api.schemas import (
    Me,
    SavedStrategy,
    SavedStrategyInput,
    SavedStrategyList,
    Watchlist,
)
from goatcash.users.api import (
    MAX_STRATEGIES,
    MAX_WATCHLIST,
    AccountDeletionBlockedError,
    AccountStore,
    StoredStrategy,
    TooManyError,
    UnknownAssetError,
    UnknownUserError,
)

log = logging.getLogger("goatcash.api.account")
FRESH_SESSION_S = 24 * 3600
NOT_CONFIGURED = "Dane kont nie są skonfigurowane."
GONE = "Konto nie istnieje (usunięte); zaloguj się ponownie."
# Zapisy konta z limitem per użytkownik i IP (recenzja B, ustalenie 8; `auth.LIMITS`).
WRITE_LIMIT = [Depends(limited("account", login=True))]
DELETION_BLOCKED = (
    "Konta z historią bota nie da się jeszcze usunąć automatycznie (moduł bota jest poza "
    "zakresem tej wersji); dane konta zostały bez zmian."
)
STALE_SESSION = "Usunięcie konta wymaga świeżej sesji: wyloguj się i zaloguj ponownie."
router = APIRouter(prefix="/me", tags=["account"])
AUTH = responses(401, 503)


def store(request: Request, response: Response) -> AccountStore:
    response.headers["Cache-Control"] = "no-store"
    found: AccountStore | None = getattr(request.app.state, "accounts", None)
    if found is None:
        raise HTTPException(503, NOT_CONFIGURED)
    return found


Store = Annotated[AccountStore, Depends(store)]


def owned_strategy(strategy_id: UUID, user: CurrentUser, accounts: Store) -> StoredStrategy:
    return require_owner(accounts.strategy(strategy_id), user)


Owned = Annotated[StoredStrategy, Depends(owned_strategy)]


def _out(s: StoredStrategy) -> SavedStrategy:
    data: dict[str, Any] = {"id": s.public_id, "name": s.name, "created_at": s.created_at}
    return SavedStrategy.model_validate({**s.definition, **data})


def _definition(body: SavedStrategyInput) -> dict[str, Any]:
    return body.model_dump(mode="json", include={"strategy", "costs"})


@router.get("", summary="Konto zalogowanego użytkownika", operation_id="getMe", responses=AUTH)
def me(user: CurrentUser, accounts: Store) -> Me:
    """Profil zalogowanego użytkownika (rola i data założenia; bez e-maila i nazwy). Pierwsze
    zapytanie po zalogowaniu zakłada profil."""
    try:
        profile = accounts.profile(user.user_id)
    except UnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    return Me.model_validate({"role": profile.role, "created_at": profile.created_at})


@router.delete(
    "",
    summary="Usunięcie konta i wszystkich danych użytkownika",
    operation_id="deleteMe",
    status_code=204,
    responses=responses(401, 403, 409, 429, 503),
    # limit jak inne zapisy konta (audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 22)
    dependencies=WRITE_LIMIT,
)
def delete_me(request: Request, user: CurrentUser, accounts: Store) -> Response:
    """Usuwa konto zalogowanego użytkownika razem z sesjami, kontami logowania, obserwowanymi
    i zapisanymi strategiami. Wymaga świeżej sesji (zalogowanie najwyżej dobę temu, inaczej
    403); konto z historią bota nie jest usuwane (409)."""
    sat = user.session_at
    if sat is None or request.app.state.clock().timestamp() - sat > FRESH_SESSION_S:
        raise HTTPException(403, STALE_SESSION)
    try:
        deleted = accounts.delete_account(user.user_id)
    except AccountDeletionBlockedError as exc:
        raise HTTPException(409, DELETION_BLOCKED) from exc
    if not deleted:
        raise HTTPException(401, GONE)
    log.info("konto usunięte")
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/watchlist", summary="Obserwowane aktywa", operation_id="getWatchlist", responses=AUTH)
def get_watchlist(user: CurrentUser, accounts: Store) -> Watchlist:
    """Lista obserwowanych aktywów zalogowanego użytkownika (identyfikatory publiczne)."""
    return Watchlist(assets=accounts.watchlist(user.user_id))


@router.put(
    "/watchlist",
    summary=f"Zastąpienie listy obserwowanych aktywów (najwyżej {MAX_WATCHLIST})",
    operation_id="putWatchlist",
    responses=responses(400, 401, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def put_watchlist(body: Watchlist, user: CurrentUser, accounts: Store) -> Watchlist:
    """Zastępuje całą listę obserwowanych aktywów; nieznane aktywo daje 422 i nic nie
    zmienia."""
    try:
        return Watchlist(assets=accounts.set_watchlist(user.user_id, body.assets))
    except UnknownAssetError as exc:
        raise HTTPException(422, f"assets: nieznane aktywo {exc.asset_id}") from exc
    except UnknownUserError as exc:
        raise HTTPException(401, GONE) from exc


@router.get(
    "/strategies",
    summary="Zapisane strategie",
    operation_id="listStrategies",
    responses=AUTH,
)
def list_strategies(user: CurrentUser, accounts: Store) -> SavedStrategyList:
    """Strategie zapisane przez zalogowanego użytkownika (definicja w formacie backtestu E11)."""
    items: list[SavedStrategy] = []
    for s in accounts.strategies(user.user_id):
        try:
            items.append(_out(s))
        except ValidationError:  # zapis starszą wersją schematu: pomijamy, nie 500
            log.warning("strategia z nieaktualną definicją pominięta")
    return SavedStrategyList(items=items)


@router.post(
    "/strategies",
    summary=f"Zapisanie strategii (najwyżej {MAX_STRATEGIES} na konto)",
    operation_id="createStrategy",
    status_code=201,
    responses=responses(400, 401, 409, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def create_strategy(
    body: SavedStrategyInput, user: CurrentUser, accounts: Store, response: Response
) -> SavedStrategy:
    """Zapisuje strategię po walidacji jak zapytanie backtestu (te same reguły); nagłówek
    `Location` wskazuje zapisany zasób."""
    try:
        s = accounts.create_strategy(user.user_id, body.name, _definition(body))
    except TooManyError as exc:
        raise HTTPException(409, f"Najwyżej {MAX_STRATEGIES} zapisanych strategii.") from exc
    except UnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    response.headers["Location"] = f"/v1/me/strategies/{s.public_id}"
    return _out(s)


@router.get(
    "/strategies/{strategy_id}",
    summary="Zapisana strategia",
    operation_id="getStrategy",
    responses=responses(401, 404, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def get_strategy(strategy: Owned) -> SavedStrategy:
    """Jedna zapisana strategia; strategia innego użytkownika daje 404, jak nieistniejąca."""
    return _out(strategy)


@router.put(
    "/strategies/{strategy_id}",
    summary="Zmiana zapisanej strategii",
    operation_id="putStrategy",
    responses=responses(400, 401, 404, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def put_strategy(
    body: SavedStrategyInput, strategy: Owned, user: CurrentUser, accounts: Store
) -> SavedStrategy:
    """Zmienia nazwę i definicję zapisanej strategii (walidacja jak przy zapisie)."""
    s = accounts.update_strategy(user.user_id, strategy.public_id, body.name, _definition(body))
    if s is None:  # usunięta równolegle
        raise HTTPException(404)
    return _out(s)


@router.delete(
    "/strategies/{strategy_id}",
    summary="Usunięcie zapisanej strategii",
    operation_id="deleteStrategy",
    status_code=204,
    responses=responses(401, 404, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def delete_strategy(strategy: Owned, user: CurrentUser, accounts: Store) -> Response:
    """Usuwa zapisaną strategię użytkownika."""
    accounts.delete_strategy(user.user_id, strategy.public_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
