"""Statystyka laboratorium (krok M2, bramka G20b: DSR i PBO przeliczone niezależnie)."""

from __future__ import annotations

import itertools
import math

import numpy as np
import numpy.typing as npt
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    dsr,
    expected_max_sharpe,
    lab_max_drawdown,
    moments,
    monte_carlo_drawdown,
    pbo_cscv,
    psr,
)


def test_dsr_matches_paper_example() -> None:
    """Bailey i López de Prado (2014), „The Deflated Sharpe Ratio”, przykład liczbowy:
    roczny Sharpe 2,5, 1 250 dni, skośność −3, kurtoza 10, 100 prób, wariancja Sharpe'a prób
    0,5 rocznie → oczekiwane maksimum 0,1132 dziennie, DSR ≈ 0,9004."""
    days = 250
    sr = 2.5 / math.sqrt(days)
    sr0 = expected_max_sharpe(100, 0.5 / days)
    assert sr0 == pytest.approx(0.1132, abs=5e-5)
    assert dsr(sr, 1250, -3, 10, 100, 0.5 / days) == pytest.approx(0.9004, abs=1e-3)


def test_psr_reduces_to_normal_test_without_skew() -> None:
    # normalne zwroty (skośność 0, kurtoza 3): z = SR·√(n−1)/√(1 + SR²/2)
    sr, n = 0.1, 400
    z = sr * math.sqrt(n - 1) / math.sqrt(1 + sr**2 / 2)
    normal_cdf = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    assert psr(sr, n, 0.0, 3.0) == pytest.approx(normal_cdf, abs=1e-12)
    assert psr(0.0, n, 0.0, 3.0) == pytest.approx(0.5)
    assert expected_max_sharpe(1, 1.0) == 0.0


def test_moments_match_independent_python() -> None:
    rng = np.random.default_rng(1)
    x = rng.standard_t(5, size=2_000) * 0.01 + 0.0005
    sr, skew, kurt = moments(x.tolist())
    # niezależnie: czysty Python, momenty centralne z mianownikiem n
    values = x.tolist()
    mean = sum(values) / len(values)
    m2 = sum((v - mean) ** 2 for v in values) / len(values)
    m3 = sum((v - mean) ** 3 for v in values) / len(values)
    m4 = sum((v - mean) ** 4 for v in values) / len(values)
    sd1 = math.sqrt(m2 * len(values) / (len(values) - 1))
    assert sr == pytest.approx(mean / sd1, rel=1e-10)
    assert skew == pytest.approx(m3 / m2**1.5, rel=1e-9)
    assert kurt == pytest.approx(m4 / m2**2, rel=1e-9)
    with pytest.raises(ValueError, match="zerowa"):
        moments([1.0, 1.0, 1.0])
    with pytest.raises(ValueError, match="mało"):
        moments([1.0, 2.0])


def _pbo_brute(matrix: npt.NDArray[np.float64], n_blocks: int) -> float:
    """Niezależnie: pętle w czystym Pythonie, Sharpe z `statistics`, pozycja przez sortowanie."""
    import statistics  # noqa: PLC0415

    t, n = matrix.shape
    size = t // n_blocks
    rows = [[list(matrix[i * size + r]) for r in range(size)] for i in range(n_blocks)]

    def sharpe(columns: list[list[float]], j: int) -> float:
        col = [row[j] for row in columns]
        return statistics.mean(col) / statistics.stdev(col)

    below = 0
    combos = list(itertools.combinations(range(n_blocks), n_blocks // 2))
    for chosen in combos:
        inside = [row for b in chosen for row in rows[b]]
        outside = [row for b in range(n_blocks) if b not in chosen for row in rows[b]]
        ins = [sharpe(inside, j) for j in range(n)]
        best = max(range(n), key=lambda j: (ins[j], -j))
        oos = [sharpe(outside, j) for j in range(n)]
        ordered = sorted(oos)
        first = ordered.index(oos[best]) + 1
        last = len(ordered) - ordered[::-1].index(oos[best])
        omega = (first + last) / 2 / (n + 1)
        below += omega <= 0.5
    return below / len(combos)


@settings(max_examples=30, deadline=None)
@given(seed=st.integers(0, 10_000), n=st.integers(2, 6), blocks=st.sampled_from([4, 6, 8]))
def test_pbo_matches_brute_force(seed: int, n: int, blocks: int) -> None:
    rng = np.random.default_rng(seed)
    matrix = rng.normal(0, 1, size=(blocks * 5, n))
    assert pbo_cscv(matrix, blocks).pbo == pytest.approx(_pbo_brute(matrix, blocks))


def test_pbo_dominant_strategy_is_zero_and_noise_is_near_half() -> None:
    rng = np.random.default_rng(7)
    noise = rng.normal(0, 1, size=(800, 20))
    dominant = noise.copy()
    dominant[:, 0] += 1.0  # zawsze lepsza
    assert pbo_cscv(dominant, 8).pbo == 0.0
    # czysty szum: wybór w próbie nie przenosi się poza nią (PBO wokół 0,5)
    results = [pbo_cscv(rng.normal(0, 1, size=(400, 10)), 8).pbo for _ in range(20)]
    assert 0.35 <= float(np.mean(results)) <= 0.65
    combos = pbo_cscv(noise, 8).combinations
    assert combos == math.comb(8, 4)
    with pytest.raises(ValueError, match="parzysta"):
        pbo_cscv(noise, 5)


def test_max_drawdown_hand_values() -> None:
    assert lab_max_drawdown([1, -2, 3, -1, -1, -1, 5]) == 3
    assert lab_max_drawdown([-1, -1]) == 2
    assert lab_max_drawdown([1, 2, 3]) == 0


def test_monte_carlo_permutation_keeps_sum_and_bounds() -> None:
    pnl = [1.0, -1.0] * 50 + [-1.0] * 10
    res = monte_carlo_drawdown(pnl, runs=2_000, seed=3)
    assert res.observed == lab_max_drawdown(pnl)
    assert res.drawdown_p50 <= res.drawdown_p95 <= res.drawdown_p99 <= sum(abs(v) for v in pnl)
    assert res.drawdown_p99 >= 10
    blocks = monte_carlo_drawdown(pnl, runs=2_000, block=5, seed=3)
    assert blocks.drawdown_p95 > 0
    again = monte_carlo_drawdown(pnl, runs=2_000, seed=3)
    assert again == res  # ten sam zarodek → ten sam wynik


def test_expected_max_sharpe_matches_monte_carlo_on_synthetic_trials() -> None:
    """DSR na danych syntetycznych: średnie maksimum Sharpe'a z N prób bez przewagi
    (Sharpe ~ N(0, V)) = oczekiwane maksimum z wzoru (±2%); rośnie z liczbą prób."""
    rng = np.random.default_rng(11)
    var = 0.04
    # wzór Baileya to przybliżenie asymptotyczne: przy N = 10 odchyłka ok. 2,5%, maleje z N
    for n, tol in ((10, 0.03), (100, 0.02), (1_000, 0.02)):
        draws = rng.normal(0, math.sqrt(var), size=(20_000, n)).max(axis=1)
        assert float(draws.mean()) == pytest.approx(expected_max_sharpe(n, var), rel=tol)
    assert (
        expected_max_sharpe(10, var)
        < expected_max_sharpe(100, var)
        < expected_max_sharpe(1000, var)
    )
    # ten sam Sharpe przy większej liczbie prób daje mniejszy DSR
    assert dsr(0.1, 1_000, 0.0, 3.0, 10, 0.001) > dsr(0.1, 1_000, 0.0, 3.0, 1_000, 0.001)
