"""Procenty w danych modelu (`pct`, `ret_pct`) zgodne z walidatorem liczb (zgłoszenie #282).

Walidator od ADR-0009 (39) przyjmuje przy dokładnej połowie tylko zaokrąglenie w górę albo do
parzystej (`numbers.rounded`). `pct` liczył `round(x * 100, 1)` na liczbie dwójkowej, więc
0,1095 → 10,9 i 0,3015 → 30,1 (w dół od połowy): panel i tekst modelu mogły różnić się
o 0,1 pp, a tekst z wartością panelu byłby odrzucony względem surowego ułamka.
"""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.llm._impl.narrator import pct, ret_pct
from goatcash.llm.api import Facts, number_problems


def facts(*numbers: float) -> Facts:
    return Facts(tuple(numbers), frozenset({"BTC", "USDT"}))


def shown(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def test_reference_values() -> None:
    # liczone ręcznie na zapisie dziesiętnym: połowa w górę (od zera dla ujemnych)
    assert pct(0.1095) == 11.0
    assert pct(0.3015) == 30.2
    assert pct(0.5834) == 58.3
    assert pct(-0.1095) == -11.0
    assert pct(0.12345, 2) == 12.35
    assert pct(0.0) == 0.0
    assert ret_pct(0.0) == 0.0
    assert ret_pct(math.log(1.25)) == 25.0
    assert math.isnan(pct(float("nan")))
    assert pct(float("inf")) == float("inf")


@settings(max_examples=400, deadline=None)
@given(k=st.integers(-9999, 9999))
def test_pct_equals_decimal_half_up(k: int) -> None:
    p = k / 10000
    expected = float((Decimal(k) / 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    assert pct(p) == expected


@settings(max_examples=400, deadline=None)
@given(k=st.integers(1, 9999))
def test_text_with_panel_value_passes_against_raw_fraction(k: int) -> None:
    """Tekst z wartością, którą pokazuje panel (`pct`), przechodzi walidator także wtedy,
    gdy w danych jest tylko surowy ułamek."""
    p = k / 10000
    assert number_problems(f"Szansa {shown(pct(p))}%.", facts(p)) == []


def test_old_binary_rounding_would_fail() -> None:
    """Mutacja: dawne `round(x * 100, 1)` daje wartość, którą walidator odrzuca."""
    bad = [k for k in range(1, 10000) if round(k / 10000 * 100, 1) != pct(k / 10000)]
    assert bad, "brak przypadku różnicującego"
    k = bad[0]
    old = round(k / 10000 * 100, 1)
    assert number_problems(f"Szansa {shown(old)}%.", facts(k / 10000)) != []


@settings(max_examples=200, deadline=None)
@given(r=st.floats(-0.9, 3.0, allow_nan=False))
def test_ret_pct_is_simple_return_rounded_half_up(r: float) -> None:
    simple = math.exp(r) - 1
    expected = float((Decimal(repr(simple)) * 100).quantize(Decimal("0.1"), ROUND_HALF_UP))
    assert ret_pct(r) == expected
