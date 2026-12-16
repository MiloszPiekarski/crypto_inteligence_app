"""Tryb cienia w API (S16, decyzja S34): wynik obserwacji bez sygnałów.

- decyzje w toku nie są pokazywane (to nie są sygnały), rozliczone tak, jak zapisał je worker;
- stan testu SPRT ten sam co w workerze (`sprt_state`), H2 jako nieuruchomiona (czeka na S17);
- dziennik niedostępny: `available` false, bez błędu 500.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from fastapi.testclient import TestClient
from httpx import Response

from goatcash.http_api.app import create_app
from goatcash.marketdata.api import HOUR_MS
from goatcash.signals.api import (
    Bar,
    InMemoryShadowStore,
    InMemorySignalStore,
    ShadowJob,
    load_shadow,
    sprt_state,
)

MONDAY = int(datetime(2026, 11, 2, tzinfo=UTC).timestamp() * 1000)
DAY = 24 * HOUR_MS
ASSETS = [f"P{i:02d}" for i in range(10)]


def _market() -> dict[tuple[str, str], list[Bar]]:
    out: dict[tuple[str, str], list[Bar]] = {}
    start = MONDAY - 600 * HOUR_MS
    for i, a in enumerate(ASSETS):
        p = 10.0 + i
        bars: list[Bar] = []
        for k in range(600 + 6 * 7 * 24):
            o = p
            p *= 1 + ((k * (i + 3)) % 11 - 5) / 1000
            bars.append(Bar(start + k * HOUR_MS, o, max(o, p), min(o, p), p))
        out[(a, "USDT")] = bars
    return out


def _get(client: TestClient) -> dict[str, Any]:
    r = cast(Response, client.get("/v1/signals/shadow"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 200
    return cast(dict[str, Any], r.json())


def test_shadow_shows_settled_weeks_only() -> None:
    market = _market()
    sig = InMemorySignalStore(market)
    ledger = InMemoryShadowStore()
    job = ShadowJob(load_shadow(), ledger, sig, ASSETS, quote="USDT")
    for w in range(5):  # 5 decyzji, 4 rozliczone po tygodniu, ostatnia w toku
        job.run(MONDAY + w * 7 * DAY + 60_000)
    assert len(ledger.rows) == 5
    sig.shadow = ledger.rows
    body = _get(TestClient(create_app(signal_reader=sig)))
    assert body["available"] is True
    assert body["disclaimer"]
    assert "To nie są sygnały" in body["note"]
    h1, h2 = body["hypotheses"]
    st = sprt_state(load_shadow().sprt, ledger.rows)
    assert (h1["settled"], h1["hits"], h1["open"]) == (st.weeks, st.hits, 1)
    assert h1["status"] == st.status
    assert h1["llr"] == st.llr
    assert len(h1["recent"]) == 4
    assert h1["recent"][0]["made_at"] > h1["recent"][-1]["made_at"]  # najnowsze pierwsze
    open_made = datetime.fromtimestamp(ledger.rows[-1].decision.made_ms / 1000, UTC)
    assert all(datetime.fromisoformat(w["made_at"]) != open_made for w in h1["recent"])
    by_made = {x.decision.made_ms: x for x in ledger.rows}
    for w in h1["recent"]:
        x = by_made[int(datetime.fromisoformat(w["made_at"]).timestamp() * 1000)]
        assert w["status"] == x.status
        assert w["net"] == x.net
        assert [(g["asset"], g["side"]) for g in w["legs"]] == [
            (p.asset, p.side) for p in x.decision.picks
        ]
        assert {g["ret"] for g in w["legs"]} == {g.ret for g in x.legs}
    assert h2["hypothesis"] == "short_24h_s15"
    assert h2["status"] == "nieuruchomiona"
    assert h2["active"] is False
    assert "S17" in h2["requires"]


class _Broken:
    def shadow_decisions(self, hypothesis: str) -> list[Any]:
        raise RuntimeError("baza niedostępna")


def test_shadow_unavailable_without_ledger() -> None:
    body = _get(TestClient(create_app(signal_reader=_Broken())))  # pyright: ignore[reportArgumentType]
    assert body["available"] is False
    assert body["hypotheses"][0]["settled"] == 0
    body = _get(TestClient(create_app()))
    assert body["available"] is False
