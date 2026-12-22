"""Model wypełnień silnika minutowego (Mózg AI, krok M2, decyzja M46).

Wszystko w `Decimal`. Odległości od ceny środkowej jako ułamek (0.001 = 0,1%).

Zlecenie market z arkuszem (`book_1m`, spot od M1): głębokość pasma ±0,5% i ±1% (waluta
kwotowania) traktujemy jako rozłożoną równomiernie w odległości od ceny środkowej: pierwsze
pasmo od najlepszej ceny (połowa spreadu) do 0,5%, drugie od 0,5% do 1%. Zlecenie zjada pasma
po kolei; w paśmie o gęstości g zjedzenie kwoty N przesuwa cenę do a + N/g, a średnia
odległość tej części to połowa drogi. Kwota ponad głębokość ±1% zostaje niewypełniona
(częściowe wypełnienie). Cena wypełnienia = środek × (1 ± średnia odległość).

Zlecenie market bez arkusza (historia sprzed M1 i kontrakty): połowa spreadu plus wpływ ceny
według prawa pierwiastka (Tóth i in. 2011): Y × σ_dzienna × √(kwota / dzienny obrót), Y = 1;
wypełnienie pełne. Raport podaje, który model był użyty (`model`).

W oknach krachów (decyzja M13) cała odległość od środka jest mnożona przez 10.

Limit wypełnia się po cenie limitu z prowizją maker tylko wtedy, gdy cena minuty przeszła
przez limit (kupno: low < limit; dotknięcie nie wystarcza, bo nie znamy miejsca w kolejce).
Stop (zlecenie market po przekroczeniu): uruchamia się przy dotknięciu; cena odniesienia to
gorsza z ceny stopu i otwarcia minuty (luka przez stop), potem poślizg jak przy market.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

Side = Literal["buy", "sell"]
ZERO = Decimal(0)
BAND_05 = Decimal("0.005")
BAND_1 = Decimal("0.01")
CRASH_MULTIPLIER = Decimal(10)
SQRT_LAW_Y = Decimal(1)


@dataclass(frozen=True, slots=True)
class BookLevels:
    """Stan arkusza minuty z `book_1m` (głębokości w walucie kwotowania)."""

    mid: Decimal
    spread_bps: Decimal
    bid_depth_05: Decimal
    ask_depth_05: Decimal
    bid_depth_1: Decimal
    ask_depth_1: Decimal


@dataclass(frozen=True, slots=True)
class MarketFill:
    model: Literal["book", "sqrt"]
    qty: Decimal  # waluta bazowa
    price: Decimal  # średnia cena wypełnienia
    filled: Decimal  # waluta kwotowania
    unfilled: Decimal  # waluta kwotowania, której arkusz nie przyjął
    distance: Decimal  # średnia odległość od środka (ułamek), już z mnożnikiem krachu


def _price(mid: Decimal, side: Side, distance: Decimal) -> Decimal:
    return mid * (1 + distance) if side == "buy" else mid * (1 - distance)


def market_fill_from_book(
    side: Side, notional: Decimal, book: BookLevels, *, crash: bool = False
) -> MarketFill:
    """Zlecenie market o wartości `notional` (waluta kwotowania) zjada pasma arkusza."""
    if notional <= 0 or book.mid <= 0:
        raise ValueError(f"wartość i cena środkowa muszą być dodatnie: {notional}, {book.mid}")
    d05, d1 = (
        (book.ask_depth_05, book.ask_depth_1)
        if side == "buy"
        else (book.bid_depth_05, book.bid_depth_1)
    )
    half = book.spread_bps / Decimal(20_000)
    segments: list[tuple[Decimal, Decimal, Decimal]] = []  # (od, do, głębokość)
    if half < BAND_05 and d05 > 0:
        segments.append((half, BAND_05, d05))
    start2 = max(half, BAND_05)
    if start2 < BAND_1 and d1 - d05 > 0:
        segments.append((start2, BAND_1, d1 - d05))
    left = notional
    weighted = ZERO
    for low, high, depth in segments:
        if left <= 0:
            break
        take = min(left, depth)
        reached = low + (high - low) * take / depth
        weighted += take * (low + reached) / 2
        left -= take
    filled = notional - left
    if filled == 0:
        return MarketFill("book", ZERO, ZERO, ZERO, notional, ZERO)
    distance = weighted / filled * (CRASH_MULTIPLIER if crash else 1)
    price = _price(book.mid, side, distance)
    return MarketFill("book", filled / price, price, filled, left, distance)


def market_fill_sqrt(  # noqa: PLR0913
    side: Side,
    notional: Decimal,
    mid: Decimal,
    *,
    half_spread: Decimal,
    sigma_daily: Decimal,
    daily_volume: Decimal,
    crash: bool = False,
) -> MarketFill:
    """Model bez arkusza: połowa spreadu + Y·σ·√(kwota / obrót dzienny); wypełnienie pełne."""
    if notional <= 0 or mid <= 0 or daily_volume <= 0:
        raise ValueError("wartość, cena i obrót muszą być dodatnie")
    if half_spread < 0 or sigma_daily < 0:
        raise ValueError("spread i zmienność nie mogą być ujemne")
    impact = SQRT_LAW_Y * sigma_daily * (notional / daily_volume).sqrt()
    distance = (half_spread + impact) * (CRASH_MULTIPLIER if crash else 1)
    price = _price(mid, side, distance)
    return MarketFill("sqrt", notional / price, price, notional, ZERO, distance)


def limit_fills(side: Side, limit: Decimal, low: Decimal, high: Decimal) -> bool:
    """Czy limit wypełnił się w minucie: cena musi przejść przez limit, nie tylko dotknąć."""
    return low < limit if side == "buy" else high > limit


def stop_reference(
    side: Side, stop: Decimal, open_: Decimal, low: Decimal, high: Decimal
) -> Decimal | None:
    """Cena odniesienia stopu w minucie albo `None`, gdy nie uruchomiony.

    `side` to strona zlecenia stopu: sprzedaż zamyka long (uruchamia low ≤ stop), kupno zamyka
    short (high ≥ stop). Luka: otwarcie już za stopem daje gorszą cenę otwarcia."""
    if side == "sell":
        return min(open_, stop) if low <= stop else None
    return max(open_, stop) if high >= stop else None
