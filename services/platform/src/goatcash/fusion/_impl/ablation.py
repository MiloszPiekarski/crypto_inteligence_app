"""Ablacje i udział Shapleya agentów w ocenie łącznej (roadmapa E9, punkt 9; E9-4).

Wartość koalicji S (podzbiór agentów z `p_up`, bez punktów odniesienia) to Brier oceny łącznej
z walk-forward fuzji (`run_on_rows`) uruchomionej tylko z agentami S: z wierszy usuwamy
prognozy (`p_up` i kwantyle) agentów spoza S. Ocena łączna to dokładnie to, co pokazałby
produkt: fuzja, gdy reguła awaryjna jej nie odrzuciła (`method` = `fusion`), inaczej najlepszy
agent wybierany walk-forward (P3; bez kandydatów: `baseline_freq`). Wszystkie koalicje są
oceniane na tych samych wierszach (część wspólna), więc różnice Briera są porównywalne.

- **Ablacja:** ΔBrier(i) = Brier(N \\ {i}) − Brier(N): o ile ocena łączna pogarsza się bez
  agenta i (dodatnia = agent pomaga).
- **Udział Shapleya:** φ_i = Σ_{S ⊆ N \\ {i}} |S|! (n − |S| − 1)! / n! · (v(S) − v(S + {i})),
  v = Brier. Dla n ≤ `EXACT_MAX` liczony dokładnie po wszystkich 2^n koalicjach, wyżej metodą
  Monte Carlo po `permutations` losowych permutacjach (stałe ziarno). Własność efektywności:
  Σ φ_i = v(∅) − v(N) (test).

Każda koalicja to pełny walk-forward bez zaglądania w przyszłość (te same warstwy ochrony co
G9p), więc udział agenta jest mierzony poza próbą.
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from goatcash.fusion._impl.risk import RiskRules
from goatcash.fusion._impl.walkforward import (
    FusionConfig,
    FusionResult,
    Row,
    candidates_of,
    run_on_rows,
)

# Dokładnie do 6 agentów (64 przebiegi walk-forward); więcej: Monte Carlo (raport na danych
# staging ma ok. 8 kandydatów, a jeden przebieg trwa sekundy)
EXACT_MAX = 6
PERMUTATIONS = 20
SEED = 20261221

Key = tuple[str, int]


@dataclass(frozen=True, slots=True)
class Ablation:
    agents: tuple[str, ...]
    n_rows: int  # wspólne wiersze ocenione we wszystkich koalicjach
    brier_all: float  # v(N)
    brier_none: float  # v(∅): bez agentów (najlepszy = baseline_freq)
    without: Mapping[str, float]  # v(N \ {i})
    delta: Mapping[str, float]  # v(N \ {i}) − v(N)
    shapley: Mapping[str, float]  # φ_i (redukcja Briera)
    method: str  # "exact" albo "monte_carlo"


def restrict(rows: Sequence[Row], keep: frozenset[str], agents: Sequence[str]) -> list[Row]:
    """Wiersze bez prognoz agentów z `agents` spoza `keep` (punkty odniesienia zostają)."""
    drop = set(agents) - keep
    return [
        replace(
            r,
            p={a: v for a, v in r.p.items() if a not in drop},
            q={a: v for a, v in r.q.items() if a not in drop},
        )
        for r in rows
    ]


def final_predictions(result: FusionResult) -> dict[Key, tuple[float, int]]:
    """Ocena łączna walk-forward na wierszu (p, y): fuzja albo najlepszy agent (reguła awaryjna)."""
    out: dict[Key, tuple[float, int]] = {}
    for s in result.scored:
        p = s.fused if result.method == "fusion" else s.best_p
        if p is not None:
            out[(s.row.asset, s.row.day)] = (p, s.row.y)
    return out


def _brier(preds: Mapping[Key, tuple[float, int]], keys: Sequence[Key]) -> float:
    return math.fsum((preds[k][0] - preds[k][1]) ** 2 for k in keys) / len(keys)


def ablate(  # noqa: PLR0913 (przebieg walk-forward i liczba permutacji jawnie)
    rows: Sequence[Row],
    *,
    until_ms: int,
    rules: RiskRules,
    config: FusionConfig | None = None,
    permutations: int = PERMUTATIONS,
    log: Callable[[str], None] | None = None,
) -> Ablation:
    agents = candidates_of(rows)
    n = len(agents)
    cache: dict[frozenset[str], dict[Key, tuple[float, int]]] = {}
    # progi ryzyka z pełnego zestawu agentów (koalicja bez agentów nie ma niezgody)
    thresholds = run_on_rows(rows, until_ms=until_ms, rules=rules, config=config).thresholds

    def preds(coalition: frozenset[str]) -> dict[Key, tuple[float, int]]:
        if coalition not in cache:
            res = run_on_rows(
                restrict(rows, coalition, agents),
                until_ms=until_ms,
                rules=rules,
                config=config,
                thresholds=thresholds,
            )
            cache[coalition] = final_predictions(res)
            if log:
                log(f"ablacja: koalicja {sorted(coalition)}, metoda {res.method}")
        return cache[coalition]

    full = frozenset(agents)
    exact = n <= EXACT_MAX
    orders: list[list[str]] = []
    if exact:
        coalitions = [frozenset(c) for k in range(n + 1) for c in itertools.combinations(agents, k)]
    else:
        rng = random.Random(SEED)  # noqa: S311 (próbkowanie permutacji, nie kryptografia)
        orders = [rng.sample(list(agents), n) for _ in range(permutations)]
        coalitions = list(
            {frozenset(o[:k]) for o in orders for k in range(n + 1)} | {full - {a} for a in agents}
        )
    for c in coalitions:
        preds(c)
    common: set[Key] = set(cache[coalitions[0]])
    for c in coalitions[1:]:
        common &= set(cache[c])
    keys: list[Key] = sorted(common)
    if not keys:
        raise ValueError("ablacja: brak wierszy ocenionych we wszystkich koalicjach")
    v = {c: _brier(cache[c], keys) for c in coalitions}
    shapley: dict[str, float] = {}
    if exact:
        for a in agents:
            others = [x for x in agents if x != a]
            total = 0.0
            for k in range(n):
                weight = math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)
                for c in itertools.combinations(others, k):
                    s = frozenset(c)
                    total += weight * (v[s] - v[s | {a}])
            shapley[a] = total
    else:
        sums = dict.fromkeys(agents, 0.0)
        for o in orders:
            s: frozenset[str] = frozenset()
            for a in o:
                sums[a] += v[s] - v[s | {a}]
                s = s | {a}
        shapley = {a: sums[a] / len(orders) for a in agents}
    without = {a: v[full - {a}] for a in agents}
    return Ablation(
        agents=agents,
        n_rows=len(keys),
        brier_all=v[full],
        brier_none=v[frozenset()],
        without=without,
        delta={a: without[a] - v[full] for a in agents},
        shapley=shapley,
        method="exact" if exact else "monte_carlo",
    )


def markdown(ab: Ablation) -> str:
    lines = [
        "## Ablacje i udział Shapleya (E9-4)",
        "",
        f"Wspólne wiersze: {ab.n_rows}; Brier oceny łącznej ze wszystkimi agentami"
        f" {ab.brier_all:.5f}, bez agentów (częstość wzrostów) {ab.brier_none:.5f};"
        f" Shapley: {'dokładnie' if ab.method == 'exact' else 'Monte Carlo'}.",
        "",
        "| Agent | Brier bez agenta | Pogorszenie bez agenta | Udział Shapleya |",
        "| ----- | ---------------- | ---------------------- | --------------- |",
    ]
    for a in ab.agents:
        lines.append(f"| {a} | {ab.without[a]:.5f} | {ab.delta[a]:+.5f} | {ab.shapley[a]:+.5f} |")
    lines += [
        "",
        "Dodatni udział = agent obniża Brier oceny łącznej (pomaga); zero albo ujemny = nie"
        " pomaga poza próbą. Suma udziałów = Brier bez agentów − Brier ze wszystkimi.",
    ]
    return "\n".join(lines)
