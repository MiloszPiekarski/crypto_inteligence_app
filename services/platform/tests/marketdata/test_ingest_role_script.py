"""Prawdziwy `infra/compose/staging/ensure-ingest-role.sh` na Postgresie z Timescale (#141, G4p).

Skrypt uruchamiany bez zmian; atrapa `docker` w PATH przekazuje wejście i opcje `psql` skryptu
do bazy testowej (po `alembic upgrade head`). Sprawdzamy:

- konto `goatcash_ingest`: LOGIN, członek tylko `goatcash_app` i `goatcash_readonly`, bez
  atrybutów uprzywilejowanych i bez własnych uprawnień; po `RESET ROLE` nie jest
  superużytkownikiem i nie przełącza się na `postgres`;
- proces ingest (`connect(..., "goatcash_app")`) zapisuje, raport (`goatcash_readonly`) czyta;
- drugie uruchomienie nic nie psuje; ręczne członkostwo (także od innego nadającego) i własne
  uprawnienia są odbierane; uprawnienie, którego nie da się odebrać, przerywa skrypt;
- hasło nie trafia do argumentów procesu, zły format hasła = odmowa.
Marker `db` (`make marketdata-db-test`, Docker; `psql` z runnera). Lokalnie bez Dockera:
`GOATCASH_TEST_DB_URL` (baza po migracjach, konto z prawem tworzenia ról).
"""

from __future__ import annotations

import os
import secrets
import shutil
import stat
import subprocess
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from testcontainers.community.postgres import PostgresContainer

