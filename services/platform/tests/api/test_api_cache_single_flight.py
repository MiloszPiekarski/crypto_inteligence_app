"""Jedno liczenie naraz na klucz w cache odpowiedzi (`cache.ResponseCache`; soak rozmowy 09,
31.12.2026: o pełnej godzinie równoczesne chybienia liczyły przegląd rynku osobno, zajmowały całą
pulę czytnika, a odpowiedzi kończyły się po ok. 30 s 503 z `Retry-After`).

Middleware z atrapą aplikacji ASGI, atrapą Valkey i słuchaczem z `test_api_cache.py`:
- 20 równoczesnych chybień tego samego przeglądu i tej samej oceny = jedno liczenie, wszyscy
  dostają tę samą treść;
- odpowiedź inna niż 200 trafia do czekających (bez drugiego liczenia), ale nie do cache;
- przerwane liczenie (anulowanie) nie zostawia czekających ani wpisu w toku;
- różne klucze liczą się równolegle;
- zapas przeglądu (beta10 31.12.2026: 11 × 503 `QueryCanceled` przeglądu o pełnej godzinie):
  po zdarzeniu czekający dostają od razu ostatni dobry przegląd, liczący też, gdy liczenie
  skończy się 503; zapas żyje najwyżej `STALE_S` od pierwszego chybienia i nie dotyczy oceny.
"""

from __future__ import annotations

import asyncio
from typing import Any

from test_api_cache import BTC, Clock, FakeValkey

from goatcash.http_api import cache

OVERVIEW = "/v1/market/overview"
ASSESSMENT = f"/v1/assets/{BTC}/assessment"
CANDLES = f"/v1/assets/{BTC}/candles"


class App:
    """Atrapa aplikacji: liczy wywołania, czeka na zwolnienie i odpowiada `status`."""

    def __init__(self, status: int = 200) -> None:
        self.calls: dict[str, int] = {}
        self.release = asyncio.Event()
        self.status = status
        self.started = asyncio.Event()

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        path = scope["path"]
        self.calls[path] = self.calls.get(path, 0) + 1
        self.started.set()
        await self.release.wait()
        body = f'{{"path":"{path}","n":{self.calls[path]}}}'.encode()
        await send(
            {
                "type": "http.response.start",
                "status": self.status,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body})


class Harness:
    def __init__(self, app: App) -> None:
        self.clock = Clock()
        self.valkey = FakeValkey(self.clock)
        self.inv = cache.Invalidator(self.valkey, clock=self.clock)  # pyright: ignore[reportArgumentType]
        self.inv.poll(block_ms=0)
        self.mw = cache.ResponseCache(app, self.valkey, self.inv, now=self.clock)  # pyright: ignore[reportArgumentType]

    def candle_closed(self) -> None:
        self.valkey.xadd("BTC")
        self.inv.poll(block_ms=0)

    def advance(self, seconds: float) -> None:
        self.clock.t += seconds
        self.inv.poll(block_ms=0)  # słuchacz zdrowy po upływie czasu


def _middleware(app: App) -> cache.ResponseCache:
    return Harness(app).mw


async def _get(mw: cache.ResponseCache, path: str) -> tuple[int, bytes]:
    status, body, _ = await _get_full(mw, path)
    return status, body


async def _get_full(mw: cache.ResponseCache, path: str) -> tuple[int, bytes, dict[bytes, bytes]]:
    out: dict[str, Any] = {"status": 0, "body": b"", "headers": {}}

    async def send(message: Any) -> None:
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
            out["headers"] = dict(message["headers"])
        else:
            out["body"] += message.get("body", b"")

    async def receive() -> Any:
        return {"type": "http.request", "body": b"", "more_body": False}

    scope: dict[str, Any] = {
        "type": "http",
        "method": "GET",
        "path": path,
        "query_string": b"",
        "headers": [],
    }
    await mw(scope, receive, send)
    return out["status"], out["body"], out["headers"]


def test_concurrent_misses_compute_once() -> None:
    async def run() -> None:
        app = App()
        mw = _middleware(app)
        tasks = [asyncio.create_task(_get(mw, p)) for p in [OVERVIEW, ASSESSMENT] * 10]
        await app.started.wait()
        await asyncio.sleep(0)
        app.release.set()
        results = await asyncio.gather(*tasks)
        assert app.calls == {OVERVIEW: 1, ASSESSMENT: 1}
        assert {r[0] for r in results} == {200}
        assert len({r[1] for r in results if b"overview" in r[1]}) == 1
        assert not mw._inflight  # pyright: ignore[reportPrivateUsage]

    asyncio.run(run())


