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

S26b (audyt 21.12.2026, K1): dziennik kwartalny rozlicza wpis na świecy kończącej się w chwili
wygaśnięcia (`ts` = wygaśnięcie − 1 h). Tej świecy nie ma już na liście notowanych kontraktów
(Binance zmienia status, Deribit zwraca ją tylko z `expired=true`), więc źródło pamięta kontrakty
z poprzednich godzin, a Deribit po starcie procesu pyta raz także o wygasłe. Świecę wyjścia
pobiera po jej zamknięciu i ponawia co godzinę do skutku, najdłużej `EXIT_WINDOW_MS` (potem
dziennik daje `void`). Cena kontraktu w świecy wyjścia to jej zamknięcie (kontrakt wygasa, oferty
kupna już nie ma).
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
EXIT_WINDOW_MS = 48 * HOUR_MS  # = `VOID_AFTER_MS` dziennika kwartalnego (signals)

Contract = tuple[str, str, int]  # waluta, kontrakt, chwila wygaśnięcia (ms)


def exit_due(expiry_ms: int, open_ms: int, now_ms: int) -> bool:
    """Świeca wyjścia (początek wygaśnięcie − 1 h) już zamknięta i jeszcze w oknie ponowień;
    `open_ms` to początek ostatniej zamkniętej świecy."""
    return expiry_ms <= open_ms + HOUR_MS and now_ms - expiry_ms < EXIT_WINDOW_MS


