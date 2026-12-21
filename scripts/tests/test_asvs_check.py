"""Kontrola listy ASVS (scripts/asvs_check.py, E15-1): każda wada listy jest wykryta."""

from __future__ import annotations

import copy
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import asvs_check  # noqa: E402


def _base() -> dict[str, Any]:
    rows = {
        ch: [
            {
                "id": f"{ch}.1.1",
                "tytul": "t",
                "status": "spełnione",
                "dowod": "scripts/asvs_check.py; make asvs-check",
            }
        ]
        for ch in asvs_check.CHAPTERS
    }
    return {"rozdzialy": rows}


def test_repo_list_is_valid_and_has_no_blocking_findings() -> None:
    data = yaml.safe_load(asvs_check.LIST.read_text(encoding="utf-8"))
    errors, counts, blocking = asvs_check.check(data)
    assert errors == []
    assert blocking == []
    assert sum(counts[s] for s in asvs_check.STATUSES) >= 200  # pokrycie L2, nie wycinek


def test_valid_base() -> None:
    assert asvs_check.check(_base())[0] == []


def _mutate(fn: Callable[[dict[str, Any]], object]) -> list[str]:
    data = copy.deepcopy(_base())
    fn(data)
    errors, _, blocking = asvs_check.check(data)
    return errors + blocking


def _r(d: dict[str, Any]) -> dict[str, Any]:
    return cast(dict[str, Any], d["rozdzialy"]["V2"][0])


def _ch(d: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return cast(dict[str, list[dict[str, Any]]], d["rozdzialy"])


MUTATIONS: list[Callable[[dict[str, Any]], object]] = [
    lambda d: _ch(d).pop("V7"),
    lambda d: _ch(d).__setitem__("V3", []),
    lambda d: _r(d).__setitem__("id", "V3.1.1"),
    lambda d: _ch(d)["V2"].append(dict(_r(d))),
    lambda d: _r(d).__setitem__("status", "ok"),
    lambda d: _r(d).__setitem__("status", "częściowo"),
    lambda d: _r(d).update(status="niespełnione", waznosc="pilna", luka="x"),
    lambda d: _r(d).update(waznosc="niska", luka="x"),
    lambda d: _r(d).__setitem__("dowod", ""),
    lambda d: _r(d).__setitem__("dowod", "apps/web/lib/nie_ma_takiego.ts"),
    lambda d: _r(d).__setitem__("dowod", "make nie-ma-takiego-celu"),
    lambda d: _r(d).update(status="częściowo", waznosc="wysoka", luka="x"),
    lambda d: _r(d).update(status="niespełnione", waznosc="krytyczna", luka="x"),
]


@pytest.mark.parametrize("mutation", MUTATIONS)
def test_every_defect_is_detected(mutation: Callable[[dict[str, Any]], object]) -> None:
    assert _mutate(mutation)


def test_medium_gap_does_not_block() -> None:
    def fn(d: dict[str, Any]) -> None:
        d["rozdzialy"]["V2"][0].update(status="częściowo", waznosc="średnia", luka="x")

    assert _mutate(fn) == []


def test_path_with_line_number_is_checked_without_it() -> None:
    def fn(d: dict[str, Any]) -> None:
        d["rozdzialy"]["V2"][0]["dowod"] = "scripts/asvs_check.py:10 (x)"

    assert _mutate(fn) == []


def test_repo_list_has_every_l1_l2_requirement() -> None:
    required = asvs_check.required_ids()
    assert len(required) == 259  # ASVS 4.0.3: L1 lub L2
    data = asvs_check.load(asvs_check.LIST)
    errors, _, _ = asvs_check.check(data, required=required)
    assert errors == []


def _req() -> set[str]:
    return {f"{ch}.1.1" for ch in asvs_check.CHAPTERS}


def test_missing_required_id_is_detected() -> None:
    data = _base()
    data["rozdzialy"]["V5"].append({"id": "V5.1.2", "tytul": "t", "status": "nd", "dowod": "brak"})
    errors = asvs_check.check(data, required=_req() | {"V5.1.2", "V5.1.3"})[0]
    assert any("V5.1.3" in e for e in errors)


def test_row_outside_l1_l2_needs_level3_flag() -> None:
    data = _base()
    extra = {"id": "V8.1.5", "tytul": "t", "status": "spełnione", "dowod": "make asvs-check"}
    data["rozdzialy"]["V8"].append(dict(extra))
    assert asvs_check.check(data, required=_req())[0]
    data["rozdzialy"]["V8"][-1]["poziom3"] = True
    assert asvs_check.check(data, required=_req())[0] == []
    _r(data)["poziom3"] = True  # wymaganie L1/L2 nie może udawać L3
    assert asvs_check.check(data, required=_req())[0]


def test_unknown_field_is_detected() -> None:
    def fn(d: dict[str, Any]) -> None:
        _r(d)["ponad 128 odrzucane"] = None  # przecinek w tytule bez cudzysłowu (R5)

    assert _mutate(fn)


def test_met_requires_path_or_make_target() -> None:
    def fn(d: dict[str, Any]) -> None:
        _r(d)["dowod"] = "domyślne biblioteki, niesprawdzone"

    assert _mutate(fn)


def test_duplicate_yaml_key_is_rejected(tmp_path: Path) -> None:
    p = tmp_path / "x.yaml"
    p.write_text(
        "rozdzialy:\n  V1:\n  - id: V1.1.1\n    status: niespełnione\n    status: spełnione\n",
        encoding="utf-8",
    )
    with pytest.raises(yaml.YAMLError):
        asvs_check.load(p)
    assert asvs_check.main([str(p)]) == 1
