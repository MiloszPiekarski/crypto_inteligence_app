"""Dziennik prognoz na żywo i strażnik pewności (krok S14, decyzja S32).

Wartości referencyjne liczone niezależnie: rozliczenie = definicja trafienia z eksperymentu
(`ml/sygnaly/pasma_conformal.py`, `cases`), strażnik = liczba pudeł i trafień wyliczona
z przyrostów SPRT ręcznie, zapis = dokładnie prognozy z `confident` (te same co API).
"""

from __future__ import annotations

import importlib.util
import math
import random
import sys
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.signals._impl.forecast_ledger import (
    DAY_MS,
    GUARD_LIMIT,
    ForecastJob,
    ForecastRecord,
    InMemoryForecastStore,
    StoredForecast,
    guard,
    kind_of,
    live_stats,
    llr,
    observe,
    on_grid,
    records,
)
from goatcash.signals._impl.paths import HOUR_MS, LiveStat, confident, simulate
from goatcash.signals._impl.settle import Bar
from goatcash.signals._impl.store import InMemorySignalStore

MADE = 1_760_011_200_000  # 2025-10-09 12:00 UTC (siatka 6 h)


def _walk(n: int, start_ms: int, seed: int, price: float = 100.0) -> list[Bar]:
    rng = random.Random(seed)
    out: list[Bar] = []
    c = price
    for i in range(n):
        o = c
        c = o * math.exp(rng.gauss(0, 0.006))
        hi = max(o, c) * math.exp(abs(rng.gauss(0, 0.002)))
        lo = min(o, c) * math.exp(-abs(rng.gauss(0, 0.002)))
        out.append(Bar(start_ms + i * HOUR_MS, o, hi, lo, c))
    return out


def _rec(key: str, low: float | None, high: float | None, hours: int = 24) -> ForecastRecord:
    return ForecastRecord("BTC", "USDT", hours, key, 0.9, MADE, 100.0, low, high, "zwykle",
                          macro=False, shown=True)  # fmt: skip


def _experiment() -> Any:
    folder = Path(__file__).resolve().parents[4] / "ml" / "sygnaly"
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location(
            "pasma_conformal", folder / "pasma_conformal.py"
        )
        assert spec is not None
        assert spec.loader is not None
        mod: Any = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(folder))
    return mod


@pytest.mark.parametrize("hours", [24, 168])
def test_observe_equals_experiment_definition(hours: int) -> None:
    """Wartość rozliczenia (zamknięcie po H, dołek i szczyt w horyzoncie) = to, co eksperyment
    zapisuje jako z, z_min, z_max (cena decyzji · e^(z · σ · √H)), dla każdego przypadku."""
    mod = _experiment()
    bars = _walk(24 * 90, MADE - 75 * DAY_MS, seed=3)
    df = pl.DataFrame(
        {
            "base": ["BTC"] * len(bars),
            "ts": [b.ts_ms for b in bars],
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
        }
    )
    cases = mod.cases(df, hours)
    assert cases.height > 20
    by_ts = {b.ts_ms: b for b in bars}
    for row in cases.iter_rows(named=True):
        t = int(row["t"])
        p0 = by_ts[t - HOUR_MS].close
        scale = float(row["sigma"]) * math.sqrt(hours)
        now = t + (hours + 1) * HOUR_MS
        for key, col in (("dwustronne_0.9", "z"), ("nie_dotknie_ponizej_0.9", "zmin"),
                         ("nie_dotknie_powyzej_0.9", "zmax")):  # fmt: skip
            low, high = (1.0, None) if key != "nie_dotknie_powyzej_0.9" else (None, 1e9)
            rec = ForecastRecord("BTC", "USDT", hours, key, 0.9, t, p0, low, high, "zwykle",
                                 macro=False, shown=True)  # fmt: skip
            status, x = observe(rec, bars, now)
            assert status == "hit"
            assert x is not None
            assert x == pytest.approx(p0 * math.exp(float(row[col]) * scale), rel=1e-9)


