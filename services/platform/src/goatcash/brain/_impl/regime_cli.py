"""`python -m goatcash.brain regime`: pomiar detektora stanu rynku na historii (BA2).

Czyta tylko dane sprzed zamrożonego okresu (odcięte już przy odczycie plików) i dla każdej godziny
podaje to, co detektor powiedziałby na żywo. Raport odpowiada na pytanie z ADR-0014 (BA-19): czy
detektor nadaje się do podłączenia.

Raport nie podaje „trafności”, bo nazwa opisuje przeszłość, a nie prognozę. Podaje, przez ile godzin
jest odczyt, jak często zmienia się nazwa, czy zgadza się z nią sam BTC (też w krachach) i jak rynek
zachował się przez następną dobę po każdej nazwie.
"""

from __future__ import annotations

import argparse
import json
import math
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
    PANIC_TREND,
    VERSION,
    Observations,
    after_crash,
    current_regime,
    observations,
)

FloatArray = npt.NDArray[np.float64]
Readings = list[tuple[int, Regime | None]]
NEXT_HOURS = 24
BTC = "BTC-USDT"
# Warunki podłączenia (ADR-0014, BA-19), ustalone przed pomiarem.
MIN_COVERAGE = 0.80  # bez doby po krachu, w której nazwy nie ma celowo
# Odczyt w każdym roku, w którym jest co najmniej YEAR_HOURS godzin. Zmienione PO drugim pomiarze
# (BA-19): godzina sprzed FUNDING_FROM_MS bez nazwy tylko z braku stawki nie obciąża wyniku, bo
# nasze archiwum OKX zaczyna się 31.08.2021. Data jest stała: późniejszy początek to błąd danych.
MIN_YEAR = 0.70
FUNDING_FROM_MS = int(datetime(2021, 9, 1, tzinfo=UTC).timestamp() * 1000)
YEAR_HOURS = 90 * 24
MIN_SURE = 0.50
MAX_CHANGES = 2.0  # zmian nazwy na dobę
MIN_NAME = 0.05
MIN_HOT = 0.01
MAX_NAME = 0.80
MIN_AGREE = 0.70  # w tylu godzinach wzrostu (spadku) sam BTC też zyskał (stracił) przez 7 dni
MAX_SIDE = 0.60  # tydzień BTC w rynku bocznym wobec tygodnia BTC we wzroście i spadku
MIN_CRASH = 0.50  # tyle godzin krachu BTC nazwanych paniką (reszta: odmowa albo spadek)
MAX_LONG = 0.02  # i najwyżej tyle z nazwą, która dopuszcza zwykłe kupno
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
    btc: FloatArray  # logarytm ceny BTC, do sprawdzenia nazw niezależną miarą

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
    logs = np.log(closes)
    returns = np.diff(logs, axis=0)
    seen = np.isfinite(returns).any(axis=1)
    steps = np.zeros(len(grid))
    steps[1:][seen] = np.nanmedian(returns[seen], axis=1)
    return History(
        observations(closes, rates, stop), start, np.cumsum(steps), logs[:, symbols.index(BTC)]
    )


def read_all(history: History) -> Readings:
    """Odczyt każdej godziny z tego samego okna co na żywo, odkąd starcza danych."""
    enough = np.flatnonzero(np.cumsum(history.obs.mask) >= MIN_USUAL_HOURS)
    out: Readings = []
    for t in range(int(enough[0]) if enough.size else len(history.obs.mask), len(history.obs.mask)):
        out.append((t, current_regime(_window(history, t))))
    return out


def _window(history: History, t: int) -> Observations:
    seen = history.until(t + 1)
    first = max(0, t + 1 - WINDOW_HOURS)
    return Observations(seen.values[first:], seen.mask[first:], seen.end_ms)


def _named_with_funding(history: History, t: int) -> bool:
    """Czy godzina miałaby nazwę, gdyby funding był znany (stawka zero)?"""
    window = _window(history, t)
    values = window.values.copy()
    values[:, 2] = np.where(np.isfinite(values[:, 2]), values[:, 2], 0.0)
    return current_regime(Observations(values, window.mask, window.end_ms)) is not None


def _btc_move(history: History, t: int, hours: int) -> float:
    return float(history.btc[t] - history.btc[t - hours]) if t >= hours else math.nan


