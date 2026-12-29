"""Raport tygodnia kontem `goatcash_desk` z prawdziwej bazy: liczby = niezależne przeliczenie
z dziennika. Marker `db` (Docker)."""

from __future__ import annotations

import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, LiteralString

import psycopg
import pytest
from test_decision_engine import OPP
from test_screen_db import (
    empty_ledger,
    rewrite,
    urls,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)
from test_search_db import root_run, times
from test_service import World, _prices, _with_an_order  # pyright: ignore[reportPrivateUsage]

from goatcash.brain._impl import screen as screen_module
from goatcash.brain._impl import service, week_cli
from goatcash.brain._impl import week as week_module
from goatcash.brain._impl.ledger import Row
from goatcash.brain._impl.live import MINUTE_MS, Skipped, Snapshot
from goatcash.brain._impl.service import Result, hear_team
from goatcash.brain._impl.store import save_team
from goatcash.brain._impl.week import DAY_MS, monday
from goatcash.brain.api import BrainLedger, DeskScreen, Opportunity, Stop
from goatcash.http_api.brain_desk import BrainWeek

pytestmark = pytest.mark.db
MONDAY = monday(20_010 * DAY_MS, 0)
START = MONDAY - 7 * MINUTE_MS + 2_000  # transakcja kończy się przed północą, praca idzie dalej
STOPPED = MONDAY + 12 * MINUTE_MS
NO_VOICES: LiteralString = """
ALTER TABLE brain_evidence DISABLE TRIGGER USER;
DELETE FROM brain_evidence;
ALTER TABLE brain_evidence ENABLE TRIGGER USER"""


def moment(row: Row) -> int:
    doc = json.loads(row.body)
    return doc["cycle"]["input"]["now_ms"] if row.kind == "cycle" else doc["command"]["at_ms"]


