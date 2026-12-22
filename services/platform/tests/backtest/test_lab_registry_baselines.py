"""Rejestr prób (M48), reduce_only w silniku i strategie odniesienia (krok M2, G20b)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    Bar,
    Context,
    Event,
    MeanReversion,
    MinuteEngine,
    Order,
    RegistryError,
    SqrtParams,
    TrendBreakout,
    Trial,
    TrialRegistry,
    code_hash,
    run_trial,
)
from goatcash.bot_core.api import FeeRate, FeeTable, Instrument

D = Decimal
M = 60_000
T0 = 1_700_000_040_000 - 1_700_000_040_000 % M
BTC = Instrument("okx", "BTC-USDT", "perp")
FEES = FeeTable(
    [FeeRate("okx", "perp", D("0.0002"), D("0.0005"), "https://www.okx.com/fees", "2026-12-20")]
)
PARAMS = {BTC: SqrtParams(D(0), D(0), D(10**12))}


def trial(name: str = "a", family: str = "wybicie") -> Trial:
    return Trial(family, name, {"lookback": 240}, (0, 1), "c" * 64, "d" * 64)


# --- rejestr ---


def test_registry_appends_chain_and_counts(tmp_path: Path) -> None:
    reg = TrialRegistry(tmp_path / "trials.jsonl", clock=lambda: 1.0)
    assert reg.record(trial("a"), "ok", {"sharpe": 0.1}) == 1
    assert reg.record(trial("b"), "ok", {"sharpe": 0.3}) == 2
    assert reg.record(trial("c", "powrót"), "ok", {"sharpe": 1.0}) == 3
    assert reg.verify() == 3
    assert reg.n_trials("wybicie") == 2
    assert reg.sharpe_variance("wybicie") == pytest.approx(0.02)  # wariancja próbkowa 0,1 i 0,3
    assert reg.sharpe_variance("powrót") == 0.0


def test_registry_detects_removed_or_edited_entry(tmp_path: Path) -> None:
    path = tmp_path / "trials.jsonl"
    reg = TrialRegistry(path)
    for name in "abc":
        reg.record(trial(name), "ok", {"sharpe": 0.1})
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0], lines[2]]) + "\n")  # usunięty środkowy wpis
    with pytest.raises(RegistryError, match="zerwany"):
        reg.verify()
    edited = json.loads(lines[1])
    edited["metrics"]["sharpe"] = 9.9
    path.write_text("\n".join([lines[0], json.dumps(edited, sort_keys=True), lines[2]]) + "\n")
    with pytest.raises(RegistryError):
        reg.verify()


def test_run_trial_records_success_and_failure_before_result(tmp_path: Path) -> None:
    reg = TrialRegistry(tmp_path / "trials.jsonl")
    number, result = run_trial(reg, trial(), lambda: 42, lambda r: {"value": r})
    assert (number, result) == (1, 42)

    def broken() -> int:
        raise ZeroDivisionError("zepsute")

    with pytest.raises(ZeroDivisionError):
        run_trial(reg, trial("b"), broken, lambda r: {"value": r})
    statuses = [e["status"] for e in reg.entries()]
    assert statuses == ["ok", "error"]
    assert reg.n_trials("wybicie") == 2
    with pytest.raises(RegistryError, match="rodziny"):
        reg.record(trial("x", ""), "ok", {})


def test_code_hash_changes_with_content(tmp_path: Path) -> None:
    f = tmp_path / "a.py"
    f.write_text("x = 1\n")
    first = code_hash([f])
    f.write_text("x = 2\n")
    assert code_hash([f]) != first


# --- reduce_only ---


def bar(i: int, o: float, h: float, low: float, c: float) -> Bar:
    return Bar.archived(BTC, T0 + i * M, D(str(o)), D(str(h)), D(str(low)), D(str(c)), D(1))


class Plan:
    def __init__(self, plan: dict[int, list[Order]]) -> None:
        self.plan = plan

    def on_event(self, event: Event, ctx: Context) -> None:
        if isinstance(event, Bar):
            for order in self.plan.get((event.ts_ms - T0) // M, []):
                ctx.submit(order)


def test_reduce_only_never_opens_or_flips() -> None:
    bars = [bar(i, 100, 100, 100, 100) for i in range(3)] + [bar(3, 100, 100, 90, 95)]
    bars += [bar(4, 95, 95, 85, 90)]
    plan = {
        0: [
            Order(BTC, "sell", "stop", D(5), D(92), reduce_only=True),  # brak pozycji: czeka
            Order(BTC, "buy", "market", D(2)),
        ]
    }
    res = MinuteEngine(FEES, sqrt_params=PARAMS).run(bars, Plan(plan))
    # wejście 2 @ 100 w minucie 2; stop w minucie 3 przycięty do 2 (nie odwraca do −3)
    assert [(f.fill.side, f.fill.qty) for f in res.fills] == [("buy", D(2)), ("sell", D(2))]
    assert res.book.position(BTC).qty == 0


# --- strategie odniesienia ---


def test_trend_breakout_enters_with_bracket_and_hits_target() -> None:
    """Spokojna konsolidacja 100–101 przy rosnącej średniej, wybicie zamknięciem 103: wejście,
    stop pod dołkiem okna (99), cel 2 R; potem rajd do 120 trafia w cel."""
    bars = [bar(i, 100, 101, 99, 100 + i * 0.0001) for i in range(30)]
    bars += [bar(30, 101, 103.5, 100.5, 103)]
    bars += [bar(31 + i, 103, 103.2, 102.8, 103) for i in range(3)]
    bars += [bar(34, 103, 120, 103, 119)]
    strat = TrendBreakout(BTC, risk=D(100), lookback=10, trend=20, max_bars=50)
    res = MinuteEngine(FEES, sqrt_params=PARAMS).run(bars, strat)
    tags = [f.tag for f in res.fills]
    assert tags == ["wejście", "cel"]
    entry = res.fills[0].fill
    assert entry.qty == D(100) / D(4)  # ryzyko 100 / (103 − 99)
    (trip,) = res.book.trips
    assert trip.exit_price == D(111)  # 103 + 2 × 4
    assert trip.gross_pnl == pytest.approx(D(200), abs=D("0.5"))  # 2 R (wejście na otwarciu)


def test_trend_breakout_time_exit_and_spot_has_no_short() -> None:
    bars = [bar(i, 100, 101, 99, 100 + i * 0.0001) for i in range(30)]
    bars += [bar(30, 101, 103.5, 100.5, 103)]
    bars += [bar(31 + i, 103, 103.5, 102.5, 103) for i in range(10)]
    strat = TrendBreakout(BTC, risk=D(100), lookback=10, trend=20, max_bars=4)
    res = MinuteEngine(FEES, sqrt_params=PARAMS).run(bars, strat)
    assert [f.tag for f in res.fills] == ["wejście", "czas"]
    spot = Instrument("okx", "BTC-USDT", "spot")
    rate = FeeRate("okx", "spot", D("0.001"), D("0.002"), "https://www.okx.com/fees", "2026-12-20")
    fees = FeeTable([rate])

    def sbar(k: int, o: float, h: float, low: float, c: float) -> Bar:
        prices = (D(str(o)), D(str(h)), D(str(low)), D(str(c)))
        return Bar.archived(spot, T0 + k * M, *prices, D(1))

    down = [sbar(k, 100, 101, 99, 100 - k * 0.0001) for k in range(30)]
    down += [sbar(30, 99, 99.5, 96, 97)]
    down += [sbar(31 + k, 97, 97, 97, 97) for k in range(3)]
    res = MinuteEngine(fees, sqrt_params={spot: PARAMS[BTC]}).run(
        down, TrendBreakout(spot, risk=D(100), lookback=10, trend=20)
    )
    assert res.fills == []  # wybicie w dół na spocie: brak shortu


def test_trend_breakout_skips_short_when_target_below_zero() -> None:
    """Regresja lab-report 50969477445: wybicie w dół z okna 10–100 do 9 daje cel
    9 − 2 × 91 < 0. Bez wejścia i bez wyjątku; kolejne wybicie z ważnym celem gra normalnie."""
    bars = [bar(i, 50, 100, 10, 50 - i * 0.0001) for i in range(30)]
    bars += [bar(30, 12, 12, 9, 9)]
    bars += [bar(31 + i, 9, 9, 9, 9) for i in range(3)]
    strat = TrendBreakout(BTC, risk=D(100), lookback=10, trend=20, max_bars=50)
    res = MinuteEngine(FEES, sqrt_params=PARAMS).run(bars, strat)
    assert res.fills == []
    assert strat.state.opened_bar is None
    assert strat.state.oco == 0


@settings(max_examples=150, deadline=None)
@given(
    moves=st.lists(st.floats(-0.95, 3.0, allow_nan=False), min_size=40, max_size=160),
    wick=st.floats(0.0, 0.9, allow_nan=False),
)
def test_baselines_never_raise_on_any_positive_bars(moves: list[float], wick: float) -> None:
    """Dowolne dodatnie świece (krachy do −95%, rajdy ×4, długie knoty): strategie odniesienia
    nie przerywają przebiegu, a każde wypełnienie ma dodatnią cenę."""
    price, bars = 100.0, list[Bar]()
    for i, move in enumerate(moves):
        close = max(price * (1 + move), 1e-6)
        high = max(price, close) * (1 + wick)
        low = max(min(price, close) * (1 - wick), 1e-7)
        bars.append(bar(i, round(price, 8), round(high, 8), round(low, 8), round(close, 8)))
        price = close
    for strat in (
        TrendBreakout(BTC, risk=D(100), lookback=5, trend=10, max_bars=20),
        MeanReversion(BTC, risk=D(100), lookback=10, entry_z=1.0, stop_z=1.0, max_bars=20),
    ):
        res = MinuteEngine(FEES, sqrt_params=PARAMS).run(bars, strat)
        assert all(f.fill.price > 0 for f in res.fills)


def test_mean_reversion_buys_spike_down_and_exits_at_mean() -> None:
    calm = [bar(i, 100, 100.5, 99.5, 100 + (0.2 if i % 2 else -0.2)) for i in range(40)]
    spike = [bar(40, 100, 100, 96, 96.5)]
    back = [bar(41 + i, 97, 97.5, 96.8, 97) for i in range(2)]
    back += [bar(43, 97, 101, 97, 100.5)]
    strat = MeanReversion(BTC, risk=D(50), lookback=30, entry_z=2.5, stop_z=1.5)
    res = MinuteEngine(FEES, sqrt_params=PARAMS).run([*calm, *spike, *back], strat)
    assert [f.tag for f in res.fills] == ["wejście", "cel"]
    (trip,) = res.book.trips
    assert trip.direction == "long"
    assert trip.gross_pnl > 0


@settings(max_examples=200, deadline=None)
@given(
    values=st.lists(st.integers(1, 10_000), min_size=1, max_size=300),
    size=st.integers(1, 50),
)
def test_incremental_windows_equal_naive(values: list[int], size: int) -> None:
    from goatcash.backtest._impl.baselines import Extreme, RollingWindow  # noqa: PLC0415

    hi, lo = Extreme(size, largest=True), Extreme(size, largest=False)
    win = RollingWindow(size)
    for i, v in enumerate(values):
        dv = D(v) / 100
        hi.push(dv)
        lo.push(dv)
        win.push(dv)
        tail = [D(x) / 100 for x in values[max(0, i + 1 - size) : i + 1]]
        assert hi.value == max(tail)
        assert lo.value == min(tail)
        assert win.total == sum(tail, D(0))
        mean, sd = win.mean_std()
        f = [float(x) for x in tail]
        m = sum(f) / len(f)
        assert mean == pytest.approx(m, rel=1e-12)
        want = (sum((x - m) ** 2 for x in f) / len(f)) ** 0.5
        assert sd == pytest.approx(want, rel=1e-6, abs=1e-9 * m)
