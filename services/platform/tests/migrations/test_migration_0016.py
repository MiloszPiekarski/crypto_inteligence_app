"""Migracja 0016 (S16, decyzja S34): dziennik trybu cienia (`db-migration-test`, Docker).

- H1 tylko w poniedziałek 00:00 UTC z trzymaniem 168 h, zapis w godzinie decyzji;
- jedna decyzja na hipotezę i chwilę; rozliczenie raz, nie przed terminem, `void` dobę
  po nim; trafienie tylko z wynikiem > 0, pudło z wynikiem ≤ 0;
- rozliczonej decyzji ani treści decyzji nie da się zmienić (wyzwalacz);
- w dół i z powrotem w górę bez błędów.
Marker `migration`.
"""

from __future__ import annotations

import json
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
ASSETS = ["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "LINK", "AVAX"]
PICKS = json.dumps(
    [{"asset": a, "side": "long" if i < 4 else "short", "score": 0.1 - i / 50}
     for i, a in enumerate(ASSETS)]
)  # fmt: skip
VERSION = "cien-2026-12-16b"


def legs(rets: list[float], picks: str = PICKS) -> str:
    return json.dumps(
        [{"asset": p["asset"], "side": p["side"], "entry": 100.0, "exit": 100.0 * (1 + r),
          "ret": 100.0 * (1 + r) / 100.0 - 1}
         for p, r in zip(json.loads(picks), rets, strict=True)]
    )  # fmt: skip


def net_of(rets: list[float]) -> float:
    """Wynik jak w kodzie: średnia long − średnia short − 2 · 0,003 (zwroty z nóg)."""
    r = [100.0 * (1 + x) / 100.0 - 1 for x in rets]
    return sum(r[:4]) / 4 - sum(r[4:]) / 4 - 2 * 0.003


def row(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "hyp": "momentum_ranking_7d",
        "v": VERSION,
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
    one = json.dumps([{"asset": "BTC", "side": "long", "score": 0.1}])
    bad = [
        row(m="2026-01-06 00:00:00+00"),  # wtorek
        row(m="2026-01-05 01:00:00+00"),  # poniedziałek, ale nie 00:00
        row(m="2026-01-05 00:30:00+00"),  # poza pełną godziną
        row(m="2026-01-12 00:00:00.4+00"),  # ułamek sekundy (recenzja S16, W2)
        row(h=24),  # H1 trzyma 168 h
        row(lag="-1 minute"),  # zapis przed decyzją
        row(lag="1 hour"),  # dopisany po godzinie decyzji
        row(hyp="nowa_hipoteza"),
        row(v="cien-zmieniona"),
        row(v="cien-2099-01-01"),  # H1 tylko w wersji preregistracji (D1)
        row(c=0.0),  # H1: koszt z preregistracji (D1)
        row(c=0.06),
        row(p="[]"),
        row(p='{"asset": "BTC"}'),
        row(p=one),  # H1: 4 + 4 nogi (D1)
    ]
    for params in bad:
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, INSERT, params)
    picks_bad = [
        json.dumps([{"x": 1}] * 8),
        json.dumps([{"asset": "BTC", "side": "long", "score": 0.1}] * 8),  # powtórzona para
        json.dumps([{"asset": a, "side": "long", "score": 0.1} for a in ASSETS]),  # bez short
        json.dumps([{"asset": a, "side": "up", "score": 0.1} for a in ASSETS]),
    ]
    for p in picks_bad:
        with pytest.raises(psycopg.errors.RaiseException, match="nogi decyzji"):
            execute(migrated, INSERT, row(p=p, m="2026-01-19 00:00:00+00"))
    # H2 (inna hipoteza) może mieć decyzje codziennie o pełnej godzinie i trzymanie 24 h
    execute(migrated, INSERT, row(hyp="short_24h_s15", m="2026-01-06 06:00:00+00", h=24, p=one))
    # rozliczenie: trafienie tylko z wynikiem > 0 i nogami zgodnymi z decyzją, wynik z nóg
    upd = "UPDATE shadow_ledger SET status = %s, net = %s, legs = %s::jsonb WHERE decision_id = %s"
    up = [0.05, 0.04, 0.03, 0.02, -0.01, -0.02, 0.0, 0.01]
    good = net_of(up)
    assert good > 0
    for status, net, lg in (
        ("hit", None, legs(up)),
        ("hit", -0.01, legs(up)),
        ("miss", 0.01, legs(up)),
        ("hit", good, None),
        ("void", good, None),
        ("hit", good, legs(up[:7], json.dumps(json.loads(PICKS)[:7]))),  # brak nogi
    ):  # CHECK albo wyzwalacz (wynik niezgodny z nogami), zależnie od kolejności sprawdzeń
        with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.RaiseException)):
            execute(migrated, upd, (status, net, lg, did))
    swapped = json.loads(legs(up))
    swapped[0]["asset"], swapped[1]["asset"] = swapped[1]["asset"], swapped[0]["asset"]
    fake = json.loads(legs(up))
    fake[0]["ret"] = 5.0  # zwrot niezgodny z ceną wejścia i wyjścia
    for status, net, lg, msg in (
        ("hit", good + 0.5, legs(up), "wynik niezgodny"),  # wynik spoza nóg (D1)
        ("hit", 1e9, legs(up), "wynik niezgodny"),
        ("hit", good, json.dumps(swapped), "nogi rozliczenia"),
        ("hit", good, json.dumps(fake), "nogi rozliczenia"),
    ):
        with pytest.raises(psycopg.errors.RaiseException, match=msg):
            execute(migrated, upd, (status, net, lg, did))
    with pytest.raises(psycopg.errors.RaiseException, match="treść decyzji"):
        execute(migrated, "UPDATE shadow_ledger SET picks = '[{\"asset\": \"ETH\"}]'::jsonb "
                          "WHERE decision_id = %s", (did,))  # fmt: skip
    with pytest.raises(psycopg.errors.RaiseException, match="treść decyzji"):
        execute(migrated, "UPDATE shadow_ledger SET excluded = '[\"BTC\"]'::jsonb "
                          "WHERE decision_id = %s", (did,))  # fmt: skip
    execute(migrated, upd.replace("WHERE", ", settled_at = made_at WHERE"),
            ("hit", good, legs(up), did))  # fmt: skip
    got = execute(
        migrated,
        "SELECT status, net, now() - settled_at < interval '1 minute' FROM shadow_ledger "
        "WHERE decision_id = %s",
        (did,),
    )
    assert got == [("hit", good, True)]
    with pytest.raises(psycopg.errors.RaiseException, match="nie zmienia"):
        execute(migrated, upd, ("miss", -0.01, legs(up), did))
    # przed terminem nie da się rozliczyć (ani `void`): decyzja z bieżącego poniedziałku
    monday = (
        "date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' - make_interval(days => "
        "(extract(isodow FROM now() AT TIME ZONE 'UTC')::int - 1))"
    )
    sql = INSERT.replace(
        "%(m)s::timestamptz + %(lag)s::interval", f"({monday}) + interval '1 minute'"
    ).replace("%(m)s::timestamptz", f"({monday})")
    fresh = int(execute(migrated, sql, row())[0][0])
    down = [-x for x in up]
    for status, net, lg in (
        ("hit", good, legs(up)),
        ("miss", net_of(down), legs(down)),
        ("void", None, None),
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, upd, (status, net, lg, fresh))
    # `void` najwcześniej dobę po terminie (D4): H2, trzymanie 24 h, termin 6 h temu
    hour = "date_trunc('hour', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' - interval '30 hours'"
    sql2 = INSERT.replace(
        "%(m)s::timestamptz + %(lag)s::interval", f"({hour}) + interval '1 minute'"
    ).replace("%(m)s::timestamptz", f"({hour})")
    recent = int(execute(migrated, sql2, row(hyp="short_24h_s15", h=24, p=one))[0][0])
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, upd, ("void", None, None, recent))
    execute(migrated, upd, ("miss", -0.02 - 2 * 0.003, legs([-0.02], one), recent))


