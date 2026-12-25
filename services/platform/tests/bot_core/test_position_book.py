"""Księga pozycji w `Decimal` (krok M2, decyzja M47; bramka G20b: scenariusze policzone ręcznie
co do 0,01 USDT i Hypothesis z niezależnym przeliczeniem)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from goatcash.bot_core.api import (
    BookError,
    FeeRate,
    FeeTable,
    Fill,
    Instrument,
    PositionBook,
    quantize_quote,
)

D = Decimal
BTC = Instrument("okx", "BTC-USDT", "perp")
SPOT = Instrument("okx", "BTC-USDT", "spot")


def fill(  # noqa: PLR0913, PLR0917
    side: Literal["buy", "sell"],
    qty: str,
    price: str,
    fee: str = "0",
    ts: int = 0,
    instrument: Instrument = BTC,
) -> Fill:
    return Fill(instrument, ts, side, D(qty), D(price), D(fee), "taker")


# --- scenariusze policzone ręcznie (wartości w komentarzach) ---


def test_s01_long_open_close_profit() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "1", "100"))
    assert book.apply_fill(fill("sell", "1", "110")) == D(10)  # 1 × (110 − 100)
    (trip,) = book.trips
    assert (trip.direction, trip.gross_pnl, trip.net_pnl) == ("long", D(10), D(10))
    assert book.cash == D(10)


def test_s02_short_open_close_profit() -> None:
    book = PositionBook()
    book.apply_fill(fill("sell", "2", "50"))
    assert book.apply_fill(fill("buy", "2", "45")) == D(10)  # 2 × (50 − 45)
    assert book.trips[0].direction == "short"


def test_s03_long_loss_with_fees() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "0.5", "20000", fee="5"))  # 10 000 × 0,05%
    book.apply_fill(fill("sell", "0.5", "19800", fee="4.95"))  # 9 900 × 0,05%
    (trip,) = book.trips
    assert trip.gross_pnl == D(-100)  # 0,5 × (19 800 − 20 000)
    assert trip.fees == D("9.95")
    assert trip.net_pnl == D("-109.95")
    assert book.cash == D("-109.95")


def test_s04_scale_in_averages_entry() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "1", "100"))
    book.apply_fill(fill("buy", "3", "120"))
    assert book.position(BTC).avg_price == D(115)  # (100 + 360) / 4
    assert book.apply_fill(fill("sell", "4", "125")) == D(40)  # 4 × (125 − 115)
    assert book.trips[0].entry_price == D(115)
    assert book.trips[0].max_qty == D(4)


def test_s05_partial_close_keeps_average() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "4", "100"))
    assert book.apply_fill(fill("sell", "1", "110")) == D(10)
    pos = book.position(BTC)
    assert (pos.qty, pos.avg_price, pos.realized) == (D(3), D(100), D(10))
    assert book.trips == []  # transakcja nadal otwarta
    assert book.apply_fill(fill("sell", "3", "90")) == D(-30)
    (trip,) = book.trips
    assert trip.gross_pnl == D(-20)
    assert trip.exit_price == D(95)  # (110 + 270) / 4


def test_s06_flip_long_to_short_splits_fee() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "1", "100", ts=1))
    book.apply_fill(fill("sell", "3", "110", fee="0.33", ts=2))  # 330 × 0,1%
    first = book.trips[0]
    assert first.gross_pnl == D(10)
    assert first.fees == D("0.11")  # 1/3 prowizji
    pos = book.position(BTC)
    assert (pos.qty, pos.avg_price) == (D(-2), D(110))
    assert pos.trip is not None
    assert pos.trip.fees == D("0.22")
    assert pos.trip.direction == "short"
    assert pos.trip.opened_ms == 2


def test_s07_flip_short_to_long_then_close() -> None:
    book = PositionBook()
    book.apply_fill(fill("sell", "1", "100"))
    book.apply_fill(fill("buy", "2", "90"))
    book.apply_fill(fill("sell", "1", "95"))
    assert [t.gross_pnl for t in book.trips] == [D(10), D(5)]
    assert book.cash == D(15)


def test_s08_funding_long_pays_positive_rate() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "2", "100"))
    assert book.apply_funding(BTC, D("0.0001"), D(105)) == D("-0.021")  # −2 × 105 × 0,0001
    book.apply_fill(fill("sell", "2", "100"))
    assert book.trips[0].funding == D("-0.021")
    assert book.trips[0].net_pnl == D("-0.021")


def test_s09_funding_short_receives_positive_rate() -> None:
    book = PositionBook()
    book.apply_fill(fill("sell", "3", "200"))
    assert book.apply_funding(BTC, D("0.0003"), D(200)) == D("0.18")


def test_s10_funding_negative_rate_long_receives() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "1", "1000"))
    assert book.apply_funding(BTC, D("-0.0005"), D(1000)) == D("0.5")


def test_s11_funding_flat_is_zero_and_spot_forbidden() -> None:
    book = PositionBook()
    assert book.apply_funding(BTC, D("0.01"), D(100)) == 0
    with pytest.raises(BookError):
        book.apply_funding(SPOT, D("0.01"), D(100))


def test_s12_spot_short_forbidden() -> None:
    book = PositionBook()
    with pytest.raises(BookError):
        book.apply_fill(fill("sell", "1", "100", instrument=SPOT))
    book.apply_fill(fill("buy", "1", "100", instrument=SPOT))
    with pytest.raises(BookError):
        book.apply_fill(fill("sell", "1.5", "100", instrument=SPOT))
    assert book.position(SPOT).qty == D(1)  # odrzucone wypełnienie nic nie zmienia


def test_s13_equity_marks_open_positions() -> None:
    book = PositionBook(cash=D(1000))
    book.apply_fill(fill("buy", "2", "100", fee="0.2"))
    assert book.equity({BTC: D(103)}) == D("1005.8")  # 1000 − 0,2 + 2 × 3
    with pytest.raises(BookError):
        book.equity({})


def test_s14_maker_rebate_increases_cash() -> None:
    book = PositionBook()
    book.apply_fill(fill("buy", "1", "100", fee="-0.005"))
    book.apply_fill(fill("sell", "1", "100", fee="-0.005"))
    assert book.trips[0].net_pnl == D("0.01")


def test_s15_two_instruments_independent() -> None:
    eth = Instrument("bybit", "ETH-USDT", "perp")
    book = PositionBook()
    book.apply_fill(fill("buy", "1", "100"))
    book.apply_fill(fill("sell", "10", "3000", instrument=eth))
    book.apply_fill(fill("buy", "10", "2900", instrument=eth))
    book.apply_fill(fill("sell", "1", "90"))
    assert sorted(t.gross_pnl for t in book.trips) == [D(-10), D(1000)]


def test_s16_invalid_quantities_rejected() -> None:
    book = PositionBook()
    for bad in (fill("buy", "0", "100"), fill("buy", "-1", "100"), fill("buy", "1", "0")):
        with pytest.raises(BookError):
            book.apply_fill(bad)


def test_s17_quantize_quote_bankers_rounding() -> None:
    assert quantize_quote(D("1.005")) == D("1.00")
    assert quantize_quote(D("1.015")) == D("1.02")
    assert quantize_quote(D("-0.125")) == D("-0.12")


def test_s18_round_trip_times_and_prices() -> None:
    book = PositionBook()
    book.apply_fill(fill("sell", "1", "100", ts=10))
    book.apply_fill(fill("sell", "1", "104", ts=20))
    book.apply_fill(fill("buy", "2", "101", ts=30))
    (trip,) = book.trips
    assert (trip.opened_ms, trip.closed_ms) == (10, 30)
    assert (trip.entry_price, trip.exit_price, trip.gross_pnl) == (D(102), D(101), D(2))


def test_s19_fee_table_values_and_validation() -> None:
    table = FeeTable(
        [FeeRate("okx", "spot", D("0.0008"), D("0.001"), "https://www.okx.com/fees", "2026-12-20")]
    )
    assert table.fee("okx", "spot", "taker", D(10_000)) == D(10)
    assert table.fee("okx", "spot", "maker", D(10_000)) == D(8)
    with pytest.raises(KeyError):
        table.fee("bybit", "spot", "maker", D(1))
    with pytest.raises(ValueError, match="źródła"):
        FeeTable([FeeRate("okx", "perp", D(0), D(0), "okx.com", "2026-12-20")])
    rate = FeeRate("okx", "spot", D(0), D(0), "https://www.okx.com/fees", "2026-12-20")
    with pytest.raises(ValueError, match="powtórzona"):
        FeeTable([rate, rate])


def test_s20_full_cycle_to_the_cent() -> None:
    """Long 0,37 BTC po 43 210,5 (taker 0,05%), funding +0,01% przy 43 500, zamknięcie po
    44 000,25 (maker 0,02%). Ręcznie: brutto 0,37 × 789,75 = 292,2075; prowizje 7,9939425
    + 3,25601850; funding −1,6095; netto 279,34804900 → 279,35."""
    book = PositionBook()
    book.apply_fill(fill("buy", "0.37", "43210.5", fee=str(D("0.37") * D("43210.5") * D("0.0005"))))
    book.apply_funding(BTC, D("0.0001"), D(43500))
    book.apply_fill(
        fill("sell", "0.37", "44000.25", fee=str(D("0.37") * D("44000.25") * D("0.0002")))
    )
    (trip,) = book.trips
    assert trip.gross_pnl == D("292.2075")
    assert trip.fees == D("7.99394250") + D("3.25601850")
    assert trip.funding == D("-1.6095")
    assert quantize_quote(trip.net_pnl) == D("279.35")
    assert book.cash == trip.net_pnl


# --- właściwość: niezależne przeliczenie ---

trades = st.lists(
    st.tuples(st.sampled_from(["buy", "sell"]), st.integers(1, 50), st.integers(1, 500)),
    min_size=1,
    max_size=40,
)


@settings(max_examples=300, deadline=None)
@given(trades=trades)
@example(  # kwota równo na pół grosza (znalezione 23.12.2026)
    trades=[
        ("buy", 10, 180),
        ("buy", 14, 473),
        ("buy", 36, 499),
        ("buy", 50, 180),
        ("sell", 1, 358),
        ("buy", 37, 138),
    ]
)
def test_total_pnl_equals_cash_flow_after_flattening(
    trades: list[tuple[Literal["buy", "sell"], int, int]],
) -> None:
    """Po spłaszczeniu pozycji suma wyników = −Σ(znak × ilość × cena) − prowizje: przeliczenie
    z przepływów gotówki, bez średnich i bez rozbijania na transakcje. Bez częściowych zamknięć
    równość jest dokładna (test `test_full_closes_are_exact`)."""
    book = PositionBook()
    flow = D(0)
    fees = D(0)
    for i, (side, q, p) in enumerate(trades):
        qty, price, fee = D(q) / 10, D(p) / 4, D(q * p) / 10_000
        book.apply_fill(fill(side, str(qty), str(price), fee=str(fee), ts=i))
        flow += (-qty if side == "buy" else qty) * price
        fees += fee
    pos = book.position(BTC)
    if pos.qty != 0:  # spłaszcz po ostatniej cenie
        close_side: Literal["buy", "sell"] = "sell" if pos.qty > 0 else "buy"
        last = D(trades[-1][2]) / 4
        flow += pos.qty * last
        book.apply_fill(fill(close_side, str(abs(pos.qty)), str(last), ts=len(trades)))
    # częściowe zamknięcie dzieli koszt bazowy (28 cyfr znaczących): błąd < 1e-20, grosze równe
    expected = flow - fees
    for got in (book.cash, sum((t.net_pnl for t in book.trips), D(0))):
        assert abs(got - expected) < D("1e-20")
        assert quantize_quote(got) == quantize_quote(expected)
    assert book.position(BTC).qty == 0
    # transakcje nie nachodzą na siebie i zmieniają kierunek tylko przez zero
    for a, b in zip(book.trips, book.trips[1:], strict=False):
        assert a.closed_ms <= b.opened_ms


def test_default_fees_cover_both_exchanges_and_markets() -> None:
    from goatcash.bot_core.api import DEFAULT_FEES  # noqa: PLC0415

    keys = {(r.exchange, r.market) for r in DEFAULT_FEES.rates}
    assert keys == {(e, m) for e in ("okx", "bybit") for m in ("spot", "perp")}
    for rate in DEFAULT_FEES.rates:
        assert D(0) <= rate.maker <= rate.taker <= D("0.003")
        assert rate.checked_on == "2026-12-20"


@settings(max_examples=200, deadline=None)
@given(
    legs=st.lists(st.tuples(st.integers(1, 50), st.integers(1, 500)), min_size=1, max_size=10),
    exit_price=st.integers(1, 500),
    short=st.booleans(),
)
def test_full_closes_are_exact(legs: list[tuple[int, int]], exit_price: int, short: bool) -> None:
    """Dokupienia i jedno pełne zamknięcie: wynik = wyjście − suma wejść, dokładnie."""
    book = PositionBook()
    side: Literal["buy", "sell"] = "sell" if short else "buy"
    total_q, total_cost = D(0), D(0)
    for q, p in legs:
        qty, price = D(q) / 7, D(p) / 3  # ułamki okresowe w cenie i ilości
        book.apply_fill(fill(side, str(qty), str(price)))
        total_q += D(str(qty))
        total_cost += D(str(qty)) * D(str(price))
    out = D(exit_price) / 3
    book.apply_fill(fill("buy" if short else "sell", str(total_q), str(out)))
    proceeds = D(str(total_q)) * D(str(out))
    want = total_cost - proceeds if short else proceeds - total_cost
    assert book.trips[0].gross_pnl == want


def test_quantize_quote_handles_huge_amounts() -> None:
    assert quantize_quote(D("1E16") + D("0.005")) == D("10000000000000000.00")
