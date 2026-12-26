"""Łańcuch wpisów portfela: strażnik, limity i biurko wynikają wyłącznie z dziennika (BA2, N2).

Jeden portfel to ciąg wpisów numerowanych od 1. Każdy wpis powstaje z poprzedniego stanu i jednego
polecenia: cyklu decyzji, nowych cen dla biurka, wpłaty, zatrzymania, wznowienia albo zmiany limitu.
Dwie rzeczy wynikają z tego same:

- **porównaj i zamień:** wpis z numerem, który już jest w bazie, nie wejdzie. Cykl policzony na
  stanie sprzed zatrzymania przepada razem ze swoimi zgodami i trzeba go policzyć od nowa.
  Karta obowiązuje dopiero po zapisie wpisu;
- **łańcuch sum:** suma wpisu obejmuje sumę poprzedniego, a `verify` odtwarza wszystko od
  początku. Podmiana, usunięcie albo przestawienie wpisu wychodzi na jaw, o ile znamy ostatnią
  sumę (obcięcia końcówki sam łańcuch nie wykryje).

Ten moduł nie zna bazy (zapis: `store.py`), więc te same reguły działają w testach i na żywo.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from typing import Any, Literal, cast

from goatcash.bot_core.api import (
    GuardState,
    LimitBook,
    halt,
    on_cash_flow,
    on_equity,
    resume,
)
from goatcash.brain._impl.decision import CycleInput, CycleOutput
from goatcash.brain._impl.desk import (
    MINUTE_MS,
    Closed,
    Desk,
    Late,
    Minute,
    Rate,
    accept,
    advance,
)
from goatcash.brain._impl.journal import (
    JournalError,
    canonical,
    decode,
    encode,
    engine_id,
    record,
    replay,
)

SCHEMA = "brain-ledger-2"
GENESIS = "0" * 64
PORTFOLIOS = ("shadow",)  # portfel A/B dojdzie z pierwszym wpisem listy dowodów (BA-9)
Portfolio = Literal["shadow"]


# --- polecenia ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Start:
    equity: Decimal
    at_ms: int


@dataclass(frozen=True, slots=True)
class Prices:
    """Nowe minuty i stawki dla otwartych transakcji; wycenę kapitału liczy biurko, więc nikt
    nie może jej podać z zewnątrz."""

    minutes: tuple[Minute, ...]
    rates: tuple[Rate, ...]
    at_ms: int
    given_up: tuple[str, ...] = ()  # pary, o które giełda od dawna nie ma świec


@dataclass(frozen=True, slots=True)
class CashFlow:
    amount: Decimal
    at_ms: int


@dataclass(frozen=True, slots=True)
class Stop:
    reason: str
    by: str
    flatten: bool
    at_ms: int


@dataclass(frozen=True, slots=True)
class OwnerRestart:
    """Tylko świadoma decyzja właściciela; żaden automat nie może tego polecenia wystawić."""

    by: str
    accept_drawdown: bool
    at_ms: int


@dataclass(frozen=True, slots=True)
class ChangeLimit:
    name: str
    value: Decimal
    by: str
    at_ms: int


@dataclass(frozen=True, slots=True)
class ReduceRisk:
    by: str
    at_ms: int


Command = Start | Prices | CashFlow | Stop | OwnerRestart | ChangeLimit | ReduceRisk
KINDS: dict[str, type[Command]] = {
    "start": Start,
    "prices": Prices,
    "cash": CashFlow,
    "stop": Stop,
    "restart": OwnerRestart,
    "limit": ChangeLimit,
    "reduce_risk": ReduceRisk,
}
_NAMES: dict[type[Command], str] = {v: k for k, v in KINDS.items()}
CYCLE = "cycle"
SHADOW_CAPITAL = Decimal(10_000)  # wirtualny kapitał portfela cienia


class OutOfOrderError(JournalError):
    """Wpis wcześniejszy niż ostatni albo druga decyzja w tej samej minucie."""


@dataclass(frozen=True, slots=True)
class Times:
    at_ms: int  # chwila wpisu
    cycle_ms: int  # chwila ostatniego cyklu decyzji, 0 = jeszcze nie było


@dataclass(frozen=True, slots=True)
class Inside:
    """To, co zmieniają polecenia: strażnik, limity i biurko."""

    guard: GuardState
    book: LimitBook
    desk: Desk


# --- wpisy --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class State:
    """Stan portfela po ostatnim wpisie."""

    portfolio: Portfolio
    seq: int
    digest: str
    guard: GuardState
    book: LimitBook
    desk: Desk
    times: Times


@dataclass(frozen=True, slots=True)
class Row:
    """Jeden wpis tak, jak leży w bazie."""

    portfolio: str
    seq: int
    kind: str
    prev_digest: str
    body: str
    digest: str


def chain_digest(prev_digest: str, body: str) -> str:
    return hashlib.sha256(f"{prev_digest}\n{body}".encode()).hexdigest()


def execute(portfolio: Portfolio, state: State | None, command: Command) -> tuple[Row, State]:
    """Wpis dla polecenia innego niż cykl i stan po nim."""
    if portfolio not in PORTFOLIOS:
        raise JournalError(f"nieznany portfel: {portfolio}")
    kind = type(command)
    stored = encode(command)
    if encode(decode(kind, stored)) != stored:
        raise JournalError("polecenia nie da się odtworzyć z zapisu")
    with localcontext(Context(prec=28)):
        after, closed, late = _apply(state, command)
    times = _next_times(state, command.at_ms)
    doc = {
        "schema": SCHEMA,
        "portfolio": portfolio,
        "kind": _NAMES[kind],
        "last_cycle_ms": times.cycle_ms,
        "command": stored,
        "guard": encode(after.guard),
        "book": encode(after.book),
        "desk": encode(after.desk),
    }
    if kind is Prices:  # jedyne polecenie liczone regułami biurka, więc z wersją silnika
        doc |= {"engine": engine_id(), "closed": encode(closed), "late": encode(late)}
    return _append(portfolio, state, _NAMES[kind], canonical(doc), after, times)


def decide(state: State, cycle: CycleInput) -> tuple[Row, State, CycleOutput]:
    """Wpis cyklu decyzji. Cykl musi być policzony na bieżącym stanie portfela."""
    if encode((cycle.guard, cycle.book, cycle.positions)) != encode(
        (state.guard, state.book, state.desk.positions())
    ):
        raise JournalError("cykl policzony na innym stanie strażnika, limitów albo pozycji")
    late = [o.symbol for o in cycle.opportunities if not state.desk.allows(o.symbol, o.decided_ms)]
    if late:
        raise JournalError(f"okazja sprzed końca poprzedniej transakcji: {', '.join(late)}")
    times = _next_times(state, cycle.now_ms, cycle=True)
    entry = record(cycle)
    desk = accept(state.desk, entry.output.cards)
    if entry.output.guard.anomaly_until_ms > state.guard.anomaly_until_ms:
        # anomalia wstrzymuje nowe pozycje, więc czekające zlecenia przepadają od tej chwili
        desk = desk.stopped(cycle.now_ms, flatten=False)
    after = Inside(entry.output.guard, cycle.book, desk)
    body = canonical(
        {
            "schema": SCHEMA,
            "portfolio": state.portfolio,
            "kind": CYCLE,
            "cycle": json.loads(entry.text),
            "desk": encode(after.desk),
        }
    )
    row, new = _append(state.portfolio, state, CYCLE, body, after, times)
    return row, new, entry.output


def _next_times(state: State | None, at_ms: int, *, cycle: bool = False) -> Times:
    """Czas w dzienniku płynie tylko naprzód: data wsteczna ominęłaby 24 h czekania na
    poluzowanie limitu, a dwa cykle w jednej minucie dałyby dwie zgody z tych samych danych."""
    before = Times(0, 0) if state is None else state.times
    if at_ms < before.at_ms:
        raise OutOfOrderError(f"wpis z {at_ms} wcześniejszy niż ostatni z {before.at_ms}")
    if not cycle:
        return Times(at_ms, before.cycle_ms)
    if at_ms // MINUTE_MS <= before.cycle_ms // MINUTE_MS:
        raise OutOfOrderError("w tej minucie decyzja już zapadła")
    return Times(at_ms, at_ms)


def _append(  # noqa: PLR0913, PLR0917
    portfolio: Portfolio, state: State | None, kind: str, body: str, after: Inside, times: Times
) -> tuple[Row, State]:
    if state is not None and state.portfolio != portfolio:
        raise JournalError(f"stan portfela {state.portfolio}, a wpis dla {portfolio}")
    seq = 1 if state is None else state.seq + 1
    prev = GENESIS if state is None else state.digest
    digest = chain_digest(prev, body)
    return (
        Row(portfolio, seq, kind, prev, body, digest),
        State(portfolio, seq, digest, after.guard, after.book, after.desk, times),
    )


def _apply(  # noqa: PLR0911
    state: State | None, command: Command
) -> tuple[Inside, tuple[Closed, ...], tuple[Late, ...]]:
    """Stan po poleceniu, transakcje, które się przy nim zakończyły, i korekty wcześniejszych."""
    if isinstance(command, Start):
        if state is not None:
            raise JournalError("portfel już działa: drugi start skasowałby stratę i zatrzymanie")
        guard = GuardState.start(command.equity, command.at_ms)
        return Inside(guard, LimitBook(), Desk(command.equity)), (), ()
    if state is None:
        raise JournalError("portfel bez wpisu początkowego")
    guard, book, desk = state.guard, state.book, state.desk
    match command:
        case Prices(minutes, rates, at_ms, given_up):
            desk, closed, late = advance(desk, minutes, rates, guard, at_ms, given_up)
            # wycena jest tak świeża, jak najstarsza cena otwartej pozycji
            known = min([at_ms, *(t.next_ms for t in desk.trades if t.opened_ms is not None)])
            guard = on_equity(guard, desk.equity(), known, book)
            return Inside(guard, book, desk), closed, late
        case CashFlow(amount, _):
            desk = replace(desk, cash=desk.cash + amount)
            return Inside(on_cash_flow(guard, amount), book, desk), (), ()
        case Stop(reason, by, flatten, at_ms):
            desk = desk.stopped(at_ms, flatten=flatten)
            guard = halt(guard, reason, by, at_ms, flatten=flatten)
            return Inside(guard, book, desk), (), ()
        case OwnerRestart(by, accept, at_ms):
            return Inside(resume(guard, by, at_ms, accept_drawdown=accept), book, desk), (), ()
        case ChangeLimit(name, value, _, at_ms):
            return Inside(guard, book.request(name, value, at_ms), desk), (), ()
        case ReduceRisk(_, at_ms):
            return Inside(guard, book.reduce_risk(at_ms), desk), (), ()


# --- odczyt i sprawdzenie -----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Verified:
    state: State | None
    replayed: int  # wpisy policzone od nowa z tym samym wynikiem
    checked: int  # wpisy sprzed podanej sumy: sprawdził je `replay` dawnej wersji


def verify(
    rows: Iterable[Row], *, head: str | None = None, checked_to: str | None = None
) -> Verified:
    """Odtwórz portfel od pierwszego wpisu; każda niezgodność to `JournalError`.

    `head` = ostatnia znana suma: wykrywa też obciętą końcówkę.

    `checked_to` = ostatnia suma, którą przed zmianą reguł podał `replay` poprzedniej wersji.
    Tamtych decyzji nowy kod nie umie policzyć, ale łańcuch z tą samą sumą to dokładnie te same
    wpisy, które stary kod sprawdził. Wpis innej wersji poza tą częścią to zawsze błąd, więc nikt
    nie dopisze zmiany stanu pod dawną wersją (recenzje R2, U2, W1)."""
    state: State | None = None
    replayed = old = 0
    waiting = checked_to is not None
    before: Row | None = None
    for row in rows:
        try:
            if waiting:
                _linked(before, row)
                before = row
                old += 1
                waiting = row.digest != checked_to
                if not waiting:
                    state = restore(row)
                continue
            again, state = _redo(state, row)
        except JournalError:
            raise
        except (ValueError, TypeError, LookupError, ArithmeticError) as exc:
            raise JournalError(f"wpis {row.seq}: {type(exc).__name__}: {exc}") from exc
        if again != row:
            raise JournalError(f"wpis {row.seq}: treść, numer albo suma nie zgadza się")
        replayed += 1
    if waiting:
        raise JournalError("w dzienniku nie ma wpisu z podaną sumą (`checked_to`)")
    if head is not None and (GENESIS if state is None else state.digest) != head:
        raise JournalError("łańcuch kończy się inną sumą niż oczekiwana")
    return Verified(state, replayed, old)


def _linked(before: Row | None, row: Row) -> None:
    """Czy wpis sprawdzony już wcześniej nadal łączy się z poprzednim i ma swoją sumę."""
    seq, prev = (0, GENESIS) if before is None else (before.seq, before.digest)
    if (row.seq, row.prev_digest) != (seq + 1, prev):
        raise JournalError(f"wpis {row.seq}: nie wynika z poprzedniego")
    if before is not None and row.portfolio != before.portfolio:
        raise JournalError(f"wpis {row.seq}: inny portfel")
    if chain_digest(row.prev_digest, row.body) != row.digest:
        raise JournalError(f"wpis {row.seq}: zła suma")
    read_body(row)


def restore(row: Row) -> State:
    """Stan po ostatnim wpisie bez czytania całego dziennika; suma wpisu jest sprawdzona."""
    if row.portfolio not in PORTFOLIOS or chain_digest(row.prev_digest, row.body) != row.digest:
        raise JournalError(f"wpis {row.seq}: zły portfel albo suma")
    after = _after(row)
    times = _times(row)
    return State(row.portfolio, row.seq, row.digest, after.guard, after.book, after.desk, times)


def _times(row: Row) -> Times:
    doc = read_body(row)
    if row.kind == CYCLE:
        now = decode(int, doc["cycle"]["input"]["now_ms"])
        return Times(now, now)
    return Times(decode(int, doc["command"]["at_ms"]), decode(int, doc["last_cycle_ms"]))


def _after(row: Row) -> Inside:
    """Stan zapisany we wpisie."""
    doc = read_body(row)
    try:
        if row.kind == CYCLE:
            cycle = doc["cycle"]
            guard, book, desk = cycle["output"]["guard"], cycle["input"]["book"], doc["desk"]
        else:
            guard, book, desk = doc["guard"], doc["book"], doc["desk"]
    except (KeyError, TypeError) as exc:
        raise JournalError(f"wpis {row.seq}: brak stanu po wpisie") from exc
    return Inside(decode(GuardState, guard), decode(LimitBook, book), decode(Desk, desk))


def _redo(state: State | None, row: Row) -> tuple[Row, State]:
    doc = read_body(row)
    if row.kind != CYCLE:
        if row.kind not in KINDS:
            raise JournalError(f"wpis {row.seq}: nieznany rodzaj {row.kind}")
        if KINDS[row.kind] is Prices and doc["engine"] != engine_id():
            raise JournalError(
                f"wpis {row.seq} z innej wersji silnika {doc['engine']}: sprawdź go tamtą wersją"
            )
        command = decode(KINDS[row.kind], doc["command"])
        return execute(cast(Portfolio, row.portfolio), state, command)
    if state is None:
        raise JournalError("portfel bez wpisu początkowego")
    replay(canonical(doc["cycle"]))  # osobno: podaje, czy zawiodła suma czy decyzja
    again, after, _ = decide(state, decode(CycleInput, doc["cycle"]["input"]))
    return again, after


def read_body(row: Row) -> dict[str, Any]:
    try:
        doc: Any = json.loads(row.body)
    except (ValueError, RecursionError) as exc:
        raise JournalError("wpis nie jest poprawnym JSON") from exc
    if not isinstance(doc, dict):
        raise JournalError("wpis nie jest obiektem JSON")
    body = cast("dict[str, Any]", doc)
    # suma obejmuje tylko treść, więc rodzaj i portfel są też w niej (recenzja X1)
    if (body.get("portfolio"), body.get("kind")) != (row.portfolio, row.kind):
        raise JournalError(f"wpis {row.seq}: rodzaj albo portfel inny niż w treści")
    return body
