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
    BookFlow,
    BookGapError,
    BookMessage,
    BookMinuteSampler,
    BookNotReadyError,
    LocalBook,
    Trade,
    TradeMinuteAggregator,
    book_flow,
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


# --- przepływ arkusza (decyzja M43) ---

Lv = list[tuple[Decimal, Decimal]]


def _flow_reference(prev_b: Lv, prev_a: Lv, b: Lv, a: Lv) -> tuple[Fraction, ...]:
    """Niezależnie: wspólna granica widoczności obu migawek i pasma, potem różnice
    głębokości na każdej cenie z sumy zbiorów cen (ułamki dokładne)."""
    mid = (Fraction(prev_b[0][0]) + Fraction(prev_a[0][0])) / 2

    def side(prev: Lv, curr: Lv, is_bid: bool) -> tuple[Fraction, Fraction]:
        edges = [Fraction(x[-1][0]) for x in (prev, curr) if len(x) >= 20]
        before = {Fraction(p): Fraction(q) for p, q in prev}
        after = {Fraction(p): Fraction(q) for p, q in curr}
        if is_bid:
            floor = max([mid * Fraction(99, 100), *edges])
            visible = [p for p in before.keys() | after.keys() if p >= floor]
        else:
            ceiling = min([mid * Fraction(101, 100), *edges])
            visible = [p for p in before.keys() | after.keys() if p <= ceiling]
        diff = [(before.get(p, Fraction(0)) - after.get(p, Fraction(0))) * p for p in visible]
        return sum((d for d in diff if d > 0), Fraction(0)), sum(
            (-d for d in diff if d < 0), Fraction(0)
        )

    br, ba = side(prev_b, b, True)
    ar, aa = side(prev_a, a, False)
    return br, ar, ba, aa


book_side = st.lists(
    st.tuples(st.integers(0, 150), st.integers(1, 9)),
    min_size=1,
    max_size=26,
    unique_by=lambda x: x[0],
)


def _levels(raw: list[tuple[int, int]], is_bid: bool) -> Lv:
    # bidy 98,50–100,00, aski 100,10–101,60 (część poza pasmem ±1%), górne 20 poziomów
    rows = [
        (Decimal(10_000 - 1 * p) / 100 if is_bid else Decimal(10_010 + p) / 100, Decimal(q))
        for p, q in raw
    ]
    return sorted(rows, key=lambda x: x[0], reverse=is_bid)[:20]


@settings(max_examples=300, deadline=None)
@given(pb=book_side, pa=book_side, cb=book_side, ca=book_side)
def test_book_flow_matches_independent_exact(
    pb: list[tuple[int, int]],
    pa: list[tuple[int, int]],
    cb: list[tuple[int, int]],
    ca: list[tuple[int, int]],
) -> None:
    prev_b, prev_a, b, a = (
        _levels(pb, True),
        _levels(pa, False),
        _levels(cb, True),
        _levels(ca, False),
    )
    flow = book_flow(prev_b, prev_a, b, a)
    got = tuple(
        Fraction(x) for x in (flow.bid_removed, flow.ask_removed, flow.bid_added, flow.ask_added)
    )
    assert got == _flow_reference(prev_b, prev_a, b, a)
    assert all(x >= 0 for x in got)


@settings(max_examples=200, deadline=None)
@given(pb=book_side, pa=book_side, cb=book_side, ca=book_side)
def test_book_flow_properties(
    pb: list[tuple[int, int]],
    pa: list[tuple[int, int]],
    cb: list[tuple[int, int]],
    ca: list[tuple[int, int]],
) -> None:
    prev_b, prev_a = _levels(pb, True), _levels(pa, False)
    same = book_flow(prev_b, prev_a, prev_b, prev_a)  # bez zmian: zero przepływu
    assert (same.bid_removed, same.ask_removed, same.bid_added, same.ask_added) == (0, 0, 0, 0)
    # ta sama cena środkowa w obu migawkach: ubytek w jedną stronę = przyrost w drugą
    b = [prev_b[0], *(x for x in _levels(cb, True) if x[0] < prev_b[0][0])][:20]
    a = [prev_a[0], *(x for x in _levels(ca, False) if x[0] > prev_a[0][0])][:20]
    there, back = book_flow(prev_b, prev_a, b, a), book_flow(b, a, prev_b, prev_a)
    assert (there.bid_removed, there.ask_removed) == (back.bid_added, back.ask_added)
    assert (there.bid_added, there.ask_added) == (back.bid_removed, back.ask_removed)


