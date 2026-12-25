"""Etykiety potrójnej bariery w R i skanery (krok M3, bramka G20c: etykieta = niezależne
przeliczenie świeca po świecy, 100% zgodnych; brak zaglądania w przyszłość; epizody)."""

from __future__ import annotations

import math
import random
from decimal import Decimal
from typing import Literal

import numpy as np
import polars as pl
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import Bar, Context, Event, MinuteEngine, Order, SqrtParams
from goatcash.bot_core.api import FeeRate, FeeTable, Instrument
from goatcash.brain.api import (
    HOURLY,
    KNOWN_AFTER_MS,
    Candidate,
    Costs,
    FundingRates,
    MinuteBars,
    RLabel,
    ScanParams,
    episodes,
    label_episodes,
    label_r,
    resample,
    scan,
    scan_all,
)

M = 60_000
Side = Literal["long", "short"]
T0 = 1_704_067_200_000
NO_COST = Costs(0.0, 0.0, 0.0)


def bars_of(rows: list[tuple[float, float, float, float]]) -> MinuteBars:
    a = np.array(rows, dtype=float)
    ts = np.array([T0 + i * M for i in range(len(rows))], dtype=np.int64)
    return MinuteBars(ts, a[:, 0], a[:, 1], a[:, 2], a[:, 3])


def cand(side: Side = "long", stop: float = 95.0, target_r: float = 2.0, n: int = 5) -> Candidate:
    # decyzja po poznaniu minuty 0 (T0 + 65 s) → wejście na otwarciu minuty 2
    return Candidate("t", side, T0 + KNOWN_AFTER_MS, 100.0, stop, target_r, n)


FLAT = (100.0, 100.0, 100.0, 100.0)


def funding_at(*items: tuple[int, float]) -> FundingRates:
    return FundingRates(
        np.array([T0 + m * M for m, _ in items], dtype=np.int64),
        np.array([r for _, r in items], dtype=np.float64),
    )


def test_funding_in_label_long_pays_short_receives() -> None:
    """M57, policzone ręcznie. Wejście na otwarciu minuty 2, wyjście czasem po minucie 6.
    Rozliczenia: minuta 2 (chwila wejścia, poza pozycją), 3 (stawka 0,001, otwarcie 102),
    6 (−0,0005, otwarcie 104), 7 (po wyjściu, poza). Ryzyko 5 na jednostkę."""
    rows = [FLAT, FLAT, FLAT, (102, 102, 102, 102), FLAT, FLAT, (104, 104, 104, 104)]
    rows += [FLAT] * 3
    rates = funding_at((2, 0.01), (3, 0.001), (6, -0.0005), (7, 0.01))
    long = label_r(bars_of(rows), cand(n=5), NO_COST, funding=rates)
    assert long.reason == "time"
    expected = (-0.001 * 102 + 0.0005 * 104) / 5
    assert long.funding_r == pytest.approx(expected, abs=1e-12)
    assert long.r_net == pytest.approx(long.r_gross + expected, abs=1e-12)
    short = label_r(bars_of(rows), cand("short", stop=105.0, n=5), NO_COST, funding=rates)
    assert short.funding_r == pytest.approx(-expected, abs=1e-12)
    assert label_r(bars_of(rows), cand(n=5), NO_COST).funding_r == 0.0


def test_funding_counts_settlement_at_exit_minute_start() -> None:
    """Stop dotknięty w minucie 4: rozliczenie na jej początku jeszcze obciąża pozycję."""
    rows = [FLAT, FLAT, FLAT, FLAT, (100, 100, 94, 95)] + [FLAT] * 3
    lab = label_r(bars_of(rows), cand(n=5), NO_COST, funding=funding_at((4, 0.002), (5, 0.5)))
    assert (lab.reason, lab.exit_ms) == ("stop", T0 + 4 * M)
    assert lab.funding_r == pytest.approx(-0.002 * 100 / 5, abs=1e-12)


def test_funding_rates_reject_unsorted() -> None:
    with pytest.raises(ValueError, match="nieposortowane"):
        FundingRates(np.array([2, 1], dtype=np.int64), np.array([0.0, 0.0]))


