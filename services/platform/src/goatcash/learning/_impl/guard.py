"""Strażnik granic uczenia (E11a-6): moduł `learning` tylko czyta konfigurację ryzyka.

Trzy warstwy (karta E11a, pkt 6; wymaganie F-24):

1. **kod:** limity ryzyka trafiają do `learning` wyłącznie jako niezmienny widok
   (`RiskLimits`, zamrożona klasa danych, `MappingProxyType`); moduł nie ma funkcji zapisu;
2. **importy:** kontrakt import-linter „learning: bez zapisu ryzyka” zabrania importu modułów,
   które zapisują limity albo składają zlecenia (`bot_core`, wykonawca, konta, API);
3. **baza:** osobne konto bazy bez prawa zapisu do tabel limitów (PR z tabelą
   `trade_outcomes`).

Każda propozycja zmiany z pętli uczenia przechodzi przez `BoundaryGuard.check`: klucz limitu
ryzyka w propozycji = odmowa (`BoundaryViolationError`) i wpis w dzienniku audytu.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

# Klucze konfiguracji ryzyka (limity użytkownika i bota): nigdy w propozycjach uczenia.
RISK_KEYS = frozenset(
    {
        "max_exposure",
        "max_drawdown_stop",
        "max_position",
        "max_positions",
        "max_leverage",
        "daily_loss_limit",
        "kill_switch",
        "kelly_fraction",
        "risk",
    }
)


class BoundaryViolationError(PermissionError):
    """Próba zmiany limitu ryzyka z modułu learning."""


@dataclass(frozen=True, slots=True)
class RiskLimits:
    """Niezmienny widok limitów ryzyka (tylko odczyt)."""

    values: Mapping[str, float]

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))

    def get(self, key: str) -> float | None:
        return self.values.get(key)


@dataclass(frozen=True, slots=True)
class AuditEntry:
    actor: str
    action: str
    keys: tuple[str, ...]
    allowed: bool


@dataclass(slots=True)
class BoundaryGuard:
    audit: Callable[[AuditEntry], None]
    actor: str = "learning"
    protected: frozenset[str] = field(default=RISK_KEYS)

    def check(self, proposal: Mapping[str, object], *, action: str) -> None:
        """Odmowa i wpis w audycie, gdy propozycja dotyka limitu ryzyka; inaczej wpis zgody."""
        bad = tuple(sorted(k for k in proposal if k.split(".")[-1] in self.protected))
        self.audit(AuditEntry(self.actor, action, bad or tuple(sorted(proposal)), not bad))
        if bad:
            raise BoundaryViolationError(f"learning nie zmienia limitów ryzyka: {', '.join(bad)}")
