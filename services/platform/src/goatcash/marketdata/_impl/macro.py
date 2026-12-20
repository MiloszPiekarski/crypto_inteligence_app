"""Dane dodatkowe E4-7: TVL z DefiLlama i makro z FRED (rozmowa 03 ścieżki produktu).

Roadmapa E4, zakres 10: „DefiLlama (dziennie), Fear & Greed (dziennie), RSS, FRED (dziennie)”.
Strach i chciwość oraz podaż stablecoinów pobiera już krok S17 (`external.py`), RSS Mózg AI
(M5); tu tylko brakujące serie, zapisywane przez ten sam magazyn punktowy w czasie
(`ExternalStore.write_daily` → `ext_daily` z historią poprawek, migracje 0017 i 0026):

- DefiLlama `historicalChainTvl` (bez klucza): TVL całego rynku DeFi i łańcuchów Ethereum
  i Solana, w USD (`defillama`, serie `tvl_total`, `tvl_ethereum`, `tvl_solana`);
- FRED, plik CSV wykresu (`fredgraph.csv`, bez klucza i bez konta): `DGS10` (rentowność 10 lat),
  `DFF` (efektywna stopa Fed), `DTWEXBGS` (szeroki indeks dolara), `VIXCLS` (VIX), `T10Y2Y`
  (spread 10 lat - 2 lata).

Tylko dni już zakończone (dzień < dzisiaj UTC; FRED publikuje dzień roboczy z opóźnieniem,
więc wartość dnia D pojawia się najwcześniej w D+1). Brak wartości FRED („.”, święta) jest
pomijany, nigdy nie interpolowany. Pierwsze pobranie serii w procesie zapisuje całą historię
(FRED od 2018 r.), kolejne tylko ostatnie 30 dni (poprawki źródeł). Błąd jednej serii nie
zatrzymuje pozostałych. Pobieranie w procesie ingest włącza `GOATCASH_MACRO=1`.
"""

from __future__ import annotations

import csv
import io
import math
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from functools import partial
from typing import Any, cast

from goatcash.marketdata._impl.external import DailyRow, ExternalStore

DAY_MS = 86_400_000
REVISE_DAYS = 30
DUE_EVERY_MS = 6 * 3_600_000
LLAMA_URL = "https://api.llama.fi/v2/historicalChainTvl{chain}"
LLAMA_SERIES: Mapping[str, str] = {
    "": "tvl_total",
    "/Ethereum": "tvl_ethereum",
    "/Solana": "tvl_solana",
}
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd=2018-01-01"
FRED_SERIES = ("DGS10", "DFF", "DTWEXBGS", "VIXCLS", "T10Y2Y")
HOSTS = frozenset({"api.llama.fi", "fred.stlouisfed.org"})
MAX_BYTES = 5 * 1024 * 1024


def _day_ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000)


def _today_ms(now_ms: int) -> int:
    return now_ms - now_ms % DAY_MS


def defillama_tvl(raw: Any, series: str, now_ms: int) -> list[DailyRow]:
    """`[{"date": sekundy (00:00 UTC), "tvl": USD}, …]` → dni zakończone, wartości skończone > 0."""
    today = _today_ms(now_ms)
    out: list[DailyRow] = []
    for item in cast(list[Any], raw if isinstance(raw, list) else []):
        if not isinstance(item, dict):
            continue
        rec = cast(dict[str, Any], item)
        day = int(rec["date"]) * 1000
        day -= day % DAY_MS
        tvl = float(rec["tvl"])
        if day < today and math.isfinite(tvl) and tvl > 0:
            out.append(DailyRow("defillama", series, "", day, tvl))
    return out


def fred_csv(text: str, series: str, now_ms: int) -> list[DailyRow]:
    """CSV FRED (`observation_date,<SERIA>`): dni zakończone; „.” albo puste = brak (pominięte)."""
    today = _today_ms(now_ms)
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if header is None or len(header) != 2 or header[1].strip() != series:  # noqa: PLR2004
        raise ValueError(f"FRED {series}: nieoczekiwany nagłówek {header!r}")
    out: list[DailyRow] = []
    for row in reader:
        if len(row) != 2 or row[1].strip() in ("", "."):  # noqa: PLR2004
            continue
        day = _day_ms(date.fromisoformat(row[0].strip()))
        value = float(row[1])
        if day < today and math.isfinite(value):
            out.append(DailyRow("fred", series, "", day, value))
    return out


