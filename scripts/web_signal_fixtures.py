"""Pliki atrapy e2e dla sygnałów i ścieżek przyszłości (E19b) z prawdziwej aplikacji API.

    uv run python scripts/web_signal_fixtures.py apps/web/e2e/fixtures

Dane: syntetyczne świece BTC i ETH (60 dni, stałe ziarno) kończące się na cenie z plików
atrapy (2026-12-05 11:00 UTC), typy sygnałów (dwa testowe i jeden wyłączony) i trzy sygnały
(aktywny BTC, ETH zamknięty na celu, ETH na stopie). Zgodność plików z OpenAPI sprawdza
`scripts/web_fixtures_check.py`.
"""

from __future__ import annotations

import json
import math
import random
import sys
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from goatcash.http_api.app import create_app
from goatcash.marketdata.api import HOUR_MS, InMemoryReader, RefCandle, asset_public_id
from goatcash.signals.api import (
    BarrierSpec,
    InMemorySignalStore,
    Plan,
    Side,
    StoredSignal,
    TypesConfig,
    from_plan,
    make_plan,
    parse,
)

Q8 = Decimal("0.00000001")
REF = int(datetime(2026, 12, 5, 11, tzinfo=UTC).timestamp() * 1000)
NAMES = {"BTC": "Bitcoin", "ETH": "Ethereum", "USDT": "Tether"}
LAST = {"BTC": 43470.15, "ETH": 2310.4}
OK = 200
COSTS = 0.003


def series(base: str, rng: random.Random, hours: int = 60 * 24) -> list[RefCandle]:
    logs = [0.0]
    for _ in range(hours - 1):
        logs.append(logs[-1] + rng.gauss(0, 0.008 if base == "BTC" else 0.011))
    shift = math.log(LAST[base]) - logs[-1]
    start = REF - (hours - 1) * HOUR_MS
    out: list[RefCandle] = []
    prev: Decimal | None = None
    for i, lg in enumerate(logs):
        c = Decimal(math.exp(lg + shift)).quantize(Q8)
        o = prev if prev is not None else c
        high = (max(o, c) * Decimal("1.002")).quantize(Q8)
        low = (min(o, c) * Decimal("0.998")).quantize(Q8)
        ts = start + i * HOUR_MS
        out.append(
            RefCandle(
                base, "USDT", "1h", ts, o, high, low, c, Decimal(100), ("okx", "bybit"), "median"
            )
        )
        prev = c
    return out


def types() -> TypesConfig:
    def wf(n: int, hit: float, net: float, months: tuple[int, int], p: float) -> dict[str, Any]:
        return {
            "n": n,
            "hit_rate": hit,
            "mean_net": net,
            "months": months[0],
            "months_positive": months[1],
            "mean_p": p,
        }

    testowe = [
        {
            "key": "H24_k1",
            "side": side,
            "hours": 24,
            "k": 1.0,
            "walk_forward": wf(180, 0.61, 0.006, (12, 8), 0.64),
            "status": "testowy",
            "model": {"artifact_id": f"H24_k1_{side}_atrapa", "manifest_sha256": "a" * 64},
        }
        for side in ("long", "short")
    ]
    wylaczony = {
        "key": "H168_k1",
        "side": "long",
        "hours": 168,
        "k": 1.0,
        "walk_forward": wf(538, 0.401487, 0.05013506, (14, 10), 0.682504),
        "status": "wyłączony",
        "model": None,
    }
    return parse({"version": "atrapa", "source": "atrapa e2e", "types": [*testowe, wylaczony]})


def signal(
    pair: str, side: Side, as_of: int, conf: float, market: tuple[float, float]
) -> StoredSignal:
    price, sigma = market
    p = make_plan(
        pair,
        side,
        BarrierSpec(24, 1.0),
        as_of_ms=as_of,
        price=price,
        sigma_h=sigma,
        confidence=conf,
    )
    if not isinstance(p, Plan):
        raise SystemExit(f"plan odrzucony: {p}")
    model = f"H24_k1_{side}_atrapa"
    return from_plan(p, quote="USDT", model_version=model, type_status="testowy", now_ms=as_of)


def store() -> InMemorySignalStore:
    out = InMemorySignalStore()
    active = signal("BTC/USDT", "long", REF, 0.66, (43470.15, 0.008))
    t = REF - 3 * 24 * HOUR_MS
    done = signal("ETH/USDT", "long", t, 0.71, (2250.0, 0.011))
    done = replace(
        done,
        status="closed_tp",
        entry_ms=t,
        entry_price=done.entry_high,
        exit_ms=t + 9 * HOUR_MS,
        exit_price=done.target1,
        net=math.log(done.target1 / done.entry_high) - COSTS,
    )
    t2 = REF - 2 * 24 * HOUR_MS
    lost = signal("ETH/USDT", "short", t2, 0.63, (2290.0, 0.011))
    lost = replace(
        lost,
        status="closed_sl",
        entry_ms=t2,
        entry_price=lost.entry_low,
        exit_ms=t2 + 14 * HOUR_MS,
        exit_price=lost.stop,
        net=-math.log(lost.stop / lost.entry_low) - COSTS,
    )
    for s in (active, done, lost):
        out.rows[s.public_id] = s
    return out


def clock() -> datetime:
    return datetime.fromtimestamp((REF + 10 * 60_000) / 1000, UTC)


def main(out: Path) -> int:
    rng = random.Random(20261213)  # noqa: S311 (dane testowe, nie kryptografia)
    reader = InMemoryReader("USDT", NAMES, series("BTC", rng) + series("ETH", rng), {})

    def client(with_types: bool) -> TestClient:
        app = create_app(
            reader, signal_reader=store() if with_types else InMemorySignalStore(), clock=clock
        )
        if with_types:
            app.state.signal_types = types()
        return TestClient(app)

    def dump(name: str, resp: Any) -> None:  # odpowiedź TestClient
        if resp.status_code != OK:
            raise SystemExit(f"{name}: HTTP {resp.status_code} {resp.text[:300]}")
        text = json.dumps(resp.json(), ensure_ascii=False, indent=2) + "\n"
        (out / f"{name}.json").write_text(text, encoding="utf-8")

    c = client(with_types=True)
    dump("signals", c.get("/v1/signals"))
    dump("signals-history", c.get("/v1/signals/history"))
    for sym in ("BTC", "ETH"):
        aid = asset_public_id(sym)
        dump(f"signal-{sym}", c.get(f"/v1/assets/{aid}/signal"))
        for h in ("24h", "7d"):
            dump(f"future-{sym}-{h}", c.get(f"/v1/assets/{aid}/future", params={"horizon": h}))
    e = client(with_types=False)
    dump("signals-brak", e.get("/v1/signals"))
    dump("signals-history-brak", e.get("/v1/signals/history"))
    dump("signal-BTC-brak", e.get(f"/v1/assets/{asset_public_id('BTC')}/signal"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
