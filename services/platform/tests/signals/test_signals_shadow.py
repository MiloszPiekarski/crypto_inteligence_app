"""Tryb cienia H1 (krok S16, decyzja S34): ranking momentum, rozliczenie i SPRT.

Wartości referencyjne liczone niezależnie: ranking i wynik tygodnia z ramki polars
(przesunięcia szeregu, nie kod modułu), dzień tygodnia z `datetime`, granice i liczba
trafień do potwierdzenia z wzorów preregistracji policzonych ręcznie.
"""

from __future__ import annotations

import json
import math
import random
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any

import polars as pl
import pytest

from goatcash.signals._impl.paths import HOUR_MS
from goatcash.signals._impl.settle import Bar
from goatcash.signals._impl.shadow import (
    DAY_MS,
    FINAL_AFTER_MS,
    InMemoryShadowStore,
    RankingConfig,
    ShadowDecision,
    ShadowJob,
    Sprt,
    StoredDecision,
    is_decision,
    load_shadow,
    outcome,
    parse_shadow,
    rank,
    settle,
    sprt_state,
)

MONDAY = int(datetime(2026, 12, 14, tzinfo=UTC).timestamp() * 1000)
ASSETS = [f"A{i:02d}" for i in range(20)]


def _cfg() -> RankingConfig:
    r = load_shadow().ranking
    assert r is not None
    return r


def _walk(seed: int, start_ms: int, n: int) -> list[Bar]:
    rng = random.Random(seed)
    p = 100.0 + seed
    out: list[Bar] = []
    for i in range(n):
        o = p
        p *= math.exp(rng.gauss(0, 0.01))
        out.append(Bar(start_ms + i * HOUR_MS, o, max(o, p) * 1.001, min(o, p) * 0.999, p))
    return out


def _market(made: int, after_h: int = 200, seed: int = 0) -> dict[str, list[Bar]]:
    start = made - 600 * HOUR_MS
    return {a: _walk(seed * 100 + i, start, 600 + after_h) for i, a in enumerate(ASSETS)}


def test_config_matches_preregistration() -> None:
    doc: dict[str, Any] = json.loads(
        files("goatcash.signals").joinpath("config/cien.json").read_text("utf-8")
    )
    cfg = load_shadow()
    r = _cfg()
    assert (r.weekday, r.hour_utc, r.lookback_h, r.hold_h) == (0, 0, 504, 168)
    assert (r.long, r.short, r.cost) == (4, 4, 0.003)
    assert cfg.family == 3  # H3 w S20 (preregistracja S20)
    assert cfg.version == doc["version"]
    assert cfg.pending == ()  # H2 uruchomiona w S18 (erratum 2)
    m = cfg.model
    assert m is not None
    assert (m.hypothesis, m.version) == ("short_24h_s15", "cien-2026-12-16c")
    assert (m.hour_utc, m.delay_h, m.hold_h, m.threshold, m.cost) == (6, 1, 24, 0.55, 0.003)
    assert cfg.version_of("short_24h_s15") == "cien-2026-12-16c"
    assert cfg.version_of("momentum_ranking_7d") == "cien-2026-12-16b"  # H1 bez zmian
    st = cfg.stable
    assert st is not None
    assert (st.hypothesis, st.version) == ("stablecoin_7d_s19", "cien-2026-12-17a")
    assert (st.hour_utc, st.lag_days, st.growth_days, st.history_days) == (0, 2, 30, 365)
    assert (st.min_history, st.quantile, st.assets) == (300, 0.8, ("BTC", "ETH"))
    assert (st.delay_h, st.hold_h, st.cost) == (1, 168, 0.003)
    assert cfg.version_of("stablecoin_7d_s19") == "cien-2026-12-17a"
    # erratum 3 (recenzja S20, B1): α = 0,05 / 3 na hipotezę (Bonferroni dla rodziny 3),
    # granice ln(0,95 / (0,05/3)) ≈ 4,043 i ln(0,05 / (1 − 0,05/3)) ≈ −2,979
    assert cfg.sprt.alpha * cfg.family == pytest.approx(0.05)
    assert cfg.sprt.upper == pytest.approx(4.043, abs=1e-3)
    assert cfg.sprt.lower == pytest.approx(-2.979, abs=1e-3)
    assert cfg.sprt.hit_step == pytest.approx(0.182, abs=1e-3)
    assert cfg.sprt.miss_step == pytest.approx(-0.223, abs=1e-3)