def test_book_flow_hand_cases() -> None:
    d = Decimal
    prev_b = [(d(100), d(2)), (d(99.5), d(1)), (d("98.5"), d(5))]  # 98,5 poza pasmem ±1%
    prev_a = [(d(101), d(1))]
    # bid 100: 2 → 1 (ubytek 100), 99,5 znika (ubytek 99,5), nowy 99,8 × 3 (przyrost 299,4),
    # 98,5 znika poza pasmem (nie liczy się); ask 101 rośnie 1 → 4 (przyrost 303)
    b = [(d(100), d(1)), (d("99.8"), d(3))]
    a = [(d(101), d(4))]
    flow = book_flow(prev_b, prev_a, b, a)
    assert flow.bid_removed == d("199.5")
    assert flow.bid_added == d("299.4")
    assert (flow.ask_removed, flow.ask_added) == (0, d(303))


def test_book_flow_ignores_level_pushed_out_of_top_20() -> None:
    """Pełne 20 poziomów: poziom, który wypadł za widoczną krawędź (bo nad nim pojawił się
    nowy), nie jest ubytkiem; nowy poziom za krawędzią poprzedniej migawki nie jest przyrostem."""
    d = Decimal
    prev_b = [(d(10_000 - i) / 100, d(1)) for i in range(20)]  # 100,00 … 99,81
    prev_a = [(d("100.10"), d(1))]
    new_top = (d("100.005"), d(2))
    b = [new_top, *prev_b[:19]]  # 99,81 wypadł z widoku
    flow = book_flow(prev_b, prev_a, b, prev_a)
    assert flow.bid_removed == 0
    assert flow.bid_added == d("200.010")
    # odwrotnie: 99,81 „pojawia się” za krawędzią poprzedniej migawki → bez przyrostu
    back = book_flow(b, prev_a, prev_b, prev_a)
    assert back.bid_added == 0
    assert back.bid_removed == d("200.010")


def test_book_sampler_keeps_receive_time_and_sums_flow() -> None:
    d = Decimal
    sampler = BookMinuteSampler("okx", "BTC-USDT")
    levels = ([(d(99), d(1))], [(d(101), d(1))])
    f1 = BookFlow(d(1), d(2), d(3), d(4))
    f2 = BookFlow(d(10), d(20), d(30), d(40))
    assert sampler.sample(book_metrics(*levels, 1_000), 1_400) == []
    assert sampler.sample(book_metrics(*levels, 2_000), 2_300, f1) == []
    assert sampler.sample(book_metrics(*levels, 3_000), 2_900, f2) == []  # odbiór nie rośnie
    (minute,) = sampler.sample(book_metrics(*levels, 61_000), 61_200)
    assert minute.last_received_at_ms == 2_900
    assert minute.flow == BookFlow(d(11), d(22), d(33), d(44))
    assert minute.flow_pairs == 2
    (nxt,) = sampler.flush(200_000)  # następna minuta bez par: bez przepływu, własny odbiór
    assert (nxt.last_received_at_ms, nxt.flow, nxt.flow_pairs) == (61_200, None, 0)
    # bez czasu odbioru (np. stare wywołania) pole zostaje puste
    plain = BookMinuteSampler("okx", "BTC-USDT")
    plain.sample(book_metrics(*levels, 1_000))
    (m,) = plain.flush(100_000)
    assert m.last_received_at_ms is None
