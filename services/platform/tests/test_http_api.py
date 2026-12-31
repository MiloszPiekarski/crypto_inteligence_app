"""API v1: specyfikacja OpenAPI 3.1, `/v1`, endpointy analizy bez danych jako 503 (RFC 9457),
Evidence.

Endpointy rynkowe E6 sprawdzają testy w `tests/api/`.
"""

import json
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from goatcash.http_api.app import create_app
from goatcash.http_api.schemas import Evidence

ROOT = Path(__file__).resolve().parents[3]
EVIDENCE = ROOT / "packages/contracts/evidence/examples"
client = TestClient(create_app())


def get(url: str) -> Response:
    # klient testowy Starlette używa httpx2, gdy jest zainstalowany (zależność SDK Anthropic)
    return cast(Response, client.get(url))  # pyright: ignore[reportUnknownMemberType]


SPEC: dict[str, Any] = get("/openapi.json").json()
ASSET = "0193a4f2-7c1e-7a3b-9d2e-000000000099"


def test_spec_is_openapi_31_and_versioned() -> None:
    assert SPEC["openapi"].startswith("3.1")
    assert SPEC["paths"]
    assert all(path.startswith("/v1/") for path in SPEC["paths"])


def test_health() -> None:
    response = get("/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.parametrize("url", [f"/v1/assets/{ASSET}/assessment?horizon=1d"])
def test_analysis_without_data_returns_problem_503(url: str) -> None:
    """Od E9 ocena działa (wcześniej 501); bez skonfigurowanych danych: 503 w RFC 9457."""
    response = get(url)
    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["status"] == 503


def test_every_declared_get_is_covered_by_tests() -> None:
    declared = {path for path, ops in SPEC["paths"].items() if "get" in ops}
    assert declared == {
        "/v1/health",
        "/v1/assets",
        "/v1/assets/{asset_id}",
        "/v1/assets/{asset_id}/candles",
        "/v1/assets/{asset_id}/indicators",  # E12b: tests/api/test_api_indicators.py
        "/v1/market/overview",
        "/v1/assets/{asset_id}/evidence",
        "/v1/assets/{asset_id}/assessment",
        "/v1/assets/{asset_id}/outlook",  # E12d 10.12.2026: tests/api/test_api_outlook.py
        "/v1/agents",
        "/v1/agents/{name}/metrics",
        "/v1/assets/{asset_id}/explanation",  # G8p2: tests/api/test_api_explanation.py
        # G6p2: tests/api/test_api_account.py (z tokenem), test_api_auth_jwt.py
        "/v1/me",
        "/v1/me/watchlist",
        "/v1/me/strategies",
        "/v1/me/strategies/{strategy_id}",
        "/v1/me/strategies/{strategy_id}/paper",  # BA7: tests/api/test_api_paper.py
        # pełny E6 (rozmowa 02): tests/api/test_api_admin.py, Schemathesis
        "/v1/me/consents",
        "/v1/admin/users",
        "/v1/admin/audit",
        "/v1/admin/dq",  # E6-17 (PR #439): tests/api/test_api_admin.py
        "/v1/admin/brain/desk",  # E21b: tests/api/test_api_brain_desk.py, brain/test_screen_db.py
        "/v1/admin/brain/decisions",
        "/v1/admin/brain/decisions/{seq}",
        "/v1/admin/brain/week",
        "/v1/assets/{asset_id}/narrative",  # G10p: tests/api/test_api_narrative.py
        # E19 (ADR-0011): tests/api/test_api_signals.py, test_api_future.py, Schemathesis
        "/v1/signals",
        "/v1/signals/history",
        "/v1/signals/shadow",  # S16: tests/api/test_api_shadow.py
        "/v1/signals/quarterly-ledger",  # S26b: tests/api/test_api_quarterly_ledger.py
        "/v1/assets/{asset_id}/volatility",  # S27b: tests/api/test_api_volatility.py
        "/v1/brain/data-status",  # Mózg AI, M39: tests/api/test_api_brain.py
        "/v1/onchain/tokens/{mint}",  # E18: tests/api/test_api_onchain.py, Schemathesis
        "/v1/assets/{asset_id}/signal",
        "/v1/assets/{asset_id}/future",
        "/v1/strategies/templates",  # E11 (rozmowa 06): tests/api/test_api_backtests_dsl.py
        "/v1/backtests/{job_id}",  # E11-7 (rozmowa 06): tests/api/test_api_backtest_jobs.py
        # E13 (rozmowa 08): tests/api/test_api_alerts.py, test_api_alerts_db.py
        "/v1/alerts/rules",
        "/v1/alerts/channels",
        "/v1/alerts/settings",
        "/v1/alerts/inbox",
        "/v1/alerts/unsubscribe",
        "/v1/alerts/push-key",  # PR 3: Web Push w panelu
    }


@pytest.mark.parametrize("path", sorted((EVIDENCE / "valid").glob("*.json")), ids=str)
def test_evidence_model_accepts_contract_examples(path: Path) -> None:
    Evidence.model_validate_json(path.read_text("utf-8"))


@pytest.mark.parametrize("path", sorted((EVIDENCE / "invalid").glob("*.json")), ids=str)
def test_evidence_model_rejects_contract_counterexamples(path: Path) -> None:
    document = json.loads(path.read_text("utf-8"))
    document.pop("_why")
    with pytest.raises(ValidationError):
        Evidence.model_validate(document)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"data_cutoff": "2026-11-23T11:00:00Z"}, "zaglądanie w przyszłość"),
        (
            {"quantiles": {"q05": 0.1, "q25": 0.0, "q50": 0.0, "q75": 0.0, "q95": 0.0}},
            "kwantyle malejące",
        ),
    ],
)
def test_evidence_rules_beyond_json_schema(change: dict[str, Any], reason: str) -> None:
    document = json.loads((EVIDENCE / "valid/01-pelny.json").read_text("utf-8"))
    with pytest.raises(ValidationError, match=r"zaglądanie|kwantyle"):
        Evidence.model_validate({**document, **change})
    assert reason


def test_error_responses_documented_as_problem_json() -> None:
    for ops in SPEC["paths"].values():
        for op in ops.values():
            for status, response in op["responses"].items():
                if status[0] in "45":
                    assert list(response["content"]) == ["application/problem+json"], status
