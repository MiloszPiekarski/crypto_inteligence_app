"""Dane wejściowe strażnika ryzyka i ich ścisła kontrola (Mózg AI, krok M4, BA1).

`problems` sprawdza każde pole według jego typu z definicji klasy: kwoty to tylko skończony
`Decimal` rozsądnej wielkości (nie float, nie NaN), czas i dni tylko `int`, flagi tylko `bool`,
wybór tylko ze zbioru. Cokolwiek innego = odmowa z nazwą pola, nigdy ciche przejście.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any, Literal

Direction = Literal["long", "short"]
Mode = Literal["shadow", "paper"]
Klass = Literal["A", "B", "Obserwacja"]
ZERO = Decimal(0)
DAY_MS = 86_400_000

_SYMBOL = re.compile(r"([A-Z0-9]{1,20})-(?:USDT|USDC|USD|EUR)(?:-SWAP)?", re.ASCII)
# mnożnik kontraktu z obu stron nazwy: 1000PEPE, 1MBABYDOGE, SHIB1000
_MULTIPLIER = re.compile(r"^(?:10{3,}|1M)(?=[A-Z])|(?<=[A-Z])10{3,}$")
_GROUP = re.compile(r"[a-z0-9_-]{1,32}", re.ASCII)
_HUGE, _TINY = Decimal(10) ** 18, Decimal(10) ** -18


def coin_of(symbol: str) -> str | None:
    """Coin z nazwy instrumentu, wspólny dla spotu, kontraktu i waluty kwotowania:
    `ETH-USDT`, `ETH-USDC` i `ETH-USDT-SWAP` to ETH, `1000PEPE-USDT` to PEPE,
    `SHIB1000-USDT-SWAP` to SHIB."""
    match = _SYMBOL.fullmatch(symbol)
    return _MULTIPLIER.sub("", match[1]) if match else None


@dataclass(frozen=True, slots=True)
class CoinQuality:
    """Jakość coina; `None` = nie wiadomo, czyli odmowa."""

    in_universe: bool  # lista dozwolonych par (zakaz mikro-coinów)
    volume_24h_usd: Decimal | None
    listed_days: int | None
    volume_credible: bool | None  # np. obrót zgodny między giełdami


@dataclass(frozen=True, slots=True)
class OrderCard:
    """To, co mózg prosi o wykonanie (część karty decyzji, którą widzi strażnik)."""

    symbol: str
    direction: Direction
    mode: Mode
    klass: Klass
    entry_low: Decimal
    entry_high: Decimal
    stop: Decimal
    targets: tuple[Decimal, ...]
    risk_fraction: Decimal  # proszone ryzyko (¼ Kelly albo stałe w trybie cienia)
    cost_fraction: Decimal  # koszt wejścia i wyjścia razem jako ułamek ceny
    beta_btc: Decimal
    group: str | None  # grupa skorelowanych coinów; None = nieznana, liczy się do każdej
    valid_until_ms: int
    exchange_stop: bool  # stop składany na giełdzie razem z wejściem
    lot_step: Decimal
    min_notional: Decimal
    quality: CoinQuality

    @property
    def worst_entry(self) -> Decimal:
        return self.entry_high if self.direction == "long" else self.entry_low


@dataclass(frozen=True, slots=True)
class OpenPosition:
    """Otwarta pozycja albo zlecenie, które może się jeszcze wypełnić (rezerwacja)."""

    symbol: str
    direction: Direction
    notional: Decimal  # wartość po bieżącej cenie
    planned_risk: Decimal  # strata przy stopie z kosztami, w walucie konta
    beta_btc: Decimal
    group: str | None


@dataclass(frozen=True, slots=True)
class MarketState:
    """Rynek w chwili decyzji; `None` = nie wiadomo, czyli odmowa."""

    data_age_ms: int | None  # wiek najstarszych danych użytych do karty
    btc_move_15m: Decimal | None  # ułamek, ze znakiem
    stablecoin_price: Decimal | None  # USDC-USDT
    exchange_ok: bool | None


@dataclass(frozen=True, slots=True)
class Halt:
    reason: str
    by: str
    at_ms: int
    flatten: bool  # True: zamknij też otwarte pozycje


@dataclass(frozen=True, slots=True)
class Resume:
    by: str
    at_ms: int
    accepted_drawdown: bool


@dataclass(frozen=True, slots=True)
class GuardState:
    equity: Decimal
    equity_at_ms: int
    peak: Decimal
    day: int  # numer dnia UTC
    day_start: Decimal
    daily_tripped: bool = False
    observation: bool = False  # obsunięcie ≥ drawdown_stop, czeka na właściciela
    anomaly_until_ms: int = 0
    halt: Halt | None = None
    resumed: Resume | None = None  # ostatnie wznowienie: kto i kiedy

    @classmethod
    def start(cls, equity: Decimal, now_ms: int) -> GuardState:
        if not _is_money(equity) or equity <= 0:
            raise ValueError(f"kapitał początkowy musi być dodatni: {equity}")
        return cls(equity, now_ms, equity, now_ms // DAY_MS, equity)

    @property
    def drawdown(self) -> Decimal:
        return max(ZERO, (self.peak - self.equity) / self.peak)

    @property
    def day_loss(self) -> Decimal:
        return max(ZERO, (self.day_start - self.equity) / self.day_start)


def _is_money(value: Any) -> bool:
    if type(value) is not Decimal or not value.is_finite():
        return False
    return value == 0 or _TINY <= abs(value) <= _HUGE


def _all_money(value: Any) -> bool:
    return type(value) is tuple and all(_is_money(v) for v in value)  # pyright: ignore[reportUnknownVariableType]


def _one_of(*allowed: str) -> Callable[[Any], bool]:
    return lambda value: type(value) is str and value in allowed


def _is(kind: type) -> Callable[[Any], bool]:
    return lambda value: type(value) is kind


_CHECKS: dict[str, Callable[[Any], bool]] = {
    "Decimal": _is_money,
    "tuple[Decimal, ...]": _all_money,
    "int": _is(int),
    "bool": _is(bool),
    "str": _is(str),
    "Direction": _one_of("long", "short"),
    "Mode": _one_of("shadow", "paper"),
    "Klass": _one_of("A", "B", "Obserwacja"),
    "CoinQuality": lambda value: type(value) is CoinQuality and not problems(value),
    "Halt": lambda value: type(value) is Halt and not problems(value),
    "Resume": lambda value: type(value) is Resume and not problems(value),
}


def problems(
    obj: OrderCard | OpenPosition | MarketState | GuardState | CoinQuality | Halt | Resume,
) -> list[str]:
    """Nazwy pól ze złym typem albo wartością spoza zbioru (pusta lista = w porządku)."""
    bad: list[str] = []
    for f in fields(obj):
        value: Any = getattr(obj, f.name)
        kind = str(f.type)
        base = kind.removesuffix(" | None")
        ok = (value is None and base != kind) or _CHECKS[base](value)
        if ok and f.name == "symbol":
            ok = coin_of(str(value)) is not None
        elif ok and f.name == "group" and value is not None:
            ok = _GROUP.fullmatch(value) is not None
        if not ok:
            bad.append(f.name)
    return bad
