"""G11: pełny DSL (E11-1, E11-10, E11-12; rozmowa 06) = niezależne przeliczenie.

Kryterium (testy.md, sekcja 3, G11; tabela „Testy” karty E11): 5 strategii referencyjnych
(kup i trzymaj, przecięcie EMA, RSI, stały SL/TP, rebalans) zgodne z przeliczeniem: identyczne
transakcje, kapitał końcowy różnica < 0,01%. Kup i trzymaj i EMA (także ze stałym SL/TP) są
w `test_bt_reference.py` (G11p); tu RSI, stały SL/TP na kup i trzymaj, rebalans, pozycje
krótkie, trailing stop, limit czasu, wielkość pozycji i limity, z wzorcem
`bt_reference_dsl.reference_dsl` (TA-Lib, bisekcja) i przykładami policzonymi ręcznie.
"""

from __future__ import annotations

import math

import pytest
from bt_helpers import PAIR, T0, H, random_bars, source
from bt_reference_dsl import (
    DslTrade,
    ema_signals,
    reference_dsl,
    rsi_signals,
    to_target,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    BuyAndHold,
    Costs,
    EmaCross,
    Exits,
    FixedFraction,
    FixedRisk,
    Limits,
    Rebalance,
    Rsi,
    RsiValue,
    StrategyConfig,
    Trade,
    VolatilityTarget,
    check_plan,
    realized_volatility,
    run_backtest,
    strategy_history_bars,
)
from goatcash.features.api import RefBar

TOL = 1e-4  # 0,01% kapitału końcowego (kryterium G11)
N = 3000
START = T0 + 400 * H
END = T0 + N * H


def _same(got: tuple[Trade, ...], want: list[DslTrade]) -> None:
    assert [(g.entry_bar_ms, g.exit_bar_ms, g.exit_reason, g.side) for g in got] == [
        (w.entry_bar_ms, w.exit_bar_ms, w.reason, w.side) for w in want
    ]
    for g, w in zip(got, want, strict=True):
        assert g.pnl == pytest.approx(w.pnl, rel=1e-8, abs=1e-6)


def _same_capital(got: float, want: float) -> None:
    """Kapitał końcowy: różnica < 0,01% (po likwidacji kapitał 0: różnica < 1e-6)."""
    assert abs(got - want) <= max(TOL * abs(want), 1e-6)


def _run(bars: list[RefBar], cfg: StrategyConfig, **kw: object):
    return run_backtest(
        source(bars),
        PAIR,
        start_ms=START,
        end_ms=END,
        strategy=cfg,
        costs=Costs(taker_fee=0.001, slippage=0.0005),
        **kw,  # type: ignore[arg-type]
    )


def _wanted(bars: list[RefBar], cfg: StrategyConfig) -> tuple[int, list[str | None]]:
    hist = strategy_history_bars(cfg)
    rows = [b for b in bars if START - hist * H <= b.ts_ms < END]
    closes = [b.close for b in rows]
    if isinstance(cfg, Rsi):
        sig = rsi_signals(closes, cfg.period, cfg.oversold, cfg.overbought)
    elif isinstance(cfg, EmaCross):
        sig = ema_signals(closes, cfg.fast, cfg.slow)
    else:
        return hist, ["long"] * len(rows)
    return hist, [to_target(s, cfg.direction) for s in sig]


@pytest.mark.parametrize("direction", ["long", "short", "long_short"])
def test_rsi_matches_reference(direction: str) -> None:
    bars = random_bars(21, N, vol=0.012)
    cfg = Rsi(period=14, oversold=30, overbought=70, direction=direction)  # type: ignore[arg-type]
    res = _run(bars, cfg, exits=Exits(stop_loss=0.03, take_profit=0.04))
    hist, wanted = _wanted(bars, cfg)
    trades, final = reference_dsl(
        bars, start_ms=START, end_ms=END, history_bars=hist, wanted=wanted,
        stop_loss=0.03, take_profit=0.04,
    )  # fmt: skip
    assert len(trades) >= 8
    assert {t.reason for t in trades} >= {"stop_loss", "take_profit"}
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)


