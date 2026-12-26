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
z `fsync` (w procesie `run` w wątku, `flush_async`, żeby wolny dysk nie wstrzymywał odbioru
wiadomości), więc awaria procesu traci najwyżej ostatnie sekundy, a nie cały plik; `iter_archive`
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

import asyncio
import gzip
import json
import os
import shutil
import threading
import time
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, cast

BOOK_URL_PREFIX = "book20:"
MAX_BUFFER_BYTES = 128 * 1024 * 1024
GZIP_LEVEL = 6  # poziom 9 kompresuje ok. 3 razy dłużej przy prawie tym samym rozmiarze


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
    flush_ms_max: float = 0.0  # najdłuższy zapis od ostatnich statystyk minutowych


@dataclass(slots=True)
class _Written:
    """Wynik zapisu jednej partii buforów (liczony w wątku, rozliczany w pętli zdarzeń)."""

    free_fraction: float | None = None
    root_error: OSError | None = None
    written: dict[Path, int] = field(default_factory=dict[Path, int])
    failed: dict[Path, OSError] = field(default_factory=dict[Path, OSError])
    duration_ms: float = 0.0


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
    # zapis z wątku (`flush_async`) i ostatni zapis przy zamykaniu nie dopisują naraz do pliku
    _write_lock: threading.Lock = field(default_factory=threading.Lock)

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
        Kompresja i `fsync` blokują wątek wywołujący: w pętli zdarzeń używaj `flush_async`.
        """
        if not self._due(now_ms, force):
            return
        batch = self._take()
        self._settle(batch, self._write(batch))

    async def flush_async(self, now_ms: int, *, force: bool = False) -> None:
        """Jak `flush`, ale kompresja i `fsync` w wątku: pętla zdarzeń dalej odbiera wiadomości.

        Bufory są podmieniane w pętli przed zapisem, więc `add` w tym czasie pisze do nowych;
        nieudane ścieżki wracają na początek swoich buforów (kolejność wierszy zostaje).
        """
        if not self._due(now_ms, force):
            return
        batch = self._take()
        self._settle(batch, await asyncio.to_thread(self._write, batch))

    def _due(self, now_ms: int, force: bool) -> bool:
        if (
            not force
            and self._last_flush_ms is not None
            and now_ms - self._last_flush_ms < self.flush_s * 1000
        ):
            return False
        self._last_flush_ms = now_ms
        return True

    def _take(self) -> dict[Path, list[str]]:
        batch, self._buffers = self._buffers, {}
        return batch

    def _write(self, batch: dict[Path, list[str]]) -> _Written:
        """Zapis partii; nie zmienia stanu archiwum (bezpieczny w wątku)."""
        started = time.perf_counter()
        result = _Written()
        with self._write_lock:
            try:
                self.root.mkdir(parents=True, exist_ok=True)
                result.free_fraction = self._free()
            except OSError as exc:
                result.root_error = exc
            else:
                for path, lines in batch.items():
                    data = gzip.compress(
                        ("\n".join(lines) + "\n").encode("utf-8"),
                        compresslevel=GZIP_LEVEL,
                        mtime=0,
                    )
                    try:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with path.open("ab") as handle:
                            handle.write(data)
                            handle.flush()
                            os.fsync(handle.fileno())
                    except OSError as exc:
                        result.failed[path] = exc
                        continue
                    result.written[path] = len(data)
        result.duration_ms = (time.perf_counter() - started) * 1000
        return result

    def _settle(self, batch: dict[Path, list[str]], result: _Written) -> None:
        """Rozliczenie partii w wątku pętli zdarzeń: statystyki i powrót niezapisanych wierszy."""
        self.stats.flush_ms_max = max(self.stats.flush_ms_max, result.duration_ms)
        for path, lines in batch.items():
            if path in result.written:
                self.stats.bytes_written += result.written[path]
                self.stats.buffered_bytes -= sum(len(line) + 1 for line in lines)
            else:  # nieudany zapis (albo katalog archiwum niedostępny): bufor do następnej próby
                self._buffers[path] = lines + self._buffers.get(path, [])
        if result.root_error is not None:
            self.stats.write_errors += 1
            raise ArchiveWriteError(f"archiwum {self.root}: {result.root_error}") from (
                result.root_error
            )
        if result.free_fraction is not None:
            self.stats.free_fraction = result.free_fraction
        if result.failed:
            self.stats.write_errors += len(result.failed)
            path, exc = next(iter(result.failed.items()))
            raise ArchiveWriteError(f"{len(result.failed)} plików bez zapisu, np. {path}: {exc}")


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
