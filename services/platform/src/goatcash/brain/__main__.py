"""Polecenia modułu brain: `study` (badanie rodzin M3 na historii, przed zamrożonym okresem),
`crash` (strażnik i biurko w pięciu krachach),
`regime` (uczenie i pomiar detektora stanu rynku), `live` (pętla decyzji co minutę) i `replay`
(odtworzenie dziennika decyzji z bazy)."""

from __future__ import annotations

import sys

from goatcash.brain.api import (
    crash_from_args,
    live_from_args,
    regime_from_args,
    replay_from_args,
    study_from_args,
)

USAGE = (
    "użycie: python -m goatcash.brain study --history-root … --registry …\n"
    "        python -m goatcash.brain regime --history-root … --out PLIK [--live]\n"
    "        python -m goatcash.brain crash --history-root … --out PLIK\n"
    "        python -m goatcash.brain live [--regime PLIK]\n"
    "        python -m goatcash.brain replay [--head SUMA]\n"
)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    match args[:1]:
        case ["study"]:
            return study_from_args(args[1:])
        case ["regime"]:
            return regime_from_args(args[1:])
        case ["crash"]:
            return crash_from_args(args[1:])
        case ["live"]:
            return live_from_args(args[1:])
        case ["replay"]:
            return replay_from_args(args[1:])
        case _:
            sys.stderr.write(USAGE)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
