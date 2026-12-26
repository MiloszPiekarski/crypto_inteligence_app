"""Zapis łańcucha wpisów w Postgresie metodą „porównaj i zamień” (BA2, N2; migracja 0031).

`append` albo zapisuje następny wpis, albo rzuca `StaleStateError`: ktoś zapisał wcześniej
(np. właściciel zatrzymał handel), więc wynik policzony na starym stanie przepada. Nie ma
ponawiania zapisu tego samego wpisu: wywołujący czyta stan i liczy od nowa.

`Brain` łączy to w jedną całość: polecenie albo cykl, zapis i dopiero potem wynik. Zgody
strażnika z cyklu, którego nie udało się zapisać, nigdy nie wychodzą na zewnątrz.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from dataclasses import fields, replace

import psycopg

from goatcash.brain._impl.decision import CycleInput, CycleOutput
from goatcash.brain._impl.journal import JournalError
from goatcash.brain._impl.ledger import (
    SHADOW_CAPITAL,
    Command,
    OutOfOrderError,
    Portfolio,
    Prices,
    Row,
    Start,
    State,
    Stop,
    decide,
    execute,
    restore,
)

_LAST = (
    "SELECT portfolio, seq, kind, prev_digest, body, digest FROM brain_ledger "
    "WHERE portfolio = %s ORDER BY seq DESC LIMIT 1"
)
_ALL = (
    "SELECT portfolio, seq, kind, prev_digest, body, digest FROM brain_ledger "
    "WHERE portfolio = %s ORDER BY seq"
)
_INSERT = (
    "INSERT INTO brain_ledger (portfolio, seq, kind, prev_digest, body, digest) "
    "VALUES (%s, %s, %s, %s, %s, %s)"
)
# Wpis, którego własna chwila odbiega od zegara bazy: ktoś podał datę wsteczną albo zegar kłamie.
_FAR = """
SELECT seq FROM brain_ledger
 WHERE portfolio = %s AND seq > %s AND abs(extract(epoch FROM created_at) * 1000 - (
        CASE WHEN kind = 'cycle' THEN body::jsonb #>> '{cycle,input,now_ms}'
             ELSE body::jsonb #>> '{command,at_ms}' END)::numeric) > %s
 ORDER BY seq LIMIT 1"""
MAX_CLOCK_GAP_MS = 5 * 60_000
MAX_WRITE_GAP_MS = 60_000
STOP_ATTEMPTS = 20


class StaleStateError(RuntimeError):
    """Portfel ma już nowszy wpis: policz od nowa na bieżącym stanie."""


class ClockError(OutOfOrderError):
    """Chwila wpisu nie zgadza się z zegarem bazy. Taki wpis zablokowałby dziennik, bo czas
    płynie w nim tylko naprzód (recenzja U3)."""


class BrainLedger:
    """Dostęp do tabeli `brain_ledger`; połączenie należy do wywołującego (`autocommit`)."""

    def __init__(self, conn: psycopg.Connection) -> None:
        if not conn.autocommit:
            raise ValueError(
                "dziennik wymaga połączenia z autocommit: zapis ma być widoczny od razu"
            )
        self._conn = conn

    def last(self, portfolio: Portfolio) -> State | None:
        row = self._conn.execute(_LAST, (portfolio,)).fetchone()
        return None if row is None else restore(Row(*row))

    def rows(self, portfolio: Portfolio) -> Generator[Row]:
        """Cały łańcuch od początku, porcjami (do `ledger.verify`)."""
        with self._conn.transaction(), self._conn.cursor("brain_ledger_rows") as cur:
            cur.itersize = 200
            cur.execute(_ALL, (portfolio,))
            for row in cur:
                yield Row(*row)

    def far_from_clock(self, portfolio: Portfolio, after: int = 0) -> int | None:
        """Numer pierwszego wpisu po `after`, którego chwila różni się od zegara bazy o ponad
        5 minut."""
        row = self._conn.execute(_FAR, (portfolio, after, MAX_CLOCK_GAP_MS)).fetchone()
        return None if row is None else int(row[0])

    def now_ms(self) -> int:
        """Zegar bazy: jeden dla mózgu i dla poleceń z innych komputerów."""
        row = self._conn.execute(
            "SELECT floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint"
        ).fetchone()
        assert row is not None  # noqa: S101
        return int(row[0])

    def append(self, row: Row) -> None:
        try:
            self._conn.execute(
                _INSERT,
                (row.portfolio, row.seq, row.kind, row.prev_digest, row.body, row.digest),
            )
        except (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure) as exc:
            raise StaleStateError(
                f"{row.portfolio}: wpis {row.seq} już jest albo brak poprzedniego"
            ) from exc


def _plain(text: str) -> str:
    return text.replace("\0", "?").encode("utf-8", "replace").decode("utf-8")


class Brain:
    """Jedyna droga zmiany stanu portfela: policz, zapisz, dopiero potem oddaj wynik."""

    def __init__(self, ledger: BrainLedger, portfolio: Portfolio = "shadow") -> None:
        self._ledger = ledger
        self._portfolio: Portfolio = portfolio

    def state(self) -> State | None:
        return self._ledger.last(self._portfolio)

    def run(self, command: Command) -> State:
        state = self.state()
        if isinstance(command, Start | Prices):
            self._check_clock(command.at_ms)
        row, after = execute(self._portfolio, state, self._stamped(command, state))
        self._ledger.append(row)
        return after

    def _check_clock(self, at_ms: int) -> None:
        gap = at_ms - self._ledger.now_ms()
        if abs(gap) > MAX_WRITE_GAP_MS:
            raise ClockError(f"chwila wpisu różni się od zegara bazy o {gap / 1000:.0f} s")

    def _stamped(self, command: Command, state: State | None) -> Command:
        """Chwilę polecenia właściciela stawia ten kod, nie wywołujący: inaczej data sprzed doby
        ominęłaby 24 h czekania na poluzowanie limitu, a data z przyszłości zatrzymałaby mózg.
        Tekst bez znaków, których baza nie zapisze albo potem nie przeczyta."""
        if isinstance(command, Start | Prices):
            return command
        now = max(self._ledger.now_ms(), 0 if state is None else state.times.at_ms)
        texts = {
            f.name: _plain(value)
            for f in fields(command)
            if isinstance(value := getattr(command, f.name), str)
        }
        return replace(command, at_ms=now, **texts)

    def stop(self, command: Stop) -> State:
        """Zatrzymanie musi się udać: mimo cykli zapisujących równolegle, przed pierwszym cyklem
        i z powodem, którego baza nie przyjmie."""
        for _ in range(STOP_ATTEMPTS):
            try:
                if self.state() is None:
                    self.run(Start(SHADOW_CAPITAL, self._ledger.now_ms()))
                return self.run(command)
            except StaleStateError:
                continue
        raise StaleStateError(f"zatrzymanie nie weszło mimo {STOP_ATTEMPTS} prób")

    def cycle(self, build: Callable[[State], CycleInput]) -> tuple[State, CycleOutput]:
        """`build` dostaje bieżący stan i dokłada dane rynku oraz okazje."""
        state = self.state()
        if state is None:
            raise JournalError("portfel bez wpisu początkowego")
        cycle = build(state)
        self._check_clock(cycle.now_ms)
        row, after, output = decide(state, cycle)
        self._ledger.append(row)
        return after, output
