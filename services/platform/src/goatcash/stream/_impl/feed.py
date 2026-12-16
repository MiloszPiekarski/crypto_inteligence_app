"""Konfiguracja strumienia i rozdział wiadomości na parsery (krok M1).

Lista par: 20 par spot z uniwersum `marketdata` (decyzja W5: 20, rozszerzenie do 30 po
pomiarze) i pary stablecoinów do wyłącznika depeg (strażnik ryzyka, krok M4). Kontrakty
wieczyste tych samych par tylko dla likwidacji.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from goatcash.marketdata.api import load_universe
from goatcash.stream._impl.parse import (
    BYBIT_LINEAR_URL,
    BYBIT_SPOT_URL,
    OKX_BUSINESS_URL,
    OKX_PUBLIC_URL,
    bybit_subscriptions,
    bybit_symbols,
    okx_subscriptions,
    parse_bybit,
    parse_okx,
)
from goatcash.stream._impl.transport import Connection, bybit_connection, okx_connection
from goatcash.stream._impl.types import Event, ParseError

STABLES: tuple[str, ...] = ("USDC-USDT",)
EXCHANGES: tuple[str, ...] = ("okx", "bybit")


@dataclass(frozen=True, slots=True)
class Feed:
    """Pary i stablecoiny; parsuje wiadomość według adresu połączenia."""

    symbols: tuple[str, ...]
    stables: tuple[str, ...] = STABLES
    exchanges: tuple[str, ...] = EXCHANGES

    @classmethod
    def from_universe(cls, limit: int | None = None) -> Feed:
        universe = load_universe()
        if limit is not None and not 1 <= limit <= len(universe.symbols):
            raise ValueError(f"limit par poza zakresem 1–{len(universe.symbols)}: {limit}")
        symbols = universe.symbols if limit is None else universe.symbols[:limit]
        return cls(symbols=symbols)

    @property
    def all_symbols(self) -> frozenset[str]:
        return frozenset((*self.symbols, *self.stables))

    def connections(self, exchanges: Sequence[str] = EXCHANGES) -> list[Connection]:
        result: list[Connection] = []
        if "okx" in exchanges:
            for url, subs in okx_subscriptions(self.symbols, self.stables).items():
                result.append(okx_connection(url, subs))
        if "bybit" in exchanges:
            for url, subs in bybit_subscriptions(self.symbols, self.stables).items():
                if subs:
                    result.append(bybit_connection(url, subs))
        return result

    def parse(self, url: str, raw: str, received_at_ms: int) -> list[Event]:
        if url in (OKX_PUBLIC_URL, OKX_BUSINESS_URL):
            return parse_okx(raw, received_at_ms, self.all_symbols)
        codes = bybit_symbols([*self.symbols, *self.stables])
        if url == BYBIT_SPOT_URL:
            return parse_bybit(raw, received_at_ms, codes, "spot")
        if url == BYBIT_LINEAR_URL:
            return parse_bybit(raw, received_at_ms, codes, "perp")
        raise ParseError(f"nieznany adres strumienia {url!r}")
