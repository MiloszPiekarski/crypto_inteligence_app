"""S27d (decyzja S47): panel „Co może się stać w ciągu 24 h” w ±3 pkt, o każdej godzinie.

Pomiar S27c (`docs/praca/raport-sygnaly-s27c-pomiar.md`, pkt 3): zakres „8 na 10” obejmował
86,2% dni zamiast 80%, a szanse ruchu o więcej niż 5% były zawyżone o 4,5–6,2 pkt. Wariant K3:
gęste kwantyle z = zwrot 24 h / σ_24h agenta Ryzyko (siatka 0,5–99,5%).

Po niezależnej recenzji 21.12.2026 (K1, W1–W3, D1, D2): panel liczy się o każdej godzinie,
a σ i koszyk wahań mają rytm dobowy, więc:
- dane: decyzje o każdej z 24 godzin UTC (`ml/sygnaly/s27c/ryzyko.py … <godzina>`);
- kwantyle z w (godzina, koszyk) walk-forward (co 91 dni od 2021-01-01, okno rozszerzające;
  mniej niż 200 przypadków: koszyk ze wszystkich godzin);
- mapa izotoniczna osobno dla spadku i wzrostu w każdym koszyku, walk-forward, poza dniami
  FOMC/CPI; mapa na stronie dopasowana na surowych szansach poza próbą (jak w teście, D2);
- test 2024-01-01 – koniec danych, bootstrap blokowy po dniach (bloki 7 dni), przedziały
  szans co 2,5 pkt w każdym koszyku i każdej grupie 4 godzin; komórka „w ±3” = punktowo
  w ±3 pkt (W1, W2: bez zaokrągleń i bez łagodzenia przedziałem);
- liczba tylko od 3% do 12,5% (powyżej szanse wzrostu bywały w teście zawyżone ponad 3 pkt);
  poniżej 3% „mniej niż 3%” (sprawdzone w każdym koszyku i grupie godzin, W3), od 12,5%
  granica „ponad X%” potwierdzona w koszyku i stronie (10% albo 5%; D1); w dni FOMC/CPI bez
  szans.

Zapisuje `signals/config/outlook_recal.json` i `docs/praca/raport-sygnaly-s27d/wynik.json`.

Dane: `ml/sygnaly/s27c/dane.py` (świece 1 h Binance, 20 par) → `ml/sygnaly/s27c/ryzyko.py`
dla godzin 0–23 → katalog z plikami `h0.npz` … `h23.npz`.

    uv run python ml/sygnaly/s27d_panel.py <katalog>
"""

from __future__ import annotations

import itertools
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services/platform/src"))
from sklearn.isotonic import IsotonicRegression  # noqa: E402

from goatcash.signals.api import (  # noqa: E402
    OUTLOOK_LEVELS,
    outlook_chances,
    raw_chances,
    volatility_bucket_of,
)

DAY = 86_400_000
H = 3_600_000
T2021 = 1_609_459_200_000
T2024 = 1_704_067_200_000
BLOCK = 7
MIN_BUCKET = 200
MIN_CELL = 100
EDGES = (0.75, 0.9, 1.15, 1.5)
BUCKETS = ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie")
BINS = (0.03, 0.05, 0.075, 0.1, 0.125)  # liczby od 3% do 12,5% (CAP), co 2,5 pkt
HOUR_GROUP = 4
BOUNDS = (0.10, 0.05)  # kandydaci granicy „ponad X%”
TOL = 0.03
LV = np.asarray(OUTLOOK_LEVELS)
CONFIG = REPO / "services/platform/src/goatcash/signals/config/outlook_recal.json"
REPORT = REPO / "docs/praca/raport-sygnaly-s27d/wynik.json"


def day_boot(x: np.ndarray, days: np.ndarray, reps: int = 1000, seed: int = 7) -> list[float]:
    """Średnia i 95% przedział z bootstrapu blokowego po dniach; [średnia, dół, góra, dni]."""
    ud, inv = np.unique(days, return_inverse=True)
    n = len(ud)
    if n == 0:
        return [math.nan, math.nan, math.nan, 0]
    s = np.bincount(inv, weights=x, minlength=n)
    c = np.bincount(inv, minlength=n).astype(float)
    rng = np.random.default_rng(seed)
    nb = max(1, math.ceil(n / BLOCK))
    starts = rng.integers(0, max(1, n - BLOCK + 1), size=(reps, nb))
    idx = np.minimum((starts[:, :, None] + np.arange(BLOCK)).reshape(reps, -1)[:, :n], n - 1)
    m = s[idx].sum(1) / c[idx].sum(1)
    return [float(s.sum() / c.sum()), float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975)), n]


