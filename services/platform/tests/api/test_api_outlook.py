"""Perspektywa ceny na 24 h w API (poprawki interfejsu 10.12.2026, punkt 5; D5: liczy API).

- interpolacja kwantyli i dystrybuanta kawałkami liniowa: wartości referencyjne policzone
  ręcznie (w komentarzach), granice poza 5–95%, płaski odcinek, własności (monotoniczność,
  spadek + wzrost ≤ 1);
- wahania na tle normy: szereg o znanym odchyleniu (zwroty ±a, więc odchylenie z próby
  okna 30 dni = a·√(30/29)), za krótka historia = brak;
- `GET /v1/assets/{id}/outlook`: liczby zgodne z kwantylami bieżącej oceny, informacja
  o braku porady, 404 bez aktywa albo bez aktualnej oceny.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, cast

import pytest
from api_data import analysis, assessments, clock, reader
from fastapi.testclient import TestClient
from httpx import Response
from hypothesis import given
from hypothesis import strategies as st

from goatcash.fusion.api import load_rules, load_templates
from goatcash.http_api import outlook
from goatcash.http_api.app import create_app
from goatcash.http_api.schemas import Assessment, Chance
from goatcash.marketdata.api import asset_public_id

Q = [-0.1, -0.04, 0.0, 0.03, 0.08]
client = TestClient(
    create_app(reader(), analysis_reader=analysis(), assessment_reader=assessments(), clock=clock)
)
BTC, SOL = asset_public_id("BTC"), asset_public_id("SOL")
TEMPLATES = load_templates(r.code for r in load_rules().rules)


def get(url: str) -> Response:
    return cast(Response, client.get(url))  # pyright: ignore[reportUnknownMemberType]


def test_quantile_interpolation_reference() -> None:
    # p = 0,1 między węzłami 0,05 i 0,25: −0,1 + (0,05 / 0,2) · 0,06 = −0,085
    assert outlook.quantile_at(Q, 0.1) == pytest.approx(-0.085)
    # p = 0,9 między 0,75 i 0,95: 0,03 + (0,15 / 0,2) · 0,05 = 0,0675
    assert outlook.quantile_at(Q, 0.9) == pytest.approx(0.0675)
    assert outlook.quantile_at(Q, 0.5) == 0.0
    assert outlook.quantile_at(Q, 0.05) == -0.1
    assert outlook.quantile_at(Q, 0.95) == 0.08
    with pytest.raises(ValueError, match="poza"):
        outlook.quantile_at(Q, 0.01)


def test_move_chances_reference() -> None:
    # spadek > 5%: x = ln 0,95 = −0,0512933; między q05 i q25:
    # 0,05 + (−0,0512933 + 0,1) / 0,06 · 0,2 = 0,2123557
    drop = outlook.cdf(Q, math.log(0.95))
    assert drop.kind == "value"
    assert drop.p == pytest.approx(0.2123557, abs=1e-6)
    # wzrost > 5%: x = ln 1,05 = 0,0487902; między q75 i q95:
    # 1 − (0,75 + (0,0487902 − 0,03) / 0,05 · 0,2) = 1 − 0,8251608 = 0,1748392
    rise = outlook.complement(outlook.cdf(Q, math.log(1.05)))
    assert rise.kind == "value"
    assert rise.p == pytest.approx(0.1748392, abs=1e-6)


def test_tails_give_only_bounds() -> None:
    narrow = [-0.02, -0.01, 0.0, 0.01, 0.02]
    assert outlook.cdf(narrow, math.log(0.95)) == Chance(kind="below", p=0.05)
    rise = outlook.complement(outlook.cdf(narrow, math.log(1.05)))
    assert rise.kind == "below"
    assert rise.p == pytest.approx(0.05)
    wide_up = [0.06, 0.07, 0.08, 0.09, 0.1]
    rise_up = outlook.complement(outlook.cdf(wide_up, math.log(1.05)))
    assert rise_up.kind == "above"
    assert rise_up.p == pytest.approx(0.95)


def test_flat_segment_takes_upper_end() -> None:
    assert outlook.cdf([-0.1, 0.0, 0.0, 0.0, 0.1], 0.0) == Chance(kind="value", p=0.75)


quantiles = st.lists(
    st.floats(-0.5, 0.5, allow_nan=False, allow_infinity=False), min_size=5, max_size=5
).map(sorted)


@given(quantiles, st.floats(-0.6, 0.6), st.floats(-0.6, 0.6))
def test_cdf_is_monotone(q: list[float], a: float, b: float) -> None:
    lo, hi = sorted((a, b))
    assert outlook.cdf(q, lo).p <= outlook.cdf(q, hi).p + 1e-12


@given(quantiles)
def test_drop_and_rise_never_exceed_one(q: list[float]) -> None:
    drop = outlook.cdf(q, math.log(0.95))
    rise = outlook.complement(outlook.cdf(q, math.log(1.05)))
    if drop.kind != "above" and rise.kind != "above":
        assert drop.p + rise.p <= 1 + 1e-12


def _alternating(days: int, a: float, start: float = 100.0) -> list[float]:
    closes = [start]
    for i in range(days):
        closes.append(closes[-1] * math.exp(a if i % 2 == 0 else -a))
    return closes


def test_volatility_vs_norm_reference() -> None:
    closes = _alternating(60, 0.02)  # 61 zamknięć, 60 zwrotów, 31 okien po 30
    v = outlook.volatility_vs_norm(0.04, closes)
    assert v is not None
    norm = 0.02 * math.sqrt(30 / 29)  # średnia 0, odchylenie z próby: √(30 a² / 29)
    assert v.norm == pytest.approx(norm)
    assert v.ratio == pytest.approx(0.04 / norm)  # ≈ 1,9664
    assert v.percentile == 1.0  # każde okno ma mniejszą zmienność niż 0,04
    assert (v.days, v.windows, v.window_days) == (61, 31, 30)
    calm = outlook.volatility_vs_norm(0.01, closes)
    assert calm is not None
    assert calm.percentile == 0.0
    assert calm.ratio < 1


def test_volatility_needs_history_and_positive_sigma() -> None:
    assert outlook.volatility_vs_norm(0.04, _alternating(58, 0.02)) is None  # 29 okien
    assert outlook.volatility_vs_norm(0.0, _alternating(60, 0.02)) is None
    assert outlook.volatility_vs_norm(0.04, [100.0] * 61) is None  # norma zero


def test_endpoint_matches_current_assessment() -> None:
    body: dict[str, Any] = get(f"/v1/assets/{BTC}/outlook").json()
    ocena = get(f"/v1/assets/{BTC}/assessment?horizon=1d").json()
    assert body["assessment_id"] == ocena["assessment_id"]
    assert body["as_of"] == ocena["as_of"]
    assert body["disclaimer"] == TEMPLATES.disclaimer
    assert body["move_threshold"] == 0.05
    q = [ocena["quantiles"][k] for k in ("q05", "q25", "q50", "q75", "q95")]
    assert body["range_80"]["low"] == pytest.approx(outlook.quantile_at(q, 0.1))
    assert body["range_80"]["high"] == pytest.approx(outlook.quantile_at(q, 0.9))
    assert body["range_80"]["mid"] == q[2]
    assert body["drop"] == outlook.cdf(q, math.log(0.95)).model_dump()
    assert body["rise"] == outlook.complement(outlook.cdf(q, math.log(1.05))).model_dump()


@pytest.mark.parametrize("asset", [SOL, "00000000-0000-0000-0000-000000000000"])
def test_endpoint_404_without_asset_or_assessment(asset: object) -> None:
    assert get(f"/v1/assets/{asset}/outlook").status_code == 404


FIXTURES = Path(__file__).resolve().parents[4] / "apps" / "web" / "e2e" / "fixtures"


@pytest.mark.parametrize("symbol", ["BTC", "ETH"])
def test_panel_mock_outlook_is_computed_by_api(symbol: str) -> None:
    """Atrapa panelu (`e2e/fixtures/outlook-*.json`) = wynik `outlook.build` z atrapy oceny,
    dowodu Ryzyka i świec dziennych, żeby testy e2e nie pokazywały liczb spoza API."""

    def read(name: str) -> Any:
        return json.loads((FIXTURES / f"{name}-{symbol}.json").read_text("utf-8"))

    assessment = Assessment.model_validate(read("assessment"))
    sigma = next(
        e["facts"]["sigma_24h"]
        for e in read("evidence")["items"]
        if e["agent"]["name"] == "risk" and e["status"] == "active"
    )
    closes = [
        float(c["close"])
        for c in reversed(json.loads((FIXTURES / f"candles-{symbol}-1d.json").read_text())["items"])
    ]
    expected = outlook.build(assessment, sigma, closes).model_dump(mode="json")
    assert read("outlook") == expected
