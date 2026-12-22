"""Runbooki (E15-9, bramka G15): komplet, struktura i ścieżki, które naprawdę istnieją.

Runbook z nieistniejącą ścieżką (plik przeniesiony, literówka) zawodzi w chwili incydentu,
więc każda ścieżka repozytorium w `backtickach` musi wskazywać istniejący plik albo katalog.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNBOOKS = ROOT / "docs" / "runbooks"
# E15-9: wyciek klucza (rotacja), awaria giełdy przy pozycjach bota, przeciążenie, błędne
# dane z giełdy, koszt LLM poza budżetem (roadmapa E15, zakres 8).
INCIDENT = ("awaria-gieldy-bot.md", "przeciazenie.md", "bledne-dane-gieldy.md", "koszt-llm.md")
REQUIRED_SECTIONS = ("## Objawy", "## Działania", "## Sprawdzenie po działaniach")
PATH_RE = re.compile(
    r"`((?:docs|services|apps|infra|scripts|gates|\.github|packages|tests)/[^`\s*<]+)`"
)
# Ścieżki skrócone względem modułu (np. `marketdata/config/universe.toml`) rozwijamy tu.
PREFIXES = ("", "services/platform/src/goatcash/", "services/platform/src/goatcash/http_api/")
SHORT_RE = re.compile(r"`((?:marketdata|http_api|llm|stream|bot_core)/[^`\s*]+)`")


def _all() -> list[Path]:
    return sorted(p for p in RUNBOOKS.glob("*.md"))


def test_incident_runbooks_exist_and_are_indexed() -> None:
    index = (RUNBOOKS / "README.md").read_text(encoding="utf-8")
    for name in (*INCIDENT, "rotacja-sekretow.md"):
        assert (RUNBOOKS / name).is_file(), name
    for path in _all():
        if path.name != "README.md":
            assert f"]({path.name})" in index, f"{path.name} brak w docs/runbooks/README.md"


@pytest.mark.parametrize("name", INCIDENT)
def test_incident_runbook_sections(name: str) -> None:
    text = (RUNBOOKS / name).read_text(encoding="utf-8")
    for section in REQUIRED_SECTIONS:
        assert re.search(rf"^{re.escape(section)}\b", text, flags=re.MULTILINE), (
            f"{name}: {section}"
        )


def test_leak_procedure_covered() -> None:
    assert "wycieku" in (RUNBOOKS / "rotacja-sekretow.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("path", _all(), ids=lambda p: p.name)
def test_referenced_paths_exist(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    missing = [m for m in PATH_RE.findall(text) if not (ROOT / m.rstrip(".,:;)")).exists()]
    for short in SHORT_RE.findall(text):
        if not any((ROOT / f"{p}{short}").exists() for p in PREFIXES):
            missing.append(short)
    assert not missing, f"{path.name}: nieistniejące ścieżki {missing}"
