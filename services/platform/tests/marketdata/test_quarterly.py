"""Premia kontraktów kwartalnych w ingeście (krok S12a, decyzja S28): wybór kontraktów
kwartalnych USDT BTC i ETH z `exchangeInfo`, ostatnia zamknięta świeca spot i kontraktu dla
tej samej chwili, pominięcie wygasających, izolacja błędów, zapis do bazy bez nadpisywania."""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.marketdata._impl.quarterly import (
    BasisRow,
    BinanceQuarterly,
    PostgresQuarterlyStore,
    QuarterlyJob,
)

H = 3_600_000
NOW = 1_797_336_000_000 + 25 * 60_000  # 10:25 UTC
OPEN = NOW // H * H - H  # świeca 09:00–10:00
EXP = 1_806_048_000_000  # 2027-03-26 08:00 UTC
SYMBOLS = [
    {"symbol": "BTCUSDT_270326", "contractType": "NEXT_QUARTER", "status": "TRADING",
     "quoteAsset": "USDT", "baseAsset": "BTC", "deliveryDate": EXP},
    {"symbol": "BTCUSDT_261225", "contractType": "CURRENT_QUARTER", "status": "TRADING",
     "quoteAsset": "USDT", "baseAsset": "BTC", "deliveryDate": OPEN + H},  # wygasa teraz
    {"symbol": "ETHUSDT_270326", "contractType": "NEXT_QUARTER", "status": "TRADING",
     "quoteAsset": "USDT", "baseAsset": "ETH", "deliveryDate": EXP},
    {"symbol": "BTCUSDT", "contractType": "PERPETUAL", "status": "TRADING",
     "quoteAsset": "USDT", "baseAsset": "BTC", "deliveryDate": 4133404800000},
    {"symbol": "SOLUSDT_270326", "contractType": "NEXT_QUARTER", "status": "TRADING",
     "quoteAsset": "USDT", "baseAsset": "SOL", "deliveryDate": EXP},
    {"symbol": "BTCUSDT_270625", "contractType": "NEXT_QUARTER", "status": "SETTLING",
     "quoteAsset": "USDT", "baseAsset": "BTC", "deliveryDate": EXP + 90 * 24 * H},
]  # fmt: skip
PRICE = {"BTCUSDT": 90_000.0, "ETHUSDT": 3_000.0, "BTCUSDT_270326": 90_600.0,
         "ETHUSDT_270326": 3_015.0}  # fmt: skip


class FakeBinance:
    def __init__(self, broken: bool = False, broken_symbol: str | None = None) -> None:
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.broken = broken
        self.broken_symbol = broken_symbol

    def __call__(self, method: str, params: dict[str, str]) -> Any:
        self.calls.append((method, params))
        if self.broken or (
            self.broken_symbol is not None and params.get("symbol") == self.broken_symbol
        ):
            raise TimeoutError("giełda nie odpowiada")
        if method == "fapiPublicGetExchangeInfo":
            return {"symbols": SYMBOLS}
        sym, start = params["symbol"], int(params["startTime"])
        assert int(params["endTime"]) == start + H - 1  # okno jednej świecy
        return [[start, "0", "0", "0", str(PRICE[sym]), "0"]]


def test_rows_last_closed_candle_quarterly_btc_eth_only() -> None:
    fake = FakeBinance()
    rows = BinanceQuarterly(fake, fake).rows(("BTC", "ETH"), NOW)
    assert [(r.contract, r.ts_ms, r.spot, r.future, r.expiry_ms) for r in rows] == [
        ("BTCUSDT_270326", OPEN, 90_000.0, 90_600.0, EXP),
        ("ETHUSDT_270326", OPEN, 3_000.0, 3_015.0, EXP),
    ]
    spot_calls = [c for c in fake.calls if c[0] == "publicGetKlines"]
    assert len(spot_calls) == 2  # spot raz na walutę


class MemStore:
    def __init__(self) -> None:
        self.rows: list[BasisRow] = []

    def write(self, exchange: str, rows: Sequence[BasisRow]) -> int:
        self.rows += rows
        return len(rows)


def test_job_writes_and_isolates_errors() -> None:
    store = MemStore()
    fake = FakeBinance()
    logs: list[str] = []
    res = QuarterlyJob(BinanceQuarterly(fake, fake), store).run(NOW, log=logs.append)
    assert res.written == 2
    assert not res.failed
    broken = FakeBinance(broken=True)
    res = QuarterlyJob(BinanceQuarterly(broken, broken), store).run(NOW, log=logs.append)
    assert res.written == 0
    assert "binance" in res.failed
    assert any("BŁĄD" in x for x in logs)
    # błąd jednego kontraktu nie zatrzymuje drugiego (recenzja S12a, D1)
    one = FakeBinance(broken_symbol="BTCUSDT_270326")
    store2 = MemStore()
    res = QuarterlyJob(BinanceQuarterly(one, one), store2).run(NOW, log=logs.append)
    assert [r.contract for r in store2.rows] == ["ETHUSDT_270326"]
    assert set(res.failed) == {"BTCUSDT_270326"}


PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(
                "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('ETH', 'Ether'), "
                "('USDT', 'Tether')"
            )
        yield url


@pytest.mark.db
def test_postgres_store_writes_without_overwrite(db_url: str) -> None:
    store = PostgresQuarterlyStore(psycopg.connect(db_url), "USDT")
    row = BasisRow("BTC", "BTCUSDT_270326", EXP, OPEN, 90_000.0, 90_600.0)
    assert store.write("binance", [row]) == 1
    # konflikt: nic nie wstawiono i licznik to mówi (recenzja D3)
    assert store.write("binance", [BasisRow("BTC", "BTCUSDT_270326", EXP, OPEN, 1.0, 1.0)]) == 0
    with psycopg.connect(db_url) as conn:
        got = conn.execute(
            "SELECT contract, spot, future, extract(epoch FROM expiry) * 1000 FROM futures_basis"
        ).fetchall()
    assert got == [("BTCUSDT_270326", 90_000.0, 90_600.0, EXP)]
