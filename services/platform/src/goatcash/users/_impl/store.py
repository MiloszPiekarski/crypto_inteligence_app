"""Dane konta użytkownika: profil, obserwowane aktywa i zapisane strategie (G6p2).

Każda operacja dostaje identyfikator użytkownika z tokena (`sub`), nigdy od klienta.
Strategię po publicznym identyfikatorze czyta `strategy` bez zawężenia do użytkownika:
właściciela sprawdza zależność `require_owner` w API (jedno miejsce, testy IDOR i mutacje),
a zmiana i usunięcie mają dodatkowo `user_id` w warunku zapytania (obrona w głąb).

`PostgresAccountStore` łączy się kontem `goatcash_users` (DML tylko na `profiles`,
`watchlists`, `strategies`, DELETE i odczyt `id`, `email` w `"user"`, odczyt identyfikatorów
aktywów; od pełnego E6 także zgody, dopisywanie do `audit_log`, pola profilu, rola i blokada;
`ensure-writer-role.sh users`). Blokada nie usuwa sesji Better Auth (konto nie ma praw do
tabeli sesji): każde zapytanie API zablokowanego konta dostaje 403. Usunięcie wiersza `"user"`
kasuje kaskadowo sesje, konta OAuth, profil, zgody, obserwowane, strategie i backtesty
(wszystkie klucze obce do `"user"` mają `ON DELETE CASCADE`; test w `test_account_db.py`).

Pełny E6 (rozmowa 02 ścieżki produktu): profil (nazwa, język, strefa, profil ryzyka), zgody
z wersją tekstu (historia tylko dopisywana, stan = ostatni wpis rodzaju), dziennik audytu
(`audit_log`, tylko INSERT i SELECT; bez e-maili i treści, tylko identyfikatory i nazwy pól),
role i blokada konta dla administratora. Rolę `admin` nadaje się tylko w bazie (krok
właściciela, runbook), API zmienia role `user` i `pro_tester`.
"""

from __future__ import annotations

import os
import socket
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

MAX_WATCHLIST = 20
MAX_STRATEGIES = 50
WATCHLIST_NAME = "obserwowane"
STATEMENT_TIMEOUT_MS = 5000
LOCK_TIMEOUT_S = 2.0
# Limit po stronie klienta (#464, test degradacji E15-6): `statement_timeout` liczy serwer, więc
# przy połączeniu, które wisi (TCP potwierdzane, odpowiedzi brak), zapytanie czekałoby bez końca,
# a z nim blokada jedynego połączenia. Po tym czasie wątek nadzorujący zamyka gniazdo: zapytanie
# kończy się `OperationalError` (503), następne otwiera nowe połączenie. Dwa limity zapytania:
# transakcja ma czasem kilka zapytań (np. usunięcie konta); inne zapytania czekające na blokadę
# i tak dostają 503 po `LOCK_TIMEOUT_S`.
WATCHDOG_S = 2 * STATEMENT_TIMEOUT_MS / 1000


class UnknownUserError(Exception):
    """Użytkownika z tokena nie ma w bazie (konto usunięte, token jeszcze ważny)."""


class UnknownAssetError(Exception):
    def __init__(self, asset_id: uuid.UUID) -> None:
        super().__init__(str(asset_id))
        self.asset_id = asset_id


class AccountDeletionBlockedError(Exception):
    """Usunięcie konta zablokowane przez dane bez kaskady (dziś tylko tabele bota `bot.*`,
    odłożone do produktu: historia zleceń wskazuje konfigurację bota bez ON DELETE CASCADE).
    API odpowiada 409 z opisem; dane zostają nietknięte (transakcja wycofana)."""


class TooManyError(Exception):
    """Przekroczony limit liczby obiektów konta (obserwowane, strategie)."""


ROLES = ("user", "pro_tester", "admin")
# Role, które administrator nadaje przez API; `admin` tylko w bazie (krok właściciela).
ASSIGNABLE_ROLES = ("user", "pro_tester")
LANGUAGES = ("pl", "en")
RISK_PROFILES = ("ostrozny", "zrownowazony", "dynamiczny")
# Rodzaje zgód i bieżące wersje tekstów (data wersji); zmiana tekstu = nowa wersja tutaj
# i w panelu (`apps/web/app/konto`), stara zgoda przestaje być bieżąca.
CONSENTS: dict[str, str] = {"prywatnosc": "2026-12-17", "powiadomienia": "2026-12-17"}
MAX_AUDIT_PAGE = 100
MAX_USERS_PAGE = 100


