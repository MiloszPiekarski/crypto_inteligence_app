"""Strojenie parametrów strategii (E11a-4, L6): raz w cyklu, zmiana każdego parametru najwyżej
±20% względem obecnej wartości, wynik powtarzalny (to samo ziarno i dane = ten sam wynik).

Odstępstwo od karty E11a (decyzja asystenta, zgoda ogólna właściciela 16.12.2026;
`docs/produkt/stan/06.md`): zamiast Optuny przeszukiwanie losowe z ziarnem w obszarze zaufania
±20% (siatka okolic i losowe próby). Przy kilku parametrach strategii DSL i limicie ±20%
różnica jakości jest pomijalna, a nowa zależność (Optuna z SQLAlchemy i alembic we własnej
wersji) nie jest potrzebna. Cel jest wstrzykiwany: docelowo Deflated Sharpe Ratio
z walk-forward (DSR należy do kroku M3 Mózgu AI); liczba prób strojenia jest zwracana, żeby
DSR mógł ją uwzględnić.

Parametry ryzyka (limity) nie są strojone: propozycja przechodzi przez `BoundaryGuard` z listą
dozwolonych kluczy = parametry z `specs`. Wartości bieżące muszą być dodatnie i w granicach
`ParamSpec` (inaczej ±20% nie miałoby sensu: obcięcie do granicy to większa zmiana).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from goatcash.learning._impl.guard import BoundaryGuard

MAX_STEP = 0.2  # ±20% na cykl (karta E11a, pkt 4)


@dataclass(frozen=True, slots=True)
class ParamSpec:
    low: float
    high: float
    integer: bool = False


@dataclass(frozen=True, slots=True)
class TuningResult:
    params: dict[str, float]
    score: float
    baseline_score: float
    trials: int  # liczba rozważonych zestawów, także powtórzonych (do DSR: liczba prób)
    changed: bool


def _bounded(current: float, spec: ParamSpec, factor: float) -> float:
    lo = max(spec.low, current * (1 - MAX_STEP))  # current > 0 (sprawdzone w `tune`)
    hi = min(spec.high, current * (1 + MAX_STEP))
    x = min(hi, max(lo, current * factor))
    if spec.integer:
        # zaokrąglenie do środka przedziału: nie wychodzi poza ±20% ani poza granice schematu
        x = float(min(math.floor(hi), max(math.ceil(lo), round(x))))
    return float(x)


def tune(  # noqa: PLR0913 (parametry cyklu jawnie)
    current: Mapping[str, float],
    specs: Mapping[str, ParamSpec],
    objective: Callable[[Mapping[str, float]], float],
    *,
    guard: BoundaryGuard,
    trials: int = 40,
    seed: int = 0,
    min_improvement: float = 0.0,
) -> TuningResult:
    """Jeden cykl strojenia. Zmiana tylko przy poprawie celu o więcej niż `min_improvement`."""
    guard.check(current, action="tuning", allowed=frozenset(specs))
    if set(current) != set(specs):
        raise ValueError("parametry i specyfikacje muszą mieć te same klucze")
    for name, value in current.items():
        spec = specs[name]
        if not (math.isfinite(value) and value > 0 and spec.low <= value <= spec.high):
            raise ValueError(f"{name}: wartość bieżąca poza granicami albo nie > 0 ({value})")
        if spec.integer and not float(value).is_integer():
            raise ValueError(f"{name}: wartość bieżąca musi być całkowita ({value})")
    rng = random.Random(seed)  # noqa: S311 (przeszukiwanie, nie kryptografia)
    base = {k: float(v) for k, v in current.items()}
    best, best_score = base, objective(base)
    baseline = best_score
    evaluated = 1
    names = sorted(base)
    candidates: list[dict[str, float]] = []
    for name in names:  # okolica: każdy parametr osobno o ±10% i ±20%
        for f in (0.8, 0.9, 1.1, 1.2):
            c = dict(base)
            c[name] = _bounded(base[name], specs[name], f)
            candidates.append(c)
    while len(candidates) < trials:
        candidates.append(
            {n: _bounded(base[n], specs[n], rng.uniform(1 - MAX_STEP, 1 + MAX_STEP)) for n in names}
        )
    seen: set[tuple[float, ...]] = {tuple(base[n] for n in names)}
    for c in candidates[:trials]:
        evaluated += 1
        key = tuple(c[n] for n in names)
        if key in seen:
            continue
        seen.add(key)
        score = objective(c)
        if math.isfinite(score) and score > best_score:
            best, best_score = c, score
    changed = best is not base and best_score - baseline > min_improvement
    final = best if changed else base
    return TuningResult(final, best_score if changed else baseline, baseline, evaluated, changed)
