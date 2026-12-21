"""G11: raport per reżim i CSV (E11-8), cache wyników (E11-7), początek danych i przypadki
brzegowe księgi (udział ze znakiem, zmiana kierunku przez `Weight`)."""

from __future__ import annotations

import csv
import io
import math

import pytest
from bt_helpers import PAIR, T0, H, random_bars, source

from goatcash.backtest.api import (
    EQUITY_COLUMNS,
    REGIME_HISTORY_BARS,
    TRADE_COLUMNS,
    BuyAndHold,
    Candle,
    Costs,
    EmaCross,
    ResultCache,
    Rsi,
    VolatilityTarget,
    Weight,
    data_start_ms,
    equity_csv,
    history_start_ms,
    regime_labels,
    regime_report,
    run_backtest,
    simulate,
    trades_csv,
)
from goatcash.features.api import RefBar

START = T0 + 400 * H
END = T0 + 2000 * H


def _c(i: int, close: float) -> Candle:
    return Candle(T0 + i * H, close, close, close, close, 1.0)


def test_regime_labels_hand_example() -> None:
    """224 świece rosnące (1, 2, …): ostatnie zamknięcie > średnia 200 i średnia rośnie →
    wzrostowy; malejące → spadkowy; stałe → boczny; za krótka historia → brak_historii."""
    up = [_c(i, 1.0 + i) for i in range(REGIME_HISTORY_BARS)]
    assert regime_labels(up, [_c(REGIME_HISTORY_BARS, 500.0)]) == ["wzrostowy"]
    down = [_c(i, 1000.0 - i) for i in range(REGIME_HISTORY_BARS)]
    assert regime_labels(down, [_c(REGIME_HISTORY_BARS, 1.0)]) == ["spadkowy"]
    flat = [_c(i, 5.0) for i in range(REGIME_HISTORY_BARS)]
    assert regime_labels(flat, [_c(REGIME_HISTORY_BARS, 5.0)]) == ["boczny"]
    assert regime_labels(up[:-1], [_c(REGIME_HISTORY_BARS - 1, 5.0)]) == ["brak_historii"]
    # świeca testu nie wpływa na własną etykietę (tylko zamknięcia sprzed decyzji)
    assert regime_labels(up, [_c(REGIME_HISTORY_BARS, -1e9)]) == ["wzrostowy"]


def test_regime_report_matches_curve() -> None:
    bars = random_bars(17, 2000, vol=0.01)
    res = run_backtest(source(bars), PAIR, start_ms=START, end_ms=END, strategy=EmaCross())
    rep = regime_report(res)
    assert sum(r.hours for r in rep) == res.bars
    assert len(res.regime_history) == max(REGIME_HISTORY_BARS, 260)  # rozgrzewka EMA 26: 260
    total = math.prod(1 + r.strategy_return for r in rep) - 1
    assert total == pytest.approx(res.run.metrics.total_return, rel=1e-9)
    assert sum(r.trades for r in rep) == len(res.run.trades)
    for r in rep:
        assert r.win_rate is None or 0 <= r.win_rate <= 1


def test_regime_report_after_liquidation() -> None:
    """Krótka pozycja zlikwidowana (kapitał 0): zwrot reżimu tej godziny = −100%, kolejne
    godziny bez dzielenia przez zero."""
    n = REGIME_HISTORY_BARS + 6
    hist = [
        RefBar(START - (n - i) * H, 100 + i, 100 + i, 100 + i, 100 + i, 1, START - (n - i - 1) * H)
        for i in range(n)
    ]
    top = 100.0 + n
    test = [
        RefBar(START + i * H, o, h, lo, c, 1, START + (i + 1) * H)
        for i, (o, h, lo, c) in enumerate(
            [
                (top, top, top, top),
                (top, 3 * top, top, 2.9 * top),
                (2.9 * top, 3 * top, 2 * top, 2 * top),
            ]
        )
    ]
    res = run_backtest(
        source(hist + test), PAIR, start_ms=START, end_ms=START + 3 * H,
        strategy=Rsi(period=2, oversold=1, overbought=2, direction="short"),
        costs=Costs(taker_fee=0, slippage=0),
    )  # fmt: skip
    assert res.run.trades[-1].exit_reason == "liquidation"
    rep = regime_report(res)
    assert sum(r.hours for r in rep) == 3
    assert any(r.strategy_return == -1.0 for r in rep)


