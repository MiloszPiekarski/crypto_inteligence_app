"""Migracja 0015 (S14, decyzja S32): dziennik prognoz na żywo i stan strażnika
(`db-migration-test`, Docker).

- zapis tylko na siatce 6 h i w godzinie decyzji (bez dopisywania wstecz i z przyszłości);
- klucz, poziom, horyzont, koszyk wahań i granice sprawdzane w bazie;
- jeden zapis na parę, horyzont, klucz i chwilę; rozliczenie raz, nie przed terminem;
- rozliczonego zapisu nie da się zmienić (wyzwalacz);
- stan strażnika: trafienia ≤ przypadki;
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
MADE = "2026-01-05 00:00:00+00"  # dawno: rozliczenie teraz jest po terminie
INSERT = (
    "INSERT INTO forecast_ledger (asset_id, quote_asset_id, horizon_h, forecast_key, level, "
    "made_at, price, low, high, regime, macro, shown, created_at) "
    "SELECT a.asset_id, q.asset_id, %(h)s, %(k)s, %(lv)s, %(m)s::timestamptz, %(p)s, %(lo)s, "
    "%(hi)s, %(rg)s, false, true, %(m)s::timestamptz + %(lag)s::interval "
    "FROM assets a, assets q WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'"
)


def row(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "h": 24,
        "k": "dwustronne_0.9",
        "lv": 0.9,
        "m": MADE,
        "p": 100.0,
        "lo": 95.0,
        "hi": 105.0,
        "rg": "zwykle",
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
    alembic(db_url, "0015")
    execute(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether') "
        "ON CONFLICT DO NOTHING",
    )
    return db_url


def test_ledger_checks(migrated: str) -> None:
    execute(migrated, INSERT, row())
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, INSERT, row())
    bad = [
        row(m="2026-12-16 13:00:00+00"),  # poza siatką 6 h
        row(lag="-1 minute"),  # zapis przed decyzją
        row(lag="1 hour"),  # dopisany po godzinie decyzji
        row(k="w_gore_0.9"),
        row(k="dwustronne_0.9; DROP"),
        row(lv=0.5),
        row(h=48),
        row(rg="ekstremalne"),
        row(lo=None, hi=None),
        row(lo=110.0, hi=105.0),
        row(p=0.0),
    ]
    for params in bad:
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, INSERT, params)
    # siatka strażnika ustawiana przez bazę (05.01.2026 = dzień 20458, podzielny przez 1, nie 7)
    assert execute(migrated, "SELECT on_grid FROM forecast_ledger") == [(True,)]
    execute(migrated, INSERT, row(h=168))
    assert execute(migrated, "SELECT on_grid FROM forecast_ledger WHERE horizon_h = 168") == [
        (False,)
    ]
    with pytest.raises(psycopg.errors.CheckViolation):  # niespójna siatka podana ręcznie
        execute(migrated, "UPDATE forecast_ledger SET on_grid = false WHERE horizon_h = 24")
    # rozliczenie: z wartością, raz; chwilę ustawia baza (W2), nie zapis
    fid = execute(migrated, "SELECT forecast_id FROM forecast_ledger WHERE horizon_h = 24")[0][0]
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, "UPDATE forecast_ledger SET status = 'hit' WHERE forecast_id = %s",
                (fid,))  # fmt: skip
    execute(migrated, "UPDATE forecast_ledger SET status = 'hit', observed = 101, "
                      "settled_at = made_at WHERE forecast_id = %s", (fid,))  # fmt: skip
    got = execute(
        migrated,
        "SELECT status, observed, now() - settled_at < interval '1 minute' "
        "FROM forecast_ledger WHERE forecast_id = %s",
        (fid,),
    )
    assert got == [("hit", 101.0, True)]
    with pytest.raises(psycopg.errors.RaiseException, match="nie zmienia"):
        execute(migrated, "UPDATE forecast_ledger SET status = 'miss' WHERE forecast_id = %s",
                (fid,))  # fmt: skip
    # przed terminem nie da się rozliczyć, `void` najwcześniej dobę po terminie
    now_grid = "date_trunc('day', now()) + interval '6 hours' * floor(extract(hour FROM now()) / 6)"

    def at(made: str, **kw: Any) -> int:
        sql = INSERT.replace(
            "%(m)s::timestamptz + %(lag)s::interval", f"({made}) + interval '1 minute'"
        ).replace("%(m)s::timestamptz", f"({made})")
        return int(execute(migrated, sql + " RETURNING forecast_id", row(**kw))[0][0])

    fresh = at(now_grid, k="nie_ponizej_0.9")
    for status, obs in (("hit", 100), ("void", None)):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, "UPDATE forecast_ledger SET status = %s, observed = %s "
                              "WHERE forecast_id = %s", (status, obs, fresh))  # fmt: skip
    old_void = at(f"({now_grid}) - interval '24 hours'", k="nie_powyzej_0.9", lo=None)
    with pytest.raises(psycopg.errors.CheckViolation):  # termin minął, ale nie doba po nim
        execute(migrated, "UPDATE forecast_ledger SET status = 'void' WHERE forecast_id = %s",
                (old_void,))  # fmt: skip


def test_guard_checks(migrated: str) -> None:
    sql = (
        "INSERT INTO forecast_guard (horizon_h, forecast_key, cases, hits, days, off, "
        "updated_at) VALUES (24, %s, %s, %s, 1, false, now())"
    )
    execute(migrated, sql, ("nie_ponizej_0.9", 10, 9))
    for params in (
        ("nie_ponizej_0.9x", 10, 9),
        ("nie_powyzej_0.9", 5, 6),
        ("dwustronne_0.8", -1, 0),
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, sql, params)


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0014", down=True)
    assert execute(db_url, "SELECT to_regclass('public.forecast_ledger')")[0][0] is None
    alembic(db_url, "0015")
    assert execute(db_url, "SELECT count(*) FROM forecast_ledger")[0][0] == 0