@pytest.mark.parametrize(
    ("key", "value"),
    [("growth_days", 7), ("quantile", 0.75), ("side", "short"), ("no_overlap", False),
     ("hold_hours", 24), ("assets", ["BTC"]), ("cost_per_leg", 0.002), ("hit", "x")],
)  # fmt: skip
def test_parse_rejects_h3_other_than_preregistered(key: str, value: Any) -> None:
    doc: dict[str, Any] = json.loads(
        files("goatcash.signals").joinpath("config/cien.json").read_text("utf-8")
    )
    doc["hypotheses"][2][key] = value
    with pytest.raises(ValueError, match="S20"):
        parse_shadow(doc)


def test_family_alpha_is_split_across_hypotheses() -> None:
    """Erratum 3 (recenzja S20, B1): łączne α rodziny ≤ 0,05, dzielone na hipotezy; nowa
    hipoteza zaostrza test pozostałych zamiast podnosić łączny błąd."""
    doc: dict[str, Any] = json.loads(
        files("goatcash.signals").joinpath("config/cien.json").read_text("utf-8")
    )
    assert parse_shadow(doc).sprt.alpha == pytest.approx(0.05 / 3)
    two = {**doc, "family": 2, "hypotheses": doc["hypotheses"][:2]}
    assert parse_shadow(two).sprt.alpha == pytest.approx(0.025)
    for bad in (0.06, 0.0):
        with pytest.raises(ValueError, match="rodziny"):
            parse_shadow({**doc, "sprt": {**doc["sprt"], "alpha_family": bad}})
    with pytest.raises(KeyError):  # dawny klucz „alpha” na hipotezę już nie działa
        parse_shadow({**doc, "sprt": {"p0": 0.5, "p1": 0.6, "alpha": 0.025, "beta": 0.05}})


def test_parse_rejects_unknown_active_hypothesis() -> None:
    doc: dict[str, Any] = json.loads(
        files("goatcash.signals").joinpath("config/cien.json").read_text("utf-8")
    )
    doc["hypotheses"][1]["side"] = "long"  # H2 tylko jako short (preregistracja)
    with pytest.raises(ValueError, match="bez implementacji"):
        parse_shadow(doc)
    doc["hypotheses"][1]["side"] = "short"
    doc["hypotheses"][1]["entry_delay_hours"] = 0  # wejście przed zapisem decyzji
    with pytest.raises(ValueError, match="niezgodna z implementacją"):
        parse_shadow(doc)
    doc["hypotheses"][0]["kind"] = "momentum"
    with pytest.raises(ValueError, match="bez implementacji"):
        parse_shadow(doc)
    doc["hypotheses"][1]["active"] = False
    doc["family"] = 1
    with pytest.raises(ValueError, match="rodzina"):
        parse_shadow(doc)


def test_decision_hour_is_monday_midnight_utc() -> None:
    r = _cfg()
    for d in range(-30, 30):
        for h in (0, 1, 23):
            t = MONDAY + d * DAY_MS + h * HOUR_MS
            dt = datetime.fromtimestamp(t / 1000, UTC)
            assert is_decision(r, t) == (dt.weekday() == 0 and dt.hour == 0), dt


def _reference(
    made: int, market: dict[str, list[Bar]]
) -> tuple[list[str], list[str], float, dict[str, float]]:
    """Ranking i wynik tygodnia z ramki polars (niezależnie od modułu)."""
    rows = [
        {"asset": a, "ts": b.ts_ms, "open": b.open, "close": b.close}
        for a, bs in market.items()
        for b in bs
    ]
    df = pl.DataFrame(rows).sort(["asset", "ts"])
    last = made - HOUR_MS
    ref = last - 504 * HOUR_MS
    sc = (
        df.filter(pl.col("ts").is_in([ref, last]))
        .group_by("asset")
        .agg(
            (
                pl.col("close").sort_by("ts").last() / pl.col("close").sort_by("ts").first() - 1
            ).alias("s")
        )
        .sort(["s", "asset"], descending=[True, False])
    )
    order = sc["asset"].to_list()
    scores = dict(zip(order, sc["s"].to_list(), strict=True))
    longs, shorts = order[:4], order[::-1][:4]
    ent = df.filter(pl.col("ts") == made).select("asset", "open")
    ex = df.filter(pl.col("ts") == made + 167 * HOUR_MS).select("asset", "close")
    j = ent.join(ex, on="asset").with_columns((pl.col("close") / pl.col("open") - 1).alias("r"))
    ret = dict(zip(j["asset"].to_list(), j["r"].to_list(), strict=True))
    # koszt 0,30% na każdą stronę portfela (erratum przed pierwszą decyzją, recenzja S16, W4)
    net = sum(ret[a] for a in longs) / 4 - sum(ret[a] for a in shorts) / 4 - 2 * 0.003
    return longs, shorts, net, scores