def test_forecast_ledger_rejects_fractional_seconds(migrated: str) -> None:
    """Recenzja S16, W2: ułamek sekundy w chwili decyzji dziennika prognoz (0015) nie obejdzie
    UNIQUE (`::bigint` zaokrąglał)."""
    execute(
        migrated,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether') "
        "ON CONFLICT DO NOTHING",
    )
    sql = (
        "INSERT INTO forecast_ledger (asset_id, quote_asset_id, horizon_h, forecast_key, level, "
        "made_at, price, low, high, regime, macro, shown, created_at) "
        "SELECT a.asset_id, q.asset_id, 24, 'dwustronne_0.9', 0.9, %s::timestamptz, 100, 95, "
        "105, 'zwykle', false, true, %s::timestamptz + interval '1 minute' "
        "FROM assets a, assets q WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'"
    )
    execute(migrated, sql, ("2026-01-05 06:00:00+00", "2026-01-05 06:00:00+00"))
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, sql, ("2026-01-05 06:00:00.4+00", "2026-01-05 06:00:00.4+00"))


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0015", down=True)
    assert execute(db_url, "SELECT to_regclass('public.shadow_ledger')")[0][0] is None
    alembic(db_url, "0016")
    assert execute(db_url, "SELECT count(*) FROM shadow_ledger")[0][0] == 0