def macro_flags(t: np.ndarray) -> np.ndarray:
    """1: publikacja FOMC/CPI w [t, t + 24 h) albo horyzont poza kalendarzem (jak
    `macro_event_in`, fail-closed); 0: bez publikacji."""
    doc = json.loads(
        (REPO / "services/platform/src/goatcash/signals/config/macro_calendar.json").read_text()
    )

    def ms(s: str) -> int:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)

    ev = np.array(sorted(ms(e["at"]) for e in doc["events"]))
    until = ms(doc["valid_until"])
    j = np.searchsorted(ev, t, side="left")
    nxt = np.where(j < len(ev), ev[np.minimum(j, len(ev) - 1)], np.iinfo(np.int64).max)
    return ((nxt < t + 24 * H) | (t + 24 * H > until)).astype(int)


def load(path: Path) -> dict[str, np.ndarray]:
    """Jeden plik `ryzyko.py` (jedna godzina decyzji)."""
    z = np.load(path)
    rows = [np.column_stack([np.full(len(z[p]), k), z[p]]) for k, p in enumerate(z.files)]
    a = np.concatenate(rows)
    a = a[np.isfinite(a[:, 5])]  # wynik 24 h znany
    t = a[:, 1].astype(np.int64)
    b = np.array(
        [volatility_bucket_of(s, v, EDGES) or "" for s, v in zip(a[:, 8], a[:, 9], strict=True)]
    )
    return {
        "t": t,
        "s24": a[:, 2],
        "y": a[:, 5],
        "bucket": b,
        "z": a[:, 5] / a[:, 2],
        "hour": (t % DAY) // H,
    }


def load_hours(folder: Path) -> dict[str, np.ndarray]:
    parts = [load(folder / f"h{h}.npz") for h in range(24)]
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def periods(t: np.ndarray) -> list[tuple[int, int]]:
    """Okresy walk-forward co 91 dni od 2021-01-01."""
    starts = list(range(T2021, int(t.max()) + DAY, 91 * DAY))
    ends = [*starts[1:], int(t.max()) + DAY]
    return list(zip(starts, ends, strict=True))


def walk(d: dict[str, np.ndarray]) -> np.ndarray:
    """Kwantyle z znane w chwili t, w (godzina, koszyk); za mało przypadków: koszyk."""
    t, z, b, hr = d["t"], d["z"], d["bucket"], d["hour"]
    out = np.full((len(t), len(LV)), np.nan)
    for start, end in periods(t):
        known = t + DAY <= start
        cur = (t >= start) & (t < end) & (b != "")
        for g in np.unique(b[cur]):
            pooled = known & (b == g)
            for h in np.unique(hr[cur & (b == g)]):
                kg = pooled & (hr == h)
                src = z[kg] if kg.sum() >= MIN_BUCKET else z[pooled]
                if src.size >= MIN_BUCKET:
                    out[cur & (b == g) & (hr == h)] = np.quantile(src, LV)
    return out


