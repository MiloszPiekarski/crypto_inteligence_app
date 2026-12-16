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
from goatcash.stream._impl.types import ExchangeError, ParseError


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


@dataclass(frozen=True, slots=True)
class RecordResult:
    """Kaseta i dane do kodu wyjścia: wiadomości z danymi na adres i błędy połączeń."""

    cassette: Cassette
    data_messages: dict[str, int]
    errors: dict[str, str]

    @property
    def complete(self) -> bool:
        """Każdy adres dał co najmniej jedną wiadomość z danymi (nie tylko potwierdzenia)."""
        return bool(self.data_messages) and all(n > 0 for n in self.data_messages.values())


async def record(  # noqa: PLR0913
    feed: Feed,
    seconds: float,
    connector: Connector,
    *,
    exchanges: Iterable[str] = ("okx", "bybit"),
    note: str = "",
    clock_ms: Callable[[], int] = wall_clock_ms,
) -> RecordResult:
    """Nagraj wszystkie wiadomości ze wszystkich połączeń przez `seconds` sekund.

    Kolejność wiadomości = kolejność odbioru w pętli zdarzeń (bez sortowania po zegarze, który
    może się cofnąć przy korekcie NTP). „Wiadomość z danymi” = taka, z której parser wydał
    choć jedno zdarzenie (potwierdzenia subskrypcji i pongi się nie liczą).
    """
    messages: list[Recorded] = []
    stop = asyncio.Event()
    connections = feed.connections(tuple(exchanges))
    data: dict[str, int] = {c.url: 0 for c in connections}

    def sink(url: str) -> Callable[[str, int], None]:
        def on_message(raw: str, received_at_ms: int) -> None:
            messages.append(Recorded(url, received_at_ms, raw))
            try:
                if feed.parse(url, raw, received_at_ms):
                    data[url] += 1
            except (ParseError, ExchangeError):
                pass  # kaseta zostaje dosłowna; błąd zobaczy test na kasecie

        return on_message

    tasks = {
        c.url: asyncio.create_task(
            run_connection(c, sink(c.url), stop, connector, clock_ms=clock_ms)
        )
        for c in connections
    }
    await asyncio.sleep(seconds)
    stop.set()
    await asyncio.wait(tasks.values(), timeout=40)
    errors: dict[str, str] = {}
    for url, task in tasks.items():
        if not task.done():
            task.cancel()
            errors[url] = "połączenie nie zakończyło się w 40 s"
        elif task.exception() is not None:
            errors[url] = repr(task.exception())
        elif task.result().errors:
            errors[url] = f"{task.result().errors} błędów połączenia"
    cassette = Cassette(
        recorded_at=datetime.now(UTC).isoformat(timespec="seconds"),
        note=note,
        pairs=(*feed.symbols, *feed.stables),
        messages=tuple(messages),
    )
    return RecordResult(cassette=cassette, data_messages=data, errors=errors)
