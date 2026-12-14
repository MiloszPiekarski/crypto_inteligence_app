"""Zadanie sygnałów workera (E19a, pkt 8; S9, S10): rozliczenie, kandydaci, wybór, zapis
przed faktem, strażnik na żywo."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace

import pytest

from goatcash.signals.api import (
    HOUR_MS,
    MAX_SAME_SIDE,
    Bar,
    BarrierSpec,
    InMemorySignalStore,
    LateWriteError,
    Market,
    ModelPin,
    Plan,
    SignalJob,
    SignalType,
    Status,
    TypesConfig,
    from_plan,
    load_types,
    make_plan,
    market_from_closes,
    parse,
)

T0 = 1_765_000_000_000 // HOUR_MS * HOUR_MS
PAIRS = ("BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "ADA/USDT", "LTC/USDT")


def _enabled() -> TypesConfig:
    doc = {
        "version": "t",
        "source": "t",
        "period": {"from": "2024-01-01", "to": "2026-12-04"},
        "types": [
            {
                "key": "H24_k1",
                "side": side,
                "hours": 24,
                "k": 1.0,
                "walk_forward": {"n": 200, "hit_rate": 0.62, "mean_net": 0.01, "months": 10,
                                 "months_positive": 7, "mean_p": 0.64},
                "status": "testowy",
                "model": {"artifact_id": f"m_{side}", "manifest_sha256": "a" * 64},
            }
            for side in ("long", "short")
        ],
    }  # fmt: skip
    return parse(doc)


class FakePredictor:
    def __init__(self, conf: Mapping[tuple[str, str], float]) -> None:
        self.conf = conf

    def confidences(self, t: SignalType, as_of_ms: int) -> Mapping[str, float]:
        return {pair: p for (pair, side), p in self.conf.items() if side == t.side}

    def market(self, as_of_ms: int) -> Mapping[str, Market]:
        return {p: Market(100.0, 0.01) for p in PAIRS}


def _flat(n: int, start: int, price: float = 100.0) -> list[Bar]:
    return [Bar(start + i * HOUR_MS, price, price, price, price) for i in range(n)]


def test_no_enabled_types_no_candidates_even_with_confident_model() -> None:
    """Stan po S0: typy wyłączone, więc nawet pewność 0,99 nie daje sygnału."""
    store = InMemorySignalStore()
    job = SignalJob(store, load_types(), FakePredictor({("BTC/USDT", "long"): 0.99}), quote="USDT")
    res = job.run(T0 + 10 * 60_000)
    assert (res.candidates, res.written) == (0, 0)
    assert set(res.statuses.values()) == {"wyłączony"}


def test_candidates_only_above_owner_floor_and_limits() -> None:
    conf = {
        ("BTC/USDT", "long"): 0.75,
        ("ETH/USDT", "long"): 0.70,
        ("SOL/USDT", "long"): 0.65,
        ("XRP/USDT", "long"): 0.64,
        ("LTC/USDT", "long"): 0.62,  # czwarty long: limit 3 w tym samym kierunku
        ("ADA/USDT", "long"): 0.59,  # poniżej 0,60: nigdy
        ("BTC/USDT", "short"): 0.80,  # ta sama para co long: jedna transakcja na parę
    }
    store = InMemorySignalStore()
    job = SignalJob(store, _enabled(), FakePredictor(conf), quote="USDT")
    res = job.run(T0 + 10 * 60_000)
    rows = store.current()
    assert res.candidates == 6
    assert res.written == len(rows) == 4
    assert {(r.asset, r.side) for r in rows} == {
        ("BTC", "short"),
        ("ETH", "long"),
        ("SOL", "long"),
        ("XRP", "long"),
    }
    assert all(r.confidence >= 0.6 and r.expected_net > 0 for r in rows)
    assert all(r.as_of_ms == T0 for r in rows)
    assert sum(1 for r in rows if r.side == "long") <= MAX_SAME_SIDE
    # ponowny przebieg: pary z otwartym sygnałem pominięte, a limit 3 longów liczy otwarte
    # (LTC nie wchodzi jako czwarty long)
    again = job.run(T0 + 20 * 60_000)
    assert again.written == 0


def test_settlement_updates_and_closes() -> None:
    plan = make_plan(
        "BTC/USDT", "long", BarrierSpec(24, 1.0), as_of_ms=T0, price=100.0, sigma_h=0.01,
        confidence=0.7,
    )  # fmt: skip
    assert isinstance(plan, Plan)
    stored = from_plan(plan, quote="USDT", model_version="m", type_status="testowy", now_ms=T0)
    bars = [*_flat(3, T0), Bar(T0 + 3 * HOUR_MS, 100.0, plan.target1 * 1.001, 99.9, 101.0)]
    store = InMemorySignalStore({("BTC", "USDT"): bars})
    assert store.insert(stored, now_ms=T0)
    job = SignalJob(store, load_types(), None, quote="USDT")
    res = job.run(T0 + 5 * HOUR_MS)
    (row,) = store.rows.values()
    assert res.settled == 1
    assert row.status == "closed_tp"
    assert row.entry_price == pytest.approx(100.0)
    assert row.net == pytest.approx(math.log(plan.target1 / 100.0) - 0.003)
    assert job.run(T0 + 6 * HOUR_MS).settled == 0  # zamknięty: bez zmian


def test_write_after_the_fact_is_rejected() -> None:
    plan = make_plan(
        "BTC/USDT", "short", BarrierSpec(24, 1.0), as_of_ms=T0, price=100.0, sigma_h=0.01,
        confidence=0.7,
    )  # fmt: skip
    assert isinstance(plan, Plan)
    with pytest.raises(LateWriteError):
        from_plan(plan, quote="USDT", model_version="m", type_status="t", now_ms=T0 + 2 * HOUR_MS)
    with pytest.raises(LateWriteError):
        from_plan(plan, quote="USDT", model_version="m", type_status="t", now_ms=T0 - 1)
    ok = from_plan(plan, quote="USDT", model_version="m", type_status="t", now_ms=T0)
    store = InMemorySignalStore()
    with pytest.raises(LateWriteError):
        store.insert(ok, now_ms=T0 + 2 * HOUR_MS)
    assert store.insert(ok, now_ms=T0)
    assert not store.insert(replace(ok, public_id="x"), now_ms=T0)  # idempotencja klucza


def test_live_governor_disables_type_after_bad_window() -> None:
    """30 rozliczonych na stopie: typ z dobrym walk-forward przechodzi na „wyłączony”."""
    cfg = _enabled()
    store = InMemorySignalStore()
    t = cfg.types[0]
    for i in range(30):
        plan = make_plan(
            f"P{i}/USDT", t.side, t.spec, as_of_ms=T0 + i * HOUR_MS, price=100.0, sigma_h=0.01,
            confidence=0.7,
        )  # fmt: skip
        assert isinstance(plan, Plan)
        s = from_plan(plan, quote="USDT", model_version="m", type_status="testowy",
                      now_ms=plan.as_of_ms)  # fmt: skip
        store.rows[s.public_id] = replace(
            s, status="closed_sl", entry_ms=s.as_of_ms, entry_price=100.0,
            exit_ms=s.as_of_ms + HOUR_MS, exit_price=s.stop, net=-0.02,
        )  # fmt: skip
    job = SignalJob(store, cfg, FakePredictor({("BTC/USDT", "long"): 0.9}), quote="USDT")
    statuses = job.statuses()
    assert statuses[(t.key, "long")] is Status.DISABLED
    assert statuses[(t.key, "short")] is Status.TEST
    res = job.run(T0 + 40 * HOUR_MS + 10 * 60_000)
    assert res.written == 0


def test_market_from_closes() -> None:
    assert market_from_closes([100.0] * 100) is None  # za mało świec
    closes = [100.0 * math.exp(0.01 * ((-1) ** i)) for i in range(200)]
    m = market_from_closes(closes)
    assert m is not None
    assert m.price == closes[-1]
    assert m.sigma_h > 0
    assert market_from_closes([*closes[:-1], math.nan]) is None
    hour = 3_600_000
    ts = [i * hour for i in range(200)]
    assert market_from_closes(closes, ts) == m  # ciągłe świece: jak bez czasu
    gap = [*ts[:150], *(t + 5 * hour for t in ts[150:])]  # luka 5 h w oknie σ (audyt D6)
    assert market_from_closes(closes, gap) is None
    old_gap = [*ts[:20], *(t + 5 * hour for t in ts[20:])]  # luka przed oknem 168 zwrotów
    assert market_from_closes(closes, old_gap) == m


def test_types_model_pin_type() -> None:
    assert _enabled().types[0].model == ModelPin("m_long", "a" * 64)


def test_stuck_signal_expires_a_day_after_close_by() -> None:
    p = make_plan(
        "BTC/USDT", "long", BarrierSpec(24, 1.0), as_of_ms=T0, price=100.0, sigma_h=0.01,
        confidence=0.7,
    )  # fmt: skip
    assert isinstance(p, Plan)
    s = from_plan(p, quote="USDT", model_version="m", type_status="testowy", now_ms=T0)
    store = InMemorySignalStore({("BTC", "USDT"): [Bar(T0, 100.0, 100.0, 99.9, 100.0)]})
    assert store.insert(s, now_ms=T0)
    job = SignalJob(store, load_types(), None, quote="USDT")
    job.run(T0 + 30 * HOUR_MS)  # luka, termin minął, ale mniej niż doba
    assert next(iter(store.rows.values())).status == "open"
    res = job.run(s.close_by_ms + 24 * HOUR_MS)
    (row,) = store.rows.values()
    assert row.status == "closed_time"
    assert res.changed == [row]
    assert store.unsettled() == []  # para i limit kierunku wolne
