"""Strażnik granic uczenia (E11a-6): moduł `learning` tylko czyta konfigurację ryzyka.

Trzy warstwy (karta E11a, pkt 6; wymaganie F-24):

1. **kod:** każda propozycja zmiany z pętli uczenia (strojenie, rejestracja wersji polityki)
   przechodzi przez `BoundaryGuard.check`. Zasada **listy dozwolonych**: przechodzą tylko klucze
   z jawnej listy parametrów strategii (`allowed`); niezależnie od niej każdy klucz, którego
   segment (po normalizacji: małe litery, podział na znaki inne niż litery i cyfry, także
   w kluczach zagnieżdżonych) jest kluczem ryzyka albo zaczyna się od „risk”, jest odmową;
   klucz, który nie jest napisem, też. Odmowa = `BoundaryViolationError` i wpis w audycie.
   `RiskLimits` to widok tylko do odczytu; w Pythonie nie da się w pełni zablokować
   `object.__setattr__`, więc prawdziwą granicą jest baza (warstwa 3);
2. **importy:** kontrakt import-linter „learning: bez zapisu ryzyka i zleceń” (lista
   dozwolonych pakietów: `backtest`, `features`, `marketdata`, `common`) i test zakazu importu
   dynamicznego (`importlib`, `__import__`) w module;
3. **baza:** rola `goatcash_learning` (migracja 0026) pisze wyłącznie do `trade_outcomes`.
   Wymaganie wdrożenia: proces uczenia łączy się kontem z tą rolą, nie wspólnym kontem
   aplikacji (`goatcash_app` ma zapis do `bot.bot_configs` i `bot.kill_switches`).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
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
        "leverage",
        "daily_loss_limit",
        "loss_limit",
        "kill_switch",
        "kelly_fraction",
        "kelly",
        "risk",
        "limits",
    }
)
_SPLIT = re.compile(r"[^a-z0-9]+")


class BoundaryViolationError(PermissionError):
    """Próba zmiany limitu ryzyka (albo klucza spoza listy dozwolonych) z modułu learning."""


@dataclass(frozen=True, slots=True)
class RiskLimits:
    """Widok limitów ryzyka tylko do odczytu (granica w Pythonie nie jest pełna: warstwa 3)."""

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


def _flatten(
    proposal: Mapping[str, object] | Mapping[object, object], prefix: str = ""
) -> Iterator[object]:
    """Klucze (także zagnieżdżone, z kropką); klucz, który nie jest napisem, zwracany bez zmian."""
    for k, v in proposal.items():
        if not isinstance(k, str):
            yield k
            continue
        path = f"{prefix}{k}"
        yield path
        if isinstance(v, Mapping):
            yield from _flatten(v, f"{path}.")  # pyright: ignore[reportUnknownArgumentType]


def _is_risk(key: str, protected: frozenset[str]) -> bool:
    norm = key.casefold()
    parts = [p for p in _SPLIT.split(norm) if p]
    joined = {"_".join(parts[i:j]) for i in range(len(parts)) for j in range(i + 1, len(parts) + 1)}
    return bool(joined & protected) or any(p.startswith("risk") for p in parts)


@dataclass(slots=True)
class BoundaryGuard:
    audit: Callable[[AuditEntry], None]
    actor: str = "learning"
    protected: frozenset[str] = field(default=RISK_KEYS)

    def check(
        self,
        proposal: Mapping[str, object] | Mapping[object, object],
        *,
        action: str,
        allowed: frozenset[str] | None = None,
    ) -> None:
        """Odmowa i wpis w audycie, gdy propozycja dotyka limitu ryzyka, ma klucz spoza
        `allowed` albo klucz, który nie jest napisem; inaczej wpis zgody."""
        keys = list(_flatten(proposal))
        bad = sorted(
            str(k)
            for k in keys
            if not isinstance(k, str)
            or _is_risk(k, self.protected)
            or (allowed is not None and k.split(".")[0] not in allowed)
        )
        shown = tuple(bad) if bad else tuple(sorted(str(k) for k in keys))
        self.audit(AuditEntry(self.actor, action, shown, not bad))
        if bad:
            raise BoundaryViolationError(
                f"learning zmienia tylko dozwolone parametry strategii: {', '.join(bad)}"
            )