def test_rsi_equals_talib() -> None:
    """RSI przyrostowy strategii = RSI z TA-Lib (konwencja cechy `rsi` w `fs-1p`)."""
    import numpy as np  # noqa: PLC0415
    import talib  # noqa: PLC0415

    closes = [b.close for b in random_bars(5, 800)]
    r = RsiValue(14)
    mine = [r.update(c) for c in closes]
    ref = talib.RSI(np.array(closes), timeperiod=14)
    for a, b in zip(mine, ref, strict=True):
        if math.isnan(b):
            assert a is None
        else:
            assert a == pytest.approx(b, rel=1e-10)


def test_rsi_flat_window_is_neutral() -> None:
    r = RsiValue(3)
    v = None
    for _ in range(6):
        v = r.update(100.0)
    assert v == 50.0


def test_fixed_stops_on_buy_and_hold_match_reference() -> None:
    """Strategia referencyjna „stały SL/TP”: kup i trzymaj z wyjściami z bloku `exits`;
    po wyjściu przez SL albo TP bez ponownego wejścia (kup i trzymaj nie daje innego sygnału)."""
    bars = random_bars(8, N, vol=0.01, drift=0.0003)
    res = _run(bars, BuyAndHold(), exits=Exits(stop_loss=0.05, take_profit=0.08))
    trades, final = reference_dsl(
        bars, start_ms=START, end_ms=END, history_bars=1, wanted=list[str | None](["long"] * N),
        stop_loss=0.05, take_profit=0.08,
    )  # fmt: skip
    _same(res.run.trades, trades)
    assert len(trades) == 1
    assert trades[0].reason in ("stop_loss", "take_profit")
    _same_capital(res.run.final_capital, final)


@pytest.mark.parametrize(
    ("weight", "every", "band"), [(0.5, 168, 0.0), (0.6, 24, 0.02), (1.0, 1, 0.0)]
)
def test_rebalance_matches_reference(weight: float, every: int, band: float) -> None:
    bars = random_bars(3, N, vol=0.015)
    res = _run(bars, Rebalance(weight=weight, every_hours=every, band=band))
    trades, final = reference_dsl(
        bars, start_ms=START, end_ms=END, history_bars=0, rebalance=(weight, every, band)
    )
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)
    # udział po każdym rebalansie = cel (wycena po otwarciu, po kosztach)
    assert res.run.trades[0].exit_reason == "end_of_test"


def test_rebalance_hand_example() -> None:
    """Ręcznie (bez kosztów): 10 000, udział 0,5, ceny otwarcia 100 → 200 (rebalans co 1 h).
    Świeca 0: kupno 50 szt. za 5000. Świeca 1 (otwarcie 200): kapitał 5000 + 50·200 = 15 000,
    cel 7500 w aktywie → sprzedaż 12,5 szt. za 2500; gotówka 7500, 37,5 szt.; zamknięcie 200
    → kapitał 15 000."""
    bars = [
        RefBar(START, 100, 100, 100, 200, 1, START + H),
        RefBar(START + H, 200, 200, 200, 200, 1, START + 2 * H),
    ]
    res = run_backtest(
        source(bars), PAIR, start_ms=START, end_ms=START + 2 * H,
        strategy=Rebalance(weight=0.5, every_hours=1), costs=Costs(taker_fee=0, slippage=0),
    )  # fmt: skip
    assert res.run.equity == pytest.approx((10_000, 15_000, 15_000))
    (tr,) = res.run.trades
    assert tr.quantity == pytest.approx(50)
    assert tr.cost == pytest.approx(5000)
    assert tr.proceeds == pytest.approx(2500 + 37.5 * 200)


def test_short_hand_example() -> None:
    """Ręcznie (bez kosztów): krótka pozycja z całego kapitału 10 000 przy 100: sprzedaż
    100 szt. (gotówka 20 000, kapitał 20 000 − 100·100), odkupienie przy 90 za 9000 → 11 000."""
    bars = [
        RefBar(START, 100, 100, 100, 100, 1, START + H),
        RefBar(START + H, 90, 90, 90, 90, 1, START + 2 * H),
    ]
    # sygnał spadkowy od razu: RSI(2) z progami 1/2 po historii wzrostów (RSI = 100)
    res = run_backtest(
        source(bars), PAIR, start_ms=START, end_ms=START + 2 * H,
        strategy=Rsi(period=2, oversold=1, overbought=2, direction="short"),
        costs=Costs(taker_fee=0, slippage=0),
    )  # fmt: skip
    # RSI potrzebuje historii, której tu nie ma: brak transakcji, kapitał bez zmian
    assert res.run.trades == ()
    hist = [RefBar(START - (5 - i) * H, 100 + i, 100 + i, 100 + i, 100 + i, 1, START - (4 - i) * H)
            for i in range(5)]  # fmt: skip
    res = run_backtest(
        source(hist + bars), PAIR, start_ms=START, end_ms=START + 2 * H,
        strategy=Rsi(period=2, oversold=1, overbought=2, direction="short"),
        costs=Costs(taker_fee=0, slippage=0),
    )  # fmt: skip
    (tr,) = res.run.trades
    assert (tr.side, tr.exit_reason) == ("short", "end_of_test")
    assert tr.quantity == pytest.approx(100)
    assert tr.proceeds == pytest.approx(10_000)
    assert tr.cost == pytest.approx(9000)
    assert tr.pnl == pytest.approx(1000)
    assert tr.ret == pytest.approx(0.1)
    assert res.run.final_capital == pytest.approx(11_000)


