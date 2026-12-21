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
# te same miary na etykietach produkcyjnego HMM (agent Reżim; pomiar S27c `ocena_sciezek2.py`
# z `stan.npz` produkcji): strona widzi te etykiety, więc stan jest wiarygodny tylko wtedy, gdy
# przechodzi w obu pomiarach (recenzja 21.12.2026, K2)
SRC_PROD = REPO / "docs/praca/raport-sygnaly-s27e/ocena_stany_prod.json"
DST = REPO / "services/platform/src/goatcash/signals/config/future_check.json"
REGIMES = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
TOL = 0.03


def _measure(ev: dict[str, Any], hours: str, r: str) -> tuple[int, float, float]:
    w = ev[hours]["wachlarz"][f"s:{r}"]
    return int(w["dni"]), float(w["R2_90"][0]), float(ev[hours]["dotk"]["T1b"][f"s:{r}"]["max"])


def by_regime(ev: dict[str, Any], hours: str, prod: dict[str, Any]) -> dict[str, Any]:
    """Liczby gorszego z dwóch pomiarów; `reliable` tylko, gdy oba mieszczą się w ±3 pkt."""
    out = {}
    for r in REGIMES:
        days, cov, touch = _measure(ev, hours, r)
        _, cov_p, touch_p = _measure(prod, hours, r)
        worst_cov = max((cov, cov_p), key=lambda c: abs(c - 0.9))
        ok = all(abs(c - 0.9) <= TOL and t <= TOL for c, t in ((cov, touch), (cov_p, touch_p)))
        out[r] = {
            "days": days,
            "coverage_90": round(worst_cov, 4),
            "touch_max_abs_error": round(max(touch, touch_p), 4),
            "reliable": ok,
        }
    return out


def main() -> None:
    ev = json.loads(SRC.read_text("utf-8"))
    prod = json.loads(SRC_PROD.read_text("utf-8"))
    doc = json.loads(DST.read_text("utf-8"))
    for h in ("24", "168"):
        doc["horizons"][h]["by_regime"] = by_regime(ev, h, prod)
    doc["by_regime_source"] = (
        "ml/sygnaly/s27e_sprawdzenie.py (stany z walk-forward i z produkcyjnego HMM, gorszy "
        "z dwóch; test 2024-01-01 – 2026-12-17)"
    )
    DST.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", "utf-8")
    for h in ("24", "168"):
        print(h, json.dumps(doc["horizons"][h]["by_regime"], ensure_ascii=False))


if __name__ == "__main__":
    main()
