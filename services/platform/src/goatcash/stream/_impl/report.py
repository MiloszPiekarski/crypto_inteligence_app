"""Raport 7 dni zbierania danych (krok M1, PR c; bramka G20a, `testy.md` 3c).

Liczy z wolumenu `streamdata` (tylko odczyt), bez bazy i bez logów:

- **świece 1 min z WebSocket** (archiwum surowe, kanały `candle1m` i `kline.1`, zamknięte):
  minuty obecne i dziury na parę, giełdę i rynek w oknie od pierwszej do ostatniej świecy;
  dziura **uzupełniona z REST**, gdy jej minuta jest w historii `stream-history` (Parquet),
  a **czeka na REST**, gdy jest młodsza niż ostatnie pobranie tego miesiąca;
- **WebSocket a REST**: dla minut obecnych w obu źródłach największa względna różnica OHLC
  i wolumenu (kryterium G20a: te same świece, 1e-9);
- **opóźnienie odbioru** (czas odbioru − czas giełdy) z co `latency_every`-tej wiadomości
  (deterministyczna próbka, bo pełne przeliczenie tygodnia trwałoby godzinę): p50, p99;
- **CPU i pamięć** z minutowych statystyk procesu w archiwum (`stats:minute`): p95 CPU
  procesu (% jednego rdzenia), p95 CPU serwera, maks. RSS, pokrycie minut (czas działania);
- **miejsce**: bajty archiwum i dziennych tabel Parquet (decyzja M38) na dzień, historia,
  średni przyrost z pełnych dni i prognoza na 12 miesięcy względem pojemności wolumenu
  (kryterium ≤ 70%, inaczej decyzja W4);
- **likwidacje** na giełdę (OKX `liquidation-orders` to próbka, decyzja M29);
- **historia**: z manifestów serii pierwszy miesiąc z danymi, wiersze, brakujące minuty na rok
  i liczba par z danymi w każdym roku.

Wynik: słownik (JSON) i tekst Markdown. Progi G20a liczy `verdict`; raport niczego nie zmienia.
"""

from __future__ import annotations

import contextlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import polars as pl

from goatcash.stream._impl.archive import BOOK_URL_PREFIX, ReadStatus, iter_archive
from goatcash.stream._impl.compact import MIN_KEEP_DAYS, retention_policy
from goatcash.stream._impl.derivs_history import derivs_report
from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.history import load_manifest
from goatcash.stream._impl.parse import OKX_BUSINESS_URL, OKX_PUBLIC_URL
from goatcash.stream._impl.runner import DERIV_URL_PREFIX, RUN_URL
from goatcash.stream._impl.types import (
    MINUTE_MS,
    Derivative,
    ExchangeError,
    Kline,
    Liquidation,
    ParseError,
)

DAY_MS = 86_400_000
LATENCY_CAP_MS = 120_000
KLINE_MARKERS = ('"candle1m"', '"topic":"kline.')
FILE_RE = re.compile(r"^(\d{2})\.(\d+)\.jsonl\.gz$")
# kasety i archiwum sprzed przejścia OKX na port 443 (decyzja M33)
OLD_OKX = {
    OKX_PUBLIC_URL.replace(":443", ":8443"): OKX_PUBLIC_URL,
    OKX_BUSINESS_URL.replace(":443", ":8443"): OKX_BUSINESS_URL,
}
G20A = {"latency_p99_ms": 5000, "process_cpu_p95": 60.0, "host_cpu_p95": 70.0, "volume_pct": 70.0}
WS_COVERAGE = 0.99  # minut z WebSocket na serię w oknie (reszta z REST: restarty, wdrożenia)
HISTORY_YEARS = 3  # „historia 3–5 lat”: od tylu lat co najmniej BTC i ETH spot na obu giełdach
HISTORY_CORE = ("BTC-USDT", "ETH-USDT")
ARCHIVE_LOSS_KEYS = (
    "archive_dropped_all",
    "archive_dropped_backlog",
    "archive_dropped_book",
    "archive_write_errors",
)
VERDICT_KEYS = frozenset(
    {
        "week_of_data",
        "ws_coverage_99",
        "no_unfilled_candle_gaps",
        "ws_equals_rest",
        "latency_p99_under_5s",
        "process_cpu_p95_under_60",
        "host_cpu_p95_under_70",
        "projection_12m_under_70pct",
        "archive_readable",
        "archive_no_drops",
        "liquidations_on_both_exchanges",
        "history_3y",
    }
)

SeriesKey = tuple[str, str, str]  # giełda, para, rynek
Ohlcv = tuple[float, float, float, float, float]
# Dziura młodsza niż ostatnie pobranie REST może jeszcze czekać na kolejny przebieg historii
# (co 6 h); dłużej czeka tylko, gdy historia działa (ostatnie pobranie nie starsze niż 7 h).
REST_LAG_MS = 7 * 3_600_000
CLOSE_MARGIN_MS = 2 * MINUTE_MS


def _date_dirs(root: Path, name: str, since_ms: int) -> Iterator[Path]:
    since = datetime.fromtimestamp(since_ms / 1000, tz=UTC).strftime("%Y-%m-%d")
    base = root / name
    if not base.is_dir():
        return
    for day in sorted(p for p in base.iterdir() if p.is_dir()):
        if day.name >= since:
            yield day


