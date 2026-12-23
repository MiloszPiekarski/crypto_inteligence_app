"""Konta na prawdziwym Postgresie (G6p2, `make auth-account-delete-test` i `auth-owner-test`).

- konto `goatcash_users` zakłada prawdziwy `ensure-writer-role.sh users`; API łączy się nim
  (`PostgresAccountStore`): ten sam zestaw testów co na magazynie w pamięci (CRUD, 0 IDOR);
- konto nie czyta nazw, sesji, kont OAuth (e-mail tylko dla listy administratora, od E13
  także potwierdzenie e-maila dla kanału alertów), danych rynkowych poza identyfikatorami
  i symbolami aktywów, treści zdarzeń alertów spoza skrzynki ani tabel bota, nie usuwa sesji
  wprost, nie zmienia ani nie usuwa wpisów audytu i zgód, nie przepina profilu i nie eskaluje;
- **każdy** klucz obcy do `"user"` (w każdym schemacie, lista z katalogu) ma `ON DELETE
  CASCADE`; po `DELETE /v1/me` w żadnej tabeli z takim kluczem nie zostaje wiersz
  użytkownika (sesje, konta OAuth, profil, obserwowane, strategie, backtesty strategii,
  kanały i reguły alertów), a dane drugiego użytkownika zostają bez zmian;
- **przechodnio** (recenzja B, ustalenie 7): każda ścieżka kluczy obcych do `"user"` ma
  kaskadę, poza jawną listą `NO_CASCADE` (tabele bota, produkt); konto z historią bota
  dostaje 409 (nie 500), dane zostają bez zmian;
- magazyn: zmiana i usunięcie strategii z cudzym `user_id` nic nie robi, limit 50 strategii
  trzyma się przy dwóch połączeniach naraz (blokada doradcza), profilu nie da się przepiąć
  (`UPDATE profiles` zabroniony; ustalenie 4).
Marker `db` (Docker). Lokalnie bez Dockera: `GOATCASH_TEST_DB_URL`.
"""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import auth_data as ad
import psycopg
import pytest
import test_api_account as ta
import test_api_admin as tadm
from alembic import command
from alembic.config import Config
from api_data import backtest_data, clock, reader
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

from goatcash.http_api.app import create_app
from goatcash.users.api import MAX_STRATEGIES, PostgresAccountStore, TooManyError

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = ROOT / "services/platform"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
KEYS = ta.KEYS
CAROL = "u-carol-0003"


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        yield url
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as conn:
            for symbol, name in (("BTC", "Bitcoin"), ("ETH", "Ethereum"), ("SOL", "Solana"),
                                 ("DOGE", "Dogecoin")):  # fmt: skip
                conn.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (symbol, name))
        yield url


@pytest.fixture(scope="module")
def users_url(db_url: str, tmp_path_factory: pytest.TempPathFactory) -> str:
    return writer_account(db_url, tmp_path_factory.mktemp("compose"), "users")


