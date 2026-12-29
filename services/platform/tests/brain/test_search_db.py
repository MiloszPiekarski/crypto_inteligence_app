"""Dziennik i pogoda czytane kontem `goatcash_desk` z prawdziwej bazy (BA8, część 4)."""

from __future__ import annotations

import json
import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, LiteralString
from uuid import uuid4

import psycopg
import pytest
from test_decision_engine import CALM, OPP, UP
from test_feed import NOW
from test_screen_db import (
    empty_ledger,
    urls,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)
from test_service import World, _prices, _with_an_order  # pyright: ignore[reportPrivateUsage]

from goatcash.brain._impl import screen as screen_module
from goatcash.brain._impl import search, service
from goatcash.brain._impl.journal import canonical, record
from goatcash.brain._impl.ledger import Row, decide, execute
from goatcash.brain._impl.live import MINUTE_MS, Skipped, Snapshot
from goatcash.brain.api import (
    BrainLedger,
    CycleInput,
    DeskScreen,
    Opportunity,
    ReduceRisk,
    Regime,
    SearchBusyError,
    Start,
    Stop,
    UnreadableEntryError,
)
from goatcash.http_api.brain_desk import BrainDecision, BrainDecisions, BrainDesk

pytestmark = pytest.mark.db
HOUR_MS = 60 * MINUTE_MS
DAY = (0, 25 * HOUR_MS)
_, START = execute("shadow", None, Start(Decimal(10_000), NOW))


def root_run(sql: LiteralString, args: tuple[Any, ...]) -> None:
    """Zmiana wpisu z pominięciem ochrony tabeli: tak czas ustawi tylko test."""
    admin = os.environ[service.URL_VAR].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(admin, autocommit=True) as root:
        root.execute("ALTER TABLE brain_ledger DISABLE TRIGGER USER")
        root.execute(sql, args)
        root.execute("ALTER TABLE brain_ledger ENABLE TRIGGER USER")


def times(rows: list[tuple[int, int]]) -> None:
    for seq, at in rows:
        root_run(
            "UPDATE brain_ledger SET created_at = to_timestamp(%s) WHERE seq = %s", (at / 1000, seq)
        )


