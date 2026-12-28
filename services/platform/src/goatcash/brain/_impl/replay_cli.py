"""`python -m goatcash.brain replay`: odtwarza cały dziennik portfela i mówi, czy się zgadza.

Tylko odczyt. Adres bazy z `GOATCASH_DATABASE_URL`, nigdy z argumentu (byłby widoczny w `ps`).
Kody wyjścia: 0 = zgodny, 1 = niezgodność, 2 = zły sposób użycia albo brak bazy, 3 = zgodny do
podanej sumy, reszty nie zdążono sprawdzić w `--seconds`, 4 = pusty dziennik. Skrypt wdrożenia czyta
kody, bo tekst niezgodności może zawierać treść podrobionego wpisu."""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable, Generator, Iterator, Sequence

import psycopg

from goatcash.brain._impl import regime
from goatcash.brain._impl.journal import JournalError, engine_id
from goatcash.brain._impl.ledger import PORTFOLIOS, Row, verify
from goatcash.brain._impl.store import BrainLedger

URL_VAR = "GOATCASH_DATABASE_URL"


def engine_from_args(argv: Sequence[str]) -> int:
    """`python -m goatcash.brain engine`: wersja silnika obrazu. Wdrożenie porównuje nią stary
    i nowy obraz: inna wersja = dziennik musi najpierw sprawdzić stara (ADR-0014, BA-17)."""
    argparse.ArgumentParser(prog="python -m goatcash.brain engine").parse_args(argv)
    sys.stdout.write(engine_id() + "\n")
    return 0


NOT_MEASURED = 5


def detector_from_args(argv: Sequence[str]) -> int:
    """`python -m goatcash.brain detector`: czy detektor tego obrazu ma zaliczony pomiar
    (`MEASURED`). Kod 5 = nie ma, a `brain-up.sh` nie zaczyna wtedy pustego dziennika."""
    argparse.ArgumentParser(prog="python -m goatcash.brain detector").parse_args(argv)
    ready = regime.VERSION == regime.MEASURED
    sys.stdout.write(f"{'zmierzony' if ready else 'bez zaliczonego pomiaru'} {regime.VERSION}\n")
    return 0 if ready else NOT_MEASURED


class Within:
    """Wpisy do upływu czasu. Zegar rusza po wpisie `checked_to`: część sprawdzoną wcześniej trzeba
    przejść całą, a co najmniej jeden nowy wpis przechodzi zawsze, więc powtarzanie kończy pracę."""

    def __init__(
        self,
        rows: Generator[Row] | Sequence[Row],
        seconds: float | None,
        checked_to: str | None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._rows, self._seconds, self._from, self._clock = rows, seconds, checked_to, clock
        self.cut = False

    def __iter__(self) -> Iterator[Row]:
        old = self._from is not None
        end = float("inf")
        for row in self._rows:
            if self._clock() > end:
                self.cut = True
                if not isinstance(self._rows, Sequence):
                    self._rows.close()  # kończy transakcję odczytu: dalej idzie następne pytanie
                return
            yield row
            if old:
                old = row.digest != self._from
            elif self._seconds is not None and end == float("inf"):
                end = self._clock() + self._seconds


def replay_from_args(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain replay")
    parser.add_argument("--portfolio", choices=PORTFOLIOS, default="shadow")
    parser.add_argument("--head", help="ostatnia znana suma: wykrywa obciętą końcówkę")
    parser.add_argument(
        "--checked-to", help="po zmianie reguł: ostatnia suma z `replay` poprzedniej wersji"
    )
    parser.add_argument("--seconds", type=float, help="najwyżej tyle liczenia nowych wpisów")
    args = parser.parse_args(argv)
    if args.head is not None and args.seconds is not None:
        parser.error("--head wymaga całego dziennika, więc nie łączy się z --seconds")
    url = os.environ.get(URL_VAR, "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not url:
        sys.stderr.write(f"brak zmiennej {URL_VAR}\n")
        return 2
    try:
        with psycopg.connect(url, autocommit=True, connect_timeout=5) as conn:
            conn.read_only = True
            ledger = BrainLedger(conn)
            rows = Within(ledger.rows(args.portfolio), args.seconds, args.checked_to)
            done = verify(rows, head=args.head, checked_to=args.checked_to)
            far = ledger.far_from_clock(args.portfolio, done.checked)
    except JournalError as exc:
        sys.stdout.write(f"NIEZGODNY: {exc}\n")
        return 1
    except psycopg.Error as exc:  # treść błędu połączenia zawiera adres i konto
        sys.stderr.write(f"baza niedostępna: {type(exc).__name__}\n")
        return 2
    if done.state is None:
        sys.stdout.write("dziennik pusty: nie ma czego sprawdzić\n")
        return 4
    if far is not None:
        sys.stdout.write(f"NIEZGODNY: wpis {far} ma inną chwilę niż zegar bazy\n")
        return 1
    sys.stdout.write(
        f"{'CZĘŚĆ ZGODNA' if rows.cut else 'ZGODNY'}: {done.state.seq} wpisów, "
        f"policzone od nowa {done.replayed}, sprawdzone wcześniej starą wersją {done.checked}\n"
        f"ostatnia suma {done.state.digest}\n"
    )
    return 3 if rows.cut else 0
