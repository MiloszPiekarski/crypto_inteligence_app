"""Rejestr prób laboratorium (krok M2, decyzja M48).

Każdy przebieg backtestu ma wpis: rodzina i nazwa strategii, parametry, okres, wynik, hash
kodu, hash danych, czas, status. Liczba prób w rodzinie i wariancja ich Sharpe'a zasilają DSR,
więc przebieg bez wpisu zaniżałby korektę: `run_trial` zapisuje wpis także przy błędzie,
a wynik oddaje dopiero po zapisie.

Format: dopisywany plik JSONL (bez bazy, decyzja M41), jedna linia na próbę, `fsync` po każdej.
Każdy wpis ma `prev` = SHA-256 poprzedniej linii, więc usunięcie albo zmiana starszego wpisu
jest widoczna (`verify`).
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from statistics import variance
from typing import Any, cast

GENESIS = "0" * 64


class RegistryError(RuntimeError):
    """Rejestr uszkodzony (zerwany łańcuch hashy) albo niepoprawny wpis."""


def code_hash(paths: Iterable[Path]) -> str:
    """SHA-256 źródeł (posortowane ścieżki, nazwa i treść każdego pliku)."""
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def module_sources(*directories: Path) -> list[Path]:
    return [p for d in directories for p in sorted(d.rglob("*.py"))]


@dataclass(frozen=True, slots=True)
class Trial:
    family: str  # np. „wybicie-z-trendem”: rodzina dla DSR
    name: str
    params: Mapping[str, Any]
    period: tuple[int, int]  # [od, do) w ms
    code_hash: str
    data_hash: str


class TrialRegistry:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = path
        self.clock = clock

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [cast(dict[str, Any], json.loads(line)) for line in lines if line]

    def verify(self) -> int:
        """Sprawdź łańcuch hashy; zwraca liczbę wpisów."""
        prev = GENESIS
        count = 0
        if not self.path.is_file():
            return 0
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line:
                continue
            entry = cast(dict[str, Any], json.loads(line))
            if entry.get("prev") != prev:
                raise RegistryError(f"zerwany łańcuch rejestru przy wpisie {count + 1}")
            prev = hashlib.sha256(line.encode()).hexdigest()
            count += 1
        return count

    def _last_hash(self) -> str:
        if not self.path.is_file():
            return GENESIS
        lines = [x for x in self.path.read_text(encoding="utf-8").splitlines() if x]
        return hashlib.sha256(lines[-1].encode()).hexdigest() if lines else GENESIS

    def head(self) -> str:
        """SHA-256 ostatniej linii (wierzchołek łańcucha); do raportów bramek."""
        return self._last_hash()

    def record(self, trial: Trial, status: str, metrics: Mapping[str, Any]) -> int:
        """Dopisz wpis; zwraca numer próby (od 1). Blokada `flock` na pliku na czas odczytu
        łańcucha i dopisania: równoległe przebiegi (lab-report, brain-study, brain-frozen)
        nie rozwidlą łańcucha (recenzja G20c, Ś10)."""
        if not trial.family or not trial.name:
            raise RegistryError("próba bez rodziny albo nazwy")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                number = self.verify() + 1
                entry = {
                    "n": number,
                    "family": trial.family,
                    "name": trial.name,
                    "params": dict(trial.params),
                    "period": list(trial.period),
                    "code_hash": trial.code_hash,
                    "data_hash": trial.data_hash,
                    "status": status,
                    "metrics": dict(metrics),
                    "recorded_at": round(self.clock(), 3),
                    "prev": self._last_hash(),
                }
                line = json.dumps(entry, ensure_ascii=False, sort_keys=True, allow_nan=False)
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return number

    def family(self, family: str) -> list[dict[str, Any]]:
        return [e for e in self.entries() if e["family"] == family]

    def n_trials(self, family: str) -> int:
        """Liczba prób rodziny do DSR (także nieudanych: każda była próbą)."""
        return len(self.family(family))

    def sharpe_variance(self, family: str, key: str = "sharpe") -> float:
        values = [
            float(e["metrics"][key])
            for e in self.family(family)
            if e["status"] == "ok" and e["metrics"].get(key) is not None
        ]
        return variance(values) if len(values) >= 2 else 0.0  # noqa: PLR2004


def run_trial[T](
    registry: TrialRegistry,
    trial: Trial,
    run: Callable[[], T],
    metrics: Callable[[T], Mapping[str, Any]],
) -> tuple[int, T]:
    """Uruchom próbę i zapisz ją; wynik dopiero po zapisie. Błąd też zostaje wpisem."""
    try:
        result = run()
    except Exception as exc:
        registry.record(trial, "error", {"error": repr(exc)[:500]})
        raise
    number = registry.record(trial, "ok", metrics(result))
    return number, result
