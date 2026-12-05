"""Limit rozmiaru ciała zapytania (roadmapa E11, ochrona `POST /v1/backtests` przed zalaniem;
`docs/architektura/stride.md`, D).

Czysty middleware ASGI: zapytanie z ciałem większym niż `MAX_BODY_BYTES` dostaje 413
w formacie RFC 9457 bez wywołania aplikacji. Sprawdza nagłówek `Content-Length` (odrzucenie
bez czytania) i liczy bajty przy czytaniu (ciało bez `Content-Length`, np. `chunked`);
przyjęte ciało jest przekazywane aplikacji w całości. Zapytanie backtestu ma kilkaset bajtów.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from goatcash.http_api.errors import problem

MAX_BODY_BYTES = 4096
TOO_LARGE = f"Ciało zapytania większe niż {MAX_BODY_BYTES} B."


class BodyLimit:
    def __init__(self, app: ASGIApp, limit: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        declared = headers.get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > self.limit):
            await problem(413, TOO_LARGE)(scope, receive, send)
            return
        chunks: list[bytes] = []
        size = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break  # rozłączenie klienta: aplikacja dostaje je przy czytaniu
            body: bytes = message.get("body", b"")
            size += len(body)
            if size > self.limit:
                await problem(413, TOO_LARGE)(scope, receive, send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
