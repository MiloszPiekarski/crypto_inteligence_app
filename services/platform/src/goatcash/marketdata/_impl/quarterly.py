"""Premia kontraktów kwartalnych (krok S12a, decyzja S28): co godzinę, w cyklu ingest, ostatnia
zamknięta świeca 1 h spot i każdego notowanego kontraktu kwartalnego USDT-M Binance
(`CURRENT_QUARTER`, `NEXT_QUARTER`) dla BTC i ETH, zapis do `futures_basis` bez nadpisywania.

Publiczne API Binance bez klucza (ccxt, metody niejawne): `fapiPublicGetExchangeInfo`
(kontrakty i chwila wygaśnięcia `deliveryDate`), `fapiPublicGetKlines` (kontrakt) i
`publicGetKlines` (spot). Błąd jednego kontraktu nie zatrzymuje pozostałych, a błąd całego
zadania nie zatrzymuje świec ani derywatów.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

import psycopg

from goatcash.marketdata._impl.derivatives import HOUR_MS, Call

BASES = ("BTC", "ETH")
CONTRACT = re.compile(r"^[A-Z0-9]{2,15}USDT_[0-9]{6}$")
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
    def __init__(
        self, source: QuarterlySource, store: QuarterlyStore, bases: Sequence[str] = BASES
    ) -> None:
        self.source = source
        self.store = store
        self.bases = tuple(bases)

    def run(self, now_ms: int, log: Callable[[str], None] = print) -> QuarterlyResult:
        res = QuarterlyResult()
        try:
            rows = self.source.rows(self.bases, now_ms, res.failed)
            res.written = self.store.write(self.source.exchange, rows)
        except Exception as exc:  # wraca w następnym cyklu; świece i derywaty działają dalej
            res.failed[self.source.exchange] = f"{type(exc).__name__}: {str(exc)[:200]}"
        log(f"ingest: kontrakty kwartalne zapisane {res.written}, błędy {len(res.failed)}")
        for key, err in res.failed.items():
            log(f"ingest: kontrakty kwartalne {key} BŁĄD {err}")
        return res
