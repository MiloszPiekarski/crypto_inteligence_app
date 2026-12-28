"""Podsumowanie warunkowe (koszyk wahań, stan HMM, dni FOMC/CPI, rok) dla wachlarza (stan, R2)
i szans dotknięcia (stan, T1b) z przedziałami; łączy sciezki.npz ze stan.npz po (para, t).

S27c: stan z parametrów produkcyjnych; S27e: stan z walk-forward (`ml/sygnaly/s27e_stany.py`).

    uv run python ml/sygnaly/s27e/ocena_sciezek2.py <repo> <sciezki.npz> <stan.npz> <wynik.json>
"""

import itertools
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from wspolne import (
    BUCKETS,
    DAY,
    T2024,
    H,
    bucket,
    day_boot,
    macro_flags,
    year,
)

REPO = sys.argv[1]
z = np.load(sys.argv[2])
S = np.load(sys.argv[3])
MIN_CASES = 50
MIN_DAYS = 30
TOL = 0.03
DAY_H = 24
REG = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
LEVELS = (0.05, 0.25, 0.5, 0.75, 0.95)
GRID = (0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3)
BINS = (0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0001)
rows = []
states = []
for p in z.files:
    a = z[p]
    st = dict(
        zip(S[p][:, 0].astype(np.int64).tolist(), S[p][:, 1].astype(int).tolist(), strict=False)
    )
    rows.append(a)
    states.append(np.array([st.get(int(x), -1) for x in a[:, 1]]))
