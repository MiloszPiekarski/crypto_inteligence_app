"""Strażnik przewagi: status typu sygnału (ADR-0011, pkt 4; decyzja S8).

- `wyłączony`: wynik walk-forward przy progu nie spełnia progów potwierdzenia (średni wynik
  po kosztach > 0 i trafność ≥ 55%) albo nie jest stabilny w czasie (dodatni w mniej niż
  60% miesięcy albo mniej niż 6 miesięcy z sygnałami; uzupełnienie po S0, raport sygnałów,
  sekcja 5) albo na żywo na ostatnich `WINDOW` rozliczonych sygnałach średni wynik ≤ 0
  albo trafność < 50%;
- `potwierdzony`: co najmniej `WINDOW` rozliczonych sygnałów na żywo, na całości średni
  wynik > 0 i trafność ≥ 55% (a ostatnie `WINDOW` nie wyłączają);
- `testowy`: pozostałe (walk-forward spełnia progi, na żywo za mało sygnałów).

Trafność = odsetek sygnałów zamkniętych na celu (koniec czasu i stop = nietrafione).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

WINDOW = 30
CONFIRM_HIT = 0.55
DISABLE_HIT = 0.50
MIN_MONTHS = 6
MIN_MONTHS_POSITIVE = (3, 5)  # 60% jako ułamek: porównanie na liczbach całkowitych


class Status(StrEnum):
    TEST = "testowy"
    CONFIRMED = "potwierdzony"
    DISABLED = "wyłączony"


@dataclass(frozen=True, slots=True)
class Settled:
    """Rozliczony sygnał: trafiony cel i wynik netto (zwrot log po kosztach)."""

    hit: bool
    net: float


@dataclass(frozen=True, slots=True)
class Backtest:
    """Wynik walk-forward typu sygnału przy progu pewności (poza próbą)."""

    n: int
    hit_rate: float
    mean_net: float
    months: int  # miesiące z co najmniej jednym sygnałem
    months_positive: int  # miesiące z dodatnią sumą wyników


def _passes(hit_rate: float, mean_net: float) -> bool:
    return mean_net > 0 and hit_rate >= CONFIRM_HIT


def status(walk_forward: Backtest, live: Sequence[Settled]) -> Status:
    """`live` w kolejności rozliczenia (najstarszy pierwszy)."""
    wf = walk_forward
    num, den = MIN_MONTHS_POSITIVE
    stable = wf.months >= MIN_MONTHS and wf.months_positive * den >= num * wf.months
    if wf.n < WINDOW or not stable or not _passes(wf.hit_rate, wf.mean_net):
        return Status.DISABLED
    if len(live) < WINDOW:
        return Status.TEST
    last = live[-WINDOW:]
    last_hit = sum(s.hit for s in last) / WINDOW
    last_mean = sum(s.net for s in last) / WINDOW
    if last_mean <= 0 or last_hit < DISABLE_HIT:
        return Status.DISABLED
    hit = sum(s.hit for s in live) / len(live)
    mean = sum(s.net for s in live) / len(live)
    return Status.CONFIRMED if _passes(hit, mean) else Status.TEST
