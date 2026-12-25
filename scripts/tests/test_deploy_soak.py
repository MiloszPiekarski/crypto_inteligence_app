"""Wdrożenie nie restartuje stagingu w trakcie testu wytrzymałości (soak 24 h, recenzja #517,
R4): funkcja `soak_guard` z `infra/compose/staging/deploy.sh` uruchomiona w bashu z atrapą
`docker` (bez Dockera). Główna ochrona to okno bez wdrożeń rozmowy 01 (koordynacja.md,
„Okna bez wdrożeń”); ta funkcja jest drugą warstwą."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "infra/compose/staging/deploy.sh"


def _function() -> str:
    text = DEPLOY.read_text("utf-8")
    m = re.search(r"^soak_guard\(\) \{\n.*?^\}\n", text, re.M | re.S)
    assert m, "brak funkcji soak_guard w deploy.sh"
    return m.group(0)


def _run(ps_output: str, tmp: Path) -> subprocess.CompletedProcess[str]:
    """Atrapa `docker` zapisuje argumenty i wypisuje `ps_output`; po funkcji skrypt wypisuje
    znacznik, który pokazuje, czy wdrożenie poszłoby dalej."""
    log = tmp / "docker.log"
    script = f"""set -euo pipefail
docker() {{ printf '%s\\n' "$*" >> "{log}"; printf '%s' "{ps_output}"; }}
{_function()}
soak_guard
echo "dalej: pobieranie obrazów"
"""
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)  # noqa: S603, S607


def test_running_soak_container_stops_deploy_before_any_change(tmp_path: Path) -> None:
    r = _run("3f2a9c1b7d4e", tmp_path)
    assert r.returncode == 1
    assert "trwa test wytrzymałości" in r.stdout
    assert "dalej" not in r.stdout
    calls = (tmp_path / "docker.log").read_text("utf-8").splitlines()
    # Jedno zapytanie, dokładna nazwa (kotwice ^…$), żadnych innych poleceń Dockera.
    assert calls == ["ps -q --filter name=^goatcash-k6-soak$"]


def test_no_soak_container_lets_deploy_continue(tmp_path: Path) -> None:
    r = _run("", tmp_path)
    assert r.returncode == 0, r.stderr
    assert "trwa test" not in r.stdout
    assert r.stdout.rstrip().endswith("dalej: pobieranie obrazów")


def test_guard_runs_before_image_prune_and_pull() -> None:
    """Strażnik stoi przed pierwszym poleceniem, które coś zmienia (usunięcie i pobranie
    obrazów, migracje, restart), i jest wywołany, nie tylko zdefiniowany."""
    text = DEPLOY.read_text("utf-8")
    call = re.search(r"^soak_guard$", text, re.M)
    assert call, "soak_guard zdefiniowany, ale nie wywołany"
    for later in ("docker image prune", 'compose "$TAG" pull', 'restore_if_empty "$TAG"'):
        assert call.start() < text.index(later), later
