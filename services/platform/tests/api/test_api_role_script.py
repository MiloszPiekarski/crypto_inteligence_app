"""Prawdziwy `infra/compose/staging/ensure-api-role.sh` na Postgresie z Timescale (E6, G6p).

Skrypt jest uruchamiany bez zmian, z katalogu z plikiem `env/api-read.env`; w miejsce
`docker compose exec -T postgres psql …` atrapa `docker` w PATH przekazuje wejście do `psql`
na bazie testowej (po `alembic upgrade head`) i zapisuje swoje argumenty. Sprawdzamy:

- konto `goatcash_api`: LOGIN, bez członkostw, SELECT tylko na `assets`, `instruments`,
  `candles_ref`, `dq_status` (E6), `agents`, `evidence`, `forecast_outcomes` (E7), `assessments`
  (E9), `narratives` (rozszerzenie 07.12.2026), `signals` (E19a), `carry_signals` (S9)
  i `funding_rates` (S10b), `futures_basis` (S12a), `carry_models` (S11), `forecast_guard`
  (S14; bez `forecast_ledger`), `shadow_ledger` (S16), `volatility_ledger` (S27b), sesja tylko
  do odczytu, `statement_timeout`, limit połączeń;
- brak zapisu i eskalacji także po `RESET ROLE` i wyłączeniu trybu tylko do odczytu;
- drugie uruchomienie nic nie psuje; członkostwo nadane przez innego nadającego i ręczne
  uprawnienie do innej tabeli są odbierane; uprawnienie przez PUBLIC przerywa skrypt;
- hasło nie trafia do argumentów procesu (idzie przez stdin), zły format hasła = odmowa.
Marker `db` (`make api-db-test`, Docker; `psql` z runnera). Lokalnie bez Dockera:
`GOATCASH_TEST_DB_URL` (baza po migracjach, konto z prawem tworzenia ról).
"""

from __future__ import annotations

import os
import secrets
import shutil
import stat
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = ROOT / "services/platform"
SCRIPT = ROOT / "infra/compose/staging/ensure-api-role.sh"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
# Hasło testowe losowane przy każdym uruchomieniu (format jak z deploy.sh: 48 znaków [0-9a-f]).
PASSWORD = secrets.token_hex(24)
BASH = shutil.which("bash") or "/bin/bash"
MARKET = {
    "assets",
    "instruments",
    "candles_ref",
    "dq_status",
    "agents",
    "evidence",
    "forecast_outcomes",
    "assessments",
    "narratives",
    "signals",
    "carry_signals",
    "futures_basis",
    "funding_rates",
    "carry_models",
    "forecast_guard",
    "shadow_ledger",
    "volatility_ledger",
    "quarterly_ledger",
}
# Atrapa `docker compose exec -T postgres psql <opcje> -U postgres -d postgres`: argumenty do
# pliku; `psql` dostaje opcje skryptu (także -1, ON_ERROR_STOP), ale łączy się z bazą testową.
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


SERVER_LOG: list[Callable[[], str]] = []  # odczyt logu serwera bazy testowej


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        # Lokalnie log serwera z pliku (GOATCASH_TEST_PG_LOG); bez niego test logu nie przejdzie.
        log = Path(os.environ.get("GOATCASH_TEST_PG_LOG", "/nie/ma/logu"))
        SERVER_LOG[:] = [lambda: log.read_text("utf-8", errors="replace")]
        yield url
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")

        def container_log() -> str:
            out, err = pg.get_logs()
            return (out + err).decode("utf-8", errors="replace")

        SERVER_LOG[:] = [container_log]
        yield url


