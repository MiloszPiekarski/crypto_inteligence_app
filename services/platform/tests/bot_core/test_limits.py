"""Limity strażnika: twarde granice, zaostrzenie od razu, poluzowanie po 24 h (G21a)."""

from __future__ import annotations

import copy
import pickle
from dataclasses import asdict, fields
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.bot_core.api import (
    CEILINGS,
    HIGHER_IS_SAFER,
    LOOSEN_DELAY_MS,
    LimitBook,
    LimitError,
    Limits,
    Pending,
)

D = Decimal
T0 = 1_800_000_000_000


def test_defaults_match_the_specification_table() -> None:
    x = Limits()
    assert (x.risk_per_trade, x.daily_loss) == (D("0.005"), D("0.02"))
    assert (x.drawdown_reduce, x.drawdown_stop) == (D("0.10"), D("0.15"))
    assert (x.coin_exposure, x.market_exposure, x.leverage) == (D("0.20"), D("1"), D("2"))
    assert (x.max_positions, x.min_volume_usd) == (5, D(20_000_000))
    assert (x.btc_move_15m, x.max_data_age_ms) == (D("0.05"), 30_000)
    assert LOOSEN_DELAY_MS == 24 * 3600 * 1000


def test_hard_ceilings_are_the_documented_ones() -> None:
    """Wartości z ADR-0014 (BA-8) wpisane tu na sztywno: zmiana granicy musi zmienić test."""
    expected = {
        "risk_per_trade": ("0", "0.02"),
        "open_risk": ("0", "0.05"),
        "daily_loss": ("0", "0.05"),
        "drawdown_reduce": ("0", "0.10"),
        "drawdown_stop": ("0", "0.15"),
        "coin_exposure": ("0", "0.50"),
        "group_exposure": ("0", "1"),
        "market_exposure": ("0", "2"),
        "leverage": ("0", "2"),
        "max_positions": ("0", "10"),
        "btc_move_15m": ("0", "0.05"),
        "depeg": ("0", "0.02"),
        "max_data_age_ms": ("0", "30000"),
        "max_equity_age_ms": ("0", "900000"),
        "min_volume_usd": ("20000000", "1000000000000000"),
        "min_listed_days": ("90", "100000"),
        "anomaly_cooldown_ms": ("900000", "604800000"),
    }
    assert dict(CEILINGS) == {k: (D(a), D(b)) for k, (a, b) in expected.items()}
    x = Limits()
    assert (x.open_risk, x.group_exposure, x.depeg) == (D("0.025"), D("0.40"), D("0.01"))
    assert (x.min_listed_days, x.max_equity_age_ms, x.anomaly_cooldown_ms) == (
        180,
        300_000,
        3_600_000,
    )


@pytest.mark.parametrize("bad", [0.005, "0.005", 1, None, True])
def test_limits_reject_wrong_types(bad: Any) -> None:
    with pytest.raises(LimitError):
        Limits(risk_per_trade=bad)


@pytest.mark.parametrize("bad", [5.0, "5", D(5), None, True])
def test_whole_number_limits_reject_wrong_types(bad: Any) -> None:
    with pytest.raises(LimitError):
        Limits(max_positions=bad)


@pytest.mark.parametrize("bad", ["abc", 0.5, True, None])
def test_requests_reject_wrong_types(bad: Any) -> None:
    with pytest.raises(LimitError):
        LimitBook().request("leverage", bad, T0)


def test_ceilings_and_pending_cannot_be_edited_in_place() -> None:
    with pytest.raises(TypeError):
        CEILINGS["leverage"] = (D(0), D(100))  # type: ignore[index]
    book = LimitBook().request("daily_loss", D("0.03"), T0)
    with pytest.raises(TypeError):
        book.pending[0] = book.pending[0]  # type: ignore[index]


def test_book_survives_copy_pickle_and_asdict() -> None:
    book = LimitBook().request("daily_loss", D("0.03"), T0)
    assert copy.deepcopy(book) == pickle.loads(pickle.dumps(book)) == book  # noqa: S301
    raw = asdict(book)
    back = LimitBook(
        Limits(**raw["active"]), tuple(Pending(**p) for p in raw["pending"]), raw["seen_ms"]
    )
    assert back == book


def test_clock_moved_back_does_not_shorten_the_wait() -> None:
    book = LimitBook().request("leverage", D(1), T0)
    book = book.request("daily_loss", D("0.05"), T0 - LOOSEN_DELAY_MS)
    assert book.at(T0).active.daily_loss == D("0.02")
    assert book.at(T0 + LOOSEN_DELAY_MS).active.daily_loss == D("0.05")
    # czas pamiętają też samo poluzowanie i odczyt
    for seen in (LimitBook().request("leverage", D(1), T0).at(T0 + 5), LimitBook().at(T0 + 5)):
        late = seen.request("daily_loss", D("0.05"), T0)
        assert late.pending[-1].effective_ms == T0 + 5 + LOOSEN_DELAY_MS
    loosened = LimitBook().request("daily_loss", D("0.03"), T0)
    assert loosened.request("open_risk", D("0.03"), 0).pending[-1].effective_ms >= (
        T0 + LOOSEN_DELAY_MS
    )


