"""Model wpływu sprzedaży (karta E18, pkt 5).

Dla puli o stałym iloczynie x·y = k (krzywa pump.fun na rezerwach wirtualnych i pula PumpSwap
bez opłat) cena krańcowa to y/x. Sprzedaż q tokenów przy rezerwie tokena R daje rezerwę R + q,
rezerwę SOL k/(R + q) i cenę k/(R + q)², więc względny spadek ceny:

    spadek = 1 − (R / (R + q))²

Opłaty puli zmniejszają wpływ minimalnie (część wpłaty zostaje jako opłata); wzór bez opłat
jest zachowawczy, czyli raczej zawyża spadek.
"""

from __future__ import annotations

from dataclasses import dataclass


def price_drop(reserve_tokens: float, sold_tokens: float) -> float:
    if reserve_tokens <= 0:
        raise ValueError("rezerwa tokena musi być dodatnia")
    if sold_tokens < 0:
        raise ValueError("liczba sprzedanych tokenów nie może być ujemna")
    ratio = reserve_tokens / (reserve_tokens + sold_tokens)
    return 1.0 - ratio * ratio


@dataclass(frozen=True, slots=True)
class PoolSim:
    """Symulacja puli x·y = k krok po kroku (niezależna od wzoru, do testu G18)."""

    tokens: float
    sol: float

    @property
    def price(self) -> float:
        return self.sol / self.tokens

    def sell(self, q: float) -> PoolSim:
        k = self.tokens * self.sol
        new_tokens = self.tokens + q
        return PoolSim(tokens=new_tokens, sol=k / new_tokens)


@dataclass(frozen=True, slots=True)
class SellImpact:
    reserve_tokens: int
    sold_tokens: int
    drop: float
    sol_out: float


def sell_impact(reserve_tokens: int, reserve_sol: int, sold_tokens: int) -> SellImpact:
    """Spadek ceny i SOL wypłacone sprzedającym przy sprzedaży całości `sold_tokens` naraz."""
    drop = price_drop(reserve_tokens, sold_tokens)
    sol_out = reserve_sol - reserve_sol * reserve_tokens / (reserve_tokens + sold_tokens)
    return SellImpact(reserve_tokens, sold_tokens, drop, sol_out)
