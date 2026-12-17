"""Migracja 0018 (S18): modele H2 i decyzje H2 w dzienniku trybu cienia (Docker).

- `shadow_models`: jeden model na hipotezę, wersję i miesiąc, zapis w tym miesiącu, bez
  UPDATE i DELETE;
- decyzja H2 tylko o 06:00 UTC, 24 h, koszt 0,30%, wersja `cien-2026-12-16c`, same shorty
  z pewnością ≥ 0,55, z modelem swojego miesiąca; H1 bez modelu;
- rozliczenie H2: wynik = −średni zwrot nóg − koszt, ceny wejścia i wyjścia = świece Binance
  z `ext_klines` (07:00 otwarcie, 06:00 następnego dnia zamknięcie), najwcześniej 25 h po
  decyzji; odczyt i zapis kodem (`PostgresModelStore`, `PostgresH2Data`);
- w dół i z powrotem w górę bez błędów.
Marker `migration`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
import pytest
import sqlalchemy.exc
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.signals._impl import h2
from goatcash.signals._impl.shadow_h2_store import PostgresH2Data, PostgresModelStore
from goatcash.signals._impl.store import ReconnectingConnection

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
V2 = "cien-2026-12-16c"
MODEL = (
    "INSERT INTO shadow_models (hypothesis, config_version, month, features, model, "
    "calibration, n_fit, n_cal, sha256, created_at) VALUES (%(h)s, %(v)s, %(mo)s::date, "
    "'[\"r1\"]'::jsonb, repeat('x', 200), '{\"x\": [0, 1], \"y\": [0, 1]}'::jsonb, 10, 3, "
    "repeat('a', 64), %(at)s::timestamptz) RETURNING model_id"
)
DECISION = (
    "INSERT INTO shadow_ledger (hypothesis, config_version, made_at, hold_h, cost, picks, "
    "model_id, created_at) VALUES (%(h)s, %(v)s, %(m)s::timestamptz, %(hold)s, %(c)s, "
    "%(p)s::jsonb, %(mid)s, %(m)s::timestamptz + interval '5 minutes') RETURNING decision_id"
)
UPD = "UPDATE shadow_ledger SET status = %s, net = %s, legs = %s::jsonb WHERE decision_id = %s"
MADE = "2026-01-10 06:00:00+00"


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


def picks(*assets: str, score: float = 0.6, side: str = "short") -> str:
    return json.dumps([{"asset": a, "side": side, "score": score} for a in assets])


def model(**kw: Any) -> dict[str, Any]:
    out = {"h": "short_24h_s15", "v": V2, "mo": "2026-01-01", "at": "2026-01-02 00:00:00+00"}
    out.update(kw)
    return out


def decision(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"h": "short_24h_s15", "v": V2, "m": MADE, "hold": 24, "c": 0.003,
                           "p": picks("BTC", "ETH"), "mid": None}  # fmt: skip
    out.update(kw)
    return out


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0018")
    execute(db_url, "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), "
                    "('ETH', 'Ethereum') ON CONFLICT DO NOTHING")  # fmt: skip
    # świece Binance decyzji z 10.01.2026: 07:00 (wejście) i 06:00 11.01 (wyjście)
    for sym, o, c in (("BTC", 100.0, 98.0), ("ETH", 50.0, 51.0)):
        for ts, op, cl in (("2026-01-10 07:00:00+00", o, o), ("2026-01-11 06:00:00+00", c, c)):
            execute(
                db_url,
                "INSERT INTO ext_klines (source, asset_id, quote, ts, open, high, low, close, "
                "volume, taker_buy) SELECT 'binance', asset_id, 'USDT', %s::timestamptz, %s, "
                "%s, %s, %s, 1, 0.5 FROM assets WHERE symbol = %s",
                (ts, op, max(op, cl), min(op, cl), cl, sym),
            )
    return db_url


def test_models_once_per_month_and_immutable(migrated: str) -> None:
    mid = execute(migrated, MODEL, model())[0][0]
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, MODEL, model(at="2026-01-03 00:00:00+00"))
    for bad in (
        model(mo="2026-02-02", at="2026-02-03 00:00:00+00"),  # nie pierwszy dzień miesiąca
        model(mo="2026-03-01", at="2026-04-01 00:00:00+00"),  # dopisany po miesiącu
        model(mo="2026-03-01", at="2026-02-28 23:00:00+00"),  # przed początkiem miesiąca
        model(mo="2026-03-01", at="2026-03-02 00:00:00+00", h="momentum_ranking_7d"),
        model(mo="2026-03-01", at="2026-03-02 00:00:00+00", v="cien-2026-12-16b"),
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, MODEL, bad)
    # granica miesiąca w UTC także przy innej strefie sesji (recenzja S18, D5): 31.03 23:30 UTC
    # to już 1 kwietnia w Warszawie, ale wciąż marzec w UTC
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("SET TIME ZONE 'Europe/Warsaw'")
        conn.execute(MODEL, model(mo="2026-03-01", at="2026-03-31 23:30:00+00"))
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(MODEL, model(mo="2026-04-01", at="2026-03-31 23:30:00+00"))
    for sql in ("UPDATE shadow_models SET n_fit = 1 WHERE model_id = %s",
                "DELETE FROM shadow_models WHERE model_id = %s"):  # fmt: skip
        with pytest.raises(psycopg.errors.RaiseException, match="nie zmienia"):
            execute(migrated, sql, (mid,))


def test_h2_decision_checks_and_settlement(migrated: str) -> None:
    mid = execute(migrated, "SELECT model_id FROM shadow_models WHERE month = '2026-01-01'")
    if not mid:
        mid = execute(migrated, MODEL, model())
    m1 = int(mid[0][0])
    feb = int(execute(migrated, MODEL, model(mo="2026-02-01", at="2026-02-01 00:01:00+00"))[0][0])
    for bad in (
        decision(mid=m1, m="2026-01-10 07:00:00+00"),  # nie 06:00
        decision(mid=m1, hold=168),
        decision(mid=m1, c=0.002),
        decision(mid=m1, v="cien-2026-12-16b"),
        decision(mid=None),  # H2 bez modelu
        decision(mid=m1, h="momentum_ranking_7d"),  # H1 z modelem
        decision(mid=m1, p=picks(*[f"A{i}X" for i in range(41)])),  # ponad 40 par
    ):
        with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.RaiseException)):
            execute(migrated, DECISION, bad)
    for bad in (
        decision(mid=m1, p=picks("BTC", score=0.5)),  # pewność poniżej progu
        decision(mid=m1, p=picks("BTC", score=1.5)),
        decision(mid=m1, p=picks("BTC", side="long")),
        decision(mid=feb),  # model innego miesiąca
    ):
        with pytest.raises(psycopg.errors.RaiseException, match="niezgodna z preregistracją"):
            execute(migrated, DECISION, bad)
    did = int(execute(migrated, DECISION, decision(mid=m1))[0][0])
    rets = [98.0 / 100.0 - 1, 51.0 / 50.0 - 1]
    net = -(rets[0] + rets[1]) / 2 - 0.003

    def legs(entry_btc: float = 100.0) -> str:
        return json.dumps([
            {"asset": "BTC", "side": "short", "entry": entry_btc, "exit": 98.0,
             "ret": 98.0 / entry_btc - 1},
            {"asset": "ETH", "side": "short", "entry": 50.0, "exit": 51.0, "ret": rets[1]},
        ])  # fmt: skip

    with pytest.raises(psycopg.errors.RaiseException, match="wynik niezgodny"):
        execute(migrated, UPD, ("hit", net + 0.01, legs(), did))
    bad_net = -((98.0 / 101.0 - 1) + rets[1]) / 2 - 0.003
    with pytest.raises(psycopg.errors.RaiseException, match="ceny rozliczenia H2"):
        execute(migrated, UPD, ("hit" if bad_net > 0 else "miss", bad_net, legs(101.0), did))
    execute(migrated, UPD, ("hit" if net > 0 else "miss", net, legs(), did))
    got = execute(migrated, "SELECT status, net FROM shadow_ledger WHERE decision_id = %s", (did,))
    assert got == [("hit" if net > 0 else "miss", net)]
    with pytest.raises(psycopg.errors.RaiseException, match=r"treść decyzji|nie zmienia"):
        execute(migrated, "UPDATE shadow_ledger SET model_id = %s WHERE decision_id = %s",
                (feb, did))  # fmt: skip


def test_h2_not_settled_before_window_closes(migrated: str) -> None:
    """Ostatnia 06:00 (najwyżej 24 h temu): rozliczenie i `void` jeszcze niemożliwe."""
    made = execute(
        migrated,
        "SELECT date_trunc('day', (now() AT TIME ZONE 'UTC') - interval '6 hours') "
        "+ interval '6 hours'",
    )[0][0]
    made_utc = made.replace(tzinfo=UTC)
    month = datetime(made_utc.year, made_utc.month, 1, tzinfo=UTC)
    got = execute(migrated, "SELECT model_id FROM shadow_models WHERE month = %s", (month.date(),))
    if not got:
        got = execute(migrated, MODEL, model(mo=month.date().isoformat(), at=month.isoformat()))
    mid = int(got[0][0])
    did = int(execute(migrated, DECISION, decision(mid=mid, m=made_utc.isoformat()))[0][0])
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, UPD, ("void", None, None, did))


def test_store_round_trip(migrated: str) -> None:
    """Kod workera: model zapisany i odczytany z tym samym skrótem, świece i dane dzienne."""
    db = ReconnectingConnection(lambda: psycopg.connect(migrated, autocommit=True))
    store = PostgresModelStore(db)
    month = int(datetime(2026, 5, 1, tzinfo=UTC).timestamp() * 1000)
    m = h2.H2Model(month, "tree\n" * 40, (0.1, 0.5, 0.9), (0.0, 0.5, 1.0), 400, 100)
    # zapis w miesiącu modelu: chwilę ustawiamy tu jawnie (konto testu jest właścicielem)
    execute(migrated, "ALTER TABLE shadow_models ALTER COLUMN created_at "
                      "SET DEFAULT '2026-05-02 00:00:00+00'")  # fmt: skip
    try:
        store.insert_model("short_24h_s15", V2, m)
        store.insert_model("short_24h_s15", V2, m)  # drugi zapis: bez zmian
    finally:
        execute(migrated, "ALTER TABLE shadow_models ALTER COLUMN created_at SET DEFAULT now()")
    got = store.model_for("short_24h_s15", V2, month)
    assert got is not None
    assert got[1] == m
    assert got[1].sha256 == m.sha256
    assert store.model_for("short_24h_s15", V2, month + 31 * h2.DAY_MS) is None
    data = PostgresH2Data(db)
    k = data.klines("binance", "BTC", "USDT", 0, 2_000_000_000_000)
    assert k.ts.tolist() == [
        int(datetime(2026, 1, 10, 7, tzinfo=UTC).timestamp() * 1000),
        int(datetime(2026, 1, 11, 6, tzinfo=UTC).timestamp() * 1000),
    ]
    assert k.open.tolist() == [100.0, 98.0]
    assert k.taker_buy.tolist() == [0.5, 0.5]
    assert data.kline_last("binance", "ETH", "USDT") == k.ts[-1]
    assert data.kline_last("coinbase", "BTC", "USD") is None
    execute(migrated, "INSERT INTO ext_daily (source, series, asset, day, value, first_value) "
                      "VALUES ('alternative', 'fng', '', '2026-01-09', 40, 40)")  # fmt: skip
    seen = execute(migrated, "SELECT seen_at FROM ext_daily_values WHERE day = '2026-01-09'")
    t0 = int(seen[0][0].timestamp() * 1000)
    execute(migrated, "UPDATE ext_daily SET value = 41 WHERE day = '2026-01-09'")
    day = int(datetime(2026, 1, 9, tzinfo=UTC).timestamp() * 1000)
    key = ("alternative", "fng", "")
    assert data.daily_as_of(day, t0 + 1) == {key: {day: 40.0}}  # przed poprawką
    assert data.daily_as_of(day, t0) == {}  # widziana dopiero w t0
    assert data.daily_current(day) == {key: {day: 41.0}}
    assert data.daily_span("alternative") == (day, day)
    assert data.daily_span("coinmetrics") is None


def test_down_and_up(migrated: str) -> None:
    # z zapisanymi modelami cofnięcie odmawia (usunęłoby je; recenzja S18, D6)
    execute(migrated, MODEL.replace("RETURNING", "ON CONFLICT DO NOTHING RETURNING"),
            model(mo="2026-07-01", at="2026-07-02 00:00:00+00"))  # fmt: skip
    with pytest.raises(sqlalchemy.exc.DBAPIError, match="cofnięcie migracji 0018"):
        alembic(migrated, "0017", down=True)
    assert execute(migrated, "SELECT count(*) FROM shadow_models")[0][0] > 0
    # bez modeli (test czyści je z pominięciem wyzwalacza) cofnięcie przechodzi; decyzje H2 bez
    # modelu nie istnieją przed 0018 (H2 nieaktywna do S18), więc test je usuwa
    execute(migrated, "DELETE FROM shadow_ledger WHERE hypothesis = 'short_24h_s15'")
    execute(migrated, "ALTER TABLE shadow_models DISABLE TRIGGER shadow_models_immutable")
    execute(migrated, "DELETE FROM shadow_models")
    execute(migrated, "ALTER TABLE shadow_models ENABLE TRIGGER shadow_models_immutable")
    alembic(migrated, "0017", down=True)
    assert execute(migrated, "SELECT to_regclass('shadow_models')") == [(None,)]
    alembic(migrated, "0018")
    assert execute(migrated, "SELECT count(*) FROM shadow_models")[0][0] == 0
