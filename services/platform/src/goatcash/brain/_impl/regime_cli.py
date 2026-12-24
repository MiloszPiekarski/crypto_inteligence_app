"""`python -m goatcash.brain regime`: uczenie detektora stanu rynku i pomiar na historii (BA2).

Dwa tryby:

- domyślny **pomiar**: tylko dane sprzed zamrożonego okresu (odcięte już przy odczycie plików).
  Model uczony co 45 dni na całej wcześniejszej historii czyta następne 45 dni, których nie
  widział, tą samą funkcją co na żywo. Raport odpowiada na pytanie z ADR-0014 (BA-10): czy
  detektor nadaje się do podłączenia;
- `--live`: jeden model z całej historii do pliku dla procesu na żywo. Bez żadnych statystyk na
  zamrożonym okresie, żeby nikt nie poprawiał według niego progów.

Prawdziwych nazw stanów nikt nie zna, więc raport nie podaje „trafności”. Podaje to, co da się
sprawdzić: ile uczeń odmówiło, przez ile godzin jest odczyt, jak często zmienia się nazwa, co
detektor mówił w krachach i jak rynek zachował się przez następną dobę po każdej nazwie.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.brain._impl.cli import FROZEN_FROM_MS
from goatcash.brain._impl.decision import SURE_REGIME, Regime
from goatcash.brain._impl.live import HOUR_MS, MINUTE_MS, hourly_matrix
from goatcash.brain._impl.regime import (
    MAX_MODEL_AGE_MS,
    MIN_FIT_DAYS,
    Observations,
    RegimeError,
    RegimeModel,
    current_regime,
    fit_regimes,
    is_panic,
    observations,
)

FloatArray = npt.NDArray[np.float64]
BLOCK_HOURS = MAX_MODEL_AGE_MS // HOUR_MS
WINDOW_HOURS = 31 * 24  # tyle wstecz sięga odczyt (30 kroków po dobie i godziny do średniej)
NEXT_HOURS = 24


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


@dataclass(slots=True)
class Tally:
    fits: int = 0
    refused: list[str] = field(default_factory=list[str])
    readings: list[tuple[int, Regime | None]] = field(
        default_factory=list[tuple[int, Regime | None]]
    )


def walk_forward(
    history: History,
    *,
    fit: Callable[[Observations], RegimeModel] = fit_regimes,
    log: Callable[[str], object] = lambda _text: None,
) -> Tally:
    """Uczenie co 45 dni na wszystkim, co było wcześniej, i odczyt następnych 45 dni."""
    tally = Tally()
    total = len(history.obs.mask)
    observed = np.cumsum(history.obs.mask)
    ready = np.flatnonzero(observed >= (MIN_FIT_DAYS + 30) * 24)
    if not ready.size:
        raise RegimeError("za mało historii na jedno uczenie")
    for start in range(int(ready[0]) + 1, total, BLOCK_HOURS):
        stop = min(start + BLOCK_HOURS, total)
        tally.fits += 1
        day = _day(history.start_ms + start * HOUR_MS)
        try:
            model = fit(history.until(start))
        except RegimeError as exc:
            tally.refused.append(f"{day}: {exc}")
            log(f"{day}: odmowa ({exc})")
            tally.readings += [(t, None) for t in range(start, stop)]
            continue
        log(f"{day}: model {model.model_id}")
        for t in range(start, stop):
            seen = history.until(t + 1)
            first = max(0, t + 1 - WINDOW_HOURS)
            window = Observations(seen.values[first:], seen.mask[first:], seen.end_ms)
            tally.readings.append((t, current_regime(model, window)))
    return tally


def measure(history: History, tally: Tally) -> dict[str, Any]:
    """Liczby do raportu. Tylko opis, bez progów „zdał / nie zdał”."""
    names = [(t, None if r is None else r.name) for t, r in tally.readings]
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
    sure = [r.match >= SURE_REGIME for _, r in tally.readings if r is not None]
    days = len(names) / 24
    return {
        "fits": tally.fits,
        "refused": tally.refused,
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


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%d")


def regime_from_args(argv: Sequence[str]) -> int:
    from goatcash.stream.api import Feed  # noqa: PLC0415 (lista par; proces na żywo jej nie zna)

    parser = argparse.ArgumentParser(prog="python -m goatcash.brain regime")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="raport JSON albo plik modelu")
    parser.add_argument("--live", action="store_true", help="model dla procesu na żywo")
    args = parser.parse_args(argv)
    symbols = Feed.from_universe().symbols
    end_ms = int(time.time() * 1000) if args.live else FROZEN_FROM_MS
    try:
        history = load(args.history_root, symbols, end_ms)
        if args.live:
            text = fit_regimes(_trimmed(history)).to_json()
        else:
            report = measure(history, walk_forward(history, log=_say))
            text = json.dumps(report, ensure_ascii=False, indent=2)
            _say(text)
    except (RegimeError, FileNotFoundError) as exc:
        # przy `--live` powód zawierałby liczby z zamrożonego okresu
        why = "model odmówił albo brak danych" if args.live else str(exc)
        sys.stderr.write(f"bez wyniku: {why}\n")
        return 1
    tmp = args.out.with_suffix(args.out.suffix + ".tmp")
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(args.out)
    return 0


def _trimmed(history: History) -> Observations:
    """Historia z serwera kończy się kilka godzin temu: model ma pamiętać prawdziwy koniec."""
    seen = np.flatnonzero(history.obs.mask)
    if not seen.size:
        raise RegimeError("za mało historii: brak obserwacji")
    return history.until(int(seen[-1]) + 1)


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()