def test_rank_and_settle_match_reference() -> None:
    """Różne rynki co tydzień (recenzja S16, D4): wśród 40 tygodni są trafienia i pudła,
    a nogi, wyniki rankingu i wynik po kosztach zgadzają się z ramką polars."""
    seen: set[str] = set()
    for week in range(40):
        made = MONDAY + week * 7 * DAY_MS
        market = _market(made, seed=week)
        d = rank(_cfg(), "v", made, market)
        assert d is not None
        longs, shorts, net, scores = _reference(made, market)
        assert [p.asset for p in d.picks if p.side == "long"] == longs
        assert [p.asset for p in d.picks if p.side == "short"] == shorts
        for p in d.picks:
            assert p.score == pytest.approx(scores[p.asset], rel=1e-12, abs=1e-15)
        status, got, legs = settle(d, market, d.due_ms)
        assert got == pytest.approx(net, rel=1e-12, abs=1e-15)
        assert status == ("hit" if net > 0 else "miss")
        assert len(legs) == 8
        seen.add(status)
    assert seen == {"hit", "miss"}


def test_rank_ignores_future_bars() -> None:
    made = MONDAY
    market = _market(made)
    d = rank(_cfg(), "v", made, market)
    future = {
        a: [b if b.ts_ms < made else Bar(b.ts_ms, 1.0, 9e9, 1e-9, 9e9 * (i + 1)) for b in bs]
        for i, (a, bs) in enumerate(market.items())
    }
    assert rank(_cfg(), "v", made, future) == d


def test_rank_needs_full_history_and_enough_pairs() -> None:
    made = MONDAY
    market = _market(made)
    gap = made - 300 * HOUR_MS

    def holes(k: int) -> dict[str, list[Bar]]:
        return {a: [b for b in bs if b.ts_ms != gap] if i < k else bs
                for i, (a, bs) in enumerate(market.items())}  # fmt: skip

    d = rank(_cfg(), "v", made, holes(12))  # 8 par z pełnymi świecami
    assert d is not None
    assert {p.asset for p in d.picks} == set(ASSETS[12:])  # pary z dziurą poza rankingiem
    assert rank(_cfg(), "v", made, holes(13)) is None  # 7 par: bez decyzji
    with pytest.raises(ValueError, match="chwila decyzji"):
        rank(_cfg(), "v", made + HOUR_MS, market)


def test_ties_keep_legs_disjoint() -> None:
    made = MONDAY
    flat = {a: [Bar(made - (600 - i) * HOUR_MS, 1, 1, 1, 1) for i in range(600)] for a in ASSETS}
    d = rank(_cfg(), "v", made, flat)
    assert d is not None
    longs = {p.asset for p in d.picks if p.side == "long"}
    shorts = {p.asset for p in d.picks if p.side == "short"}
    assert len(longs) == 4
    assert len(shorts) == 4
    assert not longs & shorts


def test_settle_waits_then_voids() -> None:
    made = MONDAY
    market = _market(made, after_h=100)  # okno 168 h niepełne
    d = rank(_cfg(), "v", made, market)
    assert d is not None
    assert settle(d, market, d.due_ms)[0] == "open"
    assert settle(d, market, d.due_ms + DAY_MS - 1)[0] == "open"
    assert settle(d, market, d.due_ms + DAY_MS) == ("void", None, ())


def _stored(outcomes: str, version: str = "v") -> list[StoredDecision]:
    out: list[StoredDecision] = []
    for i, o in enumerate(outcomes):
        status = {"h": "hit", "m": "miss", "v": "void", "o": "open"}[o]
        d = ShadowDecision("momentum_ranking_7d", version, MONDAY + i * 7 * DAY_MS, 168, 0.003, ())
        out.append(StoredDecision(d, i + 1, status, None))
    return out


def _sprt(sprt: Sprt, rows: list[StoredDecision], now: int | None = None) -> Any:
    last = max((x.decision.due_ms for x in rows), default=MONDAY)
    return sprt_state(sprt, rows, now_ms=last if now is None else now, version="v")


