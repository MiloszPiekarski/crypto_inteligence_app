"""Dane derywatów dla agentów (E7 pełne, agent Derivatives): funding i open interest.

Źródło: tabele `funding_rates` i `open_interest` zapisywane przez proces ingest (E19c, krok S4;
`marketdata/_impl/derivatives.py`), kontrakty wieczyste `BASE-QUOTE` na OKX i Bybit. Agent nie
czyta bazy: worker dokłada do panelu szeregi wyrównane do siatki godzin
(`attach_derivatives`), więc agent widzi je tak jak ceny, wyłącznie z wierszy `as_of ≤ t`.

Wyrównanie (point-in-time): w wierszu `as_of_i` wartość to ostatni punkt giełdy z chwilą
`ts ≤ as_of_i − AVAILABLE_AFTER_MS` (1 h: ingest zapisuje funding i OI w cyklu godzinowym po
świecach, więc punkt z chwili ts jest w bazie najpóźniej przed następną pełną godziną; ta
sama reguła na żywo i w walk-forward, recenzja PR 2, W2) i nie starszy niż `max_age` od tej
granicy (funding: 9 h, rozliczenie co 8 h; OI: 2 h), inaczej NaN. Funding pary = średnia
giełd z wartością, OI = suma giełd tylko, gdy obie giełdy mają wartość w tym wierszu, a gdy
którejś brak w całej historii pary, to druga sama (inaczej zmiana OI mieszałaby zasięg
giełd). Punkt z giełdy zapisany później z wcześniejszą chwilą (uzupełnianie historii)
traktujemy jak znany w swojej chwili: stawka fundingu i OI z tej chwili są faktem rynkowym,
nie prognozą.

Odczyt przyrostowy (`DerivativesCache`): pierwszy odczyt `LOOKBACK_DAYS` dni (funding rok,
OI 3 dni: OI służy tylko bieżącej zmianie 24 h), potem tylko od
ostatniej chwili w pamięci minus 2 dni zapasu (spóźnione punkty), jedno zapytanie na tabelę
i giełdę dla wszystkich par (bez nowego połączenia: to samo połączenie co dowody).
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, LiteralString, Protocol

import numpy as np

from goatcash.agents._impl.panel import FloatArray, PairHistory, Panel
from goatcash.marketdata.api import HOUR_MS

DAY_MS = 24 * HOUR_MS
EXCHANGES = ("okx", "bybit")
TABLES = ("funding_rates", "open_interest")
# Funding: historia do częstości w koszykach (rok) i z-score (30 dni); OI tylko bieżąca zmiana
# 24 h (pamięć: OI co godzinę z 150 par przez rok to miliony punktów).
LOOKBACK_DAYS = {"funding_rates": 400, "open_interest": 3}
OVERLAP_MS = 2 * DAY_MS
AVAILABLE_AFTER_MS = HOUR_MS
FULL_RELOAD_MS = DAY_MS  # pełne przeładowanie raz na dobę (spóźnione pary, uzupełnianie wstecz)
FUNDING_MAX_AGE_MS = 9 * HOUR_MS
OI_MAX_AGE_MS = 2 * HOUR_MS

Points = list[tuple[int, float]]


class DerivativesSource(Protocol):
    def since(self, table: str, quote: str, exchange: str, since_ms: int) -> dict[str, Points]:
        """Punkty (chwila ms, wartość) od `since_ms` włącznie, rosnąco, per waluta bazowa."""
        ...


class InMemoryDerivativesSource:
    def __init__(self, rows: Mapping[tuple[str, str, str, str], Points]) -> None:
        """`rows[(tabela, giełda, baza, kwotowanie)]` = punkty."""
        self._rows = {k: sorted(v) for k, v in rows.items()}

    def since(self, table: str, quote: str, exchange: str, since_ms: int) -> dict[str, Points]:
        return {
            base: [p for p in pts if p[0] >= since_ms]
            for (t, ex, base, q), pts in self._rows.items()
            if t == table and ex == exchange and q == quote
        }


_SQL: dict[str, LiteralString] = {
    "funding_rates": (
        "SELECT b.symbol, (extract(epoch FROM f.ts) * 1000)::bigint, f.rate::float8 "
        "FROM funding_rates f JOIN instruments i ON i.instrument_id = f.instrument_id "
        "JOIN assets b ON b.asset_id = i.base_asset_id "
        "JOIN assets q ON q.asset_id = i.quote_asset_id "
        "WHERE i.exchange = %(ex)s AND i.kind = 'perp' AND q.symbol = %(quote)s "
        "AND f.ts >= %(since)s ORDER BY 1, 2"
    ),
    "open_interest": (
        "SELECT b.symbol, (extract(epoch FROM o.ts) * 1000)::bigint, o.open_interest::float8 "
        "FROM open_interest o JOIN instruments i ON i.instrument_id = o.instrument_id "
        "JOIN assets b ON b.asset_id = i.base_asset_id "
        "JOIN assets q ON q.asset_id = i.quote_asset_id "
        "WHERE i.exchange = %(ex)s AND i.kind = 'perp' AND q.symbol = %(quote)s "
        "AND o.ts >= %(since)s ORDER BY 1, 2"
    ),
}

Query = Callable[[LiteralString, Mapping[str, Any]], Sequence[tuple[Any, ...]]]


class PostgresDerivativesReader:
    """Odczyt kontem workera (SELECT na `funding_rates`, `open_interest`, `instruments`,
    `assets`); `query` wykonuje zapytanie na istniejącym połączeniu procesu."""

    def __init__(self, query: Query) -> None:
        self._query = query

    def since(self, table: str, quote: str, exchange: str, since_ms: int) -> dict[str, Points]:
        if table not in _SQL:
            raise ValueError(table)
        params = {
            "ex": exchange,
            "quote": quote,
            "since": datetime.fromtimestamp(since_ms / 1000, UTC),
        }
        out: dict[str, Points] = {}
        for base, ts, value in self._query(_SQL[table], params):
            v = float(value)
            if math.isfinite(v):
                out.setdefault(str(base), []).append((int(ts), v))
        return out


class DerivativesCache:
    """Punkty wszystkich par w pamięci procesu, doczytywane przyrostowo."""

    def __init__(
        self,
        source: DerivativesSource,
        quote: str,
        lookback_days: Mapping[str, int] | None = None,
    ) -> None:
        """`lookback_days`: dni historii na tabelę (0 = tabela pomijana); domyślnie
        `LOOKBACK_DAYS` (worker), raport walk-forward czyta pełną historię fundingu."""
        self.source = source
        self.quote = quote
        self.lookback = dict(lookback_days if lookback_days is not None else LOOKBACK_DAYS)
        self._data: dict[tuple[str, str], dict[str, dict[int, float]]] = {}
        self._last: dict[tuple[str, str], int] = {}
        self._full_at: int | None = None

    def refresh(self, now_ms: int) -> None:
        """Doczytanie od ostatniej chwili w pamięci (minus zapas); raz na dobę pełne
        przeładowanie okna: znacznik jest wspólny dla par, więc para nadrabiająca po dłuższej
        przerwie albo uzupełnianie historii wstecz trafiłyby inaczej do pamięci dopiero po
        restarcie procesu (recenzja PR 2, W1)."""
        if self._full_at is None or now_ms - self._full_at >= FULL_RELOAD_MS:
            self._data.clear()
            self._last.clear()
            self._full_at = now_ms
        for table in TABLES:
            if self.lookback.get(table, 0) <= 0:
                continue
            for ex in EXCHANGES:
                key = (table, ex)
                since = self._last.get(key, now_ms - self.lookback[table] * DAY_MS + OVERLAP_MS)
                rows = self.source.since(table, self.quote, ex, since - OVERLAP_MS)
                store = self._data.setdefault(key, {})
                horizon = now_ms - self.lookback[table] * DAY_MS
                for base, pts in rows.items():
                    series = store.setdefault(base, {})
                    for ts, v in pts:
                        series[ts] = v
                        self._last[key] = max(self._last.get(key, since), ts)
                    for old in [t for t in series if t < horizon]:
                        del series[old]

    def bases(self, table: str, exchange: str) -> list[str]:
        return list(self._data.get((table, exchange), {}))

    def points(self, table: str, exchange: str, base: str) -> Points:
        series = self._data.get((table, exchange), {}).get(base, {})
        return sorted(series.items())


def align_last(points: Points, first_as_of_ms: int, n: int, max_age_ms: int) -> FloatArray:
    """Ostatni punkt z chwilą ≤ as_of wiersza − 1 h (dostępność) i nie starszy niż
    `max_age_ms` od tej granicy (NaN: brak)."""
    out = np.full(n, math.nan)
    if not points or n == 0:
        return out
    ts = np.asarray([p[0] for p in points], dtype=np.int64)
    values = np.asarray([p[1] for p in points], dtype=np.float64)
    grid = first_as_of_ms + np.arange(n, dtype=np.int64) * HOUR_MS - AVAILABLE_AFTER_MS
    k = np.searchsorted(ts, grid, side="right") - 1
    ok = k >= 0
    kk = np.where(ok, k, 0)
    ok &= grid - ts[kk] <= max_age_ms
    out[ok] = values[kk[ok]]
    return out


def pair_series(
    cache: DerivativesCache, base: str, first_as_of_ms: int, n: int
) -> tuple[FloatArray, FloatArray]:
    """(funding, open interest) pary na siatce historii (reguły w opisie modułu)."""
    fund = [
        align_last(cache.points("funding_rates", ex, base), first_as_of_ms, n, FUNDING_MAX_AGE_MS)
        for ex in EXCHANGES
    ]
    oi = [
        align_last(cache.points("open_interest", ex, base), first_as_of_ms, n, OI_MAX_AGE_MS)
        for ex in EXCHANGES
    ]
    stacked = np.vstack(fund)
    with np.errstate(invalid="ignore"):
        has = np.isfinite(stacked)
        funding = np.where(
            np.any(has, axis=0),
            np.nansum(np.where(has, stacked, 0.0), axis=0) / np.maximum(np.sum(has, axis=0), 1),
            math.nan,
        )
    present = [bool(np.any(np.isfinite(a))) for a in oi]
    used = [a for a, p in zip(oi, present, strict=True) if p]
    # suma giełd: NaN, gdy w wierszu brak którejś z giełd z historią
    open_interest = np.sum(np.vstack(used), axis=0) if used else np.full(n, math.nan)
    return funding, open_interest


def attach_derivatives(panel: Panel, cache: DerivativesCache) -> Panel:
    """Panel z szeregami derywatów dla par o kwotowaniu cache (pozostałe bez zmian)."""
    histories: dict[Any, PairHistory] = {}
    for pair, hist in panel.histories.items():
        if pair.quote != cache.quote or hist.n == 0:
            histories[pair] = hist
            continue
        funding, oi = pair_series(cache, pair.base, hist.first_as_of_ms, hist.n)
        histories[pair] = replace(hist, funding=funding, open_interest=oi)
    return Panel(panel.as_of_ms, histories)


def attach_pair(panel: Panel, pair: Any, cache: DerivativesCache) -> Panel:
    """Panel z szeregami derywatów tylko dla jednej pary (worker: oceniana para)."""
    hist = panel.histories.get(pair)
    if hist is None or hist.n == 0 or pair.quote != cache.quote:
        return panel
    funding, oi = pair_series(cache, pair.base, hist.first_as_of_ms, hist.n)
    histories = dict(panel.histories)
    histories[pair] = replace(hist, funding=funding, open_interest=oi)
    return Panel(panel.as_of_ms, histories)


def digest(cache: DerivativesCache) -> str:
    """SHA-256 wszystkich punktów w pamięci (skrót danych raportu walk-forward, recenzja
    PR 2, W5: wynik agenta Derivatives zależy od fundingu, nie tylko od świec)."""
    h = hashlib.sha256()
    for table in TABLES:
        for ex in EXCHANGES:
            for base in sorted(cache.bases(table, ex)):
                h.update(f"{table}|{ex}|{base}|".encode())
                for ts, v in cache.points(table, ex, base):
                    h.update(f"{ts}:{v!r};".encode())
    return h.hexdigest()
