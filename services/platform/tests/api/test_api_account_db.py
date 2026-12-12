"""Konta na prawdziwym Postgresie (G6p2, `make auth-account-delete-test` i `auth-owner-test`).

- konto `goatcash_users` zakłada prawdziwy `ensure-writer-role.sh users`; API łączy się nim
  (`PostgresAccountStore`): ten sam zestaw testów co na magazynie w pamięci (CRUD, 0 IDOR);
- konto nie czyta e-maili, sesji, kont OAuth, danych rynkowych poza identyfikatorami aktywów
  ani tabel bota, nie usuwa sesji wprost i nie eskaluje;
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
        'SELECT email FROM "user"',
        'SELECT name FROM "user"',
        "SELECT token FROM session",
        'SELECT "accessToken" FROM account',
        'SELECT "privateKey" FROM jwks',
        "DELETE FROM session",
        "DELETE FROM account",
        'UPDATE "user" SET email = %s',
        'INSERT INTO "user" (id, name, email) VALUES (%s, %s, %s)',
        "UPDATE profiles SET role = 'admin'",
        "UPDATE profiles SET user_id = 'u-bob-0002'",
        "SELECT symbol FROM assets",
        "SELECT * FROM candles_ref",
        "SELECT * FROM evidence",
        "SELECT address FROM notification_channels",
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
        "INSERT INTO alert_rules (public_id, user_id, condition) VALUES (%s, %s, '{}')",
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
