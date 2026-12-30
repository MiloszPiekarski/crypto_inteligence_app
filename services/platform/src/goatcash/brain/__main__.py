"""Polecenia modułu brain: `study` (badanie rodzin M3 na historii, przed zamrożonym okresem),
`critic` (przyczyny strat i próba zmiany jednej reguły), `plans` (jeden cel czy wyjście na raty),
`crash` (strażnik i biurko w pięciu krachach), `crash-live` (cały mózg w tych samych krachach),
`regime` (pomiar detektora stanu rynku na historii), `live` (pętla decyzji co minutę) i `replay`
(odtworzenie dziennika decyzji z bazy), `engine` (wersja silnika),
`detector` (czy ma zaliczony pomiar), `owner` (stan, zatrzymanie i wznowienie przez
właściciela), `news` (usługa analityka newsów), `week` (raport tygodnia z dziennika),
`compare` (czy transakcje na żywo zgadzają się z badaniem na historii)."""

from __future__ import annotations

import sys

from goatcash.brain.api import (
    compare_from_args,
    crash_from_args,
    crash_live_from_args,
    critic_from_args,
    detector_from_args,
    engine_from_args,
    events_from_args,
    live_from_args,
    news_from_args,
    owner_from_args,
    plans_from_args,
    regime_from_args,
    replay_from_args,
    study_from_args,
    week_from_args,
)

USAGE = (
    "użycie: python -m goatcash.brain study --history-root … --registry …\n"
    "        python -m goatcash.brain regime --history-root … --out PLIK\n"
    "        python -m goatcash.brain crash --history-root … --out PLIK\n"
    "        python -m goatcash.brain crash-live --history-root … --out PLIK\n"
    "        python -m goatcash.brain critic --history-root … --registry …\n"
    "        python -m goatcash.brain plans --history-root … --registry …\n"
    "        python -m goatcash.brain live\n"
    "        python -m goatcash.brain replay [--head SUMA]\n"
    "        python -m goatcash.brain engine\n"
    "        python -m goatcash.brain detector\n"
    "        python -m goatcash.brain owner status|stop|restart|limits\n"
    "        python -m goatcash.brain news [--check | --count ARCHIWUM]\n"
    "        python -m goatcash.brain week [--back N]\n"
    "        python -m goatcash.brain compare [--days N]\n"
    "        python -m goatcash.brain events ARCHIWUM [--days N]\n"
)


COMMANDS = {
    "study": study_from_args,
    "regime": regime_from_args,
    "crash": crash_from_args,
    "crash-live": crash_live_from_args,
    "critic": critic_from_args,
    "plans": plans_from_args,
    "live": live_from_args,
    "replay": replay_from_args,
    "engine": engine_from_args,
    "detector": detector_from_args,
    "owner": owner_from_args,
    "news": news_from_args,
    "week": week_from_args,
    "compare": compare_from_args,
    "events": events_from_args,
}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    run = COMMANDS.get(args[0]) if args else None
    if run is None:
        sys.stderr.write(USAGE)
        return 2
    return run(args[1:])


if __name__ == "__main__":
    raise SystemExit(main())
