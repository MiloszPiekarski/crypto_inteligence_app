"""Wzór wpływu sprzedaży a symulacja puli x·y = k (G18: różnica < 1e-9)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from goatcash.onchain._impl.impact import PoolSim, price_drop, sell_impact

reserves = st.floats(min_value=1e3, max_value=1e18, allow_nan=False)
fractions = st.floats(min_value=0.0, max_value=50.0, allow_nan=False)


@given(reserves, st.floats(min_value=1e-3, max_value=1e18), fractions, st.integers(1, 20))
def test_formula_matches_stepwise_pool_simulation(
    r: float, sol: float, f: float, steps: int
) -> None:
    q = r * f
    pool = PoolSim(tokens=r, sol=sol)
    p0 = pool.price
    for _ in range(steps):  # sprzedaż w kilku transzach daje ten sam stan końcowy
        pool = pool.sell(q / steps)
    simulated = 1 - pool.price / p0
    assert abs(price_drop(r, q) - simulated) < 1e-9


def test_reference_values() -> None:
    assert price_drop(100, 0) == 0
    assert price_drop(100, 100) == pytest.approx(0.75)  # (1/2)² = 0,25 ceny zostaje
    assert price_drop(100, 300) == pytest.approx(1 - 1 / 16)
    with pytest.raises(ValueError, match="dodatnia"):
        price_drop(0, 1)
    with pytest.raises(ValueError, match="ujemna"):
        price_drop(1, -1)


@given(st.integers(1, 10**15), st.integers(1, 10**12), st.integers(0, 10**15))
def test_sol_out_is_pool_loss(r: int, s: int, q: int) -> None:
    imp = sell_impact(r, s, q)
    assert 0 <= imp.sol_out <= s
    assert imp.sol_out == pytest.approx(s - s * r / (r + q), rel=1e-12, abs=1e-6)
