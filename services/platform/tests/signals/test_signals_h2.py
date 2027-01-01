"""H2 w trybie cienia (krok S18): cechy, etykieta, model miesiąca, rozliczenie i zadanie workera.

Wartości referencyjne liczone niezależnie od modułu:

- cechy: kod eksperymentu S15 (`ml/sygnaly/kierunek_s15.py`, funkcja `cases`) na tych samych
  danych zapisanych w jego formacie plików (preregistracja, erratum 2, pkt 6);
- etykieta i rozliczenie: zwrot shortu z otwarcia świecy 07:00 i zamknięcia świecy 06:00
  dnia następnego, policzony wprost z tablic;
- kalibracja: `IsotonicRegression(out_of_bounds="clip").predict` ze scikit-learn.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import replace
from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from sklearn.isotonic import IsotonicRegression  # pyright: ignore[reportMissingTypeStubs]

from goatcash.signals._impl import h2
from goatcash.signals._impl.settle import Bar
from goatcash.signals._impl.shadow import (
    InMemoryShadowStore,
    Pick,
    ShadowDecision,
    load_shadow,
)
from goatcash.signals._impl.shadow_h2 import (
    H2Job,
    InMemoryModelStore,
    daily_ready,
    decision_ms,
    settle_h2,
)

ROOT = Path(__file__).resolve().parents[4]
H = h2.HOUR_MS
D = h2.DAY_MS
KL_FROM = int(datetime(2019, 5, 20, tzinfo=UTC).timestamp() * 1000)
KL_TO = int(datetime(2019, 10, 4, tzinfo=UTC).timestamp() * 1000)
DAILY_FROM = int(datetime(2017, 11, 1, tzinfo=UTC).timestamp() * 1000)
BASES = ["BTC", "ETH", "AAA", "BBB", "CCC", "DDD"]


def _s15() -> Any:
    spec = spec_from_file_location("kierunek_s15", ROOT / "ml" / "sygnaly" / "kierunek_s15.py")
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["kierunek_s15"] = mod
    spec.loader.exec_module(mod)
    return mod


def _klines(seed: int, start: int, end: int, *, gap: int | None = None) -> list[list[float]]:
    rng = np.random.default_rng(seed)
    p = 50.0 + 10 * seed
    out: list[list[float]] = []
    for t in range(start, end, H):
        o = p
        p *= math.exp(rng.normal(0, 0.008) - 0.0001 * math.sin(t / (D * 3)))
        v = float(rng.uniform(100, 1000))
        if gap is not None and gap <= t < gap + 3 * H:
            continue  # luka w świecach (giełda bez notowań)
        out.append([float(t), o, max(o, p) * 1.002, min(o, p) * 0.998, p, v,
                    v * float(rng.uniform(0.3, 0.7))])  # fmt: skip
    return out


def _market(seed: int = 1) -> dict[str, Any]:
    """Świece 1 h par i Coinbase (BTC, ETH; jedna brakująca świeca) oraz dane dzienne."""
    rng = np.random.default_rng(seed)
    kl = {b: _klines(seed * 10 + i, KL_FROM, KL_TO,
                     gap=KL_FROM + 70 * D if b == "DDD" else None)
          for i, b in enumerate(BASES)}  # fmt: skip
    cb: dict[str, list[list[float]]] = {}
    for b in ("BTC", "ETH"):
        rows: list[list[float]] = []
        for r in kl[b]:
            if int(r[0]) == KL_FROM + 50 * D + 5 * H:
                continue  # brak świecy Coinbase: premia NaN (jak w S15)
            k = 1 + float(rng.normal(0, 0.0005))
            rows.append([r[0], r[1] * k, r[2] * k, r[3] * k, r[4] * k, r[5], math.nan])
        cb[b] = rows
    daily: dict[tuple[str, str, str], dict[int, float]] = {}
    days = list(range(DAILY_FROM, KL_TO, D))
    for a in ("BTC", "ETH"):
        level = {m: float(rng.uniform(1e3, 1e6)) for m in h2.CM_METRICS}
        for d in days:
            for m in h2.CM_METRICS:
                level[m] *= math.exp(float(rng.normal(0, 0.02)))
                if m == "HashRate" and a == "ETH":
                    continue  # metryka bez wartości (pusta w S15)
                if m == "TxCnt" and d == DAILY_FROM + 300 * D:
                    continue
                daily.setdefault(("coinmetrics", m, a), {})[d] = level[m]
    sc = 1e10
    for i, d in enumerate(days):
        daily.setdefault(("alternative", "fng", ""), {})[d] = float(10 + (i * 37) % 80)
        sc *= math.exp(float(rng.normal(0.0005, 0.003)))
        daily.setdefault(("defillama", "stable_usd", ""), {})[d] = sc
    return {"kl": kl, "cb": cb, "daily": daily}


def _write_s15(m: dict[str, Any], out: Path) -> None:
    """Te same dane w formacie plików eksperymentu S15 (`dane_s15.py`)."""
    for b, rows in m["kl"].items():
        (out / f"bn_{b}USDT.json").write_text(json.dumps(rows))
    for b, cbrows in m["cb"].items():
        (out / f"cb_{b}-USD.json").write_text(
            json.dumps([[int(r[0]) // 1000, r[3], r[2], r[1], r[4], r[5]] for r in cbrows])
        )
    for a in ("btc", "eth"):
        days = sorted({d for (s, _, x), v in m["daily"].items() if s == "coinmetrics"
                       and x == a.upper() for d in v})  # fmt: skip
        rows: list[dict[str, str]] = []
        for d in days:
            r: dict[str, str] = {"asset": a, "time": datetime.fromtimestamp(d / 1000, UTC)
                                 .strftime("%Y-%m-%dT00:00:00.000000000Z")}  # fmt: skip
            for k in h2.CM_METRICS:
                v = m["daily"].get(("coinmetrics", k, a.upper()), {}).get(d)
                r[k] = "" if v is None else repr(v)
            rows.append(r)
        (out / f"cm_{a}.json").write_text(json.dumps(rows))
    fng = m["daily"][("alternative", "fng", "")]
    (out / "fng.json").write_text(json.dumps(
        {"data": [{"timestamp": str(d // 1000), "value": str(int(v))} for d, v in fng.items()]}
    ))  # fmt: skip
    st = m["daily"][("defillama", "stable_usd", "")]
    (out / "stable.json").write_text(json.dumps(
        [{"date": str(d // 1000), "totalCirculatingUSD": {"peggedUSD": v}} for d, v in st.items()]
    ))  # fmt: skip


def _ctx(m: dict[str, Any]) -> tuple[list[h2.PairData], h2.DailyContext]:
    cb = {b: h2.Klines.of(r) for b, r in m["cb"].items()}
    pairs = [h2.PairData.of(b, h2.Klines.of(m["kl"][b]), cb.get(b)) for b in BASES]
    ctx = h2.daily_context(h2.Klines.of(m["kl"]["BTC"]), cb["BTC"], m["daily"])
    return pairs, ctx


@pytest.fixture(scope="module")
def market() -> dict[str, Any]:
    return _market()


def _same(a: float, b: float) -> bool:
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    return abs(a - b) <= 1e-12 * max(1.0, abs(a))


def test_features_match_s15_experiment(market: dict[str, Any], tmp_path: Path) -> None:
    """Te same dane w obu kodach: każda cecha każdego przypadku identyczna (NaN = NaN)."""
    k = _s15()
    _write_s15(market, tmp_path)
    dd = k.market_daily(tmp_path).join(k.btc_market(tmp_path), on="day", how="full",
                                       coalesce=True)  # fmt: skip
    pairs, ctx = _ctx(market)
    compared = without = 0
    for p in pairs:
        ref = k.cases(tmp_path, p.base, dd)
        assert ref.height > 30
        for r in ref.iter_rows(named=True):
            f = h2.features_at(p, int(r["t"]), ctx)
            if f is None:
                without += 1  # luka w 744 świecach (para DDD): bez decyzji (erratum 2, pkt 3)
                continue
            for name in h2.FEATURES:
                a = math.nan if r[name] is None else float(r[name])
                assert _same(a, f[name]), (p.base, r["t"], name, a, f[name])
                compared += 1
    assert compared > 10_000
    assert 0 < without < 60  # tylko przypadki z luką w oknie pary DDD
    assert set(k.SETS["wszystko"]) == set(h2.FEATURES)
    assert k.SETS["wszystko"] == h2.FEATURES  # ta sama kolejność kolumn modelu


def test_features_ignore_data_from_decision_on(market: dict[str, Any]) -> None:
    """Zmiana świec od chwili decyzji i danych dziennych po niej nie zmienia cech."""
    pairs, ctx = _ctx(market)
    t = KL_FROM + 60 * D + h2.DECISION_HOUR * H
    before = {p.base: h2.features_at(p, t, ctx) for p in pairs}
    cut = {
        b: [r if r[0] < t else [r[0], r[1] * 3, r[2] * 3, r[3] * 3, r[4] * 3, r[5] * 9, r[6]]
            for r in rows]
        for b, rows in market["kl"].items()
    }  # fmt: skip
    day = t - t % D
    # wolno użyć: strach i chciwość z dnia decyzji, pozostałe dzienne z dni przed nim
    daily = {
        key: {d: (v * 7 if d > day or (d == day and key[0] != "alternative") else v)
              for d, v in s.items()}
        for key, s in market["daily"].items()
    }  # fmt: skip
    m2 = {"kl": cut, "cb": market["cb"], "daily": daily}
    pairs2, ctx2 = _ctx(m2)
    for p in pairs2:
        a, b = before[p.base], h2.features_at(p, t, ctx2)
        assert (a is None) == (b is None)
        if a is not None and b is not None:
            for k in h2.FEATURES:
                assert _same(a[k], b[k]), (p.base, k)


def test_label_enters_an_hour_after_decision(market: dict[str, Any]) -> None:
    pairs, _ = _ctx(market)
    p = pairs[0]
    t = KL_FROM + 40 * D + h2.DECISION_HOUR * H
    rows = {int(r[0]): r for r in market["kl"][p.base]}
    entry = rows[t + H][1]  # otwarcie świecy 07:00
    exit_ = rows[t + 24 * H][4]  # zamknięcie świecy 06:00 dnia następnego
    net = -(exit_ / entry - 1) - 0.003
    assert h2.label_at(p, t) == (int(net > 0), pytest.approx(net, abs=1e-15))
    gap = next(q for q in pairs if q.base == "DDD")
    g0 = KL_FROM + 70 * D
    assert h2.label_at(gap, g0 - 10 * H) is None  # luka w oknie wyniku: bez przypadku


def test_training_cases_are_purged(market: dict[str, Any]) -> None:
    pairs, ctx = _ctx(market)
    month = int(datetime(2019, 9, 1, tzinfo=UTC).timestamp() * 1000)
    cases = h2.training_cases(pairs, ctx, month)
    assert cases.t.size > 300
    assert (cases.t + 25 * H <= month).all()  # wynik znany przed początkiem miesiąca
    assert (cases.t >= h2.TRAIN_FROM_MS).all()
    assert (cases.t % D == h2.DECISION_HOUR * H).all()
    assert (np.diff(cases.t) >= 0).all()
    m = h2.fit_month(cases, month)
    assert m is not None
    assert m.n_fit + m.n_cal == cases.t.size
    assert m.n_cal == cases.t.size - int(cases.t.size * 0.8)
    later = h2.training_cases(pairs, ctx, month + 20 * D)
    m2 = h2.fit_month(later, month)  # te same przypadki po purgingu: ten sam model
    assert m2 is not None
    assert (m2.n_fit, m2.n_cal, m2.iso_x, m2.iso_y) == (m.n_fit, m.n_cal, m.iso_x, m.iso_y)
    assert h2.fit_month(cases, h2.TRAIN_FROM_MS + 5 * D) is None  # za mało przypadków


def test_model_predict_matches_sklearn_isotonic() -> None:
    rng = np.random.default_rng(3)
    x = rng.uniform(0, 1, 400)
    y = (rng.uniform(0, 1, 400) < x).astype(int)
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)
    iso.fit(x, y)  # pyright: ignore[reportUnknownMemberType]
    probe = np.concatenate([rng.uniform(-0.5, 1.5, 500), x])
    want = cast(np.ndarray, iso.predict(probe))  # pyright: ignore[reportUnknownMemberType]
    xs = cast(np.ndarray, iso.X_thresholds_)  # pyright: ignore[reportUnknownMemberType]
    ys = cast(np.ndarray, iso.y_thresholds_)  # pyright: ignore[reportUnknownMemberType]
    assert np.allclose(np.interp(probe, xs, ys), want, atol=1e-12)


def test_model_text_round_trip_and_hash(market: dict[str, Any]) -> None:
    pairs, ctx = _ctx(market)
    month = int(datetime(2019, 9, 1, tzinfo=UTC).timestamp() * 1000)
    cases = h2.training_cases(pairs, ctx, month)
    m = h2.fit_month(cases, month)
    assert m is not None
    p = m.predict(cases.x[:50])
    assert ((p >= 0) & (p <= 1)).all()
    assert len(m.sha256) == 64
    assert replace(m, iso_y=(*m.iso_y[:-1], 0.123)).sha256 != m.sha256
    with pytest.raises(ValueError, match="inna lista cech"):
        replace(m, features=tuple(reversed(m.features))).predict(cases.x[:2])


def _decision(made: int, picks: tuple[str, ...]) -> ShadowDecision:
    return ShadowDecision("short_24h_s15", "cien-2026-12-16c", made, 24, 0.003,
                          tuple(Pick(a, "short", 0.6) for a in picks), (), delay_h=1,
                          model_id=1)  # fmt: skip


def test_settle_h2_by_hand(market: dict[str, Any]) -> None:
    made = KL_FROM + 45 * D + 6 * H
    d = _decision(made, ("AAA", "BBB"))
    assert (d.entry_ms, d.due_ms) == (made + H, made + 25 * H)
    bars = {b: [Bar(int(r[0]), r[1], r[2], r[3], r[4]) for r in market["kl"][b]]
            for b in ("AAA", "BBB")}  # fmt: skip
    rows = {b: {int(r[0]): r for r in market["kl"][b]} for b in ("AAA", "BBB")}
    rets = [rows[b][made + 24 * H][4] / rows[b][made + H][1] - 1 for b in ("AAA", "BBB")]
    status, net, legs = settle_h2(d, bars, d.due_ms)
    want = -(rets[0] + rets[1]) / 2 - 0.003
    assert net == pytest.approx(want, abs=1e-15)
    assert status == ("hit" if want > 0 else "miss")
    assert [x.ret for x in legs] == pytest.approx(rets, abs=1e-15)
    short = {b: [x for x in v if x.ts_ms != made + 10 * H] for b, v in bars.items()}
    assert settle_h2(d, short, d.due_ms)[0] == "open"
    assert settle_h2(d, short, d.due_ms + D)[0] == "void"


# ---------------------------------------------------------------- zadanie workera


class _Data:
    """Nowe źródła w pamięci: świece i wartości dzienne z chwilą zobaczenia."""

    def __init__(self, m: dict[str, Any], seen: dict[tuple[str, str, str, int], int]) -> None:
        self.m = m
        self.seen = seen  # (źródło, seria, aktywo, dzień) -> chwila zobaczenia (domyślnie: dawno)

    def klines(self, source: str, base: str, quote: str, since_ms: int, until_ms: int) -> h2.Klines:
        rows = (self.m["kl"] if source == "binance" else self.m["cb"]).get(base, [])
        return h2.Klines.of([r for r in rows if since_ms <= r[0] < until_ms])

    def kline_last(self, source: str, base: str, quote: str) -> int | None:
        rows = (self.m["kl"] if source == "binance" else self.m["cb"]).get(base, [])
        return int(rows[-1][0]) if rows else None

    def daily_current(self, since_day_ms: int) -> dict[tuple[str, str, str], dict[int, float]]:
        return {k: {d: v for d, v in s.items() if d >= since_day_ms}
                for k, s in self.m["daily"].items()}  # fmt: skip

    def daily_as_of(
        self, since_day_ms: int, as_of_ms: int
    ) -> dict[tuple[str, str, str], dict[int, float]]:
        out: dict[tuple[str, str, str], dict[int, float]] = {}
        for k, s in self.m["daily"].items():
            for d, v in s.items():
                # domyślnie: dzień D widziany o 03:00 D+1 (strach i chciwość o 00:30 D)
                lag = 30 * 60_000 if k[0] == "alternative" else D + 3 * H
                if (
                    d >= since_day_ms
                    and self.seen.get((k[0], k[1], k[2], int(d)), int(d) + lag) < as_of_ms
                ):
                    out.setdefault(k, {})[d] = v
        return out

    def daily_span(self, source: str) -> tuple[int, int] | None:
        days = [d for k, s in self.m["daily"].items() if k[0] == source for d in s]
        return (min(days), max(days)) if days else None


Seen = dict[tuple[str, str, str, int], int]


def _job(
    m: dict[str, Any], seen: Seen | None = None, threshold: float = 0.0
) -> tuple[H2Job, InMemoryShadowStore, InMemoryModelStore]:
    cfg = load_shadow()
    assert cfg.model is not None
    store = InMemoryShadowStore()
    models = InMemoryModelStore()
    job = H2Job(replace(cfg.model, threshold=threshold), cfg.sprt, store, models,
                _Data(m, seen or {}), BASES, quote="USDT")  # fmt: skip
    return job, store, models


DAY_OCT = int(datetime(2019, 10, 2, tzinfo=UTC).timestamp() * 1000)


def test_job_trains_once_decides_at_six_and_settles(market: dict[str, Any]) -> None:
    job, store, models = _job(market)
    made = DAY_OCT + 6 * H
    assert decision_ms(job.cfg, made + 5 * 60_000) == made
    r = job.run(made - 55 * 60_000)  # 05:05: model miesiąca, bez decyzji
    assert r.model == "model 1"
    assert not r.recorded
    assert len(models.rows) == 1
    assert models.rows[0][3].month_ms == h2.month_start(made)
    r = job.run(made + 5 * 60_000)
    assert r.recorded
    assert r.picks == len(store.rows[0].decision.picks)
    assert len(models.rows) == 1  # bez ponownego treningu w tym miesiącu
    d = store.rows[0].decision
    assert (d.made_ms, d.delay_h, d.hold_h, d.model_id) == (made, 1, 24, 1)
    assert all(p.side == "short" for p in d.picks)
    scores = [p.score for p in d.picks]
    assert scores == sorted(scores, reverse=True)
    # pewność = model miesiąca na cechach z danych do 06:00
    pairs, _ = _ctx(market)
    data = _Data(market, {})
    ctx = h2.daily_context(
        data.klines("binance", "BTC", "USDT", made - 60 * D, made),
        data.klines("coinbase", "BTC", "USD", made - 60 * D, made),
        data.daily_as_of(made - 500 * D, made),
    )
    model = models.rows[0][3]
    for p in d.picks:
        pair = next(q for q in pairs if q.base == p.asset)
        f = h2.features_at(pair, made, ctx)
        assert f is not None
        assert model.predict(h2.vector(f)[None, :])[0] == pytest.approx(p.score, abs=1e-12)
    assert not job.run(made + 10 * 60_000).recorded  # jedna decyzja dziennie
    r = job.run(made + 25 * H + 5 * 60_000)
    assert r.settled == 1
    x = store.rows[0]
    rows = {b: {int(k[0]): k for k in market["kl"][b]} for b in BASES}
    rets = [rows[p.asset][made + 24 * H][4] / rows[p.asset][made + H][1] - 1 for p in d.picks]
    assert x.net == pytest.approx(-sum(rets) / len(rets) - 0.003, abs=1e-12)


def test_job_skips_day_without_daily_values_seen_before_six(market: dict[str, Any]) -> None:
    made = DAY_OCT + 6 * H
    day = DAY_OCT
    late = {("alternative", "fng", "", day): made + 10 * 60_000}  # opublikowany po 06:00
    job, store, _ = _job(market, late)
    job.run(made - 55 * 60_000)
    r = job.run(made + 5 * 60_000)
    assert not r.recorded
    assert r.missing == ["strach i chciwość z dnia decyzji"]
    assert job.retry_due(made + 10 * 60_000)  # czeka na spóźnione dane
    r = job.run(made + 45 * 60_000)
    assert not r.recorded
    assert store.rows == []
    assert not job.retry_due(made + 50 * 60_000)  # dzień zamknięty bez decyzji


def test_job_writes_nothing_outside_window_and_without_signal(market: dict[str, Any]) -> None:
    made = DAY_OCT + 6 * H
    job, store, _ = _job(market, threshold=0.999999)
    job.run(made - 55 * 60_000)
    r = job.run(made + 5 * 60_000)
    assert (r.recorded, r.picks, store.rows) == (False, 0, [])  # dzień bez sygnału
    job2, store2, _ = _job(market)
    job2.run(made + 55 * 60_000)  # po 06:50: za późno na zapis
    job2.run(made + 7 * H)
    assert store2.rows == []


def test_job_waits_for_full_history_before_training(market: dict[str, Any]) -> None:
    cut = {"kl": {b: [r for r in rows if r[0] < DAY_OCT - 2 * D + 12 * H]
                  for b, rows in market["kl"].items()},
           "cb": market["cb"], "daily": market["daily"]}  # fmt: skip
    job, store, models = _job(cut)
    r = job.run(DAY_OCT + 6 * H + 5 * 60_000)
    assert models.rows == []
    assert store.rows == []
    assert r.model.startswith("brak (niepełna historia: świece Binance BTC")


def test_daily_ready_lists_missing_inputs() -> None:
    made = DAY_OCT + 6 * H
    full: dict[tuple[str, str, str], dict[int, float]] = {
        ("alternative", "fng", ""): {DAY_OCT: 50.0},
        ("defillama", "stable_usd", ""): {DAY_OCT - D: 1.0},
        ("coinmetrics", "TxCnt", "BTC"): {DAY_OCT - D: 1.0},
        ("coinmetrics", "AdrActCnt", "ETH"): {DAY_OCT - D: 1.0},
    }
    assert daily_ready(full, made) == []
    no_eth = {k: v for k, v in full.items() if k[2] != "ETH"}
    assert daily_ready(no_eth, made) == ["on-chain ETH z dnia poprzedniego"]
    # recenzja S18, W1: wiersz D−1 bez przepływów giełdowych, które były dzień wcześniej
    partial = dict(full)
    partial[("coinmetrics", "FlowInExNtv", "BTC")] = {DAY_OCT - 2 * D: 5.0}
    assert daily_ready(partial, made) == ["on-chain BTC z dnia poprzedniego"]
    partial[("coinmetrics", "FlowInExNtv", "BTC")] = {DAY_OCT - 2 * D: 5.0, DAY_OCT - D: 6.0}
    assert daily_ready(partial, made) == []
    # metryka pusta od dawna (HashRate ETH) nie jest wymagana
    assert ("coinmetrics", "HashRate", "ETH") not in full
    stale = dict(full)
    stale[("defillama", "stable_usd", "")] = {DAY_OCT - 2 * D: 1.0}
    assert daily_ready(stale, made) == ["stablecoiny z dnia poprzedniego"]


class _Flaky(InMemoryShadowStore):
    """Pierwszy zapis decyzji kończy się błędem bazy (recenzja S18, W3)."""

    def __init__(self) -> None:
        super().__init__()
        self.fail = 1

    def insert_decision(self, d: ShadowDecision, *, now_ms: int) -> bool:
        if self.fail:
            self.fail -= 1
            raise OSError("baza chwilowo niedostępna")
        return super().insert_decision(d, now_ms=now_ms)


def test_job_error_in_window_waits_and_failed_write_is_retried(market: dict[str, Any]) -> None:
    made = DAY_OCT + 6 * H
    job, _, models = _job(market)
    job.run(made - 55 * 60_000)  # model miesiąca
    flaky = _Flaky()
    job.store = flaky
    t = made + 5 * 60_000
    with pytest.raises(OSError, match="chwilowo"):
        job.run(t)
    # W2: po wyjątku ponowienie dopiero za 5 min, nie w każdym obrocie pętli workera
    assert not job.retry_due(t + 1_000)
    assert job.retry_due(t + 5 * 60_000)
    r = job.run(t + 5 * 60_000)  # W3: dzień nie przepadł
    assert r.recorded
    assert len(flaky.rows) == 1
    assert not job.retry_due(t + 10 * 60_000)
    assert len(models.rows) == 1


def test_job_decides_after_40_minutes_without_late_pairs(market: dict[str, Any]) -> None:
    """Spóźniona para: czekanie do 40 min, potem decyzja bez niej (`excluded`)."""
    made = DAY_OCT + 6 * H
    late = {b: (rows if b != "AAA" else [r for r in rows if r[0] < made - 3 * H])
            for b, rows in market["kl"].items()}  # fmt: skip
    m2 = {"kl": late, "cb": market["cb"], "daily": market["daily"]}
    job, store, _ = _job(m2)
    job.run(made - 55 * 60_000)
    assert not job.run(made + 5 * 60_000).recorded
    assert job.retry_due(made + 10 * 60_000)
    r = job.run(made + 41 * 60_000)
    assert r.recorded
    d = store.rows[0].decision
    assert "AAA" in d.excluded
    assert "AAA" not in {p.asset for p in d.picks}


def test_delisted_pair_does_not_block_training(market: dict[str, Any]) -> None:
    gone = {b: (rows if b != "CCC" else [r for r in rows if r[0] < DAY_OCT - 10 * D])
            for b, rows in market["kl"].items()}  # fmt: skip
    job, _, models = _job({"kl": gone, "cb": market["cb"], "daily": market["daily"]})
    r = job.run(DAY_OCT + 6 * H + 41 * 60_000)  # po 40 min decyzja bez wycofanej pary
    assert r.model == "model 1"
    assert len(models.rows) == 1
    assert "CCC" in r.skipped
    lag = {b: (rows if b != "BTC" else [r for r in rows if r[0] < DAY_OCT - 10 * D])
           for b, rows in market["kl"].items()}  # fmt: skip
    job2, _, models2 = _job({"kl": lag, "cb": market["cb"], "daily": market["daily"]})
    assert job2.run(DAY_OCT + 6 * H + 5 * 60_000).model.startswith("brak (niepełna historia")
    assert models2.rows == []


def test_zero_volume_window_has_no_features(market: dict[str, Any]) -> None:
    t = KL_FROM + 60 * D + 6 * H
    rows = [list(r) for r in market["kl"]["AAA"]]
    for r in rows:
        if t - 24 * H <= r[0] < t:
            r[5] = 0.0
            r[6] = 0.0
    p = h2.PairData.of("AAA", h2.Klines.of(rows), None)
    _, ctx = _ctx(market)
    assert h2.features_at(p, t, ctx) is None