@pytest.mark.parametrize("direction", ["short", "long_short"])
def test_ema_short_trailing_fraction_matches_reference(direction: str) -> None:
    bars = random_bars(31, N, vol=0.01)
    cfg = EmaCross(fast=8, slow=21, direction=direction)  # type: ignore[arg-type]
    res = _run(
        bars, cfg, exits=Exits(trailing_stop=0.03, take_profit=0.05),
        sizing=FixedFraction(fraction=0.5),
    )  # fmt: skip
    hist, wanted = _wanted(bars, cfg)
    trades, final = reference_dsl(
        bars, start_ms=START, end_ms=END, history_bars=hist, wanted=wanted, fraction=0.5,
        trailing=0.03, take_profit=0.05,
    )  # fmt: skip
    assert {t.reason for t in trades} >= {"trailing_stop"}
    assert {t.side for t in trades} >= {"short"}
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)


def test_time_limit_matches_reference() -> None:
    bars = random_bars(41, N, vol=0.01)
    cfg = EmaCross(fast=5, slow=20)
    res = _run(bars, cfg, exits=Exits(max_hold_hours=12, stop_loss=0.02))
    hist, wanted = _wanted(bars, cfg)
    trades, final = reference_dsl(
        bars, start_ms=START, end_ms=END, history_bars=hist, wanted=wanted,
        max_hold_hours=12, stop_loss=0.02,
    )  # fmt: skip
    assert "time_limit" in {t.reason for t in trades}
    assert all(t.exit_bar_ms - t.entry_bar_ms <= 12 * H for t in trades)
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)


@settings(max_examples=25, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    period=st.integers(2, 30),
    low=st.floats(10, 45),
    gap=st.floats(5, 40),
    direction=st.sampled_from(["long", "short", "long_short"]),
    fraction=st.floats(0.1, 1.0),
    stop=st.none() | st.floats(0.005, 0.2),
    take=st.none() | st.floats(0.005, 0.5),
)
def test_rsi_random_params_match_reference(  # noqa: PLR0913, PLR0917
    seed: int, period: int, low: float, gap: float, direction: str, fraction: float,
    stop: float | None, take: float | None,
) -> None:  # fmt: skip
    bars = random_bars(seed, 1200, vol=0.012)
    cfg = Rsi(period=period, oversold=low, overbought=min(low + gap, 99), direction=direction)  # type: ignore[arg-type]
    start, end = T0 + 400 * H, T0 + 1200 * H
    res = run_backtest(
        source(bars), PAIR, start_ms=start, end_ms=end, strategy=cfg,
        exits=Exits(stop_loss=stop, take_profit=take), sizing=FixedFraction(fraction=fraction),
    )  # fmt: skip
    hist = strategy_history_bars(cfg)
    rows = [b for b in bars if start - hist * H <= b.ts_ms < end]
    sig = rsi_signals([b.close for b in rows], period, cfg.oversold, cfg.overbought)
    trades, final = reference_dsl(
        bars, start_ms=start, end_ms=end, history_bars=hist,
        wanted=[to_target(s, direction) for s in sig], fraction=fraction,
        stop_loss=stop, take_profit=take,
    )  # fmt: skip
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)


