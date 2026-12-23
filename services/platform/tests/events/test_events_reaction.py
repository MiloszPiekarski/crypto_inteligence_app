"""Model fazy reakcji (E10a-6): Brier i ECE liczone ręcznie, walk-forward bez wycieku,
przewaga nad punktem odniesienia na danych z prawdziwą zależnością od wielkości szoku
i brak przewagi (uczciwie: bez kierunku) na danych losowych. Ocena na bazie historycznej
zdarzeń (M5) to osobne sprawdzenie `events-calibration` bramki G10a."""

from __future__ import annotations

import random

import pytest

from goatcash.events.api import Outcome, brier, ece, evaluate, walk_forward

H = 3_600_000


def test_brier_and_ece_by_hand() -> None:
    probs, actual = [0.8, 0.2, 0.6, 0.6], [True, False, True, False]
    # (0,04 + 0,04 + 0,16 + 0,36) / 4 = 0,15
    assert brier(probs, actual) == pytest.approx(0.15)
    # koszyk 0,2: |0,2 − 0| · 1/4; koszyk 0,6: |0,6 − 0,5| · 2/4; koszyk 0,8: |0,8 − 1| · 1/4
    assert ece(probs, actual) == pytest.approx(0.05 + 0.05 + 0.05)


def synthetic(seed: int, *, informative: bool, n: int = 600) -> list[Outcome]:
    """Duży szok (|szok| > 0,05) odbija w 80%, mały kontynuuje w 70% (albo wszystko 50/50)."""
    rng = random.Random(seed)
    out: list[Outcome] = []
    for i in range(n):
        shock = rng.choice([-1, 1]) * rng.uniform(0.01, 0.10)
        p_cont = (0.2 if abs(shock) > 0.05 else 0.7) if informative else 0.5
        cont = rng.random() < p_cont
        drift = abs(rng.gauss(0.02, 0.01)) * (1 if (shock > 0) == cont else -1)
        ts = i * 12 * H
        out.append(Outcome(ts, "hack", shock, drift, ts + 48 * H, 4 * H))
    return out


def test_no_leak_in_walk_forward() -> None:
    """Prognoza zdarzenia nie zmienia się po dodaniu zdarzeń rozstrzygniętych później."""
    data = synthetic(1, informative=True, n=200)
    full = {f.ts_ms: f for f in walk_forward(data)}
    cut = data[150].ts_ms + data[150].shock_ms
    early = {
        f.ts_ms: f
        for f in walk_forward(
            [o for o in data if o.resolved_ms <= cut or o.ts_ms <= data[150].ts_ms]
        )
    }
    assert full[data[150].ts_ms] == early[data[150].ts_ms]


def test_informative_data_beats_baseline_and_is_calibrated() -> None:
    ev = evaluate(walk_forward(synthetic(2, informative=True)))
    assert ev is not None
    assert ev.brier_model < ev.brier_baseline
    assert ev.ece_model <= 0.05
    assert ev.publish_direction


def test_random_data_gives_no_direction() -> None:
    """Bez prawdziwej zależności model nie bije punktu odniesienia: bez kierunku."""
    ev = evaluate(walk_forward(synthetic(3, informative=False)))
    assert ev is not None
    assert not ev.publish_direction


def test_too_little_history_gives_no_forecast() -> None:
    assert walk_forward(synthetic(4, informative=True, n=5)) == []
    assert evaluate([]) is None
