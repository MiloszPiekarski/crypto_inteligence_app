"""Wdrożenie czeka na blokadę pgBackRest zajętą przez nocną kopię (wdrożenie 49438027426,
15.12.2026): funkcja `pgbr_wait_lock` z `infra/compose/staging/deploy.sh` uruchomiona w bashu
z atrapą `compose` i `sleep` (bez Dockera)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _function() -> str:
    text = (ROOT / "infra/compose/staging/deploy.sh").read_text("utf-8")
    m = re.search(r"^pgbr_wait_lock\(\) \{\n.*?^\}\n", text, re.M | re.S)
    assert m, "brak funkcji pgbr_wait_lock w deploy.sh"
    return m.group(0)


def _run(outputs: list[tuple[int, str]], tmp: Path) -> subprocess.CompletedProcess[str]:
    """Atrapa `compose` zwraca kolejne (kod, tekst); licznik w pliku, bo funkcja woła
    `compose` w podpowłoce `$(...)`; `sleep` tylko zapisuje wywołanie."""
    cases = "\n".join(
        f'    {i}) echo "{out}"; return {code} ;;' for i, (code, out) in enumerate(outputs, 1)
    )
    script = f"""set -euo pipefail
TAG=t
counter="{tmp}/n"
echo 0 > "$counter"
compose() {{
  local n
  n=$(( $(cat "$counter") + 1 ))
  echo "$n" > "$counter"
  case $n in
{cases}
    *) echo "za dużo wywołań"; return 99 ;;
  esac
}}
sleep() {{ echo "sleep $1"; }}
{_function()}
pgbr_wait_lock stanza-create
echo "koniec"
"""
    cmd = ["bash", "-c", script]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603


def test_waits_while_backup_holds_lock_then_succeeds(tmp_path: Path) -> None:
    lock = "ERROR: [050]: unable to acquire lock on file"
    r = _run(
        [(50, lock), (50, lock), (0, "stanza-create command end: completed successfully")], tmp_path
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.count("sleep 30") == 2
    assert "pgBackRest zajęty" in r.stdout
    assert r.stdout.rstrip().endswith("koniec")


def test_other_error_fails_immediately(tmp_path: Path) -> None:
    r = _run([(28, "ERROR: [028]: backup and archive info files exist but do not match")], tmp_path)
    assert r.returncode != 0
    assert "sleep" not in r.stdout
    assert "koniec" not in r.stdout


def test_gives_up_after_fifteen_minutes(tmp_path: Path) -> None:
    lock = "ERROR: [050]: unable to acquire lock on file"
    r = _run([(50, lock)] * 30, tmp_path)
    assert r.returncode != 0
    assert r.stdout.count("sleep 30") == 30