def test_volatility_target_size() -> None:
    bars = random_bars(9, N, vol=0.01)
    sizing = VolatilityTarget(target_volatility=0.2, lookback=240, max_fraction=1.0)
    res = _run(bars, BuyAndHold(), sizing=sizing)
    closes = [b.close for b in bars if b.ts_ms < START]
    vol = realized_volatility(closes, 240)
    assert vol is not None
    # ręcznie: odchylenie próby log-zwrotów · √8760
    r = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - 240, len(closes))]
    m = sum(r) / len(r)
    assert vol == pytest.approx(math.sqrt(sum((x - m) ** 2 for x in r) / 239 * 8760), rel=1e-12)
    (tr,) = res.run.trades
    fraction = min(1.0, 0.2 / vol)
    assert 0 < fraction < 1
    first = next(b for b in bars if b.ts_ms == START)
    # udział pozycji po wypełnieniu = ułamek (wycena po otwarciu)
    value = tr.quantity * first.open
    assert value / (10_000 - tr.cost + value) == pytest.approx(fraction, rel=1e-9)
    assert res.history_needed == 241


def test_volatility_target_without_history_skips_entry() -> None:
    bars = random_bars(9, 100, start_ms=START)
    res = run_backtest(
        source(bars), PAIR, start_ms=START, end_ms=START + 100 * H, strategy=BuyAndHold(),
        sizing=VolatilityTarget(lookback=240),
    )  # fmt: skip
    assert res.run.trades == ()
    assert res.run.entries_without_size == 100


def test_fixed_risk_and_max_exposure() -> None:
    bars = random_bars(12, N, vol=0.01)
    res = _run(
        bars, BuyAndHold(), exits=Exits(stop_loss=0.05), sizing=FixedRisk(risk=0.01),
        limits=Limits(max_exposure=0.15),
    )  # fmt: skip
    (tr,) = res.run.trades
    first = next(b for b in bars if b.ts_ms == START)
    value = tr.quantity * first.open
    # ryzyko 1% / SL 5% = 20% kapitału, ograniczone do 15%
    assert value / (10_000 - tr.cost + value) == pytest.approx(0.15, rel=1e-9)
    res = _run(bars, BuyAndHold(), exits=Exits(stop_loss=0.05), sizing=FixedRisk(risk=0.01))
    (tr,) = res.run.trades
    value = tr.quantity * first.open
    assert value / (10_000 - tr.cost + value) == pytest.approx(0.2, rel=1e-9)


def test_drawdown_stop_halts_trading() -> None:
    bars = random_bars(4, N, vol=0.02, drift=-0.0005)
    res = _run(bars, BuyAndHold(), limits=Limits(max_drawdown_stop=0.1))
    (tr,) = res.run.trades
    assert tr.exit_reason == "drawdown_stop"
    assert res.run.halted_ms == tr.exit_bar_ms
    k = res.run.times_ms.index(tr.exit_bar_ms)
    # wyłącznik po zamknięciu świecy z obsunięciem ≥ 10% (kapitał z poprzedniego zamknięcia)
    assert res.run.equity[k] <= max(res.run.equity[: k + 1]) * 0.9
    assert all(e == res.run.equity[-1] for e in res.run.equity[k + 1 :])


def test_short_liquidation() -> None:
    """Krótka pozycja z całego kapitału: wzrost ceny ×2,5 w jednej świecy → likwidacja
    (kapitał nie spada poniżej zera), potem bez transakcji."""
    hist = [RefBar(START - (5 - i) * H, 100 + i, 100 + i, 100 + i, 100 + i, 1, START - (4 - i) * H)
            for i in range(5)]  # fmt: skip
    bars = [
        RefBar(START, 100, 100, 100, 100, 1, START + H),
        RefBar(START + H, 100, 250, 100, 240, 1, START + 2 * H),
        RefBar(START + 2 * H, 240, 240, 200, 200, 1, START + 3 * H),
    ]
    res = run_backtest(
        source(hist + bars), PAIR, start_ms=START, end_ms=START + 3 * H,
        strategy=Rsi(period=2, oversold=1, overbought=2, direction="short"),
        costs=Costs(taker_fee=0, slippage=0),
    )  # fmt: skip
    (tr,) = res.run.trades
    assert tr.exit_reason == "liquidation"
    assert res.run.final_capital == 0.0
    assert min(res.run.equity) >= 0.0
    assert res.run.halted_ms == START + H


def test_blocked_reentry_after_stop() -> None:
    """Kup i trzymaj z SL: po SL brak ponownego wejścia (ten sam sygnał „long” co świecę)."""
    bars = random_bars(6, N, vol=0.02)
    res = _run(bars, BuyAndHold(), exits=Exits(stop_loss=0.02))
    assert len(res.run.trades) == 1
    assert res.run.trades[0].exit_reason == "stop_loss"