def against_btc(history: History, names: list[tuple[int, str | None]]) -> dict[str, Any]:
    """Nazwy sprawdzone samym BTC, którego detektor osobno nie zna: czy wzrost to wzrost, bok to
    bok, a krach to panika."""
    week: defaultdict[str, list[float]] = defaultdict(list)
    crash: Counter[str] = Counter()
    for t, name in names:
        if _btc_move(history, t, 24) <= PANIC_TREND:
            crash[name or "brak"] += 1
        move = _btc_move(history, t, 7 * 24)
        if name is not None and math.isfinite(move):
            week["up" if name in {"calm_up", "hot_up"} else name].append(move)
    size = {n: float(np.median(np.abs(v))) for n, v in week.items()}
    trend = min(size.get("up", 0.0), size.get("down", 0.0))
    return {
        "up_agrees": float(np.mean(np.array(week["up"]) > 0)) if week["up"] else 0.0,
        "down_agrees": float(np.mean(np.array(week["down"]) < 0)) if week["down"] else 0.0,
        "side_size": size["range"] / trend if trend > 0 and "range" in size else math.inf,
        "crash_hours": dict(sorted(crash.items())),
    }


def measure(history: History, readings: Readings) -> dict[str, Any]:
    names = [(t, None if r is None else r.name) for t, r in readings]
    known = [n for _, n in names if n is not None]
    changes = sum(a != b for a, b in pairwise(known))
    after: defaultdict[str, list[tuple[float, float]]] = defaultdict(list)
    for t, name in names[::NEXT_HOURS]:  # co dobę, żeby okna się nie nakładały
        if name is not None and t + NEXT_HOURS < len(history.market):
            path = history.market[t : t + NEXT_HOURS + 1]
            moves = np.diff(path)
            after[name].append((float(path[-1] - path[0]), float(np.sqrt(np.sum(moves**2)))))
    quiet = sum(n is None and after_crash(history.until(t + 1)) for t, n in names)
    sure = [r.match >= SURE_REGIME for _, r in readings if r is not None]
    return {
        "detector": VERSION,
        "hours": len(names),
        "hours_after_crash": quiet,
        "coverage": len(known) / max(len(names) - quiet, 1),
        "sure_share": sum(sure) / len(sure) if sure else 0.0,
        "names": {k: v / len(known) for k, v in sorted(Counter(known).items())},
        "changes_per_day": changes * 24 / len(names),
        "btc": against_btc(history, names),
        "next_day": {
            name: {
                "days": len(rows),
                "median_return": float(np.median([r for r, _ in rows])),
                "median_volatility": float(np.median([v for _, v in rows])),
            }
            for name, rows in sorted(after.items())
        },
        "years": yearly(history, readings),
        "funding_in_time": funding_in_time(history),
        "funding_gaps": funding_gaps(history),
    }


def problems(report: dict[str, Any]) -> list[str]:
    """Niespełnione warunki podłączenia; pusta lista = detektor można włączyć."""
    names: dict[str, float] = report["names"]
    btc: dict[str, Any] = report["btc"]
    crash: dict[str, int] = btc["crash_hours"]
    hours = max(sum(crash.values()), 1)
    long = sum(crash.get(n, 0) for n in ("calm_up", "hot_up", "range"))
    nervous = {n: d["median_volatility"] for n, d in report["next_day"].items()}
    by_year: dict[str, dict[str, float]] = report["years"]
    years = list(by_year.values())
    whole = [y["read_or_no_funding"] for y in years if y["hours"] >= YEAR_HOURS]
    later = [y["funding_coverage"] for y in years if y["funding_hours"] >= YEAR_HOURS]
    rules = {
        f"odczyt przez co najmniej {MIN_COVERAGE:.0%} godzin poza dobą po krachu": (
            report["coverage"] >= MIN_COVERAGE
        ),
        f"odczyt przez co najmniej {MIN_YEAR:.0%} godzin każdego roku (przed 09.2021 bez godzin, "
        "którym brakuje tylko fundingu)": bool(whole) and min(whole) >= MIN_YEAR,
        f"od 09.2021 odczyt przez co najmniej {MIN_YEAR:.0%} godzin każdego roku bez wyjątków": (
            bool(later) and min(later) >= MIN_YEAR
        ),
        "rok 2020 jest w danych": by_year.get("2020", {}).get("hours", 0) >= YEAR_HOURS,
        "funding jest w danych od 09.2021": report["funding_in_time"],
        f"pewny przez co najmniej {MIN_SURE:.0%} odczytów": report["sure_share"] >= MIN_SURE,
        f"najwyżej {MAX_CHANGES:g} zmiany nazwy na dobę": report["changes_per_day"] <= MAX_CHANGES,
        "każda nazwa się zdarza": all(
            names.get(n, 0.0) >= (MIN_HOT if n == "hot_up" else MIN_NAME) for n in NAMES
        ),
        f"żadna nazwa ponad {MAX_NAME:.0%} odczytów": max(names.values(), default=1.0) <= MAX_NAME,
        f"we wzroście BTC zyskał w {MIN_AGREE:.0%} godzin": btc["up_agrees"] >= MIN_AGREE,
        f"w spadku BTC stracił w {MIN_AGREE:.0%} godzin": btc["down_agrees"] >= MIN_AGREE,
        "w rynku bocznym BTC rusza się wyraźnie mniej": btc["side_size"] <= MAX_SIDE,
        "po przegrzanym wzroście doba bardziej nerwowa niż po spokojnym": (
            nervous.get("hot_up", 0.0) > nervous.get("calm_up", math.inf)
        ),
        f"krach BTC to panika w {MIN_CRASH:.0%} godzin": crash.get("panic", 0) / hours >= MIN_CRASH,
        "w krachu BTC nie ma nazw dopuszczających kupno": long / hours <= MAX_LONG,
    }
    return [text for text, ok in rules.items() if not ok]


