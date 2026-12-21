"""Perspektywa ceny na 24 h w API (poprawki interfejsu 10.12.2026, punkt 5; S27d, decyzja S47).

- zakres 80% i szanse ruchu > 5% z kwantyli z w (godzina, koszyk wahań) (`outlook_chances`):
  wartości referencyjne z rozkładu normalnego liczone niezależnie (`statistics.NormalDist`),
  liczba tylko od 3% do 12,5%, granice „mniej niż 3%” i „ponad X%” koszyka, dni FOMC/CPI bez
  zakresu i szans, mapy izotoniczne spadku i wzrostu, odrzucenie złych kwantyli;
- koszyk wahań z zamknięć 1 h (`outlook_bucket`): szereg o znanym stosunku σ_EWMA do mediany
  wahań dobowych, za krótka historia = brak;
- konfiguracja: kwantyle niemalejące w każdej godzinie i koszyku, blok „sprawdzone” równy
  raportowi pomiaru (`docs/praca/raport-sygnaly-s27d/wynik.json`) i w ±3 pkt bez zaokrągleń,
  każda komórka (koszyk × przedział co 2,5 pkt, grupa godzin × przedział) w ±3 pkt, granice
  prawdziwe w każdym koszyku i grupie godzin (niezależna recenzja 21.12.2026, K1, W1–W3, D1);
- wahania na tle normy: szereg o znanym odchyleniu (zwroty ±a, więc odchylenie z próby
  okna 30 dni = a·√(30/29)), za krótka historia = brak;
- `GET /v1/assets/{id}/outlook`: liczby zgodne z `build` (bez świeżego Ryzyka albo koszyka
  bez liczb), informacja o braku porady, 404 bez aktywa albo bez aktualnej oceny.
"""

from __future__ import annotations

import json
import math
from importlib.resources import files
from pathlib import Path
from statistics import NormalDist
from typing import Any, cast

import numpy as np
import pytest
from api_data import analysis, assessments, clock, reader
from fastapi.testclient import TestClient
from httpx import Response
from hypothesis import given
from hypothesis import strategies as st

from goatcash.fusion.api import load_rules, load_templates
from goatcash.http_api import outlook
from goatcash.http_api.app import create_app
from goatcash.http_api.schemas import Assessment
from goatcash.marketdata.api import asset_public_id
from goatcash.signals.api import (
    OUTLOOK_LEVELS,
    Prob,
    outlook_bounds,
    outlook_bucket,
    outlook_chances,
    outlook_check,
    outlook_knots,
    outlook_z,
)

client = TestClient(
    create_app(reader(), analysis_reader=analysis(), assessment_reader=assessments(), clock=clock)
)
BTC, SOL = asset_public_id("BTC"), asset_public_id("SOL")
TEMPLATES = load_templates(r.code for r in load_rules().rules)
N = NormalDist()
NORMAL_Z = [N.inv_cdf(p) for p in OUTLOOK_LEVELS]
REPO = Path(__file__).resolve().parents[4]
BUCKETS = ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie")


def get(url: str) -> Response:
    return cast(Response, client.get(url))  # pyright: ignore[reportUnknownMemberType]


def test_range_reference_normal() -> None:
    # 0,1 i 0,9 są węzłami siatki: zakres = Φ⁻¹(0,1)·σ i Φ⁻¹(0,9)·σ = ∓1,2815516·0,05
    c = outlook_chances(NORMAL_Z, 0.05, macro=False)
    assert c.low == pytest.approx(-1.2815516 * 0.05, abs=1e-7)
    assert c.high == pytest.approx(1.2815516 * 0.05, abs=1e-7)
    assert c.mid == pytest.approx(0.0, abs=1e-12)


def test_chances_reference_normal() -> None:
    # σ = 0,035: P(z < ln 0,95 / 0,035) = Φ(−1,4655) = 0,0714 (siatka co 1 pkt: liniowo,
    # błąd ≤ 0,001); wzrost: 1 − Φ(ln 1,05 / 0,035) = 1 − Φ(1,3940) = 0,0817
    c = outlook_chances(NORMAL_Z, 0.035, macro=False)
    assert c.drop is not None
    assert c.rise is not None
    assert c.drop.kind == "value"
    assert c.rise.kind == "value"
    assert c.drop.p == pytest.approx(N.cdf(math.log(0.95) / 0.035), abs=1e-3)
    assert c.rise.p == pytest.approx(1 - N.cdf(math.log(1.05) / 0.035), abs=1e-3)


