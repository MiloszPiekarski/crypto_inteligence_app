"""Poprawność badania S24 (ml/sygnaly/s24_deribit.py, preregistracja S24).

- wynik kontraktu odwrotnego liczony ręcznie: (F / S) · (P / R) − 1 − koszty, gdzie R to
  oficjalna cena rozliczenia Deribit, a P sprzedaż spotu w oknie;
- mechanika: B = N / F BTC i krótki kontrakt N USD dają N / R BTC w dniu wygaśnięcia
  (symulacja przepływów, niezależna od wzoru w kodzie);
- wejście tylko na świecy 00:00 z obrotem i z 14–120 dniami do wygaśnięcia;
- kontrakt bez ceny rozliczenia albo bez sprzedaży spotu nie daje wejść;
- warunek D1 i liczenie dni z sygnałem (D2).
"""

from __future__ import annotations

import math
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import polars as pl
import pytest

ROOT = Path(__file__).resolve().parents[4]


def _load() -> Any:
    path = ROOT / "ml" / "sygnaly" / "s24_deribit.py"
    spec = spec_from_file_location("s24_deribit", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["s24_deribit"] = mod
    spec.loader.exec_module(mod)
    return mod


m = _load()
H = m.H
DAY = m.DAY
T0 = 1_640_995_200_000  # 2022-01-01 00:00 UTC


def _market(  # noqa: PLR0913, PLR0917
    f: list[float],
    s: list[float],
    vol: list[float] | None = None,
    expiry_days: float = 30,
    delivery: float | None = 100.0,
    spot_exit: float | None = 101.0,
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """Świece dzienne o 00:00 (jedna na dzień), wygaśnięcie `expiry_days` po T0 o 08:00."""
    ts = [T0 + i * DAY for i in range(len(f))]
    expiry = T0 + int(expiry_days * DAY) + 8 * H
    fut = pl.DataFrame(
        {
            "base": "BTC",
            "contract": "BTC-X",
            "period": "month",
            "expiry_ms": expiry,
            "ts": ts,
            "close": f,
            "volume": vol if vol is not None else [1.0] * len(f),
        }
    )
    spot = pl.DataFrame({"base": "BTC", "ts": ts, "close": s})
    st = pl.DataFrame(
        {"base": ["BTC"], "expiry_ms": [expiry], "delivery": [delivery], "spot_exit": [spot_exit]},
        schema={
            "base": pl.Utf8,
            "expiry_ms": pl.Int64,
            "delivery": pl.Float64,
            "spot_exit": pl.Float64,
        },
    )
    return fut, spot, st


def test_wynik_kontraktu_odwrotnego_recznie() -> None:
    fut, spot, st = _market([102.0], [100.0], delivery=110.0, spot_exit=109.0)
    df = m.cases(fut, spot, st)
    assert df.height == 1
    r = df.row(0, named=True)
    # F/S = 1,02; P/R = 109/110; koszty 0,24%
    assert math.isclose(r["realized"], 1.02 * 109 / 110 - 1 - 0.0024, abs_tol=1e-12)
    assert math.isclose(r["locked"], 0.02 - 0.0024, abs_tol=1e-12)
    days = (30 * DAY + 8 * H) / DAY
    assert math.isclose(r["days"], days)
    assert math.isclose(r["annual"], (0.02 - 0.0024) * 365 / days)
    assert math.isclose(r["exit_gap"], 109 / 110 - 1)


def test_mechanika_odwrotna_symulacja_przeplywow() -> None:
    """B = N / F BTC + krótki kontrakt N USD → N / R BTC; sprzedaż po P daje N · P / R USD."""
    s0, f0, r, p = 40_000.0, 40_800.0, 52_000.0, 51_900.0
    n = 1_000_000.0  # USD wartości kontraktu
    b = n / f0  # BTC kupione na spot
    capital = b * s0
    pnl_btc = n * (1 / r - 1 / f0)  # krótka pozycja odwrotna: zysk w BTC, gdy cena spada
    btc_end = b + pnl_btc
    assert math.isclose(btc_end, n / r)
    usd_end = btc_end * p
    ret = usd_end / capital - 1
    fut, spot, st = _market([f0], [s0], delivery=r, spot_exit=p)
    got = m.cases(fut, spot, st).row(0, named=True)["realized"]
    assert math.isclose(got, ret - m.COST, abs_tol=1e-12)


def test_tylko_swieca_z_obrotem() -> None:
    fut, spot, st = _market([102.0, 102.0, 102.0], [100.0] * 3, vol=[0.0, 2.0, 0.0])
    df = m.cases(fut, spot, st)
    assert df["t"].to_list() == [T0 + DAY]


def test_tylko_swieca_o_polnocy() -> None:
    """Świece co godzinę: wejście tylko na świecy 00:00 UTC (jak S12a)."""
    ts = [T0 + i * H for i in range(48)]
    expiry = T0 + 30 * DAY + 8 * H
    fut = pl.DataFrame(
        {
            "base": "BTC",
            "contract": "BTC-X",
            "period": "month",
            "expiry_ms": expiry,
            "ts": ts,
            "close": [102.0] * 48,
            "volume": [1.0] * 48,
        }
    )
    spot = pl.DataFrame({"base": "BTC", "ts": ts, "close": [100.0] * 48})
    st = pl.DataFrame(
        {"base": ["BTC"], "expiry_ms": [expiry], "delivery": [100.0], "spot_exit": [100.0]}
    )
    assert m.cases(fut, spot, st)["t"].to_list() == [T0, T0 + DAY]


def test_okno_dni_14_do_120() -> None:
    n = 200
    fut, spot, st = _market([101.0] * n, [100.0] * n, expiry_days=150)
    df = m.cases(fut, spot, st)
    assert df["days"].min() >= m.MIN_DAYS
    assert df["days"].max() <= m.MAX_DAYS
    # dni 150 − i + 1/3: i od 30 (120,33 > 120 odpada, więc od 31) do 136 (14,33)
    assert df.height == 136 - 31 + 1


@pytest.mark.parametrize(("delivery", "spot_exit"), [(None, 101.0), (100.0, None)])
def test_bez_rozliczenia_brak_wejsc(delivery: float | None, spot_exit: float | None) -> None:
    fut, spot, st = _market([102.0], [100.0], delivery=delivery, spot_exit=spot_exit)
    assert m.cases(fut, spot, st).height == 0


def _sig(rows: list[tuple[str, int, float, float]]) -> pl.DataFrame:
    return pl.DataFrame(
        [
            ("BTC", c, "month", T0 + d * DAY, 30.0, 0.0, 0.0, r, 0.0, 0.0, a, 2022)
            for c, d, a, r in [(f"C{x[0]}", x[1], x[2], x[3]) for x in rows]
        ],
        schema=["base", "contract", "period", "t", "days", "basis", "locked", "realized",
                "exit_gap", "worst_short", "annual", "year"],
        orient="row",
    )  # fmt: skip


def test_d1_zalicza_i_nie_zalicza() -> None:
    good = _sig([(str(i), i, 0.08, 0.01) for i in range(m.MIN_CONTRACTS)])
    assert m.d1(good)["passes"] is True
    few = _sig([(str(i), i, 0.08, 0.01) for i in range(m.MIN_CONTRACTS - 1)])
    assert m.d1(few)["passes"] is False
    # 100 dobrych i jedno −0,2%: trafność 99,0% (spełniona), najgorsze wejście < −0,10%
    bad = _sig([(str(i), i, 0.08, 0.01) for i in range(100)] + [("x", 999, 0.08, -0.002)])
    assert m.d1(bad)["positive"] >= m.MIN_HIT
    assert m.d1(bad)["passes"] is False
    # wejścia poniżej progu nie liczą się do D1
    below = _sig(
        [(str(i), i, 0.08, 0.01) for i in range(m.MIN_CONTRACTS)] + [("y", 98, 0.04, -0.5)]
    )
    assert m.d1(below)["passes"] is True
    # przy kosztach informacyjnych (o 0,06 pkt proc. wyższych) wynik 0,0005 staje się ujemny
    thin = _sig([(str(i), i, 0.08, 0.0005) for i in range(m.MIN_CONTRACTS)])
    assert m.d1(thin)["passes"] is False


def test_d2_dni_z_sygnalem() -> None:
    lo = m.COMMON[0]
    t1, t2, t3 = lo, lo + DAY, lo + 2 * DAY
    der = pl.DataFrame({"base": ["BTC"] * 3, "t": [t1, t2, t3], "annual": [0.06, 0.02, 0.07]})
    bn = pl.DataFrame({"base": ["BTC"] * 3, "t": [t1, t2, t3], "annual": [0.01, 0.06, 0.08]})
    out = m.d2(der, bn)
    assert out["base_days"] == 3
    assert out["only_deribit_days"] == 1
    assert out["only_binance_days"] == 1
    assert math.isclose(out["any_signal_share"], 1.0)
    assert math.isclose(out["deribit_signal_share"], round(2 / 3, 4))