def test_sprt_thresholds_by_hand() -> None:
    sprt = load_shadow().sprt
    # potwierdzenie: k trafień z rzędu, k · ln(1,2) ≥ ln(57) → k = 23 (α = 0,05 / 3)
    a = 0.05 / 3
    k = math.ceil(math.log(0.95 / a) / math.log(0.6 / 0.5))
    assert k == 23
    assert _sprt(sprt, _stored("h" * 22)).status == "obserwacja"
    s = _sprt(sprt, _stored("h" * 23 + "m" * 30))
    assert (s.status, s.weeks, s.hits) == ("potwierdzona", 53, 23)
    assert s.decided_ms == MONDAY + 22 * 7 * DAY_MS
    # odrzucenie: m pudeł z rzędu, m · ln(0,8) ≤ ln(0,05 / (1 − α)) → m = 14
    m = math.ceil(math.log(0.05 / (1 - a)) / math.log(0.4 / 0.5))
    assert m == 14
    assert _sprt(sprt, _stored("m" * 13)).status == "obserwacja"
    assert _sprt(sprt, _stored("m" * 14 + "h" * 40)).status == "odrzucona"
    # void liczony jak pudło, open pomijany
    assert _sprt(sprt, _stored("v" * 14)).status == "odrzucona"
    s = _sprt(sprt, _stored("h" + "o"))
    assert (s.weeks, s.hits) == (1, 1)  # decyzje w toku (przed terminem + doba) pominięte


def test_unsettled_decision_counts_as_void_a_day_after_due() -> None:
    """Recenzja S16, W2: decyzji, której nikt nie rozliczył, nie da się ukryć przed testem."""
    sprt = load_shadow().sprt
    rows = _stored("o")
    due = rows[0].decision.due_ms
    assert _sprt(sprt, rows, due + DAY_MS - 1).weeks == 0
    s = _sprt(sprt, rows, due + DAY_MS)
    assert (s.weeks, s.void, s.hits) == (1, 1, 0)
    assert outcome(rows[0], due + DAY_MS) == "void"
    # inna wersja preregistracji to inna hipoteza: poza testem (recenzja S16, D2)
    other = _stored("h" * 20, version="cien-2099-01-01")
    assert _sprt(sprt, other + _stored("m")).weeks == 1


def test_sprt_property_against_running_sum() -> None:
    sprt = Sprt(0.5, 0.6, 0.025, 0.05)
    rng = random.Random(7)
    for _ in range(300):
        seq = "".join(rng.choice("hhmv") for _ in range(rng.randint(0, 80)))
        s = 0.0
        want = "obserwacja"
        for c in seq:
            s += math.log(1.2) if c == "h" else math.log(0.8)
            if s >= math.log(38):
                want = "potwierdzona"
                break
            if s <= math.log(0.05 / 0.975):
                want = "odrzucona"
                break
        assert _sprt(sprt, _stored(seq)).status == want


class _Source:
    def __init__(self, market: dict[str, list[Bar]]) -> None:
        self.market = market
        self.calls = 0

    def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]:
        self.calls += 1
        return [
            b for b in self.market.get(asset, []) if since_ms <= b.ts_ms and b.ts_ms + HOUR_MS
            <= until_ms
        ]  # fmt: skip


def test_job_records_on_monday_and_settles_after_a_week() -> None:
    made = MONDAY
    market = _market(made)
    store = InMemoryShadowStore()
    job = ShadowJob(load_shadow(), store, _Source(market), ASSETS, quote="USDT")
    assert not job.run(made - HOUR_MS).recorded  # niedziela 23:00
    r = job.run(made + 5 * 60_000)
    assert r.recorded
    assert r.skipped == []
    assert not job.run(made + 10 * 60_000).recorded  # drugi zapis tej decyzji: nic
    d = store.rows[0].decision
    assert d == rank(_cfg(), load_shadow().version, made, market)
    assert job.run(d.due_ms - HOUR_MS).settled == 0
    r = job.run(d.due_ms + 2 * 60_000)
    assert r.settled == 1
    assert r.state is not None
    assert r.state.weeks == 1
    _, net, legs = settle(d, market, d.due_ms)
    assert store.rows[0].net == net
    assert store.rows[0].legs == legs


def test_job_writes_only_in_decision_hour_and_retries() -> None:
    made = MONDAY
    market = _market(made)
    late = {a: [b for b in bs if b.ts_ms < made - 2 * HOUR_MS] if i < 13 else bs
            for i, (a, bs) in enumerate(market.items())}  # fmt: skip
    src = _Source(late)
    store = InMemoryShadowStore()
    job = ShadowJob(load_shadow(), store, src, ASSETS, quote="USDT")
    r = job.run(made + 60_000)
    assert not r.recorded
    assert len(r.skipped) == 13
    assert job.retry_due(made + 6 * 60_000)
    src.market = market  # świece dotarły
    assert job.run(made + 6 * 60_000).recorded
    assert not job.retry_due(made + 12 * 60_000)
    store2 = InMemoryShadowStore()
    job2 = ShadowJob(load_shadow(), store2, _Source(market), ASSETS, quote="USDT")
    assert not job2.run(made + 51 * 60_000).recorded  # po 50 min: bez zapisu wstecz
    with pytest.raises(ValueError, match="poza godziną"):
        store2.insert_decision(store.rows[0].decision, now_ms=made + HOUR_MS)


