"""Statyczne wymagania workflow dowodu G4 ze stagingu (`data-report-g4.yml`, rozmowa 03).

Tylko ręcznie i bez wejść, środowisko `staging`, uprawnienia tylko w jobie, stałe polecenia
w kontenerze ingest: raport z kryteriami G4 i weryfikacją (`report --verify --g4`) oraz test
kontraktowy z serwera, w którym każda giełda musi odpowiedzieć ok (`contract --require-all`);
wyniki przechodzą przez pipefail, bez zmian na serwerze.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import yaml

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "data-report-g4.yml"


def test_manual_staging_fixed_commands_and_fail_on_criteria() -> None:
    text = WF.read_text(encoding="utf-8")
    wf = cast(dict[Any, Any], yaml.safe_load(text))
    assert wf[True] == {"workflow_dispatch": None}  # klucz `on` w YAML 1.1 to True
    assert wf["permissions"] == {}
    job = cast(dict[str, Any], wf["jobs"]["data-report-g4"])
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    runs = [str(s.get("run", "")) for s in cast(list[dict[str, Any]], job["steps"])]
    report = next(r for r in runs if "marketdata report" in r)
    contract = next(r for r in runs if "marketdata contract" in r)
    assert (
        "docker compose exec -T ingest python -m goatcash.marketdata report --verify --g4" in report
    )
    assert "docker compose exec -T ingest python -m goatcash.marketdata contract --require-all" in (
        contract
    )
    for step in (report, contract):
        assert "set -o pipefail" in step
        assert "${{" not in step
    for forbidden in ("SOPS_AGE_KEY", "psql", "deploy.sh", "rsync", "docker compose up", "restart"):
        assert forbidden not in text
