"""Testy gate-guard i gate_pass: dowód bramki nie może zostać przyjęty na słowo."""

import hashlib
import itertools
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import cast

import gate_guard
import gate_pass
import pytest
import yaml

COMMIT = "c7e95c1c2c97cb0f5ebe4d1343438f2694df66b9"
GOOD_RUN: dict[str, object] = {
    "event": "push",
    "head_branch": "main",
    "conclusion": "success",
    "path": ".github/workflows/ci.yml",
    "head_sha": COMMIT,
    "repository": {"full_name": "o/r"},
    "head_repository": {"full_name": "o/r"},
}
JOB = "8 bramka G1 (ubuntu-latest)"
PROOF: dict[str, object] = {"gate": "G1", "type": "ci", "run_id": 1, "commit": COMMIT, "job": JOB}


def fake_github(run: dict[str, object], job_ok: bool = True) -> Callable[[str], dict[str, object]]:
    def get(path: str) -> dict[str, object]:
        if "/jobs?per_page=100&page=" in path:
            return {"jobs": [{"name": JOB, "conclusion": "success" if job_ok else "failure"}]}
        return run

    return get


@pytest.fixture(autouse=True)
def commit_in_history(monkeypatch: pytest.MonkeyPatch) -> None:
    class Ok:
        returncode = 0

    def ok(*_args: str) -> Ok:
        return Ok()

    monkeypatch.setattr(gate_guard, "git", ok)


def test_valid_ci_proof(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate_guard, "github_get", fake_github(GOOD_RUN))
    assert gate_guard.verify_ci("G1", PROOF, "o/r", "origin/main") == []


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("event", "pull_request"),
        ("head_branch", "feat/x"),
        ("conclusion", "failure"),
        ("path", ".github/workflows/inne.yml"),
        ("head_sha", "0" * 40),
    ],
)
def test_ci_proof_from_wrong_run_rejected(
    monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    run: dict[str, object] = {**GOOD_RUN, key: value}
    monkeypatch.setattr(gate_guard, "github_get", fake_github(run))
    assert any(key in p for p in gate_guard.verify_ci("G1", PROOF, "o/r", "origin/main"))


def test_ci_proof_with_red_gate_job_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate_guard, "github_get", fake_github(GOOD_RUN, job_ok=False))
    assert any("brak zielonego joba" in p for p in gate_guard.verify_ci("G1", PROOF, "o/r", "x"))


def test_ci_proof_commit_outside_main_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    class No:
        returncode = 1

    def no(*_args: str) -> No:
        return No()

    monkeypatch.setattr(gate_guard, "git", no)
    assert "nie należy do historii" in gate_guard.verify_ci("G1", PROOF, "o/r", "origin/main")[0]


def test_local_proof_only_for_local_gate() -> None:
    summary = "== G1 (local): 17 PASS, 0 FAIL, 0 SKIP =="
    g1: dict[str, object] = {"commit": COMMIT, "summary": summary}
    found = gate_guard.verify_local("G1", g1, "origin/main")
    assert "tylko dla bramki" in found[0]
    ok: dict[str, object] = {
        "commit": COMMIT,
        "summary": "== G0 (local): 2 PASS, 0 FAIL, 0 SKIP ==",
    }
    assert gate_guard.verify_local("G0", ok, "origin/main") == []
    bad: dict[str, object] = {
        "commit": COMMIT,
        "summary": "== G0 (local): 1 PASS, 1 FAIL, 0 SKIP ==",
    }
    assert gate_guard.verify_local("G0", bad, "origin/main") != []


def test_labels_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    def passed(*_args: str) -> list[str]:
        return []

    monkeypatch.setattr(gate_guard, "check_gate", passed)
    assert gate_guard.main(["g", "--labels", "E2"]) == 0
    assert gate_guard.main(["g", "--labels", "dependencies"]) == 0
    assert gate_guard.main(["g", "--labels", "task"]) == 1
    assert gate_guard.main(["g", "--labels", "E99"]) == 1


def test_labels_read_from_api_not_event(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Zdarzenie `opened` z `gh pr create --label` ma jeszcze puste etykiety; liczy się stan z API.
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": 18, "labels": []}}), "utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    asked: list[str] = []

    def api(path: str) -> dict[str, object]:
        asked.append(path)
        return {"labels": [{"name": "E2"}]}

    def passed(*_args: str) -> list[str]:
        return []

    monkeypatch.setattr(gate_guard, "github_get", api)
    monkeypatch.setattr(gate_guard, "check_gate", passed)
    assert gate_guard.main(["g"]) == 0
    assert asked == ["repos/o/r/pulls/18"]


def test_labels_removed_in_api_make_guard_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Odwrotnie: zdarzenie ma etykietę, ale w chwili uruchomienia już jej nie ma.
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps({"pull_request": {"number": 7, "labels": [{"name": "E2"}]}}), "utf-8"
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))

    def api(_path: str) -> dict[str, object]:
        return {"labels": []}

    monkeypatch.setattr(gate_guard, "github_get", api)
    assert gate_guard.main(["g"]) == 1


def test_workflow_has_no_opened_trigger_and_no_cancellation() -> None:
    wf = yaml.safe_load((gate_guard.ROOT / ".github/workflows/gate-guard.yml").read_text("utf-8"))
    for event in wf[True]:  # PyYAML czyta klucz `on` jako True
        triggers = wf[True][event]["types"]
        assert "opened" not in triggers
        assert {"synchronize", "labeled", "unlabeled", "reopened"} <= set(triggers)
    assert set(wf[True]) == {"pull_request_target"}, "tylko pull_request_target (PR 10b)"
    assert "concurrency" not in wf
    assert wf["permissions"].get("pull-requests") == "read"


def test_workflow_never_runs_pr_code_with_target_trigger() -> None:
    # pull_request_target jest bezpieczny tylko bez kodu z PR i bez uprawnień do zapisu.
    wf = yaml.safe_load((gate_guard.ROOT / ".github/workflows/gate-guard.yml").read_text("utf-8"))
    assert set(wf["permissions"].values()) == {"read"}
    for job in wf["jobs"].values():
        assert "permissions" not in job
        for step in job["steps"]:
            if str(step.get("uses", "")).startswith("actions/checkout@"):
                assert "ref" not in step.get("with", {}), "checkout kodu z PR"
                assert step["with"]["persist-credentials"] is False
            text = yaml.safe_dump(step)
            assert "secrets." not in text
            assert "github.event.pull_request.head" not in text


def stage_labels() -> list[str]:
    setup = (gate_guard.ROOT / "scripts" / "github-setup.sh").read_text(encoding="utf-8")
    labels = next(line for line in setup.splitlines() if line.startswith("for l in E0"))
    return labels.split(" in ", 1)[1].split(";")[0].split()


def test_requirements_cover_every_stage_label() -> None:
    reqs = gate_guard.requirements()
    # Pełna roadmapa: każda etykieta etapu ma wpis w mapie produktu.
    assert set(stage_labels()) == set(reqs.maps["produkt"])
    # Ścieżka pracy: tylko etapy z tabeli „Kolejność prac” (ADR-0008) i zaliczone E0 do E3.
    assert set(reqs.maps["praca"]) <= set(stage_labels())


# Rozszerzenie 07.12.2026 (ADR-0008 „Zmiany”, roadmapa R2): E10 (część LLM, G10p) i E12c (panel).
# Mózg AI (ADR-0012, decyzja M11; tabela „Ścieżka Mózgu AI”): pełne bramki w obu mapach.
MOZG_AI = {
    "E20a": ["G19a"],
    "E20b": ["G20a"],  # pełne od dowodu G20a (24.12.2026; wcześniej przejściowo [G19a], M51)
    "E20c": ["G20b"],  # pełne od dowodu G20b (24.12.2026; wcześniej przejściowo [G19a], M51)
    "E21c": ["G21b"],
}
WORK_STAGES = {
    *("E0", "E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9", "E10", "E11"),
    *("E12a", "E12b", "E12c", "E12d"),
    # Ścieżka sygnałów (ADR-0011, 13.12.2026, roadmapa S1 i S2).
    *("E19a", "E19b", "E19c"),
    # Mózg AI (ADR-0012, decyzja M11): w obu mapach, bo aktywna jest `produkt`.
    *MOZG_AI,
    # wpisy przejściowe ADR-0014 (D1 i D3), też w obu mapach
    *("E21a", "E21b"),
}


