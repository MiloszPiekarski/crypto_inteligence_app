"""S23: świece monet spoza 20 par S15 do sprawdzenia efektu ocalałych (analiza dodatkowa).

20 par S15 to monety, które przetrwały do 2026 r. Kupowanie spadków (R1, R2) na takim zbiorze
może wyglądać lepiej, niż było naprawdę, więc dokładamy 18 monet, które w latach 2021–2022
były w czołówce rynku, a potem upadły, zostały wycofane z Binance albo mocno straciły:
LUNA (stara, do upadku 13.05.2022; symbol LUNAUSDT przejęła potem LUNA 2.0, więc świece od
14.05.2022 odcinamy), SRM, FTT, XMR, WAVES, EOS, MATIC, ICP, AXS, SAND, MANA, THETA, VET,
ALGO, XTZ, EGLD, HBAR, CRV. Źródło jak w S15: `data-api.binance.vision/api/v3/klines`
(funkcja `binance` z `dane_s15.py`), 1 h od 2019-01-01 do 16.12.2026 11:00 UTC.

Uruchomienie: `uv run python ml/sygnaly/dane_s23_ocalale.py --out <katalog> [--pary LUNA,FTT]`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PARY = "LUNA,SRM,FTT,XMR,WAVES,EOS,MATIC,ICP,AXS,SAND,MANA,THETA,VET,ALGO,XTZ,EGLD,HBAR,CRV"
KONIEC = int(datetime(2026, 12, 16, 11, tzinfo=UTC).timestamp() * 1000)
LUNA_DO = int(datetime(2022, 5, 14, tzinfo=UTC).timestamp() * 1000)
HOUR = 3_600_000


def _s15() -> Any:
    path = Path(__file__).with_name("dane_s15.py")
    spec = importlib.util.spec_from_file_location("dane_s15", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pary", default=PARY)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    s15 = _s15()
    for s in a.pary.split(","):
        rows = [r for r in s15.binance(s, KONIEC + HOUR) if r[0] <= KONIEC]
        if s == "LUNA":
            rows = [r for r in rows if r[0] < LUNA_DO]
        (a.out / f"bn_{s}USDT.json").write_text(json.dumps(rows))
        print(s, len(rows), flush=True)


if __name__ == "__main__":
    main()