@pytest.fixture
def screen(
    urls: tuple[str, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> tuple[DeskScreen, list[Row]]:
    """Prawdziwa pętla przez granicę tygodnia, z głosami agentów i zatrzymaniem na końcu."""
    world = World(monkeypatch, tmp_path)
    world.ex.now = START
    _with_an_order(world)
    _prices(world, [101, 99, 99, 111, 111])
    same = replace(OPP, symbol="BTC-USDT", direction="short", stop=Decimal(105), decided_ms=START)

    # tę mózg widzi pierwszy raz dopiero po ośmiu minutach
    missed = replace(OPP, symbol="BTC-USDT", decided_ms=MONDAY + 1_000)

    def found(snap: Snapshot) -> tuple[tuple[Opportunity, ...], tuple[Skipped, ...]]:
        new = replace(OPP, decided_ms=snap.now_ms - 5_000)
        if snap.now_ms > MONDAY + 8 * MINUTE_MS:
            return (same, missed), ()
        return ((new, same) if snap.now_ms < MONDAY + 4 * MINUTE_MS else (same,)), ()

    heard: list[tuple[Any, Any, Any]] = []
    monkeypatch.setattr(service, "save_team", lambda _conn, *rest: heard.append(rest))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr(service, "recent_news", lambda *_: ())  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr(service, "recent_daily", lambda _conn: {})  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr(service, "opportunities", found)

    def team(conn: psycopg.Connection, result: Result) -> None:
        hear_team(conn, result, tmp_path)

    world.team = team
    world.run(MONDAY + 11 * MINUTE_MS)
    world.memory.brain().stop(Stop("przerwa", "właściciel", flatten=False, at_ms=0))
    empty_ledger()
    with psycopg.connect(urls[0], autocommit=True) as conn:
        for row in world.memory.saved:
            BrainLedger(conn).append(row)
        for entry, evidence, latest in heard:
            save_team(conn, entry, evidence, latest)
    times([(r.seq, moment(r)) for r in world.memory.saved])
    return DeskScreen.from_url(urls[1], None), world.memory.saved


def at(monkeypatch: pytest.MonkeyPatch, now_ms: int) -> None:
    monkeypatch.setattr(screen_module, "_NOW", f"SELECT {now_ms}::bigint")


def read(screen: DeskScreen, back: int) -> dict[str, Any]:
    """Odczyt po przejściu przez schemat odpowiedzi API."""
    return json.loads(BrainWeek.model_validate(screen.week(back)).model_dump_json())


def by_hand(rows: list[Row], start: int, end: int) -> dict[str, Any]:
    """To samo policzone osobno: jedna okazja = jej karta z minuty przyjęcia albo odmowa."""
    last: dict[Any, tuple[bool, list[str]]] = {}
    late: set[Any] = set()
    minutes = 0
    for row in rows:
        if row.kind != "cycle":
            continue
        cycle = json.loads(row.body)["cycle"]
        minutes += start <= cycle["input"]["now_ms"] < end
        for c in cycle["output"]["cards"]:
            until = c["order"]["valid_until_ms"]
            if not start <= until - 60 * MINUTE_MS < end:
                continue
            key = (c["order"]["symbol"], c["order"]["direction"], until)
            codes = [r["code"] for r in c["rejections"]]
            if "signal_age" in codes:
                late.add(key)
                continue
            yes = c["approval"] is not None and c["approval"]["approved"]
            why = codes or [v["code"] for v in c["approval"]["vetoes"]]
            if key not in last or not last[key][0]:
                last[key] = (yes, [] if yes else why)
    return {
        "worked": minutes,
        "found": len(last.keys() | late),
        "accepted": sum(yes for yes, _ in last.values()),
        "refused": sum(not yes for yes, _ in last.values()),
        "late": len(late - last.keys()),
        "reasons": dict(Counter(r for _, why in last.values() for r in why)),
    }


def test_two_weeks_match_the_ledger(
    screen: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, rows = screen
    now = MONDAY + 60 * MINUTE_MS
    at(monkeypatch, now)
    this, before = read(desk, 0), read(desk, 1)
    for got, start, end in ((this, MONDAY, now), (before, MONDAY - 7 * DAY_MS, MONDAY)):
        assert got["from_ms"] == start
        shown = {k: got[k] for k in ("worked", "found", "accepted", "refused", "late")}
        shown["reasons"] = {r["code"]: r["count"] for r in got["reasons"]}
        assert shown == by_hand(rows, start, end)
        assert sum(s["found"] for s in got["strategies"]) == got["found"]
        assert got["unreadable"] == 0
    assert (this["finished"], before["finished"]) == (False, True)
    assert (this["late"], before["late"]) == (1, 0)
    assert min(this["refused"], before["accepted"], before["refused"]) > 0

    # transakcja skończyła się w poprzednim tygodniu, więc tylko tam jest jej wynik
    assert (before["result"]["trades"], before["result"]["net"]) == (1, 49.79)
    assert (before["best"]["net"], before["best"]["end"], before["worst"]) == (
        49.79,
        "target",
        None,
    )
    assert (this["result"]["trades"], this["best"], this["worst"]) == (0, None, None)
    assert this["result"]["open_positions"] == 0
    assert before["equity"]["first"] == 10_000
    assert this["equity"]["last"] == 10_049.79

    # praca: poprzedni tydzień liczy się od startu mózgu, a w tym mózg stanął po zatrzymaniu
    assert before["since_ms"] == START
    assert (before["expected"], before["outages"]) == (7, [])
    assert this["expected"] == 60
    (gap,) = this["outages"]
    assert gap["to_ms"] == now
    assert gap["from_ms"] < STOPPED
    assert this["owner"] == [{"kind": "stop", "count": 1}]
    assert before["owner"] == []


def test_team_counts_match_the_votes(
    screen: tuple[DeskScreen, list[Row]],
    urls: tuple[str, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    desk, _ = screen
    at(monkeypatch, MONDAY + 60 * MINUTE_MS)
    got = read(desk, 0)
    assert 0 < got["heard"] <= got["accepted"] + got["refused"]
    assert len(got["agents"]) == 15
    for a in got["agents"]:  # każdy agent przy każdej ocenionej okazji: głos albo brak danych
        assert a["supports"] + a["opposes"] + a["neutral"] + a["missing"] == got["heard"]
    with psycopg.connect(urls[1]) as conn:
        bodies = [b for (b,) in conn.execute("SELECT body FROM brain_evidence")]
    spoken = {v["agent"] for b in bodies for v in b["votes"]}
    assert {a["agent"] for a in got["agents"] if a["missing"] < got["heard"]} <= spoken


def test_finished_days_are_read_once_and_stay_the_same(
    screen: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, _ = screen
    asked: list[int] = []
    real = week_module.day_part

    def counted(rows: Any, day_ms: int) -> Any:
        asked.append(day_ms)
        return real(rows, day_ms)

    monkeypatch.setattr(week_module, "day_part", counted)
    settled = MONDAY + week_module.SETTLED_MS
    at(monkeypatch, settled - 1)  # do tej chwili niedziela mogła jeszcze dostać okazję
    first = read(desk, 1)
    assert read(desk, 1) == first
    assert asked.count(MONDAY - DAY_MS) == 2
    at(monkeypatch, settled)
    assert read(desk, 1) == first == read(desk, 1)
    assert asked.count(MONDAY - DAY_MS) == 3
    # dziennik od nowa, z tym samym numerem ostatniego wpisu: pamięć nie może go udawać
    root_run(NO_VOICES, ())
    root_run("UPDATE brain_ledger SET digest = md5(digest) || md5(digest)", ())
    root_run(
        "DELETE FROM brain_ledger WHERE kind = 'cycle' AND created_at < to_timestamp(%s)",
        (MONDAY / 1000,),
    )
    again = read(desk, 1)
    assert again["worked"] == 0
    assert again == read(DeskScreen(desk._connect), 1)  # pyright: ignore[reportPrivateUsage]


def test_search_gets_in_between_the_days(
    screen: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pierwszy raport tygodnia liczy kilka dób; dziennik nie może na niego czekać do końca."""
    desk, _ = screen
    at(monkeypatch, MONDAY + 6 * DAY_MS)
    monkeypatch.setattr(screen_module, "TURN_S", 0.2)
    monkeypatch.setattr(screen_module, "SEARCH_WAIT_S", 1.0)
    real, days = week_module.day_part, list[int]()

    def slow(rows: Any, day_ms: int) -> Any:
        days.append(day_ms)
        time.sleep(0.4)
        return real(rows, day_ms)

    monkeypatch.setattr(week_module, "day_part", slow)
    with ThreadPoolExecutor(1) as pool:
        report = pool.submit(desk.week, 0)
        while not days:
            time.sleep(0.01)
        desk.decisions(MONDAY, MONDAY + DAY_MS, "all", None, None)
        assert not report.done()
        assert report.result()["found"] > 0
    assert len(days) == 6  # pięć zakończonych dób i ta, która trwa


def test_broken_entry_and_an_empty_week(
    screen: tuple[DeskScreen, list[Row]], monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, rows = screen
    at(monkeypatch, MONDAY + 60 * MINUTE_MS)
    whole = read(desk, 0)
    broken = [r for r in rows if r.kind == "cycle" and moment(r) >= MONDAY][-1]
    rewrite(broken.seq, "{zepsuty")
    got = read(desk, 0)
    assert (got["unreadable"], got["worked"]) == (1, whole["worked"])
    old = read(desk, 5)
    assert (old["expected"], old["found"], old["equity"]) == (0, 0, None)
    assert old["result"]["trades"] == 0  # późniejsze transakcje nie wchodzą do starego tygodnia
    assert old["summary"] == ["W tym tygodniu mózg nie pracował."]


def test_command_prints_the_same_report(
    screen: tuple[DeskScreen, list[Row]],
    urls: tuple[str, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    desk, _ = screen
    at(monkeypatch, MONDAY + 60 * MINUTE_MS)
    monkeypatch.setenv(week_cli.URL_VAR, urls[1])
    assert week_cli.week_from_args(["--back", "1"]) == 0
    out = capsys.readouterr().out
    assert all(line in out for line in read(desk, 1)["summary"])
    monkeypatch.setenv(week_cli.URL_VAR, "postgresql://tajne@127.0.0.1:1/x")
    assert week_cli.week_from_args([]) == 2
    assert "tajne" not in capsys.readouterr().err
    monkeypatch.delenv(week_cli.URL_VAR)
    assert week_cli.week_from_args([]) == 2
    with pytest.raises(SystemExit):
        week_cli.week_from_args(["--back", "-1"])
