"""Prognoza wahań na żywo (S27b, decyzja S47; `signals/_impl/volatility.py`).

- plik typu z wyniku testu: 10 współczynników, próg, 13 par z zaliczeniem;
- ta sama funkcja zakresu i ten sam projekt cech co w badaniu (`ml/sygnaly/s27b_wahania.py`);
- decyzja tylko w oknie 00:00–00:15 UTC, raz na parę i dzień, bez kompletu 22 dni brak decyzji,
  model nieaktualny wyłącza decyzję;
- rozliczenie po końcu dnia, brak świec po 2 dniach = pudło;
- strażnik: wyłączenie przy trafności bliżej 75%, potwierdzenie dopiero po 100 dniach.
"""

from __future__ import annotations

import math
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.signals._impl.h2 import Klines
from goatcash.signals.api import (
    Decision,
    InMemoryVolatilityStore,
    LedgerRow,
    VolatilityJob,
    day_ranges,
    decide,
    fit_coef,
    fitted_day,
    live_state,
    load_volatility,
    refit_day,
)

ROOT = Path(__file__).resolve().parents[4]
DAY = 86_400_000
H = 3_600_000
CFG = load_volatility()


def _research() -> Any:
    path = ROOT / "ml" / "sygnaly" / "s27b_wahania.py"
    spec = spec_from_file_location("s27b_wahania_live", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["s27b_wahania_live"] = mod
    spec.loader.exec_module(mod)
    return mod


def _klines(
    days: range, vol: dict[int, float], skip: frozenset[tuple[int, int]] = frozenset()
) -> Klines:
    rows: list[list[float]] = []
    for d in days:
        for h in range(24):
            if (d, h) in skip:
                continue
            hi = 100.0 * math.exp(vol[d]) if h == 12 else 100.1
            rows.append([d * DAY + h * H, 100.0, hi, 100.0, 100.0, 1.0, 0.5])
    return Klines.of(rows)


def _vol(days: range, seed: int = 7) -> dict[int, float]:
    rng = np.random.default_rng(seed)
    return {d: float(math.exp(rng.normal(-3.4, 0.45))) for d in days}


class FakeData:
    def __init__(
        self, vol: dict[int, float], skip: frozenset[tuple[int, int]] = frozenset()
    ) -> None:
        self.vol, self.skip = vol, skip
        self.calls: list[tuple[str, int, int]] = []

    def klines(self, source: str, base: str, quote: str, since_ms: int, until_ms: int) -> Klines:
        assert (source, quote) == ("binance", "USDT")
        self.calls.append((base, since_ms, until_ms))
        days = range(since_ms // DAY, until_ms // DAY)
        return _klines(range(days.start, days.stop), {d: self.vol.get(d, 0.03) for d in days},
                       self.skip)  # fmt: skip


class NoHistory(FakeData):
    """Świece tylko z ostatnich 60 dni: dopasowanie modelu (od 2020 r.) się nie uda."""

    def klines(self, source: str, base: str, quote: str, since_ms: int, until_ms: int) -> Klines:
        if until_ms - since_ms > 60 * DAY:
            raise RuntimeError("brak historii")
        return super().klines(source, base, quote, since_ms, until_ms)


def test_config_from_preregistered_test() -> None:
    assert len(CFG.coef) == 10
    assert CFG.m == 0.2
    shown = {p for p, d in CFG.pairs.items() if any(t.shown for t in d.values())}
    assert len(shown) == 13
    assert {"BTC", "ETH", "SOL"} <= shown
    assert all(a["passes"] for a in CFG.aggregate.values())
    assert 0.78 <= CFG.test_accuracy() < 0.85


def test_same_range_and_design_as_research() -> None:
    m = _research()
    days = range(20_700, 20_760)
    vol = _vol(days)
    k = _klines(days, vol, skip=frozenset({(20_730, 3)}))
    live = day_ranges(k)
    candles = pl.DataFrame(
        {"pair": "BTC", "ts": k.ts.tolist(), "high": k.high.tolist(), "low": k.low.tolist()}
    )
    res = {int(d): r for d, r in m.daily_ranges(candles).select("day", "r").iter_rows()}
    assert live.keys() == res.keys()
    for d, r in res.items():
        assert (live[d] is None) == (r is None)
        if r is not None:
            assert live[d] == pytest.approx(r, rel=1e-12)
    # projekt cech i prognoza: ten sam wynik co `_design @ coef` badania
    feats = m.features(m.daily_ranges(candles))
    # recenzja S27b, D3: wszystkie dni tygodnia jutra (nie tylko poniedziałek z zerami)
    checked: set[int] = set()
    for t in range(20_752, 20_759):
        row = feats.filter(pl.col("day") == t)
        xhat_research = float((m._design(row) @ np.array(CFG.coef))[0])  # pyright: ignore[reportPrivateUsage]
        d = decide(CFG, live, t)
        assert d is not None
        assert d.xhat == pytest.approx(xhat_research, rel=1e-12)
        assert d.target_day == t + 1
        checked.add(int(row["dow_next"][0]))
    assert checked == set(range(7))
    assert decide(CFG, live, 20_740) is None  # dziura w dniu 20730 w oknie 22 dni


def test_decision_side_from_threshold() -> None:
    days = range(20_700, 20_730)
    base = dict.fromkeys(days, 0.03)
    calm = decide(CFG, base | {20_729: 0.12}, 20_729)  # szok dziś → jutro spokojniej
    assert calm is not None
    assert calm.side == -1
    assert calm.delta <= -CFG.m
    storm = decide(CFG, base | {20_729: 0.004}, 20_729)  # bardzo spokojnie → burzliwiej
    assert storm is not None
    assert storm.side == 1


def test_job_window_idempotent_stale_and_missing() -> None:
    day = CFG.fitted_until_day + 2
    vol = _vol(range(day - 40, day + 5)) | {day - 1: 0.12}
    store = InMemoryVolatilityStore()
    job = VolatilityJob(CFG, store, FakeData(vol), ["BTC", "ETH"])
    assert job.run(day * DAY - 60_000).reason == "poza oknem decyzji"  # 23:59 dnia t
    r = job.run(day * DAY + 5 * 60_000)
    assert r.recorded + r.abstained == 2
    assert store.decided(day) == {"BTC", "ETH"}
    again = job.run(day * DAY + 6 * 60_000)
    assert again.recorded + again.abstained == 0
    assert not job.retry_due(day * DAY + 6 * 60_000)
    assert job.run(day * DAY + 16 * 60_000).reason == "poza oknem decyzji"
    # S27f: model nieaktualny tylko, gdy dopasowanie co 30 dni się nie udało (brak historii)
    stale_day = CFG.fitted_until_day + CFG.max_model_age_days + 1
    stale = VolatilityJob(CFG, InMemoryVolatilityStore(), NoHistory(vol), ["BTC"])
    assert stale.run(stale_day * DAY + 60_000).reason == "model nieaktualny"
    holes = FakeData(vol, skip=frozenset({(day - 5, 0)}))
    miss = VolatilityJob(CFG, InMemoryVolatilityStore(), holes, ["BTC"])
    out = miss.run(day * DAY + 60_000)
    assert out.missing == ["BTC"]
    assert miss.retry_due(day * DAY + 2 * 60_000)
    assert not miss.retry_due(day * DAY + 2 * 60_000 + 30_000)  # najwyżej raz na minutę
    assert miss.retry_due(day * DAY + 3 * 60_000 + 1)


def test_store_rejects_late_decision() -> None:
    s = InMemoryVolatilityStore()
    d = Decision(20_800, 0.03, -3.5, -0.3, -1)
    with pytest.raises(ValueError, match="00:00–00:15"):
        s.insert("s27b-20806", "BTC", d, 20_800 * DAY + 15 * 60_000)


def test_settlement_hit_miss_and_void() -> None:
    day = CFG.fitted_until_day + 2
    vol = _vol(range(day - 40, day + 5)) | {day - 1: 0.12, day: 0.02}
    store = InMemoryVolatilityStore()
    job = VolatilityJob(CFG, store, FakeData(vol), ["BTC"])
    job.run(day * DAY + 60_000)
    row = store.rows(day)[0]
    assert row.side == -1  # po szoku: spokojniej
    assert job.run(day * DAY + 2 * H).settled == 0  # dzień jeszcze trwa
    assert job.run((day + 1) * DAY + 20 * 60_000).settled == 1
    assert store.rows(day)[0].status == "hit"
    # brak kompletu świec dnia prognozy: czekamy dobę, potem pudło
    store2 = InMemoryVolatilityStore()
    holes = FakeData(vol, skip=frozenset({(day, 7)}))
    job2 = VolatilityJob(CFG, store2, holes, ["BTC"])
    job2.run(day * DAY + 60_000)
    assert job2.run((day + 1) * DAY + 20 * 60_000).settled == 0
    assert job2.run((day + 2) * DAY + 20 * 60_000).settled == 1
    assert store2.rows(day)[0].status == "miss"
    assert store2.rows(day)[0].r_next is None


def test_missing_decision_is_filled_late_as_miss() -> None:
    """Recenzja S27b, W1: para bez decyzji do 00:15 (świece spóźnione) dostaje po końcu dnia
    decyzję policzoną z tych samych świec; twierdzenie = pudło, abstencja bez wpływu. Dni sprzed
    pierwszego wpisu w dzienniku się nie liczą."""
    day = CFG.live_from_day + 5
    vol = _vol(range(day - 40, day + 5)) | {day - 1: 0.12}
    store = InMemoryVolatilityStore()
    late_data = FakeData(vol, skip=frozenset({(day - 1, 23)}))  # ostatnia świeca spóźniona
    job = VolatilityJob(CFG, store, late_data, ["BTC", "ETH"])
    # bez wpisów w dzienniku: nic do uzupełnienia (prognoza jeszcze nie działała)
    assert job.run((day + 1) * DAY + 3 * H).settled == 0
    assert store.data == []
    # ETH decyduje w oknie, BTC nie (brak świecy)
    job_eth = VolatilityJob(CFG, store, FakeData(vol), ["ETH"])
    job_eth.run(day * DAY + 60_000)
    job.data = FakeData(vol)  # świeca doszła
    out = job.run((day + 1) * DAY + 3 * H)
    btc = [r for r in store.rows(day) if r.asset == "BTC"]
    assert len(btc) == 1
    assert btc[0].late
    assert btc[0].status == ("miss" if btc[0].side is not None else "abstain")
    assert out.settled >= (1 if btc[0].side is not None else 0)
    with pytest.raises(ValueError, match="po końcu dnia"):
        store.insert_late("v", "SOL", Decision(day + 1, 0.03, -3.5, -0.3, -1), (day + 1) * DAY)


def _rows(days: int, acc: float, per_day: int = 10) -> list[LedgerRow]:
    out: list[LedgerRow] = []
    rng = np.random.default_rng(1)
    for d in range(days):
        for i in range(per_day):
            ok = bool(rng.random() < acc)
            out.append(LedgerRow(len(out), f"P{i}", 30_000 + d, 0, 0.05, -3.0, -1,
                                 "hit" if ok else "miss", 0.04 if ok else 0.06))  # fmt: skip
    return out


def test_live_guard() -> None:
    st = live_state(CFG, [])
    assert (st.status, st.days) == ("testowy", 0)
    # bardzo dobry wynik przekracza granicę H0 wcześnie, ale „potwierdzony” dopiero po 100 dniach
    assert live_state(CFG, _rows(60, 0.95)).status == "testowy"
    assert live_state(CFG, _rows(110, 0.95)).status == "potwierdzony"
    # wynik jak w teście (ok. 82%): obserwacja = dzień, więc potwierdzenie trwa dłużej
    assert live_state(CFG, _rows(120, 0.82)).status == "testowy"
    assert live_state(CFG, _rows(300, 0.82)).status == "potwierdzony"
    # recenzja S27b, B1: dobry początek (bez 100 dni), potem 230 dni po 66% — wyłączony, nie
    # „potwierdzony” z mocą wsteczną (łącznie ok. 72%, więc decyduje test sekwencyjny)
    zmiana = _rows(70, 0.92) + [
        LedgerRow(r.decision_id + 10_000, r.asset, r.target_day + 70, 0, 0.05, -3.0, -1, r.status)
        for r in _rows(230, 0.66)
    ]
    assert live_state(CFG, zmiana).status == "wyłączony"
    bad = live_state(CFG, _rows(60, 0.70))
    assert bad.status == "wyłączony"
    assert bad.reason is not None
    # abstencje i otwarte decyzje nie liczą się do wyniku
    extra = [*_rows(5, 0.8), LedgerRow(999, "X", 30_100, 0, 0.05, -3.0, None, "abstain")]
    assert live_state(CFG, extra).days == 5


# --- S27f: dopasowanie co 30 dni w workerze (preregistracja S27b) ---------------------------


def _ranges(pairs: int, days: range, seed: int) -> dict[str, dict[int, float | None]]:
    rng = np.random.default_rng(seed)
    out: dict[str, dict[int, float | None]] = {}
    for k in range(pairs):
        x = -3.4
        rg: dict[int, float | None] = {}
        for d in days:
            x = -3.4 + 0.6 * (x + 3.4) + rng.normal(0, 0.4)  # AR(1): model ma co dopasować
            rg[d] = None if rng.random() < 0.01 else math.exp(x)
        out[f"P{k}"] = rg
    return out


def test_fit_coef_equals_research_fit() -> None:
    """Ta sama metoda co `fit(features(daily_ranges(...)))` w skrypcie badania (polars)."""
    research = _research()
    days = range(18_400, 20_700)  # 20 par × 2 300 dni: ponad `MIN_FIT_ROWS`
    ranges = _ranges(20, days, seed=3)
    daily = pl.DataFrame(
        {
            "pair": [p for p, rg in ranges.items() for _ in rg],
            "day": [d for rg in ranges.values() for d in rg],
            "r": [r for rg in ranges.values() for r in rg.values()],
        },
        schema={"pair": pl.String, "day": pl.Int64, "r": pl.Float64},
    ).with_columns(pl.col("r").log().alias("x"))
    want = research.fit(research.features(daily), 20_680)
    got = fit_coef(ranges, 20_680)
    assert np.allclose(got, want, rtol=1e-9, atol=1e-12)
    with pytest.raises(ValueError, match="za mało"):
        fit_coef({"P0": dict.fromkeys(range(20000, 20030), 0.03)}, 20_030)


def test_refit_schedule_every_30_days() -> None:
    f = CFG.fitted_until_day
    assert refit_day(CFG, f + 1) == f
    assert refit_day(CFG, f + 29) == f
    assert refit_day(CFG, f + 30) == f + 30
    assert refit_day(CFG, f + 75) == f + 60


def test_job_refits_and_records_version() -> None:
    """Po 30 dniach decyzja z modelu dopasowanego na świecach z bazy, wersja `s27b-<dzień>`;
    współczynniki = `fit_coef` na tych samych dniach (cele przed dniem dopasowania)."""
    day = CFG.fitted_until_day + 31
    r = CFG.fitted_until_day + 30
    vol = _vol(range(18_200, day + 2), seed=11)
    store = InMemoryVolatilityStore()
    data = FakeData(vol)
    job = VolatilityJob(CFG, store, data, ["BTC"])
    out = job.run(day * DAY + 5 * 60_000)
    assert out.reason == ""
    m = job.model(day)
    assert m.version == f"s27b-{r}"
    assert m.fitted_until_day == r
    want = fit_coef(
        {
            p: day_ranges(data.klines("binance", p, "USDT", 18_262 * DAY, r * DAY))
            for p in CFG.pairs
        },
        r,
    )
    assert m.coef == want
    assert m.coef != CFG.coef
    assert store.data[0].version == f"s27b-{r}"
    assert fitted_day(CFG, store.data) == r
    assert job.model(day) is m  # pamięć procesu: bez ponownego dopasowania


def test_api_model_age_from_ledger_version() -> None:
    from goatcash.http_api.volatility import forecast  # noqa: PLC0415

    f = CFG.fitted_until_day
    late = f + CFG.max_model_age_days + 20
    row = LedgerRow(1, "BTC", late, late * DAY + 60_000, 0.05, -3.0, None, "abstain",
                    version=f"s27b-{f + 60}")  # fmt: skip
    assert forecast(CFG, "BTC", [row], late).state == "abstencja"
    assert forecast(CFG, "BTC", [row], late).model_version == f"s27b-{f + 60}"
    assert forecast(CFG, "BTC", [], late).state == "model_nieaktualny"


def test_refit_waits_for_full_previous_day_then_is_reproducible() -> None:
    """Recenzja S27f, W6: o 00:05 dnia dopasowania świeca 23:00 dnia poprzedniego jednej pary
    jeszcze nie dotarła: model czeka (bez decyzji), a po jej dotarciu dopasowanie jest takie,
    jakie da każdy późniejszy restart (te same, już kompletne świece)."""
    r = CFG.fitted_until_day + 30
    vol = _vol(range(18_200, r + 2), seed=11)
    late = FakeData(vol, skip=frozenset({(r - 1, 23)}))
    store = InMemoryVolatilityStore()
    job = VolatilityJob(CFG, store, late, ["BTC"])
    out = job.run(r * DAY + 5 * 60_000)
    assert out.reason.startswith("model czeka na świece")
    assert store.data == []
    assert job.retry_due(r * DAY + 6 * 60_000)
    job.data = FakeData(vol)  # świeca dotarła
    out = job.run(r * DAY + 7 * 60_000)
    assert out.reason == ""
    restarted = VolatilityJob(CFG, InMemoryVolatilityStore(), FakeData(vol), ["BTC"])
    assert restarted.model(r, r * DAY + 3 * DAY).coef == job.model(r).coef
    # po 6 h czekania dopasowanie bez brakującej świecy (zapisane raz, więc powtarzalne)
    stuck = VolatilityJob(CFG, InMemoryVolatilityStore(), late, ["BTC"])
    assert stuck.model(r, r * DAY + 7 * H).version == f"s27b-{r}"


def test_late_fill_skips_model_when_nothing_missing_and_version_of_shown_decision() -> None:
    """Recenzja D8: `_late` nie dopasowuje modelu, gdy decyzje są; D7: API podaje wersję
    pokazanej decyzji, a wersje w innym formacie pomija."""
    from goatcash.http_api.volatility import forecast  # noqa: PLC0415

    f = CFG.fitted_until_day
    day = f + 61
    data = FakeData(_vol(range(day - 40, day + 1)))
    store = InMemoryVolatilityStore()
    for t in range(day - 3, day):
        d = decide(
            CFG, day_ranges(data.klines("binance", "BTC", "USDT", (t - 22) * DAY, t * DAY)), t - 1
        )
        assert d is not None
        store.insert("s27b-x", "BTC", d, t * DAY + 60_000)
    job = VolatilityJob(CFG, store, NoHistory(data.vol), ["BTC"])
    job._late(day, day * DAY + 20 * 60_000)  # pyright: ignore[reportPrivateUsage]
    assert job._models == {}  # pyright: ignore[reportPrivateUsage]
    row = LedgerRow(1, "BTC", day, day * DAY + 60_000, 0.05, -3.0, None, "abstain",
                    version=f"s27b-{f}")  # fmt: skip
    newer = LedgerRow(2, "ETH", day, day * DAY + 60_000, 0.05, -3.0, None, "abstain",
                      version=f"s27b-{f + 30}")  # fmt: skip
    odd = LedgerRow(3, "SOL", day, day * DAY + 60_000, 0.05, -3.0, None, "abstain",
                    version="s27b-20806b")  # fmt: skip
    got = forecast(CFG, "BTC", [row, newer, odd], day)
    assert got.model_version == f"s27b-{f}"
    assert fitted_day(CFG, [odd]) == f