def test_l01_target_hit_needs_trade_through() -> None:
    rows = [FLAT, FLAT, (100, 101, 99, 100), (100, 110, 100, 108), (108, 110.01, 107, 109)]
    rows += [FLAT] * 3
    lab = label_r(bars_of(rows), cand(), NO_COST)  # cel 100 + 2 × 5 = 110
    assert (lab.reason, lab.exit, lab.r_gross) == ("target", 110.0, 2.0)
    assert lab.entry_ms == T0 + 2 * M
    assert lab.exit_ms == T0 + 4 * M  # w minucie 3 high = 110 (dotknięcie) to za mało
    assert lab.known_ms == T0 + 4 * M + KNOWN_AFTER_MS


def test_l02_stop_touch_and_gap() -> None:
    touch = [FLAT, FLAT, FLAT, (99, 99, 95, 96)] + [FLAT] * 4
    lab = label_r(bars_of(touch), cand(), NO_COST)
    assert (lab.reason, lab.exit, lab.r_gross) == ("stop", 95.0, -1.0)
    gap = [FLAT, FLAT, FLAT, (92, 93, 90, 91)] + [FLAT] * 4
    lab = label_r(bars_of(gap), cand(), NO_COST)
    assert (lab.reason, lab.exit) == ("stop", 92.0)
    assert lab.r_gross == pytest.approx(-1.6)


def test_l03_both_barriers_in_one_minute_is_stop() -> None:
    rows = [FLAT, FLAT, FLAT, (100, 111, 94, 105)] + [FLAT] * 4
    assert label_r(bars_of(rows), cand(), NO_COST).reason == "stop"


def test_scaled_exit_by_hand() -> None:
    """BA-18: 1 R = 5, pierwszy cel 105, potem stop 5 pod zamknięciem minuty.
    Połowa daje 1 R, druga wychodzi po 101 (0,2 R), razem 0,6 R. Funding: pełna, potem pół."""
    rows = [FLAT, FLAT, FLAT, (101, 105.5, 100, 104), (104, 107, 103, 106), (105, 105, 101, 102)]
    rows += [FLAT] * 3
    rates = funding_at((3, 0.001), (5, 0.001))
    lab = label_r(bars_of(rows), cand(), NO_COST, funding=rates, exits="scaled")
    assert (lab.reason, lab.exit, lab.exit_ms) == ("stop", 101.0, T0 + 5 * M)
    assert lab.r_gross == pytest.approx(0.6)
    assert lab.funding_r == pytest.approx(-(0.101 + 0.105 / 2) / 5)
    fees = Costs(taker=0.001, maker=0.0001, slippage=0.002)
    paid = label_r(bars_of(rows), cand(), fees, exits="scaled")
    assert paid.cost_r == pytest.approx((100 * 0.003 + (105 * 0.0001 + 101 * 0.003) / 2) / 5)


def test_scaled_exit_without_the_first_target_equals_the_single_one() -> None:
    compared = 0
    for seed in range(200):
        bars = bars_of(random_rows(seed))
        single = label_r(bars, cand(n=20), NO_COST)
        scaled = label_r(bars, cand(n=20), NO_COST, exits="scaled")
        end = int(np.searchsorted(bars.ts, single.exit_ms)) + 1
        start = int(np.searchsorted(bars.ts, single.entry_ms))
        half_way = 2 * single.entry - 95  # cel 2 R, więc połowa drogi to 1 R
        if single.reason in {"stop", "time"} and bars.high[start:end].max() <= half_way:
            assert scaled == single
            compared += 1
    assert compared > 50


def test_l04_time_limit_exits_at_last_close() -> None:
    rows = [FLAT, FLAT, (100, 101, 99, 100), (100, 102, 99, 101), (101, 103, 100, 102.5)]
    rows += [FLAT] * 3
    lab = label_r(bars_of(rows), cand(n=3), NO_COST)
    assert (lab.reason, lab.exit, lab.exit_ms) == ("time", 102.5, T0 + 4 * M)
    assert lab.r_gross == pytest.approx(0.5)


