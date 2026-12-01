"""Metryki Evaluatora (roadmapa E7, zakres w ścieżce pracy 4): per agent × reżim × horyzont.

Dla zbioru rozliczonych prognoz:

- Brier, log-loss: średnie metryk pojedynczych prognoz z `p_up` (sumy `math.fsum`);
- ECE (błąd kalibracji): 10 koszyków o równej szerokości wg p (koszyk b = liczba progów
  0,1; 0,2; …; 0,9, które p osiąga, czyli [0; 0,1), …, [0,9; 1]),
  ECE = Σ_b (n_b / N) · |ȳ_b − p̄_b|;
- pinball: średnia strat kwantylowych; pokrycie: odsetek wyników w q05–q95 i q25–q75.

**Prognozy nakładające się** (dowód co godzinę, horyzont 24 h): 24 kolejne prognozy pary
dzielą większość okna wyniku, więc nie są niezależne. Metryki główne liczymy na podzbiorze
bez nakładania: prognozy z `as_of` o 00:00 UTC (jedna na parę i dobę, okna rozłączne);
liczba prognoz N jest wtedy uczciwa (minimum do pokazania metryk: 30). Metryki ze
wszystkich prognoz godzinowych też są liczone, z adnotacją: średnie są nieobciążone, ale
efektywna liczba niezależnych prognoz jest ok. 24 razy mniejsza niż N.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass

from goatcash.ledger._impl.ledger import Settlement

ECE_EDGES: tuple[float, ...] = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
DAY_MS = 86_400_000
MIN_SETTLED = 30
EXPERIMENTAL_ECE = 0.05


def ece_bin(p: float) -> int:
    return sum(1 for edge in ECE_EDGES if p >= edge)


@dataclass(frozen=True, slots=True)
class CalibrationBin:
    index: int
    n: int
    mean_p: float
    freq_up: float


def ece(ps: Sequence[float], ys: Sequence[int]) -> tuple[float, tuple[CalibrationBin, ...]]:
    if not ps:
        return math.nan, ()
    groups: dict[int, list[int]] = {}
    for k, p in enumerate(ps):
        groups.setdefault(ece_bin(p), []).append(k)
    bins: list[CalibrationBin] = []
    terms: list[float] = []
    total = len(ps)
    for b in sorted(groups):
        idx = groups[b]
        mean_p = math.fsum(ps[k] for k in idx) / len(idx)
        freq = math.fsum(ys[k] for k in idx) / len(idx)
        bins.append(CalibrationBin(b, len(idx), mean_p, freq))
        terms.append(len(idx) / total * abs(freq - mean_p))
    return math.fsum(terms), tuple(bins)


@dataclass(frozen=True, slots=True)
class Metrics:
    n: int  # wszystkie rozliczone prognozy w grupie
    n_p: int  # z p_up
    brier: float | None
    log_loss: float | None
    ece: float | None
    n_q: int  # z kwantylami
    pinball: float | None
    coverage_90: float | None
    coverage_50: float | None
    up_rate: float | None
    bins: tuple[CalibrationBin, ...]

    @property
    def experimental(self) -> bool | None:
        """Agent z ECE > 0,05 jest eksperymentalny (G7p); None: agent bez `p_up`."""
        return None if self.ece is None else self.ece > EXPERIMENTAL_ECE

    @property
    def enough(self) -> bool:
        return self.n >= MIN_SETTLED


def _mean(values: Iterable[float]) -> float | None:
    items = list(values)
    return None if not items else math.fsum(items) / len(items)


def compute_metrics(settlements: Sequence[Settlement]) -> Metrics:
    with_p = [s for s in settlements if s.brier is not None]
    with_q = [s for s in settlements if s.pinball is not None]
    ps = [float(s.forecast.p_up) for s in with_p if s.forecast.p_up is not None]
    ys = [int(s.outcome_up) for s in with_p]
    e, bins = ece(ps, ys) if with_p else (math.nan, ())
    return Metrics(
        n=len(settlements),
        n_p=len(with_p),
        brier=_mean(s.brier for s in with_p if s.brier is not None),
        log_loss=_mean(s.log_loss for s in with_p if s.log_loss is not None),
        ece=None if not with_p else e,
        n_q=len(with_q),
        pinball=_mean(s.pinball for s in with_q if s.pinball is not None),
        coverage_90=_mean(float(bool(s.covered_90)) for s in with_q),
        coverage_50=_mean(float(bool(s.covered_50)) for s in with_q),
        up_rate=_mean(float(s.outcome_up) for s in settlements),
        bins=bins,
    )


def non_overlapping(settlements: Iterable[Settlement]) -> list[Settlement]:
    """Podzbiór bez nakładania: prognozy z `as_of` dokładnie o 00:00 UTC."""
    return [s for s in settlements if s.forecast.key.as_of_ms % DAY_MS == 0]


def group_metrics(
    settlements: Iterable[Settlement],
    key: Callable[[Settlement], Hashable],
) -> dict[Hashable, Metrics]:
    groups: dict[Hashable, list[Settlement]] = {}
    for s in settlements:
        groups.setdefault(key(s), []).append(s)
    return {k: compute_metrics(v) for k, v in groups.items()}


def by_agent_regime_horizon(s: Settlement) -> tuple[str, str, str]:
    return (s.forecast.key.agent, s.forecast.regime, s.forecast.key.horizon)


def by_agent_horizon(s: Settlement) -> tuple[str, str]:
    return (s.forecast.key.agent, s.forecast.key.horizon)
