"""Poprawność badania S22 (ml/sygnaly/s22_dvol.py, preregistracja S22).

- RV30, VRP i skok DVOL policzone ręcznie na danych, których wynik znamy z góry;
- warunek: ściśle powyżej 80. percentyla z dni D − 366 … D − 2, co najmniej 300 wartości;
- brak zaglądania w przyszłość: zmiana DVOL i świec od dnia D nie zmienia decyzji z dnia D;
- obserwacja: wejście po otwarciu 01:00, wyjście po zamknięciu świecy D + 7 00:00, koszt,
  bez nakładania;
- warunek zaliczenia z preregistracji (także lata z mniej niż 5 obserwacjami).
"""

from __future__ import annotations

import itertools
import math
import sys
from datetime import UTC, date, datetime, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[4]


def _load() -> Any:
    path = ROOT / "ml" / "sygnaly" / "s22_dvol.py"
    spec = spec_from_file_location("s22_dvol", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["s22_dvol"] = mod
    spec.loader.exec_module(mod)
    return mod


m = _load()
D0 = date(2023, 1, 1)
DAYS = 500


def _t0() -> int:
    return int(datetime(D0.year, D0.month, D0.day, tzinfo=UTC).timestamp() * 1000)


def _seria(seed: int = 5, dvol: dict[date, float] | None = None) -> Any:
    rng = np.random.default_rng(seed)
    n = DAYS * 24
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.006, n)))
    o = np.concatenate([[100.0], c[:-1]])
    if dvol is None:
        dvol = {D0 + timedelta(days=k): float(40 + 20 * rng.random()) for k in range(DAYS)}
    return m.Seria(_t0(), o, c, dvol)


def test_rv30_recznie() -> None:
    # zwroty naprzemiennie +r i −r: średnia kwadratów r², RV = sqrt(8760) · r
    r = 0.01
    n = 40 * 24
    lr = np.where(np.arange(n) % 2 == 0, r, -r)
    c = 100 * np.exp(np.cumsum(lr))
    s = m.Seria(_t0(), c.copy(), c, {})
    d = D0 + timedelta(days=35)
    assert math.isclose(m.rv30(s, d), math.sqrt(8760) * r, rel_tol=1e-9)
    # okno kończy się na świecy d 23:00: zmiana świec od d + 1 nie zmienia RV30(d)
    c2 = c.copy()
    c2[(36 * 24) :] *= 3.0
    assert m.rv30(m.Seria(_t0(), c2, c2, {}), d) == m.rv30(s, d)
    # świeca d 23:00 wchodzi do okna
    c3 = c.copy()
    c3[36 * 24 - 1] *= 1.5
    assert m.rv30(m.Seria(_t0(), c3, c3, {}), d) != m.rv30(s, d)
    # za mało świec na początku historii i ponad 120 braków: brak wartości
    assert math.isnan(m.rv30(s, D0 + timedelta(days=10)))
    c4 = c.copy()
    c4[(6 * 24) : (6 * 24 + 125)] = np.nan
    assert math.isnan(m.rv30(m.Seria(_t0(), c4, c4, {}), d))


def test_cechy_recznie() -> None:
    d = D0 + timedelta(days=60)
    s = _seria(dvol={d: 50.0, d - timedelta(days=7): 40.0})
    assert math.isclose(m.cecha(s, d, "skok"), 50 / 40 - 1)
    assert math.isclose(m.cecha(s, d, "vrp"), 0.5 - m.rv30(s, d))
    assert math.isnan(m.cecha(s, d - timedelta(days=1), "skok"))  # brak DVOL tego dnia


def test_warunek_prog_i_okno() -> None:
    dec = D0 + timedelta(days=400)
    dvol = {D0 + timedelta(days=k): 50.0 for k in range(DAYS)}
    # historia skoków: 365 wartości z D − 366 … D − 2; ustawiamy DVOL tak, żeby skok był 0
    s = _seria(dvol=dict(dvol))
    assert not m.warunek(s, dec, "skok")  # 0 nie jest > 80. percentyla zer
    # skok w D − 1 dodatni, historia zerowa: warunek spełniony
    dv = dict(dvol)
    dv[dec - timedelta(days=1)] = 60.0
    assert m.warunek(_seria(dvol=dv), dec, "skok")
    # ta sama wartość w D (dzień decyzji) nie liczy się: decyzja widzi tylko D − 1
    dv2 = dict(dvol)
    dv2[dec] = 60.0
    assert not m.warunek(_seria(dvol=dv2), dec, "skok")
    # równość z percentylem nie wystarcza (ściśle powyżej)
    hist = np.array([0.0] * 300 + [0.2] * 65)
    assert float(np.quantile(hist, 0.8)) == 0.0
    # mniej niż 300 wartości w oknie: brak decyzji
    krotka = {k: v for k, v in dv.items() if k >= dec - timedelta(days=200)}
    assert not m.warunek(_seria(dvol=krotka), dec, "skok")


