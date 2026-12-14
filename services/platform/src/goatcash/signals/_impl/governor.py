"""Strażnik przewagi: status typu sygnału (ADR-0011, pkt 4; decyzja S8, zmieniona po audycie
13.12.2026, decyzja S20).

Pewność pokazywana przy sygnale musi odpowiadać trafności: typ jest dopuszczony tylko wtedy,
gdy sygnały z pewnością ≥ 0,60 naprawdę trafiają co najmniej tak często, jak próg właściciela
(60%), i nie rzadziej niż obiecuje średnia pewność (z tolerancją `CALIBRATION_TOL`).

- `wyłączony`: wynik walk-forward przy progu nie spełnia warunków: średni wynik po kosztach
  > 0, trafność ≥ `CONFIRM_HIT` (0,60), trafność ≥ średnia pewność − `CALIBRATION_TOL`, zysk
  w ≥ 60% miesięcy i co najmniej 6 miesięcy z sygnałami, co najmniej `WINDOW` sygnałów; albo
  na żywo na ostatnich `WINDOW` rozliczonych: średni wynik ≤ 0, trafność < `DISABLE_HIT`
  (0,55) albo trafność < średnia pewność tych sygnałów − `CALIBRATION_TOL`;
- `potwierdzony`: co najmniej `WINDOW` rozliczonych na żywo i na całości te same warunki co
  walk-forward (wynik > 0, trafność ≥ 0,60 i nie poniżej średniej pewności − tolerancja);
- `testowy`: pozostałe (walk-forward spełnia warunki, na żywo za mało sygnałów).

Trafność = odsetek sygnałów zamkniętych na celu (koniec czasu i stop = nietrafione).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

WINDOW = 30
CONFIRM_HIT = 0.60  # próg właściciela: trafność, nie tylko pewność modelu
DISABLE_HIT = 0.55
CALIBRATION_TOL = 0.05
MIN_MONTHS = 6
MIN_MONTHS_POSITIVE = (3, 5)  # 60% jako ułamek: porównanie na liczbach całkowitych


class Status(StrEnum):
    TEST = "testowy"
    CONFIRMED = "potwierdzony"
    DISABLED = "wyłączony"


@dataclass(frozen=True, slots=True)
class Settled:
    """Rozliczony sygnał: trafiony cel, wynik netto (zwrot log po kosztach) i pewność z chwili
    decyzji (kontrola kalibracji na żywo)."""

    hit: bool
    net: float
    confidence: float = CONFIRM_HIT


@dataclass(frozen=True, slots=True)
class Backtest:
    """Wynik walk-forward typu sygnału przy progu pewności (poza próbą)."""

    n: int
    hit_rate: float
    mean_net: float
    months: int  # miesiące z co najmniej jednym sygnałem
    months_positive: int  # miesiące z dodatnią sumą wyników
    mean_p: float = 1.0  # średnia pewność sygnałów; brak = najostrzejsza kontrola


def _passes(hit_rate: float, mean_net: float, mean_p: float) -> bool:
    return mean_net > 0 and hit_rate >= CONFIRM_HIT and hit_rate >= mean_p - CALIBRATION_TOL


def status(walk_forward: Backtest, live: Sequence[Settled]) -> Status:
    """`live` w kolejności rozliczenia (najstarszy pierwszy)."""
    wf = walk_forward
    num, den = MIN_MONTHS_POSITIVE
    stable = wf.months >= MIN_MONTHS and wf.months_positive * den >= num * wf.months
    if wf.n < WINDOW or not stable or not _passes(wf.hit_rate, wf.mean_net, wf.mean_p):
        return Status.DISABLED
    if len(live) < WINDOW:
        return Status.TEST
    last = live[-WINDOW:]
    last_hit = sum(s.hit for s in last) / WINDOW
    last_mean = sum(s.net for s in last) / WINDOW
    last_p = sum(s.confidence for s in last) / WINDOW
    if last_mean <= 0 or last_hit < DISABLE_HIT or last_hit < last_p - CALIBRATION_TOL:
        return Status.DISABLED
    hit = sum(s.hit for s in live) / len(live)
    mean = sum(s.net for s in live) / len(live)
    p = sum(s.confidence for s in live) / len(live)
    return Status.CONFIRMED if _passes(hit, mean, p) else Status.TEST
