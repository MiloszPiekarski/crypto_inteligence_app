"""Migracja 0030 (E11a-1, E11a-6; rozmowa 06): `trade_outcomes` i rola `goatcash_learning`
(Docker; cel `make learning-db-test`, bramka G11a, wymaganie F-24).

- wynik transakcji zapisuje się z kontrolą pól i tylko do dopisywania (UPDATE, DELETE: błąd);
- rola uczenia: SELECT i INSERT wyłącznie na `trade_outcomes`; żadnego prawa zapisu do innych
  tabel (w tym tabeli limitów ryzyka, także utworzonej po migracji), sekwencji ani schematu;
  próba zapisu limitu = odmowa bazy;
- w dół (także z kontem logowania w roli i uprawnieniem spoza migracji) i znów w górę.
Marker `migration`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
INSERT = (
    "INSERT INTO trade_outcomes (source, strategy_id, pair, side, decision_at, exit_at, regime, "
    "features, net_return, label) VALUES (%(src)s, 'ema-12-26', 'BTC/USDT', %(side)s, "
    "%(d)s, %(exit)s, 'boczny', %(f)s, %(r)s, %(l)s) RETURNING outcome_id"
)


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


def alembic(db_url: str, target: str, *, down: bool = False) -> None:
    cfg = Config(str(PLATFORM / "alembic.ini"))
    os.environ["GOATCASH_DATABASE_URL"] = db_url.replace("postgresql://", "postgresql+psycopg://")
    (command.downgrade if down else command.upgrade)(cfg, target)


def execute(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


def row(**over: Any) -> dict[str, Any]:
    base = {"src": "backtest", "side": "long", "d": "2026-12-01 10:00+00",
            "exit": "2026-12-01 14:00+00",
            "f": '{"rsi": 31.5}', "r": 0.012, "l": 1}  # fmt: skip
    return base | over


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0030")
    return db_url


def as_learning(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    """Zapytanie z uprawnieniami roli uczenia (`SET ROLE`, jak w innych testach ról)."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("SET ROLE goatcash_learning")
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


def test_outcome_checks_and_append_only(migrated: str) -> None:
    oid = int(execute(migrated, INSERT, row())[0][0])
    assert oid > 0
    # każdy zły wiersz w innej chwili decyzji (bez kolizji z kluczem unikalnym)
    for i, bad in enumerate((
        {"src": "live"}, {"side": "both"}, {"exit": "2026-11-30 00:00+00"}, {"f": "[1]"},
        {"r": float("nan")}, {"r": -11.0}, {"l": 2},
    )):  # fmt: skip
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, INSERT, row(d=f"2026-12-01 0{i}:00+00") | bad)
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, INSERT, row())
    for sql in (
        "UPDATE trade_outcomes SET net_return = 0",
        "DELETE FROM trade_outcomes",
        "TRUNCATE trade_outcomes",
    ):
        with pytest.raises(psycopg.errors.RaiseException, match="tylko do dopisywania"):
            execute(migrated, sql)
    with pytest.raises(psycopg.errors.RaiseException, match="obiekt JSON liczb"):
        execute(migrated, INSERT, row(d="2026-12-02 00:00+00", f='{"rsi": "31"}'))


def test_learning_role_writes_only_trade_outcomes(migrated: str) -> None:
    # created_at podane przez rolę uczenia jest nadpisywane przez bazę
    as_learning(
        migrated,
        INSERT.replace(", label) VALUES", ", label, created_at) VALUES").replace(
            "%(l)s) RETURNING", "%(l)s, '2000-01-01 00:00+00') RETURNING"
        ),
        row(side="short", r=-0.02, l=-1),
    )
    assert as_learning(migrated, "SELECT count(*) FROM trade_outcomes")[0][0] >= 1
    got = as_learning(
        migrated,
        "SELECT created_at > now() - interval '1 minute' FROM trade_outcomes WHERE side = 'short'",
    )
    assert got == [(True,)]
    writable = execute(
        migrated,
        "SELECT n.nspname || '.' || c.relname FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') "
        "AND n.nspname NOT IN ('pg_catalog', 'information_schema') "
        "AND (has_table_privilege('goatcash_learning', c.oid, 'INSERT') "
        "  OR has_table_privilege('goatcash_learning', c.oid, 'UPDATE') "
        "  OR has_table_privilege('goatcash_learning', c.oid, 'DELETE') "
        "  OR has_table_privilege('goatcash_learning', c.oid, 'TRUNCATE')) ORDER BY 1",
    )
    assert writable == [("public.trade_outcomes",)]
    sequences = execute(
        migrated,
        "SELECT c.relname FROM pg_class c WHERE c.relkind = 'S' "
        "AND (has_sequence_privilege('goatcash_learning', c.oid, 'UPDATE') "
        "  OR has_sequence_privilege('goatcash_learning', c.oid, 'USAGE'))",
    )
    assert sequences == []
    assert execute(migrated, "SELECT has_schema_privilege('goatcash_learning', 'public', "
                             "'CREATE'), has_schema_privilege('goatcash_learning', 'bot', "
                             "'USAGE')") == [(False, False)]  # fmt: skip


def test_risk_limit_write_refused_by_database(migrated: str) -> None:
    """Tabela limitów ryzyka (powstanie z botem, M6/M7) utworzona po migracji: rola uczenia nie
    ma do niej żadnego prawa (bez domyślnych uprawnień), zapis = odmowa bazy."""
    execute(migrated, "CREATE TABLE risk_limits_probe (key text PRIMARY KEY, value float8)")
    execute(migrated, "INSERT INTO risk_limits_probe VALUES ('max_exposure', 0.5)")
    for sql in (
        "UPDATE risk_limits_probe SET value = 1.0",
        "INSERT INTO risk_limits_probe VALUES ('kill_switch', 0)",
        "DELETE FROM risk_limits_probe",
        "SELECT * FROM risk_limits_probe",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            as_learning(migrated, sql)
    assert execute(migrated, "SELECT value FROM risk_limits_probe") == [(0.5,)]


def test_down_and_up(migrated: str) -> None:
    execute(migrated, "CREATE ROLE learning_login_probe LOGIN IN ROLE goatcash_learning")
    execute(migrated, "GRANT SELECT ON risk_limits_probe TO goatcash_learning")  # spoza 0030
    alembic(migrated, "0029", down=True)
    assert execute(migrated, "SELECT to_regclass('trade_outcomes')") == [(None,)]
    assert execute(migrated, "SELECT count(*) FROM pg_roles WHERE rolname = "
                             "'goatcash_learning'") == [(0,)]  # fmt: skip
    alembic(migrated, "0030")
    assert execute(migrated, "SELECT to_regclass('trade_outcomes') IS NOT NULL") == [(True,)]
    execute(migrated, "DROP ROLE learning_login_probe")
