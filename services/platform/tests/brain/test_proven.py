"""Bez dowodu G20c żadna rodzina nie ma prawa do klasy A/B (ADR-0014, D1)."""

from pathlib import Path

from goatcash.brain.api import FAMILIES, PROVEN_FAMILIES

PROOF = Path(__file__).resolve().parents[4] / "docs/gates/G20c.passed.json"


def test_no_proven_family_without_g20c_proof() -> None:
    assert PROOF.parent.is_dir()
    assert PROVEN_FAMILIES.issubset(FAMILIES)
    if not PROOF.is_file():
        assert not PROVEN_FAMILIES, "klasa A/B wymaga dowodu G20c (część ekonomiczna)"
