"""Zdarzenia strumienia po normalizacji (krok M1, karta E20, ADR-0012 decyzja M4).

Każde zdarzenie ma dwa znaczniki czasu (specyfikacja `mozg-ai.md`, moduł 1):
`exchange_ts_ms` (czas z giełdy) i `received_at_ms` (czas odbioru wiadomości przez nasz
proces). `exchange_ts_ms` jest `None` tylko tam, gdzie giełda go nie podaje (świece OKX);
wtedy kontrola opóźnienia nie ocenia tego zdarzenia, a raport kroku mówi to wprost.

Ceny i ilości jako `Decimal` z tekstu wiadomości (jak `marketdata`, bez float). Czas w ms UTC.
Symbol w postaci znormalizowanej `BAZA-KWOTOWANIE` (np. "BTC-USDT"); `market` mówi, czy
zdarzenie dotyczy rynku spot, czy kontraktu wieczystego (`perp`).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

MINUTE_MS = 60_000
Market = Literal["spot", "perp"]
Side = Literal["buy", "sell"]
BookKind = Literal["snapshot", "delta"]


class ParseError(ValueError):
    """Wiadomość giełdy nie pasuje do opisanego formatu (błąd giełdy albo nasz)."""


class ExchangeError(RuntimeError):
    """Giełda odpowiedziała błędem na subskrypcję (np. nieznany instrument)."""


@dataclass(frozen=True, slots=True)
class Kline:
    """Świeca 1 min (także niezamknięta: `closed` = False)."""

    exchange: str
    symbol: str
    market: Market
    ts_ms: int  # początek świecy
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal  # w walucie bazowej
    closed: bool
    exchange_ts_ms: int | None
    received_at_ms: int


@dataclass(frozen=True, slots=True)
class Trade:
    """Pojedyncza transakcja; `taker_side` = strona zlecenia agresywnego."""

    exchange: str
    symbol: str
    market: Market
    trade_id: str
    price: Decimal
    size: Decimal  # w walucie bazowej
    taker_side: Side
    exchange_ts_ms: int
    received_at_ms: int


@dataclass(frozen=True, slots=True)
class BookMessage:
    """Migawka albo zmiana arkusza zleceń (poziomy jako (cena, ilość); ilość 0 = usunięcie).

    `seq` i `prev_seq`: numery do sprawdzania ciągłości (OKX `seqId` i `prevSeqId`; Bybit `u`
    i brak `prev_seq`). OKX oznaczył `checksum` jako przestarzały (zawsze 0), więc spójność
    arkusza sprawdzamy ciągłością numerów, a nie sumą kontrolną (decyzja M25).
    """

    exchange: str
    symbol: str
    market: Market
    kind: BookKind
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]
    seq: int
    prev_seq: int | None
    exchange_ts_ms: int
    received_at_ms: int


@dataclass(frozen=True, slots=True)
class Liquidation:
    """Likwidacja pozycji na kontrakcie wieczystym; `liquidated` = strona zlikwidowanej pozycji.

    `size` w jednostce giełdy (`size_unit`): OKX podaje liczbę kontraktów, Bybit ilość w walucie
    bazowej. Przeliczenie kontraktów na walutę bazową (wartość kontraktu z opisu instrumentu)
    należy do zapisu w bazie (PR a2), nie do parsera.
    """

    exchange: str
    symbol: str
    liquidated: Literal["long", "short"]
    price: Decimal
    size: Decimal
    size_unit: Literal["contracts", "base"]
    exchange_ts_ms: int
    received_at_ms: int


@dataclass(frozen=True, slots=True)
class Ticker:
    """Ostatnia cena (używana dla stablecoinów: wejście wyłącznika depeg, krok M4)."""

    exchange: str
    symbol: str
    market: Market
    last: Decimal
    exchange_ts_ms: int
    received_at_ms: int


@dataclass(frozen=True, slots=True)
class Derivative:
    """Stan kontraktu wieczystego: funding, OI, cena mark i indeks (krok M1, G20a).

    `None` = pole nie przyszło w tej wiadomości (OKX: osobne kanały `funding-rate`
    i `open-interest`; Bybit `tickers`: delta zawiera tylko zmienione pola). OI w walucie
    bazowej (OKX `oiCcy`, Bybit `openInterest` dla kontraktów liniowych).
    """

    exchange: str
    symbol: str
    funding_rate: Decimal | None
    next_funding_ms: int | None
    open_interest: Decimal | None
    mark_price: Decimal | None
    index_price: Decimal | None
    exchange_ts_ms: int
    received_at_ms: int
    market: Market = "perp"


Event = Kline | Trade | BookMessage | Liquidation | Ticker | Derivative