class UnknownProfileError(Exception):
    """Profil (publiczny identyfikator) nie istnieje."""


@dataclass(frozen=True, slots=True)
class Profile:
    role: str
    created_at: datetime
    display_name: str | None = None
    language: str = "pl"
    timezone: str = "Europe/Warsaw"
    risk_profile: str | None = None
    blocked: bool = False
    # publiczny identyfikator konta (jak na liście administratora i w dzienniku audytu)
    public_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class ProfileChanges:
    """Zmieniane pola profilu; `fields` mówi, które pola są w zapytaniu (None = wyczyść)."""

    fields: frozenset[str]
    display_name: str | None = None
    language: str | None = None
    timezone: str | None = None
    risk_profile: str | None = None


@dataclass(frozen=True, slots=True)
class Consent:
    kind: str
    version: str
    granted: bool
    at: datetime


@dataclass(frozen=True, slots=True)
class AuditEntry:
    audit_id: int
    at: datetime
    actor: str
    action: str
    target: str | None
    details: Mapping[str, Any]
    # bieżący e-mail konta przy odczycie (dziennik e-maili nie przechowuje; konto usunięte
    # albo wpis spoza kont, np. workflow właściciela: brak)
    actor_email: str | None = None
    target_email: str | None = None


@dataclass(frozen=True, slots=True)
class AdminUser:
    public_id: uuid.UUID
    user_id: str
    email: str
    role: str
    blocked: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class StoredStrategy:
    public_id: uuid.UUID
    owner: str
    name: str
    definition: Mapping[str, Any]
    created_at: datetime


class AccountStore(Protocol):
    def profile(self, user_id: str) -> Profile: ...
    def watchlist(self, user_id: str) -> list[uuid.UUID]: ...
    def set_watchlist(self, user_id: str, assets: Sequence[uuid.UUID]) -> list[uuid.UUID]: ...
    def strategies(self, user_id: str) -> list[StoredStrategy]: ...
    def strategy(self, public_id: uuid.UUID) -> StoredStrategy | None: ...
    def create_strategy(
        self, user_id: str, name: str, definition: Mapping[str, Any]
    ) -> StoredStrategy: ...
    def update_strategy(
        self, user_id: str, public_id: uuid.UUID, name: str, definition: Mapping[str, Any]
    ) -> StoredStrategy | None: ...
    def delete_strategy(self, user_id: str, public_id: uuid.UUID) -> bool: ...
    def delete_account(self, user_id: str) -> bool: ...
    def is_blocked(self, user_id: str) -> bool: ...
    def update_profile(self, user_id: str, changes: ProfileChanges) -> Profile: ...
    def consents(self, user_id: str) -> list[Consent]: ...
    def record_consent(self, user_id: str, kind: str, granted: bool) -> Consent: ...
    def audit(
        self, actor: str, action: str, target: str | None, details: Mapping[str, Any]
    ) -> None: ...
    def audit_entries(self, before: int | None, limit: int) -> list[AuditEntry]: ...
    def list_users(self, after: uuid.UUID | None, limit: int) -> list[AdminUser]: ...
    def admin_user(self, public_id: uuid.UUID) -> AdminUser | None: ...
    def set_role(self, public_id: uuid.UUID, role: str, actor: str) -> AdminUser | None: ...
    def set_blocked(self, public_id: uuid.UUID, blocked: bool, actor: str) -> AdminUser | None: ...


def _dedupe(assets: Sequence[uuid.UUID]) -> list[uuid.UUID]:
    seen: set[uuid.UUID] = set()
    out: list[uuid.UUID] = []
    for a in assets:
        if a not in seen:
            seen.add(a)
            out.append(a)
    if len(out) > MAX_WATCHLIST:
        raise TooManyError
    return out