def test_l05_short_side() -> None:
    rows = [FLAT, FLAT, (100, 100.5, 99, 99), (99, 99, 89.99, 90)] + [FLAT] * 4
    lab = label_r(bars_of(rows), cand("short", stop=105.0), NO_COST)  # cel 100 − 2 × 5 = 90
    assert (lab.reason, lab.exit, lab.r_gross) == ("target", 90.0, 2.0)
    gap = [FLAT, FLAT, FLAT, (107, 108, 106, 107)] + [FLAT] * 4
    lab = label_r(bars_of(gap), cand("short", stop=105.0), NO_COST)
    assert (lab.reason, lab.exit) == ("stop", 107.0)


def test_l06_invalid_and_unknown() -> None:
    rows = [FLAT, FLAT, (94, 95, 93, 94)] + [FLAT] * 5  # wejście 94 już pod stopem 95
    assert label_r(bars_of(rows), cand(), NO_COST).reason == "invalid"
    short = [FLAT, FLAT, FLAT]
    assert label_r(bars_of(short), cand(n=5), NO_COST).reason == "unknown"


def test_l07_costs_in_r() -> None:
    rows = [FLAT, FLAT, FLAT, (100, 111, 100, 110)] + [FLAT] * 4
    costs = Costs(taker=0.0005, maker=0.0002, slippage=0.0003)
    lab = label_r(bars_of(rows), cand(), costs)
    # wejście 100 × (0,05% + 0,03%) = 0,08; wyjście celem 110 × 0,02% = 0,022; ryzyko 5
    assert lab.cost_r == pytest.approx((0.08 + 0.022) / 5)
    assert lab.r_net == pytest.approx(2 - 0.0204)


Row = tuple[float, float, float, float]
ZERO_FEES = FeeTable(
    [FeeRate("okx", "perp", Decimal(0), Decimal(0), "https://www.okx.com/fees", "2026-12-20")]
)
INST = Instrument("okx", "X-USDT", "perp")


def random_rows(seed: int, n: int = 60) -> list[Row]:
    rng = random.Random(seed)
    price = 100.0
    rows: list[Row] = []
    for _ in range(n):
        o = price
        c = round(o * math.exp(rng.gauss(0, 0.01)), 2)
        h = round(max(o, c) * (1 + abs(rng.gauss(0, 0.004))), 2)
        low = round(min(o, c) * (1 - abs(rng.gauss(0, 0.004))), 2)
        if rng.random() < 0.05:  # luka
            o = round(o * (1 + rng.choice([-1, 1]) * 0.03), 2)
            h, low = max(h, o), min(low, o)
        rows.append((o, h, low, c))
        price = c
    return rows


def test_l08_touch_exactly_at_target_is_not_a_fill_despite_float_error() -> None:
    """Regresja (Hypothesis, zarodek 5137): short od 101,06, stop 103,08, cel 2 R = 97,02;
    we float 97,02000000000001, więc dołek 97,02 dawał fałszywe wypełnienie celu."""
    flat = (101.06, 101.06, 101.06, 101.06)
    rows = [flat, flat, flat, (100.0, 100.5, 97.02, 98.0)] + [flat] * 3
    c = Candidate("t", "short", T0 + KNOWN_AFTER_MS, 101.06, 103.08, 2.0, 4)
    assert label_r(bars_of(rows), c, NO_COST).reason == "time"
    rows[3] = (100.0, 100.5, 97.01, 98.0)
    assert label_r(bars_of(rows), c, NO_COST).reason == "target"


class EngineBracket:
    """Ta sama transakcja w silniku M2: market, stop i limit (OCO) w chwili decyzji."""

    def __init__(self, long: bool, stop: Decimal, target: Decimal) -> None:
        self.long, self.stop, self.target, self.sent = long, stop, target, False

    def on_event(self, event: Event, ctx: Context) -> None:
        if self.sent or not isinstance(event, Bar):
            return
        self.sent = True
        one = Decimal(1)
        ctx.submit(Order(INST, "buy" if self.long else "sell", "market", one))
        side = "sell" if self.long else "buy"
        ctx.submit(Order(INST, side, "stop", one, self.stop, oco="b", reduce_only=True))
        ctx.submit(Order(INST, side, "limit", one, self.target, oco="b", reduce_only=True))


def dec(x: float) -> Decimal:
    return Decimal(repr(x))


