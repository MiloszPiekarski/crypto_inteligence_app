"""Ocena 0–100: jawne wagi, flagi, skan niepełny nigdy nie jest „czysty”."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from goatcash.onchain._impl.score import COMPONENTS, Inputs, load_weights, score

share = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)


def mk(
    v: list[float | None] | list[float],
    flags: tuple[str, ...] = (),
    reasons: tuple[str, ...] = (),
) -> Inputs:
    return Inputs(v[0], v[1], v[2], v[3], v[4], flags=flags, incomplete_reasons=reasons)


def clean(**kw: float | None) -> Inputs:
    base: dict[str, float | None] = dict.fromkeys(COMPONENTS, 0.0)
    base.update(kw)
    return Inputs(**base)  # type: ignore[arg-type]


def test_weights_file_is_explicit_and_uncalibrated() -> None:
    w = load_weights()
    assert abs(sum(w.weights.values()) - 1) < 1e-12
    assert set(w.weights) == set(COMPONENTS)
    assert w.calibrated is False  # dopóki nie ma kalibracji na historii (G18)


def test_weights_validation(tmp_path: Path) -> None:
    raw = json.loads(Path(load_weights.__defaults__[0]).read_text())  # type: ignore[index]
    raw["weights"]["fresh_wallets"] = 0.5
    p = tmp_path / "w.json"
    p.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="sumować"):
        load_weights(p)


def test_reference_values() -> None:
    assert score(clean()).score == 0
    assert score(clean()).band == "niskie"
    full = score(clean(**dict.fromkeys(COMPONENTS, 1.0)))
    assert full.score == 100
    assert full.band == "wysokie"
    # największy operator przy 15% podaży = połowa nasycenia 30% → 0,30 · 0,5 · 100 = 15
    s = score(clean(largest_operator=0.15))
    assert s.score == 15
    assert s.contributions["largest_operator"] == pytest.approx(15.0)


@given(st.lists(share, min_size=5, max_size=5), st.lists(share, min_size=5, max_size=5))
def test_monotonic_in_every_component(a: list[float], b: list[float]) -> None:
    lo = [min(x, y) for x, y in zip(a, b, strict=True)]
    hi = [max(x, y) for x, y in zip(a, b, strict=True)]
    s_lo = score(mk(lo))
    s_hi = score(mk(hi))
    assert 0 <= s_lo.score <= s_hi.score <= 100


@given(
    st.lists(st.one_of(st.none(), share), min_size=5, max_size=5),
    st.lists(st.text(min_size=1, max_size=10), max_size=2),
)
def test_incomplete_scan_is_never_low_risk(values: list[float | None], reasons: list[str]) -> None:
    s = score(mk(values, reasons=tuple(reasons)))
    if any(v is None for v in values) or reasons:
        assert s.band == "niepełny"
        assert not s.complete
        assert s.band != "niskie"
    else:
        assert s.complete


def test_hard_flags_raise_floor() -> None:
    s = score(
        clean(),
    )
    flagged = score(mk([0.0] * 5, flags=("mint_authority",)))
    assert s.score == 0
    assert flagged.score == 70
    assert flagged.band == "wysokie"
    with pytest.raises(ValueError, match="nieznane flagi"):
        score(mk([0.0] * 5, flags=("cos",)))
    with pytest.raises(ValueError, match="poza"):
        score(clean(top20_concentration=1.5))
