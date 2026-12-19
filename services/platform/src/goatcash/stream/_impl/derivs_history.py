"""Historia derywatów do Parquet: funding i open interest (krok M1, karta pkt 5; decyzja M45).

Karta M1 wymaga historii „świec 1 min, fundingu i OI z darmowych API i archiwów giełd za 3–5 lat
dla 20 par; źródło, zakres i luki każdej serii w raporcie”. Świece pobiera `history.py`; ten moduł
dokłada derywaty tym samym procesem `stream-history` (te same limity zapytań i ponawianie):

- **funding** Bybit (`/v5/market/funding/history`, od pierwszej stawki kontraktu) i OKX
  (`/api/v5/public/funding-rate-history`: tylko ok. 3 ostatnie miesiące; starsze miesiące raz
  z oficjalnych archiwów OKX: lista z `market-data-history`, moduł 3, pliki CSV w zip na
  `static.okx.com`, od 09.2021);
- **OI** Bybit co 1 h (`/v5/market/open-interest`) i OKX co 1 h oraz co 1 dzień
  (`/api/v5/rubik/stat/contracts/open-interest-history`).

Każda seria to jeden plik `derivs/<giełda>/<rodzaj>/<para>.parquet` (`ts_ms`, `value`,
`value_usd`) z manifestem obok: pierwszy i ostatni znacznik, liczba wierszy, czy sięgnięto
początku historii giełdy. Przebieg dociąga najpierw nowe wartości (strony od teraz wstecz do
ostatniej zapisanej), potem starsze (od pierwszej zapisanej wstecz), najwyżej `max_pages` stron
na serię, więc wznowienie po restarcie zaczyna tam, gdzie skończył poprzedni przebieg.
Wartości: funding = stawka okresu (ułamek), OI = liczba monet bazowych (OKX `oiCcy`, Bybit
liniowe), `value_usd` tylko tam, gdzie giełda ją podaje (OKX).
"""

from __future__ import annotations

import csv
import io
import json
import logging
import zipfile
from collections.abc import Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal, cast

import polars as pl

from goatcash.stream._impl.history import (
    Fetch,
    HistoryError,
    UnknownInstrumentError,
    atomic_write,
)

LOG = logging.getLogger("goatcash.stream.history")

DerivKind = Literal["funding", "oi_1h", "oi_1d"]
KINDS: dict[str, tuple[DerivKind, ...]] = {
    "bybit": ("funding", "oi_1h"),
    "okx": ("funding", "oi_1h", "oi_1d"),
}
BYBIT_FUNDING_URL = "https://api.bybit.com/v5/market/funding/history"
BYBIT_OI_URL = "https://api.bybit.com/v5/market/open-interest"
OKX_FUNDING_URL = "https://www.okx.com/api/v5/public/funding-rate-history"
OKX_OI_URL = "https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-history"
# archiwa OKX (moduł 3 = stawki funding, pliki miesięczne CSV w zip; zapytanie ≤ 10 miesięcy)
OKX_ARCHIVE_LIST_URL = "https://www.okx.com/api/v5/public/market-data-history"
OKX_ARCHIVE_PREFIX = "https://static.okx.com/cdn/okex/traderecords/swaprates/"
ARCHIVE_WINDOW_MONTHS = 9
ARCHIVE_MAX_CSV_BYTES = 5 * 1024 * 1024
OKX_UNKNOWN = {"51001", "51000"}
BYBIT_UNKNOWN = {10001}
SCHEMA = {"ts_ms": pl.Int64, "value": pl.Float64, "value_usd": pl.Float64}
# odstęp między wartościami: luka = odstęp > 1,5 × oczekiwany (funding: mediana serii)
STEP_MS = {"oi_1h": 3_600_000, "oi_1d": 86_400_000}

Point = tuple[int, float, float | None]
FetchBytes = Callable[[str, dict[str, str]], Coroutine[Any, Any, bytes]]


@dataclass(frozen=True, slots=True)
class DerivSeries:
    exchange: str
    kind: DerivKind
    symbol: str  # para, np. BTC-USDT (kontrakt wieczysty liniowy tej pary)

    @property
    def instrument(self) -> str:
        if self.exchange == "okx":
            return f"{self.symbol}-SWAP"
        return self.symbol.replace("-", "")

    def path(self, root: Path) -> Path:
        return root / "derivs" / self.exchange / self.kind / f"{self.symbol}.parquet"

    def manifest_path(self, root: Path) -> Path:
        return self.path(root).with_suffix(".json")


