"""Poprawność badania S23 (ml/sygnaly/s23_zakres.py, preregistracja S23).

- wypełnienie zlecenia z limitem tylko przy cenie ściśle poza granicą, cena wejścia
  z luką na otwarciu, cel dopiero od świecy po wejściu, wyjście czasowe: liczone ręcznie;
- granice: kwantyl z_min / z_max tylko z przypadków tego samego koszyka, o wyniku znanym
  w chwili decyzji, z 730 dni, co najmniej 500 (liczone ręcznie);
- brak zaglądania w przyszłość: zmiana świec od chwili decyzji nie zmienia granic,
  zmiana świec po oknie nie zmienia wyniku dnia;
- obserwacja = dzień (średnia par z wypełnieniem minus koszt) i warunek zaliczenia.
"""

from __future__ import annotations

import math
import sys
from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

ROOT = Path(__file__).resolve().parents[4]


def _load() -> Any:
    path = ROOT / "ml" / "sygnaly" / "s23_zakres.py"
    spec = spec_from_file_location("s23_zakres", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["s23_zakres"] = mod
    spec.loader.exec_module(mod)
    return mod


m = _load()
H = m.HOUR
DAY = m.DAY


def _a(*x: float) -> np.ndarray:
    return np.array(x, dtype=float)


def test_long_recznie_cel_dopiero_po_swiecy_wejscia() -> None:
    o = _a(100, 96, 97, 99.5, 99)
    h = _a(101, 101, 100, 100.5, 102)  # świeca 1 sięga celu, ale to świeca wejścia
    lo = _a(97, 94.9, 96, 99, 98)
    c = _a(96, 97, 99.5, 99, 101)
    w = m.transakcja(o, h, lo, c, 100.0, 95.0, "long")
    assert w is not None
    assert w.wyjscie == "cel"
    # świeca 2: szczyt równo 100, nie ściśle wyżej; świeca 3: 100,5 > 100
    assert w.zwrot == pytest.approx(100 / 95 - 1)


def test_powrot_w_swiecy_wejscia_nie_liczy_sie() -> None:
    # świeca wejścia sięga celu (kolejność w świecy nieznana), później już nie
    w = m.transakcja(
        _a(100, 96, 97), _a(100, 101, 99), _a(97, 94, 96), _a(96, 97, 97.5), 100.0, 95.0, "long"
    )
    assert w == m.Wynik(97.5 / 95 - 1, "czas")
    ws = m.transakcja(
        _a(100, 104, 103),
        _a(103, 106, 104),
        _a(99.5, 99, 101),
        _a(104, 103, 102),
        100.0,
        105.0,
        "short",
    )
    assert ws == m.Wynik(105 / 102 - 1, "czas")


def test_long_bez_powrotu_wyjscie_na_zamknieciu_okna() -> None:
    o = _a(100, 96, 94)
    h = _a(100, 97, 95)
    lo = _a(96, 94, 93)
    c = _a(96, 94, 93.5)
    w = m.transakcja(o, h, lo, c, 100.0, 95.0, "long")
    assert w is not None
    assert w.wyjscie == "czas"
    assert w.zwrot == pytest.approx(93.5 / 95 - 1)


def test_samo_dotkniecie_granicy_nie_wypelnia() -> None:
    o = _a(100, 96)
    h = _a(100, 97)
    lo = _a(96, 95)  # dołek równo na granicy
    c = _a(96, 96)
    assert m.transakcja(o, h, lo, c, 100.0, 95.0, "long") is None
    assert m.transakcja(o, _a(100, 105), _a(96, 99), c, 100.0, 105.0, "short") is None


def test_luka_na_otwarciu_wejscie_po_otwarciu() -> None:
    o = _a(100, 93)  # otwarcie już pod granicą
    h = _a(100, 94)
    lo = _a(96, 92)
    c = _a(96, 93.5)
    w = m.transakcja(o, h, lo, c, 100.0, 95.0, "long")
    assert w is not None
    assert w.zwrot == pytest.approx(93.5 / 93 - 1)
    ws = m.transakcja(
        _a(100, 107), _a(104, 108), _a(99, 106), _a(103, 106.5), 100.0, 105.0, "short"
    )
    assert ws is not None
    assert ws.zwrot == pytest.approx(107 / 106.5 - 1)


def test_short_recznie() -> None:
    o = _a(100, 104, 103, 100.5)
    h = _a(103, 105.2, 104, 101)
    lo = _a(99.5, 103, 99, 100.2)  # świeca 1: wejście; świeca 2: dołek 99 < 100
    c = _a(103, 103.5, 100.5, 100.4)
    w = m.transakcja(o, h, lo, c, 100.0, 105.0, "short")
    assert w is not None
    assert w.wyjscie == "cel"
    assert w.zwrot == pytest.approx(105 / 100 - 1)


def _cs(rows: list[tuple[str, int, int, int, float, float, float]]) -> dict[str, np.ndarray]:
    df = pl.DataFrame(
        rows, schema=["base", "t", "known", "bucket", "zmin", "zmax", "sigma"], orient="row"
    )
    return m.kolumny(df)


def test_granice_recznie_tylko_ten_koszyk_i_wynik_znany() -> None:
    t_dec = 1_000 * DAY
    rows: list[tuple[str, int, int, int, float, float, float]] = []
    rng = np.random.default_rng(3)
    zmin2 = -rng.random(600) * 3
    zmax2 = rng.random(600) * 3
    for k in range(600):  # koszyk 2, wynik znany przed decyzją
        t = t_dec - (k + 2) * DAY
        rows.append(("A", t, t + DAY, 2, float(zmin2[k]), float(zmax2[k]), 0.01))
    for k in range(600):  # inny koszyk: skrajne wartości, nie mogą wejść
        t = t_dec - (k + 2) * DAY
        rows.append(("B", t, t + DAY, 1, -50.0, 50.0, 0.01))
    rows.append(("C", t_dec - 6 * H, t_dec + 18 * H, 2, -80.0, 80.0, 0.01))  # wynik nieznany
    rows.append(("D", t_dec - 731 * DAY, t_dec - 730 * DAY, 2, -90.0, 90.0, 0.01))  # za stary
    rows.append(("A", t_dec, t_dec + DAY, 2, 0.0, 0.0, 0.02))  # decyzja
    rows.append(("B", t_dec, t_dec + DAY, 1, 0.0, 0.0, 0.03))  # decyzja w koszyku 1
    g = m.granice(_cs(rows), t_dec)
    w = [k for k in range(600) if (t_dec - (k + 2) * DAY) >= t_dec - 730 * DAY]
    skala = 0.02 * math.sqrt(24)
    for a in (0.9, 0.95):
        q_lo = float(np.quantile(zmin2[w], 1 - a))
        q_hi = float(np.quantile(zmax2[w], a))
        assert g["A"][0][a] == pytest.approx(math.exp(q_lo * skala))
        assert g["A"][1][a] == pytest.approx(math.exp(q_hi * skala))
    # koszyk 1: własne przypadki (wszystkie −50), nie te z koszyka 2
    assert g["B"][0][0.9] == pytest.approx(math.exp(-50.0 * 0.03 * math.sqrt(24)))


def test_granice_za_malo_przypadkow_brak_decyzji() -> None:
    t_dec = 1_000 * DAY
    rows = [
        ("A", t_dec - (k + 2) * DAY, t_dec - (k + 1) * DAY, 2, -1.0, 1.0, 0.01) for k in range(499)
    ]
    rows.append(("A", t_dec, t_dec + DAY, 2, 0.0, 0.0, 0.01))
    assert m.granice(_cs(rows), t_dec) == {}


def _swiece(seed: int, dni: int, start: datetime) -> pl.DataFrame:
    t0 = int(start.timestamp() * 1000)
    ramki: list[pl.DataFrame] = []
    for k, base in enumerate(("AAA", "BBB", "CCC")):
        rng = np.random.default_rng(seed + k)
        n = dni * 24
        c = 100 * np.exp(np.cumsum(rng.standard_t(4, n) * 0.008))
        o = np.concatenate([[100.0], c[:-1]])
        sz = np.abs(rng.normal(0, 0.004, n))
        ramki.append(
            pl.DataFrame(
                {
                    "base": base,
                    "ts": t0 + np.arange(n, dtype=np.int64) * H,
                    "open": o,
                    "high": np.maximum(o, c) * (1 + sz),
                    "low": np.minimum(o, c) * (1 - sz),
                    "close": c,
                }
            )
        )
    return pl.concat(ramki).sort("base", "ts")


@pytest.fixture(scope="module")
def rynek() -> tuple[pl.DataFrame, list[Any]]:
    sw = _swiece(11, 760, datetime(2019, 3, 1, tzinfo=UTC))
    start = m.START
    m.START = int(datetime(2020, 11, 1, tzinfo=UTC).timestamp() * 1000)
    try:
        ds = m.decyzje(sw, m.PC.cases(sw, m.OKNO_H))
    finally:
        m.START = start
    return sw, ds


def test_decyzja_cena_i_okno_ze_wlasciwych_swiec(rynek: tuple[pl.DataFrame, list[Any]]) -> None:
    sw, ds = rynek
    assert len(ds) > 100
    d = ds[len(ds) // 2]
    g = sw.filter(pl.col("base") == d.base)
    ts = g["ts"].to_numpy()
    i = int(np.flatnonzero(ts == d.t - H)[0])
    assert d.c0 == g["close"][i]  # zamknięcie świecy otwartej o t − 1 h
    assert np.array_equal(d.o, g["open"].to_numpy()[i + 1 : i + 25])  # świece t … t + 23 h
    assert d.t % DAY == 0
    assert all(d.dolna[a] < d.c0 < d.gorna[a] for a in (0.9, 0.95))
    assert d.dolna[0.95] < d.dolna[0.9]


def test_brak_zagladania_w_przyszlosc(rynek: tuple[pl.DataFrame, list[Any]]) -> None:
    sw, ds = rynek
    d = ds[len(ds) // 2]
    # świece od chwili decyzji w górę zmienione (×1,5 i szum): granice dnia D bez zmian
    zm = sw.with_columns(
        [
            pl.when(pl.col("ts") >= d.t).then(pl.col(k) * 1.5).otherwise(pl.col(k)).alias(k)
            for k in ("open", "high", "low", "close")
        ]
    )
    start = m.START
    m.START = d.t
    try:
        ds2 = [x for x in m.decyzje(zm, m.PC.cases(zm, m.OKNO_H)) if x.t == d.t]
        # świece po oknie dnia D zmienione: wynik dnia D bez zmian
        po = sw.with_columns(
            [
                pl.when(pl.col("ts") >= d.t + DAY)
                .then(pl.col(k) * 0.3)
                .otherwise(pl.col(k))
                .alias(k)
                for k in ("open", "high", "low", "close")
            ]
        )
        ds3 = [x for x in m.decyzje(po, m.PC.cases(po, m.OKNO_H)) if x.t == d.t]
    finally:
        m.START = start
    przed = {x.base: x for x in ds if x.t == d.t}
    assert {x.base for x in ds2} == set(przed)
    for x in ds2:
        assert x.c0 == przed[x.base].c0
        assert x.dolna == przed[x.base].dolna
        assert x.gorna == przed[x.base].gorna
    for x in ds3:
        p = przed[x.base]
        for hip in m.HIPOTEZY:
            gr = (x.dolna if hip.strona == "long" else x.gorna)[hip.poziom]
            gp = (p.dolna if hip.strona == "long" else p.gorna)[hip.poziom]
            assert m.transakcja(x.o, x.h, x.lo, x.c, x.c0, gr, hip.strona) == m.transakcja(
                p.o, p.h, p.lo, p.c, p.c0, gp, hip.strona
            )


def _dec(base: str, t: int, lo1: float) -> Any:
    o = _a(100, 99)
    return m.Decyzja(
        base, t, 100.0, {0.9: 95.0, 0.95: 90.0}, {0.9: 105.0, 0.95: 110.0},
        o, _a(100, 99.5), _a(98, lo1), _a(99, 97.0),
    )  # fmt: skip


def test_obserwacja_dzien_srednia_par_z_wypelnieniem() -> None:
    t = 2_000 * DAY
    ds = [_dec("A", t, 94.0), _dec("B", t, 96.0), _dec("C", t, 89.0), _dec("A", t + DAY, 96.0)]
    r1 = m.obserwacje(ds, m.HIPOTEZY[0])  # granica 95: A i C wypełnione, B nie; dzień 2 brak
    assert len(r1) == 1
    assert r1[0].legs == 2
    assert r1[0].net == pytest.approx(97 / 95 - 1 - 0.002)
    r2 = m.obserwacje(ds, m.HIPOTEZY[1])  # granica 90: tylko C
    assert r2[0].legs == 1
    assert r2[0].net == pytest.approx(97 / 90 - 1 - 0.002)


def test_warunek_zaliczenia() -> None:
    ok = {
        "n": 30, "p_holm": 0.01, "p5": 0.001, "trafnosc": 0.6,
        "lata": {"2024": {"n": 5, "srednia": 0.001}, "2025": {"n": 4, "srednia": -0.5}},
    }  # fmt: skip
    assert m.przechodzi(ok)
    for k, v in (("n", 29), ("p_holm", 0.05), ("p5", 0.0), ("trafnosc", 0.599)):
        assert not m.przechodzi({**ok, k: v})
    assert not m.przechodzi({**ok, "lata": {"2024": {"n": 5, "srednia": -0.001}}})
