"""Migracja 0016 (S16, decyzja S34): dziennik trybu cienia (`db-migration-test`, Docker).

- H1 tylko w poniedziałek 00:00 UTC z trzymaniem 168 h, zapis w godzinie decyzji;
- jedna decyzja na hipotezę i chwilę; rozliczenie raz, nie przed terminem, `void` dobę
  po nim; trafienie tylko z wynikiem > 0, pudło z wynikiem ≤ 0;
- rozliczonej decyzji ani treści decyzji nie da się zmienić (wyzwalacz);
- w dół i z powrotem w górę bez błędów.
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
MONDAY = "2026-01-05 00:00:00+00"  # poniedziałek, dawno: rozliczenie teraz jest po terminie
INSERT = (
    "INSERT INTO shadow_ledger (hypothesis, config_version, made_at, hold_h, cost, picks, "
    "created_at) VALUES (%(hyp)s, %(v)s, %(m)s::timestamptz, %(h)s, %(c)s, %(p)s::jsonb, "
    "%(m)s::timestamptz + %(lag)s::interval) RETURNING decision_id"
)
PICKS = '[{"asset": "BTC", "side": "long", "score": 0.1}]'


def row(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "hyp": "momentum_ranking_7d",
        "v": "cien-2026-12-16",
        "m": MONDAY,
        "h": 168,
        "c": 0.003,
        "p": PICKS,
        "lag": "5 minutes",
    }
    out.update(kw)
    return out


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


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0016")
    return db_url


def test_ledger_checks(migrated: str) -> None:
    did = execute(migrated, INSERT, row())[0][0]
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, INSERT, row())
    bad = [
        row(m="2026-01-06 00:00:00+00"),  # wtorek
        row(m="2026-01-05 01:00:00+00"),  # poniedziałek, ale nie 00:00
        row(m="2026-01-05 00:30:00+00"),  # poza pełną godziną
        row(h=24),  # H1 trzyma 168 h
        row(lag="-1 minute"),  # zapis przed decyzją
        row(lag="1 hour"),  # dopisany po godzinie decyzji
        row(hyp="nowa_hipoteza"),
        row(v="cien-zmieniona"),
        row(c=0.06),
        row(c=-0.001),
        row(p="[]"),
        row(p='{"asset": "BTC"}'),
    ]
    for params in bad:
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, INSERT, params)
    # H2 (inna hipoteza) może mieć decyzje codziennie o pełnej godzinie i trzymanie 24 h
    execute(migrated, INSERT, row(hyp="short_24h_s15", m="2026-01-06 06:00:00+00", h=24))
    # rozliczenie: trafienie tylko z wynikiem > 0 i nogami, chwilę ustawia baza
    upd = "UPDATE shadow_ledger SET status = %s, net = %s, legs = %s::jsonb WHERE decision_id = %s"
    for status, net, legs in (
        ("hit", None, "[]"),
        ("hit", -0.01, "[]"),
        ("miss", 0.01, "[]"),
        ("hit", 0.01, None),
        ("void", 0.01, None),
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, upd, (status, net, legs, did))
    with pytest.raises(psycopg.errors.RaiseException, match="treść decyzji"):
        execute(migrated, "UPDATE shadow_ledger SET picks = '[{\"asset\": \"ETH\"}]'::jsonb "
                          "WHERE decision_id = %s", (did,))  # fmt: skip
    execute(migrated, upd.replace("WHERE", ", settled_at = made_at WHERE"),
            ("hit", 0.02, "[]", did))  # fmt: skip
    got = execute(
        migrated,
        "SELECT status, net, now() - settled_at < interval '1 minute' FROM shadow_ledger "
        "WHERE decision_id = %s",
        (did,),
    )
    assert got == [("hit", 0.02, True)]
    with pytest.raises(psycopg.errors.RaiseException, match="nie zmienia"):
        execute(migrated, upd, ("miss", -0.01, "[]", did))
    # przed terminem nie da się rozliczyć (ani `void`): decyzja z bieżącego poniedziałku
    monday = (
        "date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' - make_interval(days => "
        "(extract(isodow FROM now() AT TIME ZONE 'UTC')::int - 1))"
    )
    sql = INSERT.replace(
        "%(m)s::timestamptz + %(lag)s::interval", f"({monday}) + interval '1 minute'"
    ).replace("%(m)s::timestamptz", f"({monday})")
    fresh = int(execute(migrated, sql, row())[0][0])
    for status, net, legs in (("hit", 0.01, "[]"), ("miss", -0.01, "[]"), ("void", None, None)):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, upd, (status, net, legs, fresh))


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0015", down=True)
    assert execute(db_url, "SELECT to_regclass('public.shadow_ledger')")[0][0] is None
    alembic(db_url, "0016")
    assert execute(db_url, "SELECT count(*) FROM shadow_ledger")[0][0] == 0