def test_job_stops_after_rejection() -> None:
    store = InMemoryShadowStore()
    for i in range(14):  # 14 pudeł: odrzucona
        d = ShadowDecision(
            "momentum_ranking_7d", load_shadow().version, MONDAY - (20 - i) * 7 * DAY_MS, 168,
            0.003, (),
        )  # fmt: skip
        store.insert_decision(d, now_ms=d.made_ms)
        store.settle_decision(i + 1, "miss", -0.01, ())
    job = ShadowJob(load_shadow(), store, _Source(_market(MONDAY)), ASSETS, quote="USDT")
    r = job.run(MONDAY + 60_000)
    assert r.state is not None
    assert r.state.status == "odrzucona"
    assert not r.recorded
    assert len(store.rows) == 14


def test_inmemory_settled_is_final() -> None:
    store = InMemoryShadowStore()
    d = ShadowDecision("momentum_ranking_7d", "v", MONDAY, 168, 0.003, ())
    assert store.insert_decision(d, now_ms=MONDAY)
    store.settle_decision(1, "hit", 0.01, ())
    with pytest.raises(ValueError, match="rozliczona"):
        store.settle_decision(1, "miss", -0.01, ())


def test_late_candles_wait_then_decide_with_excluded() -> None:
    """Recenzja S16, W3: para bez świecy niedziela 23:00 nie wypada z rankingu, dopóki
    świeca może jeszcze dotrzeć; po `FINAL_AFTER_MS` decyzja zapada bez niej i ją zapisuje."""
    made = MONDAY
    market = _market(made)
    late = dict(market)
    late["A03"] = [b for b in market["A03"] if b.ts_ms < made - HOUR_MS]
    src = _Source(late)
    store = InMemoryShadowStore()
    job = ShadowJob(load_shadow(), store, src, ASSETS, quote="USDT")
    for minute in (5, 10, 35):
        assert not job.run(made + minute * 60_000).recorded
        assert job.retry_due(made + (minute + 5) * 60_000)
    r = job.run(made + FINAL_AFTER_MS)
    assert r.recorded
    assert r.skipped == ["A03"]
    d = store.rows[0].decision
    assert d.excluded == ("A03",)
    assert "A03" not in {p.asset for p in d.picks}
    # świeca dotarła na czas: para w rankingu
    store2 = InMemoryShadowStore()
    src2 = _Source(late)
    job2 = ShadowJob(load_shadow(), store2, src2, ASSETS, quote="USDT")
    assert not job2.run(made + 5 * 60_000).recorded
    src2.market = market
    assert job2.run(made + 10 * 60_000).recorded
    assert store2.rows[0].decision == rank(_cfg(), load_shadow().version, made, market)
    assert store2.rows[0].decision.excluded == ()


class _BrokenSettle(InMemoryShadowStore):
    def settle_decision(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError("baza niedostępna")


def test_settlement_error_does_not_skip_the_decision() -> None:
    """Recenzja S16, D3: błąd rozliczenia nie zabiera zapisu decyzji tego poniedziałku."""
    made = MONDAY + 7 * DAY_MS
    market = _market(MONDAY, after_h=400)
    store = _BrokenSettle()
    old = rank(_cfg(), load_shadow().version, MONDAY, market)
    assert old is not None
    store.insert_decision(old, now_ms=MONDAY)
    job = ShadowJob(load_shadow(), store, _Source(market), ASSETS, quote="USDT")
    r = job.run(made + 60_000)
    assert r.recorded
    assert len(store.rows) == 2


def test_error_during_retry_does_not_spin() -> None:
    """Recenzja S18, W2: wyjątek przy ponowieniu nie może dać ponowienia w każdym obrocie."""
    cfg = load_shadow()
    store = InMemoryShadowStore()
    made = MONDAY

    class _Src:
        calls = 0

        def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]:
            _Src.calls += 1
            if _Src.calls > len(ASSETS):
                raise OSError("baza chwilowo niedostępna")
            return []  # za mało par: ponowienie

    job = ShadowJob(cfg, store, _Src(), ASSETS, quote="USDT")
    job.run(made + 60_000)
    assert job.retry_due(made + 6 * 60_000)
    with pytest.raises(OSError, match="chwilowo"):
        job.run(made + 6 * 60_000)
    assert not job.retry_due(made + 6 * 60_000 + 1_000)
    assert job.retry_due(made + 11 * 60_000)
