"""`scripts/zap_ocena.py`: ocena pełnego ZAP stagingu (E15, G15) z listą fałszywych alarmów."""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import zap_ocena as z  # noqa: E402

TODAY = date(2026, 12, 25)
URI = "https://api.goatcash.app/v1/backtests"


def fp(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "pluginid": "40018",
        "method": "POST",
        "uri": URI,
        "param": "asset_id",
        "uzasadnienie": "429 zamiast skutku wstrzyknięcia",
        "dowod": "dowod.py",
        "wazny_do": "2027-03-31",
    }
    return base | over


def inst(uri: str = URI, method: str = "POST", param: str = "asset_id") -> dict[str, str]:
    return {"uri": uri, "method": method, "param": param, "attack": "' OR '1'='1", "evidence": ""}


def alert(risk: str, pid: str = "40018", *instances: dict[str, str]) -> dict[str, Any]:
    return {
        "pluginid": pid,
        "riskcode": risk,
        "riskdesc": {"3": "High (Medium)", "2": "Medium (Low)"}.get(risk, "Low"),
        "name": "SQL Injection" if pid == "40018" else "Inny",
        "instances": list(instances) or [inst()],
        "count": str(len(instances) or 1),
    }


def run(tmp: Path, alerts: list[dict[str, Any]], fps: list[object], *, urls: int = 175) -> int:
    (tmp / "dowod.py").write_text("# dowód\n", encoding="utf-8")
    (tmp / "dowod.txt").write_text("nie test\n", encoding="utf-8")
    (tmp / "sub").mkdir(exist_ok=True)
    (tmp / "fp.json").write_text(json.dumps(fps), encoding="utf-8")
    (tmp / "api.log").write_text(f"...\nTotal of {urls} URLs\n", encoding="utf-8")
    (tmp / "api.json").write_text(
        json.dumps({"site": [{"@name": "https://api.goatcash.app", "alerts": alerts}]}),
        encoding="utf-8",
    )
    return z.main(
        [
            "--fp",
            str(tmp / "fp.json"),
            "--root",
            str(tmp),
            "--today",
            TODAY.isoformat(),
            f"{tmp / 'api.log'}:20:{tmp / 'api.json'}",
        ]
    )


