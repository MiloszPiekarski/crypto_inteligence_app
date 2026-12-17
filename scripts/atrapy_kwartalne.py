"""Atrapy planów kontraktów kwartalnych (krok S12a) dla strony: pole `quarterly` w
`signals*.json` i `signal-*.json` liczone tą samą drogą co API (`quarterly_views` +
`_quarterly`) z cen przykładowych dla chwili `as_of` atrapy (2026-12-05 11:10 UTC):
BTC z premią ponad progiem (plan), ETH pod progiem (brak sygnału); w wariancie „brak”
oba pod progiem.

Użycie: `uv run python scripts/atrapy_kwartalne.py`, potem `scripts/web_fixtures_check.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from goatcash.http_api.signals import _quarterly  # pyright: ignore[reportPrivateUsage]
from goatcash.signals.api import QuarterlyRow, load_quarterly, quarterly_views

FIXTURES = Path(__file__).resolve().parents[1] / "apps" / "web" / "e2e" / "fixtures"
NOW = 1_796_469_000_000  # 2026-12-05 11:10 UTC (as_of atrap sygnałów)
EXPIRY = 1_806_048_000_000  # 2027-03-26 08:00 UTC (wygaśnięcie kontraktów *_270326)
H = 3_600_000
TS = NOW // H * H - H


def plans(btc_future: float) -> list[dict[str, Any]]:
    cfg = load_quarterly()
    expiry = EXPIRY  # ok. 111 dni do wygaśnięcia
    rows = [
        QuarterlyRow("BTC", "BTCUSDT_270326", expiry, TS, 90_000.0, btc_future),
        QuarterlyRow("ETH", "ETHUSDT_270326", expiry, TS, 3_000.0, 3_006.0),
    ]
    return [_quarterly(cfg, v).model_dump(mode="json") for v in quarterly_views(cfg, rows, NOW)]


def main() -> None:
    signal = plans(92_500.0)  # premia 2,8%: ok. 8,5% rocznie po kosztach
    calm = plans(90_300.0)  # premia 0,33%: poniżej progu
    for name, q in (("signals.json", signal), ("signals-brak.json", calm)):
        fn = FIXTURES / name
        d = json.loads(fn.read_text("utf-8"))
        d["quarterly"] = q
        fn.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", "utf-8")
    for name, base, q in (
        ("signal-BTC.json", "BTC", signal),
        ("signal-ETH.json", "ETH", signal),
        ("signal-BTC-brak.json", "BTC", calm),
    ):
        fn = FIXTURES / name
        d = json.loads(fn.read_text("utf-8"))
        d["quarterly"] = [x for x in q if x["asset"] == base]
        fn.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print({x["contract"]: (x["signal"], round(x["annual"], 4)) for x in signal})


if __name__ == "__main__":
    main()
