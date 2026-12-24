"""Router alertów użytkowników `/v1/alerts` (roadmapa E13, rozmowa 08 ścieżki produktu).

Reguły, kanały powiadomień, kod powiązania Telegrama, ustawienia (ciche godziny, limit,
podsumowanie) i skrzynka w aplikacji. Każdy endpoint poza wypisaniem wymaga tokena
(`auth.current_user`); identyfikator użytkownika pochodzi tylko z tokena. Reguła i kanał po
identyfikatorze przechodzą przez `auth.require_owner` (cudze albo nieistniejące: 404, 0 IDOR).
Odpowiedzi mają `Cache-Control: no-store`. Zapisy mają limit akcji `account` (jak zapisy
konta; decyzja asystenta, zgoda ogólna właściciela 16.12.2026: alerty to ustawienia konta, bez
nowej akcji w `users`).

Wypisanie z e-maili (`/v1/alerts/unsubscribe?token=`, RFC 8058) działa bez logowania: token
to podpis HMAC identyfikatora kanału sekretem `GOATCASH_ALERTS_UNSUBSCRIBE_SECRET` (brak
sekretu: 503). `GET` tylko sprawdza token (skanery linków w poczcie otwierają adresy, więc
`GET` niczego nie zmienia), `POST` (one-click z nagłówka `List-Unsubscribe-Post`) wyłącza
kanał e-mail z powodem „wypisany”.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from goatcash.alerts.api import (
    MAX_ACTIVE_LINK_CODES,
    MAX_CHANNELS_PER_USER,
    MAX_INBOX_PAGE,
    MAX_RULES_PER_USER,
    UNSUBSCRIBE_MIN_SECRET,
    UNSUBSCRIBE_SECRET_ENV,
    AlertSettings,
    AlertsTooManyError,
    AlertsUnknownAssetError,
    AlertsUnknownUserError,
    AlertUserStore,
    BadTokenError,
    Condition,
    InboxItem,
    PostgresAlertUserStore,
    RuleChanges,
    RuleError,
    StoredChannel,
    StoredRule,
    describe,
    link_code_hash,
    mask_address,
    needs_asset,
    new_link_code,
    parse_condition,
    push_endpoint_ok,
    vapid_public_key,
    verify_unsubscribe_token,
)
from goatcash.http_api.alerts_schemas import (
    BIGINT_MAX,
    AlertRule,
    AlertRuleList,
    AlertSettingsBody,
    ChannelInput,
    Inbox,
    InboxEntry,
    InboxReadInput,
    InboxReadResult,
    NotificationChannel,
    NotificationChannelList,
    PushKey,
    RuleInput,
    RulePatch,
    TelegramLinkCode,
    UnsubscribeResult,
)
from goatcash.http_api.auth import CurrentUser, apply_limit, limited, require_owner
from goatcash.http_api.errors import responses
from goatcash.users.api import Decision

log = logging.getLogger("goatcash.api.alerts")
NOT_CONFIGURED = "Alerty nie są skonfigurowane."
GONE = "Konto nie istnieje (usunięte); zaloguj się ponownie."
BEFORE_DOC = "`next_before` z poprzedniej strony"
UNSUBSCRIBE_OFF = "Wypisanie z powiadomień jest chwilowo niedostępne."
BAD_TOKEN = "Niepoprawny link wypisania."  # noqa: S105 (komunikat, nie sekret)
FORGED_TOKEN = "Link wypisania jest nieważny."  # noqa: S105 (komunikat, nie sekret)
BOT_ENV = "GOATCASH_TELEGRAM_BOT_USERNAME"
VAPID_ENV = "GOATCASH_VAPID_PRIVATE_KEY"  # ten sam klucz co nadawca Web Push w workerze
PUSH_OFF = "Powiadomienia Web Push nie są skonfigurowane."
WRITE_LIMIT = [Depends(limited("account", login=True))]
router = APIRouter(prefix="/alerts", tags=["alerts"])
AUTH = responses(401, 403, 503)


def store(request: Request, response: Response) -> AlertUserStore:
    response.headers["Cache-Control"] = "no-store"
    found: AlertUserStore | None = getattr(request.app.state, "alert_users", None)
    if found is None:
        raise HTTPException(503, NOT_CONFIGURED)
    return found


Store = Annotated[AlertUserStore, Depends(store)]


def alert_users_from_env() -> AlertUserStore | None:
    """Magazyn alertów kontem `goatcash_users` (ten sam adres i hasło co magazyn kont)."""
    url = os.environ.get("GOATCASH_USERS_DATABASE_URL")
    if not url:
        return None
    return PostgresAlertUserStore.from_url(url, os.environ.get("GOATCASH_USERS_DATABASE_PASSWORD"))


def _now(request: Request) -> datetime:
    return request.app.state.clock()


# --- reguły ---------------------------------------------------------------------------------


def owned_rule(rule_id: UUID, user: CurrentUser, alerts: Store) -> StoredRule:
    return require_owner(alerts.rule(rule_id), user)


OwnedRule = Annotated[StoredRule, Depends(owned_rule)]


def _rule(r: StoredRule) -> AlertRule:
    return AlertRule(
        id=r.public_id,
        asset=r.asset,
        condition=r.condition.as_json(),
        cooldown_s=r.cooldown_s,
        active=r.active,
        description=describe(r.condition, r.asset),
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


def _condition(raw: dict[str, Any], asset: str | None) -> Condition:
    try:
        cond = parse_condition(raw)
    except RuleError as exc:
        raise HTTPException(422, f"condition: {exc}") from exc
    if asset is None and needs_asset(cond):
        raise HTTPException(422, "asset: wymagany symbol aktywa (bez aktywa tylko reguła news)")
    return cond


@router.get("/rules", summary="Reguły alertów", operation_id="listAlertRules", responses=AUTH)
def list_rules(user: CurrentUser, alerts: Store) -> AlertRuleList:
    """Reguły alertów zalogowanego użytkownika."""
    return AlertRuleList(items=[_rule(r) for r in alerts.rules(user.user_id)])


@router.post(
    "/rules",
    summary=f"Nowa reguła alertu (najwyżej {MAX_RULES_PER_USER} na konto)",
    operation_id="createAlertRule",
    status_code=201,
    responses=responses(400, 401, 403, 409, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def create_rule(body: RuleInput, user: CurrentUser, alerts: Store, response: Response) -> AlertRule:
    """Zapisuje regułę po walidacji warunku (typy: cena, poziom, reżim, odwrócenie oceny,
    Indeks Gotowości, niezgoda agentów, anomalia, news, depeg); `Location` wskazuje regułę."""
    cond = _condition(body.condition, body.asset)
    try:
        r = alerts.create_rule(user.user_id, body.asset, cond, body.cooldown_s, body.active)
    except AlertsUnknownAssetError as exc:
        raise HTTPException(422, f"asset: nieznane aktywo {body.asset}") from exc
    except AlertsTooManyError as exc:
        raise HTTPException(409, f"Najwyżej {MAX_RULES_PER_USER} reguł alertów.") from exc
    except AlertsUnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    response.headers["Location"] = f"/v1/alerts/rules/{r.public_id}"
    return _rule(r)


@router.patch(
    "/rules/{rule_id}",
    summary="Zmiana reguły alertu (aktywna, warunek, wyciszenie)",
    operation_id="patchAlertRule",
    responses=responses(400, 401, 403, 404, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def patch_rule(body: RulePatch, rule: OwnedRule, user: CurrentUser, alerts: Store) -> AlertRule:
    """Zmienia podane pola reguły; zmiana warunku zeruje jej stan (histereza, ostatni reżim)."""
    cond = None if body.condition is None else _condition(body.condition, rule.asset)
    changes = RuleChanges(active=body.active, condition=cond, cooldown_s=body.cooldown_s)
    r = alerts.update_rule(user.user_id, rule.public_id, changes)
    if r is None:  # usunięta równolegle
        raise HTTPException(404)
    return _rule(r)


@router.delete(
    "/rules/{rule_id}",
    summary="Usunięcie reguły alertu",
    operation_id="deleteAlertRule",
    status_code=204,
    responses=responses(401, 403, 404, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def delete_rule(rule: OwnedRule, user: CurrentUser, alerts: Store) -> Response:
    """Usuwa regułę razem z jej stanem i zdarzeniami."""
    alerts.delete_rule(user.user_id, rule.public_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


# --- kanały ---------------------------------------------------------------------------------


def owned_channel(channel_id: UUID, user: CurrentUser, alerts: Store) -> StoredChannel:
    return require_owner(alerts.channel(channel_id), user)


OwnedChannel = Annotated[StoredChannel, Depends(owned_channel)]


def _channel(c: StoredChannel) -> NotificationChannel:
    return NotificationChannel.model_validate(
        {
            "id": c.public_id,
            "kind": c.kind,
            "address": mask_address(c.kind, c.address),
            "verified": c.verified,
            "disabled": c.disabled_at is not None,
            "disabled_reason": c.disabled_reason,
            "language": c.language,
            "created_at": c.created_at,
        }
    )


TOO_MANY_CHANNELS = f"Najwyżej {MAX_CHANNELS_PER_USER} kanałów powiadomień."


@router.get(
    "/channels",
    summary="Kanały powiadomień",
    operation_id="listAlertChannels",
    responses=AUTH,
)
def list_channels(user: CurrentUser, alerts: Store) -> NotificationChannelList:
    """Kanały użytkownika (adresy zamaskowane), z informacją o wyłączeniu i jego powodzie."""
    return NotificationChannelList(items=[_channel(c) for c in alerts.channels(user.user_id)])


@router.post(
    "/channels",
    summary="Nowy kanał powiadomień: e-mail konta albo Web Push",
    operation_id="createAlertChannel",
    status_code=201,
    responses=responses(400, 401, 403, 409, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def create_channel(body: ChannelInput, user: CurrentUser, alerts: Store) -> NotificationChannel:
    """E-mail: adres konta (nie z zapytania), zweryfikowany tylko wtedy, gdy adres konta jest
    potwierdzony. Web Push: adres subskrypcji tylko HTTPS do znanej usługi push (inaczej 422).
    Ponowne dodanie tego samego adresu nie tworzy drugiego kanału (zmienia tylko język)."""
    try:
        if body.endpoint is None:
            return _channel(alerts.add_email_channel(user.user_id, body.language))
        if not push_endpoint_ok(body.endpoint):
            raise HTTPException(422, "endpoint: adres spoza znanych usług push (tylko HTTPS)")
        return _channel(alerts.add_web_push_channel(user.user_id, body.endpoint, body.language))
    except AlertsTooManyError as exc:
        raise HTTPException(409, TOO_MANY_CHANNELS) from exc
    except AlertsUnknownUserError as exc:
        raise HTTPException(401, GONE) from exc


@router.post(
    "/channels/{channel_id}/enable",
    summary="Ponowne włączenie wyłączonego kanału",
    operation_id="enableAlertChannel",
    responses=responses(401, 403, 404, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def enable_channel(channel: OwnedChannel, user: CurrentUser, alerts: Store) -> NotificationChannel:
    """Zeruje wyłączenie, jego powód i licznik kolejnych błędów kanału."""
    c = alerts.enable_channel(user.user_id, channel.public_id)
    if c is None:
        raise HTTPException(404)
    return _channel(c)


@router.delete(
    "/channels/{channel_id}",
    summary="Usunięcie kanału powiadomień",
    operation_id="deleteAlertChannel",
    status_code=204,
    responses=responses(401, 403, 404, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def delete_channel(channel: OwnedChannel, user: CurrentUser, alerts: Store) -> Response:
    """Usuwa kanał razem z oczekującymi wysyłkami."""
    alerts.delete_channel(user.user_id, channel.public_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post(
    "/telegram/link-code",
    summary="Jednorazowy kod powiązania czatu Telegrama (10 min)",
    operation_id="createTelegramLinkCode",
    status_code=201,
    responses=responses(401, 403, 409, 413, 429, 503),
    dependencies=WRITE_LIMIT,
)
def telegram_link_code(request: Request, user: CurrentUser, alerts: Store) -> TelegramLinkCode:
    """Kod do komendy `/start <kod>` w bocie GoatCash (w bazie tylko jego skrót); najwyżej
    5 aktywnych kodów naraz."""
    code = new_link_code()
    try:
        expires = alerts.add_link_code(user.user_id, link_code_hash(code), _now(request))
    except AlertsTooManyError as exc:
        detail = f"Najwyżej {MAX_ACTIVE_LINK_CODES} aktywnych kodów; użyj jednego z nich."
        raise HTTPException(409, detail) from exc
    except AlertsUnknownUserError as exc:
        raise HTTPException(401, GONE) from exc
    bot = os.environ.get(BOT_ENV, "").strip().lstrip("@")
    ok_bot = bot.replace("_", "").isalnum() and bot.isascii()
    link = f"https://t.me/{bot}?start={code}" if bot and ok_bot else None
    return TelegramLinkCode(code=code, expires_at=expires, link=link)


@router.get(
    "/push-key",
    summary="Klucz publiczny VAPID do subskrypcji Web Push",
    operation_id="getAlertPushKey",
    responses=AUTH,
)
def push_key(request: Request, _user: CurrentUser, _alerts: Store) -> PushKey:
    """`applicationServerKey` dla `PushManager.subscribe` w przeglądarce: klucz publiczny
    wyliczony z `GOATCASH_VAPID_PRIVATE_KEY` (ten sam, którym worker podpisuje wysyłki), więc
    pary nie da się rozjechać. Bez klucza (albo z kluczem innym niż EC P-256): 503."""
    pem: str | None = getattr(request.app.state, "vapid_private_key", None)
    if pem is None:
        pem = os.environ.get(VAPID_ENV, "")
    pem = pem.strip()
    if not pem:
        raise HTTPException(503, PUSH_OFF)
    try:
        key = vapid_public_key(pem)
    except (ValueError, TypeError) as exc:
        log.warning("klucz VAPID niepoprawny; Web Push wyłączony")
        raise HTTPException(503, PUSH_OFF) from exc
    return PushKey(key=key)


# --- ustawienia -----------------------------------------------------------------------------


def _settings(s: AlertSettings) -> AlertSettingsBody:
    return AlertSettingsBody(
        timezone=s.timezone,
        quiet_from=s.quiet_from,
        quiet_to=s.quiet_to,
        hourly_limit=s.hourly_limit,
        digest=s.digest,
        digest_hour=s.digest_hour,
    )


@router.get(
    "/settings",
    summary="Ustawienia powiadomień",
    operation_id="getAlertSettings",
    responses=AUTH,
)
def get_settings(user: CurrentUser, alerts: Store) -> AlertSettingsBody:
    """Ciche godziny, limit na godzinę i podsumowanie dzienne (domyślne, gdy brak zapisu)."""
    return _settings(alerts.settings(user.user_id))


@router.put(
    "/settings",
    summary="Zapis ustawień powiadomień",
    operation_id="putAlertSettings",
    responses=responses(400, 401, 403, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def put_settings(body: AlertSettingsBody, user: CurrentUser, alerts: Store) -> AlertSettingsBody:
    """Zastępuje ustawienia powiadomień użytkownika."""
    s = AlertSettings(
        body.timezone,
        body.quiet_from,
        body.quiet_to,
        body.hourly_limit,
        body.digest,
        body.digest_hour,
    )
    try:
        return _settings(alerts.put_settings(user.user_id, s))
    except AlertsUnknownUserError as exc:
        raise HTTPException(401, GONE) from exc


# --- skrzynka -------------------------------------------------------------------------------


def _entry(i: InboxItem) -> InboxEntry:
    return InboxEntry(
        id=i.event_id,
        kind=i.kind,
        triggered_at=i.triggered_at,
        read_at=i.read_at,
        title=i.message.title,
        body=i.message.body,
        link=i.message.link,
    )


@router.get(
    "/inbox",
    summary="Skrzynka alertów w aplikacji",
    operation_id="getAlertInbox",
    responses=responses(401, 403, 422, 503),
)
def inbox(
    user: CurrentUser,
    alerts: Store,
    limit: Annotated[int, Query(ge=1, le=MAX_INBOX_PAGE)] = 50,
    before: Annotated[int | None, Query(ge=1, le=BIGINT_MAX, description=BEFORE_DOC)] = None,
) -> Inbox:
    """Alerty użytkownika od najnowszego, treść w języku profilu."""
    items = alerts.inbox(user.user_id, before, limit)
    nxt = items[-1].event_id if len(items) == limit else None
    return Inbox(items=[_entry(i) for i in items], next_before=nxt)


@router.post(
    "/inbox/read",
    summary="Oznaczenie alertów jako przeczytane",
    operation_id="markAlertsRead",
    responses=responses(400, 401, 403, 413, 422, 429, 503),
    dependencies=WRITE_LIMIT,
)
def mark_read(
    request: Request, body: InboxReadInput, user: CurrentUser, alerts: Store
) -> InboxReadResult:
    """Oznacza podane alerty (albo wszystkie) jako przeczytane; cudze identyfikatory nic nie
    zmieniają."""
    n = alerts.mark_read(user.user_id, None if body.all else body.ids, _now(request))
    return InboxReadResult(updated=n)


# --- wypisanie (bez logowania) --------------------------------------------------------------


def unsubscribe_limit(request: Request, response: Response) -> Decision | None:
    """Limit per IP (bez użytkownika: wypisanie działa bez logowania, nagłówek Authorization
    jest ignorowany)."""
    return apply_limit(request, response, "account", None)


def unsubscribe_secret(request: Request) -> str:
    secret: str | None = getattr(request.app.state, "alerts_unsubscribe_secret", None)
    if secret is None:
        secret = os.environ.get(UNSUBSCRIBE_SECRET_ENV, "").strip()
    if len(secret) < UNSUBSCRIBE_MIN_SECRET:
        raise HTTPException(503, UNSUBSCRIBE_OFF, headers={"Retry-After": "300"})
    return secret


TokenQuery = Annotated[
    str, Query(min_length=1, max_length=200, description="token z linku wypisania w e-mailu")
]


def _verified_channel(token: str, request: Request, alerts: AlertUserStore) -> UUID:
    secret = unsubscribe_secret(request)
    try:
        public_id = verify_unsubscribe_token(secret, token)
    except BadTokenError as exc:
        raise HTTPException(400, BAD_TOKEN) from exc
    if public_id is None:
        raise HTTPException(403, FORGED_TOKEN)
    found = alerts.channel(public_id)
    if found is None or found.kind != "email":
        raise HTTPException(404)
    return public_id


UNSUBSCRIBE_RESPONSES = responses(400, 403, 404, 413, 422, 429, 503)


@router.get(
    "/unsubscribe",
    summary="Sprawdzenie linku wypisania z e-maili (bez zmian)",
    operation_id="checkUnsubscribe",
    responses=UNSUBSCRIBE_RESPONSES,
)
def check_unsubscribe(request: Request, token: TokenQuery, alerts: Store) -> UnsubscribeResult:
    """Sprawdza token i mówi, czy kanał jest już wypisany; niczego nie zmienia (skanery linków
    w poczcie otwierają adresy z e-maili)."""
    public_id = _verified_channel(token, request, alerts)
    c = alerts.channel(public_id)
    return UnsubscribeResult(unsubscribed=c is not None and c.disabled_at is not None)


@router.post(
    "/unsubscribe",
    summary="Wypisanie z alertów e-mail jednym kliknięciem (RFC 8058)",
    operation_id="unsubscribe",
    responses=UNSUBSCRIBE_RESPONSES,
    dependencies=[Depends(unsubscribe_limit)],
)
def unsubscribe(request: Request, token: TokenQuery, alerts: Store) -> UnsubscribeResult:
    """Wyłącza kanał e-mail wskazany tokenem (powód „wypisany”); ponowne włączenie tylko
    z konta (`POST /v1/alerts/channels/{id}/enable`)."""
    public_id = _verified_channel(token, request, alerts)
    if not alerts.unsubscribe(public_id, _now(request)):
        raise HTTPException(404)
    log.info("kanał e-mail wypisany linkiem")
    return UnsubscribeResult(unsubscribed=True)