def test_bounds_below_and_above() -> None:
    calm = outlook_chances(NORMAL_Z, 0.01, macro=False)  # Φ(−5,1) ≈ 0: „mniej niż 3%”
    assert calm.drop == Prob("below", 0.03)
    assert calm.rise == Prob("below", 0.03)
    wild = outlook_chances(NORMAL_Z, 0.2, macro=False)  # Φ(−0,26) = 0,40 ≥ 12,5%: „ponad 10%”
    assert wild.drop == Prob("above", 0.10)
    assert wild.rise == Prob("above", 0.10)
    # σ = 0,05: 15,2% i 16,5% to już powyżej 12,5%: tylko granica koszyka (recenzja W1, D1)
    mid = outlook_chances(NORMAL_Z, 0.05, macro=False, above=(0.10, 0.05))
    assert mid.drop == Prob("above", 0.10)
    assert mid.rise == Prob("above", 0.05)


def test_macro_day_has_range_but_no_chances() -> None:
    c = outlook_chances(NORMAL_Z, 0.05, macro=True)
    assert c.drop is None
    assert c.rise is None
    assert c.low < 0 < c.high


def test_knots_map_raw_chance() -> None:
    # mapa ×0,5: surowe 0,15248 → 0,07624
    half = ((0.0, 1.0), (0.0, 0.5))
    same = ((0.0, 1.0), (0.0, 1.0))
    c = outlook_chances(NORMAL_Z, 0.05, macro=False, knots=(half, same))
    assert c.drop is not None
    assert c.drop.p == pytest.approx(0.5 * N.cdf(math.log(0.95) / 0.05), abs=1e-3)
    assert c.rise == Prob("above", 0.10)  # osobna mapa wzrostu: bez zmiany, 16,5% ≥ 12,5%


@pytest.mark.parametrize(
    ("z", "sigma"),
    [
        (NORMAL_Z[:-1], 0.05),
        (list(reversed(NORMAL_Z)), 0.05),
        (NORMAL_Z, 0.0),
        (NORMAL_Z, math.nan),
    ],
)
def test_rejects_bad_input(z: list[float], sigma: float) -> None:
    with pytest.raises(ValueError, match=r"niepoprawne|σ_24h"):
        outlook_chances(z, sigma, macro=False)


@given(st.floats(0.003, 0.5), st.sampled_from(BUCKETS), st.integers(0, 23))
def test_chances_bounded_and_ordered(sigma: float, bucket: str, hour: int) -> None:
    z = outlook_z(bucket, hour)
    assert z is not None
    bounds = outlook_bounds(bucket)
    c = outlook_chances(z, sigma, macro=False, knots=outlook_knots(bucket), above=bounds)
    assert c.low <= c.mid <= c.high
    for p, bound in zip((c.drop, c.rise), bounds, strict=True):
        assert p is not None
        assert (p.kind, p.p) in {("below", 0.03), ("above", bound)} or 0.03 <= p.p < 0.125


def _hourly(n: int, a: float, burst: float = 1.0) -> list[float]:
    """Zwroty ±a, a w ostatnich 48 h ±a·burst (σ_EWMA rośnie, mediana dobowa nie)."""
    closes = [100.0]
    for i in range(n):
        step = a * (burst if i >= n - 48 else 1.0)
        closes.append(closes[-1] * math.exp(step if i % 2 == 0 else -step))
    return closes


def test_bucket_from_hourly_closes() -> None:
    # stałe ±a: σ_EWMA = a (wariancja z próby na starcie: a²·24/23, potem → a²), mediana
    # wahań dobowych = a·√(24/23) ≈ 1,0215·a, stosunek ≈ 0,98: „zwykle” (0,9 ≤ r < 1,15)
    assert outlook_bucket(_hourly(800, 0.01)) == "zwykle"
    # ostatnie 48 h ×3: σ_EWMA ≈ 3a (λ = 0,94, po 48 h waga starej wariancji 0,05), r > 1,5
    assert outlook_bucket(_hourly(800, 0.01, burst=3.0)) == "bardzo_wysokie"
    assert outlook_bucket(_hourly(700, 0.01)) is None  # mniej niż 720 zwrotów
    assert outlook_bucket([]) is None


