"""`GET /v1/assets/{id}/explanation` (rozszerzenie E8, G8p2 `shap-evidence`): „Dlaczego?”.

- Odpowiedź = fakty SHAP ostatniego dowodu `ml_forecaster` (zbudowane prawdziwym
  `goatcash.ml.api.shap_facts`), z opisem cechy z definicji fs-1p, `output` = base + top 5
  + reszta, `disclaimer`.
- 404 (nigdy częściowe wyjaśnienie): nieznane aktywo, brak dowodu ML, dowód bez faktów SHAP
  (sprzed rozszerzenia), fakty niespójne (zła kolejność, nieznana cecha, brak klucza),
  dowód starszy niż 2 h (jak ocena E9).
"""

from __future__ import annotations

import math
import random
from datetime import timedelta
from typing import Any, cast
from uuid import UUID

import pytest
from api_data import START_MS, analysis, clock, reader
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.agents.api import AgentRef, Evidence, InMemoryAnalysisReader
from goatcash.features.api import FEATURE_NAMES, FS_1P
from goatcash.http_api.app import create_app
from goatcash.marketdata.api import HOUR_MS, asset_public_id
from goatcash.ml.api import AGENT_NAME, Contribution, Explanation, shap_facts

DAY_MS = 24 * HOUR_MS
AS_OF = clock() - timedelta(hours=1)
BTC = asset_public_id("BTC")


def explanation(target: str, rng: random.Random) -> Explanation:
    contributions = tuple(
        Contribution(n, rng.choice([math.nan, rng.uniform(-2, 2)]), rng.uniform(-0.3, 0.3))
        for n in FEATURE_NAMES
    )
    base = -0.02 if target == "direction" else 0.001
    output = base + math.fsum(c.contribution for c in contributions)
    return Explanation(target=target, base=base, output=output, contributions=contributions)  # pyright: ignore[reportArgumentType]


def ml_evidence(facts: dict[str, Any], *, as_of: Any = AS_OF, asset: str = "BTC") -> Evidence:
    return Evidence(
        evidence_id=UUID(int=random.Random(7).getrandbits(128) | (0x7 << 76)),
        agent=AgentRef(name=AGENT_NAME, version="0.1.0"),
        model_version="0123456789abcdef",
        asset=asset,
        horizon="1d",
        as_of=as_of,
        data_cutoff=as_of,
        p_up=0.57,
        quantiles=None,
        regime_view=None,
        facts={"q10_ret_24h": -0.03, **facts},
        invalidation="Prognoza traci ważność po 24 h.",
        status="active",
    )


def app_with(*evidence: Evidence) -> TestClient:
    base = analysis()
    data = InMemoryAnalysisReader([*base.latest_evidence("BTC", None), *evidence])
    return TestClient(create_app(reader(), analysis_reader=data, clock=clock))


def get(app: TestClient, asset: UUID = BTC) -> tuple[int, Any]:
    response = cast(Response, app.get(f"/v1/assets/{asset}/explanation"))  # pyright: ignore[reportUnknownMemberType]
    return response.status_code, response.json()


def good_facts(seed: int = 1) -> tuple[dict[str, Any], dict[str, Explanation]]:
    rng = random.Random(seed)
    ex = {"direction": explanation("direction", rng), "q50": explanation("q50", rng)}
    return dict(shap_facts(ex)), ex  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize("seed", range(20))
def test_explanation_equals_evidence_facts(seed: int) -> None:
    facts, ex = good_facts(seed)
    status, body = get(app_with(ml_evidence(facts)))
    assert status == 200
    assert body["asset"] == "BTC"
    assert body["horizon"] == "1d"
    assert body["p_up"] == 0.57
    assert body["model_version"] == "0123456789abcdef"
    assert "nie jest porad" in body["disclaimer"]
    descriptions = {f.name: f.description for f in FS_1P}
    parts = (("direction", "direction", "logit"), ("median", "q50", "log_return"))
    for key, target, space in parts:
        part, expected = body[key], ex[target]
        assert part["space"] == space
        assert part["base"] == expected.base
        assert [c["feature"] for c in part["top"]] == [c.feature for c in expected.top()]
        assert [c["rank"] for c in part["top"]] == [1, 2, 3, 4, 5]
        for got, want in zip(part["top"], expected.top(), strict=True):
            assert got["contribution"] == want.contribution
            assert got["description"] == descriptions[want.feature]
            assert got["value"] == (want.value if math.isfinite(want.value) else None)
        assert part["output"] == pytest.approx(expected.output, abs=1e-12)
        assert part["rest"] == pytest.approx(expected.rest(), abs=1e-15)


def broken(change: str) -> dict[str, Any]:
    facts, _ = good_facts(3)
    if change == "no_shap":
        return {k: v for k, v in facts.items() if not k.startswith("shap_")}
    if change == "missing_key":
        del facts["shap_q50_3_contrib"]
    elif change == "unknown_feature":
        facts["shap_dir_2_feature"] = "cena_jutro"
    elif change == "order":
        facts["shap_dir_1_contrib"], facts["shap_dir_5_contrib"] = (
            facts["shap_dir_5_contrib"],
            facts["shap_dir_1_contrib"],
        )
    elif change == "duplicate":
        facts["shap_q50_2_feature"] = facts["shap_q50_1_feature"]
    elif change == "text_number":
        facts["shap_dir_base"] = "0.1"
    elif change == "bool_number":
        facts["shap_dir_rest"] = True
    return facts


@pytest.mark.parametrize(
    "change",
    [
        "no_shap",
        "missing_key",
        "unknown_feature",
        "order",
        "duplicate",
        "text_number",
        "bool_number",
    ],
)
def test_incomplete_or_inconsistent_facts_give_404(change: str) -> None:
    status, body = get(app_with(ml_evidence(broken(change))))
    assert status == 404
    assert body["title"]
    assert "wyjaśnienia" in body["detail"]


def test_stale_or_missing_evidence_gives_404() -> None:
    facts, _ = good_facts()
    stale = ml_evidence(facts, as_of=clock() - timedelta(hours=2, minutes=1))
    assert get(app_with(stale))[0] == 404
    fresh = ml_evidence(facts, as_of=clock() - timedelta(hours=2))
    assert get(app_with(fresh))[0] == 200
    assert get(app_with())[0] == 404  # brak dowodu ml_forecaster
    assert get(app_with(ml_evidence(facts)), asset_public_id("NIEMA"))[0] == 404
    assert START_MS > 0


def test_other_asset_evidence_is_not_used() -> None:
    facts, _ = good_facts()
    eth = ml_evidence(facts, asset="ETH")
    assert get(app_with(eth))[0] == 404
    assert get(app_with(eth), asset_public_id("ETH"))[0] == 200
