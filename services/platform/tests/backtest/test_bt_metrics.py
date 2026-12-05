"""G11p: metryki zgodne ze wzorami na znanych seriach do 1e-6.

Wzorce niezależne od modułu: liczby policzone ręcznie (wpisane w test z rachunkiem
w komentarzu), `statistics` i `Fraction` z biblioteki standardowej oraz numpy. Wzory
Sharpe'a, Sortino i zmienności jak w empyrical (odstępstwo: bez tej biblioteki, karta E11):
`sharpe_ratio = mean(r) / std(r, ddof=1) · √ann`, `downside_risk = √mean(min(r, 0)²) · √ann`,
`sortino_ratio = mean(r) · ann / downside_risk`, `annual_volatility = std(r, ddof=1) · √ann`;
ann = 8760 (świece 1 h, rynek 24/7).
"""

from __future__ import annotations

import math
import statistics
from fractions import Fraction

import numpy as np
import pytest
from bt_helpers import PAIR, T0, H, random_bars, source
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    BuyAndHold,
    Costs,
    EmaCross,
    cagr,
    max_drawdown,
    period_returns,
    profit_factor,
    run_backtest,
    sharpe,
    sortino,
    total_return,
    volatility,
    win_rate,
)
from goatcash.features.api import RefBar

TOL = 1e-6
ANN = 8760

# Znana seria: kapitał 100 → 110 → 99 → 108,9 → 108,9 (co godzinę).
EQ = [100.0, 110.0, 99.0, 108.9, 108.9]
TIMES = [T0 + i * H for i in range(len(EQ))]


def test_known_series_by_hand() -> None:
    """Rachunek ręczny:
    r = (0,1; −0,1; 0,1; 0); średnia 0,025; odchylenia (0,075; −0,125; 0,075; −0,025),
    suma kwadratów 0,0275, wariancja próby 0,0275 / 3 = 0,009 166 6…, σ = 0,095 742 710 775 6;
    √8760 = 93,594 871 654 4;
    zmienność = σ · √8760 = 8,961 026 726 9;
    Sharpe = 0,025 / σ · √8760 = 24,439 163 800 6;
    odchylenie w dół = √((0,01) / 4) = 0,05; Sortino = 0,025 / 0,05 · √8760
    = 46,797 435 827 2 (stałe sprawdzone `decimal` z 40 cyframi);
    maks. obsunięcie 99 / 110 − 1 = −0,1, czas od szczytu (godz. 1) do końca (godz. 4) = 3 h;
    zwrot całkowity 108,9 / 100 − 1 = 0,089."""
    r = period_returns(EQ)
    assert r == pytest.approx([0.1, -0.1, 0.1, 0.0], abs=1e-15)
    assert volatility(r) == pytest.approx(8.9610267269, abs=TOL)
    assert sharpe(r) == pytest.approx(24.4391638006, abs=TOL)
    assert sortino(r) == pytest.approx(46.7974358272, abs=TOL)
    assert max_drawdown(TIMES, EQ) == (pytest.approx(-0.1, abs=1e-15), 3)
    assert total_return(EQ) == pytest.approx(0.089, abs=1e-15)


def test_cagr_by_hand() -> None:
    """100 → 121 w 2 lata (17 520 h): (1,21)^(1/2) − 1 = 0,1; 100 → 50 w rok: −0,5;
    test krótszy niż 30 dni: brak CAGR (720 h to granica)."""
    assert cagr([100.0, 121.0], 2 * ANN) == pytest.approx(0.1, abs=1e-12)
    assert cagr([100.0, 50.0], ANN) == pytest.approx(-0.5, abs=1e-12)
    assert cagr([100.0, 101.0], 719) is None
    # 1,01^(8760/720) − 1 = 0,128 832 9…
    assert cagr([100.0, 101.0], 720) == pytest.approx(1.01 ** (8760 / 720) - 1, abs=1e-12)
    assert cagr([100.0, 0.0], 2 * ANN) == -1.0


def test_cagr_counts_time_not_returns_with_gap() -> None:
    """Drugi audyt E11, U10: CAGR liczy lata z czasu okresu z danymi, nie z liczby zwrotów.
    Kup i trzymaj bez kosztów: 24 świece od T0, luka, 24 świece od 39. dnia; otwarcie 100,
    ostatnie zamknięcie 121; okres z danymi 40 dni = 960 h (48 zwrotów godzinowych):
    CAGR = 1,21^(8760/960) − 1 = e^(9,125 · ln 1,21) − 1 = 4,693 99… (liczone z 48 zwrotów:
    < 30 dni, czyli brak CAGR)."""
    hours = [*range(24), *range(39 * 24, 40 * 24)]
    bars = [RefBar(T0 + h * H, 100.0, 100.0, 100.0, 100.0, 1.0, T0 + (h + 1) * H) for h in hours]
    bars[-1] = RefBar(T0 + hours[-1] * H, 100.0, 121.0, 100.0, 121.0, 1.0, T0 + 40 * 24 * H)
    res = run_backtest(
        source(bars),
        PAIR,
        start_ms=T0,
        end_ms=T0 + 40 * 24 * H,
        strategy=BuyAndHold(),
        costs=Costs(taker_fee=0.0, slippage=0.0),
    )
    assert res.missing_bars == 38 * 24
    assert res.run.metrics.total_return == pytest.approx(0.21, abs=1e-12)
    assert res.run.metrics.cagr == pytest.approx(1.21 ** (8760 / 960) - 1, rel=1e-12)
    assert res.run.metrics.cagr == pytest.approx(4.69399, abs=1e-5)