def notes(report: dict[str, Any]) -> list[str]:
    """Co człowiek ma sprawdzić przed włączeniem detektora (BA-19). Nie blokuje samo z siebie."""
    out = [
        f"{y}: {share:.1%} poniżej {MIN_COVERAGE:.0%}, wymagane osobne wyjaśnienie (BA-19)"
        for y in ("2020", "2021")
        if (share := report["years"].get(y, {}).get("read_or_no_funding", 1.0)) < MIN_COVERAGE
    ]
    gaps = [f"przerwa w fundingu: {a} – {b}" for a, b in report["funding_gaps"]]
    return out + gaps


def funding_in_time(history: History) -> bool:
    """Czy pierwszy funding jest w danych najpóźniej w dniu, od którego go wymagamy? Bez tego
    zgubione stare pliki udawałyby historię bez fundingu."""
    known = np.flatnonzero(history.obs.mask & np.isfinite(history.obs.values[:, 2]))
    return bool(known.size) and history.start_ms + int(known[0]) * HOUR_MS <= FUNDING_FROM_MS


def funding_gaps(history: History) -> list[list[str]]:
    """Przerwy w fundingu od `FUNDING_FROM_MS` (pierwsza godzina bez stawki, pierwsza ze stawką)."""
    first = max((FUNDING_FROM_MS - history.start_ms) // HOUR_MS, 0)
    gone = ~np.isfinite(history.obs.values[first:, 2])
    edges = np.flatnonzero(np.diff(np.concatenate(([False], gone, [False])).astype(int)))
    dates = [
        datetime.fromtimestamp(
            history.start_ms / 1000 + (first + int(e)) * 3600, tz=UTC
        ).isoformat()
        for e in edges
    ]
    return [dates[i : i + 2] for i in range(0, len(dates), 2)]


def yearly(history: History, readings: Readings) -> dict[str, dict[str, float]]:
    """Udział nazw w każdym roku i z czego biorą się braki.

    `read_or_no_funding`: godziny z nazwą i te sprzed `FUNDING_FROM_MS`, którym do nazwy brakuje
    tylko stawki. `funding_*`: godziny od tej daty, bez żadnego usprawiedliwienia. `after_crash`:
    godziny bez nazwy w dobie po krachu (celowo, ale liczą się jako brak)."""
    since = (FUNDING_FROM_MS - history.start_ms) / HOUR_MS
    years: defaultdict[str, Counter[str]] = defaultdict(Counter)
    extra: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for t, r in readings:
        moment = datetime.fromtimestamp((history.start_ms + t * HOUR_MS) / 1000, tz=UTC)
        year = str(moment.year)
        years[year]["brak" if r is None else r.name] += 1
        extra[year]["hours"] += t >= since
        extra[year]["named"] += t >= since and r is not None
        extra[year]["crash"] += r is None and after_crash(history.until(t + 1))
        if r is None and not math.isfinite(history.obs.values[t, 2]):
            extra[year]["early" if t < since else "late"] += _named_with_funding(history, t)
    return {
        y: {
            "hours": c.total(),
            "funding_hours": extra[y]["hours"],
            "funding_coverage": extra[y]["named"] / max(extra[y]["hours"], 1),
            "read_or_no_funding": (c.total() - c["brak"] + extra[y]["early"]) / c.total(),
            "no_funding_before": extra[y]["early"] / c.total(),
            "no_funding_later": extra[y]["late"] / c.total(),
            "after_crash": extra[y]["crash"] / c.total(),
        }
        | {n: k / c.total() for n, k in sorted(c.items())}
        for y, c in sorted(years.items())
    }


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
    report = measure(history, readings)
    report["problems"] = problems(report)
    report["notes"] = notes(report)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    args.out.write_text(text + "\n", encoding="utf-8")
    _say(text)
    _say("detektor: " + ("; ".join(report["problems"]) or "warunki spełnione"))
    for note in report["notes"]:
        _say(f"uwaga: {note}")
    return 1 if report["problems"] else 0  # zielony przebieg to dowód bramki G21a


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()
