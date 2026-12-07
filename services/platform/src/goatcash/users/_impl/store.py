"""Dane konta użytkownika: profil, obserwowane aktywa i zapisane strategie (G6p2).

Każda operacja dostaje identyfikator użytkownika z tokena (`sub`), nigdy od klienta.
Strategię po publicznym identyfikatorze czyta `strategy` bez zawężenia do użytkownika:
właściciela sprawdza zależność `require_owner` w API (jedno miejsce, testy IDOR i mutacje),
a zmiana i usunięcie mają dodatkowo `user_id` w warunku zapytania (obrona w głąb).

`PostgresAccountStore` łączy się kontem `goatcash_users` (DML tylko na `profiles`,
`watchlists`, `strategies`, DELETE i odczyt `id` w `"user"`, odczyt identyfikatorów
aktywów; `ensure-writer-role.sh users`). Usunięcie wiersza `"user"` kasuje kaskadowo sesje,
konta OAuth, profil, obserwowane, strategie i backtesty (wszystkie klucze obce do `"user"`
mają `ON DELETE CASCADE`; test w `test_account_db.py`).
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg
from psycopg.types.json import Jsonb

MAX_WATCHLIST = 20
MAX_STRATEGIES = 50
WATCHLIST_NAME = "obserwowane"
STATEMENT_TIMEOUT_MS = 5000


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


@dataclass(frozen=True, slots=True)
class Profile:
    role: str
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
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _known(self, user_id: str) -> None:
        if user_id not in self.users:
            raise UnknownUserError

    def profile(self, user_id: str) -> Profile:
        with self._lock:
            self._known(user_id)
            return self._profiles.setdefault(user_id, Profile("user", self.clock()))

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
            self._watchlists.pop(user_id, None)
            for k in [k for k, s in self._strategies.items() if s.owner == user_id]:
                del self._strategies[k]
            return True


# Bez UPDATE na `profiles`: konto api nie może przepiąć profilu (i roli) na innego
# użytkownika (recenzja B, ustalenie 4).
_PROFILE_INSERT = """
INSERT INTO profiles (user_id, public_id) VALUES (%(u)s, %(p)s)
ON CONFLICT (user_id) DO NOTHING
"""
_PROFILE = "SELECT role, created_at FROM profiles WHERE user_id = %(u)s"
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


class PostgresAccountStore:
    """Jedno połączenie, operacje szeregowane blokadą (każda w swojej transakcji)."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()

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
        with self._lock:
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
                raise fk_error from exc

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
            return Profile(row[0], row[1])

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

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
