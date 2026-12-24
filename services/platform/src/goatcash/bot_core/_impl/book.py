"""Księga pozycji i kosztów w `Decimal` (Mózg AI, krok M2, decyzja M47).

Jedna księga dla backtestu minutowego i (w M7) bota: te same zasady rozliczeń w laboratorium
i na giełdzie. Moduł zależy tylko od biblioteki standardowej, bo executor (osobna mikro-VM)
może importować wyłącznie `bot_core.api` i `common.api` (kontrakt import-linter).

Zasady:
- Ilość w walucie bazowej (kontrakty liniowe USDT przelicza wywołujący), cena i kwoty
  w walucie kwotowania. Bez zaokrągleń w środku; `quantize_quote` tylko do raportów.
- Średni koszt przez koszt bazowy (`cost` = suma ilość × cena otwartej części): zmniejszenie
  zdejmuje proporcjonalną część kosztu i realizuje `znak × (ilość × cena − zdjęty koszt)`;
  pełne zamknięcie zdejmuje cały koszt, więc wynik transakcji jest dokładnie równy
  przepływom gotówki (bez błędu zaokrąglenia średniej). Częściowe zamknięcie dzieli koszt
  (precyzja `Decimal` 28 cyfr znaczących): błąd < 1e-20 waluty kwotowania, wynik do 0,01
  bez zmian; przejście przez zero zamyka całą
  pozycję i otwiera resztę po cenie wypełnienia.
- Prowizja: dodatnia = koszt, ujemna = rabat; odejmowana od gotówki.
- Funding na kontraktach wieczystych: płatność = −pozycja × cena znaku × stawka (long płaci
  przy dodatniej stawce, short dostaje).
- Spot nie może mieć pozycji ujemnej (short tylko na kontraktach).
- Transakcja (od wejścia z zera do powrotu do zera) dostaje rekord `RoundTrip` z wynikiem
  brutto, prowizjami i fundingiem; przy odwróceniu pozycji prowizję wypełnienia dzielimy
  proporcjonalnie do ilości między zamykaną i otwieraną transakcję.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Literal

Side = Literal["buy", "sell"]
Market = Literal["spot", "perp"]
Liquidity = Literal["maker", "taker"]
ZERO = Decimal(0)
CENT = Decimal("0.01")
DUST = Decimal("1e-12")


class BookError(ValueError):
    """Niedozwolona operacja na księdze (np. short na spocie, zła ilość)."""


def quantize_quote(value: Decimal) -> Decimal:
    """Kwota do 0,01 waluty kwotowania (zaokrąglenie bankierskie), tylko do raportów.

    Najpierw do 1e-12: szum z podziału kosztu przy częściowym zamknięciu (< 1e-20) nie może
    przerzucić kwoty leżącej równo na pół grosza (−503,7350 → −503,73 zamiast −503,74)."""
    with localcontext(prec=60):
        return value.quantize(DUST).quantize(CENT, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True, slots=True)
class Instrument:
    exchange: str
    symbol: str
    market: Market


@dataclass(frozen=True, slots=True)
class Fill:
    """Wypełnienie zlecenia (całe albo częściowe)."""

    instrument: Instrument
    ts_ms: int
    side: Side
    qty: Decimal  # > 0, waluta bazowa
    price: Decimal  # > 0
    fee: Decimal  # waluta kwotowania; dodatnia = koszt
    liquidity: Liquidity


@dataclass(frozen=True, slots=True)
class RoundTrip:
    """Zamknięta transakcja: od wejścia z zera do powrotu do zera."""

    instrument: Instrument
    direction: Literal["long", "short"]
    opened_ms: int
    closed_ms: int
    max_qty: Decimal  # największa pozycja w trakcie (waluta bazowa)
    entry_price: Decimal  # średnia ważona wszystkich wejść
    exit_price: Decimal  # średnia ważona wszystkich wyjść
    gross_pnl: Decimal
    fees: Decimal
    funding: Decimal  # dodatni = otrzymany

    @property
    def net_pnl(self) -> Decimal:
        return self.gross_pnl - self.fees + self.funding


@dataclass(slots=True)
class _Open:
    direction: Literal["long", "short"]
    opened_ms: int
    max_qty: Decimal = ZERO
    in_qty: Decimal = ZERO
    in_notional: Decimal = ZERO
    out_qty: Decimal = ZERO
    out_notional: Decimal = ZERO
    gross: Decimal = ZERO
    fees: Decimal = ZERO
    funding: Decimal = ZERO


@dataclass(slots=True)
class Position:
    qty: Decimal = ZERO  # ze znakiem: dodatnia = long
    cost: Decimal = ZERO  # koszt bazowy otwartej części (dodatni)
    realized: Decimal = ZERO  # wynik brutto zamkniętych części
    fees: Decimal = ZERO
    funding: Decimal = ZERO
    trip: _Open | None = None

    @property
    def avg_price(self) -> Decimal:
        return self.cost / abs(self.qty) if self.qty != 0 else ZERO

    def unrealized(self, mark: Decimal) -> Decimal:
        return self.qty * mark - (self.cost if self.qty > 0 else -self.cost)


@dataclass(slots=True)
class PositionBook:
    """Pozycje i gotówka jednego portfela (konto z rozliczeniem w walucie kwotowania)."""

    cash: Decimal = ZERO
    positions: dict[Instrument, Position] = field(default_factory=dict[Instrument, Position])
    trips: list[RoundTrip] = field(default_factory=list[RoundTrip])

    def position(self, instrument: Instrument) -> Position:
        return self.positions.setdefault(instrument, Position())

    def apply_fill(self, fill: Fill) -> Decimal:
        """Nałóż wypełnienie; zwraca wynik brutto zrealizowany tym wypełnieniem."""
        if fill.qty <= 0 or fill.price <= 0:
            raise BookError(f"ilość i cena muszą być dodatnie: {fill.qty} @ {fill.price}")
        pos = self.position(fill.instrument)
        signed = fill.qty if fill.side == "buy" else -fill.qty
        new_qty = pos.qty + signed
        if fill.instrument.market == "spot" and new_qty < 0:
            raise BookError(f"spot {fill.instrument.symbol}: pozycja ujemna {new_qty}")
        self.cash -= fill.fee
        pos.fees += fill.fee
        if pos.qty == 0 or (pos.qty > 0) == (signed > 0):
            self._grow(pos, fill, fill.qty, fill.fee)
            pos.qty = new_qty
            return ZERO
        held = abs(pos.qty)
        closing = min(fill.qty, held)
        sign = 1 if pos.qty > 0 else -1
        removed = pos.cost if closing == held else pos.cost * closing / held
        realized = (closing * fill.price - removed) * sign
        pos.cost -= removed
        pos.realized += realized
        self.cash += realized
        closing_fee = fill.fee if closing == fill.qty else fill.fee * closing / fill.qty
        trip = pos.trip
        assert trip is not None  # noqa: S101 (pozycja ≠ 0 zawsze ma otwartą transakcję)
        trip.out_qty += closing
        trip.out_notional += closing * fill.price
        trip.gross += realized
        trip.fees += closing_fee
        pos.qty = new_qty
        if new_qty == 0 or (new_qty > 0) != (sign > 0):
            self._close(pos, fill)
            if new_qty != 0:  # odwrócenie: reszta otwiera nową transakcję po cenie wypełnienia
                self._grow(pos, fill, abs(new_qty), fill.fee - closing_fee, from_zero=True)
        return realized

    @staticmethod
    def _grow(
        pos: Position, fill: Fill, qty: Decimal, fee: Decimal, *, from_zero: bool = False
    ) -> None:
        held = ZERO if from_zero else abs(pos.qty)
        pos.cost += qty * fill.price
        if pos.trip is None:
            direction: Literal["long", "short"] = "long" if fill.side == "buy" else "short"
            pos.trip = _Open(direction=direction, opened_ms=fill.ts_ms)
        trip = pos.trip
        trip.in_qty += qty
        trip.in_notional += qty * fill.price
        trip.fees += fee
        trip.max_qty = max(trip.max_qty, held + qty)

    def _close(self, pos: Position, fill: Fill) -> None:
        trip = pos.trip
        assert trip is not None  # noqa: S101
        self.trips.append(
            RoundTrip(
                instrument=fill.instrument,
                direction=trip.direction,
                opened_ms=trip.opened_ms,
                closed_ms=fill.ts_ms,
                max_qty=trip.max_qty,
                entry_price=trip.in_notional / trip.in_qty,
                exit_price=trip.out_notional / trip.out_qty,
                gross_pnl=trip.gross,
                fees=trip.fees,
                funding=trip.funding,
            )
        )
        pos.trip = None
        pos.cost = ZERO

    def apply_funding(self, instrument: Instrument, rate: Decimal, mark: Decimal) -> Decimal:
        """Rozlicz funding pozycji kontraktu; zwraca płatność (dodatnia = otrzymana)."""
        if instrument.market != "perp":
            raise BookError(f"funding tylko na kontraktach: {instrument}")
        pos = self.position(instrument)
        payment = -pos.qty * mark * rate
        if payment == 0:
            return ZERO
        self.cash += payment
        pos.funding += payment
        if pos.trip is not None:
            pos.trip.funding += payment
        return payment

    def equity(self, marks: dict[Instrument, Decimal]) -> Decimal:
        """Gotówka + wynik niezrealizowany po cenach `marks` (każda otwarta pozycja musi mieć
        cenę: brak ceny to błąd, nie zero)."""
        total = self.cash
        for instrument, pos in self.positions.items():
            if pos.qty == 0:
                continue
            if instrument not in marks:
                raise BookError(f"brak ceny dla otwartej pozycji {instrument}")
            total += pos.unrealized(marks[instrument])
        return total
