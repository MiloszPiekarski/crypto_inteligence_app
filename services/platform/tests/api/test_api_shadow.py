"""Tryb cienia w API (S16, decyzja S34): wynik obserwacji bez sygnałów.

- decyzje w toku nie są pokazywane (to nie są sygnały), rozliczone tak, jak zapisał je worker;
- stan testu SPRT ten sam co w workerze (`sprt_state`); H2 (od S18) z własnej wersji
  preregistracji, bez decyzji: obserwacja od zera;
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
    h1, h2, h3 = body["hypotheses"]
    cfg = load_shadow()
    now = int(datetime.now(UTC).timestamp() * 1000)
    st = sprt_state(cfg.sprt, ledger.rows, now_ms=now, version=cfg.version)
    # zegar API = teraz: decyzja w toku z listopada jest dawno po terminie + doba, więc
    # liczy się jak brak danych (recenzja S16, W2), a w liście jest jako `void`
    assert (h1["settled"], h1["hits"], h1["open"]) == (st.weeks, st.hits, 0)
    assert h1["void"] == 1
    assert h1["status"] == st.status
    assert h1["llr"] == st.llr
    assert len(h1["recent"]) == 5
    assert h1["recent"][0]["status"] == "void"
    assert h1["recent"][0]["made_at"] > h1["recent"][-1]["made_at"]  # najnowsze pierwsze
    by_made = {x.decision.made_ms: x for x in ledger.rows}
    for w in h1["recent"]:
        x = by_made[int(datetime.fromisoformat(w["made_at"]).timestamp() * 1000)]
        assert w["status"] == (x.status if x.status != "open" else "void")
        assert w["net"] == x.net
        assert [(g["asset"], g["side"]) for g in w["legs"]] == [
            (p.asset, p.side) for p in x.decision.picks
        ]
        assert [g["ret"] for g in w["legs"]] == (
            [g.ret for g in x.legs] if x.legs else [None] * len(w["legs"])
        )
    assert h2["hypothesis"] == "short_24h_s15"
    assert (h1["version"], h2["version"]) == ("cien-2026-12-16b", "cien-2026-12-16c")
    # ocena modelu to nie pewność ani szansa (recenzja S18, W4); wejście o 07:00
    assert "0,55" in h2["title"]
    assert "07:00" in h2["title"]
    assert "szans" not in h2["title"]
    assert "%" not in h2["title"].split("(")[0]
    assert (h2["status"], h2["active"], h2["requires"]) == ("obserwacja", True, None)
    assert (h2["settled"], h2["open"], h2["recent"], h2["since"]) == (0, 0, [], None)
    # decyzje H1 nie wchodzą do testu H2 (inna hipoteza i wersja)
    assert h2["llr"] == 0.0
    # H3 (S20): własna wersja, bez decyzji; tytuł mówi uczciwie, że historia nie dowodzi
    assert (h3["hypothesis"], h3["version"]) == ("stablecoin_7d_s19", "cien-2026-12-17a")
    assert (h3["status"], h3["active"], h3["settled"], h3["since"]) == ("obserwacja", True, 0, None)
    assert "00:00 UTC" in h3["title"]
    assert "bez dowodu" in h3["title"]
    assert "13 razy w roku" in body["note"]
    assert body["family"] == 3


class _Broken:
    def shadow_decisions(self, hypothesis: str) -> list[Any]:
        raise RuntimeError("baza niedostępna")


def test_shadow_unavailable_without_ledger() -> None:
    body = _get(TestClient(create_app(signal_reader=_Broken())))  # pyright: ignore[reportArgumentType]
    assert body["available"] is False
    # bez dziennika żadnych zer udających stan H1 ani H2 (recenzja S16, W5)
    assert body["hypotheses"] == []
    body = _get(TestClient(create_app()))
    assert body["available"] is False


def test_shadow_hides_decision_in_progress() -> None:
    """Decyzja przed terminem (i dobę po nim) nie jest pokazywana: to nie jest sygnał."""
    market = _market()
    sig = InMemorySignalStore(market)
    ledger = InMemoryShadowStore()
    job = ShadowJob(load_shadow(), ledger, sig, ASSETS, quote="USDT")
    for w in range(2):
        job.run(MONDAY + w * 7 * DAY + 60_000)
    sig.shadow = ledger.rows
    at = datetime.fromtimestamp((MONDAY + 7 * DAY + 3 * DAY) / 1000, UTC)
    body = _get(TestClient(create_app(signal_reader=sig, clock=lambda: at)))
    h1 = body["hypotheses"][0]
    assert (h1["settled"], h1["open"], len(h1["recent"])) == (1, 1, 1)
    second = datetime.fromtimestamp((MONDAY + 7 * DAY) / 1000, UTC)
    assert datetime.fromisoformat(h1["recent"][0]["made_at"]) != second
