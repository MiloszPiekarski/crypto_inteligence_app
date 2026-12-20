"""S27d (decyzja S47): panel „Co może się stać w ciągu 24 h” w ±3 pkt.

Pomiar S27c (`docs/praca/raport-sygnaly-s27c-pomiar.md`, pkt 3): zakres „8 na 10” obejmował
86,2% dni zamiast 80%, a szanse ruchu o więcej niż 5% były zawyżone o 4,5–6,2 pkt (liniowa
interpolacja między kwantylami 5 i 25% oceny łącznej). Wariant K3: gęste kwantyle z = zwrot
24 h / σ_24h agenta Ryzyko (siatka 0,5–99,5%) osobno w koszyku wahań.

Skrypt mierzy dokładnie funkcję ze strony (`goatcash.signals.api.outlook_chances`):
- kwantyle z w koszyku walk-forward (co 91 dni od 2021-01-01, okno rozszerzające, mniej niż
  200 przypadków w koszyku: wszystkie koszyki);
- test 2024-01-01 – koniec danych, bootstrap blokowy po dniach (bloki 7 dni);
- szanse przez mapę izotoniczną (wspólną dla spadku i wzrostu, poza dniami FOMC/CPI),
  dopasowywaną walk-forward w tych samych krokach;
- zakres 80% (kwantyle 10 i 90%), szanse spadku i wzrostu o więcej niż 5%, w dni
  z publikacją FOMC/CPI bez szans, poniżej 3% „mniej niż 3%”, powyżej 20% tylko „ponad 10%”.

Zapisuje `signals/config/outlook_recal.json` (kwantyle z na całej historii, blok „checked”
z wyniku testu) i `docs/praca/raport-sygnaly-s27d/wynik.json`.

Dane: `ml/sygnaly/s27c/dane.py` (świece 1 h Binance, 20 par) → `ml/sygnaly/s27c/ryzyko.py`
(σ_24h agenta Ryzyko o 00:00 UTC, wynik 24 h, koszyk wahań) → `ryzyko.npz`.

    uv run python ml/sygnaly/s27d_panel.py <ryzyko.npz>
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
EDGES = (0.75, 0.9, 1.15, 1.5)
BUCKETS = ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie")
BINS = (0.0, 0.02, 0.05, 0.1, 0.2, 0.3001)
TOL = 0.03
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
    z = np.load(path)
    rows = [np.column_stack([np.full(len(z[p]), k), z[p]]) for k, p in enumerate(z.files)]
    a = np.concatenate(rows)
    a = a[np.isfinite(a[:, 5])]  # wynik 24 h znany
    t = a[:, 1].astype(np.int64)
    b = np.array(
        [volatility_bucket_of(s, v, EDGES) or "" for s, v in zip(a[:, 8], a[:, 9], strict=True)]
    )
    return {"t": t, "s24": a[:, 2], "y": a[:, 5], "bucket": b, "z": a[:, 5] / a[:, 2]}


def iso_map(
    pd_: np.ndarray, pu_: np.ndarray, dh: np.ndarray, uh: np.ndarray
) -> tuple[list[float], list[float]]:
    """Mapa izotoniczna (węzły) z surowych szans obu stron."""
    x = np.concatenate([pd_, pu_])
    y = np.concatenate([dh, uh])
    iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(x, y)
    return [float(v) for v in iso.X_thresholds_], [float(v) for v in iso.y_thresholds_]


def raw(d: dict[str, np.ndarray], zq: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ok = np.all(np.isfinite(zq), axis=1)
    pd_ = np.full(len(d["t"]), np.nan)
    pu_ = np.full(len(d["t"]), np.nan)
    for i in np.flatnonzero(ok):
        pd_[i], pu_[i] = raw_chances(zq[i].tolist(), float(d["s24"][i]))
    return pd_, pu_


def hits(d: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    return (d["y"] < math.log(0.95)).astype(float), (d["y"] > math.log(1.05)).astype(float)


def walk_knots(d: dict[str, np.ndarray], pd_: np.ndarray, pu_: np.ndarray) -> list:
    """Mapa izotoniczna znana w chwili t (walk-forward co 91 dni, bez dni FOMC/CPI)."""
    t = d["t"]
    dh, uh = hits(d)
    macro = macro_flags(t)
    out: list = [None] * len(t)
    starts = list(range(T2021, int(t.max()) + DAY, 91 * DAY))
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else int(t.max()) + DAY
        kn = (t + DAY <= start) & np.isfinite(pd_) & (macro == 0)
        if kn.sum() < 2000:  # noqa: PLR2004
            continue
        k = iso_map(pd_[kn], pu_[kn], dh[kn], uh[kn])
        for i in np.flatnonzero((t >= start) & (t < end)):
            out[i] = k
    return out


def walk(d: dict[str, np.ndarray]) -> np.ndarray:
    """Kwantyle z (OUTLOOK_LEVELS) znane w chwili t: walk-forward co 91 dni w koszyku."""
    t, z, b = d["t"], d["z"], d["bucket"]
    out = np.full((len(t), len(OUTLOOK_LEVELS)), np.nan)
    starts = list(range(T2021, int(t.max()) + DAY, 91 * DAY))
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else int(t.max()) + DAY
        known = t + DAY <= start
        cur = (t >= start) & (t < end)
        for g in np.unique(b[cur]):
            kg = known & (b == g)
            src = z[kg] if kg.sum() >= MIN_BUCKET else z[known]
            out[cur & (b == g)] = np.quantile(src, OUTLOOK_LEVELS)
    return out


def bins(pred: np.ndarray, hit: np.ndarray, days: np.ndarray, mask: np.ndarray) -> list[dict]:
    res = []
    for lo, hi in itertools.pairwise(BINS):
        m = mask & (pred >= lo) & (pred < hi)
        if m.sum() < 50:  # noqa: PLR2004
            continue
        err = day_boot(hit[m] - pred[m], days[m])
        res.append(
            {
                "from": lo,
                "to": min(hi, 0.3),
                "cases": int(m.sum()),
                "days": err[3],
                "predicted": float(pred[m].mean()),
                "realized": float(hit[m].mean()),
                "error": err[0],
                "ci": err[1:3],
                "outside_tol": bool(err[1] > TOL or err[2] < -TOL),
            }
        )
    return res


def evaluate(d: dict[str, np.ndarray], zq: np.ndarray, knots: list) -> dict:
    t, y, s24, b = d["t"], d["y"], d["s24"], d["bucket"]
    days = t // DAY
    years = np.array([datetime.fromtimestamp(x / 1000, UTC).year for x in t])
    macro = macro_flags(t)
    test = (t >= T2024) & np.all(np.isfinite(zq), axis=1) & np.array([k is not None for k in knots])
    lo = np.full(len(t), np.nan)
    hi = np.full(len(t), np.nan)
    pdrop = np.full(len(t), np.nan)
    prise = np.full(len(t), np.nan)
    kd = np.full(len(t), "", dtype=object)
    ku = np.full(len(t), "", dtype=object)
    for i in np.flatnonzero(test):
        c = outlook_chances(zq[i].tolist(), float(s24[i]), macro=bool(macro[i]), knots=knots[i])
        lo[i], hi[i] = c.low, c.high
        if c.drop is not None and c.rise is not None:
            pdrop[i], kd[i] = c.drop.p, c.drop.kind
            prise[i], ku[i] = c.rise.p, c.rise.kind
    inside = ((y >= lo) & (y <= hi)).astype(float)
    dh = (y < math.log(0.95)).astype(float)
    uh = (y > math.log(1.05)).astype(float)
    groups = {"wszystko": test, "fomc_cpi": test & (macro == 1)}
    groups |= {f"koszyk:{k}": test & (b == k) for k in BUCKETS}
    groups |= {f"rok:{v}": test & (years == v) for v in np.unique(years[test])}
    out: dict = {
        "range_80": {g: day_boot(inside[m], days[m]) for g, m in groups.items() if m.any()}
    }
    for name, p, k, hit in (("drop", pdrop, kd, dh), ("rise", prise, ku, uh)):
        val = test & (k == "value")
        side = {"bins": bins(p, hit, days, val)}
        side |= {
            f"bins_{g}": bins(p, hit, days, val & (b == g.split(":")[1]))
            for g in groups
            if g.startswith("koszyk:")
        }
        for kind in ("below", "above"):
            m = test & (k == kind)
            side[kind] = (
                None
                if not m.any()
                else {"cases": int(m.sum()), "realized": day_boot(hit[m], days[m])}
            )
        side["hidden_fomc_cpi"] = int((test & (macro == 1)).sum())
        out[name] = side
    out["test"] = {
        "from": "2024-01-01",
        "cases": int(test.sum()),
        "days": len(np.unique(days[test])),
    }
    return out


def config(d: dict[str, np.ndarray], res: dict, pd_full: np.ndarray, pu_full: np.ndarray) -> dict:
    r80 = res["range_80"]
    cells = [
        s
        for side in ("drop", "rise")
        for key, v in res[side].items()
        if key.startswith("bins")
        for s in v
    ]
    worst = max(abs(c["error"]) for c in cells)
    return {
        "source": (
            "ml/sygnaly/s27d_panel.py (Binance spot 1 h, 20 par, decyzja 00:00 UTC, cała historia)"
        ),
        "bucket_edges": list(EDGES),
        "levels": list(OUTLOOK_LEVELS),
        "chance_map": dict(
            zip(("x", "y"), iso_map(*full_map_inputs(d, pd_full, pu_full)), strict=True)
        ),
        "by_bucket": {
            k: {
                "cases": int((d["bucket"] == k).sum()),
                "z": np.quantile(d["z"][d["bucket"] == k], OUTLOOK_LEVELS).round(4).tolist(),
            }
            for k in BUCKETS
        },
        "checked": {
            "period_from": "2024-01-01",
            "period_to": datetime.fromtimestamp(int(d["t"].max()) / 1000, UTC).date().isoformat(),
            "cases": res["test"]["cases"],
            "days": res["test"]["days"],
            "pairs": 20,
            "range_80_coverage": round(r80["wszystko"][0], 4),
            "range_80_bucket_min": round(
                min(v[0] for g, v in r80.items() if g.startswith("koszyk:")), 4
            ),
            "range_80_bucket_max": round(
                max(v[0] for g, v in r80.items() if g.startswith("koszyk:")), 4
            ),
            "chance_max_abs_error": round(worst, 4),
        },
    }


def full_map_inputs(d: dict[str, np.ndarray], pd_: np.ndarray, pu_: np.ndarray) -> tuple:
    """Surowe szanse z kwantyli całej historii (jak na stronie) i trafienia, bez dni FOMC/CPI."""
    dh, uh = hits(d)
    m = np.isfinite(pd_) & (macro_flags(d["t"]) == 0)
    return pd_[m], pu_[m], dh[m], uh[m]


def full_quantiles(d: dict[str, np.ndarray]) -> np.ndarray:
    """Kwantyle z całej historii w koszyku (konfiguracja na stronie), przypisane do wierszy."""
    out = np.full((len(d["t"]), len(OUTLOOK_LEVELS)), np.nan)
    for k in BUCKETS:
        m = d["bucket"] == k
        if m.any():
            out[m] = np.quantile(d["z"][m], OUTLOOK_LEVELS)
    return out


def main() -> None:
    d = load(Path(sys.argv[1]))
    zq = walk(d)
    pd_, pu_ = raw(d, zq)
    res = evaluate(d, zq, walk_knots(d, pd_, pu_))
    pdf, puf = raw(d, full_quantiles(d))
    doc = config(d, res, pdf, puf)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float) + "\n")
    CONFIG.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(doc["checked"], indent=1))
    print("zakres 80%:", {g: round(100 * v[0], 1) for g, v in res["range_80"].items()})
    for side in ("drop", "rise"):
        for key, v in res[side].items():
            if key.startswith("bins"):
                for c in v:
                    flag = " ✗" if c["outside_tol"] else ""
                    pred, real, err = (100 * c[k] for k in ("predicted", "realized", "error"))
                    print(
                        f"{side} {key} {c['from']}-{c['to']}: {pred:.1f} → {real:.1f} "
                        f"({err:+.1f}; {c['days']} dni){flag}"
                    )
        print(side, "mniej niż / ponad:", res[side]["below"], res[side]["above"])


if __name__ == "__main__":
    main()
