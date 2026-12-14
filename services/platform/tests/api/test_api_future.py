"""Endpoint ścieżek przyszłości (E19b, S3): kształt odpowiedzi, za mało historii, walidacja."""

from __future__ import annotations

import random
from typing import Any, cast

from api_data import NAMES, QUOTE, _series  # pyright: ignore[reportPrivateUsage]
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.http_api.app import create_app
from goatcash.marketdata.api import HOUR_MS, InMemoryReader, asset_public_id
from goatcash.signals.api import PATH_LEVELS, TOUCH_GRID

T0 = 1_760_000_000_000 // HOUR_MS * HOUR_MS


def _client() -> TestClient:
    rng = random.Random(5)
    start = T0 - 45 * 24 * HOUR_MS
    refs = _series("BTC", start, 45 * 24, rng) + _series("ETH", start, 10 * 24, rng)
    reader = InMemoryReader(QUOTE, NAMES, refs, {})
    return TestClient(create_app(reader))


def _get(client: TestClient, url: str, **params: Any) -> tuple[int, Any]:
    r = cast(Response, client.get(url, params=params))  # pyright: ignore[reportUnknownMemberType]
    return r.status_code, r.json()


def test_future_endpoint() -> None:
    client = _client()
    code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon="7d")
    assert code == 200
    assert body["horizon_hours"] == 168
    assert body["step_hours"] == 4
    assert len(body["steps"]) == 43
    assert len(body["paths"]) == 100
    assert [q["p"] for q in body["quantiles"]] == list(PATH_LEVELS)
    assert [t["move"] for t in body["touch"]] == list(TOUCH_GRID)
    assert "nie prognoza kierunku" in body["note"]
    assert body["disclaimer"]
    code, _ = _get(client, f"/v1/assets/{asset_public_id('ETH')}/future")
    assert code == 404  # 10 dni historii: za mało
    code, _ = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon="2d")
    assert code == 422
