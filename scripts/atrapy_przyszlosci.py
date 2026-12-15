"""Atrapy `GET /v1/assets/{id}/future` dla strony (krok S10a): pole `confident` liczone tą
samą funkcją co API (`confident_set`) z ceny i σ atrapy, w koszyku wahań stałym dla waluty
(ten sam dla 24 h i 7 dni, jak w produkcji; recenzja S10a, D1). Prognoza wahań doby zgodna
z koszykiem (r < 1: mniejsze, r > 1: większe), trafność z konfiguracji.

Użycie: `uv run python scripts/atrapy_przyszlosci.py` (nadpisuje
`apps/web/e2e/fixtures/future-*.json`); potem `uv run python scripts/web_fixtures_check.py`.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from goatcash.signals._impl.paths import _conformal_doc  # pyright: ignore[reportPrivateUsage]
from goatcash.signals.api import Band, confident_set, funding_forecast, load_funding

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "apps" / "web" / "e2e" / "fixtures"
# BTC: bardzo niskie wahania (większość prognoz pokazana, kilka pominiętych); ETH: wysokie
# (dna pominięte). Razem pokrywają oba warianty tekstów strony.
REGIME = {"BTC": "bardzo_niskie", "ETH": "wysokie"}
# Funding: BTC ze stawką niską (przedziały i znak), ETH ze stawką bazową (tylko przedziały).
FUNDING_LAST = {"BTC": 5e-5, "ETH": 1e-4}
H = 3_600_000
KINDS = ("bands", "floors", "ceilings", "touch_floors", "touch_ceilings")


def band(b: Band) -> dict[str, Any]:
    return {
        "level": b.level, "low": b.low, "high": b.high, "measured": b.measured,
        "cases": b.cases, "worst_year": b.worst_year, "months": b.months,
    }  # fmt: skip


def funding(d: dict[str, Any]) -> dict[str, Any] | None:
    """Pole `funding` jak w API: rozliczenia co 8 h, ostatnie przed `as_of` atrapy."""
    as_of = int(dt.datetime.fromisoformat(d["as_of"].replace("Z", "+00:00")).timestamp() * 1000)
    last = as_of - as_of % (8 * H)
    rate = FUNDING_LAST[d["asset"]]
    v = funding_forecast(load_funding(), [(last - 8 * H, 1e-4), (last, rate)], as_of)
    if v is None:
        return None

    def iso(ms: int) -> str:
        return dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "exchange": "bybit",
        "last_rate": v.last_rate,
        "last_at": iso(v.last_ms),
        "next_at": iso(v.next_ms),
        "interval_hours": v.interval_h,
        "regime": v.regime,
        "bands": [
            {
                "level": b.level,
                "low": b.low,
                "high": b.high,
                "measured": b.measured,
                "cases": b.cases,
                "worst_year": b.worst_year,
                "months": b.months,
            }
            for b in v.bands
        ],
        "sign": None
        if v.sign is None
        else {
            "positive": v.sign.positive,
            "level": v.sign.level,
            "measured": v.sign.measured,
            "cases": v.sign.cases,
            "worst_year": v.sign.worst_year,
            "months": v.sign.months,
        },
        "omitted": v.omitted,
        "period_from": v.period_from.isoformat(),
        "period_to": v.period_to.isoformat(),
    }


def main() -> None:
    doc = _conformal_doc()
    vol = doc["horizons"]["24"]["volatility"]
    for fn in sorted(FIXTURES.glob("future-*.json")):
        d = json.loads(fn.read_text("utf-8"))
        regime = REGIME[d["asset"]]
        main_set = confident_set(doc, d["horizon_hours"], d["price"], d["sigma_1h"], regime)
        month = confident_set(doc, 720, d["price"], d["sigma_1h"], regime)
        old = d["confident"]
        higher = regime in ("wysokie", "bardzo_wysokie")
        c: dict[str, Any] = {k: [band(b) for b in getattr(main_set, k)] for k in KINDS}
        c["omitted"] = main_set.omitted
        c["volatility_regime"] = regime
        c["month"] = {
            "horizon_hours": 720,
            **{k: [band(b) for b in getattr(month, k)] for k in KINDS},
            "omitted": month.omitted,
            "months": month.months,
        }
        if d["horizon_hours"] == 24:  # noqa: PLR2004 (prognoza wahań tylko na dobę)
            c["volatility_higher"] = higher
            c["volatility_accuracy"] = vol[
                "when_high_predicted" if higher else "when_low_predicted"
            ]
            c["volatility_cases"] = vol["cases"]
        else:
            c["volatility_higher"] = None
            c["volatility_accuracy"] = None
            c["volatility_cases"] = None
        c["period_from"] = old["period_from"]
        c["period_to"] = doc["period"]["to"]
        d["confident"] = c
        d["funding"] = funding(d)
        fn.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(fn.name, regime, {k: len(c[k]) for k in KINDS}, "pominięte", c["omitted"])


if __name__ == "__main__":
    main()
