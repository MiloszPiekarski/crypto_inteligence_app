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
