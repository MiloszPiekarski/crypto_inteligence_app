"""Wspólne: przedziały z bootstrapu blokowego po dniach, koszyki, kalendarz makro, testy VaR."""

import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy import stats

DAY = 86_400_000
H = 3_600_000
T2024 = 1_704_067_200_000  # 2024-01-01
T2021 = 1_609_459_200_000
EDGES = (0.75, 0.9, 1.15, 1.5)
BUCKETS = ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie")


def year(t):
    return np.array([datetime.utcfromtimestamp(x / 1000).year for x in t])


def bucket(sig, volmed):
    r = sig / volmed
    b = np.searchsorted(np.array(EDGES), r, side="right")
    b = np.where(np.isfinite(r), b, -1)
    return b


def macro_flags(repo, t, hours):
    doc = json.loads(
        (
            Path(repo) / "services/platform/src/goatcash/signals/config/macro_calendar.json"
        ).read_text()
    )
    ev = np.array(
        sorted(
            int(datetime.fromisoformat(e["at"].replace("Z", "+00:00")).timestamp() * 1000)
            for e in doc["events"]
        )
    )
    first = int(ev.min())
    out = np.zeros(len(t), dtype=int)  # 1 = publikacja w [t, t+H), 0 = bez, -1 = poza kalendarzem
    for k, x in enumerate(t):
        if x < first - 40 * DAY:
            out[k] = -1
            continue
        j = np.searchsorted(ev, x, side="left")
        out[k] = int(j < len(ev) and ev[j] < x + hours * H)
    return out


def day_boot(hit, days, block, reps=1000, seed=7):
    """Średnia wskaźnika i 95% przedział z bootstrapu blokowego po dniach (bloki `block` dni)."""
    hit = np.asarray(hit, dtype=float)
    days = np.asarray(days)
    ud, inv = np.unique(days, return_inverse=True)
    s = np.bincount(inv, weights=hit, minlength=len(ud))
    c = np.bincount(inv, minlength=len(ud)).astype(float)
    n = len(ud)
    if n == 0:
        return math.nan, math.nan, math.nan, 0
    rng = np.random.default_rng(seed)
    nb = max(1, math.ceil(n / block))
    starts = rng.integers(0, max(1, n - block + 1), size=(reps, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(reps, -1)[:, :n]
    idx = np.minimum(idx, n - 1)
    m = s[idx].sum(1) / c[idx].sum(1)
    return float(s.sum() / c.sum()), float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975)), n


def kupiec(x, p):
    n = len(x)
    k = int(np.sum(x))
    if n == 0:
        return math.nan
    ph = k / n
    l0 = (n - k) * math.log(1 - p) + k * math.log(p)
    l1 = ((n - k) * math.log(1 - ph) if k < n else 0) + (k * math.log(ph) if k > 0 else 0)
    return float(stats.chi2.sf(-2 * (l0 - l1), 1))


def christoffersen(x, p):
    """LR_ind i LR_cc (Christoffersen 1998) dla ciągu przekroczeń 0/1; zwraca (p_ind, p_cc)."""
    x = np.asarray(x, dtype=int)
    a, b = x[:-1], x[1:]
    n00 = int(np.sum((a == 0) & (b == 0)))
    n01 = int(np.sum((a == 0) & (b == 1)))
    n10 = int(np.sum((a == 1) & (b == 0)))
    n11 = int(np.sum((a == 1) & (b == 1)))

    def ll(n0, n1, q):
        return (n0 * math.log(1 - q) if n0 and q < 1 else 0) + (
            n1 * math.log(q) if n1 and q > 0 else 0
        )

    p01 = n01 / max(1, n00 + n01)
    p11 = n11 / max(1, n10 + n11)
    p1 = (n01 + n11) / max(1, len(a))
    lr_ind = -2 * (ll(n00 + n10, n01 + n11, p1) - ll(n00, n01, p01) - ll(n10, n11, p11))
    lr_pof = -2 * (ll(len(a) - n01 - n11, n01 + n11, p) - ll(len(a) - n01 - n11, n01 + n11, p1))
    return float(stats.chi2.sf(lr_ind, 1)), float(stats.chi2.sf(lr_pof + lr_ind, 2))


def fmt(v, d=1):
    return "—" if v is None or not np.isfinite(v) else f"{100 * v:.{d}f}".replace(".", ",")
