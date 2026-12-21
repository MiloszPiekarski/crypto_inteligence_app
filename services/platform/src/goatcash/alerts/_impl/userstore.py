"""Magazyn API alertów: reguły, kanały, kody powiązania Telegrama, ustawienia, skrzynka
i wypisanie z e-maili (roadmapa E13, rozmowa 08 ścieżki produktu; router `http_api/alerts.py`).

Każda operacja dostaje identyfikator użytkownika z tokena, nigdy od klienta. Regułę i kanał po
publicznym identyfikatorze czytają `rule` i `channel` bez zawężenia do użytkownika: właściciela
sprawdza `auth.require_owner` w API (jedno miejsce, testy IDOR), a zmiana i usunięcie mają
dodatkowo `user_id` w warunku zapytania (obrona w głąb, jak `users`).

`PostgresAlertUserStore` łączy się kontem `goatcash_users` (uprawnienia w
`infra/compose/staging/ensure-writer-role.sh users`: tylko kolumny zapisywane tutaj).

- Zmiana warunku reguły usuwa jej stan (`alert_rule_state`) w tej samej transakcji: histereza
  i ostatni reżim starego warunku nie mogą wstrzymać ani wywołać alertu nowego (recenzja PR 1,
  U4).
- Kod powiązania Telegrama: 8 znaków z alfabetu bez mylących znaków (`secrets`), ważny 10 min,
  w bazie tylko skrót SHA-256 (wyciek tabeli nie daje kodów); najwyżej 5 aktywnych na konto.
  `consume_link_code` (worker, komenda `/start <kod>`) zużywa kod jednym `UPDATE … WHERE
  used_at IS NULL AND expires_at > now RETURNING`, więc dwa równoległe użycia nie powiążą
  dwóch czatów.
- Wypisanie z e-maili (RFC 8058): token = identyfikator publiczny kanału i podpis
  HMAC-SHA256 sekretem `GOATCASH_ALERTS_UNSUBSCRIBE_SECRET`; weryfikacja `hmac.compare_digest`.
  Worker buduje nim nagłówek `List-Unsubscribe`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol, cast

import psycopg
from psycopg.types.json import Jsonb

from goatcash.alerts._impl.delivery import ChannelKind, Message, pick_message
from goatcash.alerts._impl.rules import MAX_RULES_PER_USER, Condition, RuleError, parse_condition

MAX_CHANNELS_PER_USER = 10
MAX_ACTIVE_LINK_CODES = 5
LINK_CODE_TTL = timedelta(minutes=10)
LINK_CODE_LENGTH = 8
# bez 0/O, 1/I/L: kod przepisywany ręcznie z ekranu
LINK_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MAX_INBOX_PAGE = 100
UNSUBSCRIBE_SECRET_ENV = "GOATCASH_ALERTS_UNSUBSCRIBE_SECRET"  # noqa: S105 (nazwa zmiennej)
UNSUBSCRIBE_MIN_SECRET = 32
UNSUBSCRIBED = "wypisany"
DEFAULT_TIMEZONE = "Europe/Warsaw"
STATEMENT_TIMEOUT_MS = 5000
LOCK_TIMEOUT_S = 2.0
_CHAT_ID = re.compile(r"^-?[0-9]{1,20}$")
_TOKEN = re.compile(r"^([0-9a-f]{32})\.([A-Za-z0-9_-]{43})$")
EventKind = Literal["rule", "group", "digest", "system"]


class UnknownUserError(Exception):
    """Użytkownika z tokena nie ma w bazie (konto usunięte, token jeszcze ważny)."""


class UnknownAssetError(Exception):
    """Aktywo o podanym symbolu nie istnieje."""


class TooManyError(Exception):
    """Przekroczony limit liczby obiektów konta (reguły, kanały, aktywne kody)."""


@dataclass(frozen=True, slots=True)
class StoredRule:
    rule_id: int
    public_id: uuid.UUID
    owner: str
    asset: str | None
    condition: Condition
    cooldown_s: int
    active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class StoredChannel:
    channel_id: int
    public_id: uuid.UUID
    owner: str
    kind: ChannelKind
    address: str
    verified: bool
    disabled_at: datetime | None
    disabled_reason: str | None
    language: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AlertSettings:
    timezone: str = DEFAULT_TIMEZONE
    quiet_from: int | None = None
    quiet_to: int | None = None
    hourly_limit: int = 10
    digest: bool = False
    digest_hour: int = 7


@dataclass(frozen=True, slots=True)
class InboxItem:
    event_id: int
    kind: EventKind
    triggered_at: datetime
    read_at: datetime | None
    message: Message


@dataclass(frozen=True, slots=True)
class RuleChanges:
    """Zmieniane pola reguły; None = bez zmian."""

    active: bool | None = None
    condition: Condition | None = None
    cooldown_s: int | None = None


# --- kody powiązania i tokeny wypisania ----------------------------------------------------


def new_link_code() -> str:
    return "".join(secrets.choice(LINK_CODE_ALPHABET) for _ in range(LINK_CODE_LENGTH))


def link_code_hash(code: str) -> str:
    """Skrót SHA-256 (hex) kodu po normalizacji (wielkie litery, bez spacji na brzegach)."""
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _sign(secret: str, public_id: uuid.UUID) -> str:
    mac = hmac.new(secret.encode(), f"goatcash-unsubscribe:{public_id}".encode(), hashlib.sha256)
    return _b64(mac.digest())


def unsubscribe_token(secret: str, public_id: uuid.UUID) -> str:
    """Token wypisania kanału e-mail: `<public_id hex>.<HMAC-SHA256 base64url>`."""
    return f"{public_id.hex}.{_sign(secret, public_id)}"


class BadTokenError(Exception):
    """Token wypisania w złym formacie (400)."""


def verify_unsubscribe_token(secret: str, token: str) -> uuid.UUID | None:
    """Identyfikator kanału z poprawnego tokena; zły podpis: None (403); zły format:
    `BadTokenError` (400). Porównanie podpisu w stałym czasie."""
    m = _TOKEN.match(token)
    if m is None:
        raise BadTokenError
    public_id = uuid.UUID(hex=m.group(1))
    if not hmac.compare_digest(_sign(secret, public_id), m.group(2)):
        return None
    return public_id


# --- magazyn --------------------------------------------------------------------------------


class AlertUserStore(Protocol):
    def rules(self, user_id: str) -> list[StoredRule]: ...
    def rule(self, public_id: uuid.UUID) -> StoredRule | None: ...
    def create_rule(
        self,
        user_id: str,
        asset: str | None,
        condition: Condition,
        cooldown_s: int,
        active: bool,
    ) -> StoredRule: ...
    def update_rule(
        self, user_id: str, public_id: uuid.UUID, changes: RuleChanges
    ) -> StoredRule | None: ...
    def delete_rule(self, user_id: str, public_id: uuid.UUID) -> bool: ...
    def has_state(self, rule_id: int) -> bool: ...
    def channels(self, user_id: str) -> list[StoredChannel]: ...
    def channel(self, public_id: uuid.UUID) -> StoredChannel | None: ...
    def delete_channel(self, user_id: str, public_id: uuid.UUID) -> bool: ...
    def add_email_channel(self, user_id: str, language: str) -> StoredChannel: ...
    def add_web_push_channel(self, user_id: str, endpoint: str, language: str) -> StoredChannel: ...
    def enable_channel(self, user_id: str, public_id: uuid.UUID) -> StoredChannel | None: ...
    def add_link_code(self, user_id: str, code_hash: str, now: datetime) -> datetime: ...
    def consume_link_code(self, code: str, chat_id: str, now: datetime) -> str | None: ...
    def settings(self, user_id: str) -> AlertSettings: ...
    def put_settings(self, user_id: str, settings: AlertSettings) -> AlertSettings: ...
    def inbox(self, user_id: str, before: int | None, limit: int) -> list[InboxItem]: ...
    def mark_read(self, user_id: str, ids: Sequence[int] | None, now: datetime) -> int: ...
    def unsubscribe(self, public_id: uuid.UUID, now: datetime) -> bool: ...


def _messages(raw: Any) -> dict[str, Message]:
    out: dict[str, Message] = {}
    if not isinstance(raw, dict):
        return out
    for k, v in cast(dict[str, Any], raw).items():
        if not isinstance(v, dict):
            continue
        m = cast(dict[str, Any], v)
        title, body, link = m.get("title"), m.get("body"), m.get("link")
        if isinstance(title, str) and isinstance(body, str):
            out[str(k)] = Message(title, body, link if isinstance(link, str) else None)
    return out


def _pick(raw: Any, language: str) -> Message:
    by_lang = _messages(raw) or {"pl": Message("GoatCash", "Alert")}
    return cast(Message, pick_message(by_lang, language))


@dataclass
class InMemoryAlertUserStore:
    """Magazyn w pamięci o tej samej semantyce co Postgres (testy API i IDOR bez bazy).
    `users`, `emails` i `languages` mogą być współdzielone z magazynem kont testu."""

    users: set[str]
    assets: set[str]
    emails: dict[str, str] = field(default_factory=dict[str, str])
    email_verified: set[str] = field(default_factory=set[str])
    languages: dict[str, str] = field(default_factory=dict[str, str])
    _rules: dict[uuid.UUID, StoredRule] = field(default_factory=dict[uuid.UUID, StoredRule])
    states: dict[int, dict[str, Any]] = field(default_factory=dict[int, dict[str, Any]])
    _channels: dict[uuid.UUID, StoredChannel] = field(
        default_factory=dict[uuid.UUID, StoredChannel]
    )
    failures: dict[int, int] = field(default_factory=dict[int, int])
    # skrót kodu -> (użytkownik, ważny do, użyty)
    link_codes: dict[str, tuple[str, datetime, datetime | None]] = field(
        default_factory=dict[str, tuple[str, datetime, datetime | None]]
    )
    _settings: dict[str, AlertSettings] = field(default_factory=dict[str, AlertSettings])
    # zdarzenia: id -> (użytkownik, rodzaj, chwila, przeczytane, treść)
    events: dict[int, tuple[str, EventKind, datetime, datetime | None, dict[str, Any]]] = field(
        default_factory=dict[int, tuple[str, EventKind, datetime, datetime | None, dict[str, Any]]]
    )
    _seq: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _next(self) -> int:
        self._seq += 1
        return self._seq

    def _require_user(self, user_id: str) -> None:
        if user_id not in self.users:
            raise UnknownUserError

    def _gc(self) -> None:
        """Kaskada usunięcia konta (`users` współdzielone z magazynem kont)."""
        for k in [k for k, r in self._rules.items() if r.owner not in self.users]:
            self.states.pop(self._rules[k].rule_id, None)
            del self._rules[k]
        for k in [k for k, c in self._channels.items() if c.owner not in self.users]:
            del self._channels[k]

    def rules(self, user_id: str) -> list[StoredRule]:
        with self._lock:
            self._gc()
            found = [r for r in self._rules.values() if r.owner == user_id]
        return sorted(found, key=lambda r: r.rule_id)

    def rule(self, public_id: uuid.UUID) -> StoredRule | None:
        with self._lock:
            self._gc()
            return self._rules.get(public_id)

    def create_rule(
        self,
        user_id: str,
        asset: str | None,
        condition: Condition,
        cooldown_s: int,
        active: bool,
    ) -> StoredRule:
        with self._lock:
            self._gc()
            self._require_user(user_id)
            if asset is not None and asset not in self.assets:
                raise UnknownAssetError(asset)
            if sum(r.owner == user_id for r in self._rules.values()) >= MAX_RULES_PER_USER:
                raise TooManyError
            now = datetime.now(UTC)
            r = StoredRule(
                self._next(), uuid.uuid4(), user_id, asset, condition, cooldown_s, active, now, now
            )
            self._rules[r.public_id] = r
            return r

    def update_rule(
        self, user_id: str, public_id: uuid.UUID, changes: RuleChanges
    ) -> StoredRule | None:
        with self._lock:
            self._gc()
            r = self._rules.get(public_id)
            if r is None or r.owner != user_id:
                return None
            new = replace(
                r,
                active=r.active if changes.active is None else changes.active,
                condition=r.condition if changes.condition is None else changes.condition,
                cooldown_s=r.cooldown_s if changes.cooldown_s is None else changes.cooldown_s,
                updated_at=datetime.now(UTC),
            )
            if new.condition != r.condition:
                self.states.pop(r.rule_id, None)
            self._rules[public_id] = new
            return new

    def delete_rule(self, user_id: str, public_id: uuid.UUID) -> bool:
        with self._lock:
            r = self._rules.get(public_id)
            if r is None or r.owner != user_id:
                return False
            del self._rules[public_id]
            self.states.pop(r.rule_id, None)
            return True

    def has_state(self, rule_id: int) -> bool:
        with self._lock:
            return rule_id in self.states

    def channels(self, user_id: str) -> list[StoredChannel]:
        with self._lock:
            self._gc()
            found = [c for c in self._channels.values() if c.owner == user_id]
        return sorted(found, key=lambda c: c.channel_id)

    def channel(self, public_id: uuid.UUID) -> StoredChannel | None:
        with self._lock:
            self._gc()
            return self._channels.get(public_id)

    def delete_channel(self, user_id: str, public_id: uuid.UUID) -> bool:
        with self._lock:
            c = self._channels.get(public_id)
            if c is None or c.owner != user_id:
                return False
            del self._channels[public_id]
            return True

    def _upsert(  # noqa: PLR0913 (kolumny kanału jawnie)
        self,
        user_id: str,
        kind: ChannelKind,
        address: str,
        verified: bool,
        language: str,
        *,
        limit: bool = True,
    ) -> StoredChannel:
        self._gc()
        self._require_user(user_id)
        for k, c in self._channels.items():
            if (c.owner, c.kind, c.address) == (user_id, kind, address):
                new = replace(c, verified=verified, language=language)
                if kind == "telegram":
                    new = replace(new, disabled_at=None, disabled_reason=None)
                    self.failures[c.channel_id] = 0
                self._channels[k] = new
                return new
        if limit and sum(c.owner == user_id for c in self._channels.values()) >= (
            MAX_CHANNELS_PER_USER
        ):
            raise TooManyError
        c = StoredChannel(
            self._next(),
            uuid.uuid4(),
            user_id,
            kind,
            address,
            verified,
            None,
            None,
            language,
            datetime.now(UTC),
        )
        self._channels[c.public_id] = c
        return c

    def add_email_channel(self, user_id: str, language: str) -> StoredChannel:
        with self._lock:
            self._require_user(user_id)
            # jak `InMemoryAccountStore`: konto bez zapisanego e-maila ma adres testowy
            email = self.emails.get(user_id, f"{user_id}@example.test")
            return self._upsert(user_id, "email", email, user_id in self.email_verified, language)

    def add_web_push_channel(self, user_id: str, endpoint: str, language: str) -> StoredChannel:
        with self._lock:
            return self._upsert(user_id, "web_push", endpoint, True, language)

    def enable_channel(self, user_id: str, public_id: uuid.UUID) -> StoredChannel | None:
        with self._lock:
            c = self._channels.get(public_id)
            if c is None or c.owner != user_id:
                return None
            new = replace(c, disabled_at=None, disabled_reason=None)
            self.failures[c.channel_id] = 0
            self._channels[public_id] = new
            return new

    def add_link_code(self, user_id: str, code_hash: str, now: datetime) -> datetime:
        with self._lock:
            self._gc()
            self._require_user(user_id)
            active = sum(
                u == user_id and used is None and exp > now
                for u, exp, used in self.link_codes.values()
            )
            if active >= MAX_ACTIVE_LINK_CODES:
                raise TooManyError
            expires = now + LINK_CODE_TTL
            self.link_codes[code_hash] = (user_id, expires, None)
            return expires

    def consume_link_code(self, code: str, chat_id: str, now: datetime) -> str | None:
        if not _CHAT_ID.match(chat_id):
            return None
        h = link_code_hash(code)
        with self._lock:
            found = self.link_codes.get(h)
            if found is None or found[2] is not None or found[1] <= now:
                return None
            user_id = found[0]
            self.link_codes[h] = (user_id, found[1], now)
            if user_id not in self.users:
                return None
            lang = self.languages.get(user_id, "pl")
            self._upsert(user_id, "telegram", chat_id, True, lang, limit=False)
            return user_id

    def settings(self, user_id: str) -> AlertSettings:
        with self._lock:
            return self._settings.get(user_id, AlertSettings())

    def put_settings(self, user_id: str, settings: AlertSettings) -> AlertSettings:
        with self._lock:
            self._require_user(user_id)
            self._settings[user_id] = settings
            return settings

    def inbox(self, user_id: str, before: int | None, limit: int) -> list[InboxItem]:
        lang = self.languages.get(user_id, "pl")
        with self._lock:
            rows = sorted(
                (
                    (k, v)
                    for k, v in self.events.items()
                    if v[0] == user_id and (before is None or k < before)
                ),
                key=lambda kv: kv[0],
                reverse=True,
            )[: min(limit, MAX_INBOX_PAGE)]
        return [InboxItem(k, v[1], v[2], v[3], _pick(v[4], lang)) for k, v in rows]

    def mark_read(self, user_id: str, ids: Sequence[int] | None, now: datetime) -> int:
        wanted = None if ids is None else set(ids)
        n = 0
        with self._lock:
            for k, v in self.events.items():
                if v[0] == user_id and v[3] is None and (wanted is None or k in wanted):
                    self.events[k] = (v[0], v[1], v[2], now, v[4])
                    n += 1
        return n

    def unsubscribe(self, public_id: uuid.UUID, now: datetime) -> bool:
        with self._lock:
            self._gc()
            c = self._channels.get(public_id)
            if c is None or c.kind != "email":
                return False
            self._channels[public_id] = replace(
                c, disabled_at=c.disabled_at or now, disabled_reason=UNSUBSCRIBED
            )
            return True


# --- Postgres -------------------------------------------------------------------------------

_USER = 'SELECT id FROM "user" WHERE id = %(u)s'
_RULE_COLS = """
r.alert_rule_id, r.public_id, r.user_id, a.symbol, r.condition,
extract(epoch FROM r.cooldown)::int, r.active, r.created_at, r.updated_at
"""
_RULES = f"""
SELECT {_RULE_COLS} FROM alert_rules r LEFT JOIN assets a ON a.asset_id = r.asset_id
WHERE r.user_id = %(u)s ORDER BY r.alert_rule_id
"""  # noqa: S608 (stałe kolumny)
_RULE = f"""
SELECT {_RULE_COLS} FROM alert_rules r LEFT JOIN assets a ON a.asset_id = r.asset_id
WHERE r.public_id = %(p)s
"""  # noqa: S608 (stałe kolumny)
_ASSET = "SELECT asset_id FROM assets WHERE symbol = %(s)s"
_LOCK = "SELECT pg_advisory_xact_lock(hashtextextended(%(k)s, 0))"
_COUNT_RULES = "SELECT count(*) FROM alert_rules WHERE user_id = %(u)s"
_CREATE_RULE = """
INSERT INTO alert_rules (public_id, user_id, asset_id, condition, cooldown, active)
VALUES (%(p)s, %(u)s, %(a)s, %(c)s, make_interval(secs => %(cd)s), %(ac)s)
RETURNING public_id
"""
_UPDATE_RULE = """
UPDATE alert_rules SET active = %(ac)s, condition = %(c)s,
       cooldown = make_interval(secs => %(cd)s), updated_at = now()
