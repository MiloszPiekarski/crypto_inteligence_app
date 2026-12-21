"""Dziennik kwartalny w Postgresie (S26b): zapis kontem magazynu, jeden wpis na kontrakt, odczyt,
świeca wyjścia z `futures_basis` i rozliczenie raz (migracja 0026). Marker `migration` (Docker).

Pełny przebieg zadania na bazie: wpis z ceną sprzed 30 min (zapis teraz mieści się w 2 h)
i wpis historyczny (podany kontem superużytkownika, wygaśnięcie w przeszłości) do rozliczenia."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.signals._impl.store import ReconnectingConnection
from goatcash.signals.api import (
    LedgerEntry,
    PostgresQuarterlyLedger,
    PostgresQuarterlyReader,
    QuarterlyLedgerJob,
    load_quarterly,
)

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
H = 3_600_000
EXPIRY_PAST = datetime(2026, 3, 27, 8, tzinfo=UTC)
HISTORY = (
    "INSERT INTO quarterly_ledger (exchange, contract, base, contract_type, expiry_at, as_of, "
    "spot, future, days, locked, annual, cost, status, created_at) VALUES ('binance', "
    "'ETHUSDT_260327', 'ETH', 'linear', '2026-03-27 08:00+00', '2026-01-26 01:00+00', 3000, "
    "3060, 60, 0.0173, 0.105, 0.0027, 'open', '2026-01-26 01:10+00')"
)
BASIS = (
    "INSERT INTO futures_basis (exchange, contract, asset_id, quote_asset_id, expiry, ts, spot, "
    "future, source) SELECT 'binance', %s, a.asset_id, q.asset_id, %s, %s, %s, %s, 'test' "
    "FROM assets a, assets q WHERE a.symbol = %s AND q.symbol = 'USDT'"
)


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        u = pg.get_connection_url()
        cfg = Config(str(PLATFORM / "alembic.ini"))
        os.environ["GOATCASH_DATABASE_URL"] = u.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(cfg, "0026")
        with psycopg.connect(u, autocommit=True) as c:
            c.execute(
                "INSERT INTO assets (symbol, name) VALUES ('USDT', 'Tether'), ('BTC', 'Bitcoin'), "
                "('ETH', 'Ether')"
            )
            c.execute(HISTORY)
            # świeca kończąca się w chwili wygaśnięcia (07:00–08:00 UTC)
            last = datetime(2026, 3, 27, 7, tzinfo=UTC)
            c.execute(BASIS, ("ETHUSDT_260327", EXPIRY_PAST, last, 3100.0, 3101.0, "ETH"))
        yield u


def db(url: str) -> ReconnectingConnection:
    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(url, autocommit=True)

    return ReconnectingConnection(connect)


def test_job_records_fresh_signal_and_settles_history(url: str) -> None:
    conn = db(url)
    now = int(time.time() * 1000) // H * H + 10 * 60_000
    candle = now - 10 * 60_000 - H  # świeca zamknięta na pełnej godzinie, 10 min temu
    expiry = datetime.fromtimestamp((now + 60 * 24 * H) // H * H / 1000, UTC)
    with psycopg.connect(url, autocommit=True) as c:
        c.execute(
            BASIS,
            ("BTCUSDT_270219", expiry, datetime.fromtimestamp(candle / 1000, UTC), 100000.0,
             103000.0, "BTC"),
        )  # fmt: skip
    store = PostgresQuarterlyLedger(conn)
    job = QuarterlyLedgerJob(
        [load_quarterly("kwartalne.json")], PostgresQuarterlyReader.on(conn), store, quote="USDT"
    )
    r = job.run(now)
    assert (r.recorded, r.settled, r.voided) == (1, 1, 0)
    assert job.run(now).recorded == 0  # jeden wpis na kontrakt
    got = {e.contract: e for e in store.entries(10)}
    btc, eth = got["BTCUSDT_270219"], got["ETHUSDT_260327"]
    assert btc.status == "open"
    assert btc.created_ms is not None
    assert btc.as_of_ms == candle + H
    assert eth.status == "settled"
    assert (eth.spot_exit, eth.future_exit) == (3100.0, 3101.0)
    # (3100 − 3000 + 3060 − 3101) / 3000 − 0,0027 = 59 / 3000 − 0,0027
    assert eth.realized == pytest.approx(59 / 3000 - 0.0027)
    assert eth.settled_ms is not None
    assert [e.contract for e in store.open_entries()] == ["BTCUSDT_270219"]


def test_settle_only_once(url: str) -> None:
    store = PostgresQuarterlyLedger(db(url))
    eth = next(e for e in store.entries(10) if e.contract == "ETHUSDT_260327")
    store.settle(eth, "void", None, None)  # WHERE status = 'open': bez zmian
    again = next(e for e in store.entries(10) if e.contract == "ETHUSDT_260327")
    assert again.status == "settled"


def test_late_insert_rejected(url: str) -> None:
    store = PostgresQuarterlyLedger(db(url))
    stale = LedgerEntry(
        exchange="binance", contract="ETHUSDT_270219", base="ETH", contract_type="linear",
        expiry_ms=int(time.time() * 1000) + 30 * 24 * H, as_of_ms=int(time.time() * 1000) - 5 * H,
        spot=3000.0, future=3100.0, days=30.0, locked=0.03, annual=0.4, cost=0.0027,
    )  # fmt: skip
    with pytest.raises(psycopg.errors.CheckViolation):
        store.insert(stale)
