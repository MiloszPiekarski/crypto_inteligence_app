"""Test kontraktowy API giełd (E4-14, E17-2): logika bez sieci.

- poprawne odpowiedzi (kształt jak w dokumentacji giełd) → `ok`;
- zmieniony schemat (brak pola, inny typ, świece poza kolejnością, niespójne OHLC) → `changed`;
- blokada regionu (HTTP 403/451, CloudFront Bybit) → `blocked`, błąd sieci → `unreachable`;
- kod wyjścia 1 przy zmianie, braku dostępu albo gdy żadna giełda nie odpowiedziała.
"""

from __future__ import annotations

import urllib.error
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from md_helpers import gbm_series

from goatcash.marketdata._impl.contract import (
    ContractResult,
    SchemaChangedError,
    check_binance,
    check_candles,
    check_coinbase,
    exit_code,
    run_one,
)
from goatcash.marketdata._impl.sources import SourceUnavailableError
from goatcash.marketdata.api import HOUR_MS, TimeRange

NOW = 1_766_188_800_000 + 10 * 60_000  # 20.12.2025 00:10 UTC
END = (NOW // HOUR_MS) * HOUR_MS
WINDOW = TimeRange(END - 48 * HOUR_MS, END)


def binance_rows(n: int = 48) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for i in range(n):
        start = END - (n - i) * HOUR_MS
        rows.append(
            [start, "100.0", "101.0", "99.0", "100.5", "12.5", start + HOUR_MS - 1, "1250.0", 300,
             "6.0", "600.0", "0"]
        )  # fmt: skip
    return rows


def coinbase_rows(n: int = 48) -> list[list[Any]]:
    return [[(END - (i + 1) * HOUR_MS) // 1000, 99.0, 101.0, 100.0, 100.5, 12.5] for i in range(n)]


def test_valid_responses_pass() -> None:
    candles = gbm_series(48, seed=1, t0=WINDOW.start_ms)
    assert check_candles(candles, WINDOW) == 48
    assert check_binance(binance_rows(), NOW) == 48
    assert check_coinbase(coinbase_rows(), NOW) == 48


Rows = list[list[Any]]


def _drop_field(rows: Rows) -> Any:  # Binance usunął pole
    return [r[:11] for r in rows]


def _null_price(rows: Rows) -> Any:  # cena null
    return [[*r[:1], None, *r[2:]] for r in rows]


def _few_rows(rows: Rows) -> Any:  # zamiast świec kilka wierszy
    return rows[:5]


def _wrapped(rows: Rows) -> Any:  # opakowanie w obiekt
    return {"data": rows}


@pytest.mark.parametrize("mutate", [_drop_field, _null_price, _few_rows, _wrapped])
def test_binance_schema_change_detected(mutate: Any) -> None:
    with pytest.raises((SchemaChangedError, TypeError, ValueError)):
        check_binance(mutate(binance_rows()), NOW)


def test_coinbase_schema_change_detected() -> None:
    with pytest.raises(SchemaChangedError):
        check_coinbase([r[:5] for r in coinbase_rows()], NOW)


def test_bad_normalized_candles_detected() -> None:
    candles = gbm_series(48, seed=2, t0=WINDOW.start_ms)
    with pytest.raises(SchemaChangedError, match="OHLC"):
        check_candles([replace(candles[0], high=candles[0].low / 2), *candles[1:]], WINDOW)
    with pytest.raises(SchemaChangedError, match="rosną"):
        check_candles([*candles[1:], candles[0]], WINDOW)
    with pytest.raises(SchemaChangedError, match="cena"):
        check_candles([replace(candles[0], open=Decimal(0)), *candles[1:]], WINDOW)
    with pytest.raises(SchemaChangedError, match="za mało"):
        check_candles(candles[:10], WINDOW)


def test_classification_of_failures() -> None:
    def raise_(exc: BaseException) -> Any:
        def fn() -> int:
            raise exc

        return fn

    http451 = urllib.error.HTTPError("u", 451, "Unavailable For Legal Reasons", {}, None)  # pyright: ignore[reportArgumentType]
    assert run_one("binance", raise_(http451)).status == "blocked"
    cloudfront = SourceUnavailableError("bybit: 403 … block access from your country")
    assert run_one("bybit", raise_(cloudfront)).status == "blocked"
    assert run_one("okx", raise_(ConnectionError("timeout"))).status == "unreachable"
    assert run_one("okx", raise_(SchemaChangedError("pole"))).status == "changed"
    assert run_one("okx", raise_(KeyError("data"))).status == "changed"
    assert run_one("okx", lambda: 96) == ContractResult("okx", "ok", "schemat bez zmian", 96)


def test_exit_code() -> None:
    ok = ContractResult("okx", "ok", "")
    blocked = ContractResult("bybit", "blocked", "")
    assert exit_code([ok, blocked]) == 0
    assert exit_code([ok, ContractResult("x", "changed", "")]) == 1
    assert exit_code([ok, ContractResult("x", "unreachable", "")]) == 1
    assert exit_code([blocked]) == 1  # żadna giełda nie odpowiedziała


def test_require_all_needs_every_exchange_ok() -> None:
    """Dowód G4 z serwera: zablokowana giełda to niepowodzenie (recenzja G4, ustalenie 2)."""
    ok = ContractResult("okx", "ok", "")
    blocked = ContractResult("bybit", "blocked", "")
    assert exit_code([ok, blocked], require_all=True) == 1
    assert exit_code([ok, ContractResult("coinbase", "ok", "")], require_all=True) == 0
