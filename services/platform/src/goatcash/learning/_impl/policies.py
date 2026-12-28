"""Rejestr polityk z automatycznym powrotem (E11a-5 w części rozmowy 06; F-24) i bramka filtra
decyzji (G11a: „filtr decyzji z przewagą lub wyłączony”).

Polityka = wersja parametrów strategii i stan bandyty (modele i meta-model dołączają kroki M3
i M6 Mózgu AI: mistrz i pretendent, 14 dni cienia, to ich praca). Tu: monitor aktywnej
polityki i automatyczny powrót.

**Pogorszenie (F-24):** Sharpe po kosztach aktywnej polityki w oknie kroczącym 14 dni (co
najmniej 30 transakcji) spada o ≥ 30% względem wyniku poprzedniej wersji w jej ostatnim oknie
14 dni: s_akt ≤ s_pop − 0,3·|s_pop| (dla s_pop > 0 to s_akt ≤ 0,7·s_pop; dla s_pop ≤ 0 reguła
działa tak samo na wartości bezwzględnej, przy s_pop = 0 wymaga s_akt < 0). Wtedy w tym samym
cyklu monitora: powrót do poprzedniej aktywnej wersji i alert (100% przypadków). Sharpe
transakcji = średni zwrot netto / odchylenie (bez annualizacji: porównanie dwóch wersji tej
samej strategii); przy zerowym odchyleniu ±∞ według znaku średniej (stała strata to −∞).
„Poprzednia” = poprzednia na stosie wersji aktywnych (historia promocji, nie kolejność
rejestracji): wersja wycofana przez powrót nie wraca jako poprzednia. Parametry każdej
rejestrowanej wersji przechodzą przez `BoundaryGuard` (bez kluczy ryzyka).

**Filtr decyzji:** filtr (np. meta-model M3) włączamy tylko wtedy, gdy na walk-forward wynik
z filtrem ma wyższy Sharpe po kosztach przy nie większym obsunięciu i test istotności daje
p < 0,05 (bootstrap blokowy różnicy średnich zwrotów okresowych); inaczej filtr zostaje
wyłączony z raportem liczb (uczciwie, także gdy przewagi nie ma).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from goatcash.learning._impl.guard import BoundaryGuard

DAY_MS = 24 * 3_600_000
WINDOW_MS = 14 * DAY_MS
MIN_TRADES = 30
DEGRADATION = 0.30


@dataclass(frozen=True, slots=True)
class PolicyVersion:
    version: int
    params: Mapping[str, float]
    bandit_state: Mapping[str, object]
    created_ms: int
    note: str = ""


@dataclass(frozen=True, slots=True)
class TradeResult:
    exit_ms: int
    net_return: float
    version: int


@dataclass(frozen=True, slots=True)
class Alert:
    at_ms: int
    from_version: int
    to_version: int
    active_sharpe: float
    previous_sharpe: float


def trade_sharpe(returns: Sequence[float]) -> float | None:
    if len(returns) < 2:  # noqa: PLR2004
        return None
    m = math.fsum(returns) / len(returns)
    sd = math.sqrt(math.fsum((r - m) ** 2 for r in returns) / (len(returns) - 1))
    return None if sd == 0 else m / sd


def monitor_sharpe(returns: Sequence[float]) -> float:
    """Sharpe transakcji do monitora: przy zerowym odchyleniu ±∞ według znaku średniej."""
    m = math.fsum(returns) / len(returns)
    s = trade_sharpe(returns)
    if s is not None:
        return s
    return 0.0 if m == 0 else math.copysign(math.inf, m)


def degraded(active: float, previous: float) -> bool:
    """Spadek o ≥ 30%: s_akt ≤ s_pop − 0,3·|s_pop| (s_pop = 0: s_akt < 0)."""
    if previous == 0:
        return active < 0
    if math.isinf(previous):
        return previous > 0 and active < previous
    return active <= previous - DEGRADATION * abs(previous)


@dataclass(slots=True)
class PolicyRegistry:
    alert: Callable[[Alert], None]
    guard: BoundaryGuard
    allowed: frozenset[str] | None = None  # parametry strategii dozwolone w wersjach
    versions: list[PolicyVersion] = field(default_factory=list[PolicyVersion])
    stack: list[int] = field(default_factory=list[int])  # wersje aktywne; ostatnia = aktywna
    rejected: set[int] = field(default_factory=set[int])
    results: list[TradeResult] = field(default_factory=list[TradeResult])
    # (chwila, wersja, powód)
    history: list[tuple[int, int, str]] = field(default_factory=list[tuple[int, int, str]])

    @property
    def active(self) -> int | None:
        return self.stack[-1] if self.stack else None

    def register(self, version: PolicyVersion, *, at_ms: int) -> None:
        if any(v.version == version.version for v in self.versions):
            raise ValueError(f"wersja {version.version} już istnieje")
        self.guard.check(version.params, action="register", allowed=self.allowed)
        self.versions.append(version)
        self.history.append((at_ms, version.version, "promocja"))
        self.stack.append(version.version)

    def record(self, result: TradeResult) -> None:
        self.results.append(result)

    def _window(self, version: int, until_ms: int) -> list[float]:
        mine = [r for r in self.results if r.version == version and r.exit_ms <= until_ms]
        if not mine:
            return []
        end = max(r.exit_ms for r in mine)
        return [r.net_return for r in mine if r.exit_ms > end - WINDOW_MS]

    def previous(self) -> int | None:
        return self.stack[-2] if len(self.stack) > 1 else None

    def monitor(self, now_ms: int) -> bool:
        """Jeden cykl monitora: True, gdy nastąpił powrót do poprzedniej wersji."""
        prev = self.previous()
        if self.active is None or prev is None:
            return False
        active = [
            r.net_return
            for r in self.results
            if r.version == self.active and now_ms - WINDOW_MS < r.exit_ms <= now_ms
        ]
        before = self._window(prev, now_ms)
        if len(active) < MIN_TRADES or len(before) < MIN_TRADES:
            return False
        s_act, s_prev = monitor_sharpe(active), monitor_sharpe(before)
        if not degraded(s_act, s_prev):
            return False
        bad = self.stack.pop()
        self.rejected.add(bad)
        self.history.append((now_ms, prev, f"automatyczny powrót z wersji {bad}"))
        self.alert(Alert(now_ms, bad, prev, s_act, s_prev))
        return True


@dataclass(frozen=True, slots=True)
class FilterDecision:
    enabled: bool
    sharpe_with: float | None
    sharpe_without: float | None
    max_dd_with: float
    max_dd_without: float
    p_value: float
    reason: str


def _max_dd(returns: Sequence[float]) -> float:
    eq, peak, worst = 1.0, 1.0, 0.0
    for r in returns:
        eq *= 1 + r
        peak = max(peak, eq)
        worst = min(worst, eq / peak - 1)
    return worst


def evaluate_filter(  # noqa: PLR0913 (parametry testu jawnie)
    with_filter: Sequence[float],
    without_filter: Sequence[float],
    *,
    block: int = 24,
    resamples: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> FilterDecision:
    """Zwroty okresowe (np. dzienne) tej samej strategii z filtrem i bez, na tych samych
    okresach walk-forward. Włączenie: Sharpe wyższy, obsunięcie nie większe, p < `alpha`
    (jednostronny bootstrap blokowy różnicy średnich, bloki `block` okresów; test dotyczy
    średniej różnicy zwrotów, warunek włączenia dodatkowo wymaga wyższego Sharpe)."""
    if len(with_filter) != len(without_filter) or len(with_filter) < 2 * block:
        raise ValueError("szeregi tej samej długości, co najmniej 2 bloki")
    if not all(math.isfinite(r) and r > -1 for r in (*with_filter, *without_filter)):
        raise ValueError("zwroty muszą być skończone i większe niż −100%")
    diff = [a - b for a, b in zip(with_filter, without_filter, strict=True)]
    n = len(diff)
    mean = math.fsum(diff) / n
    centered = [d - mean for d in diff]
    rng = random.Random(seed)  # noqa: S311 (bootstrap, nie kryptografia)
    count = 0
    for _ in range(resamples):
        sample: list[float] = []
        while len(sample) < n:
            s = rng.randrange(0, n - block + 1)
            sample.extend(centered[s : s + block])
        if math.fsum(sample[:n]) / n >= mean:
            count += 1
    p = (count + 1) / (resamples + 1)
    sw, so = trade_sharpe(with_filter), trade_sharpe(without_filter)
    dw, do = _max_dd(with_filter), _max_dd(without_filter)
    better = sw is not None and (so is None or sw > so)
    enabled = better and dw >= do and p < alpha
    if enabled:
        reason = (
            "filtr poprawia Sharpe po kosztach bez większego obsunięcia "
            f"(p = {p:.4f} < {alpha:g})".replace(".", ",")
        )
    elif not better:
        reason = "filtr nie poprawia Sharpe po kosztach: wyłączony"
    elif dw < do:
        reason = "filtr zwiększa obsunięcie: wyłączony"
    else:
        reason = f"przewaga nieistotna (p = {p:.3f} ≥ {alpha:g}): filtr wyłączony".replace(".", ",")
    return FilterDecision(enabled, sw, so, dw, do, p, reason)
