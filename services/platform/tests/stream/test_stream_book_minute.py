"""Lokalny arkusz i agregaty minutowe (krok M1, bramka G20a; testy obowiązkowe: wartości
referencyjne liczone niezależnie i testy właściwości, `testy.md` 3c zasady 1–2)."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from typing import Literal

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from goatcash.stream.api import (
    BookGapError,
    BookMessage,
    BookNotReadyError,
    LocalBook,
    Trade,
    TradeMinuteAggregator,
    book_metrics,
)

PRICES_BID = [Decimal(p) / 100 for p in range(9_000, 9_990)]
PRICES_ASK = [Decimal(p) / 100 for p in range(10_010, 11_000)]


def msg(  # noqa: PLR0913, PLR0917
    kind: Literal["snapshot", "delta"],
    bids: list[tuple[Decimal, Decimal]],
    asks: list[tuple[Decimal, Decimal]],
    seq: int,
    prev: int | None,
    exchange: str = "okx",
    ts: int = 1_000,
) -> BookMessage:
    return BookMessage(
        exchange, "BTC-USDT", "spot", kind, tuple(bids), tuple(asks), seq, prev, ts, ts
    )


SIDES: list[Literal["buy", "sell"]] = ["buy", "sell"]
levels = st.lists(st.tuples(st.integers(0, len(PRICES_BID) - 1), st.integers(0, 5)), max_size=30)


@settings(max_examples=200, deadline=None)
@given(snapshot=levels, deltas=st.lists(st.tuples(levels, levels), max_size=20))
def test_book_matches_reference_rebuild(
    snapshot: list[tuple[int, int]],
    deltas: list[tuple[list[tuple[int, int]], list[tuple[int, int]]]],
) -> None:
    """Arkusz po migawce i zmianach = niezależne odtworzenie słownikami (OKX, ciągłe seqId)."""
    book = LocalBook("okx", "BTC-USDT")
    ref_bids: dict[Decimal, Decimal] = {}
    ref_asks: dict[Decimal, Decimal] = {}

    def lv(items: list[tuple[int, int]], prices: list[Decimal]) -> list[tuple[Decimal, Decimal]]:
        return [(prices[i], Decimal(q)) for i, q in items]

    snap_b, snap_a = lv(snapshot, PRICES_BID), lv(snapshot, PRICES_ASK)
    book.apply(msg("snapshot", snap_b, snap_a, 10, -1))
    for side, items in ((ref_bids, snap_b), (ref_asks, snap_a)):
        for p, q in items:
            side[p] = q  # migawka: ostatni wpis ceny wygrywa
    ref_bids = {p: q for p, q in ref_bids.items() if q > 0}
    ref_asks = {p: q for p, q in ref_asks.items() if q > 0}
    seq = 10
    for db, da in deltas:
        bids, asks = lv(db, PRICES_BID), lv(da, PRICES_ASK)
        book.apply(msg("delta", bids, asks, seq + 1, seq))
        seq += 1
        for side, items in ((ref_bids, bids), (ref_asks, asks)):
            for p, q in items:
                if q == 0:
                    side.pop(p, None)
                else:
                    side[p] = q
    top_b, top_a = book.top(1000)
    assert top_b == sorted(ref_bids.items(), reverse=True)
    assert top_a == sorted(ref_asks.items())


def test_okx_continuity_rules() -> None:
    book = LocalBook("okx", "BTC-USDT")
    with pytest.raises(BookNotReadyError):
        book.apply(msg("delta", [], [], 2, 1))  # zmiana przed migawką: odrzucona, nie luka
    book.apply(msg("snapshot", [(Decimal(99), Decimal(1))], [(Decimal(101), Decimal(1))], 10, -1))
    book.apply(msg("delta", [], [], 10, 10))  # „nic się nie zmieniło”: prevSeqId == seqId
    book.apply(msg("delta", [], [], 3, 10))  # reset numeracji: seqId < prevSeqId, prev zgodny
    with pytest.raises(BookGapError):
        book.apply(msg("delta", [], [], 9, 7))  # luka
    assert not book.ready  # po luce arkusz czeka na migawkę


def test_bybit_monotonic_and_crossed() -> None:
    book = LocalBook("bybit", "BTC-USDT")
    book.apply(
        msg("snapshot", [(Decimal(99), Decimal(1))], [(Decimal(101), Decimal(1))], 5, None, "bybit")
    )
    book.apply(msg("delta", [(Decimal(98), Decimal(2))], [], 6, None, "bybit"))
    with pytest.raises(BookGapError):
        book.apply(msg("delta", [], [], 6, None, "bybit"))
    book.apply(
        msg("snapshot", [(Decimal(99), Decimal(1))], [(Decimal(101), Decimal(1))], 1, None, "bybit")
    )
    with pytest.raises(BookGapError):
        book.apply(msg("delta", [(Decimal(102), Decimal(1))], [], 2, None, "bybit"))  # bid ≥ ask


@settings(max_examples=200, deadline=None, derandomize=True, database=None)
@example(bids=[(9_951, 1)], asks=[(10_049, 1), (10_050, 1)])  # ask dokładnie na granicy ±0,5%
@given(
    bids=st.lists(
        st.tuples(st.integers(9_000, 9_999), st.integers(1, 50)),
        min_size=1,
        max_size=25,
        unique_by=lambda x: x[0],
    ),
    asks=st.lists(
        st.tuples(st.integers(10_001, 11_000), st.integers(1, 50)),
        min_size=1,
        max_size=25,
        unique_by=lambda x: x[0],
    ),
)
def test_metrics_match_independent_exact(
    bids: list[tuple[int, int]], asks: list[tuple[int, int]]
) -> None:
    """Metryki z arkusza = niezależne przeliczenie dokładne (ułamki `Fraction`, także granice
    pasma): float mylił się na granicy (mid·1,005 = 100,49999…), recenzja G20a, uwaga 2."""
    b = sorted(((Decimal(p) / 100, Decimal(q)) for p, q in bids), reverse=True)[:20]
    a = sorted((Decimal(p) / 100, Decimal(q)) for p, q in asks)[:20]
    m = book_metrics(b, a, 0)
    fb = [(Fraction(p), Fraction(q)) for p, q in b]
    fa = [(Fraction(p), Fraction(q)) for p, q in a]
    bb, ba = fb[0][0], fa[0][0]
    mid = (bb + ba) / 2
    assert Fraction(m.spread_bps) == pytest.approx((ba - bb) / mid * 10_000, rel=1e-20)
    for band, got_b, got_a in (
        (Fraction(5, 1000), m.bid_depth_05, m.ask_depth_05),
        (Fraction(1, 100), m.bid_depth_1, m.ask_depth_1),
    ):
        exp_b = sum((p * q for p, q in fb if p >= mid * (1 - band)), Fraction(0))
        exp_a = sum((p * q for p, q in fa if p <= mid * (1 + band)), Fraction(0))
        assert Fraction(got_b) == exp_b
        assert Fraction(got_a) == exp_a
    tot = m.bid_depth_1 + m.ask_depth_1
    assert float(m.imbalance_1) == pytest.approx(
        float((m.bid_depth_1 - m.ask_depth_1) / tot) if tot else 0.0, abs=1e-12
    )
    assert -1 <= m.imbalance_1 <= 1


# --- transakcje ---


def trade(  # noqa: PLR0913, PLR0917
    ts: int, tid: str, side: Literal["buy", "sell"], price: str, size: str, rx: int | None = None
) -> Trade:
    return Trade(
        "okx", "BTC-USDT", "spot", tid, Decimal(price), Decimal(size), side, ts, rx or ts + 50
    )


@settings(max_examples=200, deadline=None)
@given(
    raw=st.lists(
        st.tuples(
            st.integers(0, 5 * 60_000),
            st.integers(0, 40),
            st.sampled_from(SIDES),
            st.integers(1, 1000),
            st.integers(1, 100),
        ),
        max_size=60,
    )
)
def test_trade_minutes_match_groupby(
    raw: list[tuple[int, int, Literal["buy", "sell"], int, int]],
) -> None:
    """Strumień uporządkowany po czasie z duplikatami = niezależne grupowanie po minutach."""
    trades = sorted(
        (trade(ts, f"t{i}", s, str(p), str(q)) for ts, i, s, p, q in raw),
        key=lambda t: t.exchange_ts_ms,
    )
    agg = TradeMinuteAggregator("okx", "BTC-USDT")
    out = [m for t in trades for m in agg.add(t)]
    out += agg.flush(10**12)
    ref: dict[int, dict[str, Trade]] = defaultdict(dict)
    for t in trades:
        ref[t.exchange_ts_ms - t.exchange_ts_ms % 60_000].setdefault(t.trade_id, t)
    assert [m.ts_ms for m in out] == sorted(ref)
    for m in out:
        group = list(ref[m.ts_ms].values())
        buy = sum((t.size for t in group if t.taker_side == "buy"), Decimal(0))
        sell = sum((t.size for t in group if t.taker_side == "sell"), Decimal(0))
        assert (m.trades, m.buy_volume, m.sell_volume) == (len(group), buy, sell)
        assert m.vwap == sum((t.price * t.size for t in group), Decimal(0)) / (buy + sell)
        assert m.max_trade_size == max(t.size for t in group)
    assert agg.duplicates == len(trades) - sum(len(g) for g in ref.values())


def test_late_trade_does_not_change_closed_minute() -> None:
    agg = TradeMinuteAggregator("okx", "BTC-USDT")
    agg.add(trade(1_000, "a", "buy", "10", "1"))
    (closed,) = agg.add(trade(61_000, "b", "sell", "11", "2"))
    assert closed.trades == 1
    assert agg.add(trade(59_000, "c", "buy", "9", "5")) == []
    assert agg.late == 1
    assert agg.flush(61_000 + 60_000) == []  # przed końcem okna łaski
    (second,) = agg.flush(120_000 + 2_000)
    assert (second.ts_ms, second.sell_volume) == (60_000, Decimal(2))


def test_unsorted_trade_from_older_open_minute_is_late() -> None:
    """Transakcja ze starszej minuty, gdy otwarta jest nowsza, nie trafia do nowszej."""
    agg = TradeMinuteAggregator("okx", "BTC-USDT")
    agg.add(trade(5 * 60_000 + 1, "a", "buy", "10", "1"))
    assert agg.add(trade(4 * 60_000 + 1, "b", "buy", "10", "7")) == []
    assert agg.late == 1
    (minute,) = agg.flush(10**12)
    assert (minute.ts_ms, minute.trades, minute.buy_volume) == (5 * 60_000, 1, Decimal(1))