@pytest.mark.parametrize(
    ("strategy", "exits", "sizing", "message"),
    [
        (Rebalance(), Exits(stop_loss=0.1), None, "rebalans"),
        (Rebalance(), None, FixedFraction(), "rebalans"),
        (EmaCross(stop_loss=0.1), Exits(take_profit=0.1), None, "jednym miejscu"),
        (BuyAndHold(), None, FixedRisk(), "fixed_risk"),
        (Rsi(direction="short"), Exits(take_profit=1.5), None, "krótkiej"),
    ],
)
def test_check_plan_rejects_inconsistent(
    strategy: StrategyConfig, exits: Exits | None, sizing: object, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        check_plan(strategy, exits, sizing, None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=message):
        _run(random_bars(1, 500), strategy, exits=exits, sizing=sizing)


def test_check_plan_accepts_ema_fixed_risk_from_strategy_stop() -> None:
    check_plan(EmaCross(stop_loss=0.05), None, FixedRisk(), Limits())


# --- recenzja silnika (docs/recenzje/produkt-06-silnik-recenzja.md): pozycje krótkie ---------


def _rising_history(n: int = 6) -> list[RefBar]:
    """Rosnące zamknięcia przed testem: RSI(2) = 100 ≥ 2, więc sygnał „short” od razu."""
    return [
        RefBar(START - (n - i) * H, 100 + i, 100 + i, 100 + i, 100 + i, 1, START - (n - i - 1) * H)
        for i in range(n)
    ]


SHORT_NOW = Rsi(period=2, oversold=1, overbought=2, direction="short")


def _short_run(test: list[RefBar], costs: Costs | None = None, **kw: object):
    end = test[-1].ts_ms + H
    return run_backtest(
        source(_rising_history() + test), PAIR, start_ms=START, end_ms=end, strategy=SHORT_NOW,
        costs=costs or Costs(taker_fee=0, slippage=0), **kw,  # type: ignore[arg-type]
    )  # fmt: skip


def test_short_stop_above_liquidation_is_liquidation() -> None:
    """Przypadek A (recenzja): SL 99,9% przy kosztach domyślnych leży powyżej ceny
    likwidacji (ok. 199,7), więc wzrost do 250 to likwidacja po cenie zerującej kapitał, nie
    SL po 199,9 z kapitałem ujemnym; potem bez handlu. Bez kosztów (ręcznie): krótka sprzedaż
    100 szt. po 100, gotówka 20 000, kapitał 0 przy 200; SL 199,9 < 200, więc SL i kapitał 10."""
    test = [
        RefBar(START, 100, 100, 100, 100, 1, START + H),
        RefBar(START + H, 100, 250, 100, 240, 1, START + 2 * H),
        RefBar(START + 2 * H, 240, 240, 100, 100, 1, START + 3 * H),
    ]
    res = _short_run(test, costs=Costs(), exits=Exits(stop_loss=0.999))
    (tr,) = res.run.trades
    assert tr.exit_reason == "liquidation"
    assert 199 < tr.exit_price < 199.9
    assert res.run.final_capital == 0.0
    assert min(res.run.equity) >= 0.0
    assert res.run.halted_ms == START + H
    free = _short_run(test, exits=Exits(stop_loss=0.999))
    (tr,) = free.run.trades
    assert (tr.exit_reason, tr.exit_price) == ("stop_loss", pytest.approx(199.9))
    assert free.run.final_capital == pytest.approx(10.0)
    assert free.run.halted_ms is None


def test_short_loss_before_take_profit() -> None:
    """Przypadek B: świeca dotyka i TP (low 80), i ceny likwidacji (high 250): najpierw
    strata, więc likwidacja, nie TP."""
    test = [
        RefBar(START, 100, 100, 100, 100, 1, START + H),
        RefBar(START + H, 100, 250, 80, 90, 1, START + 2 * H),
    ]
    res = _short_run(test, exits=Exits(take_profit=0.1))
    (tr,) = res.run.trades
    assert tr.exit_reason == "liquidation"
    assert res.run.final_capital == 0.0


def test_short_gap_close_is_liquidation_and_halts() -> None:
    """Przypadek D/E: luka 2 h, otwarcie po 300 (kapitał po tej cenie < 0); zamknięcie przez
    limit czasu na otwarciu to likwidacja: kapitał 0, bez dalszych transakcji (wcześniej:
    kapitał −10 030 i „długa” pozycja otwarta z ujemnej gotówki)."""
    test = [
        RefBar(START, 100, 100, 100, 100, 1, START + H),
        RefBar(START + 3 * H, 300, 300, 50, 50, 1, START + 4 * H),
        RefBar(START + 4 * H, 50, 50, 50, 50, 1, START + 5 * H),
    ]
    res = _short_run(test, exits=Exits(max_hold_hours=2))
    (tr,) = res.run.trades
    assert tr.exit_reason == "liquidation"
    assert res.run.final_capital == 0.0
    assert res.run.metrics.max_drawdown >= -1.0
    assert res.run.metrics.total_return == -1.0


def test_check_plan_accepts_ema_stop_with_trailing_and_time() -> None:
    check_plan(EmaCross(stop_loss=0.05), Exits(trailing_stop=0.03, max_hold_hours=10), None, None)


@pytest.mark.parametrize("direction", ["long", "long_short"])
def test_gaps_and_drawdown_stop_match_reference(direction: str) -> None:
    """Dane z lukami (zmieniają termin rebalansu, limit czasu i udział) i wyłącznik obsunięcia."""
    gaps = (450, 451, 452, 900, 1500, 1501)
    bars = random_bars(51, N, vol=0.015, gaps=gaps)
    cfg = EmaCross(fast=5, slow=20, direction=direction)  # type: ignore[arg-type]
    kw = {"exits": Exits(max_hold_hours=20, trailing_stop=0.04)}
    res = _run(bars, cfg, limits=Limits(max_drawdown_stop=0.15), **kw)
    hist, wanted = _wanted(bars, cfg)
    trades, final = reference_dsl(
        bars, start_ms=START, end_ms=END, history_bars=hist, wanted=wanted, max_hold_hours=20,
        trailing=0.04, max_drawdown_stop=0.15,
    )  # fmt: skip
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)
    res = _run(bars, Rebalance(weight=0.7, every_hours=7, band=0.01))
    trades, final = reference_dsl(
        bars, start_ms=START, end_ms=END, history_bars=0, rebalance=(0.7, 7, 0.01)
    )
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)


