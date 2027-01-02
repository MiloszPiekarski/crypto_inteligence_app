"""SQL roli konta właściciela z `.github/workflows/staging-admin.yml` na prawdziwym Postgresie.

Skrypt jest wycinany z workflow (ten sam tekst, który dostaje psql na serwerze) i uruchamiany
prawdziwym psql z obrazu bazy staging (`docker exec -i`, zmienne `-v rola` i `-v email` jak
w poleceniu zdalnym), na schemacie z migracji (`profiles`, wyzwalacz roli admin z 0020,
`audit_log` tylko do dopisywania):
- dokładnie jedno konto: rola zmieniona i wpis audytu `rola_zmieniona` w tej samej transakcji;
- zero albo więcej niż jedno konto (adres bez profilu, adres pasujący bez względu na wielkość
  liter do dwóch kont): transakcja wycofana, nic się nie zmienia;
- adres jest literałem (:'email'): cudzysłów w adresie nie wykonuje SQL;
- `admin` tylko dla konta z silnym logowaniem (ADR-0004: TOTP, passkey albo Google); odebranie
  roli działa zawsze.
Marker `db` (Docker). Lokalnie bez Dockera: `GOATCASH_TEST_DB_URL` i psql w PATH.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any, LiteralString

import psycopg
import pytest
import yaml
from alembic import command
from alembic.config import Config
from psycopg import sql as sql_text
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = ROOT / "services/platform"
WORKFLOW = ROOT / ".github/workflows/staging-admin.yml"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)


def role_sql() -> str:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = wf["jobs"]["staging-admin"]["steps"]
    run = next(str(s["run"]) for s in steps if s.get("name") == "rola konta właściciela")
    found = re.search(r"cat <<'SQL'\n(.*?)\nSQL\n", run, re.S)
    assert found, "brak skryptu SQL w kroku roli"
    return found.group(1) + "\n"


class Db:
    def __init__(self, url: str, container: str | None) -> None:
        self.url = url
        self.container = container

    def sql(self, sql: LiteralString, params: Any = None) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.url, autocommit=True) as conn:
            cur = conn.execute(sql, params)
            return cur.fetchall() if cur.description else []

    def psql(self, rola: str, email: str) -> list[str]:
        """Jak polecenie zdalne workflow: psql -X -q -At -v rola -v email -f -."""
        args = ["-X", "-q", "-At", "-v", f"rola={rola}", "-v", f"email={email}", "-f", "-"]
        if self.container:
            cmd = ["docker", "exec", "-i", self.container, "psql", "-U", "test", "-d", "test"]
        else:
            psql = shutil.which("psql")
            assert psql, "bez Dockera test wymaga psql w PATH"
            cmd = [psql, "-d", self.url]
        out = subprocess.run(  # noqa: S603 (stała lista argumentów, bez powłoki)
            [*cmd, *args], input=role_sql(), capture_output=True, text=True, check=True
        )
        return out.stdout.splitlines()


@pytest.fixture(scope="module")
def db() -> Iterator[Db]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        yield Db(url, None)
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield Db(url, pg.get_wrapped_container().id)


@pytest.fixture
def konta(db: Db) -> Db:
    db.sql('DELETE FROM "user"')
    for uid, email, profil, totp in (
        ("u-wlasciciel", "Wlasciciel@Example.test", True, False),
        ("u-totp", "totp@example.test", True, True),
        ("u-haslo", "haslo@example.test", True, False),
        ("u-inny", "inny@example.test", True, False),
        ("u-inny-duze", "INNY@example.test", True, False),
        ("u-bez-profilu", "bez-profilu@example.test", False, False),
    ):
        db.sql(
            'INSERT INTO "user" (id, name, email, "twoFactorEnabled") VALUES (%s, %s, %s, %s)',
            (uid, uid, email, totp),
        )
        if profil:
            db.sql("INSERT INTO profiles (user_id, public_id) VALUES (%s, %s)", (uid, uuid.uuid4()))
    # logowanie Google: właściciel i oba konta „inny” (test dwóch kont liczy konta, nie odrzuca
    # ich za brak silnego logowania); u-haslo ma tylko hasło
    for uid, provider in (
        ("u-wlasciciel", "google"),
        ("u-inny", "google"),
        ("u-inny-duze", "google"),
        ("u-bez-profilu", "google"),
        ("u-haslo", "credential"),
    ):
        db.sql(
            'INSERT INTO account (id, "accountId", "providerId", "userId") VALUES (%s, %s, %s, %s)',
            (f"a-{uid}", uid, provider, uid),
        )
    return db


def role(db: Db) -> dict[str, str]:
    return {str(u): str(r) for u, r in db.sql("SELECT user_id, role FROM profiles")}


def audit(db: Db) -> list[tuple[Any, ...]]:
    return db.sql(
        "SELECT actor, action, target, details FROM audit_log "
        "WHERE actor = 'wlasciciel:staging-admin' ORDER BY audit_id"
    )


def test_grant_and_revoke_admin_with_audit_in_one_transaction(konta: Db) -> None:
    before = len(audit(konta))
    assert konta.psql("admin", "wlasciciel@example.test") == [
        "zmienione=1 audyt=1 rola=admin",
        "zatwierdzone",
    ]
    assert role(konta)["u-wlasciciel"] == "admin"
    assert konta.psql("user", "wlasciciel@example.test") == [
        "zmienione=1 audyt=1 rola=user",
        "zatwierdzone",
    ]
    assert role(konta)["u-wlasciciel"] == "user"
    wpis = ("wlasciciel:staging-admin", "rola_zmieniona", "u-wlasciciel")
    assert audit(konta)[before:] == [
        (*wpis, {"z": "user", "na": "admin"}),
        (*wpis, {"z": "admin", "na": "user"}),
    ]


@pytest.mark.parametrize(
    ("email", "zmienione"),
    [
        ("bez-profilu@example.test", 0),  # konto bez profilu: najpierw logowanie na staging
        ("nikt@example.test", 0),
        ("inny@example.test", 2),  # dwa konta bez względu na wielkość liter: nic nie zmienia
        ("x') OR true; UPDATE profiles SET role = 'admin'; --", 0),
    ],
)
def test_anything_but_exactly_one_account_rolls_back(konta: Db, email: str, zmienione: int) -> None:
    before_roles, before_audit = role(konta), len(audit(konta))
    rola = "admin" if zmienione else "-"
    assert konta.psql("admin", email) == [
        f"zmienione={zmienione} audyt={zmienione} rola={','.join([rola] * zmienione) or '-'}",
        "wycofane",
    ]
    assert role(konta) == before_roles
    assert len(audit(konta)) == before_audit
    assert set(role(konta).values()) == {"user"}


def test_admin_only_with_strong_login_revoke_always(konta: Db) -> None:
    """ADR-0004: konto tylko z hasłem nie dostaje roli admin; TOTP wystarcza."""
    before = len(audit(konta))
    assert konta.psql("admin", "haslo@example.test") == ["zmienione=0 audyt=0 rola=-", "wycofane"]
    assert role(konta)["u-haslo"] == "user"
    assert konta.psql("admin", "totp@example.test") == [
        "zmienione=1 audyt=1 rola=admin",
        "zatwierdzone",
    ]
    konta.sql("UPDATE profiles SET role = 'admin' WHERE user_id = 'u-haslo'")
    assert konta.psql("user", "haslo@example.test") == [
        "zmienione=1 audyt=1 rola=user",
        "zatwierdzone",
    ]
    assert len(audit(konta)) == before + 2


# --- statystyki zapytań (akcje `top-zapytan` i `reset-statystyk-zapytan`, E15, 25.12.2026) ---


def stats_sql() -> str:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = wf["jobs"]["staging-admin"]["steps"]
    run = next(
        str(s["run"]) for s in steps if s.get("name") == "statystyki zapytań (pg_stat_statements)"
    )
    found = re.search(r"cat <<'SQL'\n(.*?)\nSQL\n", run, re.S)
    assert found, "brak skryptu SQL w kroku statystyk"
    return found.group(1) + "\n"


def stats(db: Db, tryb: str, *, check: bool = True) -> str:
    """Jak polecenie zdalne workflow: psql -X -q -v tryb -f - (superużytkownik, jak postgres)."""
    args = ["-X", "-q", "-v", f"tryb={tryb}", "-f", "-"]
    if db.container:
        cmd = ["docker", "exec", "-i", db.container, "psql", "-U", "test", "-d", "test"]
    else:
        psql = shutil.which("psql")
        assert psql, "bez Dockera test wymaga psql w PATH"
        cmd = [psql, "-d", db.url]
    out = subprocess.run(  # noqa: S603 (stała lista argumentów, bez powłoki)
        [*cmd, *args], input=stats_sql(), capture_output=True, text=True, check=check
    )
    return out.stdout + out.stderr


def compose_stats_args() -> list[str]:
    """Argumenty `-c` usługi postgres z compose staging dotyczące pg_stat_statements."""
    compose = yaml.safe_load(
        (ROOT / "infra/compose/staging/compose.yaml").read_text(encoding="utf-8")
    )
    command = [str(c) for c in compose["services"]["postgres"]["command"]]
    pairs = [command[i + 1] for i, c in enumerate(command) if c == "-c"]
    found = [p for p in pairs if "pg_stat_statements" in p]
    assert any(p.startswith("shared_preload_libraries=") for p in found), found
    return found


@pytest.fixture(scope="module")
def stats_db() -> Iterator[Db]:
    """Baza z modułem załadowanym tak jak na stagingu (argumenty z compose)."""
    if url := os.environ.get("GOATCASH_TEST_STATS_DB_URL"):
        yield Db(url, None)
        return
    flags = " ".join(f"-c {a}" for a in compose_stats_args())
    with PostgresContainer(PG_IMAGE, driver=None).with_command(f"postgres {flags}") as pg:
        yield Db(pg.get_connection_url(), pg.get_wrapped_container().id)


def test_query_stats_without_module_fails_loudly(db: Db) -> None:
    """Obraz bez pg_stat_statements w shared_preload_libraries (stan sprzed tej zmiany):
    jawny błąd, nie pusty wynik."""
    if "pg_stat_statements" in str(db.sql("SHOW shared_preload_libraries")[0][0]):
        pytest.skip("baza testowa ma moduł załadowany")
    out = stats(db, "top", check=False)
    assert "pg_stat_statements nie jest w shared_preload_libraries" in out


def test_query_stats_top_and_reset_with_least_privilege(stats_db: Db) -> None:
    """Obraz bazy staging ładuje pg_stat_statements; rozszerzenie w schemacie `goatcash_stats`
    bez praw PUBLIC (recenzja K1); odczyt pokazuje okno i tylko DML bez literałów i komentarzy;
    reset czyści statystyki; rola `goatcash_stats` bez logowania, bez zapisu, nikomu nienadana."""
    assert "pg_stat_statements" in str(stats_db.sql("SHOW shared_preload_libraries")[0][0])
    stats_db.sql("CREATE TABLE IF NOT EXISTS dane_probne (x text)")
    stats_db.sql("DROP ROLE IF EXISTS stats_probe")
    stats_db.sql("CREATE ROLE stats_probe NOLOGIN")  # jak konto procesu: tylko prawa PUBLIC
    reset = stats(stats_db, "reset")
    assert re.search(r"reset 20\d\d-\d\d-\d\dT", reset), reset
    # zapytanie z literałem, komentarz z adresem i polecenie z hasłem: nie mogą trafić do wyniku
    stats_db.sql("SELECT count(*) FROM pg_class WHERE relname = 'tajny@example.test'")
    stats_db.sql("SELECT 1 /* email: komentarz@example.test */ AS a")
    stats_db.sql("CREATE ROLE stats_probe_role LOGIN PASSWORD 'sekret-testowy-123'")
    stats_db.sql("DROP ROLE stats_probe_role")
    top = stats(stats_db, "top")
    assert re.search(r"od resetu 20\d\d-\d\d-\d\dT", top), top
    assert "pg_class" in top  # zapytanie widać (znormalizowane)
    for leak in ("tajny@example.test", "komentarz@example.test", "sekret-testowy-123"):
        assert leak not in top
    assert "CREATE ROLE stats_probe_role" not in top  # polecenia nie-DML pominięte
    # reset czyści: po nim zapytania z pg_class już nie ma
    assert re.search(r"reset 20", stats(stats_db, "reset"))
    assert "relname" not in stats(stats_db, "top")
    # rozszerzenie poza `public`, a jego obiekty niedostępne dla PUBLIC (konto procesu)
    ((schema,),) = stats_db.sql(
        "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
        "WHERE e.extname = 'pg_stat_statements'"
    )
    assert schema == "goatcash_stats"
    leaks = stats_db.sql(
        "SELECT c.oid::regclass::text FROM pg_class c JOIN pg_depend d ON d.objid = c.oid "
        "JOIN pg_extension e ON e.oid = d.refobjid WHERE e.extname = 'pg_stat_statements' "
        "AND has_any_column_privilege('stats_probe', c.oid, 'SELECT') "
        "UNION ALL SELECT p.oid::regprocedure::text FROM pg_proc p JOIN pg_depend d "
        "ON d.objid = p.oid JOIN pg_extension e ON e.oid = d.refobjid "
        "WHERE e.extname = 'pg_stat_statements' "
        "AND has_function_privilege('stats_probe', p.oid, 'EXECUTE')"
    )
    assert leaks == []
    ((usage,),) = stats_db.sql(
        "SELECT has_schema_privilege('stats_probe', 'goatcash_stats', 'USAGE')"
    )
    assert usage is False
    # najmniejsze uprawnienia i członkostwa w obie strony (recenzja D3)
    ((login, superuser, createrole),) = stats_db.sql(
        "SELECT rolcanlogin, rolsuper, rolcreaterole FROM pg_roles WHERE rolname = 'goatcash_stats'"
    )
    assert (login, superuser, createrole) == (False, False, False)
    ((members,),) = stats_db.sql(
        "SELECT array_agg(b.rolname ORDER BY b.rolname) FROM pg_auth_members m "
        "JOIN pg_roles b ON b.oid = m.roleid JOIN pg_roles u ON u.oid = m.member "
        "WHERE u.rolname = 'goatcash_stats'"
    )
    assert members == ["pg_read_all_stats"]
    stats_db.sql("GRANT goatcash_stats TO stats_probe")  # przypadkowe nadanie kontu procesu
    stats(stats_db, "top")
    ((granted,),) = stats_db.sql(
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles b ON b.oid = m.roleid "
        "WHERE b.rolname = 'goatcash_stats'"
    )
    assert granted == 0  # akcja odbiera rolę statystyk każdemu
    ((can_write,),) = stats_db.sql(
        "SELECT has_table_privilege('goatcash_stats', 'dane_probne', 'INSERT,UPDATE,DELETE,SELECT')"
    )
    assert can_write is False
    stats_db.sql("DROP ROLE stats_probe")


def test_query_stats_masking_on_unnormalized_text(db: Db) -> None:
    """Wyrażenia maskujące z workflow na tekście nieznormalizowanym (wpis wyparty z
    pg_stat_statements; recenzja D1, D2, N1): komentarze, '…' (także z \\ na końcu), E'…'
    z ucieczkami, $$…$$ i $tag$…$tag$ nie zostawiają sekretów."""
    sql = stats_sql()
    start = sql.index("left(regexp_replace(")
    expr = sql[start : sql.index(" AS zapytanie", start)].replace("s.query", "q")
    samples = [
        "SELECT 'C:\\' , 'sekret1' FROM t",
        "SELECT E'a\\'b sekret2', 'it''s sekret3' FROM t",
        "SELECT $$sekret4$$, $tag$sekret5$tag$ FROM t -- sekret6@example.test",
        "SELECT 1 /* sekret7@example.test */ AS a",
    ]
    with psycopg.connect(db.url, autocommit=True) as conn:
        conn.execute("SET search_path = pg_catalog")
        for sample in samples:
            query = sql_text.SQL(f"SELECT {expr} FROM (SELECT %s::text AS q) v")  # pyright: ignore[reportArgumentType]  # noqa: S608
            row = conn.execute(query, (sample,)).fetchone()
            assert row is not None
            assert "sekret" not in str(row[0]), (sample, row[0])


def test_compose_preload_is_image_default_plus_stats(db: Db) -> None:
    """Warunek rozmowy 01 (25.12.2026): compose ładuje dokładnie biblioteki domyślne obrazu
    (timescaledb, pg_textsearch) i pg_stat_statements; polecenia narzędziowe nie są śledzone."""
    args = compose_stats_args()
    if os.environ.get("GOATCASH_TEST_DB_URL"):
        default = "timescaledb,pg_textsearch"  # baza spoza obrazu staging: wartość z CI 25.12
    else:
        default = str(db.sql("SHOW shared_preload_libraries")[0][0])
        assert default == "timescaledb,pg_textsearch"
    assert f"shared_preload_libraries={default},pg_stat_statements" in args
    assert "pg_stat_statements.track_utility=off" in args


def processes_sql() -> str:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = wf["jobs"]["staging-admin"]["steps"]
    run = next(
        str(s["run"])
        for s in steps
        if s.get("name") == "procesy api, połączenia według roli i 503 backtestów"
    )
    found = re.search(r"cat <<'SQL'\n(.*?)\nSQL\n", run, re.S)
    assert found, "brak skryptu SQL w kroku procesów api"
    return found.group(1) + "\n"


def test_processes_counts_connections_by_role_without_query_text(db: Db) -> None:
    """`procesy-api` (E15, uwaga 01 z 30.12.2026): połączenia klientów według roli i stanu jako
    `pg_monitor`, bez tekstu zapytań i adresów; skrypt przechodzi bez błędu jako superużytkownik
    (jak `-U postgres` na serwerze) i liczy także otwarte w tej chwili połączenie testu."""
    if db.container:
        cmd = ["docker", "exec", "-i", db.container, "psql", "-U", "test", "-d", "test"]
    else:
        psql = shutil.which("psql")
        assert psql, "bez Dockera test wymaga psql w PATH"
        cmd = [psql, "-d", db.url]
    with psycopg.connect(db.url, autocommit=True) as held:
        held.execute("SELECT 1")
        out = subprocess.run(  # noqa: S603 (stała lista argumentów, bez powłoki)
            [*cmd, "-X", "-q", "-f", "-"],
            input=processes_sql(),
            capture_output=True,
            text=True,
            check=True,
        )
    text = out.stdout
    assert "rola" in text
    assert "polaczenia" in text
    assert "max_connections" in text
    (user,) = db.sql("SELECT current_user")[0]
    assert re.search(rf"^\s*{re.escape(str(user))}\s*\|\s*idle\s*\|\s*[1-9]", text, re.M), text
    assert "SELECT 1" not in text  # bez tekstu zapytań
    assert "ERROR" not in out.stderr


def jobs_sql() -> str:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = wf["jobs"]["staging-admin"]["steps"]
    run = next(
        str(s["run"])
        for s in steps
        if s.get("name") == "zadania TimescaleDB i log postgresa po północy UTC"
    )
    found = re.search(r"cat <<'SQL'\n(.*?)\nSQL\n", run, re.S)
    assert found, "brak skryptu SQL w kroku zadań bazy"
    return found.group(1) + "\n"


def test_db_jobs_lists_compression_policies_as_pg_monitor(db: Db) -> None:
    """`zadania-bazy` (E15, soak 3 z 02.01.2027): zadania TimescaleDB (polityki kompresji
    z migracji 0001, 0004 i 0012) są widoczne jako `pg_monitor` w transakcji tylko do odczytu;
    skrypt przechodzi bez błędu jako superużytkownik (jak `-U postgres` na serwerze)."""
    if db.container:
        cmd = ["docker", "exec", "-i", db.container, "psql", "-U", "test", "-d", "test"]
    else:
        psql = shutil.which("psql")
        assert psql, "bez Dockera test wymaga psql w PATH"
        cmd = [psql, "-d", db.url]
    out = subprocess.run(  # noqa: S603 (stała lista argumentów, bez powłoki)
        [*cmd, "-X", "-q", "-f", "-"],
        input=jobs_sql(),
        capture_output=True,
        text=True,
        check=True,
    )
    text = out.stdout
    assert "ERROR" not in out.stderr, out.stderr
    for column in ("zadanie", "procedura", "ostatni_start", "czas", "nastepny_start", "bledy"):
        assert column in text, text
    (expected,) = db.sql(
        "SELECT count(*) FROM timescaledb_information.jobs WHERE proc_name = 'policy_compression'"
    )[0]
    assert int(expected) >= 3  # candles_1m i inne z 0001, feature_values (0004), premium_index
    assert len(re.findall(r"\|\s*policy_compression\s*\|", text)) == int(expected), text
    assert "premium_index" in text
