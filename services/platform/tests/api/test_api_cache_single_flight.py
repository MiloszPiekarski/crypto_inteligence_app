"""Jedno liczenie naraz na klucz w cache odpowiedzi (`cache.ResponseCache`; soak rozmowy 09,
31.12.2026: o pełnej godzinie równoczesne chybienia liczyły przegląd rynku osobno, zajmowały całą
pulę czytnika, a odpowiedzi kończyły się po ok. 30 s 503 z `Retry-After`).

Middleware z atrapą aplikacji ASGI, atrapą Valkey i słuchaczem z `test_api_cache.py`:
- 20 równoczesnych chybień tego samego przeglądu i tej samej oceny = jedno liczenie, wszyscy
  dostają tę samą treść;
- odpowiedź inna niż 200 nie jest dzielona: czekający liczą sami;
- przerwane liczenie (anulowanie) nie zostawia czekających ani wpisu w toku;
- różne klucze liczą się równolegle.
"""

from __future__ import annotations

import asyncio
from typing import Any

from test_api_cache import BTC, Clock, FakeValkey

from goatcash.http_api import cache

OVERVIEW = "/v1/market/overview"
ASSESSMENT = f"/v1/assets/{BTC}/assessment"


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


def _middleware(app: App) -> cache.ResponseCache:
    clock = Clock()
    valkey = FakeValkey(clock)
    inv = cache.Invalidator(valkey, clock=clock)  # pyright: ignore[reportArgumentType]
    inv.poll(block_ms=0)
    return cache.ResponseCache(app, valkey, inv, now=clock)  # pyright: ignore[reportArgumentType]


async def _get(mw: cache.ResponseCache, path: str) -> tuple[int, bytes]:
    out: dict[str, Any] = {"status": 0, "body": b""}

    async def send(message: Any) -> None:
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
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
    return out["status"], out["body"]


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


def test_non_200_is_not_shared() -> None:
    async def run() -> None:
        app = App(status=503)
        mw = _middleware(app)
        tasks = [asyncio.create_task(_get(mw, OVERVIEW)) for _ in range(5)]
        await app.started.wait()
        await asyncio.sleep(0)
        app.release.set()
        results = await asyncio.gather(*tasks)
        assert {r[0] for r in results} == {503}
        assert app.calls[OVERVIEW] == 5  # czekający policzyli sami, bez treści 503 z cache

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
