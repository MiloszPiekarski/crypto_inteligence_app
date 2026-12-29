"""`python -m goatcash.brain week`: raport tygodnia z dziennika, ten sam co na ekranie biurka.

Tylko odczyt, kontem `goatcash_desk` (jak ekran). Adres i hasło z tych samych zmiennych co proces
api, nigdy z argumentów (byłyby widoczne w `ps`). Kody wyjścia: 0 = raport, 2 = zły sposób użycia
albo brak bazy."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

import psycopg

from goatcash.brain._impl.screen import DeskScreen
from goatcash.brain._impl.week import MAX_BACK, text

URL_VAR, PASSWORD_VAR = "GOATCASH_DESK_DATABASE_URL", "GOATCASH_DESK_DATABASE_PASSWORD"


def week_from_args(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain week")
    parser.add_argument("--back", type=int, default=0, help="0 = ten tydzień, 1 = poprzedni")
    back = int(parser.parse_args(argv).back)
    if not 0 <= back <= MAX_BACK:
        parser.error(f"--back: od 0 do {MAX_BACK}")
    url = os.environ.get(URL_VAR)
    if not url:
        sys.stderr.write(f"brak zmiennej {URL_VAR}\n")
        return 2
    try:
        found = DeskScreen.from_url(url, os.environ.get(PASSWORD_VAR)).week(back)
    except psycopg.errors.QueryCanceled:
        sys.stderr.write("baza nie zdążyła odpowiedzieć w limicie czasu\n")
        return 2
    except psycopg.Error as exc:  # treść błędu połączenia zawiera adres i konto
        sys.stderr.write(f"baza niedostępna: {type(exc).__name__}\n")
        return 2
    sys.stdout.write(text(found))
    return 0
