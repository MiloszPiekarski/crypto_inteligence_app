"""Konto bazy panelu `goatcash_panel` (Better Auth, G6p2) na prawdziwym Postgresie.

Konto zakłada prawdziwy `ensure-writer-role.sh panel` (atrapa `docker`, `staging_db_account`):
- uprawnienia są dokładnie listą ze skryptu (tylko tabele Better Auth; DELETE tylko na sesjach,
  weryfikacjach i kontach logowania: odłączenie Google w „Moje konto”, 08.12.2026);
- konto nie czyta profili, strategii, danych rynkowych ani tabel bota, nie usuwa użytkowników
  ani kluczy JWKS (usunięcie konta robi API kontem `goatcash_users`), nie przejmuje ról
  grupowych i nie tworzy obiektów;
- dziennik audytu (E6-7): konto tylko dopisuje (`INSERT` czterech kolumn), bez odczytu, zmiany
  i usunięcia wpisów.
To, że lista wystarcza prawdziwemu Better Auth, sprawdza `scripts/auth_schema_drift.py`.
Marker `db` (Docker). Lokalnie bez Dockera: `GOATCASH_TEST_DB_URL`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = ROOT / "services/platform"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
# UPDATE na `user`, `account`, `two_factor` i `passkey` tylko na kolumnach (#230, pełny E6):
# `role_table_grants` pokazuje prawa do całych tabel, kolumny sprawdza test niżej. `audit_log`
# (E6-7) ma tylko prawa do kolumn, więc nie ma go w tej mapie (`EXPECTED_AUDIT_COLUMNS`).
EXPECTED = {
    "public.user": {"SELECT", "INSERT"},
    "public.account": {"SELECT", "INSERT", "DELETE"},
    "public.session": {"SELECT", "INSERT", "UPDATE", "DELETE"},
    "public.verification": {"SELECT", "INSERT", "UPDATE", "DELETE"},
    "public.jwks": {"SELECT", "INSERT"},
    "public.two_factor": {"SELECT", "INSERT", "DELETE"},
    "public.passkey": {"SELECT", "INSERT", "DELETE"},
}
EXPECTED_AUDIT_COLUMNS = {
    ("actor", "INSERT"),
    ("action", "INSERT"),
    ("target", "INSERT"),
    ("details", "INSERT"),
}


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        yield url
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield url


@pytest.fixture(scope="module")
def panel_url(db_url: str, tmp_path_factory: pytest.TempPathFactory) -> str:
    return writer_account(db_url, tmp_path_factory.mktemp("compose"), "panel")


def test_grants_are_exactly_the_list(db_url: str, panel_url: str) -> None:
    assert panel_url
    with psycopg.connect(db_url, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT table_schema || '.' || table_name, privilege_type, is_grantable "
            "FROM information_schema.role_table_grants WHERE grantee = 'goatcash_panel'"
        ).fetchall()
        members = conn.execute(
            "SELECT count(*) FROM pg_auth_members WHERE member = 'goatcash_panel'::regrole"
        ).fetchone()
    got: dict[str, set[str]] = {}
    for table, priv, grantable in rows:
        assert grantable == "NO", (table, priv)
        got.setdefault(str(table), set()).add(str(priv))
    assert got == EXPECTED
    assert members == (0,)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM profiles",
        "SELECT * FROM strategies",
        "SELECT * FROM watchlists",
        "SELECT * FROM candles_ref",
        "SELECT * FROM roles",
        # #230: identyfikatory i powiązania kont logowania bez UPDATE
        'UPDATE "user" SET id = %s',
        'UPDATE account SET "userId" = %s',
        'UPDATE account SET "accountId" = %s',
        'UPDATE two_factor SET "userId" = %s',
        'UPDATE passkey SET "publicKey" = %s',
        'UPDATE passkey SET "userId" = %s',
        "SELECT * FROM audit_log",
        # E6-7: dziennik audytu tylko do dopisywania, bez odczytu i bez kolumn spoza listy
        "SELECT actor FROM audit_log",
        "UPDATE audit_log SET action = %s",
        "DELETE FROM audit_log",
        "TRUNCATE audit_log",
        "INSERT INTO audit_log (actor, action, at) VALUES (%s, 'x', now())",
        "INSERT INTO audit_log (actor, action) VALUES (%s, 'x') RETURNING audit_id",
        "SELECT api_key_enc FROM bot.exchange_connections",
        'DELETE FROM "user"',
        "DELETE FROM jwks",
        'UPDATE jwks SET "privateKey" = %s',
        "TRUNCATE session",
        "SET ROLE goatcash_auth",
        "CREATE TABLE e_x (x int)",
    ],
)
def test_panel_account_has_no_other_access(panel_url: str, sql: str) -> None:
    params = ("x",)[: sql.count("%s")] or None
    with (
        psycopg.connect(panel_url, autocommit=True) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute(sql, params)  # type: ignore[arg-type]


def test_panel_updates_account_like_better_auth_sign_in(panel_url: str, db_url: str) -> None:
    """Recenzja 02 C, R1: logowanie Google istniejącego konta zapisuje w `account` także
    `providerId` (ta sama wartość) z tokenami; zawężony UPDATE (#230) musi to przepuścić."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO \"user\" (id, name, email) VALUES ('u-r1', 'r1', 'r1@x.test') "
            "ON CONFLICT DO NOTHING"
        )
        conn.execute(
            'INSERT INTO account (id, "accountId", "providerId", "userId") '
            "VALUES ('a-r1', 'sub-1', 'google', 'u-r1') ON CONFLICT DO NOTHING"
        )
    with psycopg.connect(panel_url, autocommit=True) as conn:
        conn.execute(
            'UPDATE account SET "providerId" = %s, "accessToken" = %s, "idToken" = NULL, '
            'scope = %s, "updatedAt" = now() WHERE id = %s',
            ("google", "t", "openid email", "a-r1"),
        )
        conn.execute(
            'UPDATE "user" SET name = %s, "twoFactorEnabled" = true, "updatedAt" = now() '
            "WHERE id = %s",
            ("r1", "u-r1"),
        )


def test_panel_appends_to_audit_log(panel_url: str, db_url: str) -> None:
    """E6-7: zdarzenia bezpieczeństwa z panelu (logowanie, TOTP, passkeys, sesje) trafiają do
    `audit_log` zapytaniem jak w `apps/web/lib/audyt.ts`; prawa tylko do czterech kolumn."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        cols = conn.execute(
            "SELECT column_name, privilege_type, is_grantable "
            "FROM information_schema.role_column_grants "
            "WHERE grantee = 'goatcash_panel' AND table_name = 'audit_log'"
        ).fetchall()
    assert {(str(c), str(p)) for c, p, _ in cols} == EXPECTED_AUDIT_COLUMNS
    assert all(g == "NO" for _, _, g in cols)
    with psycopg.connect(panel_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO audit_log (actor, action, target, details) VALUES (%s, %s, %s, %s)",
            ("u-e6-7", "logowanie", "u-e6-7", '{"sposob": "haslo"}'),
        )
    with psycopg.connect(db_url, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT actor, action, target, details FROM audit_log WHERE actor = 'u-e6-7'"
        ).fetchall()
    assert rows == [("u-e6-7", "logowanie", "u-e6-7", {"sposob": "haslo"})]
