"""Dane derywatów: funding i open interest kontraktów wieczystych USDT (ADR-0011, E19c, pkt 1;
krok S4).

Co godzinę, w cyklu procesu ingest (po świecach), dla każdej pary z listy i obu giełd:

- **funding** (historia stawek z chwilą rozliczenia): Bybit `GET /v5/market/funding/history`
  (category=linear, do 200 na stronę), OKX `GET /api/v5/public/funding-rate-history`
  (instId `BASE-USDT-SWAP`, do 100 na stronę, ok. 3 miesiące wstecz); od ostatniego zapisanego
  rozliczenia (przy pierwszym przebiegu `FUNDING_HISTORY_DAYS` dni, a gdy historia w bazie jest
  krótsza, raz na uruchomienie procesu uzupełnienie wstecz do tej granicy: prognoza fundingu
  S10b kalibruje się na 90 dniach rozliczeń; od S11 Bybit wstecz do początku historii świec,
  razem z premią, do cotygodniowego treningu carry);
- **open interest** w walucie bazowej: Bybit `GET /v5/market/open-interest` (intervalTime=1h,
  historia od ostatniego zapisu), OKX `GET /api/v5/public/open-interest` (tylko bieżąca
  wartość `oiCcy` z chwilą pomiaru z odpowiedzi; historia OKX powstaje od uruchomienia).

Zapis bez nadpisywania (ON CONFLICT DO NOTHING; wartość z giełdy dla chwili się nie zmienia),
instrument `perp` w `instruments` (symbol jak spot, `BASE-USDT`). Zamiast co 5 min (karta
E19c) co godzinę: model sygnałów liczy na świecach 1 h, a funding zmienia się co 8 h (decyzja
asystenta, zgoda ogólna właściciela 13.12.2026). Błąd pary nie zatrzymuje świec ani innych par.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, LiteralString, Protocol, cast

import psycopg

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
BACKFILL_DAYS = 30
FUNDING_HISTORY_DAYS = 120  # S10b: kalibracja z 90 dni + zapas
EXCHANGES = ("okx", "bybit")


@dataclass(frozen=True, slots=True)
class Point:
    ts_ms: int
    value: float


class DerivativesSource(Protocol):
    exchange: str

    def funding(self, base: str, since_ms: int, now_ms: int) -> list[Point]: ...

    def open_interest(self, base: str, since_ms: int, now_ms: int) -> list[Point]: ...


Call = Callable[[str, dict[str, str]], dict[str, Any]]


def _f(x: object) -> float:
    v = float(str(x))
    if not math.isfinite(v):
        raise ValueError(f"liczba nieskończona: {x!r}")
    return v


class BybitDerivatives:
    exchange = "bybit"

    def __init__(self, call: Call) -> None:
        self._call = call

    def _list(self, method: str, params: dict[str, str]) -> list[dict[str, Any]]:
        r = self._call(method, params)
        if r.get("retCode") not in (0, "0"):
            raise ValueError(f"bybit: retCode {r.get('retCode')!r}")
        return cast(
            list[dict[str, Any]], cast(dict[str, Any], r.get("result") or {}).get("list") or []
        )

    def funding(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        out: dict[int, float] = {}
        end = now_ms
        for _ in range(50):  # stronicowanie wstecz, najwyżej 10 000 rozliczeń
            rows = self._list(
                "publicGetV5MarketFundingHistory",
                {"category": "linear", "symbol": f"{base}USDT", "startTime": str(since_ms),
                 "endTime": str(end), "limit": "200"},
            )  # fmt: skip
            if not rows:
                break
            ts = [int(str(r["fundingRateTimestamp"])) for r in rows]
            for r, t in zip(rows, ts, strict=True):
                if since_ms <= t <= now_ms:
                    out[t] = _f(r["fundingRate"])
            if len(rows) < 200 or min(ts) <= since_ms:  # noqa: PLR2004
                break
            end = min(ts) - 1
        return [Point(t, v) for t, v in sorted(out.items())]

    def open_interest(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        out: dict[int, float] = {}
        end = now_ms
        for _ in range(50):
            rows = self._list(
                "publicGetV5MarketOpenInterest",
                {"category": "linear", "symbol": f"{base}USDT", "intervalTime": "1h",
                 "startTime": str(since_ms), "endTime": str(end), "limit": "200"},
            )  # fmt: skip
            if not rows:
                break
            ts = [int(str(r["timestamp"])) for r in rows]
            for r, t in zip(rows, ts, strict=True):
                if since_ms <= t <= now_ms and t % HOUR_MS == 0:
                    out[t] = _f(r["openInterest"])
            if len(rows) < 200 or min(ts) <= since_ms:  # noqa: PLR2004
                break
            end = min(ts) - 1
        return [Point(t, v) for t, v in sorted(out.items())]

    def premium(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        """Premia kontraktu względem indeksu ze świec 1 h (zamknięcie świecy, `ts` = początek
        świecy); tylko świece zamknięte (`ts + 1 h ≤ now`). Carry (S9, decyzja S25)."""
        out: dict[int, float] = {}
        start = since_ms // HOUR_MS * HOUR_MS
        for _ in range(60):  # okna po 1000 świec, najwyżej ok. 7 lat
            if start >= now_ms:
                break
            end = min(now_ms, start + 1000 * HOUR_MS)
            rows = self._list(
                "publicGetV5MarketPremiumIndexPriceKline",
                {"category": "linear", "symbol": f"{base}USDT", "interval": "60",
                 "start": str(start), "end": str(end - 1), "limit": "1000"},
            )  # fmt: skip
            for r in cast(list[list[object]], rows):
                t = int(str(r[0]))
                if since_ms <= t and t + HOUR_MS <= now_ms and t % HOUR_MS == 0:
                    out[t] = _f(r[4])
            start = end
        return [Point(t, v) for t, v in sorted(out.items())]


class OkxDerivatives:
    exchange = "okx"

    def __init__(self, call: Call) -> None:
        self._call = call

    def _data(self, method: str, params: dict[str, str]) -> list[dict[str, Any]]:
        r = self._call(method, params)
        if r.get("code") != "0":
            raise ValueError(f"okx: kod odpowiedzi {r.get('code')!r}")
        return cast(list[dict[str, Any]], r.get("data") or [])

    def funding(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        out: dict[int, float] = {}
        after: str | None = None
        for _ in range(50):
            params = {"instId": f"{base}-USDT-SWAP", "limit": "100"}
            if after is not None:
                params["after"] = after  # starsze niż ten czas
            rows = self._data("publicGetPublicFundingRateHistory", params)
            if not rows:
                break
            ts = [int(str(r["fundingTime"])) for r in rows]
            for r, t in zip(rows, ts, strict=True):
                if since_ms <= t <= now_ms:
                    out[t] = _f(r.get("realizedRate") or r["fundingRate"])
            if len(rows) < 100 or min(ts) <= since_ms:  # noqa: PLR2004
                break
            after = str(min(ts))
        return [Point(t, v) for t, v in sorted(out.items())]

    def open_interest(self, base: str, since_ms: int, now_ms: int) -> list[Point]:
        rows = self._data(
            "publicGetPublicOpenInterest", {"instType": "SWAP", "instId": f"{base}-USDT-SWAP"}
        )
        if not rows:
            return []
        # chwila pomiaru z odpowiedzi giełdy (nie pełna godzina: wartość znana dopiero wtedy;
        # audyt 13.12.2026, ustalenie 17)
        ts = int(str(rows[0].get("ts") or now_ms))
        if ts < since_ms or ts > now_ms + HOUR_MS:
            return []
        return [Point(ts, _f(rows[0]["oiCcy"]))]


class DerivativesStore(Protocol):
    def last_ts(self, exchange: str, base: str, table: str) -> int | None: ...
    def first_ts(self, exchange: str, base: str, table: str) -> int | None: ...
    def write(self, exchange: str, base: str, table: str, points: Sequence[Point]) -> int: ...


TABLES = ("funding_rates", "open_interest", "premium_index")
_LAST: dict[str, LiteralString] = {
    "funding_rates": "SELECT extract(epoch FROM max(ts)) * 1000 FROM funding_rates "
    "WHERE instrument_id = %s",
    "open_interest": "SELECT extract(epoch FROM max(ts)) * 1000 FROM open_interest "
    "WHERE instrument_id = %s",
    "premium_index": "SELECT extract(epoch FROM max(ts)) * 1000 FROM premium_index "
    "WHERE instrument_id = %s",
}
_FIRST: dict[str, LiteralString] = {
    "funding_rates": "SELECT extract(epoch FROM min(ts)) * 1000 FROM funding_rates "
    "WHERE instrument_id = %s",
    "premium_index": "SELECT extract(epoch FROM min(ts)) * 1000 FROM premium_index "
    "WHERE instrument_id = %s",
}
_INSERT: dict[str, LiteralString] = {
    "funding_rates": "INSERT INTO funding_rates (instrument_id, ts, rate, source) "
    "VALUES (%s, to_timestamp(%s / 1000.0), %s, %s) ON CONFLICT DO NOTHING",
    "open_interest": "INSERT INTO open_interest (instrument_id, ts, open_interest, source) "
    "VALUES (%s, to_timestamp(%s / 1000.0), %s, %s) ON CONFLICT DO NOTHING",
    "premium_index": "INSERT INTO premium_index (instrument_id, ts, premium, source) "
    "VALUES (%s, to_timestamp(%s / 1000.0), %s, %s) ON CONFLICT DO NOTHING",
}


class PostgresDerivativesStore:
    """Zapis kontem procesu ingest (INSERT na `funding_rates`, `open_interest`, `premium_index`,
    `instruments`)."""

    def __init__(self, conn: psycopg.Connection[Any], quote: str) -> None:
        conn.autocommit = True
        self._conn = conn
        self._quote = quote
        self._ids: dict[tuple[str, str], int] = {}

    def _instrument(self, exchange: str, base: str) -> int:
        key = (exchange, base)
        if key not in self._ids:
            symbol = f"{base}-{self._quote}"
            self._conn.execute(
                "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
                "SELECT %s, %s, 'perp', b.asset_id, q.asset_id FROM assets b, assets q "
                "WHERE b.symbol = %s AND q.symbol = %s "
                "ON CONFLICT (exchange, symbol, kind) DO NOTHING",
                (exchange, symbol, base, self._quote),
            )
            row = self._conn.execute(
                "SELECT instrument_id FROM instruments WHERE exchange = %s AND symbol = %s "
                "AND kind = 'perp'",
                (exchange, symbol),
            ).fetchone()
            if row is None:
                raise ValueError(f"brak aktywa {base} albo {self._quote} w assets")
            self._ids[key] = int(row[0])
        return self._ids[key]

    def last_ts(self, exchange: str, base: str, table: str) -> int | None:
        if table not in TABLES:
            raise ValueError(table)
        iid = self._instrument(exchange, base)
        row = self._conn.execute(_LAST[table], (iid,)).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def first_ts(self, exchange: str, base: str, table: str) -> int | None:
        """Najstarszy zapis (funding i premia: uzupełnianie historii wstecz, S10b i S11)."""
        if table not in _FIRST:
            raise ValueError(table)
        iid = self._instrument(exchange, base)
        row = self._conn.execute(_FIRST[table], (iid,)).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def write(self, exchange: str, base: str, table: str, points: Sequence[Point]) -> int:
        if table not in TABLES or not points:
            return 0
        iid = self._instrument(exchange, base)
        with self._conn.cursor() as cur:
            cur.executemany(_INSERT[table], [(iid, p.ts_ms, p.value, exchange) for p in points])
        return len(points)


@dataclass
class DerivativesResult:
    written: int = 0
    failed: dict[str, str] = field(default_factory=lambda: {})


class DerivativesJob:
    def __init__(
        self,
        sources: Sequence[DerivativesSource],
        store: DerivativesStore,
        bases: Sequence[str],
        *,
        history_from_ms: int | None = None,
    ) -> None:
        self.sources = tuple(sources)
        self.store = store
        self.bases = tuple(bases)
        # S11 (decyzja S30): funding i premia Bybit od początku historii świec (universe.toml),
        # do cotygodniowego treningu carry w workerze; None = tylko `FUNDING_HISTORY_DAYS`
        self.history_from_ms = history_from_ms
        self._extended: set[tuple[str, str, str]] = set()  # uzupełnione wstecz w tym procesie

    def _target(self, table: str, now_ms: int) -> int | None:
        """Początek historii, do którego seria jest uzupełniana wstecz (tylko Bybit: prognoza
        fundingu S10b, D5', i carry S9/S11 liczą się z Bybit)."""
        recent = now_ms - FUNDING_HISTORY_DAYS * DAY_MS
        if table == "funding_rates":
            return recent if self.history_from_ms is None else min(recent, self.history_from_ms)
        if table == "premium_index":
            return self.history_from_ms
        return None

    def _extend(
        self,
        exchange: str,
        base: str,
        table: str,
        fetch: Callable[[str, int, int], list[Point]],
        now_ms: int,
    ) -> int:
        """Raz na proces (po udanym zapisie), tylko Bybit: gdy najstarszy zapis jest młodszy niż
        początek historii (`_target`), dociągnięcie starszych. Zapis bez nadpisywania, więc
        ponowienie po błędzie niczego nie psuje; giełda bez starszych danych = jedno zapytanie
        na proces."""
        key = (exchange, base, table)
        target = self._target(table, now_ms)
        if key in self._extended or exchange != "bybit" or target is None:
            return 0
        first = self.store.first_ts(exchange, base, table)
        if first is None or first <= target + DAY_MS:
            self._extended.add(key)
            return 0
        # do `first` włącznie (zapis bez nadpisywania): premia bierze tylko świece zamknięte
        # przed końcem zakresu, więc `first - 1` gubiło świecę przed najstarszą (recenzja S11, W3)
        written = self.store.write(exchange, base, table, fetch(base, target, first))
        self._extended.add(key)  # dopiero po udanym zapisie: błąd = ponowienie w kolejnym cyklu
        return written

    def run(
        self,
        now_ms: int,
        log: Callable[[str], None] = print,
        on_progress: Callable[[], None] = lambda: None,
    ) -> DerivativesResult:
        res = DerivativesResult()
        for src in self.sources:
            for base in self.bases:
                fetches: list[tuple[str, Callable[[str, int, int], list[Point]]]] = [
                    ("funding_rates", src.funding),
                    ("open_interest", src.open_interest),
                ]
                premium = getattr(src, "premium", None)  # premia: tylko giełdy, które ją mają
                if callable(premium):
                    fetches.append(
                        ("premium_index", cast(Callable[[str, int, int], list[Point]], premium))
                    )
                for table, fetch in fetches:
                    try:
                        last = self.store.last_ts(src.exchange, base, table)
                        days = FUNDING_HISTORY_DAYS if table == "funding_rates" else BACKFILL_DAYS
                        since = now_ms - days * DAY_MS if last is None else last + 1
                        res.written += self.store.write(
                            src.exchange, base, table, fetch(base, since, now_ms)
                        )
                        if table in ("funding_rates", "premium_index"):
                            target = self._target(table, now_ms)
                            if last is None and target is not None and since <= target:
                                # pierwszy przebieg pobrał już całą historię (funding: 120 dni)
                                self._extended.add((src.exchange, base, table))
                            res.written += self._extend(src.exchange, base, table, fetch, now_ms)
                    except Exception as exc:  # para i giełda wracają w następnym cyklu
                        key = f"{src.exchange}:{base}:{table}"
                        res.failed[key] = f"{type(exc).__name__}: {str(exc)[:200]}"
                on_progress()  # heartbeat ingestu po każdej parze (ustalenie 18)
        log(f"ingest: derywaty zapisane {res.written}, błędy {len(res.failed)}")
        for key, err in sorted(res.failed.items())[:10]:
            log(f"ingest: derywaty {key} BŁĄD {err}")
        return res


def ccxt_call(client: object) -> Call:
    """Metoda API niejawnego ccxt po nazwie (z limitem zapytań klienta)."""

    def call(method: str, params: dict[str, str]) -> dict[str, Any]:
        return cast(Callable[[dict[str, str]], dict[str, Any]], getattr(client, method))(params)

    return call
