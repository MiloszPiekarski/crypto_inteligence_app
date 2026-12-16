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
from statistics import NormalDist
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
    aggregate,
    day_llr,
    guard,
    kind_of,
    level_of,
    live_stats,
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
    """Dzień = jedna obserwacja z odsetkiem trafionych par (B1). Dla 90%: dzień bez trafień
    +ln(0,15/0,10) ≈ 0,405, dzień w pełni trafiony ln(0,85/0,90) ≈ −0,057; granica
    ln(0,95/0,05) ≈ 2,944. Wyłączenie po 8 całych dniach pudeł (7 · 0,405 = 2,84), powrót
    dopiero po dowodzie 2 · 2,944: 104 dniach w pełni trafionych (103 · 0,0572 = 5,89)."""
    assert day_llr(0.9, 20, 0) == pytest.approx(math.log(0.15 / 0.10))
    assert day_llr(0.9, 20, 20) == pytest.approx(math.log(0.85 / 0.90))
    assert day_llr(0.9, 20, 10) == pytest.approx(
        0.5 * math.log(0.85 / 0.9) + 0.5 * math.log(0.15 / 0.1)
    )
    assert day_llr(0.9, 0, 0) == 0.0
    assert pytest.approx(math.log(19)) == GUARD_LIMIT
    miss, hit = (20, 0), (20, 20)
    assert not guard(0.9, [miss] * 7)
    assert guard(0.9, [miss] * 8)
    assert guard(0.9, [miss] * 8 + [hit] * 103)
    assert not guard(0.9, [miss] * 8 + [hit] * 104)
    assert not guard(0.9, [hit] * 10_000)
    # 20 pudeł jednego dnia to jedna obserwacja, nie 20 (B1)
    assert not guard(0.9, [(20, 0)] * 7 + [(20, 20)])


def _correlated_days(
    rng: np.random.Generator, p: float, rho: float, n: int
) -> list[tuple[int, int]]:
    """Dni z 20 parami o wspólnym czynniku rynku: trafienie pary, gdy
    sqrt(rho)·Z + sqrt(1 − rho)·e < próg (marginalnie p), jak symulacja recenzji S14 (B1)."""
    thr = NormalDist().inv_cdf(p)
    z = rng.standard_normal((n, 1))
    e = rng.standard_normal((n, 20))
    hit = (math.sqrt(rho) * z + math.sqrt(1 - rho) * e) < thr
    return [(20, int(h)) for h in hit.sum(axis=1)]


@pytest.mark.parametrize("rho", [0.0, 0.5, 0.7])
def test_guard_with_correlated_pairs(rho: float) -> None:
    """Recenzja S14, B1: przy parach skorelowanych jak rynek strażnik po dniach rzadko
    wyłącza prognozę trzymającą obiecane 90% i prawie zawsze wyłącza tę, która trzyma 80%
    (2 lata dziennych decyzji, 200 powtórzeń)."""
    rng = np.random.default_rng(11)
    held = sum(guard(0.9, _correlated_days(rng, 0.9, rho, 730)) for _ in range(200))
    broken = sum(guard(0.9, _correlated_days(rng, 0.8, rho, 730)) for _ in range(200))
    assert held / 200 < 0.05
    assert broken / 200 > 0.9


def _settled(key: str, h: int, made: int, status: str, asset: str = "BTC") -> StoredForecast:
    r = ForecastRecord(asset, "USDT", h, key, level_of(key), made, 1.0, 0.5, None, "zwykle",
                       macro=False, shown=True)  # fmt: skip
    return StoredForecast(r, 0, status, None if status == "void" else 1.0)


