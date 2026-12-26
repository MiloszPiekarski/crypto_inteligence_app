"""Zapasowe źródło kolekcji Ansible (scripts/ci/ansible-collections.sh): gdy Galaxy jest
niedostępne (26.12.2026 HTTP 503 przez kilka godzin), te same wersje z GitHuba. Test pilnuje,
że plik -git ma dokładnie te wersje co plik Galaxy (commit tagu, nie gałąź) i że skrypt sięga
po zapas tylko po błędzie Galaxy (atrapa `ansible-galaxy` na PATH, bez sieci)."""

from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/ci/ansible-collections.sh"
PAIRS = [
    ROOT / "infra/ansible/requirements.yml",
    ROOT / "scripts/tests/fixtures/ansible-host/requirements-test.yml",
]
# Repozytorium, którego nazwa różni się od nazwy kolekcji (galaxy.yml: name).
REPO_TO_COLLECTION = {
    "community.library_inventory_filtering": "community.library_inventory_filtering_v1",
}
# Zależności z MANIFEST.json kolekcji (instalacja z --no-deps): kolekcja -> wymagane.
DEPS = {
    "community.general": {"community.library_inventory_filtering_v1"},
    "community.docker": {"community.library_inventory_filtering_v1"},
}
URL = re.compile(r"^https://github\.com/ansible-collections/([a-z_]+\.[a-z0-9_]+)\.git$")


def _git_entries(req: Path) -> dict[str, tuple[str, str]]:
    """kolekcja -> (commit, tag z komentarza) dla pliku -git."""
    git_req = req.with_name(req.stem + "-git.yml")
    text = git_req.read_text("utf-8")
    data = yaml.safe_load(text)
    out: dict[str, tuple[str, str]] = {}
    for entry in data["collections"]:
        assert entry["type"] == "git", entry
        m = URL.match(entry["name"])
        assert m, f"tylko repozytoria ansible-collections na GitHubie: {entry['name']}"
        name = REPO_TO_COLLECTION.get(m.group(1), m.group(1))
        commit = entry["version"]
        assert re.fullmatch(r"[0-9a-f]{40}", commit), f"commit, nie tag ani gałąź: {commit}"
        tag = re.search(rf"version: {commit} # tag (\S+)", text)
        assert tag, f"brak komentarza z tagiem przy {commit}"
        out[name] = (commit, tag.group(1))
    return out


@pytest.mark.parametrize("req", PAIRS, ids=lambda p: p.name)
def test_git_fallback_pins_the_same_versions(req: Path) -> None:
    galaxy = {
        c["name"]: c["version"] for c in yaml.safe_load(req.read_text("utf-8"))["collections"]
    }
    git = _git_entries(req)
    for name, version in galaxy.items():
        assert name in git, f"{name} bez zapasowego źródła"
        assert git[name][1] == version, (name, git[name][1], version)
        for dep in DEPS.get(name, set()):
            assert dep in git, f"zależność {dep} kolekcji {name} (instalacja z --no-deps)"
    assert set(git) <= set(galaxy) | {d for n in galaxy for d in DEPS.get(n, set())}


def _fake_galaxy(tmp: Path, first_rc: int) -> Path:
    """Atrapa `ansible-galaxy`: zapisuje argumenty; pierwsze wywołanie kończy się kodem
    first_rc, kolejne sukcesem."""
    bindir = tmp / "bin"
    bindir.mkdir()
    fake = bindir / "ansible-galaxy"
    fake.write_text(
        "#!/usr/bin/env bash\n"
        f'n=$(cat "{tmp}/n" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "{tmp}/n"\n'
        f'echo "$*" >> "{tmp}/calls"\n'
        f'[ "$n" -eq 1 ] && exit {first_rc}\n'
        "exit 0\n",
        "utf-8",
    )
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    return bindir


def _run(tmp: Path, req: Path, first_rc: int) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    env = {**os.environ, "PATH": f"{_fake_galaxy(tmp, first_rc)}:{os.environ['PATH']}"}
    cmd = ["bash", str(SCRIPT), str(req), str(tmp / "col")]
    r = subprocess.run(  # noqa: S603
        cmd,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    calls = (tmp / "calls").read_text("utf-8").splitlines() if (tmp / "calls").exists() else []
    return r, calls


def test_galaxy_ok_means_no_fallback(tmp_path: Path) -> None:
    r, calls = _run(tmp_path, PAIRS[0], 0)
    assert r.returncode == 0, r.stderr
    assert calls == [f"collection install -r {PAIRS[0]} -p {tmp_path / 'col'}"]


def test_galaxy_down_uses_git_file_without_deps(tmp_path: Path) -> None:
    r, calls = _run(tmp_path, PAIRS[0], 1)
    assert r.returncode == 0, r.stderr
    git_req = PAIRS[0].with_name("requirements-git.yml")
    assert calls[1] == f"collection install --no-deps -r {git_req} -p {tmp_path / 'col'}"
    assert "Galaxy niedostępne" in r.stderr


def test_galaxy_down_without_git_file_fails(tmp_path: Path) -> None:
    req = tmp_path / "inne.yml"
    req.write_text("collections: []\n", "utf-8")
    r, calls = _run(tmp_path, req, 1)
    assert r.returncode == 1
    assert len(calls) == 1
    assert "brak zapasowego pliku" in r.stderr
