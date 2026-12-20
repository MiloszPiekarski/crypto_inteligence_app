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
    DeribitQuarterly,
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


# S25 (decyzja S45): Deribit, kontrakty miesięczne i kwartalne BTC i ETH
D_EXP = 1_806_048_000_000  # BTC-26MAR27
INSTRUMENTS = {
    "BTC": [
        {"instrument_name": "BTC-26MAR27", "settlement_period": "month", "is_active": True,
         "instrument_type": "reversed", "settlement_currency": "BTC",
         "expiration_timestamp": D_EXP},
        {"instrument_name": "BTC-25JUN27", "settlement_period": "month", "is_active": False,
         "expiration_timestamp": D_EXP + 91 * 24 * H},  # nieaktywny: pomijany
        {"instrument_name": "BTC-24SEP27", "settlement_period": "month", "is_active": True,
         "instrument_type": "linear", "settlement_currency": "USDC",
         "expiration_timestamp": D_EXP + 182 * 24 * H},  # liniowy: pomijany
        {"instrument_name": "BTC-29JAN27", "settlement_period": "month", "is_active": True,
         "expiration_timestamp": D_EXP - 56 * 24 * H},  # bez obrotu w świecy
        {"instrument_name": "BTC-1JAN27", "settlement_period": "week", "is_active": True,
         "expiration_timestamp": D_EXP - 84 * 24 * H},  # tygodniowy: pomijany
        {"instrument_name": "BTC-PERPETUAL", "settlement_period": "perpetual",
         "is_active": True, "expiration_timestamp": 32503680000000},
        {"instrument_name": "BTC-19DEC26", "settlement_period": "month", "is_active": True,
         "expiration_timestamp": OPEN + H},  # wygasa teraz
    ],
    "ETH": [
        {"instrument_name": "ETH-26MAR27", "settlement_period": "month", "is_active": True,
         "expiration_timestamp": D_EXP},
    ],
}  # fmt: skip
D_PRICE = {"BTC-26MAR27": (91_000.0, 3.5), "BTC-29JAN27": (90_500.0, 0.0),
           "ETH-26MAR27": (3_030.0, 120.0)}  # fmt: skip
# bieżąca oferta kupna: BTC wyżej niż zamknięcie (bierzemy zamknięcie), ETH niżej (bierzemy ofertę)
D_BID = {"BTC-26MAR27": 91_050.0, "BTC-29JAN27": 90_400.0, "ETH-26MAR27": 3_020.0}


class FakeDeribit:
    def __init__(
        self, broken: bool = False, broken_name: str | None = None, broken_currency: str = ""
    ) -> None:
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.broken = broken
        self.broken_name = broken_name
        self.broken_currency = broken_currency

    def __call__(self, method: str, params: dict[str, str]) -> Any:
        self.calls.append((method, params))
        if self.broken or (
            self.broken_name is not None and params.get("instrument_name") == self.broken_name
        ):
            raise TimeoutError("Deribit nie odpowiada")
        if params.get("currency") == self.broken_currency:
            raise TimeoutError("lista kontraktów niedostępna")
        if method == "publicGetTicker":
            return {"result": {"state": "open", "best_bid_price": D_BID[params["instrument_name"]]}}
        if method == "publicGetGetInstruments":
            assert params == {"currency": params["currency"], "kind": "future", "expired": "false"}
            return {"result": INSTRUMENTS.get(params["currency"], [])}
        assert method == "publicGetGetTradingviewChartData"
        start = int(params["start_timestamp"])
        assert int(params["end_timestamp"]) == start + H - 1
        assert params["resolution"] == "60"
        close, vol = D_PRICE[params["instrument_name"]]
        return {"result": {"status": "ok", "ticks": [start], "close": [close], "volume": [vol]}}


def test_deribit_rows_month_contracts_with_volume_and_binance_spot() -> None:
    der, bn = FakeDeribit(), FakeBinance()
    rows = DeribitQuarterly(der, bn).rows(("BTC", "ETH"), NOW)
    assert [(r.base, r.contract, r.ts_ms, r.spot, r.future, r.expiry_ms) for r in rows] == [
        ("BTC", "BTC-26MAR27", OPEN, 90_000.0, 91_000.0, D_EXP),
        ("ETH", "ETH-26MAR27", OPEN, 3_000.0, 3_020.0, D_EXP),  # oferta kupna < zamknięcie
    ]
    charts = [p["instrument_name"] for m, p in der.calls if m.endswith("ChartData")]
    assert charts == ["BTC-26MAR27", "BTC-29JAN27", "ETH-26MAR27"]  # bez tygodniowych i wygasłych
    assert len([c for c in bn.calls if c[0] == "publicGetKlines"]) == 2  # spot raz na walutę


class RateLimitExceeded(Exception):  # noqa: N818 (nazwa jak w ccxt)
    """Ten sam typ co `ccxt.RateLimitExceeded` (rozpoznawany po nazwie)."""


class Throttled:
    """Deribit, który najpierw `n` razy odrzuca zapytania limitem tempa (S27)."""

    def __init__(self, inner: FakeDeribit, n: int, exc: Exception | None = None) -> None:
        self.inner, self.left = inner, n
        self.exc = exc or RateLimitExceeded("deribit 429 Too Many Requests")

    def __call__(self, method: str, params: dict[str, str]) -> Any:
        if self.left > 0:
            self.left -= 1
            raise self.exc
        return self.inner(method, params)


