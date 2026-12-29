"""Raport tygodnia (BA8, część 5): doby, okazje liczone raz, zdania. Baza: `test_week_db.py`."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from goatcash.brain._impl.decision import ENTRY_VALID_MS
from goatcash.brain._impl.week import (
    AFTER_MS,
    DAY_MS,
    GAP_MS,
    HALVED,
    MINUTE_MS,
    REASONS,
    day_part,
    monday,
    outages,
    summary,
    text,
)

SRC = Path(__file__).resolve().parents[2] / "src" / "goatcash"
DAY = 20_000 * DAY_MS


def card(start: int, *codes: str, approved: bool = False, symbol: str = "ETH-USDT") -> Any:
    """Karta okazji, w którą wolno wejść od `start`."""
    reasons = [{"code": c, "text": "…"} for c in codes]
    late = "signal_age" in codes
    return {
        "exchange": "okx",
        "family": "breakout",
        "horizon": "1h",
        "order": {
            "symbol": symbol,
            "direction": "long",
            "valid_until_ms": start + ENTRY_VALID_MS,
        },
        "rejections": reasons if late or codes[:1] == ("regime",) else [],
        "approval": None
        if late or codes[:1] == ("regime",)
        else {"approved": approved, "vetoes": [] if approved else reasons},
    }


def body(equity: Any, cards: Any) -> str:
    cycle = {"input": {"guard": {"equity": equity}}, "output": {"cards": cards}}
    return json.dumps({"cycle": cycle})


def row(seq: int, at: int, *cards: Any, equity: Any = "10000") -> tuple[int, int, str]:
    return seq, at, body(equity, list(cards))


@given(st.integers(0, 4_102_444_800_000), st.integers(0, 520))
def test_week_starts_on_monday_utc(now: int, back: int) -> None:
    start = monday(now, back)
    if start >= 0:
        found = datetime.fromtimestamp(start / 1000, UTC)
        assert (found.weekday(), found.hour, found.minute, found.second) == (0, 0, 0, 0)
    assert monday(now, 0) <= now < monday(now, 0) + 7 * DAY_MS
    assert monday(now, 0) - start == back * 7 * DAY_MS


def test_chance_counts_once_with_the_accepting_minute() -> None:
    start = DAY + 10 * MINUTE_MS
    rows = [
        row(1, start - 1, card(start, "regime")),
        row(2, start + MINUTE_MS, card(start, approved=True)),
        row(3, start + 2 * MINUTE_MS, card(start, "coin_open")),
        row(4, start + 9 * MINUTE_MS, card(start, "signal_age", "coin_open")),
    ]
    (one,) = day_part(rows, DAY).chances
    assert (one.accepted, one.late, one.seq) == (True, False, 2)
    (one,) = day_part([rows[0], rows[2], rows[3]], DAY).chances
    assert (one.accepted, one.late, one.reasons, one.seq) == (False, False, ("coin_open",), 3)
    (one,) = day_part([rows[3]], DAY).chances  # mózg stał, gdy okazja była świeża
    assert (one.late, one.reasons) == (True, ())


@pytest.mark.parametrize("shift", [-1, 0, 1])
def test_midnight_chance_belongs_to_one_day(shift: int) -> None:
    """Okazję z okolic północy widać w cyklach obu dób, a liczy się w jednej."""
    start = DAY + DAY_MS + shift * MINUTE_MS
    rows = [row(i, start + (i - 1) * MINUTE_MS, card(start, "regime")) for i in range(4)]
    today, tomorrow = day_part(rows, DAY), day_part(rows, DAY + DAY_MS)
    assert [len(today.chances), len(tomorrow.chances)] == ([1, 0] if shift < 0 else [0, 1])
    assert len(today.minutes) + len(tomorrow.minutes) == len(rows)


def test_chance_seen_only_after_a_break_over_midnight_is_late_not_lost() -> None:
    start = DAY + DAY_MS - 5 * MINUTE_MS
    rows = [row(1, start + 55 * MINUTE_MS, card(start, "signal_age"))]
    assert [c.late for c in day_part(rows, DAY).chances] == [True]
    assert day_part(rows, DAY + DAY_MS).chances == ()
    assert ENTRY_VALID_MS <= AFTER_MS  # tak długo skaner powtarza okazję


def test_half_position_is_not_a_reason_to_refuse() -> None:
    (one,) = day_part([row(1, DAY, card(DAY, "class_half", "leverage", "size"))], DAY).chances
    assert one.reasons == ("leverage", "size")


BROKEN = [
    "{zepsuty",
    "[]",
    body("NaN", []),
    body("dużo", []),
    body(None, None),
    body("1", [{}]),
    body("1", ["x"]),
    body("1", [card(DAY) | {"order": {}}]),
]


@pytest.mark.parametrize("text_", BROKEN)
def test_broken_entry_is_counted_and_the_day_stays(text_: str) -> None:
    part = day_part([(1, DAY, text_), row(2, DAY + MINUTE_MS, equity="9990.5")], DAY)
    assert part.unreadable == 1
    assert len(part.minutes) == 2  # decyzja zapadła, choć jej nie odczytamy
    assert part.equity == (Decimal("9990.5"),) * 3


def test_every_reason_has_plain_words() -> None:
    """Nowy powód odmowy w silniku albo strażniku musi dostać nazwę w raporcie."""
    code = (SRC / "brain/_impl/decision.py").read_text(encoding="utf-8")
    code += (SRC / "bot_core/_impl/guard.py").read_text(encoding="utf-8")
    used = set(re.findall(r"Reason\(\s*\"(\w+)\"", code))
    used |= set(re.findall(r"^\s+\(\"(\w+)\", \"[^\"]+\", ", code, re.MULTILINE))  # limity `caps`
    assert {"regime", "leverage", "coin_open"} < used
    assert used - HALVED - {"signal_age", "no_opportunity", "all_rejected"} == set(REASONS)


def test_outages_include_both_ends() -> None:
    at = [100 * MINUTE_MS + i * MINUTE_MS for i in range(3)]
    start, end = at[0] - GAP_MS, at[-1] + GAP_MS
    assert outages(at, start, end) == []
    assert outages(at, start - 1, end + 1) == [
        {"from_ms": start - 1, "to_ms": at[0]},
        {"from_ms": at[-1], "to_ms": end + 1},
    ]
    assert outages([], 0, GAP_MS + 1) == [{"from_ms": 0, "to_ms": GAP_MS + 1}]


NOTHING: dict[str, Any] = {"found": 0, "reasons": []}
WEEK: dict[str, Any] = {
    "finished": True,
    "worked": 9_000,
    "expected": 10_080,
    "unreadable": 0,
    "owner": [{"kind": "stop", "count": 1}, {"kind": "cash", "count": 2}],
    "outages": [{"from_ms": 0, "to_ms": 61 * MINUTE_MS}, {"from_ms": 0, "to_ms": 1_020 * 60_000}],
    "found": 1_200,
    "accepted": 8,
    "refused": 1_100,
    "late": 92,
    "reasons": [{"code": "regime", "text": REASONS["regime"], "count": 700}],
    "result": {"trades": 7, "net": "-1012.30", "net_double_cost": "-1020.05", "warning": "x"},
    "equity": {"first": 10_000.0, "lowest": 8_950.5, "last": 9_000.004},
    "strategies": [{"name": "breakout/1h", "found": 3, "accepted": 1, "result": None}],
    "heard": 1_000,
    "agents": [{"agent": "trend", "supports": 1, "opposes": 2, "neutral": 3, "missing": 4}],
}


def test_sentences_carry_the_numbers_of_the_report() -> None:
    assert summary(WEEK) == [
        "Mózg podjął decyzję w 9 000 z 10 080 minut (89,3%).",
        "Przerwy dłuższe niż 5 minut: 2, razem 18 h 1 min.",
        "Znalezione okazje: 1 200. Przyjęte 8, odrzucone 1 100, zauważone za późno 92.",
        "Najczęstszy powód odmowy: strategia nie działa w takim stanie rynku "
        "(700 z 1 100 odrzuconych).",
        "Zakończone transakcje: 7, wynik po kosztach −1 012,30 USD, a przy kosztach ×2 "
        "−1 020,05 USD.",
        "To za mało transakcji (poniżej 100), średnia nic nie znaczy.",
        "Kapitał razem z otwartymi pozycjami: z 10 000,00 na 9 000,00 USD, najniżej 8 950,50 USD.",
        "Polecenia właściciela: zatrzymania 1, zmiany kapitału 2.",
        "Pieniądze są wirtualne, bez dowodu przewagi.",
    ]
    log = text(WEEK | {"summary": summary(WEEK)})
    assert "wybicie z zakresu 1h: okazje 3, przyjęte 1\n" in log
    assert "agent trend: za 1, przeciw 2, neutralny 3, bez danych 4\n" in log


def test_sentences_without_work_trades_or_a_readable_result() -> None:
    assert summary(WEEK | {"expected": 0}) == ["W tym tygodniu mózg nie pracował."]
    quiet = summary(WEEK | {"found": 0, "reasons": [], "outages": [], "equity": None})
    assert "Skanery nie znalazły żadnej okazji." in quiet
    assert not any("Przerwy" in s or "Kapitał" in s for s in quiet)
    # mózg stał albo wpisy są zepsute: brak okazji nic nie znaczy, a zaniżone sumy raport nazywa
    changes: list[dict[str, Any]] = [{"worked": 0}, {"unreadable": 4}]
    for change in changes:
        unsure = summary(WEEK | NOTHING | change)
        assert "Nie wiadomo, ile było okazji." in unsure
        assert not any("Skanery" in s for s in unsure)
    broken = "Nieczytelne wpisy w dzienniku: 4. Ich okazji tu nie ma."
    assert broken in summary(WEEK | {"unreadable": 4})
    assert broken in text(WEEK | {"summary": summary(WEEK | {"unreadable": 4})})
    assert any("nie da się odczytać" in s for s in summary(WEEK | {"result": None}))
    none = summary(WEEK | {"result": {"trades": 0}})
    assert "Żadna transakcja się w tym tygodniu nie zakończyła." in none