def test_observe_hit_miss_open_void() -> None:
    bars = _walk(24 + 5, MADE, seed=1)
    end = bars[23].close
    lows = min(b.low for b in bars[:24])
    highs = max(b.high for b in bars[:24])
    due = MADE + 24 * HOUR_MS
    assert observe(_rec("dwustronne_0.9", end * 0.99, end * 1.01), bars, due) == ("hit", end)
    assert observe(_rec("nie_ponizej_0.9", end * 1.001, None), bars, due) == ("miss", end)
    assert observe(_rec("nie_powyzej_0.9", None, end), bars, due) == ("hit", end)  # granica: tak
    assert observe(_rec("nie_dotknie_ponizej_0.9", lows, None), bars, due) == ("hit", lows)
    assert observe(_rec("nie_dotknie_powyzej_0.9", None, highs * 0.999), bars, due)[0] == "miss"
    # brak świecy w horyzoncie: najpierw czekamy, dobę po terminie bez wyniku
    gap = bars[:10] + bars[11:]
    assert observe(_rec("dwustronne_0.9", 1.0, 1e9), gap, due) == ("open", None)
    assert observe(_rec("dwustronne_0.9", 1.0, 1e9), gap, due + DAY_MS) == ("void", None)
    with pytest.raises(ValueError, match="nieznany klucz"):
        kind_of("w_gore_0.9")


def test_guard_counts_from_sprt_increments() -> None:
    """Dla 90%: pudło +ln(0,15/0,10) ≈ 0,405, trafienie ln(0,85/0,90) ≈ −0,057; granica
    ln(0,95/0,05) ≈ 2,944. Wyłączenie po 8 pudłach z rzędu (7 · 0,405 = 2,84), powrót po
    52 trafieniach z rzędu (51 · 0,0572 = 2,92)."""
    assert llr(0.9, hit=False) == pytest.approx(math.log(0.15 / 0.10))
    assert llr(0.9, hit=True) == pytest.approx(math.log(0.85 / 0.90))
    assert pytest.approx(math.log(19)) == GUARD_LIMIT
    assert not guard(0.9, [False] * 7)
    assert guard(0.9, [False] * 8)
    assert guard(0.9, [False] * 8 + [True] * 51)
    assert not guard(0.9, [False] * 8 + [True] * 52)
    assert not guard(0.9, [True] * 10_000)
    # trafienie między pudłami cofa sumę (CUSUM), ale nie do zera
    assert guard(0.9, [False] * 7 + [True] + [False])


def test_guard_rates_by_simulation() -> None:
    """Prognoza trzymająca obiecane 90% rzadko jest wyłączana; trzymająca 80% prawie zawsze."""
    rng = np.random.default_rng(7)
    held = sum(guard(0.9, (rng.random(400) < 0.9).tolist()) for _ in range(300))
    broken = sum(guard(0.9, (rng.random(400) < 0.8).tolist()) for _ in range(300))
    assert held / 300 < 0.1
    assert broken / 300 > 0.95


def test_on_grid_and_live_stats() -> None:
    day = 20_000 * DAY_MS  # dzień 20000 od 1970-01-01 (20000 = 7 · 2857 + 1)
    assert on_grid(24, day)
    assert not on_grid(24, day + 6 * HOUR_MS)
    assert on_grid(168, 7 * 2857 * DAY_MS)
    assert not on_grid(168, (7 * 2857 + 1) * DAY_MS)
    assert on_grid(720, 30 * 600 * DAY_MS)
    now = day + 100 * DAY_MS
    rows: list[StoredForecast] = []
    for i in range(200):
        made = day - 200 * DAY_MS + i * DAY_MS  # o północy: wszystkie z siatki 24 h
        r = ForecastRecord("BTC", "USDT", 24, "nie_ponizej_0.9", 0.9, made, 1.0, 0.5, None,
                           "zwykle", macro=False, shown=True)  # fmt: skip
        rows.append(StoredForecast(r, i + 1, "miss" if i % 3 == 0 else "hit", 1.0))
    rows.append(StoredForecast(rows[0].record, 999, "void", None))
    st = live_stats(rows, now)[(24, "nie_ponizej_0.9")]
    recent = [s for s in rows[:200] if s.record.made_ms >= now - 90 * DAY_MS]
    assert st.cases == len(recent)
    assert st.hits == sum(1 for s in recent if s.status == "hit")
    assert st.days == len(recent)
    assert st.off == guard(0.9, [s.status == "hit" for s in rows[:200]])
    assert st.off  # co trzecie pudło: 67% zamiast 90%