def test_pass_without_high(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(tmp_path, [alert("2", "10202"), alert("1", "10063")], []) == 0
    out = capsys.readouterr().out
    assert "PASS ZAP" in out
    # wystąpienia średnich wypisane z metodą, adresem, parametrem i atakiem
    assert "POST https://api.goatcash.app/v1/backtests param='asset_id'" in out
    assert "atak=\"' OR '1'='1\"" in out


def test_high_outside_list_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(tmp_path, [alert("3")], []) == 1
    assert "FAIL ZAP: 1 alertów wysokich" in capsys.readouterr().out


def test_high_covered_by_list_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(tmp_path, [alert("3")], [fp()]) == 0
    out = capsys.readouterr().out
    assert "POMINIĘTY jako fałszywy alarm: dowod.py (do 2027-03-31)" in out


@pytest.mark.parametrize(
    "instance",
    [
        inst(uri=URI + "/csv"),  # inny adres
        inst(uri="https://api.goatcash.app/v1/backtests?x=1"),
        inst(method="GET"),  # inna metoda
    ],
)
def test_one_uncovered_instance_fails(tmp_path: Path, instance: dict[str, str]) -> None:
    assert run(tmp_path, [alert("3", "40018", inst(), instance)], [fp()]) == 1


def test_other_rule_same_address_fails(tmp_path: Path) -> None:
    assert run(tmp_path, [alert("3", "40022")], [fp()]) == 1


def test_param_must_match(tmp_path: Path) -> None:
    assert run(tmp_path, [alert("3")], [fp(param="start")]) == 1
    assert run(tmp_path, [alert("3")], [fp(param="asset_id")]) == 0


def test_truncated_instances_are_not_skipped(tmp_path: Path) -> None:
    """Recenzja R1: raport z 1 z 30 wystąpień (ZAP obciął listę) nie jest pomijany."""
    a = alert("3")
    a["count"] = "30"
    assert run(tmp_path, [a], [fp()]) == 1


def test_numeric_riskcode_counts_as_high(tmp_path: Path) -> None:
    a = alert("3")
    a["riskcode"] = 3
    assert run(tmp_path, [a], []) == 1


def test_unknown_riskcode_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = alert("3")
    a["riskcode"] = "High"
    assert run(tmp_path, [a], [fp()]) == 1
    assert "nieznany riskcode" in capsys.readouterr().out


def test_control_characters_do_not_reach_log(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Recenzja R6: dowód z odpowiedzi stagingu nie wstrzyknie polecenia przebiegu."""
    bad = inst()
    bad["evidence"] = "x\r\n::stop-commands::abc\n::error::fałsz"
    bad["uri"] = URI + "\r\n::add-mask::y"
    assert run(tmp_path, [alert("2", "10202", bad)], []) == 0
    out = capsys.readouterr().out
    assert not any(line.startswith("::") for line in out.splitlines())


def test_valid_days_limit_is_120() -> None:
    assert z.MAX_VALID_DAYS == 120


def test_alert_without_instances_is_not_skipped(tmp_path: Path) -> None:
    a = alert("3")
    a["instances"] = []
    assert run(tmp_path, [a], [fp()]) == 1


@pytest.mark.parametrize(
    ("entry", "fragment"),
    [
        (fp(wazny_do=(TODAY - timedelta(days=1)).isoformat()), "wygasł"),
        (fp(wazny_do=(TODAY + timedelta(days=z.MAX_VALID_DAYS + 1)).isoformat()), "dalej niż"),
        (fp(wazny_do="31.03.2027"), "wazny_do"),
        (fp(uzasadnienie=" "), "brak pól"),
        (fp(dowod="nie-ma.py"), "nie jest plikiem"),
        (fp(uri="https://api.goatcash.app/v1/*"), "dokładnym adresem"),
        (fp(uri="http://api.goatcash.app/v1/backtests"), "dokładnym adresem"),
        (fp(regex=".*"), "nieznane pola"),
        ({k: v for k, v in fp().items() if k != "param"}, "brak pól"),
        (fp(param=None), "brak pól"),
        (fp(param=""), "brak pól"),
        (fp(uzasadnienie=None), "brak pól"),
        (fp(uzasadnienie=[]), "brak pól"),
        (fp(wazny_do=20270331), "brak pól"),
        (fp(pluginid="40018 OR 1"), "nie liczba"),
        (fp(method="ANY"), "metoda"),
        (fp(dowod="/etc/hostname"), "nie jest plikiem"),
        (fp(dowod="sub/../dowod.py"), "nie jest plikiem"),
        (fp(dowod="dowod.txt"), "nie jest plikiem"),
        ("tekst", "nie jest obiektem"),
    ],
)
def test_invalid_entry_fails_whole_evaluation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], entry: object, fragment: str
) -> None:
    # błędny wpis to FAIL także bez żadnego alertu wysokiego (nie ciche pominięcie)
    assert run(tmp_path, [], [entry]) == 1
    assert fragment in capsys.readouterr().out


def test_entry_valid_until_today_inclusive(tmp_path: Path) -> None:
    assert run(tmp_path, [alert("3")], [fp(wazny_do=TODAY.isoformat())]) == 0


def test_too_few_urls_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(tmp_path, [], [], urls=3) == 1
    assert "odwiedzone adresy 3 < 20" in capsys.readouterr().out


@pytest.mark.parametrize("content", ["", "{}", '{"site": []}', "nie json"])
def test_missing_or_empty_report_fails(tmp_path: Path, content: str) -> None:
    assert run(tmp_path, [], []) == 0
    (tmp_path / "api.json").write_text(content, encoding="utf-8")
    assert (
        z.main(
            [
                "--fp",
                str(tmp_path / "fp.json"),
                "--root",
                str(tmp_path),
                "--today",
                TODAY.isoformat(),
                f"{tmp_path / 'api.log'}:20:{tmp_path / 'api.json'}",
            ]
        )
        == 1
    )


def test_repo_list_is_valid_and_proofs_exist() -> None:
    """Lista w repo przechodzi własną walidację (wpis przeterminowany psuje CI: wymusza
    ponowną ocenę, `docs/bezpieczenstwo/zap.md`). Pusta do czasu przebiegu ZAP z wypisanym
    parametrem alertu 40018 (recenzja E15-pr4, R2)."""
    fps = z.load_fps(ROOT / "tests" / "zap" / "falszywe-alarmy.json", ROOT, date.today())
    for entry in fps:
        assert entry.proof.startswith("services/platform/tests/"), entry
