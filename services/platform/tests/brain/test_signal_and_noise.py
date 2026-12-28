"""Zasada 8 (decyzja M19): sygnał i szum. Wyniki transakcji z wyścigu barier (cel 2 R, stop
1 R, limit czasu, koszt 0,05 R) na ścieżkach GARCH(1,1) z rozkładem t (nie iid). Szum:
0 przebiegów z kartą A/B na 300 (4 podzbiory na przebieg, korekta Holma, rodzinne α = 0,005,
decyzja M53). Wbudowana przewaga EV +0,3 R przy n = 500: wykryta (dolna granica > 0)
w ≥ 80% przebiegów.

Część „prawdziwe zwroty z blokowo przetasowanymi etykietami” biegnie w laboratorium na
historii (M3 c), bo potrzebuje danych z serwera."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest

from goatcash.brain._impl.classes import classify
from goatcash.brain.api import Assessment, families_evidence

FloatArray = npt.NDArray[np.float64]
COST_R = 0.05


def garch_t_race(rng: np.random.Generator, n: int, steps: int = 120) -> FloatArray:
    """Wyniki w R n transakcji: zwroty GARCH(1,1) z t(5), stop 1 R = 3 σ, cel 2 R; wyjście
    po cenie przekroczenia bariery (martyngał: średnia 0 przed kosztami)."""
    omega, a, b = 1e-6, 0.08, 0.9
    var = np.full(n, omega / (1 - a - b))
    pos = np.zeros(n)
    risk = 3 * np.sqrt(omega / (1 - a - b))
    out = np.full(n, np.nan)
    open_ = np.ones(n, dtype=bool)
    for _ in range(steps):
        z = rng.standard_t(5, size=n) / np.sqrt(5 / 3)
        r = np.sqrt(var) * z
        var = omega + a * r * r + b * var
        pos = np.where(open_, pos + r, pos)
        hit_stop = open_ & (pos <= -risk)
        hit_target = open_ & (pos >= 2 * risk)
        # wyjście po rzeczywistej cenie przekroczenia (luka przez stop jak w silniku M2);
        # zapis równo −1 R i +2 R zawyżał szum o ok. 0,07 R (przeskok przy stopie)
        out[hit_stop] = pos[hit_stop] / risk
        out[hit_target & ~hit_stop] = pos[hit_target & ~hit_stop] / risk
        open_ &= ~(hit_stop | hit_target)
    out[open_] = pos[open_] / risk
    return out - COST_R


def edge_trades(rng: np.random.Generator, n: int) -> FloatArray:
    """EV +0,3 R po kosztach: wygrana 2 R z p, strata 1 R; p·2 − (1 − p) − koszt = 0,3."""
    p = (1.3 + COST_R) / 3
    wins = rng.uniform(0, 1, n) < p
    return np.where(wins, 2.0, -1.0) - COST_R


def card(lower: float) -> str:
    # pozostałe warunki spełnione (najgorszy przypadek dla fałszywych alarmów)
    return classify(Assessment(lower, 20, True, 500, True)).klass


def test_noise_never_gives_a_or_b_card() -> None:
    rng = np.random.default_rng(2026)
    cards = 0
    for run in range(300):
        series = [garch_t_race(rng, 500).tolist() for _ in range(4)]
        ev = families_evidence(series, reps=1_000, seed=run * 10)
        cards += sum(card(e.lower_r) != "Obserwacja" for e in ev)
    assert cards == 0


def test_built_in_edge_detected_in_at_least_80_percent() -> None:
    rng = np.random.default_rng(7)
    detected = 0
    runs = 200
    for run in range(runs):
        series = [edge_trades(rng, 500).tolist()] + [
            garch_t_race(rng, 500).tolist() for _ in range(3)
        ]
        ev = families_evidence(series, reps=1_000, seed=run * 10)
        detected += card(ev[0].lower_r) != "Obserwacja"
        assert all(card(e.lower_r) == "Obserwacja" for e in ev[1:])
    assert detected / runs >= 0.8


def test_noise_series_has_no_edge_on_average() -> None:
    rng = np.random.default_rng(1)
    r = garch_t_race(rng, 50_000)
    assert float(r.mean()) == pytest.approx(-COST_R, abs=0.03)


def test_skewed_small_sample_noise_stays_near_nominal_rate() -> None:
    """Recenzja G20c (P4): cel 0,3 R i strata 1 R (silna ujemna skośność), EV = 0, n = 200:
    odsetek fałszywych dodatnich granic ≤ 2% na 300 przebiegach (zmierzone łącznie ok. 0,85%
    na 1300 przebiegach przy nominalnych 0,5%; przybliżenie normalne bez poprawek dawało
    1,3–4,2%, recenzja G20c). Zasadę 8 (0/300 kart) daje razem z Holmem po podzbiorach."""
    rng = np.random.default_rng(31)
    p = 1 / 1.3
    false = 0
    for run in range(300):
        x = np.where(rng.uniform(0, 1, 200) < p, 0.3, -1.0)
        ev = families_evidence([x.tolist()], reps=1_000, seed=run, block=5.0)
        false += ev[0].lower_r > 0
    assert false <= 6
