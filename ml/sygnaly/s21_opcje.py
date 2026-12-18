"""Premia za zmienność w opcjach Deribit, krok S21 (decyzja S39).

Wszystko według `docs/praca/preregistracja-s21.md` (zapisana przed danymi i tym kodem):
- decyzja 1. dnia miesiąca o 00:01:00 UTC, ostatni rekord opcji z czasem giełdy ≤ decyzja;
- termin: najpóźniejszy notowany w tym samym miesiącu kalendarzowym;
- put z bid > 0, `bid_amount` > 0 i deltą najbliższą −δ (remis: niższa cena wykonania);
- sprzedaż po bid, zabezpieczenie gotówką K, rozliczenie ceną dostawy Deribit z dnia terminu;
- koszty: opłata 0,04% (limit 12,5% ceny opcji), opłata za rozliczenie 0,015% (limit 12,5%),
  zamiana monety na USD 0,1% od premii i od straty;
- 6 hipotez (BTC, ETH × δ 0,10, 0,25, 0,40) na całym oknie 2019-04 – 2026-11; bootstrap
  stacjonarny (blok 3), Holm, W1, trafność ≥ 60%, każdy rok 2024–2026 > 0, n ≥ 30.

Uruchomienie: `uv run python ml/sygnaly/s21_opcje.py --dane data/s21 --out <plik.json>`;
dane z `ml/sygnaly/dane_opcje_s21.py`.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np

FEE_TRADE = 0.0004
FEE_DELIVERY = 0.00015
FEE_CAP = 0.125
CONV = 0.001
DECISION_S = 60
BLOCK = 3
B = 10_000
SEED = 21
ALPHA = 0.05
MIN_N = 30
MIN_HIT = 0.6
RECENT_YEARS = (2024, 2025, 2026)
FIRST = (2019, 4)
LAST = (2026, 11)
INDEX = {"BTC": "btc_usd", "ETH": "eth_usd"}


def _s19() -> Any:
    path = Path(__file__).resolve().parent / "s19_fabryka.py"
    spec = importlib.util.spec_from_file_location("s19_fabryka_dla_s21", path)
    assert spec  # noqa: S101
    assert spec.loader  # noqa: S101
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S19 = _s19()


@dataclass(frozen=True)
class Hip:
    nazwa: str
    base: str
    delta: float


HIPOTEZY = (
    Hip("O1", "BTC", 0.10),
    Hip("O2", "BTC", 0.25),
    Hip("O3", "BTC", 0.40),
    Hip("O4", "ETH", 0.10),
    Hip("O5", "ETH", 0.25),
    Hip("O6", "ETH", 0.40),
)


@dataclass(frozen=True)
class Obs:
    decyzja: date
    symbol: str
    strike: float
    bid: float
    underlying: float
    termin: date
    s_t: float
    net: float


def months() -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    y, m = FIRST
    while (y, m) <= LAST:
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)  # noqa: PLR2004
    return out


def decision_us(y: int, m: int) -> int:
    return (int(datetime(y, m, 1, tzinfo=UTC).timestamp()) + DECISION_S) * 1_000_000


def expiry_date(row: dict[str, str]) -> date:
    return datetime.fromtimestamp(int(row["expiration"]) / 1e6, tz=UTC).date()


def snapshot(rows: list[dict[str, str]], base: str, t_us: int) -> dict[str, dict[str, str]]:
    """Ostatni rekord każdej opcji put `base` z czasem giełdy ≤ t_us."""
    last: dict[str, dict[str, str]] = {}
    for r in rows:
        if r["type"] != "put" or r["symbol"].split("-")[0] != base:
            continue
        ts = int(r["timestamp"])
        if ts <= t_us and (r["symbol"] not in last or ts >= int(last[r["symbol"]]["timestamp"])):
            last[r["symbol"]] = r
    return last


def _f(x: str) -> float:
    return float(x) if x not in ("", None) else math.nan


def choose(rows: list[dict[str, str]], h: Hip, y: int, m: int) -> dict[str, str] | None:
    snap = snapshot(rows, h.base, decision_us(y, m))
    terms = [expiry_date(r) for r in snap.values()]
    same = [d for d in terms if (d.year, d.month) == (y, m)]
    if not same:
        return None
    term = max(same)
    cands = [
        r
        for r in snap.values()
        if expiry_date(r) == term
        and _f(r["bid_price"]) > 0
        and _f(r["bid_amount"]) > 0
        and not math.isnan(_f(r["delta"]))
    ]
    if not cands:
        return None
    return min(cands, key=lambda r: (abs(_f(r["delta"]) + h.delta), _f(r["strike_price"])))


def net_return(bid: float, underlying: float, strike: float, s_t: float) -> float:
    """Wynik od zabezpieczenia K po kosztach (preregistracja, „Koszty”)."""
    premium = bid * underlying
    fee_t = min(FEE_TRADE, FEE_CAP * bid) * underlying
    loss = max(strike - s_t, 0.0)
    fee_d = min(FEE_DELIVERY, FEE_CAP * loss / s_t) * s_t if loss > 0 else 0.0
    return (premium * (1 - CONV) - fee_t - loss * (1 + CONV) - fee_d) / strike


def observations(
    chains: dict[tuple[int, int], list[dict[str, str]]],
    delivery: dict[str, dict[str, float]],
    h: Hip,
) -> tuple[list[Obs], list[dict[str, str]]]:
    obs: list[Obs] = []
    brak: list[dict[str, str]] = []
    for y, m in months():
        rows = chains.get((y, m))
        if rows is None:
            brak.append({"miesiac": f"{y:04d}-{m:02d}", "powod": "brak pliku łańcucha"})
            continue
        r = choose(rows, h, y, m)
        if r is None:
            brak.append({"miesiac": f"{y:04d}-{m:02d}", "powod": "brak terminu albo opcji z bid"})
            continue
        term = expiry_date(r)
        s_t = delivery[INDEX[h.base]].get(term.isoformat())
        if s_t is None:
            brak.append({"miesiac": f"{y:04d}-{m:02d}", "powod": f"brak ceny dostawy {term}"})
            continue
        bid, u, k = _f(r["bid_price"]), _f(r["underlying_price"]), _f(r["strike_price"])
        obs.append(
            Obs(date(y, m, 1), r["symbol"], k, bid, u, term, s_t, net_return(bid, u, k, s_t))
        )
    return obs, brak


def stats(obs: list[Obs], rng: np.random.Generator, block: int = BLOCK) -> dict[str, Any]:
    x = np.array([o.net for o in obs])
    n = len(x)
    if n < 2:  # noqa: PLR2004
        return {"n": n, "p": 1.0, "p5": None, "lata": {}}
    wins, losses = x[x > 0], x[x <= 0]
    bm: np.ndarray = S19.bootstrap_means(x, rng, b=B, block=block)
    mean = float(x.mean())
    lata: dict[str, dict[str, float]] = {}
    for yr in sorted({o.decyzja.year for o in obs}):
        xs = np.array([o.net for o in obs if o.decyzja.year == yr])
        lata[str(yr)] = {
            "n": len(xs),
            "srednia": float(xs.mean()),
            "trafnosc": float(np.mean(xs > 0)),
        }
    worst = min(obs, key=lambda o: o.net)
    return {
        "n": n,
        "srednia": mean,
        "t": S19.tstat(x),
        "trafnosc": len(wins) / n,
        "trafnosc_wilson": list(S19.wilson(len(wins), n)),
        "srednia_wygrana": float(wins.mean()) if len(wins) else None,
        "srednia_strata": float(losses.mean()) if len(losses) else None,
        "najgorszy": {
            "miesiac": worst.decyzja.isoformat(),
            "symbol": worst.symbol,
            "net": worst.net,
        },
        "p": float((np.sum(bm - mean >= mean) + 1) / (len(bm) + 1)),
        "p5": float(np.quantile(bm, 0.05)),
        "lata": lata,
    }


def passes(s: dict[str, Any]) -> bool:
    lata = s.get("lata", {})
    return bool(
        s["n"] >= MIN_N
        and s.get("p_holm", 1.0) < ALPHA
        and (s.get("p5") or -1) > 0
        and s.get("trafnosc", 0) >= MIN_HIT
        and all((lata.get(str(y), {}).get("srednia") or -1) > 0 for y in RECENT_YEARS)
    )


def run(
    chains: dict[tuple[int, int], list[dict[str, str]]], delivery: dict[str, dict[str, float]]
) -> dict[str, Any]:
    rng = np.random.default_rng(SEED)
    wyniki: dict[str, Any] = {}
    for h in HIPOTEZY:
        obs, brak = observations(chains, delivery, h)
        s = stats(obs, rng)
        wyniki[h.nazwa] = {
            "aktywo": h.base,
            "delta": h.delta,
            **s,
            "brak": brak,
            "obserwacje": [
                {
                    "decyzja": o.decyzja.isoformat(),
                    "symbol": o.symbol,
                    "strike": o.strike,
                    "bid": o.bid,
                    "underlying": o.underlying,
                    "termin": o.termin.isoformat(),
                    "s_t": o.s_t,
                    "net": o.net,
                }
                for o in obs
            ],
        }
    names = [h.nazwa for h in HIPOTEZY]
    adj = S19.holm([wyniki[k]["p"] for k in names])
    for k, a in zip(names, adj, strict=True):
        wyniki[k]["p_holm"] = a
        wyniki[k]["przechodzi"] = passes(wyniki[k])
    return {
        "m": len(HIPOTEZY),
        "okno": [f"{FIRST[0]:04d}-{FIRST[1]:02d}", f"{LAST[0]:04d}-{LAST[1]:02d}"],
        "hipotezy": wyniki,
        "przeszli": [k for k in names if wyniki[k]["przechodzi"]],
    }


def load(
    dane: Path,
) -> tuple[dict[tuple[int, int], list[dict[str, str]]], dict[str, dict[str, float]]]:
    chains: dict[tuple[int, int], list[dict[str, str]]] = {}
    for y, m in months():
        p = dane / "chain" / f"{y:04d}-{m:02d}.csv"
        if p.exists():
            with p.open(newline="") as f:
                chains[(y, m)] = list(csv.DictReader(f))
    delivery: dict[str, dict[str, float]] = json.loads((dane / "delivery.json").read_text())
    return chains, delivery


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dane", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = run(*load(a.dane))
    sums = a.dane / "chain" / "sha256.json"
    if sums.exists():
        res["sha256_wyciagow"] = json.loads(sums.read_text())
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for k, s in res["hipotezy"].items():
        lata = " ".join(f"{y}:{v['srednia'] * 100:+.2f}%" for y, v in s.get("lata", {}).items())
        print(
            f"{k} {s['aktywo']} δ{s['delta']} n={s['n']} traf={s.get('trafnosc', 0):.3f} "
            f"śr={s.get('srednia', 0) * 100:+.3f}% p={s['p']:.4f} holm={s['p_holm']:.4f} "
            f"p5={(s.get('p5') or 0) * 100:+.3f}% brak={len(s['brak'])} {lata} "
            f"{'PRZECHODZI' if s['przechodzi'] else ''}"
        )
    print("przeszli:", res["przeszli"])


if __name__ == "__main__":
    main()