from goatcash.marketdata._impl.runtime import connect as connect_role

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = ROOT / "services/platform"
SCRIPT = ROOT / "infra/compose/staging/ensure-ingest-role.sh"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
PASSWORD = secrets.token_hex(24)  # losowane przy każdym uruchomieniu (format jak z deploy.sh)
BASH = shutil.which("bash") or "/bin/bash"
FAKE_DOCKER = """#!/bin/bash
printf '%s\\n' "$*" >> "$GOATCASH_FAKE_DOCKER_LOG"
[ "$1 $2 $3 $4 $5" = "compose exec -T postgres psql" ] || { echo "nieoczekiwane: $*" >&2; exit 97; }
shift 5
args=()
while [ $# -gt 0 ]; do
  case "$1" in
    -U | -d) shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
exec psql "$GOATCASH_FAKE_DOCKER_DB" "${args[@]}"
"""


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
def deploy_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("psql") is None:
        pytest.fail("brak psql (klient PostgreSQL) w PATH")
    work = tmp_path_factory.mktemp("compose")
    shutil.copy2(SCRIPT, work / "ensure-ingest-role.sh")
    (work / "env").mkdir()
    (work / "bin").mkdir()
    fake = work / "bin/docker"
    fake.write_text(FAKE_DOCKER, "utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return work


def run_script(
    db_url: str, work: Path, password: str = PASSWORD
) -> subprocess.CompletedProcess[str]:
    (work / "env/ingest-db.env").write_text(f"PGPASSWORD={password}\n", "utf-8")
    env = {
        **os.environ,
        "PATH": f"{work / 'bin'}:{os.environ['PATH']}",
        "GOATCASH_FAKE_DOCKER_DB": db_url,
        "GOATCASH_FAKE_DOCKER_LOG": str(work / "docker-args.log"),
    }
    return subprocess.run(  # noqa: S603 - stała ścieżka skryptu z repo
        [BASH, str(work / "ensure-ingest-role.sh"), "sha-test"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def ingest_url(db_url: str) -> str:
    params = conninfo_to_dict(db_url)
    params.update(user="goatcash_ingest", password=PASSWORD)
    return make_conninfo(**params)  # pyright: ignore[reportArgumentType]


def admin(db_url: str, sql: str) -> None:
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(sql)  # type: ignore[arg-type]


def memberships(db_url: str) -> set[str]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT r.rolname FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid "
            "JOIN pg_roles u ON u.oid = m.member WHERE u.rolname = 'goatcash_ingest'"
        ).fetchall()
    return {str(r[0]) for r in rows}


@pytest.fixture(scope="module")
def applied(db_url: str, deploy_dir: Path) -> str:
    first = run_script(db_url, deploy_dir)
    assert first.returncode == 0, first.stderr
    second = run_script(db_url, deploy_dir)  # drugie uruchomienie nic nie psuje
    assert second.returncode == 0, second.stderr
    assert "konto goatcash_ingest: gotowe" in second.stdout
    return db_url


def test_account_and_memberships(applied: str) -> None:
    assert memberships(applied) == {"goatcash_app", "goatcash_readonly"}
    with psycopg.connect(ingest_url(applied), autocommit=True) as conn:
        row = conn.execute(
            "SELECT rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls, "
            "rolconnlimit FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
        assert row == (False, False, False, False, False, 10)


def test_ingest_writes_and_report_reads_through_roles(applied: str) -> None:
    url = ingest_url(applied)
    with connect_role(url, "goatcash_app") as app:
        assert app.execute("SELECT current_user").fetchone() == ("goatcash_app",)
        app.execute("SELECT count(*) FROM candles_ref")
        app.execute(
            "INSERT INTO ingest_checkpoints (job, pair, cursor_ts) VALUES ('t', 't', now())"
        )
        app.execute("DELETE FROM ingest_checkpoints WHERE job = 't'")
    with connect_role(url, "goatcash_readonly") as ro:
        assert ro.execute("SELECT current_user").fetchone() == ("goatcash_readonly",)
        ro.execute("SELECT count(*) FROM dq_status")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            ro.execute("DELETE FROM dq_status")


@pytest.mark.parametrize(
    "sql",
    [
        "SET ROLE postgres",
        "SET SESSION AUTHORIZATION postgres",
        "SET ROLE goatcash_executor",
        "SET ROLE goatcash_auth",
        "CREATE ROLE e6_x",
        "ALTER ROLE goatcash_ingest SUPERUSER",
        "SELECT pg_read_file('/etc/passwd')",
        "COPY (SELECT 1) TO PROGRAM 'true'",
        "SELECT api_key_enc FROM bot.exchange_connections",
        "SELECT * FROM pg_authid",
    ],
)
def test_no_escalation_after_reset_role(applied: str, sql: str) -> None:
    with psycopg.connect(ingest_url(applied), autocommit=True) as conn:
        conn.execute("SET ROLE goatcash_app")
        conn.execute("RESET ROLE")
        assert conn.execute("SELECT current_user").fetchone() == ("goatcash_ingest",)
        with pytest.raises(psycopg.errors.Error):
            conn.execute(sql)  # type: ignore[arg-type]


def test_rerun_revokes_manual_grants(applied: str, deploy_dir: Path) -> None:
    admin(applied, "DROP ROLE IF EXISTS e6_granter")
    admin(applied, "CREATE ROLE e6_granter CREATEROLE")
    admin(applied, "GRANT goatcash_executor TO e6_granter WITH ADMIN OPTION")
    with psycopg.connect(applied, autocommit=True) as conn:
        conn.execute("SET ROLE e6_granter")
        conn.execute("GRANT goatcash_executor TO goatcash_ingest")
    admin(applied, "GRANT SELECT ON bot.exchange_connections TO goatcash_ingest")
    admin(applied, "GRANT USAGE ON SCHEMA bot TO goatcash_ingest")
    admin(applied, "GRANT pg_read_server_files TO goatcash_ingest")
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
        assert memberships(applied) == {"goatcash_app", "goatcash_readonly"}
        with psycopg.connect(applied, autocommit=True) as conn:
            # goatcash_app ma legalnie USAGE na schemacie bot, więc liczymy tylko wpisy ACL
            # nadane bezpośrednio kontu (uprawnienia mają przychodzić wyłącznie przez role).
            assert conn.execute(
                "SELECT has_table_privilege('goatcash_ingest', 'bot.exchange_connections', "
                "'SELECT'), (SELECT count(*) FROM pg_namespace n, aclexplode(n.nspacl) a "
                "WHERE n.nspname = 'bot' AND a.grantee = 'goatcash_ingest'::regrole)"
            ).fetchone() == (False, 0)
    finally:
        admin(applied, "DROP OWNED BY e6_granter")
        admin(applied, "DROP ROLE e6_granter")


def test_unrevocable_grant_aborts_and_rolls_back(applied: str, deploy_dir: Path) -> None:
    """Uprawnienie do obiektu spoza public i bot zostaje, więc asercja przerywa skrypt; jedna
    transakcja (psql -1): hasło się nie zmienia."""
    admin(applied, "CREATE SCHEMA IF NOT EXISTS e6_inny")
    admin(applied, "CREATE TABLE IF NOT EXISTS e6_inny.t (x int)")
    admin(applied, "GRANT SELECT ON e6_inny.t TO goatcash_ingest")
    try:
        result = run_script(applied, deploy_dir, password="cd" * 24)
        assert result.returncode != 0
        assert "nadmiarowe uprawnienia" in result.stderr
    finally:
        admin(applied, "DROP SCHEMA e6_inny CASCADE")
        (deploy_dir / "env/ingest-db.env").write_text(f"PGPASSWORD={PASSWORD}\n", "utf-8")
    with psycopg.connect(ingest_url(applied), autocommit=True) as conn:  # stare hasło działa
        assert conn.execute("SELECT 1").fetchone() == (1,)
    assert "-1" in (deploy_dir / "docker-args.log").read_text("utf-8").split()


def test_password_not_in_process_arguments(applied: str, deploy_dir: Path) -> None:
    text = (deploy_dir / "docker-args.log").read_text("utf-8")
    assert "compose exec -T postgres psql" in text
    assert PASSWORD not in text


@pytest.mark.parametrize("bad", ["", "ZLE-HASLO", "abc; DROP ROLE goatcash_ingest"])
def test_bad_password_format_refused(applied: str, deploy_dir: Path, bad: str) -> None:
    result = run_script(applied, deploy_dir, password=bad)
    assert result.returncode != 0
    assert "PGPASSWORD musi być niepusty" in result.stdout


@pytest.mark.parametrize(
    "grant",
    [
        "GRANT goatcash_app TO goatcash_ingest WITH ADMIN OPTION",
        "GRANT goatcash_readonly TO goatcash_ingest WITH INHERIT FALSE",
        "GRANT goatcash_app TO goatcash_ingest WITH SET FALSE",
    ],
)
def test_rerun_resets_membership_options(applied: str, deploy_dir: Path, grant: str) -> None:
    """Recenzja #141 (W1): opcja ADMIN pozwalałaby nadać goatcash_app innym rolom (np. api)."""
    admin(applied, grant)
    result = run_script(applied, deploy_dir)
    assert result.returncode == 0, result.stderr
    with psycopg.connect(applied, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT bool_or(admin_option), bool_and(inherit_option), bool_and(set_option) "
            "FROM pg_auth_members WHERE member = 'goatcash_ingest'::regrole"
        ).fetchone()
    assert rows == (False, True, True)


def test_rerun_resets_role_settings(applied: str, deploy_dir: Path) -> None:
    db = str(conninfo_to_dict(applied)["dbname"])
    admin(applied, "ALTER ROLE goatcash_ingest SET statement_timeout = 0")
    admin(applied, f"ALTER ROLE goatcash_ingest IN DATABASE \"{db}\" SET work_mem = '1GB'")
    assert run_script(applied, deploy_dir).returncode == 0
    with psycopg.connect(applied, autocommit=True) as conn:
        left = conn.execute(
            "SELECT count(*) FROM pg_db_role_setting WHERE setrole = 'goatcash_ingest'::regrole"
        ).fetchone()
    assert left == (0,)


@pytest.mark.parametrize(
    ("grant", "undo"),
    [
        (
            "CREATE TABLE e6_wlasna (x int); ALTER TABLE e6_wlasna OWNER TO goatcash_ingest",
            "DROP TABLE e6_wlasna",
        ),
        (
            "GRANT CREATE ON DATABASE {db} TO goatcash_ingest",
            "REVOKE CREATE ON DATABASE {db} FROM goatcash_ingest",
        ),
        (
            "GRANT EXECUTE ON FUNCTION audit_log_append_only() TO goatcash_ingest",
            "REVOKE EXECUTE ON FUNCTION audit_log_append_only() FROM goatcash_ingest",
        ),
        (
            "ALTER DEFAULT PRIVILEGES GRANT SELECT ON TABLES TO goatcash_ingest",
            "ALTER DEFAULT PRIVILEGES REVOKE SELECT ON TABLES FROM goatcash_ingest",
        ),
        (
            "CREATE SCHEMA e6_s; CREATE SEQUENCE e6_s.q; "
            "GRANT USAGE ON SCHEMA e6_s TO goatcash_ingest; "
            "GRANT USAGE ON SEQUENCE e6_s.q TO goatcash_ingest",
            "DROP SCHEMA e6_s CASCADE",
        ),
    ],
)
def test_ownership_and_other_grants_abort(
    applied: str, deploy_dir: Path, grant: str, undo: str
) -> None:
    """Recenzja #141 (W2): własność obiektu (np. bot.exchange_connections) pozwoliłaby kontu
    nadać sobie dowolne uprawnienie; asercja (pg_shdepend) przerywa wdrożenie."""
    db = '"' + str(conninfo_to_dict(applied)["dbname"]) + '"'
    for sql in grant.format(db=db).split("; "):
        admin(applied, sql)
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode != 0
        assert "nadmiarowe uprawnienia" in result.stderr
    finally:
        for sql in undo.format(db=db).split("; "):
            admin(applied, sql)
    assert run_script(applied, deploy_dir).returncode == 0


def assertion_block() -> str:
    text = SCRIPT.read_text("utf-8")
    start = text.index("DO $$")
    return text[start : text.index("END $$;", start) + len("END $$;")]


@pytest.mark.parametrize(
    ("setup", "undo", "message"),
    [
        (
            "GRANT goatcash_app TO goatcash_ingest WITH ADMIN OPTION",
            "REVOKE ADMIN OPTION FOR goatcash_app FROM goatcash_ingest",
            "opcje członkostwa",
        ),
        (
            "GRANT goatcash_executor TO goatcash_ingest",
            "REVOKE goatcash_executor FROM goatcash_ingest",
            "członkostwo albo atrybut",
        ),
        (
            "ALTER ROLE goatcash_ingest CREATEROLE",
            "ALTER ROLE goatcash_ingest NOCREATEROLE",
            "członkostwo albo atrybut",
        ),
    ],
)
def test_assertion_block_catches_membership_options_and_attributes(
    applied: str, setup: str, undo: str, message: str
) -> None:
    """Gałęzie asercji, których skrypt w normalnym biegu nie osiąga (pętla odbiera członkostwa,
    ALTER ROLE ustawia atrybuty przed nią): blok asercji wykonany osobno musi je odrzucić."""
    admin(applied, setup)
    try:
        with (
            psycopg.connect(applied, autocommit=True) as conn,
            pytest.raises(psycopg.errors.RaiseException, match=message),
        ):
            conn.execute(assertion_block())  # type: ignore[arg-type]
    finally:
        admin(applied, undo)
