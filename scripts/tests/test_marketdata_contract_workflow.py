"""Statyczne wymagania workflow testu kontraktowego API giełd (E4-14, E17-2).

Warunki rozmowy 01 (19.12.2026): tylko runner GitHuba (bez SSH, Tailscale, sekretów
i środowiska), raz na dobę poza 00:00–01:00 UTC (kompaktacja archiwum Mózgu AI), akcje
przypięte do SHA, uprawnienia tylko do odczytu.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import yaml

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "marketdata-contract.yml"


def load() -> dict[Any, Any]:
    return cast(dict[Any, Any], yaml.safe_load(WF.read_text(encoding="utf-8")))


def test_daily_outside_compaction_hour() -> None:
    triggers = cast(dict[str, Any], load()[True])  # klucz `on` w YAML 1.1 to True
    crons = [c["cron"] for c in triggers["schedule"]]
    assert len(crons) == 1
    minute, hour, *rest = crons[0].split()
    assert rest == ["*", "*", "*"]
    assert hour.isdigit()
    assert int(hour) != 0
    assert minute.isdigit()
    assert "workflow_dispatch" in triggers


def test_no_secrets_ssh_or_environment_and_read_only() -> None:
    wf = load()
    assert wf["permissions"] == {}  # uprawnienia tylko na poziomie joba (jak workflow dowodów)
    assert wf["jobs"]["contract"]["permissions"] == {"contents": "read"}
    jobs_text = yaml.safe_dump(wf["jobs"]).lower()  # bez komentarzy, które opisują zakazy
    for forbidden in ("secrets.", "ssh", "tailscale", "staging"):
        assert forbidden not in jobs_text, forbidden
    for job in cast(dict[str, dict[str, Any]], wf["jobs"]).values():
        assert "environment" not in job
        assert job["runs-on"] == "ubuntu-latest"
        for step in cast(list[dict[str, Any]], job["steps"]):
            if "uses" in step:
                ref = str(step["uses"]).split("@", 1)[1]
                assert len(ref) == 40, step["uses"]  # przypięte do SHA


def test_runs_contract_command() -> None:
    steps = cast(list[dict[str, Any]], load()["jobs"]["contract"]["steps"])
    assert any("python -m goatcash.marketdata contract" in str(s.get("run", "")) for s in steps)
