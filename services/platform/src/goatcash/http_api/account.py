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

Pełny E6 (rozmowa 02): edycja profilu (`PATCH /v1/me`), zgody z wersją tekstu
(`/v1/me/consents`) i wpisy dziennika audytu (`audit_log`) dla zmian profilu, zgód
i usunięcia konta (bez treści pól: tylko nazwy zmienionych pól i rodzaj zgody).
"""

from __future__ import annotations

import logging
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError

from goatcash.http_api.account_schemas import (
    ConsentInput,
    ConsentKind,
    ConsentList,
    ConsentState,
    ProfileInput,
)
from goatcash.http_api.auth import BLOCKED, AnyUser, CurrentUser, limited, require_owner
from goatcash.http_api.errors import responses
from goatcash.http_api.schemas import (
    Me,
    SavedStrategy,
    SavedStrategyInput,
    SavedStrategyList,
    Watchlist,
)
from goatcash.users.api import (
    CONSENTS,
    MAX_STRATEGIES,
    MAX_WATCHLIST,
    AccountDeletionBlockedError,
    AccountStore,
    Profile,
    ProfileChanges,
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
# zablokowane konto: usunięcie konta i wycofanie zgody (recenzja 02 B, R2)
ANY_WRITE_LIMIT = [Depends(limited("account", login=True, allow_blocked=True))]
DELETION_BLOCKED = (
    "Konta z historią bota nie da się jeszcze usunąć automatycznie (moduł bota jest poza "
    "zakresem tej wersji); dane konta zostały bez zmian."
)
STALE_SESSION = "Usunięcie konta wymaga świeżej sesji: wyloguj się i zaloguj ponownie."
router = APIRouter(prefix="/me", tags=["account"])
AUTH = responses(401, 403, 503)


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
def me(user: AnyUser, accounts: Store) -> Me:
    """Profil zalogowanego użytkownika (rola, data założenia, nazwa, język, strefa, profil
    ryzyka; bez e-maila). Pierwsze zapytanie po zalogowaniu zakłada profil."""
    try:
        profile = accounts.profile(user.user_id)
    except UnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    return _me(profile)


def _me(profile: Profile) -> Me:
    return Me.model_validate(
        {
            "id": profile.public_id,
            "role": profile.role,
            "created_at": profile.created_at,
            "display_name": profile.display_name,
            "language": profile.language,
            "timezone": profile.timezone,
            "risk_profile": profile.risk_profile,
            "blocked": profile.blocked,
        }
    )


def audit(
    accounts: AccountStore, actor: str, action: str, target: str | None, details: dict[str, Any]
) -> None:
    """Wpis dziennika audytu; błąd zapisu nie cofa wykonanej operacji (log ERROR). Szczegóły
    bez danych osobowych: identyfikatory, nazwy pól, rodzaje zgód, role."""
    try:
        accounts.audit(actor, action, target, details)
    except Exception:
        log.exception("audyt: zapis nieudany (%s)", action)


@router.patch(
    "",
    summary="Zmiana profilu (nazwa, język, strefa czasowa, profil ryzyka)",
    operation_id="patchMe",
    responses=responses(400, 401, 403, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def patch_me(body: ProfileInput, user: CurrentUser, accounts: Store) -> Me:
    """Zmienia tylko podane pola profilu; rola i blokada nie są polami profilu (administrator)."""
    fields = frozenset(body.model_fields_set)
    changes = ProfileChanges(
        fields=fields,
        display_name=body.display_name,
        language=body.language,
        timezone=body.timezone,
        risk_profile=body.risk_profile,
    )
    try:
        profile = accounts.update_profile(user.user_id, changes)
    except UnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    audit(accounts, user.user_id, "profil_zmieniony", user.user_id, {"pola": sorted(fields)})
    return _me(profile)


def _consents(accounts: AccountStore, user_id: str) -> ConsentList:
    found = {c.kind: c for c in accounts.consents(user_id)}
    items: list[ConsentState] = []
    for kind, version in CONSENTS.items():
        c = found.get(kind)
        items.append(
            ConsentState.model_validate(
                {
                    "kind": kind,
                    "version": c.version if c else version,
                    "current_version": version,
                    "granted": bool(c and c.granted),
                    "current": bool(c and c.granted and c.version == version),
                    "at": c.at if c else None,
                }
            )
        )
    return ConsentList(items=items)


@router.get("/consents", summary="Zgody użytkownika", operation_id="getConsents", responses=AUTH)
def get_consents(user: AnyUser, accounts: Store) -> ConsentList:
    """Stan każdej zgody (ostatnia odpowiedź, jej wersja tekstu i bieżąca wersja)."""
    return _consents(accounts, user.user_id)


@router.put(
    "/consents/{kind}",
    summary="Udzielenie albo wycofanie zgody",
    operation_id="putConsent",
    responses=responses(400, 401, 403, 409, 413, 422, 429, 503),
    dependencies=ANY_WRITE_LIMIT,
)
def put_consent(
    kind: ConsentKind, body: ConsentInput, user: AnyUser, accounts: Store
) -> ConsentList:
    """Zapisuje odpowiedź z datą i wersją tekstu (historia zostaje); wersja inna niż bieżąca:
    409 (użytkownik widział nieaktualny tekst). Zablokowane konto może tylko wycofać zgodę."""
    if body.granted and accounts.is_blocked(user.user_id):
        raise HTTPException(403, BLOCKED)
    if body.version != CONSENTS[kind]:
        raise HTTPException(409, f"Tekst zgody zmienił się (wersja {CONSENTS[kind]}); odśwież.")
    try:
        accounts.record_consent(user.user_id, kind, body.granted)
    except UnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    action = "zgoda_udzielona" if body.granted else "zgoda_wycofana"
    audit(accounts, user.user_id, action, user.user_id, {"rodzaj": kind, "wersja": body.version})
    return _consents(accounts, user.user_id)


@router.delete(
    "",
    summary="Usunięcie konta i wszystkich danych użytkownika",
    operation_id="deleteMe",
    status_code=204,
    responses=responses(401, 403, 409, 429, 503),
    # limit jak inne zapisy konta (audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 22)
    dependencies=ANY_WRITE_LIMIT,
)
def delete_me(request: Request, user: AnyUser, accounts: Store) -> Response:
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
    # po usunięciu zostaje sam losowy identyfikator konta, bez e-maila (recenzja 02 B, R6:
    # wpis tylko po udanym usunięciu)
    audit(accounts, user.user_id, "konto_usuniete", user.user_id, {})
    log.info("konto usunięte")
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/watchlist", summary="Obserwowane aktywa", operation_id="getWatchlist", responses=AUTH)
def get_watchlist(user: AnyUser, accounts: Store) -> Watchlist:
    """Lista obserwowanych aktywów zalogowanego użytkownika (identyfikatory publiczne)."""
    return Watchlist(assets=accounts.watchlist(user.user_id))


@router.put(
    "/watchlist",
    summary=f"Zastąpienie listy obserwowanych aktywów (najwyżej {MAX_WATCHLIST})",
    operation_id="putWatchlist",
    responses=responses(400, 401, 403, 413, 422, 429, 503),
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
def list_strategies(user: AnyUser, accounts: Store) -> SavedStrategyList:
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
    responses=responses(400, 401, 403, 409, 413, 422, 429, 503),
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
    responses=responses(401, 403, 404, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def get_strategy(strategy: Owned) -> SavedStrategy:
    """Jedna zapisana strategia; strategia innego użytkownika daje 404, jak nieistniejąca."""
    return _out(strategy)


@router.put(
    "/strategies/{strategy_id}",
    summary="Zmiana zapisanej strategii",
    operation_id="putStrategy",
    responses=responses(400, 401, 403, 404, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def put_strategy(
    body: SavedStrategyInput, strategy: Owned, user: CurrentUser, accounts: Store
) -> SavedStrategy:
    """Zmienia nazwę i definicję zapisanej strategii (walidacja jak przy zapisie). Kończy jej konto
    papierowe: to już inna strategia."""
    s = accounts.update_strategy(user.user_id, strategy.public_id, body.name, _definition(body))
    if s is None:  # usunięta równolegle
        raise HTTPException(404)
    return _out(s)


@router.delete(
    "/strategies/{strategy_id}",
    summary="Usunięcie zapisanej strategii",
    operation_id="deleteStrategy",
    status_code=204,
    responses=responses(401, 403, 404, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def delete_strategy(strategy: Owned, user: CurrentUser, accounts: Store) -> Response:
    """Usuwa zapisaną strategię użytkownika."""
    accounts.delete_strategy(user.user_id, strategy.public_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
