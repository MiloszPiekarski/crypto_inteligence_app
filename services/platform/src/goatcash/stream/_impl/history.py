"""Historia świec 1 min z REST OKX i Bybit do plików Parquet (krok M1, PR b1, decyzja M32).

Laboratorium (M2) i test warunków skrajnych (M4) potrzebują świec 1 min za kilka lat dla 20 par,
spot i kontraktów wieczystych, z obu giełd (karta E20, M1 pkt 5; daty krachów od 03.2020,
decyzja M13). Proces `python -m goatcash.stream history` pobiera je na serwerze (proxy sesji
asystenta nie ma dostępu do Bybit) i trzyma aktualne:

- układ: `<katalog>/<giełda>/<rynek>/<para>/<RRRR-MM>.parquet` (zstd), kolumny `ts_ms`,
  `open`, `high`, `low`, `close`, `volume_base`, `volume_quote`, `fetched_at_ms`; obok
  `manifest.json` z liczbą wierszy, brakującymi minutami i znacznikiem `complete` na miesiąc;
- tylko świece zamknięte (OKX: `confirm` = 1; obie giełdy: koniec świecy przed chwilą
  pobrania minus margines), bez uzupełniania braków: brakująca minuta zostaje brakiem
  i jest liczona w manifeście (luki opisuje raport M1);
- miesiące od najnowszego do najstarszego, w każdym miesiącu wszystkie serie po kolei, więc
  ostatni rok dla wszystkich par jest gotowy najpierw; miesiąc zakończony (`complete`) nie jest
  pobierany ponownie; bieżący miesiąc odświeżany co `cycle_s`;
- pusty miesiąc zakończony = przed notowaniem: starszych miesięcy tej serii nie pobieramy
  (`listed_after` w manifeście);
- limit zapytań na giełdę (OKX `history-candles`: 20 na 2 s, Bybit: 600 na 5 s; bierzemy mniej),
  ponawianie przy 429, 5xx i błędach sieci; zablokowana giełda (403) albo nieznana para nie
  zatrzymują pozostałych serii;
- zapis pliku i manifestu przez plik tymczasowy i `os.replace` (awaria nie zostawia
  połówki pliku); bezpiecznik miejsca jak w archiwum surowym (poniżej 15% wolnego bez zapisu).

Ceny jako `Float64` (15–17 cyfr znaczących wystarcza do badań; pliki 3–4 razy mniejsze niż tekst);
dokładny `Decimal` zostaje w danych na żywo i w bazie (decyzja M32).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import shutil
import signal
from collections.abc import Awaitable, Callable, Coroutine, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

import polars as pl

from goatcash.stream._impl.archive import DiskUsage
from goatcash.stream._impl.types import MINUTE_MS

LOG = logging.getLogger("goatcash.stream.history")

OKX_HISTORY_URL = "https://www.okx.com/api/v5/market/history-candles"
OKX_INSTRUMENTS_URL = "https://www.okx.com/api/v5/public/instruments"
BYBIT_KLINE_URL = "https://api.bybit.com/v5/market/kline"
OKX_PAGE = 100
BYBIT_PAGE = 1000
CLOSE_MARGIN_MS = 2 * MINUTE_MS
OKX_UNKNOWN = {"51001"}  # Instrument ID does not exist
BYBIT_UNKNOWN = {10001}  # params error (np. symbol invalid)
BYBIT_RETRY = {10006, 10016}  # za dużo zapytań, błąd serwera
COLUMNS = ("ts_ms", "open", "high", "low", "close", "volume_base", "volume_quote")

Fetch = Callable[[str, dict[str, str]], Coroutine[Any, Any, dict[str, Any]]]


# `future`: kontrakty z datą wygaśnięcia OKX (BTC-USD-261225 itd.; decyzja M34). Po rozliczeniu
# OKX nie oddaje ich świec pod tym identyfikatorem (kod 50047 „has already settled”), więc
# świece notowanych kontraktów pobieramy, póki są notowane.
HistMarket = Literal["spot", "perp", "future"]


class HistoryError(RuntimeError):
    """Odpowiedź giełdy, której nie da się użyć (seria pominięta w tym przebiegu)."""


class UnknownInstrumentError(HistoryError):
    """Giełda nie zna pary (np. brak kontraktu wieczystego)."""


@dataclass(frozen=True, slots=True)
class Series:
    exchange: str
    market: HistMarket
    symbol: str  # para (BTC-USDT) albo, dla `future`, symbol kontraktu giełdy
    category: str = ""  # Bybit `future`: `linear` (USDT/USDC) albo `inverse` (w monecie)

    @property
    def instrument(self) -> str:
        if self.market == "future":
            return self.symbol
        if self.exchange == "okx":
            return self.symbol + ("-SWAP" if self.market == "perp" else "")
        return self.symbol.replace("-", "")

    def directory(self, root: Path) -> Path:
        return root / self.exchange / self.market / self.symbol


def series_for(symbols: Sequence[str], exchanges: Sequence[str] = ("okx", "bybit")) -> list[Series]:
    markets: tuple[HistMarket, ...] = ("spot", "perp")
    return [Series(e, m, s) for e in exchanges for s in symbols for m in markets]


def month_start(year: int, month: int) -> int:
    return int(datetime(year, month, 1, tzinfo=UTC).timestamp() * 1000)


def months_desc(since: tuple[int, int], now_ms: int) -> Iterator[tuple[str, int, int]]:
    """(RRRR-MM, początek ms, koniec ms) od bieżącego miesiąca wstecz do `since` włącznie."""
    now = datetime.fromtimestamp(now_ms / 1000, tz=UTC)
    year, month = now.year, now.month
    while (year, month) >= since:
        nxt = (year + 1, 1) if month == 12 else (year, month + 1)  # noqa: PLR2004
        yield f"{year:04d}-{month:02d}", month_start(year, month), month_start(*nxt)
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)


Row = tuple[int, float, float, float, float, float, float]


def _okx_row(raw: Sequence[Any], market: HistMarket) -> Row:
    # [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm]; vol spot = baza, SWAP i kontrakty
    # z datą wygaśnięcia = kontrakty (wtedy baza w volCcy).
    base = raw[5] if market == "spot" else raw[6]
    return (
        int(raw[0]),
        float(raw[1]),
        float(raw[2]),
        float(raw[3]),
        float(raw[4]),
        float(base),
        float(raw[7]),
    )


def _bybit_row(raw: Sequence[Any], *, inverse: bool = False) -> Row:
    # [start, o, h, l, c, volume, turnover]: liniowe volume = baza, turnover = kwota;
    # odwrotne (rozliczane w monecie) na odwrót: volume w USD, turnover w monecie.
    base, quote = (raw[6], raw[5]) if inverse else (raw[5], raw[6])
    return (
        int(raw[0]),
        float(raw[1]),
        float(raw[2]),
        float(raw[3]),
        float(raw[4]),
        float(base),
        float(quote),
    )


async def fetch_okx_month(
    fetch: Fetch, series: Series, start_ms: int, end_ms: int, closed_before_ms: int
) -> list[Row]:
    """Świece [start, koniec) zamknięte przed `closed_before_ms`; OKX oddaje od najnowszej."""
    rows: dict[int, Row] = {}
    after = min(end_ms, closed_before_ms)
    while after > start_ms:
        resp = await fetch(
            OKX_HISTORY_URL,
            {"instId": series.instrument, "bar": "1m", "after": str(after), "limit": str(OKX_PAGE)},
        )
        code = str(resp.get("code"))
        if code in OKX_UNKNOWN:
            raise UnknownInstrumentError(f"okx {series.instrument}: {resp.get('msg')}")
        if code != "0":
            raise HistoryError(f"okx {series.instrument}: kod {code} {resp.get('msg')}")
        data = cast(list[list[Any]], resp.get("data") or [])
        if not data:
            break
        oldest = min(int(r[0]) for r in data)
        for raw in data:
            ts = int(raw[0])
            confirmed = len(raw) < 9 or raw[8] == "1"  # noqa: PLR2004
            if start_ms <= ts < end_ms and ts + MINUTE_MS <= closed_before_ms and confirmed:
                rows[ts] = _okx_row(raw, series.market)
        if oldest >= after:
            raise HistoryError(f"okx {series.instrument}: strona bez postępu (after={after})")
        after = oldest
    return [rows[t] for t in sorted(rows)]


async def fetch_bybit_month(
    fetch: Fetch, series: Series, start_ms: int, end_ms: int, closed_before_ms: int
) -> list[Row]:
    """Świece [start, koniec) okienkami po 1000 minut (`start` i `end` włącznie)."""
    rows: dict[int, Row] = {}
    last_open = min(end_ms, closed_before_ms) - MINUTE_MS  # ostatnia zamknięta świeca
    if series.market == "future":
        if series.category not in ("linear", "inverse"):
            raise HistoryError(f"bybit {series.symbol}: kategoria kontraktu {series.category!r}")
        category = series.category
    else:
        category = "linear" if series.market == "perp" else "spot"
    inverse = category == "inverse"
    window_start = start_ms
    while window_start <= last_open:
        window_end = min(window_start + (BYBIT_PAGE - 1) * MINUTE_MS, last_open)
        resp = await fetch(
            BYBIT_KLINE_URL,
            {
                "category": category,
                "symbol": series.instrument,
                "interval": "1",
                "start": str(window_start),
                "end": str(window_end),
                "limit": str(BYBIT_PAGE),
            },
        )
        code = resp.get("retCode")
        if code in BYBIT_UNKNOWN:
            raise UnknownInstrumentError(f"bybit {series.instrument}: {resp.get('retMsg')}")
        if code not in (0, "0"):
            raise HistoryError(f"bybit {series.instrument}: retCode {code} {resp.get('retMsg')}")
        result = cast(dict[str, Any], resp.get("result") or {})
        for raw in cast(list[list[Any]], result.get("list") or []):
            ts = int(raw[0])
            if window_start <= ts <= window_end:
                rows[ts] = _bybit_row(raw, inverse=inverse)
        window_start = window_end + MINUTE_MS
    return [rows[t] for t in sorted(rows)]


MONTH_FETCHERS = {"okx": fetch_okx_month, "bybit": fetch_bybit_month}
BYBIT_INSTRUMENTS_URL = "https://api.bybit.com/v5/market/instruments-info"
BYBIT_FUTURE_TYPES = {"linear": "LinearFutures", "inverse": "InverseFutures"}


async def bybit_futures(fetch: Fetch, bases: Sequence[str]) -> list[Series]:
    """Notowane kontrakty z datą wygaśnięcia Bybit (USDT/USDC i odwrotne) dla walut bazowych.

    Decyzja M37: druga giełda do premii kontraktów kwartalnych (M34 tylko OKX).
    """
    found: set[Series] = set()
    for category, contract_type in BYBIT_FUTURE_TYPES.items():
        resp = await fetch(BYBIT_INSTRUMENTS_URL, {"category": category, "limit": "1000"})
        if resp.get("retCode") not in (0, "0"):
            raise HistoryError(f"bybit instruments {category}: retCode {resp.get('retCode')}")
        result = cast(dict[str, Any], resp.get("result") or {})
        for item in cast(list[dict[str, Any]], result.get("list") or []):
            if item.get("contractType") == contract_type and item.get("baseCoin") in bases:
                found.add(Series("bybit", "future", str(item["symbol"]), category))
    return sorted(found, key=lambda s: s.symbol)


async def okx_futures(fetch: Fetch, bases: Sequence[str]) -> list[Series]:
    """Notowane teraz kontrakty z datą wygaśnięcia OKX dla walut bazowych (BTC, ETH, ...).

    Jedno zapytanie o wszystkie `FUTURES` (zapytanie o nieistniejącą rodzinę kończy się
    HTTP 400, kod 51000); bierzemy rodziny `<BAZA>-USD` (rozliczane w monecie) i
    `<BAZA>-USD_UM` (rozliczane w USD), bez pięcioletnich `_XPERP` (inna konstrukcja ceny).
    """
    resp = await fetch(OKX_INSTRUMENTS_URL, {"instType": "FUTURES"})
    if str(resp.get("code")) != "0":
        raise HistoryError(f"okx instruments: {resp.get('code')} {resp.get('msg')}")
    families = {f"{b}-USD" for b in bases} | {f"{b}-USD_UM" for b in bases}
    found = {
        Series("okx", "future", str(item["instId"]))
        for item in cast(list[dict[str, Any]], resp.get("data") or [])
        if str(item.get("instFamily")) in families
    }
    return sorted(found, key=lambda s: s.symbol)


def atomic_write(path: Path, write: Callable[[Path], object]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    write(tmp)
    os.replace(tmp, path)


def write_month(directory: Path, month: str, rows: list[Row], fetched_at_ms: int) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    frame = pl.DataFrame(
        rows,
        schema={
            "ts_ms": pl.Int64,
            "open": pl.Float64,
            "high": pl.Float64,
            "low": pl.Float64,
            "close": pl.Float64,
            "volume_base": pl.Float64,
            "volume_quote": pl.Float64,
        },
        orient="row",
    ).with_columns(pl.lit(fetched_at_ms, dtype=pl.Int64).alias("fetched_at_ms"))
    path = directory / f"{month}.parquet"
    atomic_write(path, lambda p: frame.write_parquet(p, compression="zstd"))
    return path


def read_months(directory: Path) -> pl.DataFrame:
    """Wszystkie miesiące serii jako jedna ramka posortowana po `ts_ms`."""
    files = sorted(directory.glob("*.parquet"))
    if not files:
        return pl.DataFrame(schema={c: pl.Int64 if c == "ts_ms" else pl.Float64 for c in COLUMNS})
    return pl.concat([pl.read_parquet(f) for f in files]).sort("ts_ms")


def _existing_rows(directory: Path, month: str, entry: dict[str, Any]) -> list[Row]:
    """Wiersze niezamkniętego miesiąca z poprzedniego pobrania (pusta lista, gdy brak)."""
    path = directory / f"{month}.parquet"
    if not entry.get("rows") or not path.exists():
        return []
    frame = pl.read_parquet(path).sort("ts_ms")
    return [
        (int(ts), float(o), float(h), float(lo), float(c), float(vb), float(vq))
        for ts, o, h, lo, c, vb, vq in frame.select(*COLUMNS).iter_rows()
    ]


def load_manifest(directory: Path) -> dict[str, Any]:
    path = directory / "manifest.json"
    if not path.exists():
        return {"months": {}}
    return cast(dict[str, Any], json.loads(path.read_text("utf-8")))


def save_manifest(directory: Path, manifest: dict[str, Any]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest, indent=1, sort_keys=True)
    atomic_write(directory / "manifest.json", lambda p: p.write_text(text, "utf-8"))


EMPTY_CONFIRM = 2  # przebiegi z pustym zamkniętym miesiącem, zanim uznamy go za pusty
EMPTY_RUN = 3  # potwierdzone puste miesiące z rzędu = para notowana dopiero później
MANIFEST_RULES = 2


def _migrate_manifest(manifest: dict[str, Any], months: dict[str, dict[str, Any]]) -> None:
    """Manifesty sprzed reguły potwierdzania pustych miesięcy (audyt 19.12.2026): `listed_after`
    z jednej pustej odpowiedzi znika, a puste miesiące są pobierane ponownie."""
    if manifest.get("rules") == MANIFEST_RULES:
        return
    manifest.pop("listed_after", None)
    for entry in months.values():
        if not entry.get("rows") and entry.get("complete"):
            entry["complete"] = False
    manifest["rules"] = MANIFEST_RULES


def month_entry(
    rows: list[Row], start_ms: int, end_ms: int, closed_before_ms: int, fetched_at_ms: int
) -> dict[str, Any]:
    """Wpis manifestu: wiersze, minuty brakujące od pierwszej świecy, czy miesiąc zamknięty."""
    complete = end_ms <= closed_before_ms
    entry: dict[str, Any] = {
        "rows": len(rows),
        "complete": complete,
        "fetched_at_ms": fetched_at_ms,
    }
    if rows:
        first = rows[0][0]
        last_expected = min(end_ms, closed_before_ms) - MINUTE_MS
        expected = (last_expected - first) // MINUTE_MS + 1
        entry |= {
            "first_ts_ms": first,
            "last_ts_ms": rows[-1][0],
            "missing_minutes": max(0, expected - len(rows)),
            "starts_after_month_start": first > start_ms,
        }
    return entry


@dataclass(slots=True)
class HistoryStats:
    months_written: int = 0
    rows_written: int = 0
    requests: int = 0
    errors: int = 0
    skipped_disk: int = 0
    unknown: set[str] = field(default_factory=set[str])


@dataclass(slots=True)
class History:
    root: Path
    since: tuple[int, int] = (2020, 1)
    min_free: float = 0.15
    max_consecutive_errors: int = 20
    parallel: int = 4
    disk_usage: Callable[[Path], DiskUsage] = field(
        default=lambda p: DiskUsage(*shutil.disk_usage(p))
    )
    stats: HistoryStats = field(default_factory=HistoryStats)

    def _free(self) -> float:
        self.root.mkdir(parents=True, exist_ok=True)
        usage = self.disk_usage(self.root)
        return usage.free / usage.total if usage.total else 0.0

    async def update_series_month(  # noqa: PLR0913, PLR0917
        self,
        fetch: Fetch,
        series: Series,
        month: str,
        start_ms: int,
        end_ms: int,
        now_ms: int,
    ) -> bool:
        """Pobierz i zapisz miesiąc serii; False = starszych miesięcy tej serii nie pobieramy."""
        directory = series.directory(self.root)
        manifest = load_manifest(directory)
        months = cast(dict[str, dict[str, Any]], manifest.setdefault("months", {}))
        _migrate_manifest(manifest, months)
        listed_after = cast(str | None, manifest.get("listed_after"))
        if listed_after is not None and month < listed_after:
            return False
        if months.get(month, {}).get("complete"):
            return True
        if self._free() < self.min_free:
            self.stats.skipped_disk += 1
            LOG.error("historia: mało miejsca, %s %s bez zapisu", series, month)
            return True
        closed_before = now_ms - CLOSE_MARGIN_MS
        fetch_month = MONTH_FETCHERS[series.exchange]
        # Bieżący miesiąc z poprzedniego pobrania: tylko minuty po ostatniej zapisanej (każde
        # wdrożenie restartuje proces, a OKX potrzebuje ok. godziny na pełny miesiąc wszystkich
        # serii; 17.12.2026 historia OKX stała w miejscu przy pięciu wdrożeniach dziennie).
        previous = _existing_rows(directory, month, months.get(month, {}))
        fetch_from = previous[-1][0] + MINUTE_MS if previous else start_ms
        try:
            fresh = await fetch_month(fetch, series, fetch_from, end_ms, closed_before)
        except (ValueError, IndexError, TypeError, KeyError) as exc:
            raise HistoryError(
                f"{series.exchange} {series.instrument}: zły format ({exc!r})"
            ) from exc
        merged = {row[0]: row for row in previous} | {row[0]: row for row in fresh}
        rows = [merged[t] for t in sorted(merged)]
        entry = month_entry(rows, start_ms, end_ms, closed_before, now_ms)
        if fresh:
            write_month(directory, month, rows, now_ms)
            self.stats.months_written += 1
            self.stats.rows_written += len(fresh)
        if not rows and entry["complete"]:
            # pusty zamknięty miesiąc liczy się dopiero po `EMPTY_CONFIRM` przebiegach: jedna
            # chwilowo pusta odpowiedź OKX zatrzymała wszystkie serie OKX na 2023 (audyt
            # 19.12.2026), choć API ma świece od 2018
            checks = int(months.get(month, {}).get("empty_checks", 0)) + 1
            entry["empty_checks"] = checks
            entry["complete"] = checks >= EMPTY_CONFIRM
        months[month] = entry
        keep_going = True
        if not rows and entry["complete"]:
            # para notowana dopiero później: `EMPTY_RUN` potwierdzonych pustych miesięcy z rzędu
            # tuż przed najstarszym miesiącem z danymi (`listTime` OKX jest niewiarygodny:
            # BTC-USDT spot 2021-01-29, a świece są od 2018)
            newer = [m for m, e in months.items() if m > month and e.get("rows")]
            if newer:
                run = [m for m in months if month <= m < min(newer)]
                if len(run) >= EMPTY_RUN and all(
                    not months[m].get("rows") and months[m].get("complete") for m in run
                ):
                    manifest["listed_after"] = month
                    keep_going = False
        save_manifest(directory, manifest)
        return keep_going

    async def run_pass(
        self, fetchers: Mapping[str, Fetch], series: Sequence[Series], now_ms: Callable[[], int]
    ) -> None:
        """Jeden przebieg: każda giełda osobno (równolegle), miesiące od najnowszego."""

        async def exchange_pass(exchange: str, fetch: Fetch) -> None:
            # Serie jednego miesiąca równolegle (`parallel`), limit zapytań pilnuje `Pacer`:
            # zapytania po kolei dawały ok. 5 na sekundę przez opóźnienie sieci (pomiar
            # 17.12.2026 na prawdziwym API OKX), czyli ok. 3,5 doby na całą historię.
            active = [s for s in series if s.exchange == exchange]
            if not active:
                return
            failures = 0
            gate = asyncio.Semaphore(self.parallel)

            async def one(item: Series, month: str, start: int, end: int) -> bool | None:
                """True = dalej, False = przed notowaniem, None = nieznana para."""
                nonlocal failures
                async with gate:
                    if failures >= self.max_consecutive_errors:
                        return True  # giełda niedostępna: bez kolejnych zapytań
                    try:
                        keep = await self.update_series_month(
                            fetch, item, month, start, end, now_ms()
                        )
                    except UnknownInstrumentError as exc:
                        self.stats.unknown.add(f"{item.exchange}:{item.market}:{item.symbol}")
                        LOG.warning("historia: %s", exc)
                        return None
                    except HistoryError as exc:
                        self.stats.errors += 1
                        failures += 1
                        LOG.error("historia: %s %s: %s", item, month, exc)
                        return True
                    failures = 0
                    return keep

            for month, start, end in months_desc(self.since, now_ms()):
                results = await asyncio.gather(*(one(s, month, start, end) for s in active))
                if failures >= self.max_consecutive_errors:
                    # giełda niedostępna (np. 403): koniec przebiegu tej giełdy
                    LOG.error("historia: %s, %d błędów z rzędu, przerwa", exchange, failures)
                    return
                active = [s for s, keep in zip(active, results, strict=True) if keep]
                # postęp co miesiąc: pełny przebieg trwa ok. 2 doby, a `history_pass` jest
                # logowany dopiero na jego końcu (staging-logs 17.12.2026 bez śladu postępu)
                LOG.info(
                    json.dumps(
                        {
                            "event": "history_month",
                            "exchange": exchange,
                            "month": month,
                            "series_left": len(active),
                            "rows_written": self.stats.rows_written,
                            "requests": self.stats.requests,
                            "errors": self.stats.errors,
                        }
                    )
                )
                if not active:
                    return

        await asyncio.gather(*(exchange_pass(e, f) for e, f in fetchers.items()))


@dataclass(slots=True)
class Pacer:
    """Najwyżej `rate_per_s` zapytań na sekundę (jedna giełda, jeden adres IP)."""

    rate_per_s: float
    on_wait: Callable[[], None] = lambda: None
    _next: float = 0.0

    async def wait(self) -> None:
        loop = asyncio.get_running_loop()
        now = loop.time()
        delay = self._next - now
        self._next = max(now, self._next) + 1 / self.rate_per_s
        self.on_wait()
        if delay > 0:
            await asyncio.sleep(delay)


RETRY_STATUS = {429, 500, 502, 503, 504}


def http_fetch(
    session: Any,
    pacer: Pacer,
    stats: HistoryStats,
    *,
    attempts: int = 5,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> Fetch:
    """Zapytanie GET z limitem i ponawianiem (429, 5xx, sieć); 403 i inne kody = `HistoryError`."""
    import aiohttp  # noqa: PLC0415 (tylko w procesie, testy podają własne `Fetch`)

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        delay = 1.0
        for attempt in range(attempts):
            await pacer.wait()
            stats.requests += 1
            try:
                async with session.get(url, params=params) as resp:
                    if resp.status in RETRY_STATUS:
                        raise HistoryError(f"HTTP {resp.status}")
                    if resp.status != 200:  # noqa: PLR2004
                        text = (await resp.text())[:200]
                        raise HistoryError(f"HTTP {resp.status} {url}: {text}")
                    body = cast(dict[str, Any], await resp.json(content_type=None))
                    if body.get("retCode") in BYBIT_RETRY:
                        raise HistoryError(f"bybit retCode {body.get('retCode')}")
                    return body
            except (aiohttp.ClientError, TimeoutError, HistoryError) as exc:
                retryable = not isinstance(exc, HistoryError) or str(exc).startswith(
                    ("HTTP 429", "HTTP 5", "bybit retCode")
                )
                if not retryable or attempt == attempts - 1:
                    raise HistoryError(str(exc)) from exc
                await sleep(delay)
                delay = min(60.0, delay * 2)
        raise HistoryError("wyczerpane próby")  # pragma: no cover

    return fetch


async def keep_history(  # noqa: PLR0913
    history: History,
    series: Sequence[Series],
    fetchers: Mapping[str, Fetch],
    *,
    stop: asyncio.Event,
    now_ms: Callable[[], int],
    heartbeat: Path,
    cycle_s: float = 6 * 3600,
    discover: Callable[[], Coroutine[Any, Any, list[Series]]] | None = None,
) -> None:
    """Przebiegi co `cycle_s` do `stop`; heartbeat co zapytanie i co 30 s przerwy.

    `discover`: serie wyszukiwane na początku każdego przebiegu (kontrakty z datą
    wygaśnięcia); idą przed pozostałymi, a błąd wyszukiwania nie zatrzymuje przebiegu.
    """
    while not stop.is_set():
        heartbeat.touch()
        found: list[Series] = []
        if discover is not None:
            try:
                found = await discover()
            except (HistoryError, KeyError, TypeError) as exc:
                history.stats.errors += 1
                LOG.error("historia: wyszukiwanie kontraktów: %s", exc)
        if found:
            # kontrakty z datą wygaśnięcia najpierw i osobno: ich historia znika po
            # rozliczeniu (decyzja M34), a wspólny przebieg zaczynał się od wszystkich serii
            await history.run_pass(fetchers, found, now_ms)
        await history.run_pass(fetchers, series, now_ms)
        stats = history.stats
        LOG.info(
            json.dumps(
                {
                    "event": "history_pass",
                    "ts_ms": now_ms(),
                    "months_written": stats.months_written,
                    "rows_written": stats.rows_written,
                    "requests": stats.requests,
                    "errors": stats.errors,
                    "skipped_disk": stats.skipped_disk,
                    "unknown": sorted(stats.unknown),
                    "futures": [s.symbol for s in found],
                }
            )
        )
        waited = 0.0
        while waited < cycle_s and not stop.is_set():
            heartbeat.touch()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=min(30.0, cycle_s - waited))
            waited += 30.0


async def discover_futures(fetchers: Mapping[str, Fetch], bases: Sequence[str]) -> list[Series]:
    """Kontrakty z datą wygaśnięcia z obu giełd; błąd jednej giełdy nie zabiera drugiej."""
    found: list[Series] = []
    for name, finder in (("okx", okx_futures), ("bybit", bybit_futures)):
        if name not in fetchers:
            continue
        try:
            found += await finder(fetchers[name], bases)
        except (HistoryError, KeyError, TypeError) as exc:
            LOG.error("historia: wyszukiwanie kontraktów %s: %s", name, exc)
    return found


async def keep_derivs(  # noqa: PLR0913
    derivs: Any,
    series: Sequence[Any],
    fetchers: Mapping[str, Fetch],
    *,
    stop: asyncio.Event,
    now_ms: Callable[[], int],
    heartbeat: Path,
    cycle_s: float = 3600,
) -> None:
    """Historia derywatów (decyzja M45) co `cycle_s`: funding i OI dociągane do teraz, potem
    wstecz; osobne zadanie, żeby długi przebieg świec nie wstrzymywał nowych wartości."""
    while not stop.is_set():
        heartbeat.touch()
        await derivs.run_pass(fetchers, series, now_ms)
        waited = 0.0
        while waited < cycle_s and not stop.is_set():
            heartbeat.touch()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=min(30.0, cycle_s - waited))
            waited += 30.0


def _log_derivs_end(task: asyncio.Task[None]) -> None:
    """Zadania poboczne (derywaty, likwidacje REST) nie zatrzymują świec: tylko log."""
    if not task.cancelled() and task.exception() is not None:
        LOG.error(
            "historia: zadanie poboczne zakończone wyjątkiem %r (świece działają dalej)",
            task.exception(),
        )


def _log_news_end(task: asyncio.Task[None]) -> None:
    if not task.cancelled() and task.exception() is not None:
        LOG.error(
            "newsy: zadanie zakończone wyjątkiem %r (historia działa dalej)", task.exception()
        )


def run_history_from_args(  # noqa: PLR0913, PLR0915, PLR0917
    out: Path,
    pairs: int | None,
    since: str,
    paused: bool,
    news_root: Path | None = None,
    status_dir: Path | None = None,
) -> int:
    """`python -m goatcash.stream history`: proces usługi `stream-history`.

    `news_root`: katalog archiwum surowego, do którego ten sam proces co 5 min zapisuje newsy
    (RSS i ogłoszenia giełd, decyzja M36); `None` = bez newsów.
    """
    import aiohttp  # noqa: PLC0415

    from goatcash.stream._impl.feed import Feed  # noqa: PLC0415
    from goatcash.stream._impl.transport import wall_clock_ms  # noqa: PLC0415

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    year, month = (int(x) for x in since.split("-"))
    heartbeat = Path("/tmp/goatcash-history.heartbeat")  # noqa: S108 (tmpfs kontenera)
    feed = Feed.from_universe(limit=pairs)
    history = History(out, since=(year, month))

    async def main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            with contextlib.suppress(NotImplementedError, RuntimeError):
                loop.add_signal_handler(sig, stop.set)
        if paused:
            LOG.info("historia: wstrzymana (GOATCASH_STREAM_PAUSED=1)")
            while not stop.is_set():
                heartbeat.touch()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=10)
            return
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            fetchers = {
                exchange: http_fetch(session, Pacer(rate, on_wait=heartbeat.touch), history.stats)
                for exchange, rate in (("okx", 8.0), ("bybit", 8.0))
            }
            bases = sorted({symbol.split("-")[0] for symbol in feed.symbols})
            work = asyncio.create_task(
                keep_history(
                    history,
                    [
                        *series_for(feed.symbols),
                        # stablecoiny tylko spot: raport G20a sprawdza ich świece WebSocket
                        # z REST tak jak par (recenzja M1 c)
                        *(Series(e, "spot", s) for e in ("okx", "bybit") for s in feed.stables),
                    ],
                    fetchers,
                    stop=stop,
                    now_ms=wall_clock_ms,
                    heartbeat=heartbeat,
                    discover=lambda: discover_futures(fetchers, bases),
                )
            )
            from goatcash.stream._impl.derivs_history import (  # noqa: PLC0415
                DerivHistory,
                deriv_series_for,
            )
            from goatcash.stream._impl.news import http_fetch_bytes  # noqa: PLC0415

            derivs = DerivHistory(
                out,
                since_ms=month_start(year, month),
                fetch_bytes=http_fetch_bytes(session, user_agent="goatcash-history/1.0"),
            )
            derivs_task = asyncio.create_task(
                keep_derivs(
                    derivs,
                    deriv_series_for(feed.symbols),
                    fetchers,
                    stop=stop,
                    now_ms=wall_clock_ms,
                    heartbeat=heartbeat,
                )
            )
            # derywaty nie mogą zatrzymać świec (jak newsy): tylko log
            derivs_task.add_done_callback(_log_derivs_end)
            news_task: asyncio.Task[None] | None = None
            liq_task: asyncio.Task[None] | None = None
            if news_root is not None:
                from goatcash.stream._impl.archive import RawArchive  # noqa: PLC0415
                from goatcash.stream._impl.news import (  # noqa: PLC0415
                    NewsCollector,
                    http_fetch_bytes,
                    keep_news,
                )

                collector = NewsCollector(RawArchive(news_root), status_dir=status_dir)
                news_task = asyncio.create_task(
                    keep_news(collector, http_fetch_bytes(session), stop=stop, now_ms=wall_clock_ms)
                )
                # newsy nie mogą zatrzymać historii (recenzja M36): tylko log, bez restartu
                news_task.add_done_callback(_log_news_end)
                from goatcash.stream._impl.liq_rest import (  # noqa: PLC0415
                    LiqRestCollector,
                    keep_liq_rest,
                )

                # pełne likwidacje OKX z REST: kanał WebSocket jest próbkowany (pomiar 19.12.2026)
                liq_task = asyncio.create_task(
                    keep_liq_rest(
                        LiqRestCollector(RawArchive(news_root), feed.symbols),
                        fetchers["okx"],
                        stop=stop,
                        now_ms=wall_clock_ms,
                    )
                )
                liq_task.add_done_callback(_log_derivs_end)
            stopped = asyncio.create_task(stop.wait())
            await asyncio.wait([work, stopped], return_when=asyncio.FIRST_COMPLETED)
            for task in (work, news_task, derivs_task, liq_task):
                if task is not None and not task.done():
                    task.cancel()
            if news_task is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await news_task
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await derivs_task
            if liq_task is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await liq_task
            with contextlib.suppress(asyncio.CancelledError):
                await work  # wyjątek z pracy kończy proces kodem != 0 (restart Dockera)
            stopped.cancel()

    asyncio.run(main())
    return 0
