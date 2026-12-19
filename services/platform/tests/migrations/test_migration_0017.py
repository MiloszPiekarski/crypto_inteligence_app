"""Migracja 0017 (S17, decyzja S35): nowe źródła danych (`db-migration-test`, Docker).

- świece: pełne godziny, zamknięte w chwili zapisu, OHLC spójne, taker tylko dla Binance;
- dane dzienne punktowo w czasie: pierwsza wartość i chwila jej zobaczenia się nie zmieniają,
  chwilę poprawki ustawia baza, bez dni z przyszłości;
- w dół i z powrotem w górę bez błędów.
Marker `migration`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.migration
# zapytania testu składane z warunku `key` (stały tekst testu, bez danych z zewnątrz)
# ruff: noqa: S608

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
KLINE = (
    "INSERT INTO ext_klines (source, asset_id, quote, ts, open, high, low, close, volume, "
    "taker_buy) SELECT %(s)s, a.asset_id, %(q)s, %(ts)s::timestamptz, %(o)s, %(h)s, %(l)s, "
    "%(c)s, %(v)s, %(tb)s FROM assets a WHERE a.symbol = 'BTC'"
)
DAILY = (
    "INSERT INTO ext_daily (source, series, asset, day, value, first_value) "
    "VALUES (%s, %s, %s, %s::date, %s, %s)"
)


def kline(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "s": "binance", "q": "USDT", "ts": "2026-01-05 10:00:00+00",
        "o": 10.0, "h": 11.0, "l": 9.0, "c": 10.5, "v": 100.0, "tb": 40.0,
    }  # fmt: skip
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
    alembic(db_url, "0017")
    execute(db_url, "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin') "
                    "ON CONFLICT DO NOTHING")  # fmt: skip
    return db_url


def test_klines_checks(migrated: str) -> None:
    execute(migrated, KLINE, kline())
    execute(migrated, KLINE, kline(s="coinbase", q="USD", tb=None))
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, KLINE, kline())
    for params in (
        kline(ts="2026-01-05 10:30:00+00"),  # poza pełną godziną
        kline(ts="2026-01-05 11:00:00.5+00"),  # ułamek sekundy
        kline(ts="2099-01-01 00:00:00+00"),  # świeca z przyszłości (niezamknięta)
        kline(h=10.0, c=10.5),  # high < close
        kline(l=10.6),  # low > open
        kline(o=0.0),
        kline(v=-1.0),
        kline(tb=101.0),  # taker > wolumen
        kline(tb=None),  # Binance bez taker
        kline(s="coinbase", q="USD", tb=1.0),  # Coinbase z taker
        kline(s="binance", q="USD"),
        kline(s="okx"),
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, KLINE, params)


def test_daily_point_in_time(migrated: str) -> None:
    execute(migrated, DAILY, ("coinmetrics", "TxCnt", "BTC", "2026-01-05", 100.0, 100.0))
    for params, err in (
        (("coinmetrics", "TxCnt", "BTC", "2026-01-06", 100.0, 90.0), "pierwsza wartość"),
        (("coinmetrics", "TxCnt", "BTC", "2099-01-01", 1.0, 1.0), None),  # dzień z przyszłości
        # dzień, który jeszcze trwa: Coin Metrics i DefiLlama nie (recenzja S17, D5)
        (("coinmetrics", "TxCnt", "BTC", str(datetime.now(UTC).date()), 1.0, 1.0), None),
        (("defillama", "stable_usd", "", str(datetime.now(UTC).date()), 1.0, 1.0), None),
        (("coinmetrics", "Tx Cnt", "BTC", "2026-01-07", 1.0, 1.0), None),
        (("coinmetrics", "TxCnt", "btc", "2026-01-07", 1.0, 1.0), None),
        (("glassnode", "TxCnt", "BTC", "2026-01-07", 1.0, 1.0), None),
        (("coinmetrics", "TxCnt", "BTC", "2026-01-07", float("nan"), float("nan")), None),
    ):
        if err:
            with pytest.raises(psycopg.errors.RaiseException, match=err):
                execute(migrated, DAILY, params)
        else:
            with pytest.raises(psycopg.errors.CheckViolation):
                execute(migrated, DAILY, params)
    key = "WHERE source = 'coinmetrics' AND series = 'TxCnt' AND day = '2026-01-05'"
    execute(migrated, f"UPDATE ext_daily SET value = 100 {key}")  # bez zmiany: bez poprawki
    assert execute(migrated, f"SELECT revised_at FROM ext_daily {key}") == [(None,)]
    execute(migrated, f"UPDATE ext_daily SET value = 120, revised_at = '2000-01-01' {key}")
    got = execute(
        migrated,
        f"SELECT value, first_value, now() - revised_at < interval '1 minute' FROM ext_daily {key}",
    )
    assert got == [(120.0, 100.0, True)]  # chwila poprawki z bazy, nie z zapytania
    # historia: każda zobaczona wartość, tylko do dopisywania (recenzja S17, W1)
    execute(migrated, f"UPDATE ext_daily SET value = 130 {key}")
    hist = execute(
        migrated,
        "SELECT value FROM ext_daily_values WHERE source = 'coinmetrics' AND series = 'TxCnt' "
        "AND day = '2026-01-05' ORDER BY seen_at",
    )
    assert hist == [(100.0,), (120.0,), (130.0,)]
    with pytest.raises(psycopg.errors.RaiseException, match="tylko do dopisywania"):
        execute(migrated, "UPDATE ext_daily_values SET value = 1")
    # strach i chciwość dnia D publikowany o 00:00 UTC D: dzisiejszy dzień dozwolony
    execute(migrated, DAILY, ("alternative", "fng", "", str(datetime.now(UTC).date()), 50.0, 50.0))
    for sql in (
        f"UPDATE ext_daily SET first_value = 120 {key}",
        f"UPDATE ext_daily SET first_seen_at = now() - interval '1 year' {key}",
        f"UPDATE ext_daily SET day = '2026-01-04' {key}",
    ):
        with pytest.raises(psycopg.errors.RaiseException, match="nie zmieniają"):
            execute(migrated, sql)


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0016", down=True)
    assert execute(db_url, "SELECT to_regclass('public.ext_daily')")[0][0] is None
    alembic(db_url, "0017")
    assert execute(db_url, "SELECT count(*) FROM ext_klines")[0][0] == 0
