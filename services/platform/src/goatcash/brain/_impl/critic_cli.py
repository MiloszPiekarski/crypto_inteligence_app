"""`python -m goatcash.brain critic`: krytyk na historii sprzed zamrożonego okresu (BA5).

Dla każdej rodziny setupów szuka przyczyny najgorszych strat w transakcjach sprzed 1.07.2024
i sprawdza jedną zmianę reguły na późniejszych. Próby zostają w rejestrze, więc następny przebieg
zaczyna od miejsca, w którym skończył poprzedni, i nie dostaje nowych pięciu prób, także na danych
innej giełdy. Wynik niczego nie włącza.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from goatcash.backtest.api import TrialRegistry, code_hash, module_sources
from goatcash.brain._impl.cli import family_minutes, setup, study_pair, trial_family
from goatcash.brain._impl.critic import (
    MAX_TRIES,
    NotEnoughDataError,
    Split,
    attempt,
    current_version,
    only_repeats,
    past_tries,
    propose,
)
from goatcash.brain._impl.scanners import FAMILIES
from goatcash.brain._impl.study import FamilyEpisodes, pool_episodes

SPLIT_MS = int(datetime(2024, 7, 1, tzinfo=UTC).timestamp() * 1000)


def review(  # noqa: PLR0913
    registry: TrialRegistry,
    strategy: str,
    ep: FamilyEpisodes,
    split: Split,
    *,
    code: str,
    data: str,
) -> list[str]:
    """Kolejne próby jednej strategii, aż zabraknie przyczyn, danych albo prób."""
    lines = [f"## {strategy}: {len(ep.y)} transakcji"]
    while len(past_tries(registry, strategy)) < MAX_TRIES:
        try:
            found = propose(registry, strategy, ep, split)
            if found is None:
                lines.append(
                    "- koniec: pozostałe przyczyny to te same transakcje co w sprawdzonych regułach"
                    if only_repeats(registry, strategy, ep, split)
                    else "- brak przyczyny: straty rozkładają się jak przypadek"
                )
                break
            new, cause = found
            lines.append(f"- przyczyna: {cause.describe()}")
            got = attempt(registry, new, ep, split, code_hash=code, data_hash=data)
        except NotEnoughDataError as exc:
            lines.append(f"- {exc}")
            break
        lines.append(
            f"- próba {got.tries} z {MAX_TRIES} na nowych danych: "
            f"{got.mean_before:+.3f} R → {got.mean_after:+.3f} R, transakcji {got.trades_before} "
            f"→ {got.trades_after}, p = {got.p_value:.2g} przy progu {got.level:.2g}: "
            f"{'przyjęta' if got.accepted else 'odrzucona'}"
        )
    else:
        lines.append(f"- wykorzystane {MAX_TRIES} z {MAX_TRIES} prób")
    rules = [r.describe() for r in current_version(registry, strategy).rules]
    lines.append(f"- przyjęte reguły: {'; '.join(rules) or 'brak'}")
    return lines


def critic_from_args(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain critic")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--exchange", default="okx", choices=("okx", "bybit"))
    parser.add_argument("--symbols", nargs="+")
    parser.add_argument("--families", nargs="+", default=list(FAMILIES), choices=FAMILIES)
    parser.add_argument("--bar-minutes", type=int, default=60, choices=(1, 60))
    args = parser.parse_args(argv)
    params, entry = setup(args.bar_minutes, "limit")  # plan z kart (M61)
    registry = TrialRegistry(args.registry)
    registry.verify()
    base = args.history_root / args.exchange / "perp"
    symbols = args.symbols or sorted(p.name for p in base.iterdir() if p.is_dir())
    code = code_hash(module_sources(Path(__file__).parent))
    collected: dict[str, list[FamilyEpisodes]] = {family: [] for family in args.families}
    digest = hashlib.sha256(args.exchange.encode())
    for symbol in symbols:
        try:
            pair = study_pair(
                args.history_root,
                args.exchange,
                "perp",
                symbol,
                args.families,
                registry,
                code,
                collect=collected,
                params=params,
                entry=entry,
            )
        except FileNotFoundError as exc:
            pair = {"error": str(exc)}
        if "error" in pair:
            sys.stdout.write(f"{symbol}: {pair['error']}\n")
        else:
            digest.update(f"{symbol}:{pair['data_hash']};".encode())
    if not any(collected.values()):
        return 1
    for family, parts in collected.items():
        if not parts:
            continue
        lines = review(
            registry,
            trial_family(family, params, frozen=False, entry=entry),
            pool_episodes(parts),
            Split(SPLIT_MS, family_minutes(family, params) * 60_000),
            code=code,
            data=digest.hexdigest(),
        )
        sys.stdout.write("\n".join([*lines, "", ""]))
        sys.stdout.flush()
    return 0
