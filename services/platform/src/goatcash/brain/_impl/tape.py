"""Odczyt `agents.json`: minuty z procesu `stream` dla agentów (BA6).

Plik pisze inny proces, a ten rozmawia z internetem, więc wszystko jest sprawdzane: rozmiar,
typy, skończone liczby, rosnące minuty i nic z przyszłości. Jeden zły wiersz odrzuca cały plik,
bo nie wiadomo, czemu jeszcze ufać. Odrzucony plik to brak dowodów z powodem, a nie błąd mózgu.
"""

from __future__ import annotations

import json
import math
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from goatcash.stream.api import CONTRACT, FLOW, TAPE_FILE, TAPE_VERSION

MINUTE_MS = 60_000
MAX_BYTES = 4_000_000
MAX_AGE_MS = 3 * MINUTE_MS
MAX_ROWS = 200
CLOCK_MS = 5_000  # tyle zegar innego procesu może wyprzedzać nasz
SIGNED = frozenset({"imbalance", "funding_rate", "spread_bps"})  # arkusz bywa chwilowo skrzyżowany
Row = tuple[int, tuple[float | None, ...]]


class TapeError(ValueError):
    """Pliku nie da się użyć; treść wyjątku trafia do powodu braku dowodu."""


@dataclass(frozen=True, slots=True)
class PairTape:
    flow: tuple[Row, ...] = ()  # początek minuty i kolumny `FLOW`
    contracts: tuple[Row, ...] = ()  # chwila próbki i kolumny `CONTRACT`
    liquidations: tuple[Row, ...] = ()  # zlikwidowane długie i krótkie w USD


@dataclass(frozen=True, slots=True)
class Tape:
    ts_ms: int
    started_ms: int
    pairs: dict[tuple[str, str], PairTape]


def read_tape(folder: Path | None, now_ms: int) -> Tape:
    if folder is None:
        raise TapeError("nie podłączono danych zbierania")
    tape = parse_tape(read_bytes(folder / TAPE_FILE), now_ms)
    if now_ms - tape.ts_ms > MAX_AGE_MS:
        minutes = (now_ms - tape.ts_ms) // MINUTE_MS
        raise TapeError(f"zbieranie danych nie odświeża się od {minutes} min")
    return tape


def read_bytes(path: Path) -> bytes:
    """Tylko zwykły plik, bez dowiązań i bez czekania na podstawioną kolejkę FIFO."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError as exc:
        raise TapeError("brak pliku ze zbierania danych") from exc
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise TapeError("plik ze zbierania danych nie jest zwykłym plikiem")
        try:
            data = f.read(MAX_BYTES + 1)
        except OSError as exc:
            raise TapeError("pliku ze zbierania danych nie da się odczytać") from exc
    if len(data) > MAX_BYTES:
        raise TapeError("plik ze zbierania danych jest za duży")
    return data


def parse_tape(data: bytes, now_ms: int) -> Tape:
    try:
        raw: Any = json.loads(data)
        if type(raw) is not dict or raw["version"] != TAPE_VERSION:
            raise TapeError("nieznana wersja pliku ze zbierania danych")
        doc = cast("dict[str, Any]", raw)
        ts, started = _time(doc["ts_ms"], now_ms), _time(doc["started_ms"], now_ms)
        pairs: dict[tuple[str, str], PairTape] = {}
        for item in doc["pairs"]:
            key = (_name(item["exchange"]), _name(item["symbol"]))
            if key in pairs:
                raise TapeError("ta sama para dwa razy w pliku ze zbierania danych")
            pairs[key] = PairTape(
                flow=_rows(item["flow"], FLOW, now_ms),
                contracts=_rows(item["contracts"], CONTRACT, now_ms, grid=False),
                liquidations=_rows(item["liquidations"], ("long", "short"), now_ms),
            )
    except TapeError:
        raise
    except (ValueError, TypeError, LookupError, RecursionError, OverflowError) as exc:
        raise TapeError("zepsuty plik ze zbierania danych") from exc
    return Tape(ts, started, pairs)


def _time(value: Any, now_ms: int) -> int:
    if type(value) is not int or not 0 < value <= now_ms + CLOCK_MS:
        raise TapeError("zła chwila w pliku ze zbierania danych")
    return value


def _name(value: Any) -> str:
    if type(value) is not str or not 0 < len(value) <= 40:  # noqa: PLR2004
        raise TapeError("zła nazwa pary w pliku ze zbierania danych")
    return value


def _rows(
    value: Any, columns: tuple[str, ...], now_ms: int, *, grid: bool = True
) -> tuple[Row, ...]:
    if type(value) is not list or len(cast("list[Any]", value)) > MAX_ROWS:
        raise TapeError("za dużo minut w pliku ze zbierania danych")
    out: list[Row] = []
    for row in cast("list[Any]", value):
        ts = _time(row[0], now_ms)
        if len(row) != len(columns) + 1 or (grid and ts % MINUTE_MS) or (out and ts <= out[-1][0]):
            raise TapeError("zła minuta w pliku ze zbierania danych")
        numbers = tuple(_number(v, name) for v, name in zip(row[1:], columns, strict=True))
        out.append((ts, numbers))
    return tuple(out)


def _number(value: Any, name: str) -> float | None:
    if value is None:
        return None
    if type(value) not in {int, float} or not math.isfinite(value):
        raise TapeError("zła liczba w pliku ze zbierania danych")
    if value < 0 and name not in SIGNED:
        raise TapeError("ujemna liczba w pliku ze zbierania danych")
    return float(value)
