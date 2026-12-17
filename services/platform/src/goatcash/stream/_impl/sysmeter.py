"""Zużycie CPU i pamięci procesu oraz CPU serwera co minutę (krok M1, bramka G20a).

G20a wymaga z raportu 7 dni: CPU procesu `stream` p95 < 60% jednego rdzenia i całego serwera
p95 < 70%. Proces mierzy to sam (bez dostępu do Dockera i Grafany): czas CPU procesu
(`time.process_time`) i liczniki `/proc/stat` hosta (kontener widzi liczniki całej maszyny,
bo `/proc/stat` nie jest izolowany przez cgroups), co minutę różnica od poprzedniego pomiaru.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


def read_proc_stat(path: Path = Path("/proc/stat")) -> tuple[int, int] | None:
    """(zajęte, wszystkie) tyknięcia CPU hosta z pierwszej linii `/proc/stat`."""
    try:
        first = path.read_text("ascii").splitlines()[0].split()
    except (OSError, IndexError):
        return None
    if not first or first[0] != "cpu":
        return None
    values = [int(v) for v in first[1:]]
    idle = values[3] + (values[4] if len(values) > 4 else 0)  # noqa: PLR2004 (idle + iowait)
    total = sum(values[:8])  # user..steal; guest wliczony już w user
    return total - idle, total


def read_rss_mb(path: Path = Path("/proc/self/status")) -> float | None:
    try:
        for line in path.read_text("ascii").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


@dataclass(slots=True)
class SysMeter:
    """Różnice od poprzedniego `sample()`; pierwszy pomiar zwraca tylko pamięć."""

    process_time: Callable[[], float] = time.process_time
    monotonic: Callable[[], float] = time.monotonic
    proc_stat: Callable[[], tuple[int, int] | None] = read_proc_stat
    rss_mb: Callable[[], float | None] = read_rss_mb
    _last: tuple[float, float, tuple[int, int] | None] | None = field(default=None)

    def sample(self) -> dict[str, float | None]:
        now = (self.process_time(), self.monotonic(), self.proc_stat())
        out: dict[str, float | None] = {
            "process_cpu_pct": None,
            "host_cpu_pct": None,
            "rss_mb": self.rss_mb(),
        }
        if self._last is not None:
            cpu0, wall0, host0 = self._last
            wall = now[1] - wall0
            if wall > 0:
                out["process_cpu_pct"] = round(100 * (now[0] - cpu0) / wall, 2)
            if host0 is not None and now[2] is not None:
                busy = now[2][0] - host0[0]
                total = now[2][1] - host0[1]
                if total > 0:
                    out["host_cpu_pct"] = round(100 * busy / total, 2)
        self._last = now
        return out
