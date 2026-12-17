"""README (EN i PL) pokazuje aktualny etap: ostatnią zaliczoną bramkę i następny etap.

Pilnuje, żeby zamknięcie etapu (nowy docs/gates/G<nr>.passed.json) aktualizowało też status
w README.md i README.pl.md (w E2 status został na E1, PR z poprawką po raporcie z E2).
"""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
DASH = "\N{EN DASH}"  # README pisze zakres etapów z półpauzą (E0, półpauza, E2)


def last_passed_gate() -> int:
    numbers = [
        int(m.group(1))
        for p in (ROOT / "docs/gates").glob("G*.passed.json")
        # Bramka pracy G<nr>p (ścieżka pracy, ADR-0008) też zamyka etap <nr>; G<nr>p2…p9
        # (rozszerzenie 07.12.2026) to druga bramka pracy tego samego etapu.
        if (m := re.fullmatch(r"G(\d+)(?:p[2-9]?)?\.passed\.json", p.name))
    ]
    assert numbers, "brak dowodów bramek w docs/gates"
    return max(numbers)


@pytest.mark.parametrize("readme", ["README.md", "README.pl.md"])
def test_readme_status_matches_passed_gates(readme: str) -> None:
    last = last_passed_gate()
    status = next(
        line for line in (ROOT / readme).read_text("utf-8").splitlines() if "**Status:**" in line
    )
    stages = f"E0{DASH}E{last}"
    assert f"**{stages}**" in status, f"{readme}: status nie wymienia etapów {stages}"
    text = (ROOT / readme).read_text("utf-8")
    if track() == "produkt":
        # Ścieżka produktu (ADR-0013): rozmowy równoległe zamiast jednego „następnego etapu”;
        # README mówi to wprost, wskazuje koordynację rozmów i nadal, że praca jest zakończona.
        for marker in (PRODUCT_TRACK[readme], END_OF_WORK_TRACK[readme]):
            assert f"**{marker}**" in text, f"{readme}: brak informacji „{marker}”"
        assert "docs/produkt/koordynacja.md" in text, f"{readme}: brak odnośnika do koordynacji"
        # „E0–E12” dotyczy ścieżki pracy (bramki G<nr>p); status musi to mówić i wymieniać
        # każdą pełną bramkę od G4 z dowodem, żeby nie zestarzał się po zaliczeniu G4…G18.
        assert WORK_TRACK_IN_STATUS[readme] in status, (
            f"{readme}: status bez „{WORK_TRACK_IN_STATUS[readme]}”"
        )
        for gate in passed_full_gates():
            assert re.search(rf"\b{gate}\b", status), f"{readme}: status nie wymienia bramki {gate}"
        return
    following = next_stage(last)
    if following is None:
        # Wszystkie etapy ścieżki pracy ✅ (po E12b): README mówi to wprost zamiast
        # wskazywać następny etap.
        marker = END_OF_WORK_TRACK[readme]
        assert f"**{marker}**" in text, f"{readme}: brak informacji „{marker}”"
    else:
        assert f"**{following}**" in text, f"{readme}: brak następnego etapu {following}"


WORK_TRACK_IN_STATUS = {
    "README.md": "complete in the thesis track",
    "README.pl.md": "zakończone w ścieżce pracy",
}


def passed_full_gates() -> list[str]:
    """Pełne bramki (bez sufiksu p) od G4 z plikiem dowodu, np. G19a; G0–G3 są w „E0–E3”."""
    return sorted(
        m.group(1)
        for p in (ROOT / "docs/gates").glob("G*.passed.json")
        if (m := re.fullmatch(r"(G(\d+)[a-c]?)\.passed\.json", p.name)) and int(m.group(2)) >= 4
    )


PRODUCT_TRACK = {
    "README.md": "product track",
    "README.pl.md": "ścieżka produktu",
}

END_OF_WORK_TRACK = {
    "README.md": "thesis track complete",
    "README.pl.md": "ścieżka pracy zakończona",
}


def track() -> str:
    doc = yaml.safe_load((ROOT / "gates/requirements.yaml").read_text("utf-8"))
    return str(doc["sciezka"])


def next_stage(last: int) -> str | None:
    """Następny etap po ostatniej zaliczonej bramce. Ścieżka pracy (ADR-0008): pierwszy etap
    z tabeli „Kolejność prac” w roadmapie, który nie jest ✅ (etapy odłożone do produktu, np.
    E10 po E9, nie są w tabeli), albo None, gdy wszystkie są ✅; ścieżka produktu: kolejny
    numer (nieużywane od ADR-0013: test statusu sprawdza wtedy znacznik ścieżki produktu)."""
    if track() != "praca":
        return f"E{last + 1}"
    roadmap = (ROOT / "docs/dokumentacja/roadmapa.md").read_text("utf-8")
    table = roadmap[roadmap.index("## Kolejność prac") :]
    # Wiersze rozszerzenia 07.12.2026 mają etap z „+” (np. E8+: SHAP w E8, ADR-0008 „Zmiany”).
    rows = re.findall(r"^\| \d+ +\| (E\d+[a-z]?\+?) +\|.*\| ([^|]*?) *\|$", table, re.M)
    assert rows, "brak tabeli „Kolejność prac” w roadmapie"
    return next((stage for stage, status in rows if not status.startswith("✅")), None)


def test_next_stage_follows_work_order() -> None:
    """Po E9 w ścieżce pracy następny jest E11 (E10 odłożony), nie E10."""
    if track() == "praca" and last_passed_gate() == 9:
        assert next_stage(9) == "E11"
