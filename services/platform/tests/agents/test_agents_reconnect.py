"""Audyt 14.12.2026, D5: źródło świec predyktora sygnałów łączy się ponownie po zerwaniu."""

from __future__ import annotations

from typing import Any

import psycopg
import pytest

from goatcash.agents.__main__ import ReconnectingRefSource


class _Flaky:
    def __init__(self, fail: bool) -> None:
        self.fail = fail

    def pairs(self) -> list[str]:
        if self.fail:
            raise psycopg.OperationalError("połączenie zerwane")
        return ["BTC/USDT"]

    def ref_bars(self, pair: Any, *, close_until_ms: int, known_at_ms: int | None) -> list[Any]:
        return [(pair, close_until_ms, known_at_ms)]


def test_reconnects_once_after_dropped_connection() -> None:
    made: list[_Flaky] = []

    def make() -> _Flaky:
        made.append(_Flaky(fail=len(made) == 0))  # pierwsze połączenie już zerwane
        return made[-1]

    src = ReconnectingRefSource(make)
    assert src.pairs() == ["BTC/USDT"]
    assert len(made) == 2
    assert src.ref_bars("BTC/USDT", close_until_ms=5, known_at_ms=None) == [("BTC/USDT", 5, None)]
    assert len(made) == 2  # działające połączenie zostaje


def test_gives_up_after_second_failure() -> None:
    src = ReconnectingRefSource(lambda: _Flaky(fail=True))
    with pytest.raises(psycopg.OperationalError):
        src.pairs()
