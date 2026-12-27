"""Warunek G9 „Brier fuzji ≤ najlepszy agent” jako warunek blokujący (E9-8).

Przypięte parametry produkcyjne fuzji (`fusion/config/params.json`, z przebiegu
`fusion-report` na danych staging) muszą mieć metodę `fusion`: walk-forward wykazał, że ocena
łączna agentów ma Brier nie większy niż najlepszy agent wybierany tą samą regułą, a fuzja
łączy co najmniej jednego agenta z przewagą (nie samą częstość wzrostów). Reguła awaryjna
(`best_agent`) jest bezpiecznym zachowaniem produktu, ale oznacza, że warunek G9 NIE jest
spełniony, więc ta kontrola jest wtedy czerwona (uczciwy raport, bez osłabiania kryterium).

Test biegnie tylko w celu `make fusion-g9-condition` (bramka G9, `GOATCASH_G9_CONDITION=1`),
nie w każdym przebiegu pytest: dziś (parametry z 03.12.2026) metoda to `best_agent`.
"""

from __future__ import annotations

import os

import pytest

from goatcash.fusion.api import load_params

pytestmark = pytest.mark.skipif(
    os.environ.get("GOATCASH_G9_CONDITION") != "1",
    reason="warunek bramki G9: make fusion-g9-condition",
)


def test_pinned_fusion_beats_best_agent() -> None:
    params = load_params()
    assert params is not None, "brak przypiętych parametrów fuzji"
    assert params.method == "fusion", (
        f"metoda {params.method} (najlepszy agent {params.best_agent}): fuzja nie bije"
        " najlepszego agenta w walk-forward, warunek G9 niespełniony"
    )
    assert params.weights, "fuzja bez agentów z przewagą (same punkty odniesienia)"
