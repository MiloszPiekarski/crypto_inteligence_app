"""API sygnałów (E19a, pkt 9; G19a): plan albo „Brak sygnału”, dziennik, `disclaimer`."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from api_data import clock, reader, signal_rows, signals
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.http_api.app import create_app
from goatcash.http_api.signals import NO_SIGNAL_NOW, next_check, no_edge
from goatcash.marketdata.api import asset_public_id
from goatcash.signals.api import load_types, parse

CLIENT = TestClient(create_app(reader(), signal_reader=signals(), clock=clock))


def get(url: str, client: TestClient = CLIENT, **params: Any) -> tuple[int, Any]:
    r = cast(Response, client.get(url, params=params))  # pyright: ignore[reportUnknownMemberType]
    return r.status_code, r.json()


def test_signals_now_lists_active_and_types_after_s0() -> None:
    code, body = get("/v1/signals")
    assert code == 200
    assert [s["asset"] for s in body["signals"]] == ["BTC"]
    assert body["signals"][0]["confidence"] >= 0.6
    assert body["enabled_types"] == 0  # stan po S0: wszystkie typy wyłączone
    assert body["note"] == no_edge(load_types())
    cfg = load_types()
    assert cfg.period_from is not None
    assert cfg.period_to is not None
    # okres z types.json (raport z polityką z produkcji), nie „od 2023 r.” wpisane na sztywno
    assert f"od 01.01.2024 do {cfg.period_to:%d.%m.%Y}" in body["note"]
    assert (body["walk_forward_from"], body["walk_forward_to"]) == (
        cfg.period_from.isoformat(),
        cfg.period_to.isoformat(),
    )
    assert body["min_signals"] == 30
    assert {t["status"] for t in body["types"]} == {"wyłączony"}
    # każdy typ wyłączony ma co najmniej jeden powód ze strażnika i średnią pewność
    assert all(t["disabled_reasons"] for t in body["types"])
    assert all(0.6 <= t["walk_forward_mean_p"] <= 1 for t in body["types"])
    assert "porad" in body["disclaimer"]


def test_history_totals_equal_manual_sum() -> None:
    code, body = get("/v1/signals/history", limit=10)
    assert code == 200
    closed = [s for s in signal_rows() if s.net is not None]
    assert body["settled"] == len(closed) == 2
    assert body["hits"] == 1
    assert body["hit_rate"] == 0.5
    assert abs(body["total_net"] - sum(s.net or 0 for s in closed)) < 1e-12
    assert len(body["signals"]) == 3
    first = min(s.as_of_ms for s in closed)
    assert body["first_settled_at"] == datetime.fromtimestamp(
        first / 1000, UTC
    ).isoformat().replace("+00:00", "Z")
    assert body["signals"][0]["recorded_at"] is not None
    assert body["disclaimer"]


def test_asset_signal_plan_and_no_signal_reason() -> None:
    code, btc = get(f"/v1/assets/{asset_public_id('BTC')}/signal")
    assert code == 200
    assert btc["signal"]["side"] == "long"
    assert btc["reason"] is None
    info = btc["signal_type_info"]  # typ sygnału z types.json (S0): wynik testu i status
    assert (info["signal_type"], info["side"], info["status"]) == ("H24_k1", "long", "wyłączony")
    s = btc["signal"]
    assert s["stop"] < s["entry_low"] <= s["entry_high"] <= s["target1"] < s["target2"]
    code, eth = get(f"/v1/assets/{asset_public_id('ETH')}/signal")
    assert code == 200
    assert eth["signal"] is None
    assert eth["reason"] == no_edge(load_types())
    assert eth["last_closed"]["status"] == "closed_tp"
    code, _ = get(f"/v1/assets/{asset_public_id('NOPE')}/signal")
    assert code == 404


def test_reason_when_types_enabled_but_no_signal_now() -> None:
    app = create_app(reader(), signal_reader=signals(), clock=clock)
    app.state.signal_types = parse(
        {
            "version": "t",
            "source": "t",
            "period": {"from": "2024-01-01", "to": "2026-12-04"},
            "types": [
                {
                    "key": "H24_k1", "side": "long", "hours": 24, "k": 1.0,
                    "walk_forward": {"n": 200, "hit_rate": 0.62, "mean_net": 0.01, "mean_p": 0.64,
                                     "months": 10, "months_positive": 7},
                    "status": "testowy",
                    "model": {"artifact_id": "m", "manifest_sha256": "a" * 64},
                }
            ],
        }
    )  # fmt: skip
    code, eth = get(f"/v1/assets/{asset_public_id('ETH')}/signal", TestClient(app))
    assert code == 200
    assert eth["enabled_types"] == 1
    assert eth["reason"] == NO_SIGNAL_NOW


def test_signals_without_reader_are_503() -> None:
    client = TestClient(create_app(reader(), clock=clock))
    assert get("/v1/signals", client)[0] == 503


def test_next_check_is_five_minutes_after_the_hour() -> None:
    assert next_check(datetime(2026, 12, 13, 10, 3, tzinfo=UTC)) == datetime(
        2026, 12, 13, 10, 5, tzinfo=UTC
    )
    assert next_check(datetime(2026, 12, 13, 10, 5, tzinfo=UTC)) == datetime(
        2026, 12, 13, 11, 5, tzinfo=UTC
    )


def test_carry_signal_type_and_asset_plan() -> None:
    """S9 (decyzja S25): otwarty sygnał carry w `/signals`, w sygnale waluty i w dzienniku;
    typ carry z wynikiem walk-forward i statusem strażnika (testowy)."""
    from goatcash.http_api.signals import CARRY_NOTE  # noqa: PLC0415
    from goatcash.signals.api import InMemoryCarryStore, StoredCarry, load_carry  # noqa: PLC0415

    now_ms = int(clock().timestamp() * 1000) // 3_600_000 * 3_600_000
    store = InMemoryCarryStore()
    c = StoredCarry(public_id="01a24613-4e00-7fe9-9d3a-299511a2fd6f", asset="BTC", quote="USDT",
                    exchange="bybit", model_version="carry_168h_x", type_status="testowy",
                    as_of_ms=now_ms, hours=168, confidence=0.84, expected_net=0.0013,
                    price=100_000.0, premium_entry=0.0002)  # fmt: skip
    assert store.insert(c, now_ms=now_ms + 60_000)
    app = create_app(reader(), signal_reader=signals(), carry_reader=store, clock=clock)
    cfg, _ = load_carry()
    # prawdziwa konfiguracja: wyłączona (brak przewagi w ostatnim roku) z powodem
    code, off = get("/v1/signals", TestClient(app))
    assert off["carry_type"]["status"] == "wyłączony"
    assert "brak_przewagi_w_ostatnim_roku" in off["carry_type"]["disabled_reasons"]
    assert off["enabled_types"] == 0
    assert CARRY_NOTE not in off["note"]
    assert [y["year"] for y in off["carry_type"]["by_year"]] == sorted(int(y) for y in cfg.by_year)
    # konfiguracja ze świeżą przewagą (sprawdzenie ścieżki z włączonym typem)
    good = {"n": 20, "hit_rate": 0.8, "mean_net": 0.001}
    app.state.carry_cfg = replace(
        cfg, recent=good, entry_1h_recent=good, entry_1h=cfg.walk_forward,
        trained_at=clock() - timedelta(days=1),
    )  # fmt: skip
    client = TestClient(app)
    code, body = get("/v1/signals", client)
    assert code == 200
    assert [x["asset"] for x in body["carry"]] == ["BTC"]
    assert body["carry"][0]["confidence"] >= 0.6
    t = body["carry_type"]
    assert t["status"] == "testowy"
    assert t["walk_forward_n"] == cfg.walk_forward.n
    assert t["walk_forward_hit_rate"] >= 0.6
    assert t["disabled_reasons"] == []
    assert body["enabled_types"] == 1  # carry; typy kierunku wyłączone
    assert CARRY_NOTE in body["note"]
    assert "Brak sygnału kierunku" in body["note"]
    code, btc = get(f"/v1/assets/{asset_public_id('BTC')}/signal", client)
    assert btc["carry"]["signal_id"] == c.public_id
    code, eth = get(f"/v1/assets/{asset_public_id('ETH')}/signal", client)
    assert eth["carry"] is None
    code, hist = get("/v1/signals/history", client, limit=10)
    assert [x["status"] for x in hist["carry"]] == ["open"]


class _BrokenQuarterly:
    def latest(self, quote: str, exchange: str, since_ms: int) -> list[Any]:
        raise RuntimeError("baza niedostępna")


def test_quarterly_plans_in_signals_and_asset() -> None:
    """S12a: plany kontraktów kwartalnych w `/v1/signals` i na stronie waluty (tylko jej
    kontrakty), wyliczone `quarterly_views` z najnowszych cen; błąd odczytu: pusta lista, reszta
    odpowiedzi działa; bez czytnika: pusta lista."""
    from goatcash.signals.api import (  # noqa: PLC0415
        InMemoryQuarterlyReader,
        QuarterlyRow,
        load_quarterly,
        quarterly_views,
    )

    now = clock()
    now_ms = int(now.timestamp() * 1000)
    h = 3_600_000
    ts = now_ms // h * h - h
    rows = [
        QuarterlyRow("BTC", "BTCUSDT_270326", ts + h + 90 * 86_400_000, ts, 100_000.0, 102_000.0),
        QuarterlyRow("ETH", "ETHUSDT_270326", ts + h + 90 * 86_400_000, ts, 3_000.0, 3_003.0),
    ]
    app = create_app(
        reader(), signal_reader=signals(), quarterly_reader=InMemoryQuarterlyReader(rows),
        clock=clock,
    )  # fmt: skip
    client = TestClient(app)
    code, body = get("/v1/signals", client)
    assert code == 200
    q = {x["contract"]: x for x in body["quarterly"]}
    want = {v.contract: v for v in quarterly_views(load_quarterly(), rows, now_ms)}
    assert set(q) == set(want) == {"BTCUSDT_270326", "ETHUSDT_270326"}
    assert q["BTCUSDT_270326"]["signal"] is True  # 2% na 90 dni po kosztach: ok. 7% rocznie
    assert q["ETHUSDT_270326"]["signal"] is False
    assert q["ETHUSDT_270326"]["no_signal"] == "ponizej_progu"
    for c, v in want.items():
        assert q[c]["annual"] == pytest.approx(v.annual)
        assert q[c]["test_positive"] == 1.0
    code, body = get(f"/v1/assets/{asset_public_id('BTC')}/signal", client)
    assert code == 200
    assert [x["contract"] for x in body["quarterly"]] == ["BTCUSDT_270326"]
    broken = create_app(
        reader(), signal_reader=signals(), quarterly_reader=_BrokenQuarterly(), clock=clock
    )
    code, body = get("/v1/signals", TestClient(broken))
    assert code == 200
    assert body["quarterly"] == []
    code, body = get("/v1/signals")
    assert body["quarterly"] == []


class _ByExchange:
    """Czytnik z wierszami osobno dla giełd; `broken` rzuca błąd dla tej giełdy."""

    def __init__(self, rows: dict[str, list[Any]], broken: str | None = None) -> None:
        self.rows = rows
        self.broken = broken
        self.asked: list[str] = []

    def latest(self, quote: str, exchange: str, since_ms: int) -> list[Any]:
        self.asked.append(exchange)
        if exchange == self.broken:
            raise RuntimeError("baza niedostępna")
        return [r for r in self.rows.get(exchange, []) if r.ts_ms >= since_ms]


def test_quarterly_plans_deribit_inverse_and_isolation() -> None:
    """S25 (decyzja S45): plany Deribit z typem kontraktu `inverse` i wynikiem testu S24;
    błąd odczytu jednej giełdy nie ukrywa planów drugiej."""
    from goatcash.signals.api import QuarterlyRow, load_quarterlies  # noqa: PLC0415

    now = clock()
    now_ms = int(now.timestamp() * 1000)
    h = 3_600_000
    ts = now_ms // h * h - h
    exp = ts + h + 90 * 86_400_000
    rows = {
        "binance": [QuarterlyRow("BTC", "BTCUSDT_270326", exp, ts, 100_000.0, 102_000.0)],
        "deribit": [
            QuarterlyRow("BTC", "BTC-26MAR27", exp, ts, 100_000.0, 102_100.0),
            QuarterlyRow("ETH", "ETH-26MAR27", exp, ts, 3_000.0, 3_003.0),
        ],
    }
    qr = _ByExchange(rows)
    app = create_app(reader(), signal_reader=signals(), quarterly_reader=qr, clock=clock)
    code, body = get("/v1/signals", TestClient(app))
    assert code == 200
    assert sorted(qr.asked) == ["binance", "deribit"]
    q = {x["contract"]: x for x in body["quarterly"]}
    assert set(q) == {"BTCUSDT_270326", "BTC-26MAR27", "ETH-26MAR27"}
    _, der = load_quarterlies()
    d = q["BTC-26MAR27"]
    assert (d["exchange"], d["contract_type"]) == ("deribit", "inverse")
    assert d["locked"] == pytest.approx(0.021 - der.cost)
    assert d["signal"] is True
    assert d["test_entries"] == der.test_entries
    assert d["cost"] == der.cost
    assert q["ETH-26MAR27"]["no_signal"] == "ponizej_progu"
    b = q["BTCUSDT_270326"]
    assert (b["exchange"], b["contract_type"]) == ("binance", "linear")
    code, body = get(f"/v1/assets/{asset_public_id('ETH')}/signal", TestClient(app))
    assert [x["contract"] for x in body["quarterly"]] == ["ETH-26MAR27"]
    # Deribit niedostępny: Binance dalej w odpowiedzi
    broken = _ByExchange(rows, broken="deribit")
    app = create_app(reader(), signal_reader=signals(), quarterly_reader=broken, clock=clock)
    code, body = get("/v1/signals", TestClient(app))
    assert code == 200
    assert [x["contract"] for x in body["quarterly"]] == ["BTCUSDT_270326"]


def test_carry_type_from_latest_weekly_training() -> None:
    """S11 (decyzja S30): typ carry z nowszego z modeli (pakiet albo ostatni trening w bazie),
    z datą treningu; bez treningu przez 2 tygodnie wyłączony z powodem; błąd odczytu bazy =
    konfiguracja z pakietu."""
    import copy  # noqa: PLC0415
    import json  # noqa: PLC0415
    from importlib.resources import files  # noqa: PLC0415

    from goatcash.signals._impl.carry_train import carry_status  # noqa: PLC0415
    from goatcash.signals._impl.governor import Backtest  # noqa: PLC0415
    from goatcash.signals.api import InMemoryCarryStore, StoredCarryModel  # noqa: PLC0415

    raw = files("goatcash.signals").joinpath("config/carry/carry.json").read_text("utf-8")
    doc = copy.deepcopy(json.loads(raw))
    good = {"n": 20, "hit_rate": 0.8, "mean_net": 0.001}
    trained = clock() - timedelta(days=1)  # zegar testów: 14.01.2026, pakiet jest „z przyszłości”
    doc["trained_at"] = trained.isoformat()
    doc["recent_365d"] = good
    doc["entry_1h"]["recent_365d"] = good
    doc["entry_1h"]["walk_forward"] = doc["walk_forward"]
    wf = Backtest(**doc["walk_forward"])
    wf1 = Backtest(**doc["entry_1h"]["walk_forward"])
    doc["status"] = carry_status(wf, good, wf1, good).value
    assert doc["status"] == "testowy"
    store = InMemoryCarryStore()
    store.models.append(
        (StoredCarryModel(doc["model"]["artifact_id"], doc["model"]["manifest_sha256"],
                          int(trained.timestamp() * 1000), doc), {})
    )  # fmt: skip
    app = create_app(reader(), signal_reader=signals(), carry_reader=store, clock=clock)
    code, body = get("/v1/signals", TestClient(app))
    assert code == 200
    t = body["carry_type"]
    assert t["status"] == "testowy"
    assert t["trained_at"].startswith("2026-01-13T01:00:00")
    assert t["retrain_days"] == 7
    assert t["entry_1h_recent_n"] == 20
    assert t["disabled_reasons"] == []

    def later() -> datetime:
        return trained + timedelta(days=14, minutes=1)

    stale = create_app(reader(), signal_reader=signals(), carry_reader=store, clock=later)
    code, body = get("/v1/signals", TestClient(stale))
    assert body["carry_type"]["status"] == "wyłączony"
    assert body["carry_type"]["disabled_reasons"] == ["model_nieaktualny"]

    class Broken(InMemoryCarryStore):
        def latest_model(self) -> Any:
            raise RuntimeError("baza niedostępna")

    broken = create_app(reader(), signal_reader=signals(), carry_reader=Broken(), clock=clock)
    code, body = get("/v1/signals", TestClient(broken))
    assert code == 200
    assert body["carry_type"]["status"] == "wyłączony"
    assert "brak_przewagi_w_ostatnim_roku" in body["carry_type"]["disabled_reasons"]