class ExitMemory:
    """Kontrakty widziane na liście giełdy i te, których świeca wyjścia jest już zapisana."""

    def __init__(self) -> None:
        self.known: dict[str, Contract] = {}
        self.done: set[str] = set()

    def merge(self, listed: Sequence[Contract], now_ms: int) -> list[Contract]:
        for c in listed:
            self.known[c[1]] = c
        for name, c in list(self.known.items()):  # poza oknem ponowień: zapominamy
            if now_ms - c[2] >= EXIT_WINDOW_MS:
                del self.known[name]
                self.done.discard(name)
        return sorted(self.known.values(), key=lambda c: (c[0], c[2], c[1]))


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
        self._memory = ExitMemory()

    def contracts(self, bases: Sequence[str], now_ms: int | None = None) -> list[Contract]:
        """Notowane kontrakty kwartalne; z `now_ms` także te wygasłe w oknie świecy wyjścia
        (po wygaśnięciu Binance zmienia im status, a zostają na liście jakiś czas)."""
        info = self._futures("fapiPublicGetExchangeInfo", {})
        out: list[Contract] = []
        for s in info.get("symbols", []):
            if not (
                s.get("contractType") in QUARTERS
                and s.get("quoteAsset") == "USDT"
                and s.get("baseAsset") in bases
                and CONTRACT.match(str(s.get("symbol", "")))
            ):
                continue
            expiry = int(s["deliveryDate"])
            recent = now_ms is not None and expiry <= now_ms < expiry + EXIT_WINDOW_MS
            if s.get("status") == "TRADING" or recent:
                out.append((str(s["baseAsset"]), str(s["symbol"]), expiry))
        return out

    def rows(
        self, bases: Sequence[str], now_ms: int, failed: dict[str, str] | None = None
    ) -> list[BasisRow]:
        """Wiersze kontraktów (ostatnia zamknięta świeca) i świece wyjścia wygasłych; błąd
        jednego kontraktu trafia do `failed` i nie przerywa reszty (niezależna recenzja S12a,
        D1)."""
        open_ms = now_ms // HOUR_MS * HOUR_MS - HOUR_MS  # ostatnia zamknięta świeca
        spot: dict[tuple[str, int], float | None] = {}
        out: list[BasisRow] = []
        for base, contract, expiry in self._memory.merge(self.contracts(bases, now_ms), now_ms):
            exit_candle = expiry <= open_ms + HOUR_MS
            if exit_candle and not (
                exit_due(expiry, open_ms, now_ms) and contract not in self._memory.done
            ):
                continue
            ts = expiry - HOUR_MS if exit_candle else open_ms
            # okno jednej świecy (bez `limit`: ccxt Binance chce int)
            window = {"interval": "1h", "startTime": str(ts), "endTime": str(ts + HOUR_MS - 1)}
            try:
                if (base, ts) not in spot:
                    k = self._spot("publicGetKlines", {"symbol": f"{base}USDT", **window})
                    spot[base, ts] = _close(k, ts)
                k = self._futures("fapiPublicGetKlines", {"symbol": contract, **window})
            except Exception as exc:
                if failed is not None:
                    failed[contract] = f"{type(exc).__name__}: {str(exc)[:200]}"
                continue
            f, s = _close(k, ts), spot.get((base, ts))
            if f is not None and s is not None:
                out.append(BasisRow(base, contract, expiry, ts, s, f))
                if exit_candle:
                    self._memory.done.add(contract)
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
        self._memory = ExitMemory()
        self._seeded = False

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
        self, bases: Sequence[str], failed: dict[str, str] | None = None, *, expired: bool = False
    ) -> list[Contract]:
        """Kontrakty walut z `bases`; błąd listy jednej waluty nie wyłącza drugiej (recenzja D7).
        `expired=True`: kontrakty już wygasłe (bez warunku `is_active`)."""
        out: list[Contract] = []
        for base in bases:
            try:
                res = self._deribit(
                    "publicGetGetInstruments",
                    {"currency": base, "kind": "future", "expired": "true" if expired else "false"},
                )
            except Exception as exc:
                if failed is not None:
                    failed[f"deribit:{base}"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                continue
            for x in cast(list[dict[str, Any]], res.get("result", [])):
                name = str(x.get("instrument_name", ""))
                if (
                    x.get("settlement_period") in DERIBIT_PERIODS
                    and (expired or x.get("is_active", True))
                    and x.get("instrument_type", "reversed") == "reversed"  # odwrotny (recenzja D5)
                    and x.get("settlement_currency", base) == base
                    and name.startswith(f"{base}-")
                    and DERIBIT_CONTRACT.match(name)
                ):
                    out.append((base, name, int(x["expiration_timestamp"])))
        return out

    def _listed(
        self, bases: Sequence[str], now_ms: int, failed: dict[str, str] | None
    ) -> list[Contract]:
        """Notowane kontrakty; po starcie procesu raz także wygasłe w oknie świecy wyjścia (pamięć
        z poprzednich godzin przepadła z restartem)."""
        listed = self.contracts(bases, failed)
        if not self._seeded:
            errors: dict[str, str] = {}
            gone = self.contracts(bases, errors, expired=True)
            listed += [c for c in gone if c[2] <= now_ms < c[2] + EXIT_WINDOW_MS]
            self._seeded = not errors  # po błędzie pytamy znów w następnej godzinie
            if failed is not None:
                failed.update(errors)
        return listed

    def rows(
        self, bases: Sequence[str], now_ms: int, failed: dict[str, str] | None = None
    ) -> list[BasisRow]:
        open_ms = now_ms // HOUR_MS * HOUR_MS - HOUR_MS  # ostatnia zamknięta świeca
        spot: dict[tuple[str, int], float | None] = {}
        out: list[BasisRow] = []
        listed = self._listed(bases, now_ms, failed)
        for base, contract, expiry in self._memory.merge(listed, now_ms):
            exit_candle = expiry <= open_ms + HOUR_MS
            if exit_candle and not (
                exit_due(expiry, open_ms, now_ms) and contract not in self._memory.done
            ):
                continue
            ts = expiry - HOUR_MS if exit_candle else open_ms
            window = {"interval": "1h", "startTime": str(ts), "endTime": str(ts + HOUR_MS - 1)}
            try:
                if (base, ts) not in spot:
                    k = self._spot("publicGetKlines", {"symbol": f"{base}USDT", **window})
                    spot[base, ts] = _close(k, ts)
                # wygasły kontrakt nie ma już oferty kupna: w świecy wyjścia samo zamknięcie
                ticker = (
                    None
                    if exit_candle
                    else self._deribit("publicGetTicker", {"instrument_name": contract})
                )
                chart = self._deribit(
                    "publicGetGetTradingviewChartData",
                    {
                        "instrument_name": contract,
                        "start_timestamp": str(ts),
                        "end_timestamp": str(ts + HOUR_MS - 1),
                        "resolution": "60",
                    },
                )
            except Exception as exc:
                if failed is not None:
                    failed[contract] = f"{type(exc).__name__}: {str(exc)[:200]}"
                continue
            f, s = deribit_close(chart, ts), spot.get((base, ts))
            if exit_candle:
                if f is not None and s is not None:
                    out.append(BasisRow(base, contract, expiry, ts, s, f))
                    self._memory.done.add(contract)
                continue
            bid = _bid(ticker)
            if f is not None and s is not None and bid is not None:
                # ostrożniej z dwóch (recenzja W1): ostatnia transakcja świecy może być stara,
                # a krótką nogę sprzedasz najwyżej po bieżącej ofercie kupna
                out.append(BasisRow(base, contract, expiry, ts, s, min(f, bid)))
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
