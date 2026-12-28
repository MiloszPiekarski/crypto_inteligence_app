"""Ekran biurka na prawdziwej bazie kontem `goatcash_desk` (BA8): liczby na ekranie są tymi
z dziennika. Marker `db` (Docker)."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, LiteralString
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from staging_db_account import writer_account
from test_decision_engine import CALM, OPP
from test_feed import NOW
from test_service import World, _prices, _with_an_order, late_funding  # pyright: ignore[reportPrivateUsage]
from testcontainers.community.postgres import PostgresContainer

from goatcash.brain._impl import screen as screen_module
from goatcash.brain._impl import service
from goatcash.brain._impl.live import MINUTE_MS, Skipped, Snapshot
from goatcash.brain._impl.owner import restore_limits, run_requests
from goatcash.brain._impl.screen import (
    _CHANCES,  # pyright: ignore[reportPrivateUsage]
    DOWN_AFTER_MS,
    Limit,
    _chances,  # pyright: ignore[reportPrivateUsage]
    _money,  # pyright: ignore[reportPrivateUsage]
    nearly_full,
    status_of,
    used_limits,
)
from goatcash.brain._impl.service import Result, hear_team
from goatcash.brain._impl.store import save_team
from goatcash.brain.api import (
    AlreadyWaitingError,
    Brain,
    BrainLedger,
    CycleInput,
    DeskScreen,
    Opportunity,
    ReduceRisk,
    Start,
    Stop,
    TooOftenError,
)
from goatcash.http_api.brain_desk import BrainDesk

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)


@pytest.fixture(scope="module")
def urls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, str]]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ[service.URL_VAR] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        folder = tmp_path_factory.mktemp("screen")
        yield writer_account(url, folder, "brain"), writer_account(url, folder, "desk")


def empty_ledger() -> None:
    admin = os.environ[service.URL_VAR].replace("postgresql+psycopg://", "postgresql://")
    tables: tuple[LiteralString, ...] = ("brain_ledger", "brain_evidence", "brain_requests")
    with psycopg.connect(admin, autocommit=True) as root:
        for table in tables:
            root.execute(f"ALTER TABLE {table} DISABLE TRIGGER USER")
        root.execute(f"TRUNCATE {', '.join(tables)}")
        for table in tables:
            root.execute(f"ALTER TABLE {table} ENABLE TRIGGER USER")


def rewrite(seq: int, body: str) -> None:
    admin = os.environ[service.URL_VAR].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(admin, autocommit=True) as root:
        root.execute("ALTER TABLE brain_ledger DISABLE TRIGGER USER")
        root.execute("UPDATE brain_ledger SET body = %s WHERE seq = %s", (body, seq))
        root.execute("ALTER TABLE brain_ledger ENABLE TRIGGER USER")


def accepted(card: dict[str, Any]) -> bool:
    return card["approval"] is not None and card["approval"]["approved"]


def shown(screen: DeskScreen) -> dict[str, Any]:
    """Odczyt po przejściu przez schemat odpowiedzi API."""
    return json.loads(
        BrainDesk.model_validate(screen.read(), from_attributes=True).model_dump_json()
    )


def once_each(chances: list[dict[str, Any]], world: World, conn: psycopg.Connection) -> None:
    """Każda okazja raz, a cykle z samymi spóźnionymi nie zajmują miejsca w odczycie."""
    cycles = [json.loads(r.body)["cycle"] for r in world.memory.saved if r.kind == "cycle"]
    cards = [(c["input"]["now_ms"], x) for c in reversed(cycles) for x in c["output"]["cards"]]
    new = [(at, accepted(x)) for at, x in cards if x["order"]["symbol"] == "ETH-USDT"]
    same = [at for at, x in cards if x["order"]["symbol"] == "BTC-USDT"]
    in_time = [at for at in same if at - NOW <= 3 * MINUTE_MS]
    assert len(same) > len(in_time) > 1
    assert [(c["at_ms"], c["accepted"]) for c in chances if c["symbol"] == "ETH-USDT"] == new
    assert new[-1][1]  # pierwsza okazja była przyjęta
    assert [c["at_ms"] for c in chances if c["symbol"] == "BTC-USDT"] == in_time[:1]
    times = [c["at_ms"] for c in chances]
    assert times == sorted(times, reverse=True)
    assert all(c["accepted"] or c["reasons"] for c in chances)
    read = [json.loads(body)["cycle"]["input"]["now_ms"] for _, body in conn.execute(_CHANCES)]
    assert read == [at for at, _ in new]


def test_screen_shows_what_the_ledger_says(
    urls: tuple[str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    brain_url, desk_url = urls
    screen = DeskScreen.from_url(desk_url, None)
    empty = shown(screen)
    assert (empty["status"], empty["money"], empty["chances"]) == ("empty", None, [])

    # prawdziwa pętla mózgu: jedno zlecenie dochodzi do celu, potem co minutę odmówiona okazja
    world = World(monkeypatch, tmp_path)
    _with_an_order(world)
    _prices(world, [101, 99, 99, 111, 111])
    heard: list[tuple[Any, Any, Any]] = []

    def keep(_conn: object, entry: Any, evidence: Any, latest: Any) -> None:
        heard.append((entry, evidence, latest))

    # ETH: nowa okazja co minutę, do szóstej minuty; BTC: jedna i ta sama przez cały czas
    same = replace(OPP, symbol="BTC-USDT", direction="short", stop=Decimal(105), decided_ms=NOW)

    def chances(snap: Snapshot) -> tuple[tuple[Opportunity, ...], tuple[Skipped, ...]]:
        new = replace(OPP, decided_ms=snap.now_ms - 5_000)
        return ((new, same) if snap.now_ms < NOW + 6 * MINUTE_MS else (same,)), ()

    def team(conn: psycopg.Connection, result: Result) -> None:
        hear_team(conn, result, tmp_path)

    monkeypatch.setattr(service, "save_team", keep)
    monkeypatch.setattr(service, "recent_news", lambda *_: ())  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr(service, "recent_daily", lambda _conn: {})  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr(service, "opportunities", chances)
    world.team = team
    world.run(NOW + 8 * MINUTE_MS)
    with psycopg.connect(brain_url, autocommit=True) as conn:
        ledger = BrainLedger(conn)
        for row in world.memory.saved:
            ledger.append(row)
        for entry, evidence, latest in heard:
            save_team(conn, entry, evidence, latest)

        got = shown(screen)
        assert got["status"] == "working"
        money = got["money"]
        assert money["equity"] == 10049.79
        assert money["all"]["closed_net"] == 49.79
        assert money["all"]["trades"] == 1
        assert money["all"]["warning"]
        assert money["note"] == "wirtualne, bez dowodu przewagi"
        assert [s["name"] for s in money["strategies"]] == [f"{OPP.family}/{OPP.horizon}"]
        assert money["positions"] == []
        once_each(got["chances"], world, conn)
        # głosy stoją przy swojej okazji; przyjęta sprzed pętli ich nie ma i ekran to mówi
        assert [bool(c["votes"]) for c in got["chances"]] == [True] * (len(got["chances"]) - 1) + [
            False
        ]
        first = got["chances"][0]
        assert first["votes"]["as_of_ms"] == first["at_ms"]
        assert {t["symbol"] for t in got["team"]} == {"BTC-USDT", "ETH-USDT"}
        # drugi odczyt doczytuje tylko nowe wpisy, a wynik jest ten sam
        assert shown(screen)["money"] == money


def test_request_is_not_a_stop_until_the_brain_does_it(urls: tuple[str, str]) -> None:
    brain_url, desk_url = urls
    screen = DeskScreen.from_url(desk_url, None)
    with psycopg.connect(brain_url, autocommit=True) as conn:
        brain = Brain(BrainLedger(conn))
        if brain.state() is None:
            brain.run(Start(Decimal(10_000), brain.now_ms()))
        now = brain.now_ms()
        brain.cycle(lambda s: CycleInput(now, None, CALM, s.guard, s.book, s.desk.positions(), ()))
        who = uuid4()
        screen.ask("stop_flatten", who)
        with pytest.raises(AlreadyWaitingError):
            screen.ask("stop_flatten", who)
        (waiting,) = shown(screen)["requests"]
        assert (waiting["kind"], waiting["done_ms"], waiting["outcome"]) == (
            "stop_flatten",
            None,
            None,
        )
        assert shown(screen)["status"] == "working"  # prośba to jeszcze nie zatrzymanie
        assert run_requests(conn) == 1
        after = shown(screen)
        assert after["status"] == "stopped"
        assert after["stopped"]["source"] == "panel"
        assert after["stopped"]["close_positions"] is True
        assert after["requests"][0]["outcome"] == "done"
        assert str(who) not in json.dumps(after)
        for _ in range(3):
            screen.ask("reduce_risk", who)
            run_requests(conn)
        with pytest.raises(TooOftenError):
            screen.ask("reduce_risk", who)


def test_dead_brain_and_waiting_limits(
    urls: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dobę później bez nowych wpisów: poluzowanie już działa, a „ostatnia minuta” znika."""
    brain_url, desk_url = urls
    screen = DeskScreen.from_url(desk_url, None)
    empty_ledger()
    with psycopg.connect(brain_url, autocommit=True) as conn:
        brain = Brain(BrainLedger(conn))
        brain.run(Start(Decimal(10_000), brain.now_ms()))
        first = brain.run(ReduceRisk("x", 0)).book.active.open_risk
        assert restore_limits(brain, conn, "x")[0] == 0
        now = brain.now_ms()
        brain.cycle(lambda s: CycleInput(now, None, CALM, s.guard, s.book, s.desk.positions(), ()))

    def open_risk(seen: dict[str, Any]) -> float:
        return next(x["cap"] for x in seen["limits"] if x["name"] == "open_risk")

    today = shown(screen)
    assert today["status"] == "working"
    assert today["idle"]
    assert open_risk(today) == float(first)
    day = "SELECT floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint + 86400000"
    monkeypatch.setattr(screen_module, "_NOW", day)
    later = shown(screen)
    assert (later["status"], later["idle"]) == ("down", [])
    assert open_risk(later) == 2 * float(first)


