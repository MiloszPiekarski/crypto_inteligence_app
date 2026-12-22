"""Polecenia modułu backtest: `lab` (raport strategii odniesienia na historii, krok M2)."""

from __future__ import annotations

import sys

from goatcash.backtest.api import lab_from_args


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] != "lab":
        sys.stderr.write("użycie: python -m goatcash.backtest lab --history-root … --registry …\n")
        return 2
    return lab_from_args(args[1:])


if __name__ == "__main__":
    raise SystemExit(main())
