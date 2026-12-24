"""Kontrola listy gotowości G16 (scripts/check_readiness.py)."""

from __future__ import annotations

import json
from pathlib import Path

import check_readiness as cr
import pytest

RUN = "https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/123"


def full_list(mark: str = "x", proof: str = f"dowód: {RUN}", beta: str | None = None) -> str:
    lines: list[str] = []
    for ident in cr.REQUIRED:
        p = beta if (beta is not None and ident in cr.BETA_ITEMS) else proof
        lines.append(f"- [{mark}] **{ident}** pozycja. {p}")
    return "# Lista\n\n" + "\n".join(lines) + "\n"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "docs" / "gates" / "G16").mkdir(parents=True)
    return tmp_path


def write_beta(root: Path, **over: object) -> None:
    data: dict[str, object] = {
        "days": 30,
        "availability_pct": 99.5,
        "security_incidents": 0,
        "open_critical_bugs": 0,
    }
    data.update(over)
    (root / cr.BETA_REPORT).write_text(json.dumps(data), encoding="utf-8")


BETA = f"dowód: `{cr.BETA_REPORT}`"


def test_complete_list_with_proofs_and_beta_report_passes(root: Path) -> None:
    write_beta(root)
    assert cr.check(full_list(beta=BETA), root) == []


def test_open_item_and_removed_items_fail(root: Path) -> None:
    write_beta(root)
    text = full_list(beta=BETA).replace("- [x] **G-05**", "- [ ] **G-05**")
    assert cr.check(text, root) == ["G-05: nieodhaczone"]
    # Recenzja, ustalenie 1: usunięcie otwartych pozycji nie zalicza listy.
    short = "- [x] **G-01** ADR. dowód: tak\n"
    problems = cr.check(short, root)
    assert any(p.startswith("brak pozycji: G-02") for p in problems)
    assert "G-01: odhaczone bez dowodu (ścieżka w repo albo adres przebiegu/PR)" in problems


@pytest.mark.parametrize(
    "proof",
    [
        "dowód:   ",
        "bez pola",
        "dowód: ok",
        "dowód: `nie/ma/takiego/pliku.md`",
        "dowód: `../poza/repo`",
        "dowód: https://github.com/inny/repo/actions/runs/1",
        "dowód: https://github.com/MiloszPiekarski/crypto_inteligence_app/issues/1",
    ],
)
def test_proof_must_be_existing_path_or_run_url(root: Path, proof: str) -> None:
    write_beta(root)
    problems = cr.check(full_list(proof=proof, beta=BETA), root)
    assert len(problems) == len(cr.REQUIRED) - len(cr.BETA_ITEMS)
    assert all("bez dowodu" in p for p in problems)


def test_existing_repo_path_is_proof(root: Path) -> None:
    write_beta(root)
    (root / "docs" / "gates" / "G16.md").write_text("x", encoding="utf-8")
    assert cr.check(full_list(proof="dowód: `docs/gates/G16.md`", beta=BETA), root) == []


@pytest.mark.parametrize(
    ("over", "msg"),
    [
        ({"days": 29}, "days < 30"),
        ({"days": 30.5}, "days < 30"),
        ({"availability_pct": 99.49}, "availability_pct < 99.5"),
        ({"availability_pct": True}, "availability_pct < 99.5"),
        ({"security_incidents": 1}, "security_incidents != 0"),
        ({"open_critical_bugs": 2}, "open_critical_bugs != 0"),
        ({"open_critical_bugs": False}, "open_critical_bugs != 0"),
    ],
)
def test_beta_report_thresholds(root: Path, over: dict[str, object], msg: str) -> None:
    write_beta(root, **over)
    assert cr.check(full_list(beta=BETA), root) == [f"{cr.BETA_REPORT}: {msg}"]


def test_beta_items_require_beta_report(root: Path) -> None:
    problems = cr.check(full_list(), root)
    assert [p for p in problems if "musi być" in p] == [
        f"{i}: dowodem musi być {cr.BETA_REPORT}" for i in sorted(cr.BETA_ITEMS)
    ]
    assert f"{cr.BETA_REPORT}: brak albo niepoprawny JSON" in problems


def test_duplicate_extra_and_malformed(root: Path) -> None:
    write_beta(root)
    base = full_list(beta=BETA)
    assert cr.check(base + f"- [x] **G-01** znowu. dowód: {RUN}\n", root) == [
        "G-01: powtórzony identyfikator"
    ]
    assert cr.check(base + f"- [x] **G-25** extra. dowód: {RUN}\n", root) == [
        "nadmiarowe pozycje: G-25"
    ]
    assert cr.check(base + "* [x] G-03 bez formatu\n", root)[0].startswith("wiersz")
    assert cr.check(base + "  - [ ] **G-04** wcięte\n", root)[0].startswith("wiersz")


def test_real_list_is_complete_and_well_formed() -> None:
    """Tylko format i komplet G-01…G-24; odhaczenie sprawdza wyłącznie `readiness`
    (recenzja, ustalenie 2: ten test nie może padać na liście zaliczonej)."""
    problems = cr.check(cr.DEFAULT.read_text(encoding="utf-8"))
    structural = ("wiersz", "brak pozycji", "nadmiarowe")
    assert not [p for p in problems if p.startswith(structural) or "powtórzony" in p]


def test_main_exit_codes(root: Path, tmp_path: Path) -> None:
    f = tmp_path / "l.md"
    f.write_text("# pusto\n", encoding="utf-8")
    assert cr.main(["x", str(f)]) == 1
