"""Atrapy `GET /v1/assets/{id}/future` dla strony (krok S10a): pole `confident` liczone tą
samą funkcją co API (`confident_set`) z ceny i σ atrapy, w koszyku wahań stałym dla waluty
(ten sam dla 24 h i 7 dni, jak w produkcji; recenzja S10a, D1). Prognoza wahań doby zgodna
z koszykiem (r < 1: mniejsze, r > 1: większe), trafność z konfiguracji.

Użycie: `uv run python scripts/atrapy_przyszlosci.py` (nadpisuje
`apps/web/e2e/fixtures/future-*.json`); potem `uv run python scripts/web_fixtures_check.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from goatcash.signals._impl.paths import _conformal_doc  # pyright: ignore[reportPrivateUsage]
from goatcash.signals.api import Band, confident_set

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "apps" / "web" / "e2e" / "fixtures"
# BTC: bardzo niskie wahania (większość prognoz pokazana, kilka pominiętych); ETH: wysokie
# (dna pominięte). Razem pokrywają oba warianty tekstów strony.
REGIME = {"BTC": "bardzo_niskie", "ETH": "wysokie"}
KINDS = ("bands", "floors", "ceilings", "touch_floors", "touch_ceilings")


def band(b: Band) -> dict[str, Any]:
    return {
        "level": b.level, "low": b.low, "high": b.high, "measured": b.measured,
        "cases": b.cases, "worst_year": b.worst_year, "months": b.months,
    }  # fmt: skip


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
        fn.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(fn.name, regime, {k: len(c[k]) for k in KINDS}, "pominięte", c["omitted"])


if __name__ == "__main__":
    main()