@pytest.fixture
def day(
    urls: tuple[str, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> tuple[DeskScreen, list[Row]]:
    """Kilkanaście minut prawdziwej pętli: transakcja do celu, okazje, powtórki, cisza."""
    world = World(monkeypatch, tmp_path)
    _with_an_order(world)
    _prices(world, [101, 99, 99, 111, 111])
    same = replace(OPP, symbol="BTC-USDT", direction="short", stop=Decimal(105), decided_ms=NOW)

    def found(snap: Snapshot) -> tuple[tuple[Opportunity, ...], tuple[Skipped, ...]]:
        minute = (snap.now_ms - NOW) // MINUTE_MS
        new = replace(OPP, decided_ms=snap.now_ms - 5_000)
        return ((new, same) if minute < 5 else (same,) if minute < 8 else ()), ()

    monkeypatch.setattr(service, "opportunities", found)
    world.run(NOW + 14 * MINUTE_MS)
    brain = world.memory.brain()
    brain.stop(Stop("przerwa", "panel:5f0c", flatten=False, at_ms=0))
    brain.run(ReduceRisk("właściciel", 0))
    empty_ledger()
    with psycopg.connect(urls[0], autocommit=True) as conn:
        for row in world.memory.saved:
            BrainLedger(conn).append(row)
    times([(r.seq, r.seq * MINUTE_MS) for r in world.memory.saved])
    return DeskScreen.from_url(urls[1], None), world.memory.saved


def every_page(screen: DeskScreen, *question: Any) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    before: int | None = None
    while True:
        show, symbol = question
        got = BrainDecisions.model_validate(screen.decisions(*DAY, show, symbol, before))
        entries += [e.model_dump() for e in got.entries]
        if got.next is None:
            return entries
        assert before is None or got.next < before
        before = got.next


def cards(row: Row) -> list[dict[str, Any]]:
    """Okazje wpisu bez spóźnionych, policzone tu osobno."""
    if row.kind != "cycle":
        return []
    found = json.loads(row.body)["cycle"]["output"]["cards"]
    return [c for c in found if "signal_age" not in {r["code"] for r in c["rejections"]}]


@pytest.mark.parametrize("read", [1, 2, 7, 300])
def test_every_minute_is_there_once(
    day: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch, read: int
) -> None:
    screen, rows = day
    monkeypatch.setattr(search, "READ", read)
    got = every_page(screen, "all", None)
    cycles = [r for r in rows if r.kind == "cycle"]
    assert sum(e["minutes"] for e in got if e["kind"] == "cycle") == len(cycles)
    times_seen = [e["at_ms"] for e in got]
    assert times_seen == sorted(times_seen, reverse=True)
    assert all(e["reasons"] or e["chances"] for e in got if e["kind"] == "cycle")
    if read == 300:
        quiet = [e for e in got if e["kind"] == "cycle" and not e["chances"]]
        assert any(e["minutes"] > 1 and e["at_ms"] > e["from_ms"] for e in quiet)
        assert any("powtórki okazji" in e["reasons"][0] for e in quiet)


@pytest.mark.parametrize("read", [2, 300])
@pytest.mark.parametrize("symbol", [None, "ETH-USDT", "BTC-USDT", "SOL-USDT"])
def test_filters_match_the_ledger(
    day: tuple[DeskScreen, list[Row]],
    monkeypatch: pytest.MonkeyPatch,
    read: int,
    symbol: str | None,
) -> None:
    screen, rows = day
    monkeypatch.setattr(search, "READ", read)
    wanted = [
        (r.seq, c["order"]["symbol"], bool(c["approval"] and c["approval"]["approved"]))
        for r in rows
        for c in cards(r)
        if symbol in {None, c["order"]["symbol"]}
    ]
    for show in ("chances", "accepted", "all"):
        got = [
            (e["seq"], c["symbol"], c["accepted"])
            for e in every_page(screen, show, symbol)
            for c in e["chances"]
        ]
        assert Counter(got) == Counter(w for w in wanted if show != "accepted" or w[2]), show
    assert symbol == "SOL-USDT" or wanted


def test_events_show_what_happened_without_the_account(
    day: tuple[DeskScreen, list[Row]],
) -> None:
    screen, _ = day
    got = every_page(screen, "events", None)
    assert [e["kind"] for e in got] == ["reduce_risk", "stop", "prices", "start"]
    assert (got[0]["event"]["source"], got[1]["event"]["source"]) == ("server", "panel")
    assert "5f0c" not in json.dumps(got)
    (closed,) = got[2]["closed"]
    assert (closed["symbol"], closed["end"], round(closed["net"], 2)) == (
        "ETH-USDT",
        "target",
        49.79,
    )
    assert [e["kind"] for e in every_page(screen, "events", "ETH-USDT")] == ["prices"]
    assert every_page(screen, "events", "BTC-USDT") == []


def test_only_the_asked_period(day: tuple[DeskScreen, list[Row]]) -> None:
    screen, rows = day
    got = screen.decisions(3 * MINUTE_MS, 6 * MINUTE_MS, "all", None, None)
    inside = [r.seq for r in rows if 3 <= r.seq < 6 and r.kind == "cycle"]
    assert sum(e["minutes"] for e in got["entries"] if e["kind"] == "cycle") == len(inside)
    with pytest.raises(ValueError, match="25 h"):
        screen.decisions(0, 25 * HOUR_MS + 1, "all", None, None)


def test_one_decision_is_counted_again(
    day: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch
) -> None:
    screen, rows = day
    row = next(r for r in rows if any(c["approval"] for c in cards(r)))

    def shown() -> dict[str, Any]:
        return BrainDecision.model_validate(screen.decision(row.seq)).model_dump()

    first = shown()
    assert (first["replay"], first["digest"]) == ("same", row.digest)
    assert first["cards"][0]["text"]
    assert first["equity"] > 0
    monkeypatch.setattr(search, "engine_id", lambda: "inny")
    other = shown()
    assert (other["replay"], other["cards"][0]["text"]) == ("other_version", None)
    monkeypatch.undo()
    forged = json.loads(row.body)
    forged["cycle"]["output"]["cards"][0]["approval"] = None
    forged["cycle"]["output"]["cards"][0]["rejections"] = [{"code": "x", "text": "inny powód"}]
    root_run("UPDATE brain_ledger SET body = %s WHERE seq = %s", (json.dumps(forged), row.seq))
    changed = shown()
    assert (changed["replay"], changed["cards"][0]["text"]) == ("different", None)
    assert screen.decision(10**9) is None
    assert screen.decision(1) is None  # wpis początkowy nie jest decyzją


def change(seq: int, body: str) -> None:
    root_run("UPDATE brain_ledger SET body = %s WHERE seq = %s", (body, seq))


def test_changed_entry_never_passes_for_the_same(day: tuple[DeskScreen, list[Row]]) -> None:
    """Zmiana poza samą decyzją, spójnie przeliczona decyzja i podmieniona nazwa silnika."""
    screen, rows = day
    row = next(r for r in rows if any(c["approval"] for c in cards(r)))
    cash = json.loads(row.body)
    cash["desk"]["cash"] = "999999"
    engine = json.loads(row.body)
    engine["cycle"]["engine"] = "inny"
    again = json.loads(row.body)
    before = CycleInput(
        NOW, UP, replace(CALM, btc_move_15m=Decimal("0.02")), START.guard, START.book, (), (OPP,)
    )
    again["cycle"] = json.loads(record(before).text)
    for forged in (cash, engine, again):
        assert canonical(forged) != row.body
        change(row.seq, canonical(forged))
        got = BrainDecision.model_validate(screen.decision(row.seq))
        assert got.replay == "different"
        assert all(c.text is None for c in got.cards)
    change(row.seq, row.body)
    assert BrainDecision.model_validate(screen.decision(row.seq)).replay == "same"


def test_one_broken_entry_does_not_take_the_day(day: tuple[DeskScreen, list[Row]]) -> None:
    screen, rows = day
    whole = sum(e["minutes"] for e in every_page(screen, "all", None))
    with_cards = [r for r in rows if cards(r)]
    cut, foreign = with_cards[0], with_cards[1]
    change(cut.seq, cut.body[:-20])
    doc = json.loads(foreign.body)
    del doc["cycle"]["output"]["cards"][0]["family"]
    change(foreign.seq, canonical(doc))
    for show in ("all", "chances"):
        got = every_page(screen, show, None)
        assert {e["seq"] for e in got if e["kind"] == "unreadable"} == {cut.seq, foreign.seq}
        assert show != "all" or sum(e["minutes"] for e in got) == whole
    for seq in (cut.seq, foreign.seq):
        with pytest.raises(UnreadableEntryError):
            screen.decision(seq)


def test_broken_entry_leaves_the_screen_with_the_buttons(
    day: tuple[DeskScreen, list[Row]],
) -> None:
    screen, rows = day
    now = int(time.time() * 1000)
    times([(r.seq, now - (len(rows) - r.seq) * 1000) for r in rows])
    whole = BrainDesk.model_validate(screen.read(), from_attributes=True)
    cut, foreign = [r for r in rows if cards(r)][:2]
    change(cut.seq, cut.body[:-20])
    doc = json.loads(foreign.body)
    del doc["cycle"]["output"]["cards"][0]["family"]
    change(foreign.seq, canonical(doc))
    got = BrainDesk.model_validate(screen.read(), from_attributes=True)
    assert got.status == whole.status
    assert whole.chances
    assert got.chances  # pozostałe okazje zostają


@pytest.mark.parametrize("broken", ["ucięty", "bez nazwy", "napis"])
def test_broken_last_entry_of_a_past_hour_is_an_unknown_state(
    day: tuple[DeskScreen, list[Row]], broken: str
) -> None:
    screen, rows = day
    now = int(time.time() * 1000)
    past = next(r for r in rows if cards(r))
    times(
        [
            (r.seq, now - 2 * HOUR_MS if r.seq <= past.seq else now - (len(rows) - r.seq) * 100)
            for r in rows
        ]
    )
    doc = json.loads(past.body)
    doc["cycle"]["input"]["regime"] = {} if broken == "bez nazwy" else "calm_up"
    change(past.seq, past.body[:-20] if broken == "ucięty" else canonical(doc))
    # ostatnia decyzja tamtej godziny to zepsuty wpis
    got = BrainDesk.model_validate(screen.read(), from_attributes=True)
    assert got.weather.history[0].name == "unknown"


def test_midnight_belongs_to_one_day(day: tuple[DeskScreen, list[Row]]) -> None:
    screen, rows = day
    edge = next(r.seq for r in rows if r.seq > 5 and r.kind == "cycle")
    split = edge * MINUTE_MS  # ta decyzja zapadła dokładnie o północy
    first = screen.decisions(0, split, "all", None, None)["entries"]
    second = screen.decisions(split, 25 * HOUR_MS, "all", None, None)["entries"]
    assert max(e["seq"] for e in first) < edge
    assert min(e["from_ms"] for e in second) == split
    minutes = sum(e["minutes"] for e in (*first, *second) if e["kind"] == "cycle")
    assert minutes == sum(r.kind == "cycle" for r in rows)


def test_quiet_minutes_do_not_hide_a_break(day: tuple[DeskScreen, list[Row]]) -> None:
    screen, rows = day
    whole = every_page(screen, "all", None)
    quiet = next(e for e in whole if e["minutes"] > 2)
    # druga połowa ciszy pięć minut z sekundą później: mózg w tym czasie nie działał
    late = [
        (r.seq, r.seq * MINUTE_MS + 4 * MINUTE_MS + 1000) for r in rows if r.seq >= quiet["seq"]
    ]
    times(late)
    split = every_page(screen, "all", None)
    assert len(split) == len(whole) + 1
    assert sum(e["minutes"] for e in split) == sum(e["minutes"] for e in whole)


def test_clock_going_back_loses_nothing(
    day: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch
) -> None:
    screen, rows = day
    monkeypatch.setattr(search, "READ", 2)
    times([(r.seq, (r.seq if r.seq % 3 else r.seq - 2) * MINUTE_MS + 1) for r in rows])
    got = every_page(screen, "all", None)
    seqs = [e["seq"] for e in got]
    assert seqs == sorted(set(seqs), reverse=True)
    assert sum(e["minutes"] for e in got if e["kind"] == "cycle") == sum(
        r.kind == "cycle" for r in rows
    )


def test_search_leaves_connections_for_the_stop_button(
    day: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Konto ma 4 połączenia: osiem szukań naraz nie może zablokować zatrzymania."""
    screen, _ = day
    monkeypatch.setattr(screen_module, "SEARCH_WAIT_S", 0.05)
    inside, go = threading.Event(), threading.Event()

    def slow(*_: Any) -> dict[str, Any]:
        inside.set()
        assert go.wait(20)
        return {"entries": [], "next": None}

    monkeypatch.setattr(screen_module, "page", slow)
    with ThreadPoolExecutor(8) as pool:
        first = pool.submit(screen.decisions, *DAY, "all", None, None)
        assert inside.wait(20)
        others = [pool.submit(screen.decisions, *DAY, "all", None, None) for _ in range(7)]
        busy = [f.exception(20) for f in others]
        with pytest.raises(SearchBusyError):
            screen.decision(5)
        screen.ask("stop", uuid4())
        go.set()
        assert first.result(20) == {"entries": [], "next": None}
    assert all(isinstance(e, SearchBusyError) for e in busy)
    assert screen.decisions(*DAY, "all", None, None)["next"] is None  # blokada zwolniona


def test_weather_from_the_ledger(
    urls: tuple[str, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Godziny z bazy: liczy się ostatnia decyzja godziny, a przerwa zostaje przerwą."""
    empty_ledger()
    top = NOW // HOUR_MS * HOUR_MS
    now = top + 30 * MINUTE_MS
    monkeypatch.setattr(screen_module, "_NOW", f"SELECT {now}::bigint")
    screen = DeskScreen.from_url(urls[1], None)
    calm = replace(UP, known_ms=top)
    steps: list[tuple[int, Regime | None]] = [
        (top - 5 * HOUR_MS, replace(calm, name="range")),
        (top - 5 * HOUR_MS + MINUTE_MS, replace(calm, name="down")),
        (top - 2 * HOUR_MS, None),
        (top - 1, calm),
        (now, calm),
    ]
    with psycopg.connect(urls[0], autocommit=True) as conn:
        ledger = BrainLedger(conn)
        row, state = execute("shadow", None, Start(Decimal(10_000), top - 5 * HOUR_MS))
        ledger.append(row)
        for at, regime in steps:
            given = CycleInput(at, regime, CALM, state.guard, state.book, (), ())
            row, state, _ = decide(state, given)
            ledger.append(row)
    times([(1, top - 5 * HOUR_MS), *((i, at) for i, (at, _) in enumerate(steps, 2))])
    for _ in range(2):  # drugi odczyt bierze minione godziny z pamięci
        got = BrainDesk.model_validate(screen.read(), from_attributes=True).model_dump()
        assert [
            (p["name"], (p["from_ms"] - top) / HOUR_MS, (p["to_ms"] - top) / HOUR_MS)
            for p in got["weather"]["history"]
        ] == [("down", -5, -4), ("off", -4, -2), ("unknown", -2, -1), ("calm_up", -1, 0.5)]
        assert got["weather"]["now"]["since_ms"] == top - HOUR_MS
        assert {x["name"]: x["state"] for x in got["lights"]}["regime"] == "ok"
    # dziennik założony od nowa: pogoda z poprzedniego nie może zostać w pamięci ekranu
    empty_ledger()
    with psycopg.connect(urls[0], autocommit=True) as conn:
        ledger = BrainLedger(conn)
        row, state = execute("shadow", None, Start(Decimal(10_000), top))
        ledger.append(row)
        given = CycleInput(now, calm, CALM, state.guard, state.book, (), ())
        ledger.append(decide(state, given)[0])
    times([(1, top), (2, now)])
    new = BrainDesk.model_validate(screen.read(), from_attributes=True)
    assert [p.name for p in new.weather.history] == ["calm_up"]
