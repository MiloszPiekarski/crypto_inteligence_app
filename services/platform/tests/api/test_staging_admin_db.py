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
