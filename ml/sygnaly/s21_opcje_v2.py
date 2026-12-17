"""Premia za zmienność, S21 wersja 2 (decyzja S40): put tygodniowe z transakcji Deribit.

Według `docs/praca/preregistracja-s21.md`, sekcja „Wersja 2” (zapisana przed danymi i tym kodem):
- piątek F, okno wejścia [F 08:00, F 09:00) UTC, termin F + 7 dni 08:00 UTC;
- wejście: najwcześniejsza transakcja `direction = sell` (strona biorąca sprzedała po bid)
  na put tego terminu z |Δ + δ| ≤ 0,05, Δ = N(d1) − 1 z `index_price`, `iv`, r = 0;
  remis czasu: niższa cena wykonania;
- sprzedaż po cenie transakcji, zabezpieczenie K, rozliczenie ceną dostawy z dnia F + 7,
  koszty i wynik jak w wersji 1 (`s21_opcje.net_return`);
- 6 hipotez, bootstrap stacjonarny (blok 4 tygodnie), Holm m = 6, W1, trafność ≥ 60%,
  średnia > 0 w latach 2025 i 2026, n ≥ 30.

Uruchomienie: `uv run python ml/sygnaly/s21_opcje_v2.py --dane data/s21v2 --out <plik.json>`;
dane z `ml/sygnaly/dane_opcje_s21v2.py`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np


def _v1() -> Any:
    path = Path(__file__).resolve().parent / "s21_opcje.py"
    spec = importlib.util.spec_from_file_location("s21_opcje_dla_v2", path)
    assert spec  # noqa: S101
    assert spec.loader  # noqa: S101
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


V1 = _v1()
HIPOTEZY = V1.HIPOTEZY
Obs = V1.Obs
net_return = V1.net_return
FIRST = date(2024, 11, 22)
LAST = date(2026, 12, 4)
WINDOW_S = 3600
TOL = 0.05
BLOCK = 4
RECENT_YEARS = (2025, 2026)
YEAR_S = 365 * 86400
MONTHS = {
    m: i + 1
    for i, m in enumerate(
        ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    )
}


def fridays() -> list[date]:
    out: list[date] = []
    f = FIRST
    while f <= LAST:
        out.append(f)
        f += timedelta(days=7)
    return out


def at8_ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, 8, tzinfo=UTC).timestamp()) * 1000


def parse(name: str) -> tuple[str, date, float, str] | None:
    """`BTC-6DEC24-95000-P` → (BTC, 2024-12-06, 95000.0, P); inne formaty → None."""
    parts = name.split("-")
    if len(parts) != 4:  # noqa: PLR2004
        return None
    base, code, k, kind = parts
    try:
        day, mon, yy = int(code[:-5]), MONTHS[code[-5:-2]], int(code[-2:])
        return base, date(2000 + yy, mon, day), float(k), kind
    except (KeyError, ValueError):
        return None


def put_delta(s: float, k: float, iv_pct: float, tau_years: float) -> float:
    if s <= 0 or k <= 0 or iv_pct <= 0 or tau_years <= 0:
        return math.nan
    sig = iv_pct / 100
    d1 = (math.log(s / k) + 0.5 * sig * sig * tau_years) / (sig * math.sqrt(tau_years))
    return 0.5 * (1 + math.erf(d1 / math.sqrt(2))) - 1


def choose(trades: list[dict[str, Any]], base: str, delta: float, f: date) -> dict[str, Any] | None:
    st = at8_ms(f)
    en = st + WINDOW_S * 1000
    term = f + timedelta(days=7)
    exp_ms = at8_ms(term)
    cands: list[tuple[int, float, int, dict[str, Any]]] = []
    for t in trades:
        ts = int(t["timestamp"])
        if not st <= ts < en or t.get("direction") != "sell":
            continue
        p = parse(str(t["instrument_name"]))
        if p is None or p[0] != base or p[1] != term or p[3] != "P":
            continue
        if not float(t["price"]) > 0:
            continue
        dl = put_delta(float(t["index_price"]), p[2], float(t["iv"]), (exp_ms - ts) / 1000 / YEAR_S)
        if not math.isnan(dl) and abs(dl + delta) <= TOL:
            cands.append((ts, p[2], int(t.get("trade_seq", 0)), t))
    if not cands:
        return None
    # remis czasu: niższa cena wykonania; ta sama ms i K: wcześniejsza transakcja (trade_seq)
    return min(cands, key=lambda c: (c[0], c[1], c[2]))[3]


def observations(
    trades: dict[tuple[str, date], list[dict[str, Any]]],
    delivery: dict[str, dict[str, float]],
    h: Any,
) -> tuple[list[Any], list[dict[str, str]]]:
    obs: list[Any] = []
    brak: list[dict[str, str]] = []
    for f in fridays():
        tr = trades.get((h.base, f))
        if tr is None:
            brak.append({"piatek": f.isoformat(), "powod": "brak pliku transakcji"})
            continue
        t = choose(tr, h.base, h.delta, f)
        if t is None:
            brak.append({"piatek": f.isoformat(), "powod": "brak transakcji z |Δ+δ| ≤ 0,05"})
            continue
        term = f + timedelta(days=7)
        s_t = delivery[V1.INDEX[h.base]].get(term.isoformat())
        if s_t is None:
            brak.append({"piatek": f.isoformat(), "powod": f"brak ceny dostawy {term}"})
            continue
        p = parse(str(t["instrument_name"]))
        assert p  # noqa: S101
        price, u, k = float(t["price"]), float(t["index_price"]), p[2]
        obs.append(
            Obs(f, str(t["instrument_name"]), k, price, u, term, s_t, net_return(price, u, k, s_t))
        )
    return obs, brak


def passes(s: dict[str, Any]) -> bool:
    lata = s.get("lata", {})
    return bool(
        s["n"] >= V1.MIN_N
        and s.get("p_holm", 1.0) < V1.ALPHA
        and (s.get("p5") or -1) > 0
        and s.get("trafnosc", 0) >= V1.MIN_HIT
        and all((lata.get(str(y), {}).get("srednia") or -1) > 0 for y in RECENT_YEARS)
    )


def run(
    trades: dict[tuple[str, date], list[dict[str, Any]]], delivery: dict[str, dict[str, float]]
) -> dict[str, Any]:
    rng = np.random.default_rng(V1.SEED)
    wyniki: dict[str, Any] = {}
    for h in HIPOTEZY:
        obs, brak = observations(trades, delivery, h)
        s = V1.stats(obs, rng, block=BLOCK)
        if "najgorszy" in s:
            s["najgorszy"]["piatek"] = s["najgorszy"].pop("miesiac")
        wyniki[h.nazwa + "v2"] = {
            "aktywo": h.base,
            "delta": h.delta,
            **s,
            "brak": brak,
            "obserwacje": [
                {
                    "piatek": o.decyzja.isoformat(),
                    "symbol": o.symbol,
                    "strike": o.strike,
                    "cena": o.bid,
                    "index": o.underlying,
                    "termin": o.termin.isoformat(),
                    "s_t": o.s_t,
                    "net": o.net,
                }
                for o in obs
            ],
        }
    names = list(wyniki)
    adj = V1.S19.holm([wyniki[k]["p"] for k in names])
    for k, a in zip(names, adj, strict=True):
        wyniki[k]["p_holm"] = a
        wyniki[k]["przechodzi"] = passes(wyniki[k])
    return {
        "wersja": 2,
        "m": len(names),
        "okno": [FIRST.isoformat(), LAST.isoformat()],
        "hipotezy": wyniki,
        "przeszli": [k for k in names if wyniki[k]["przechodzi"]],
    }


def load(
    dane: Path,
) -> tuple[dict[tuple[str, date], list[dict[str, Any]]], dict[str, dict[str, float]]]:
    trades: dict[tuple[str, date], list[dict[str, Any]]] = {}
    for base in ("BTC", "ETH"):
        for f in fridays():
            p = dane / "trades" / base / f"{f.isoformat()}.json"
            if p.exists():
                trades[(base, f)] = json.loads(p.read_text())
    delivery: dict[str, dict[str, float]] = json.loads((dane / "delivery.json").read_text())
    return trades, delivery


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dane", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = run(*load(a.dane))
    sums = a.dane / "trades" / "sha256.json"
    if sums.exists():
        res["sha256_transakcji"] = json.loads(sums.read_text())
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for k, s in res["hipotezy"].items():
        lata = " ".join(f"{y}:{v['srednia'] * 100:+.3f}%" for y, v in s.get("lata", {}).items())
        print(
            f"{k} {s['aktywo']} δ{s['delta']} n={s['n']} traf={s.get('trafnosc', 0):.3f} "
            f"śr={s.get('srednia', 0) * 100:+.4f}% p={s['p']:.4f} holm={s['p_holm']:.4f} "
            f"p5={(s.get('p5') or 0) * 100:+.4f}% brak={len(s['brak'])} {lata} "
            f"{'PRZECHODZI' if s['przechodzi'] else ''}"
        )
    print("przeszli:", res["przeszli"])


if __name__ == "__main__":
    main()