def test_config_quantiles_and_check_match_report() -> None:
    doc = json.loads(
        files("goatcash.signals").joinpath("config/outlook_recal.json").read_text("utf-8")
    )
    assert tuple(doc["levels"]) == OUTLOOK_LEVELS
    for hour in range(24):
        for bucket in BUCKETS:
            z = outlook_z(bucket, hour)
            assert z is not None
            assert all(np.diff(z) >= 0)
    for bucket in BUCKETS:
        knots = outlook_knots(bucket)
        assert knots is not None
        for x, y in knots:
            assert len(x) == len(y)
            assert all(np.diff(x) >= 0)
            assert all(np.diff(y) >= 0)
        assert all(b in {0.05, 0.10} for b in outlook_bounds(bucket))
    check = outlook_check()
    report = json.loads((REPO / "docs/praca/raport-sygnaly-s27d/wynik.json").read_text())
    assert check["range_80_coverage"] == round(report["range_80"]["wszystko"][0], 4)
    assert check["cases"] == report["test"]["cases"]
    # S47: zakres w ±3 pkt w całości i w każdej komórce godzina × koszyk wahań (recenzja K1),
    # podane liczby szans w ±3 pkt bez zaokrągleń (W2) w każdej komórce (W1)
    assert abs(check["range_80_coverage"] - 0.8) <= 0.03
    assert 0.77 <= check["range_80_bucket_min"] <= check["range_80_bucket_max"] <= 0.83
    assert all(abs(v[0] - 0.8) <= 0.03 for v in report["range_80_hour_bucket"].values())
    assert len(report["range_80_hour_bucket"]) == 24 * len(BUCKETS)
    assert check["chance_max_abs_error"] <= 0.03
    for side in ("drop", "rise"):
        cells = [c for k, v in report[side].items() if k.startswith("bins:") for c in v]
        assert cells
        assert all(abs(c["error"]) <= 0.03 for c in cells)
        assert all(0.03 <= c["predicted"] < 0.125 for c in cells)
        for key, v in report[side].items():
            if key.startswith("below:") and v is not None:  # W3: w każdym koszyku i godzinach
                assert v["realized"][0] < 0.03, key
            if key.startswith("above:koszyk:") and v is not None:  # D1: granica koszyka
                assert v["realized"][0] >= v["shown"], key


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


def test_build_without_risk_or_bucket_has_no_numbers() -> None:
    a = Assessment.model_validate(json.loads((FIXTURES / "assessment-BTC.json").read_text("utf-8")))
    for sigma, z in ((None, NORMAL_Z), (0.03, None)):
        o = outlook.build(a, sigma, [], z=z, macro=False)
        assert o.range_80 is None
        assert o.drop is None
        assert o.rise is None
        assert o.chances_hidden == "no_range"
        assert o.checked is None
    macro = outlook.build(a, 0.03, [], z=NORMAL_Z, macro=True)
    assert macro.range_80 is None  # w teście ok. 75% zamiast 80%: bez zakresu
    assert macro.drop is None
    assert macro.chances_hidden == "macro"
    assert macro.checked is not None


def test_endpoint_matches_build() -> None:
    body: dict[str, Any] = get(f"/v1/assets/{BTC}/outlook").json()
    ocena = get(f"/v1/assets/{BTC}/assessment?horizon=1d").json()
    assert body["assessment_id"] == ocena["assessment_id"]
    assert body["as_of"] == ocena["as_of"]
    assert body["disclaimer"] == TEMPLATES.disclaimer
    assert body["move_threshold"] == 0.05
    # dane testowe API mają za mało świec 1 h na koszyk wahań: bez liczb zamiast zgadywania
    assert body["range_80"] is None
    assert body["drop"] is None
    assert body["chances_hidden"] == "no_range"


@pytest.mark.parametrize("asset", [SOL, "00000000-0000-0000-0000-000000000000"])
def test_endpoint_404_without_asset_or_assessment(asset: object) -> None:
    assert get(f"/v1/assets/{asset}/outlook").status_code == 404


FIXTURES = Path(__file__).resolve().parents[4] / "apps" / "web" / "e2e" / "fixtures"
FIXTURE_BUCKET = "zwykle"  # atrapa ma 200 świec 1 h, za mało na koszyk: koszyk ustalony
FIXTURE_HOUR = 11  # godzina oceny w atrapie (as_of 11:00 UTC)


@pytest.mark.parametrize("symbol", ["BTC", "ETH"])
def test_panel_mock_outlook_is_computed_by_api(symbol: str) -> None:
    """Atrapa panelu (`e2e/fixtures/outlook-*.json`) = wynik `outlook.build` z atrapy oceny,
    dowodu Ryzyka, świec dziennych i koszyka „zwykle”, żeby testy e2e nie pokazywały liczb
    spoza API."""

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
    expected = outlook.build(
        assessment, sigma, closes, z=outlook_z(FIXTURE_BUCKET, FIXTURE_HOUR), macro=False,
        bucket=FIXTURE_BUCKET,
    ).model_dump(mode="json")  # fmt: skip
    assert read("outlook") == expected