WHERE public_id = %(p)s AND user_id = %(u)s
RETURNING alert_rule_id
"""
_DELETE_STATE = "DELETE FROM alert_rule_state WHERE alert_rule_id = %(r)s"
_HAS_STATE = "SELECT 1 FROM alert_rule_state WHERE alert_rule_id = %(r)s"
_DELETE_RULE = "DELETE FROM alert_rules WHERE public_id = %(p)s AND user_id = %(u)s"
_CHANNEL_COLS = """
channel_id, public_id, user_id, kind, address, verified, disabled_at, disabled_reason, language,
created_at
"""
_CHANNELS = f"""
SELECT {_CHANNEL_COLS} FROM notification_channels WHERE user_id = %(u)s ORDER BY channel_id
"""  # noqa: S608 (stałe kolumny)
_CHANNEL = f"SELECT {_CHANNEL_COLS} FROM notification_channels WHERE public_id = %(p)s"  # noqa: S608
_DELETE_CHANNEL = "DELETE FROM notification_channels WHERE public_id = %(p)s AND user_id = %(u)s"
_COUNT_CHANNELS = "SELECT count(*) FROM notification_channels WHERE user_id = %(u)s"
_EXISTING_CHANNEL = """
SELECT 1 FROM notification_channels WHERE user_id = %(u)s AND kind = %(k)s AND address = %(a)s
"""
_UPSERT_CHANNEL = f"""
INSERT INTO notification_channels (public_id, user_id, kind, address, verified, language)
VALUES (%(p)s, %(u)s, %(k)s, %(a)s, %(v)s, %(l)s)
ON CONFLICT (user_id, kind, address) DO UPDATE
SET verified = EXCLUDED.verified, language = EXCLUDED.language
RETURNING {_CHANNEL_COLS}
"""  # noqa: S608 (stałe kolumny)
_ENABLE_CHANNEL = f"""
UPDATE notification_channels SET disabled_at = NULL, disabled_reason = NULL, failures = 0
WHERE public_id = %(p)s AND user_id = %(u)s
RETURNING {_CHANNEL_COLS}
"""  # noqa: S608 (stałe kolumny)
_EMAIL = 'SELECT email, "emailVerified" FROM "user" WHERE id = %(u)s'
_COUNT_CODES = """
SELECT count(*) FROM telegram_link_codes
WHERE user_id = %(u)s AND used_at IS NULL AND expires_at > %(n)s
"""
_ADD_CODE = """
INSERT INTO telegram_link_codes (code_hash, user_id, expires_at, created_at)
VALUES (%(h)s, %(u)s, %(e)s, %(n)s)
"""
_CONSUME_CODE = """
UPDATE telegram_link_codes SET used_at = %(n)s
WHERE code_hash = %(h)s AND used_at IS NULL AND expires_at > %(n)s
RETURNING user_id
"""
_LINK_TELEGRAM = """
INSERT INTO notification_channels (public_id, user_id, kind, address, verified, language)
VALUES (%(p)s, %(u)s, 'telegram', %(a)s, true,
        coalesce((SELECT language FROM profiles WHERE user_id = %(u)s), 'pl'))