def deriv_series_for(symbols: Sequence[str]) -> list[DerivSeries]:
    return [
        DerivSeries(exchange, kind, symbol)
        for exchange, kinds in KINDS.items()
        for symbol in symbols
        for kind in kinds
    ]


def _bybit_check(series: DerivSeries, resp: dict[str, Any]) -> list[dict[str, Any]]:
    code = resp.get("retCode")
    if code in BYBIT_UNKNOWN:
        raise UnknownInstrumentError(f"bybit {series.instrument}: {resp.get('retMsg')}")
    if code not in (0, "0"):
        raise HistoryError(f"bybit {series.instrument}: retCode {code} {resp.get('retMsg')}")
    result = cast(dict[str, Any], resp.get("result") or {})
    return cast(list[dict[str, Any]], result.get("list") or [])


def _okx_check(series: DerivSeries, resp: dict[str, Any]) -> list[Any]:
    code = str(resp.get("code"))
    if code in OKX_UNKNOWN:
        raise UnknownInstrumentError(f"okx {series.instrument}: {resp.get('msg')}")
    if code != "0":
        raise HistoryError(f"okx {series.instrument}: kod {code} {resp.get('msg')}")
    return cast(list[Any], resp.get("data") or [])


async def fetch_page(fetch: Fetch, series: DerivSeries, end_ms: int) -> list[Point]:
    """Jedna strona wartości ze znacznikiem ≤ `end_ms` (od najnowszej; giełdy stronicują wstecz)."""
    if series.exchange == "bybit":
        if series.kind == "funding":
            params = {"category": "linear", "symbol": series.instrument, "limit": "200"}
            params["endTime"] = str(end_ms)
            rows = _bybit_check(series, await fetch(BYBIT_FUNDING_URL, params))
            return [(int(r["fundingRateTimestamp"]), float(r["fundingRate"]), None) for r in rows]
        params = {"category": "linear", "symbol": series.instrument, "intervalTime": "1h"}
        params |= {"endTime": str(end_ms), "limit": "200"}
        rows = _bybit_check(series, await fetch(BYBIT_OI_URL, params))
        return [(int(r["timestamp"]), float(r["openInterest"]), None) for r in rows]
    if series.kind == "funding":
        # `after` = starsze niż (bez równości): +1, żeby wartość równa `end_ms` też przyszła
        params = {"instId": series.instrument, "after": str(end_ms + 1), "limit": "400"}
        data = cast(list[dict[str, Any]], _okx_check(series, await fetch(OKX_FUNDING_URL, params)))
        return [
            (int(r["fundingTime"]), float(r.get("realizedRate") or r["fundingRate"]), None)
            for r in data
        ]
    period = "1H" if series.kind == "oi_1h" else "1D"
    params = {"instId": series.instrument, "period": period, "end": str(end_ms), "limit": "100"}
    data = cast(list[list[Any]], _okx_check(series, await fetch(OKX_OI_URL, params)))
    # [ts, OI w kontraktach, OI w monecie bazowej, OI w USD]
    return [(int(r[0]), float(r[2]), float(r[3])) for r in data]


