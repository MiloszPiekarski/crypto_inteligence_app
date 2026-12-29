"""Ekran biurka (BA8): jeden spójny odczyt dziennika, głosów agentów i próśb dla panelu.

Tylko odczyt i dopisanie prośby (konto `goatcash_desk`). Liczby pochodzą z tych samych funkcji,
których używa mózg, więc ekran nie liczy niczego po swojemu. Wszystko w jednej migawce bazy:
stan, okazje i prośby nie mogą pochodzić z różnych chwil.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, LiteralString
from uuid import UUID

import psycopg
from psycopg import IsolationLevel

from goatcash.bot_core.api import GuardState, Limits, OpenPosition
from goatcash.brain._impl.chances import chances_of, cycle_of, texts
from goatcash.brain._impl.desk import ZERO, Closed, Trade
from goatcash.brain._impl.ledger import Row, State, restore
from goatcash.brain._impl.overview import Hours, lights, weather
from goatcash.brain._impl.results import closed_trades, report
from goatcash.brain._impl.search import Show, one_entry, page
from goatcash.brain._impl.week import MAX_BACK, Days, first_entry, week

RequestKind = Literal["stop", "stop_flatten", "reduce_risk"]
Status = Literal["empty", "down", "stopped", "guarded", "working"]
CHANCES = 20
DOWN_AFTER_MS = 5 * 60_000  # tyle minut bez cyklu alarmuje też w Grafanie i w healthcheck
TIMEOUT_MS = 5_000
SEARCH_WAIT_S = 3.0
TURN_S = 0.02
NEARLY = 0.99  # pozycje są zaokrąglane w dół, więc limit zapełnia się do 99,9%, a nie do końca
# Wpis zepsuty albo z innej wersji: znika jego część ekranu, a status i przyciski zostają.
# Te same klasy ma błąd w programie, więc każdy zostawia w logu swoją nazwę (bez treści wpisu).
_BROKEN = (ValueError, TypeError, LookupError, AttributeError, ArithmeticError)
log = logging.getLogger("goatcash.brain.screen")

_NOW: LiteralString = "SELECT floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint"
_LAST: LiteralString = """
SELECT portfolio, seq, kind, prev_digest, body, digest FROM brain_ledger
 WHERE portfolio = 'shadow' ORDER BY seq DESC LIMIT 1"""
_LAST_SEQ: LiteralString = """
SELECT seq, digest FROM brain_ledger WHERE portfolio = 'shadow' ORDER BY seq DESC LIMIT 1"""
_DIGEST: LiteralString = """
SELECT digest FROM brain_ledger WHERE portfolio = 'shadow' AND seq = %s"""
_LAST_CYCLE: LiteralString = """
SELECT floor(extract(epoch FROM created_at) * 1000)::bigint, body FROM brain_ledger
 WHERE portfolio = 'shadow' AND kind = 'cycle' ORDER BY seq DESC LIMIT 1"""
# Skaner znajduje tę samą okazję co minutę przez całą godzinę, a po trzech minutach silnik odrzuca
# ją jako spóźnioną. Cykle z samymi spóźnionymi wypchnęłyby z ekranu wszystko inne. Cykl bez okazji
# ma pustą listę kart na początku wyniku (klucze we wpisie są posortowane): odpada bez czytania.
_CHANCES: LiteralString = """
SELECT seq, body FROM brain_ledger
 WHERE portfolio = 'shadow' AND kind = 'cycle'
   AND created_at > clock_timestamp() - interval '24 hours'
   AND CASE WHEN body LIKE '%"output":{"cards":[]%' THEN false
            ELSE jsonb_path_exists(
         body::jsonb,
         '$.cycle.output.cards[*] ? (!exists(@.rejections[*] ? (@.code == "signal_age")))'
       ) END
 ORDER BY seq DESC LIMIT 80"""
# Sprawdzanie każdego wpisu podwaja koszt, więc dopiero wtedy, gdy któryś okaże się zepsuty.
_CHANCES_CHECKED: LiteralString = _CHANCES.replace(
    "ELSE jsonb_path", "WHEN NOT pg_input_is_valid(body, 'jsonb') THEN false ELSE jsonb_path"
)
_VOTES: LiteralString = """
SELECT seq, card, body FROM brain_evidence WHERE portfolio = 'shadow' AND seq = ANY(%s)"""
_CLOSED: LiteralString = """
SELECT portfolio, seq, kind, prev_digest, body, digest FROM brain_ledger
 WHERE portfolio = 'shadow' AND kind = 'prices' AND seq > %s AND seq <= %s
   AND (body NOT LIKE '%%"closed":[]%%' OR body NOT LIKE '%%"late":[]%%')
 ORDER BY seq"""
_TEAM: LiteralString = """
SELECT symbol, floor(extract(epoch FROM as_of) * 1000)::bigint, body FROM brain_team
 ORDER BY symbol"""
_REQUESTS: LiteralString = """
SELECT kind, floor(extract(epoch FROM created_at) * 1000)::bigint,
       floor(extract(epoch FROM done_at) * 1000)::bigint, outcome
  FROM brain_requests ORDER BY id DESC LIMIT 5"""
_ASK: LiteralString = "INSERT INTO brain_requests (kind, requested_by) VALUES (%s, %s)"


class AlreadyWaitingError(RuntimeError):
    """Taka prośba już czeka na wykonanie."""


class TooOftenError(RuntimeError):
    """Ryzyko zmniejszono już trzy razy w ciągu doby."""


class SearchBusyError(RuntimeError):
    """Inne szukanie w dzienniku jeszcze trwa."""


@dataclass(frozen=True, slots=True)
class Limit:
    name: str
    used: float  # ta sama jednostka co `cap`
    cap: float


def used_limits(
    guard: GuardState, limits: Limits, positions: tuple[OpenPosition, ...]
) -> list[Limit]:
    """Ile z limitu jest zajęte. Wzory jak w strażniku; limitów jednej transakcji tu nie ma."""
    equity = guard.equity
    long, short = (
        sum(
            (p.notional * max(Decimal(1), p.beta_btc) for p in positions if p.direction == side),
            ZERO,
        )
        for side in ("long", "short")
    )
    coins: dict[str, Decimal] = {}
    for p in positions:
        coins[p.symbol] = coins.get(p.symbol, ZERO) + p.notional
    groups = {p.group for p in positions if p.group is not None}
    unknown = sum((p.notional for p in positions if p.group is None), ZERO)
    grouped = [sum((p.notional for p in positions if p.group == g), ZERO) + unknown for g in groups]
    amounts = (
        ("open_risk", sum((p.planned_risk for p in positions), ZERO), limits.open_risk),
        ("coin_exposure", max(coins.values(), default=ZERO), limits.coin_exposure),
        ("group_exposure", max(grouped, default=unknown), limits.group_exposure),
        ("market_exposure", max(long, short), limits.market_exposure),
        ("leverage", sum((p.notional for p in positions), ZERO), limits.leverage),
    )
    return [
        Limit("daily_loss", float(guard.day_loss), float(limits.daily_loss)),
        Limit("drawdown_stop", float(guard.drawdown), float(limits.drawdown_stop)),
        Limit("max_positions", len(positions), limits.max_positions),
        *(
            Limit(name, float(amount / equity) if equity > 0 else 1.0, float(cap))
            for name, amount, cap in amounts
        ),
    ]


def nearly_full(limits: list[Limit]) -> list[str]:
    """Limity, które zatrzymają następną pozycję. Bez limitu jednego coina: jedna pełna pozycja
    zajmuje go prawie cały, a okazji na innych coinach to nie zatrzymuje."""
    return [x.name for x in limits if x.name != "coin_exposure" and x.used >= NEARLY * x.cap]


def status_of(state: State | None, cycle_ms: int | None, now_ms: int) -> tuple[Status, str]:
    """Jedno zdanie o tym, co mózg robi teraz. Kolejność: najpierw to, co unieważnia resztę."""
    if state is None:
        return "empty", "Mózg jeszcze nie zaczął pracy."
    if cycle_ms is None or now_ms - cycle_ms > DOWN_AFTER_MS:
        return "down", "Mózg nie działa: od ponad 5 minut nie zapisał żadnej decyzji."
    guard = state.guard
    closing = " i zamyka pozycje" if guard.halt and guard.halt.flatten and state.desk.trades else ""
    checks: tuple[tuple[bool, Status, str], ...] = (
        (
            guard.halt is not None,
            "stopped",
            f"Zatrzymany przez właściciela: nie otwiera nowych pozycji{closing}.",
        ),
        (
            guard.observation,
            "guarded",
            "Strażnik wstrzymał handel po za dużym spadku kapitału. "
            "Wznowić może tylko właściciel na serwerze.",
        ),
        (
            guard.daily_tripped,
            "guarded",
            "Dzienny limit straty wykorzystany: nowe pozycje dopiero jutro.",
        ),
        (
            now_ms < guard.anomaly_until_ms,
            "guarded",
            "Strażnik wstrzymał nowe pozycje po gwałtownym ruchu rynku.",
        ),
    )
    for hit, status, text in checks:
        if hit:
            return status, text
    return "working", "Mózg działa i co minutę sprawdza rynek."


class DeskScreen:
    """Odczyt i prośby panelu. Połączenie na każde zapytanie: ekran ogląda jedna osoba."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._lock = threading.Lock()
        self._mark: tuple[int, str] | None = None  # ostatni znany wpis: numer i suma
        self._seen = 0
        self._ended: list[Row] = []  # wpisy z zakończonymi transakcjami, doczytywane
        self._search = threading.Lock()
        self._hours = Hours()  # stan rynku w minionych godzinach się nie zmienia
        self._days = Days()

    @classmethod
    def from_url(cls, url: str, password: str | None) -> DeskScreen:
        plain = url.replace("postgresql+psycopg://", "postgresql://", 1)
        options = f"-c statement_timeout={TIMEOUT_MS} -c lock_timeout=2000"
        return cls(
            lambda: psycopg.connect(plain, password=password, connect_timeout=5, options=options)
        )

    def ask(self, kind: RequestKind, who: UUID) -> None:
        try:
            with self._connect() as conn:
                conn.execute(_ASK, (kind, who))
        except psycopg.errors.UniqueViolation as exc:
            raise AlreadyWaitingError from exc
        except psycopg.errors.CheckViolation as exc:
            raise TooOftenError from exc

    def read(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            conn.isolation_level = IsolationLevel.REPEATABLE_READ
            conn.read_only = True
            now = _one(conn.execute(_NOW).fetchone())
            last = conn.execute(_LAST).fetchone()
            state = None if last is None else restore(Row(*last))
            cycle = conn.execute(_LAST_CYCLE).fetchone()
            cycles = _recent(conn)
            votes = {
                (seq, card): body
                for seq, card, body in conn.execute(_VOTES, ([seq for seq, _ in cycles],))
            }
            team = conn.execute(_TEAM).fetchall()
            requests = conn.execute(_REQUESTS).fetchall()
            closed = [] if state is None else self._closed(conn, state.seq, state.digest)
            hours = [] if state is None else self._hours.read(conn, now)
        cycle_ms = None if cycle is None else int(cycle[0])
        status, text = status_of(state, cycle_ms, now)
        limits = (
            []
            if state is None
            else used_limits(state.guard, state.book.at(now).active, tuple(state.desk.positions()))
        )
        held = (status in {"stopped", "guarded"}, text)
        full = nearly_full(limits)
        # po pięciu minutach bez decyzji tamta minuta dawno minęła
        body = None if cycle is None or status == "down" else cycle[1]
        try:
            decision = _decision(body, state, now, hours, held, full)
        except _BROKEN as exc:
            log.warning("ekran mózgu: ostatnia decyzja nieczytelna (%s)", type(exc).__name__)
            why = "ostatniej decyzji nie da się odczytać"
            decision = _decision(None, state, now, hours, held, full, why)
        return {
            "now_ms": now,
            "status": status,
            "text": text,
            "last_cycle_ms": cycle_ms,
            "stopped": _stopped(state),
            "money": None if state is None else _money(state, closed),
            **decision,
            "chances": _chances(cycles, votes),
            "team": [{"symbol": s, "as_of_ms": at, **_votes(body)} for s, at, body in team],
            "limits": limits,
            "requests": [
                {"kind": kind, "at_ms": at, "done_ms": done, "outcome": outcome}
                for kind, at, done, outcome in requests
            ],
        }

    def decisions(
        self, from_ms: int, to_ms: int, show: Show, symbol: str | None, before: int | None
    ) -> dict[str, Any]:
        """Strona dziennika z podanego okresu, od najnowszych."""
        with self._one_search(), self._connect() as conn:
            conn.isolation_level = IsolationLevel.REPEATABLE_READ
            conn.read_only = True
            return page(conn, from_ms, to_ms, show, symbol, before)

    def decision(self, seq: int) -> dict[str, Any] | None:
        """Jedna decyzja policzona od nowa z zapisanego wejścia; `None` = nie ma takiej."""
        with self._one_search(), self._connect() as conn:
            conn.read_only = True
            return one_entry(conn, seq)

    def week(self, back: int) -> dict[str, Any]:
        """Raport tygodnia: 0 = ten, 1 = poprzedni."""
        if not 0 <= back <= MAX_BACK:
            raise ValueError(f"raport: najwyżej {MAX_BACK} tygodni wstecz")
        while True:
            with self._one_search(), self._connect() as conn:
                conn.isolation_level = IsolationLevel.REPEATABLE_READ
                conn.read_only = True
                with self._lock:  # zakończone transakcje są wspólne z ekranem na żywo
                    now = _one(conn.execute(_NOW).fetchone())
                    last = conn.execute(_LAST_SEQ).fetchone()
                    closed = [] if last is None else self._closed(conn, int(last[0]), last[1])
                first = first_entry(conn)
                day = self._days.missing(now, back, first)
                if day is None:
                    return week(conn, self._days, now, back, first, closed)
                self._days.read(conn, day, now)
            time.sleep(TURN_S)  # doba na raz: czekające szukanie w dzienniku wchodzi między nie

    @contextmanager
    def _one_search(self) -> Generator[None]:
        """Konto ma 4 połączenia, wspólne z przyciskiem „Zatrzymaj”, więc szuka się pojedynczo."""
        if not self._search.acquire(timeout=SEARCH_WAIT_S):
            raise SearchBusyError
        try:
            yield
        finally:
            self._search.release()

    def _closed(self, conn: psycopg.Connection[Any], seq: int, digest: str) -> list[Closed] | None:
        """`None` = któregoś wpisu nie da się odczytać; niepełnej sumy nie podajemy."""
        if self._mark is not None:
            row = conn.execute(_DIGEST, (self._mark[0],)).fetchone()
            # inna baza albo dziennik od nowa: suma wpisu zależy od całego łańcucha przed nim
            if row is None or row[0] != self._mark[1]:
                self._seen, self._ended, self._hours, self._days = 0, [], Hours(), Days()
        self._mark = (seq, digest)
        self._ended += [Row(*r) for r in conn.execute(_CLOSED, (self._seen, seq))]
        self._seen = seq
        try:
            return closed_trades(self._ended)
        except _BROKEN as exc:
            log.warning("ekran mózgu: wynik nieczytelny (%s)", type(exc).__name__)
            self._seen, self._ended = 0, []  # po naprawie wpisu wynik wraca bez restartu
            return None


def _decision(  # noqa: PLR0913, PLR0917
    body: str | None,
    state: State | None,
    now_ms: int,
    hours: list[tuple[int, str]],
    held: tuple[bool, str],
    full: list[str],
    silent: str = "mózg nie działa",
) -> dict[str, Any]:
    """Części ekranu, które wynikają z ostatniej decyzji."""
    cycle = None if body is None else cycle_of(body)
    given = None if cycle is None else cycle["input"]
    return {
        "idle": [] if cycle is None else texts(cycle["output"]["idle"]),
        "lights": lights(given, state, now_ms, held, full, silent),
        "weather": weather(hours, given, now_ms),
    }


def _recent(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
    try:
        with conn.transaction():  # punkt powrotu: błąd nie może zerwać całego odczytu
            return conn.execute(_CHANCES).fetchall()
    except psycopg.DataError:
        return conn.execute(_CHANCES_CHECKED).fetchall()


def _one(row: tuple[Any, ...] | None) -> int:
    assert row is not None  # noqa: S101
    return int(row[0])


def _stopped(state: State | None) -> dict[str, Any] | None:
    halt = None if state is None else state.guard.halt
    if halt is None:
        return None
    return {
        "at_ms": halt.at_ms,
        "source": "panel" if halt.by.startswith("panel:") else "server",
        "close_positions": halt.flatten,
    }


def _money(state: State, closed: list[Closed] | None) -> dict[str, Any]:
    done = report(closed or [], state.desk)
    return {
        "equity": float(state.guard.equity),
        "peak": float(state.guard.peak),
        "note": done["label"],
        "all": None if closed is None else done["all"],
        "strategies": []
        if closed is None
        else [{"name": name, **part} for name, part in done["strategies"].items()],
        "positions": [_position(t) for t in state.desk.trades],
    }


def _position(t: Trade) -> dict[str, Any]:
    price = t.entry if t.mark is None else t.mark
    return {
        "symbol": t.symbol,
        "direction": t.direction,
        "family": t.family,
        "opened_ms": t.opened_ms,
        "entry": float(t.entry),
        "price": None if t.mark is None else float(t.mark),
        "stop": float(t.stop),
        "target": float(t.target),
        "value": float(t.qty * price),
        "result": None if t.opened_ms is None else float(t.result(price, t.taker)[0]),
    }


def _chances(cycles: list[tuple[Any, ...]], votes: dict[tuple[int, int], Any]) -> list[Any]:
    """Każda okazja raz, od najnowszej. Ta sama okazja wraca przez kilka minut: liczy się minuta,
    w której mózg ją przyjął, a jeśli żadnej nie było, to ostatnia odmowa."""
    found: dict[tuple[Any, ...], dict[str, Any]] = {}
    broken: set[str] = set()
    for seq, body in cycles:
        try:
            fresh = list(chances_of(seq, body, votes))
        except _BROKEN as exc:
            broken.add(type(exc).__name__)
            continue  # zepsuty wpis pokazuje dziennik; tu nie może zabrać ekranu z przyciskami
        for key, chance in fresh:
            if key not in found or (chance["accepted"] and not found[key]["accepted"]):
                found[key] = chance
    if broken:
        log.warning("ekran mózgu: okazje nieczytelne (%s)", ", ".join(sorted(broken)))
    return sorted(found.values(), key=lambda c: c["at_ms"], reverse=True)[:CHANCES]


def _votes(body: dict[str, Any]) -> dict[str, Any]:
    return {"readings": body["readings"], "missing": body["missing"]}
