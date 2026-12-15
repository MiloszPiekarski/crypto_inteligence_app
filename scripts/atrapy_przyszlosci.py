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
import random
from pathlib import Path
from typing import Any

from goatcash.http_api.signals import funding_out
from goatcash.signals._impl.paths import _conformal_doc  # pyright: ignore[reportPrivateUsage]
from goatcash.signals.api import (
    Band,
    FundingService,
    InMemoryFundingReader,
    confident_set,
    load_funding,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "apps" / "web" / "e2e" / "fixtures"
# BTC: bardzo niskie wahania (większość prognoz pokazana, kilka pominiętych); ETH: wysokie
# (dna pominięte). Razem pokrywają oba warianty tekstów strony.
REGIME = {"BTC": "bardzo_niskie", "ETH": "wysokie"}
# Funding: BTC ze stawką niską (przedziały i znak), ETH ze stawką bazową (tylko przedziały).
FUNDING_LAST = {"BTC": 5e-5, "ETH": 1e-4}
H = 3_600_000
SHARE_NEGATIVE, SHARE_BASE = 0.2, 0.45  # udział stawek ujemnych i bazowych w atrapie
KINDS = ("bands", "floors", "ceilings", "touch_floors", "touch_ceilings")


def band(b: Band) -> dict[str, Any]:
    return {
        "level": b.level, "low": b.low, "high": b.high, "measured": b.measured,
        "cases": b.cases, "worst_year": b.worst_year, "months": b.months,
    }  # fmt: skip


def funding(d: dict[str, Any]) -> dict[str, Any] | None:
    """Pole `funding` tą samą drogą co API (`FundingService` + `funding_out`; recenzja S10b,
    D2): 100 dni rozliczeń co 8 h dla 8 par (kalibracja na żywo), ostatnie przed `as_of`."""
    as_of = int(dt.datetime.fromisoformat(d["as_of"].replace("Z", "+00:00")).timestamp() * 1000)
    last = as_of - as_of % (8 * H)
    rng = random.Random(4)  # noqa: S311 (atrapa, nie kryptografia)
    rows: dict[tuple[str, str, str], list[tuple[int, float]]] = {}
    for base in ("BTC", "ETH", "P1", "P2", "P3", "P4", "P5", "P6"):
        series: list[tuple[int, float]] = []
        for i in range(299, -1, -1):
            u = rng.random()
            if u < SHARE_NEGATIVE:
                r = rng.uniform(-2e-4, -1e-6)
            elif u < SHARE_NEGATIVE + SHARE_BASE:
                r = 1e-4
            else:
                r = rng.uniform(1e-6, 9.9e-5)
            series.append((last - i * 8 * H, r))
        if base in FUNDING_LAST:
            series[-2] = (series[-2][0], 1e-4)
            series[-1] = (series[-1][0], FUNDING_LAST[base])
        rows[(base, "USDT", "bybit")] = series
    v = FundingService(InMemoryFundingReader(rows), load_funding(), "USDT").forecast(
        d["asset"], as_of
    )
    return None if v is None else funding_out(v).model_dump(mode="json")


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