def test_non_200_is_shared_but_not_cached() -> None:
    async def run() -> None:
        app = App(status=503)
        mw = _middleware(app)
        tasks = [asyncio.create_task(_get(mw, OVERVIEW)) for _ in range(5)]
        await app.started.wait()
        await asyncio.sleep(0)
        app.release.set()
        results = await asyncio.gather(*tasks)
        assert {r[0] for r in results} == {503}
        assert len({r[1] for r in results}) == 1
        assert app.calls[OVERVIEW] == 1  # czekający dostali odpowiedź liczącego
        status, _ = await _get(mw, OVERVIEW)
        assert status == 503
        assert app.calls[OVERVIEW] == 2  # 503 nie zostało w cache

    asyncio.run(run())


async def _warm(h: Harness, app: App, path: str = OVERVIEW) -> bytes:
    app.release.set()
    status, body = await _get(h.mw, path)
    assert status == 200
    app.release.clear()
    app.started.clear()
    return body


def test_overview_waiters_get_stale_copy_without_waiting() -> None:
    async def run() -> None:
        app = App()
        h = Harness(app)
        old = await _warm(h, app)
        h.candle_closed()
        leader = asyncio.create_task(_get_full(h.mw, OVERVIEW))
        await app.started.wait()
        waiters = await asyncio.gather(*[_get_full(h.mw, OVERVIEW) for _ in range(5)])
        assert not app.release.is_set()  # odpowiedzieli, zanim liczenie skończyło się
        assert {(s, b) for s, b, _ in waiters} == {(200, old)}
        assert {hd[b"cache-status"] for *_, hd in waiters} == {cache.STALE_HIT}
        app.release.set()
        status, fresh, headers = await leader
        assert (status, headers[b"cache-status"]) == (200, b"goatcash; fwd=miss")
        assert fresh != old
        assert app.calls[OVERVIEW] == 2
        assert await _get(h.mw, OVERVIEW) == (200, fresh)  # nowy przegląd w kopii
        assert app.calls[OVERVIEW] == 2

    asyncio.run(run())


def test_overview_leader_error_serves_stale_copy() -> None:
    async def run() -> None:
        app = App()
        h = Harness(app)
        old = await _warm(h, app)
        h.candle_closed()
        app.status = 503
        app.release.set()
        status, body, headers = await _get_full(h.mw, OVERVIEW)
        assert (status, body, headers[b"cache-status"]) == (200, old, cache.STALE_HIT)
        assert app.calls[OVERVIEW] == 2  # policzone naprawdę, zapas dopiero po błędzie
        app.status = 200
        status, fresh, _ = await _get_full(h.mw, OVERVIEW)
        assert status == 200
        assert fresh != old

    asyncio.run(run())


def test_overview_stale_copy_expires_after_window() -> None:
    async def run() -> None:
        app = App()
        h = Harness(app)
        old = await _warm(h, app)
        h.candle_closed()
        app.status = 503
        app.release.set()
        assert await _get(h.mw, OVERVIEW) == (200, old)  # pierwsze chybienie: start okna
        h.advance(cache.STALE_S)
        assert await _get(h.mw, OVERVIEW) == (200, old)  # granica okna włącznie
        h.advance(1)
        status, _ = await _get(h.mw, OVERVIEW)
        assert status == 503  # po oknie błąd idzie do klienta

    asyncio.run(run())


def test_stale_copy_only_for_overview() -> None:
    async def run() -> None:
        for path in (ASSESSMENT, CANDLES):
            app = App()
            h = Harness(app)
            await _warm(h, app, path)
            h.candle_closed()
            app.status = 503
            app.release.set()
            status, _ = await _get(h.mw, path)
            assert status == 503, path

    asyncio.run(run())


def test_cancelled_leader_releases_waiters() -> None:
    async def run() -> None:
        app = App()
        mw = _middleware(app)
        leader = asyncio.create_task(_get(mw, OVERVIEW))
        await app.started.wait()
        waiter = asyncio.create_task(_get(mw, OVERVIEW))
        await asyncio.sleep(0)
        leader.cancel()
        await asyncio.sleep(0)
        app.release.set()
        status, _ = await waiter
        assert status == 200
        assert app.calls[OVERVIEW] == 2
        assert not mw._inflight  # pyright: ignore[reportPrivateUsage]

    asyncio.run(run())


def test_fresh_bypass_answer_beats_stale_copy() -> None:
    async def run() -> None:
        app = App()
        h = Harness(app)
        old = await _warm(h, app)
        h.candle_closed()
        h.valkey.down = True  # odczyt z Valkey pada: odpowiedź prosto z bazy (bypass)
        app.release.set()
        status, body, headers = await _get_full(h.mw, OVERVIEW)
        assert status == 200
        assert body != old
        assert headers[b"cache-status"] == b"goatcash; fwd=bypass"

    asyncio.run(run())
