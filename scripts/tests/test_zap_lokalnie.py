"""`scripts/zap_lokalnie.py`: lokalny skan ZAP nie może wyjść poza 127.0.0.1 (E15, lekcja
z 25.12.2026: ZAP wziął adres stagingu z `servers` specyfikacji)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import zap_lokalnie as zl  # noqa: E402


def spec(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "openapi": "3.1.0",
        "servers": [{"url": "https://api.goatcash.app"}],
        "paths": {"/v1/health": {"get": {}}},
    }
    return base | over


def test_staging_server_is_replaced_by_local() -> None:
    out = zl.local_spec(spec(), 8799)
    assert out["servers"] == [{"url": "http://127.0.0.1:8799"}]
    assert out["paths"] == spec()["paths"]


def test_missing_servers_gets_local() -> None:
    s = spec()
    del s["servers"]
    assert zl.local_spec(s, 1234)["servers"] == [{"url": "http://127.0.0.1:1234"}]


@pytest.mark.parametrize(
    "paths",
    [
        {"/v1/x": {"servers": [{"url": "https://api.goatcash.app"}], "get": {}}},
        {"/v1/x": {"post": {"servers": [{"url": "https://staging.example"}]}}},
        {"/v1/x": {"get": {"servers": [{"url": "http://localhost:8799"}]}}},
        {"/v1/x": {"get": {"servers": [{"url": "http://127.0.0.1.example.com"}]}}},
    ],
)
def test_nested_foreign_server_is_refused(paths: dict[str, Any]) -> None:
    with pytest.raises(zl.RefusedError, match=r"spoza 127\.0\.0\.1"):
        zl.local_spec(spec(paths=paths), 8799)


def test_nested_local_server_is_allowed() -> None:
    paths = {"/v1/x": {"get": {"servers": [{"url": "http://127.0.0.1:8799/v1"}]}}}
    zl.local_spec(spec(paths=paths), 8799)


def test_real_spec_becomes_local() -> None:
    """Kontrakt API (`packages/contracts/openapi/openapi.json`, ta sama specyfikacja co
    serwera testowego) ma staging w `servers`, stąd błąd; po podmianie tylko lokalny."""
    real = json.loads(
        (ROOT / "packages/contracts/openapi/openapi.json").read_text(encoding="utf-8")
    )
    assert any("goatcash.app" in s["url"] for s in real.get("servers", []))
    assert zl.local_spec(real, 8799)["servers"] == [{"url": "http://127.0.0.1:8799"}]


@pytest.mark.parametrize(
    "sites",
    [
        [{"@name": "https://api.goatcash.app"}, {"@name": "http://127.0.0.1:8799"}],
        [{"@name": "http://localhost:8799"}],
        [],
    ],
)
def test_report_with_foreign_or_no_site_is_refused(sites: list[dict[str, str]]) -> None:
    with pytest.raises(zl.RefusedError):
        zl.check_report({"site": sites})


def test_local_report_passes() -> None:
    assert zl.check_report({"site": [{"@name": "http://127.0.0.1:8799"}]}) == [
        "http://127.0.0.1:8799"
    ]