def test_trades_by_hand() -> None:
    """Zyski netto (10, −5, 3, −2, 0): trafność 2/5 (zero nie jest zyskiem), profit factor
    13 / 7; bez strat profit factor nieokreślony."""
    pnls = [10.0, -5.0, 3.0, -2.0, 0.0]
    assert win_rate(pnls) == pytest.approx(0.4, abs=1e-15)
    assert profit_factor(pnls) == pytest.approx(13 / 7, abs=1e-15)
    assert profit_factor([1.0, 2.0]) is None
    # same straty: zyski 0 / straty 3 = 0 (określony), nie brak wartości (drugi audyt, U10)
    assert profit_factor([-1.0, -2.0]) == 0.0
    assert win_rate([]) is None


def test_drawdown_duration_with_recovery() -> None:
    """100, 90, 95, 100, 105, 104: obsunięcie −10% od godz. 0, odrobione w godz. 3 (3 h);
    drugie od godz. 4 do końca (1 h); najdłuższe = 3 h; rosnący kapitał = 0 h."""
    eq = [100.0, 90.0, 95.0, 100.0, 105.0, 104.0]
    times = [T0 + i * H for i in range(len(eq))]
    assert max_drawdown(times, eq) == (pytest.approx(-0.1, abs=1e-15), 3)
    up = [100.0, 101.0, 102.0, 103.0]
    assert max_drawdown([T0 + i * H for i in range(4)], up) == (0.0, 0)


def _fraction_reference(eq: list[float]) -> dict[str, float]:
    """Wzory w ułamkach dokładnych (pierwiastek dopiero na końcu)."""
    e = [Fraction(x) for x in eq]
    r = [e[i] / e[i - 1] - 1 for i in range(1, len(e))]
    n = len(r)
    mean = sum(r, Fraction(0)) / n
    var = sum(((x - mean) ** 2 for x in r), Fraction(0)) / (n - 1)
    down = sum((min(x, Fraction(0)) ** 2 for x in r), Fraction(0)) / n
    return {
        "vol": math.sqrt(var) * math.sqrt(ANN),
        "sharpe": float(mean) / math.sqrt(var) * math.sqrt(ANN),
        "sortino": float(mean) / math.sqrt(down) * math.sqrt(ANN),
    }


@settings(max_examples=60, deadline=None)
@given(
    rs=st.lists(st.floats(-0.2, 0.2, allow_nan=False), min_size=3, max_size=300).filter(
        lambda xs: any(x < -1e-6 for x in xs) and statistics.pstdev(xs) > 1e-6
    )
)
def test_metrics_vs_independent_formulas(rs: list[float]) -> None:
    eq = [1000.0]
    for x in rs:
        eq.append(eq[-1] * (1 + x))
    r = period_returns(eq)
    ref = _fraction_reference(eq)
    arr = np.array(r)
    assert volatility(r) == pytest.approx(ref["vol"], rel=TOL)
    assert volatility(r) == pytest.approx(statistics.stdev(r) * math.sqrt(ANN), rel=TOL)
    assert sharpe(r) == pytest.approx(ref["sharpe"], rel=TOL, abs=TOL)
    assert sharpe(r) == pytest.approx(
        arr.mean() / arr.std(ddof=1) * math.sqrt(ANN), rel=TOL, abs=TOL
    )
    assert sortino(r) == pytest.approx(ref["sortino"], rel=TOL, abs=TOL)
    # maks. obsunięcie: przegląd wszystkich par (i ≤ j), niezależny od przebiegu z szczytem
    times = [T0 + i * H for i in range(len(eq))]
    worst = min(eq[j] / eq[i] - 1 for i in range(len(eq)) for j in range(i, len(eq)))
    assert max_drawdown(times, eq)[0] == pytest.approx(min(worst, 0.0), abs=1e-12)


def test_run_metrics_match_equity_and_trades() -> None:
    """Metryki przebiegu = wzory na jego krzywej i transakcjach; ekspozycja = świece
    z pozycją policzone z listy transakcji (wejście na otwarciu liczone, wyjście sygnałem
    na otwarciu nieliczone, SL/TP i koniec testu liczone)."""
    bars = random_bars(11, 24 * 60, vol=0.012)
    start = T0 + 24 * 20 * H
    end = T0 + 24 * 60 * H
    res = run_backtest(
        source(bars),
        PAIR,
        start_ms=start,
        end_ms=end,
        strategy=EmaCross(stop_loss=0.03, take_profit=0.05),
    )
    run = res.run
    r = [run.equity[i] / run.equity[i - 1] - 1 for i in range(1, len(run.equity))]
    assert run.metrics.sharpe == pytest.approx(
        statistics.mean(r) / statistics.stdev(r) * math.sqrt(ANN), rel=TOL
    )
    assert run.metrics.total_return == pytest.approx(run.final_capital / 10_000 - 1, rel=1e-12)
    held = 0
    for t in run.trades:
        bars_held = (t.exit_bar_ms - t.entry_bar_ms) // H
        held += bars_held + (0 if t.exit_reason == "signal" else 1)
    assert run.metrics.exposure == pytest.approx(held / res.bars, abs=1e-15)
    wins = sum(1 for t in run.trades if t.proceeds > t.cost)
    assert run.metrics.win_rate == pytest.approx(wins / len(run.trades), abs=1e-15)
    assert len(run.equity) == res.bars + 1
    assert run.times_ms[0] == start
    assert run.times_ms[-1] == end
    # porównanie z kup-i-trzymaj: ten sam zakres, jedna transakcja, ekspozycja 1
    assert res.benchmark.metrics.exposure == 1.0
    assert res.benchmark.trades[0].entry_bar_ms == start
