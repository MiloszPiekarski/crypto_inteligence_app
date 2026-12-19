"""Archiwum surowych danych strumienia na dysku (krok M1, decyzje M22 i M30).

Zbieranie zaczyna się przed zapisem do bazy (decyzja M30): każda wiadomość giełdy poza
kanałami arkusza trafia dosłownie do pliku, a arkusz jako migawka górnych 20 poziomów co
sekundę z lokalnego arkusza (surowe zmiany arkusza Bybit to ok. 1000 wiadomości na sekundę,
ponad 20 GB dziennie bez kompresji; migawki co 1 s to ok. 10 razy mniej). Tabele w bazie
odtworzymy z archiwum tym samym kodem (`Pipeline`), więc nic z dni przed PR a2 nie przepada.

Układ: `<katalog>/<giełda>/<RRRR-MM-DD>/<GG>.<start>.jsonl.gz` według czasu odbioru (UTC);
`<start>` to czas uruchomienia procesu w ms, więc proces po restarcie nigdy nie dopisuje za
członem uciętym przez awarię poprzedniego (taki człon psułby odczyt reszty pliku). Każdy
wiersz: {"url", "received_at_ms", "raw"} jak w kasecie; migawki arkusza mają `url`
`book20:<giełda>` i w `raw` JSON {"symbol", "exchange_ts_ms", "bids", "asks"}. Bufor jest
dopisywany co `flush_s` sekund jako nowy człon gzip (plik wieloczłonowy jest poprawnym gzip),
z `fsync`, więc awaria procesu traci najwyżej ostatnie sekundy, a nie cały plik; `iter_archive`
pomija ucięty albo uszkodzony ostatni człon i zwraca wszystko przed nim. Nieudany zapis
zostawia bufor tej ścieżki do następnej próby (inne ścieżki zapisują się normalnie), a bufor
ma limit `max_buffer_bytes`: powyżej niego nowe wiersze są odrzucane i liczone, zamiast
zapychać pamięć do OOM.

Bezpiecznik miejsca: poniżej `book_min_free` wolnego miejsca (15%) przestajemy zapisywać
migawki arkusza, poniżej `all_min_free` (5%) wszystko; licznik odrzuconych i błąd w logu.
Archiwum samo niczego nie usuwa; stare dni z gotowymi tabelami Parquet usuwa retencja usługi
`stream-compact` (30 dni, decyzja M42 po „tak” właściciela 18.12.2026, `compact.prune_raw`).
"""

from __future__ import annotations

import gzip
import json
import os
import shutil
import time
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, cast

BOOK_URL_PREFIX = "book20:"
MAX_BUFFER_BYTES = 128 * 1024 * 1024
GZIP_LEVEL = 6  # poziom 9 blokuje pętlę zdarzeń ok. 3 razy dłużej przy prawie tym samym rozmiarze


class ArchiveWriteError(OSError):
    """Co najmniej jedna ścieżka nie zapisała się (jej bufor czeka na następną próbę)."""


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
    dropped_backlog: int = 0
    write_errors: int = 0
    buffered_bytes: int = 0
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
    max_buffer_bytes: int = MAX_BUFFER_BYTES
    run_id: str = field(default_factory=lambda: str(time.time_ns() // 1_000_000))
    stats: ArchiveStats = field(default_factory=ArchiveStats)
    _buffers: dict[Path, list[str]] = field(default_factory=dict[Path, list[str]])
    _last_flush_ms: int | None = None

    def _path(self, exchange: str, received_at_ms: int) -> Path:
        moment = datetime.fromtimestamp(received_at_ms / 1000, tz=UTC)
        name = f"{moment:%H}.{self.run_id}.jsonl.gz"
        return self.root / exchange / moment.strftime("%Y-%m-%d") / name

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
        if self.stats.buffered_bytes >= self.max_buffer_bytes:
            self.stats.dropped_backlog += 1
            return
        line = json.dumps(
            {"url": url, "received_at_ms": received_at_ms, "raw": raw}, ensure_ascii=False
        )
        self._buffers.setdefault(self._path(exchange, received_at_ms), []).append(line)
        self.stats.records += 1
        self.stats.bytes_raw += len(line) + 1
        self.stats.buffered_bytes += len(line) + 1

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
        """Dopisz bufory jako nowe człony gzip, gdy minęło `flush_s` albo `force`.

        Zgłasza `ArchiveWriteError`, gdy któraś ścieżka się nie zapisała (po próbie wszystkich).
        """
        if (
            not force
            and self._last_flush_ms is not None
            and now_ms - self._last_flush_ms < self.flush_s * 1000
        ):
            return
        self._last_flush_ms = now_ms
        failed: list[tuple[Path, OSError]] = []
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            self.stats.free_fraction = self._free()
        except OSError as exc:
            self.stats.write_errors += 1
            raise ArchiveWriteError(f"archiwum {self.root}: {exc}") from exc
        for path in list(self._buffers):
            lines = self._buffers[path]
            data = gzip.compress(
                ("\n".join(lines) + "\n").encode("utf-8"), compresslevel=GZIP_LEVEL, mtime=0
            )
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("ab") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                failed.append((path, exc))
                continue
            del self._buffers[path]
            self.stats.bytes_written += len(data)
            self.stats.buffered_bytes -= sum(len(line) + 1 for line in lines)
        if failed:
            self.stats.write_errors += len(failed)
            path, exc = failed[0]
            raise ArchiveWriteError(f"{len(failed)} plików bez zapisu, np. {path}: {exc}")


@dataclass(slots=True)
class ReadStatus:
    """Wynik odczytu pliku archiwum: uszkodzony albo ucięty człon gzip, złe wiersze."""

    damaged: bool = False
    bad_lines: int = 0


def iter_archive(path: Path, status: ReadStatus | None = None) -> Iterator[tuple[str, int, str]]:
    """Wiersze pliku archiwum: (url, received_at_ms, raw), w kolejności zapisu.

    Ucięty albo uszkodzony człon gzip kończy odczyt bez wyjątku (wszystko przed nim jest
    zwracane); z `status` odczyt to zapisuje, a zły wiersz (JSON, kodowanie, brak pola) jest
    liczony i pomijany zamiast przerywać. Bez `status` zły wiersz zgłasza wyjątek.
    Plik jest czytany człon po członie (każdy człon to najwyżej `flush_s` sekund danych).
    """
    data = path.read_bytes()
    while data:
        decoder = zlib.decompressobj(wbits=31)
        try:
            out = decoder.decompress(data)
        except zlib.error:
            if status is not None:
                status.damaged = True
            return
        if not decoder.eof:  # ucięty człon (awaria w trakcie zapisu)
            if status is not None:
                status.damaged = True
            return
        data = decoder.unused_data
        for line in out.splitlines():
            if not line.strip():
                continue
            try:
                row = cast(dict[str, Any], json.loads(line.decode("utf-8")))
                yield str(row["url"]), int(row["received_at_ms"]), str(row["raw"])
            except (UnicodeDecodeError, ValueError, KeyError, TypeError):
                if status is None:
                    raise
                status.bad_lines += 1