@settings(max_examples=150, deadline=None)
@given(
    seed=st.integers(0, 100_000),
    long=st.booleans(),
    target_r=st.sampled_from([1.0, 1.5, 2.0]),
)
def test_label_equals_independent_candle_by_candle_engine(
    seed: int, long: bool, target_r: float
) -> None:
    """Niezależnie: silnik M2 (Decimal, zlecenia stop i limit) na tych samych świecach daje
    ten sam wynik w R dla wyjść stopem i celem (koszty zerowe)."""
    rows = random_rows(seed)
    bars = bars_of(rows)
    entry = rows[2][0]
    dist = round(entry * 0.02, 2)
    stop = entry - dist if long else entry + dist
    side: Side = "long" if long else "short"
    c = Candidate("t", side, T0 + KNOWN_AFTER_MS, rows[0][3], stop, target_r, 40)
    lab = label_r(bars, c, NO_COST)
    if lab.reason not in {"stop", "target"}:
        return
    # cel z tej samej definicji co etykieta: wejście ± R × |wejście − stop kandydata|
    target = dec(entry) + dec(target_r) * (dec(entry) - dec(stop))
    events = [
        Bar.archived(INST, int(bars.ts[i]), dec(o), dec(h), dec(lo), dec(cl), Decimal(1))
        for i, (o, h, lo, cl) in enumerate(rows)
    ]
    params = {INST: SqrtParams(Decimal(0), Decimal(0), Decimal(10**12))}
    res = MinuteEngine(ZERO_FEES, sqrt_params=params).run(
        events, EngineBracket(long, dec(stop), target)
    )
    (trip,) = res.book.trips
    assert trip.closed_ms == lab.exit_ms
    assert float(trip.gross_pnl) / dist == pytest.approx(lab.r_gross, abs=1e-9)


def candles(n: int, seed: int, shock_at: int | None = None, shock: float = 0.0) -> pl.DataFrame:
    rng = random.Random(seed)
    price = 100.0
    rows: list[tuple[float, ...]] = []
    for i in range(n):
        o = price
        drift = shock if shock_at is not None and i == shock_at else 0.0
        c = o * math.exp(rng.gauss(0, 0.0008) + drift)
        ts = T0 + i * M
        rows.append((ts, o, max(o, c) * 1.0003, min(o, c) * 0.9997, c, ts + KNOWN_AFTER_MS))
        price = c
    schema = ["ts_ms", "open", "high", "low", "close", "known_at_ms"]
    return pl.DataFrame(rows, schema=schema, orient="row").with_columns(
        pl.col("ts_ms").cast(pl.Int64), pl.col("known_at_ms").cast(pl.Int64)
    )


SHOCK_KNOWN = T0 + 1_800 * M + KNOWN_AFTER_MS


def test_scanners_find_breakout_and_reversion_and_no_look_ahead() -> None:
    up = candles(2_000, 1, shock_at=1_800, shock=0.03)
    found = scan(up, perp=True)
    fams = {(c.family, c.side) for c in found if c.decided_ms == SHOCK_KNOWN}
    assert ("breakout", "long") in fams
    down = candles(2_000, 2, shock_at=1_800, shock=-0.03)
    fams = {
        (c.family, c.side)
        for c in scan(down, perp=True)
        if c.decided_ms == T0 + 1_800 * M + KNOWN_AFTER_MS
    }
    assert ("mean_reversion", "long") in fams
    assert ("breakout", "short") in fams
    spot = {(c.family, c.side) for c in scan(down, perp=False)}
    assert all(side == "long" for _, side in spot)
    # prefiks: kandydaci do minuty k są ci sami bez względu na przyszłość
    k = 1_500
    head = scan(up.head(k), perp=True)
    full = [c for c in scan(up, perp=True) if c.decided_ms <= T0 + (k - 1) * M + KNOWN_AFTER_MS]
    assert head == full
    for c in found:
        risk = c.reference - c.stop if c.side == "long" else c.stop - c.reference
        assert risk > 0
        assert c.target_r > 0


