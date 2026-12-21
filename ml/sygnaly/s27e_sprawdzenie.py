"""S27e (decyzja S47): wachlarz i szanse dotknięcia w każdym stanie rynku, na etykietach z
walk-forward (`ml/sygnaly/s27e_stany.py`, wynik `docs/praca/raport-sygnaly-s27e/ocena_stany.json`).

Wpisuje do `signals/config/future_check.json` blok `by_regime` każdego horyzontu: dni testu,
pokrycie pasma 90% (mapa R2 w koszyku wahań, jak na stronie) i największy błąd szansy dotknięcia
(T1b) w tym stanie. `reliable` tylko przy pokryciu w ±3 pkt od 90% i błędzie dotknięć ≤ 3 pkt
(wartości punktowe, bez łagodzenia przedziałem); w pozostałych stanach strona podaje pokrycie
zmierzone w tym stanie zamiast „90%” i nie pokazuje szans dotknięcia.

    uv run python ml/sygnaly/s27e_sprawdzenie.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "docs/praca/raport-sygnaly-s27e/ocena_stany.json"
DST = REPO / "services/platform/src/goatcash/signals/config/future_check.json"
REGIMES = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
TOL = 0.03


def by_regime(ev: dict[str, Any], hours: str) -> dict[str, Any]:
    out = {}
    for r in REGIMES:
        w = ev[hours]["wachlarz"][f"s:{r}"]
        touch = float(ev[hours]["dotk"]["T1b"][f"s:{r}"]["max"])
        cov = float(w["R2_90"][0])
        out[r] = {
            "days": int(w["dni"]),
            "coverage_90": round(cov, 4),
            "touch_max_abs_error": round(touch, 4),
            "reliable": abs(cov - 0.9) <= TOL and touch <= TOL,
        }
    return out


def main() -> None:
    ev = json.loads(SRC.read_text("utf-8"))
    doc = json.loads(DST.read_text("utf-8"))
    for h in ("24", "168"):
        doc["horizons"][h]["by_regime"] = by_regime(ev, h)
    doc["by_regime_source"] = (
        "ml/sygnaly/s27e_sprawdzenie.py (stany z walk-forward, test 2024-01-01 – 2026-12-17)"
    )
    DST.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", "utf-8")
    for h in ("24", "168"):
        print(h, json.dumps(doc["horizons"][h]["by_regime"], ensure_ascii=False))


if __name__ == "__main__":
    main()