@dataclass
class InMemoryAccountStore:
    """Magazyn w pamięci o tej samej semantyce co Postgres (testy API i IDOR bez bazy)."""

    users: set[str]
    assets: set[uuid.UUID]
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    _profiles: dict[str, Profile] = field(default_factory=dict[str, Profile])
    _watchlists: dict[str, list[uuid.UUID]] = field(default_factory=dict[str, list[uuid.UUID]])
    _strategies: dict[uuid.UUID, StoredStrategy] = field(
        default_factory=dict[uuid.UUID, StoredStrategy]
    )
    emails: dict[str, str] = field(default_factory=dict[str, str])
    _public: dict[str, uuid.UUID] = field(default_factory=dict[str, uuid.UUID])
    _consents: list[tuple[str, Consent]] = field(default_factory=list[tuple[str, Consent]])
    _audit: list[AuditEntry] = field(default_factory=list[AuditEntry])
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _profile(self, user_id: str) -> Profile:
        """Profil (zakładany przy pierwszym użyciu, jak `INSERT … ON CONFLICT DO NOTHING`)."""
        public = self._public.setdefault(
            user_id, uuid.uuid5(uuid.NAMESPACE_URL, f"profile:{user_id}")
        )
        return self._profiles.setdefault(user_id, Profile("user", self.clock(), public_id=public))

    def _known(self, user_id: str) -> None:
        if user_id not in self.users:
            raise UnknownUserError

    def profile(self, user_id: str) -> Profile:
        with self._lock:
            self._known(user_id)
            return self._profile(user_id)

    def watchlist(self, user_id: str) -> list[uuid.UUID]:
        with self._lock:
            return list(self._watchlists.get(user_id, []))

    def set_watchlist(self, user_id: str, assets: Sequence[uuid.UUID]) -> list[uuid.UUID]:
        unique = _dedupe(assets)
        with self._lock:
            self._known(user_id)
            for a in unique:
                if a not in self.assets:
                    raise UnknownAssetError(a)
            self._watchlists[user_id] = unique
            return list(unique)

    def strategies(self, user_id: str) -> list[StoredStrategy]:
        with self._lock:
            own = [s for s in self._strategies.values() if s.owner == user_id]
        return sorted(own, key=lambda s: (s.created_at, str(s.public_id)))

    def strategy(self, public_id: uuid.UUID) -> StoredStrategy | None:
        with self._lock:
            return self._strategies.get(public_id)

    def create_strategy(
        self, user_id: str, name: str, definition: Mapping[str, Any]
    ) -> StoredStrategy:
        with self._lock:
            self._known(user_id)
            if sum(s.owner == user_id for s in self._strategies.values()) >= MAX_STRATEGIES:
                raise TooManyError
            s = StoredStrategy(uuid.uuid4(), user_id, name, dict(definition), self.clock())
            self._strategies[s.public_id] = s
            return s

    def update_strategy(
        self, user_id: str, public_id: uuid.UUID, name: str, definition: Mapping[str, Any]
    ) -> StoredStrategy | None:
        with self._lock:
            s = self._strategies.get(public_id)
            if s is None or s.owner != user_id:
                return None
            s = replace(s, name=name, definition=dict(definition))
            self._strategies[public_id] = s
            return s

    def delete_strategy(self, user_id: str, public_id: uuid.UUID) -> bool:
        with self._lock:
            s = self._strategies.get(public_id)
            if s is None or s.owner != user_id:
                return False
            del self._strategies[public_id]
            return True

    def delete_account(self, user_id: str) -> bool:
        with self._lock:
            if user_id not in self.users:
                return False
            self.users.discard(user_id)
            self._profiles.pop(user_id, None)
            self._public.pop(user_id, None)
            self._consents = [c for c in self._consents if c[0] != user_id]
            self._watchlists.pop(user_id, None)
            for k in [k for k, s in self._strategies.items() if s.owner == user_id]:
                del self._strategies[k]
            return True

    def is_blocked(self, user_id: str) -> bool:
        with self._lock:
            found = self._profiles.get(user_id)
            return found is not None and found.blocked

    def update_profile(self, user_id: str, changes: ProfileChanges) -> Profile:
        with self._lock:
            self._known(user_id)
            current = self._profile(user_id)
            values = {f: getattr(changes, f) for f in changes.fields}
            updated = replace(current, **values)
            self._profiles[user_id] = updated
            return updated

    def consents(self, user_id: str) -> list[Consent]:
        with self._lock:
            latest: dict[str, Consent] = {}
            for owner, c in self._consents:
                if owner == user_id:
                    latest[c.kind] = c
            return [latest[k] for k in sorted(latest)]

    def record_consent(self, user_id: str, kind: str, granted: bool) -> Consent:
        with self._lock:
            self._known(user_id)
            c = Consent(kind, CONSENTS[kind], granted, self.clock())
            self._consents.append((user_id, c))
            return c

    def audit(
        self, actor: str, action: str, target: str | None, details: Mapping[str, Any]
    ) -> None:
        with self._lock:
            self._audit_locked(actor, action, target, details)

    def audit_entries(self, before: int | None, limit: int) -> list[AuditEntry]:
        """Wpisy z publicznymi identyfikatorami kont (jak `_AUDIT_ENTRIES`)."""
        with self._lock:
            found = [e for e in self._audit if before is None or e.audit_id < before]

            def public(x: str | None) -> str | None:
                return str(self._public[x]) if x in self._public else x

            def email(x: str | None) -> str | None:
                if x is None or x not in self.users:
                    return None
                return self.emails.get(x, f"{x}@example.test")

            out = [
                replace(
                    e,
                    actor=public(e.actor) or e.actor,
                    target=public(e.target),
                    actor_email=email(e.actor),
                    target_email=email(e.target),
                )
                for e in found
            ]
        return sorted(out, key=lambda e: e.audit_id, reverse=True)[:limit]

    def _admin(self, user_id: str) -> AdminUser:
        p = self._profile(user_id)
        email = self.emails.get(user_id, f"{user_id}@example.test")
        return AdminUser(self._public[user_id], user_id, email, p.role, p.blocked, p.created_at)

    def _by_public(self, public_id: uuid.UUID) -> str | None:
        return next((u for u, p in self._public.items() if p == public_id), None)

    def list_users(self, after: uuid.UUID | None, limit: int) -> list[AdminUser]:
        with self._lock:
            found = sorted((self._admin(u) for u in self.users), key=lambda a: a.public_id)
        return [a for a in found if after is None or a.public_id > after][:limit]

    def admin_user(self, public_id: uuid.UUID) -> AdminUser | None:
        with self._lock:
            user_id = self._by_public(public_id)
            return None if user_id is None else self._admin(user_id)

    def _audit_locked(
        self, actor: str, action: str, target: str | None, details: Mapping[str, Any]
    ) -> None:
        entry = AuditEntry(len(self._audit) + 1, self.clock(), actor, action, target, details)
        self._audit.append(entry)

    def set_role(self, public_id: uuid.UUID, role: str, actor: str) -> AdminUser | None:
        """Rola konta innego niż administrator, z wpisem audytu w tej samej operacji."""
        with self._lock:
            user_id = self._by_public(public_id)
            if user_id is None or self._profile(user_id).role == "admin":
                return None
            before = self._profile(user_id).role
            self._profiles[user_id] = replace(self._profile(user_id), role=role)
            self._audit_locked(actor, "rola_zmieniona", user_id, {"z": before, "na": role})
            return self._admin(user_id)

    def set_blocked(self, public_id: uuid.UUID, blocked: bool, actor: str) -> AdminUser | None:
        with self._lock:
            user_id = self._by_public(public_id)
            if user_id is None or self._profile(user_id).role == "admin":
                return None
            self._profiles[user_id] = replace(self._profile(user_id), blocked=blocked)
            action = "konto_zablokowane" if blocked else "konto_odblokowane"
            self._audit_locked(actor, action, user_id, {})
            return self._admin(user_id)