# Powrót do ścieżki produktu (ADR-0013, 16.12.2026): aktywna mapa `produkt`. Reguła
# przejściowa: etykiety trwających rozmów (E19, Mózg AI, interfejs E12d) wymagają zaliczonej
# pełnej bramki, która przechodnio poświadcza ich bramki pracy z mapy `praca`; docelowe wpisy
# w komentarzu `gates/requirements.yaml`. Od 20.12.2026 (reguła przyspieszenia) przejściowe są
# też etapy E5–E13 i E15–E18; pełne zostają E4, E6, E12a i E14a–E14c.
TRANSITIONAL = {
    "E11": ["G19a"],  # pełne: G5, G9 (G19a wymagała G9p, G11p; G11p: G5p, G9p)
    "E12d": ["G19b"],  # pełne: G6, G9, G10, G11 (G19b wymagała G12p3; G12p3: G6p2, G12p, G12p2)
    "E19a": ["G19a"],  # pełne: G9, G11
    "E19b": ["G19a", "G19b"],  # pełne: G12, G19a
    # Mózg AI, ADR-0014 D1 (zgoda właściciela 23.12.2026: M4 bez czekania na G20c)
    "E21a": ["G19a"],  # pełne: G20c
    # D3 (zgoda właściciela 24.12.2026: zespół agentów i ekran bez czekania na dowód przewagi)
    "E21b": ["G19a"],  # pełne: G21a
    # Reguła przyspieszenia (ADR-0013 „Zmiany” 20.12.2026, decyzja właściciela „nie czekamy az
    # jakies bramki sie zrobia”): start rozmów 03–11 bez czekania na pełne bramki poprzednich
    # etapów; kryteria pełnych bramek bez zmian, E14a–E14c (bot) pełne.
    "E5": ["G19a"],
    "E7": ["G19a"],
    "E8": ["G19a"],
    "E9": ["G19a"],
    "E10": ["G19a"],
    "E10a": ["G19a"],
    "E11a": ["G19a"],
    "E12b": ["G6", "G19b"],
    "E12c": ["G6", "G19b"],
    "E13": ["G6", "G19b"],
    "E15": ["G6", "G19b"],
    "E16": ["G6", "G19b"],
    "E17": ["G6", "G19b"],
    "E18": ["G6", "G19b"],
}
# Wpisy docelowe (pełne bramki), do których wraca każdy wpis przejściowy (ADR-0013 pkt 4).
TARGET = {
    "E11": ["G5", "G9"],
    "E12d": ["G6", "G9", "G10", "G11"],
    "E19a": ["G9", "G11"],
    "E19b": ["G12", "G19a"],
    "E21a": ["G20c"],
    "E21b": ["G21a"],
    "E5": ["G4"],
    "E7": ["G5"],
    "E8": ["G5", "G7"],
    "E9": ["G7", "G8"],
    "E10": ["G4"],
    "E10a": ["G10", "G7", "G5"],
    "E11a": ["G9", "G11"],
    "E12b": ["G6", "G9", "G10", "G11"],
    "E12c": ["G6", "G9", "G10", "G11"],
    "E13": ["G9", "G6", "G12"],
    "E15": ["G12", "G13", "G14b"],
    "E16": ["G15"],
    "E17": ["G16"],
    "E18": ["G16", "G13", "G11a"],
}
FULL_PRODUCT = {
    "E0": [],
    "E1": ["G0"],
    "E2": ["G1"],
    "E3": ["G2"],
    "E4": ["G3"],
    "E6": ["G2", "G3"],
    "E12a": ["G2"],
    "E14a": ["G9", "G11", "G12"],
    "E14b": ["G14a", "G3"],
    "E14c": ["G14b", "G15"],
    "E19c": ["G19a"],
    **MOZG_AI,
}


def test_mozg_ai_entries_are_identical_in_both_maps() -> None:
    """Wpis tylko w `praca` dawałby „etap należy do ścieżki praca” (decyzja M11)."""
    reqs = gate_guard.requirements()
    for stage, gates in MOZG_AI.items():
        assert reqs.maps["praca"][stage] == gates, stage
        assert reqs.maps["produkt"][stage] == gates, stage
    for stage in ("E21a", "E21b"):  # przejściowe (ADR-0014, D1 i D3): ten sam wpis w obu mapach
        assert reqs.maps["praca"][stage] == reqs.maps["produkt"][stage] == ["G19a"], stage


def test_repo_requirements_follow_adr_0013() -> None:
    """Przełącznik na ścieżkę produktu z regułą przejściową (ADR-0013 pkt 4)."""
    reqs = gate_guard.requirements()
    assert reqs.track == "produkt"
    produkt = reqs.maps["produkt"]
    for stage, gates in TRANSITIONAL.items():
        assert produkt[stage] == gates, stage
        # „Dziś spełnione”: każda bramka przejściowa ma plik dowodu w repo (pełną weryfikację
        # dowodu robi gate_guard w CI).
        for gate in gates:
            assert (gate_guard.ROOT / "docs/gates" / f"{gate}.passed.json").is_file(), gate
    for stage, gates in FULL_PRODUCT.items():
        assert produkt[stage] == gates, stage
    assert set(produkt) == {*TRANSITIONAL, *FULL_PRODUCT}
    assert set(TARGET) == set(TRANSITIONAL)


def test_mozg_ai_full_labels_need_their_step_gates(monkeypatch: pytest.MonkeyPatch) -> None:
    """E20b wymaga dokładnie G20a, a E20c dokładnie G20b (pełne wpisy od 24.12.2026, koniec
    wyjątku M51; recenzja G20a, uwaga 6): z dowodem przechodzą, bez niego są czerwone."""
    passed: set[str] = set()

    def only_passed(gate: str, *_args: str) -> list[str]:
        return [] if gate in passed else ["brak dowodu"]

    monkeypatch.setattr(gate_guard, "check_gate", only_passed)
    for label, gate in (("E20b", "G20a"), ("E20c", "G20b")):
        passed.clear()
        passed.update({"G19a", "G19b", "G20a", "G20b"} - {gate})
        assert gate_guard.main(["g", "--labels", label]) == 1, label
        passed.add(gate)
        assert gate_guard.main(["g", "--labels", label]) == 0, label


def test_transitional_entries_end_when_targets_pass() -> None:
    """Wpis przejściowy nie może zostać dłużej niż trzeba: gdy wszystkie pełne bramki docelowe
    mają dowód w repo, test pada i przypomina o powrocie do pełnego wpisu (ADR-0013 pkt 4)."""
    produkt = gate_guard.requirements().maps["produkt"]
    for stage, target in TARGET.items():
        done = all((gate_guard.ROOT / "docs/gates" / f"{g}.passed.json").is_file() for g in target)
        if done:
            assert produkt[stage] == target, (
                f"{stage}: pełne bramki {target} mają dowód, wróć z wpisu przejściowego "
                f"{produkt[stage]} do pełnego (ADR-0013 pkt 4, docs/produkt/koordynacja.md)"
            )


def test_targets_differ_from_transitional_entries() -> None:
    """Wpis docelowy równy przejściowemu wyłączałby test końca wpisu (recenzja M51, uwaga 1)."""
    for stage, target in TARGET.items():
        assert target != TRANSITIONAL[stage], stage


def _mozg_ai_table() -> dict[str, list[str]]:
    """Etykieta → bramki z kolumny „Zależności” tabeli „Ścieżka Mózgu AI” (kroki M1–M6)."""
    text = (gate_guard.ROOT / "docs/dokumentacja/roadmapa.md").read_text(encoding="utf-8")
    table: dict[str, list[str]] = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")]
        is_step = len(cells) > 4 and re.fullmatch(r"M[1-6]", cells[1]) is not None
        if is_step and cells[2].startswith("E2"):
            # bramki przed nawiasem i plusem: „G20a (przejściowo G19a, decyzja M51)” → [G20a];
            # „G21b + rodzina po części ekonomicznej G20c” → [G21b] (warunek rodziny)
            full = re.split(r"[(+]", cells[3])[0]
            table[cells[2]] = re.findall(r"G\d+[a-z]?", full)
    return table


def test_mozg_ai_full_entries_follow_roadmap_table() -> None:
    """Pełne wpisy Mózgu AI (w mapie albo docelowe po M51) = zależności z tabeli roadmapy."""
    table = _mozg_ai_table()
    assert set(table) == {"E20a", "E20b", "E20c", "E21a", "E21b", "E21c"}
    for stage, gates in table.items():
        assert {**MOZG_AI, **TARGET}[stage] == gates, stage


MOZG_AI_ORDER = ("G19a", "G20a", "G20b", "G20c", "G21a", "G21b", "G21c")


def test_mozg_ai_gate_proofs_follow_step_order() -> None:
    """M51 i ADR-0014 pozwalają pisać kod M2–M5 przed bramką, ale nie zaliczać poza kolejnością:
    dowód bramki kroku wymaga dowodu bramki poprzedniego, zapisanego nie później
    (recenzja M51, uwaga 2)."""

    def recorded(gate: str) -> str | None:
        path = gate_guard.ROOT / "docs/gates" / f"{gate}.passed.json"
        return str(json.loads(path.read_text())["recorded_at"]) if path.is_file() else None

    for earlier, later in itertools.pairwise(MOZG_AI_ORDER):
        later_at = recorded(later)
        if later_at is None:
            continue
        earlier_at = recorded(earlier)
        assert earlier_at is not None, f"{later} ma dowód przed {earlier}"
        assert earlier_at <= later_at, (earlier, later)


