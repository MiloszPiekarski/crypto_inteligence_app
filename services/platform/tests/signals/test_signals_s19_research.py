"""Poprawność fabryki kandydatów S19 (ml/sygnaly/s19_fabryka.py, preregistracja S19).

- rodzina ma dokładnie 13 rodzin i 226 konfiguracji z preregistracji;
- brak zaglądania w przyszłość: nogi decyzji z danych obciętych w chwili decyzji są takie
  same jak z pełnych (dane dzienne obcięte według reguł D − 1 i D − 2);
- wynik obserwacji i koszt policzone ręcznie, bez nakładania, z embargiem okna wyboru;
- Holm, Wilson i bootstrap stacjonarny na przypadkach znanych z góry.
"""

from __future__ import annotations

import itertools
import math
import sys
from dataclasses import replace
from datetime import date, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[4]


def _load():
    path = ROOT / "ml" / "sygnaly" / "s19_fabryka.py"
    spec = spec_from_file_location("s19_fabryka", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["s19_fabryka"] = mod
    spec.loader.exec_module(mod)
    return mod


f = _load()
PAIRS = ["AAA", "BBB", "BTC", "CCC", "DDD", "ETH", "EEE", "FFF", "GGG", "HHH"]
DAYS = 160
T0 = f.ms(2023, 1, 1)


def _rynek(seed: int = 3) -> Any:
    rng = np.random.default_rng(seed)
    n = DAYS * 24
    p = len(PAIRS)
    lr = rng.normal(0, 0.01, (p, n))
    lr[:, n // 2 : n // 2 + 30] += rng.normal(0, 0.05, (p, 30))  # skoki dla F3, F4, F12
    c = 100 * np.exp(np.cumsum(lr, axis=1))
    o = np.concatenate([c[:, :1], c[:, :-1]], axis=1)
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.01, (p, n)))
    lo = np.minimum(o, c) * (1 - rng.uniform(0, 0.01, (p, n)))
    v = rng.uniform(100, 1000, (p, n))
    v[:, n // 2 : n // 2 + 30] *= 5
    tb = v * rng.uniform(0.3, 0.7, (p, n))
    funding = np.full((p, n), np.nan)
    funding[:, ::8] = rng.normal(0.0001, 0.0002, (p, n // 8 + (n % 8 > 0)))[
        :, : funding[:, ::8].shape[1]
    ]
    premium = rng.normal(0, 0.001, (p, n))
    c[3, 100:130] = np.nan  # dziura w danych jednej pary
    cb = {b: c[PAIRS.index(b)] * (1 + rng.normal(0, 0.002, n)) for b in ("BTC", "ETH")}
    d0 = date(2022, 1, 1)
    days = [d0 + timedelta(days=k) for k in range(DAYS + 400)]
    fng = {d: float(rng.integers(5, 96)) for d in days}
    stable = {d: 1e11 * math.exp(0.001 * k + rng.normal(0, 0.01)) for k, d in enumerate(days)}
    flow = {b: {d: float(rng.normal(0, 1000)) for d in days} for b in ("BTC", "ETH")}
    return f.Rynek(T0, PAIRS, o, h, lo, c, v, tb, funding, premium, cb, fng, stable, flow)


R = _rynek()


def test_family_matches_preregistration() -> None:
    konf = f.konfiguracje(R)
    counts: dict[str, int] = {}
    for k in konf:
        counts[k.rodzina] = counts.get(k.rodzina, 0) + 1
    assert len(konf) == 226
    assert counts == {
        "F1": 30,
        "F2": 16,
        "F3": 24,
        "F4": 16,
        "F5": 18,
        "F6": 18,
        "F7": 18,
        "F8": 12,
        "F9": 14,
        "F10": 24,
        "F11": 12,
        "F12": 16,
        "F13": 8,
    }


def _cut(r: Any, i: int) -> Any:
    """Dane, które istnieją w chwili decyzji i: świece < i, dzienne według reguł D − 1, D − 2."""
    nan = np.nan

    def cut(a: np.ndarray) -> np.ndarray:
        b = a.copy()
        b[..., i:] = nan
        return b

    d = f.day_of(r.time(i))
    return replace(
        r,
        o=cut(r.o),
        h=cut(r.h),
        lo=cut(r.lo),
        c=cut(r.c),
        v=cut(r.v),
        tb=cut(r.tb),
        funding=cut(r.funding),
        premium=cut(r.premium),
        cb={k: cut(v) for k, v in r.cb.items()},
        fng={k: v for k, v in r.fng.items() if k <= d - timedelta(days=1)},
        stable={k: v for k, v in r.stable.items() if k <= d - timedelta(days=2)},
        flow={
            b: {k: v for k, v in x.items() if k <= d - timedelta(days=2)} for b, x in r.flow.items()
        },
    )


@pytest.mark.parametrize("i", [24 * 40, 24 * 80 + 7, 24 * 80 + 24, 24 * 81 + 5, 24 * 150])
def test_no_look_ahead(i: int) -> None:
    full = f.konfiguracje(R)
    cut = f.konfiguracje(_cut(R, i))
    assert len(full) == len(cut)
    nonempty = 0
    for a, b in zip(full, cut, strict=True):
        la, lb = a.legs(i), b.legs(i)
        assert la == lb, (a.rodzina, a.nr, a.params)
        nonempty += bool(la)
    assert nonempty > 50  # test coś sprawdza, a nie same puste decyzje


def test_net_cost_and_no_overlap_by_hand() -> None:
    k = next(
        k
        for k in f.konfiguracje(R)
        if k.rodzina == "F9" and k.params == {"dzien": 0, "kierunek": "long"}
    )
    obs = f.obserwacje(R, k, T0, T0 + DAYS * f.DAY)
    assert obs
    for o in obs:
        i = (o.t - R.t0) // f.HOUR
        assert f.day_of(o.t).weekday() == 0
        assert o.t % f.DAY == 0
        exp = np.mean(
            [R.c[p, i + 24] / R.o[p, i + 1] - 1 - f.COST for p in (R.idx("BTC"), R.idx("ETH"))]
        )
        assert o.net == pytest.approx(exp)
        assert o.exit == o.t + 25 * f.HOUR
    for a, b in itertools.pairwise(obs):
        assert b.t >= a.t + k.hold_h * f.HOUR


def test_hourly_family_does_not_overlap_and_respects_exit_limit() -> None:
    limit = T0 + 120 * f.DAY
    for k in f.konfiguracje(R):
        if not k.hourly:
            continue
        obs = f.obserwacje(R, k, T0, limit)
        assert all(o.exit <= limit for o in obs)
        assert all(b.t >= a.t + k.hold_h * f.HOUR for a, b in itertools.pairwise(obs))


def test_ranking_short_leg_and_missing_pair() -> None:
    k = next(
        k
        for k in f.konfiguracje(R)
        if k.rodzina == "F1" and k.params == {"L_dni": 1, "H_dni": 1, "kierunek": "podąża"}
    )
    i = 24 * 5  # świece 100–129 pary CCC są dziurą, więc w 6. dniu jej brak
    legs = k.legs(i)
    score = f.ret_past(R.c, 24)[:, i]
    ok = [p for p in range(len(PAIRS)) if np.isfinite(score[p])]
    top = sorted(ok, key=lambda p: score[p])[-4:]
    low = sorted(ok, key=lambda p: score[p])[:4]
    assert sorted(p for p, d in legs if d == 1) == sorted(top)
    assert sorted(p for p, d in legs if d == -1) == sorted(low)
    assert PAIRS.index("CCC") not in [p for p, _ in legs]


def test_holm_and_wilson_by_hand() -> None:
    assert f.holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])
    assert f.holm([0.5]) == [0.5]
    lo, hi = f.wilson(60, 100)
    assert lo == pytest.approx(0.5020, abs=1e-4)
    assert hi == pytest.approx(0.6906, abs=1e-4)


