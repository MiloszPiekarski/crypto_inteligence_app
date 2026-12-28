"""Endpointy E7 (dowody, agenci, metryki agenta) na danych w pamięci (bramka G7p, API).

- `/v1/assets/{id}/evidence`: ostatni dowód każdego agenta (zgodny z Evidence v1), filtr
  horyzontu, paginacja kursorowa bez pominięć i powtórzeń, 404 dla nieznanego aktywa;
- `/v1/agents`: rejestr, status `disabled` bez parametrów, `experimental` z flagi raportu;
- `/v1/agents/{name}/metrics`: metryki na żywo = metryki policzone w teście niezależnie
  (średnie arytmetyczne Briera, log-loss i ECE z koszyków) na prognozach o 00:00 UTC
  i na wszystkich, punkty odniesienia na tych samych chwilach, walk-forward z raportu.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, cast

import pytest
from api_data import analysis, reader
from fastapi.testclient import TestClient
from httpx import Response
from jsonschema import Draft202012Validator, FormatChecker

from goatcash.agents import api as agents_api
from goatcash.agents.api import AgentParams, load_params, load_walkforward_report
from goatcash.http_api import analysis as analysis_router
from goatcash.http_api.app import create_app
from goatcash.ledger.api import Settlement
from goatcash.marketdata.api import asset_public_id

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE_SCHEMA = json.loads(
    (ROOT / "packages" / "contracts" / "evidence" / "evidence.v1.schema.json").read_text("utf-8")
)
DATA = analysis()
client = TestClient(create_app(reader(), analysis_reader=DATA))
BTC = asset_public_id("BTC")


def get(url: str, **params: Any) -> Any:
    return status_of(client, url, params)


def status_of(app: TestClient, url: str, params: dict[str, Any] | None = None) -> Any:
    response = cast(Response, app.get(url, params=params))  # pyright: ignore[reportUnknownMemberType]
    return response.status_code, response.json()


def test_evidence_latest_per_agent_and_contract() -> None:
    status, body = get(f"/v1/assets/{BTC}/evidence")
    assert status == 200
    names = [e["agent"]["name"] for e in body["items"]]
    assert names == sorted(names)
    assert len(names) == 6
    validator = Draft202012Validator(EVIDENCE_SCHEMA, format_checker=FormatChecker())
    for item in body["items"]:
        assert list(validator.iter_errors(item)) == []  # pyright: ignore[reportUnknownMemberType]
        assert item["asset"] == "BTC"
        assert item["as_of"] == "2026-01-14T00:00:00Z"  # późniejsza z dwóch chwil
    assert get(f"/v1/assets/{BTC}/evidence", horizon="4h")[1]["items"] == []
    assert get(f"/v1/assets/{asset_public_id('DOGE')}/evidence")[1]["items"] == []
    assert get(f"/v1/assets/{asset_public_id('NIEMA')}/evidence")[0] == 404


def test_evidence_pagination_walks_all_items_once() -> None:
    _, full = get(f"/v1/assets/{BTC}/evidence")
    seen: list[str] = []
    cursor = None
    for _ in range(20):
        params: dict[str, Any] = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        status, page = get(f"/v1/assets/{BTC}/evidence", **params)
        assert status == 200
        seen.extend(e["agent"]["name"] for e in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    else:
        pytest.fail("paginacja się nie kończy")
    assert seen == [e["agent"]["name"] for e in full["items"]]
    # Kursor z innego aktywa jest odrzucony (400), nie daje cichej pustej strony.
    _, first = get(f"/v1/assets/{BTC}/evidence", limit=2)
    eth = asset_public_id("ETH")
    assert get(f"/v1/assets/{eth}/evidence", cursor=first["next_cursor"])[0] == 400


def test_agents_registry_and_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_router, "load_params", lambda: None)  # przed kalibracją
    status, body = get("/v1/agents")
    assert status == 200
    by_name = {a["name"]: a for a in body}
    assert set(by_name) == {
        "trend",
        "risk",
        "regime",
        "historical",
        "baseline_50",
        "baseline_freq",
        "ml_forecaster",  # E8
        # E7 pełne (rozmowa 04)
        "mean_reversion",
        "levels",
        "baseline_persistence",
        "baseline_vol",
        "derivatives",
        # E8 pełne: horyzonty 4 h i 7 d
        "ml_forecaster_4h",
        "ml_forecaster_7d",
    }
    assert by_name["trend"]["status"] == "disabled"  # przed kalibracją: brak parametrów
    ml = agents_api.load_ml_config()
    expected = (
        "disabled" if ml.artifact_id is None else "experimental" if ml.experimental else "active"
    )
    assert by_name["ml_forecaster"]["status"] == expected
    assert by_name["ml_forecaster"]["model_version"] == ml.artifact_id
    assert by_name["baseline_50"]["status"] == "active"
    params = AgentParams(
        data_hash="d" * 64,
        cutoff="2026-12-01T00:00:00Z",
        code_version="t",
        risk=agents_api.NORMAL_RISK,
        experimental={"historical": True, "baseline_50": False},
    )
    monkeypatch.setattr(analysis_router, "load_params", lambda: params)
    by_name = {a["name"]: a for a in get("/v1/agents")[1]}
    assert by_name["risk"]["status"] == "active"
    assert by_name["risk"]["model_version"] == params.section_version("risk")
    assert by_name["historical"]["status"] == "experimental"
    assert by_name["trend"]["status"] == "disabled"


def test_agents_status_from_committed_calibration() -> None:
    """Parametry z kalibracji na staging (`agents/config/params.json`): agenci skalibrowani
    aktywni z wersją modelu z parametrów, Historyczny eksperymentalny (ECE > 0,05 w raporcie)."""
    params = load_params()
    assert params is not None
    by_name = {a["name"]: a for a in get("/v1/agents")[1]}
    for name in ("trend", "risk", "regime"):
        assert by_name[name]["model_version"] == params.section_version(name)
        expected = "experimental" if params.experimental.get(name) else "active"
        assert by_name[name]["status"] == expected
    assert by_name["historical"]["status"] == (
        "experimental" if params.experimental["historical"] else "active"
    )
    assert by_name["baseline_50"]["status"] == "active"


def _mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def _hand_ece(rows: list[Settlement]) -> float:
    bins: dict[int, list[Settlement]] = {}
    for s in rows:
        p = cast(float, s.forecast.p_up)
        bins.setdefault(
            sum(1 for e in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9) if p >= e), []
        ).append(s)
    total = 0.0
    for items in bins.values():
        p = _mean([cast(float, s.forecast.p_up) for s in items])
        y = _mean([float(s.outcome_up) for s in items])
        total += len(items) / len(rows) * abs(y - p)
    return total


def test_metrics_equal_independent_computation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_router, "load_walkforward_report", lambda: None)
    status, body = get("/v1/agents/trend/metrics")
    assert status == 200
    all_rows = DATA.settlements(["trend", "baseline_50", "baseline_freq"])
    for block, rows in (
        (body["live"], [s for s in all_rows if s.forecast.key.as_of_ms % 86_400_000 == 0]),
        (body["live_all_hours"], all_rows),
    ):
        own = [s for s in rows if s.forecast.key.agent == "trend"]
        p = [cast(float, s.forecast.p_up) for s in own]
        y = [float(s.outcome_up) for s in own]
        assert block["n"] == len(own)
        assert block["brier"] == pytest.approx(
            _mean([(a - b) ** 2 for a, b in zip(p, y, strict=True)]), abs=1e-12
        )
        assert block["ece"] == pytest.approx(_hand_ece(own), abs=1e-12)
        keys = {(s.forecast.key.asset, s.forecast.key.as_of_ms) for s in own}
        b50 = [
            s
            for s in rows
            if s.forecast.key.agent == "baseline_50"
            and (s.forecast.key.asset, s.forecast.key.as_of_ms) in keys
        ]
        assert block["brier_baseline_50"] == pytest.approx(_mean([0.25] * len(b50)), abs=1e-12)
        assert block["experimental"] == (block["ece"] > 0.05)
        assert block["enough"] == (block["n"] >= 30)
        assert sum(r["n"] for r in block["by_regime"]) == block["n"]
    assert body["live"]["n"] * 3 == body["live_all_hours"]["n"]  # godziny 0, 6 i 13
    assert body["live_unsettleable"] == 2
    assert body["walk_forward"] is None  # przed kalibracją
    risk = get("/v1/agents/risk/metrics")[1]["live"]
    assert risk["brier"] is None
    assert risk["experimental"] is None
    assert 0 <= risk["coverage_90"] <= 1
    assert get("/v1/agents/nieznany/metrics")[0] == 404
    assert get("/v1/agents/Zla-Nazwa/metrics")[0] == 422


def test_metrics_walk_forward_block_from_report(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = {
        "first_day": "2024-01-01T00:00:00Z",
        "last_day": "2026-11-30T00:00:00Z",
        "agents": [
            {
                "agent": "trend",
                "metrics": {
                    "n": 100, "brier": 0.249, "log_loss": 0.69, "ece": 0.02, "pinball": None,
                    "coverage_90": None, "coverage_50": None,
                    "bins": [{"bin": 5, "n": 100, "mean_p": 0.52, "freq_up": 0.5}],
                },
                "brier_baseline_50": 0.25, "brier_baseline_freq": 0.2499, "experimental": False,
            }
        ],
        "by_regime": [
            {"agent": "trend", "regime": "range", "horizon": "1d",
             "metrics": {"n": 100, "brier": 0.249, "ece": 0.02, "coverage_90": None}}
        ],
    }  # fmt: skip
    monkeypatch.setattr(analysis_router, "load_walkforward_report", lambda: doc)
    body = get("/v1/agents/trend/metrics")[1]
    wf = body["walk_forward"]
    assert (wf["n"], wf["brier"], wf["brier_baseline_50"]) == (100, 0.249, 0.25)
    assert wf["calibration"] == [{"bin": 5, "n": 100, "mean_p": 0.52, "freq_up": 0.5}]
    assert wf["by_regime"][0]["regime"] == "range"
    assert body["walk_forward_period"] == "2024-01-01T00:00:00Z … 2026-11-30T00:00:00Z"
    assert get("/v1/agents/risk/metrics")[1]["walk_forward"] is None  # brak wiersza w raporcie


def test_metrics_walk_forward_from_committed_report() -> None:
    """Blok walk-forward = wiersz agenta w `agents/config/walkforward.json` (źródło oznaczone
    okresem raportu)."""
    doc = load_walkforward_report()
    assert doc is not None
    for name in ("trend", "regime", "historical", "risk"):
        row = next(r for r in doc["agents"] if r["agent"] == name)
        body = get(f"/v1/agents/{name}/metrics")[1]
        wf = body["walk_forward"]
        assert wf["n"] == row["metrics"]["n"]
        assert wf["brier"] == row["metrics"]["brier"]
        assert wf["ece"] == row["metrics"]["ece"]
        assert wf["coverage_90"] == row["metrics"]["coverage_90"]
        assert wf["experimental"] == row["experimental"]
        assert body["walk_forward_period"] == f"{doc['first_day']} … {doc['last_day']}"


def test_analysis_not_configured_is_503() -> None:
    bare = TestClient(create_app(reader()))
    assert status_of(bare, f"/v1/assets/{BTC}/evidence")[0] == 503
    assert status_of(bare, "/v1/agents/trend/metrics")[0] == 503
    assert status_of(bare, "/v1/agents")[0] == 200  # rejestr z kodu, bez bazy
