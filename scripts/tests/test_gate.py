"""Testy runnera bramek (scripts/gate.py): format YAML, SKIP nie liczy się jako PASS."""

import os
import time
from datetime import UTC, datetime
from pathlib import Path

import gate
import pytest


def test_gate_field_must_match_file_name(tmp_path: Path) -> None:
    path = tmp_path / "G4p.yaml"
    path.write_text(
        BASE.replace("G9", "G4") + "checks:\n  - id: a\n    name: a\n    run: 'true'\n", "utf-8"
    )
    with pytest.raises(ValueError, match="równe nazwie pliku"):
        gate.load_gate(path)


def write_gate(root: Path, body: str) -> None:
    (root / "gates").mkdir(parents=True, exist_ok=True)
    (root / "gates" / "G9.yaml").write_text(body, encoding="utf-8")


BASE = "gate: G9\nstage: E9\ncriteria: test\n"


def run(root: Path, monkeypatch: pytest.MonkeyPatch, where: str) -> int:
    monkeypatch.setattr(gate, "ROOT", root)
    monkeypatch.setattr(gate, "WHERE", where)
    return gate.main(["gate.py", "9"])


def last_log(root: Path) -> str:
    logs = sorted((root / "reports" / "gates").glob("G9-*.log"), key=lambda p: p.stat().st_mtime_ns)
    return logs[-1].read_text(encoding="utf-8")


def test_green_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_gate(tmp_path, BASE + "checks:\n  - id: ok\n    name: zawsze ok\n    run: 'true'\n")
    assert run(tmp_path, monkeypatch, "local") == 0
    assert "1 PASS, 0 FAIL, 0 SKIP" in last_log(tmp_path)