def test_deribit_retries_rate_limit_with_backoff() -> None:
    """S27 (decyzja S47): na stagingu 19.12.2026 limit tempa Deribit (HTTP 429) gubił kontrakty;
    ponowienie po 2, 4 s daje te same wiersze co bez limitu."""
    sleeps: list[float] = []
    der = Throttled(FakeDeribit(), 2)
    rows = DeribitQuarterly(der, FakeBinance(), sleeps.append).rows(("BTC", "ETH"), NOW)
    assert [r.contract for r in rows] == ["BTC-26MAR27", "ETH-26MAR27"]
    assert sleeps == [2.0, 4.0]


def test_deribit_rate_limit_gives_up_and_other_errors_are_not_retried() -> None:
    from goatcash.marketdata._impl.quarterly import rate_limited  # noqa: PLC0415

    sleeps: list[float] = []
    failed: dict[str, str] = {}
    rows = DeribitQuarterly(Throttled(FakeDeribit(), 99), FakeBinance(), sleeps.append).rows(
        ("BTC",), NOW, failed
    )
    assert rows == []
    assert sleeps == [2.0, 4.0, 8.0]  # 3 ponowienia, potem błąd listy BTC
    assert "deribit:BTC" in failed
    sleeps.clear()
    der = FakeDeribit(broken=True)
    DeribitQuarterly(der, FakeBinance(), sleeps.append).rows(("BTC",), NOW, {})
    assert sleeps == []  # zwykła awaria bez ponowień
    assert len(der.calls) == 1
    assert rate_limited(RuntimeError("deribit GET … 429 Too Many Requests"))
    assert not rate_limited(TimeoutError("Deribit nie odpowiada"))


def test_deribit_close_needs_exact_candle_and_status() -> None:
    from goatcash.marketdata._impl.quarterly import deribit_close  # noqa: PLC0415

    ok = {"result": {"status": "ok", "ticks": [OPEN], "close": [5.0], "volume": [1.0]}}
    assert deribit_close(ok, OPEN) == 5.0
    assert deribit_close(ok, OPEN + H) is None  # inna świeca
    assert deribit_close({"result": {**ok["result"], "status": "no_data"}}, OPEN) is None
    assert deribit_close({"result": {**ok["result"], "volume": [0.0]}}, OPEN) is None
    assert deribit_close({"result": {**ok["result"], "close": [0.0]}}, OPEN) is None
    assert deribit_close(None, OPEN) is None


def test_deribit_period_matches_signal_config() -> None:
    """Ingest pobiera te okresy, z których jest wynik testu w konfiguracji typu (recenzja D5)."""
    import json  # noqa: PLC0415

    from goatcash.marketdata._impl.quarterly import DERIBIT_PERIODS  # noqa: PLC0415

    cfg = json.loads(
        (PLATFORM / "src/goatcash/signals/config/kwartalne-deribit.json").read_text("utf-8")
    )
    assert tuple(cfg["periods"]) == DERIBIT_PERIODS == ("month",)


def test_deribit_bid_and_failures() -> None:
    from goatcash.marketdata._impl.quarterly import (  # noqa: PLC0415
        _bid,  # pyright: ignore[reportPrivateUsage]
    )

    assert _bid({"result": {"state": "open", "best_bid_price": 5.0}}) == 5.0
    assert _bid({"result": {"state": "closed", "best_bid_price": 5.0}}) is None
    assert _bid({"result": {"state": "open", "best_bid_price": 0}}) is None
    assert _bid({"result": {"state": "open", "best_bid_price": None}}) is None
    assert _bid(None) is None
    # lista kontraktów jednej waluty niedostępna: druga dalej, błąd pod nazwą waluty
    failed: dict[str, str] = {}
    bn = FakeBinance()
    rows = DeribitQuarterly(FakeDeribit(broken_currency="BTC"), bn).rows(
        ("BTC", "ETH"), NOW, failed
    )
    assert [r.contract for r in rows] == ["ETH-26MAR27"]
    assert set(failed) == {"deribit:BTC"}
    # spot niedostępny: brak wierszy tej waluty, błąd przy kontrakcie, bez wyjątku
    failed = {}
    rows = DeribitQuarterly(FakeDeribit(), FakeBinance(broken_symbol="BTCUSDT")).rows(
        ("BTC",), NOW, failed
    )
    assert rows == []
    assert set(failed) == {"BTC-26MAR27", "BTC-29JAN27"}


def test_job_two_exchanges_isolated() -> None:
    store = MemStore()
    logs: list[str] = []
    bn = FakeBinance()
    job = QuarterlyJob([BinanceQuarterly(bn, bn), DeribitQuarterly(FakeDeribit(), bn)], store)
    res = job.run(NOW, log=logs.append)
    assert res.written == 4
    assert not res.failed
    # Deribit niedostępny: Binance zapisuje dalej, błąd pod nazwą giełdy
    store2 = MemStore()
    job = QuarterlyJob(
        [BinanceQuarterly(bn, bn), DeribitQuarterly(FakeDeribit(broken=True), bn)], store2
    )
    res = job.run(NOW, log=logs.append)
    assert [r.contract for r in store2.rows] == ["BTCUSDT_270326", "ETHUSDT_270326"]
    assert set(res.failed) == {"deribit:BTC", "deribit:ETH"}
    # błąd jednego kontraktu Deribit nie zatrzymuje reszty
    store3 = MemStore()
    one = DeribitQuarterly(FakeDeribit(broken_name="BTC-26MAR27"), bn)
    res = QuarterlyJob(one, store3).run(NOW, log=logs.append)
    assert [r.contract for r in store3.rows] == ["ETH-26MAR27"]
    assert set(res.failed) == {"BTC-26MAR27"}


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
    # S25: wiersz Deribit przechodzi przez ograniczenia migracji 0022
    assert store.write("deribit", [BasisRow("BTC", "BTC-26MAR27", D_EXP, OPEN, 9e4, 9.1e4)]) == 1