def _add_months(ts_ms: int, months: int) -> int:
    moment = datetime.fromtimestamp(ts_ms / 1000, tz=UTC)
    index = moment.year * 12 + moment.month - 1 + months
    return int(datetime(index // 12, index % 12 + 1, 1, tzinfo=UTC).timestamp() * 1000)


def parse_okx_funding_csv(blob: bytes, instrument: str) -> list[Point]:
    """Plik z archiwum OKX: zip z jednym CSV `instrument_name,funding_rate,funding_time`."""
    points: list[Point] = []
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        for info in archive.infolist():
            if not info.filename.endswith(".csv"):
                continue
            if info.file_size > ARCHIVE_MAX_CSV_BYTES:  # ochrona przed bombą zip
                raise HistoryError(f"okx archiwum {info.filename}: {info.file_size} B")
            text = archive.read(info).decode("utf-8")
            for row in csv.DictReader(io.StringIO(text)):
                if row["instrument_name"] != instrument:
                    raise HistoryError(f"okx archiwum: {row['instrument_name']} ≠ {instrument}")
                points.append((int(row["funding_time"]), float(row["funding_rate"]), None))
    return points


async def okx_funding_archive(
    fetch: Fetch, fetch_bytes: FetchBytes, series: DerivSeries, since_ms: int, now_ms: int
) -> list[Point]:
    """Stawki funding OKX z miesięcznych archiwów (starsze niż ok. 3 miesiące REST)."""
    points: dict[int, Point] = {}
    start = since_ms
    while start < now_ms:
        end = min(_add_months(start, ARCHIVE_WINDOW_MONTHS), now_ms)
        params = {
            "module": "3",
            "instType": "SWAP",
            "instFamilyList": series.symbol,
            "dateAggrType": "monthly",
            "begin": str(start),
            "end": str(end),
        }
        data = cast(
            list[dict[str, Any]], _okx_check(series, await fetch(OKX_ARCHIVE_LIST_URL, params))
        )
        for block in data:
            for detail in cast(list[dict[str, Any]], block.get("details") or []):
                for group in cast(list[dict[str, Any]], detail.get("groupDetails") or []):
                    url = str(group["url"])
                    if not url.startswith(OKX_ARCHIVE_PREFIX):  # tylko oficjalne archiwum OKX
                        raise HistoryError(f"okx archiwum: nieoczekiwany adres {url[:80]}")
                    try:
                        blob = await fetch_bytes(url, {})
                        rows = parse_okx_funding_csv(blob, series.instrument)
                    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
                        # ValueError: też NewsError z pobierania i zły UTF-8 lub liczba w CSV
                        raise HistoryError(f"okx archiwum {url[:80]}: {exc!r}") from exc
                    for point in rows:
                        if point[0] >= since_ms:
                            points[point[0]] = point
        start = end
    return [points[t] for t in sorted(points)]


def read_points(path: Path) -> dict[int, Point]:
    if not path.is_file():
        return {}
    frame = pl.read_parquet(path)
    return {
        int(ts): (int(ts), float(v), None if u is None else float(u))
        for ts, v, u in frame.select("ts_ms", "value", "value_usd").iter_rows()
    }


def write_points(path: Path, points: Mapping[int, Point]) -> None:
    rows = [points[t] for t in sorted(points)]
    frame = pl.DataFrame(rows, schema=SCHEMA, orient="row")
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, lambda tmp: frame.write_parquet(tmp, compression="zstd"))


def load_deriv_manifest(series: DerivSeries, root: Path) -> dict[str, Any]:
    path = series.manifest_path(root)
    try:
        return cast(dict[str, Any], json.loads(path.read_text()))
    except (OSError, ValueError):
        return {}


def _save_manifest(series: DerivSeries, root: Path, manifest: dict[str, Any]) -> None:
    path = series.manifest_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest, sort_keys=True)
    atomic_write(path, lambda tmp: tmp.write_text(text))


@dataclass(slots=True)
class DerivStats:
    series_updated: int = 0
    rows_written: int = 0
    errors: int = 0
    unknown: set[str] = field(default_factory=set[str])


