"""Portfel strategii z kontekstowym bandytą (E11a-3, L5): Thompson sampling per reżim.

Nagroda = zwrot transakcji po kosztach (nie trafność: trafność bez wypłaty nic nie znaczy,
`docs/produkt/jakosc-wynikow.md`). Model nagrody ramienia w kontekście: rozkład normalny
z nieznaną średnią; prior średniej N(0, τ²). Wariancja szumu jest **wspólna dla ramion
w kontekście** (zmienność zwrotów pochodzi głównie z rynku w danym reżimie, nie ze strategii):
suma kwadratów odchyleń od średnich ramion z pseudoobserwacjami priora. Pomiar 21.12.2026
(200 symulacji po 500 rund, `docs/produkt/stan/06.md`): oszacowanie osobne dla ramienia dawało
częste „zakleszczenie” przy wąskim priorze albo zbyt długą eksplorację przy szerokim.

**Eksploracja tylko w paper tradingu** (karta E11a, pkt 3): `mode="paper"` losuje z rozkładu
a posteriori (Thompson); `mode="live"` bez losowania i bez eksploracji: tylko ramiona z co
najmniej `MIN_LIVE_N` wynikami w kontekście i dolną granicą przewagi > 0 (średnia a posteriori
− 1,645 odchylenia, jednostronnie 95%; zasada W1, ADR-0012), z nich największa średnia;
bez takiego ramienia `None` („brak sygnału”). Stan bandyty jest serializowalny (`state()`),
żeby wszedł do rejestru polityk.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

Mode = Literal["paper", "live"]
PRIOR_SD = 0.05  # τ: średni zwrot transakcji rzędu ±5% (prior słaby wobec danych)
PRIOR_VAR_WEIGHT = 2.0  # pseudoobserwacje priora wariancji
PRIOR_NOISE_SD = 0.05
MIN_LIVE_N = 10  # najmniej wyników ramienia w kontekście, żeby wybrać je na żywo
LIVE_Z = 1.645  # dolna granica jednostronna 95%


@dataclass(slots=True)
class _Arm:
    n: int = 0
    total: float = 0.0
    total_sq: float = 0.0

    def sum_sq_dev(self) -> float:
        return max(self.total_sq - self.total * self.total / self.n, 0.0) if self.n else 0.0

    def posterior(self, noise: float) -> tuple[float, float]:
        """(średnia, odchylenie) a posteriori średniej nagrody przy wariancji szumu `noise`."""
        precision = 1 / PRIOR_SD**2 + self.n / noise
        return (self.total / noise) / precision, math.sqrt(1 / precision)


@dataclass(slots=True)
class ContextualBandit:
    arms: Sequence[str]
    seed: int = 0
    _stats: dict[tuple[str, str], _Arm] = field(default_factory=dict[tuple[str, str], _Arm])
    _rng: random.Random = field(init=False)

    def __post_init__(self) -> None:
        if len(set(self.arms)) != len(self.arms) or not self.arms:
            raise ValueError("ramiona bandyty muszą być niepuste i unikalne")
        self._rng = random.Random(self.seed)  # noqa: S311 (losowanie Thompsona, nie kryptografia)

    def _arm(self, context: str, arm: str) -> _Arm:
        return self._stats.setdefault((context, arm), _Arm())

    def _noise(self, context: str) -> float:
        """Wspólna wariancja szumu ramion w kontekście (z pseudoobserwacjami priora)."""
        arms = [self._arm(context, a) for a in self.arms]
        n = sum(a.n for a in arms)
        groups = sum(1 for a in arms if a.n)
        ss = math.fsum(a.sum_sq_dev() for a in arms)
        return (PRIOR_VAR_WEIGHT * PRIOR_NOISE_SD**2 + ss) / (PRIOR_VAR_WEIGHT + max(n - groups, 0))

    def choose(self, context: str, mode: Mode) -> str | None:
        """Ramię do grania; w trybie `live` może być `None` (brak ramienia z przewagą)."""
        best: str | None = None
        best_score = -math.inf
        noise = self._noise(context)
        for arm in self.arms:
            stats = self._arm(context, arm)
            mean, sd = stats.posterior(noise)
            if mode == "paper":
                score = self._rng.gauss(mean, sd)
            elif stats.n >= MIN_LIVE_N and mean - LIVE_Z * sd > 0:
                score = mean
            else:
                continue
            if score > best_score:
                best, best_score = arm, score
        return best

    def explore(self, context: str) -> str:
        """Wybór w paper tradingu (zawsze jakieś ramię)."""
        arm = self.choose(context, "paper")
        if arm is None:  # pragma: no cover (paper zawsze wybiera)
            raise RuntimeError("bandyta paper bez wyboru")
        return arm

    def update(self, context: str, arm: str, reward: float) -> None:
        if arm not in self.arms:
            raise ValueError(f"nieznane ramię {arm}")
        if not math.isfinite(reward):
            raise ValueError("nagroda musi być skończona")
        a = self._arm(context, arm)
        a.n += 1
        a.total += reward
        a.total_sq += reward * reward

    def state(self) -> dict[str, dict[str, tuple[int, float, float]]]:
        """Stan do rejestru polityk: kontekst → ramię → (n, suma, suma kwadratów)."""
        out: dict[str, dict[str, tuple[int, float, float]]] = {}
        for (ctx, arm), a in sorted(self._stats.items()):
            out.setdefault(ctx, {})[arm] = (a.n, a.total, a.total_sq)
        return out

    def choices_by_context(self) -> dict[str, str | None]:
        """Wybór na żywo w każdym kontekście (panel E11a-7); `None` = brak sygnału."""
        contexts = sorted({ctx for ctx, _ in self._stats})
        return {ctx: self.choose(ctx, "live") for ctx in contexts}
