"""Pętla mózgu na żywo (BA2): co minutę dane, okazje, reżim, cykl decyzji, wpis w dzienniku.

Portfel „shadow” jest wirtualny. Ten proces nie zna kluczy giełd i nie wysyła zleceń: jego jedyny
wynik to wpis w dzienniku. Biurko papierowe (BA4) będzie czytało karty z dziennika.

Kolejność w minucie: poczekaj na zamknięcie świecy, pobierz dane (ponawiając, dopóki którejś pary
brakuje), policz i zapisz cykl. Gdy giełda milczy, cykl i tak powstaje, a strażnik odmawia
z powodu starych danych; przerwa w dzienniku oznacza więc przerwę procesu, nie rynku.

Minuta jest liczona najwyżej raz: po starcie pętla czeka na następną pełną minutę.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import psycopg

from goatcash.brain._impl.decision import CycleInput, CycleOutput, Regime
from goatcash.brain._impl.desk import LOST_MS, Desk
from goatcash.brain._impl.feed import LiveFeed
from goatcash.brain._impl.ledger import SHADOW_CAPITAL, OutOfOrderError, Prices, Start, State
from goatcash.brain._impl.live import (
    BTC,
    DAY_MS,
    MINUTE_MS,
    Skipped,
    Snapshot,
    desk_prices,
    last_closed,
    market_state,
    opportunities,
    regime_now,
)
from goatcash.brain._impl.news import Known, choose_holds
from goatcash.brain._impl.owner import run_requests, watch_requests
from goatcash.brain._impl.store import (
    Brain,
    BrainLedger,
    StaleStateError,
    recent_daily,
    recent_news,
    save_team,
)
from goatcash.brain._impl.tape import TapeError, read_tape
from goatcash.brain._impl.team import (
    Sources,
    evidence_document,
    next_macro,
    readings,
    team_document,
)

LOG = logging.getLogger("goatcash.brain")

# Zapis, który utknął, ma przepaść, a nie wejść po kilku minutach ze zgodą na stare ceny.
DB_OPTIONS = "-c statement_timeout=10s -c lock_timeout=5s"
CLOSE_GRACE_MS = 2_000  # tyle po pełnej minucie giełda ma już zamkniętą świecę
RETRY_S = 3.0
DEADLINE_MS = 20_000  # potem cykl na tym, co jest: okazja żyje najwyżej 3 minuty
WRITE_ATTEMPTS = 3
ASK_MS = 60 * MINUTE_MS
HTTP_TIMEOUT_S = 8
REQUESTS_PER_S = 8.0  # OKX pozwala na 20 zapytań o świece na sekundę
METRIC = "goatcash_brain_last_cycle_timestamp_seconds"
HEARTBEAT = Path("/tmp/brain-heartbeat")  # noqa: S108 (plik w kontenerze, jak w `stream`)
URL_VAR = "GOATCASH_DATABASE_URL"


def next_run(now_ms: int) -> int:
    """Najbliższa chwila cyklu, zawsze w następnej minucie."""
    return (now_ms // MINUTE_MS + 1) * MINUTE_MS + CLOSE_GRACE_MS


def wall_clock_ms() -> int:
    return time.time_ns() // 1_000_000


@dataclass(frozen=True, slots=True)
class Result:
    seq: int
    output: CycleOutput
    skipped: tuple[Skipped, ...]
    state: State
    snap: Snapshot
    regime: Regime | None


class LiveBrain:
    """Jeden cykl: dane rynku i stan portfela z bazy → wpis w dzienniku."""

    def __init__(
        self,
        feed: LiveFeed,
        capital: Decimal = SHADOW_CAPITAL,
        regime: Callable[[Snapshot], Regime | None] = regime_now,
    ) -> None:
        self._feed = feed
        self._capital = capital
        self._regime = regime

    async def refresh(self, clock: Callable[[], int], stop: asyncio.Event, pause: Pause) -> None:
        deadline = clock() + DEADLINE_MS
        await self._feed.refresh()
        if clock() >= deadline:
            # Długie pobranie (start albo powrót sieci: całe okna to ok. minuty): pary z początku
            # nie mają już ostatniej świecy. Bez ponowienia wyglądało to na awarię giełdy i każdy
            # start wyciszał mózg na godzinę (pierwszy start na stagingu, 28.12.2026).
            deadline = clock() + DEADLINE_MS
        while not self._feed.ready() and clock() < deadline:
            if await pause(stop, RETRY_S):
                return
            await self._feed.refresh()

    def decide(self, brain: Brain, news: Sequence[Known] = ()) -> Result:
        """Policz i zapisz cykl. Gdy ktoś zmienił stan w trakcie, policz od nowa na nowym stanie
        i na teraz: wpis nie może być wcześniejszy niż ten, który go wyprzedził."""
        for _ in range(WRITE_ATTEMPTS - 1):
            try:
                return self._decide_once(brain, news)
            except StaleStateError:
                continue
        return self._decide_once(brain, news)

    def _decide_once(self, brain: Brain, news: Sequence[Known]) -> Result:
        snap = self._feed.snapshot()
        found, skipped = opportunities(snap)
        regime = self._regime(snap)
        universe = {i.symbol for i in snap.instruments}
        holds, left = choose_holds(news, universe, snap.now_ms)
        if left:
            LOG.warning("newsy: %d coinów ponad limit wstrzymań", left)
        self._run_desk(brain, snap)
        state, output = brain.cycle(
            lambda state: CycleInput(
                now_ms=snap.now_ms,
                regime=regime,
                market=market_state(snap, state.times.cycle_ms),
                guard=state.guard,
                book=state.book,
                positions=state.desk.positions(),
                opportunities=tuple(o for o in found if state.desk.allows(o.symbol, o.decided_ms)),
                holds=holds,
            )
        )
        self._feed.follow(
            {t.symbol for t in state.desk.trades} | {o.symbol for o in state.desk.owed}
        )
        return Result(state.seq, output, skipped, state, snap, regime)

    def _run_desk(self, brain: Brain, snap: Snapshot) -> None:
        """Najpierw nowe ceny dla biurka, potem decyzje: cykl ma widzieć aktualne pozycje.

        Bez pozycji kapitał się nie zmienia, ale strażnik wymaga świeżej wyceny. Gdy są pozycje,
        a nowych cen brak, wyceny nie ma i strażnik po chwili sam odmawia."""
        now, state = snap.now_ms, brain.state()
        if state is None:
            brain.run(Start(self._capital, now))
            return
        minutes, rates = desk_prices(snap, state.desk)
        guard, half_life = state.guard, state.book.active.max_equity_age_ms // 2
        old = now - guard.equity_at_ms >= half_life or guard.day != now // DAY_MS
        idle = all(t.opened_ms is None for t in state.desk.trades)
        lost = self._lost(state.desk, {m.symbol for m in minutes}, snap)
        if minutes or lost or (idle and old):
            brain.run(Prices(minutes, rates, now, lost))

    def _lost(self, desk: Desk, alive: set[str], snap: Snapshot) -> tuple[str, ...]:
        """Pary bez świec od doby, o które ten proces pyta co najmniej godzinę: zaraz po
        restarcie brak świec znaczy tylko, że jeszcze ich nie pobraliśmy (recenzja W4). Gdy nie ma
        też świeżych świec BTC, milczy cała giełda albo nasza sieć: o parze nic nie wiadomo."""
        now, btc = snap.now_ms, snap.minutes.get(BTC)
        if btc is None or not btc.height or int(btc["ts_ms"][-1]) != last_closed(now, MINUTE_MS):
            return ()
        return tuple(
            sorted(
                {
                    t.symbol
                    for t in desk.trades
                    if t.symbol not in alive
                    and now - t.next_ms > LOST_MS
                    and 0 < self._feed.asking_since(t.symbol) <= now - ASK_MS
                }
            )
        )


def hear_team(conn: psycopg.Connection, result: Result, status: Path | None) -> None:
    """Głosy agentów o zapisanym już cyklu (BA6). Dostają te same dane co decyzja, nie odwrotnie:
    tu nie ma drogi z powrotem do dziennika."""
    now = result.snap.now_ms
    tape, problem = None, ""
    try:
        tape = read_tape(status, now)
    except TapeError as exc:
        problem = str(exc)
    sources = Sources(
        result.snap,
        tape,
        problem,
        result.regime,
        next_macro,
        recent_news(conn, now, DAY_MS),
        recent_daily(conn),
    )
    symbols = {i.symbol for i in result.snap.instruments}
    symbols |= {c.order.symbol for c in result.output.cards}
    team = {s: readings(sources, s) for s in sorted(symbols)}
    save_team(
        conn,
        result.state,
        {
            i: evidence_document(c.order.symbol, c.order.direction, team[c.order.symbol], now)
            for i, c in enumerate(result.output.cards)
            # Skaner znajduje tę samą okazję co minutę przez całą godzinę. Spóźnioną silnik i tak
            # odrzuca, a jej głosy są już przy pierwszym wpisie.
            if all(r.code != "signal_age" for r in c.rejections)
        },
        {s: team_document(s, found, now) for s, found in team.items()},
    )


def summary(result: Result) -> str:
    """Jedna linia logu; pełny zapis jest w dzienniku."""
    accepted = sum(c.accepted for c in result.output.cards)
    why = Counter(
        r.code
        for c in result.output.cards
        for r in (*c.rejections, *(c.approval.vetoes if c.approval else ()))
    )
    idle = ",".join(r.code for r in result.output.idle)
    reasons = " ".join(f"{code}={n}" for code, n in why.most_common(5))
    return (
        f"wpis {result.seq}: okazje {len(result.output.cards)}, zgody {accepted}, "
        f"pominięte {len(result.skipped)}, odmowy [{reasons}], bez pozycji [{idle}]"
    )


async def stopped(stop: asyncio.Event, seconds: float) -> bool:
    """Czekaj `seconds` albo do `stop`; `True` = koniec pracy."""
    try:
        await asyncio.wait_for(stop.wait(), max(0.0, seconds))
    except TimeoutError:
        return False
    return True


Pause = Callable[[asyncio.Event, float], Awaitable[bool]]


async def run_loop(  # noqa: PLR0913
    live: LiveBrain,
    connect: Callable[[], psycopg.Connection],
    *,
    stop: asyncio.Event,
    heartbeat: Path,
    clock: Callable[[], int],
    pause: Pause = stopped,
    metrics: Path | None = None,
    team: Callable[[psycopg.Connection, Result], None] | None = None,
    requests: Callable[[psycopg.Connection], object] | None = None,
    news: Callable[[psycopg.Connection, int], Sequence[Known]] | None = None,
) -> int:
    """Cykle aż do `stop`; zwraca liczbę zapisanych.

    Błąd bazy przerywa tylko tę minutę i połączenie. Każdy inny błąd kończy proces, bo znaczy, że
    kod albo dziennik jest zepsuty, a wtedy mózg nie może dalej decydować. Plik `heartbeat`
    odświeża się dopiero po zapisanym cyklu."""
    done = 0
    conn: psycopg.Connection | None = None
    try:
        while not stop.is_set():
            if await pause(stop, (next_run(clock()) - clock()) / 1000):
                break
            await live.refresh(clock, stop, pause)
            if stop.is_set():
                break
            started = time.monotonic()
            try:
                if conn is None:
                    conn = await asyncio.to_thread(connect)
                if requests is not None:  # czekające „zatrzymaj” wyprzedza każdą decyzję
                    await asyncio.to_thread(requests, conn)
                known = await asyncio.to_thread(news, conn, clock()) if news is not None else ()
                result = await asyncio.to_thread(live.decide, Brain(BrainLedger(conn)), known)
            except (psycopg.OperationalError, psycopg.InterfaceError, StaleStateError) as exc:
                # treść błędu połączenia zawiera adres i konto, więc tylko nazwa
                LOG.error("mózg: cykl niezapisany (%s)", type(exc).__name__)
                conn = _closed(conn)
                continue
            except OutOfOrderError as exc:  # inny proces był szybszy albo zegar kłamie
                LOG.warning("mózg: minuta pominięta (%s)", exc)
                continue
            done += 1
            heartbeat.touch()
            if metrics is not None:
                write_metric(metrics, clock() // 1000)
            LOG.info("mózg: %s, %.0f ms", summary(result), (time.monotonic() - started) * 1000)
            if team is not None:
                try:
                    await asyncio.to_thread(team, conn, result)
                except Exception as exc:  # głosy są dodatkiem: cykl jest już zapisany
                    LOG.error("zespół: głosy niezapisane (%s)", type(exc).__name__)
                    conn = _closed(conn)
    finally:
        _closed(conn)
    return done


def write_metric(folder: Path, now_s: int) -> None:
    """Chwila ostatniego zapisanego cyklu dla node-exportera: Grafana alarmuje, gdy się starzeje.
    Pełny dysk albo złe prawa nie zatrzymują mózgu; brak pliku i tak wywoła alarm."""
    tmp = folder / "brain.prom.tmp"  # exporter czyta tylko *.prom, więc nie zobaczy połowy
    try:
        tmp.write_text(
            f"# HELP {METRIC} Ostatni zapisany cykl Mozgu AI.\n"
            f"# TYPE {METRIC} gauge\n{METRIC} {now_s}\n",
            encoding="utf-8",
        )
        tmp.chmod(0o644)
        tmp.replace(folder / "brain.prom")
    except OSError as exc:
        LOG.warning("mózg: metryka niezapisana (%s)", type(exc).__name__)


def live_from_args(argv: Sequence[str]) -> int:
    """`python -m goatcash.brain live`. Adres bazy tylko ze zmiennej (argument widać w `ps`)."""
    from goatcash.stream.api import Feed, HistoryStats, Pacer, http_fetch  # noqa: PLC0415

    parser = argparse.ArgumentParser(prog="python -m goatcash.brain live")
    parser.add_argument("--heartbeat", type=Path, default=HEARTBEAT)
    parser.add_argument("--metrics-dir", type=Path, default=None)
    parser.add_argument("--stream-status-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ.get(URL_VAR, "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not url:
        LOG.error("mózg: brak zmiennej %s", URL_VAR)
        return 2

    def connect() -> psycopg.Connection:
        return psycopg.connect(url, autocommit=True, connect_timeout=5, options=DB_OPTIONS)

    async def main() -> None:
        import aiohttp  # noqa: PLC0415

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_S)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # bez ponawiania w środku: pętla i tak pyta znowu, dopóki czegoś brakuje
            fetch = http_fetch(session, Pacer(REQUESTS_PER_S), HistoryStats(), attempts=1)
            feed = LiveFeed(fetch, Feed.from_universe().symbols, wall_clock_ms)
            watch = asyncio.create_task(watch_requests(connect, stop, stopped))
            try:
                await run_loop(
                    LiveBrain(feed),
                    connect,
                    stop=stop,
                    heartbeat=args.heartbeat,
                    clock=wall_clock_ms,
                    metrics=args.metrics_dir,
                    team=lambda conn, result: hear_team(conn, result, args.stream_status_dir),
                    requests=run_requests,
                    news=recent_news,
                )
            finally:
                stop.set()
                await watch

    asyncio.run(main())
    return 0


def _closed(conn: psycopg.Connection | None) -> None:
    if conn is not None:
        conn.close()
