"""S27c (decyzja S47): blok „sprawdzone na prawdziwych cenach” przy wykresie przyszłości z wyniku
pomiaru kalibracji (`docs/praca/raport-sygnaly-s27c/ocena_sciezek2.json`, warianty R2 i T1b:
mapa w koszyku wahań, test 2024–2026), zamiast liczb wpisanych ręcznie.

- pokrycie pasm 90% i 50% po rekalibracji (`R2_90`, `R2_50`), liczba przypadków;
- szanse dotknięcia po T1b na poziomach do 5% (tam stoi stop): średni |przewidziana −
  zrealizowana| i największe zaniżenie w dół i w górę;
- rzadkie ruchy: komórki (poziom, strona) z przewidzianą szansą < 10%: średnia przewidziana
  i średnia zrealizowana.

Uruchomienie:
`uv run python ml/sygnaly/s27c_sprawdzenie.py --ocena <json> --out <future_check.json>`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

PERIOD = {"from": "2024-01-01", "to": "2026-12-17"}
PAIRS = 20
STOP_MAX = 0.05
RARE = 10.0  # procent


def checked(ev: dict[str, Any], hours: str) -> dict[str, Any]:
    w = ev[hours]["wachlarz"]["wszystko"]
    levels = ev[hours]["dotk"]["T1b"]["wszystko"]["poziomy"]  # [poziom, strona, przew., zreal., …]
    stop = [p for p in levels if p[0] <= STOP_MAX]
    mae = sum(abs(p[3] - p[2]) for p in stop) / len(stop) / 100
    down = max(p[3] - p[2] for p in stop if p[1] == "dol") / 100
    up = max(p[3] - p[2] for p in stop if p[1] == "gora") / 100
    rare = [p for p in levels if p[2] < RARE]
    return {
        "cases": int(w["n"]),
        "pairs": PAIRS,
        "coverage_90": round(float(w["R2_90"][0]), 4),
        "coverage_50": round(float(w["R2_50"]), 4),
        "touch_mean_abs_error": round(mae, 4),
        "down_underestimate_max": round(max(down, 0.0), 4),
        "up_underestimate_max": round(max(up, 0.0), 4),
        "rare_predicted": round(sum(p[2] for p in rare) / len(rare) / 100, 4),
        "rare_realized": round(sum(p[3] for p in rare) / len(rare) / 100, 4),
        "period": PERIOD,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocena", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    ev = json.loads(a.ocena.read_text())
    doc = {
        "source": (
            "ml/sygnaly/s27c_sprawdzenie.py z docs/praca/raport-sygnaly-s27c/ocena_sciezek2.json "
            "(po rekalibracji R2 i T1b, mapa w koszyku wahań; Binance spot 1 h, 20 par, decyzja "
            "00:00 UTC, test 2024–2026; przed S27c pasmo 90% obejmowało 87,0% / 84,9%)"
        ),
        "horizons": {h: checked(ev, h) for h in ("24", "168")},
    }
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
