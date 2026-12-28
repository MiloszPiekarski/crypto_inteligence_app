"""Polecenia właściciela (BA8): prośby z panelu i polecenie `owner` na serwerze.

Panel może tylko poprosić o zatrzymanie albo mniejsze ryzyko (`brain_requests`). Prośbę wykonuje
mózg: przed każdym cyklem i osobno co kilka sekund. Wpis dziennika i oznaczenie prośby idą
w jednej transakcji, więc nie da się jej ani zgubić, ani wykonać dwa razy.

Wznowienie robi tylko właściciel poleceniem na serwerze. Gdy czeka jakaś prośba, polecenie odmawia
i ją pokazuje, a unieważnia tylko te, których numery właściciel poda. Prośba, której nie widział,
czeka dalej i mózg ją wykona.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime

import psycopg

from goatcash.bot_core.api import RISK_FIELDS, Limits
from goatcash.brain._impl.ledger import (
    SHADOW_CAPITAL,
    ChangeLimit,
    Command,
    OwnerRestart,
    ReduceRisk,
    Start,
    State,
    Stop,
)
from goatcash.brain._impl.store import STOP_ATTEMPTS, Brain, BrainLedger, StaleStateError

LOG = logging.getLogger("goatcash.brain")
URL_VAR = "GOATCASH_DATABASE_URL"
WATCH_S = 3.0
# „Zmniejsz ryzyko” sprzed kwadransa mogło dotyczyć innego rynku; zatrzymanie nie wygasa.
_NEXT = """
SELECT r.id, r.kind, r.requested_by::text,
       r.kind = 'reduce_risk' AND r.created_at < clock_timestamp() - interval '15 minutes'
  FROM brain_requests r WHERE r.done_at IS NULL
 ORDER BY r.kind = 'reduce_risk', r.id LIMIT 1 FOR UPDATE OF r"""
_DONE = (
    "UPDATE brain_requests SET done_at = clock_timestamp(), outcome = %s, seq = %s WHERE id = %s"
)
_NEW_STOP = (
    "SELECT 1 FROM brain_ledger WHERE portfolio = 'shadow' AND seq > %s AND kind = 'stop' LIMIT 1"
)
_DROP = (
    "UPDATE brain_requests SET done_at = clock_timestamp(), outcome = 'superseded' "
    "WHERE id = ANY(%s) AND done_at IS NULL"
)
_WAITING = (
    "SELECT id, kind, to_char(created_at AT TIME ZONE 'UTC', 'DD.MM.YYYY HH24:MI') "
    "FROM brain_requests WHERE done_at IS NULL ORDER BY id"
)
KIND_NAMES = {
    "stop": "zatrzymaj",
    "stop_flatten": "zatrzymaj i zamknij pozycje",
    "reduce_risk": "zmniejsz ryzyko",
}
LIMIT_NAMES = {
    "risk_per_trade": "ryzyko jednej transakcji",
    "open_risk": "ryzyko wszystkich otwartych pozycji",
    "coin_exposure": "pozycja na jednej walucie",
    "group_exposure": "waluty, które chodzą razem",
    "market_exposure": "jedna strona rynku",
}


def run_requests(conn: psycopg.Connection) -> int:
    """Wykonaj wszystkie czekające prośby, zatrzymania najpierw; zwraca liczbę wykonanych."""
    done = 0
    for _ in range(STOP_ATTEMPTS):
        try:
            while True:
                with conn.transaction():
                    row = conn.execute(_NEXT).fetchone()
                    if row is None:
                        return done
                    number, kind, who, expired = row
                    seq = None
                    outcome = "expired" if expired else "done"
                    if outcome == "done":
                        seq = _obey(Brain(BrainLedger(conn)), kind, f"panel:{who}").seq
                    conn.execute(_DONE, (outcome, seq, number))
                done += outcome == "done"
                LOG.warning("prośba właściciela „%s”: %s, wpis %s", KIND_NAMES[kind], outcome, seq)
        except StaleStateError:  # cykl zapisał w tej samej chwili: od nowa na nowym stanie
            continue
    raise StaleStateError(f"prośba nie weszła mimo {STOP_ATTEMPTS} prób")


def _obey(brain: Brain, kind: str, by: str) -> State:
    if brain.state() is None:
        brain.run(Start(SHADOW_CAPITAL, brain.now_ms()))
    command: Command = (
        ReduceRisk(by, 0)
        if kind == "reduce_risk"
        else Stop("prośba z panelu", by, flatten=kind == "stop_flatten", at_ms=0)
    )
    return brain.run(command)  # chwilę polecenia stawia `Brain`


async def watch_requests(
    connect: Callable[[], psycopg.Connection],
    stop: asyncio.Event,
    pause: Callable[[asyncio.Event, float], Awaitable[bool]],
) -> None:
    """Prośby co 3 s na własnym połączeniu, także gdy cykl czeka na giełdę. Błąd nie kończy
    zadania: następna próba za chwilę, a przed cyklem prośby i tak sprawdza pętla."""
    conn: psycopg.Connection | None = None
    try:
        while not await pause(stop, WATCH_S):
            try:
                if conn is None:
                    conn = await asyncio.to_thread(connect)
                await asyncio.to_thread(run_requests, conn)
            except Exception as exc:  # treść błędu połączenia zawiera adres i konto
                LOG.error("prośby właściciela: niesprawdzone (%s)", type(exc).__name__)
                if conn is not None:
                    conn.close()
                    conn = None
    finally:
        if conn is not None:
            conn.close()


# --- polecenie na serwerze ----------------------------------------------------------------


def describe(state: State | None) -> str:
    if state is None:
        return "Mózg jeszcze nie zapisał żadnej decyzji."
    guard = state.guard
    lines = [
        f"Zatrzymany od {_when(guard.halt.at_ms)} przez {guard.halt.by}: {guard.halt.reason}."
        if guard.halt
        else "Ręcznie nie jest zatrzymany.",
        f"Wirtualny kapitał {guard.equity:.2f} USD, najwyższy {guard.peak:.2f} USD.",
    ]
    if guard.observation:
        lines.append("Strażnik wstrzymał handel po za dużym spadku kapitału.")
    return "\n".join(lines)


def _when(at_ms: int) -> str:
    return datetime.fromtimestamp(at_ms / 1000, UTC).strftime("%d.%m.%Y %H:%M UTC")


def restart(
    brain: Brain, conn: psycopg.Connection, by: str, *, accept_drawdown: bool, drop: Sequence[int]
) -> tuple[int, str]:
    """Wznów to, co właściciel widział. `drop` = numery próśb do unieważnienia.

    Zatrzymanie, które wchodzi w trakcie, wygrywa: zapisane zmienia stan, na którym liczymy
    wznowienie, a jeszcze niewykonane nie ma numeru w `drop`, więc mózg wykona je po wznowieniu."""
    seen = brain.state()
    if seen is None:
        return 1, "Nie ma czego wznawiać: dziennik jest pusty."
    waiting = conn.execute(_WAITING).fetchall()
    if any(number not in drop for number, _, _ in waiting):
        listed = "\n".join(
            f"  {number}: {KIND_NAMES[kind]}, {at} UTC" for number, kind, at in waiting
        )
        numbers = " ".join(str(number) for number, _, _ in waiting)
        return 1, (
            f"Czekają niewykonane prośby z panelu:\n{listed}\n"
            f"Jeśli chcesz je unieważnić, dodaj --drop-requests {numbers}."
        )
    for _ in range(STOP_ATTEMPTS):
        state = brain.state()  # przed sprawdzeniem: późniejsze zatrzymanie da `StaleStateError`
        # nie porównujemy stanu: ponowne „zatrzymaj” zostawia w nim powód pierwszego
        if conn.execute(_NEW_STOP, (seen.seq,)).fetchone():
            return 1, "W tej chwili przyszło nowe zatrzymanie, więc nic nie wznowiono."
        try:
            with conn.transaction():
                conn.execute(_DROP, (list(drop),))  # najpierw prośby, jak `run_requests`
                after = brain.run_on(state, OwnerRestart(by, accept_drawdown, 0))
        except StaleStateError:
            continue
        note = "Wznowiono."
        if after.guard.observation:
            note += (
                " Handel nadal stoi po za dużym spadku kapitału."
                " Zgodę na dalszą grę mimo spadku daje --accept-drawdown."
            )
        return 0, f"{note}\n{describe(after)}"
    return 1, "Nie udało się zapisać wznowienia, spróbuj jeszcze raz."


def restore_limits(brain: Brain, conn: psycopg.Connection, by: str) -> tuple[int, str]:
    """Limity obniżone przez „zmniejsz ryzyko” wracają do wartości początkowych po 24 h. Nowe
    „zmniejsz ryzyko” w tym czasie kasuje powrót (`LimitBook.request`)."""
    first = Limits()
    for _ in range(STOP_ATTEMPTS):
        state = brain.state()
        if state is None:
            return 1, "Nie ma czego przywracać: dziennik jest pusty."
        asked = {p.name for p in state.book.pending if p.value == getattr(first, p.name)}
        lowered = [
            n
            for n in RISK_FIELDS
            if n not in asked and getattr(state.book.active, n) < getattr(first, n)
        ]
        try:
            with conn.transaction():  # wszystkie limity albo żaden
                for name in lowered:
                    command = ChangeLimit(name, getattr(first, name), by, 0)
                    state = brain.run_on(state, command)
        except StaleStateError:
            continue
        return 0, describe_limits(state, brain.now_ms())
    return 1, "Nie udało się zapisać zmiany limitów, spróbuj jeszcze raz."


def describe_limits(state: State | None, now_ms: int) -> str:
    if state is None:
        return "Mózg jeszcze nie zapisał żadnej decyzji."
    book = state.book.at(now_ms)
    later = {p.name: p for p in book.pending}
    lines = ["Limity ryzyka w procentach kapitału:"]
    for name in RISK_FIELDS:
        line = f"  {LIMIT_NAMES[name]}: {getattr(book.active, name) * 100:.3f}%"
        if name in later:
            line += f", od {_when(later[name].effective_ms)}: {later[name].value * 100:.3f}%"
        lines.append(line)
    return "\n".join(lines)


def owner_from_args(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain owner")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="co teraz robi mózg")
    halt = commands.add_parser("stop", help="zatrzymaj nowe pozycje")
    halt.add_argument("--close-positions", action="store_true", help="zamknij też otwarte")
    halt.add_argument("--reason", default="polecenie na serwerze")
    again = commands.add_parser("restart", help="wznów po zatrzymaniu")
    again.add_argument("--accept-drawdown", action="store_true", help="mimo spadku kapitału")
    again.add_argument(
        "--drop-requests", type=int, nargs="+", default=[], metavar="NR", help="unieważnij prośby"
    )
    limits = commands.add_parser("limits", help="limity ryzyka")
    limits.add_argument(
        "--restore", action="store_true", help="po 24 h wróć do wartości początkowych"
    )
    args = parser.parse_args(argv)
    url = os.environ.get(URL_VAR, "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not url:
        sys.stderr.write(f"brak zmiennej {URL_VAR}\n")
        return 2
    code = 0
    try:
        with psycopg.connect(url, autocommit=True, connect_timeout=5) as conn:
            brain = Brain(BrainLedger(conn))
            if args.command == "restart":
                code, text = restart(
                    brain,
                    conn,
                    "właściciel",
                    accept_drawdown=args.accept_drawdown,
                    drop=args.drop_requests,
                )
            elif args.command == "stop":
                text = describe(
                    brain.stop(Stop(args.reason, "właściciel", args.close_positions, at_ms=0))
                )
            elif args.command == "limits" and args.restore:
                code, text = restore_limits(brain, conn, "właściciel")
            elif args.command == "limits":
                text = describe_limits(brain.state(), brain.now_ms())
            else:
                text = describe(brain.state())
    except psycopg.Error as exc:  # treść błędu połączenia zawiera adres i konto
        sys.stderr.write(f"baza niedostępna: {type(exc).__name__}\n")
        return 2
    sys.stdout.write(text + "\n")
    return code