# Pełna bramka, którą zalicza etap (do testu kolejności zaliczania; E17 ma mini-bramki, a E12d
# to poprawki sceny w ramach E12, więc nie mają tu wpisu).
STAGE_GATE = {
    "E5": "G5",
    "E7": "G7",
    "E8": "G8",
    "E9": "G9",
    "E10": "G10",
    "E10a": "G10a",
    "E11": "G11",
    "E11a": "G11a",
    "E12b": "G12",
    "E12c": "G12",
    "E13": "G13",
    "E15": "G15",
    "E16": "G16",
    "E18": "G18",
}


def test_stage_gate_not_before_its_targets() -> None:
    """Reguła przyspieszenia otwiera start etapów, nie kolejność zaliczania: dowód pełnej bramki
    etapu może powstać dopiero po dowodach bramek z jego pełnego wpisu (recenzja przyspieszenia,
    R1). gate_pass.py nie czyta map, więc pilnuje tego ten test."""
    docs = gate_guard.ROOT / "docs/gates"

    def recorded(gate: str) -> str:
        return str(json.loads((docs / f"{gate}.passed.json").read_text())["recorded_at"])

    assert set(STAGE_GATE) <= set(TARGET)
    for stage, own in STAGE_GATE.items():
        if not (docs / f"{own}.passed.json").is_file():
            continue
        for dep in TARGET[stage]:
            assert (docs / f"{dep}.passed.json").is_file(), (stage, own, dep)
            assert recorded(dep) <= recorded(own), (stage, own, dep)


def test_transitional_gate_followed_the_work_gates_of_its_stage() -> None:
    """Bramka przejściowa poświadcza bramki pracy etapu: każda bramka pracy z mapy `praca`
    tego etapu ma dowód zapisany nie później niż dowód bramki przejściowej. Dla E21a i E21b
    (ADR-0014) test jest trywialny (w `praca` też [G19a]): ich wpis uzasadnia zgoda
    właściciela, nie poświadczenie bramek pracy (tak samo było z E20b i E20c, decyzja M51,
    do dowodów G20a i G20b)."""
    reqs = gate_guard.requirements()

    def recorded(gate: str) -> str:
        proof = json.loads((gate_guard.ROOT / "docs/gates" / f"{gate}.passed.json").read_text())
        return str(proof["recorded_at"])

    for stage, gates in TRANSITIONAL.items():
        latest = max(recorded(g) for g in gates)
        # Etapy bez wpisu w mapie `praca` (E10a, E11a, E13, E15–E18: odłożone do produktu) nie
        # mają bramek pracy do poświadczenia.
        for work_gate in reqs.maps["praca"].get(stage, []):
            assert recorded(work_gate) <= latest, (stage, work_gate)


def test_repo_requirements_follow_adr_0008() -> None:
    reqs = gate_guard.requirements()
    assert set(reqs.maps["praca"]) == WORK_STAGES
    for stage in ("E10a", "E11a", "E13", "E14a", "E14b", "E14c", "E15", "E16", "E18"):
        assert stage not in reqs.maps["praca"], stage
    # E5 w ścieżce pracy wymaga bramki pracy G4p, w produkcie pełnej G4 (do jej dowodu G19a).
    assert reqs.maps["praca"]["E5"] == ["G4p"]
    assert reqs.maps["produkt"]["E5"] == ["G19a"]  # przyspieszenie 20.12.2026; pełne: G4
    assert reqs.maps["praca"]["E12b"] == ["G6p", "G9p", "G11p"]
    # Rozszerzenie 07.12.2026: LLM po SHAP i ocenie E9; panel po zaliczonych bramkach pracy,
    # bez G6p2 i G10p (zamykają się z panelem i po kluczu właściciela, roadmapa R2).
    assert reqs.maps["praca"]["E10"] == ["G8p2", "G9p"]
    assert reqs.maps["praca"]["E12c"] == ["G6p", "G8p2", "G9p", "G11p", "G12p"]
    # E12d (frontend kinowy, ADR-0010): scena zastępuje panel (G12p, G12p2) i przebudowuje
    # UI logowania, którego Playwright jest w G6p2 (recenzja E12d, ustalenie 1).
    assert reqs.maps["praca"]["E12d"] == ["G6p2", "G12p", "G12p2"]
    # Mapa `produkt` dla E12d: reguła przejściowa (ADR-0013), test wyżej.
    assert reqs.maps["praca"]["E8"] == ["G5p", "G7p"]
    assert reqs.maps["praca"]["E6"] == ["G2", "G3"]
    # Ścieżka sygnałów (ADR-0011): silnik po fuzji i backteście, strona po scenie kinowej.
    assert reqs.maps["praca"]["E19a"] == ["G9p", "G11p"]
    assert reqs.maps["praca"]["E19b"] == ["G12p3", "G19a"]
    assert reqs.maps["praca"]["E19c"] == ["G19a"]
    for gates in reqs.maps["produkt"].values():
        assert not any(gate_guard.WORK_GATE_RE.fullmatch(g) for g in gates), gates


GOOD_REQS = """
sciezka: praca
praca:
  E4: [G3]
  E5: [G4p]
produkt:
  E4: [G3]
  E5: [G4]
  E10: [G4]
"""


def write_reqs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    (tmp_path / "gates").mkdir(exist_ok=True)
    (tmp_path / "gates" / "requirements.yaml").write_text(text, encoding="utf-8")
    monkeypatch.setattr(gate_guard, "ROOT", tmp_path)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (GOOD_REQS.replace("sciezka: praca", "sciezka: obie"), "sciezka musi"),
        (GOOD_REQS.replace("sciezka: praca\n", ""), "dokładnie klucze"),
        (GOOD_REQS + "inna: {E1: []}\n", "dokładnie klucze"),
        (GOOD_REQS.replace("  E5: [G4]", "  E5: [G4p]"), "bramka pracy G4p niedozwolona"),
        (GOOD_REQS.replace("  E5: [G4]", "  E5: [G4p2]"), "bramka pracy G4p2 niedozwolona"),
        (GOOD_REQS.replace("  E5: [G4p]", "  E5: [G4p1]"), "niepoprawna bramka"),
        (GOOD_REQS.replace("  E5: [G4p]", "  E5: [G4x]"), "niepoprawna bramka"),
        (GOOD_REQS.replace("  E5: [G4p]", "  E5: [../G4]"), "niepoprawna bramka"),
        (GOOD_REQS.replace("  E5: [G4p]", "  X5: [G4p]"), "niepoprawny etap"),
        (GOOD_REQS.replace("  E5: [G4p]", "  E5: G4p"), "oczekiwano listy"),
        ("sciezka: praca\npraca: {}\nprodukt: {E1: []}\n", "niepustą mapą"),
        ("- E1\n", "oczekiwano mapy"),
        (GOOD_REQS.replace("  E5: [G4]", "  E5: [G4]\n  E5: []"), "powtórzone klucze"),
        (GOOD_REQS + "sciezka: produkt\n", "powtórzone klucze"),
    ],
)
def test_bad_requirements_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str, message: str
) -> None:
    write_reqs(tmp_path, monkeypatch, text)
    with pytest.raises(ValueError, match=message):
        gate_guard.requirements()