def test_warunek_czyta_dokladnie_dni_z_preregistracji(monkeypatch: pytest.MonkeyPatch) -> None:
    dec = D0 + timedelta(days=400)
    dni: list[date] = []

    def cecha(_s: Any, d: date, _jaka: str) -> float:
        dni.append(d)
        return 1.0

    monkeypatch.setattr(m, "cecha", cecha)
    m.warunek(_seria(), dec, "vrp")
    assert dni[0] == dec - timedelta(days=1)  # wartość z D − 1
    assert sorted(dni[1:]) == [
        dec - timedelta(days=k) for k in range(366, 1, -1)
    ]  # D − 366 … D − 2


def test_brak_zagladania_w_przyszlosc() -> None:
    s = _seria(seed=7)
    for jaka in ("vrp", "skok"):
        przed = [m.warunek(s, D0 + timedelta(days=k), jaka) for k in range(380, 480)]
        for k in range(380, 480, 9):
            dec = D0 + timedelta(days=k)
            dv = {d: (v * 3 if d >= dec else v) for d, v in s.dvol.items()}
            i = s.idx(m.day_ms(dec))
            c = s.c.copy()
            c[i:] *= 0.5
            o = s.o.copy()
            o[i + 1 :] *= 0.5
            assert m.warunek(m.Seria(s.t0, o, c, dv), dec, jaka) == przed[k - 380]


def test_obserwacja_recznie_i_bez_nakladania() -> None:
    s = _seria(seed=9)
    obs = m.obserwacje(s, "skok", exit_max=s.t0 + DAYS * 24 * m.HOUR)
    assert obs, "dane syntetyczne powinny dać transakcje"
    for a, b in itertools.pairwise(obs):
        assert b.t >= a.t + m.HOLD_H * m.HOUR  # bez nakładania
    for o in obs:
        i = s.idx(o.t)
        assert o.t % m.DAY == 0  # decyzja o 00:00 UTC
        expected = s.c[i + 168] / s.o[i + 1] - 1 - 0.003
        assert math.isclose(o.net, expected, rel_tol=1e-12)
        assert o.exit == o.t + 169 * m.HOUR
        assert m.warunek(s, m.S19.day_of(o.t), "skok")


def _stat(n: int, hit: float, mean: float, lata: dict[str, tuple[int, float]]) -> dict[str, Any]:
    return {
        "n": n,
        "p_holm": 0.01,
        "p5": 0.001,
        "trafnosc": hit,
        "srednia": mean,
        "lata": {y: {"n": k, "srednia": v} for y, (k, v) in lata.items()},
    }


def test_warunek_zaliczenia() -> None:
    ok = _stat(40, 0.62, 0.01, {"2023": (20, 0.01), "2024": (20, 0.01)})
    assert m.przechodzi(ok)
    assert not m.przechodzi({**ok, "n": 29})
    assert not m.przechodzi({**ok, "trafnosc": 0.599})
    assert not m.przechodzi({**ok, "p_holm": 0.05})
    assert not m.przechodzi({**ok, "p5": 0.0})
    zly_rok = _stat(40, 0.62, 0.01, {"2023": (20, 0.01), "2024": (20, -0.001)})
    assert not m.przechodzi(zly_rok)
    # rok z mniej niż 5 obserwacjami nie wchodzi do warunku
    maly = _stat(40, 0.62, 0.01, {"2022": (4, -0.05), "2023": (18, 0.01), "2024": (18, 0.02)})
    assert m.przechodzi(maly)


def test_run_holm_i_struktura() -> None:
    serie = {"BTC": _seria(seed=11), "ETH": _seria(seed=12)}
    res = m.run(serie)
    assert res["m"] == 4
    assert list(res["wyniki"]) == ["V1", "V2", "V3", "V4"]
    p = [res["wyniki"][k]["p"] for k in ("V1", "V2", "V3", "V4")]
    assert [res["wyniki"][k]["p_holm"] for k in ("V1", "V2", "V3", "V4")] == m.S19.holm(p)