def test_failing_check_makes_gate_red(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_gate(
        tmp_path,
        BASE + "checks:\n  - id: bad\n    name: pada\n    run: 'echo powód; exit 3'\n",
    )
    assert run(tmp_path, monkeypatch, "local") == 1
    log = last_log(tmp_path)
    assert "FAIL pada" in log
    assert "powód" in log
    assert "CZERWONE" in log


def test_skip_is_not_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_gate(
        tmp_path,
        BASE + "checks:\n"
        "  - id: loc\n    name: tylko lokalnie\n    run: 'exit 1'\n"
        "    only: local\n    reason: klucz tylko u właściciela\n"
        "  - id: ok\n    name: ok\n    run: 'true'\n",
    )
    assert run(tmp_path, monkeypatch, "ci") == 0
    log = last_log(tmp_path)
    assert "SKIP tylko lokalnie [tylko local: klucz tylko u właściciela]" in log
    assert "1 PASS, 0 FAIL, 1 SKIP" in log


def test_missing_report_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_gate(
        tmp_path,
        BASE + "checks:\n  - id: ok\n    name: ok\n    run: 'true'\nreports:\n  - docs/brak.md\n",
    )
    assert run(tmp_path, monkeypatch, "local") == 1
    assert "BRAK: docs/brak.md" in last_log(tmp_path)


def coverage_gate(root: Path, rate: str) -> None:
    """Bramka, której sprawdzenie zapisuje coverage.xml (jak `make test` w G1)."""
    write_gate(
        root,
        BASE + "checks:\n  - id: ok\n    name: ok\n"
        f"    run: echo '<coverage line-rate=\"{rate}\"/>' > coverage.xml\n"
        "thresholds:\n  coverage_line_min: 80\n",
    )


def test_coverage_threshold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coverage_gate(tmp_path, "0.79")
    assert run(tmp_path, monkeypatch, "local") == 1
    coverage_gate(tmp_path, "0.80")
    assert run(tmp_path, monkeypatch, "local") == 0
    assert "próg pokrycia linii 80.0% >= 80%" in last_log(tmp_path)


def test_coverage_from_previous_run_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#62: coverage.xml sprzed startu bramki (testy pominięte) nie zalicza progu."""
    write_gate(
        tmp_path,
        BASE + "checks:\n  - id: ok\n    name: ok\n    run: 'true'\n"
        "thresholds:\n  coverage_line_min: 80\n",
    )
    cov = tmp_path / "coverage.xml"
    cov.write_text('<coverage line-rate="0.99"/>', encoding="utf-8")
    old = time.time() - 3600
    os.utime(cov, (old, old))
    assert run(tmp_path, monkeypatch, "local") == 1
    assert "coverage.xml z poprzedniego przebiegu" in last_log(tmp_path)


@pytest.mark.parametrize(
    ("checks", "error"),
    [
        ("checks: []\n", "niepustą listą"),
        ("checks:\n  - id: a\n    name: a\n    run: x\n    only: ci\n", "wymaga pola 'reason'"),
        (
            "checks:\n  - id: a\n    name: a\n    run: x\n    only: gdzieś\n    reason: r\n",
            "local albo ci",
        ),
        ("checks:\n  - {id: a, name: a, run: x}\n  - {id: a, name: b, run: y}\n", "unikalne"),
    ],
)
def test_invalid_gate_file(tmp_path: Path, checks: str, error: str) -> None:
    path = tmp_path / "G9.yaml"
    path.write_text(BASE + checks, encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        gate.load_gate(path)


def test_repo_gates_are_valid() -> None:
    for path in sorted((gate.ROOT / "gates").glob("G*.yaml")):
        loaded = gate.load_gate(path)
        assert loaded.gate == path.stem


class _FrozenDatetime:
    @staticmethod
    def now(tz: object = None) -> datetime:
        return datetime(2026, 11, 22, 3, 0, 0, tzinfo=UTC)


def test_runs_in_same_second_keep_separate_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uwaga z przeglądu PR #1: dwa przebiegi w tej samej sekundzie nadpisywały raport."""
    monkeypatch.setattr(gate, "datetime", _FrozenDatetime)
    write_gate(tmp_path, BASE + "checks:\n  - id: ok\n    name: ok\n    run: 'true'\n")
    assert run(tmp_path, monkeypatch, "local") == 0
    write_gate(tmp_path, BASE + "checks:\n  - id: bad\n    name: pada\n    run: 'exit 1'\n")
    assert run(tmp_path, monkeypatch, "local") == 1
    logs = sorted((tmp_path / "reports" / "gates").glob("G9-*.log"))
    assert [p.name for p in logs] == ["G9-20261122T030000Z-2.log", "G9-20261122T030000Z.log"]
    texts = {p.name: p.read_text(encoding="utf-8") for p in logs}
    assert "ZIELONE" in texts["G9-20261122T030000Z.log"]
    assert "CZERWONE" in texts["G9-20261122T030000Z-2.log"]


def test_all_skipped_is_red(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Uwaga z przeglądu PR #1: bramka bez żadnego uruchomionego sprawdzenia była zielona."""
    write_gate(
        tmp_path,
        BASE + "checks:\n  - id: loc\n    name: tylko lokalnie\n    run: 'true'\n"
        "    only: local\n    reason: klucz tylko u właściciela\n",
    )
    assert run(tmp_path, monkeypatch, "ci") == 1
    log = last_log(tmp_path)
    assert "FAIL żadne sprawdzenie nie zostało uruchomione (ci)" in log
    assert "CZERWONE" in log
    assert run(tmp_path, monkeypatch, "local") == 0


def test_fail_line_far_before_end_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uwaga z G0: wiersz FAIL sprzed ostatnich 25 linii znikał z raportu."""
    script = (
        "echo '  FAIL Python (uv): cannot read version'; "
        "for i in $(seq 1 40); do echo ok $i; done; exit 1"
    )
    write_gate(tmp_path, BASE + f'checks:\n  - id: d\n    name: doctor\n    run: "{script}"\n')
    assert run(tmp_path, monkeypatch, "local") == 1
    log = last_log(tmp_path)
    assert "! " in log
    assert "FAIL Python (uv): cannot read version" in log


def test_playwright_timeout_and_colored_error_are_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """macOS 17.12.2026: przekroczony limit testu i kolorowy „Error” nie trafiały do raportu."""
    wyjscie = tmp_path / "playwright.sh"
    wyjscie.write_text(
        "echo '  \u2718  6 [chromium] e2e/konto.spec.ts:384:1 sesje'\n"
        "echo '    Test timeout of 60000ms exceeded.'\n"
        "printf '    \\033[31mError\\033[39m: locator.evaluate: zle\\n'\n"
        "for i in $(seq 1 40); do echo ok $i; done\n"
        "exit 1\n",
        encoding="utf-8",
    )
    write_gate(tmp_path, BASE + f"checks:\n  - id: e\n    name: e2e\n    run: bash {wyjscie}\n")
    assert run(tmp_path, monkeypatch, "local") == 1
    log = last_log(tmp_path)
    assert "! " in log
    assert "\u2718  6 [chromium] e2e/konto.spec.ts:384:1 sesje" in log
    assert "Test timeout of 60000ms exceeded." in log
    assert "Error: locator.evaluate: zle" in log
    assert "\x1b[" not in log


SKIP_MAC = (
    "checks:\n  - id: db\n    name: potrzebuje Dockera\n    run: 'exit 1'\n"
    "    skip_on_ci_os: [macOS]\n    reason: brak Dockera na macOS w CI\n"
    "  - id: ok\n    name: zawsze ok\n    run: 'true'\n"
)


def test_skip_on_ci_os_only_on_ci_macos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_gate(tmp_path, BASE + SKIP_MAC)
    monkeypatch.setattr(gate, "RUNNER_OS", "macOS")
    assert run(tmp_path, monkeypatch, "ci") == 0
    assert "1 PASS, 0 FAIL, 1 SKIP" in last_log(tmp_path)


@pytest.mark.parametrize(("where", "runner_os"), [("ci", "Linux"), ("local", "")])
def test_skip_on_ci_os_still_runs_on_linux_ci_and_locally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str, runner_os: str
) -> None:
    # Na ubuntu (źródło dowodu bramki) i u właściciela sprawdzenie musi się wykonać.
    write_gate(tmp_path, BASE + SKIP_MAC)
    monkeypatch.setattr(gate, "RUNNER_OS", runner_os)
    assert run(tmp_path, monkeypatch, where) == 1
    assert "0 SKIP" in last_log(tmp_path)


@pytest.mark.parametrize(
    ("extra", "error"),
    [
        ("    skip_on_ci_os: [Linux]\n    reason: x\n", "tylko macOS"),
        ("    skip_on_ci_os: [macOS]\n", "wymaga pola 'reason'"),
        ("    skip_on_ci_os: [macOS]\n    only: local\n    reason: x\n", "only: local"),
    ],
)
def test_skip_on_ci_os_validation(tmp_path: Path, extra: str, error: str) -> None:
    write_gate(tmp_path, BASE + "checks:\n  - id: a\n    name: a\n    run: 'true'\n" + extra)
    with pytest.raises(ValueError, match=error):
        gate.load_gate(tmp_path / "gates" / "G9.yaml")
