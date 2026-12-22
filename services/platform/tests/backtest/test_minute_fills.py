"""Model wypełnień silnika minutowego (krok M2, decyzja M46; bramka G20b: scenariusze policzone
ręcznie i Hypothesis z niezależnym przeliczeniem)."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from typing import Literal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    BookLevels,
    MarketFill,
    limit_fills,
    market_fill_from_book,
    market_fill_sqrt,
    stop_reference,
)

D = Decimal


def book(  # noqa: PLR0913, PLR0917
    spread_bps: str = "0",
    ask05: str = "50000",
    ask1: str = "150000",
    bid05: str = "40000",
    bid1: str = "60000",
    mid: str = "100",
) -> BookLevels:
    return BookLevels(D(mid), D(spread_bps), D(bid05), D(ask05), D(bid1), D(ask1))


def test_f01_buy_inside_first_band() -> None:
    # gęstość 50 000 / 0,005; 10 000 dochodzi do 0,001, średnio 0,0005 → 100,05
    fill = market_fill_from_book("buy", D(10_000), book())
    assert fill.distance == D("0.0005")
    assert fill.price == D("100.05")
    assert fill.filled == D(10_000)
    assert fill.unfilled == 0
    assert fill.qty * fill.price == D(10_000)


def test_f02_buy_spills_into_second_band() -> None:
    # 50 000 średnio 0,0025 (125) + 50 000 z gęstością 100 000 / 0,005 do 0,0075, średnio
    # 0,00625 (312,5); razem 437,5 / 100 000 = 0,004375
    fill = market_fill_from_book("buy", D(100_000), book())
    assert fill.distance == D("0.004375")
    assert fill.price == D("100.4375")


def test_f03_partial_fill_beyond_one_percent() -> None:
    fill = market_fill_from_book("buy", D(200_000), book())
    assert (fill.filled, fill.unfilled) == (D(150_000), D(50_000))
    assert fill.distance == D(875) / D(150_000)  # 125 + 100 000 × 0,0075


def test_f04_sell_uses_bid_side() -> None:
    # bid: 40 000 w ±0,5%; 20 000 → do 0,0025, średnio 0,00125 → 100 × (1 − 0,00125)
    fill = market_fill_from_book("sell", D(20_000), book())
    assert fill.price == D("99.875")


def test_f05_spread_shifts_start_of_first_band() -> None:
    # spread 10 bps: połowa 0,0005; pasmo 0,0005–0,005 z 45 000 (gęstość 1e7);
    # 9 000 → do 0,0014, średnio 0,00095
    fill = market_fill_from_book("buy", D(9_000), book(spread_bps="10", ask05="45000"))
    assert fill.distance == D("0.00095")


def test_f06_wide_spread_skips_first_band() -> None:
    # spread 120 bps: połowa 0,006 > 0,5%; drugie pasmo 0,006–0,01 z 40 000 (gęstość 1e7);
    # 10 000 → do 0,007, średnio 0,0065
    fill = market_fill_from_book("buy", D(10_000), book(spread_bps="120", ask05="0", ask1="40000"))
    assert fill.distance == D("0.0065")


def test_f07_crash_multiplies_distance_by_ten() -> None:
    fill = market_fill_from_book("buy", D(10_000), book(), crash=True)
    assert fill.distance == D("0.005")
    assert fill.price == D("100.5")


def test_f08_empty_side_fills_nothing() -> None:
    fill = market_fill_from_book("buy", D(1_000), book(ask05="0", ask1="0"))
    assert (fill.filled, fill.unfilled, fill.qty) == (0, D(1_000), 0)


def test_f09_sqrt_law_without_book() -> None:
    # połowa spreadu 0,0005 + 0,04 × √(10 000 / 100 000 000) = 0,0005 + 0,0004
    def run(side: Literal["buy", "sell"], *, crash: bool = False) -> MarketFill:
        return market_fill_sqrt(
            side,
            D(10_000),
            D(100),
            half_spread=D("0.0005"),
            sigma_daily=D("0.04"),
            daily_volume=D(10**8),
            crash=crash,
        )

    buy = run("buy")
    assert (buy.model, buy.distance, buy.price) == ("sqrt", D("0.0009"), D("100.09"))
    assert run("sell").price == D("99.91")
    assert run("buy", crash=True).distance == D("0.009")


def test_f10_limit_needs_trade_through() -> None:
    assert not limit_fills("buy", D(100), low=D(100), high=D(101))  # dotknięcie
    assert limit_fills("buy", D(100), low=D("99.99"), high=D(101))
    assert not limit_fills("sell", D(100), low=D(99), high=D(100))
    assert limit_fills("sell", D(100), low=D(99), high=D("100.01"))


def test_f11_stop_with_gap_and_touch() -> None:
    assert stop_reference("sell", D(95), D(94), low=D(93), high=D(94)) == D(94)  # luka
    assert stop_reference("sell", D(95), D(97), low=D(95), high=D(98)) == D(95)  # dotknięcie
    assert stop_reference("sell", D(95), D(97), low=D("95.01"), high=D(98)) is None
    assert stop_reference("buy", D(105), D(106), low=D(105), high=D(107)) == D(106)
    assert stop_reference("buy", D(105), D(100), low=D(99), high=D(105)) == D(105)
    assert stop_reference("buy", D(105), D(100), low=D(99), high=D("104.99")) is None


def test_f12_invalid_inputs_rejected() -> None:
    with pytest.raises(ValueError, match="dodatnie"):
        market_fill_from_book("buy", D(0), book())
    with pytest.raises(ValueError, match="dodatnie"):
        market_fill_sqrt("buy", D(1), D(100), half_spread=D(0), sigma_daily=D(0), daily_volume=D(0))
    with pytest.raises(ValueError, match="ujemne"):
        market_fill_sqrt(
            "buy", D(1), D(100), half_spread=D(-1), sigma_daily=D(0), daily_volume=D(1)
        )


def _reference_distance(notional: int, half: Fraction, d05: int, d1: int) -> tuple[Fraction, int]:
    """Niezależnie: średnia odległość = (1/F) ∫ x dN; w paśmie [a, b] o gęstości g zjedzenie
    do x daje pole g(x² − a²)/2 (całka zamiast średniej z końców)."""
    bands: list[tuple[Fraction, Fraction, Fraction]] = []
    if half < Fraction(1, 200) and d05 > 0:
        bands.append((half, Fraction(1, 200), Fraction(d05)))
    start = max(half, Fraction(1, 200))
    if start < Fraction(1, 100) and d1 - d05 > 0:
        bands.append((start, Fraction(1, 100), Fraction(d1 - d05)))
    left, area, filled = Fraction(notional), Fraction(0), Fraction(0)
    for a, b, depth in bands:
        rho = depth / (b - a)
        take = min(left, depth)
        x = a + take / rho
        area += rho * (x * x - a * a) / 2
        filled += take
        left -= take
    return (area / filled if filled else Fraction(0)), int(filled)


@settings(max_examples=300, deadline=None)
@given(
    notional=st.integers(1, 300_000),
    spread=st.integers(0, 250),
    d05=st.integers(0, 100_000),
    extra=st.integers(0, 200_000),
)
def test_book_fill_matches_integral_reference(
    notional: int, spread: int, d05: int, extra: int
) -> None:
    levels = book(spread_bps=str(spread), ask05=str(d05), ask1=str(d05 + extra))
    fill = market_fill_from_book("buy", D(notional), levels)
    want, filled = _reference_distance(notional, Fraction(spread, 20_000), d05, d05 + extra)
    assert fill.filled == filled
    assert fill.filled + fill.unfilled == notional
    assert abs(Fraction(fill.distance) - want) <= want / 10**20 + Fraction(1, 10**25)
    if fill.filled:
        assert Fraction(spread, 20_000) <= Fraction(fill.distance) <= Fraction(1, 100)
        bigger = market_fill_from_book("buy", D(notional + 1_000), levels)
        assert bigger.distance >= fill.distance  # większe zlecenie nigdy nie jest tańsze
