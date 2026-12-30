"""Kopia odpowiedzi w procesie (E15, profil py-spy rozmowy 09 z 30.12.2026; `cache.py`).

Atrapa Valkey i środowisko z `test_api_cache.py`:
- trafienie w kopii w procesie nie wysyła nic do Valkey, a treść jest identyczna;
- `candle.closed` unieważnia kopię tylko tego aktywa, ponowne połączenie słuchacza wszystko;
- odpowiedź odczytana z Valkey (policzona przez inny proces) trafia do kopii drugiego procesu;
- ocena, perspektywa i sygnał aktywa: krótko w procesie (`SHORT_TTL_S`), nie w Valkey;
  `assessment.updated` i upływ TTL unieważniają; błędy (404) nie trafiają do kopii;
- limit bajtów i wpisów kopii, wygaśnięcie, za duże ciało pominięte.
"""

from __future__ import annotations

from typing import Any

import pytest
from test_api_cache import BTC, ETH, Env, state

from goatcash.http_api import cache
from goatcash.marketdata.api import asset_public_id


class Calls:
    """Licznik poleceń odczytu wysłanych do atrapy Valkey."""

    def __init__(self, env: Env) -> None:
        self.n = 0
        valkey = env.valkey
        get, mget = valkey.get, valkey.mget

        def counted_get(name: str) -> Any:
            self.n += 1
            return get(name)

        def counted_mget(keys: list[str]) -> list[Any]:
            self.n += 1
            return mget(keys)

        valkey.get = counted_get  # type: ignore[method-assign]
        valkey.mget = counted_mget  # type: ignore[method-assign]