def test_on_grid_aggregate_and_live_stats() -> None:
    day = 20_000 * DAY_MS  # dzień 20000 od 1970-01-01 (20000 = 7 · 2857 + 1)
    assert on_grid(24, day)
    assert not on_grid(24, day + 6 * HOUR_MS)
    assert on_grid(168, 7 * 2857 * DAY_MS)
    assert not on_grid(168, (7 * 2857 + 1) * DAY_MS)
    assert on_grid(720, 30 * 600 * DAY_MS)
    now = day + 100 * DAY_MS
    key = "nie_ponizej_0.9"
    rows: list[StoredForecast] = []
    for i in range(200):
        made = day - 100 * DAY_MS + i * DAY_MS
        for a in ("BTC", "ETH"):
            st = "miss" if i % 3 == 0 else "hit"
            rows.append(_settled(key, 24, made, st, a))
        rows.append(_settled(key, 24, made + 6 * HOUR_MS, "hit"))  # poza siatką
    rows.append(_settled(key, 24, day + 50 * DAY_MS, "void"))  # void = pudło (W3)
    rows.append(_settled(key, 24, day + 51 * DAY_MS, "open"))
    since = now - 90 * DAY_MS
    inp = aggregate(rows, since)
    win = [r for r in rows if r.status != "open" and r.record.made_ms >= since]
    w = inp.window[(24, key)]
    assert w.cases == len(win)
    assert w.hits == sum(1 for r in win if r.status == "hit")
    assert w.days == len({r.record.made_ms // DAY_MS for r in win})
    grid = inp.grid[(24, key)]
    assert all(d % DAY_MS == 0 for d, _, _ in grid)
    # dzień 150 ma też zapis `void` (pudło): 3 przypadki, 0 trafień
    assert [(n, h) for _, n, h in grid] == [
        (3, 0) if i == 150 else (2, 0 if i % 3 == 0 else 2) for i in range(200)
    ]
    st = live_stats(inp)[(24, key)]
    assert (st.cases, st.hits, st.days) == (w.cases, w.hits, w.days)
    assert st.off == guard(0.9, [(n, h) for _, n, h in grid])
    assert st.off  # co trzeci dzień bez trafień: 67% zamiast 90%


def test_in_memory_guard_zeroes_keys_missing_from_result() -> None:
    """B2: klucz, którego nie ma w nowym wyniku, traci stare liczby (jak w bazie)."""
    ledger = InMemoryForecastStore()
    k = (24, "dwustronne_0.9")
    ledger.save_guard({k: LiveStat(10, 9, 5, MADE, off=True)}, now_ms=MADE)
    ledger.save_guard({}, now_ms=MADE + HOUR_MS)
    assert ledger.guard == {k: LiveStat(0, 0, 0, 0, off=False)}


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


def test_job_retries_pairs_without_decision_candle_in_the_same_hour() -> None:
    """W3: para bez świecy decyzji o :05 jest ponawiana co 5 min do :50 tej godziny; potem
    już nie (zapis po godzinie decyzji odrzuca baza)."""
    sig = _store(MADE, ("BTC",))
    late = _walk(2100 + 24 * 40, MADE - 2100 * HOUR_MS, seed=9, price=50.0)
    sig.candles[("ETH", "USDT")] = [b for b in late if b.ts_ms < MADE - HOUR_MS]  # bez 11:00
    ledger = InMemoryForecastStore()
    job = ForecastJob(ledger, sig, ["BTC", "ETH"], quote="USDT")
    assert job.run(MADE + 5 * 60_000).skipped == ["ETH"]
    assert not job.retry_due(MADE + 7 * 60_000)  # za wcześnie
    assert job.retry_due(MADE + 10 * 60_000)
    sig.candles[("ETH", "USDT")] = late  # świeca dociągnięta
    r = job.run(MADE + 10 * 60_000)
    assert r.skipped == []
    assert r.recorded > 0
    assert {s.record.asset for s in ledger.rows} == {"BTC", "ETH"}
    assert not job.retry_due(MADE + 20 * 60_000)  # nic do ponowienia
    # brak świecy do końca okna: bez ponowień po :50
    sig2 = _store(MADE, ("BTC",))
    job2 = ForecastJob(InMemoryForecastStore(), sig2, ["BTC", "XRP"], quote="USDT")
    job2.run(MADE + 5 * 60_000)
    assert job2.retry_due(MADE + 45 * 60_000)
    assert not job2.retry_due(MADE + 51 * 60_000)
