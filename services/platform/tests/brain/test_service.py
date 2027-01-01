"""Pętla na żywo: jedna minuta = jeden cykl, a awaria giełdy lub bazy kończy się odmową."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from test_decision_engine import CALM, OPP
from test_feed import NOW, Exchange

from goatcash.bot_core.api import LimitBook
from goatcash.brain.__main__ import main
from goatcash.brain._impl import feed as feed_module
from goatcash.brain._impl import live, service
from goatcash.brain._impl.decision import MAX_HOLD_MS
from goatcash.brain._impl.feed import OKX_CANDLES, OKX_FUNDING, OKX_HISTORY, OKX_TICKER, LiveFeed
from goatcash.brain._impl.journal import JournalError
from goatcash.brain._impl.ledger import (
    ChangeLimit,
    OwnerRestart,
    Prices,
    ReduceRisk,
    Row,
    Start,
    State,
    Stop,
    restore,
    verify,
)
from goatcash.brain._impl.live import DAY_MS, HOUR_MS, MINUTE_MS, Skipped, Snapshot
from goatcash.brain._impl.news import Known, NewsRecord
from goatcash.brain._impl.owner import run_requests
from goatcash.brain._impl.regime import VERSION
from goatcash.brain._impl.results import closed_trades
from goatcash.brain._impl.service import (
    LiveBrain,
    Result,
    hear_team,
    next_run,
    run_loop,
    summary,
)
from goatcash.brain._impl.store import (
    Brain,
    BrainLedger,
    ClockError,
    StaleStateError,
    recent_news,
)
from goatcash.brain.api import CycleInput, Opportunity, Regime

D = Decimal
SYMBOLS = ("BTC-USDT", "ETH-USDT")


class Memory:
    """Dziennik w pamięci; `before` udaje, że ktoś inny zapisał wcześniej."""

    def __init__(self, clock: Callable[[], int]) -> None:
        self.now_ms = clock  # zegar bazy
        self.saved: list[Row] = []
        self.stale = 0
        self.down = 0

    def last(self, _portfolio: str) -> State | None:
        if self.down:
            self.down -= 1
            raise psycopg.OperationalError("host=tajny user=tajny")
        return restore(self.saved[-1]) if self.saved else None

    def append(self, row: Row) -> None:
        if self.stale:
            self.stale -= 1
            raise StaleStateError
        self.saved.append(row)

    def kinds(self) -> list[str]:
        return [r.kind for r in self.saved]

    def brain(self) -> Brain:
        return Brain(cast(BrainLedger, self))


class World:
    """Giełda, dziennik i zegar, który przesuwa się tylko podczas czekania."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        self.ex = Exchange()
        self.memory = Memory(self.ex.clock)
        self.live = LiveBrain(LiveFeed(self.ex.fetch, SYMBOLS, self.ex.clock))
        self.stop = asyncio.Event()
        self.heartbeat = tmp_path / "heartbeat"
        self.metrics: Path | None = None
        self.team: Callable[[psycopg.Connection, Result], None] | None = None
        self.requests: Callable[[psycopg.Connection], object] | None = None
        self.news: Callable[[psycopg.Connection, int], Sequence[Known]] | None = None
        self.connections = self.closed = 0
        self.pauses: list[float] = []
        monkeypatch.setattr(service, "BrainLedger", lambda _conn: self.memory)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]

    def connect(self) -> psycopg.Connection:
        self.connections += 1
        return cast(psycopg.Connection, self)

    def close(self) -> None:
        self.closed += 1

    def run(self, until: int) -> int:
        async def pause(stop: asyncio.Event, seconds: float) -> bool:
            self.pauses.append(seconds)
            self.ex.now += round(seconds * 1000)
            if self.ex.now > until:
                stop.set()
            return stop.is_set()

        return asyncio.run(
            run_loop(
                self.live,
                self.connect,
                stop=self.stop,
                heartbeat=self.heartbeat,
                clock=self.ex.clock,
                pause=pause,
                metrics=self.metrics,
                team=self.team,
                requests=self.requests,
                news=self.news,
            )
        )


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> World:
    return World(monkeypatch, tmp_path)


def cycles(world: World) -> list[dict[str, Any]]:
    return [json.loads(r.body)["cycle"]["input"] for r in world.memory.saved if r.kind == "cycle"]