@dataclass(slots=True)
class DerivHistory:
    root: Path
    since_ms: int  # początek okna historii (jak świece: 01.2020)
    max_pages: int = 300
    fetch_bytes: FetchBytes | None = None  # archiwa OKX (funding sprzed ok. 3 miesięcy)
    stats: DerivStats = field(default_factory=DerivStats)

    async def update(self, fetch: Fetch, series: DerivSeries, now_ms: int) -> int:
        """Dociąga nowe, potem starsze wartości serii; zwraca liczbę nowych wierszy."""
        manifest = load_deriv_manifest(series, self.root)
        if manifest.get("unknown"):
            return 0
        points = read_points(series.path(self.root))
        known_last = max(points) if points else None
        added = 0
        pages = 0
        end = now_ms
        backward = known_last is None  # bez danych: od razu w stronę przeszłości
        earliest = bool(manifest.get("earliest_reached"))
        while pages < self.max_pages:
            if backward and earliest:
                break
            page = await fetch_page(fetch, series, end)
            pages += 1
            fresh = [p for p in page if p[0] not in points and p[0] >= self.since_ms]
            for point in fresh:
                points[point[0]] = point
            added += len(fresh)
            oldest = min((p[0] for p in page), default=None)
            if not backward:
                if oldest is None or (known_last is not None and oldest <= known_last):
                    backward = True  # nowe dociągnięte: teraz od najstarszej wstecz
                    end = min(points) - 1 if points else now_ms
                    continue
                end = oldest - 1
                continue
            if oldest is None or oldest >= end + 1 or oldest < self.since_ms or not fresh:
                earliest = True  # pusta strona, brak postępu albo początek okna
                break
            end = oldest - 1
        archive = (
            series.exchange == "okx"
            and series.kind == "funding"
            and self.fetch_bytes is not None
            and not manifest.get("archive_done")
        )
        if archive and self.fetch_bytes is not None:
            # starsze miesiące raz: archiwum OKX się nie zmienia, nowsze dociąga REST
            older = await okx_funding_archive(
                fetch, self.fetch_bytes, series, self.since_ms, now_ms
            )
            fresh_archive = [p for p in older if p[0] not in points]
            for point in fresh_archive:
                points[point[0]] = point
            added += len(fresh_archive)
            manifest |= {"archive_done": True, "archive_rows": len(older)}
        if added:
            write_points(series.path(self.root), points)
            self.stats.rows_written += added
        if points:
            manifest |= {
                "first_ms": min(points),
                "last_ms": max(points),
                "rows": len(points),
            }
        manifest |= {"earliest_reached": earliest, "updated_at_ms": now_ms}
        _save_manifest(series, self.root, manifest)
        self.stats.series_updated += 1
        return added

    async def run_pass(
        self,
        fetchers: Mapping[str, Fetch],
        series: Sequence[DerivSeries],
        now_ms: Callable[[], int],
    ) -> None:
        """Wszystkie serie po kolei; błąd jednej serii nie zatrzymuje pozostałych."""
        for item in series:
            fetch = fetchers.get(item.exchange)
            if fetch is None:
                continue
            try:
                await self.update(fetch, item, now_ms())
            except UnknownInstrumentError as exc:
                self.stats.unknown.add(f"{item.exchange}:{item.kind}:{item.symbol}")
                manifest = load_deriv_manifest(item, self.root) | {"unknown": True}
                _save_manifest(item, self.root, manifest)
                LOG.warning("derywaty: %s", exc)
            except (HistoryError, ValueError, KeyError, TypeError, IndexError) as exc:
                self.stats.errors += 1
                LOG.error("derywaty: %s %s %s: %s", item.exchange, item.kind, item.symbol, exc)
        LOG.info(
            json.dumps(
                {
                    "event": "derivs_pass",
                    "ts_ms": now_ms(),
                    "series": self.stats.series_updated,
                    "rows_written": self.stats.rows_written,
                    "errors": self.stats.errors,
                    "unknown": sorted(self.stats.unknown),
                }
            )
        )


def derivs_report(root: Path, now_ms: int) -> dict[str, Any]:
    """Zakres i luki każdej serii derywatów oraz pary dostępne w każdym roku (raport G20a)."""
    base = root / "derivs"
    series: list[dict[str, Any]] = []
    by_year: dict[str, set[str]] = {}
    if base.is_dir():
        for path in sorted(base.glob("*/*/*.parquet")):
            exchange, kind, symbol = path.parent.parent.name, path.parent.name, path.stem
            frame = pl.read_parquet(path, columns=["ts_ms"]).sort("ts_ms")
            ts = frame["ts_ms"].to_list()
            if not ts:
                continue
            diffs = [b - a for a, b in pairwise(ts)]
            step = STEP_MS.get(kind) or (sorted(diffs)[len(diffs) // 2] if diffs else 0)
            gaps = sum(1 for d in diffs if step and d > 1.5 * step)
            item = DerivSeries(exchange, cast(DerivKind, kind), symbol)
            manifest = load_deriv_manifest(item, root)
            series.append(
                {
                    "exchange": exchange,
                    "kind": kind,
                    "symbol": symbol,
                    "first_ms": ts[0],
                    "last_ms": ts[-1],
                    "rows": len(ts),
                    "step_ms": step,
                    "gaps": gaps,
                    "earliest_reached": bool(manifest.get("earliest_reached")),
                    "stale": now_ms - ts[-1] > 3 * max(step, 3_600_000),
                }
            )
            for year in {_year(t) for t in ts}:
                by_year.setdefault(f"{exchange}:{kind}:{year}", set()).add(symbol)
    return {
        "series": series,
        "pairs_by_year": {k: len(v) for k, v in sorted(by_year.items())},
    }


def _year(ts_ms: int) -> int:
    from datetime import UTC, datetime  # noqa: PLC0415

    return datetime.fromtimestamp(ts_ms / 1000, tz=UTC).year
