"""G19a: rozliczenie sygnału po świecach (ADR-0011, E19a pkt 7), przypadki policzone ręcznie."""

from __future__ import annotations

import math

import pytest

from goatcash.signals.api import HOUR_MS, ROUND_TRIP_COST, Bar, Position, settle

T = 1_765_000_800_000


def long_pos(**kw: object) -> Position:
    base: dict[str, object] = {
        "side": "long",
        "as_of_ms": T,
        "entry_low": 99.0,
        "entry_high": 100.0,
        "stop": 95.0,
        "target1": 105.0,
        "entry_valid_until_ms": T + 4 * HOUR_MS,
        "close_by_ms": T + 25 * HOUR_MS,
    }
    base.update(kw)
    return Position(**base)  # type: ignore[arg-type]


def bar(i: int, o: float, h: float, lo: float, c: float) -> Bar:
    return Bar(T + i * HOUR_MS, o, h, lo, c)


def test_entry_then_target() -> None:
    p = settle(
        long_pos(),
        [
            bar(0, 101, 101.5, 100.5, 101),
            bar(1, 101, 101, 99.5, 100),
            bar(2, 100, 106, 99.8, 105.5),
        ],
    )
    assert p.status == "closed_tp"
    assert p.entry_ms == T + HOUR_MS
    assert p.entry_price == 100.0  # otwarcie 101 poza strefą: limit na górnej granicy
    assert p.exit_ms == T + 3 * HOUR_MS
    assert p.net == pytest.approx(math.log(105 / 100) - ROUND_TRIP_COST, abs=1e-12)


def test_stop_before_target_in_same_bar() -> None:
    p = settle(long_pos(), [bar(0, 99.5, 107, 94, 100)])
    assert p.status == "closed_sl"
    assert p.entry_price == 99.5
    assert p.net == pytest.approx(math.log(95 / 99.5) - ROUND_TRIP_COST, abs=1e-12)


def test_invalidated_without_entry() -> None:
    bars = [bar(i, 103, 104, 102, 103) for i in range(6)]
    p = settle(long_pos(), bars)
    assert p.status == "invalidated"
    assert p.exit_ms == T + 4 * HOUR_MS
    assert p.net is None


def test_time_exit_at_close_by() -> None:
    bars = [bar(0, 99.5, 100, 99, 99.8)] + [bar(i, 100, 101, 99, 100.5) for i in range(1, 30)]
    p = settle(long_pos(), bars)
    assert p.status == "closed_time"
    assert p.exit_ms == T + 25 * HOUR_MS
    assert p.exit_price == 100.5
    assert p.net == pytest.approx(math.log(100.5 / 99.5) - ROUND_TRIP_COST, abs=1e-12)


def test_waits_without_enough_bars_and_is_idempotent() -> None:
    p = settle(long_pos(), [bar(0, 99.5, 100, 99, 99.8)])
    assert p.status == "open"
    again = settle(p, [bar(0, 99.5, 100, 99, 99.8), bar(1, 100, 106, 99, 105)])
    assert again.status == "closed_tp"
    assert settle(again, [bar(2, 50, 50, 1, 1)]) == again  # rozliczony się nie zmienia


def test_short_mirrors() -> None:
    pos = Position(
        side="short",
        as_of_ms=T,
        entry_low=100.0,
        entry_high=101.0,
        stop=105.0,
        target1=95.0,
        entry_valid_until_ms=T + 4 * HOUR_MS,
        close_by_ms=T + 25 * HOUR_MS,
    )
    p = settle(pos, [bar(0, 100.5, 101, 100, 100.2), bar(1, 100, 100, 94, 94.5)])
    assert p.status == "closed_tp"
    assert p.net == pytest.approx(-math.log(95 / 100.5) - ROUND_TRIP_COST, abs=1e-12)


def test_bars_before_decision_ignored() -> None:
    p = settle(long_pos(), [bar(-2, 99.5, 120, 80, 99.5), bar(0, 103, 104, 102, 103)])
    assert p.status == "active"


def test_gap_in_bars_waits_instead_of_skipping() -> None:
    """Recenzja, ustalenie 2: luka w świecach zatrzymuje rozliczenie (nie pomija stopu w luce)."""
    opened = settle(long_pos(), [bar(0, 99.5, 100, 99, 99.8)])
    assert opened.status == "open"
    assert settle(opened, [bar(0, 99.5, 100, 99, 99.8), bar(40, 100, 101, 99, 100)]) == opened
    # aktywny bez świecy zaczynającej się w as_of: czeka, nie unieważnia
    assert settle(long_pos(), [bar(10, 103, 104, 102, 103)]).status == "active"