def raw(d: dict[str, np.ndarray], zq: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ok = np.all(np.isfinite(zq), axis=1)
    pd_ = np.full(len(d["t"]), np.nan)
    pu_ = np.full(len(d["t"]), np.nan)
    for i in np.flatnonzero(ok):
        pd_[i], pu_[i] = raw_chances(zq[i].tolist(), float(d["s24"][i]))
    return pd_, pu_


def hits(d: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    return (d["y"] < math.log(0.95)).astype(float), (d["y"] > math.log(1.05)).astype(float)


def iso(x: np.ndarray, y: np.ndarray) -> tuple[list[float], list[float]]:
    r = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(x, y)
    return [float(v) for v in r.X_thresholds_], [float(v) for v in r.y_thresholds_]


def maps(d: dict[str, np.ndarray], pd_: np.ndarray, pu_: np.ndarray, mask: np.ndarray) -> dict:
    """Mapy izotoniczne (spadek, wzrost) w koszyku z wierszy `mask` bez dni FOMC/CPI."""
    dh, uh = hits(d)
    m0 = mask & np.isfinite(pd_) & (macro_flags(d["t"]) == 0)
    out = {}
    for g in BUCKETS:
        m = m0 & (d["bucket"] == g)
        if m.sum() >= 2000:  # noqa: PLR2004
            out[g] = (iso(pd_[m], dh[m]), iso(pu_[m], uh[m]))
    return out


def walk_maps(d: dict[str, np.ndarray], pd_: np.ndarray, pu_: np.ndarray) -> list:
    """Mapy znane w chwili t (walk-forward co 91 dni), przypisane do wierszy."""
    t = d["t"]
    out: list = [None] * len(t)
    for start, end in periods(t):
        known = maps(d, pd_, pu_, t + DAY <= start)
        for i in np.flatnonzero((t >= start) & (t < end)):
            out[i] = known.get(d["bucket"][i])
    return out


def chances(
    d: dict[str, np.ndarray], zq: np.ndarray, knots: list, rows: np.ndarray, above: dict
) -> dict[str, np.ndarray]:
    """Funkcja ze strony (`outlook_chances`) dla wierszy `rows`."""
    n = len(d["t"])
    macro = macro_flags(d["t"])
    out = {k: np.full(n, np.nan) for k in ("lo", "hi", "pd", "pu")}
    out |= {k: np.full(n, "", dtype=object) for k in ("kd", "ku")}
    for i in rows:
        g = d["bucket"][i]
        c = outlook_chances(
            zq[i].tolist(), float(d["s24"][i]), macro=bool(macro[i]), knots=knots[i],
            above=above.get(g, (BOUNDS[0], BOUNDS[0])),
        )  # fmt: skip
        out["lo"][i], out["hi"][i] = c.low, c.high
        if c.drop is not None and c.rise is not None:
            out["pd"][i], out["kd"][i] = c.drop.p, c.drop.kind
            out["pu"][i], out["ku"][i] = c.rise.p, c.rise.kind
    return out


def cell(hit: np.ndarray, pred: np.ndarray, days: np.ndarray, m: np.ndarray) -> dict:
    err = day_boot(hit[m] - pred[m], days[m])
    return {
        "cases": int(m.sum()),
        "days": err[3],
        "predicted": float(pred[m].mean()),
        "realized": float(hit[m].mean()),
        "error": err[0],
        "ci": err[1:3],
        "within_tol": bool(abs(err[0]) <= TOL),
    }


def groups(d: dict[str, np.ndarray], test: np.ndarray) -> dict[str, np.ndarray]:
    g = {"wszystko": test}
    g |= {f"koszyk:{k}": test & (d["bucket"] == k) for k in BUCKETS}
    g |= {
        f"godziny:{h:02d}-{h + HOUR_GROUP - 1:02d}": test
        & (d["hour"] // HOUR_GROUP == h // HOUR_GROUP)
        for h in range(0, 24, HOUR_GROUP)
    }
    return g


def bounds(d: dict[str, np.ndarray], c: dict[str, np.ndarray], test: np.ndarray) -> dict:
    """Granica „ponad X%” w koszyku i stronie: największa z `BOUNDS`, którą potwierdził test
    (prawdziwa częstość punktowo ≥ X i dolna granica przedziału ≥ X − 3 pkt)."""
    dh, uh = hits(d)
    days = d["t"] // DAY
    out: dict = {}
    for g in BUCKETS:
        sides = []
        for k, hit in (("kd", dh), ("ku", uh)):
            m = test & (d["bucket"] == g) & (c[k] == "above")
            if m.sum() < MIN_CELL:
                sides.append(BOUNDS[0])  # bez przypadków w teście: granica nie jest pokazywana
                continue
            e = day_boot(hit[m], days[m])
            ok = [b for b in BOUNDS if e[0] >= b and e[1] >= b - TOL]
            sides.append(ok[0] if ok else 0.0)
        out[g] = (sides[0], sides[1])
    return out


def evaluate(d: dict[str, np.ndarray], c: dict[str, np.ndarray], test: np.ndarray) -> dict:
    y, days = d["y"], d["t"] // DAY
    years = np.array([datetime.fromtimestamp(x / 1000, UTC).year for x in d["t"]])
    macro = macro_flags(d["t"])
    inside = ((y >= c["lo"]) & (y <= c["hi"])).astype(float)
    dh, uh = hits(d)
    gs = groups(d, test)
    gs |= {f"rok:{v}": test & (years == v) for v in np.unique(years[test])}
    gs["fomc_cpi"] = test & (macro == 1)
    out: dict = {"range_80": {g: day_boot(inside[m], days[m]) for g, m in gs.items() if m.any()}}
    out["range_80_hour_bucket"] = {
        f"{h:02d}|{k}": day_boot(inside[m], days[m], reps=200)
        for h in range(24)
        for k in BUCKETS
        if (m := test & (d["hour"] == h) & (d["bucket"] == k)).sum() >= MIN_CELL
    }
    for name, p, kind, hit in (("drop", c["pd"], c["kd"], dh), ("rise", c["pu"], c["ku"], uh)):
        val = test & (kind == "value")
        side: dict = {}
        for g, gm in groups(d, test).items():
            side[f"bins:{g}"] = [
                {"from": lo, "to": hi, **cell(hit, p, days, m)}
                for lo, hi in itertools.pairwise((*BINS, 0.125001))
                if (m := val & gm & (p >= lo) & (p < hi)).sum() >= MIN_CELL
            ]
            for k in ("below", "above"):
                m = gm & (kind == k)
                side[f"{k}:{g}"] = (
                    None
                    if m.sum() < MIN_CELL
                    else {
                        "cases": int(m.sum()),
                        "shown": float(np.max(p[m])),  # 0,03 albo granica „ponad X%”
                        "realized": day_boot(hit[m], days[m]),
                    }
                )
        side["hidden_fomc_cpi"] = int((test & (macro == 1)).sum())
        out[name] = side
    out["test"] = {
        "from": "2024-01-01",
        "cases": int(test.sum()),
        "days": len(np.unique(days[test])),
    }
    return out


def config(d: dict[str, np.ndarray], res: dict, prod_maps: dict, above: dict, zfull: dict) -> dict:
    r80 = res["range_80_hour_bucket"]
    cells = [
        c
        for side in ("drop", "rise")
        for key, v in res[side].items()
        if key.startswith("bins:")
        for c in v
    ]
    return {
        "source": (
            "ml/sygnaly/s27d_panel.py (Binance spot 1 h, 20 par, decyzje o każdej godzinie UTC, "
            "cała historia)"
        ),
        "bucket_edges": list(EDGES),
        "levels": list(OUTLOOK_LEVELS),
        "cap": 0.125,
        "chance_maps": {
            g: {
                "drop": dict(zip(("x", "y"), m[0], strict=True)),
                "rise": dict(zip(("x", "y"), m[1], strict=True)),
            }
            for g, m in prod_maps.items()
        },
        "above_bound": {g: {"drop": b[0], "rise": b[1]} for g, b in above.items()},
        "by_hour": zfull,
        "checked": {
            "period_from": "2024-01-01",
            "period_to": datetime.fromtimestamp(int(d["t"].max()) / 1000, UTC).date().isoformat(),
            "cases": res["test"]["cases"],
            "days": res["test"]["days"],
            "pairs": 20,
            "range_80_coverage": round(res["range_80"]["wszystko"][0], 4),
            "range_80_bucket_min": round(min(v[0] for v in r80.values()), 4),
            "range_80_bucket_max": round(max(v[0] for v in r80.values()), 4),
            "chance_max_abs_error": round(max(abs(c["error"]) for c in cells), 4),
        },
    }


def full_quantiles(d: dict[str, np.ndarray]) -> tuple[np.ndarray, dict]:
    """Kwantyle z całej historii w (godzina, koszyk), jak na stronie: wiersze i konfiguracja."""
    out = np.full((len(d["t"]), len(LV)), np.nan)
    doc: dict = {}
    for h in range(24):
        doc[str(h)] = {}
        for k in BUCKETS:
            m = (d["hour"] == h) & (d["bucket"] == k)
            src = d["z"][m] if m.sum() >= MIN_BUCKET else d["z"][d["bucket"] == k]
            q = np.quantile(src, LV)
            out[m] = q
            doc[str(h)][k] = q.round(4).tolist()
    return out, doc


def main() -> None:
    d = load_hours(Path(sys.argv[1]))
    zq = walk(d)
    pd_, pu_ = raw(d, zq)
    knots = walk_maps(d, pd_, pu_)
    test = (
        (d["t"] >= T2024)
        & np.all(np.isfinite(zq), axis=1)
        & np.array([k is not None for k in knots])
    )
    rows = np.flatnonzero(test)
    first = chances(d, zq, knots, rows, {})
    above = bounds(d, first, test)
    c = chances(d, zq, knots, rows, above)
    res = evaluate(d, c, test)
    res["above_bound"] = above
    # na stronie: mapy z surowych szans poza próbą (kwantyle walk-forward), cała historia (D2)
    prod_maps = maps(d, pd_, pu_, np.ones(len(d["t"]), dtype=bool))
    _, zfull = full_quantiles(d)
    doc = config(d, res, prod_maps, above, zfull)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float) + "\n")
    CONFIG.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(doc["checked"], indent=1))
    print("granice:", above)
    print("zakres 80%:", {g: round(100 * v[0], 1) for g, v in res["range_80"].items()})
    for side in ("drop", "rise"):
        for key, v in res[side].items():
            if key.startswith("bins:"):
                for x in v:
                    if not x["within_tol"] or key == "bins:wszystko":
                        print(
                            f"{side} {key} {x['from']}-{x['to']}: {100 * x['predicted']:.1f} → "
                            f"{100 * x['realized']:.1f} ({100 * x['error']:+.1f})"
                            f"{'' if x['within_tol'] else ' ✗'}"
                        )
            elif key.startswith(("below:", "above:")) and v is not None:
                print(f"{side} {key}: {v['cases']} przypadków, {100 * v['realized'][0]:.2f}%")


if __name__ == "__main__":
    main()
