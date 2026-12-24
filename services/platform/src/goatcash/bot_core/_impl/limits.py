"""Limity strażnika ryzyka (Mózg AI, krok M4, ADR-0014 BA1 i BA-8).

Wartości startowe z tabeli „Strażnik ryzyka” specyfikacji (`docs/dokumentacja/mozg-ai.md`);
te, których tabela nie podaje, i twarde granice zapisuje ADR-0014 (BA-8). Trzy warstwy:
- `Limits` sprawdza przy tworzeniu typ i twarde granice `CEILINGS`: poza nie nie wyjdzie żadna
  konfiguracja, także z bazy (zmiana granicy = zmiana kodu w PR);
- `LimitBook.request` stosuje zaostrzenie od razu, a poluzowanie dopiero po 24 h;
- strażnik przyjmuje `LimitBook`, nie gołe `Limits`, więc sam sprawdza, co już obowiązuje.

Kontrakt wywołującego: jedna księga zapisana trwale i czas serwera. Czas cofnięty wobec
ostatniego zgłoszenia nie skraca 24 h.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from types import MappingProxyType

MINUTE_MS = 60_000
HOUR_MS = 60 * MINUTE_MS
LOOSEN_DELAY_MS = 24 * HOUR_MS


class LimitError(ValueError):
    """Limit spoza dozwolonego zakresu, złego typu albo nieznane pole."""


@dataclass(frozen=True, slots=True)
class Limits:
    """Ułamki kapitału, o ile nazwa nie mówi inaczej."""

    risk_per_trade: Decimal = Decimal("0.005")
    open_risk: Decimal = Decimal("0.025")  # suma planowanych strat (5 pozycji po 0,5%)
    daily_loss: Decimal = Decimal("0.02")
    drawdown_reduce: Decimal = Decimal("0.10")  # od tego obsunięcia połowa ryzyka
    drawdown_stop: Decimal = Decimal("0.15")  # od tego Obserwacja do decyzji właściciela
    coin_exposure: Decimal = Decimal("0.20")
    group_exposure: Decimal = Decimal("0.40")  # coiny skorelowane (jedna grupa)
    market_exposure: Decimal = Decimal("1.00")  # beta do BTC, osobno long i short
    leverage: Decimal = Decimal(2)  # suma wszystkich pozycji, long i short razem
    max_positions: int = 5
    btc_move_15m: Decimal = Decimal("0.05")
    depeg: Decimal = Decimal("0.01")
    max_data_age_ms: int = 30_000
    max_equity_age_ms: int = 5 * MINUTE_MS
    min_volume_usd: Decimal = Decimal(20_000_000)
    min_listed_days: int = 180
    anomaly_cooldown_ms: int = HOUR_MS

    def __post_init__(self) -> None:
        for name, (low, high) in CEILINGS.items():
            value = getattr(self, name)
            if type(value) is not (int if name in WHOLE else Decimal):
                raise LimitError(f"{name}: zły typ {type(value).__name__}")
            if not Decimal(value).is_finite() or not low <= value <= high:
                raise LimitError(f"{name} = {value} poza zakresem {low}–{high}")


# Twarde granice (włącznie). Górna granica limitów „mniej = bezpieczniej” to najluźniejsza
# wartość, jaką właściciel może kiedykolwiek ustawić; dla HIGHER_IS_SAFER luźna jest dolna.
CEILINGS: Mapping[str, tuple[Decimal, Decimal]] = MappingProxyType(
    {
        "risk_per_trade": (Decimal(0), Decimal("0.02")),  # karta E14: maks. 2%
        "open_risk": (Decimal(0), Decimal("0.05")),
        "daily_loss": (Decimal(0), Decimal("0.05")),
        "drawdown_reduce": (Decimal(0), Decimal("0.10")),
        "drawdown_stop": (Decimal(0), Decimal("0.15")),
        "coin_exposure": (Decimal(0), Decimal("0.50")),
        "group_exposure": (Decimal(0), Decimal(1)),
        "market_exposure": (Decimal(0), Decimal(2)),
        "leverage": (Decimal(0), Decimal(2)),
        "max_positions": (Decimal(0), Decimal(10)),
        "btc_move_15m": (Decimal(0), Decimal("0.05")),
        "depeg": (Decimal(0), Decimal("0.02")),
        "max_data_age_ms": (Decimal(0), Decimal(30_000)),
        "max_equity_age_ms": (Decimal(0), Decimal(15 * MINUTE_MS)),
        "min_volume_usd": (Decimal(20_000_000), Decimal(10**15)),
        "min_listed_days": (Decimal(90), Decimal(100_000)),
        "anomaly_cooldown_ms": (Decimal(15 * MINUTE_MS), Decimal(7 * 24 * HOUR_MS)),
    }
)
HIGHER_IS_SAFER = frozenset({"min_volume_usd", "min_listed_days", "anomaly_cooldown_ms"})
WHOLE = frozenset(f.name for f in fields(Limits) if f.type == "int")
# „Zmniejsz ryzyko” jednym ruchem: te limity spadają o połowę.
RISK_FIELDS = (
    "risk_per_trade",
    "open_risk",
    "coin_exposure",
    "group_exposure",
    "market_exposure",
)


@dataclass(frozen=True, slots=True)
class Pending:
    name: str
    value: Decimal
    effective_ms: int


@dataclass(frozen=True, slots=True)
class LimitBook:
    """Obowiązujące limity i poluzowania, które czekają 24 h. Obiekt niezmienny."""

    active: Limits = field(default_factory=Limits)
    pending: tuple[Pending, ...] = ()
    seen_ms: int = 0  # najpóźniejszy czas, jaki księga widziała

    def request(self, name: str, value: Decimal | int, now_ms: int) -> LimitBook:
        """Zmień jeden limit: bezpieczniej = od razu, luźniej = po 24 h."""
        if name not in CEILINGS:
            raise LimitError(f"nieznany limit {name}")
        if type(value) not in {int, Decimal}:
            raise LimitError(f"{name}: zły typ {type(value).__name__}")
        now = max(now_ms, self.seen_ms)
        book, wanted = self.at(now), Decimal(value)
        changed = _with(book.active, {name: wanted})  # twarde granice już przy zgłoszeniu
        current = Decimal(getattr(book.active, name))
        looser = wanted < current if name in HIGHER_IS_SAFER else wanted > current
        rest = tuple(p for p in book.pending if p.name != name)
        if not looser:  # zaostrzenie kasuje też oczekujące poluzowanie tego pola
            return LimitBook(changed, rest, now)
        waiting = next((p for p in book.pending if p.name == name), None)
        if waiting is None or waiting.value != wanted:
            waiting = Pending(name, wanted, now + LOOSEN_DELAY_MS)
        return LimitBook(book.active, (*rest, waiting), now)

    def reduce_risk(self, now_ms: int) -> LimitBook:
        """„Zmniejsz ryzyko” jednym ruchem, od razu; powrót to zwykłe poluzowanie po 24 h."""
        book = self
        for name in RISK_FIELDS:
            book = book.request(name, getattr(book.at(now_ms).active, name) / 2, now_ms)
        return book

    def at(self, now_ms: int) -> LimitBook:
        """Stan na chwilę `now_ms`: poluzowania starsze niż 24 h wchodzą w życie."""
        due = {p.name: p.value for p in self.pending if p.effective_ms <= now_ms}
        rest = tuple(p for p in self.pending if p.name not in due)
        return LimitBook(_with(self.active, due), rest, max(now_ms, self.seen_ms))


def _with(limits: Limits, values: Mapping[str, Decimal]) -> Limits:
    typed: dict[str, Decimal | int] = {}
    for name, value in values.items():
        if name in WHOLE:
            if not value.is_finite() or value != value.to_integral_value():
                raise LimitError(f"{name} musi być liczbą całkowitą, jest {value}")
            typed[name] = int(value)
        else:
            typed[name] = value
    return replace(limits, **typed)  # type: ignore[arg-type]
