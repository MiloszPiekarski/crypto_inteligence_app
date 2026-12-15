"""Endpoint ścieżek przyszłości (E19b, S3): kształt odpowiedzi, za mało historii, walidacja."""

from __future__ import annotations

import json
import random
from pathlib import Path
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


def test_future_check_equals_measured_report() -> None:
    """Audyt W2 i recenzja S24: liczby „sprawdzone na danych” przy wykresie = wynik skryptu
    `ml/sygnaly/kalibracja_przyszlosci.py` zapisany w repo, nie wpisane ręcznie."""
    raw = json.loads(
        (
            Path(__file__).resolve().parents[4]
            / "docs/praca/raport-sygnaly/kalibracja-przyszlosci.json"
        ).read_text("utf-8")
    )
    client = _client()
    for horizon, hours in (("24h", "24h"), ("7d", "168h")):
        code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon=horizon)
        assert code == 200
        c, r = body["checked"], raw[hours]
        assert c["cases"] == r["n"]
        assert c["coverage_90"] == r["coverage_90"]
        assert c["coverage_50"] == r["coverage_50"]
        stop = [t for t in r["touch"] if t["level"] <= 0.05]
        errs = [abs(t[f"{s}_predicted"] - t[f"{s}_realized"]) for t in stop for s in ("down", "up")]
        assert abs(c["touch_mean_abs_error"] - sum(errs) / len(errs)) < 1e-4
        down = max(t["down_realized"] - t["down_predicted"] for t in stop)
        assert abs(c["down_underestimate_max"] - max(down, 0.0)) < 1e-4
        assert c["rare_predicted"] == r["reliability"][0]["predicted"]
        assert c["rare_realized"] == r["reliability"][0]["realized"]
        assert (c["period_from"], c["period_to"]) == ("2024-01-01", "2026-12-04")
        assert c["pairs"] == 20


def test_confident_forecast_equals_walk_forward_report() -> None:
    """S8: zmierzone pokrycie pasm w API = sprawdzenie walk-forward zapisane w repo."""
    raw = json.loads(
        (
            Path(__file__).resolve().parents[4] / "docs/praca/raport-sygnaly/pasma-conformal.json"
        ).read_text("utf-8")
    )
    client = _client()
    for horizon, hours in (("24h", "24h"), ("7d", "168h")):
        code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon=horizon)
        assert code == 200
        c, wf = body["confident"], raw[hours]["walk_forward"]
        for b in c["bands"]:
            assert b["measured"] == wf[f"dwustronne_{b['level']}"]["coverage"]
            assert b["low"] < body["price"] < b["high"]
            assert abs(b["measured"] - b["level"]) < 0.02  # pewność prawdziwa: ±2 pkt proc.
        for b in c["floors"]:
            assert b["measured"] == wf[f"nie_ponizej_{b['level']}"]["coverage"]
            assert b["low"] < body["price"]
        # S10: granice dotknięcia leżą dalej od ceny niż granice zamknięcia (ten sam poziom)
        for b in c["touch_floors"]:
            assert b["measured"] == wf[f"nie_dotknie_ponizej_{b['level']}"]["coverage"]
            f = next(x for x in c["floors"] if x["level"] == b["level"])
            assert b["low"] < f["low"] < body["price"]
        for b in c["touch_ceilings"]:
            assert b["measured"] == wf[f"nie_dotknie_powyzej_{b['level']}"]["coverage"]
            g = next(x for x in c["ceilings"] if x["level"] == b["level"])
            assert body["price"] < g["high"] < b["high"]
        assert len(c["touch_floors"]) == len(c["touch_ceilings"]) == 2
        # 30 dni: tylko prognozy, które trzymały pewność (reguła S27), zgodne z raportem
        m, wm = c["month"], raw["720h"]["walk_forward"]
        assert m is not None
        assert m["horizon_hours"] == 720
        shown = {
            f"{k}_{b['level']}"
            for kind, k in (
                ("bands", "dwustronne"), ("floors", "nie_ponizej"), ("ceilings", "nie_powyzej"),
                ("touch_floors", "nie_dotknie_ponizej"), ("touch_ceilings", "nie_dotknie_powyzej"),
            )
            for b in m[kind]
        }  # fmt: skip
        for key, e in wm.items():
            level = float(key.rsplit("_", 1)[1])
            ok = e["coverage"] >= level - 0.01 and min(e["by_year"].values()) >= level - 0.05
            assert (key in shown) == ok, key
        assert "nie_dotknie_ponizej_0.95" in shown
        assert "nie_ponizej_0.9" not in shown  # 86,7% przy obietnicy 90%: niepokazywana
        assert "dwustronne_0.95" not in shown  # 93,99% przy obietnicy 95%: o włos za mało