# Bez UPDATE `user_id` i `public_id` w `profiles`: konto api nie może przepiąć profilu (i roli)
# na innego użytkownika (recenzja B, ustalenie 4); rola `admin` tylko w bazie (wyzwalacz 0020).
_PROFILE_INSERT = """
INSERT INTO profiles (user_id, public_id) VALUES (%(u)s, %(p)s)
ON CONFLICT (user_id) DO NOTHING
"""
_PROFILE = """
SELECT role, created_at, display_name, language, timezone, risk_profile, blocked_at IS NOT NULL,
       public_id
FROM profiles WHERE user_id = %(u)s
"""
_BLOCKED = "SELECT blocked_at IS NOT NULL FROM profiles WHERE user_id = %(u)s"
# Zmieniane kolumny profilu: tylko z tej listy (nazwy kolumn nie pochodzą od klienta).
_PROFILE_COLUMNS = ("display_name", "language", "timezone", "risk_profile")
_CONSENTS = """
SELECT DISTINCT ON (kind) kind, version, granted, at FROM consents WHERE user_id = %(u)s
ORDER BY kind, consent_id DESC
"""
_RECORD_CONSENT = """
INSERT INTO consents (user_id, kind, version, granted) VALUES (%(u)s, %(k)s, %(v)s, %(g)s)
RETURNING kind, version, granted, at
"""
_AUDIT = """
INSERT INTO audit_log (actor, action, target, details) VALUES (%(a)s, %(c)s, %(t)s, %(d)s)
"""
# Identyfikatory kont w odpowiedzi: publiczne (`profiles.public_id`, jak lista administratora;
# recenzja panelu administratora, R1); wewnętrzny identyfikator Better Auth zostaje tylko
# w dzienniku (konto usunięte nie ma już profilu, więc wpis pokazuje surowy identyfikator).
_AUDIT_ENTRIES = """
SELECT a.audit_id, a.at, COALESCE(pa.public_id::text, a.actor), a.action,
       COALESCE(pt.public_id::text, a.target), a.details, ua.email, ut.email
FROM audit_log a
LEFT JOIN profiles pa ON pa.user_id = a.actor
LEFT JOIN profiles pt ON pt.user_id = a.target
LEFT JOIN "user" ua ON ua.id = a.actor
LEFT JOIN "user" ut ON ut.id = a.target
WHERE %(b)s::bigint IS NULL OR a.audit_id < %(b)s::bigint
ORDER BY a.audit_id DESC LIMIT %(l)s
"""
# Lista administratora obejmuje każde konto: brakujące profile zakładane jak przy `profile`.
_MISSING_PROFILES = """
INSERT INTO profiles (user_id, public_id)
SELECT u.id, gen_random_uuid() FROM "user" u
WHERE NOT EXISTS (SELECT 1 FROM profiles p WHERE p.user_id = u.id)
ON CONFLICT DO NOTHING
"""
_ADMIN_USERS = """
SELECT p.public_id, p.user_id, u.email, p.role, p.blocked_at IS NOT NULL, p.created_at
FROM profiles p JOIN "user" u ON u.id = p.user_id
WHERE %(a)s::uuid IS NULL OR p.public_id > %(a)s::uuid
ORDER BY p.public_id LIMIT %(l)s
"""
_ADMIN_USER = """
SELECT p.public_id, p.user_id, u.email, p.role, p.blocked_at IS NOT NULL, p.created_at
FROM profiles p JOIN "user" u ON u.id = p.user_id WHERE p.public_id = %(p)s
"""
# Konto administratora pomijane w SQL (recenzja 02 B, R4: bez wyścigu między sprawdzeniem
# w API a zapisem); stara rola z tej samej transakcji do wpisu audytu (R3).
_LOCK_TARGET = """
SELECT user_id, role FROM profiles WHERE public_id = %(p)s AND role <> 'admin' FOR UPDATE
"""
_SET_ROLE = """
UPDATE profiles SET role = %(r)s, updated_at = now()
WHERE public_id = %(p)s AND role <> 'admin' RETURNING user_id
"""
_SET_BLOCKED = """
UPDATE profiles
SET blocked_at = CASE WHEN %(b)s THEN coalesce(blocked_at, now()) END, updated_at = now()
WHERE public_id = %(p)s AND role <> 'admin' RETURNING user_id
"""
_WATCHLIST = """
SELECT a.public_id
FROM watchlists w
CROSS JOIN LATERAL unnest(w.asset_ids) WITH ORDINALITY AS x(asset_id, pos)
JOIN assets a ON a.asset_id = x.asset_id
WHERE w.user_id = %(u)s AND w.name = %(n)s
ORDER BY x.pos
"""
_ASSET_IDS = "SELECT public_id, asset_id FROM assets WHERE public_id = ANY(%(ids)s)"
_SET_WATCHLIST = """
INSERT INTO watchlists (public_id, user_id, name, asset_ids)
VALUES (%(p)s, %(u)s, %(n)s, %(a)s)
ON CONFLICT (user_id, name) DO UPDATE SET asset_ids = excluded.asset_ids
"""
_STRATEGIES = """
SELECT public_id, user_id, name, definition, created_at FROM strategies WHERE user_id = %(u)s
ORDER BY created_at, public_id
"""
_STRATEGY = """
SELECT public_id, user_id, name, definition, created_at FROM strategies WHERE public_id = %(p)s
"""
_COUNT = "SELECT count(*) FROM strategies WHERE user_id = %(u)s"
_USER = 'SELECT id FROM "user" WHERE id = %(u)s'
_LOCK_COUNT = "SELECT pg_advisory_xact_lock(hashtextextended('strategies:' || %(u)s, 0))"
_CREATE = """
INSERT INTO strategies (public_id, user_id, name, definition)
VALUES (%(p)s, %(u)s, %(n)s, %(d)s)
RETURNING public_id, user_id, name, definition, created_at
"""
_UPDATE = """
UPDATE strategies SET name = %(n)s, definition = %(d)s
WHERE public_id = %(p)s AND user_id = %(u)s
RETURNING public_id, user_id, name, definition, created_at
"""
_DELETE = "DELETE FROM strategies WHERE public_id = %(p)s AND user_id = %(u)s"
_DELETE_USER = 'DELETE FROM "user" WHERE id = %(u)s'


