"""Adaptery Binance i Coinbase (E4-1) na atrapach klienta ccxt (bez sieci).

- Binance: wiersze `klines` (tekst) → świece jak OKX i Bybit, stronicowanie po 1000, tylko
  zamknięte świece z przedziału;
- Coinbase: wiersze `[czas s, low, high, open, close, volume]` (liczby, od najnowszej) →
  wspólna kolejność, ceny jako `Decimal` bez szumu binarnego (np. 0.00001234), błąd przy
  zmienionym wierszu.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from goatcash.marketdata._impl.normalize import NormalizationError
from goatcash.marketdata._impl.sources import BinanceSource, CoinbaseSource, RetryPolicy
from goatcash.marketdata.api import HOUR_MS, TimeRange

T0 = 1_735_689_600_000  # 2025-01-01 00:00 UTC
NOW = T0 + 2500 * HOUR_MS + 5 * 60_000
MARKETS = {
    "BTC/USDT": {
        "id": "BTCUSDT", "base": "BTC", "quote": "USDT", "type": "spot", "active": True,
        "precision": {"price": 0.01, "amount": 0.00001},
    },
}  # fmt: skip


class FakeBinance:
    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    def load_markets(self) -> dict[str, Any]:
        return MARKETS

    def publicGetKlines(self, params: dict[str, str]) -> list[list[Any]]:  # noqa: N802 (nazwa ccxt)
        self.calls.append(params)
        start, end = int(params["startTime"]), int(params["endTime"])
        rows: list[list[Any]] = []
        for ts in range(start, min(end + 1, NOW), HOUR_MS):
            p = 100 + (ts - T0) // HOUR_MS
            rows.append(
                [ts, f"{p}.0", f"{p + 1}.5", f"{p - 1}.25", f"{p}.5", "12.5", ts + HOUR_MS - 1,
                 "0", 1, "0", "0", "0"]
            )  # fmt: skip
        return rows


class FakeCoinbase:
    def load_markets(self) -> dict[str, Any]:
        return {"BTC/USDT": {**MARKETS["BTC/USDT"], "id": "BTC-USDT"}}

    def publicGetProductsIdCandles(self, params: dict[str, str]) -> list[list[Any]]:  # noqa: N802
        from datetime import datetime  # noqa: PLC0415

        start = int(datetime.fromisoformat(params["start"].replace("Z", "+00:00")).timestamp())
        end = int(datetime.fromisoformat(params["end"].replace("Z", "+00:00")).timestamp())
        rows = [
            [t, 0.00001200, 0.00001300, 0.00001234, 0.00001250, 1234.5]
            for t in range(start, end + 1, 3600)
            if t * 1000 + HOUR_MS <= NOW
        ]
        return rows[::-1]  # od najnowszej


def binance() -> tuple[BinanceSource, FakeBinance]:
    fake = FakeBinance()
    src = BinanceSource(fake, retry=RetryPolicy(sleep=lambda _: None), now_ms=lambda: NOW)  # pyright: ignore[reportArgumentType]
    return src, fake


def test_binance_candles_normalized_and_paginated() -> None:
    src, fake = binance()
    candles = src.candles("BTC-USDT", "1h", TimeRange(T0, T0 + 2400 * HOUR_MS))
    assert len(candles) == 2400
    assert len(fake.calls) == 3  # po 1000 świec
    first = candles[0]
    assert (first.ts_ms, first.open, first.high, first.low, first.close, first.volume) == (
        T0, Decimal("100.0"), Decimal("101.5"), Decimal("99.25"), Decimal("100.5"), Decimal("12.5")
    )  # fmt: skip
    assert [c.ts_ms for c in candles] == [T0 + i * HOUR_MS for i in range(2400)]
    assert src.instruments(["BTC-USDT", "ETH-USDT"])[0].exchange_symbol == "BTCUSDT"


def test_binance_drops_unclosed_candle() -> None:
    src, _ = binance()
    end = (NOW // HOUR_MS + 1) * HOUR_MS
    candles = src.candles("BTC-USDT", "1h", TimeRange(end - 10 * HOUR_MS, end))
    assert max(c.ts_ms for c in candles) + HOUR_MS <= NOW


def test_coinbase_reorders_fields_and_keeps_exact_decimals() -> None:
    fake: Any = FakeCoinbase()
    src = CoinbaseSource(fake, retry=RetryPolicy(sleep=lambda _: None), now_ms=lambda: NOW)
    candles = src.candles("BTC-USDT", "1h", TimeRange(T0, T0 + 600 * HOUR_MS))
    assert len(candles) == 600
    assert [c.ts_ms for c in candles] == sorted(c.ts_ms for c in candles)
    c = candles[0]
    assert (c.open, c.high, c.low, c.close, c.volume) == (
        Decimal("0.00001234"), Decimal("0.000013"), Decimal("0.000012"), Decimal("0.0000125"),
        Decimal("1234.5"),
    )  # fmt: skip


def test_coinbase_changed_row_is_an_error() -> None:
    class Broken(FakeCoinbase):
        def publicGetProductsIdCandles(self, params: dict[str, str]) -> list[list[Any]]:  # noqa: N802
            return [[1735689600, 1.0, 2.0]]

    src = CoinbaseSource(Broken(), retry=RetryPolicy(sleep=lambda _: None), now_ms=lambda: NOW)  # pyright: ignore[reportArgumentType]
    with pytest.raises(NormalizationError, match="pól"):
        src.candles("BTC-USDT", "1h", TimeRange(T0, T0 + 10 * HOUR_MS))
