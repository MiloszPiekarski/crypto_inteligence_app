"""Światła i pogoda na ekranie biurka (BA8, część 4) policzone z prawdziwych wpisów."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from test_decision_engine import CALM, CYCLE
from test_decision_engine import UP as ENGINE_UP
from test_feed import NOW
from test_service import World, _with_an_order  # pyright: ignore[reportPrivateUsage]

from goatcash.bot_core.api import (
    LOOSEN_DELAY_MS,
    LimitBook,
    Limits,
    MarketState,
    OpenPosition,
    approve,
)
from goatcash.brain._impl.journal import encode
from goatcash.brain._impl.ledger import State
from goatcash.brain._impl.overview import HOUR_MS, OFF, UNKNOWN, Hours, lights, weather
from goatcash.brain.api import Regime, decide_cycle

UP = replace(ENGINE_UP, known_ms=NOW)


@pytest.fixture
def state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> State:
    world = World(monkeypatch, tmp_path)
    _with_an_order(world)
    found = world.memory.last("shadow")
    assert found is not None
    return found


def given(market: MarketState = CALM, regime: Regime | None = UP) -> dict[str, Any]:
    doc = {"now_ms": NOW, "market": encode(market), "regime": encode(regime)}
    return json.loads(json.dumps(doc))


def lamps(state: State | None, last: dict[str, Any] | None, **more: Any) -> dict[str, str]:
    held, full = more.get("held", (False, "")), more.get("full", [])
    return {x["name"]: x["state"] for x in lights(last, state, NOW, held, full)}


ALL_OK = {"data": "ok", "regime": "ok", "exchange": "ok", "risk": "ok"}


def test_all_lights_are_green_in_a_calm_minute(state: State) -> None:
    assert lamps(state, given()) == ALL_OK


@pytest.mark.parametrize(
    ("market", "light"),
    [
        (replace(CALM, data_age_ms=None), "data"),
        (replace(CALM, data_age_ms=30_001), "data"),
        (replace(CALM, btc_move_15m=None), "data"),
        (replace(CALM, stablecoin_price=None), "data"),
        (replace(CALM, exchange_ok=False), "exchange"),
        (replace(CALM, exchange_ok=None), "exchange"),
    ],
)
def test_every_market_refusal_has_its_own_light(
    state: State, market: MarketState, light: str
) -> None:
    got = lamps(state, given(market))
    # awaria giełdy włącza też wyciszenie strażnika, więc gaśnie i światło ryzyka
    muted = {"risk": "bad"} if market.exchange_ok is False else {}
    assert got == ALL_OK | {light: "bad"} | muted


@pytest.mark.parametrize(
    "market",
    [replace(CALM, btc_move_15m=Decimal("0.051")), replace(CALM, stablecoin_price=Decimal("0.9"))],
)
def test_market_anomaly_stops_the_risk_light(state: State, market: MarketState) -> None:
    assert lamps(state, given(market)) == ALL_OK | {"risk": "bad"}


GUARDS: dict[str, dict[str, Any]] = {
    "wycena sprzed godziny": {"equity_at_ms": -HOUR_MS},
    "wczorajszy dzień": {"day": -1},
    "zatrzask dnia": {"daily_tripped": True},
    "obsunięcie": {"observation": True},
    "wyciszenie": {"anomaly_until_ms": HOUR_MS},
    "brak kapitału": {"equity": Decimal(0)},
}


@pytest.mark.parametrize("name", GUARDS)
def test_no_refusal_of_the_guard_hides_behind_green_lights(state: State, name: str) -> None:
    """Strażnik odmawia dobrej okazji → nie wszystkie światła są zielone."""
    at = state.times.at_ms
    relative = {"equity_at_ms": at, "day": state.guard.day, "anomaly_until_ms": at}
    change = {k: relative[k] + v if k in relative else v for k, v in GUARDS[name].items()}
    broken = replace(state, guard=replace(state.guard, **change))
    order = decide_cycle(CYCLE).cards[0].order
    answer = approve(
        replace(order, valid_until_ms=at + HOUR_MS, symbol="SOL-USDT"),
        positions=(),
        market=CALM,
        state=broken.guard,
        book=broken.book,
        now_ms=at,
    )
    assert not answer.approved
    assert lamps(broken, given()) == ALL_OK | {"risk": "bad"}


def test_a_full_side_is_not_green(state: State) -> None:
    """Limit rynku wyczerpany tylko na spadek: próbna okazja na wzrost by tego nie zobaczyła."""
    tenth = state.guard.equity / 10
    short = OpenPosition("BTC-USDT", "short", tenth, Decimal(0), Decimal(100), "majors")
    held = replace(state, desk=cast(Any, SimpleNamespace(positions=lambda: (short,))))
    assert lamps(held, given()) == ALL_OK | {"risk": "warn"}


def test_a_limit_full_to_the_last_crumb_is_not_green(state: State) -> None:
    """Strażnik zaokrągla pozycję w dół, więc limit rynku kończy na 99,96%. W resztkę nie mieści
    się żadne zlecenie, a okazja bez najmniejszej wielkości by się zmieściła."""
    cap = Limits().market_exposure * state.guard.equity

    def holding(share: str) -> State:
        long = OpenPosition(
            "BTC-USDT", "long", cap * Decimal(share), Decimal(0), Decimal(1), "majors"
        )
        return replace(state, desk=cast(Any, SimpleNamespace(positions=lambda: (long,))))

    assert lamps(holding("0.9996"), given()) == ALL_OK | {"risk": "warn"}
    assert lamps(holding("0.5"), given()) == ALL_OK


def test_stale_equity_names_the_position_only_when_there_is_one(state: State) -> None:
    old = replace(state.guard, equity_at_ms=state.times.at_ms - HOUR_MS)
    empty = cast(Any, SimpleNamespace(positions=lambda: ()))
    with_order = lights(given(), replace(state, guard=old), NOW, (False, ""), [])[-1]
    without = lights(given(), replace(state, guard=old, desk=empty), NOW, (False, ""), [])[-1]
    assert "otwartej pozycji" in with_order["text"]
    assert "otwartej pozycji" not in without["text"]
    assert with_order["state"] == without["state"] == "bad"


def test_old_or_foreign_regime_is_not_green(state: State) -> None:
    assert lamps(state, given(regime=replace(UP, known_ms=NOW - 2 * HOUR_MS)))["regime"] == "ok"
    old = replace(UP, known_ms=NOW - 2 * HOUR_MS - 1)
    assert lamps(state, given(regime=old))["regime"] == "bad"
    foreign = given()
    foreign["regime"]["name"] = "trend_up"
    assert lamps(state, foreign)["regime"] == "bad"


def test_age_at_the_limit_is_still_fine(state: State) -> None:
    assert lamps(state, given(replace(CALM, data_age_ms=30_000))) == ALL_OK


def test_unknown_and_shaky_regime(state: State) -> None:
    assert lamps(state, given(regime=None))["regime"] == "bad"
    assert lamps(state, given(regime=replace(UP, match=Decimal("0.89"))))["regime"] == "warn"
    assert lamps(state, given(regime=replace(UP, match=Decimal("0.90"))))["regime"] == "ok"


def test_risk_light(state: State) -> None:
    assert lamps(state, given(), held=(True, "stoi"))["risk"] == "bad"
    assert lamps(state, given(), full=["max_positions"])["risk"] == "warn"
    reduced = replace(state, book=LimitBook().reduce_risk(NOW))
    assert lamps(reduced, given())["risk"] == "warn"
    # złagodzenie limitu czeka 24 h: do tej pory światło pokazuje obowiązujący, a potem nowy
    later = LimitBook().request("leverage", 1, NOW).request("leverage", Limits().leverage, NOW)
    waiting = replace(state, book=later)
    assert lamps(waiting, given())["risk"] == "warn"
    after = lights(given(), waiting, NOW + LOOSEN_DELAY_MS, (False, ""), [])
    assert after[-1]["state"] == "ok"
    guard = replace(state.guard, peak=state.guard.equity / Decimal("0.89"))
    half = lights(given(), replace(state, guard=guard), NOW, (False, ""), [])[-1]
    assert (half["state"], "o połowę mniej" in half["text"]) == ("warn", True)


def test_dead_brain_says_nothing_about_now(state: State) -> None:
    assert set(lamps(state, None).values()) == {"unknown"}
    assert set(lamps(None, None).values()) == {"unknown"}


def test_weather_joins_hours_but_never_fills_a_gap() -> None:
    start = NOW // HOUR_MS * HOUR_MS
    names = [OFF, OFF, "range", "range", OFF, "range", UNKNOWN, "calm_up", "calm_up"]
    hours = [(start + (i - len(names) + 1) * HOUR_MS, n) for i, n in enumerate(names)]
    got = weather(hours, given(), NOW)
    parts = [(p["name"], (p["from_ms"] - start) // HOUR_MS + 8, p["to_ms"]) for p in got["history"]]
    assert [p[:2] for p in parts] == [
        ("range", 2),
        (OFF, 4),
        ("range", 5),
        (UNKNOWN, 6),
        ("calm_up", 7),
    ]
    assert parts[-1][2] == NOW  # bieżąca godzina kończy się teraz, a nie o pełnej
    assert got["now"]["since_ms"] == start - HOUR_MS
    assert not got["now"]["from_start"]
    assert {(a["family"], a["direction"]) for a in got["now"]["allowed"]} == {
        ("breakout", "long"),
        ("squeeze", "long"),
        ("carry", "long"),
        ("carry", "short"),
    }


def test_weather_now_comes_from_the_last_decision_only() -> None:
    hour = NOW // HOUR_MS * HOUR_MS
    assert weather([(hour, "calm_up")], None, NOW)["now"] is None
    assert weather([(hour, UNKNOWN)], given(regime=None), NOW)["now"] is None
    fresh = weather([(hour, "down")], given(), NOW)["now"]
    assert (fresh["name"], fresh["since_ms"]) == ("calm_up", hour)
    whole = weather([(hour, "calm_up")], given(), NOW)["now"]
    assert whole["from_start"]


def test_full_hour_is_not_a_gap() -> None:
    """Tuż po pełnej godzinie nowej decyzji jeszcze nie ma, a mózg działa."""
    top = NOW // HOUR_MS * HOUR_MS
    hours = [(top - 2 * HOUR_MS, "calm_up"), (top - HOUR_MS, "calm_up"), (top, OFF)]
    got = weather(hours, given(), top + 5_000)
    assert [p["name"] for p in got["history"]] == ["calm_up"]
    assert got["now"]["since_ms"] == top - 2 * HOUR_MS
    dead = weather(hours, None, top + 5_000)  # mózg stoi: przerwa zostaje przerwą
    assert [p["name"] for p in dead["history"]] == ["calm_up", OFF]


def test_name_from_another_version_is_unknown() -> None:
    foreign = given()
    foreign["regime"]["name"] = "trend_up"
    hour = NOW // HOUR_MS * HOUR_MS
    got = weather([(hour - HOUR_MS, "calm_up"), (hour, OFF)], foreign, NOW)
    assert got["now"] is None
    assert [p["name"] for p in got["history"]] == ["calm_up", UNKNOWN]


class Counting:
    """Baza, która pamięta, o jakie godziny ją pytano."""

    def __init__(self) -> None:
        self.asked: list[tuple[int, int]] = []

    def execute(self, _sql: str, span: tuple[float, float]) -> Counting:
        first, last = (int(x * 1000) for x in span)
        self.asked.append((first, last))
        self.rows = [
            (h, {"regime": {"name": "range"}} if h % (2 * HOUR_MS) else None)
            for h in range(first, last + 1, HOUR_MS)
        ]
        return self

    def fetchall(self) -> list[tuple[int, Any]]:
        return self.rows


def test_past_hours_are_read_once() -> None:
    db, hours = Counting(), Hours()
    top = NOW // HOUR_MS * HOUR_MS
    first = hours.read(db, top + 30_000)  # pyright: ignore[reportArgumentType]
    assert len(first) == 168
    # tuż po pełnej godzinie poprzednia jest jeszcze czytana drugi raz
    assert hours.read(db, top + 40_000) == first  # pyright: ignore[reportArgumentType]
    hours.read(db, top + 90_000)  # pyright: ignore[reportArgumentType]
    hours.read(db, top + HOUR_MS)  # pyright: ignore[reportArgumentType]
    assert [(last - start) // HOUR_MS for start, last in db.asked] == [167, 1, 1, 1]
    assert hours.read(db, top + HOUR_MS + 90_000) == Hours().read(  # pyright: ignore[reportArgumentType]
        Counting(),  # pyright: ignore[reportArgumentType]
        top + HOUR_MS + 90_000,
    )