def admin(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


def add_user(db_url: str, user_id: str) -> None:
    admin(
        db_url,
        'INSERT INTO "user" (id, name, email) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING',
        (user_id, user_id, f"{user_id}@example.test"),
    )


@pytest.fixture
def pg_client(db_url: str, users_url: str) -> Iterator[ad.Api]:
    admin(db_url, 'DELETE FROM "user"')
    for u in (ad.ALICE, ad.BOB):
        add_user(db_url, u)
    store = PostgresAccountStore.from_url(users_url)
    app = create_app(
        reader(),
        backtest_data=backtest_data(),
        clock=clock,
        verifier=ad.verifier(ad.JwksSource([KEYS])),
        accounts=store,
    )
    yield ad.Api(app)
    store.close()


def test_crud_and_watchlist_on_postgres(pg_client: ad.Api) -> None:
    ta.test_strategy_crud(pg_client)
    ta.test_watchlist_roundtrip_keeps_order_and_drops_duplicates(pg_client)
    ta.test_watchlist_rejects_unknown_asset_and_too_many(pg_client)
    ta.test_create_returns_location(pg_client)
    me = pg_client.get("/v1/me", headers=ta.A).json()
    assert me["role"] == "user"


def test_strategy_limit_on_postgres(pg_client: ad.Api) -> None:
    ta.test_strategy_limit_is_409(pg_client)


def test_zero_idor_on_postgres(pg_client: ad.Api) -> None:
    assert ta.idor_violations(pg_client) == []


def test_token_of_unknown_user_cannot_write(pg_client: ad.Api) -> None:
    ghost = ad.bearer(ad.token(KEYS, "u-nie-istnieje"))
    assert pg_client.get("/v1/me", headers=ghost).status_code == 401
    assert (
        pg_client.post("/v1/me/strategies", json=ad.strategy_body(), headers=ghost).status_code
        == 401
    )
    body = {"assets": [str(ad.ASSETS[0])]}
    assert pg_client.put("/v1/me/watchlist", json=body, headers=ghost).status_code == 401


@pytest.mark.parametrize(
    "sql",
    [
        'SELECT name FROM "user"',
        "SELECT token FROM session",
        'SELECT "accessToken" FROM account',
        'SELECT "privateKey" FROM jwks',
        "DELETE FROM session",
        "DELETE FROM account",
        'UPDATE "user" SET email = %s',
        'INSERT INTO "user" (id, name, email) VALUES (%s, %s, %s)',
        "UPDATE profiles SET user_id = 'u-bob-0002'",
        "UPDATE profiles SET public_id = gen_random_uuid()",
        "UPDATE audit_log SET action = 'x'",
        "DELETE FROM audit_log",
        "TRUNCATE audit_log",
        "UPDATE consents SET granted = true",
        "DELETE FROM consents",
        'UPDATE "user" SET "emailVerified" = true',
        "SELECT name FROM assets",
        "SELECT * FROM candles_ref",
        "SELECT * FROM evidence",
        # alerty E13: odczyt i zmiany tylko tam, gdzie zapisuje API (`test_api_alerts_db.py`)
        "SELECT payload FROM alert_events",
        "SELECT dedup_key FROM alert_events",
        "SELECT * FROM deliveries",
        "SELECT state FROM alert_rule_state",
        "UPDATE alert_events SET messages = '{}'",
        "DELETE FROM alert_events",
        "UPDATE alert_rules SET user_id = 'u-bob-0002'",
        "UPDATE alert_rules SET asset_id = 1",
        "UPDATE notification_channels SET address = 'x'",
        "UPDATE notification_channels SET user_id = 'u-bob-0002'",
        "INSERT INTO alert_rule_state (alert_rule_id, state) VALUES (1, '{}')",
        "UPDATE telegram_link_codes SET user_id = 'u-bob-0002'",
        "UPDATE telegram_link_codes SET used_at = NULL",  # kod zużywa tylko worker (W4)
        "DELETE FROM telegram_link_codes",
        "DELETE FROM alert_settings",
        "UPDATE deliveries SET status = 'sent'",
        "SELECT api_key_enc FROM bot.exchange_connections",
        "TRUNCATE strategies",
        "DELETE FROM watchlists",
        "SET ROLE goatcash_app",
        "CREATE TABLE e_x (x int)",
    ],
)
def test_users_account_has_no_other_access(users_url: str, sql: str) -> None:
    params = ("x", "x", "x@x")[: sql.count("%s")] or None
    with (
        psycopg.connect(users_url, autocommit=True) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute(sql, params)  # type: ignore[arg-type]


def references_to_user(db_url: str) -> list[tuple[str, str, str]]:
    """(tabela, kolumna, akcja przy usunięciu) każdego klucza obcego do `public."user"`."""
    rows = admin(
        db_url,
        """
        SELECT quote_ident(n.nspname) || '.' || quote_ident(c.relname), a.attname, con.confdeltype
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = con.conkey[1]
        WHERE con.contype = 'f' AND con.confrelid = 'public."user"'::regclass
        ORDER BY 1, 2
        """,
    )
    return [(str(t), str(c), str(d)) for t, c, d in rows]


def test_every_reference_to_user_cascades(db_url: str) -> None:
    refs = references_to_user(db_url)
    assert len(refs) >= 8  # session, account, two_factor, passkey, profiles, watchlists, …
    assert [r for r in refs if r[2] != "c"] == []


def _rows_of(db_url: str, user_id: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for table, column, _ in references_to_user(db_url):
        sql = f'SELECT count(*) FROM {table} WHERE "{column}" = %s'  # noqa: S608 (nazwy z katalogu)
        out[f"{table}.{column}"] = int(admin(db_url, sql, (user_id,))[0][0])
    out["user"] = int(admin(db_url, 'SELECT count(*) FROM "user" WHERE id = %s', (user_id,))[0][0])
    return out


def _fill(db_url: str, client: ad.Api, user_id: str) -> None:
    """Dane użytkownika w każdej tabeli, którą da się wypełnić w ścieżce pracy."""
    who = ad.bearer(ad.token(KEYS, user_id))
    assert client.get("/v1/me", headers=who).status_code == 200
    assert (
        client.put(
            "/v1/me/watchlist", json={"assets": [str(ad.ASSETS[0])]}, headers=who
        ).status_code
        == 200
    )
    sid = client.post("/v1/me/strategies", json=ad.strategy_body(), headers=who).json()["id"]
    admin(
        db_url,
        'INSERT INTO session (id, "expiresAt", token, "userId") '
        "VALUES (%s, now() + interval '1 day', %s, %s)",
        (f"s-{user_id}", f"t-{user_id}", user_id),
    )
    admin(
        db_url,
        'INSERT INTO account (id, "accountId", "providerId", "userId", "idToken") '
        "VALUES (%s, %s, %s, %s, %s)",
        (f"a-{user_id}", f"google-{user_id}", "google", user_id, "id-token"),
    )
    backtest = uuid.uuid4()
    BACKTESTS.setdefault(user_id, []).append(backtest)
    admin(
        db_url,
        "INSERT INTO backtests "
        "(public_id, strategy_id, period_from, period_to, status, code_version) "
        "SELECT %s, strategy_id, now() - interval '1 day', now(), 'done', 'test' "
        "FROM strategies WHERE public_id = %s",
        (backtest, sid),
    )
    admin(
        db_url,
        "INSERT INTO notification_channels (public_id, user_id, kind, address) "
        "VALUES (%s, %s, 'email', %s)",
        (uuid.uuid4(), user_id, f"{user_id}@example.test"),
    )
    admin(
        db_url,
        "INSERT INTO alert_rules (public_id, user_id, condition) "
        'VALUES (%s, %s, \'{"type": "flip"}\')',  # kształt warunku: migracja 0026
        (uuid.uuid4(), user_id),
    )


def _backtests_of(db_url: str, user_id: str) -> int:
    """Backtesty po zapamiętanych identyfikatorach (nie przez JOIN ze strategiami, które po
    usunięciu konta i tak znikają; recenzja B, ustalenie 13)."""
    ids = BACKTESTS.get(user_id, [])
    return int(
        admin(db_url, "SELECT count(*) FROM backtests WHERE public_id = ANY(%s)", (ids,))[0][0]
    )


BACKTESTS: dict[str, list[uuid.UUID]] = {}


def test_account_deletion_removes_all_user_data(db_url: str, pg_client: ad.Api) -> None:
    add_user(db_url, CAROL)
    for u in (ad.ALICE, CAROL):
        _fill(db_url, pg_client, u)
    before = _rows_of(db_url, ad.ALICE)
    filled = {k for k, v in before.items() if v > 0}
    expected = {
        "public.session.userId",
        "public.account.userId",
        "public.profiles.user_id",
        "public.watchlists.user_id",
        "public.strategies.user_id",
        "public.notification_channels.user_id",
        "public.alert_rules.user_id",
    }
    assert expected <= filled
    assert _backtests_of(db_url, ad.ALICE) == 1
    carol_before = _rows_of(db_url, CAROL)

    assert pg_client.delete("/v1/me", headers=ta.A).status_code == 204

    after = _rows_of(db_url, ad.ALICE)
    assert after == dict.fromkeys(after, 0)
    assert _backtests_of(db_url, ad.ALICE) == 0
    assert _rows_of(db_url, CAROL) == carol_before
    assert _backtests_of(db_url, CAROL) == 1
    assert pg_client.get("/v1/me", headers=ta.A).status_code == 401


# Krawędzie kluczy obcych bez kaskady na ścieżce do `"user"` (jawna lista, produkt: historia
# zleceń bota wskazuje konfigurację bota; decyzja o retencji przy module bota, E14).
NO_CASCADE = {
    "bot.bot_configs.connection_id",  # obie tabele kaskadują z "user" w tym samym DELETE
    "bot.order_intents.bot_config_id",
    "bot.orders.intent_id",
    "bot.fills.order_id",
    "bot.positions.bot_config_id",
    "bot.bot_events.bot_config_id",
    "bot.bot_events.order_id",
}


def fk_edges(db_url: str) -> list[tuple[str, str, str, str]]:
    """(tabela, kolumna, tabela docelowa, akcja) wszystkich kluczy obcych w bazie."""
    rows = admin(
        db_url,
        """
        SELECT c.oid::regclass::text, a.attname, con.confrelid::regclass::text, con.confdeltype
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = con.conkey[1]
        WHERE con.contype = 'f'
        """,
    )
    return [(str(t), str(c), str(r), str(d)) for t, c, r, d in rows]


def test_every_path_to_user_cascades_except_documented(db_url: str) -> None:
    edges = fk_edges(db_url)
    reached = {'"user"'}
    found: set[str] = set()
    changed = True
    while changed:
        changed = False
        for table, column, target, action in edges:
            if target in reached:
                if action != "c":
                    found.add(f"{table}.{column}")
                if table not in reached:
                    reached.add(table)
                    changed = True
    assert found <= NO_CASCADE, found - NO_CASCADE
    assert all(name.startswith("bot.") for name in found)


def test_account_with_bot_history_is_409_and_unchanged(db_url: str, pg_client: ad.Api) -> None:
    _fill(db_url, pg_client, ad.ALICE)
    conn_id = admin(
        db_url,
        "INSERT INTO bot.exchange_connections (public_id, user_id, exchange, label, api_key_enc, "
        "api_secret_enc, dek_enc, key_fingerprint, permissions) VALUES "
        "(%s, %s, 'okx', 'x', '\\x00', '\\x00', '\\x00', 'f', '{read}') "
        "RETURNING connection_id",
        (uuid.uuid4(), ad.ALICE),
    )[0][0]
    cfg = admin(
        db_url,
        "INSERT INTO bot.bot_configs (public_id, user_id, connection_id, mode, policy, limits) "
        "VALUES (%s, %s, %s, 'paper', '{}', '{}') RETURNING bot_config_id",
        (uuid.uuid4(), ad.ALICE, conn_id),
    )[0][0]
    instrument = admin(
        db_url,
        "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
        "SELECT 'okx', 'BTC-ETH', 'spot', min(asset_id), max(asset_id) FROM assets "
        "ON CONFLICT (exchange, symbol, kind) DO UPDATE SET active = true "
        "RETURNING instrument_id",
    )
    admin(
        db_url,
        "INSERT INTO bot.order_intents (public_id, bot_config_id, instrument_id, side, quantity, "
        "order_type, stop_loss, status) VALUES (%s, %s, %s, 'buy', 1, 'market', 1, 'new')",
        (uuid.uuid4(), cfg, instrument[0][0]),
    )
    before = _rows_of(db_url, ad.ALICE)
    r = pg_client.delete("/v1/me", headers=ta.A)
    assert r.status_code == 409, r.text
    assert r.headers["content-type"] == "application/problem+json"
    assert _rows_of(db_url, ad.ALICE) == before
    admin(db_url, "DELETE FROM bot.order_intents")


def test_store_ignores_foreign_user_id(db_url: str, users_url: str, pg_client: ad.Api) -> None:
    created = pg_client.post("/v1/me/strategies", json=ad.strategy_body(), headers=ta.B).json()
    sid = uuid.UUID(created["id"])
    store = PostgresAccountStore.from_url(users_url)
    try:
        assert store.update_strategy(ad.ALICE, sid, "przejęta", {"type": "buy_and_hold"}) is None
        assert store.delete_strategy(ad.ALICE, sid) is False
    finally:
        store.close()
    assert pg_client.get(f"/v1/me/strategies/{sid}", headers=ta.B).json() == created


def test_strategy_limit_holds_across_connections(
    db_url: str, users_url: str, pg_client: ad.Api
) -> None:
    """Limit 50 przy równoległych zapisach z osobnych połączeń (procesy api): wyzwalacz
    z `pg_sleep` poszerza okno między policzeniem a zatwierdzeniem, bariera startuje wątki
    razem. Bez blokady doradczej (`_LOCK_COUNT`) przechodzi więcej niż 50 (recenzja B,
    ustalenie 13: wcześniejsza wersja testu nie wykrywała usunięcia blokady)."""
    pg_client.get("/v1/me", headers=ta.A)
    stores = [PostgresAccountStore.from_url(users_url) for _ in range(4)]
    for i in range(MAX_STRATEGIES - 2):
        stores[0].create_strategy(ad.ALICE, f"s{i}", {"type": "buy_and_hold"})
    admin(
        db_url,
        "CREATE OR REPLACE FUNCTION slow_insert() RETURNS trigger LANGUAGE plpgsql AS "
        "$$ BEGIN PERFORM pg_sleep(0.3); RETURN NEW; END $$",
    )
    admin(db_url, "CREATE TRIGGER slow BEFORE INSERT ON strategies "
                  "FOR EACH ROW EXECUTE FUNCTION slow_insert()")  # fmt: skip
    results: list[bool] = []
    lock = threading.Lock()
    barrier = threading.Barrier(len(stores))

    def work(store: PostgresAccountStore) -> None:
        barrier.wait()
        try:
            store.create_strategy(ad.ALICE, "wyścig", {"type": "buy_and_hold"})
            ok = True
        except TooManyError:
            ok = False
        with lock:
            results.append(ok)

    try:
        threads = [threading.Thread(target=work, args=(s,)) for s in stores]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        admin(db_url, "DROP TRIGGER slow ON strategies")
    assert sum(results) == 2
    assert len(stores[0].strategies(ad.ALICE)) == MAX_STRATEGIES
    for s in stores:
        s.close()


# --- pełny E6 (rozmowa 02): profil, zgody, role, blokada, audyt na Postgresie ---------------


def make_db_admin(db_url: str, client: ad.Api) -> dict[str, str]:
    """Administrator jak na stagingu: rolę nadaje właściciel bazy (krok z runbooka)."""
    add_user(db_url, ad.ADMIN)
    token = ad.bearer(ad.token(KEYS, ad.ADMIN, amr="totp"))
    assert client.get("/v1/me", headers=token).status_code == 200
    admin(db_url, "UPDATE profiles SET role = 'admin' WHERE user_id = %s", (ad.ADMIN,))
    return token


def test_admin_flows_on_postgres(db_url: str, pg_client: ad.Api) -> None:
    root = make_db_admin(db_url, pg_client)
    assert pg_client.get("/v1/me", headers=root).json()["role"] == "admin"
    users = pg_client.get("/v1/admin/users", headers=root).json()["items"]
    by_email = {u["email"]: u for u in users}
    assert set(by_email) >= {f"{u}@example.test" for u in (ad.ALICE, ad.BOB, ad.ADMIN)}
    bob = by_email[f"{ad.BOB}@example.test"]["id"]
    r = pg_client.put(f"/v1/admin/users/{bob}/role", json={"role": "pro_tester"}, headers=root)
    assert r.json()["role"] == "pro_tester"
    r = pg_client.put(f"/v1/admin/users/{bob}/block", json={"blocked": True}, headers=root)
    assert r.json()["blocked"] is True
    blocked_put = pg_client.put("/v1/me/watchlist", json={"assets": []}, headers=ta.B)
    assert blocked_put.status_code == 403
    # odczyt własnych danych zostaje (RODO: podgląd i kopia danych)
    assert pg_client.get("/v1/me/watchlist", headers=ta.B).status_code == 200
    assert pg_client.get("/v1/me", headers=ta.B).json()["blocked"] is True
    pg_client.put(f"/v1/admin/users/{bob}/block", json={"blocked": False}, headers=root)
    assert pg_client.get("/v1/me", headers=ta.B).json()["role"] == "pro_tester"
    me = by_email[f"{ad.ADMIN}@example.test"]["id"]
    assert (
        pg_client.put(f"/v1/admin/users/{me}/role", json={"role": "user"}, headers=root).status_code
        == 409
    )
    for method, path in tadm.admin_operations(pg_client):
        url = path.replace("{user_id}", bob)
        body = {"role": "user"} if url.endswith("/role") else {"blocked": True}
        assert pg_client.request(method, url, headers=ta.A, json=body).status_code == 403
    assert pg_client.get("/v1/me", headers=ta.B).status_code == 200
    items = pg_client.get("/v1/admin/audit", headers=root).json()["items"]
    actions = [e["action"] for e in items]
    assert actions[:3] == ["konto_odblokowane", "konto_zablokowane", "rola_zmieniona"]
    # publiczne identyfikatory kont jak na liście administratora (recenzja panelu, R1)
    assert {e["target"] for e in items[:3]} == {bob}
    assert {e["actor"] for e in items[:3]} == {me}
    # bieżące e-maile kont przy odczycie (złączenie z "user"; prawo SELECT konta api)
    assert {e["actor_email"] for e in items[:3]} == {f"{ad.ADMIN}@example.test"}
    assert {e["target_email"] for e in items[:3]} == {f"{ad.BOB}@example.test"}
    # wiersze w bazie bez e-maili (złączenie tylko przy odczycie; recenzja N1)
    stored = admin(db_url, "SELECT actor, target, details::text FROM audit_log")
    assert stored
    assert "@" not in str(stored)
    # konto usunięte: wpisy o nim bez e-maila, zostaje sam identyfikator (recenzja N2)
    assert pg_client.delete("/v1/me", headers=ta.B).status_code == 204
    after = pg_client.get("/v1/admin/audit", headers=root).json()["items"]
    about_bob = [e for e in after if e["target"] == ad.BOB]
    assert about_bob
    assert all(e["target_email"] is None for e in about_bob)


def test_profile_and_consents_on_postgres(pg_client: ad.Api) -> None:
    tadm.test_profile_patch_changes_only_given_fields(_EnvView(pg_client))  # type: ignore[arg-type]
    tadm.test_consents_with_version_and_history(_EnvView(pg_client))  # type: ignore[arg-type]


class _EnvView:
    """Widok `test_api_admin.Env` z klientem na Postgresie (testy profilu i zgód)."""

    def __init__(self, client: ad.Api) -> None:
        self.client = client


def test_store_cannot_grant_admin_role(db_url: str, users_url: str, pg_client: ad.Api) -> None:
    """Wyzwalacz 0020: konto goatcash_users nie nadaje roli admin nawet z pominięciem API."""
    pg_client.get("/v1/me", headers=ta.A)
    store = PostgresAccountStore.from_url(users_url)
    try:
        alice = next(u for u in store.list_users(None, 100) if u.user_id == ad.ALICE)
        with pytest.raises(psycopg.errors.RaiseException):
            store.set_role(alice.public_id, "admin", "test")
    finally:
        store.close()
    assert admin(db_url, "SELECT role FROM profiles WHERE user_id = %s", (ad.ALICE,)) == [("user",)]


def test_no_login_role_may_change_audit_log(db_url: str, users_url: str) -> None:
    """Dziennik audytu tylko do dopisywania: żadne konto logowania poza właścicielem nie ma
    UPDATE, DELETE ani TRUNCATE na `audit_log`, a wyzwalacz odrzuca je także właścicielowi."""
    assert users_url
    rows = admin(
        db_url,
        """
        SELECT r.rolname, p.priv FROM pg_roles r
        CROSS JOIN unnest(ARRAY['UPDATE', 'DELETE', 'TRUNCATE']) AS p (priv)
        WHERE r.rolcanlogin AND NOT r.rolsuper
          AND has_table_privilege(r.oid, 'public.audit_log', p.priv)
        """,
    )
    assert rows == []
    admin(db_url, "INSERT INTO audit_log (actor, action) VALUES ('test', 'test')")
    for sql in ("UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
        with pytest.raises(psycopg.Error, match="tylko do dopisywania"):
            admin(db_url, sql)


def test_admin_dq_on_postgres(db_url: str, pg_client: ad.Api) -> None:
    """Podgląd DQ (karta E6 pkt 9) z prawdziwej tabeli `dq_status`: SQL, para i kolejność."""
    root = make_db_admin(db_url, pg_client)
    ids = dict(admin(db_url, "SELECT symbol, asset_id FROM assets WHERE symbol IN ('SOL', 'DOGE')"))
    inst = admin(
        db_url,
        "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
        "VALUES ('bybit', 'SOLDOGE', 'spot', %s, %s) "
        "ON CONFLICT (exchange, symbol, kind) DO UPDATE SET active = true "
        "RETURNING instrument_id",
        (ids["SOL"], ids["DOGE"]),
    )[0][0]
    admin(
        db_url,
        "INSERT INTO dq_status (dataset, instrument_id, status, completeness, last_ts) "
        "VALUES ('test_dq', %s, 'down', 0.25, now()) "
        "ON CONFLICT (dataset, instrument_id) DO UPDATE SET status = 'down'",
        (inst,),
    )
    try:
        r = pg_client.get("/v1/admin/dq", headers=root)
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        found = [i for i in items if i["dataset"] == "test_dq"]
        assert len(found) == 1
        assert found[0]["pair"] == "SOL/DOGE"
        assert found[0]["exchange"] == "bybit"
        assert found[0]["completeness"] == 0.25
        assert items[0]["status"] == "down"  # najgorsze najpierw
        assert r.json()["counts"]["down"] >= 1
        # zwykły użytkownik: 403
        assert pg_client.get("/v1/admin/dq", headers=ta.A).status_code == 403
    finally:
        admin(db_url, "DELETE FROM dq_status WHERE dataset = 'test_dq'")
