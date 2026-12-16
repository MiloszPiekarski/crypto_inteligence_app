"""Archiwum surowych danych strumienia na dysku (krok M1, decyzje M22 i M30).

Zbieranie zaczyna się przed zapisem do bazy (decyzja M30): każda wiadomość giełdy poza
kanałami arkusza trafia dosłownie do pliku, a arkusz jako migawka górnych 20 poziomów co
sekundę z lokalnego arkusza (surowe zmiany arkusza Bybit to ok. 1000 wiadomości na sekundę,
ponad 20 GB dziennie bez kompresji; migawki co 1 s to ok. 10 razy mniej). Tabele w bazie
odtworzymy z archiwum tym samym kodem (`Pipeline`), więc nic z dni przed PR a2 nie przepada.

Układ: `<katalog>/<giełda>/<RRRR-MM-DD>/<GG>.jsonl.gz` według czasu odbioru (UTC). Każdy
wiersz: {"url", "received_at_ms", "raw"} jak w kasecie; migawki arkusza mają `url`
`book20:<giełda>` i w `raw` JSON {"symbol", "exchange_ts_ms", "bids", "asks"}. Bufor jest
dopisywany co `flush_s` sekund jako nowy człon gzip (plik wieloczłonowy jest poprawnym gzip),
więc awaria procesu traci najwyżej ostatnie sekundy, a nie cały plik.

Bezpiecznik miejsca: poniżej `book_min_free` wolnego miejsca (15%) przestajemy zapisywać
migawki arkusza, poniżej `all_min_free` (5%) wszystko; licznik odrzuconych i błąd w logu.
Archiwum niczego nie usuwa (usuwanie danych tylko jawną decyzją właściciela, W4).
"""

from __future__ import annotations

import gzip
import json
import shutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, cast

BOOK_URL_PREFIX = "book20:"


class DiskUsage(NamedTuple):
    total: int
    used: int
    free: int


@dataclass(slots=True)
class ArchiveStats:
    records: int = 0
    bytes_raw: int = 0
    bytes_written: int = 0
    dropped_book: int = 0
    dropped_all: int = 0
    free_fraction: float = 1.0


@dataclass(slots=True)
class RawArchive:
    root: Path
    flush_s: float = 10.0
    book_min_free: float = 0.15
    all_min_free: float = 0.05
    disk_usage: Callable[[Path], DiskUsage] = field(
        default=lambda p: DiskUsage(*shutil.disk_usage(p))
    )
    stats: ArchiveStats = field(default_factory=ArchiveStats)
    _buffers: dict[Path, list[str]] = field(default_factory=dict[Path, list[str]])
    _last_flush_ms: int | None = None

    def _path(self, exchange: str, received_at_ms: int) -> Path:
        moment = datetime.fromtimestamp(received_at_ms / 1000, tz=UTC)
        return self.root / exchange / moment.strftime("%Y-%m-%d") / f"{moment:%H}.jsonl.gz"

    def _free(self) -> float:
        usage = self.disk_usage(self.root)
        return usage.free / usage.total if usage.total else 0.0

    def add(self, exchange: str, url: str, received_at_ms: int, raw: str) -> None:
        """Dodaj wiersz do bufora (zapis na dysk w `flush`)."""
        is_book = url.startswith(BOOK_URL_PREFIX)
        if self.stats.free_fraction < self.all_min_free:
            self.stats.dropped_all += 1
            return
        if is_book and self.stats.free_fraction < self.book_min_free:
            self.stats.dropped_book += 1
            return
        line = json.dumps(
            {"url": url, "received_at_ms": received_at_ms, "raw": raw}, ensure_ascii=False
        )
        self._buffers.setdefault(self._path(exchange, received_at_ms), []).append(line)
        self.stats.records += 1
        self.stats.bytes_raw += len(line) + 1

    def add_book(  # noqa: PLR0913, PLR0917
        self,
        exchange: str,
        symbol: str,
        exchange_ts_ms: int,
        received_at_ms: int,
        bids: list[tuple[str, str]],
        asks: list[tuple[str, str]],
    ) -> None:
        raw = json.dumps(
            {"symbol": symbol, "exchange_ts_ms": exchange_ts_ms, "bids": bids, "asks": asks}
        )
        self.add(exchange, BOOK_URL_PREFIX + exchange, received_at_ms, raw)

    def flush(self, now_ms: int, *, force: bool = False) -> None:
        """Dopisz bufory jako nowe człony gzip, gdy minęło `flush_s` albo `force`."""
        if (
            not force
            and self._last_flush_ms is not None
            and now_ms - self._last_flush_ms < self.flush_s * 1000
        ):
            return
        self._last_flush_ms = now_ms
        self.root.mkdir(parents=True, exist_ok=True)
        self.stats.free_fraction = self._free()
        buffers, self._buffers = self._buffers, {}
        for path, lines in buffers.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            data = gzip.compress(("\n".join(lines) + "\n").encode("utf-8"), mtime=0)
            with path.open("ab") as handle:
                handle.write(data)
            self.stats.bytes_written += len(data)


def iter_archive(path: Path) -> Iterator[tuple[str, int, str]]:
    """Wiersze pliku archiwum: (url, received_at_ms, raw), w kolejności zapisu."""
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                row = cast(dict[str, Any], json.loads(line))
                yield str(row["url"]), int(row["received_at_ms"]), str(row["raw"])
