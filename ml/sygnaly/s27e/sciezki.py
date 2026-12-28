"""Pomiar wachlarza ścieżek i szans dotknięcia (paths.simulate) poza próbą.

Dla każdej pary i doby t (decyzja o 00:00 UTC, jak ml/sygnaly/kalibracja_przyszlosci.py):
2000 ostatnich świec 1 h (jak FUTURE_CANDLES w API), knoty, ziarno ts[last] // 1 h.
Kopia logiki simulate zwraca dodatkowo pełne rozkłady (koniec horyzontu, połowa, min, max),
żeby policzyć PIT; zgodność z repo sprawdzana assertem na pierwszych przypadkach każdej pary.
Wyjście: npz z wierszami przypadków."""

import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

REPO = Path(sys.argv[1])
DATA = Path(sys.argv[2])
OUT = Path(sys.argv[3])
sys.path.insert(0, str(REPO / "services/platform/src"))
from goatcash.signals._impl import paths as sim  # noqa: E402

H = 3_600_000
DAY = 86_400_000
START = 1_609_459_200_000  # 2021-01-01
HISTORY = 2000
PAIRS = (
    "BTC",
    "ETH",
    "SOL",
    "XRP",
    "DOGE",
    "ADA",
    "LTC",
    "LINK",
    "DOT",
    "AVAX",
    "TRX",
    "BCH",
    "ATOM",
    "XLM",
    "UNI",
    "ETC",
    "FIL",
    "NEAR",
    "AAVE",
    "APT",
)


def sim_full(closes, hours, seed, ts_ms, highs, lows):  # noqa: PLR0913, PLR0917
    arr = np.asarray(closes, dtype=np.float64)
    r_all, u_all, d_all = sim.hour_moves(arr, ts_ms, highs, lows)
    window = r_all[-sim.WINDOW_H :]
    vol_median = float(np.median(window.reshape(-1, 24).std(axis=1, ddof=1)))
    mean = window.mean()
    window = window - mean
    sd = float(window.std(ddof=1))
    sigma = sim.ewma_sigma(r_all)
    scale = sigma / sd
    scaled = window * scale
    up_w = (u_all[-sim.WINDOW_H :] - mean) * scale
    down_w = (d_all[-sim.WINDOW_H :] - mean) * scale
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, scaled.shape[0], size=(sim.N_SIMS, hours))
    draws = scaled[pick]
    cum = np.cumsum(draws, axis=1)
    log_paths = np.concatenate([np.zeros((sim.N_SIMS, 1)), cum], axis=1)
    price = float(arr[-1])
    before = log_paths[:, :-1]
    lmin = np.minimum((before + down_w[pick]).min(axis=1), 0.0)  # log(low/price)
    lmax = np.maximum((before + up_w[pick]).max(axis=1), 0.0)
    return {
        "sigma": sigma,
        "volmed": vol_median,
        "final": log_paths[:, -1],
        "mid": log_paths[:, hours // 2],
        "lmin": lmin,
        "lmax": lmax,
        "price": price,
        "log_paths": log_paths,
    }


def run_pair(p):
    z = np.load(DATA / f"{p}.npz")
    ts, hi, lo, cl = z["ts"], z["h"], z["l"], z["c"]
    pos = {int(t): i for i, t in enumerate(ts)}
    rows = []
    checked = 0
    for hours in (24, 168):
        for t in range(START, int(ts[-1]) - hours * H, DAY):
            last = pos.get(t - H)
            if last is None or last < HISTORY:
                continue
            end = last + hours
            if end >= ts.shape[0] or ts[end] != ts[last] + hours * H:
                continue
            sl = slice(last - HISTORY + 1, last + 1)
            seed = int(ts[last]) // H
            try:
                s = sim_full(cl[sl], hours, seed, ts[sl], hi[sl], lo[sl])
            except ValueError:
                continue
            if not (s["sigma"] > 0):
                continue
            price = s["price"]
            if checked < 3:  # noqa: PLR2004 (zgodność z funkcją z repo na 3 przypadkach)
                f = sim.simulate(
                    cl[sl].tolist(),
                    hours,
                    seed=seed,
                    ts_ms=ts[sl].tolist(),
                    highs=hi[sl].tolist(),
                    lows=lo[sl].tolist(),
                )
                fin = price * np.exp(s["final"])
                q = np.quantile(fin, sim.LEVELS)
                if not np.allclose(q, [r[-1] for r in f.quantiles], rtol=1e-12):
                    raise RuntimeError(f"kwantyle różne od simulate: {p} {t}")
                td = [
                    float(((price * np.exp(s["lmin"])) <= price * (1 - x)).mean())
                    for x in sim.TOUCH_GRID
                ]
                if not np.allclose(td, f.touch_down):
                    raise RuntimeError(f"dotknięcia różne od simulate: {p} {t}")
                checked += 1
            final = math.log(cl[end] / price)
            mid = math.log(cl[last + hours // 2] / price)
            fl = math.log(lo[last + 1 : end + 1].min() / price)
            fh = math.log(hi[last + 1 : end + 1].max() / price)
            fin = s["final"]
            qf = np.quantile(fin, sim.LEVELS)
            lowp = price * np.exp(s["lmin"])
            highp = price * np.exp(s["lmax"])
            tdn = [float((lowp <= price * (1 - x)).mean()) for x in sim.TOUCH_GRID]
            tup = [float((highp >= price * (1 + x)).mean()) for x in sim.TOUCH_GRID]
            hdn = [lo[last + 1 : end + 1].min() <= price * (1 - x) for x in sim.TOUCH_GRID]
            hup = [hi[last + 1 : end + 1].max() >= price * (1 + x) for x in sim.TOUCH_GRID]
            # PIT (z losowaniem remisów: u = F(x-) + V·(F(x) − F(x-)))
            rng = np.random.default_rng(seed ^ 0x5A5A)

            def pit(sample, x, rng=rng):
                lt = (sample < x).mean()
                le = (sample <= x).mean()
                return lt + rng.random() * (le - lt)

            # dotknięcie: U_min = P_sim(min ≤ realized min), U_max = P_sim(max ≥ realized max)
            u_min = pit(s["lmin"], fl)
            u_max = pit(-s["lmax"], -fh)
            rows.append(
                [
                    hours,
                    t,
                    s["sigma"],
                    s["volmed"],
                    final,
                    mid,
                    fl,
                    fh,
                    *qf,
                    pit(fin, final),
                    pit(s["mid"], mid),
                    u_min,
                    u_max,
                    *tdn,
                    *tup,
                    *hdn,
                    *hup,
                ]
            )
    return p, np.array(rows, dtype=np.float64)


if __name__ == "__main__":
    with Pool(9) as pool:
        res = pool.map(run_pair, PAIRS)
    out = {}
    for p, a in res:
        out[p] = a
        print(p, a.shape, flush=True)
    np.savez(OUT, **out)