def _get(url: str, timeout: float = 30.0) -> bytes:
    if not url.startswith("https://") or urllib.parse.urlparse(url).netloc not in HOSTS:
        raise ValueError("tylko https i znane źródła")
    req = urllib.request.Request(url, headers={"User-Agent": "goatcash-ingest"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310  # pyright: ignore[reportUnknownVariableType]
        body = cast(bytes, resp.read(MAX_BYTES + 1))  # pyright: ignore[reportUnknownMemberType]
    if len(body) > MAX_BYTES:
        raise ValueError("odpowiedź za duża")
    return body


def fetch_json(url: str) -> Any:
    import json  # noqa: PLC0415

    return json.loads(_get(url).decode("utf-8"))


def fetch_text(url: str) -> str:
    return _get(url).decode("utf-8")


@dataclass
class MacroResult:
    daily: dict[str, int] = field(default_factory=lambda: {})
    revised: dict[str, int] = field(default_factory=lambda: {})
    failed: dict[str, str] = field(default_factory=lambda: {})


@dataclass
class MacroJob:
    """TVL i makro raz na `DUE_EVERY_MS` (albo gdy brakuje wczorajszego dnia)."""

    store: ExternalStore
    get_json: Callable[[str], Any] = fetch_json
    get_text: Callable[[str], str] = fetch_text
    _fetched: dict[str, int] = field(default_factory=lambda: {})
    _full: set[str] = field(default_factory=set[str])  # serie z pełną historią

    def _due(self, source: str, now_ms: int) -> bool:
        last = self.store.last_day(source)
        fetched = self._fetched.get(source)
        want = _today_ms(now_ms) - DAY_MS
        return last is None or last < want or fetched is None or now_ms - fetched >= DUE_EVERY_MS

    def _recent(self, series: str, rows: list[DailyRow], now_ms: int) -> list[DailyRow]:
        """Pierwsze pobranie serii w procesie: cała historia (ta sama wartość to brak zapisu);
        potem tylko ostatnie `REVISE_DAYS` dni. Po serii, nie po źródle: `defillama` ma już
        w bazie serie stablecoinów S17, a nowe serie TVL potrzebują pełnej historii."""
        if series not in self._full:
            return rows
        since = _today_ms(now_ms) - REVISE_DAYS * DAY_MS
        return [r for r in rows if r.day_ms >= since]

    def _tvl(self, chain: str, series: str, now_ms: int) -> list[DailyRow]:
        return defillama_tvl(self.get_json(LLAMA_URL.format(chain=chain)), series, now_ms)

    def _fred(self, series: str, now_ms: int) -> list[DailyRow]:
        return fred_csv(self.get_text(FRED_URL.format(series=series)), series, now_ms)

    def run(self, now_ms: int, log: Callable[[str], None] = print) -> MacroResult:
        result = MacroResult()
        steps: dict[str, list[tuple[str, Callable[[], list[DailyRow]]]]] = {
            "defillama": [
                (series, partial(self._tvl, chain, series, now_ms))
                for chain, series in LLAMA_SERIES.items()
            ],
            "fred": [(series, partial(self._fred, series, now_ms)) for series in FRED_SERIES],
        }
        for source, series_steps in steps.items():
            if not self._due(source, now_ms):
                continue
            rows: list[DailyRow] = []
            done: list[str] = []
            for series, step in series_steps:
                try:
                    rows += self._recent(series, step(), now_ms)
                    done.append(series)
                except Exception as exc:  # jedna seria nie zatrzymuje pozostałych
                    result.failed[f"{source}:{series}"] = f"{type(exc).__name__}: {str(exc)[:200]}"
            new, revised = self.store.write_daily(rows)
            self._full.update(done)
            result.daily[source], result.revised[source] = new, revised
            if not any(k.startswith(f"{source}:") for k in result.failed):
                self._fetched[source] = now_ms
        log(f"ingest: dane makro {result}")
        return result