def _files(day: Path) -> list[Path]:
    return sorted(p for p in day.iterdir() if FILE_RE.match(p.name))


HOST_BUSY_PCT = 60.0


def busy_hours(stats: list[dict[str, Any]], limit: int = 24) -> list[dict[str, Any]]:
    """Godziny UTC z minutami, w których CPU serwera ≥ 60% (diagnoza p95 G20a: wdrożenia,
    skany, pobieranie historii): godzina, liczba takich minut, maksimum; najwięcej minut
    najpierw. Tylko podgląd, nie kryterium."""
    busy: dict[str, list[float]] = defaultdict(list)
    for st in stats:
        host, ts = st.get("host_cpu_pct"), st.get("ts_ms")
        if isinstance(host, (int, float)) and isinstance(ts, int) and host >= HOST_BUSY_PCT:
            hour = datetime.fromtimestamp(ts / 1000, tz=UTC).strftime("%Y-%m-%d %H")
            busy[hour].append(float(host))
    ranked = sorted(busy.items(), key=lambda item: (-len(item[1]), item[0]))[:limit]
    return [{"hour": h, "minutes": len(v), "max": max(v)} for h, v in ranked]


def host_load(root: Path, now_ms: int, days: int) -> list[dict[str, Any]]:
    """CPU całego serwera w kolejnych dobach wstecz od `now_ms`, najnowsza pierwsza: ile minut
    ma pomiar, mediana, p95 i minuty ≥ 70%. Czyta tylko statystyki procesu `stream`, więc jest
    tani; porównuje dobę przed startem Mózgu AI i po nim (ADR-0014 BA-17)."""
    found: list[list[float]] = [[] for _ in range(days)]
    since = now_ms - days * DAY_MS
    for day in _date_dirs(root, "stats", since):
        for path in _files(day):
            for _, received, raw in iter_archive(path, ReadStatus()):
                if not since <= received < now_ms:
                    continue
                try:
                    row: object = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                host = cast(dict[str, Any], row).get("host_cpu_pct")
                if isinstance(host, (int, float)):
                    found[(now_ms - 1 - received) // DAY_MS].append(float(host))
    limit = G20A["host_cpu_p95"]
    return [
        {
            "from_ms": now_ms - (i + 1) * DAY_MS,
            "minutes": len(values),
            "median": _percentile(values, 0.5),
            "p95": _percentile(values, 0.95),
            "over": sum(v >= limit for v in values),
        }
        for i, values in enumerate(found)
    ]


def load_from_args(root: Path, days: int) -> int:
    """`python -m goatcash.stream load`: tabela obciążenia, doba po dobie."""
    import time  # noqa: PLC0415

    print("| Doba od (UTC) | Minuty z pomiarem | Mediana % | p95 % | Minuty ≥ 70% |")
    print("| --- | --- | --- | --- | --- |")
    for row in host_load(root, int(time.time() * 1000), days):
        start = datetime.fromtimestamp(row["from_ms"] / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M")
        print(f"| {start} | {row['minutes']} | {row['median']} | {row['p95']} | {row['over']} |")
    return 0


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def _hist_percentile(hist: Counter[int], q: float) -> int | None:
    total = sum(hist.values())
    if not total:
        return None
    target = q * total
    seen = 0
    for value in sorted(hist):
        seen += hist[value]
        if seen >= target:
            return value
    return max(hist)


@dataclass(slots=True)
class Scan:
    klines: dict[SeriesKey, dict[int, Ohlcv]] = field(
        default_factory=lambda: defaultdict[SeriesKey, dict[int, Ohlcv]](dict)
    )
    latency: Counter[int] = field(default_factory=Counter[int])
    liquidations: Counter[str] = field(default_factory=Counter[str])
    liquidation_keys: set[tuple[str, str, int, str, str]] = field(
        default_factory=set[tuple[str, str, int, str, str]]
    )
    messages: Counter[str] = field(default_factory=Counter[str])
    errors: Counter[str] = field(default_factory=Counter[str])
    damaged_files: list[str] = field(default_factory=list[str])
    bad_lines: int = 0
    stats: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    bytes_by_day: Counter[str] = field(default_factory=Counter[str])
    parquet_by_day: Counter[str] = field(default_factory=Counter[str])
    kept_by_day: Counter[str] = field(default_factory=Counter[str])  # statystyki i newsy
    news: Counter[str] = field(default_factory=Counter[str])


def scan_archive(  # noqa: PLR0912, PLR0913, PLR0917
    root: Path,
    feed: Feed,
    since_ms: int,
    until_ms: int,
    latency_every: int = 50,
    parquet_root: Path | None = None,
) -> Scan:
    """Jedno przejście po archiwum z okna [since, until), plik po pliku, człon po członie."""
    scan = Scan()
    counter = 0
    current_hour = datetime.fromtimestamp(until_ms / 1000, tz=UTC).strftime("%Y-%m-%d/%H")
    for exchange in ("okx", "bybit", "stats", "news"):
        for day in _date_dirs(root, exchange, since_ms):
            for path in _files(day):
                scan.bytes_by_day[day.name] += path.stat().st_size
                status = ReadStatus()
                for raw_url, received, raw in iter_archive(path, status):
                    if not since_ms <= received < until_ms:
                        continue
                    if exchange == "news":
                        scan.news[raw_url.removeprefix("news:")] += 1
                        continue
                    if exchange == "stats":
                        try:
                            scan.stats.append(cast(dict[str, Any], json.loads(raw)))
                        except ValueError:
                            scan.bad_lines += 1
                        continue
                    if raw_url.startswith((BOOK_URL_PREFIX, DERIV_URL_PREFIX, RUN_URL)):
                        continue
                    url = OLD_OKX.get(raw_url, raw_url)
                    scan.messages[exchange] += 1
                    counter += 1
                    is_kline = any(m in raw for m in KLINE_MARKERS)
                    sample = counter % latency_every == 0
                    if not (is_kline or sample or "iquidation" in raw):
                        continue
                    try:
                        events = feed.parse(url, raw, received)
                    except (ParseError, ExchangeError) as exc:
                        scan.errors[type(exc).__name__] += 1
                        continue
                    for event in events:
                        ts = event.exchange_ts_ms
                        if sample and ts is not None and not isinstance(event, Derivative):
                            lat = received - ts
                            scan.latency[max(-LATENCY_CAP_MS, min(LATENCY_CAP_MS, lat))] += 1
                        if isinstance(event, Kline) and event.closed:
                            key = (event.exchange, event.symbol, event.market)
                            scan.klines[key][event.ts_ms] = (
                                float(event.open),
                                float(event.high),
                                float(event.low),
                                float(event.close),
                                float(event.volume),
                            )
                        elif isinstance(event, Liquidation):
                            scan.liquidations[event.exchange] += 1
                            scan.liquidation_keys.add(
                                (
                                    event.exchange,
                                    event.symbol,
                                    event.exchange_ts_ms,
                                    str(event.price),
                                    str(event.size),
                                )
                            )
                scan.bad_lines += status.bad_lines
                # plik bieżącej godziny może mieć człon w trakcie zapisu
                hour = f"{day.name}/{path.name[:2]}"
                if status.damaged and hour != current_hour:
                    scan.damaged_files.append(f"{exchange}/{day.name}/{path.name}")
    # dzienne tabele Parquet (decyzja M38) też rosną z każdym dniem: wliczamy je do prognozy
    scan.parquet_by_day = _parquet_bytes(parquet_root, since_ms)
    scan.bytes_by_day.update(scan.parquet_by_day)  # Counter.update dodaje
    scan.kept_by_day = _kept_bytes(root, since_ms)
    return scan


def _parquet_bytes(parquet_root: Path | None, since_ms: int) -> Counter[str]:
    sizes: Counter[str] = Counter()
    since_day = datetime.fromtimestamp(since_ms / 1000, tz=UTC).strftime("%Y-%m-%d")
    if parquet_root is not None and parquet_root.is_dir():
        for path in parquet_root.glob("*/*.parquet"):
            if path.stem >= since_day:
                sizes[path.stem] += path.stat().st_size
    return sizes


def _kept_bytes(root: Path, since_ms: int) -> Counter[str]:
    """Bajty statystyk i newsów na dzień: retencja M42 ich nie usuwa (rosną cały rok)."""
    kept: Counter[str] = Counter()
    for kind in ("stats", "news"):
        for day in _date_dirs(root, kind, since_ms):
            for path in _files(day):
                kept[day.name] += path.stat().st_size
    return kept


def _history_rows(
    history_root: Path, key: SeriesKey, first: int, last: int
) -> tuple[dict[int, Ohlcv], int | None]:
    """Świece REST serii z okna (tylko pliki miesięcy okna) i czas ostatniego pobrania."""
    exchange, symbol, market = key
    directory = history_root / exchange / market / symbol
    if not directory.is_dir():
        return {}, None
    months = {
        datetime.fromtimestamp(t / 1000, tz=UTC).strftime("%Y-%m")
        for t in range(first, last + DAY_MS, DAY_MS)
    } | {datetime.fromtimestamp(last / 1000, tz=UTC).strftime("%Y-%m")}
    files = [directory / f"{m}.parquet" for m in sorted(months)]
    files = [f for f in files if f.exists()]
    rows: dict[int, Ohlcv] = {}
    if files:
        frame = (
            pl.scan_parquet(files)
            .filter((pl.col("ts_ms") >= first) & (pl.col("ts_ms") <= last))
            .select("ts_ms", "open", "high", "low", "close", "volume_base")
            .collect()
        )
        for ts, o, h, lo, c, v in frame.iter_rows():
            rows[int(ts)] = (float(o), float(h), float(lo), float(c), float(v))
    manifest = cast(dict[str, dict[str, Any]], load_manifest(directory).get("months", {}))
    fetched = [int(e["fetched_at_ms"]) for e in manifest.values() if "fetched_at_ms" in e]
    return rows, max(fetched) if fetched else None


def _rel(a: float, b: float) -> float:
    scale = max(abs(a), abs(b), 1e-12)
    return abs(a - b) / scale


def expected_series(feed: Feed) -> list[SeriesKey]:
    """Serie świec 1 min z WebSocket: pary i stablecoiny, spot, na obu giełdach."""
    return [(e, s, "spot") for e in feed.exchanges for s in (*feed.symbols, *feed.stables)]


def candle_report(  # noqa: PLR0913
    scan: Scan,
    history_root: Path,
    *,
    series: list[SeriesKey],
    first: int,
    last: int,
    now_ms: int,
) -> list[dict[str, Any]]:
    """Pokrycie świec WebSocket w całym oknie [first, last], dziury z REST, zgodność WS–REST.

    Oczekiwane serie pochodzą z konfiguracji (`expected_series`), więc para bez żadnej świecy
    albo urwana w połowie tygodnia ma dziury do końca okna (recenzja M1 c, ustalenia 1–3).
    """
    out: list[dict[str, Any]] = []
    for key in sorted(set(series) | set(scan.klines)):
        minutes = scan.klines.get(key, {})
        expected = range(first, last + MINUTE_MS, MINUTE_MS)
        gaps = [t for t in expected if t not in minutes]
        rest, fetched_at = _history_rows(history_root, key, first, last)
        history_alive = fetched_at is not None and fetched_at >= now_ms - REST_LAG_MS
        filled = [t for t in gaps if t in rest]
        waiting = [
            t
            for t in gaps
            if t not in rest
            and history_alive
            and fetched_at is not None
            and t + MINUTE_MS + CLOSE_MARGIN_MS > fetched_at  # REST jeszcze jej nie miał
        ]
        unfilled = len(gaps) - len(filled) - len(waiting)
        both = [t for t in minutes if t in rest]
        checkable = [
            t
            for t in minutes
            if first <= t <= last and fetched_at and t + MINUTE_MS + CLOSE_MARGIN_MS <= fetched_at
        ]
        mismatches = sum(
            1
            for t in both
            if any(_rel(minutes[t][i], rest[t][i]) > 1e-9 for i in range(5))  # noqa: PLR2004
        )
        out.append(
            {
                "exchange": key[0],
                "symbol": key[1],
                "market": key[2],
                "expected": len(expected),
                "present": sum(1 for t in minutes if first <= t <= last),
                "gaps": len(gaps),
                "filled_from_rest": len(filled),
                "waiting_for_rest": len(waiting),
                "unfilled": unfilled,
                "history_fetched_at": fetched_at,
                "compared": len(both),
                "comparable": len(checkable),
                "max_rel_diff_ohlc": max(
                    (_rel(minutes[t][i], rest[t][i]) for t in both for i in range(4)), default=0.0
                ),
                "max_rel_diff_volume": max(
                    (_rel(minutes[t][4], rest[t][4]) for t in both), default=0.0
                ),
                "mismatches": mismatches,
                "gap_ranges": gap_ranges(gaps),
            }
        )
    return out


def gap_ranges(gaps: list[int], limit: int = 20) -> list[list[int]]:
    """Dziury jako przedziały [pierwsza, ostatnia minuta] (audyt 19.12.2026: bez czasu dziur nie
    da się powiązać ich z wdrożeniami); najdłuższe najpierw, najwyżej `limit`."""
    ranges: list[list[int]] = []
    for ts in sorted(gaps):
        if ranges and ts == ranges[-1][1] + MINUTE_MS:
            ranges[-1][1] = ts
        else:
            ranges.append([ts, ts])
    ranges.sort(key=lambda r: (r[0] - r[1], r[0]))
    return ranges[:limit]


def history_report(history_root: Path) -> dict[str, Any]:
    """Źródła, luki i pary z danymi w każdym roku z manifestów `stream-history`."""
    series: list[dict[str, Any]] = []
    pairs_by_year: defaultdict[str, set[str]] = defaultdict(set)
    for manifest_path in sorted(history_root.glob("*/*/*/manifest.json")):
        directory = manifest_path.parent
        market, exchange = directory.parent.name, directory.parent.parent.name
        months = cast(dict[str, dict[str, Any]], load_manifest(directory).get("months", {}))
        with_rows = sorted(m for m, e in months.items() if e.get("rows"))
        missing_by_year: Counter[str] = Counter()
        rows = 0
        for month, entry in months.items():
            rows += int(entry.get("rows", 0))
            missing_by_year[month[:4]] += int(entry.get("missing_minutes", 0))
            if entry.get("rows"):
                pairs_by_year[f"{exchange}:{market}:{month[:4]}"].add(directory.name)
        series.append(
            {
                "exchange": exchange,
                "market": market,
                "series": directory.name,
                "first_month": with_rows[0] if with_rows else None,
                "last_month": with_rows[-1] if with_rows else None,
                "rows": rows,
                "missing_minutes_by_year": dict(sorted(missing_by_year.items())),
                "bytes": sum(p.stat().st_size for p in directory.glob("*.parquet")),
            }
        )
    return {
        "series": series,
        "pairs_by_year": {k: len(v) for k, v in sorted(pairs_by_year.items())},
    }


POLICY_FRESH_MS = 3 * 3_600_000


def _active_retention(parquet_root: Path | None, now_ms: int) -> int | None:
    """Retencja archiwum surowego (decyzja M42) do prognozy: tylko z polityki zapisanej przez
    działającą usługę `stream-compact` w ostatnich 3 h (zatrzymana albo wstrzymana usługa
    niczego nie usuwa), nie w trybie próby, z liczbą dni ≥ 2 (recenzja M42: stary plik, zły typ
    w JSON i tryb próby nie mogą skrócić prognozy)."""
    policy = retention_policy(parquet_root) if parquet_root is not None else None
    if not isinstance(policy, dict) or policy.get("dry_run") is not False:
        return None
    keep, written = policy.get("raw_keep_days"), policy.get("written_at_ms")
    if type(keep) is not int or keep < MIN_KEEP_DAYS or type(written) is not int:
        return None
    return keep if now_ms - POLICY_FRESH_MS <= written <= now_ms + POLICY_FRESH_MS else None


def build_report(  # noqa: PLR0913
    root: Path,
    feed: Feed,
    *,
    now_ms: int,
    days: int = 7,
    volume_bytes: int | None = None,
    used_bytes: int | None = None,
    latency_every: int = 50,
    parquet_root: Path | None = None,
) -> dict[str, Any]:
    since = now_ms - days * DAY_MS
    first = -(-since // MINUTE_MS) * MINUTE_MS  # pierwsza pełna minuta okna
    last = (now_ms - CLOSE_MARGIN_MS) // MINUTE_MS * MINUTE_MS - MINUTE_MS  # ostatnia zamknięta
    scan = scan_archive(root, feed, since, now_ms, latency_every, parquet_root)
    history_root = root / "history"
    candles = candle_report(
        scan, history_root, series=expected_series(feed), first=first, last=last, now_ms=now_ms
    )
    hist = history_report(history_root)

    def values(name: str) -> list[float]:
        return [float(s[name]) for s in scan.stats if s.get(name) is not None]

    minute_p99 = values("latency_p99_ms")
    stats_by_day: Counter[str] = Counter(
        datetime.fromtimestamp(int(s["ts_ms"]) / 1000, tz=UTC).strftime("%Y-%m-%d")
        for s in scan.stats
        if "ts_ms" in s
    )
    # przyrost tylko z dni z pełną pracą procesu (≥ 95% minut statystyk)
    full_days = {d: b for d, b in scan.bytes_by_day.items() if stats_by_day[d] >= 0.95 * 1440}
    per_day = sum(full_days.values()) / len(full_days) if full_days else None
    parquet_per_day = (
        sum(scan.parquet_by_day[d] for d in full_days) / len(full_days) if full_days else None
    )
    kept_per_day = (
        sum(scan.kept_by_day[d] for d in full_days) / len(full_days) if full_days else None
    )
    history_bytes = sum(int(s["bytes"]) for s in hist["series"])
    raw_keep_days = _active_retention(parquet_root, now_ms)
    year_bytes: float | None = None
    if per_day is not None and parquet_per_day is not None and kept_per_day is not None:
        # usuwane są tylko dni giełd; trzymanych jest keep + 1 (od granicy do dziś włącznie),
        # a Parquet, statystyki i newsy rosną cały rok
        prunable = per_day - parquet_per_day - kept_per_day
        raw_days = 365 if raw_keep_days is None else min(365, raw_keep_days + 1)
        year_bytes = (
            (used_bytes or 0) + prunable * raw_days + (parquet_per_day + kept_per_day) * 365
        )
    sample_p99 = _hist_percentile(scan.latency, 0.99)
    pipeline_p99 = _percentile(minute_p99, 0.99)
    measured = [v for v in (sample_p99, pipeline_p99) if v is not None]
    report: dict[str, Any] = {
        "generated_at": now_ms,
        "days": days,
        "window": [first, last],
        "messages": dict(scan.messages),
        "parse_errors": dict(scan.errors),
        "damaged_files": scan.damaged_files,
        "bad_lines": scan.bad_lines,
        "candles": candles,
        "latency_p50_ms": _hist_percentile(scan.latency, 0.5),
        "latency_sample_p99_ms": sample_p99,
        "latency_minute_p99_p99_ms": pipeline_p99,
        "latency_minute_p99_max_ms": max(minute_p99, default=None),
        "latency_p99_ms": max(measured) if measured else None,
        "latency_samples": sum(scan.latency.values()),
        "process_cpu_p95": _percentile(values("process_cpu_pct"), 0.95),
        "host_cpu_p95": _percentile(values("host_cpu_pct"), 0.95),
        "host_cpu_busy_hours": busy_hours(scan.stats),
        "rss_max_mb": max(values("rss_mb"), default=None),
        # zajętość pętli zdarzeń (minuty sprzed pomiaru, czyli bez klucza, są pomijane)
        "loop_lag_p99_ms": _percentile(values("loop_lag_ms_max"), 0.99),
        "loop_lag_max_ms": max(values("loop_lag_ms_max"), default=None),
        "archive_flush_max_ms": max(values("archive_flush_ms_max"), default=None),
        # różne minuty, nie wiersze: dwa procesy naraz (nakładka przy wdrożeniu) nie zawyżą
        "stats_minutes": len({int(st.get("ts_ms", 0)) // MINUTE_MS for st in scan.stats}),
        "archive_dropped": {
            key: max((int(st.get(key) or 0) for st in scan.stats), default=0)
            for key in ARCHIVE_LOSS_KEYS
        },
        "expected_minutes": days * 1440,
        "bytes_by_day": dict(sorted(scan.bytes_by_day.items())),
        "full_days": sorted(full_days),
        "bytes_per_day": per_day,
        "parquet_bytes_per_day": parquet_per_day,
        "raw_keep_days": raw_keep_days,
        "history_bytes": history_bytes,
        "used_bytes": used_bytes,
        "projection_12m_bytes": year_bytes,
        "volume_bytes": volume_bytes,
        "projection_12m_pct": (
            100 * year_bytes / volume_bytes if year_bytes is not None and volume_bytes else None
        ),
        "liquidations": dict(scan.liquidations),
        "liquidation_sampling": liquidation_sampling(scan.liquidation_keys),
        "liquidation_rest": liquidation_rest(root, scan.liquidation_keys, since, now_ms),
        "news": dict(sorted(scan.news.items())),
        "history": hist,
        "derivs_history": derivs_report(history_root, now_ms),
        "parquet_days": parquet_days(parquet_root),
    }
    report["verdict"] = verdict(report)
    return report


def liquidation_rest(
    root: Path,
    ws_keys: set[tuple[str, str, int, str, str]],
    since_ms: int,
    until_ms: int,
) -> dict[str, int | float | None]:
    """Pełne likwidacje OKX z REST (`liqrest`) a kanał WebSocket w tym samym oknie: ile zdarzeń
    REST, ile z nich przyszło też przez WebSocket (para i czas giełdy). Odpowiedź na „czy kanał
    jest próbkowany” na danych z całego tygodnia, nie z próbki (G20a)."""
    from goatcash.stream._impl.liq_rest import ARCHIVE_KEY, liq_key  # noqa: PLC0415

    rest: set[tuple[str, int]] = set()
    seen: set[tuple[str, str, str, str, str]] = set()
    first: int | None = None
    for day in _date_dirs(root, ARCHIVE_KEY, since_ms):
        for path in _files(day):
            for _url, received, raw in iter_archive(path, ReadStatus()):
                with contextlib.suppress(ValueError, KeyError, TypeError):
                    detail = cast(dict[str, Any], json.loads(raw))
                    key = liq_key(str(detail["instId"]), detail)
                    ts = int(detail["ts"])
                    if key in seen or not since_ms <= ts < until_ms:
                        continue
                    seen.add(key)
                    rest.add((str(detail["instId"]).removesuffix("-SWAP"), ts))
                    first = received if first is None else min(first, received)
    if first is None:
        return {"rest": 0, "ws_matched": None, "ws_share": None}
    covered = {(symbol, ts) for ex, symbol, ts, _p, _s in ws_keys if ex == "okx"}
    in_window = {r for r in rest if r[1] >= first - 3_600_000}  # REST zna ostatnie ~100/parę
    matched = sum(1 for r in in_window if r in covered)
    return {
        "rest": len(in_window),
        "ws_matched": matched,
        "ws_share": round(matched / len(in_window), 4) if in_window else None,
    }


def liquidation_sampling(
    keys: set[tuple[str, str, int, str, str]],
) -> dict[str, dict[str, int | None]]:
    """Sprawdzenie próbkowania kanału likwidacji (G20a) na danych z archiwum.

    Likwidacje bez powtórzeń (para, czas, cena, ilość: ta sama wiadomość po ponownym
    połączeniu liczy się raz). Na giełdę: liczba, sekundy z likwidacją jednej pary, maksimum
    na sekundę, sekundy z kilkoma i najmniejszy odstęp między kolejnymi likwidacjami jednej
    pary. OKX `liquidation-orders` według dokumentacji wysyła najwyżej jedną na kontrakt
    w oknie 1 s (decyzja M29): najmniejszy odstęp ≥ ok. 1000 ms to potwierdza (okno wysyłki
    nie musi się pokrywać z sekundą kalendarzową, więc maksimum 2 w sekundzie nie przeczy).
    Bybit `allLiquidation`: sekundy z kilkoma likwidacjami jednej pary pokazują, że kanał nie
    jest próbkowany co 1 s; nie dowodzą, że nic nie ginie (bez źródła odniesienia).
    """
    by_pair: dict[tuple[str, str], list[int]] = {}
    for exchange, symbol, ts, _, _ in keys:
        by_pair.setdefault((exchange, symbol), []).append(ts)
    result: dict[str, dict[str, int | None]] = {}
    for (exchange, _), times in sorted(by_pair.items()):
        times.sort()
        per_second = Counter(t // 1000 for t in times)
        gaps = [b - a for a, b in pairwise(times)]
        entry = result.setdefault(
            exchange,
            {"count": 0, "seconds": 0, "max_per_second": 0, "multi_seconds": 0, "min_gap_ms": None},
        )
        entry["count"] = cast(int, entry["count"]) + len(times)
        entry["seconds"] = cast(int, entry["seconds"]) + len(per_second)
        entry["max_per_second"] = max(cast(int, entry["max_per_second"]), *per_second.values())
        entry["multi_seconds"] = cast(int, entry["multi_seconds"]) + sum(
            1 for n in per_second.values() if n > 1
        )
        if gaps:
            known = entry["min_gap_ms"]
            entry["min_gap_ms"] = min(gaps) if known is None else min(known, *gaps)
    return result


def verdict(report: dict[str, Any]) -> dict[str, bool | None]:
    """Progi G20a z raportu (None = brak pomiaru, czyli niezaliczone)."""

    def under(key: str, limit: float) -> bool | None:
        value = report.get(key)
        return None if value is None else float(value) < limit

    candles = cast(list[dict[str, Any]], report["candles"])
    sampling = cast(dict[str, dict[str, Any]], report.get("liquidation_sampling") or {})
    dropped = cast(dict[str, int], report.get("archive_dropped") or {})
    return {
        "week_of_data": report["stats_minutes"] >= 0.95 * report["expected_minutes"],
        # „tydzień bez dziur”: z REST tylko krótkie przerwy, nie dzień martwego WebSocketu
        # (recenzja G20a, uwaga 4a)
        "ws_coverage_99": bool(candles)
        and all(c["present"] >= WS_COVERAGE * c["expected"] for c in candles),
        "no_unfilled_candle_gaps": bool(candles) and all(c["unfilled"] == 0 for c in candles),
        # porównanie musi objąć ≥ 90% minut, które REST już miał (inaczej „zgodne” bez dowodu)
        "ws_equals_rest": bool(candles)
        and all(
            c["mismatches"] == 0 and c["comparable"] > 0 and c["compared"] >= 0.9 * c["comparable"]
            for c in candles
        ),
        "latency_p99_under_5s": under("latency_p99_ms", G20A["latency_p99_ms"]),
        "process_cpu_p95_under_60": under("process_cpu_p95", G20A["process_cpu_p95"]),
        "host_cpu_p95_under_70": under("host_cpu_p95", G20A["host_cpu_p95"]),
        "projection_12m_under_70pct": under("projection_12m_pct", G20A["volume_pct"]),
        "archive_readable": not report["damaged_files"] and report["bad_lines"] == 0,
        # bez utraty danych przy zapisie (bezpiecznik miejsca, bufor, błędy zapisu; uwaga 4b)
        "archive_no_drops": report["stats_minutes"] > 0
        and all(dropped.get(k, 1) == 0 for k in ARCHIVE_LOSS_KEYS),
        # „sprawdzone, czy kanał likwidacji nie jest próbkowany”: dane z obu giełd (uwaga 3)
        "liquidations_on_both_exchanges": all(
            int(sampling.get(e, {}).get("count") or 0) > 0 for e in ("okx", "bybit")
        ),
        "history_3y": history_ok(cast(dict[str, Any], report["history"]), report["generated_at"]),
    }


def parquet_days(parquet_root: Path | None) -> dict[str, dict[str, Any]]:
    """Dni archiwum Parquet ze znacznikiem `_done` (decyzja M38): wiersze, pełny dzień, straty.
    Tylko podgląd w raporcie (nie kryterium G20a)."""
    result: dict[str, dict[str, Any]] = {}
    if parquet_root is None or not (parquet_root / "_done").is_dir():
        return result
    for path in sorted((parquet_root / "_done").glob("*.json")):
        try:
            marker = cast(dict[str, Any], json.loads(path.read_text()))
        except (OSError, ValueError):
            result[path.stem] = {"error": "znacznik nieczytelny"}
            continue
        result[path.stem] = {
            "version": marker.get("version"),
            "rows": marker.get("rows"),
            "complete": marker.get("complete"),
            "messages": marker.get("messages"),
            "losses": marker.get("losses"),
            "duplicate_keys": marker.get("duplicate_keys"),
        }
    return result


def history_ok(hist: dict[str, Any], now_ms: int) -> bool:
    """Historia 3–5 lat (G20a): BTC i ETH spot na OKX i Bybit od co najmniej `HISTORY_YEARS`
    lat i do poprzedniego miesiąca (uwaga 3 recenzji G20a)."""
    now = datetime.fromtimestamp(now_ms / 1000, tz=UTC)
    oldest = f"{now.year - HISTORY_YEARS:04d}-{now.month:02d}"
    previous = f"{now.year:04d}-{now.month - 1:02d}" if now.month > 1 else f"{now.year - 1:04d}-12"
    found = {
        (s["exchange"], s["series"]): s
        for s in cast(list[dict[str, Any]], hist.get("series", []))
        if s.get("market") == "spot"
    }
    for exchange in ("okx", "bybit"):
        for symbol in HISTORY_CORE:
            s = found.get((exchange, symbol))
            if s is None or not s.get("first_month") or not s.get("last_month"):
                return False
            if s["first_month"] > oldest or s["last_month"] < previous:
                return False
    return True


def _fmt_bytes(value: float | None) -> str:
    return "—" if value is None else f"{value / 1e9:.2f} GB"


def render_markdown(report: dict[str, Any]) -> str:
    """Raport dla człowieka (log przebiegu i `docs/praca`)."""
    generated = datetime.fromtimestamp(report["generated_at"] / 1000, tz=UTC)
    lines = [
        f"# Raport zbierania danych, {report['days']} dni do {generated:%Y-%m-%d %H:%M} UTC",
        "",
        "## Werdykt progów G20a",
        "",
        "| Kryterium | Wynik |",
        "| --- | --- |",
    ]
    for name, ok in cast(dict[str, bool | None], report["verdict"]).items():
        lines.append(f"| {name} | {'✅' if ok else ('⚠️ brak pomiaru' if ok is None else '❌')} |")
    lines += [
        "",
        "## Liczby",
        "",
        f"- minuty statystyk procesu: {report['stats_minutes']} z {report['expected_minutes']}",
        f"- wiadomości: {report['messages']}, błędy parsowania: {report['parse_errors']}, "
        f"uszkodzone pliki: {report['damaged_files']}, złe wiersze: {report['bad_lines']}",
        f"- opóźnienie odbioru p50 / p99: {report['latency_p50_ms']} / "
        f"{report['latency_p99_ms']} ms (p99 próbki {report['latency_sample_p99_ms']}, "
        f"p99 minutowych p99 potoku {report['latency_minute_p99_p99_ms']}, "
        f"maks. {report['latency_minute_p99_max_ms']})",
        f"- CPU procesu p95: {report['process_cpu_p95']}% rdzenia, CPU serwera p95: "
        f"{report['host_cpu_p95']}%, RSS maks.: {report['rss_max_mb']} MB",
        f"- spóźnienie taktu pętli zdarzeń p99 / maks. (minutowe maksima): "
        f"{report.get('loop_lag_p99_ms')} / {report.get('loop_lag_max_ms')} ms, najdłuższy "
        f"zapis archiwum: {report.get('archive_flush_max_ms')} ms",
        f"- godziny z CPU serwera ≥ 60% (minuty, maks.): {report.get('host_cpu_busy_hours')}",
        f"- miejsce: {_fmt_bytes(report['bytes_per_day'])} dziennie, historia "
        f"{_fmt_bytes(report['history_bytes'])}, prognoza 12 mies. "
        f"{_fmt_bytes(report['projection_12m_bytes'])} = {report['projection_12m_pct']}% wolumenu "
        f"(retencja archiwum surowego: "
        f"{report.get('raw_keep_days') or 'brak, nic nie jest usuwane'}"
        f"{' dni' if report.get('raw_keep_days') else ''}; w tym Parquet "
        f"{_fmt_bytes(report.get('parquet_bytes_per_day'))} dziennie, decyzja M42)",
        f"- likwidacje: {report['liquidations']} (OKX to próbka, decyzja M29); próbkowanie "
        f"(bez powtórzeń: liczba, sekundy z likwidacją jednej pary, maks. na sekundę, sekundy "
        f"z kilkoma, najmniejszy odstęp w parze): {report['liquidation_sampling']}",
        f"- likwidacje OKX z REST a WebSocket (pełne zdarzenia, ile doszło też kanałem): "
        f"{report.get('liquidation_rest')}",
        f"- newsy (nowe wpisy na źródło, decyzja M36): {report['news']}",
        f"- archiwum Parquet (decyzja M38, dni ze znacznikiem): {report.get('parquet_days')}",
        "",
        "## Świece 1 min: WebSocket i REST",
        "",
        "| Giełda | Para | Rynek | Minuty | Dziury | Z REST | Czeka | Nieuzupełnione | "
        "Porównane | Maks. różnica OHLC | Niezgodne |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for c in cast(list[dict[str, Any]], report["candles"]):
        lines.append(
            f"| {c['exchange']} | {c['symbol']} | {c['market']} | {c['present']}/{c['expected']} "
            f"| {c['gaps']} | {c['filled_from_rest']} | {c['waiting_for_rest']} | "
            f"{c['unfilled']} | {c['compared']}/{c['comparable']} | {c['max_rel_diff_ohlc']:.1e} | "
            f"{c['mismatches']} |"
        )
    hist = cast(dict[str, Any], report["history"])
    lines += ["", "## Historia (REST, Parquet)", "", "Pary z danymi w roku:", ""]
    for key, count in cast(dict[str, int], hist["pairs_by_year"]).items():
        lines.append(f"- {key}: {count}")
    derivs = cast(dict[str, Any], report.get("derivs_history") or {"series": []})
    lines += [
        "",
        "## Historia derywatów (funding i OI, decyzja M45)",
        "",
        "| Giełda | Rodzaj | Para | Od | Do | Wiersze | Luki | Początek giełdy |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for d in cast(list[dict[str, Any]], derivs["series"]):
        lines.append(
            f"| {d['exchange']} | {d['kind']} | {d['symbol']} | {_fmt_day(d['first_ms'])} | "
            f"{_fmt_day(d['last_ms'])} | {d['rows']} | {d['gaps']} | "
            f"{'tak' if d['earliest_reached'] else 'nie'} |"
        )
    return "\n".join(lines) + "\n"


def _fmt_day(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000, tz=UTC).strftime("%Y-%m-%d")


def passed(report: dict[str, Any]) -> bool:
    """Bramka G20a: każde kryterium raportu spełnione (`None` = brak pomiaru = nie), a zbiór
    kryteriów pełny (brak klucza po refaktorze nie przechodzi po cichu)."""
    verdict = cast(dict[str, object], report["verdict"])
    return frozenset(verdict) == VERDICT_KEYS and all(v is True for v in verdict.values())


def report_from_args(
    root: Path, days: int, parquet_root: Path | None = None, *, require_pass: bool = False
) -> int:
    """`python -m goatcash.stream report`: Markdown i JSON na standardowe wyjście.

    `require_pass` (dowód bramki G20a w `stream-report.yml`): kod wyjścia 1, gdy którekolwiek
    kryterium nie jest spełnione, więc zielony przebieg workflow = raport zaliczający.
    """
    import shutil  # noqa: PLC0415
    import time  # noqa: PLC0415

    usage = shutil.disk_usage(root)
    report = build_report(
        root,
        Feed.from_universe(),
        now_ms=int(time.time() * 1000),
        days=days,
        volume_bytes=usage.total,
        used_bytes=usage.used,
        parquet_root=parquet_root,
    )
    print(render_markdown(report))
    print("---BEGIN-REPORT-JSON---")
    print(json.dumps(report, default=str, ensure_ascii=False))
    print("---END-REPORT-JSON---")
    if require_pass and not passed(report):
        failed = sorted(
            k for k, v in cast(dict[str, object], report["verdict"]).items() if v is not True
        )
        print(f"G20a: niespełnione kryteria: {', '.join(failed)}")
        return 1
    return 0