@pytest.fixture(scope="module")
def deploy_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("psql") is None:
        pytest.fail("brak psql (klient PostgreSQL) w PATH")
    work = tmp_path_factory.mktemp("compose")
    shutil.copy2(SCRIPT, work / "ensure-api-role.sh")
    (work / "env").mkdir()
    (work / "bin").mkdir()
    fake = work / "bin/docker"
    fake.write_text(FAKE_DOCKER, "utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return work


def run_script(
    db_url: str, work: Path, password: str = PASSWORD
) -> subprocess.CompletedProcess[str]:
    (work / "env/api-read.env").write_text(f"PGPASSWORD={password}\n", "utf-8")
    env = {
        **os.environ,
        "PATH": f"{work / 'bin'}:{os.environ['PATH']}",
        "GOATCASH_FAKE_DOCKER_DB": db_url,
        "GOATCASH_FAKE_DOCKER_LOG": str(work / "docker-args.log"),
    }
    return subprocess.run(  # noqa: S603 - stała ścieżka skryptu z repo
        [BASH, str(work / "ensure-api-role.sh"), "sha-test"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def api_url(db_url: str) -> str:
    params = conninfo_to_dict(db_url)
    params.update(user="goatcash_api", password=PASSWORD)
    return make_conninfo(**params)  # pyright: ignore[reportArgumentType]


def admin(db_url: str, sql: str) -> None:
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(sql)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def applied(db_url: str, deploy_dir: Path) -> str:
    first = run_script(db_url, deploy_dir)
    assert first.returncode == 0, first.stderr
    second = run_script(db_url, deploy_dir)
    assert second.returncode == 0, second.stderr
    assert "konto goatcash_api: gotowe" in second.stdout
    return db_url


def test_account_attributes_and_session(applied: str) -> None:
    with psycopg.connect(api_url(applied), autocommit=True) as conn:
        row = conn.execute(
            "SELECT rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls, "
            "rolconnlimit FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
        assert row == (False, False, False, False, False, 20)
        groups = conn.execute(
            "SELECT count(*) FROM pg_auth_members m JOIN pg_roles u ON u.oid = m.member "
            "WHERE u.rolname = current_user"
        ).fetchone()
        assert groups == (0,)
        assert conn.execute("SHOW default_transaction_read_only").fetchone() == ("on",)
        assert conn.execute("SHOW statement_timeout").fetchone() == ("5s",)


def test_select_only_market_tables(applied: str) -> None:
    with psycopg.connect(applied, autocommit=True) as conn:
        tables = [
            str(r[0])
            for r in conn.execute(
                "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname IN ('public', 'bot') AND c.relkind IN ('r', 'p') "
                "AND has_table_privilege('goatcash_api', c.oid, 'SELECT')"
            )
        ]
    assert set(tables) == MARKET


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO assets (symbol, name) VALUES ('ZZ', 'z')",
        "UPDATE candles_ref SET close = 0",
        "UPDATE evidence SET status = 'expired'",
        "DELETE FROM forecast_outcomes",
        "INSERT INTO assessments (public_id) VALUES (gen_random_uuid())",
        "UPDATE assessments SET p_up = 0.9",
        "INSERT INTO agents (name, kind) VALUES ('x', 'x')",
        "SELECT * FROM alert_rules",
        "SELECT * FROM audit_log",
        "SELECT * FROM event_outbox",
        "SELECT * FROM feature_values",
        'SELECT * FROM "user"',
        "SELECT * FROM bot.orders",
        "SET ROLE postgres",
        "SET ROLE goatcash_readonly",
        "SET ROLE goatcash_app",
        # #140: bez tabel tymczasowych i zapisu large objects (DoS dysku po wstrzyknięciu SQL)
        "CREATE TEMP TABLE e6_tmp (x int)",
        "SELECT lo_from_bytea(0, 'x'::bytea)",
        "SELECT lo_create(0)",
        "SELECT lo_creat(-1)",
    ],
)
def test_no_write_or_escalation_even_after_reset(applied: str, sql: str) -> None:
    with psycopg.connect(api_url(applied), autocommit=True) as conn:
        conn.execute("RESET ROLE")
        conn.execute("SET default_transaction_read_only = off")
        with pytest.raises(psycopg.errors.Error):
            conn.execute(sql)  # type: ignore[arg-type]


def test_rerun_revokes_manual_grants(applied: str, deploy_dir: Path) -> None:
    admin(applied, "DROP ROLE IF EXISTS e6_granter")
    admin(applied, "CREATE ROLE e6_granter CREATEROLE")
    admin(applied, "GRANT goatcash_app TO e6_granter WITH ADMIN OPTION")
    with psycopg.connect(applied, autocommit=True) as conn:
        conn.execute("SET ROLE e6_granter")
        conn.execute("GRANT goatcash_app TO goatcash_api")  # inny nadający niż postgres
    admin(applied, "GRANT SELECT ON alert_rules TO goatcash_api")
    result = run_script(applied, deploy_dir)
    assert result.returncode == 0, result.stderr
    with psycopg.connect(applied, autocommit=True) as conn:
        assert conn.execute(
            "SELECT pg_has_role('goatcash_api', 'goatcash_app', 'MEMBER'), "
            "has_table_privilege('goatcash_api', 'alert_rules', 'SELECT')"
        ).fetchone() == (False, False)
    admin(applied, "DROP ROLE e6_granter")


def test_public_grant_aborts_deploy(applied: str, deploy_dir: Path) -> None:
    admin(applied, "GRANT SELECT ON alert_rules TO PUBLIC")
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode != 0
        assert "nadmiarowe uprawnienia" in result.stderr
    finally:
        admin(applied, "REVOKE SELECT ON alert_rules FROM PUBLIC")
    assert run_script(applied, deploy_dir).returncode == 0


def test_password_not_in_process_arguments(applied: str, deploy_dir: Path) -> None:
    log = deploy_dir / "docker-args.log"
    text = log.read_text("utf-8")
    assert "compose exec -T postgres psql" in text  # atrapa naprawdę wywołana
    assert PASSWORD not in text


@pytest.mark.parametrize("bad", ["", "ZLE-HASLO", "abc; DROP ROLE goatcash_api"])
def test_bad_password_format_refused(applied: str, deploy_dir: Path, bad: str) -> None:
    result = run_script(applied, deploy_dir, password=bad)
    assert result.returncode != 0
    assert "PGPASSWORD musi być niepusty" in result.stdout
    # konto nadal działa ze starym hasłem
    with psycopg.connect(api_url(applied), autocommit=True) as conn:
        assert conn.execute("SELECT 1").fetchone() == (1,)


def database(db_url: str) -> str:
    return str(conninfo_to_dict(db_url)["dbname"])


@pytest.mark.parametrize(
    ("grant", "check"),
    [
        (
            "GRANT SELECT (user_id, api_key_enc) ON bot.exchange_connections TO goatcash_api",
            "SELECT has_any_column_privilege('goatcash_api', 'bot.exchange_connections', 'SELECT')",
        ),
        (
            "GRANT TRUNCATE ON bot.orders TO goatcash_api",
            "SELECT has_table_privilege('goatcash_api', 'bot.orders', 'TRUNCATE')",
        ),
        (
            "GRANT USAGE ON SCHEMA bot TO goatcash_api",
            "SELECT has_schema_privilege('goatcash_api', 'bot', 'USAGE')",
        ),
        (
            "GRANT UPDATE (close) ON candles_ref TO goatcash_api",
            "SELECT has_any_column_privilege('goatcash_api', 'candles_ref', 'UPDATE')",
        ),
        (
            "GRANT TRUNCATE ON candles_ref TO goatcash_api",
            "SELECT has_table_privilege('goatcash_api', 'candles_ref', 'TRUNCATE')",
        ),
    ],
)
def test_rerun_revokes_bot_column_and_truncate_grants(
    applied: str, deploy_dir: Path, grant: str, check: str
) -> None:
    """Recenzja E6 (I2): uprawnienia w schemacie bot, do kolumn i TRUNCATE są odbierane."""
    admin(applied, grant)
    assert run_script(applied, deploy_dir).returncode == 0
    with psycopg.connect(applied, autocommit=True) as conn:
        assert conn.execute(check).fetchone() == (False,)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("grant", "revoke"),
    [
        (
            "GRANT SELECT (user_id) ON alert_rules TO PUBLIC",
            "REVOKE SELECT (user_id) ON alert_rules FROM PUBLIC",
        ),
        ("GRANT TRUNCATE ON bot.orders TO PUBLIC", "REVOKE TRUNCATE ON bot.orders FROM PUBLIC"),
        ("GRANT USAGE ON SCHEMA bot TO PUBLIC", "REVOKE USAGE ON SCHEMA bot FROM PUBLIC"),
        ("GRANT INSERT ON candles_ref TO PUBLIC", "REVOKE INSERT ON candles_ref FROM PUBLIC"),
    ],
)
def test_assertion_catches_grants_through_public(
    applied: str, deploy_dir: Path, grant: str, revoke: str
) -> None:
    """Uprawnienie przez PUBLIC nie da się odebrać kontu, więc asercja przerywa wdrożenie."""
    admin(applied, grant)
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode != 0
        assert "nadmiarowe uprawnienia" in result.stderr
    finally:
        admin(applied, revoke)
    assert run_script(applied, deploy_dir).returncode == 0


def assertion_block() -> str:
    text = SCRIPT.read_text("utf-8")
    start = text.index("DO $$")
    return text[start : text.index("END $$;", start) + len("END $$;")]


@pytest.mark.parametrize(
    ("setup", "undo"),
    [
        ("GRANT goatcash_app TO goatcash_api", "REVOKE goatcash_app FROM goatcash_api"),
        ("ALTER ROLE goatcash_api CREATEDB", "ALTER ROLE goatcash_api NOCREATEDB"),
        ("GRANT pg_read_all_data TO goatcash_api", "REVOKE pg_read_all_data FROM goatcash_api"),
    ],
)
def test_assertion_block_catches_membership_and_attributes(
    applied: str, setup: str, undo: str
) -> None:
    """Gałąź asercji, której skrypt w normalnym biegu nie osiąga (odbiera członkostwa przed
    nią): blok asercji ze skryptu wykonany osobno musi odrzucić członkostwo i atrybut."""
    admin(applied, setup)
    try:
        with (
            psycopg.connect(applied, autocommit=True) as conn,
            pytest.raises(psycopg.errors.RaiseException, match="członkostwo albo atrybut"),
        ):
            conn.execute(assertion_block())  # type: ignore[arg-type]
    finally:
        admin(applied, undo)


@pytest.mark.parametrize(
    ("setup", "undo"),
    [
        (
            'GRANT TEMPORARY ON DATABASE "{db}" TO PUBLIC',
            'REVOKE TEMPORARY ON DATABASE "{db}" FROM PUBLIC',
        ),
        (
            "GRANT CONNECT ON DATABASE template1 TO PUBLIC",
            "REVOKE CONNECT ON DATABASE template1 FROM PUBLIC",
        ),
        (
            "GRANT EXECUTE ON FUNCTION lo_put(oid, bigint, bytea) TO PUBLIC",
            "REVOKE EXECUTE ON FUNCTION lo_put(oid, bigint, bytea) FROM PUBLIC",
        ),
    ],
)
def test_assertion_block_catches_temp_template1_and_large_objects(
    applied: str, setup: str, undo: str
) -> None:
    """#140: gałąź asercji, której skrypt w normalnym biegu nie osiąga (odbiera te
    uprawnienia PUBLIC przed nią), wykonana osobno musi je odrzucić."""
    db = database(applied)
    admin(applied, setup.format(db=db))
    try:
        with (
            psycopg.connect(applied, autocommit=True) as conn,
            pytest.raises(psycopg.errors.RaiseException, match="large objects"),
        ):
            conn.execute(assertion_block())  # type: ignore[arg-type]
    finally:
        admin(applied, undo.format(db=db))


def test_failed_assertion_rolls_back_password_change(applied: str, deploy_dir: Path) -> None:
    """Jedna transakcja (psql -1): przerwane wdrożenie nie zmienia hasła ani uprawnień."""
    admin(applied, "GRANT SELECT ON alert_rules TO PUBLIC")
    try:
        result = run_script(applied, deploy_dir, password="ab" * 24)
        assert result.returncode != 0
    finally:
        admin(applied, "REVOKE SELECT ON alert_rules FROM PUBLIC")
        (deploy_dir / "env/api-read.env").write_text(f"PGPASSWORD={PASSWORD}\n", "utf-8")
    with psycopg.connect(api_url(applied), autocommit=True) as conn:  # stare hasło działa
        assert conn.execute("SELECT count(*) FROM assets").fetchone() is not None
    assert "-1" in (deploy_dir / "docker-args.log").read_text("utf-8").split()


def test_database_level_settings_reset(applied: str, deploy_dir: Path) -> None:
    """Recenzja E6 (R2): ustawienie konta dla bazy ma pierwszeństwo przed ustawieniem roli."""
    db = database(applied)
    admin(
        applied,
        f'ALTER ROLE goatcash_api IN DATABASE "{db}" SET default_transaction_read_only = off',
    )
    assert run_script(applied, deploy_dir).returncode == 0
    with psycopg.connect(api_url(applied), autocommit=True) as conn:
        assert conn.execute("SHOW default_transaction_read_only").fetchone() == ("on",)


def test_password_not_in_server_log_even_with_statement_logging(
    applied: str, deploy_dir: Path
) -> None:
    """Recenzje E6 (W1, I1): ani przy logowaniu wszystkich poleceń i czasu trwania na
    poziomie bazy, ani przy błędzie hasło nie trafia do logu serwera."""
    db = database(applied)
    admin(applied, f"ALTER DATABASE \"{db}\" SET log_statement = 'all'")
    admin(applied, f'ALTER DATABASE "{db}" SET log_min_duration_statement = 0')
    password = secrets.token_hex(24)
    try:
        assert run_script(applied, deploy_dir, password=password).returncode == 0
        admin(applied, "GRANT SELECT ON alert_rules TO PUBLIC")  # i przebieg zakończony błędem
        assert run_script(applied, deploy_dir, password=password).returncode != 0
    finally:
        admin(applied, "REVOKE SELECT ON alert_rules FROM PUBLIC")
        admin(applied, f'ALTER DATABASE "{db}" RESET log_statement')
        admin(applied, f'ALTER DATABASE "{db}" RESET log_min_duration_statement')
        (deploy_dir / "env/api-read.env").write_text(f"PGPASSWORD={PASSWORD}\n", "utf-8")
    assert run_script(applied, deploy_dir).returncode == 0
    log = SERVER_LOG[0]()
    assert "goatcash_api" in log  # log naprawdę czytany (polecenia sesji testu są w nim)
    assert password not in log
    assert PASSWORD not in log


@pytest.mark.parametrize(
    ("grant", "undo"),
    [
        (
            "CREATE TABLE e6_wlasna_api (x int); ALTER TABLE e6_wlasna_api OWNER TO goatcash_api",
            "DROP TABLE e6_wlasna_api",
        ),
        (
            "GRANT CREATE ON DATABASE {db} TO goatcash_api",
            "REVOKE CREATE ON DATABASE {db} FROM goatcash_api",
        ),
        (
            "GRANT EXECUTE ON FUNCTION audit_log_append_only() TO goatcash_api",
            "REVOKE EXECUTE ON FUNCTION audit_log_append_only() FROM goatcash_api",
        ),
        (
            "ALTER DEFAULT PRIVILEGES GRANT SELECT ON TABLES TO goatcash_api",
            "ALTER DEFAULT PRIVILEGES REVOKE SELECT ON TABLES FROM goatcash_api",
        ),
        (
            # przedrostek Timescale, ale nie _timescaledb_internal (katalog, zadania w tle)
            "CREATE SCHEMA _timescaledb_e6; CREATE TABLE _timescaledb_e6.t (x int); "
            "GRANT UPDATE ON _timescaledb_e6.t TO goatcash_api",
            "DROP SCHEMA _timescaledb_e6 CASCADE",
        ),
        (
            # kopia danych w _timescaledb_internal (recenzja #165, I1)
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e6_kopia (x int); CREATE ROLE e6_o; "
            "GRANT USAGE ON SCHEMA _timescaledb_internal TO e6_o; "
            "GRANT SELECT ON _timescaledb_internal.e6_kopia TO e6_o WITH GRANT OPTION; "
            "SET ROLE e6_o; GRANT SELECT ON _timescaledb_internal.e6_kopia TO goatcash_api; "
            "RESET ROLE",
            "DROP TABLE _timescaledb_internal.e6_kopia; "
            "REVOKE USAGE ON SCHEMA _timescaledb_internal FROM e6_o; DROP ROLE e6_o",
        ),
        (
            # opcja GRANT od innego nadającego (recenzja #165, M1)
            "CREATE ROLE e6_g; GRANT SELECT ON public.assets TO e6_g WITH GRANT OPTION; "
            "SET ROLE e6_g; GRANT SELECT ON public.assets TO goatcash_api WITH GRANT OPTION; "
            "RESET ROLE",
            "REVOKE SELECT ON public.assets FROM e6_g CASCADE; DROP ROLE e6_g",
        ),
        (
            # funkcja SECURITY DEFINER z EXECUTE dla PUBLIC (recenzja #165, M3)
            "CREATE FUNCTION public.e6_sd() RETURNS int LANGUAGE sql SECURITY DEFINER "
            "AS 'SELECT 1'",
            "DROP FUNCTION public.e6_sd()",
        ),
        (
            # audyt E7 (P3): „dane kompresji” bez chunka źródłowego (tabela X_compressed bez X)
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e6_sierota_compressed (x int); CREATE ROLE e6_s; "
            "GRANT USAGE ON SCHEMA _timescaledb_internal TO e6_s; "
            "GRANT SELECT ON _timescaledb_internal.e6_sierota_compressed TO e6_s "
            "WITH GRANT OPTION; SET ROLE e6_s; "
            "GRANT SELECT ON _timescaledb_internal.e6_sierota_compressed TO goatcash_api; "
            "RESET ROLE",
            "DROP TABLE _timescaledb_internal.e6_sierota_compressed; "
            "REVOKE USAGE ON SCHEMA _timescaledb_internal FROM e6_s; DROP ROLE e6_s",
        ),
        (
            # audyt E7 (P3): dane kompresji chunka tabeli spoza listy konta api (profiles; rodzic
            # nie może być hypertable, bo Timescale nie pozwala na dziedziczenie po niej)
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e6_n () INHERITS (public.profiles); "
            "CREATE TABLE _timescaledb_internal.e6_n_compressed (x int); CREATE ROLE e6_c; "
            "GRANT USAGE ON SCHEMA _timescaledb_internal TO e6_c; "
            "GRANT SELECT ON _timescaledb_internal.e6_n_compressed TO e6_c WITH GRANT OPTION; "
            "SET ROLE e6_c; "
            "GRANT SELECT ON _timescaledb_internal.e6_n_compressed TO goatcash_api; RESET ROLE",
            "DROP TABLE _timescaledb_internal.e6_n_compressed, _timescaledb_internal.e6_n; "
            "REVOKE USAGE ON SCHEMA _timescaledb_internal FROM e6_c; DROP ROLE e6_c",
        ),
        # recenzja P3 (W2, D2a, D2b): stara nazwa kompresji, rodzic o nazwie z listy spoza
        # public, chunk X w innym schemacie niż X_compressed
        (
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; CREATE TABLE "
            "_timescaledb_internal._compressed_hypertable_999 (x text); "
            "CREATE ROLE e6_h; GRANT USAGE ON SCHEMA _timescaledb_internal TO e6_h; "
            "GRANT SELECT ON _timescaledb_internal._compressed_hypertable_999 TO e6_h WITH GRANT "
            "OPTION; SET ROLE e6_h; "
            "GRANT SELECT ON _timescaledb_internal._compressed_hypertable_999 TO goatcash_api; "
            "RESET ROLE",
            "DROP TABLE _timescaledb_internal._compressed_hypertable_999; REVOKE USAGE ON SCHEMA "
            "_timescaledb_internal FROM e6_h; DROP ROLE e6_h",
        ),
        (
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; CREATE SCHEMA e6_obcy; CREATE "
            "TABLE e6_obcy.assets (x int); CREATE TABLE _timescaledb_internal.e6_q () INHERITS "
            "(e6_obcy.assets); CREATE TABLE _timescaledb_internal.e6_q_compressed (x int); "
            "CREATE ROLE e6_q; GRANT USAGE ON SCHEMA _timescaledb_internal TO e6_q; "
            "GRANT SELECT ON _timescaledb_internal.e6_q_compressed TO e6_q WITH GRANT OPTION; SET "
            "ROLE e6_q; "
            "GRANT SELECT ON _timescaledb_internal.e6_q_compressed TO goatcash_api; RESET ROLE",
            "DROP TABLE _timescaledb_internal.e6_q_compressed; DROP SCHEMA e6_obcy CASCADE; "
            "REVOKE USAGE ON SCHEMA _timescaledb_internal FROM e6_q; DROP ROLE e6_q",
        ),
        (
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; CREATE SCHEMA e6_inna; CREATE "
            "TABLE e6_inna.e6_w () INHERITS (public.assets); CREATE TABLE "
            "_timescaledb_internal.e6_w_compressed (x int); "
            "CREATE ROLE e6_w; GRANT USAGE ON SCHEMA _timescaledb_internal TO e6_w; "
            "GRANT SELECT ON _timescaledb_internal.e6_w_compressed TO e6_w WITH GRANT OPTION; SET "
            "ROLE e6_w; "
            "GRANT SELECT ON _timescaledb_internal.e6_w_compressed TO goatcash_api; RESET ROLE",
            "DROP TABLE _timescaledb_internal.e6_w_compressed; DROP SCHEMA e6_inna CASCADE; "
            "REVOKE USAGE ON SCHEMA _timescaledb_internal FROM e6_w; DROP ROLE e6_w",
        ),
    ],
)
def test_ownership_and_other_grants_abort(
    applied: str, deploy_dir: Path, grant: str, undo: str
) -> None:
    """Recenzja #141 (W2, ta sama luka w koncie api): własność obiektu, uprawnienie do bazy,
    funkcji i uprawnienia domyślne przerywają wdrożenie (pg_shdepend)."""
    db = '"' + database(applied) + '"'
    with psycopg.connect(applied, autocommit=True) as conn:  # SET ROLE w jednej sesji
        for sql in grant.format(db=db).split("; "):
            conn.execute(sql)  # type: ignore[arg-type]
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode != 0
        assert "nadmiarowe uprawnienia" in result.stderr
    finally:
        for sql in undo.format(db=db).split("; "):
            admin(applied, sql)
    assert run_script(applied, deploy_dir).returncode == 0


def test_hypertable_chunks_do_not_abort(applied: str, deploy_dir: Path) -> None:
    """Na Timescale GRANT na candles_ref przechodzi na chunki i dane kompresji
    w _timescaledb_internal; z danymi i po kompresji (jak na staging) skrypt nie może uznać tych
    wpisów za nadmiarowe. Bez Timescale (lokalnie) chunków nie ma i test sprawdza tylko przebieg
    z danymi."""
    with psycopg.connect(applied, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO assets (symbol, name) VALUES ('E6A', 'a'), ('E6Q', 'q') "
            "ON CONFLICT (symbol) DO NOTHING"
        )
        conn.execute(
            "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low, "
            "close, volume, sources) SELECT a.asset_id, q.asset_id, '1h', "
            "TIMESTAMPTZ '2026-01-01 00:00+00' + g * INTERVAL '30 days', 1, 1, 1, 1, 1, "
            "ARRAY['okx'] FROM assets a, assets q, generate_series(0, 3) g "
            "WHERE a.symbol = 'E6A' AND q.symbol = 'E6Q' ON CONFLICT DO NOTHING"
        )
        # staging: chunki starsze niż 90 dni są skompresowane (dane kompresji w osobnych
        # tabelach _timescaledb_internal, z GRANT przeniesionym z hypertable)
        timescale = conn.execute(
            "SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'"
        ).fetchone()
        if timescale:
            conn.execute(
                "SELECT compress_chunk(c, if_not_compressed => true) "
                "FROM show_chunks('public.candles_ref'::regclass) c"
            )
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
        with psycopg.connect(api_url(applied), autocommit=True) as conn:
            assert conn.execute(
                "SELECT count(*) FROM candles_ref r JOIN assets a ON a.asset_id = r.asset_id "
                "WHERE a.symbol = 'E6A'"
            ).fetchone() == (4,)
    finally:
        with psycopg.connect(applied, autocommit=True) as conn:
            if timescale:
                conn.execute(
                    "SELECT decompress_chunk(c, if_compressed => true) "
                    "FROM show_chunks('public.candles_ref'::regclass) c"
                )
            conn.execute(
                "DELETE FROM candles_ref WHERE asset_id IN "
                "(SELECT asset_id FROM assets WHERE symbol IN ('E6A', 'E6Q'))"
            )
            conn.execute("DELETE FROM assets WHERE symbol IN ('E6A', 'E6Q')")


def test_futures_basis_readable_by_api(applied: str, deploy_dir: Path) -> None:
    """S12a: konto api czyta najnowsze ceny kontraktów kwartalnych zapytaniem
    `PostgresQuarterlyReader` (najnowsza obserwacja każdego kontraktu); skrypt nie przerywa."""
    from goatcash.signals.api import PostgresQuarterlyReader  # noqa: PLC0415

    ins = (
        "INSERT INTO futures_basis (exchange, contract, asset_id, quote_asset_id, expiry, ts, "
        "spot, future, source) SELECT 'binance', 'S12AUSDT_270326', a.asset_id, q.asset_id, "
        "TIMESTAMPTZ '2027-03-26 08:00+00', %s, 100, %s, 'binance' FROM assets a, assets q "
        "WHERE a.symbol = 'S12A' AND q.symbol = 'S12Q'"
    )
    with psycopg.connect(applied, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO assets (symbol, name) VALUES ('S12A', 'a'), ('S12Q', 'q') "
            "ON CONFLICT (symbol) DO NOTHING"
        )
        conn.execute(ins, ("2026-12-15 08:00+00", 101.0))
        conn.execute(ins, ("2026-12-15 09:00+00", 102.0))
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
        reader = PostgresQuarterlyReader.from_url(api_url(applied))
        try:
            rows = reader.latest("S12Q", "binance", 0)
        finally:
            reader.close()
        assert [(r.base, r.contract, r.future) for r in rows] == [
            ("S12A", "S12AUSDT_270326", 102.0)
        ]
    finally:
        with psycopg.connect(applied, autocommit=True) as conn:
            conn.execute("DELETE FROM futures_basis WHERE contract = 'S12AUSDT_270326'")
            conn.execute("DELETE FROM assets WHERE symbol IN ('S12A', 'S12Q')")


def test_funding_rates_readable_by_api_in_compressed_chunks(applied: str, deploy_dir: Path) -> None:
    """S10b: konto api czyta `funding_rates` (prognoza fundingu) zapytaniem
    `PostgresFundingReader`, także ze skompresowanych chunków; skrypt nie przerywa."""
    from goatcash.signals.api import PostgresFundingReader  # noqa: PLC0415

    with psycopg.connect(applied, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO assets (symbol, name) VALUES ('S10A', 'a'), ('S10Q', 'q') "
            "ON CONFLICT (symbol) DO NOTHING"
        )
        conn.execute(
            "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
            "SELECT 'bybit', 'S10AS10Q', 'perp', a.asset_id, q.asset_id FROM assets a, assets q "
            "WHERE a.symbol = 'S10A' AND q.symbol = 'S10Q' ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO funding_rates (instrument_id, ts, rate, source) SELECT i.instrument_id, "
            "TIMESTAMPTZ '2026-01-01 00:00+00' + g * INTERVAL '40 days', 0.0001 * g, 'bybit' "
            "FROM instruments i, generate_series(0, 3) g WHERE i.symbol = 'S10AS10Q' "
            "ON CONFLICT DO NOTHING"
        )
        timescale = conn.execute(
            "SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'"
        ).fetchone()
        if timescale:
            conn.execute(
                "SELECT compress_chunk(c, if_not_compressed => true) "
                "FROM show_chunks('public.funding_rates'::regclass) c"
            )
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
        reader = PostgresFundingReader.from_url(api_url(applied))
        try:
            got = reader.since("S10Q", "bybit", 0)
        finally:
            reader.close()
        rows = got["S10A"]
        assert [r for _, r in rows] == pytest.approx([0.0, 0.0001, 0.0002, 0.0003])
        assert [t for t, _ in rows] == sorted(t for t, _ in rows)
    finally:
        with psycopg.connect(applied, autocommit=True) as conn:
            if timescale:
                conn.execute(
                    "SELECT decompress_chunk(c, if_compressed => true) "
                    "FROM show_chunks('public.funding_rates'::regclass) c"
                )
            conn.execute(
                "DELETE FROM funding_rates WHERE instrument_id IN "
                "(SELECT instrument_id FROM instruments WHERE symbol = 'S10AS10Q')"
            )
            conn.execute("DELETE FROM instruments WHERE symbol = 'S10AS10Q'")
            conn.execute("DELETE FROM assets WHERE symbol IN ('S10A', 'S10Q')")


def test_compressed_data_of_listed_table_does_not_abort(applied: str, deploy_dir: Path) -> None:
    """Audyt E7 (P3), druga strona: dane kompresji (X_compressed) chunka tabeli z listy konta
    api z SELECT (także od innego nadającego, którego skrypt nie odbierze) nie przerywają."""
    sql = (
        "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
        "CREATE TABLE _timescaledb_internal.e6_ok () INHERITS (public.assets); "
        "CREATE TABLE _timescaledb_internal.e6_ok_compressed (x int); CREATE ROLE e6_k; "
        "GRANT USAGE ON SCHEMA _timescaledb_internal TO e6_k; "
        "GRANT SELECT ON _timescaledb_internal.e6_ok_compressed TO e6_k WITH GRANT OPTION; "
        "SET ROLE e6_k; "
        "GRANT SELECT ON _timescaledb_internal.e6_ok_compressed TO goatcash_api; RESET ROLE"
    )
    with psycopg.connect(applied, autocommit=True) as conn:
        for part in sql.split("; "):
            conn.execute(part)  # type: ignore[arg-type]
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
    finally:
        for part in (
            "DROP TABLE _timescaledb_internal.e6_ok_compressed, _timescaledb_internal.e6_ok",
            "REVOKE USAGE ON SCHEMA _timescaledb_internal FROM e6_k",
            "DROP ROLE e6_k",
        ):
            admin(applied, part)


def test_carry_models_readable_by_api(applied: str, deploy_dir: Path) -> None:
    """S11: konto api czyta ostatni trening carry zapytaniem `PostgresCarryStore.latest_model`
    (konfiguracja na stronie), bez prawa zapisu."""
    import json  # noqa: PLC0415
    import time  # noqa: PLC0415

    from goatcash.signals.api import PostgresCarryStore  # noqa: PLC0415

    sha = "a1" * 32
    artifact = f"carry_168h_{sha[:12]}"
    cfg: dict[str, Any] = {"status": "wyłączony",
                           "model": {"artifact_id": artifact, "manifest_sha256": sha},
                           **dict.fromkeys(("trained_at", "walk_forward", "recent_365d",
                                            "entry_1h", "features_version"), 0)}  # fmt: skip
    files = {"manifest.json": "{}", "model.txt": "tree", "calibration.json": "{}"}
    trained = int(time.time()) - 60
    with psycopg.connect(applied, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO carry_models (artifact_id, manifest_sha256, trained_at, config, files) "
            "VALUES (%s, %s, to_timestamp(%s), %s::jsonb, %s::jsonb)",
            (artifact, sha, trained, json.dumps(cfg), json.dumps(files)),
        )
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
        store = PostgresCarryStore.from_url(api_url(applied), read_only=True)
        try:
            m = store.latest_model()
        finally:
            store.close()
        assert m is not None
        assert (m.artifact_id, m.trained_ms, m.config) == (artifact, trained * 1000, cfg)
        with psycopg.connect(applied, autocommit=True) as conn:
            write = conn.execute(
                "SELECT has_table_privilege('goatcash_api', 'carry_models', "
                "'INSERT, UPDATE, DELETE, TRUNCATE')"
            ).fetchone()
        assert write == (False,)
    finally:
        with psycopg.connect(applied, autocommit=True) as conn:
            conn.execute("DELETE FROM carry_models")


def test_forecast_guard_readable_by_api_but_not_the_ledger(applied: str, deploy_dir: Path) -> None:
    """S14 (decyzja S32): konto api czyta stan strażnika prognoz zapytaniem `read_guard`
    (połączenie czytnika sygnałów), bez prawa zapisu i bez dostępu do samego dziennika."""
    import time  # noqa: PLC0415

    from goatcash.signals.api import LiveStat, PostgresSignalReader, read_guard  # noqa: PLC0415

    with psycopg.connect(applied, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO forecast_guard (horizon_h, forecast_key, cases, hits, days, "
            "first_made_at, off, updated_at) VALUES (168, 'nie_dotknie_ponizej_0.95', 40, 33, "
            "12, to_timestamp(1797379200), true, now())"
        )
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
        reader = PostgresSignalReader.from_url(api_url(applied))
        try:
            got = read_guard(reader.connection, int(time.time() * 1000))
        finally:
            reader.close()
        assert got == {
            (168, "nie_dotknie_ponizej_0.95"): LiveStat(40, 33, 12, 1_797_379_200_000, off=True)
        }
        with psycopg.connect(applied, autocommit=True) as conn:
            rights = conn.execute(
                "SELECT has_table_privilege('goatcash_api', 'forecast_guard', "
                "'INSERT, UPDATE, DELETE, TRUNCATE'), "
                "has_table_privilege('goatcash_api', 'forecast_ledger', 'SELECT')"
            ).fetchone()
        assert rights == (False, False)
    finally:
        with psycopg.connect(applied, autocommit=True) as conn:
            conn.execute("DELETE FROM forecast_guard")


def test_shadow_ledger_readable_by_api_without_write(applied: str, deploy_dir: Path) -> None:
    """S16 (decyzja S34): konto api czyta dziennik trybu cienia zapytaniem `shadow_decisions`
    (połączenie czytnika sygnałów) i nie może go zmienić."""
    from goatcash.signals.api import PostgresSignalReader, shadow_decisions  # noqa: PLC0415

    with psycopg.connect(applied, autocommit=True) as conn:
        # H2 (S18): decyzja z modelem swojego miesiąca (migracja 0018)
        row = conn.execute(
            "INSERT INTO shadow_models (hypothesis, config_version, month, features, model, "
            "calibration, n_fit, n_cal, sha256, created_at) VALUES ('short_24h_s15', "
            """'cien-2026-12-16c', '2026-01-01', '["r1"]'::jsonb, repeat('x', 200), """
            """'{"x": [0, 1], "y": [0, 1]}'::jsonb, 10, 3, repeat('a', 64), """
            "'2026-01-02 00:00:00+00') ON CONFLICT (hypothesis, config_version, month) "
            "DO UPDATE SET hypothesis = EXCLUDED.hypothesis RETURNING model_id"
        ).fetchone()
        assert row is not None
        conn.execute(
            "INSERT INTO shadow_ledger (hypothesis, config_version, made_at, hold_h, cost, picks, "
            "model_id, created_at) VALUES ('short_24h_s15', 'cien-2026-12-16c', "
            "'2026-01-05 06:00:00+00', 24, 0.003, "
            """'[{"asset": "BTC", "side": "short", "score": 0.7}]'::jsonb, %s, """
            "'2026-01-05 06:01:00+00')",
            (row[0],),
        )
    try:
        result = run_script(applied, deploy_dir)
        assert result.returncode == 0, result.stderr
        reader = PostgresSignalReader.from_url(api_url(applied))
        try:
            (got,) = shadow_decisions(reader.connection, "short_24h_s15")
        finally:
            reader.close()
        assert [(p.asset, p.side) for p in got.decision.picks] == [("BTC", "short")]
        assert got.status == "open"
        assert (got.decision.delay_h, got.decision.model_id) == (1, row[0])
        with psycopg.connect(applied, autocommit=True) as conn:
            rights = conn.execute(
                "SELECT has_table_privilege('goatcash_api', 'shadow_ledger', "
                "'INSERT, UPDATE, DELETE, TRUNCATE')"
            ).fetchone()
        assert rights == (False,)
    finally:
        with psycopg.connect(applied, autocommit=True) as conn:
            conn.execute("DELETE FROM shadow_ledger")
