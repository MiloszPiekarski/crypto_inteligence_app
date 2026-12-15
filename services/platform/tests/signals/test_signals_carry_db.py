"""Dziennik carry i odczyt danych carry na Postgresie z Timescale (krok S9; marker `db`)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.signals.api import PostgresCarryData, PostgresCarryStore, StoredCarry

pytestmark = pytest.mark.db
PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
HOUR = 3_600_000


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        cfg = Config(str(PLATFORM / "alembic.ini"))
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(cfg, "head")
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(
                "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('ETH', 'Ether'), "
                "('USDT', 'Tether')"
            )
        yield url


def _connect(url: str) -> Any:
    return lambda: psycopg.connect(url, autocommit=True)


def test_store_roundtrip_settlement_and_immutability(db_url: str) -> None:
    store = PostgresCarryStore(_connect(db_url))
    now = 1_765_000_800_000 // HOUR * HOUR
    c = StoredCarry(public_id="01a24613-4e00-7fe9-9d3a-299511a2fd6f", asset="BTC", quote="USDT",
                    exchange="bybit", model_version="carry_168h_x", type_status="testowy",
                    as_of_ms=now, hours=168, confidence=0.82, expected_net=0.0013,
                    price=100_000.0, premium_entry=0.0002)  # fmt: skip
    # zapis przed faktem sprawdza baza: created_at = now() serwera, więc as_of „teraz”
    with psycopg.connect(db_url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT (extract(epoch FROM date_trunc('hour', now())) * 1000)::bigint"
        ).fetchone()
    assert row is not None
    c = replace(c, as_of_ms=int(row[0]))
    assert store.insert(c, now_ms=c.as_of_ms + 60_000)
    assert not store.insert(replace(c, public_id="01a24613-4e00-7fe9-9d3a-299511a2fd70"),
                            now_ms=c.as_of_ms + 60_000)  # fmt: skip
    opened = store.open()
    assert [s.asset for s in opened] == ["BTC"]
    assert opened[0].confidence == pytest.approx(0.82)
    closed = store.settle(c.public_id, 0.002, 0.0001, 0.0007, c.close_by_ms)
    assert (closed.status, closed.net) == ("closed", pytest.approx(0.0007))
    assert [s.public_id for s in store.settled_all()] == [c.public_id]
    with pytest.raises(psycopg.errors.RaiseException):
        store.invalidate(c.public_id, c.close_by_ms)


def test_data_series_from_funding_premium_and_candles(db_url: str) -> None:
    t0 = 1_764_547_200_000
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
            "SELECT 'bybit', 'ETH-USDT', 'perp', a.asset_id, q.asset_id FROM assets a, assets q "
            "WHERE a.symbol = 'ETH' AND q.symbol = 'USDT'"
        )
        for i in range(3):
            params = {"ts": (t0 + i * 8 * HOUR) / 1000, "f": 0.0001 * (i + 1), "p": 0.0002 * i}
            conn.execute(
                "INSERT INTO funding_rates (instrument_id, ts, rate, source) SELECT instrument_id, "
                "to_timestamp(%(ts)s), %(f)s, 'bybit' FROM instruments WHERE symbol = 'ETH-USDT'",
                params,
            )
            conn.execute(
                "INSERT INTO premium_index (instrument_id, ts, premium, source) SELECT "
                "instrument_id, to_timestamp(%(ts)s), %(p)s, 'bybit' FROM instruments "
                "WHERE symbol = 'ETH-USDT'",
                params,
            )
    data = PostgresCarryData(_connect(db_url), exchange="bybit", quote="USDT")
    f = data.series("funding", ["ETH"], t0, t0 + 16 * HOUR)
    assert f["funding"].to_list() == pytest.approx([0.0001, 0.0002, 0.0003])
    assert f["ts"].to_list() == [t0, t0 + 8 * HOUR, t0 + 16 * HOUR]
    p = data.series("premium", ["ETH"], t0 + HOUR, t0 + 16 * HOUR)
    assert p["close"].to_list() == pytest.approx([0.0002, 0.0004])
    assert data.series("closes", ["ETH"], t0, t0 + HOUR).height == 0