A = np.concatenate(rows)
HS = np.concatenate(states)
out = {}
for h in (24, 168):
    m0 = A[:, 0] == h
    a = A[m0]
    hs = HS[m0]
    t = a[:, 1].astype(np.int64)
    days = t // DAY
    blk = 7 if h == DAY_H else 21
    fit = t + h * H <= T2024
    test = t >= T2024
    final = a[:, 4]
    q = a[:, 8:13]
    u = a[:, 13]
    umid = a[:, 14]
    umin = a[:, 15]
    umax = a[:, 16]
    tdn, tup, hdn, hup = a[:, 17:27], a[:, 27:37], a[:, 37:47], a[:, 47:57]
    bk = bucket(a[:, 2], a[:, 3])
    mac = macro_flags(REPO, t, h)
    yr = year(t)
    groups = {"wszystko": test, "makro": test & (mac == 1), "bez_makro": test & (mac == 0)}
    groups.update({f"k:{BUCKETS[b]}": test & (bk == b) for b in range(5)})
    groups.update({f"s:{REG[b]}": test & (hs == b) for b in range(5)})
    groups.update({f"r:{y}": test & (yr == y) for y in (2024, 2025, 2026)})
    # R2 mapa w koszyku (fit 2021–2023)
    lv = {}
    lo = np.zeros(len(u))
    hi = np.ones(len(u))
    lo50 = np.zeros(len(u))
    hi50 = np.ones(len(u))
    for b in range(5):
        lvb = np.quantile(u[fit & (bk == b)], LEVELS)
        lv[BUCKETS[b]] = lvb
        s_ = bk == b
        lo[s_] = lvb[0]
        hi[s_] = lvb[4]
        lo50[s_] = lvb[1]
        hi50[s_] = lvb[3]
    ins0 = (q[:, 0] <= final) & (final <= q[:, 4])
    ins2 = (u >= lo) & (u <= hi)
    ins50 = (u >= lo50) & (u <= hi50)
    mid2 = (umid >= lo) & (umid <= hi)
    o = out[str(h)] = {"wachlarz": {}, "dotk": {}}
    for g, m in groups.items():
        o["wachlarz"][g] = {
            "dni": len(np.unique(days[m])),
            "n": int(m.sum()),
            "stan90": day_boot(ins0[m], days[m], blk)[:3],
            "R2_90": day_boot(ins2[m], days[m], blk)[:3],
            "R2_50": day_boot(ins50[m], days[m], blk)[0],
            "R2_dol": day_boot((u < lo)[m], days[m], blk)[0],
            "R2_gora": day_boot((u > hi)[m], days[m], blk)[0],
            "R2_polowa90": day_boot(mid2[m], days[m], blk)[0],
        }

    # dotknięcia: stan i T1b
    def gmap(uf, p):
        s_ = np.sort(uf)
        return np.searchsorted(s_, p, side="right") / len(s_)

    cdn = np.zeros_like(tdn)
    cup = np.zeros_like(tup)
    for b in range(5):
        mb = fit & (bk == b)
        s_ = bk == b
        cdn[s_] = gmap(umin[mb], tdn[s_])
        cup[s_] = gmap(umax[mb], tup[s_])
    for nm, PD, PU in (("stan", tdn, tup), ("T1b", cdn, cup)):
        res = {}
        for g, m in groups.items():
            P_ = np.concatenate([PD[m].ravel(), PU[m].ravel()])
            Y_ = np.concatenate([hdn[m].ravel(), hup[m].ravel()])
            D_ = np.concatenate([np.repeat(days[m], 10)] * 2)
            worst = 0.0
            worst_ci = None
            sig = []
            for lo_, hi_ in itertools.pairwise(BINS):
                mm = (lo_ <= P_) & (hi_ > P_)
                if mm.sum() < MIN_CASES:
                    continue
                d, lw, uu, nd = day_boot(Y_[mm] - P_[mm], D_[mm], blk)
                if nd < MIN_DAYS:
                    continue
                if abs(d) > worst:
                    worst = abs(d)
                    worst_ci = (lo_, round(100 * d, 1), round(100 * lw, 1), round(100 * uu, 1), nd)
                if lw > TOL or uu < -TOL:
                    sig.append((lo_, round(100 * d, 1), nd))
            # dla poziomów stopu: średnia przewidziana vs zrealizowana na każdym poziomie i stronie
            lvl = []
            for i, x in enumerate(GRID):
                for side, PP, YY in (("dol", PD, hdn), ("gora", PU, hup)):
                    d, lw, uu, nd = day_boot(YY[m, i] - PP[m, i], days[m], blk)
                    lvl.append(
                        (
                            x,
                            side,
                            round(100 * PP[m, i].mean(), 1),
                            round(100 * YY[m, i].mean(), 1),
                            round(100 * d, 1),
                            round(100 * lw, 1),
                            round(100 * uu, 1),
                        )
                    )
            res[g] = {
                "max": worst,
                "max_szczegol": worst_ci,
                "istotnie_poza_3": sig,
                "poziomy": lvl,
            }
        o["dotk"][nm] = res
    o["R2_poziomy_fit"] = {k: v.tolist() for k, v in lv.items()}
    # mapy produkcyjne (cała historia 2021–2026), do konfiguracji
    full = t + h * H <= int(t.max())
    o["R2_poziomy_cala"] = {
        BUCKETS[b]: np.quantile(u[full & (bk == b)], LEVELS).round(4).tolist() for b in range(5)
    }
    knots = [0.0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98, 1.0]
    o["T1b_wezly_cala"] = {
        BUCKETS[b]: {
            "dol": gmap(umin[full & (bk == b)], np.array(knots)).round(4).tolist(),
            "gora": gmap(umax[full & (bk == b)], np.array(knots)).round(4).tolist(),
        }
        for b in range(5)
    }
    o["T1b_wezly_p"] = knots
Path(sys.argv[4]).write_text(json.dumps(out, indent=1, default=float))
for h in ("24", "168"):
    print("=====", h)
    for g, v in out[h]["wachlarz"].items():
        r2 = [round(100 * x, 1) for x in v["R2_90"]]
        print(f"  {g:22s} dni {v['dni']:5d} stan90 {100 * v['stan90'][0]:5.1f} R2_90 {r2}")
    for nm in ("stan", "T1b"):
        print("  dotk", nm)
        for g, v in out[h]["dotk"][nm].items():
            print(f"    {g:22s} max {100 * v['max']:4.1f} {v['max_szczegol']}")