def test_news_hold_is_read_fresh_every_cycle_and_goes_to_the_journal(world: World) -> None:
    asked: list[int] = []
    record = NewsRecord(
        trust="press",
        coins=("ETH-USDT", "PEPE-USDT"),
        event="hack",
        lean="down",
        strength=2,
        urgent=True,
        agree=5,
    )

    def news(_conn: psycopg.Connection, now: int) -> list[Known]:
        asked.append(now)
        return [Known(now - 7, record)] if len(asked) == 2 else []

    world.news = news
    world.run(NOW + 3 * MINUTE_MS)
    first, second, *later = [c["holds"] for c in cycles(world)]
    assert first == []
    (hold,) = second  # coin spoza naszych par nie wchodzi do decyzji
    assert (hold["symbol"], hold["event"]) == ("ETH-USDT", "hack")
    assert hold["until_ms"] - hold["from_ms"] == MAX_HOLD_MS
    assert all(h == [] for h in later)
    assert len(asked) == len(cycles(world))


def test_next_run_is_always_in_the_next_minute() -> None:
    minute = NOW // MINUTE_MS * MINUTE_MS
    for at in (0, 1, 1_999, 2_000, 59_999):
        assert next_run(minute + at) == minute + MINUTE_MS + 2_000


def test_every_minute_once_and_the_chain_agrees(world: World) -> None:
    assert world.run(NOW + 10 * MINUTE_MS) == 10
    got = [c["now_ms"] for c in cycles(world)]
    assert got == [NOW + i * MINUTE_MS for i in range(1, 11)]
    # kapitał: wpis początkowy, potem świeża wycena, zanim strażnik uzna ją za starą
    assert world.memory.kinds()[:2] == ["start", "cycle"]
    assert world.memory.kinds().count("prices") == 3
    done = verify(world.memory.saved)
    assert done.replayed == len(world.memory.saved)
    codes = {
        r["code"]
        for row in world.memory.saved
        if row.kind == "cycle"
        for r in json.loads(row.body)["cycle"]["output"]["idle"]
    }
    assert "equity_stale" not in codes
    assert (world.connections, world.closed) == (1, 1)
    assert world.heartbeat.exists()