def test_csv_exports() -> None:
    bars = random_bars(17, 2000, vol=0.01)
    res = run_backtest(source(bars), PAIR, start_ms=START, end_ms=END, strategy=EmaCross())
    rows = list(csv.reader(io.StringIO(trades_csv(res))))
    assert tuple(rows[0]) == TRADE_COLUMNS
    assert len(rows) == len(res.run.trades) + 1
    assert [float(r[11]) for r in rows[1:]] == [t.pnl for t in res.run.trades]
    assert {r[13] for r in rows[1:]} <= {"wzrostowy", "spadkowy", "boczny", "brak_historii"}
    eq = list(csv.reader(io.StringIO(equity_csv(res))))
    assert tuple(eq[0]) == EQUITY_COLUMNS
    assert [float(r[1]) for r in eq[1:]] == list(res.run.equity)
    assert [float(r[2]) for r in eq[1:]] == list(res.benchmark.equity)
    assert eq[1][3] == ""


def test_cache_returns_same_result_and_respects_data() -> None:
    bars = random_bars(17, 2000, vol=0.01)
    cache = ResultCache(size=2)
    a = run_backtest(
        source(bars), PAIR, start_ms=START, end_ms=END, strategy=EmaCross(), cache=cache
    )
    b = run_backtest(
        source(bars), PAIR, start_ms=START, end_ms=END, strategy=EmaCross(), cache=cache
    )
    assert b is a
    assert cache.hits == 1
    changed = [*bars]
    last = changed[-1]
    changed[-1] = type(last)(
        last.ts_ms, last.open, last.high, last.low, last.close * 1.01, last.volume,
        last.ingested_at_ms,
    )  # fmt: skip
    c = run_backtest(
        source(changed), PAIR, start_ms=START, end_ms=END, strategy=EmaCross(), cache=cache
    )
    assert c is not a
    assert cache.hits == 1
    for cfg in (BuyAndHold(), Rsi()):
        run_backtest(source(bars), PAIR, start_ms=START, end_ms=END, strategy=cfg, cache=cache)
    assert cache.get("nie-ma") is None


def test_data_start_covers_regime_history_and_warmup() -> None:
    assert data_start_ms(BuyAndHold(), START) == START - REGIME_HISTORY_BARS * H
    ema = EmaCross(fast=12, slow=26)
    assert data_start_ms(ema, START) == history_start_ms(ema, START) == START - 260 * H
    vt = VolatilityTarget(lookback=720)
    assert history_start_ms(BuyAndHold(), START, vt) == START - 721 * H


class _Weights:
    """Strategia testowa: kolejne udziały (ze znakiem) na kolejnych decyzjach."""

    warmup_bars = 0

    def __init__(self, seq: list[Weight | None]) -> None:
        self.seq = seq
        self.i = 0

    def decide(self, ctx: object) -> Weight | None:
        out = self.seq[self.i] if self.i < len(self.seq) else None
        self.i += 1
        return out


def test_weight_targets_change_side_and_close() -> None:
    """Udział −0,5 (krótka), potem +0,5 (odwrócenie: zamknięcie i nowa długa), potem 0
    (zamknięcie); bez kosztów i przy stałej cenie kapitał bez zmian."""
    candles = [_c(i, 100.0) for i in range(5)]
    run = simulate(
        candles,
        0,
        _Weights([Weight(-0.5), None, Weight(0.5), Weight(0.0), None]),  # type: ignore[arg-type]
        start_ms=T0,
        costs=Costs(taker_fee=0, slippage=0),
        capital=1000.0,
    )
    assert [(t.side, t.exit_reason) for t in run.trades] == [
        ("short", "signal"),
        ("long", "signal"),
    ]
    assert run.trades[0].quantity == pytest.approx(5.0)
    assert run.final_capital == pytest.approx(1000.0)
    assert all(e == pytest.approx(1000.0) for e in run.equity)


def test_regime_after_liquidation_counts_zero_hours_as_zero() -> None:
    """Po likwidacji kapitał zostaje 0: godziny 0 → 0 mają zwrot 0 (nie −100%)."""
    from goatcash.backtest._impl.report import compound_return  # noqa: PLC0415

    run = type("R", (), {"equity": (100.0, 50.0, 0.0, 0.0, 0.0)})()
    assert compound_return(run, [0]) == pytest.approx(-0.5)  # type: ignore[arg-type]
    assert compound_return(run, [1]) == -1.0  # type: ignore[arg-type]
    assert compound_return(run, [2, 3]) == 0.0  # type: ignore[arg-type]


def test_cache_evicts_by_total_bars() -> None:
    bars = random_bars(17, 2000, vol=0.01)
    res = run_backtest(source(bars), PAIR, start_ms=START, end_ms=END, strategy=BuyAndHold())
    size = len(res.candles) + len(res.regime_history)
    cache = ResultCache(size=10, max_bars=2 * size)
    for k in ("a", "b", "c"):
        cache.put(k, res)
    assert cache.get("a") is None
    assert cache.get("b") is res
    assert cache.get("c") is res
    one = ResultCache(size=10, max_bars=1)  # pojedynczy wynik zostaje mimo limitu
    one.put("x", res)
    assert one.get("x") is res
