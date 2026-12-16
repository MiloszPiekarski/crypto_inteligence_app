"""Nagrywanie i odtwarzanie wiadomości WebSocket (kasety do testów, krok M1, bramka G20a).

Kaseta to plik JSON Lines: pierwszy wiersz to nagłówek (`recorded_at`, `note`, `pairs`),
każdy następny to jedna wiadomość dosłownie (`url`, `received_at_ms`, `raw`). Odtworzenie
przepuszcza wiadomości przez te same parsery, arkusze i agregaty co proces na żywo, więc
test na kasecie sprawdza dokładnie ścieżkę produkcyjną bez sieci.

Kasety nagrywamy na serwerze staging (Amsterdam): sesja asystenta w chmurze nie przepuszcza
WebSocketów, a giełdy blokują część krajów, z których działają runnery GitHub (lekcja E4:
Bybit nagrany z serwera, `marketdata-probe.yml`).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.transport import Connector, run_connection, wall_clock_ms


@dataclass(frozen=True, slots=True)
class Recorded:
    url: str
    received_at_ms: int
    raw: str


@dataclass(frozen=True, slots=True)
class Cassette:
    recorded_at: str
    note: str
    pairs: tuple[str, ...]
    messages: tuple[Recorded, ...]

    def dumps(self) -> str:
        head = {"recorded_at": self.recorded_at, "note": self.note, "pairs": list(self.pairs)}
        lines = [json.dumps(head, ensure_ascii=False)]
        lines += [
            json.dumps(
                {"url": m.url, "received_at_ms": m.received_at_ms, "raw": m.raw}, ensure_ascii=False
            )
            for m in self.messages
        ]
        return "\n".join(lines) + "\n"

    @classmethod
    def loads(cls, text: str) -> Cassette:
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines:
            raise ValueError("pusta kaseta")
        head = cast(dict[str, Any], json.loads(lines[0]))
        messages: list[Recorded] = []
        for line in lines[1:]:
            row = cast(dict[str, Any], json.loads(line))
            messages.append(Recorded(str(row["url"]), int(row["received_at_ms"]), str(row["raw"])))
        return cls(
            recorded_at=str(head["recorded_at"]),
            note=str(head.get("note", "")),
            pairs=tuple(str(p) for p in cast(list[object], head.get("pairs", []))),
            messages=tuple(messages),
        )

    @classmethod
    def load(cls, path: Path) -> Cassette:
        return cls.loads(path.read_text(encoding="utf-8"))


async def record(  # noqa: PLR0913
    feed: Feed,
    seconds: float,
    connector: Connector,
    *,
    exchanges: Iterable[str] = ("okx", "bybit"),
    note: str = "",
    clock_ms: Callable[[], int] = wall_clock_ms,
) -> Cassette:
    """Nagraj wszystkie wiadomości ze wszystkich połączeń przez `seconds` sekund."""
    messages: list[Recorded] = []
    stop = asyncio.Event()

    def sink(url: str) -> Callable[[str, int], None]:
        def on_message(raw: str, received_at_ms: int) -> None:
            messages.append(Recorded(url, received_at_ms, raw))

        return on_message

    tasks = [
        asyncio.create_task(run_connection(c, sink(c.url), stop, connector, clock_ms=clock_ms))
        for c in feed.connections(tuple(exchanges))
    ]
    await asyncio.sleep(seconds)
    stop.set()
    await asyncio.wait(tasks, timeout=40)
    for task in tasks:
        task.cancel()
    messages.sort(key=lambda m: m.received_at_ms)
    return Cassette(
        recorded_at=datetime.now(UTC).isoformat(timespec="seconds"),
        note=note,
        pairs=(*feed.symbols, *feed.stables),
        messages=tuple(messages),
    )
