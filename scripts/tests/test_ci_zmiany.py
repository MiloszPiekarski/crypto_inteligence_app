"""Szybsze CI w ścieżce pracy (ADR-0008, punkt 7): `scripts/ci/zmiany.sh` i ci-ok.

Obrazy i bramki na macOS (job `gate-macos`) mogą zostać pominięte tylko w PR i tylko przy
zmianach, które ich nie dotyczą; na main i przy ręcznym uruchomieniu działa wszystko, a ci-ok
nie przepuszcza pominięcia żadnego innego joba.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import cast

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "ci" / "zmiany.sh"
BOTH = ["ubuntu-latest", "macos-15"]
GIT = shutil.which("git") or "git"
BASH = shutil.which("bash") or "bash"


def sh(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
    """Stałe polecenia testu (git, bash ze skryptem z repo), bez danych z zewnątrz."""
    return subprocess.run(args, capture_output=True, text=True, **kwargs)  # noqa: S603, PLW1510  # pyright: ignore[reportCallIssue, reportArgumentType, reportUnknownVariableType]


def git(repo: Path, *args: str) -> str:
    return sh([GIT, "-C", str(repo), *args], check=True).stdout.strip()


def run(repo: Path, event: str, base: str, force_macos: str = "false") -> dict[str, str]:
    out = repo / "out.txt"
    out.write_text("")
    env = {
        **os.environ,
        "EVENT": event,
        "BASE": base,
        "GITHUB_OUTPUT": str(out),
        "FORCE_MACOS": force_macos,
    }
    sh([BASH, str(SCRIPT)], cwd=repo, env=env, check=True)
    return dict(line.split("=", 1) for line in out.read_text().splitlines())


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "test")
    git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "README.md").write_text("a\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "baza")
    return tmp_path


def change(repo: Path, path: str) -> str:
    base = git(repo, "rev-parse", "HEAD")
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("zmiana\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "zmiana")
    return base


@pytest.mark.parametrize(
    ("path", "images", "systems"),
    [
        ("docs/stan-pracy.md", "false", ["ubuntu-latest"]),
        ("services/platform/src/goatcash/x.py", "false", ["ubuntu-latest"]),
        ("uv.lock", "true", ["ubuntu-latest"]),
        ("services/platform/pyproject.toml", "true", ["ubuntu-latest"]),
        ("services/executor/Dockerfile", "true", ["ubuntu-latest"]),
        ("apps/web/Dockerfile", "true", ["ubuntu-latest"]),
        ("apps/web/Dockerfile.dockerignore", "true", ["ubuntu-latest"]),
        ("apps/web/package.json", "true", ["ubuntu-latest"]),
        ("pnpm-lock.yaml", "true", ["ubuntu-latest"]),
        ("apps/web/next.config.ts", "true", ["ubuntu-latest"]),
        ("apps/web/app/page.tsx", "false", ["ubuntu-latest"]),
        # Bramki macOS w PR tylko z etykietą `macos` (decyzja właściciela 16.12.2026), także
        # przy zmianie skryptów powłoki; na main zawsze (test niżej).
        ("scripts/gate.py", "false", ["ubuntu-latest"]),
        ("infra/compose/staging/backup.sh", "false", ["ubuntu-latest"]),
        ("gates/G4p.yaml", "false", ["ubuntu-latest"]),
        ("Makefile", "false", ["ubuntu-latest"]),
        (".github/workflows/ci.yml", "true", ["ubuntu-latest"]),
    ],
)
def test_pull_request_selects_jobs_by_changed_files(
    repo: Path, path: str, images: str, systems: list[str]
) -> None:
    base = change(repo, path)
    out = run(repo, "pull_request", base)
    assert out["obrazy"] == images
    assert json.loads(out["systemy"]) == systems


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_main_and_manual_run_everything(repo: Path, event: str) -> None:
    base = change(repo, "docs/x.md")
    out = run(repo, event, base)
    assert out["obrazy"] == "true"
    assert json.loads(out["systemy"]) == BOTH


@pytest.mark.parametrize(
    ("force", "systems"), [("true", BOTH), ("false", ["ubuntu-latest"]), ("", ["ubuntu-latest"])]
)
def test_pull_request_macos_only_with_label(repo: Path, force: str, systems: list[str]) -> None:
    base = change(repo, "scripts/ci/zmiany.sh")
    out = run(repo, "pull_request", base, force_macos=force)
    assert json.loads(out["systemy"]) == systems


def test_ci_passes_macos_label_to_change_detection() -> None:
    steps = cast(list[dict[str, object]], ci_jobs()["zmiany"]["steps"])
    env = cast(dict[str, str], next(s for s in steps if s.get("id") == "wybor")["env"])
    assert env["FORCE_MACOS"] == "${{ contains(github.event.pull_request.labels.*.name, 'macos') }}"


def test_pull_request_without_base_fails(repo: Path) -> None:
    env = {**os.environ, "EVENT": "pull_request", "BASE": "", "GITHUB_OUTPUT": "/dev/null"}
    result = sh([BASH, str(SCRIPT)], cwd=repo, env=env, check=False)
    assert result.returncode != 0


def ci_jobs() -> dict[str, dict[str, object]]:
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8"))
    return cast(dict[str, dict[str, object]], data["jobs"])


def test_ci_wires_change_detection() -> None:
    jobs = ci_jobs()
    assert jobs["images"]["if"] == "needs.zmiany.outputs.obrazy == 'true'"
    assert "zmiany" in cast(list[str], jobs["images"]["needs"])
    strategy = cast(dict[str, dict[str, object]], jobs["gate"]["strategy"])
    # Bramki na Linuksie zawsze (dowód bramki), te same na macOS w `gate-macos` według zmian.
    assert strategy["matrix"]["os"] == ["ubuntu-latest"]
    assert jobs["gate-macos"]["if"] == "contains(needs.zmiany.outputs.systemy, 'macos-15')"
    assert {"zmiany", "lint"} <= set(cast(list[str], jobs["gate-macos"]["needs"]))
    assert jobs["coverage"]["needs"] == "test"
    needs = cast(list[str], jobs["ci-ok"]["needs"])
    # Wyjątek: `gate-next` (bramka etapu w toku) jest z założenia poza ci-ok, z
    # continue-on-error, dopóki bramka nie jest zaliczona (testy.md, sekcja 3, „Wdrożenie”).
    assert set(needs) == set(jobs) - {"ci-ok", "gate-next"}, "ci-ok musi czekać na wszystkie joby"
    if "gate-next" in jobs:
        assert jobs["gate-next"]["continue-on-error"] is True
        assert "zmiany" in cast(list[str], jobs["gate-next"]["needs"])
        next_strategy = cast(dict[str, dict[str, object]], jobs["gate-next"]["strategy"])
        # Na `main` (push) tylko ubuntu (25.12.2026, test w test_workflows.py);
        # w PR systemy z `zmiany` (macOS z etykietą `macos`).
        assert next_strategy["matrix"]["os"] == (
            "${{ github.event_name == 'push' && fromJSON('[\"ubuntu-latest\"]')"
            " || fromJSON(needs.zmiany.outputs.systemy) }}"
        )
        # macOS w gate-next (etykieta `macos`): libomp dla LightGBM jak w `gate-macos`
        next_steps = cast(list[dict[str, object]], jobs["gate-next"]["steps"])
        assert any(
            "brew install libomp" in str(st.get("run", ""))
            and st.get("if") == "runner.os == 'macOS'"
            for st in next_steps
        )
        # Bramka w toku nie może być jednocześnie w `gate` (w ci-ok) i w `gate-next`; każda ma
        # plik gates/G<nr>.yaml (E12a: macierz bramek w toku, decyzja właściciela 30.11.2026).
        done = set(cast(list[str], strategy["matrix"]["gate"]))
        pending = set(cast(list[str], next_strategy["matrix"]["gate"]))
        assert pending
        assert not (done & pending)
        # bramki w toku nie biegną w `gate-macos` (trafiają tam razem z przeniesieniem do `gate`)
        macos_strategy = cast(dict[str, dict[str, object]], jobs["gate-macos"]["strategy"])
        groups = cast(list[dict[str, list[str]]], macos_strategy["matrix"]["include"])
        assert not pending & {str(g) for grp in groups for g in grp["bramki"]}
        assert all((ROOT / "gates" / f"G{g}.yaml").is_file() for g in done | pending)


def ci_ok_verdict(results: dict[str, str], obrazy: str, macos: str = "true") -> int:
    steps = cast(list[dict[str, object]], ci_jobs()["ci-ok"]["steps"])
    script = str(steps[0]["run"])
    env_map = cast(dict[str, str], steps[0]["env"])
    assert env_map["MACOS"] == (
        "${{ needs.zmiany.outputs.systemy == '[\"ubuntu-latest\"]' && 'false' || "
        "(contains(needs.zmiany.outputs.systemy, 'macos-15') && 'true' || '') }}"
    )
    needs = {k: {"result": v} for k, v in results.items()}
    env = {**os.environ, "NEEDS": json.dumps(needs), "OBRAZY": obrazy, "MACOS": macos}
    return sh([BASH, "-c", script], env=env, check=False).returncode


JOBS = ["zmiany", "lint", "types", "test", "gitleaks", "images", "coverage", "gate", "gate-macos"]
ALL_OK = dict.fromkeys(JOBS, "success")


def test_ci_ok_jobs_match_workflow() -> None:
    assert set(cast(list[str], ci_jobs()["ci-ok"]["needs"])) == set(JOBS)


def test_ci_ok_accepts_only_justified_skip_of_images() -> None:
    assert ci_ok_verdict(ALL_OK, "true") == 0
    assert ci_ok_verdict({**ALL_OK, "images": "skipped"}, "false") == 0
    # Obrazy pominięte, choć zmiany ich wymagały (np. czerwony gitleaks): czerwone.
    assert ci_ok_verdict({**ALL_OK, "images": "skipped"}, "true") != 0
    # Job `zmiany` nie zielony: pominięcie obrazów nie jest uzasadnione.
    failed = {**ALL_OK, "zmiany": "failure", "images": "skipped"}
    assert ci_ok_verdict(failed, "") != 0
    for job in ["lint", "types", "test", "gitleaks", "coverage", "gate", "gate-macos"]:
        assert ci_ok_verdict({**ALL_OK, job: "skipped"}, "false") != 0, job
        assert ci_ok_verdict({**ALL_OK, job: "failure"}, "false") != 0, job
        assert ci_ok_verdict({**ALL_OK, job: "cancelled"}, "false") != 0, job


def test_ci_ok_accepts_only_justified_skip_of_macos_gates() -> None:
    """Bramki na macOS (job `gate-macos`) wolno pominąć tylko, gdy `zmiany` (zielony) uznał
    je za zbędne (PR bez zmian skryptów, bramek, infrastruktury i CI)."""
    skipped = {**ALL_OK, "gate-macos": "skipped"}
    assert ci_ok_verdict(skipped, "true", macos="false") == 0
    # Zmiany wymagały macOS (np. job przerwany przez czerwony lint): czerwone.
    assert ci_ok_verdict(skipped, "true", macos="true") != 0
    # Brak wyniku `zmiany` (pusty output) albo czerwony `zmiany`: czerwone.
    assert ci_ok_verdict(skipped, "true", macos="") != 0
    assert ci_ok_verdict({**skipped, "zmiany": "failure"}, "true", macos="false") != 0
    # Uzasadnienie pominięcia obrazów nie przenosi się na macOS i odwrotnie.
    both = {**ALL_OK, "gate-macos": "skipped", "images": "skipped"}
    assert ci_ok_verdict(both, "false", macos="false") == 0
    assert ci_ok_verdict(both, "true", macos="false") != 0
    assert ci_ok_verdict(both, "false", macos="true") != 0
    for result in ["failure", "cancelled"]:
        assert ci_ok_verdict({**ALL_OK, "gate-macos": result}, "true", macos="false") != 0


def test_systemy_output_matches_ci_ok_expression(repo: Path) -> None:
    """`ci-ok` porównuje surowy napis `systemy` z '["ubuntu-latest"]' (pominięcie macOS
    uzasadnione) i szuka w nim 'macos-15' (bramki macOS wymagane); format wyjścia skryptu
    musi temu dokładnie odpowiadać."""
    out = repo / "out.txt"
    for event in ["pull_request", "push"]:
        base = change(repo, f"docs/{event}.md")
        out.write_text("")
        env = {**os.environ, "EVENT": event, "BASE": base, "GITHUB_OUTPUT": str(out)}
        sh([BASH, str(SCRIPT)], cwd=repo, env=env, check=True)
        raw = dict(line.split("=", 1) for line in out.read_text().splitlines())["systemy"]
        if event == "pull_request":
            assert raw == '["ubuntu-latest"]', raw
        else:
            assert "macos-15" in raw, raw
    expr = cast(
        dict[str, str], cast(list[dict[str, object]], ci_jobs()["ci-ok"]["steps"])[0]["env"]
    )
    assert "'[\"ubuntu-latest\"]'" in expr["MACOS"]
