"""Agent Ryzyko (risk_forecast z repo: GARCH(1,1)/EWMA na 1000 h zwrotów 1 h) o 00:00 UTC
(albo o godzinie z 4. argumentu, S27d po recenzji K1: panel liczy się o każdej godzinie) każdej
doby, wynik 24 h, cechy reżimu HMM (ret_log_24h, vol_realized_24h co 24 h) i koszyk
wahań jak w sygnałach (σ_EWMA 1 h / mediana σ dobowej 1 h z 30 dni). Wyjście: npz.

Pomiar S27c i S27d:
    uv run python ml/sygnaly/s27c/ryzyko.py <repo> <katalog z dane.py> <ryzyko.npz> [godzina]"""

import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

WINDOW_30D = 720
REPO = Path(sys.argv[1])
DATA = Path(sys.argv[2])
OUT = Path(sys.argv[3])
HOUR = int(sys.argv[4]) if len(sys.argv) > 4 else 0  # noqa: PLR2004 (godzina decyzji UTC, 0–23)
sys.path.insert(0, str(REPO / "services/platform/src"))
from goatcash.agents._impl.garch import ewma_next_variance, fit_garch  # noqa: E402
from goatcash.signals._impl.paths import ewma_sigma  # noqa: E402

H = 3_600_000
DAY = 86_400_000
START = 1_577_836_800_000 + 14 * DAY + HOUR * 3_600_000  # 2020-01-15, godzina decyzji
WINDOW = 1000
MIN_RET = 500
LAM = 0.94
HZN = 24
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


def run_pair(p):
    z = np.load(DATA / f"{p}.npz")
    ts0 = int(z["ts"][0])
    n = int((z["ts"][-1] - ts0) // H) + 1
    close = np.full(n, np.nan)
    idx = ((z["ts"] - ts0) // H).astype(int)
    close[idx] = z["c"]
    # wiersz i = świeca zaczynająca się ts0 + i·h, zamknięta w ts0 + (i+1)·h (as_of)
    rows = []
    lr = np.diff(np.log(close))
    for t in range(START, int(z["ts"][-1]) + H - HZN * H, DAY):
        i = (t - H - ts0) // H  # świeca zamknięta w t
        if i < HZN or i + HZN >= n:
            continue
        recent = close[i - HZN : i + 1]
        if not np.all(np.isfinite(recent)):
            continue
        c = close[max(0, i - WINDOW) : i + 1]
        prices = c[np.isfinite(c)]
        r = np.diff(np.log(prices))
        if r.shape[0] < MIN_RET or not float(np.std(r)) > 0:
            continue
        s_ewma = math.sqrt(HZN * ewma_next_variance(r, LAM))
        try:
            fit = fit_garch(r)
        except ValueError:
            fit = None
        if fit is not None and fit.converged and fit.stationary:
            s24 = math.sqrt(fit.horizon_variance(r, HZN))
            model = 1
        else:
            s24 = s_ewma
            model = 0
        fut = close[i + HZN]
        y = math.log(fut / close[i]) if np.isfinite(fut) else np.nan
        # cechy HMM co 24 h: ret_log_24h i vol_realized_24h w wierszu i
        ret24 = math.log(close[i] / close[i - 24])
        rv = lr[i - 24 : i]  # zwroty z 24 h do wiersza i (lr[k] = ln c[k+1]/c[k])
        vol24 = math.sqrt(float(np.sum(rv**2))) if np.all(np.isfinite(rv)) else np.nan
        # koszyk wahań jak w sygnałach: σ_EWMA 1 h (do 2000 świec) / mediana σ dobowej z 30 dni
        c2 = close[max(0, i - 1999) : i + 1]
        ok = np.isfinite(c2[1:]) & np.isfinite(c2[:-1])
        r2 = np.diff(np.log(c2))[ok]
        if r2.shape[0] >= WINDOW_30D:
            w = r2[-WINDOW_30D:]
            volmed = float(np.median(w.reshape(-1, 24).std(axis=1, ddof=1)))
            sig1h = ewma_sigma(r2)
        else:
            volmed = sig1h = np.nan
        rows.append([t, s24, s_ewma, model, y, ret24, vol24, sig1h, volmed])
    return p, np.array(rows)


if __name__ == "__main__":
    with Pool(9) as pool:
        res = pool.map(run_pair, PAIRS)
    np.savez(OUT, **dict(res))
    for p, a in res:
        print(p, a.shape, flush=True)
