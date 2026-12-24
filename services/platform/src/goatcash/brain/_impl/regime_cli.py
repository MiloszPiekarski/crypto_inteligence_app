"""`python -m goatcash.brain regime`: pomiar detektora stanu rynku na historii (BA2).

Czyta tylko dane sprzed zamrożonego okresu (odcięte już przy odczycie plików) i dla każdej godziny
podaje to, co detektor powiedziałby na żywo. Raport odpowiada na pytanie z ADR-0014 (BA-19): czy
detektor nadaje się do podłączenia.

Raport nie podaje „trafności”, bo nazwa opisuje przeszłość, a nie prognozę. Podaje, przez ile godzin
jest odczyt, jak często zmienia się nazwa, co detektor mówił w krachach i jak rynek zachował się
przez następną dobę po każdej nazwie.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.brain._impl.cli import FROZEN_FROM_MS
from goatcash.brain._impl.decision import SURE_REGIME, Regime
from goatcash.brain._impl.live import HOUR_MS, MINUTE_MS, REGIME_HOURS, hourly_matrix
from goatcash.brain._impl.regime import (
    MIN_USUAL_HOURS,
    NAMES,
    VERSION,
    Observations,
    current_regime,
    is_panic,
    observations,
)

FloatArray = npt.NDArray[np.float64]
Readings = list[tuple[int, Regime | None]]
NEXT_HOURS = 24
# Warunek podłączenia (ADR-0014, BA-19), ustalony przed pomiarem.
MIN_COVERAGE = 0.80
MIN_SURE = 0.50
MAX_CHANGES = 2.0  # zmian nazwy na dobę
MIN_NAME = 0.05
MIN_HOT = 0.01
MAX_NAME = 0.80
WINDOW_HOURS = REGIME_HOURS - 24  # na żywo pierwsza doba służy tylko do policzenia zwrotów


def read_hours(
    root: Path, symbols: Sequence[str], end_ms: int
) -> tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]]:
    """Zamknięcia godzin i stawki fundingu OKX sprzed `end_ms`. Godzina bez ostatniej minuty nie
    ma ceny: późniejsze zamknięcie byłoby inną świecą niż ta, którą giełda poda na żywo."""
    hours: dict[str, pl.DataFrame] = {}
    funding: dict[str, pl.DataFrame] = {}
    for symbol in symbols:
        files = sorted((root / "okx" / "perp" / symbol).glob("*.parquet"))
        if files:
            hours[symbol] = (
                pl.scan_parquet(files)
                .filter(pl.col("ts_ms") + MINUTE_MS <= end_ms)
                .filter(pl.col("ts_ms") % HOUR_MS == HOUR_MS - MINUTE_MS)
                .select((pl.col("ts_ms") - (HOUR_MS - MINUTE_MS)).alias("ts_ms"), "close")
                .unique("ts_ms", keep="last")
                .sort("ts_ms")
                .collect()
            )
        rates = root / "derivs" / "okx" / "funding" / f"{symbol}.parquet"
        if rates.is_file():
            funding[symbol] = (
                pl.scan_parquet(rates)
                .filter(pl.col("ts_ms") <= end_ms)
                .select("ts_ms", "value")
                .drop_nulls()
                .sort("ts_ms")
                .collect()
            )
    return hours, funding


@dataclass(frozen=True, slots=True)
class History:
    obs: Observations
    start_ms: int
    market: FloatArray  # skumulowany logarytm: mediana godzinowych zwrotów coinów

    def until(self, hours: int) -> Observations:
        end = self.start_ms + hours * HOUR_MS
        return Observations(self.obs.values[:hours], self.obs.mask[:hours], end)


def load(root: Path, symbols: Sequence[str], end_ms: int) -> History:
    hours, funding = read_hours(root, symbols, end_ms)
    firsts = [int(f["ts_ms"][0]) for f in hours.values() if f.height]
    if not firsts:
        raise FileNotFoundError(f"brak świec w {root / 'okx' / 'perp'}")
    start, stop = min(firsts), end_ms // HOUR_MS * HOUR_MS
    grid = np.arange(start, stop, HOUR_MS)
    closes, rates = hourly_matrix(symbols, hours, funding, grid)
    returns = np.diff(np.log(closes), axis=0)
    seen = np.isfinite(returns).any(axis=1)
    steps = np.zeros(len(grid))
    steps[1:][seen] = np.nanmedian(returns[seen], axis=1)
    return History(observations(closes, rates, stop), start, np.cumsum(steps))


def read_all(history: History) -> Readings:
    """Odczyt każdej godziny z tego samego okna co na żywo, odkąd starcza danych."""
    enough = np.flatnonzero(np.cumsum(history.obs.mask) >= MIN_USUAL_HOURS)
    out: Readings = []
    for t in range(int(enough[0]) if enough.size else len(history.obs.mask), len(history.obs.mask)):
        seen = history.until(t + 1)
        first = max(0, t + 1 - WINDOW_HOURS)
        window = Observations(seen.values[first:], seen.mask[first:], seen.end_ms)
        out.append((t, current_regime(window)))
    return out


def measure(history: History, readings: Readings) -> dict[str, Any]:
    names = [(t, None if r is None else r.name) for t, r in readings]
    known = [n for _, n in names if n is not None]
    changes = sum(a is not None and b is not None and a != b for (_, a), (_, b) in pairwise(names))
    after: defaultdict[str, list[tuple[float, float]]] = defaultdict(list)
    for t, name in names[::NEXT_HOURS]:  # co dobę, żeby okna się nie nakładały
        if name is not None and t + NEXT_HOURS < len(history.market):
            path = history.market[t : t + NEXT_HOURS + 1]
            moves = np.diff(path)
            after[name].append((float(path[-1] - path[0]), float(np.sqrt(np.sum(moves**2)))))
    crash = [
        "brak" if n is None else n
        for t, n in names
        if history.obs.mask[t] and is_panic(history.obs.values[t])
    ]
    sure = [r.match >= SURE_REGIME for _, r in readings if r is not None]
    days = len(names) / 24
    return {
        "detector": VERSION,
        "hours": len(names),
        "coverage": len(known) / len(names),
        "sure_share": sum(sure) / len(sure) if sure else None,
        "names": {k: v / len(known) for k, v in sorted(Counter(known).items())},
        "changes_per_day": changes / days,
        "panic_hours": dict(sorted(Counter(crash).items())),
        "next_day": {
            name: {
                "days": len(rows),
                "median_return": float(np.median([r for r, _ in rows])),
                "median_volatility": float(np.median([v for _, v in rows])),
            }
            for name, rows in sorted(after.items())
        },
    }


def problems(report: dict[str, Any]) -> list[str]:
    """Niespełnione warunki podłączenia; pusta lista = detektor można włączyć."""
    names: dict[str, float] = report["names"]
    rules = {
        f"odczyt przez co najmniej {MIN_COVERAGE:.0%} godzin": report["coverage"] >= MIN_COVERAGE,
        f"pewny przez co najmniej {MIN_SURE:.0%} odczytów": (
            (report["sure_share"] or 0.0) >= MIN_SURE
        ),
        f"najwyżej {MAX_CHANGES:g} zmiany nazwy na dobę": report["changes_per_day"] <= MAX_CHANGES,
        "każda nazwa się zdarza": all(
            names.get(n, 0.0) >= (MIN_HOT if n == "hot_up" else MIN_NAME) for n in NAMES
        ),
        f"żadna nazwa ponad {MAX_NAME:.0%} odczytów": max(names.values(), default=1.0) <= MAX_NAME,
        "każda godzina krachu to panika": set(report["panic_hours"]) == {"panic"},
    }
    return [text for text, ok in rules.items() if not ok]


def yearly(history: History, readings: Readings) -> dict[str, dict[str, float]]:
    """Udział nazw w każdym roku, do porównania z tym, co na rynku było widać."""
    years: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for t, r in readings:
        year = datetime.fromtimestamp((history.start_ms + t * HOUR_MS) / 1000, tz=UTC).year
        years[str(year)]["brak" if r is None else r.name] += 1
    return {y: {n: k / c.total() for n, k in sorted(c.items())} for y, c in sorted(years.items())}


def regime_from_args(argv: Sequence[str]) -> int:
    from goatcash.stream.api import Feed  # noqa: PLC0415 (lista par; proces na żywo jej nie zna)

    parser = argparse.ArgumentParser(prog="python -m goatcash.brain regime")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="raport JSON")
    args = parser.parse_args(argv)
    try:
        history = load(args.history_root, Feed.from_universe().symbols, FROZEN_FROM_MS)
    except FileNotFoundError as exc:
        sys.stderr.write(f"bez wyniku: {exc}\n")
        return 1
    readings = read_all(history)
    if not readings:
        sys.stderr.write("bez wyniku: za mało historii\n")
        return 1
    report = measure(history, readings) | {"years": yearly(history, readings)}
    report["problems"] = problems(report)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    args.out.write_text(text + "\n", encoding="utf-8")
    _say(text)
    _say("detektor: " + ("; ".join(report["problems"]) or "warunki spełnione"))
    return 0


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()
