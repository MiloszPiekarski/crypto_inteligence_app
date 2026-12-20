"""Premia kontraktów kwartalnych (krok S12a, decyzja S28): co godzinę, w cyklu ingest, ostatnia
zamknięta świeca 1 h spot i każdego notowanego kontraktu kwartalnego USDT-M Binance
(`CURRENT_QUARTER`, `NEXT_QUARTER`) dla BTC i ETH, zapis do `futures_basis` bez nadpisywania.

Od S25 (decyzja S45) także Deribit: kontrakty miesięczne i kwartalne BTC i ETH
(`settlement_period = month`, rozliczane w BTC/ETH) z publicznego API (`public/get_instruments`,
`public/get_tradingview_chart_data`) i spot Binance z tej samej świecy, jak w teście S24.
Świeca kontraktu bez obrotu jest pomijana (zamknięcie to stara cena; warunek z S24), a cena
kontraktu to mniejsza z zamknięcia świecy i bieżącej najlepszej oferty kupna (`public/ticker`;
niezależna recenzja S25, W1): pokazana premia nie jest wyższa niż ta, po której da się sprzedać.

Publiczne API Binance bez klucza (ccxt, metody niejawne): `fapiPublicGetExchangeInfo`
(kontrakty i chwila wygaśnięcia `deliveryDate`), `fapiPublicGetKlines` (kontrakt) i
`publicGetKlines` (spot). Błąd jednego kontraktu nie zatrzymuje pozostałych, a błąd całego
zadania nie zatrzymuje świec ani derywatów.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

import psycopg

from goatcash.marketdata._impl.derivatives import HOUR_MS, Call

BASES = ("BTC", "ETH")
CONTRACT = re.compile(r"^[A-Z0-9]{2,15}USDT_[0-9]{6}$")
DERIBIT_CONTRACT = re.compile(r"^(BTC|ETH)-[0-9]{1,2}[A-Z]{3}[0-9]{2}$")
DERIBIT_PERIODS = ("month",)  # miesięczne i kwartalne; = `periods` w kwartalne-deribit.json
QUARTERS = ("CURRENT_QUARTER", "NEXT_QUARTER")


@dataclass(frozen=True, slots=True)
class BasisRow:
    base: str
    contract: str
    expiry_ms: int
    ts_ms: int  # początek świecy 1 h
    spot: float
    future: float


class QuarterlySource(Protocol):
    exchange: str

    def rows(
        self, bases: Sequence[str], now_ms: int, failed: dict[str, str] | None = None
    ) -> list[BasisRow]: ...


def _close(klines: Any, open_ms: int) -> float | None:
    """Zamknięcie świecy 1 h o początku `open_ms` z odpowiedzi klines (lista list)."""
    rows = cast(list[list[Any]], klines if isinstance(klines, list) else [])
    for k in rows:
        if int(k[0]) == open_ms:
            c = float(k[4])
            return c if c > 0 else None
    return None


class BinanceQuarterly:
    exchange = "binance"

    def __init__(self, futures: Call, spot: Call) -> None:
        self._futures = futures
        self._spot = spot

    def contracts(self, bases: Sequence[str]) -> list[tuple[str, str, int]]:
        info = self._futures("fapiPublicGetExchangeInfo", {})
        out: list[tuple[str, str, int]] = []
        for s in info.get("symbols", []):
            if (
                s.get("contractType") in QUARTERS
                and s.get("status") == "TRADING"
                and s.get("quoteAsset") == "USDT"
                and s.get("baseAsset") in bases
                and CONTRACT.match(str(s.get("symbol", "")))
            ):
                out.append((str(s["baseAsset"]), str(s["symbol"]), int(s["deliveryDate"])))
        return out

    def rows(
        self, bases: Sequence[str], now_ms: int, failed: dict[str, str] | None = None
    ) -> list[BasisRow]:
        """Wiersze kontraktów; błąd jednego kontraktu trafia do `failed` i nie przerywa reszty
        (niezależna recenzja S12a, D1)."""
        open_ms = now_ms // HOUR_MS * HOUR_MS - HOUR_MS  # ostatnia zamknięta świeca
        end = str(open_ms + HOUR_MS - 1)  # okno jednej świecy (bez `limit`: ccxt Binance chce int)
        window = {"interval": "1h", "startTime": str(open_ms), "endTime": end}
        spot: dict[str, float | None] = {}
        out: list[BasisRow] = []
        for base, contract, expiry in self.contracts(bases):
            if expiry <= open_ms + HOUR_MS:
                continue
            try:
                if base not in spot:
                    k = self._spot("publicGetKlines", {"symbol": f"{base}USDT", **window})
                    spot[base] = _close(k, open_ms)
                k = self._futures("fapiPublicGetKlines", {"symbol": contract, **window})
            except Exception as exc:
                if failed is not None:
                    failed[contract] = f"{type(exc).__name__}: {str(exc)[:200]}"
                continue
            f, s = _close(k, open_ms), spot.get(base)
            if f is not None and s is not None:
                out.append(BasisRow(base, contract, expiry, open_ms, s, f))
        return out


# S27 (decyzja S47): Deribit bez logowania odrzuca szybką serię zapytań kodem 429; 19.12.2026
# na stagingu docierały tylko pojedyncze kontrakty ETH. Ponawiamy tylko przy limicie tempa.
RATE_LIMIT_RETRIES = 3
RATE_LIMIT_SLEEP_S = 2.0


def rate_limited(exc: BaseException) -> bool:
    """Błąd limitu tempa (ccxt `RateLimitExceeded`/`DDoSProtection` albo HTTP 429)."""
    name = type(exc).__name__
    return name in {"RateLimitExceeded", "DDoSProtection"} or "429" in str(exc)


class DeribitQuarterly:
    """Kontrakty miesięczne i kwartalne Deribit (S25) ze spotem Binance tej samej świecy."""

    exchange = "deribit"

    def __init__(
        self, deribit: Call, spot: Call, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        self._raw = deribit
        self._spot = spot
        self._sleep = sleep

    def _deribit(self, method: str, params: dict[str, str]) -> Any:
        """Wywołanie Deribit z ponowieniem po limicie tempa (2, 4, 8 s); inne błędy od razu."""
        for attempt in range(RATE_LIMIT_RETRIES + 1):
            try:
                return self._raw(method, params)
            except Exception as exc:
                if attempt == RATE_LIMIT_RETRIES or not rate_limited(exc):
                    raise
                self._sleep(RATE_LIMIT_SLEEP_S * 2**attempt)
        raise AssertionError("nieosiągalne")  # pragma: no cover

    def contracts(
        self, bases: Sequence[str], failed: dict[str, str] | None = None
    ) -> list[tuple[str, str, int]]:
        """Kontrakty walut z `bases`; błąd listy jednej waluty nie wyłącza drugiej (recenzja D7)."""
        out: list[tuple[str, str, int]] = []
        for base in bases:
            try:
                res = self._deribit(
                    "publicGetGetInstruments",
                    {"currency": base, "kind": "future", "expired": "false"},
                )
            except Exception as exc:
                if failed is not None:
                    failed[f"deribit:{base}"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                continue
            for x in cast(list[dict[str, Any]], res.get("result", [])):
                name = str(x.get("instrument_name", ""))
                if (
                    x.get("settlement_period") in DERIBIT_PERIODS
                    and x.get("is_active", True)
                    and x.get("instrument_type", "reversed") == "reversed"  # odwrotny (recenzja D5)
                    and x.get("settlement_currency", base) == base
                    and name.startswith(f"{base}-")
                    and DERIBIT_CONTRACT.match(name)
                ):
                    out.append((base, name, int(x["expiration_timestamp"])))
        return out

    def rows(
        self, bases: Sequence[str], now_ms: int, failed: dict[str, str] | None = None
    ) -> list[BasisRow]:
        open_ms = now_ms // HOUR_MS * HOUR_MS - HOUR_MS  # ostatnia zamknięta świeca
        window = {
            "interval": "1h",
            "startTime": str(open_ms),
            "endTime": str(open_ms + HOUR_MS - 1),
        }
        spot: dict[str, float | None] = {}
        out: list[BasisRow] = []
        for base, contract, expiry in self.contracts(bases, failed):
            if expiry <= open_ms + HOUR_MS:
                continue
            try:
                if base not in spot:
                    k = self._spot("publicGetKlines", {"symbol": f"{base}USDT", **window})
                    spot[base] = _close(k, open_ms)
                ticker = self._deribit("publicGetTicker", {"instrument_name": contract})
                chart = self._deribit(
                    "publicGetGetTradingviewChartData",
                    {
                        "instrument_name": contract,
                        "start_timestamp": str(open_ms),
                        "end_timestamp": str(open_ms + HOUR_MS - 1),
                        "resolution": "60",
                    },
                )
            except Exception as exc:
                if failed is not None:
                    failed[contract] = f"{type(exc).__name__}: {str(exc)[:200]}"
                continue
            f, s, bid = deribit_close(chart, open_ms), spot.get(base), _bid(ticker)
            if f is not None and s is not None and bid is not None:
                # ostrożniej z dwóch (recenzja W1): ostatnia transakcja świecy może być stara,
                # a krótką nogę sprzedasz najwyżej po bieżącej ofercie kupna
                out.append(BasisRow(base, contract, expiry, open_ms, s, min(f, bid)))
        return out


def _bid(ticker: Any) -> float | None:
    """Najlepsza oferta kupna z `public/ticker` (brak, zero albo kontrakt nieotwarty: None)."""
    doc = cast(dict[str, Any], ticker) if isinstance(ticker, dict) else {}
    r = cast(dict[str, Any], doc.get("result") or {})
    bid = r.get("best_bid_price")
    if r.get("state", "open") != "open" or bid is None:
        return None
    return float(bid) if float(bid) > 0 else None


def deribit_close(chart: Any, open_ms: int) -> float | None:
    """Zamknięcie świecy 1 h o początku `open_ms` z obrotem > 0 (inaczej brak ceny)."""
    doc = cast(dict[str, Any], chart) if isinstance(chart, dict) else {}
    r = cast(dict[str, Any], doc.get("result") or {})
    if r.get("status") != "ok":
        return None
    ticks, closes, vols = r.get("ticks", []), r.get("close", []), r.get("volume", [])
    for t, c, v in zip(ticks, closes, vols, strict=False):
        if int(t) == open_ms:
            return float(c) if float(c) > 0 and float(v) > 0 else None
    return None


class QuarterlyStore(Protocol):
    def write(self, exchange: str, rows: Sequence[BasisRow]) -> int: ...


_INSERT = (
    "INSERT INTO futures_basis (exchange, contract, asset_id, quote_asset_id, expiry, ts, spot, "
    "future, source) SELECT %(ex)s, %(c)s, a.asset_id, q.asset_id, "
    "to_timestamp(%(exp)s / 1000.0), to_timestamp(%(ts)s / 1000.0), %(s)s, %(f)s, %(ex)s "
    "FROM assets a, assets q WHERE a.symbol = %(base)s AND q.symbol = %(quote)s "
    "ON CONFLICT DO NOTHING"
)


class PostgresQuarterlyStore:
    """Zapis kontem ingest (INSERT na `futures_basis`, SELECT na `assets`)."""

    def __init__(self, conn: psycopg.Connection[Any], quote: str) -> None:
        conn.autocommit = True
        self._conn = conn
        self._quote = quote

    def write(self, exchange: str, rows: Sequence[BasisRow]) -> int:
        if not rows:
            return 0
        with self._conn.cursor() as cur:
            cur.executemany(
                _INSERT,
                [
                    {"ex": exchange, "c": r.contract, "exp": r.expiry_ms, "ts": r.ts_ms,
                     "s": r.spot, "f": r.future, "base": r.base, "quote": self._quote}
                    for r in rows
                ],
            )  # fmt: skip
            return max(cur.rowcount, 0)  # faktycznie wstawione, bez konfliktów (recenzja D3)


@dataclass
class QuarterlyResult:
    written: int = 0
    failed: dict[str, str] = field(default_factory=lambda: {})


class QuarterlyJob:
    """Zadanie jednej albo kilku giełd (S25: Binance i Deribit); błąd jednej giełdy nie
    zatrzymuje drugiej."""

    def __init__(
        self,
        source: QuarterlySource | Sequence[QuarterlySource],
        store: QuarterlyStore,
        bases: Sequence[str] = BASES,
    ) -> None:
        self.sources: tuple[QuarterlySource, ...] = (
            tuple(source) if isinstance(source, Sequence) else (source,)
        )
        self.store = store
        self.bases = tuple(bases)

    def run(self, now_ms: int, log: Callable[[str], None] = print) -> QuarterlyResult:
        res = QuarterlyResult()
        for src in self.sources:
            try:
                rows = src.rows(self.bases, now_ms, res.failed)
                res.written += self.store.write(src.exchange, rows)
            except Exception as exc:  # wraca w następnym cyklu; świece i derywaty działają dalej
                res.failed[src.exchange] = f"{type(exc).__name__}: {str(exc)[:200]}"
        log(f"ingest: kontrakty kwartalne zapisane {res.written}, błędy {len(res.failed)}")
        for key, err in res.failed.items():
            log(f"ingest: kontrakty kwartalne {key} BŁĄD {err}")
        return res