def test_late_funding_reaches_the_screen(
    urls: tuple[str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Opłata poznana po zamknięciu poprawia wynik, także gdy ekran widział już transakcję."""
    world = World(monkeypatch, tmp_path)
    late_funding(world)
    screen = DeskScreen.from_url(urls[1], None)
    empty_ledger()
    nets: list[float] = []
    with psycopg.connect(urls[0], autocommit=True) as conn:
        for row in world.memory.saved:
            BrainLedger(conn).append(row)
            nets.append(shown(screen)["money"]["all"]["closed_net"])
    assert list(dict.fromkeys(nets)) == [0, 49.79, pytest.approx(44.24)]


def test_broken_entry_takes_only_its_own_part(
    urls: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Zepsuty wynik albo ostatnia decyzja nie zabierają statusu, pozycji i przycisku. Niepełnej
    sumy nie ma, a po naprawie wpisu wynik wraca bez restartu."""
    world = World(monkeypatch, tmp_path)
    late_funding(world)
    empty_ledger()
    with psycopg.connect(urls[0], autocommit=True) as conn:
        for row in world.memory.saved:
            BrainLedger(conn).append(row)
        # zdrowy wpis na końcu: z niego jest stan (zepsuty ostatni wpis zatrzymuje też mózg)
        Brain(BrainLedger(conn)).run(ReduceRisk("x", 0))
    screen = DeskScreen.from_url(urls[1], None)
    good = shown(screen)
    assert good["money"]["all"]["trades"] == 1

    ends = next(r for r in world.memory.saved if r.kind == "prices" and '"closed":[{' in r.body)
    extra = json.loads(ends.body)
    extra["closed"][0]["trade"]["nowe_pole"] = 1
    for bad in (json.dumps(extra), ends.body[:200]):
        rewrite(ends.seq, bad)
        fresh = DeskScreen.from_url(urls[1], None)  # otwarty ekran ma już wynik w pamięci
        for _ in range(2):
            seen = shown(fresh)
            assert (seen["money"]["all"], seen["money"]["strategies"]) == (None, [])
            assert seen["money"]["equity"] == good["money"]["equity"]
            assert (seen["status"], seen["lights"]) == ("working", good["lights"])
        rewrite(ends.seq, ends.body)
        assert shown(fresh)["money"] == good["money"]

    cycle = next(r for r in reversed(world.memory.saved) if r.kind == "cycle")
    old = json.loads(cycle.body)
    old["cycle"]["input"]["regime"] = {"name": "range"}
    for bad in (json.dumps(old), cycle.body[:200]):
        rewrite(cycle.seq, bad)
        seen = shown(screen)
        assert {(x["state"], x["text"]) for x in seen["lights"]} == {
            ("unknown", "Nie wiadomo: ostatniej decyzji nie da się odczytać.")
        }
        assert (seen["status"], seen["idle"], seen["weather"]["now"]) == ("working", [], None)
        assert seen["money"] == good["money"]
    rewrite(cycle.seq, cycle.body)
    assert shown(screen)["lights"] == good["lights"]
    # w logu nazwa błędu bez treści wpisu
    for text in ("wynik nieczytelny (JournalError)", "decyzja nieczytelna (KeyError)"):
        assert text in caplog.text
    assert "nowe_pole" not in caplog.text


def test_group_limit_reaches_the_risk_light(
    urls: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Próbna okazja ma własną grupę, więc pełny limit grupy widać tylko z listy limitów."""
    empty_ledger()
    with psycopg.connect(urls[0], autocommit=True) as conn:
        brain = Brain(BrainLedger(conn))
        brain.run(Start(Decimal(10_000), brain.now_ms()))
        now = brain.now_ms()
        brain.cycle(lambda s: CycleInput(now, None, CALM, s.guard, s.book, s.desk.positions(), ()))
    screen = DeskScreen.from_url(urls[1], None)

    def risk() -> str:
        return next(x["state"] for x in shown(screen)["lights"] if x["name"] == "risk")

    def full_group(*_: object) -> list[Limit]:
        return [Limit("group_exposure", 0.2498, 0.25)]

    assert risk() == "ok"
    monkeypatch.setattr(screen_module, "used_limits", full_group)
    assert risk() == "warn"


def test_accepted_minute_wins_over_later_refusals(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Okazja przyjęta o 12:00 i odmówiona o 12:01 (jest już pozycja) to dalej okazja przyjęta."""
    world = World(monkeypatch, tmp_path)
    _with_an_order(world)
    row = world.memory.saved[-1]
    later = json.loads(row.body)
    (card,) = later["cycle"]["output"]["cards"]
    later["cycle"]["input"]["now_ms"] += MINUTE_MS
    card["approval"] = card["approval"] | {"approved": False, "vetoes": [{"text": "już mamy"}]}
    refused = json.dumps(later)
    for cycles in ([(9, refused), (8, row.body)], [(8, row.body), (7, refused)]):
        (chance,) = _chances(cycles, {(8, 0): {"readings": []}})
        assert (chance["id"], chance["accepted"], chance["reasons"]) == ("8-0", True, [])
        assert chance["votes"] is not None
    (chance,) = _chances([(9, refused)], {})
    assert (chance["accepted"], chance["reasons"]) == (False, ["już mamy"])  # weto strażnika
    # następna okazja tej samej strategii to osobny wiersz, a spóźniona znika
    card["order"]["valid_until_ms"] += MINUTE_MS
    assert len(_chances([(9, json.dumps(later)), (8, row.body)], {})) == 2
    card["rejections"] = [{"code": "signal_age", "text": "za późno"}]
    assert len(_chances([(9, json.dumps(later)), (8, row.body)], {})) == 1


def test_open_position_and_limits(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Zajęte limity policzone niezależnie z pozycji we wpisie."""
    world = World(monkeypatch, tmp_path)
    _with_an_order(world)
    _prices(world, [101, 99, 99])
    world.run(NOW + 3 * MINUTE_MS)
    state = world.memory.last("shadow")
    assert state is not None
    (trade,) = state.desk.trades
    (row,) = _money(state, [])["positions"]
    assert (row["symbol"], row["entry"], row["price"], row["stop"], row["target"]) == (
        "ETH-USDT",
        100,
        99,
        95,
        110,
    )
    assert row["value"] == float(trade.qty) * 99
    assert row["result"] < -float(trade.qty)  # strata z ceny i jeszcze koszty
    limits = {
        x.name: x
        for x in used_limits(state.guard, state.book.active, tuple(state.desk.positions()))
    }
    equity = float(state.guard.equity)
    assert limits["max_positions"].used == 1
    # grupa zajęta w 99,92%: strażnik zaokrągla w dół, więc do pełnych 100% limit nie dochodzi
    group, coin = limits["group_exposure"], limits["coin_exposure"]
    assert nearly_full([replace(group, used=0.2498, cap=0.25)]) == ["group_exposure"]
    assert nearly_full([replace(group, used=0.24, cap=0.25)]) == []
    # jedna pełna pozycja zajmuje limit coina, ale okazji na innych coinach nie zatrzymuje
    assert nearly_full([replace(coin, used=0.1995, cap=0.20)]) == []
    for name in ("coin_exposure", "group_exposure", "market_exposure", "leverage"):
        assert limits[name].used == pytest.approx(row["value"] / equity)
    risk = float(state.desk.positions()[0].planned_risk)
    assert limits["open_risk"].used == pytest.approx(risk / equity)
    assert limits["daily_loss"].used == pytest.approx((10_000 - equity) / 10_000)


def test_one_sentence_says_the_most_important_thing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    world = World(monkeypatch, tmp_path)
    _with_an_order(world)
    state = world.memory.last("shadow")
    assert state is not None
    now = NOW + MINUTE_MS

    def status(cycle_ms: int | None = now, **guard: Any) -> str:
        assert state is not None
        return status_of(replace(state, guard=replace(state.guard, **guard)), cycle_ms, now)[0]

    halted = world.memory.brain().stop(Stop("x", "y", flatten=True, at_ms=0)).guard.halt
    assert status() == "working"
    assert status(anomaly_until_ms=now + 1) == "guarded"
    assert status(daily_tripped=True) == "guarded"
    assert status(observation=True) == "guarded"
    assert status(halt=halted, observation=True) == "stopped"
    assert status(now - DOWN_AFTER_MS - 1, halt=halted) == "down"
    assert status(None) == "down"
    assert status_of(None, None, now)[0] == "empty"