def _strategy(row: tuple[Any, ...]) -> StoredStrategy:
    return StoredStrategy(row[0], row[1], row[2], row[3], row[4])


def _profile_row(row: tuple[Any, ...]) -> Profile:
    return Profile(row[0], row[1], row[2], row[3], row[4], row[5], bool(row[6]), row[7])


def _admin_row(row: tuple[Any, ...]) -> AdminUser:
    return AdminUser(row[0], row[1], row[2], row[3], bool(row[4]), row[5])


def _cut(conn: psycopg.Connection[Any]) -> None:
    """Zamknij gniazdo wiszącego połączenia z innego wątku (`shutdown` działa na samym gnieździe,
    więc oczekiwanie w libpq kończy się błędem); błędy pomijane (połączenie już zamknięte)."""
    try:
        fd = conn.fileno()
    except (psycopg.Error, ValueError, OSError):
        return
    try:
        with socket.socket(fileno=os.dup(fd)) as sock:
            sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        return


class PostgresAccountStore:
    """Jedno połączenie, operacje szeregowane blokadą (każda w swojej transakcji)."""

    def __init__(
        self, connect: Callable[[], psycopg.Connection[Any]], watchdog_s: float = WATCHDOG_S
    ) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()
        self._watchdog_s = watchdog_s

    @classmethod
    def from_url(cls, url: str, password: str | None = None) -> PostgresAccountStore:
        """`password` osobno od adresu: proces api ma już `PGPASSWORD` konta `goatcash_api`."""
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

    def _run[T](
        self,
        work: Callable[[psycopg.Connection[Any]], T],
        fk_error: type[Exception] = UnknownUserError,
    ) -> T:
        # Kolejka do jedynego połączenia z limitem czasu (recenzja 02 B, R1): zawieszona baza
        # nie wyczerpuje puli wątków API, zapytanie dostaje 503 (OperationalError).
        if not self._lock.acquire(timeout=LOCK_TIMEOUT_S):
            raise psycopg.OperationalError("magazyn kont zajęty")
        try:
            return self._run_locked(work, fk_error)
        finally:
            self._lock.release()

    def _run_locked[T](
        self,
        work: Callable[[psycopg.Connection[Any]], T],
        fk_error: type[Exception],
    ) -> T:
        if self._conn is None or self._conn.closed or self._conn.broken:
            self._conn = self._connect()
        conn = self._conn
        watchdog = threading.Timer(self._watchdog_s, _cut, args=(conn,))
        watchdog.daemon = True
        watchdog.start()
        try:
            with conn.transaction():
                return work(conn)
        except psycopg.OperationalError:
            self._conn = None
            raise
        except psycopg.errors.ForeignKeyViolation as exc:
            raise fk_error from exc
        finally:
            watchdog.cancel()

    @staticmethod
    def _require_user(conn: psycopg.Connection[Any], user_id: str) -> None:
        if conn.execute(_USER, {"u": user_id}).fetchone() is None:
            raise UnknownUserError

    def profile(self, user_id: str) -> Profile:
        def work(conn: psycopg.Connection[Any]) -> Profile:
            conn.execute(_PROFILE_INSERT, {"u": user_id, "p": uuid.uuid4()})
            row = conn.execute(_PROFILE, {"u": user_id}).fetchone()
            if row is None:  # pragma: no cover - wiersz wstawiony albo istniał w tej transakcji
                raise UnknownUserError
            return _profile_row(row)

        return self._run(work)

    def watchlist(self, user_id: str) -> list[uuid.UUID]:
        return self._run(
            lambda c: [r[0] for r in c.execute(_WATCHLIST, {"u": user_id, "n": WATCHLIST_NAME})]
        )

    def set_watchlist(self, user_id: str, assets: Sequence[uuid.UUID]) -> list[uuid.UUID]:
        unique = _dedupe(assets)

        def work(conn: psycopg.Connection[Any]) -> list[uuid.UUID]:
            self._require_user(conn, user_id)
            rows = conn.execute(_ASSET_IDS, {"ids": unique}).fetchall() if unique else []
            found: dict[uuid.UUID, int] = {r[0]: r[1] for r in rows}
            for a in unique:
                if a not in found:
                    raise UnknownAssetError(a)
            params: dict[str, object] = {
                "p": uuid.uuid4(),
                "u": user_id,
                "n": WATCHLIST_NAME,
                "a": [found[a] for a in unique],
            }
            conn.execute(_SET_WATCHLIST, params)
            return unique

        return self._run(work)

    def strategies(self, user_id: str) -> list[StoredStrategy]:
        return self._run(lambda c: [_strategy(r) for r in c.execute(_STRATEGIES, {"u": user_id})])

    def strategy(self, public_id: uuid.UUID) -> StoredStrategy | None:
        def work(conn: psycopg.Connection[Any]) -> StoredStrategy | None:
            row = conn.execute(_STRATEGY, {"p": public_id}).fetchone()
            return None if row is None or row[1] is None else _strategy(row)

        return self._run(work)

    def create_strategy(
        self, user_id: str, name: str, definition: Mapping[str, Any]
    ) -> StoredStrategy:
        def work(conn: psycopg.Connection[Any]) -> StoredStrategy:
            self._require_user(conn, user_id)
            conn.execute(_LOCK_COUNT, {"u": user_id})  # równoległe zapisy liczone razem
            count = conn.execute(_COUNT, {"u": user_id}).fetchone()
            if count is not None and count[0] >= MAX_STRATEGIES:
                raise TooManyError
            params = {"p": uuid.uuid4(), "u": user_id, "n": name, "d": Jsonb(dict(definition))}
            row = conn.execute(_CREATE, params).fetchone()
            if row is None:  # pragma: no cover - INSERT … RETURNING zawsze zwraca wiersz
                raise UnknownUserError
            return _strategy(row)

        return self._run(work)

    def update_strategy(
        self, user_id: str, public_id: uuid.UUID, name: str, definition: Mapping[str, Any]
    ) -> StoredStrategy | None:
        params = {"p": public_id, "u": user_id, "n": name, "d": Jsonb(dict(definition))}

        def work(conn: psycopg.Connection[Any]) -> StoredStrategy | None:
            row = conn.execute(_UPDATE, params).fetchone()
            return None if row is None else _strategy(row)

        return self._run(work)

    def delete_strategy(self, user_id: str, public_id: uuid.UUID) -> bool:
        return self._run(lambda c: c.execute(_DELETE, {"p": public_id, "u": user_id}).rowcount == 1)

    def delete_account(self, user_id: str) -> bool:
        return self._run(
            lambda c: c.execute(_DELETE_USER, {"u": user_id}).rowcount == 1,
            fk_error=AccountDeletionBlockedError,
        )

    def is_blocked(self, user_id: str) -> bool:
        def work(conn: psycopg.Connection[Any]) -> bool:
            row = conn.execute(_BLOCKED, {"u": user_id}).fetchone()
            return row is not None and bool(row[0])

        return self._run(work)

    def update_profile(self, user_id: str, changes: ProfileChanges) -> Profile:
        columns = [c for c in _PROFILE_COLUMNS if c in changes.fields]

        def work(conn: psycopg.Connection[Any]) -> Profile:
            self._require_user(conn, user_id)
            conn.execute(_PROFILE_INSERT, {"u": user_id, "p": uuid.uuid4()})
            if columns:
                sets = sql.SQL(", ").join(
                    sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c))
                    for c in columns
                )
                query = sql.SQL(
                    "UPDATE profiles SET {}, updated_at = now() WHERE user_id = %(u)s"
                ).format(sets)
                params: dict[str, object] = {c: getattr(changes, c) for c in columns}
                params["u"] = user_id
                conn.execute(query, params)
            row = conn.execute(_PROFILE, {"u": user_id}).fetchone()
            if row is None:  # pragma: no cover - profil założony wyżej
                raise UnknownUserError
            return _profile_row(row)

        return self._run(work)

    def consents(self, user_id: str) -> list[Consent]:
        return self._run(
            lambda c: [
                Consent(r[0], r[1], r[2], r[3]) for r in c.execute(_CONSENTS, {"u": user_id})
            ]
        )

    def record_consent(self, user_id: str, kind: str, granted: bool) -> Consent:
        params = {"u": user_id, "k": kind, "v": CONSENTS[kind], "g": granted}

        def work(conn: psycopg.Connection[Any]) -> Consent:
            row = conn.execute(_RECORD_CONSENT, params).fetchone()
            if row is None:  # pragma: no cover - INSERT … RETURNING zawsze zwraca wiersz
                raise UnknownUserError
            return Consent(row[0], row[1], row[2], row[3])

        return self._run(work)

    def audit(
        self, actor: str, action: str, target: str | None, details: Mapping[str, Any]
    ) -> None:
        params = {"a": actor, "c": action, "t": target, "d": Jsonb(dict(details))}
        self._run(lambda c: c.execute(_AUDIT, params))

    def audit_entries(self, before: int | None, limit: int) -> list[AuditEntry]:
        params = {"b": before, "l": min(limit, MAX_AUDIT_PAGE)}
        return self._run(
            lambda c: [
                AuditEntry(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7])
                for r in c.execute(_AUDIT_ENTRIES, params)
            ]
        )

    def list_users(self, after: uuid.UUID | None, limit: int) -> list[AdminUser]:
        def work(conn: psycopg.Connection[Any]) -> list[AdminUser]:
            conn.execute(_MISSING_PROFILES)
            params = {"a": after, "l": min(limit, MAX_USERS_PAGE)}
            return [_admin_row(r) for r in conn.execute(_ADMIN_USERS, params)]

        return self._run(work)

    def admin_user(self, public_id: uuid.UUID) -> AdminUser | None:
        def work(conn: psycopg.Connection[Any]) -> AdminUser | None:
            row = conn.execute(_ADMIN_USER, {"p": public_id}).fetchone()
            return None if row is None else _admin_row(row)

        return self._run(work)

    def set_role(self, public_id: uuid.UUID, role: str, actor: str) -> AdminUser | None:
        """Rola konta innego niż administrator; wpis audytu w tej samej transakcji (zmiana
        bez śladu nie jest możliwa)."""

        def work(conn: psycopg.Connection[Any]) -> AdminUser | None:
            target = conn.execute(_LOCK_TARGET, {"p": public_id}).fetchone()
            if target is None:
                return None
            conn.execute(_SET_ROLE, {"r": role, "p": public_id})
            details = Jsonb({"z": target[1], "na": role})
            params = {"a": actor, "c": "rola_zmieniona", "t": target[0], "d": details}
            conn.execute(_AUDIT, params)
            row = conn.execute(_ADMIN_USER, {"p": public_id}).fetchone()
            return None if row is None else _admin_row(row)

        return self._run(work)

    def set_blocked(self, public_id: uuid.UUID, blocked: bool, actor: str) -> AdminUser | None:
        def work(conn: psycopg.Connection[Any]) -> AdminUser | None:
            target = conn.execute(_LOCK_TARGET, {"p": public_id}).fetchone()
            if target is None:
                return None
            conn.execute(_SET_BLOCKED, {"b": blocked, "p": public_id})
            action = "konto_zablokowane" if blocked else "konto_odblokowane"
            conn.execute(_AUDIT, {"a": actor, "c": action, "t": target[0], "d": Jsonb({})})
            row = conn.execute(_ADMIN_USER, {"p": public_id}).fetchone()
            return None if row is None else _admin_row(row)

        return self._run(work)

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
