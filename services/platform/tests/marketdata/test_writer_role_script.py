"""Prawdziwy `infra/compose/staging/ensure-writer-role.sh` na Postgresie z Timescale (#141, #155).

Konta `goatcash_ingest` (G4p) i `goatcash_worker` (G7p): jawne uprawnienia do tabel z listy, bez
ról grupowych (`goatcash_app` i `goatcash_readonly` widzą dane użytkowników i tabele bota).
Skrypt uruchamiany bez zmian przez atrapę `docker` (`scripts/staging_db_account.py`). Sprawdzamy:

- uprawnienia konta = dokładnie lista ze skryptu, LOGIN bez atrybutów i członkostw, limit 10;
- brak dostępu do danych użytkowników i bota, brak DELETE i TRUNCATE, brak eskalacji;
- drugie uruchomienie nic nie psuje; ręczne uprawnienia i członkostwa są odbierane;
  uprawnienie, którego nie da się odebrać (inny nadający, własność, funkcja, baza, uprawnienia
  domyślne), przerywa skrypt i cofa całą transakcję (hasło bez zmian);
- hasło nie trafia do argumentów procesu, zły format hasła i nieznane konto = odmowa.
To, że lista wystarcza prawdziwemu kodowi procesów, sprawdzają testy bazy ingestu, cech
i workera (łączą się tymi kontami). Marker `db` (Docker; `psql` z runnera). Lokalnie bez
Dockera: `GOATCASH_TEST_DB_URL` (baza po migracjach, konto z prawem tworzenia ról).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg.conninfo import conninfo_to_dict
from staging_db_account import SCRIPT, account_url, deploy_dir, run_writer_role
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = ROOT / "services/platform"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
PASSWORD = secrets.token_hex(24)  # losowane przy każdym uruchomieniu (format jak z deploy.sh)
KINDS = ["ingest", "worker"]
# CONNECTION LIMIT konta (worker: 11 połączeń procesu i raporty obok, lekcje 08.12.2026)
CONNLIMIT = {"ingest": 10, "worker": 20}
# Tabele z prawem SELECT na całej tabeli; INSERT i UPDATE tylko na kolumnach (lista w skrypcie,
# a niezależnie od niej kluczowe ograniczenia w test_grants_are_exactly_the_list).
EXPECTED_TABLES = {
    "ingest": {
        "assets",
        "candles",
        "candles_ref",
        "dq_events",
        "dq_status",
        "event_outbox",
        "funding_rates",
        "ingest_checkpoints",
        "instruments",
        "ext_daily",
        "ext_klines",
        "open_interest",
        "premium_index",
    },
    "worker": {
        "agents",
        "assessments",
        "assets",
        "candles_ref",
        # E4-16 (0024): replay cech czyta wersje ceny referencyjnej
        "candles_ref_versions",
        "carry_models",
        "carry_signals",
        "dq_status",
        "event_outbox",
        "evidence",
        "feature_sets",
        "feature_values",
        "forecast_guard",
        "forecast_ledger",
        "forecast_outcomes",
        "funding_rates",
        "instruments",
        "narratives",
        "notifications",
        # E5-1 (fs-1) i agent Derivatives (E7 pełne): odczyt OI kontraktów wieczystych
        "open_interest",
        "premium_index",
        "shadow_ledger",
        "signals",
        # H2 (S18): odczyt nowych źródeł do cech i rozliczenia, modele miesięczne
        "ext_daily",
        "ext_daily_values",
        "ext_klines",
        "shadow_models",
        # Prognoza wahań (S27b): dziennik decyzji
        "volatility_ledger",
        # Dziennik kwartalny (S26b): ceny kontraktów do zapisu i rozliczenia, dziennik wpisów
        "futures_basis",
        "quarterly_ledger",
    },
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
def work(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return deploy_dir(tmp_path_factory.mktemp("compose"))


def run(db_url: str, work: Path, kind: str, password: str = PASSWORD) -> str:
    result = run_writer_role(db_url, work, kind, password)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.fixture(scope="module", params=KINDS)
def kind(request: pytest.FixtureRequest, db_url: str, work: Path) -> str:
    name = str(request.param)
    run(db_url, work, name)
    assert f"konto goatcash_{name}: gotowe" in run(db_url, work, name)  # drugie: nic nie psuje
    return name


def admin(db_url: str, sql: str) -> None:
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(sql)  # type: ignore[arg-type]


def grants(db_url: str, kind: str) -> dict[str, str]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT table_schema || '.' || table_name, "
            "string_agg(privilege_type, ',' ORDER BY privilege_type) "
            "FROM information_schema.role_table_grants WHERE grantee = %s "
            # chunki hypertable (Timescale przenosi na nie GRANT z tabeli) sprawdza asercja
            # skryptu i test_hypertable_chunks_and_compression_do_not_abort; bez tego filtra
            # wynik zależał od kolejności testów (chunki z testu poprzedniego konta)
            "AND table_schema <> '_timescaledb_internal' GROUP BY 1",
            (f"goatcash_{kind}",),
        ).fetchall()
    return {str(r[0]): str(r[1]) for r in rows}


def script_grants(kind: str) -> str:
    """Lista uprawnień konta tak, jak buduje ją skrypt (`GRANTS=` i `GRANTS+=`, `$OUTBOX`)."""
    text = SCRIPT.read_text("utf-8")
    outbox = re.search(r'^OUTBOX="([^"]+)"', text, re.MULTILINE)
    section = re.search(rf"^  {kind}\)\n(.*?)^    ;;", text, re.MULTILINE | re.DOTALL)
    assert outbox is not None
    assert section is not None
    parts = re.findall(r'^    GRANTS\+?="([^"]+)"', section.group(1), re.MULTILINE)
    return "".join(parts).replace("$OUTBOX", outbox.group(1))


def column_grants(db_url: str, kind: str) -> dict[tuple[str, str], set[str]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT table_name, privilege_type, column_name "
            "FROM information_schema.column_privileges "
            "WHERE grantee = %s AND privilege_type IN ('INSERT', 'UPDATE', 'REFERENCES') "
            "AND table_schema <> '_timescaledb_internal'",  # chunki: jak w grants()
            (f"goatcash_{kind}",),
        ).fetchall()
    out: dict[tuple[str, str], set[str]] = {}
    for table, priv, col in rows:
        out.setdefault((str(table), str(priv)), set()).add(str(col))
    return out


def declared_columns(kind: str) -> dict[tuple[str, str], set[str]]:
    declared: dict[tuple[str, str], set[str]] = {}
    for entry in script_grants(kind).split(";"):
        rel, privs = entry.split("=")
        for priv in privs.split(","):
            name, _, cols = priv.partition("(")
            if cols:
                declared[(rel, name)] = set(cols.rstrip(")").split("|"))
    return declared


def test_grants_are_exactly_the_list(db_url: str, kind: str) -> None:
    assert grants(db_url, kind) == {f"public.{t}": "SELECT" for t in EXPECTED_TABLES[kind]}
    cols = column_grants(db_url, kind)
    assert cols == declared_columns(kind)
    # niezależnie od listy: treść zdarzeń i zapisanych dowodów nie do przepisania (M4, #165)
    assert cols[("event_outbox", "UPDATE")] == {"published_at"}
    assert {"payload", "type", "event_id"} <= cols[("event_outbox", "INSERT")]
    if kind == "worker":
        assert cols[("evidence", "UPDATE")] == {"status"}
        assert "created_at" not in cols[("evidence", "INSERT")]
        assert ("forecast_outcomes", "UPDATE") not in cols
        assert ("candles_ref", "INSERT") not in cols
        # E9: ocena zapisana raz, bez zmiany treści i czasu zapisu; DQ tylko do odczytu
        assert ("assessments", "UPDATE") not in cols
        assert "created_at" not in cols[("assessments", "INSERT")]
        assert "assessment_id" not in cols[("assessments", "INSERT")]
        assert ("dq_status", "INSERT") not in cols
        assert ("dq_status", "UPDATE") not in cols
        assert ("instruments", "INSERT") not in cols
        # S14: dziennik prognoz bez chwili zapisu w INSERT, UPDATE tylko rozliczenia
        assert cols[("forecast_ledger", "UPDATE")] == {"status", "observed"}
        assert "on_grid" not in cols[("forecast_ledger", "INSERT")]
        assert "created_at" not in cols[("forecast_ledger", "INSERT")]
        assert "forecast_id" not in cols[("forecast_ledger", "INSERT")]
    else:
        assert ("candles", "UPDATE") not in cols
        assert ("dq_events", "UPDATE") not in cols
    with psycopg.connect(account_url(db_url, kind, PASSWORD), autocommit=True) as conn:
        row = conn.execute(
            "SELECT rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls, "
            "rolconnlimit, (SELECT count(*) FROM pg_auth_members WHERE member = r.oid) "
            "FROM pg_roles r WHERE rolname = current_user"
        ).fetchone()
    assert row == (False, False, False, False, False, CONNLIMIT[kind], 0)


REWRITES = {
    "ingest": [
        "UPDATE event_outbox SET payload = '{}'",
        "UPDATE event_outbox SET type = 'x'",
        "UPDATE candles SET close = 0",
        "UPDATE dq_events SET decision = 'x'",
        "UPDATE candles_ref SET asset_id = asset_id",
        "INSERT INTO candles_ref (ingested_at) VALUES (now())",
        # E19c: zapisany funding i open interest bez nadpisywania
        "UPDATE funding_rates SET rate = 0",
        "UPDATE open_interest SET open_interest = 0",
        "DELETE FROM funding_rates",
        # S9: zapisana premia bez nadpisywania
        "UPDATE premium_index SET premium = 0",
        "DELETE FROM premium_index",
        # S12a: zapisana premia kontraktów kwartalnych bez nadpisywania
        "UPDATE futures_basis SET future = 0",
        "DELETE FROM futures_basis",
        "INSERT INTO futures_basis (ingested_at) VALUES (now())",
        "SELECT count(*) FROM futures_basis",
        # S17: świece zapisane raz; pierwsza wartość dzienna i chwile ustawia baza
        # Prognoza wahań (S27b): treści decyzji i chwili zapisu nie da się przepisać ani podać,
        # rozliczenia nie da się wpisać przy zapisie, decyzji nie da się usunąć
        "UPDATE volatility_ledger SET side = side",
        "UPDATE volatility_ledger SET made_at = made_at",
        "UPDATE volatility_ledger SET settled_at = now()",
        "INSERT INTO volatility_ledger (created_at) VALUES (now())",
        "INSERT INTO volatility_ledger (r_next) VALUES (0.1)",
        "DELETE FROM volatility_ledger",
        "UPDATE ext_klines SET close = 1",
        "DELETE FROM ext_klines",
        "INSERT INTO ext_klines (ingested_at) VALUES (now())",
        "UPDATE ext_daily SET first_value = 0",
        "UPDATE ext_daily SET first_seen_at = now()",
        "UPDATE ext_daily SET revised_at = now()",
        "UPDATE ext_daily SET day = day",
        "INSERT INTO ext_daily (first_seen_at) VALUES (now())",
        "DELETE FROM ext_daily",
        "UPDATE ext_daily_values SET value = 0",
        "DELETE FROM ext_daily_values",
        "INSERT INTO ext_daily_values (seen_at) VALUES (now())",
        "SELECT count(*) FROM ext_daily_values",
        # E4-16 (0024): wersje ceny referencyjnej dopisuje tylko wyzwalacz `candles_ref`
        "INSERT INTO candles_ref_versions (ts) VALUES (now())",
        "UPDATE candles_ref_versions SET close = 0",
        "DELETE FROM candles_ref_versions",
        "SELECT count(*) FROM candles_ref_versions",
    ],
    "worker": [
        "UPDATE evidence SET content_hash = repeat('0', 64)",
        "UPDATE evidence SET p_up = 0.9",
        "UPDATE evidence SET created_at = now() - interval '1 day'",
        "INSERT INTO evidence (created_at) VALUES (now())",
        "UPDATE forecast_outcomes SET brier = 0",
        "UPDATE event_outbox SET payload = '{}'",
        "UPDATE agents SET name = 'x'",
        "UPDATE feature_values SET as_of = as_of",
        "UPDATE assessments SET p_up = 0.9",
        "UPDATE assessments SET risk_level = 'niskie'",
        "DELETE FROM assessments",
        "UPDATE dq_status SET status = 'ok'",
        "INSERT INTO dq_status (dataset, instrument_id, status) VALUES ('x', 1, 'ok')",
        "UPDATE instruments SET active = false",
        # Ledger sygnałów (E19a): planu, pewności i chwili decyzji nie da się przepisać
        "UPDATE signals SET confidence = 0.9",
        "UPDATE signals SET as_of = as_of",
        "UPDATE signals SET stop = stop",
        "INSERT INTO signals (created_at) VALUES (now())",
        "DELETE FROM signals",
        "UPDATE notifications SET body = 'x'",
        "UPDATE notifications SET event_key = 'brief:2026-01-01'",
        # Dziennik carry (S9): planu, pewności i chwili decyzji nie da się przepisać
        "UPDATE carry_signals SET confidence = 0.9",
        "UPDATE carry_signals SET as_of = as_of",
        "UPDATE carry_signals SET premium_entry = 0",
        "INSERT INTO carry_signals (created_at) VALUES (now())",
        "DELETE FROM carry_signals",
        # Modele carry (S11): zapisany wynik treningu się nie zmienia i nie znika
        "UPDATE carry_models SET config = config",
        "DELETE FROM carry_models",
        "INSERT INTO carry_models (created_at) VALUES (now())",
        # Dziennik prognoz (S14): granic, chwili decyzji i flagi pokazania nie da się przepisać,
        # chwili zapisu nie da się podać, wpisu nie da się usunąć
        "UPDATE forecast_ledger SET low = 1",
        "UPDATE forecast_ledger SET shown = false",
        "UPDATE forecast_ledger SET made_at = made_at",
        "UPDATE forecast_ledger SET settled_at = now()",
        "UPDATE forecast_ledger SET on_grid = true",
        "INSERT INTO forecast_ledger (created_at) VALUES (now())",
        "DELETE FROM forecast_ledger",
        "UPDATE forecast_guard SET forecast_key = forecast_key",
        "DELETE FROM forecast_guard",
        # Tryb cienia (S16): treści decyzji i chwili zapisu nie da się przepisać ani podać,
        # rozliczenia nie da się wpisać przy zapisie, decyzji nie da się usunąć
        "UPDATE shadow_ledger SET picks = picks",
        "UPDATE shadow_ledger SET made_at = made_at",
        "UPDATE shadow_ledger SET cost = 0",
        "UPDATE shadow_ledger SET settled_at = now()",
        "INSERT INTO shadow_ledger (created_at) VALUES (now())",
        "INSERT INTO shadow_ledger (status) VALUES ('hit')",
        "DELETE FROM shadow_ledger",
        # H2 (S18): modelu decyzji nie da się podmienić; model miesiąca zapisany raz, bez
        # chwili zapisu podanej przez konto; nowe źródła tylko do odczytu
        "UPDATE shadow_ledger SET model_id = model_id",
        "UPDATE shadow_models SET model = model",
        "DELETE FROM shadow_models",
        "INSERT INTO shadow_models (created_at) VALUES (now())",
        "UPDATE shadow_models SET sha256 = sha256",
        "UPDATE ext_klines SET close = 1",
        "INSERT INTO ext_klines (source) VALUES ('binance')",
        "UPDATE ext_daily SET value = 0",
        "INSERT INTO ext_daily (source) VALUES ('alternative')",
        "INSERT INTO ext_daily_values (value) VALUES (0)",
        "INSERT INTO funding_rates (instrument_id, ts, rate, source) VALUES (1, now(), 0, 'x')",
        "INSERT INTO premium_index (instrument_id, ts, premium, source) VALUES (1, now(), 0, 'x')",
        # Agent Derivatives (E7 pełne): open interest tylko do odczytu
        "INSERT INTO open_interest (instrument_id, ts, open_interest, source) "
        "VALUES (1, now(), 0, 'x')",
        "UPDATE open_interest SET open_interest = 0",
        "DELETE FROM open_interest",
        # E4-16 (0024): wersje ceny referencyjnej tylko do odczytu
        "INSERT INTO candles_ref_versions (ts) VALUES (now())",
        "UPDATE candles_ref_versions SET close = 0",
        "DELETE FROM candles_ref_versions",
        # Dziennik kwartalny (S26b): treści wpisu i chwili zapisu nie da się przepisać ani podać,
        # rozliczenia nie da się wpisać przy zapisie, wpisu nie da się usunąć, cen nie da się
        # zapisać kontem workera
        "UPDATE quarterly_ledger SET spot = spot",
        "UPDATE quarterly_ledger SET locked = locked",
        "UPDATE quarterly_ledger SET settled_at = now()",
        "INSERT INTO quarterly_ledger (created_at) VALUES (now())",
        "INSERT INTO quarterly_ledger (realized) VALUES (0.1)",
        "DELETE FROM quarterly_ledger",
        "INSERT INTO futures_basis (spot) VALUES (1)",
        "UPDATE futures_basis SET future = 0",
    ],
}


def test_written_records_cannot_be_rewritten(db_url: str, kind: str) -> None:
    """Recenzja #165 (M4): UPDATE i INSERT tylko na kolumnach, które kod zapisuje: dowodu nie da się
    przepisać razem ze skrótem treści ani cofnąć jego czasu (zapis przed faktem, F-13), a treści
    zdarzeń w outbox nie da się zmienić przed wysłaniem."""
    with psycopg.connect(account_url(db_url, kind, PASSWORD), autocommit=True) as conn:
        for sql in REWRITES[kind]:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "sql",
    [
        'SELECT email FROM public."user"',
        "SELECT * FROM profiles",
        "SELECT address FROM notification_channels",
        "INSERT INTO bot.order_intents DEFAULT VALUES",
        "UPDATE bot.kill_switches SET engaged = false",
        "SELECT api_key_enc FROM bot.exchange_connections",
        "DELETE FROM candles_ref",
        "DELETE FROM event_outbox",
        "TRUNCATE event_outbox",
        "SET ROLE {admin}",
        "SET ROLE goatcash_app",
        "SET ROLE goatcash_readonly",
        "SET SESSION AUTHORIZATION {admin}",
        "CREATE ROLE e7_x",
        "CREATE TABLE e7_x (x int)",
        "SELECT pg_read_file('/etc/passwd')",
        "COPY (SELECT 1) TO PROGRAM 'true'",
        "SELECT * FROM pg_authid",
    ],
)
def test_no_user_data_bot_or_escalation(db_url: str, kind: str, sql: str) -> None:
    with (
        psycopg.connect(account_url(db_url, kind, PASSWORD), autocommit=True) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        # superużytkownik bazy testowej (w kontenerze CI nie nazywa się postgres)
        conn.execute(sql.format(admin=conninfo_to_dict(db_url)["user"]))  # type: ignore[arg-type]


def test_rerun_revokes_manual_grants(db_url: str, work: Path, kind: str) -> None:
    acc = f"goatcash_{kind}"
    admin(db_url, "DROP ROLE IF EXISTS e7_granter")
    admin(db_url, "CREATE ROLE e7_granter CREATEROLE")
    admin(db_url, "GRANT goatcash_executor TO e7_granter WITH ADMIN OPTION")
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("SET ROLE e7_granter")
        conn.execute(f"GRANT goatcash_executor TO {acc}")  # type: ignore[arg-type]
    for sql in (
        f"GRANT goatcash_app, goatcash_readonly TO {acc}",
        f"GRANT SELECT ON bot.exchange_connections TO {acc}",
        f'GRANT SELECT ON public."user" TO {acc}',
        f"GRANT DELETE, TRUNCATE ON public.candles_ref TO {acc}",
        f'GRANT SELECT (email) ON public."user" TO {acc}',
        f"GRANT USAGE ON SCHEMA bot TO {acc}",
        f"GRANT CREATE ON SCHEMA public TO {acc}",
        f"GRANT pg_read_server_files TO {acc}",
    ):
        admin(db_url, sql)
    try:
        run(db_url, work, kind)
        assert grants(db_url, kind) == {f"public.{t}": "SELECT" for t in EXPECTED_TABLES[kind]}
        assert column_grants(db_url, kind) == declared_columns(kind)
        with psycopg.connect(db_url, autocommit=True) as conn:
            assert conn.execute(
                "SELECT count(*) FROM pg_auth_members WHERE member = %s::regrole", (acc,)
            ).fetchone() == (0,)
            assert conn.execute(
                "SELECT has_schema_privilege(%s, 'bot', 'USAGE'), "
                "has_schema_privilege(%s, 'public', 'CREATE'), "
                "has_column_privilege(%s, 'public.\"user\"', 'email', 'SELECT')",
                (acc, acc, acc),
            ).fetchone() == (False, False, False)
    finally:
        admin(db_url, "DROP OWNED BY e7_granter")
        admin(db_url, "DROP ROLE e7_granter")


@pytest.mark.parametrize(
    ("grant", "undo"),
    [
        (
            "CREATE ROLE e7_owner; GRANT SELECT ON public.profiles TO e7_owner WITH GRANT OPTION; "
            "SET ROLE e7_owner; GRANT SELECT ON public.profiles TO {acc}; RESET ROLE",
            "REVOKE SELECT ON public.profiles FROM e7_owner CASCADE; DROP ROLE e7_owner",
        ),
        (
            "CREATE SCHEMA e7_inny; CREATE TABLE e7_inny.t (x int); "
            "GRANT SELECT ON e7_inny.t TO {acc}",
            "DROP SCHEMA e7_inny CASCADE",
        ),
        (
            "CREATE TABLE e7_wlasna (x int); ALTER TABLE e7_wlasna OWNER TO {acc}",
            "DROP TABLE e7_wlasna",
        ),
        (
            # opcja GRANT od innego nadającego (recenzja #165, M1): konto mogłoby nadać PUBLIC
            "CREATE ROLE e7_g; GRANT UPDATE ON public.event_outbox TO e7_g WITH GRANT OPTION; "
            "SET ROLE e7_g; GRANT UPDATE ON public.event_outbox TO {acc} WITH GRANT OPTION; "
            "RESET ROLE",
            "REVOKE UPDATE ON public.event_outbox FROM e7_g CASCADE; DROP ROLE e7_g",
        ),
        (
            # kopia danych w _timescaledb_internal, nadana przez innego (recenzja #165, I1)
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_kopia (x int); CREATE ROLE e7_o; "
            "GRANT USAGE ON SCHEMA _timescaledb_internal TO e7_o; "
            "GRANT SELECT ON _timescaledb_internal.e7_kopia TO e7_o WITH GRANT OPTION; "
            "SET ROLE e7_o; GRANT SELECT ON _timescaledb_internal.e7_kopia TO {acc}; RESET ROLE",
            "DROP TABLE _timescaledb_internal.e7_kopia; "
            "REVOKE USAGE ON SCHEMA _timescaledb_internal FROM e7_o; DROP ROLE e7_o",
        ),
        (
            # funkcja SECURITY DEFINER z EXECUTE dla PUBLIC (recenzja #165, M3)
            "CREATE FUNCTION public.e7_sd() RETURNS int LANGUAGE sql SECURITY DEFINER "
            "AS 'SELECT 1'",
            "DROP FUNCTION public.e7_sd()",
        ),
        (
            "GRANT CREATE ON DATABASE {db} TO {acc}",
            "REVOKE CREATE ON DATABASE {db} FROM {acc}",
        ),
        (
            "GRANT EXECUTE ON FUNCTION audit_log_append_only() TO {acc}",
            "REVOKE EXECUTE ON FUNCTION audit_log_append_only() FROM {acc}",
        ),
        (
            "ALTER DEFAULT PRIVILEGES GRANT SELECT ON TABLES TO {acc}",
            "ALTER DEFAULT PRIVILEGES REVOKE SELECT ON TABLES FROM {acc}",
        ),
        (
            "CREATE SCHEMA e7_s; CREATE SEQUENCE e7_s.q; GRANT USAGE ON SEQUENCE e7_s.q TO {acc}",
            "DROP SCHEMA e7_s CASCADE",
        ),
        (
            # schemat z przedrostkiem Timescale, ale nie _timescaledb_internal (jak katalog
            # i konfiguracja Timescale: zadania w tle); poza kontrolą tabel, nie poza pg_shdepend
            "CREATE SCHEMA _timescaledb_e7; CREATE TABLE _timescaledb_e7.t (x int); "
            "GRANT UPDATE ON _timescaledb_e7.t TO {acc}",
            "DROP SCHEMA _timescaledb_e7 CASCADE",
        ),
        (
            "CREATE SCHEMA timescaledb_e7; CREATE SEQUENCE timescaledb_e7.q; "
            "GRANT USAGE ON SEQUENCE timescaledb_e7.q TO {acc}",
            "DROP SCHEMA timescaledb_e7 CASCADE",
        ),
    ],
)
def test_unrevocable_grant_aborts_and_rolls_back(
    db_url: str, work: Path, kind: str, grant: str, undo: str
) -> None:
    """Uprawnienie od innego nadającego, spoza public i bot, własność, funkcja, baza, uprawnienia
    domyślne: REVOKE skryptu go nie odbiera, więc asercja przerywa wdrożenie; jedna transakcja
    (psql -1): nowe hasło nie zostaje ustawione."""
    acc = f"goatcash_{kind}"
    db = '"' + str(conninfo_to_dict(db_url)["dbname"]) + '"'
    with psycopg.connect(db_url, autocommit=True) as conn:
        for sql in grant.format(db=db, acc=acc).split("; "):
            conn.execute(sql)  # type: ignore[arg-type]
    try:
        result = run_writer_role(db_url, work, kind, "cd" * 24)
        assert result.returncode != 0
        assert re.search("nadmiarowe uprawnieni", result.stderr), result.stderr
    finally:
        for sql in undo.format(db=db, acc=acc).split("; "):
            admin(db_url, sql)
    with psycopg.connect(account_url(db_url, kind, PASSWORD), autocommit=True) as conn:
        assert conn.execute("SELECT 1").fetchone() == (1,)  # stare hasło działa
    assert "-1" in (work / "docker-args.log").read_text("utf-8").split()
    run(db_url, work, kind)


def test_rerun_resets_role_settings(db_url: str, work: Path, kind: str) -> None:
    acc = f"goatcash_{kind}"
    db = str(conninfo_to_dict(db_url)["dbname"])
    admin(db_url, f"ALTER ROLE {acc} SET statement_timeout = 0")
    admin(db_url, f"ALTER ROLE {acc} IN DATABASE \"{db}\" SET work_mem = '1GB'")
    admin(db_url, f"ALTER ROLE {acc} CREATEROLE CONNECTION LIMIT 100")
    run(db_url, work, kind)
    with psycopg.connect(db_url, autocommit=True) as conn:
        left = conn.execute(
            "SELECT count(*) FROM pg_db_role_setting WHERE setrole = %s::regrole", (acc,)
        ).fetchone()
        attrs = conn.execute(
            "SELECT rolcreaterole, rolconnlimit FROM pg_roles WHERE rolname = %s", (acc,)
        ).fetchone()
    assert left == (0,)
    assert attrs == (False, CONNLIMIT[kind])


def test_password_not_in_process_arguments(db_url: str, work: Path, kind: str) -> None:
    text = (work / "docker-args.log").read_text("utf-8")
    assert "compose exec -T postgres psql" in text
    assert PASSWORD not in text


@pytest.mark.parametrize("bad", ["", "ZLE-HASLO", "abc; DROP ROLE goatcash_ingest"])
def test_bad_password_format_refused(db_url: str, work: Path, kind: str, bad: str) -> None:
    result = run_writer_role(db_url, work, kind, bad)
    assert result.returncode != 0
    assert "PGPASSWORD musi być niepusty" in result.stdout


def test_unknown_account_refused(db_url: str, work: Path) -> None:
    result = run_writer_role(db_url, work, "api", PASSWORD)
    assert result.returncode != 0
    assert "nieznane konto" in result.stdout


def _assertion_setup() -> tuple[str, str, str]:
    """Tabela listy, funkcja `writer_allowed` i blok asercji ze skryptu (bez reszty skryptu)."""
    text = SCRIPT.read_text("utf-8")
    t0 = text.index("CREATE TEMP TABLE writer_grants")
    table = text[t0 : text.index(";\n", t0)].replace(":'grants'", "%s")
    f0 = text.index("CREATE FUNCTION pg_temp.writer_allowed")
    function = text[f0 : text.index("$f$;", f0) + len("$f$;")]
    start = text.index("DO $$\nDECLARE\n    acc CONSTANT")
    block = text[start : text.index("END $$;", start) + len("END $$;")]
    return table, function, block


@pytest.mark.parametrize(
    ("setup", "undo", "message"),
    [
        ("GRANT goatcash_app TO {acc}", "REVOKE goatcash_app FROM {acc}", "członkostwo"),
        ("ALTER ROLE {acc} CREATEROLE", "ALTER ROLE {acc} NOCREATEROLE", "członkostwo"),
        (
            "GRANT DELETE ON public.event_outbox TO {acc}",
            "REVOKE DELETE ON public.event_outbox FROM {acc}",
            "event_outbox DELETE",
        ),
        (
            "GRANT USAGE ON SCHEMA bot TO {acc}",
            "REVOKE USAGE ON SCHEMA bot FROM {acc}",
            "schemat",
        ),
        (
            "GRANT SELECT ON public.assets TO {acc} WITH GRANT OPTION",
            "REVOKE GRANT OPTION FOR SELECT ON public.assets FROM {acc}",
            "public.assets",
        ),
        (
            "GRANT UPDATE (content_hash) ON public.evidence TO {acc}",
            "REVOKE UPDATE (content_hash) ON public.evidence FROM {acc}",
            "evidence.content_hash UPDATE",
        ),
        (
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_kopia (x int); "
            "GRANT SELECT ON _timescaledb_internal.e7_kopia TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_kopia",
            "e7_kopia SELECT",
        ),
        (
            # „chunk” tabeli z listy (dziedziczy po assets) z prawem spoza listy
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_chunk () INHERITS (public.assets); "
            "GRANT SELECT, DELETE ON _timescaledb_internal.e7_chunk TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_chunk",
            "e7_chunk DELETE",
        ),
        (
            # dane kompresji (nowszy Timescale: X_compressed) bez chunka źródłowego X
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_sierota_compressed (x int); "
            "GRANT SELECT ON _timescaledb_internal.e7_sierota_compressed TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_sierota_compressed",
            "e7_sierota_compressed SELECT",
        ),
        (
            # dane kompresji chunka tabeli z listy, ale prawo spoza listy
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_c () INHERITS (public.assets); "
            "CREATE TABLE _timescaledb_internal.e7_c_compressed (x int); "
            "GRANT DELETE ON _timescaledb_internal.e7_c_compressed TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_c_compressed, _timescaledb_internal.e7_c",
            "e7_c_compressed DELETE",
        ),
        (
            # recenzja P3 (W1): dane kompresji chunka tabeli z listy, ale UPDATE na całej tabeli,
            # a lista daje UPDATE tylko na kolumnie (event_outbox: published_at)
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_o () INHERITS (public.event_outbox); "
            "CREATE TABLE _timescaledb_internal.e7_o_compressed (payload jsonb); "
            "GRANT SELECT, UPDATE ON _timescaledb_internal.e7_o_compressed TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_o_compressed, _timescaledb_internal.e7_o",
            "e7_o_compressed UPDATE",
        ),
        (
            # recenzja P3 (W2): stara nazwa kompresji Timescale bez powiązania z listą
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal._compressed_hypertable_999 (x text); "
            "GRANT SELECT ON _timescaledb_internal._compressed_hypertable_999 TO {acc}",
            "DROP TABLE _timescaledb_internal._compressed_hypertable_999",
            "_compressed_hypertable_999 SELECT",
        ),
        (
            # recenzja P3 (D2a): chunk X dziedziczy po tabeli o nazwie z listy, ale spoza public
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; CREATE SCHEMA e7_obcy; "
            "CREATE TABLE e7_obcy.assets (x int); "
            "CREATE TABLE _timescaledb_internal.e7_q () INHERITS (e7_obcy.assets); "
            "CREATE TABLE _timescaledb_internal.e7_q_compressed (x int); "
            "GRANT SELECT ON _timescaledb_internal.e7_q_compressed TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_q_compressed; DROP SCHEMA e7_obcy CASCADE",
            "e7_q_compressed SELECT",
        ),
        (
            # recenzja P3 (D2b): chunk X w innym schemacie niż dane kompresji X_compressed
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; CREATE SCHEMA e7_inna; "
            "CREATE TABLE e7_inna.e7_w () INHERITS (public.assets); "
            "CREATE TABLE _timescaledb_internal.e7_w_compressed (x int); "
            "GRANT SELECT ON _timescaledb_internal.e7_w_compressed TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_w_compressed; DROP SCHEMA e7_inna CASCADE",
            "e7_w_compressed SELECT",
        ),
        (
            # recenzja P3 (D2d): dane kompresji chunka tabeli spoza listy (dane użytkowników)
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_u () INHERITS (public.profiles); "
            "CREATE TABLE _timescaledb_internal.e7_u_compressed (x int); "
            "GRANT SELECT ON _timescaledb_internal.e7_u_compressed TO {acc}",
            "DROP TABLE _timescaledb_internal.e7_u_compressed, _timescaledb_internal.e7_u",
            "e7_u_compressed SELECT",
        ),
        (
            # „chunk” z dozwolonym prawem, ale z opcją GRANT
            "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
            "CREATE TABLE _timescaledb_internal.e7_chunk () INHERITS (public.assets); "
            "GRANT SELECT ON _timescaledb_internal.e7_chunk TO {acc} WITH GRANT OPTION",
            "DROP TABLE _timescaledb_internal.e7_chunk",
            "e7_chunk SELECT",
        ),
        (
            "CREATE FUNCTION public.e7_sd() RETURNS int LANGUAGE sql SECURITY DEFINER "
            "AS 'SELECT 1'",
            "DROP FUNCTION public.e7_sd()",
            "SECURITY DEFINER",
        ),
        (
            "REVOKE SELECT ON public.assets FROM {acc}",
            "GRANT SELECT ON public.assets TO {acc}",
            "brak uprawnienia z listy",
        ),
    ],
)
def test_assertion_block_alone(db_url: str, kind: str, setup: str, undo: str, message: str) -> None:
    """Gałęzie asercji, których skrypt w normalnym biegu nie osiąga (REVOKE i GRANT są przed
    nią): blok asercji wykonany osobno musi je odrzucić."""
    acc = f"goatcash_{kind}"
    table, function, block = _assertion_setup()

    def check() -> None:
        with psycopg.connect(db_url) as conn:
            conn.execute("SELECT set_config('goatcash.account', %s, true)", (acc,))
            conn.execute(table, (script_grants(kind),))  # type: ignore[arg-type]
            conn.execute(function)  # type: ignore[arg-type]
            conn.execute(block)  # type: ignore[arg-type]

    check()  # bez zmiany blok przechodzi (sprawdzenie, że test w ogóle może przejść)
    admin(db_url, setup.format(acc=acc))
    try:
        with pytest.raises(psycopg.errors.RaiseException, match=message):
            check()
    finally:
        admin(db_url, undo.format(acc=acc))


def test_assertion_accepts_chunks_and_compressed_data_of_listed_tables(
    db_url: str, kind: str
) -> None:
    """Druga strona kontroli _timescaledb_internal: chunk tabeli z listy (dziedziczy po niej)
    z prawem z listy i jego dane kompresji (X_compressed, nowszy Timescale) przechodzą."""
    acc = f"goatcash_{kind}"
    table, function, block = _assertion_setup()
    admin(
        db_url,
        "CREATE SCHEMA IF NOT EXISTS _timescaledb_internal; "
        "CREATE TABLE _timescaledb_internal.e7_ok () INHERITS (public.assets); "
        "CREATE TABLE _timescaledb_internal.e7_ok_compressed (x int); "
        f"GRANT SELECT ON _timescaledb_internal.e7_ok, _timescaledb_internal.e7_ok_compressed "
        f"TO {acc}",
    )
    try:
        with psycopg.connect(db_url) as conn:
            conn.execute("SELECT set_config('goatcash.account', %s, true)", (acc,))
            conn.execute(table, (script_grants(kind),))  # type: ignore[arg-type]
            conn.execute(function)  # type: ignore[arg-type]
            conn.execute(block)  # type: ignore[arg-type]
    finally:
        admin(
            db_url,
            "DROP TABLE _timescaledb_internal.e7_ok_compressed, _timescaledb_internal.e7_ok",
        )


UPSERT = {
    # te same polecenia co kod procesów (marketdata/_impl/pgstore.py, features/_impl/pgstore.py)
    "ingest": (
        "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low, close, "
        "volume, sources, source) SELECT a.asset_id, q.asset_id, '1h', "
        "TIMESTAMPTZ '2025-01-01 00:00+00', 2, 2, 2, 2, 2, ARRAY['okx'], 'okx' "
        "FROM assets a, assets q WHERE a.symbol = 'E7A' AND q.symbol = 'E7Q' "
        "ON CONFLICT (asset_id, quote_asset_id, timeframe, ts) DO UPDATE SET "
        "open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low, "
        "close = EXCLUDED.close, volume = EXCLUDED.volume, sources = EXCLUDED.sources, "
        "source = EXCLUDED.source, ingested_at = now() "
        "WHERE (candles_ref.open, candles_ref.high, candles_ref.low, candles_ref.close, "
        "candles_ref.volume, candles_ref.sources, candles_ref.source) IS DISTINCT FROM "
        "(EXCLUDED.open, EXCLUDED.high, EXCLUDED.low, EXCLUDED.close, EXCLUDED.volume, "
        "EXCLUDED.sources, EXCLUDED.source)",
        "SELECT close::float8 FROM candles_ref r JOIN assets a ON a.asset_id = r.asset_id "
        "WHERE a.symbol = 'E7A' AND r.ts = TIMESTAMPTZ '2025-01-01 00:00+00'",
    ),
    "worker": (
        "INSERT INTO feature_values AS fv (feature_set_id, asset_id, quote_asset_id, feature, "
        "as_of, data_cutoff, value, status) SELECT s.feature_set_id, a.asset_id, q.asset_id, "
        "'ret_log_24h', TIMESTAMPTZ '2025-01-01 00:00+00', TIMESTAMPTZ '2025-01-01 00:00+00', "
        "2, 'ok' FROM feature_sets s, assets a, assets q WHERE s.name = 'e7_test' "
        "AND a.symbol = 'E7A' AND q.symbol = 'E7Q' "
        "ON CONFLICT (feature_set_id, asset_id, quote_asset_id, feature, as_of) DO UPDATE "
        "SET value = EXCLUDED.value, status = EXCLUDED.status, "
        "data_cutoff = EXCLUDED.data_cutoff, ingested_at = now() "
        "WHERE (fv.value, fv.status, fv.data_cutoff) "
        "IS DISTINCT FROM (EXCLUDED.value, EXCLUDED.status, EXCLUDED.data_cutoff)",
        "SELECT v.value FROM feature_values v JOIN assets a ON a.asset_id = v.asset_id "
        "WHERE a.symbol = 'E7A' AND v.as_of = TIMESTAMPTZ '2025-01-01 00:00+00'",
    ),
}


def test_hypertable_chunks_and_compression_do_not_abort(db_url: str, work: Path, kind: str) -> None:
    """Na Timescale GRANT na hypertable przechodzi na chunki i chunki skompresowane
    w _timescaledb_internal; z danymi i po kompresji (jak na staging po 90 dniach) skrypt nie
    może uznać tych wpisów za nadmiarowe, a konto musi móc zrobić upsert w skompresowanym
    zakresie bez DELETE (recenzja #165, I3: ingest w candles_ref, worker w feature_values).
    Bez Timescale (lokalnie) chunków i kompresji nie ma."""
    hypertables = ("candles_ref", "feature_values")
    with psycopg.connect(db_url, autocommit=True) as conn:
        timescale = conn.execute(
            "SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'"
        ).fetchone()
        conn.execute(
            "INSERT INTO assets (symbol, name) VALUES ('E7A', 'a'), ('E7Q', 'q') "
            "ON CONFLICT (symbol) DO NOTHING"
        )
        conn.execute(
            "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low, "
            "close, volume, sources) SELECT a.asset_id, q.asset_id, '1h', "
            "TIMESTAMPTZ '2025-01-01 00:00+00' + g * INTERVAL '30 days', 1, 1, 1, 1, 1, "
            "ARRAY['okx'] FROM assets a, assets q, generate_series(0, 3) g "
            "WHERE a.symbol = 'E7A' AND q.symbol = 'E7Q' ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO feature_sets (name, version, definition, code_version) "
            "VALUES ('e7_test', '1', '{}', 't') ON CONFLICT DO NOTHING"
        )
        conn.execute(
            "INSERT INTO feature_values (feature_set_id, asset_id, quote_asset_id, feature, "
            "as_of, data_cutoff, value, status) SELECT s.feature_set_id, a.asset_id, q.asset_id, "
            "'ret_log_24h', TIMESTAMPTZ '2025-01-01 00:00+00' + g * INTERVAL '30 days', "
            "TIMESTAMPTZ '2025-01-01 00:00+00' + g * INTERVAL '30 days', 1, 'ok' "
            "FROM feature_sets s, assets a, assets q, generate_series(0, 3) g "
            "WHERE s.name = 'e7_test' AND a.symbol = 'E7A' AND q.symbol = 'E7Q' "
            "ON CONFLICT DO NOTHING"
        )
        if timescale:
            for table in hypertables:
                conn.execute(
                    "SELECT compress_chunk(c, if_not_compressed => true) "
                    "FROM show_chunks(%s::regclass) c",
                    (f"public.{table}",),
                )
    try:
        run(db_url, work, kind)
        upsert, check = UPSERT[kind]
        with psycopg.connect(account_url(db_url, kind, PASSWORD), autocommit=True) as conn:
            assert conn.execute(
                "SELECT count(*) FROM candles_ref r JOIN assets a ON a.asset_id = r.asset_id "
                "WHERE a.symbol = 'E7A'"
            ).fetchone() == (4,)
            conn.execute(upsert)  # type: ignore[arg-type]
            assert conn.execute(check).fetchone() == (2.0,)  # type: ignore[arg-type]
        run(db_url, work, kind)  # po zapisie w skompresowanym zakresie dalej bez nadmiaru
        if kind == "ingest":  # E4-16: wyzwalacz wersji działa także w skompresowanym chunku
            with psycopg.connect(db_url, autocommit=True) as conn:
                assert conn.execute(
                    "SELECT array_agg(v.close::float8 ORDER BY v.version_at) "
                    "FROM candles_ref_versions v JOIN assets a ON a.asset_id = v.asset_id "
                    "WHERE a.symbol = 'E7A' AND v.ts = TIMESTAMPTZ '2025-01-01 00:00+00'"
                ).fetchone() == ([1.0, 2.0],)
    finally:
        with psycopg.connect(db_url, autocommit=True) as conn:
            if timescale:
                for table in hypertables:
                    conn.execute(
                        "SELECT decompress_chunk(c, if_compressed => true) "
                        "FROM show_chunks(%s::regclass) c",
                        (f"public.{table}",),
                    )
            conn.execute(
                "DELETE FROM feature_values WHERE asset_id IN "
                "(SELECT asset_id FROM assets WHERE symbol IN ('E7A', 'E7Q'))"
            )
            conn.execute("DELETE FROM feature_sets WHERE name = 'e7_test'")
            conn.execute(
                "DELETE FROM candles_ref WHERE asset_id IN "
                "(SELECT asset_id FROM assets WHERE symbol IN ('E7A', 'E7Q'))"
            )
            conn.execute("DELETE FROM assets WHERE symbol IN ('E7A', 'E7Q')")


def test_ingest_account_writes_futures_basis_with_production_query(db_url: str, work: Path) -> None:
    """S12a (recenzja D11): konto ingest bez SELECT na `futures_basis` zapisuje premię zapytaniem
    `PostgresQuarterlyStore` (INSERT … ON CONFLICT DO NOTHING), konflikt nic nie nadpisuje."""
    from goatcash.marketdata._impl.quarterly import BasisRow, PostgresQuarterlyStore  # noqa: PLC0415

    run(db_url, work, "ingest")
    admin(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('S12B', 'b'), ('S12U', 'u') "
        "ON CONFLICT (symbol) DO NOTHING",
    )
    row = BasisRow("S12B", "S12BUSDT_270326", 1_806_048_000_000, 1_797_336_000_000, 100.0, 102.0)
    try:
        store = PostgresQuarterlyStore(
            psycopg.connect(account_url(db_url, "ingest", PASSWORD)), "S12U"
        )
        assert store.write("binance", [row]) == 1
        changed = BasisRow(row.base, row.contract, row.expiry_ms, row.ts_ms, row.spot, 1.0)
        assert store.write("binance", [changed]) == 0
        with psycopg.connect(db_url) as conn:
            got = conn.execute(
                "SELECT future FROM futures_basis WHERE contract = 'S12BUSDT_270326'"
            ).fetchall()
        assert got == [(102.0,)]
    finally:
        admin(db_url, "DELETE FROM futures_basis WHERE contract = 'S12BUSDT_270326'")
        admin(db_url, "DELETE FROM assets WHERE symbol IN ('S12B', 'S12U')")


def test_ingest_account_writes_external_sources(db_url: str, work: Path) -> None:
    """S17 (decyzja S35): konto ingest zapisuje świece Binance i Coinbase oraz dane dzienne
    zapytaniami `PostgresExternalStore`; ponowny zapis świecy nic nie zmienia, poprawka
    dzienna zmienia tylko bieżącą wartość (pierwsza i chwila jej zobaczenia zostają)."""
    from goatcash.marketdata._impl.external import (  # noqa: PLC0415
        DailyRow,
        KlineRow,
        PostgresExternalStore,
    )

    run(db_url, work, "ingest")
    admin(db_url, "INSERT INTO assets (symbol, name) VALUES ('S17B', 'b') "
                  "ON CONFLICT (symbol) DO NOTHING")  # fmt: skip
    ts = 1_797_292_800_000
    k = KlineRow("binance", "S17B", "USDT", ts, 10.0, 11.0, 9.0, 10.5, 100.0, 40.0)
    cb = KlineRow("coinbase", "S17B", "USD", ts, 10.0, 11.0, 9.0, 10.6, 5.0, None)
    day = ts // 86_400_000 * 86_400_000
    d = DailyRow("coinmetrics", "TxCnt", "S17B", day, 100.0)
    try:
        store = PostgresExternalStore(psycopg.connect(account_url(db_url, "ingest", PASSWORD)))
        assert store.last_kline("binance", "S17B", "USDT") is None
        assert store.write_klines([k, cb]) == 2
        assert store.write_klines([k]) == 0
        assert store.last_kline("binance", "S17B", "USDT") == ts
        assert store.last_kline("coinbase", "S17B", "USD") == ts
        assert store.write_daily([d]) == (1, 0)
        assert store.write_daily([d]) == (0, 0)
        assert store.write_daily([DailyRow(d.source, d.series, d.asset, d.day_ms, 120.0)]) == (0, 1)
        assert store.last_day("coinmetrics") == day
        with psycopg.connect(db_url) as conn:
            got = conn.execute(
                "SELECT value, first_value, revised_at IS NOT NULL FROM ext_daily "
                "WHERE asset = 'S17B'"
            ).fetchall()
        assert got == [(120.0, 100.0, True)]
        with psycopg.connect(db_url) as conn:  # historia: pierwsza wartość i poprawka (W1)
            hist = conn.execute(
                "SELECT value FROM ext_daily_values WHERE asset = 'S17B' ORDER BY seen_at"
            ).fetchall()
        assert hist == [(100.0,), (120.0,)]
    finally:
        admin(db_url, "DELETE FROM ext_daily WHERE asset = 'S17B'")
        admin(db_url, "DELETE FROM ext_klines WHERE asset_id IN "
                      "(SELECT asset_id FROM assets WHERE symbol = 'S17B')")  # fmt: skip
        admin(db_url, "DELETE FROM assets WHERE symbol = 'S17B'")


def test_worker_account_saves_and_reads_carry_model(db_url: str, work: Path) -> None:
    """S11 (decyzja S30): konto worker zapisuje wynik cotygodniowego treningu zapytaniem
    `PostgresCarryStore` i czyta najnowszy z plikami artefaktu; ten sam artefakt drugi raz
    nic nie zapisuje."""
    from goatcash.signals.api import PostgresCarryStore, StoredCarryModel  # noqa: PLC0415

    run(db_url, work, "worker")
    sha = "ef" * 32
    trained = (int(time.time()) - 60) * 1000
    cfg = {"status": "wyłączony", "model": {"artifact_id": f"carry_168h_{sha[:12]}",
                                            "manifest_sha256": sha},
           **dict.fromkeys(("trained_at", "walk_forward", "recent_365d", "entry_1h",
                            "features_version"), 0)}  # fmt: skip
    files = {"manifest.json": "{}", "model.txt": "tree", "calibration.json": "{}"}
    m = StoredCarryModel(f"carry_168h_{sha[:12]}", sha, trained, cfg)
    store = PostgresCarryStore.from_url(account_url(db_url, "worker", PASSWORD))
    try:
        assert store.insert_model(m, files)
        assert not store.insert_model(m, files)
        assert store.latest_model() == m
        assert store.model_files(m.artifact_id) == files
        assert store.model_files("carry_168h_000000000000") is None
    finally:
        store.close()
        admin(db_url, "DELETE FROM carry_models")


def test_worker_account_writes_and_settles_forecasts(db_url: str, work: Path) -> None:  # noqa: PLR0915
    """S14 (decyzja S32): konto worker zapisuje prognozy zapytaniami `PostgresForecastStore`
    w godzinie decyzji, rozlicza je po terminie i zapisuje stan strażnika; drugi zapis tej
    samej prognozy nic nie dodaje."""
    from dataclasses import replace  # noqa: PLC0415

    from goatcash.signals._impl.forecast_ledger import WindowAgg  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        ForecastRecord,
        LiveStat,
        PostgresForecastStore,
        PostgresSignalStore,
        read_guard,
    )

    run(db_url, work, "worker")
    admin(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether') "
        "ON CONFLICT DO NOTHING",
    )
    now = int(time.time() * 1000)
    made = now - now % (6 * 3_600_000)
    rec = ForecastRecord("BTC", "USDT", 24, "dwustronne_0.9", 0.9, made, 100.0, 95.0, 105.0,
                         "zwykle", macro=False, shown=True)  # fmt: skip
    signals = PostgresSignalStore.from_url(account_url(db_url, "worker", PASSWORD))
    store = PostgresForecastStore(signals.connection)
    try:
        if now - made < 3_600_000:  # zapis tylko w godzinie decyzji (CHECK w bazie)
            assert store.insert_forecasts([rec], now_ms=now) == 1
            assert store.insert_forecasts([rec], now_ms=now) == 0
        else:
            with pytest.raises(psycopg.errors.CheckViolation):
                store.insert_forecasts([rec], now_ms=now)
            admin(
                db_url,
                "INSERT INTO forecast_ledger (asset_id, quote_asset_id, horizon_h, forecast_key, "  # noqa: S608 (liczby z testu)
                "level, made_at, price, low, high, regime, macro, shown, created_at) "
                "SELECT a.asset_id, q.asset_id, 24, 'dwustronne_0.9', 0.9, "
                f"to_timestamp({made} / 1000.0), 100, 95, 105, 'zwykle', false, true, "
                f"to_timestamp({made} / 1000.0) FROM assets a, assets q "
                "WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'",
            )
        due = made + 24 * 3_600_000
        assert store.open_forecasts(due - 1) == []
        (s,) = store.open_forecasts(due)
        assert s.record == rec
        admin(db_url, "UPDATE forecast_ledger SET made_at = made_at - interval '2 days', "
                      "created_at = created_at - interval '2 days'")  # fmt: skip
        (s,) = store.open_forecasts(due)
        store.settle_forecast(s.forecast_id, "hit", 101.0)
        assert store.open_forecasts(due + 10 * 86_400_000) == []
        made2 = made - 2 * 86_400_000
        assert store.guard_inputs(0).window == {
            (24, "dwustronne_0.9"): WindowAgg(cases=1, hits=1, days=1, first_ms=made2)
        }
        # chwilę rozliczenia ustawia baza (recenzja S14, W2)
        with psycopg.connect(db_url, autocommit=True) as conn:
            lag = conn.execute(
                "SELECT extract(epoch FROM now() - settled_at) FROM forecast_ledger"
            ).fetchone()
        assert lag is not None
        assert 0 <= float(lag[0]) < 60
        stat = LiveStat(cases=1, hits=1, days=1, first_ms=made, off=False)
        store.save_guard({(24, "dwustronne_0.9"): stat}, now_ms=now)
        store.save_guard({(24, "dwustronne_0.9"): stat}, now_ms=now)
        assert read_guard(signals.connection, now) == {(24, "dwustronne_0.9"): stat}
        # klucz spoza nowego wyniku: wyzerowany, bez starych liczb (recenzja S14, B2)
        store.save_guard({}, now_ms=now + 1000)
        assert read_guard(signals.connection, now) == {
            (24, "dwustronne_0.9"): LiveStat(0, 0, 0, 0, off=False)
        }
        # stan sprzed ponad 3 h (worker stoi): bez liczb, flaga zostaje
        store.save_guard({(24, "dwustronne_0.9"): replace(stat, off=True)}, now_ms=now)
        assert read_guard(signals.connection, now + 4 * 3_600_000) == {
            (24, "dwustronne_0.9"): LiveStat(0, 0, 0, 0, off=True)
        }
        # siatka strażnika w SQL = `on_grid` w Pythonie (rozliczone zapisy sprzed okna)
        from goatcash.signals._impl.forecast_ledger import on_grid  # noqa: PLC0415

        day = 86_400_000
        base = (made // day - 400) * day
        admin(
            db_url,
            "INSERT INTO forecast_ledger (asset_id, quote_asset_id, horizon_h, forecast_key, "  # noqa: S608 (liczby z testu)
            "level, made_at, price, low, high, regime, macro, shown, created_at, status, "
            "observed, settled_at) SELECT a.asset_id, q.asset_id, h, 'nie_ponizej_0.9', 0.9, m, "
            "100, 95, NULL, 'zwykle', false, true, m, 'miss', 90, m + make_interval(hours => h) "
            "FROM assets a, assets q, unnest(ARRAY[24, 168, 720]) h, "
            f"generate_series(to_timestamp({base} / 1000.0), to_timestamp({base} / 1000.0) "
            "+ interval '400 days' - interval '6 hours', interval '6 hours') m "
            "WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'",
        )
        want = {
            (h, base + i * 6 * 3_600_000)
            for i in range(400 * 4)
            for h in (24, 168, 720)
            if on_grid(h, base + i * 6 * 3_600_000)
        }
        got = {
            (h, d)
            for (h, k), lst in store.guard_inputs(made + day).grid.items()
            if k == "nie_ponizej_0.9"
            for d, n, hits in lst
            if (n, hits) == (1, 0)
        }
        assert got == want
        assert len({m for h, m in want if h == 24}) == 400
    finally:
        signals.close()
        admin(db_url, "DELETE FROM forecast_guard")
        admin(db_url, "DELETE FROM forecast_ledger")


def test_worker_account_records_and_settles_shadow_decisions(db_url: str, work: Path) -> None:  # noqa: PLR0915
    """S16 (decyzja S34), S18: konto worker zapisuje decyzję trybu cienia zapytaniami
    `PostgresShadowStore` w godzinie decyzji (poza nią CHECK odrzuca zapis), czyta ją
    z powrotem bez zmian i rozlicza raz; chwilę rozliczenia ustawia baza, a wynik musi
    wynikać z nóg (wyzwalacz, recenzja S16, D1)."""
    from goatcash.signals._impl.shadow import Leg, Pick, settle  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        Bar,
        PostgresShadowStore,
        PostgresSignalStore,
        ShadowDecision,
        load_shadow,
    )

    run(db_url, work, "worker")
    version = load_shadow().version
    now = int(time.time() * 1000)
    hour = 3_600_000
    week = 7 * 86_400_000
    monday = (now - 4 * 86_400_000) // week * week + 4 * 86_400_000
    names = ["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "LINK", "AVAX"]
    picks = tuple(Pick(a, "long" if i < 4 else "short", 0.1 - i / 50) for i, a in enumerate(names))
    d = ShadowDecision("momentum_ranking_7d", version, monday, 168, 0.003, picks, ("TRX",))
    signals = PostgresSignalStore.from_url(account_url(db_url, "worker", PASSWORD))
    store = PostgresShadowStore(signals.connection)
    try:
        if now - monday < hour:
            assert store.insert_decision(d, now_ms=now)
            assert not store.insert_decision(d, now_ms=now)
        else:  # zapis poza godziną decyzji: CHECK w bazie
            with pytest.raises(psycopg.errors.CheckViolation):
                store.insert_decision(d, now_ms=now)
        h2_flow(db_url, signals.connection, store)
        h3_flow(db_url, signals.connection, store)
        old = ShadowDecision(d.hypothesis, version, monday - 2 * week, 168, 0.003, picks, ("TRX",))
        body = json.dumps([{"asset": p.asset, "side": p.side, "score": p.score} for p in picks])
        admin(
            db_url,
            "INSERT INTO shadow_ledger (hypothesis, config_version, made_at, hold_h, cost, "  # noqa: S608 (liczby z testu)
            f"picks, excluded, created_at) VALUES ('momentum_ranking_7d', '{version}', "
            f"to_timestamp({old.made_ms} / 1000.0), 168, 0.003, '{body}'::jsonb, "
            f"""'["TRX"]'::jsonb, to_timestamp({old.made_ms} / 1000.0))""",
        )
        rows = store.decisions("momentum_ranking_7d")
        assert rows[0].decision == old
        assert rows[0].status == "open"
        bars = {
            a: [Bar(old.made_ms + k * hour, 100.0, 101.0, 99.0, 100.0 + (i - 3.5) * (k == 167))
                for k in range(168)]
            for i, a in enumerate(names)
        }  # fmt: skip
        status, net, legs = settle(old, bars, old.due_ms)
        assert status in {"hit", "miss"}
        assert net is not None
        store.settle_decision(rows[0].decision_id, status, net, legs)
        got = store.decisions("momentum_ranking_7d")[0]
        assert (got.status, got.net, got.legs) == (status, net, legs)
        with psycopg.connect(db_url, autocommit=True) as conn:
            lag = conn.execute(
                "SELECT extract(epoch FROM now() - settled_at) FROM shadow_ledger "
                "WHERE status <> 'open'"
            ).fetchone()
        assert lag is not None
        assert 0 <= float(lag[0]) < 60
        # drugie rozliczenie nic nie zmienia (WHERE status = 'open'), a wprost: wyzwalacz
        store.settle_decision(rows[0].decision_id, "miss", -0.01, legs)
        assert store.decisions("momentum_ranking_7d")[0].status == status
        with (
            psycopg.connect(account_url(db_url, "worker", PASSWORD), autocommit=True) as conn,
            pytest.raises(psycopg.errors.RaiseException, match="nie zmienia"),
        ):
            conn.execute("UPDATE shadow_ledger SET status = 'void' WHERE status <> 'open'")
        # wynik spoza nóg kontem worker: wyzwalacz (recenzja S16, D1)
        fake = tuple(Leg(x.asset, x.side, x.entry, x.exit, x.ret) for x in legs)
        third = ShadowDecision(d.hypothesis, version, monday - 3 * week, 168, 0.003, picks)
        admin(
            db_url,
            "INSERT INTO shadow_ledger (hypothesis, config_version, made_at, hold_h, cost, "  # noqa: S608 (liczby z testu)
            f"picks, created_at) VALUES ('momentum_ranking_7d', '{version}', "
            f"to_timestamp({third.made_ms} / 1000.0), 168, 0.003, '{body}'::jsonb, "
            f"to_timestamp({third.made_ms} / 1000.0))",
        )
        third_id = next(
            x.decision_id
            for x in store.decisions("momentum_ranking_7d")
            if x.decision.made_ms == third.made_ms
        )
        with pytest.raises(psycopg.errors.RaiseException, match="wynik niezgodny"):
            store.settle_decision(third_id, "hit", 1e9, fake)
    finally:
        signals.close()
        admin(db_url, "DELETE FROM shadow_ledger")


def h3_flow(db_url: str, conn: Any, store: Any) -> None:
    """S20: konto worker zapisuje decyzję H3 (long BTC i ETH), czyta świece Binance i wartości
    dzienne (`PostgresH2Data`) i rozlicza decyzję; ceny sprawdza wyzwalacz (prawa konta
    worker do `ext_klines`). Chwilę zapisu ustawia administrator (jak w `h2_flow`)."""
    from datetime import UTC, datetime  # noqa: PLC0415

    from goatcash.signals._impl.settle import Bar  # noqa: PLC0415
    from goatcash.signals._impl.shadow import Pick, ShadowDecision  # noqa: PLC0415
    from goatcash.signals._impl.shadow_h2_store import PostgresH2Data  # noqa: PLC0415
    from goatcash.signals._impl.shadow_h3 import settle_h3  # noqa: PLC0415

    hour = 3_600_000
    v3 = "cien-2026-12-17a"
    made = int(datetime(2026, 2, 7, 0, tzinfo=UTC).timestamp() * 1000)
    admin(db_url, "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), "
                  "('ETH', 'Ethereum') ON CONFLICT DO NOTHING")  # fmt: skip
    for sym, px in (("BTC", 100), ("ETH", 50)):
        admin(
            db_url,
            "INSERT INTO ext_klines (source, asset_id, quote, ts, open, high, low, close, "  # noqa: S608 (liczby z testu)
            f"volume, taker_buy) SELECT 'binance', asset_id, 'USDT', to_timestamp(({made + hour} "
            f"+ k * 3600000) / 1000.0), {px}, {px} * 1.1, {px} * 0.9, {px} + (k = 167)::int, "
            f"1, 0.5 FROM assets, generate_series(0, 167) k WHERE symbol = '{sym}' "
            "ON CONFLICT DO NOTHING",
        )
    admin(db_url, "ALTER TABLE shadow_ledger ALTER COLUMN created_at "
                  "SET DEFAULT '2026-02-07 00:05:00+00'")  # fmt: skip
    try:
        legs_in = (Pick("BTC", "long", 0.02), Pick("ETH", "long", 0.02))
        d = ShadowDecision("stablecoin_7d_s19", v3, made, 168, 0.003, legs_in, delay_h=1)
        assert store.insert_decision(d, now_ms=made + 300_000)
        row = store.decisions("stablecoin_7d_s19")[0]
        assert row.decision == d
    finally:
        admin(db_url, "ALTER TABLE shadow_ledger ALTER COLUMN created_at SET DEFAULT now()")
    data = PostgresH2Data(conn)
    assert isinstance(data.daily_as_of(made - 400 * 86_400_000, made), dict)  # prawo odczytu
    bars: dict[str, list[Bar]] = {}
    for a in ("BTC", "ETH"):
        k = data.klines("binance", a, "USDT", d.entry_ms, d.due_ms)
        cols = zip(k.ts, k.open, k.high, k.low, k.close, strict=True)
        bars[a] = [Bar(int(t), float(o), float(h), float(lo), float(c)) for t, o, h, lo, c in cols]
    status, net, legs = settle_h3(d, bars, d.due_ms)
    assert (status, legs[0].entry, legs[0].exit, legs[1].exit) == ("hit", 100.0, 101.0, 51.0)
    assert net == pytest.approx((0.01 + 0.02) / 2 - 0.003)
    store.settle_decision(row.decision_id, status, net, legs)
    assert store.decisions("stablecoin_7d_s19")[0].status == "hit"


def h2_flow(db_url: str, conn: Any, store: Any) -> None:
    """S18: konto worker zapisuje model miesiąca i decyzję H2 (`PostgresModelStore`,
    `PostgresShadowStore`), czyta świece Binance (`PostgresH2Data`) i rozlicza decyzję; ceny
    rozliczenia sprawdza wyzwalacz, który czyta `ext_klines` prawami konta worker. Udany
    zapis o każdej porze testu (recenzja S16, D4): chwile zapisu ustawia tu administrator
    (domyślne wartości kolumn), prawa konta bez zmian."""
    from datetime import UTC, datetime  # noqa: PLC0415

    from goatcash.signals._impl.h2 import H2Model  # noqa: PLC0415
    from goatcash.signals._impl.settle import Bar  # noqa: PLC0415
    from goatcash.signals._impl.shadow import Pick, ShadowDecision  # noqa: PLC0415
    from goatcash.signals._impl.shadow_h2 import settle_h2  # noqa: PLC0415
    from goatcash.signals._impl.shadow_h2_store import (  # noqa: PLC0415
        PostgresH2Data,
        PostgresModelStore,
    )

    hour = 3_600_000
    v2 = "cien-2026-12-16c"
    made = int(datetime(2026, 1, 10, 6, tzinfo=UTC).timestamp() * 1000)
    month = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)
    admin(db_url, "INSERT INTO assets (symbol, name) VALUES ('S18A', 'S18 test') "
                  "ON CONFLICT DO NOTHING")  # fmt: skip
    admin(
        db_url,
        "INSERT INTO ext_klines (source, asset_id, quote, ts, open, high, low, close, volume, "  # noqa: S608 (liczby z testu)
        f"taker_buy) SELECT 'binance', asset_id, 'USDT', to_timestamp(({made + hour} + k * "
        "3600000) / 1000.0), 10, 10.5, 8.5, 10 - (k = 23)::int, 1, 0.5 FROM assets, "
        "generate_series(0, 23) k WHERE symbol = 'S18A' ON CONFLICT DO NOTHING",
    )
    admin(db_url, "ALTER TABLE shadow_models ALTER COLUMN created_at "
                  "SET DEFAULT '2026-01-02 00:00:00+00'")  # fmt: skip
    admin(db_url, "ALTER TABLE shadow_ledger ALTER COLUMN created_at "
                  "SET DEFAULT '2026-01-10 06:05:00+00'")  # fmt: skip
    try:
        models = PostgresModelStore(conn)
        m = H2Model(month, "tree\n" * 40, (0.0, 1.0), (0.0, 1.0), 400, 100)
        models.insert_model("short_24h_s15", v2, m)
        got = models.model_for("short_24h_s15", v2, month)
        assert got is not None
        assert got[1] == m
        d = ShadowDecision("short_24h_s15", v2, made, 24, 0.003, (Pick("S18A", "short", 0.7),),
                           delay_h=1, model_id=got[0])  # fmt: skip
        assert store.insert_decision(d, now_ms=made + 300_000)
        row = store.decisions("short_24h_s15")[0]
        assert row.decision == d
    finally:
        admin(db_url, "ALTER TABLE shadow_models ALTER COLUMN created_at SET DEFAULT now()")
        admin(db_url, "ALTER TABLE shadow_ledger ALTER COLUMN created_at SET DEFAULT now()")
    k = PostgresH2Data(conn).klines("binance", "S18A", "USDT", d.entry_ms, d.due_ms)
    bars = {"S18A": [Bar(int(t), float(o), 10.5, 8.5, float(c))
                     for t, o, c in zip(k.ts, k.open, k.close, strict=True)]}  # fmt: skip
    status, net, legs = settle_h2(d, bars, d.due_ms)
    assert (status, legs[0].entry, legs[0].exit) == ("hit", 10.0, 9.0)
    assert net == -(9.0 / 10.0 - 1) - 0.003
    store.settle_decision(row.decision_id, status, net, legs)
    assert store.decisions("short_24h_s15")[0].status == "hit"
