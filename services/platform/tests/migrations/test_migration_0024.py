"""Migracja 0024 (S27b, decyzja S47): dziennik prognoz wahań `volatility_ledger` (Docker).

- decyzja tylko w pierwszych 15 minutach dnia, którego dotyczy, i zapisana przed 00:15 UTC;
- twierdzenie −1/+1 albo abstencja; zapis tylko jako otwarta decyzja albo abstencja;
- rozliczenie: trafienie zgodne z zakresami, pudło także bez zakresu; po rozliczeniu bez zmian;
  treść decyzji się nie zmienia; rozliczenie najwcześniej po końcu dnia;
- w dół i znów w górę.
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
    "INSERT INTO volatility_ledger (config_version, asset, target_day, made_at, r_today, xhat, "
    "side, status, created_at) VALUES ('s27b-20806', %(a)s, %(d)s, %(m)s, 0.05, -3.2, %(s)s, "
    "%(st)s, %(c)s) RETURNING decision_id"
)
SETTLE = "UPDATE volatility_ledger SET status = %(st)s, r_next = %(r)s WHERE decision_id = %(id)s"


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


def dec(
    asset: str, day: str = "2026-12-10", made: str = "00:05", created: str = "00:06",
    side: int | None = -1,
) -> dict[str, Any]:  # fmt: skip
    return {
        "a": asset,
        "d": day,
        "m": f"{day} {made}+00",
        "c": f"{day} {created}+00",
        "s": side,
        "st": "abstain" if side is None else "open",
    }


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0024")
    return db_url


def insert(db: str, **kw: Any) -> int:
    return int(execute(db, INSERT, dec(**kw))[0][0])


def test_decision_only_in_first_minutes_and_before_the_fact(migrated: str) -> None:
    insert(migrated, asset="BTC")
    insert(migrated, asset="ETH", side=None)  # abstencja
    for kw in (
        {"asset": "SOL", "made": "00:16", "created": "00:16"},  # decyzja po 00:15
        {"asset": "SOL", "made": "00:05", "created": "00:15"},  # zapis po 00:15
        {"asset": "SOL", "made": "00:05", "created": "00:04"},  # zapis przed decyzją
        {"asset": "SOL", "day": "2026-12-10", "made": "00:05", "created": "00:06", "side": 2},
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert(migrated, **kw)
    # decyzja z poprzedniego dnia na dzień następny (przed końcem dnia t): odrzucona
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(
            migrated,
            INSERT,
            {**dec("XRP"), "m": "2026-12-09 23:55+00", "c": "2026-12-09 23:56+00"},
        )
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(migrated, asset="BTC")
    # zapis od razu jako rozliczony: odrzucony
    with pytest.raises(psycopg.errors.RaiseException):
        execute(migrated, INSERT, {**dec("ADA"), "st": "hit"})


def test_settlement_rules_and_immutability(migrated: str) -> None:
    a = insert(migrated, asset="LTC")  # „spokojniej” przy r_today 0,05
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, SETTLE, {"st": "hit", "r": 0.06, "id": a})  # zakres większy
    execute(migrated, SETTLE, {"st": "hit", "r": 0.04, "id": a})
    got = execute(migrated, "SELECT settled_at IS NOT NULL FROM volatility_ledger WHERE "
                            "decision_id = %s", (a,))  # fmt: skip
    assert got == [(True,)]
    with pytest.raises(psycopg.errors.RaiseException):
        execute(migrated, SETTLE, {"st": "miss", "r": 0.06, "id": a})
    b = insert(migrated, asset="DOT", side=1)  # „burzliwiej”
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, SETTLE, {"st": "miss", "r": 0.07, "id": b})  # to było trafienie
    execute(migrated, SETTLE, {"st": "miss", "r": None, "id": b})  # brak zakresu = pudło
    c = insert(migrated, asset="AVAX")
    with pytest.raises(psycopg.errors.RaiseException):
        execute(migrated, "UPDATE volatility_ledger SET side = 1 WHERE decision_id = %s", (c,))
    with pytest.raises(psycopg.errors.RaiseException):
        execute(migrated, "UPDATE volatility_ledger SET status = 'open' WHERE decision_id = %s",
                (c,))  # fmt: skip
    abst = execute(migrated, "SELECT decision_id FROM volatility_ledger WHERE asset = 'ETH'")
    with pytest.raises(psycopg.errors.RaiseException):
        execute(migrated, SETTLE, {"st": "hit", "r": 0.04, "id": abst[0][0]})


def test_settlement_only_after_the_day(migrated: str) -> None:
    today = execute(migrated, "SELECT (now() AT TIME ZONE 'UTC')::date::text")[0][0]
    d = int(
        execute(
            migrated,
            INSERT,
            {**dec("NEAR", day=today), "c": f"{today} 00:06+00", "m": f"{today} 00:05+00"},
        )[0][0]
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, SETTLE, {"st": "miss", "r": None, "id": d})


def test_down_and_up(db_url: str, migrated: str) -> None:
    alembic(migrated, "0023", down=True)
    assert execute(db_url, "SELECT to_regclass('public.volatility_ledger')")[0][0] is None
    alembic(db_url, "0024")
    assert execute(db_url, "SELECT count(*) FROM volatility_ledger")[0][0] == 0


LATE = (
    "INSERT INTO volatility_ledger (config_version, asset, target_day, made_at, r_today, xhat, "
    "side, status, late, created_at) VALUES ('s27b-20806', %(a)s, '2026-12-11', %(m)s, 0.05, "
    "-3.2, %(s)s, %(st)s, true, %(c)s)"
)


def test_late_decision_only_after_the_day_as_miss_or_abstain(migrated: str) -> None:
    """Recenzja S27b, W1: decyzja uzupełniona po końcu dnia to pudło albo abstencja."""
    after = {"m": "2026-12-12 01:00+00", "c": "2026-12-12 01:00+00"}
    execute(migrated, LATE, {"a": "BTC", "s": -1, "st": "miss", **after})
    execute(migrated, LATE, {"a": "ETH", "s": None, "st": "abstain", **after})
    got = execute(migrated, "SELECT status, settled_at IS NOT NULL FROM volatility_ledger WHERE "
                            "target_day = '2026-12-11' ORDER BY asset")  # fmt: skip
    assert got == [("miss", True), ("abstain", False)]
    in_day = {"m": "2026-12-11 12:00+00", "c": "2026-12-11 12:00+00"}
    with pytest.raises(psycopg.errors.CheckViolation):  # zapis jeszcze w dniu prognozy
        execute(migrated, LATE, {"a": "SOL", "s": -1, "st": "miss", **in_day})
    with pytest.raises(psycopg.errors.RaiseException):  # spóźniona nie może być otwarta
        execute(migrated, LATE, {"a": "XRP", "s": -1, "st": "open", **after})
    with pytest.raises(
        psycopg.errors.RaiseException
    ):  # twierdzenie spóźnione = pudło, nie abstencja
        execute(migrated, LATE, {"a": "ADA", "s": -1, "st": "abstain", **after})


def test_non_superuser_cannot_set_write_time(migrated: str) -> None:
    """Recenzja S27b, W4: chwilę zapisu ustawia wyzwalacz z `clock_timestamp()` dla każdego konta
    poza superużytkownikiem, więc podana chwila (i początek długiej transakcji) się nie liczy."""
    execute(migrated, "DROP ROLE IF EXISTS vol_test")
    execute(migrated, "CREATE ROLE vol_test")
    execute(migrated, "GRANT INSERT, SELECT ON volatility_ledger TO vol_test")
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("SET ROLE vol_test")
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(INSERT, dec("LINK", day="2026-12-10"))  # created_at 00:06 podane