def test_carry_uses_last_known_funding() -> None:
    df = candles(400, 3)
    funding = pl.DataFrame({"ts_ms": [T0 + 100 * M, T0 + 300 * M], "value": [0.001, 0.0001]})
    # logika rodziny bez progu kosztu (syntetyczne świece mają mały ATR); próg: test niżej
    free = ScanParams(max_cost_r=math.inf)
    found = [c for c in scan(df, perp=True, funding=funding, params=free) if c.family == "carry"]
    assert found
    assert all(c.side == "short" for c in found)
    assert min(c.decided_ms for c in found) >= T0 + 100 * M
    assert max(c.decided_ms for c in found) < T0 + 300 * M + M  # po zmianie stawki koniec
    assert not [
        c for c in scan(df, perp=False, funding=funding, params=free) if c.family == "carry"
    ]


def test_carry_stop_scales_with_holding_horizon() -> None:
    """M58: stop carry = sigma × ATR(60) × √(limit w minutach); ATR liczony tu niezależnie
    (średnia prawdziwego zakresu z 60 minut ≤ minuta decyzji)."""
    df = candles(400, 4)
    funding = pl.DataFrame({"ts_ms": [T0], "value": [-0.001]})
    p = ScanParams(carry_stop_sigma=0.7, carry_minutes=300)
    found = [c for c in scan_all(df, perp=True, funding=funding, params=p) if c.family == "carry"]
    assert found
    rows = df.sort("ts_ms").rows(named=True)
    for c in found:
        i = next(k for k, r in enumerate(rows) if r["known_at_ms"] == c.decided_ms)
        trs: list[float] = []
        for k in range(i - 59, i + 1):
            r = rows[k]
            tr = float(r["high"] - r["low"])
            if k > 0:  # pierwsza minuta bez poprzedniego zamknięcia: sam zakres świecy
                prev = float(rows[k - 1]["close"])
                tr = max(tr, abs(r["high"] - prev), abs(r["low"] - prev))
            trs.append(tr)
        atr = sum(trs) / 60
        assert c.side == "long"  # ujemna stawka: long zbiera funding
        assert c.reference - c.stop == pytest.approx(0.7 * atr * math.sqrt(300), rel=1e-9)


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 10_000), max_cost_r=st.sampled_from([0.1, 0.25, 0.5, 1.0]))
def test_scan_drops_candidates_whose_cost_exceeds_limit(seed: int, max_cost_r: float) -> None:
    """M57: każdy kandydat spełnia koszt ≤ max_cost_r × ryzyko (ceny z chwili decyzji),
    a odrzuceni to dokładnie ci, którzy limitu nie spełniają (reszta bez zmian)."""
    df = candles(1600, seed, shock_at=1500, shock=0.02)
    funding = pl.DataFrame({"ts_ms": [T0 + 100 * M], "value": [0.001]})
    free = ScanParams(max_cost_r=math.inf)
    capped = ScanParams(max_cost_r=max_cost_r)
    everything = scan(df, perp=True, funding=funding, params=free)
    kept = scan(df, perp=True, funding=funding, params=capped)
    expected = [
        c
        for c in everything
        if capped.round_trip_cost * c.reference <= max_cost_r * abs(c.reference - c.stop)
    ]
    assert kept == expected
    if max_cost_r <= 0.25:  # wąskie stopy z ATR minutowego naprawdę odpadają
        assert len(kept) < len(everything)


def test_episodes_one_per_family_until_settled() -> None:
    def lab(known: int, reason: str = "stop") -> RLabel:
        return RLabel(reason, 0, 1.0, 0, 1.0, 1.0, -1.0, 0.0, known)  # type: ignore[arg-type]

    cs = [
        Candidate("a", "long", 10, 1, 0.5, 2, 5),
        Candidate("a", "long", 20, 1, 0.5, 2, 5),  # przed rozliczeniem pierwszego
        Candidate("b", "long", 20, 1, 0.5, 2, 5),  # inna rodzina: osobny epizod
        Candidate("a", "long", 40, 1, 0.5, 2, 5),
        Candidate("a", "long", 50, 1, 0.5, 2, 5),
    ]
    labs = [lab(30), lab(35), lab(60), lab(45, "invalid"), lab(70)]
    kept = episodes(cs, labs)
    assert [(c.family, c.decided_ms) for c, _ in kept] == [("a", 10), ("b", 20), ("a", 50)]


