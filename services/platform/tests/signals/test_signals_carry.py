"""Carry (krok S9, decyzja S25): cechy bez zaglądania w przyszłość, etykieta i rozliczenie
= niezależne przeliczenie, polityka zadania workera (decyzja co 8 h, jedna para naraz,
najwyżej 3 otwarte, pewność ≥ 0,60, zapis przed faktem), rozliczenie i unieważnienie,
konfiguracja z przypiętym modelem."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.signals.api import (
    CARRY_COST,
    CARRY_FEATURES,
    CarryJob,
    InMemoryCarryStore,
    StoredCarry,
    carry_labels,
    carry_panel,
    load_carry,
    settle_carry,
)

HOUR = 3_600_000
DAY = 24 * HOUR
T0 = 1_764_547_200_000  # pełna doba UTC
BASES = ("BTC", "ETH", "SOL", "XRP", "ADA")


def _data(days: int, seed: int = 1) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    rng = np.random.default_rng(seed)
    hours = days * 24
    f: list[pl.DataFrame] = []
    p: list[pl.DataFrame] = []
    c: list[pl.DataFrame] = []
    for k, base in enumerate(BASES):
        ft = T0 + np.arange(0, hours, 8) * HOUR
        rate = rng.normal(1e-4 * (k + 1), 1e-4, ft.shape[0])
        f.append(pl.DataFrame({"base": base, "ts": ft, "funding": rate}))
        ts = T0 + np.arange(hours) * HOUR
        p.append(pl.DataFrame({"base": base, "ts": ts, "close": rng.normal(2e-4, 3e-4, hours)}))
        price = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, hours)))
        c.append(pl.DataFrame({"base": base, "ts": ts, "close": price}))
    return pl.concat(f), pl.concat(p), pl.concat(c)


@pytest.mark.parametrize("cut_days", [35, 50])
def test_features_point_in_time(cut_days: int) -> None:
    """Cechy w chwili t z pełnych danych = z danych obciętych do tego, co było znane w t."""
    f, p, c = _data(60)
    cut = T0 + cut_days * DAY
    as_ofs = [cut - 16 * HOUR, cut - 8 * HOUR, cut]
    full = carry_panel(BASES, as_ofs, f, p, c).sort("base", "as_of")
    part = carry_panel(
        BASES,
        as_ofs,
        f.filter(pl.col("ts") <= cut),
        p.filter(pl.col("ts") + HOUR <= cut),
        c.filter(pl.col("ts") + HOUR <= cut),
    ).sort("base", "as_of")
    for col in CARRY_FEATURES:
        np.testing.assert_allclose(
            full[col].to_numpy(), part[col].to_numpy(), equal_nan=True, err_msg=col
        )
    assert part["fr_7d"].is_not_null().all()


def test_feature_reference_values() -> None:
    f, p, c = _data(45)
    t = T0 + 40 * DAY
    row = carry_panel(BASES, [t], f, p, c).filter(pl.col("base") == "ETH").row(0, named=True)
    fe = f.filter(pl.col("base") == "ETH")
    assert row["fr_last"] == pytest.approx(fe.filter(pl.col("ts") <= t)["funding"][-1])
    week = fe.filter((pl.col("ts") > t - 7 * DAY) & (pl.col("ts") <= t))["funding"].sum()
    assert row["fr_7d"] == pytest.approx(week, abs=1e-15)
    pe = p.filter(pl.col("base") == "ETH")
    assert row["prem"] == pytest.approx(pe.filter(pl.col("ts") == t - HOUR)["close"][0])
    ce = c.filter(pl.col("base") == "ETH")
    c_now = ce.filter(pl.col("ts") == t - HOUR)["close"][0]
    c_24 = ce.filter(pl.col("ts") == t - 25 * HOUR)["close"][0]
    assert row["ret_24h"] == pytest.approx(math.log(c_now / c_24), abs=1e-12)
    # ranga przekrojowa: ETH ma średnio 2× wyższy funding niż BTC
    assert 0 < row["xs_fr_7d"] <= 1


def test_label_and_settlement_equal_manual() -> None:
    f, p, _ = _data(30)
    t = T0 + 10 * DAY
    lab = carry_labels(["SOL"], [t], f, p).row(0, named=True)
    fs = f.filter(pl.col("base") == "SOL")
    ps = p.filter(pl.col("base") == "SOL")
    exit_ = t + 168 * HOUR
    fsum = fs.filter((pl.col("ts") > t) & (pl.col("ts") <= exit_))["funding"].sum()
    p_in = ps.filter(pl.col("ts") == t - HOUR)["close"][0]
    p_out = ps.filter(pl.col("ts") == exit_ - HOUR)["close"][0]
    want = fsum + (p_in - p_out) - CARRY_COST
    assert lab["net"] == pytest.approx(want, abs=1e-15)
    assert lab["known"] == exit_
    done = settle_carry(t, 168, p_in, fs, ps)
    assert done is not None
    assert done[2] == pytest.approx(want, abs=1e-15)
    # bez danych do chwili wyjścia: rozliczenie czeka
    assert settle_carry(t, 168, p_in, fs.filter(pl.col("ts") < exit_), ps) is None


class FakeData:
    def __init__(self, f: pl.DataFrame, p: pl.DataFrame, c: pl.DataFrame) -> None:
        self.frames = {"funding": f, "premium": p, "closes": c}

    def series(self, kind: str, bases: Sequence[str], since_ms: int, until_ms: int) -> pl.DataFrame:
        d = self.frames[kind]
        return d.filter(
            pl.col("base").is_in(list(bases)) & pl.col("ts").is_between(since_ms, until_ms)
        )


class FakeModel:
    feature_names = CARRY_FEATURES

    def __init__(self, p: dict[str, float]) -> None:
        self.p = p
        self.order: list[str] = []

    def predict(self, x: np.ndarray) -> np.ndarray:
        return np.array([self.p[b] for b in self.order])


def _fresh() -> Any:
    """Konfiguracja z przewagą także w ostatnim roku (testy polityki; prawdziwa jest wyłączona)."""
    cfg, _ = load_carry()
    good = {"n": 20, "hit_rate": 0.8, "mean_net": 0.001}
    trained = datetime.fromtimestamp((T0 + 30 * DAY) / 1000, UTC)  # świeży w chwilach testów
    return replace(cfg, recent=good, entry_1h_recent=good, entry_1h=cfg.walk_forward,
                   trained_at=trained)  # fmt: skip


def _job(p: dict[str, float]) -> tuple[CarryJob, InMemoryCarryStore, Any]:
    f, prem, c = _data(60)
    cfg = _fresh()
    model = FakeModel(p)
    model.order = sorted(BASES)  # carry_panel: kolejność par z listy wejściowej
    store = InMemoryCarryStore()
    job = CarryJob(store, FakeData(f, prem, c), cfg, model, sorted(BASES), quote="USDT")  # type: ignore[arg-type]
    return job, store, (f, prem, c)


def test_job_decides_every_eight_hours_with_production_policy() -> None:
    p = {"ADA": 0.95, "BTC": 0.62, "ETH": 0.9, "SOL": 0.55, "XRP": 0.8}
    job, store, _ = _job(p)
    t = T0 + 40 * DAY  # 00:00 UTC
    assert job.run(t + 3 * HOUR).written == 0  # 03:00: nie godzina decyzji
    res = job.run(t + 5 * 60_000)  # 00:05
    assert res.written == 3  # najwyżej 3 otwarte, pierwszeństwo wyższej pewności
    assert sorted(s.asset for s in store.open()) == ["ADA", "ETH", "XRP"]
    assert all(s.confidence >= 0.6 and s.expected_net > 0 for s in store.open())
    assert all(s.type_status == "testowy" for s in store.open())
    assert job.run(t + 8 * HOUR + 60_000).written == 0  # wszystkie miejsca zajęte
    # ta sama decyzja drugi raz: idempotencja
    assert job.run(t + 5 * 60_000).written == 0


def test_job_settles_at_close_by_and_invalidates_stale() -> None:
    job, store, (f, prem, _) = _job(dict.fromkeys(BASES, 0.9))
    t = T0 + 30 * DAY
    job.run(t + 60_000)
    opened = store.open()
    assert len(opened) == 3
    res = job.run(t + 168 * HOUR + 60_000)
    assert res.settled == 3
    for s in store.history(10):
        if s.status == "closed":
            fs = f.filter(pl.col("base") == s.asset)
            ps = prem.filter(pl.col("base") == s.asset)
            want = settle_carry(s.as_of_ms, s.hours, s.premium_entry, fs, ps)
            assert want is not None
            assert s.net == pytest.approx(want[2], abs=1e-15)
    # sygnał bez danych po terminie: unieważniony dobę po terminie
    job2, store2, _ = _job(dict.fromkeys(BASES, 0.9))
    job2.data.frames["funding"] = job2.data.frames["funding"].filter(pl.col("ts") < t + DAY)  # type: ignore[attr-defined]
    job2.run(t + 60_000)
    first = {s.public_id for s in store2.open()}
    assert job2.run(t + 168 * HOUR + 60_000).settled == 0
    assert job2.run(t + 192 * HOUR + 60_000).settled == 3
    assert {s.status for s in store2.history(10) if s.public_id in first} == {"invalidated"}


def test_store_rejects_late_low_confidence_and_closed_changes() -> None:
    store = InMemoryCarryStore()
    c = StoredCarry(public_id="a", asset="BTC", quote="USDT", exchange="bybit", model_version="m",
                    type_status="testowy", as_of_ms=T0, hours=168, confidence=0.7,
                    expected_net=0.001, price=100.0, premium_entry=0.0001)  # fmt: skip
    with pytest.raises(ValueError, match="po fakcie"):
        store.insert(c, now_ms=T0 + 2 * HOUR)
    with pytest.raises(ValueError, match="0,60"):
        store.insert(replace(c, confidence=0.55), now_ms=T0)
    assert store.insert(c, now_ms=T0 + 60_000)
    assert not store.insert(replace(c, public_id="b"), now_ms=T0 + 60_000)  # ten sam klucz
    store.settle("a", 0.001, 0.0, 0.0008, T0 + 168 * HOUR)
    with pytest.raises(ValueError, match="niezmienne"):
        store.invalidate("a", T0 + 200 * HOUR)


def test_config_pins_model_and_status_from_governor() -> None:
    cfg, model = load_carry()
    assert cfg.walk_forward.n >= 30
    assert tuple(model.feature_names) == CARRY_FEATURES
    text = files("goatcash.signals").joinpath("config/carry/carry.json").read_text("utf-8")
    raw = json.loads(text)
    assert raw["model"]["manifest_sha256"] == cfg.manifest_sha256
    assert raw["cost"] == pytest.approx(CARRY_COST)
    # Recenzja S9, B1: funding w 2025–2026 bliski zera, w ostatnim roku testu 0 sygnałów;
    # typ wyłączony mimo dobrego wyniku całego testu (świeżość przewagi)
    assert cfg.recent["n"] < 10
    assert not cfg.fresh
    assert cfg.live_status([], now_ms=cfg.trained_ms).value == "wyłączony"
    assert raw["status"] == "wyłączony"
    fresh = _fresh()
    assert fresh.live_status([], now_ms=fresh.trained_ms).value == "testowy"
    # S11 (recenzja S9, W3; recenzja S11, B1): te same sygnały przy wejściu godzinę po
    # decyzji: słabsze (raport S11), strażnik tego wariantu też by typ wyłączył
    assert cfg.entry_1h.n == cfg.walk_forward.n
    assert cfg.entry_1h.hit_rate < cfg.walk_forward.hit_rate
    assert not cfg.fresh_1h
    assert raw["features_version"] == "2026-12-15"


def test_disabled_type_writes_nothing() -> None:
    f, prem, c = _data(60)
    cfg, _ = load_carry()
    model = FakeModel(dict.fromkeys(BASES, 0.99))
    model.order = sorted(BASES)
    store = InMemoryCarryStore()
    job = CarryJob(store, FakeData(f, prem, c), cfg, model, sorted(BASES), quote="USDT")  # type: ignore[arg-type]
    assert job.run(T0 + 40 * DAY + 60_000).written == 0


def test_decision_needs_fresh_data() -> None:
    """Recenzja S9, W6: w godzinie decyzji funding z rozliczenia w chwili decyzji i świece
    zamknięte w `as_of`; bez nich u większości par błąd (ponowienie kroku), u pojedynczej
    pary pominięcie zamiast cech z poprzedniego rozliczenia."""
    t = T0 + 40 * DAY  # 00:00 UTC, rozliczenie fundingu
    f, prem, c = _data(60)
    model = FakeModel(dict.fromkeys(BASES, 0.9))
    model.order = sorted(BASES)
    # funding z chwili decyzji jeszcze niezapisany u wszystkich par: wyjątek, nic nie zapisane
    store = InMemoryCarryStore()
    stale = FakeData(f.filter(pl.col("ts") < t), prem, c)
    job = CarryJob(store, stale, _fresh(), model, sorted(BASES), quote="USDT")  # type: ignore[arg-type]
    res = job.run(t + 5 * 60_000)
    assert res.stale is not None  # worker ponawia krok
    assert res.written == 0
    assert store.open() == []
    assert res.stale is not None
    assert "świeże dane 0 z" in res.stale
    # brak świeżej premii tylko u ADA: ADA pominięta, reszta decyduje normalnie
    store = InMemoryCarryStore()
    one = FakeData(f, prem.filter(~((pl.col("base") == "ADA") & (pl.col("ts") == t - HOUR))), c)
    job = CarryJob(store, one, _fresh(), model, sorted(BASES), quote="USDT")  # type: ignore[arg-type]
    assert job.run(t + 5 * 60_000).written == 3
    assert "ADA" not in {s.asset for s in store.open()}


def test_deployed_model_can_reach_threshold_or_type_is_disabled() -> None:
    """Recenzja S9, B1: model, którego kalibracja nie sięga 60%, nigdy nie da sygnału; wtedy typ
    musi być wyłączony (strona nie może obiecywać, że sygnał „czeka”)."""
    cfg, _ = load_carry()
    cal = json.loads(
        files("goatcash.signals").joinpath("config/carry/model/calibration.json").read_text("utf-8")
    )
    assert max(cal["y"]) >= 0.6 or cfg.live_status([], now_ms=cfg.trained_ms).value == "wyłączony"
