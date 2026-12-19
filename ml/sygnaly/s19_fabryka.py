"""Fabryka kandydatów S19 (decyzja S37): 13 rodzin, 226 konfiguracji i portfel P.

Wszystko według `docs/praca/preregistracja-s19.md` (zapisana przed tym kodem):
- decyzja o pełnej godzinie T (indeks siatki i = świeca otwarta o T), tylko świece < i;
- wejście po otwarciu świecy i + 1, wyjście po zamknięciu świecy i + H;
- koszt 0,30% na nogę, wynik obserwacji = średnia nóg, obserwacje bez nakładania;
- wybór: najwyższe t w oknie 2019-07-01 (F5, F6: 2022-01-08) – 2023 z embargiem;
- test 2024-01-01 – 2026-12-16: bootstrap stacjonarny, Holm, W1, każdy rok > 0, n ≥ 30.

Uruchomienie:
`uv run python ml/sygnaly/s19_fabryka.py --dane <katalog S15> --derywaty <katalog S7>
--out <plik.json>`; katalog S15 z `ml/sygnaly/dane_s15.py`, katalog S7 z plikami
`funding.parquet` i `premium.parquet` (Bybit, `ml/sygnaly/dane_s7.py`).
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import polars as pl

HOUR = 3_600_000
DAY = 24 * HOUR
COST = 0.003
K = 4
MIN_PAIRS = 8
MIN_N = 30
BLOCK = 5
B = 10_000
SEED = 19
ALPHA = 0.05
SIGMA_H = 720


def ms(y: int, m: int, d: int) -> int:
    return int(datetime(y, m, d, tzinfo=UTC).timestamp() * 1000)


SEL_START = ms(2019, 7, 1)
SEL_START_DERIV = ms(2022, 1, 8)
TEST_START = ms(2024, 1, 1)
TEST_END = ms(2026, 12, 16)
TEST_YEARS = (2024, 2025, 2026)
BTC_ETH = ("BTC", "ETH")

Legs = list[tuple[int, int]]  # (indeks pary, kierunek ±1)


def day_of(t_ms: int) -> date:
    return datetime.fromtimestamp(t_ms / 1000, tz=UTC).date()


@dataclass
class Rynek:
    """Siatka godzinowa od `t0`; tablice (pary, godziny) z NaN tam, gdzie świecy nie ma."""

    t0: int
    pairs: list[str]
    o: np.ndarray
    h: np.ndarray
    lo: np.ndarray
    c: np.ndarray
    v: np.ndarray
    tb: np.ndarray
    funding: np.ndarray  # wartość rozliczenia w godzinie rozliczenia, NaN poza nią
    premium: np.ndarray  # zamknięcie świecy premii (kontrakt wobec indeksu spot)
    cb: dict[str, np.ndarray]  # zamknięcie Coinbase <BAZA>-USD na tej samej siatce
    fng: dict[date, float] = field(default_factory=dict[date, float])
    stable: dict[date, float] = field(default_factory=dict[date, float])
    flow: dict[str, dict[date, float]] = field(default_factory=dict[str, dict[date, float]])

    @property
    def n(self) -> int:
        return int(self.c.shape[1])

    def time(self, i: int) -> int:
        return self.t0 + i * HOUR

    def idx(self, base: str) -> int:
        return self.pairs.index(base)


# --- cechy (wartość w kolumnie i używa tylko świec < i) ------------------------------------


def lagged(a: np.ndarray, k: int = 1) -> np.ndarray:
    """out[:, i] = a[:, i - k] (NaN na początku)."""
    out = np.full_like(a, np.nan)
    if k < a.shape[-1]:
        out[..., k:] = a[..., :-k]
    return out


def ret_past(c: np.ndarray, n: int) -> np.ndarray:
    """Zwrot z n godzin zakończony na świecy i − 1: c[i−1] / c[i−1−n] − 1."""
    x = np.full_like(c, np.nan)
    x[..., n:] = c[..., n:] / c[..., :-n] - 1
    return lagged(x)


def roll(a: np.ndarray, w: int, how: str) -> np.ndarray:
    """Okno w świec kończące się na świecy i − 1 (pełne okno, inaczej NaN)."""
    df = pd.DataFrame(np.atleast_2d(a).T)
    r = df.rolling(w, min_periods=w)
    out = getattr(r, how)().to_numpy().T
    return lagged(out).reshape(a.shape)


def window_nanmean(a: np.ndarray, w: int) -> np.ndarray:
    """Średnia wartości obecnych w oknie świec i − w … i − 1 (np. rozliczenia fundingu)."""
    df = pd.DataFrame(np.atleast_2d(a).T)
    out = df.rolling(w, min_periods=1).mean().to_numpy().T
    return lagged(out).reshape(a.shape)


def ranking_legs(score: np.ndarray, sign: int) -> Legs:
    ok = np.where(np.isfinite(score))[0]
    if len(ok) < MIN_PAIRS:
        return []
    order = ok[np.argsort(score[ok], kind="stable")]
    return [(int(p), sign) for p in order[-K:]] + [(int(p), -sign) for p in order[:K]]


# --- konfiguracje -----------------------------------------------------------------------


@dataclass(frozen=True)
class Konf:
    rodzina: str
    nr: int
    params: dict[str, Any]
    hold_h: int
    hourly: bool
    legs: Callable[[int], Legs] = field(compare=False, repr=False)
    start: int = SEL_START


def konfiguracje(r: Rynek) -> list[Konf]:  # noqa: PLR0912, PLR0915 (13 rodzin jak w preregistracji)
    out: list[Konf] = []
    cache: dict[Any, np.ndarray] = {}

    def memo(key: Any, f: Callable[[], np.ndarray]) -> np.ndarray:
        if key not in cache:
            cache[key] = f()
        return cache[key]

    def add(  # noqa: PLR0913, PLR0917
        rodzina: str,
        params: dict[str, Any],
        hold_h: int,
        hourly: bool,
        legs: Callable[[int], Legs],
        start: int = SEL_START,
    ) -> None:
        nr = sum(1 for k in out if k.rodzina == rodzina) + 1
        out.append(Konf(rodzina, nr, params, hold_h, hourly, legs, start))

    i_btc, i_eth = r.idx("BTC"), r.idx("ETH")
    alts = [p for p in range(len(r.pairs)) if p != i_btc]
    be = (i_btc, i_eth)

    # F1 ranking zwrotu
    for lb in (1, 3, 7, 14, 28):
        sc = memo(("ret", 24 * lb), lambda lb=lb: ret_past(r.c, 24 * lb))
        for hd in (1, 3, 7):
            for name, sign in (("podąża", 1), ("przeciw", -1)):
                add(
                    "F1",
                    {"L_dni": lb, "H_dni": hd, "kierunek": name},
                    24 * hd,
                    False,
                    lambda i, sc=sc, sign=sign: ranking_legs(sc[:, i], sign),
                )

    # F2 trend jednej pary
    for lb in (7, 14, 28, 56):
        sc = memo(("ret", 24 * lb), lambda lb=lb: ret_past(r.c, 24 * lb))
        for hd in (1, 7):
            for wariant in ("long_short", "tylko_long"):

                def f2(i: int, sc: np.ndarray = sc, wariant: str = wariant) -> Legs:
                    s = sc[:, i]
                    legs = [(p, 1) for p in range(len(s)) if s[p] > 0]
                    if wariant == "long_short":
                        legs += [(p, -1) for p in range(len(s)) if s[p] < 0]
                    return legs

                add("F2", {"L_dni": lb, "H_dni": hd, "wariant": wariant}, 24 * hd, False, f2)

    # F3 BTC prowadzi alty
    for lh in (1, 4, 24):
        x = np.full(r.n, np.nan)
        x[lh:] = r.c[i_btc, lh:] / r.c[i_btc, :-lh] - 1
        cur = lagged(x)
        sd = roll(x, SIGMA_H, "std")
        for z in (1.5, 2.5):
            for hh in (4, 24):
                for name, sign in (("podąża", 1), ("przeciw", -1)):

                    def f3(
                        i: int,
                        cur: np.ndarray = cur,
                        sd: np.ndarray = sd,
                        z: float = z,
                        sign: int = sign,
                    ) -> Legs:
                        a, s = cur[i], sd[i]
                        if not (np.isfinite(a) and np.isfinite(s)) or abs(a) < z * s or s == 0:
                            return []
                        d = sign * (1 if a > 0 else -1)
                        return [(p, d) for p in alts]

                    add("F3", {"L_h": lh, "z": z, "H_h": hh, "kierunek": name}, hh, True, f3)

    # F4 przesadny ruch pary
    x24 = np.full_like(r.c, np.nan)
    x24[:, 24:] = r.c[:, 24:] / r.c[:, :-24] - 1
    cur24 = lagged(x24)
    sd24 = roll(x24, SIGMA_H, "std")
    q = r.v * r.c
    v24 = pd.DataFrame(q.T).rolling(24, min_periods=24).sum().to_numpy().T  # kończy się na j
    med = np.full_like(v24, np.nan)
    for p in range(v24.shape[0]):
        stack = np.stack([lagged(v24[p], 1 + 24 * k) for k in range(1, 31)])
        with np.errstate(all="ignore"):
            med[p] = np.median(stack, axis=0)  # NaN, gdy którejś doby brak
    vcur = lagged(v24)
    for typ in ("spadek_long", "wzrost_short"):
        for z in (2.0, 3.0):
            for vm in (1.5, 3.0):
                for hh in (24, 72):

                    def f4(i: int, typ: str = typ, z: float = z, vm: float = vm) -> Legs:
                        a, s, vv, mm = cur24[:, i], sd24[:, i], vcur[:, i], med[:, i]
                        with np.errstate(invalid="ignore"):
                            vol_ok = vv >= vm * mm
                            if typ == "spadek_long":
                                hit = (a <= -z * s) & vol_ok
                                return [(int(p), 1) for p in np.where(hit)[0]]
                            hit = (a >= z * s) & vol_ok
                        return [(int(p), -1) for p in np.where(hit)[0]]

                    add("F4", {"typ": typ, "z": z, "v": vm, "H_h": hh}, hh, True, f4)

    # F5 ranking fundingu, F6 ranking premii
    for lb in (1, 3, 7):
        fu = memo(("fund", lb), lambda lb=lb: window_nanmean(r.funding, 24 * lb))
        pr = memo(("prem", lb), lambda lb=lb: roll(r.premium, 24 * lb, "mean"))
        for hd in (1, 3, 7):
            for name, sign in (("przeciw", -1), ("podąża", 1)):
                add(
                    "F5",
                    {"L_dni": lb, "H_dni": hd, "kierunek": name},
                    24 * hd,
                    False,
                    lambda i, s=fu, sign=sign: ranking_legs(s[:, i], sign),
                    SEL_START_DERIV,
                )
        for hd in (1, 3, 7):
            for name, sign in (("przeciw", -1), ("podąża", 1)):
                add(
                    "F6",
                    {"L_dni": lb, "H_dni": hd, "kierunek": name},
                    24 * hd,
                    False,
                    lambda i, s=pr, sign=sign: ranking_legs(s[:, i], sign),
                    SEL_START_DERIV,
                )

    # F7 ranking przewagi kupujących
    for lb in (1, 3, 7):
        w = 24 * lb
        share = roll(r.tb, w, "sum") / roll(r.v, w, "sum")
        for hd in (1, 3, 7):
            for name, sign in (("podąża", 1), ("przeciw", -1)):
                add(
                    "F7",
                    {"L_dni": lb, "H_dni": hd, "kierunek": name},
                    24 * hd,
                    False,
                    lambda i, s=share, sign=sign: ranking_legs(s[:, i], sign),
                )

    # F8 wybicie z zakresu (maksimum i minimum z N dni przed dniem świecy i − 1)
    last = lagged(r.c)
    for nd in (20, 55):
        hi = lagged(roll(r.h, 24 * nd, "max"), 24)
        lo = lagged(roll(r.lo, 24 * nd, "min"), 24)
        for wariant in ("tylko_long", "tylko_short", "oba"):
            for hd in (3, 7):

                def f8(
                    i: int, hi: np.ndarray = hi, lo: np.ndarray = lo, wariant: str = wariant
                ) -> Legs:
                    legs: Legs = []
                    with np.errstate(invalid="ignore"):
                        if wariant != "tylko_short":
                            legs += [(int(p), 1) for p in np.where(last[:, i] > hi[:, i])[0]]
                        if wariant != "tylko_long":
                            legs += [(int(p), -1) for p in np.where(last[:, i] < lo[:, i])[0]]
                    return legs

                add("F8", {"N_dni": nd, "wariant": wariant, "H_dni": hd}, 24 * hd, False, f8)

    # F9 dzień tygodnia
    for wd in range(7):
        for name, d in (("long", 1), ("short", -1)):
            add(
                "F9",
                {"dzien": wd, "kierunek": name},
                24,
                False,
                lambda i, wd=wd, d=d: (
                    [(p, d) for p in be] if day_of(r.time(i)).weekday() == wd else []
                ),
            )

    # F10 strach i chciwość (wartość z dnia D − 1)
    for side, levels in (("long", (10, 20, 25)), ("short", (75, 80, 90))):
        for lvl in levels:
            for name, sgn in (("przeciw", 1), ("podąża", -1)):
                for hd in (1, 7):

                    def f10(i: int, side: str = side, lvl: int = lvl, sgn: int = sgn) -> Legs:
                        val = r.fng.get(day_of(r.time(i)) - timedelta(days=1))
                        if val is None:
                            return []
                        if side == "long" and val <= lvl:
                            return [(p, sgn) for p in be]
                        if side == "short" and val >= lvl:
                            return [(p, -sgn) for p in be]
                        return []

                    add(
                        "F10",
                        {"strona": side, "prog": lvl, "kierunek": name, "H_dni": hd},
                        24 * hd,
                        False,
                        f10,
                    )

    # F11 podaż stablecoinów (dzień ≤ D − 2, kwintyle z poprzednich 365 dni)
    for lb in (7, 30):
        growth = {
            d: v / r.stable[d - timedelta(days=lb)] - 1
            for d, v in r.stable.items()
            if r.stable.get(d - timedelta(days=lb), 0) > 0
        }
        for wariant in ("tylko_long", "tylko_short", "oba"):
            for hd in (1, 7):

                def f11(i: int, growth: dict[date, float] = growth, wariant: str = wariant) -> Legs:
                    d0 = day_of(r.time(i)) - timedelta(days=2)
                    g = growth.get(d0)
                    hist = [
                        growth[x] for k in range(1, 366) if (x := d0 - timedelta(days=k)) in growth
                    ]
                    if g is None or len(hist) < 300:  # noqa: PLR2004
                        return []
                    hi, lo = np.quantile(hist, 0.8), np.quantile(hist, 0.2)
                    if g >= hi and wariant != "tylko_short":
                        return [(p, 1) for p in be]
                    if g <= lo and wariant != "tylko_long":
                        return [(p, -1) for p in be]
                    return []

                add("F11", {"L_dni": lb, "wariant": wariant, "H_dni": hd}, 24 * hd, False, f11)

    # F12 premia Coinbase (osobno BTC i ETH)
    for lh in (1, 24):
        zs: dict[int, np.ndarray] = {}
        for p in be:
            prem = r.cb[r.pairs[p]] / r.c[p] - 1
            a = pd.Series(prem).rolling(lh, min_periods=lh).mean().to_numpy()  # kończy się na j
            mu = pd.Series(a).rolling(SIGMA_H, min_periods=SIGMA_H).mean().to_numpy()
            sd = pd.Series(a).rolling(SIGMA_H, min_periods=SIGMA_H).std().to_numpy()
            with np.errstate(all="ignore"):
                zs[p] = lagged((a - mu) / sd)
        for z in (1.5, 2.5):
            for name, sign in (("podąża", 1), ("przeciw", -1)):
                for hh in (24, 72):

                    def f12(
                        i: int, zs: dict[int, np.ndarray] = zs, z: float = z, sign: int = sign
                    ) -> Legs:
                        legs: Legs = []
                        for p in be:
                            v = zs[p][i]
                            if np.isfinite(v) and v >= z:
                                legs.append((p, sign))
                            elif np.isfinite(v) and v <= -z:
                                legs.append((p, -sign))
                        return legs

                    add("F12", {"L_h": lh, "z": z, "kierunek": name, "H_h": hh}, hh, True, f12)

    # F13 napływ netto na giełdy (dzień D − 2, z-score wobec 90 dni przed nim)
    for z in (1.5, 2.5):
        for name, sign in (("przeciw_naplywowi", 1), ("odwrotnie", -1)):
            for hd in (1, 7):

                def f13(i: int, z: float = z, sign: int = sign) -> Legs:
                    d0 = day_of(r.time(i)) - timedelta(days=2)
                    legs: Legs = []
                    for p in be:
                        net = r.flow.get(r.pairs[p], {})
                        x = net.get(d0)
                        hist = [
                            net[d] for k in range(1, 91) if (d := d0 - timedelta(days=k)) in net
                        ]
                        if x is None or len(hist) < 80:  # noqa: PLR2004
                            continue
                        sd = float(np.std(hist, ddof=1))
                        if sd == 0:
                            continue
                        zz = (x - float(np.mean(hist))) / sd
                        if zz >= z:
                            legs.append((p, -sign))
                        elif zz <= -z:
                            legs.append((p, sign))
                    return legs

                add("F13", {"z": z, "kierunek": name, "H_dni": hd}, 24 * hd, False, f13)

    return out


# --- obserwacje -------------------------------------------------------------------------


@dataclass(frozen=True)
class Obs:
    t: int
    exit: int
    net: float
    legs: int


def obserwacje(r: Rynek, k: Konf, start: int, exit_max: int) -> list[Obs]:
    """Decyzje od `start` (pełne godziny; rodziny dzienne o 00:00 UTC) z wyjściem ≤ `exit_max`;
    po decyzji z transakcją następna dopiero od T + H (bez nakładania)."""
    first = max(0, -(-(max(start, k.start) - r.t0) // HOUR))
    step = 1 if k.hourly else 24
    if not k.hourly:
        first += (-(r.time(first) % DAY) // HOUR) % 24
    out: list[Obs] = []
    blocked = -1
    i = first
    while i + k.hold_h < r.n:
        t = r.time(i)
        ex = t + (k.hold_h + 1) * HOUR
        if ex > exit_max:
            break
        if t >= blocked:
            nets: list[float] = []
            for p, d in k.legs(i):
                x = r.c[p, i + k.hold_h] / r.o[p, i + 1] - 1
                if np.isfinite(x):
                    nets.append(d * x - COST)
            if nets:
                out.append(Obs(t, ex, float(np.mean(nets)), len(nets)))
                blocked = t + k.hold_h * HOUR
        i += step
    return out


# --- statystyka -------------------------------------------------------------------------


def tstat(x: np.ndarray) -> float:
    if len(x) < 2:  # noqa: PLR2004
        return -math.inf
    sd = float(np.std(x, ddof=1))
    return float(np.mean(x)) / (sd / math.sqrt(len(x))) if sd > 0 else -math.inf


def bootstrap_means(
    x: np.ndarray, rng: np.random.Generator, b: int = B, block: int = BLOCK
) -> np.ndarray:
    """Średnie z bootstrapu stacjonarnego (Politis i Romano 1994), średni blok `block`."""
    n = len(x)
    out = np.empty(b)
    ar = np.arange(n)
    for s in range(0, b, 500):
        m = min(500, b - s)
        starts = rng.integers(0, n, (m, n))
        jumps = rng.random((m, n)) < 1 / block
        jumps[:, 0] = True
        last = np.maximum.accumulate(np.where(jumps, ar, 0), axis=1)
        idx = (np.take_along_axis(starts, last, axis=1) + (ar - last)) % n
        out[s : s + m] = x[idx].mean(axis=1)
    return out


def holm(p: list[float]) -> list[float]:
    m = len(p)
    order = sorted(range(m), key=lambda j: p[j])
    adj = [0.0] * m
    run = 0.0
    for rank, j in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[j]))
        adj[j] = run
    return adj


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    ph = k / n
    den = 1 + z * z / n
    mid = (ph + z * z / (2 * n)) / den
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (mid - half, mid + half)


def summary(obs: list[Obs]) -> dict[str, Any]:
    x = np.array([o.net for o in obs])
    n = len(x)
    if n == 0:
        return {"n": 0}
    wins, losses = x[x > 0], x[x <= 0]
    lo, hi = wilson(len(wins), n)
    return {
        "n": n,
        "srednia": float(x.mean()),
        "t": tstat(x),
        "trafnosc": len(wins) / n,
        "trafnosc_wilson": [lo, hi],
        "srednia_wygrana": float(wins.mean()) if len(wins) else None,
        "srednia_strata": float(losses.mean()) if len(losses) else None,
    }


def test_stats(obs: list[Obs], rng: np.random.Generator) -> dict[str, Any]:
    out = summary(obs)
    x = np.array([o.net for o in obs])
    if len(x) < 2:  # noqa: PLR2004
        return {**out, "p": 1.0, "p5": None, "lata": {}}
    bm = bootstrap_means(x, rng)
    mean = float(x.mean())
    out["p"] = float((np.sum(bm - mean >= mean) + 1) / (len(bm) + 1))
    out["p5"] = float(np.quantile(bm, 0.05))
    lata: dict[str, Any] = {}
    for y in TEST_YEARS:
        xs = [o.net for o in obs if day_of(o.t).year == y]
        lata[str(y)] = {
            "n": len(xs),
            "srednia": float(np.mean(xs)) if xs else None,
            "trafnosc": float(np.mean(np.array(xs) > 0)) if xs else None,
        }
    out["lata"] = lata
    return out


def portfolio(winners: list[list[Obs]]) -> list[Obs]:
    """P: dzień zamknięcia transakcji (data świecy wyjścia) → średni wynik zamkniętych."""
    by_day: dict[date, list[float]] = {}
    for obs in winners:
        for o in obs:
            by_day.setdefault(day_of(o.exit - 1), []).append(o.net)
    return [
        Obs(
            int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000),
            int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000) + DAY,
            float(np.mean(v)),
            len(v),
        )
        for d, v in sorted(by_day.items())
    ]


def passes(s: dict[str, Any]) -> bool:
    lata = s.get("lata", {})
    return bool(
        s["n"] >= MIN_N
        and s.get("p_holm", 1.0) < ALPHA
        and (s.get("p5") or -1) > 0
        and all((lata.get(str(y), {}).get("srednia") or -1) > 0 for y in TEST_YEARS)
    )


def run(r: Rynek) -> dict[str, Any]:
    konf = konfiguracje(r)
    rejestr: list[dict[str, Any]] = []
    winners: dict[str, Konf] = {}
    best_t: dict[str, float] = {}
    for k in konf:
        s = summary(obserwacje(r, k, k.start, TEST_START - 1))
        rejestr.append({"rodzina": k.rodzina, "nr": k.nr, "params": k.params, **s})
        t = s.get("t", -math.inf) if s["n"] >= MIN_N else -math.inf
        if t > best_t.get(k.rodzina, -math.inf) and t > 0:
            best_t[k.rodzina] = t
            winners[k.rodzina] = k
    rng = np.random.default_rng(SEED)
    test: dict[str, dict[str, Any]] = {}
    test_obs: list[list[Obs]] = []
    for fam in sorted(winners, key=lambda f: int(f[1:])):
        k = winners[fam]
        obs = obserwacje(r, k, TEST_START, TEST_END)
        test_obs.append(obs)
        test[fam] = {"nr": k.nr, "params": k.params, "t_wybor": best_t[fam], **test_stats(obs, rng)}
    if test_obs:
        test["P"] = {
            "nr": 0,
            "params": {"rodziny": sorted(winners)},
            **test_stats(portfolio(test_obs), rng),
        }
    names = list(test)
    adj = holm([test[f]["p"] for f in names])
    for f, a in zip(names, adj, strict=True):
        test[f]["p_holm"] = a
        test[f]["przechodzi"] = passes(test[f])
    return {
        "konfiguracje": len(konf),
        "rodziny": sorted({k.rodzina for k in konf}, key=lambda f: int(f[1:])),
        "bez_kandydata": sorted({k.rodzina for k in konf} - set(winners), key=lambda f: int(f[1:])),
        "m": len(names),
        "test": test,
        "przeszli": [f for f in names if test[f]["przechodzi"]],
        "rejestr": rejestr,
    }


# --- dane -------------------------------------------------------------------------------


def load(dane: Path, deriv: Path) -> Rynek:
    files = sorted(dane.glob("bn_*USDT.json"))
    pairs = [f.name[3:-9] for f in files]
    raw = [json.loads(f.read_text()) for f in files]
    t0 = min(int(rows[0][0]) for rows in raw)
    t1 = max(int(rows[-1][0]) for rows in raw)
    n = (t1 - t0) // HOUR + 1
    arr = {k: np.full((len(pairs), n), np.nan) for k in ("o", "h", "lo", "c", "v", "tb")}
    for p, rows in enumerate(raw):
        a = np.array(rows, dtype=float)
        j = ((a[:, 0] - t0) // HOUR).astype(int)
        for col, key in enumerate(("o", "h", "lo", "c", "v", "tb"), start=1):
            arr[key][p, j] = a[:, col]
    funding = np.full((len(pairs), n), np.nan)
    premium = np.full((len(pairs), n), np.nan)
    for name, target, col in (
        ("funding.parquet", funding, "funding"),
        ("premium.parquet", premium, "close"),
    ):
        df = pl.read_parquet(deriv / name)
        for p, base in enumerate(pairs):
            sub = df.filter(pl.col("base") == base)
            ts = sub["ts"].to_numpy()
            keep = (ts >= t0) & (ts <= t1) & (ts % HOUR == 0)
            target[p, ((ts[keep] - t0) // HOUR).astype(int)] = sub[col].to_numpy()[keep]
    cb: dict[str, np.ndarray] = {}
    for base in BTC_ETH:
        a = np.array(json.loads((dane / f"cb_{base}-USD.json").read_text()), dtype=float)
        x = np.full(n, np.nan)
        j = ((a[:, 0] * 1000 - t0) // HOUR).astype(int)
        keep = (j >= 0) & (j < n)
        x[j[keep]] = a[keep, 4]
        cb[base] = x
    fng = {
        day_of(int(d["timestamp"]) * 1000): float(d["value"])
        for d in json.loads((dane / "fng.json").read_text())["data"]
    }
    stable = {
        day_of(int(d["date"]) * 1000): float(d["totalCirculatingUSD"]["peggedUSD"])
        for d in json.loads((dane / "stable.json").read_text())
        if d.get("totalCirculatingUSD", {}).get("peggedUSD")
    }
    flow: dict[str, dict[date, float]] = {}
    for base in BTC_ETH:
        net: dict[date, float] = {}
        for d in json.loads((dane / f"cm_{base.lower()}.json").read_text()):
            if d.get("FlowInExNtv") is not None and d.get("FlowOutExNtv") is not None:
                net[date.fromisoformat(d["time"][:10])] = float(d["FlowInExNtv"]) - float(
                    d["FlowOutExNtv"]
                )
        flow[base] = net
    return Rynek(
        t0,
        pairs,
        arr["o"],
        arr["h"],
        arr["lo"],
        arr["c"],
        arr["v"],
        arr["tb"],
        funding,
        premium,
        cb,
        fng,
        stable,
        flow,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dane", type=Path, required=True)
    ap.add_argument("--derywaty", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = run(load(a.dane, a.derywaty))
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(f"konfiguracje {res['konfiguracje']}, m {res['m']}, bez kandydata {res['bez_kandydata']}")
    for f, s in res["test"].items():
        lata = " ".join(
            f"{y}:{(v['srednia'] or 0) * 100:+.2f}%" for y, v in s.get("lata", {}).items()
        )
        print(
            f"{f:>3} {s['params']} n={s['n']} traf={s.get('trafnosc', 0):.3f} "
            f"śr={s.get('srednia', 0) * 100:+.3f}% p={s['p']:.4f} holm={s['p_holm']:.4f} "
            f"p5={(s.get('p5') or 0) * 100:+.3f}% {lata} {'PRZECHODZI' if s['przechodzi'] else ''}"
        )
    print("przeszli:", res["przeszli"])


if __name__ == "__main__":
    main()