def test_label_episodes_equals_episodes_of_all_labels() -> None:
    df = candles(3_000, 5, shock_at=2_000, shock=0.02)
    bars = MinuteBars(
        df["ts_ms"].to_numpy().astype(np.int64),
        df["open"].to_numpy(),
        df["high"].to_numpy(),
        df["low"].to_numpy(),
        df["close"].to_numpy(),
    )
    cands = scan(df, perp=True)
    assert len(cands) > 50
    full = episodes(cands, [label_r(bars, c) for c in cands])
    assert label_episodes(bars, cands) == full


H = 60 * M
SMALL_HOURLY = ScanParams(bar_minutes=60, lookback=24, trend=48, carry_atr=12, max_cost_r=math.inf)


@settings(max_examples=20, deadline=None)
@given(seed=st.integers(0, 10_000), drop=st.floats(0.0, 0.3))
def test_resample_matches_independent_hourly_aggregation(seed: int, drop: float) -> None:
    """M60: świeca 1 h = pierwsze otwarcie, max, min, ostatnie zamknięcie minut godziny;
    znana po swojej ostatniej minucie (koniec godziny + opóźnienie), także gdy brakuje minut
    na końcu godziny (losowo usunięte minuty)."""
    rng = random.Random(seed)
    df = candles(600, seed)
    keep = [rng.random() >= drop for _ in range(df.height)]
    df = df.filter(pl.Series(keep))
    got = resample(df, 60).rows(named=True)
    groups: dict[int, list[dict[str, float]]] = {}
    for r in df.sort("ts_ms").rows(named=True):
        groups.setdefault(int(r["ts_ms"]) // H * H, []).append(r)
    assert [int(g["ts_ms"]) for g in got] == sorted(groups)
    for g in got:
        rows = groups[int(g["ts_ms"])]
        assert g["open"] == rows[0]["open"]
        assert g["close"] == rows[-1]["close"]
        assert g["high"] == max(r["high"] for r in rows)
        assert g["low"] == min(r["low"] for r in rows)
        assert g["known_at_ms"] == int(g["ts_ms"]) + 59 * M + KNOWN_AFTER_MS
    assert resample(df, 1).equals(df.sort("ts_ms"))


def test_hourly_scan_decides_after_bar_end_and_never_looks_ahead() -> None:
    df = candles(240 * 60, 7, shock_at=200 * 60 + 30, shock=0.03)
    funding = pl.DataFrame({"ts_ms": [T0], "value": [0.001]})
    found = scan_all(df, perp=True, funding=funding, params=SMALL_HOURLY)
    assert {c.family for c in found} >= {"breakout", "mean_reversion", "carry"}
    for c in found:
        assert (c.decided_ms - T0 - KNOWN_AFTER_MS) % H == 59 * M  # po ostatniej minucie
        minutes = {
            "breakout": SMALL_HOURLY.breakout_minutes,
            "mean_reversion": SMALL_HOURLY.reversion_minutes,
            "squeeze": SMALL_HOURLY.squeeze_minutes,
            "carry": SMALL_HOURLY.carry_minutes,
        }[c.family]
        assert c.max_minutes == minutes  # limit w minutach (etykieta na świecach 1 min)
    # wstrząs w 31. minucie godziny 200: decyzja dopiero po końcu tej godziny
    shock_bar = [c for c in found if c.family == "breakout" and c.side == "long"]
    assert min(c.decided_ms for c in shock_bar if c.decided_ms > T0 + 200 * H) == (
        T0 + 200 * H + 59 * M + KNOWN_AFTER_MS
    )
    k = 150 * 60  # prefiks pełnych godzin: ci sami kandydaci bez względu na przyszłość
    head = scan_all(df.head(k), perp=True, funding=funding, params=SMALL_HOURLY)
    cut = T0 + (k - 1) * M + KNOWN_AFTER_MS
    assert head == [c for c in found if c.decided_ms <= cut]


def test_hourly_carry_stop_uses_hourly_atr_over_holding_hours() -> None:
    """Stop carry na świecach 1 h = sigma × ATR(12 h) × √(limit w godzinach); ATR z godzin
    złożonych tu niezależnie."""
    df = candles(100 * 60, 8)
    funding = pl.DataFrame({"ts_ms": [T0], "value": [-0.001]})
    p = ScanParams(
        bar_minutes=60, carry_atr=12, carry_stop_sigma=0.7, carry_minutes=600, max_cost_r=0.0
    )
    found = [c for c in scan_all(df, perp=True, funding=funding, params=p) if c.family == "carry"]
    assert found
    rows = df.sort("ts_ms").rows(named=True)
    bars: list[tuple[float, float, float]] = []  # high, low, close godzin
    for h in range(100):
        chunk = rows[h * 60 : (h + 1) * 60]
        bars.append(
            (max(r["high"] for r in chunk), min(r["low"] for r in chunk), chunk[-1]["close"])
        )
    for c in found:
        i = (c.decided_ms - KNOWN_AFTER_MS - 59 * M - T0) // H
        trs: list[float] = []
        for k in range(i - 11, i + 1):
            hi, lo, _ = bars[k]
            tr = hi - lo
            if k > 0:
                prev = bars[k - 1][2]
                tr = max(tr, abs(hi - prev), abs(lo - prev))
            trs.append(tr)
        atr = sum(trs) / 12
        assert c.reference - c.stop == pytest.approx(0.7 * atr * math.sqrt(10), rel=1e-9)
        assert c.reference == bars[i][2]


def test_hourly_params_hold_hours_to_days() -> None:
    assert HOURLY.bar_minutes == 60
    assert HOURLY.breakout_minutes == HOURLY.squeeze_minutes == 72 * 60
    assert HOURLY.reversion_minutes == HOURLY.lookback * 60
    assert HOURLY.carry_minutes == 24 * 60


def _independent_limit_label(
    rows: list[Row], c: Candidate, fill: int, costs: Costs, start: int = 2
) -> tuple[str, int, int, Decimal, Decimal] | tuple[str, int]:
    """M61 przeliczone niezależnie (Decimal, minuta po minucie): limit po cenie odniesienia,
    przejście ściśle przez limit w oknie `fill` minut, w minucie wypełnienia tylko stop,
    potem luka, dotknięcie stopu i przejście przez cel; koszt maker na wejściu."""
    lim, stp = dec(c.reference), dec(c.stop)
    long = c.side == "long"
    f = next(
        (
            i
            for i in range(start, min(start + fill, len(rows)))
            if (dec(rows[i][2]) < lim if long else dec(rows[i][1]) > lim)
        ),
        None,
    )
    if f is None:
        return ("unfilled", start + fill - 1)
    risk = lim - stp if long else stp - lim
    tgt = lim + dec(c.target_r) * risk if long else lim - dec(c.target_r) * risk
    last = f + c.max_minutes - 1
    if last >= len(rows):
        return ("unknown", last)  # limit czasu poza danymi
    reason, ex_i, ex = "time", last, dec(rows[last][3])
    for i in range(f, last + 1):
        o, h, lo = (dec(v) for v in rows[i][:3])
        hit_stop = lo <= stp if long else h >= stp
        if i == f:
            if hit_stop:
                reason, ex_i, ex = "stop", i, stp
                break
            continue
        if (o <= stp) if long else (o >= stp):
            reason, ex_i, ex = "stop", i, o
            break
        if hit_stop:
            reason, ex_i, ex = "stop", i, stp
            break
        if (h > tgt) if long else (lo < tgt):
            reason, ex_i, ex = "target", i, tgt
            break
    move = ex - lim if long else lim - ex
    fee_out = dec(costs.maker) if reason == "target" else dec(costs.taker) + dec(costs.slippage)
    cost = lim * dec(costs.maker) + ex * fee_out
    return (reason, f, ex_i, move / risk, cost / risk)


@settings(max_examples=200, deadline=None)
@example(seed=169, long=False, target_r=1.0, offset=-0.01, fill=30)  # wypełnienie w 31. minucie
@given(
    seed=st.integers(0, 100_000),
    long=st.booleans(),
    target_r=st.sampled_from([1.0, 1.5, 2.0]),
    offset=st.sampled_from([-0.01, -0.003, 0.0, 0.003]),
    fill=st.sampled_from([1, 5, 30]),
)
def test_limit_entry_label_equals_independent_recalculation(
    seed: int, long: bool, target_r: float, offset: float, fill: int
) -> None:
    """M61: etykieta z wejściem z limitem = niezależne przeliczenie świeca po świecy."""
    rows = random_rows(seed)
    ref = round(rows[1][3] * (1 + (offset if long else -offset)), 2)
    dist = round(ref * 0.02, 2)
    stop = ref - dist if long else ref + dist
    side: Side = "long" if long else "short"
    c = Candidate("t", side, T0 + KNOWN_AFTER_MS, ref, stop, target_r, 30)
    costs = Costs()
    lab = label_r(bars_of(rows), c, costs, entry_mode="limit", fill_minutes=fill)
    want = _independent_limit_label(rows, c, fill, costs)
    if want[0] == "unfilled":
        assert lab.reason == "unfilled"
        assert lab.known_ms == T0 + want[1] * M + KNOWN_AFTER_MS
        return
    if want[0] == "unknown":
        assert lab.reason == "unknown"
        return
    reason, f, ex_i, r_gross, cost_r = want  # type: ignore[misc]
    assert (lab.reason, lab.entry_ms, lab.exit_ms) == (reason, T0 + f * M, T0 + ex_i * M)
    assert lab.entry == ref
    assert lab.r_gross == pytest.approx(float(r_gross), abs=1e-9)
    assert lab.cost_r == pytest.approx(float(cost_r), rel=1e-9)


def test_limit_entry_needs_trade_through_and_stops_in_fill_minute() -> None:
    c = Candidate("t", "long", T0 + KNOWN_AFTER_MS, 100.0, 98.0, 2.0, 5)
    touch = [FLAT, FLAT, (100.5, 101.0, 100.0, 100.5), (100.5, 101.0, 100.0, 100.5)] + [FLAT] * 6
    lab = label_r(bars_of(touch), c, NO_COST, entry_mode="limit", fill_minutes=2)
    assert lab.reason == "unfilled"  # dotknięcie limitu to nie wypełnienie
    assert lab.known_ms == T0 + 3 * M + KNOWN_AFTER_MS
    short = label_r(bars_of(touch[:3]), c, NO_COST, entry_mode="limit", fill_minutes=2)
    assert short.reason == "unknown"  # okno zlecenia poza danymi
    # minuta wypełnienia z dołkiem pod stopem i szczytem nad celem: stop (cel dopiero dalej)
    both = [FLAT, FLAT, (100.5, 105.0, 97.0, 99.0)] + [FLAT] * 6
    lab = label_r(bars_of(both), c, NO_COST, entry_mode="limit")
    assert (lab.reason, lab.entry, lab.exit, lab.r_gross) == ("stop", 100.0, 98.0, -1.0)
    # wypełnienie, cel w następnej minucie, koszt wejścia maker bez poślizgu
    win = [FLAT, FLAT, (100.5, 100.6, 99.9, 100.2), (100.2, 104.5, 100.1, 104.0)] + [FLAT] * 6
    costs = Costs(taker=0.001, maker=0.0002, slippage=0.0005)
    lab = label_r(bars_of(win), c, costs, entry_mode="limit")
    assert lab.reason == "target"
    assert lab.cost_r == pytest.approx((100.0 * 0.0002 + 104.0 * 0.0002) / 2.0, rel=1e-12)


def test_label_episodes_with_limit_entry_equals_episodes_of_all_labels() -> None:
    """Niewypełniony limit nie jest epizodem, ale blokuje rodzinę do końca okna zlecenia;
    `label_episodes` daje to samo co `episodes` na etykietach wszystkich kandydatów."""
    df = candles(3_000, 9, shock_at=2_000, shock=0.02)
    bars = MinuteBars(
        df["ts_ms"].to_numpy().astype(np.int64),
        df["open"].to_numpy(),
        df["high"].to_numpy(),
        df["low"].to_numpy(),
        df["close"].to_numpy(),
    )
    cands = scan(df, perp=True, params=ScanParams(max_cost_r=math.inf))
    labels = [label_r(bars, c, entry_mode="limit", fill_minutes=10) for c in cands]
    assert any(lab.reason == "unfilled" for lab in labels)
    full = episodes(cands, labels)
    assert label_episodes(bars, cands, entry_mode="limit", fill_minutes=10) == full
    assert all(lab.reason != "unfilled" for _, lab in full)