@settings(max_examples=40, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    direction=st.sampled_from(["long", "short", "long_short"]),
    fraction=st.floats(0.1, 1.0),
    stop=st.none() | st.floats(0.005, 0.999),
    take=st.none() | st.floats(0.005, 0.9),
    trailing=st.none() | st.floats(0.005, 0.5),
    hold=st.none() | st.integers(1, 200),
    dd=st.none() | st.floats(0.02, 0.9),
    vol=st.floats(0.005, 0.06),
)
def test_all_exits_random_match_reference(  # noqa: PLR0913, PLR0917
    seed: int, direction: str, fraction: float, stop: float | None, take: float | None,
    trailing: float | None, hold: int | None, dd: float | None, vol: float,
) -> None:  # fmt: skip
    bars = random_bars(seed, 1200, vol=vol, gaps=(500, 501, 800))
    cfg = EmaCross(fast=4, slow=12, direction=direction)  # type: ignore[arg-type]
    start, end = T0 + 300 * H, T0 + 1200 * H
    res = run_backtest(
        source(bars), PAIR, start_ms=start, end_ms=end, strategy=cfg,
        exits=Exits(stop_loss=stop, take_profit=take, trailing_stop=trailing,
                    max_hold_hours=hold),
        sizing=FixedFraction(fraction=fraction), limits=Limits(max_drawdown_stop=dd),
    )  # fmt: skip
    assert res.run.final_capital >= 0
    assert min(res.run.equity) >= 0
    hist = strategy_history_bars(cfg)
    rows = [b for b in bars if start - hist * H <= b.ts_ms < end]
    sig = ema_signals([b.close for b in rows], 4, 12)
    trades, final = reference_dsl(
        bars, start_ms=start, end_ms=end, history_bars=hist,
        wanted=[to_target(s, direction) for s in sig], fraction=fraction, stop_loss=stop,
        take_profit=take, trailing=trailing, max_hold_hours=hold, max_drawdown_stop=dd,
    )  # fmt: skip
    _same(res.run.trades, trades)
    _same_capital(res.run.final_capital, final)
