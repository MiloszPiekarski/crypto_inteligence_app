"""`python -m goatcash.brain plans`: jeden cel czy wyjście na raty (BA-18), na tych samych
transakcjach.

Liczy różnicę „raty − jeden cel” w R dla każdej transakcji i sprawdza, czy jest dodatnia. Bierze
tylko transakcje rozliczone przed oknem dowodu badania, więc wybór planu go nie dotyka. Każda
strategia ma jedno porównanie na giełdę, zapisane w rejestrze. Wynik niczego nie włącza.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl
from scipy.special import stdtr  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from goatcash.backtest.api import Trial, TrialRegistry, code_hash, module_sources, run_trial
from goatcash.brain._impl.cli import (
    FROZEN_FROM_MS,
    PROOF_FROM,
    frame_hash,
    load_candles,
    load_funding,
    setup,
    trial_family,
)
from goatcash.brain._impl.labels import Candidate, Costs, label_episodes, label_r
from goatcash.brain._impl.scanners import FAMILIES, ScanParams, affordable, scan_all
from goatcash.brain._impl.study import DAY_MS, funding_rates, minute_bars

EXCHANGES = ("okx", "bybit")
HORIZONS = (1, 60)
LEVEL = 0.05 / (len(FAMILIES) * len(HORIZONS))  # wspólne 5% na wszystkie strategie
PERIOD_DAYS = (21, 42, 63)
MIN_TRADES = 300
MIN_PERIODS = 8  # najdłuższych okresów
MIN_DAYS = 10  # krótsza historia pary nie wchodzi, jak w badaniu

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]


@dataclass(frozen=True, slots=True)
class Pairs:
    """Transakcje z wynikiem obu planów, w kolejności decyzji."""

    decided: IntArray
    known: IntArray
    single: FloatArray
    scaled: FloatArray

    def before(self, until_ms: int) -> Pairs:
        ok = self.known <= until_ms
        return Pairs(self.decided[ok], self.known[ok], self.single[ok], self.scaled[ok])


@dataclass(frozen=True, slots=True)
class Compared:
    trades: int
    mean_single: float
    mean_scaled: float
    gain_r: float
    p_value: float
    level: float
    better: bool


def pairs_of(
    frame: pl.DataFrame,
    funding: pl.DataFrame | None,
    cands: Sequence[Candidate],
    params: ScanParams,
) -> Pairs:
    """Transakcje wybiera plan z jednym celem. Drugi plan wchodzi tak samo i kończy najpóźniej
    wtedy co pierwszy, więc transakcje dalej na siebie nie zachodzą."""
    bars, rates, costs = minute_bars(frame), funding_rates(funding), Costs()
    kept = label_episodes(
        bars, [c for c in cands if affordable(c, params)], costs, rates, entry_mode="limit"
    )
    other = [
        label_r(bars, c, costs, funding=rates, entry_mode="limit", exits="scaled") for c, _ in kept
    ]
    return Pairs(
        np.array([c.decided_ms for c, _ in kept], dtype=np.int64),
        np.array([lab.known_ms for _, lab in kept], dtype=np.int64),
        np.array([lab.r_net for _, lab in kept], dtype=np.float64),
        np.array([lab.r_net for lab in other], dtype=np.float64),
    )


def pool(parts: Sequence[Pairs]) -> Pairs:
    decided = np.concatenate([p.decided for p in parts])
    order = np.argsort(decided, kind="stable")
    return Pairs(
        decided[order],
        np.concatenate([p.known for p in parts])[order],
        np.concatenate([p.single for p in parts])[order],
        np.concatenate([p.scaled for p in parts])[order],
    )


def periods(decided: IntArray, days: int) -> IntArray:
    return (decided - decided[0]) // (days * DAY_MS)


def mean_p_value(decided: IntArray, gain: FloatArray) -> float:
    """Szansa na taką średnią różnicę, gdy naprawdę jest zero. Transakcje z tego samego okresu mają
    wspólny rynek, więc niepewność idzie z sum całych okresów, jak u krytyka (BA-15): najgorszy
    wynik z okresów po 21, 42 i 63 dni."""
    mean, worst = float(gain.mean()), 0.0
    for days in PERIOD_DAYS:
        _, at = np.unique(periods(decided, days), return_inverse=True)
        sums = np.bincount(at, weights=(gain - mean) / gain.size)
        n = sums.size
        sd = math.sqrt(float((sums**2).sum()) * n / (n - 1)) if n > 1 else 0.0
        worst = max(worst, float(stdtr(n - 1, -mean / sd)) if sd > 0 else 1.0)  # pyright: ignore[reportUnknownArgumentType]
    return worst


def compare(p: Pairs) -> Compared:
    gain = p.scaled - p.single
    p_value = mean_p_value(p.decided, gain)
    return Compared(
        trades=gain.size,
        mean_single=float(p.single.mean()),
        mean_scaled=float(p.scaled.mean()),
        gain_r=float(gain.mean()),
        p_value=p_value,
        level=LEVEL,
        better=p_value <= LEVEL,
    )


def too_small(p: Pairs) -> str | None:
    """Czy porównanie ma sens; widać to bez patrzenia na wyniki."""
    n = p.decided.size
    k = np.unique(periods(p.decided, max(PERIOD_DAYS))).size if n else 0
    if n >= MIN_TRADES and k >= MIN_PERIODS:
        return None
    return (
        f"za mało danych: {n} z {MIN_TRADES} transakcji, {k} z {MIN_PERIODS} okresów "
        f"po {max(PERIOD_DAYS)} dni; zostaje jeden cel"
    )


def family_of(strategy: str) -> str:
    """Rodzina prób w rejestrze; giełda jest nazwą próby."""
    return f"plan-{strategy}"


def result(registry: TrialRegistry, strategy: str, exchange: str) -> dict[str, Any] | None:
    """Zapisane porównanie. Próba przerwana błędem nie ma wyniku, więc można ją powtórzyć."""
    for e in registry.family(family_of(strategy)):
        if e["name"] == exchange and e["status"] == "ok":
            return dict(e["metrics"])
    return None


def scaled_wins(registry: TrialRegistry, strategy: str) -> bool:
    """Raty tylko wtedy, gdy są lepsze na obu giełdach."""
    found = [result(registry, strategy, x) for x in EXCHANGES]
    return all(m is not None and m["better"] is True for m in found)


def _describe(m: dict[str, Any]) -> str:
    return (
        f"transakcji {m['trades']}, jeden cel {m['mean_single']:+.3f} R, raty "
        f"{m['mean_scaled']:+.3f} R, różnica {m['gain_r']:+.4f} R, p = {m['p_value']:.2g} przy "
        f"progu {m['level']:.2g}: raty {'lepsze' if m['better'] else 'nie są lepsze'}"
    )


def review(  # noqa: PLR0913
    registry: TrialRegistry, strategy: str, exchange: str, pairs: Pairs, *, code: str, data: str
) -> list[str]:
    lines = [f"## {strategy}, {exchange}"]
    old = result(registry, strategy, exchange)
    if old is not None:
        return [*lines, f"- porównanie było już zrobione: {_describe(old)}"]
    small = too_small(pairs)
    if small is not None:
        return [*lines, f"- {small}"]
    trial = Trial(
        family=family_of(strategy),
        name=exchange,
        params={"level": LEVEL, "entry": "limit"},
        period=(int(pairs.decided[0]), int(pairs.known.max()) + 1),
        code_hash=code,
        data_hash=data,
    )
    _, got = run_trial(registry, trial, lambda: compare(pairs), asdict)
    lines.append(f"- {_describe(asdict(got))}")
    if scaled_wins(registry, strategy):
        lines.append("- raty lepsze na obu giełdach: strategia może dostać ten plan")
    return lines


def plans_from_args(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain plans")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--exchange", default="okx", choices=EXCHANGES)
    parser.add_argument("--bar-minutes", type=int, default=60, choices=HORIZONS)
    args = parser.parse_args(argv)
    params, entry = setup(args.bar_minutes, "limit")
    registry = TrialRegistry(args.registry)
    registry.verify()
    base = args.history_root / args.exchange / "perp"
    collected: dict[str, list[Pairs]] = {family: [] for family in FAMILIES}
    digest = hashlib.sha256(args.exchange.encode())
    first = FROZEN_FROM_MS
    for symbol in sorted(p.name for p in base.iterdir() if p.is_dir()):
        try:
            frame = load_candles(
                args.history_root, args.exchange, "perp", symbol, until_ms=FROZEN_FROM_MS
            )
        except FileNotFoundError as exc:
            sys.stdout.write(f"{symbol}: {exc}\n")
            continue
        if frame.height < MIN_DAYS * 1440:
            sys.stdout.write(f"{symbol}: za krótka historia\n")
            continue
        first = min(first, int(frame["ts_ms"][0]))
        digest.update(f"{symbol}:{frame_hash(frame)};".encode())
        funding = load_funding(args.history_root, args.exchange, symbol, FROZEN_FROM_MS)
        cands = scan_all(frame, perp=True, funding=funding, params=params)
        for family, parts in collected.items():
            mine = [c for c in cands if c.family == family]
            parts.append(pairs_of(frame, funding, mine, params))
    if first == FROZEN_FROM_MS:
        return 1
    until = first + int(PROOF_FROM * (FROZEN_FROM_MS - first))
    for family, parts in collected.items():
        strategy = trial_family(family, params, frozen=False, entry=entry)
        lines = review(
            registry,
            strategy,
            args.exchange,
            pool(parts).before(until),
            code=code_hash(module_sources(Path(__file__).parent)),
            data=digest.hexdigest(),
        )
        sys.stdout.write("\n".join([*lines, "", ""]))
        sys.stdout.flush()
    return 0
