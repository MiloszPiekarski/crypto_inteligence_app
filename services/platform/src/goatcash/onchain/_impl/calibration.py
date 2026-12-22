"""Jakość i kalibracja oceny na historycznych etykietach (tabela „Testy” E18, „Jakość oceny”).

Etykieta: „spadek ceny > 80% w 24 h od premiery”. Kryterium G18: ocena rozdziela przypadki lepiej
niż sama reguła twórcy (seryjny twórca = 1, inaczej 0) i po kalibracji ECE ≤ 0,1.

Uczciwy pomiar (`docs/produkt/jakosc-wynikow.md`): tokeny jednego twórcy nie są niezależne,
więc liczba niezależnych przypadków = liczba różnych twórców, a przedział różnicy AUC liczymy
bootstrapem blokowym po twórcach. Reguła naiwna jest zawsze obok. Skalibrowana liczba to
częstość etykiety w grupie podobnych ocen, a nie „pewność” (W1, ADR-0012).

Kalibracja: regresja logistyczna jednej zmiennej (Platt) dopasowana na części `fit`
(wcześniejsze premiery), ECE liczone na części `test` (późniejsze), bez zaglądania w przyszłość.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass

_EXP_FLOOR = -700.0
_NEWTON_TOL = 1e-10


@dataclass(frozen=True, slots=True)
class Case:
    mint: str
    creator: str
    created_ms: int
    score: float  # 0–100
    creator_rule: int  # 1 = seryjny twórca
    label: int  # 1 = spadek > 80% w 24 h


def auc(scores: list[float], labels: list[int]) -> float:
    """AUC jako statystyka Manna–Whitneya (remisy liczone po połowie)."""
    pairs = sorted(zip(scores, labels, strict=True))
    pos = sum(labels)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        raise ValueError("AUC wymaga obu klas")
    rank_sum = 0.0
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2
        rank_sum += avg_rank * sum(lbl for _, lbl in pairs[i:j])
        i = j
    return (rank_sum - pos * (pos + 1) / 2) / (pos * neg)


def ece(probs: list[float], labels: list[int], bins: int = 10) -> float:
    """Expected Calibration Error na równych przedziałach [0, 1]."""
    total = len(probs)
    acc: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for p, y in zip(probs, labels, strict=True):
        acc[min(bins - 1, int(p * bins))].append((p, y))
    err = 0.0
    for items in acc.values():
        conf = sum(p for p, _ in items) / len(items)
        freq = sum(y for _, y in items) / len(items)
        err += len(items) / total * abs(conf - freq)
    return err


@dataclass(frozen=True, slots=True)
class Platt:
    a: float
    b: float

    def __call__(self, score: float) -> float:
        z = self.a * (score / 100.0) + self.b
        return 1.0 / (1.0 + math.exp(-z)) if z > _EXP_FLOOR else 0.0


def fit_platt(scores: list[float], labels: list[int], iters: int = 100) -> Platt:
    """Newton–Raphson dla logit(p) = a·s + b, s = ocena/100 (z lekką regularyzacją)."""
    a, b = 0.0, 0.0
    xs = [s / 100.0 for s in scores]
    lam = 1e-6
    for _ in range(iters):
        ga = gb = haa = hab = hbb = 0.0
        for x, y in zip(xs, labels, strict=True):
            p = 1.0 / (1.0 + math.exp(-(a * x + b)))
            w = p * (1 - p)
            ga += (p - y) * x
            gb += p - y
            haa += w * x * x
            hab += w * x
            hbb += w
        ga += lam * a
        haa += lam
        hbb += lam
        det = haa * hbb - hab * hab
        if det <= 0:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a, b = a - da, b - db
        if abs(da) < _NEWTON_TOL and abs(db) < _NEWTON_TOL:
            break
    return Platt(a, b)


@dataclass(frozen=True, slots=True)
class QualityReport:
    cases: int
    independent_cases: int
    base_rate: float
    auc_score: float
    auc_creator_rule: float
    auc_diff_ci90: tuple[float, float]
    ece_test: float
    test_cases: int
    platt: Platt
    passes: bool
    reasons: tuple[str, ...]


def quality_report(  # noqa: PLR0913 (parametry raportu, wszystkie po gwiazdce)
    cases: list[Case],
    *,
    test_share: float = 0.3,
    bootstrap: int = 1000,
    seed: int = 18,
    max_ece: float = 0.1,
    min_cases: int = 500,
) -> QualityReport:
    """Raport jakości: AUC oceny i reguły twórcy, przedział różnicy, ECE po kalibracji."""
    ordered = sorted(cases, key=lambda c: (c.created_ms, c.mint))
    n = len(ordered)
    labels = [c.label for c in ordered]
    auc_s = auc([c.score for c in ordered], labels)
    auc_r = auc([float(c.creator_rule) for c in ordered], labels)

    by_creator: dict[str, list[Case]] = defaultdict(list)
    for c in ordered:
        by_creator[c.creator].append(c)
    creators = sorted(by_creator)
    rng = random.Random(seed)  # noqa: S311 (bootstrap, nie kryptografia)
    diffs: list[float] = []
    for _ in range(bootstrap):
        sample = [x for _ in creators for x in by_creator[rng.choice(creators)]]
        ys = [c.label for c in sample]
        if 0 < sum(ys) < len(ys):
            diffs.append(
                auc([c.score for c in sample], ys)
                - auc([float(c.creator_rule) for c in sample], ys)
            )
    diffs.sort()
    lo = diffs[int(0.05 * (len(diffs) - 1))] if diffs else float("nan")
    hi = diffs[int(0.95 * (len(diffs) - 1))] if diffs else float("nan")

    cut = int(n * (1 - test_share))
    fit, test = ordered[:cut], ordered[cut:]
    platt = fit_platt([c.score for c in fit], [c.label for c in fit])
    ece_t = ece([platt(c.score) for c in test], [c.label for c in test])

    reasons: list[str] = []
    if n < min_cases:
        reasons.append(f"za mało przypadków: {n} < {min_cases}")
    if not lo > 0:
        reasons.append(
            f"ocena nie rozdziela lepiej niż reguła twórcy (dolna granica 90%: {lo:.3f})"
        )
    if not ece_t <= max_ece:
        reasons.append(f"ECE {ece_t:.3f} > {max_ece}")
    return QualityReport(
        cases=n,
        independent_cases=len(creators),
        base_rate=sum(labels) / n,
        auc_score=auc_s,
        auc_creator_rule=auc_r,
        auc_diff_ci90=(lo, hi),
        ece_test=ece_t,
        test_cases=len(test),
        platt=platt,
        passes=not reasons,
        reasons=tuple(reasons),
    )
