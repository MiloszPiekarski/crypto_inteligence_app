"""`python -m goatcash.brain replay`: odtwarza cały dziennik portfela i mówi, czy się zgadza.

Tylko odczyt. Adres bazy z `GOATCASH_DATABASE_URL`, nigdy z argumentu (byłby widoczny w `ps`).
Kody wyjścia: 0 = zgodny, 1 = niezgodność albo pusty dziennik, 2 = zły sposób użycia albo brak
bazy."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

import psycopg

from goatcash.brain._impl.journal import JournalError
from goatcash.brain._impl.ledger import PORTFOLIOS, verify
from goatcash.brain._impl.store import BrainLedger

URL_VAR = "GOATCASH_DATABASE_URL"


def replay_from_args(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain replay")
    parser.add_argument("--portfolio", choices=PORTFOLIOS, default="shadow")
    parser.add_argument("--head", help="ostatnia znana suma: wykrywa obciętą końcówkę")
    parser.add_argument(
        "--checked-to", help="po zmianie reguł: ostatnia suma z `replay` poprzedniej wersji"
    )
    args = parser.parse_args(argv)
    url = os.environ.get(URL_VAR, "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not url:
        sys.stderr.write(f"brak zmiennej {URL_VAR}\n")
        return 2
    try:
        with psycopg.connect(url, autocommit=True, connect_timeout=5) as conn:
            conn.read_only = True
            ledger = BrainLedger(conn)
            done = verify(ledger.rows(args.portfolio), head=args.head, checked_to=args.checked_to)
            far = ledger.far_from_clock(args.portfolio)
    except JournalError as exc:
        sys.stdout.write(f"NIEZGODNY: {exc}\n")
        return 1
    except psycopg.Error as exc:  # treść błędu połączenia zawiera adres i konto
        sys.stderr.write(f"baza niedostępna: {type(exc).__name__}\n")
        return 2
    if done.state is None:
        sys.stdout.write("dziennik pusty: nie ma czego sprawdzić\n")
        return 1
    if far is not None:
        sys.stdout.write(f"NIEZGODNY: wpis {far} ma inną chwilę niż zegar bazy\n")
        return 1
    sys.stdout.write(
        f"ZGODNY: {done.state.seq} wpisów, policzone od nowa {done.replayed}, "
        f"sprawdzone wcześniej starą wersją {done.checked}\n"
        f"ostatnia suma {done.state.digest}\n"
    )
    return 0