ON CONFLICT (user_id, kind, address) DO UPDATE
SET verified = true, disabled_at = NULL, disabled_reason = NULL, failures = 0
"""
_SETTINGS = """
SELECT timezone, quiet_from, quiet_to, hourly_limit, digest, digest_hour
FROM alert_settings WHERE user_id = %(u)s
"""
_PUT_SETTINGS = """
INSERT INTO alert_settings
    (user_id, timezone, quiet_from, quiet_to, hourly_limit, digest, digest_hour)
VALUES (%(u)s, %(tz)s, %(qf)s, %(qt)s, %(hl)s, %(d)s, %(dh)s)
ON CONFLICT (user_id) DO UPDATE
SET timezone = EXCLUDED.timezone, quiet_from = EXCLUDED.quiet_from,
    quiet_to = EXCLUDED.quiet_to, hourly_limit = EXCLUDED.hourly_limit,
    digest = EXCLUDED.digest, digest_hour = EXCLUDED.digest_hour, updated_at = now()
"""
_INBOX = """
SELECT e.alert_event_id, e.kind, e.triggered_at, e.read_at, e.messages,
       coalesce((SELECT p.language FROM profiles p WHERE p.user_id = e.user_id), 'pl')
FROM alert_events e
WHERE e.user_id = %(u)s AND (%(b)s::bigint IS NULL OR e.alert_event_id < %(b)s::bigint)
ORDER BY e.alert_event_id DESC LIMIT %(l)s
"""
_MARK_READ = """
UPDATE alert_events SET read_at = %(n)s
WHERE user_id = %(u)s AND read_at IS NULL
  AND (%(all)s OR alert_event_id = ANY(%(ids)s::bigint[]))
