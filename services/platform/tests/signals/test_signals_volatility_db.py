"""Dziennik prognoz wahań w Postgresie (S27b): odczyt, rozliczenie kontem magazynu, niezmienność
po rozliczeniu i odrzucenie zapisu po 00:15 UTC (migracja 0025). Marker `migration` (Docker)."""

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

from goatcash.signals._impl.store import ReconnectingConnection
from goatcash.signals.api import Decision, PostgresVolatilityStore

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
DAY = 20_790  # 2026-12-03
INSERT = (
    "INSERT INTO volatility_ledger (config_version, asset, target_day, made_at, r_today, xhat, "
    "side, status, created_at) VALUES ('s27b-20806', %s, '2026-12-03', '2026-12-03 00:05+00', "
    "0.05, -3.4, %s, %s, '2026-12-03 00:06+00')"
)


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        u = pg.get_connection_url()
        cfg = Config(str(PLATFORM / "alembic.ini"))
        os.environ["GOATCASH_DATABASE_URL"] = u.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(cfg, "0025")
        with psycopg.connect(u, autocommit=True) as c:
            c.execute(INSERT, ("BTC", -1, "open"))
            c.execute(INSERT, ("ETH", None, "abstain"))
            c.execute(INSERT, ("SOL", 1, "open"))
        yield u


def store(url: str) -> PostgresVolatilityStore:
    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(url, autocommit=True)

    return PostgresVolatilityStore(ReconnectingConnection(connect))


def test_read_and_settle(url: str) -> None:
    s = store(url)
    assert s.decided(DAY) == {"BTC", "ETH", "SOL"}
    rows = s.rows(DAY)
    assert [(r.asset, r.side, r.status) for r in rows] == [
        ("BTC", -1, "open"),
        ("ETH", None, "abstain"),
        ("SOL", 1, "open"),
    ]
    assert rows[0].target_day == DAY
    assert rows[0].made_at_ms == int(datetime(2026, 12, 3, 0, 5, tzinfo=UTC).timestamp() * 1000)
    assert [r.asset for r in s.open_rows(DAY)] == ["BTC", "SOL"]
    btc = rows[0]
    s.settle(btc.decision_id, "hit", 0.04)
    s.settle(rows[2].decision_id, "miss", None)
    after = {r.asset: r for r in s.rows(DAY)}
    assert (after["BTC"].status, after["BTC"].r_next) == ("hit", 0.04)
    assert (after["SOL"].status, after["SOL"].r_next) == ("miss", None)
    assert s.open_rows(DAY) == []
    s.settle(btc.decision_id, "miss", 0.06)  # WHERE status = 'open': bez zmian
    assert {r.asset: r.status for r in s.rows(DAY)}["BTC"] == "hit"


def test_insert_after_window_rejected(url: str) -> None:
    """Zapis o tej porze na dzień, który już minął: baza odrzuca (zapis przed faktem)."""
    s = store(url)
    d = Decision(DAY + 1, 0.05, -3.4, -0.3, -1)
    with pytest.raises(psycopg.errors.CheckViolation):
        s.insert("s27b-20806", "ADA", d, (DAY + 1) * 86_400_000 + 5 * 60_000)


def test_late_insert_and_first_day(url: str) -> None:
    """Recenzja S27b, W1: uzupełniona decyzja na miniony dzień zapisuje się jako pudło."""
    s = store(url)
    assert s.first_day() == DAY
    s.insert_late("s27b-20806", "AVAX", Decision(DAY, 0.05, -3.4, -0.3, -1), 0)
    s.insert_late("s27b-20806", "AVAX", Decision(DAY, 0.05, -3.4, -0.3, -1), 0)  # DO NOTHING
    avax = [r for r in s.rows(DAY) if r.asset == "AVAX"]
    assert [(r.status, r.late, r.r_next) for r in avax] == [("miss", True, None)]