def test_new_day_gets_a_valuation_at_once(world: World) -> None:
    midnight = (NOW // DAY_MS + 1) * DAY_MS
    world.ex.now = midnight - MINUTE_MS + 2_000
    asyncio.run(world.live.refresh(world.ex.clock, world.stop, service.stopped))
    world.live.decide(world.memory.brain())
    world.run(midnight + 3_000)
    assert world.memory.kinds() == ["start", "cycle", "prices", "cycle"]
    state = world.memory.last("shadow")
    assert state is not None
    assert state.guard.day == midnight // DAY_MS


def test_silent_exchange_is_asked_again_then_refused(world: World) -> None:
    world.run(NOW + MINUTE_MS)
    world.ex.fail = {"BTC-USDT-SWAP"}
    world.stop = asyncio.Event()
    world.pauses.clear()
    world.run(NOW + 3 * MINUTE_MS + 25_000)
    assert world.pauses[1:8] == [service.RETRY_S] * 7  # 7 × 3 s ≥ 20 s
    last = cycles(world)[-1]
    assert last["market"]["data_age_ms"] == 2 * MINUTE_MS + 2_000 + 21_000
    assert last["market"]["btc_move_15m"] is None


def test_stop_during_retries_ends_without_a_cycle(world: World) -> None:
    world.ex.fail = {"BTC-USDT-SWAP"}
    assert world.run(NOW + MINUTE_MS + 4_000) == 0
    assert world.memory.saved == []
    assert not world.heartbeat.exists()
    assert len(world.pauses) == 3  # koniec od razu, bez dalszych prób


def test_owner_stop_in_the_middle_is_seen_by_the_recount(world: World) -> None:
    """Zapis przegrał ze zatrzymaniem: cykl liczy się od nowa i widzi zatrzymanie."""
    asyncio.run(world.live.refresh(world.ex.clock, world.stop, service.stopped))
    world.live.decide(world.memory.brain())
    world.ex.now += MINUTE_MS
    real = world.memory.append

    def late(row: Row) -> None:
        world.memory.append = real  # type: ignore[method-assign]
        world.ex.now += 700  # zatrzymanie przyszło po zrobieniu zdjęcia rynku
        world.memory.brain().stop(Stop("stop", "owner", False, 0))
        raise StaleStateError

    world.memory.append = late  # type: ignore[method-assign]
    result = world.live.decide(world.memory.brain())
    assert world.memory.kinds() == ["start", "cycle", "stop", "cycle"]
    assert "halt" in {r.code for r in result.output.idle}


def test_lost_race_three_times_skips_the_minute(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    world.memory.stale = 3
    assert world.run(NOW + 2 * MINUTE_MS) == 1
    assert "cykl niezapisany (StaleStateError)" in caplog.text


def test_database_error_costs_one_minute_and_hides_the_address(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    world.memory.down = 1
    assert world.run(NOW + 3 * MINUTE_MS) == 2
    assert (world.connections, world.closed) == (2, 2)
    assert "OperationalError" in caplog.text
    assert "tajny" not in caplog.text


def test_broken_ledger_stops_the_process(world: World) -> None:
    world.run(NOW + MINUTE_MS)
    row = world.memory.saved[-1]
    world.memory.saved[-1] = Row(
        row.portfolio, row.seq, row.kind, row.prev_digest, "{}", row.digest
    )
    world.stop = asyncio.Event()
    with pytest.raises(JournalError):
        world.run(NOW + 3 * MINUTE_MS)
    assert world.closed == 2


@pytest.mark.parametrize("measured", [True, False])
def test_regime_from_prices_goes_to_the_ledger(
    world: World, monkeypatch: pytest.MonkeyPatch, *, measured: bool
) -> None:
    """Domyślna droga na żywo: odczyt trafia do dziennika tylko z zaliczonym pomiarem."""

    def reading(snap: Snapshot) -> Regime:
        return Regime("down", D(1), snap.now_ms, "rg")

    monkeypatch.setattr(live, "read_regime", reading)
    monkeypatch.setattr(live, "MEASURED", VERSION if measured else "")
    assert world.run(NOW + MINUTE_MS) == 1
    found = cycles(world)[0]["regime"]
    assert (found["name"] if found else None) == ("down" if measured else None)


def test_log_line_says_what_happened(world: World, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, "goatcash.brain")
    asyncio.run(world.live.refresh(world.ex.clock, world.stop, service.stopped))
    result = world.live.decide(world.memory.brain())
    assert summary(result).startswith("wpis 2: okazje 0, zgody 0, pominięte 0, odmowy []")
    assert "no_opportunity" in summary(result)


def test_start_needs_a_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(service.URL_VAR, raising=False)
    assert main(["live"]) == 2
    monkeypatch.setenv(service.URL_VAR, "postgresql://nikt@127.0.0.1:1/nic")
    monkeypatch.setattr(asyncio, "run", lambda job: job.close())  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType, reportUnknownMemberType]
    assert main(["live"]) == 0


def test_live_process_obeys_requests_and_reads_news(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Bez tego „Zatrzymaj” z panelu zapisałoby się w bazie i nikt by go nie wykonał."""
    got: dict[str, Any] = {}
    watching = asyncio.Event()

    async def watch(connect: object, stop: asyncio.Event, _pause: object) -> None:
        got["watch"] = (connect, stop)
        watching.set()
        await stop.wait()
        got["watch_ended"] = True

    async def loop(_live: LiveBrain, connect: object, **rest: Any) -> None:
        got["loop"] = (connect, rest["stop"])
        got.update(rest)
        await asyncio.wait_for(watching.wait(), 5)  # prośby działają obok pętli, nie po niej

    monkeypatch.setenv(service.URL_VAR, "postgresql://nikt@127.0.0.1:1/nic")
    monkeypatch.setattr(service, "watch_requests", watch)
    monkeypatch.setattr(service, "run_loop", loop)
    monkeypatch.setattr(service, "hear_team", lambda *args: got.update(heard=args))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    assert main(["live", "--stream-status-dir", str(tmp_path)]) == 0
    assert got["watch"] == got["loop"]
    assert got["watch_ended"]
    assert (got["requests"], got["news"]) == (run_requests, recent_news)
    got["team"]("połączenie", "wynik")
    assert got["heard"] == ("połączenie", "wynik", tmp_path)


def test_pause_ends_early_on_stop() -> None:
    async def check() -> None:
        stop = asyncio.Event()
        assert not await service.stopped(stop, 0.001)
        stop.set()
        assert await service.stopped(stop, 3_600)

    asyncio.run(check())


# --- biurko papierowe na żywo -------------------------------------------------------------


def _with_an_order(world: World) -> None:
    """Dziennik z jednym przyjętym zleceniem ETH: limit 100, stop 95, cel 110."""
    now = world.ex.now
    brain = world.memory.brain()
    brain.run(Start(D(10_000), now))
    regime = Regime("calm_up", D("0.9"), now, "rg")
    opp = replace(OPP, decided_ms=now - 5_000)
    _, out = brain.cycle(
        lambda s: CycleInput(now, regime, CALM, s.guard, s.book, s.desk.positions(), (opp,))
    )
    assert out.cards[0].accepted


def _prices(world: World, by_minute: list[float]) -> None:
    """Cena giełdy w kolejnych minutach; ostatnia zostaje."""
    fetch, first = world.ex.fetch, world.ex.now

    async def moving(url: str, params: dict[str, str]) -> dict[str, Any]:
        i = max(0, (world.ex.now - first) // MINUTE_MS - 1)
        world.ex.price = by_minute[min(i, len(by_minute) - 1)]
        return await fetch(url, params)

    world.live = LiveBrain(LiveFeed(moving, SYMBOLS, world.ex.clock))


def test_order_is_filled_and_closed_by_live_prices(world: World) -> None:
    _with_an_order(world)
    _prices(world, [101, 99, 99, 111, 111])
    world.run(NOW + 6 * MINUTE_MS)
    done = verify(world.memory.saved)
    assert done.replayed == len(world.memory.saved)
    assert done.state is not None
    assert done.state.desk.trades == ()
    closed = [
        c for r in world.memory.saved if r.kind == "prices" for c in json.loads(r.body)["closed"]
    ]
    assert [(c["end"], D(c["price"]), D(c["net"])) for c in closed] == [("target", 110, D("49.79"))]
    assert done.state.guard.equity == D("10049.79")
    # cykl decyzji w tej samej minucie widzi już nową pozycję
    seen = [[p["notional"] for p in c["positions"]] for c in cycles(world)]
    assert [len(x) for x in seen] == [0, 1, 1, 1, 0, 0, 0]
    assert D(seen[2][0]) == 495


def test_break_in_work_is_replayed_candle_by_candle(world: World) -> None:
    """Po przerwie biurko dostaje brakujące świece, więc stop z przerwy nie ginie."""
    _with_an_order(world)
    asyncio.run(world.live.refresh(world.ex.clock, world.stop, service.stopped))
    world.ex.now += 40 * MINUTE_MS
    world.ex.price = 94.0
    world.run(world.ex.now + MINUTE_MS)
    (body,) = [json.loads(r.body) for r in world.memory.saved if r.kind == "prices"][:1]
    assert len(body["command"]["minutes"]) >= 40
    assert [c["end"] for c in body["closed"]] == ["stop"]


def test_minute_already_decided_is_skipped_not_fatal(world: World) -> None:
    """R4: drugi proces albo cofnięty zegar nie dopisze tej samej minuty i nie zabije pętli."""
    world.run(NOW + 2 * MINUTE_MS)
    before = len(cycles(world))
    world.stop.clear()
    world.ex.now -= 2 * MINUTE_MS
    world.run(NOW + 4 * MINUTE_MS)
    times = [c["now_ms"] // MINUTE_MS for c in cycles(world)]
    assert len(times) > before
    assert times == sorted(set(times))


def test_owner_command_gets_the_time_of_the_ledger() -> None:
    """R3: data podana przez wywołującego nie ma znaczenia, a zatrzymanie wchodzi zawsze."""
    now = [NOW]
    memory = Memory(lambda: now[0])
    brain = memory.brain()
    stopped = brain.stop(Stop("\ud800 stop\0", "owner", flatten=False, at_ms=1))
    assert memory.kinds() == ["start", "stop"]
    assert stopped.guard.halt is not None
    assert (stopped.guard.halt.reason, stopped.guard.halt.at_ms) == ("? stop?", NOW)
    now[0] = NOW - 5_000  # zegar cofnięty
    loose = ChangeLimit("risk_per_trade", D("0.01"), "owner", NOW - DAY_MS)
    after = brain.run(loose)
    assert after.times.at_ms == NOW
    assert after.book.at(NOW + DAY_MS - 1).active.risk_per_trade == D("0.005")
    assert after.book.at(NOW + DAY_MS).active.risk_per_trade == D("0.01")


def test_silent_pair_with_a_position_makes_the_valuation_old(world: World) -> None:
    """Bez świeżej ceny otwartej pozycji nie udajemy wyceny: strażnik przestaje się zgadzać."""
    _with_an_order(world)
    _prices(world, [99])
    world.run(NOW + 3 * MINUTE_MS)
    world.stop.clear()
    world.ex.fail = {"ETH-USDT-SWAP"}
    world.run(NOW + 13 * MINUTE_MS)
    assert world.memory.kinds().count("prices") == 2
    last = cycles(world)[-1]
    assert len(last["positions"]) == 1
    # wycena z ostatniej znanej świecy, choć zegar poszedł dalej o ponad 5 minut
    assert last["guard"]["equity_at_ms"] == NOW + 3 * MINUTE_MS - 2_000
    assert last["now_ms"] - last["guard"]["equity_at_ms"] > LimitBook().active.max_equity_age_ms
    # funding atrapy był przed wejściem, więc się nie liczy
    state = world.memory.last("shadow")
    assert state is not None
    assert state.desk.trades[0].funding == 0


def test_wrong_clock_cannot_poison_the_ledger(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    """Recenzja U3: jeden wpis z przyszłości zatrzymywał mózg na dobę."""
    owner = world.memory.brain()
    owner.run(Start(D(10_000), NOW))
    owner.run(ReduceRisk("owner", NOW + DAY_MS))  # komputer z zegarem o dobę do przodu
    assert restore(world.memory.saved[-1]).times.at_ms == NOW
    # zegar serwera ucieka względem bazy: minuta przepada, ale nic złego się nie zapisze
    world.memory.now_ms = lambda: world.ex.now - 2 * MINUTE_MS
    assert world.run(NOW + 2 * MINUTE_MS) == 0
    assert "minuta pominięta (chwila wpisu różni się od zegara bazy o 120 s)" in caplog.text
    world.memory.now_ms = world.ex.clock
    world.stop.clear()
    assert world.run(NOW + 4 * MINUTE_MS) > 0
    late = world.ex.now + 2 * MINUTE_MS
    with pytest.raises(ClockError):
        owner.run(Prices((), (), late))
    # zatrzymanie wchodzi nawet wtedy, gdy dziennik wyprzedził zegar
    world.memory.now_ms = lambda: NOW - DAY_MS
    assert world.memory.brain().stop(Stop("stop", "owner", flatten=True, at_ms=0)).guard.halt


def test_text_of_every_command_is_cleaned() -> None:
    """Recenzja U10: znak NUL w nazwisku psuł `replay` na zawsze."""
    memory = Memory(lambda: NOW)
    brain = memory.brain()
    brain.run(Start(D(10_000), NOW))
    brain.run(ReduceRisk("wła\0sciciel", 0))
    brain.run(ChangeLimit("risk_per_trade", D("0.001"), "x\0\ud800", 0))
    brain.run(OwnerRestart("a\0", accept_drawdown=False, at_ms=0))
    assert all("\\u0000" not in r.body and "\0" not in r.body for r in memory.saved)
    assert '"by":"x??"' in memory.saved[2].body


def test_position_of_a_pair_off_the_list_still_closes(world: World) -> None:
    """Recenzja U4: po restarcie z listą bez ETH pozycja wisiała bez końca."""
    _with_an_order(world)
    _prices(world, [99, 99, 99, 111])
    world.live = LiveBrain(LiveFeed(world.live._feed._fetch, ("BTC-USDT",), world.ex.clock))  # pyright: ignore[reportPrivateUsage]
    world.run(NOW + 6 * MINUTE_MS)
    state = verify(world.memory.saved).state
    assert state is not None
    assert (state.desk.trades, state.guard.equity) == ((), D("10049.79"))


def test_position_of_a_dead_pair_is_given_up_after_a_day(world: World) -> None:
    _with_an_order(world)
    _prices(world, [99])
    world.run(NOW + 2 * MINUTE_MS)
    state = world.memory.last("shadow")
    assert state is not None
    assert state.desk.trades[0].opened_ms is not None
    world.stop.clear()
    world.ex.fail = {"ETH-USDT-SWAP"}
    world.ex.now += DAY_MS - 30 * MINUTE_MS
    world.run(world.ex.now + 32 * MINUTE_MS)
    state = verify(world.memory.saved).state
    assert state is not None
    assert state.desk.trades == ()
    assert "gap" in "".join(r.body for r in world.memory.saved if r.kind == "prices")


def late_funding(world: World) -> int:
    """Stawka przychodzi 3 minuty po rozliczeniu, a transakcja zamknęła się wcześniej. Zwraca chwilę
    rozliczenia."""
    hour = (NOW // HOUR_MS + 1) * HOUR_MS
    world.ex.now = hour - 3 * MINUTE_MS + 2_000
    asyncio.run(world.live.refresh(world.ex.clock, world.stop, service.stopped))
    _with_an_order(world)
    _prices(world, [99, 99, 99, 111])
    moving = world.live._feed._fetch  # pyright: ignore[reportPrivateUsage]

    async def slow_funding(url: str, params: dict[str, str]) -> dict[str, Any]:
        if url != OKX_FUNDING:
            return await moving(url, params)
        old = [hour - 8 * HOUR_MS, hour - 16 * HOUR_MS]
        times = [hour, *old] if world.ex.now >= hour + 4 * MINUTE_MS else old
        rows = [{"fundingTime": str(t), "fundingRate": "0.01"} for t in times]
        return {"code": "0", "data": rows}

    world.live = LiveBrain(LiveFeed(slow_funding, SYMBOLS, world.ex.clock))
    world.run(hour + 6 * MINUTE_MS)
    return hour


def test_funding_known_after_the_exit_reaches_the_capital(world: World) -> None:
    """Recenzja U1."""
    hour = late_funding(world)
    state = verify(world.memory.saved).state
    assert state is not None
    (done,) = closed_trades(world.memory.saved)
    assert (done.end, done.at_ms) == ("target", hour)
    # rozliczenie w minucie wyjścia, cena otwarcia 111: −5 × 111 × 0,01
    assert done.trade.funding == D("-5.55")
    assert done.net == D("49.79") - D("5.55")
    assert state.guard.equity == D(10_000) + done.net
    assert state.desk.owed == ()


def test_order_filled_during_a_break_still_pays_funding(world: World) -> None:
    """Recenzja U1: czekające zlecenie nie dostawało stawek, więc po przerwie funding ginął."""
    hour = (NOW // HOUR_MS + 1) * HOUR_MS
    world.ex.now = hour - 3 * MINUTE_MS + 2_000
    _with_an_order(world)
    _prices(world, [99])
    moving = world.live._feed._fetch  # pyright: ignore[reportPrivateUsage]

    async def funding(url: str, params: dict[str, str]) -> dict[str, Any]:
        if url != OKX_FUNDING:
            return await moving(url, params)
        return {"code": "0", "data": [{"fundingTime": str(hour), "fundingRate": "0.01"}]}

    world.live = LiveBrain(LiveFeed(funding, SYMBOLS, world.ex.clock))
    world.ex.now = hour + 2 * MINUTE_MS
    world.run(hour + 3 * MINUTE_MS + 30_000)
    assert world.memory.kinds().count("prices") == 1
    state = world.memory.last("shadow")
    assert state is not None
    assert state.desk.trades[0].funding == D("-4.95")  # 5 × 99 × 0,01


def test_our_own_outage_is_not_an_anomaly(world: World) -> None:
    """Recenzja W2: minuta bez sieci kasowała zlecenia i zacieśniała stopy na godzinę."""
    _with_an_order(world)
    _prices(world, [101, 101, 99])
    world.run(NOW + MINUTE_MS + 30_000)
    everything = {OKX_CANDLES, OKX_HISTORY, OKX_TICKER, OKX_FUNDING}
    world.ex.fail = everything
    world.stop.clear()
    world.run(NOW + 3 * MINUTE_MS + 25_000)
    assert cycles(world)[-1]["market"]["exchange_ok"] is None
    world.ex.fail = set()
    world.stop.clear()
    world.run(NOW + 6 * MINUTE_MS)
    state = world.memory.last("shadow")
    assert state is not None
    assert state.guard.anomaly_until_ms == 0
    assert state.desk.trades[0].opened_ms is not None
    assert state.desk.trades[0].stop == 95


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"stable": "0.98"}, "depeg"),
        ({"status": [{"state": "ongoing", "serviceType": "5", "env": "1"}]}, "exchange"),
    ],
)
def test_trouble_from_the_exchange_blocks_in_the_same_cycle(
    world: World, monkeypatch: pytest.MonkeyPatch, change: dict[str, Any], code: str
) -> None:
    """Od odpowiedzi giełdy do odmowy strażnika (kryterium G21a), nie tylko od gotowej liczby."""

    def found(snap: Snapshot) -> tuple[tuple[Opportunity, ...], tuple[Skipped, ...]]:
        return (replace(OPP, decided_ms=snap.now_ms - 5_000),), ()

    monkeypatch.setattr(service, "opportunities", found)
    world.live = LiveBrain(
        LiveFeed(world.ex.fetch, SYMBOLS, world.ex.clock),
        regime=lambda snap: Regime("calm_up", D("0.9"), snap.now_ms, "rg"),
    )
    for name, value in change.items():
        setattr(world.ex, name, value)
    world.run(NOW + MINUTE_MS)
    row = next(r for r in world.memory.saved if r.kind == "cycle")
    (card,) = json.loads(row.body)["cycle"]["output"]["cards"]
    assert code in {v["code"] for v in card["approval"]["vetoes"]}
    state = world.memory.last("shadow")
    assert state is not None
    assert state.guard.anomaly_until_ms > world.ex.now


@pytest.mark.parametrize("no_network_at_start", [False, True])
def test_long_load_is_not_an_outage(world: World, no_network_at_start: bool) -> None:
    """Start na stagingu 28.12.2026: całe okna pobierały się ponad minutę, pary z początku nie
    miały już ostatniej świecy i mózg wziął to za awarię giełdy (godzina ciszy po wdrożeniu).
    Tak samo, gdy sieć wraca dopiero w drugiej minucie (recenzja poprawki, uwaga 1)."""
    slow = [65_000]
    back = NOW + 2 * MINUTE_MS if no_network_at_start else 0

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        if world.ex.now < back:
            raise ConnectionError
        if url == OKX_FUNDING and slow:  # pierwsze zapytanie po świecach
            world.ex.now += slow.pop()
        return await world.ex.fetch(url, params)

    world.live = LiveBrain(LiveFeed(fetch, SYMBOLS, world.ex.clock))
    assert world.run(NOW + 5 * MINUTE_MS) >= 1 + no_network_at_start
    assert not slow
    seen = [c["market"]["exchange_ok"] for c in cycles(world)]
    assert seen[: 1 + no_network_at_start] == [None, True][not no_network_at_start :]
    assert False not in seen
    state = world.memory.last("shadow")
    assert state is not None
    assert state.guard.anomaly_until_ms == 0


@pytest.mark.parametrize("symbols", [SYMBOLS, ("BTC-USDT",)])
def test_long_break_is_replayed_also_for_a_pair_off_the_list(
    world: World, symbols: tuple[str, ...]
) -> None:
    """Recenzja W4: po 25 h przerwy para spoza listy traciła pozycję, choć giełda ma świece."""
    _with_an_order(world)
    _prices(world, [99])
    world.live = LiveBrain(LiveFeed(world.live._feed._fetch, symbols, world.ex.clock))  # pyright: ignore[reportPrivateUsage]
    world.ex.now += 25 * HOUR_MS
    world.run(world.ex.now + 3 * MINUTE_MS)
    (done,) = closed_trades(world.memory.saved)
    assert done.end == "time"


def test_hanging_funding_does_not_delay_the_candles(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recenzja W5: funding, który nie odpowiada, trzymał świece ponad 30 s."""
    monkeypatch.setattr(feed_module, "SLOW_BUDGET_S", 0.05)
    order: list[str] = []

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        order.append(url)
        if url == OKX_FUNDING:
            await asyncio.sleep(3600)
        return await world.ex.fetch(url, params)

    world.live = LiveBrain(LiveFeed(fetch, SYMBOLS, world.ex.clock))
    asyncio.run(world.live.refresh(world.ex.clock, world.stop, service.stopped))
    first = order.index(OKX_FUNDING)
    assert not {OKX_CANDLES, OKX_HISTORY} & set(order[first:])
    # w tej samej minucie nie ma drugiej próby o funding, w następnej jest
    for step, tries in ((3_000, 0), (MINUTE_MS, 2)):
        order.clear()
        world.ex.now += step
        asyncio.run(world.live.refresh(world.ex.clock, world.stop, service.stopped))
        assert order.count(OKX_FUNDING) == tries


def test_day_without_any_answer_does_not_end_the_position(world: World) -> None:
    """Recenzja X5: proces działa, a milczy wszystko; świece da się potem odtworzyć."""
    _with_an_order(world)
    _prices(world, [99])
    world.run(NOW + 2 * MINUTE_MS)
    world.ex.fail = {"ETH-USDT-SWAP", "BTC-USDT-SWAP", OKX_TICKER}
    world.ex.now += DAY_MS + 5 * MINUTE_MS
    world.stop.clear()
    world.run(world.ex.now + 2 * MINUTE_MS)
    state = world.memory.last("shadow")
    assert state is not None
    assert len(state.desk.trades) == 1
    world.ex.fail = set()
    world.stop.clear()
    world.run(world.ex.now + 2 * MINUTE_MS)
    assert [c.end for c in closed_trades(world.memory.saved)] == ["time"]


def test_metric_says_when_the_last_cycle_was_saved(world: World, tmp_path: Path) -> None:
    folder = tmp_path / "metryki"
    folder.mkdir()
    world.metrics = folder
    assert world.run(NOW + 2 * MINUTE_MS) == 2
    assert [f.name for f in folder.iterdir()] == ["brain.prom"]
    lines = (folder / "brain.prom").read_text(encoding="utf-8").splitlines()
    name, value = lines[-1].split()
    assert name == service.METRIC
    assert lines[1] == f"# TYPE {name} gauge"
    assert NOW // 1000 <= int(value) <= NOW // 1000 + 180


def test_unsaved_cycle_does_not_refresh_the_metric(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_brain: Brain, _news: object) -> service.Result:
        raise psycopg.OperationalError

    world.metrics = tmp_path
    monkeypatch.setattr(world.live, "decide", broken)
    assert world.run(NOW + 2 * MINUTE_MS) == 0
    assert not (tmp_path / "brain.prom").exists()


def test_metric_that_cannot_be_written_does_not_stop_the_brain(
    world: World, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world.metrics = tmp_path / "nie-ma"
    assert world.run(NOW + 2 * MINUTE_MS) == 2
    assert "metryka niezapisana" in caplog.text


def test_votes_never_change_the_ledger(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Ten sam rynek bez zespołu, z zespołem i z zespołem, który za każdym razem się psuje."""
    saved: list[tuple[State, dict[int, Any], dict[str, Any]]] = []

    def keep(_conn: object, entry: State, evidence: dict[int, Any], latest: dict[str, Any]) -> None:
        saved.append((entry, evidence, latest))

    monkeypatch.setattr(service, "save_team", keep)
    monkeypatch.setattr(service, "recent_news", lambda *_: ())  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr(service, "recent_daily", lambda _conn: {})  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]

    def three_chances(snap: Snapshot) -> tuple[tuple[Opportunity, ...], tuple[Skipped, ...]]:
        first = replace(OPP, decided_ms=snap.now_ms - 5_000)
        old = replace(first, decided_ms=snap.now_ms - 30 * MINUTE_MS)
        short = replace(
            first,
            symbol="BTC-USDT",
            direction="short",
            stop=first.reference * 2 - first.stop,
        )
        return (first, old, short), ()

    monkeypatch.setattr(service, "opportunities", three_chances)

    def heard(conn: psycopg.Connection, result: Result) -> None:
        hear_team(conn, result, tmp_path)

    def broken(_conn: psycopg.Connection, _result: Result) -> None:
        raise RuntimeError("tajny adres bazy")

    ledgers: list[list[Row]] = []
    worlds: list[World] = []
    for team in (None, heard, broken):
        world = World(monkeypatch, tmp_path)
        world.team = team
        assert world.run(NOW + 8 * MINUTE_MS) == 8
        ledgers.append(world.memory.saved)
        worlds.append(world)
    assert ledgers[0] == ledgers[1] == ledgers[2]
    assert len(saved) == 8
    assert sum(len(evidence) for _, evidence, _ in saved) >= 7
    assert "RuntimeError" in caplog.text
    assert "tajny adres" not in caplog.text
    # zepsute połączenie po głosach nie zabiera następnego cyklu
    assert (worlds[2].connections, worlds[2].closed) == (8, 8)

    cycles = [r for r in ledgers[1] if r.kind == "cycle"]
    for row, (entry, evidence, latest) in zip(cycles, saved, strict=True):
        body = json.loads(row.body)["cycle"]
        assert (entry.seq, entry.digest) == (row.seq, row.digest)
        cards = body["output"]["cards"]
        # każda karta ma swoje głosy; spóźniona powtórka okazji już ich nie dostaje
        assert {i: (e["symbol"], e["direction"]) for i, e in evidence.items()} == {
            i: (c["order"]["symbol"], c["order"]["direction"])
            for i, c in enumerate(cards)
            if "signal_age" not in {r["code"] for r in c["rejections"]}
        }
        if cards:
            assert len(cards) == 3
            assert len({e["symbol"] for e in evidence.values()}) == len(evidence) == 2
        assert set(latest) == set(SYMBOLS)
        assert {d["as_of_ms"] for d in latest.values()} == {body["input"]["now_ms"]}
        # bez pliku ze zbierania agenci arkusza milczą z powodem
        assert {"agent": "book", "reason": "brak pliku ze zbierania danych"} in latest[SYMBOLS[0]][
            "missing"
        ]


def test_waiting_stop_goes_before_every_decision(world: World) -> None:
    """Prośba czeka od początku: żaden cykl nie zapadł przed nią, a gdy nie da się jej
    sprawdzić, nie zapada żaden."""
    broken = 2

    def requests(_conn: psycopg.Connection) -> None:
        nonlocal broken
        if broken:
            broken -= 1
            raise psycopg.OperationalError
        if world.memory.last("shadow") is None:
            world.memory.brain().stop(Stop("panel", "panel:1", flatten=False, at_ms=world.ex.now))

    world.requests = requests
    assert world.run(NOW + 4 * MINUTE_MS) == 2
    assert world.memory.kinds()[:2] == ["start", "stop"]
    for row in world.memory.saved:
        if row.kind == "cycle":
            assert "halt" in {r["code"] for r in json.loads(row.body)["cycle"]["output"]["idle"]}
