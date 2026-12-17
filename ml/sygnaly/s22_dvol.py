"""S22 (decyzja S41): kierunek z indeksu zmienności opcji Deribit (DVOL), 4 hipotezy.

Wszystko według `docs/praca/preregistracja-s22.md` (zapisana przed danymi i tym kodem):
- decyzja codziennie o 00:00 UTC dnia D z DVOL dni ≤ D − 1 i świec otwartych ≤ D − 1 23:00;
- RV30(D − 1) z 720 świec 1 h otwartych od (D − 30) 00:00 do (D − 1) 23:00 (≥ 600 zwrotów);
- VRP = DVOL / 100 − RV30, SKOK = DVOL(D − 1) / DVOL(D − 8) − 1;
- warunek: wartość z D − 1 ściśle powyżej 80. percentyla z dni D − 366 … D − 2 (≥ 300);
- long na 7 dni: wejście `o[i + 1]`, wyjście `c[i + 168]`, koszt 0,30%, bez nakładania;
- statystyka jak w S19 (bootstrap stacjonarny, blok 5, B 10 000, ziarno 22, Holm m = 4).

Uruchomienie: `uv run python ml/sygnaly/s22_dvol.py --swiece <katalog S15>
--dvol <katalog z dane_dvol_s22.py> --out <plik.json>`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np


def _s19() -> Any:
    path = Path(__file__).with_name("s19_fabryka.py")
    spec = importlib.util.spec_from_file_location("s19_fabryka", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["s19_fabryka"] = mod
    spec.loader.exec_module(mod)
    return mod


S19 = _s19()

HOUR = 3_600_000
DAY = 24 * HOUR
COST = 0.003
HOLD_H = 168
RV_H = 720
RV_MIN = 600
OKNO = 365
OKNO_MIN = 300
Q = 0.8
SKOK_DNI = 7
SEED = 22
MIN_N = 30
MIN_HIT = 0.6
ALPHA = 0.05
MIN_ROK = 5
EXIT_MAX = int(datetime(2026, 12, 16, 11, tzinfo=UTC).timestamp() * 1000)


@dataclass(frozen=True)
class Hipoteza:
    nr: str
    waluta: str
    cecha: str  # "vrp" albo "skok"
    opis: str


HIPOTEZY = (
    Hipoteza("V1", "BTC", "vrp", "VRP BTC w górnym kwintylu → long BTC 7 dni"),
    Hipoteza("V2", "ETH", "vrp", "VRP ETH w górnym kwintylu → long ETH 7 dni"),
    Hipoteza("V3", "BTC", "skok", "skok DVOL BTC w górnym kwintylu → long BTC 7 dni"),
    Hipoteza("V4", "ETH", "skok", "skok DVOL ETH w górnym kwintylu → long ETH 7 dni"),
)


@dataclass
class Seria:
    """Świece 1 h jednej pary na siatce od `t0` (NaN tam, gdzie świecy nie ma) i DVOL."""

    t0: int
    o: np.ndarray
    c: np.ndarray
    dvol: dict[date, float]

    def idx(self, t: int) -> int:
        return (t - self.t0) // HOUR


def day_ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000)


def rv30(s: Seria, d: date) -> float:
    """RV30 na dzień d: świece otwarte od (d − 29) 00:00 do d 23:00 (720 godzin)."""
    end = s.idx(day_ms(d) + DAY)  # pierwsza świeca po dniu d (nie wchodzi)
    start = end - RV_H
    if start < 1 or end > len(s.c):
        return math.nan
    c = s.c[start - 1 : end]
    r = np.log(c[1:] / c[:-1])
    r = r[np.isfinite(r)]
    if len(r) < RV_MIN:
        return math.nan
    return math.sqrt(8760 * float(np.mean(r * r)))


def cecha(s: Seria, d: date, jaka: str) -> float:
    v = s.dvol.get(d)
    if v is None:
        return math.nan
    if jaka == "vrp":
        return v / 100 - rv30(s, d)
    prev = s.dvol.get(d - timedelta(days=SKOK_DNI))
    return v / prev - 1 if prev else math.nan


def warunek(s: Seria, d_dec: date, jaka: str) -> bool:
    """Decyzja o 00:00 dnia `d_dec`: cecha z D − 1 > 80. percentyl z D − 366 … D − 2."""
    x = cecha(s, d_dec - timedelta(days=1), jaka)
    if not math.isfinite(x):
        return False
    hist = [cecha(s, d_dec - timedelta(days=k), jaka) for k in range(2, OKNO + 2)]
    h = np.array([v for v in hist if math.isfinite(v)])
    if len(h) < OKNO_MIN:
        return False
    return bool(x > float(np.quantile(h, Q)))


def obserwacje(s: Seria, jaka: str, exit_max: int = EXIT_MAX) -> list[Any]:
    """Decyzje codziennie o 00:00 UTC; po transakcji następna najwcześniej po 7 dniach."""
    out: list[Any] = []
    d = min(s.dvol) + timedelta(days=1)
    blocked = -1
    while True:
        t = day_ms(d)
        ex = t + (HOLD_H + 1) * HOUR
        if ex > exit_max:
            break
        i = s.idx(t)
        if t >= blocked and i >= 0 and i + HOLD_H < len(s.c) and warunek(s, d, jaka):
            x = s.c[i + HOLD_H] / s.o[i + 1] - 1
            if np.isfinite(x):
                out.append(S19.Obs(t, ex, float(x - COST), 1))
                blocked = t + HOLD_H * HOUR
        d += timedelta(days=1)
    return out


def statystyka(obs: list[Any], rng: np.random.Generator) -> dict[str, Any]:
    out = S19.summary(obs)
    x = np.array([o.net for o in obs])
    if len(x) < 2:  # noqa: PLR2004
        return {**out, "p": 1.0, "p5": None, "lata": {}}
    bm: np.ndarray = S19.bootstrap_means(x, rng)
    mean = float(x.mean())
    out["p"] = float((np.sum(bm - mean >= mean) + 1) / (len(bm) + 1))
    out["p5"] = float(np.quantile(bm, 0.05))
    lata: dict[str, Any] = {}
    for y in sorted({S19.day_of(o.t).year for o in obs}):
        xs = [o.net for o in obs if S19.day_of(o.t).year == y]
        lata[str(y)] = {
            "n": len(xs),
            "srednia": float(np.mean(xs)),
            "trafnosc": float(np.mean(np.array(xs) > 0)),
        }
    out["lata"] = lata
    out["od"] = str(S19.day_of(obs[0].t))
    out["do"] = str(S19.day_of(obs[-1].t))
    return out


def przechodzi(s: dict[str, Any]) -> bool:
    lata = [v for v in s.get("lata", {}).values() if v["n"] >= MIN_ROK]
    return bool(
        s["n"] >= MIN_N
        and s.get("p_holm", 1.0) < ALPHA
        and (s.get("p5") or -1) > 0
        and s.get("trafnosc", 0) >= MIN_HIT
        and all(v["srednia"] > 0 for v in lata)
    )


def run(serie: dict[str, Seria]) -> dict[str, Any]:
    rng = np.random.default_rng(SEED)
    wyniki: dict[str, dict[str, Any]] = {}
    for h in HIPOTEZY:
        obs = obserwacje(serie[h.waluta], h.cecha)
        wyniki[h.nr] = {
            "opis": h.opis,
            **statystyka(obs, rng),
            "obserwacje": [[str(S19.day_of(o.t)), o.net] for o in obs],
        }
    adj = S19.holm([wyniki[h.nr]["p"] for h in HIPOTEZY])
    for h, p in zip(HIPOTEZY, adj, strict=True):
        wyniki[h.nr]["p_holm"] = p
        wyniki[h.nr]["przechodzi"] = przechodzi(wyniki[h.nr])
    return {
        "krok": "S22",
        "m": len(HIPOTEZY),
        "wyniki": wyniki,
        "przeszli": [h.nr for h in HIPOTEZY if wyniki[h.nr]["przechodzi"]],
    }


def load(swiece: Path, dvol: Path) -> dict[str, Seria]:
    out: dict[str, Seria] = {}
    for cur in ("BTC", "ETH"):
        a = np.array(json.loads((swiece / f"bn_{cur}USDT.json").read_text()), dtype=float)
        t0 = int(a[0, 0])
        n = (int(a[-1, 0]) - t0) // HOUR + 1
        o = np.full(n, np.nan)
        c = np.full(n, np.nan)
        j = ((a[:, 0] - t0) // HOUR).astype(int)
        o[j] = a[:, 1]
        c[j] = a[:, 4]
        dv = {
            S19.day_of(int(r[0])): float(r[4])
            for r in json.loads((dvol / f"dvol_{cur}.json").read_text())
        }
        out[cur] = Seria(t0, o, c, dv)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--swiece", type=Path, required=True)
    ap.add_argument("--dvol", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = run(load(a.swiece, a.dvol))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for nr, s in res["wyniki"].items():
        lata = " ".join(
            f"{y}:{v['srednia'] * 100:+.2f}%({v['n']})" for y, v in s.get("lata", {}).items()
        )
        print(
            f"{nr} n={s['n']} traf={s.get('trafnosc', 0):.3f} "
            f"śr={s.get('srednia', 0) * 100:+.3f}% p={s['p']:.4f} holm={s['p_holm']:.4f} "
            f"p5={(s.get('p5') or 0) * 100:+.3f}% {lata} {'PRZECHODZI' if s['przechodzi'] else ''}"
        )
    print("przeszli:", res["przeszli"])


if __name__ == "__main__":
    main()