def test_reduce_risk_halves_at_once_and_returns_only_after_24h() -> None:
    book = LimitBook().request("coin_exposure", D("0.4"), T0).reduce_risk(T0)
    x = book.active
    assert (x.risk_per_trade, x.open_risk) == (D("0.0025"), D("0.0125"))
    assert (x.coin_exposure, x.group_exposure, x.market_exposure) == (D("0.1"), D("0.2"), D("0.5"))
    assert not book.pending  # oczekujące poluzowanie też znika
    back = book.request("risk_per_trade", D("0.005"), T0)
    assert back.active.risk_per_trade == D("0.0025")
    assert back.at(T0 + LOOSEN_DELAY_MS).active.risk_per_trade == D("0.005")


def test_requests_for_other_limits_stay_untouched() -> None:
    book = LimitBook().request("daily_loss", D("0.03"), T0).request("leverage", D(1), T0)
    book = book.request("risk_per_trade", D("0.01"), T0 + 1)
    later = book.at(T0 + LOOSEN_DELAY_MS).active
    assert (later.daily_loss, later.risk_per_trade, later.leverage) == (
        D("0.03"),
        D("0.005"),
        D(1),
    )


def test_every_limit_has_a_hard_ceiling() -> None:
    assert {f.name for f in fields(Limits)} == set(CEILINGS)
    assert set(CEILINGS) >= HIGHER_IS_SAFER


@pytest.mark.parametrize("name", sorted(CEILINGS))
def test_no_configuration_goes_past_the_hard_ceiling(name: str) -> None:
    low, high = CEILINGS[name]
    past = low - 1 if name in HIGHER_IS_SAFER else high + 1
    with pytest.raises(LimitError):
        LimitBook().request(name, past, T0)
    for bad in (D("NaN"), D("Infinity"), D(-1)):
        with pytest.raises(LimitError):
            LimitBook().request(name, bad, T0)


def test_tightening_is_immediate_and_loosening_waits_exactly_24h() -> None:
    book = LimitBook().request("risk_per_trade", D("0.002"), T0)
    assert book.active.risk_per_trade == D("0.002")
    book = book.request("risk_per_trade", D("0.01"), T0)
    assert book.active.risk_per_trade == D("0.002")
    assert book.at(T0 + LOOSEN_DELAY_MS - 1).active.risk_per_trade == D("0.002")
    assert book.at(T0 + LOOSEN_DELAY_MS).active.risk_per_trade == D("0.01")


def test_higher_is_safer_limits_go_the_other_way() -> None:
    book = LimitBook().request("min_volume_usd", D(50_000_000), T0)
    assert book.active.min_volume_usd == 50_000_000
    book = book.request("min_volume_usd", D(20_000_000), T0)
    assert book.active.min_volume_usd == 50_000_000
    assert book.at(T0 + LOOSEN_DELAY_MS).active.min_volume_usd == 20_000_000


def test_tightening_cancels_a_waiting_loosening() -> None:
    book = LimitBook().request("leverage", D(1), T0).request("leverage", D(2), T0)
    book = book.request("leverage", D("0.5"), T0 + 1000)
    assert not book.pending
    assert book.at(T0 + 2 * LOOSEN_DELAY_MS).active.leverage == D("0.5")


def test_repeating_or_changing_a_request() -> None:
    book = LimitBook().request("daily_loss", D("0.03"), T0)
    assert (
        book.request("daily_loss", D("0.03"), T0 + 1000).pending == book.pending
    )  # ten sam termin
    changed = book.request("daily_loss", D("0.05"), T0 + 1000)  # inna wartość: 24 h od nowa
    assert changed.at(T0 + LOOSEN_DELAY_MS).active.daily_loss == D("0.02")
    assert changed.at(T0 + 1000 + LOOSEN_DELAY_MS).active.daily_loss == D("0.05")


def test_drawdown_stop_can_always_be_tightened_below_the_reduce_level() -> None:
    assert LimitBook().request("drawdown_stop", D("0.05"), T0).active.drawdown_stop == D("0.05")


def test_unknown_and_fractional_values_are_rejected() -> None:
    with pytest.raises(LimitError):
        LimitBook().request("nie_ma", 1, T0)
    with pytest.raises(LimitError):
        LimitBook().request("max_positions", D("2.5"), T0)
    assert LimitBook().request("max_positions", 3, T0).active.max_positions == 3


@settings(max_examples=1000, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(sorted(CEILINGS)),
            st.integers(0, 100),
            st.integers(0, LOOSEN_DELAY_MS),
        ),
        max_size=12,
    )
)
def test_no_sequence_of_requests_loosens_within_24h_of_its_request(
    steps: list[tuple[str, int, int]],
) -> None:
    """Niezależny model: limit luźniejszy od startowego obowiązuje tylko wtedy, gdy co najmniej
    tak luźną wartość zgłoszono ≥ 24 h wcześniej."""
    book, now = LimitBook(), T0
    asked: list[tuple[str, Decimal, int]] = []
    for name, pct, wait in steps:
        now += wait
        before = book.at(now).active
        low, high = CEILINGS[name]
        value = low + (high - low) * pct / 100
        if isinstance(getattr(before, name), int):
            value = value.to_integral_value()
        asked.append((name, value, now))
        book = book.request(name, value, now)
        for key in CEILINGS:
            sign = -1 if key in HIGHER_IS_SAFER else 1
            new = sign * D(getattr(book.active, key))
            assert new <= sign * D(getattr(before, key)), key
            if new > sign * D(getattr(Limits(), key)):
                assert any(
                    n == key and sign * v >= new and now - at >= LOOSEN_DELAY_MS
                    for n, v, at in asked
                ), key
