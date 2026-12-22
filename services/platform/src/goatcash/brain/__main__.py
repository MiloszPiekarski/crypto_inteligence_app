"""Polecenia modułu brain: `study` (badanie rodzin M3 na historii, przed zamrożonym okresem)."""

from __future__ import annotations

import sys

from goatcash.brain.api import study_from_args


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] != "study":
        sys.stderr.write("użycie: python -m goatcash.brain study --history-root … --registry …\n")
        return 2
    return study_from_args(args[1:])


if __name__ == "__main__":
    raise SystemExit(main())