def checked_gates(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    def record(gate: str, *_args: str) -> list[str]:
        seen.append(gate)
        return []

    monkeypatch.setattr(gate_guard, "check_gate", record)
    return seen


def test_active_track_selects_required_gates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = checked_gates(monkeypatch)
    write_reqs(tmp_path, monkeypatch, GOOD_REQS)
    assert gate_guard.main(["g", "--labels", "E5"]) == 0
    assert seen == ["G4p"]
    seen.clear()
    write_reqs(tmp_path, monkeypatch, GOOD_REQS.replace("sciezka: praca", "sciezka: produkt"))
    assert gate_guard.main(["g", "--labels", "E5"]) == 0
    assert seen == ["G4"], "w produkcie bramka pracy nie zastępuje pełnej"


def test_deferred_stage_rejected_in_work_track(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = checked_gates(monkeypatch)
    write_reqs(tmp_path, monkeypatch, GOOD_REQS)
    assert gate_guard.main(["g", "--labels", "E10"]) == 1
    assert "należy do ścieżki produkt" in capsys.readouterr().out
    # Dwie etykiety: etap odłożony nie przejdzie obok dozwolonego.
    assert gate_guard.main(["g", "--labels", "E4", "E10"]) == 1
    assert seen == ["G3"]
    write_reqs(tmp_path, monkeypatch, GOOD_REQS.replace("sciezka: praca", "sciezka: produkt"))
    assert gate_guard.main(["g", "--labels", "E10"]) == 0


def test_work_gate_proof_must_name_that_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dowód pełnej G4 nie zalicza G4p i odwrotnie (pole `gate` w pliku dowodu)."""

    class Shown:
        returncode = 0
        stdout = json.dumps({**PROOF, "gate": "G4"})

    def show(*_args: str) -> Shown:
        return Shown()

    monkeypatch.setattr(gate_guard, "git", show)
    assert "innej bramki" in str(gate_guard.load_proof("G4p", "origin/main"))


def test_work_gate_rejects_local_proof(monkeypatch: pytest.MonkeyPatch) -> None:
    proof: dict[str, object] = {
        "gate": "G4p",
        "type": "local",
        "summary": "== G4p (local): 1 PASS, 0 FAIL, 0 SKIP ==",
    }

    def load(*_args: str) -> dict[str, object]:
        return proof

    def no_evidence(*_args: str) -> None:
        return None

    monkeypatch.setattr(gate_guard, "load_proof", load)
    monkeypatch.setattr(gate_guard, "gate_evidence", no_evidence)
    assert "ci albo mixed" in gate_guard.check_gate("G4p", "o/r", "origin/main")[0]


def test_work_gate_names_in_reports() -> None:
    assert gate_guard.GATE_RE.fullmatch("G4p")
    assert gate_guard.GATE_RE.fullmatch("G14a")
    assert not gate_guard.GATE_RE.fullmatch("G4pp")
    assert not gate_guard.GATE_RE.fullmatch("G4q")
    # Druga bramka pracy etapu (rozszerzenie 07.12.2026, roadmapa R1): G8p2, G12p2.
    for good in ("G8p2", "G12p2", "G6p9", "G14ap2"):
        assert gate_guard.GATE_RE.fullmatch(good), good
        assert gate_guard.WORK_GATE_RE.fullmatch(good), good
    for bad in ("G8p0", "G8p1", "G8p10", "G8pp2", "G8p2p", "G8a2", "G8 p2"):
        assert not gate_guard.GATE_RE.fullmatch(bad), bad
    assert not gate_guard.WORK_GATE_RE.fullmatch("G8")
    assert gate_guard.LOCAL_SUMMARY_RE.fullmatch("== G8p2 (local): 3 PASS, 0 FAIL, 0 SKIP ==")
    assert gate_pass.HEADER_RE.fullmatch(
        "Bramka G12p2 (E12) | commit abc1234 | 20261207T000000Z | local"
    )
    assert gate_guard.LOCAL_SUMMARY_RE.fullmatch("== G4p (local): 3 PASS, 0 FAIL, 0 SKIP ==")
    assert gate_pass.SUMMARY_RE.fullmatch("== G4p (local): 3 PASS, 0 FAIL, 0 SKIP ==")
    assert gate_pass.HEADER_RE.fullmatch(
        "Bramka G4p (E4) | commit abc1234 | 20261201T000000Z | local"
    )


@pytest.mark.parametrize("nr", ["../x", "4q", "4 ", "x", "8p1", "8p10", "8p2/../x"])
def test_gate_pass_rejects_bad_gate_number(nr: str) -> None:
    with pytest.raises(SystemExit, match="niepoprawny numer bramki"):
        gate_pass.main(["p", nr, "--run", "1"])


def test_gate_pass_local_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*_args: str) -> str:
        return COMMIT

    monkeypatch.setattr(gate_pass, "run", fake_run)
    report = tmp_path / "G0.log"
    report.write_text(
        "Bramka G0 (E0) | commit c7e95c1 | 20261122T140000Z | local\n"
        "== G0 (local): 2 PASS, 0 FAIL, 0 SKIP ==\n",
        encoding="utf-8",
    )
    proof = gate_pass.local_proof("G0", report)
    assert proof["commit"] == COMMIT
    assert proof["summary"] == "== G0 (local): 2 PASS, 0 FAIL, 0 SKIP =="
    red = tmp_path / "red.log"
    red.write_text(
        "Bramka G0 (E0) | commit c7e95c1 | 20261122T140000Z | local\n"
        "== G0 (local): 1 PASS, 1 FAIL, 0 SKIP ==\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit):
        gate_pass.local_proof("G0", red)


def test_repo_g1_proof_is_well_formed() -> None:
    proof = json.loads((gate_guard.ROOT / "docs" / "gates" / "G1.passed.json").read_text("utf-8"))
    assert proof["type"] == "ci"
    assert proof["job"] == JOB
    assert (
        yaml.safe_load((gate_guard.ROOT / "gates" / "G0.yaml").read_text("utf-8"))["gate"] == "G0"
    )


@pytest.mark.parametrize("job", ["1 lint", "8 bramka G1 (macos-15)", "8 bramka G2 (ubuntu-latest)"])
def test_ci_proof_with_other_job_rejected(monkeypatch: pytest.MonkeyPatch, job: str) -> None:
    # Recenzja PR 3: job bramki ma continue-on-error, przebieg jest zielony także z czerwoną
    # bramką, więc dowód nie może wskazać dowolnego zielonego joba (np. lint albo macOS).
    monkeypatch.setattr(gate_guard, "github_get", fake_github(GOOD_RUN))
    found = gate_guard.verify_ci("G1", {**PROOF, "job": job}, "o/r", "origin/main")
    assert any("job dowodu musi być „8 bramka G1 (ubuntu-latest)”" in p for p in found), found


# --- Kolizje nazw G8p ↔ G8p2 (recenzja rozszerzenia 07.12.2026, ustalenie 3) -------------


@pytest.mark.parametrize(("wanted", "stored"), [("G8p2", "G8p"), ("G8p", "G8p2"), ("G6p2", "G6p")])
def test_second_work_gate_proof_must_name_that_gate(
    monkeypatch: pytest.MonkeyPatch, wanted: str, stored: str
) -> None:
    class Shown:
        returncode = 0
        stdout = json.dumps({**PROOF, "gate": stored})

    def show(*_args: str) -> Shown:
        return Shown()

    monkeypatch.setattr(gate_guard, "git", show)
    assert "innej bramki" in str(gate_guard.load_proof(wanted, "origin/main"))


@pytest.mark.parametrize(
    ("gate", "job"),
    [("G8p2", "8 bramka G8p (ubuntu-latest)"), ("G8p", "8 bramka G8p2 (ubuntu-latest)")],
)
def test_ci_proof_of_sibling_gate_job_rejected(
    monkeypatch: pytest.MonkeyPatch, gate: str, job: str
) -> None:
    def get(path: str) -> dict[str, object]:
        if "/jobs?per_page=100&page=" in path:
            return {"jobs": [{"name": job, "conclusion": "success"}]}
        return GOOD_RUN

    monkeypatch.setattr(gate_guard, "github_get", get)
    proof = {**PROOF, "gate": gate, "job": job}
    found = gate_guard.verify_ci(gate, proof, "o/r", "origin/main")
    assert any(f"job dowodu musi być „8 bramka {gate} (ubuntu-latest)”" in p for p in found), found


def test_gate_pass_local_report_of_sibling_gate_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(*_args: str) -> str:
        return COMMIT

    monkeypatch.setattr(gate_pass, "run", fake_run)
    report = tmp_path / "G8p2.log"
    report.write_text(
        "Bramka G8p2 (E8) | commit c7e95c1 | 20261207T140000Z | local\n"
        "== G8p2 (local): 5 PASS, 0 FAIL, 0 SKIP ==\n",
        encoding="utf-8",
    )
    assert gate_pass.local_proof("G8p2", report)["summary"] == (
        "== G8p2 (local): 5 PASS, 0 FAIL, 0 SKIP =="
    )
    with pytest.raises(SystemExit):
        gate_pass.local_proof("G8p", report)


def test_g10p_requires_mixed_proof() -> None:
    """G10p ma część staging (uruchomienie na prawdziwym modelu): tylko dowód mixed
    (recenzja rozszerzenia, ustalenie 1)."""
    ev = gate_guard.gate_evidence("G10p")
    assert ev is not None
    assert ev["workflows"]["llm-eval"]["workflow"] == ".github/workflows/llm-eval.yml"


def test_stage_label_phases_a_to_d() -> None:
    """E12d (ADR-0010) jest etykietą etapu; faza spoza a–d, wielka litera i sufiks bramki nie."""
    for label in ("E2", "E12a", "E12c", "E12d", "E14c"):
        assert gate_guard.STAGE_RE.fullmatch(label), label
    for label in ("E12e", "E12D", "E12dd", "E12p", "e12d", "E12d ", "G12p3"):
        assert not gate_guard.STAGE_RE.fullmatch(label), label


def test_e12d_label_requires_g19b_in_product_track(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ścieżka produktu (ADR-0013): PR z etykietą E12d sprawdza dokładnie G19b (reguła
    przejściowa; w ścieżce pracy były to G6p2, G12p, G12p2); brak dowodu = czerwony."""
    asked: list[str] = []

    def missing_g19b(gate: str, *_args: str) -> list[str]:
        asked.append(gate)
        return ["brak dowodu"] if gate == "G19b" else []

    monkeypatch.setattr(gate_guard, "check_gate", missing_g19b)
    assert gate_guard.main(["g", "--labels", "E12d"]) == 1
    assert asked == ["G19b"]
    assert gate_guard.main(["g", "--labels", "E12e"]) == 1


def test_open_track_labels_pass_with_transitional_gates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Etykiety otwartych PR-ów E19 i Mózgu AI (E11) oraz E19a–c przechodzą, gdy G19a i G19b
    mają dowód (ADR-0013 pkt 4); od reguły przyspieszenia (20.12.2026) także etapy produktu
    E5–E13 i E15–E18, gdy mają dowód G19a albo G6 i G19b. Bot (E14a–c) zostaje przy pełnych
    bramkach, a bez dowodu bramki przejściowej etap jest czerwony."""
    passed = {"G19a", "G19b", "G3", "G2", "G6"}

    def only_passed(gate: str, *_args: str) -> list[str]:
        return [] if gate in passed else ["brak dowodu"]

    monkeypatch.setattr(gate_guard, "check_gate", only_passed)
    for label in ("E11", "E19a", "E19b", "E19c", "E12d", "E4", "E6"):
        assert gate_guard.main(["g", "--labels", label]) == 0, label
    for label in (
        "E5",
        "E7",
        "E8",
        "E9",
        "E10",
        "E10a",
        "E11a",
        "E12b",
        "E13",
        "E15",
        "E18",
        "E21a",
        "E21b",
    ):
        assert gate_guard.main(["g", "--labels", label]) == 0, label
    for label in ("E14a", "E14b", "E14c", "E21c"):  # bot i M6: pełne bramki
        assert gate_guard.main(["g", "--labels", label]) == 1, label
    # E20b i E20c od 24.12.2026 pełne: sam dowód G19a już nie wystarcza (koniec wyjątku M51).
    for label in ("E20b", "E20c"):
        assert gate_guard.main(["g", "--labels", label]) == 1, label
    passed.discard("G6")
    for label in ("E12b", "E13", "E16"):
        assert gate_guard.main(["g", "--labels", label]) == 1, label
    passed.discard("G19a")
    for label in ("E5", "E9", "E11a"):
        assert gate_guard.main(["g", "--labels", label]) == 1, label
    # Każdy wpis przejściowy: przechodzi przy wszystkich swoich bramkach i pada po usunięciu
    # dowolnej z nich (recenzja przyspieszenia, R6).
    for label, gates in TRANSITIONAL.items():
        passed.clear()
        passed.update(gates)
        assert gate_guard.main(["g", "--labels", label]) == 0, label
        for gate in gates:
            passed.clear()
            passed.update(set(gates) - {gate})
            assert gate_guard.main(["g", "--labels", label]) == 1, (label, gate)


def test_gate_names_are_ascii_only() -> None:
    assert not gate_guard.GATE_RE.fullmatch("G\u0668p2")
    assert not gate_guard.STAGE_RE.fullmatch("E\u0668")


@pytest.mark.parametrize("key", ["repository", "head_repository"])
def test_ci_proof_from_other_repository_rejected(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    run: dict[str, object] = {**GOOD_RUN, key: {"full_name": "atak/fork"}}
    monkeypatch.setattr(gate_guard, "github_get", fake_github(run))
    assert any(key in p for p in gate_guard.verify_ci("G1", PROOF, "o/r", "origin/main"))


# --- Dowód mixed (ADR-0007, punkt 5): próby obejścia muszą być odrzucone -------------------

REPO = "o/r"
WF = ".github/workflows/deploy-staging.yml"
WF2 = ".github/workflows/external-scan.yml"
G3_JOB = "8 bramka G3 (ubuntu-latest)"
REPORT_COMMIT = "b" * 40
REBUILD_LINE = r"== G3 rebuild \(local\): PASS, (?P<seconds>[0-9]+) s, 0 manual steps =="
EVIDENCE: dict[str, dict[str, dict[str, object]]] = {
    "workflows": {
        "deploy": {"workflow": WF, "job": "deploy", "events": ["push"]},
        "external-scan": {"workflow": WF2, "job": "external-scan", "events": ["schedule"]},
    },
    "local": {"rebuild": {"pass_line": REBUILD_LINE, "max_seconds": 1800}},
}
HEADER = f"Raport G3 rebuild | commit {REPORT_COMMIT} | 20261201T100000Z | local"
REPORT = (
    f"{HEADER}\nkrok: infrastruktura gotowa\n"
    "== G3 rebuild (local): PASS, 1234 s, 0 manual steps ==\n"
)
REPORT_PATH = "docs/gates/G3/rebuild-20261201T100000Z.log"


def wf_run(workflow: str, event: str, **changes: object) -> dict[str, object]:
    run: dict[str, object] = {
        "event": event,
        "head_branch": "main",
        "conclusion": "success",
        "path": workflow,
        "head_sha": "a" * 40,
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
    }
    run.update(changes)
    return run


def mixed_proof(report: str = REPORT, /, **changes: object) -> dict[str, object]:
    proof: dict[str, object] = {
        "gate": "G3",
        "type": "mixed",
        "ci": {"run_id": 1, "commit": COMMIT, "job": G3_JOB},
        "workflows": {"deploy": {"run_id": 2}, "external-scan": {"run_id": 3}},
        "local": {
            "rebuild": {
                "path": REPORT_PATH,
                "sha256": hashlib.sha256(report.encode()).hexdigest(),
            }
        },
    }
    proof.update(changes)
    return proof


def mixed_github(
    deploy: dict[str, object] | None = None,
    ci_job_ok: bool = True,
    wf_job_ok: bool = True,
) -> Callable[[str], dict[str, object]]:
    runs: dict[str, dict[str, object]] = {
        "1": {**GOOD_RUN, "head_sha": COMMIT},
        "2": deploy if deploy is not None else wf_run(WF, "push"),
        "3": wf_run(WF2, "schedule"),
    }
    jobs = {
        "1": [
            {"name": "1 lint", "conclusion": "success"},
            {"name": G3_JOB, "conclusion": "success" if ci_job_ok else "failure"},
        ],
        "2": [{"name": "deploy", "conclusion": "success" if wf_job_ok else "skipped"}],
        "3": [{"name": "external-scan", "conclusion": "success"}],
    }

    def get(path: str) -> dict[str, object]:
        run_id = path.split("/runs/")[1].split("/", maxsplit=1)[0]
        if "/jobs?per_page=100&page=" in path:
            return {"jobs": jobs[run_id]}
        return runs[run_id]

    return get


def use_report(monkeypatch: pytest.MonkeyPatch, report: str | bytes) -> None:
    blob = report.encode() if isinstance(report, str) else report

    def show(_ref: str, path: str) -> bytes | None:
        return blob if path == REPORT_PATH else None

    monkeypatch.setattr(gate_guard, "git_show_bytes", show)


@pytest.fixture
def g3(monkeypatch: pytest.MonkeyPatch) -> None:
    def evidence(
        gate: str, _ref: str | None = None
    ) -> dict[str, dict[str, dict[str, object]]] | None:
        return EVIDENCE if gate == "G3" else None

    monkeypatch.setattr(gate_guard, "gate_evidence", evidence)
    use_report(monkeypatch, REPORT)


def verify(
    proof: dict[str, object], get: Callable[[str], dict[str, object]] | None = None
) -> list[str]:
    return gate_guard.verify_mixed("G3", proof, REPO, "origin/main", get or mixed_github())


def git_rejecting(monkeypatch: pytest.MonkeyPatch, *pairs: tuple[str, str]) -> None:
    """git merge-base --is-ancestor odpowiada „nie” dla podanych par (przodek, potomek)."""

    class Res:
        def __init__(self, code: int) -> None:
            self.returncode = code

    def git(*args: str) -> Res:
        if args[:2] == ("merge-base", "--is-ancestor") and (args[2], args[3]) in pairs:
            return Res(1)
        return Res(0)

    monkeypatch.setattr(gate_guard, "git", git)


@pytest.mark.usefixtures("g3")
def test_valid_mixed_proof() -> None:
    assert verify(mixed_proof()) == []


@pytest.mark.usefixtures("g3")
def test_mixed_ci_part_with_red_gate_job_rejected() -> None:
    found = verify(mixed_proof(), mixed_github(ci_job_ok=False))
    assert any(f"brak zielonego joba „{G3_JOB}”" in p for p in found), found


@pytest.mark.usefixtures("g3")
def test_mixed_ci_part_with_lint_job_rejected() -> None:
    proof = mixed_proof(ci={"run_id": 1, "commit": COMMIT, "job": "1 lint"})
    assert any("job dowodu musi być" in p for p in verify(proof))


@pytest.mark.usefixtures("g3")
def test_mixed_ci_part_from_other_commit_rejected() -> None:
    proof = mixed_proof(ci={"run_id": 1, "commit": "c" * 40, "job": G3_JOB})
    assert any("head_sha" in p for p in verify(proof))


@pytest.mark.usefixtures("g3")
@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("event", "pull_request", "zdarzenie 'pull_request'"),
        ("event", "pull_request_target", "zdarzenie 'pull_request_target'"),
        ("event", "workflow_dispatch", "zdarzenie 'workflow_dispatch'"),
        ("head_branch", "feat/x", "head_branch"),
        ("conclusion", "failure", "conclusion"),
        ("path", ".github/workflows/ci.yml", "path"),
        ("path", "x/.github/workflows/deploy-staging.yml", "path"),
        ("repository", {"full_name": "atak/fork"}, "repository"),
        ("head_repository", {"full_name": "atak/fork"}, "head_repository"),
    ],
)
def test_mixed_workflow_run_from_wrong_source_rejected(
    key: str, value: object, message: str
) -> None:
    found = verify(mixed_proof(), mixed_github(deploy={**wf_run(WF, "push"), key: value}))
    assert any(p.startswith("G3: deploy:") and message in p for p in found), found


@pytest.mark.usefixtures("g3")
def test_mixed_workflow_with_skipped_job_rejected() -> None:
    # Recenzja PR 3: przebieg zielony, ale job sprawdzający pominięty (if:) albo z
    # continue-on-error; liczy się wynik joba z reguły, nie całego przebiegu.
    found = verify(mixed_proof(), mixed_github(wf_job_ok=False))
    assert any("brak zielonego joba „deploy”" in p for p in found), found


@pytest.mark.usefixtures("g3")
def test_mixed_workflow_run_older_than_ci_commit_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    git_rejecting(monkeypatch, (COMMIT, "a" * 40))
    assert any("starszego niż dowód CI" in p for p in verify(mixed_proof()))


@pytest.mark.usefixtures("g3")
def test_mixed_workflow_run_outside_main_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    git_rejecting(monkeypatch, ("a" * 40, "origin/main"))
    assert any("commit przebiegu 2 nie należy do historii" in p for p in verify(mixed_proof()))


@pytest.mark.usefixtures("g3")
def test_mixed_same_run_for_two_rules_rejected() -> None:
    proof = mixed_proof(workflows={"deploy": {"run_id": 2}, "external-scan": {"run_id": 2}})
    assert any("ten sam przebieg" in p for p in verify(proof))


@pytest.mark.usefixtures("g3")
@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"workflows": {"deploy": {"run_id": 2}}}, "brak dowodu 'external-scan'"),
        ({"local": {}}, "brak dowodu 'rebuild'"),
        (
            {
                "workflows": {
                    "deploy": {"run_id": 2},
                    "external-scan": {"run_id": 3},
                    "x": {"run_id": 4},
                }
            },
            "'x' nie jest wymagany",
        ),
        (
            {"workflows": {"deploy": {"run_id": "2"}, "external-scan": {"run_id": 3}}},
            "run_id (liczba)",
        ),
        (
            {"workflows": {"deploy": {"run_id": True}, "external-scan": {"run_id": 3}}},
            "run_id (liczba)",
        ),
        ({"workflows": ["deploy"]}, "musi być mapą"),
        ({"ci": None}, "wymaga części ci"),
    ],
)
def test_mixed_proof_missing_or_malformed_parts_rejected(
    changes: dict[str, object], message: str
) -> None:
    found = verify(mixed_proof(**changes))
    assert any(message in p for p in found), found


@pytest.mark.usefixtures("g3")
@pytest.mark.parametrize(
    "path",
    [
        "docs/gates/G3/../G2.md",
        "docs/gates/G3/./x.log",
        "docs/gates/G3/x\\y.log",
        "docs/gates/G3/sub/",
        "README.md",
        "docs/gates/G30/x.log",
    ],
)
def test_mixed_local_report_path_outside_dir_rejected(path: str) -> None:
    proof = mixed_proof(local={"rebuild": {"path": path, "sha256": "0" * 64}})
    assert any("raport musi leżeć w docs/gates/G3/" in p for p in verify(proof)), path


@pytest.mark.usefixtures("g3")
@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({"path": "docs/gates/G3/inny.log", "sha256": "0" * 64}, "brak pliku"),
        ({"path": REPORT_PATH, "sha256": "0" * 64}, "suma SHA-256"),
        ({"path": REPORT_PATH, "sha256": "ABC"}, "64 znaki"),
        ({"path": REPORT_PATH}, "64 znaki"),
    ],
)
def test_mixed_local_report_tampering_rejected(entry: dict[str, object], message: str) -> None:
    found = verify(mixed_proof(local={"rebuild": entry}))
    assert any(message in p for p in found), found


@pytest.mark.usefixtures("g3")
@pytest.mark.parametrize(
    ("report", "message"),
    [
        (REPORT.replace("1234 s", "99999 s"), "przekracza limit 1800 s"),
        (REPORT + "== G3 rebuild (local): FAIL, 99 s ==\n", "linię FAIL"),
        (REPORT.replace("krok: infrastruktura gotowa", "krok: FAIL"), "linię FAIL"),
        (REPORT + "coś po linii PASS\n", "ostatnia linia raportu nie jest linią PASS"),
        (REPORT.replace(HEADER + "\n", ""), "pierwsza linia raportu"),
        (REPORT.replace("Raport G3 rebuild", "Raport G2 rebuild"), "pierwsza linia raportu"),
        (REPORT.replace("Raport G3 rebuild", "Raport G3 inny"), "pierwsza linia raportu"),
        (REPORT.replace(REPORT_COMMIT, "b" * 7), "pierwsza linia raportu"),
    ],
)
def test_mixed_local_report_content_rejected(
    monkeypatch: pytest.MonkeyPatch, report: str, message: str
) -> None:
    use_report(monkeypatch, report)
    found = verify(mixed_proof(report))
    assert any(message in p for p in found), found


@pytest.mark.usefixtures("g3")
def test_mixed_local_report_older_than_ci_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    git_rejecting(monkeypatch, (COMMIT, REPORT_COMMIT))
    assert any("raport dotyczy commita starszego" in p for p in verify(mixed_proof()))


@pytest.mark.usefixtures("g3")
def test_mixed_local_report_commit_outside_main_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    git_rejecting(monkeypatch, (REPORT_COMMIT, "origin/main"))
    assert any("commit raportu nie należy do historii" in p for p in verify(mixed_proof()))


@pytest.mark.usefixtures("g3")
def test_mixed_local_report_not_utf8_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    blob = REPORT.encode("utf-16")
    use_report(monkeypatch, blob)
    proof = mixed_proof(
        local={"rebuild": {"path": REPORT_PATH, "sha256": hashlib.sha256(blob).hexdigest()}}
    )
    assert any("nie jest w UTF-8" in p for p in verify(proof))


@pytest.mark.usefixtures("g3")
@pytest.mark.parametrize("kind", ["ci", "local"])
def test_gate_with_evidence_rejects_plain_ci_or_local_proof(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    # Obejście: zaliczyć G3 samym zielonym przebiegiem CI, bez dowodów z infrastruktury.
    proof: dict[str, object] = {
        "gate": "G3",
        "type": kind,
        "run_id": 1,
        "commit": COMMIT,
        "job": G3_JOB,
    }

    def load(_gate: str, _ref: str) -> dict[str, object]:
        return proof

    monkeypatch.setattr(gate_guard, "load_proof", load)
    found = gate_guard.check_gate("G3", REPO, "origin/main")
    assert any("wymagany dowód typu mixed" in p for p in found), found


def test_mixed_proof_rejected_for_gate_without_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_evidence(_gate: str, _ref: str | None = None) -> None:
        return None

    monkeypatch.setattr(gate_guard, "gate_evidence", no_evidence)
    found = gate_guard.verify_mixed("G2", mixed_proof(gate="G2"), REPO, "origin/main")
    assert any("tylko dla bramki z blokiem evidence" in p for p in found), found


def test_repo_g3_evidence_rules_are_valid() -> None:
    ev = gate_guard.gate_evidence("G3")
    assert ev is not None
    assert set(ev["workflows"]) == {"deploy", "restore-test", "external-scan", "alert-drill"}
    assert set(ev["local"]) == {"rebuild"}
    for rule in ev["workflows"].values():
        assert "pull_request" not in cast(list[str], rule["events"])
    assert gate_guard.gate_evidence("G2") is None
    assert gate_guard.gate_evidence("G0") is None
    line = "== G3 rebuild (local): PASS, 1799 s, 0 manual steps =="
    assert re.fullmatch(str(ev["local"]["rebuild"]["pass_line"]), line)


def test_gate_evidence_reads_rules_from_ref(monkeypatch: pytest.MonkeyPatch) -> None:
    # Recenzja PR 3: reguły z `ref` (main), nie z drzewa roboczego.
    asked: list[tuple[str, str]] = []

    def show(ref: str, path: str) -> bytes:
        asked.append((ref, path))
        return b"gate: G3\n"

    monkeypatch.setattr(gate_guard, "git_show_bytes", show)
    assert gate_guard.gate_evidence("G3", "origin/main") is None
    assert asked == [("origin/main", "gates/G3.yaml")]


GOOD_WF_RULE: dict[str, object] = {"workflow": WF, "job": "deploy", "events": ["push"]}


@pytest.mark.parametrize(
    "bad",
    [
        None,  # `evidence:` bez wartości nie może wyłączyć wymogu dowodu mixed
        [],
        {},
        {"workflows": {"x": {**GOOD_WF_RULE, "events": ["pull_request"]}}},
        {"workflows": {"x": {**GOOD_WF_RULE, "workflow": "../evil.yml"}}},
        {"workflows": {"x": {**GOOD_WF_RULE, "events": []}}},
        {"workflows": {"x": {"workflow": WF, "events": ["push"]}}},  # brak job
        {"workflows": {"X Y": GOOD_WF_RULE}},
        {"workflows": {"a": GOOD_WF_RULE, "b": GOOD_WF_RULE}},  # ten sam plik workflow
        {"local": {"r": {}}},
        {"local": {"r": {"pass_line": "(", "max_seconds": 1}}},
        {"local": {"r": {"pass_line": "PASS", "max_seconds": 1}}},  # brak grupy seconds
        {"local": {"r": {"pass_line": "(?P<seconds>[0-9]+)"}}},  # brak max_seconds
        {"local": {"r": {"pass_line": "(?P<seconds>[0-9]+)", "max_seconds": True}}},
    ],
)
def test_bad_evidence_rules_raise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: object
) -> None:
    (tmp_path / "gates").mkdir()
    (tmp_path / "gates" / "G9.yaml").write_text(yaml.safe_dump({"evidence": bad}), "utf-8")
    monkeypatch.setattr(gate_guard, "ROOT", tmp_path)
    with pytest.raises(ValueError, match=r"G9\.yaml"):
        gate_guard.gate_evidence("G9")


def test_gate_pass_rejects_wrong_mode_for_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    def evidence(
        gate: str, _ref: str | None = None
    ) -> dict[str, dict[str, dict[str, object]]] | None:
        return EVIDENCE if gate == "G3" else None

    monkeypatch.setattr(gate_guard, "gate_evidence", evidence)
    with pytest.raises(SystemExit, match="wymagany typ mixed"):
        gate_pass.main(["p", "3", "--local", "x.log"])
    with pytest.raises(SystemExit, match="niedozwolone"):
        gate_pass.main(["p", "2", "--run", "1", "--workflow", "deploy=2"])
    with pytest.raises(SystemExit):
        gate_pass.main(["p", "2", "--run", "1", "--job", "1 lint"])  # --job już nie istnieje


def test_gate_pass_mixed_rejects_bad_pairs() -> None:
    with pytest.raises(SystemExit):
        gate_pass._pairs(["deploy"], "--workflow")  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(SystemExit):
        gate_pass._pairs(["a=1", "a=2"], "--workflow")  # pyright: ignore[reportPrivateUsage]
    assert gate_pass._pairs(["a=1", "b=2"], "--w") == {"a": "1", "b": "2"}  # pyright: ignore[reportPrivateUsage]


# ---------------- gate_pass: dowód ci tymi samymi regułami co gate-guard (#162) ----------------

RUN_URL = "https://github.com/o/r/actions/runs/1"


def _gate_pass_github(
    monkeypatch: pytest.MonkeyPatch, run: dict[str, object], job_ok: bool
) -> None:
    get = fake_github({"html_url": RUN_URL, **run}, job_ok)

    def repo() -> str:
        return "o/r"

    monkeypatch.setattr(gate_pass, "gh_get", get)
    monkeypatch.setattr(gate_pass, "repo_name", repo)


def test_gate_pass_ci_rejects_red_gate_job(monkeypatch: pytest.MonkeyPatch) -> None:
    """Przebieg zielony (continue-on-error w gate-next), job bramki czerwony: brak dowodu."""
    _gate_pass_github(monkeypatch, GOOD_RUN, job_ok=False)
    with pytest.raises(SystemExit, match="brak zielonego joba"):
        gate_pass.ci_proof("G1", 1, JOB)


def test_gate_pass_ci_accepts_green_gate_job(monkeypatch: pytest.MonkeyPatch) -> None:
    _gate_pass_github(monkeypatch, GOOD_RUN, job_ok=True)
    proof = gate_pass.ci_proof("G1", 1, JOB)
    assert (proof["commit"], proof["job"], proof["type"], proof["url"]) == (
        COMMIT,
        JOB,
        "ci",
        RUN_URL,
    )
    assert gate_guard.verify_ci("G1", proof, "o/r", "x", fake_github(GOOD_RUN)) == []


def test_gate_pass_ci_uses_given_job_name(monkeypatch: pytest.MonkeyPatch) -> None:
    _gate_pass_github(monkeypatch, GOOD_RUN, job_ok=True)
    with pytest.raises(SystemExit, match="job dowodu musi być"):
        gate_pass.ci_proof("G1", 1, "1 lint")


def test_gate_pass_ci_checks_commit_in_head_history(monkeypatch: pytest.MonkeyPatch) -> None:
    _gate_pass_github(monkeypatch, GOOD_RUN, job_ok=True)
    calls: list[tuple[str, ...]] = []

    class Ok:
        returncode = 0

    def spy(*args: str) -> Ok:
        calls.append(args)
        return Ok()

    monkeypatch.setattr(gate_guard, "git", spy)
    gate_pass.ci_proof("G1", 1, JOB)
    assert ("merge-base", "--is-ancestor", COMMIT, "HEAD") in calls


def test_gate_pass_ci_rejects_red_run(monkeypatch: pytest.MonkeyPatch) -> None:
    _gate_pass_github(monkeypatch, {**GOOD_RUN, "conclusion": "failure"}, job_ok=True)
    with pytest.raises(SystemExit, match="nie jest zielonym pushem"):
        gate_pass.ci_proof("G1", 1, JOB)


def test_gate_pass_ci_rejects_run_from_fork(monkeypatch: pytest.MonkeyPatch) -> None:
    fork: dict[str, object] = {**GOOD_RUN, "repository": {"full_name": "atak/fork"}}
    _gate_pass_github(monkeypatch, fork, job_ok=True)
    with pytest.raises(SystemExit, match="repository"):
        gate_pass.ci_proof("G1", 1, JOB)


@pytest.mark.parametrize("url", [None, "https://github.com/atak/fork/actions/runs/1"])
def test_gate_pass_ci_rejects_bad_html_url(
    monkeypatch: pytest.MonkeyPatch, url: str | None
) -> None:
    _gate_pass_github(monkeypatch, {**GOOD_RUN, "html_url": url}, job_ok=True)
    with pytest.raises(SystemExit, match="html_url"):
        gate_pass.ci_proof("G1", 1, JOB)


def test_gate_pass_main_writes_no_file_for_red_gate_job(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _gate_pass_github(monkeypatch, GOOD_RUN, job_ok=False)
    monkeypatch.setattr(gate_pass, "ROOT", tmp_path)
    (tmp_path / "docs" / "gates").mkdir(parents=True)
    with pytest.raises(SystemExit):
        gate_pass.main(["p", "1", "--run", "1"])
    assert not (tmp_path / "docs" / "gates" / "G1.passed.json").exists()


def _mixed_spy(monkeypatch: pytest.MonkeyPatch, problems: list[str]) -> list[tuple[str, str, str]]:
    seen: list[tuple[str, str, str]] = []

    def repo() -> str:
        return "o/r"

    def verify(
        gate: str, _proof: object, repo_arg: str, ref: str, _get: object = None
    ) -> list[str]:
        seen.append((gate, repo_arg, ref))
        return problems

    monkeypatch.setattr(gate_pass, "repo_name", repo)
    monkeypatch.setattr(gate_guard, "verify_mixed", verify)
    return seen


CI_PART: dict[str, object] = {
    "run_id": 1,
    "commit": COMMIT,
    "job": "8 bramka G3 (ubuntu-latest)",
    "url": RUN_URL,
}


def test_gate_pass_mixed_uses_repo_name_and_head(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _mixed_spy(monkeypatch, [])
    proof = gate_pass.mixed_proof("G3", CI_PART, ["deploy=2"], [])
    assert seen == [("G3", "o/r", "HEAD")]
    assert proof["workflows"] == {"deploy": {"run_id": 2}}


def test_gate_pass_mixed_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    _mixed_spy(monkeypatch, ["G3: deploy: przebieg 2 czerwony"])
    with pytest.raises(SystemExit, match="Dowód mixed odrzucony"):
        gate_pass.mixed_proof("G3", CI_PART, ["deploy=2"], [])


def _remote(monkeypatch: pytest.MonkeyPatch, env: str | None, remote: str) -> None:
    if env is None:
        monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    else:
        monkeypatch.setenv("GITHUB_REPOSITORY", env)

    def fake_run(*_args: str) -> str:
        return remote

    monkeypatch.setattr(gate_pass, "run", fake_run)


@pytest.mark.parametrize(
    ("env", "remote", "expected"),
    [
        ("o/r", "", "o/r"),
        (
            None,
            "https://github.com/MiloszPiekarski/crypto_inteligence_app",
            "MiloszPiekarski/crypto_inteligence_app",
        ),
        (None, "https://github.com/o/r.git", "o/r"),
        (None, "git@github.com:o/r.git", "o/r"),
        (None, "ssh://git@github.com/o/r.js.git", "o/r.js"),
        ("zle", "git@github.com:o/r.git", "o/r"),
        ("../..", "git@github.com:o/r.git", "o/r"),
        ("o/..", "git@github.com:o/r.git", "o/r"),
        ("o/r/../x", "git@github.com:o/r.git", "o/r"),
        ("-o/r", "git@github.com:o/r.git", "o/r"),
    ],
)
def test_gate_pass_repo_name(
    monkeypatch: pytest.MonkeyPatch, env: str | None, remote: str, expected: str
) -> None:
    _remote(monkeypatch, env, remote)
    assert gate_pass.repo_name() == expected


@pytest.mark.parametrize(
    "remote",
    [
        "https://gitlab.com/o/r.git",
        "https://evil.example/github.com/o/r",
        "https://notgithub.com/o/r",
        "https://github.com/o/..",
        "http://local_proxy@127.0.0.1:1234/git/o/r",
    ],
)
def test_gate_pass_repo_name_unknown(monkeypatch: pytest.MonkeyPatch, remote: str) -> None:
    _remote(monkeypatch, None, remote)
    with pytest.raises(SystemExit, match="GITHUB_REPOSITORY"):
        gate_pass.repo_name()


# --- tech-debt #60: uszkodzony plik dowodu, #61: paginacja jobów przebiegu (rozmowa 02) ---


@pytest.mark.parametrize(
    ("stdout", "message"),
    [
        ('{"gate": "G1", "type": "ci",', "niepoprawny JSON"),
        ("", "niepoprawny JSON"),
        ('["G1"]', "nie jest obiektem JSON"),
        ("null", "nie jest obiektem JSON"),
    ],
)
def test_broken_proof_file_is_a_message(
    monkeypatch: pytest.MonkeyPatch, stdout: str, message: str
) -> None:
    """#60: składniowo zły albo nie-obiektowy plik dowodu daje komunikat, a nie wyjątek."""

    class Shown:
        returncode = 0

    Shown.stdout = stdout  # type: ignore[attr-defined]

    def show(*_args: str) -> Shown:
        return Shown()

    monkeypatch.setattr(gate_guard, "git", show)
    found = gate_guard.load_proof("G1", "origin/main")
    assert isinstance(found, str)
    assert message in found
    assert found.startswith("G1: ")
    assert gate_guard.check_gate("G1", "o/r", "origin/main") == [found]


def test_broken_proof_does_not_stop_other_gates(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """#60: dowód o złej strukturze (wyjątek przy sprawdzaniu) to czerwony wynik z komunikatem
    tej bramki; kolejne bramki etapu są sprawdzane dalej."""
    checked: list[str] = []

    def check(gate: str, *_args: str) -> list[str]:
        checked.append(gate)
        if gate == "G2":
            raise TypeError("run_id")
        return []

    monkeypatch.setattr(gate_guard, "check_gate", check)
    assert gate_guard.main(["g", "--labels", "E6"]) == 1
    out = capsys.readouterr().out
    assert checked == ["G2", "G3"]
    assert "G2: niepoprawny dowód albo odpowiedź API (TypeError: run_id)" in out
    assert "E6 wymaga G3: zaliczona" in out


def _paged_jobs(total: int, name: str, at: int) -> Callable[[str], dict[str, object]]:
    """Atrapa API: `total` jobów, job `name` na pozycji `at`, strony po 100."""
    jobs: list[dict[str, object]] = [
        {"name": f"job {i}", "conclusion": "success"} for i in range(total)
    ]
    if 0 <= at < total:
        jobs[at] = {"name": name, "conclusion": "success"}
    pages: list[int] = []

    def get(path: str) -> dict[str, object]:
        if "/jobs?per_page=100&page=" in path:
            page = int(path.rsplit("=", 1)[1])
            pages.append(page)
            return {"total_count": total, "jobs": jobs[(page - 1) * 100 : page * 100]}
        return GOOD_RUN

    get.pages = pages  # type: ignore[attr-defined]
    return get


@pytest.mark.parametrize(("total", "at"), [(150, 120), (250, 249), (200, 100), (101, 100)])
def test_ci_job_found_on_later_page(monkeypatch: pytest.MonkeyPatch, total: int, at: int) -> None:
    """#61: job bramki na drugiej (albo trzeciej) stronie listy jobów jest znajdowany."""
    get = _paged_jobs(total, JOB, at)
    monkeypatch.setattr(gate_guard, "github_get", get)
    assert gate_guard.verify_ci("G1", PROOF, "o/r", "origin/main") == []


@pytest.mark.parametrize("total", [0, 99, 100, 200, 250])
def test_ci_job_missing_after_all_pages(monkeypatch: pytest.MonkeyPatch, total: int) -> None:
    """#61: brak joba po przeczytaniu wszystkich stron to błąd, a pętla się kończy (także
    przy pełnej ostatniej stronie: koniec według `total_count`)."""
    get = _paged_jobs(total, JOB, -1)
    monkeypatch.setattr(gate_guard, "github_get", get)
    found = gate_guard.verify_ci("G1", PROOF, "o/r", "origin/main")
    assert any("brak zielonego joba" in p for p in found)
    assert get.pages == list(range(1, max(1, -(-total // 100)) + 1))  # type: ignore[attr-defined]


def test_find_job_stops_on_short_page_without_total() -> None:
    """Odpowiedź bez `total_count`: koniec na stronie krótszej niż 100."""
    calls: list[str] = []

    def get(path: str) -> dict[str, object]:
        calls.append(path)
        page = int(path.rsplit("=", 1)[1])
        return {"jobs": [{"name": f"j{page}-{i}"} for i in range(100 if page == 1 else 3)]}

    assert gate_guard.find_job(get, "o/r", 1, "brak") is None
    assert len(calls) == 2


def test_find_job_page_limit() -> None:
    """Recenzja 02, R1: API ignorujące `page` (zawsze pełna strona) nie zawiesza skryptu."""
    calls: list[str] = []

    def get(path: str) -> dict[str, object]:
        calls.append(path)
        return {"total_count": 10**9, "jobs": [{"name": "inny"} for _ in range(100)]}

    assert gate_guard.find_job(get, "o/r", 1, "brak") is None
    assert len(calls) == gate_guard.JOBS_MAX_PAGES


def test_find_job_requires_all_namesakes_green(monkeypatch: pytest.MonkeyPatch) -> None:
    """Recenzja 02, R2: job bramki zielony na stronie 1 i czerwony na stronie 2 to błąd."""
    jobs = [{"name": f"j{i}", "conclusion": "success"} for i in range(150)]
    jobs[5] = {"name": JOB, "conclusion": "success"}
    jobs[120] = {"name": JOB, "conclusion": "failure"}

    def get(path: str) -> dict[str, object]:
        if "/jobs?" in path:
            page = int(path.rsplit("=", 1)[1])
            return {"total_count": 150, "jobs": jobs[(page - 1) * 100 : page * 100]}
        return GOOD_RUN

    monkeypatch.setattr(gate_guard, "github_get", get)
    assert any(
        "brak zielonego joba" in p for p in gate_guard.verify_ci("G1", PROOF, "o/r", "origin/main")
    )