class CountingAssessments:
    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.calls = 0

        self.during: Any = None

    def latest(self, *args: Any, **kwargs: Any) -> Any:
        self.calls += 1
        if self.during is not None:  # zdarzenie w trakcie liczenia odpowiedzi (wyścig)
            hook, self.during = self.during, None
            hook()
        return self.inner.latest(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


@pytest.fixture
def env() -> Env:
    return Env()


def _assessments(env: Env) -> CountingAssessments:
    app: Any = env.client.app
    counting = CountingAssessments(app.state.assessments)
    app.state.assessments = counting
    return counting


def test_local_hit_sends_nothing_to_valkey(env: Env) -> None:
    first = env.candles()
    calls = Calls(env)
    db = env.reader.calls
    second = env.candles()
    assert state(second) == "goatcash; hit"
    assert second.content == first.content
    assert calls.n == 0
    assert env.reader.calls == db


def test_candle_closed_invalidates_local_copy_of_that_asset_only(env: Env) -> None:
    env.candles(BTC)
    env.candles(ETH)
    env.reader.add_candle("BTC")
    env.valkey.xadd("BTC-USDT")
    env.inv.poll(block_ms=0)
    calls = Calls(env)
    assert state(env.candles(ETH)) == "goatcash; hit"
    assert calls.n == 0  # ETH z kopii w procesie
    fresh = env.candles(BTC)
    assert state(fresh) == "goatcash; fwd=miss"
    assert calls.n > 0
    newest = env.reader.candles(BTC, "1h", None, 1)[0]
    assert fresh.json()["items"][0]["close"] == format(newest.close, "f")


def test_reconnect_drops_local_copies(env: Env) -> None:
    env.candles()
    env.inv.connect()  # ponowne połączenie: mogły przepaść zdarzenia
    assert state(env.candles()) == "goatcash; fwd=miss"


def test_response_from_valkey_fills_local_copy_of_other_process(env: Env) -> None:
    other = Env()
    other.valkey = env.valkey
    other.inv = cache.Invalidator(env.valkey, clock=env.mono)  # type: ignore[arg-type]
    app: Any = other.client.app
    for mw in app.user_middleware:
        if mw.cls is cache.ResponseCache:
            mw.kwargs["client"] = env.valkey
            mw.kwargs["invalidator"] = other.inv
    other.client.app.middleware_stack = None  # type: ignore[attr-defined]
    other.inv.connect()  # start drugiego procesu podbija wersję globalną w Valkey
    env.candles()  # pierwszy proces liczy i zapisuje w Valkey
    shared = other.candles()
    assert state(shared) == "goatcash; hit"  # z Valkey, bez bazy drugiego procesu
    assert other.reader.calls == 0
    calls = Calls(other)
    assert state(other.candles()) == "goatcash; hit"
    assert calls.n == 0  # już z kopii w procesie


@pytest.mark.parametrize("tail", ["assessment", "outlook", "signal"])
def test_short_endpoints_cached_in_process_not_in_valkey(env: Env, tail: str) -> None:
    url = f"/v1/assets/{BTC}/{tail}"
    first = env.get(url)
    assert first.status_code == 200
    assert state(first) == "goatcash; fwd=miss"
    second = env.get(url)
    assert state(second) == "goatcash; hit"
    assert second.content == first.content
    assert not [k for k in env.valkey.data if ":resp:" in k]


def test_short_ttl_and_assessment_updated_invalidate(env: Env) -> None:
    counting = _assessments(env)
    url = f"/v1/assets/{BTC}/assessment"
    env.get(url)
    env.get(url)
    assert counting.calls == 1
    env.clock.t += cache.SHORT_TTL_S  # TTL minął
    assert state(env.get(url)) == "goatcash; fwd=miss"
    assert counting.calls == 2
    env.valkey.xadd_assessment("BTC")  # nowa ocena: od razu nieważne
    env.inv.poll(block_ms=0)
    assert state(env.get(url)) == "goatcash; fwd=miss"
    assert counting.calls == 3


def test_short_endpoint_errors_not_cached(env: Env) -> None:
    sol = f"/v1/assets/{asset_public_id('SOL')}/assessment"
    first = env.get(sol)
    assert first.status_code == 404  # SOL bez oceny
    assert state(env.get(sol)) == "goatcash; fwd=miss"


def test_short_endpoints_bypass_with_unhealthy_listener(env: Env) -> None:
    url = f"/v1/assets/{BTC}/signal"
    env.get(url)
    env.mono.t += cache.STALE_AFTER_S
    assert state(env.get(url)) == "goatcash; fwd=bypass"


def test_local_responses_bounds() -> None:
    local = cache.LocalResponses(max_bytes=10, max_entries=2)
    local.put("a", b"12345", 100.0)
    local.put("b", b"12345", 100.0)
    assert local.size == (2, 10)
    assert local.get("a", 1.0) == b"12345"  # „a” użyte ostatnio
    local.put("c", b"1", 100.0)  # wypada najdawniej użyte „b”
    assert local.get("b", 1.0) is None
    assert local.size == (2, 6)
    local.put("big", b"x" * 11, 100.0)  # większe niż cały limit: pominięte
    assert local.get("big", 1.0) is None
    assert local.size == (2, 6)
    assert local.get("c", 100.0) is None  # wygasło
    assert local.size == (1, 5)
    local.put("a", b"123", 100.0)  # nadpisanie liczy bajty od nowa
    assert local.size == (1, 3)


def test_short_race_response_computed_before_event_is_never_served(env: Env) -> None:
    """Recenzja: ocena policzona przed `assessment.updated`, a zapisana po nim, nie jest
    podawana (wersje odczytane przed liczeniem)."""
    counting = _assessments(env)

    def event_arrives() -> None:
        env.valkey.xadd_assessment("BTC")
        env.inv.poll(block_ms=0)

    counting.during = event_arrives
    url = f"/v1/assets/{BTC}/assessment"
    env.get(url)
    assert state(env.get(url)) == "goatcash; fwd=miss"
    assert counting.calls == 2


def test_repeated_parameter_order_is_a_different_entry(env: Env) -> None:
    """Recenzja N1: aplikacja bierze ostatnią wartość powtórzonego parametru, więc odwrócona
    kolejność to inna odpowiedź i inny klucz; kolejność różnych parametrów nie ma znaczenia."""
    base = f"/v1/assets/{BTC}/candles"
    a = env.get(f"{base}?timeframe=1h&limit=2&limit=3")
    b = env.get(f"{base}?timeframe=1h&limit=3&limit=2")
    assert state(b) == "goatcash; fwd=miss"
    assert len(a.json()["items"]) == 3
    assert len(b.json()["items"]) == 2
    assert state(env.get(f"{base}?limit=3&limit=2&timeframe=1h")) == "goatcash; hit"


def test_non_canonical_uuid_bypasses_cache(env: Env) -> None:
    """Recenzja N4: inny zapis UUID (myślniki gdzie indziej) omija cache, bo jego klucza wersji
    `candle.closed` nie podbija."""
    hexed = BTC.hex
    odd = f"{hexed[:4]}-{hexed[4:8]}-{hexed[8:12]}-{hexed[12:16]}-{hexed[16:]}"
    assert len(odd) == 36
    response = env.get(f"/v1/assets/{odd}/candles", params={"timeframe": "1h", "limit": 3})
    assert "cache-status" not in response.headers