def _store(made: int, assets: tuple[str, ...] = ("BTC", "ETH")) -> InMemorySignalStore:
    candles = {
        (a, "USDT"): _walk(2100 + 24 * 40, made - 2100 * HOUR_MS, seed=i, price=100.0 * (i + 1))
        for i, a in enumerate(assets)
    }
    return InMemorySignalStore(candles)


def _expected(bars: list[Bar], made: int) -> list[ForecastRecord]:
    """Prognozy, które API pokazuje w godzinie decyzji (bez strażnika): te same świece
    (ostatnie 2000 przed `made`) i ta sama funkcja."""
    past = [b for b in bars if b.ts_ms + HOUR_MS <= made][-2000:]
    out: list[ForecastRecord] = []
    for h in (24, 168):
        f = simulate([b.close for b in past], h, seed=past[-1].ts_ms // HOUR_MS,
                     ts_ms=[b.ts_ms for b in past], highs=[b.high for b in past],
                     lows=[b.low for b in past])  # fmt: skip
        out += records("BTC", "USDT", confident(f, made), h, made, f.price, {})
    return out


def test_job_records_exactly_what_the_api_shows_and_settles() -> None:
    sig = _store(MADE)
    ledger = InMemoryForecastStore()
    job = ForecastJob(ledger, sig, ["BTC", "ETH", "SOL"], quote="USDT")
    run = job.run(MADE + 5 * 60_000)
    assert run.skipped == ["SOL"]  # bez świec
    mine = [s.record for s in ledger.rows if s.record.asset == "BTC"]
    assert mine == _expected(sig.candles[("BTC", "USDT")], MADE)
    assert run.recorded == len(ledger.rows) > 0
    assert {r.horizon_h for r in mine} <= {24, 168, 720}
    # ponowienie w tej samej godzinie niczego nie dopisuje; godzina poza siatką nie zapisuje
    assert job.run(MADE + 20 * 60_000).recorded == 0
    assert job.run(MADE + HOUR_MS + 5 * 60_000).recorded == 0
    # po 24 h rozliczone prognozy dobowe, tygodniowe i 30-dniowe dalej otwarte
    later = MADE + 25 * HOUR_MS
    r2 = job.run(later)
    day = [s for s in ledger.rows if s.record.horizon_h == 24]
    assert r2.settled == len(day)
    assert all(s.status in ("hit", "miss") for s in day)
    assert all(s.status == "open" for s in ledger.rows if s.record.horizon_h != 24)
    keys = {(s.record.horizon_h, s.record.key) for s in day}
    assert set(ledger.guard) == keys


def test_hidden_forecast_is_still_recorded_with_shown_false() -> None:
    """Prognoza ukryta przez strażnika dalej trafia do dziennika (shown = False), żeby mogła
    wrócić, gdy znów trzyma pewność; strona jej nie pokazuje (`live_off`)."""
    sig = _store(MADE, ("BTC",))
    bars = sig.candles[("BTC", "USDT")]
    exp = _expected(bars, MADE)
    target = exp[0]
    assert target.horizon_h == 24
    off = {(target.horizon_h, target.key): LiveStat(100, 50, 60, MADE - DAY_MS, off=True)}
    past = [b for b in bars if b.ts_ms + HOUR_MS <= MADE][-2000:]
    f = simulate([b.close for b in past], 24,
                 seed=past[-1].ts_ms // HOUR_MS, ts_ms=[b.ts_ms for b in past],
                 highs=[b.high for b in past], lows=[b.low for b in past])  # fmt: skip
    rs = records("BTC", "USDT", confident(f, MADE), f.hours, MADE, f.price, off)
    hidden = [r for r in rs if not r.shown]
    assert [(r.horizon_h, r.key) for r in hidden] == [(target.horizon_h, target.key)]
    shown_view = confident(f, MADE, off)
    assert shown_view.live_omitted == 1
    assert shown_view.omitted == confident(f, MADE).omitted + 1


def test_insert_only_in_the_decision_hour() -> None:
    ledger = InMemoryForecastStore()
    r = _rec("dwustronne_0.9", 90.0, 110.0)
    with pytest.raises(ValueError, match="poza godziną"):
        ledger.insert_forecasts([r], now_ms=MADE + HOUR_MS)
    assert ledger.insert_forecasts([r, r], now_ms=MADE + 60_000) == 1
    ledger.settle_forecast(1, "hit", 100.0)
    with pytest.raises(ValueError, match="rozliczony"):
        ledger.settle_forecast(1, "miss", 100.0)
