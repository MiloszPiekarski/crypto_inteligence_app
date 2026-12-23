"""Klasa A/B tylko dla rodziny po części ekonomicznej G20c (ADR-0014, D1)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.brain import api
from goatcash.brain._impl import proven
from goatcash.brain._impl.classes import Assessment, classify

ROOT = Path(__file__).resolve().parents[4]
RESULTS = ROOT / "docs/gates/G20c-rodziny.json"
BEST = Assessment(lower_r=0.5, agree=20, known=True, similar=5000, healthy=True)


def test_list_follows_the_economic_part_of_g20c() -> None:
    assert (ROOT / "docs/gates").is_dir()
    assert api.PROVEN_FAMILIES is proven.PROVEN_FAMILIES
    assert api.PROVEN_FAMILIES.issubset(api.FAMILIES)
    passed: set[str] = set()
    if RESULTS.is_file():
        assert (ROOT / "docs/gates/G20c.passed.json").is_file()
        for row in json.loads(RESULTS.read_text(encoding="utf-8")):
            assert row["run_id"], row
            assert row["registry_head"], row
            if row["lower_r_holm"] > 0:
                passed.add(row["family"])
    assert passed >= api.PROVEN_FAMILIES, "brak dodatniego wyniku części ekonomicznej G20c"


@pytest.mark.parametrize("family", api.FAMILIES)
def test_best_statistics_without_proof_stay_observation(family: str) -> None:
    assert classify(BEST).klass == "A"
    if family not in api.PROVEN_FAMILIES:
        verdict = api.decide_class(family, BEST)
        assert (verdict.klass, verdict.reasons) == ("Obserwacja", (proven.NOT_PROVEN,))


def test_only_the_listed_family_gets_its_class(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"carry"}))
    assert {f: api.decide_class(f, BEST).klass for f in api.FAMILIES} == {
        f: "A" if f == "carry" else "Obserwacja" for f in api.FAMILIES
    }


@settings(max_examples=500, deadline=None)
@given(
    st.sampled_from(api.FAMILIES),
    st.builds(
        Assessment,
        lower_r=st.floats(allow_nan=True),
        agree=st.integers(0, 20),
        known=st.booleans(),
        similar=st.integers(0, 10_000),
        healthy=st.booleans(),
    ),
)
def test_no_assessment_beats_the_missing_proof(family: str, assessment: Assessment) -> None:
    if family not in api.PROVEN_FAMILIES:
        assert api.decide_class(family, assessment).klass == "Obserwacja"


def test_unknown_family_is_an_error() -> None:
    with pytest.raises(ValueError, match="nieznana rodzina"):
        api.decide_class("cudowna", BEST)


def test_raw_statistics_are_used_only_by_decide_class() -> None:
    """Nikt w kodzie nie bierze klasy z samej statystyki ani nie wpisuje A/B ręcznie."""
    src = ROOT / "services/platform/src/goatcash"
    allowed = {src / "brain/_impl/proven.py", src / "brain/_impl/classes.py"}
    offenders: list[str] = []
    for path in {*src.rglob("*.py")} - allowed:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            raw = (
                isinstance(node, ast.ImportFrom)
                and node.module == "goatcash.brain._impl.classes"
                and any(a.name in {"classify", "*"} for a in node.names)
            )
            func = node.func if isinstance(node, ast.Call) else None
            name = getattr(func, "id", None) or getattr(func, "attr", None)
            if raw or name == "Verdict":
                offenders.append(str(path.relative_to(src)))
    assert "classify" not in api.__all__
    assert not offenders