def test_bootstrap_known_cases() -> None:
    rng = np.random.default_rng(1)
    bm = f.bootstrap_means(np.full(50, 0.01), rng, b=200)
    assert np.allclose(bm, 0.01)
    x = np.random.default_rng(2).normal(0, 1, 400)
    s = f.test_stats(
        [
            f.Obs(f.TEST_START + k * f.DAY, f.TEST_START + k * f.DAY + 25 * f.HOUR, float(v), 1)
            for k, v in enumerate(x - x.mean())
        ],
        np.random.default_rng(3),
    )
    assert 0.3 < s["p"] < 0.7
    pos = np.random.default_rng(4).normal(0.3, 1, 400)
    s2 = f.test_stats(
        [
            f.Obs(f.TEST_START + k * f.DAY, f.TEST_START + k * f.DAY + 25 * f.HOUR, float(v), 1)
            for k, v in enumerate(pos)
        ],
        np.random.default_rng(5),
    )
    assert s2["p"] < 0.001
    assert s2["p5"] > 0


def test_passes_requires_every_condition() -> None:
    lata: dict[str, dict[str, float]] = {y: {"srednia": 0.01} for y in ("2024", "2025", "2026")}
    base: dict[str, Any] = {"n": 100, "p_holm": 0.01, "p5": 0.001, "lata": lata}
    assert f.passes(base)
    assert not f.passes({**base, "n": 29})
    assert not f.passes({**base, "p_holm": 0.05})
    assert not f.passes({**base, "p5": -0.0001})
    assert not f.passes({**base, "lata": {**lata, "2025": {"srednia": -0.001}}})


def test_portfolio_groups_by_exit_day() -> None:
    a = [
        f.Obs(0, f.TEST_START + 5 * f.HOUR, 0.02, 1),
        f.Obs(0, f.TEST_START + 23 * f.HOUR, -0.01, 1),
    ]
    b = [f.Obs(0, f.TEST_START + f.DAY, 0.04, 1)]  # wyjście o 00:00 = świeca poprzedniego dnia
    p = f.portfolio([a, b])
    assert len(p) == 1
    assert p[0].net == pytest.approx((0.02 - 0.01 + 0.04) / 3)


def test_selection_windows_have_embargo() -> None:
    k = next(k for k in f.konfiguracje(R) if k.rodzina == "F1")
    r2 = replace(R, t0=f.TEST_START - 60 * f.DAY)
    k2 = next(x for x in f.konfiguracje(r2) if x.rodzina == "F1" and x.nr == k.nr)
    sel = f.obserwacje(r2, k2, f.TEST_START - 60 * f.DAY, f.TEST_START - 1)
    assert sel
    assert all(o.exit < f.TEST_START for o in sel)
    test = f.obserwacje(r2, k2, f.TEST_START, f.TEST_END)
    assert all(o.t >= f.TEST_START for o in test)