"""
_UNSUBSCRIBE = """
UPDATE notification_channels
SET disabled_at = coalesce(disabled_at, %(n)s), disabled_reason = %(r)s
WHERE public_id = %(p)s AND kind = 'email'
"""


def _rule_row(row: Sequence[Any]) -> StoredRule:
    return StoredRule(
        int(row[0]),
        row[1],
        str(row[2]),
        row[3],
        parse_condition(row[4]),
        int(row[5]),
        bool(row[6]),
        row[7],
        row[8],
    )


def _channel_row(row: Sequence[Any]) -> StoredChannel:
    return StoredChannel(
        int(row[0]),
        row[1],
        str(row[2]),
        row[3],
        str(row[4]),
        bool(row[5]),
        row[6],
        row[7],
        str(row[8]),
        row[9],
    )


class PostgresAlertUserStore:
    """Jedno połączenie, operacje szeregowane blokadą (każda w swojej transakcji); wzorzec
    `PostgresAccountStore`."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()

    @classmethod
    def from_url(cls, url: str, password: str | None = None) -> PostgresAlertUserStore:
        dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)
        extra: dict[str, Any] = {"password": password} if password else {}

        def connect() -> psycopg.Connection[Any]:
            return psycopg.connect(
                dsn,
                **extra,
                autocommit=True,
                connect_timeout=5,
                options=f"-c statement_timeout={STATEMENT_TIMEOUT_MS}",
            )

        return cls(connect)

    def _run[T](self, work: Callable[[psycopg.Connection[Any]], T]) -> T:
        if not self._lock.acquire(timeout=LOCK_TIMEOUT_S):
            raise psycopg.OperationalError("magazyn alertów zajęty")
        try:
            if self._conn is None or self._conn.closed or self._conn.broken:
                self._conn = self._connect()
            conn = self._conn
            try:
                with conn.transaction():
                    return work(conn)
            except psycopg.OperationalError:
                self._conn = None
                raise
            except psycopg.errors.ForeignKeyViolation as exc:
                raise UnknownUserError from exc
        finally:
            self._lock.release()

    @staticmethod
    def _require_user(conn: psycopg.Connection[Any], user_id: str) -> None:
        if conn.execute(_USER, {"u": user_id}).fetchone() is None:
            raise UnknownUserError

    @staticmethod
    def _rules_of(conn: psycopg.Connection[Any], user_id: str) -> list[StoredRule]:
        out: list[StoredRule] = []
        for row in conn.execute(_RULES, {"u": user_id}):
            try:
                out.append(_rule_row(row))
            except RuleError:  # warunek zapisany starszą wersją: pomijamy, nie 500
                continue
        return out

    def rules(self, user_id: str) -> list[StoredRule]:
        return self._run(lambda c: self._rules_of(c, user_id))

    @staticmethod
    def _rule(conn: psycopg.Connection[Any], public_id: uuid.UUID) -> StoredRule | None:
        row = conn.execute(_RULE, {"p": public_id}).fetchone()
        if row is None:
            return None
        try:
            return _rule_row(row)
        except RuleError:
            return None

    def rule(self, public_id: uuid.UUID) -> StoredRule | None:
        return self._run(lambda c: self._rule(c, public_id))

    def create_rule(
        self,
        user_id: str,
        asset: str | None,
        condition: Condition,
        cooldown_s: int,
        active: bool,
    ) -> StoredRule:
        def work(conn: psycopg.Connection[Any]) -> StoredRule:
            self._require_user(conn, user_id)
            asset_id: int | None = None
            if asset is not None:
                row = conn.execute(_ASSET, {"s": asset}).fetchone()
                if row is None:
                    raise UnknownAssetError(asset)
                asset_id = int(row[0])
            conn.execute(_LOCK, {"k": f"alert_rules:{user_id}"})
            count = conn.execute(_COUNT_RULES, {"u": user_id}).fetchone()
            if count is not None and count[0] >= MAX_RULES_PER_USER:
                raise TooManyError
            params: dict[str, object] = {
                "p": uuid.uuid4(),
                "u": user_id,
                "a": asset_id,
                "c": Jsonb(condition.as_json()),
                "cd": cooldown_s,
                "ac": active,
            }
            row = conn.execute(_CREATE_RULE, params).fetchone()
            found = None if row is None else self._rule(conn, row[0])
            if found is None:  # pragma: no cover - INSERT … RETURNING zawsze zwraca wiersz
                raise UnknownUserError
            return found

        return self._run(work)

    def update_rule(
        self, user_id: str, public_id: uuid.UUID, changes: RuleChanges
    ) -> StoredRule | None:
        def work(conn: psycopg.Connection[Any]) -> StoredRule | None:
            old = self._rule(conn, public_id)
            if old is None or old.owner != user_id:
                return None
            cond = old.condition if changes.condition is None else changes.condition
            params: dict[str, object] = {
                "p": public_id,
                "u": user_id,
                "ac": old.active if changes.active is None else changes.active,
                "c": Jsonb(cond.as_json()),
                "cd": old.cooldown_s if changes.cooldown_s is None else changes.cooldown_s,
            }
            row = conn.execute(_UPDATE_RULE, params).fetchone()
            if row is None:
                return None
            if cond != old.condition:  # recenzja PR 1, U4
                conn.execute(_DELETE_STATE, {"r": row[0]})
            return self._rule(conn, public_id)

        return self._run(work)

    def delete_rule(self, user_id: str, public_id: uuid.UUID) -> bool:
        return self._run(
            lambda c: c.execute(_DELETE_RULE, {"p": public_id, "u": user_id}).rowcount == 1
        )

    def has_state(self, rule_id: int) -> bool:
        return self._run(lambda c: c.execute(_HAS_STATE, {"r": rule_id}).fetchone() is not None)

    def channels(self, user_id: str) -> list[StoredChannel]:
        return self._run(lambda c: [_channel_row(r) for r in c.execute(_CHANNELS, {"u": user_id})])

    def channel(self, public_id: uuid.UUID) -> StoredChannel | None:
        def work(conn: psycopg.Connection[Any]) -> StoredChannel | None:
            row = conn.execute(_CHANNEL, {"p": public_id}).fetchone()
            return None if row is None else _channel_row(row)

        return self._run(work)

    def delete_channel(self, user_id: str, public_id: uuid.UUID) -> bool:
        return self._run(
            lambda c: c.execute(_DELETE_CHANNEL, {"p": public_id, "u": user_id}).rowcount == 1
        )

    @staticmethod
    def _upsert(  # noqa: PLR0913, PLR0917 (kolumny kanału jawnie)
        conn: psycopg.Connection[Any],
        user_id: str,
        kind: ChannelKind,
        address: str,
        verified: bool,
        language: str,
    ) -> StoredChannel:
        conn.execute(_LOCK, {"k": f"notification_channels:{user_id}"})
        params: dict[str, object] = {"u": user_id, "k": kind, "a": address}
        if conn.execute(_EXISTING_CHANNEL, params).fetchone() is None:
            count = conn.execute(_COUNT_CHANNELS, {"u": user_id}).fetchone()
            if count is not None and count[0] >= MAX_CHANNELS_PER_USER:
                raise TooManyError
        params.update({"p": uuid.uuid4(), "v": verified, "l": language})
        row = conn.execute(_UPSERT_CHANNEL, params).fetchone()
        if row is None:  # pragma: no cover - INSERT … RETURNING zawsze zwraca wiersz
            raise UnknownUserError
        return _channel_row(row)

    def add_email_channel(self, user_id: str, language: str) -> StoredChannel:
        def work(conn: psycopg.Connection[Any]) -> StoredChannel:
            row = conn.execute(_EMAIL, {"u": user_id}).fetchone()
            if row is None:
                raise UnknownUserError
            return self._upsert(conn, user_id, "email", str(row[0]), bool(row[1]), language)

        return self._run(work)

    def add_web_push_channel(self, user_id: str, endpoint: str, language: str) -> StoredChannel:
        def work(conn: psycopg.Connection[Any]) -> StoredChannel:
            self._require_user(conn, user_id)
            return self._upsert(conn, user_id, "web_push", endpoint, True, language)

        return self._run(work)

    def enable_channel(self, user_id: str, public_id: uuid.UUID) -> StoredChannel | None:
        def work(conn: psycopg.Connection[Any]) -> StoredChannel | None:
            row = conn.execute(_ENABLE_CHANNEL, {"p": public_id, "u": user_id}).fetchone()
            return None if row is None else _channel_row(row)

        return self._run(work)

    def add_link_code(self, user_id: str, code_hash: str, now: datetime) -> datetime:
        expires = now + LINK_CODE_TTL

        def work(conn: psycopg.Connection[Any]) -> datetime:
            self._require_user(conn, user_id)
            conn.execute(_LOCK, {"k": f"telegram_link_codes:{user_id}"})
            count = conn.execute(_COUNT_CODES, {"u": user_id, "n": now}).fetchone()
            if count is not None and count[0] >= MAX_ACTIVE_LINK_CODES:
                raise TooManyError
            conn.execute(_ADD_CODE, {"h": code_hash, "u": user_id, "e": expires, "n": now})
            return expires

        return self._run(work)

    def consume_link_code(self, code: str, chat_id: str, now: datetime) -> str | None:
        if not _CHAT_ID.match(chat_id):
            return None
        h = link_code_hash(code)

        def work(conn: psycopg.Connection[Any]) -> str | None:
            row = conn.execute(_CONSUME_CODE, {"h": h, "n": now}).fetchone()
            if row is None:
                return None
            user_id = str(row[0])
            conn.execute(_LINK_TELEGRAM, {"p": uuid.uuid4(), "u": user_id, "a": chat_id})
            return user_id

        return self._run(work)

    def settings(self, user_id: str) -> AlertSettings:
        def work(conn: psycopg.Connection[Any]) -> AlertSettings:
            row = conn.execute(_SETTINGS, {"u": user_id}).fetchone()
            if row is None:
                return AlertSettings()
            return AlertSettings(row[0], row[1], row[2], row[3], bool(row[4]), row[5])

        return self._run(work)

    def put_settings(self, user_id: str, settings: AlertSettings) -> AlertSettings:
        params: dict[str, object] = {
            "u": user_id,
            "tz": settings.timezone,
            "qf": settings.quiet_from,
            "qt": settings.quiet_to,
            "hl": settings.hourly_limit,
            "d": settings.digest,
            "dh": settings.digest_hour,
        }

        def work(conn: psycopg.Connection[Any]) -> AlertSettings:
            conn.execute(_PUT_SETTINGS, params)
            return settings

        return self._run(work)

    def inbox(self, user_id: str, before: int | None, limit: int) -> list[InboxItem]:
        params: dict[str, object] = {"u": user_id, "b": before, "l": min(limit, MAX_INBOX_PAGE)}
        return self._run(
            lambda c: [
                InboxItem(int(r[0]), r[1], r[2], r[3], _pick(r[4], str(r[5])))
                for r in c.execute(_INBOX, params)
            ]
        )

    def mark_read(self, user_id: str, ids: Sequence[int] | None, now: datetime) -> int:
        params: dict[str, object] = {
            "u": user_id,
            "n": now,
            "all": ids is None,
            "ids": list(ids or []),
        }
        return self._run(lambda c: c.execute(_MARK_READ, params).rowcount)

    def unsubscribe(self, public_id: uuid.UUID, now: datetime) -> bool:
        params: dict[str, object] = {"p": public_id, "n": now, "r": UNSUBSCRIBED}
        return self._run(lambda c: c.execute(_UNSUBSCRIBE, params).rowcount == 1)

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None


def mask_address(kind: str, address: str) -> str:
    """Adres kanału do pokazania: e-mail `a•••@domena`, Telegram `•••1234`, Web Push tylko
    host usługi (adres subskrypcji to sekret przeglądarki)."""
    if kind == "email":
        local, _, domain = address.partition("@")
        return f"{local[:1]}•••@{domain}" if domain else "•••"
    if kind == "telegram":
        return f"•••{address[-4:]}"
    m = re.match(r"^https://([^/:]+)", address)
    return m.group(1) if m else "•••"
