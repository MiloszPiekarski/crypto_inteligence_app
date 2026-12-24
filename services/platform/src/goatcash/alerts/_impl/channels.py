"""Kanały wysyłki alertów (roadmapa E13, zakres 4; inwentaryzacja E13-4).

- **Telegram:** Bot API `sendMessage` tym samym botem co powiadomienia E19c
  (`GOATCASH_TELEGRAM_BOT_TOKEN`), na czat powiązanego użytkownika (chat id z
  `notification_channels`, powiązanie jednorazowym kodem). Czat właściciela z E19c
  (`GOATCASH_TELEGRAM_CHAT_ID`) zostaje kanałem powiadomień o sygnałach i nie jest tu używany.
- **E-mail:** Resend `POST /emails` z nagłówkiem `Idempotency-Key` (klucz dostarczenia; Resend
  pamięta go 24 h, ponowienie po awarii nie wysyła drugi raz), klucz `RESEND_API_KEY`
  i nadawca `GOATCASH_MAIL_FROM` (ta sama sekcja SOPS `mail` co poczta konta).
- **Web Push:** powiadomienie bez treści (decyzja D2, `docs/produkt/stan/08.md`) z nagłówkiem
  VAPID (RFC 8292, JWT ES256 kluczem `GOATCASH_VAPID_PRIVATE_KEY`); service worker pobiera treść
  ze skrzynki w aplikacji. Adres subskrypcji podaje przeglądarka użytkownika, więc wysyłka idzie
  tylko do znanych usług push (`PUSH_HOSTS`, HTTPS, port 443): inaczej konto mogłoby kazać
  serwerowi wysyłać żądania w sieć wewnętrzną (SSRF).

Sekrety (token, klucze) nie trafiają do błędów ani logów: komunikat błędu zawiera tylko kanał
i kod HTTP. Kod 429 i 5xx (u Resend także 409: żądanie z tym samym kluczem jeszcze trwa) to
błąd przejściowy (ponowienie); 404 i 410 subskrypcji push oraz 403 Telegrama (bot zablokowany)
to kanał, którego już nie ma (wyłączenie od razu); inne 4xx to błąd trwały.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from goatcash.alerts._impl.delivery import (
    Channel,
    ChannelKind,
    GoneError,
    Message,
    PermanentError,
    Sender,
    TransientError,
)
from goatcash.alerts._impl.userstore import (
    UNSUBSCRIBE_MIN_SECRET,
    UNSUBSCRIBE_SECRET_ENV,
    unsubscribe_token,
)

log = logging.getLogger(__name__)

TIMEOUT_S = 10
TELEGRAM_TOKEN_ENV = "GOATCASH_TELEGRAM_BOT_TOKEN"  # noqa: S105 (nazwa zmiennej)
RESEND_KEY_ENV = "RESEND_API_KEY"
MAIL_FROM_ENV = "GOATCASH_MAIL_FROM"
VAPID_KEY_ENV = "GOATCASH_VAPID_PRIVATE_KEY"
VAPID_SUBJECT_ENV = "GOATCASH_VAPID_SUBJECT"
UNSUBSCRIBE_URL_ENV = "GOATCASH_ALERTS_UNSUBSCRIBE_URL"
# api.goatcash.app prowadzi do procesu api (Caddyfile), app.goatcash.app do panelu bez /v1
# (recenzja PR 2, W3)
DEFAULT_UNSUBSCRIBE_URL = "https://api.goatcash.app/v1/alerts/unsubscribe"
PANEL_UNSUBSCRIBE_URL = "https://app.goatcash.app/alerty?wypisz="  # widok Alerty (PR 3)
RESEND_URL = "https://api.resend.com/emails"
RETRY_HTTP = frozenset({429, 500, 502, 503, 504})
PUSH_HOSTS = frozenset(
    {
        "fcm.googleapis.com",  # Chrome, Edge (Android), Opera
        "updates.push.services.mozilla.com",  # Firefox
        "web.push.apple.com",  # Safari
    }
)
PUSH_HOST_SUFFIXES = (".notify.windows.com",)  # Edge (Windows, WNS)
PUSH_TTL_S = 3600
VAPID_EXP_S = 12 * 3600
MAX_TELEGRAM = 4000
MAX_ENDPOINT = 1024
MAX_RESPONSE = 65_536

Opener = Callable[..., Any]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Bez przekierowań: odpowiedź 3xx jest błędem trwałym, a nie żądaniem pod inny adres
    (adres subskrypcji push podaje przeglądarka użytkownika; obrona w głąb przed SSRF)."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def default_opener(req: urllib.request.Request, timeout: float) -> Any:
    return _OPENER.open(req, timeout=timeout)


def push_endpoint_ok(endpoint: str) -> bool:
    """Adres subskrypcji: tylko HTTPS do znanej usługi push, bez portu, loginu i fragmentu."""
    try:
        u = urlsplit(endpoint)
        port = u.port
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    if u.scheme != "https" or port not in (None, 443) or u.username or u.password or u.fragment:
        return False
    if len(endpoint) > MAX_ENDPOINT or any(ch.isspace() for ch in endpoint):
        return False
    return host in PUSH_HOSTS or any(
        host.endswith(s) and len(host) > len(s) for s in PUSH_HOST_SUFFIXES
    )


def _post(  # noqa: PLR0913 (nazwa kanału, adres, treść, nagłówki, otwieracz, kody)
    name: str,
    url: str,
    data: bytes,
    headers: Mapping[str, str],
    opener: Opener,
    *,
    gone: frozenset[int] = frozenset(),
    transient: frozenset[int] = RETRY_HTTP,
) -> bytes:
    # https: Telegram i Resend to stałe adresy, adres push sprawdza push_endpoint_ok
    req = urllib.request.Request(url, data=data, headers=dict(headers), method="POST")  # noqa: S310
    try:
        with opener(req, timeout=TIMEOUT_S) as resp:
            return bytes(resp.read(MAX_RESPONSE))
    except urllib.error.HTTPError as exc:
        kind: type[Exception]
        if exc.code in transient:
            kind = TransientError
        elif exc.code in gone:
            kind = GoneError
        else:
            kind = PermanentError
        raise kind(f"{name}: HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TransientError(f"{name}: brak połączenia ({type(exc).__name__})") from None
    except Exception:
        # np. `InvalidURL` albo `ValueError` nagłówka, gdy sekret ma znak sterujący: ich treść
        # zawiera adres z tokenem albo nagłówek z kluczem, więc zostaje tylko nazwa kanału
        # (recenzja PR 1, W1)
        raise PermanentError(f"{name}: błąd żądania") from None


def telegram_channel_sender(token: str, *, opener: Opener | None = None) -> Sender:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    open_ = opener if opener is not None else default_opener

    def send(channel: Channel, message: Message, idempotency_key: str) -> None:
        del idempotency_key  # Bot API nie ma klucza idempotencji (decyzja D1)
        text = f"{message.title}\n{message.body}"[:MAX_TELEGRAM]
        data = json.dumps(
            {"chat_id": channel.address, "text": text, "disable_web_page_preview": True}
        ).encode()
        body = _post(
            "Telegram",
            url,
            data,
            {"Content-Type": "application/json"},
            open_,
            gone=frozenset({403}),  # użytkownik zablokował bota albo usunął czat
        )
        try:
            ok = json.loads(body.decode() or "{}").get("ok")
        except (ValueError, AttributeError):
            ok = False
        if not ok:
            raise PermanentError("Telegram: odpowiedź bez ok")

    return send


def email_sender(
    api_key: str,
    sender: str,
    *,
    opener: Opener | None = None,
    unsubscribe_url: Callable[[Channel], str | None] | None = None,
) -> Sender:
    open_ = opener if opener is not None else default_opener

    def send(channel: Channel, message: Message, idempotency_key: str) -> None:
        payload: dict[str, Any] = {
            "from": sender,
            "to": [channel.address],
            "subject": message.title,
            "text": message.body,
        }
        link = unsubscribe_url(channel) if unsubscribe_url is not None else None
        if link:
            # widoczny link w treści dla klientów poczty bez RFC 8058 (recenzja PR 2, U5):
            # strona panelu z przyciskiem (GET API niczego nie zmienia)
            _, sep, token = link.partition("token=")
            if sep and token:
                payload["text"] = (
                    f"{message.body}\n\nWypisz się z alertów e-mail: {PANEL_UNSUBSCRIBE_URL}{token}"
                )
            payload["headers"] = {
                "List-Unsubscribe": f"<{link}>",
                "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
            }
        _post(
            "Resend",
            RESEND_URL,
            json.dumps(payload).encode(),
            {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Idempotency-Key": idempotency_key[:256],
            },
            open_,
            # 409: żądanie z tym samym kluczem jeszcze trwa (dokumentacja Resend)
            transient=RETRY_HTTP | {409},
        )

    return send


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def load_vapid_key(value: str) -> ec.EllipticCurvePrivateKey:
    """Prywatny klucz VAPID (EC P-256) z PEM albo z jednej linii base64 kodowania DER (PKCS#8
    albo SEC1). Wariant jednolinijkowy jest dla plików `.env` ze stagingu: goatcash-render-env
    odrzuca wartości wielolinijkowe, a PEM ma nowe linie."""
    text = value.strip()
    if text.startswith("-----BEGIN"):
        try:
            key = serialization.load_pem_private_key(text.encode(), password=None)
        except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
            raise ValueError("klucz VAPID: niepoprawny PEM") from exc
    else:
        try:
            der = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("klucz VAPID: ani PEM, ani base64 DER") from exc
        try:
            key = serialization.load_der_private_key(der, password=None)
        except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
            raise ValueError("klucz VAPID: niepoprawny DER") from exc
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != "secp256r1":
        raise ValueError("klucz VAPID: wymagany klucz EC P-256")
    return key


def vapid_public_key(private_pem: str) -> str:
    """Klucz publiczny VAPID (punkt nieskompresowany P-256, base64url) do `applicationServerKey`
    w przeglądarce; wyliczony z prywatnego, więc pary nie da się rozjechać. Klucz prywatny jako
    PEM albo base64 DER (`load_vapid_key`)."""
    key = load_vapid_key(private_pem)
    raw = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return _b64url(raw)


def web_push_sender(
    private_pem: str,
    subject: str,
    *,
    opener: Opener | None = None,
    now_s: Callable[[], float] = time.time,
) -> Sender:
    public = vapid_public_key(private_pem)
    key = load_vapid_key(private_pem)
    open_ = opener if opener is not None else default_opener

    def send(channel: Channel, message: Message, idempotency_key: str) -> None:
        del message, idempotency_key  # push bez treści (D2), bez klucza idempotencji (D1)
        if not push_endpoint_ok(channel.address):
            raise GoneError("Web Push: adres subskrypcji spoza znanych usług push")
        u = urlsplit(channel.address)
        token = jwt.encode(
            {"aud": f"https://{u.hostname}", "exp": int(now_s()) + VAPID_EXP_S, "sub": subject},
            key,  # type: ignore[arg-type]
            algorithm="ES256",
        )
        _post(
            "Web Push",
            channel.address,
            b"",
            {
                "Authorization": f"vapid t={token}, k={public}",
                "TTL": str(PUSH_TTL_S),
                "Urgency": "high",
                "Content-Length": "0",
            },
            open_,
            gone=frozenset({404, 410}),
        )

    return send


def _secret(raw: str) -> str:
    """Sekret ze środowiska bez białych znaków na brzegach; ze znakiem sterującym w środku
    odrzucony (pusty), bo trafiłby do adresu albo nagłówka (recenzja PR 1, W1)."""
    v = raw.strip()
    return "" if any(not ch.isprintable() for ch in v) else v


def unsubscribe_links(env: Mapping[str, str]) -> Callable[[Channel], str | None] | None:
    """Link wypisania jednym kliknięciem (RFC 8058) w e-mailu: token HMAC z sekretu
    `GOATCASH_ALERTS_UNSUBSCRIBE_SECRET` (ten sam co w API) nad identyfikatorem kanału; bez
    sekretu (albo krótszego niż minimum) e-mail wychodzi bez nagłówka wypisania."""
    secret = _secret(env.get(UNSUBSCRIBE_SECRET_ENV, ""))
    if len(secret) < UNSUBSCRIBE_MIN_SECRET:
        return None
    base = env.get(UNSUBSCRIBE_URL_ENV, "").strip() or DEFAULT_UNSUBSCRIBE_URL

    def link(ch: Channel) -> str | None:
        try:
            public_id = uuid.UUID(ch.public_id)
        except ValueError:
            return None
        return f"{base}?token={unsubscribe_token(secret, public_id)}"

    return link


def senders_from_env(environ: Mapping[str, str] | None = None) -> dict[ChannelKind, Sender]:
    """Nadawcy kanałów, które mają klucze w środowisku; bez klucza kanał czeka w kolejce."""
    env = environ if environ is not None else os.environ
    out: dict[ChannelKind, Sender] = {}
    token = _secret(env.get(TELEGRAM_TOKEN_ENV, ""))
    if token:
        out["telegram"] = telegram_channel_sender(token)
    api_key = _secret(env.get(RESEND_KEY_ENV, ""))
    mail_from = _secret(env.get(MAIL_FROM_ENV, ""))
    if api_key.startswith("re_") and mail_from:
        out["email"] = email_sender(api_key, mail_from, unsubscribe_url=unsubscribe_links(env))
    pem = env.get(VAPID_KEY_ENV, "")
    if pem.strip():
        try:
            out["web_push"] = web_push_sender(
                pem, env.get(VAPID_SUBJECT_ENV, "https://goatcash.app")
            )
        except (ValueError, TypeError, UnsupportedAlgorithm):
            # zły klucz nie zatrzymuje workera: kanał push czeka w kolejce jak bez klucza
            log.warning("klucz VAPID niepoprawny; Web Push wyłączony")
    return out
