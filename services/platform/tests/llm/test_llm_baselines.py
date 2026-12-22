"""Punkty odniesienia fuzji nie są dowodami w narracji (prośba rozmowy 04 przy #452): Narrator
bierze listę `BASELINES` z `goatcash.fusion.api` (jedno źródło prawdy), więc nowy punkt
odniesienia dodany w fuzji (np. `baseline_persistence`) od razu znika z dowodów narracji."""

from __future__ import annotations

from llm_data import cases

from goatcash.fusion.api import BASELINES as FUSION_BASELINES
from goatcash.llm.api import BASELINES, build_data


def test_narrator_uses_fusion_baselines() -> None:
    assert set(BASELINES) == set(FUSION_BASELINES)


def test_baseline_evidence_is_not_a_narration_driver() -> None:
    found = 0
    for case in cases(40):
        base_ids = {str(e.evidence_id) for e in case.evidence if e.agent.name in FUSION_BASELINES}
        if not base_ids:
            continue
        found += 1
        _, refs = build_data(case.input())
        assert base_ids.isdisjoint(refs.values()), case.name
    assert found  # zbiór ma przypadki z dowodem punktu odniesienia
