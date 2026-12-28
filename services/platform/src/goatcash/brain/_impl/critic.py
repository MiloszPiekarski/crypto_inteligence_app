"""Krytyk (BA5, ADR-0014: BA-2, BA-3): z czego biorą się najgorsze straty i jedna zmiana reguły.

Trzy kroki, wszystkie w kodzie, bez modelu językowego:

1. **Sekcja zwłok** (`find_causes`): 20% najgorszych strat i cechy znane w chwili decyzji.
   Przyczyna = strona jednej cechy (np. „szeroki spread”), po której najgorszych strat jest
   za dużo jak na przypadek. Próg z przesuwania wyników w czasie względem cech: jedna próba
   porównuje wszystkie cechy i progi naraz, więc szukanie w wielu miejscach jest wliczone.
2. **Propozycja** (`propose`): jedna reguła „nie wchodź, gdy cecha jest powyżej (poniżej) progu”.
3. **Sprawdzian** (`attempt`) na danych, których krytyk nie widział: różnica „z regułą − bez
   reguły”, dodatnia w każdym roku i większa niż przypadek (`gain_p_value`). Najwyżej MAX_TRIES
   prób na strategię, każda w rejestrze, każda na poziomie ALPHA / MAX_TRIES: to pierwszy,
   najostrzejszy próg Holma, bo próby idą po kolei i następnych jeszcze nie znamy.

Bieżąca wersja strategii to reguły przyjęte w rejestrze (`current_version`), a nie to, co poda
wywołujący, więc nie da się ominąć próby ani zmienić dwóch reguł naraz.

Krytyk może tylko dodać albo podmienić jeden filtr wejścia. Limity strażnika nie są cechami
strategii, więc nie ma jak ich zmienić. Zaakceptowana reguła niczego sama nie włącza: poprawa to
nie zysk, a karty A i B nadal wymagają dowodu przewagi (G20c).
"""

from __future__ import annotations

import math
from collections.abc import Collection
from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
from scipy.special import stdtr  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]

from goatcash.backtest.api import Trial, TrialRegistry, run_trial
from goatcash.brain._impl.cli import FROZEN_FROM_MS, KNOWN_AFTER_MS
from goatcash.brain._impl.study import ARCHIVAL, DAY_MS, FamilyEpisodes

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]
Side = Literal["above", "below"]

MAX_TRIES = 5
ALPHA = 0.005  # na całą strategię, jak α rodzinne laboratorium (M53)
WORST_SHARE = 0.2
CUTS = (0.1, 0.2, 0.3, 0.4, 0.5)  # jaka część transakcji odpada
SHIFTS = 499
CAUSE_LEVEL = 0.05  # przyczynę zgłaszamy, gdy przypadek dałby taką rzadziej niż raz na 20
SAME_SHARE = 2 / 3  # tyle z mniejszej grupy odrzuconych transakcji jest wspólne = ten sam pomysł
MIN_SEEN = 200
MIN_LEFT = 200  # tyle transakcji ma zostać po zmianie w sprawdzianie
PERIOD_DAYS = (21, 42, 63)
MIN_PERIODS = 8  # najdłuższych okresów w sprawdzianie
_SEED = 5  # stałe: inne losowanie nie może być sposobem na dodatkową próbę


class CriticError(ValueError):
    """Zmiana, której krytykowi nie wolno zrobić, albo dane, których nie wolno mu czytać."""


class NotEnoughDataError(CriticError):
    """Za mało danych na uczciwy sprawdzian; próba nie jest zużyta."""


@dataclass(frozen=True, slots=True, order=True)
class Rule:
    """„Nie wchodź, gdy cecha jest powyżej (poniżej) progu”. Brak odczytu cechy = też nie wchodź."""

    feature: str
    side: Side
    threshold: float

    def __post_init__(self) -> None:
        if self.feature not in ARCHIVAL:
            raise CriticError(
                f"„{self.feature}” nie jest cechą strategii (limitów nie zmienia nikt)"
            )
        if self.side not in {"above", "below"} or not math.isfinite(self.threshold):
            raise CriticError(f"zły filtr: {self.side} {self.threshold}")

    def keeps(self, x: FloatArray) -> BoolArray:
        value = x[:, ARCHIVAL.index(self.feature)]
        # porównanie z NaN daje fałsz, więc transakcja bez odczytu odpada
        return value <= self.threshold if self.side == "above" else value >= self.threshold

    def describe(self) -> str:
        word = "powyżej" if self.side == "above" else "poniżej"
        return f"nie wchodź, gdy {self.feature} jest {word} {self.threshold:.6g}"


@dataclass(frozen=True, slots=True)
class Version:
    """Strategia razem z filtrami, które krytyk już dodał."""

    strategy: str
    rules: tuple[Rule, ...] = ()

    def __post_init__(self) -> None:
        if not self.strategy:
            raise CriticError("strategia bez nazwy")
        if len({(r.feature, r.side) for r in self.rules}) != len(self.rules):
            raise CriticError("dwa progi po tej samej stronie jednej cechy")

    def keeps(self, x: FloatArray) -> BoolArray:
        out = np.ones(x.shape[0], dtype=bool)
        for rule in self.rules:
            out &= rule.keeps(x)
        return out

    def with_rule(self, rule: Rule) -> Version:
        """Ta sama strategia z jednym filtrem dodanym albo podmienionym."""
        rest = [r for r in self.rules if (r.feature, r.side) != (rule.feature, rule.side)]
        return replace(self, rules=tuple(sorted([*rest, rule])))


def changed_rule(old: Version, new: Version) -> Rule:
    """Jedyny filtr, którym różnią się wersje; każda inna różnica to błąd."""
    added = [r for r in new.rules if r not in old.rules]
    if old.strategy != new.strategy or len(added) != 1 or new != old.with_rule(added[0]):
        raise CriticError("krytyk zmienia dokładnie jedną regułę naraz")
    return added[0]


# --- sekcja zwłok -------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Cause:
    rule: Rule  # filtr, który by te straty pominął
    worst_inside: int  # ile z najgorszych strat leży po odrzucanej stronie
    worst: int
    inside: int
    trades: int
    mean_inside: float  # średni wynik w R po odrzucanej stronie
    mean_outside: float
    p_value: float  # szansa, że przypadek da równie mocne skupienie w którejkolwiek cesze

    def describe(self) -> str:
        return (
            f"{self.worst_inside} z {self.worst} najgorszych strat w {self.inside} z "
            f"{self.trades} transakcji; średnio {self.mean_inside:+.2f} R wobec "
            f"{self.mean_outside:+.2f} R w pozostałych; {self.rule.describe()}"
        )


def find_causes(
    ep: FamilyEpisodes, *, skip: Collection[tuple[str, Side]] = (), level: float = CAUSE_LEVEL
) -> list[Cause]:
    """Przyczyny najgorszych strat od najmocniejszej, najwyżej jedna na stronę cechy. Pusta lista
    = straty rozkładają się jak przypadek. `skip`: strony już sprawdzone w tej strategii."""
    n = len(ep.y)
    if n < MIN_SEEN:
        raise NotEnoughDataError(f"za mało transakcji do sekcji: {n} z {MIN_SEEN}")
    worst = (ep.y <= np.quantile(ep.y, WORST_SHARE)) & (ep.y < 0)
    k = int(worst.sum())
    rules = _candidates(ep.x, skip)
    if not k or not rules:
        return []
    out = np.stack([~r.keeps(ep.x) for r in rules]).astype(np.float64)
    size = out.sum(axis=1)
    sd = np.sqrt(size * (k / n) * (1 - k / n) * (n - size) / (n - 1))
    ok = sd > 0
    # przesunięcie wyników w czasie zachowuje serie strat i serie cech, zrywa tylko ich związek
    shifts = np.random.default_rng(_SEED).integers(1, n, size=SHIFTS)
    moved = np.stack([worst, *(np.roll(worst, int(s)) for s in shifts)], axis=1).astype(np.float64)
    score = np.full((len(rules), SHIFTS + 1), -np.inf)
    score[ok] = (out[ok] @ moved - (size[ok] * k / n)[:, None]) / sd[ok][:, None]
    luck = score[:, 1:].max(axis=0)
    found: dict[tuple[str, Side], Cause] = {}
    order: list[int] = np.argsort(-score[:, 0], kind="stable").tolist()
    for i in order:
        rule, inside = rules[i], out[i] > 0
        key = (rule.feature, rule.side)
        p = (1 + int((luck >= score[i, 0]).sum())) / (SHIFTS + 1)
        if p > level:
            break
        mean_in, mean_out = float(ep.y[inside].mean()), float(ep.y[~inside].mean())
        # pominięcie transakcji ma sens tylko, gdy razem tracą i są gorsze od reszty
        if key in found or mean_in >= min(mean_out, 0.0):
            continue
        found[key] = Cause(
            rule, int((worst & inside).sum()), k, int(size[i]), n, mean_in, mean_out, p
        )
    return list(found.values())


def _candidates(x: FloatArray, skip: Collection[tuple[str, Side]]) -> list[Rule]:
    out: list[Rule] = []
    for j, feature in enumerate(ARCHIVAL):
        known = x[:, j][~np.isnan(x[:, j])]
        if known.size < MIN_SEEN or known.min() == known.max():
            continue
        sides: tuple[Side, ...] = ("above", "below")
        for side in sides:
            if (feature, side) in skip:
                continue
            cuts = np.quantile(known, [1 - c if side == "above" else c for c in CUTS])
            out += [Rule(feature, side, float(t)) for t in np.unique(cuts)]
    return out


# --- próba na danych, których krytyk nie widział ------------------------------------------


@dataclass(frozen=True, slots=True)
class Split:
    """Podział w czasie: krytyk widzi transakcje rozliczone przed `at_ms`, sprawdzian to
    transakcje od `at_ms` + `embargo_ms`."""

    at_ms: int
    embargo_ms: int

    def __post_init__(self) -> None:
        if self.embargo_ms < 0:
            raise CriticError("embargo ≥ 0")


@dataclass(frozen=True, slots=True)
class Outcome:
    accepted: bool
    rule: Rule
    tries: int  # razem z tą
    gain_r: float  # różnica średnich „z regułą − bez reguły”
    p_value: float
    level: float
    mean_before: float
    mean_after: float
    trades_before: int
    trades_after: int


def part(ep: FamilyEpisodes, mask: BoolArray) -> FamilyEpisodes:
    return replace(ep, x=ep.x[mask], y=ep.y[mask], decided=ep.decided[mask], known=ep.known[mask])


def split_trades(ep: FamilyEpisodes, split: Split) -> tuple[FamilyEpisodes, FamilyEpisodes]:
    """(widziane przez krytyka, niewidziane). Zamrożony okres to błąd, nie filtr."""
    # wynik z ostatniej świecy przed granicą jest znany chwilę po niej
    if np.any(ep.decided >= FROZEN_FROM_MS) or np.any(ep.known >= FROZEN_FROM_MS + KNOWN_AFTER_MS):
        raise CriticError("krytyk nie czyta zamrożonego okresu")
    if np.any(np.diff(ep.decided) < 0) or np.any(ep.known < ep.decided):
        raise CriticError("transakcje nie po kolei albo wynik znany przed decyzją")
    return part(ep, ep.known <= split.at_ms), part(ep, ep.decided >= split.at_ms + split.embargo_ms)


def family_of(strategy: str) -> str:
    """Rodzina prób w rejestrze."""
    return f"critic-{strategy}"


def past_tries(registry: TrialRegistry, strategy: str) -> list[dict[str, Any]]:
    return registry.family(family_of(strategy))


def current_version(registry: TrialRegistry, strategy: str) -> Version:
    """Strategia z regułami, które przeszły sprawdzian."""
    version = Version(strategy)
    for entry in past_tries(registry, strategy):
        if entry["metrics"].get("accepted"):
            p = entry["params"]
            version = version.with_rule(Rule(p["feature"], p["side"], p["threshold"]))
    return version


def same_trades(a: Rule, b: Rule, x: FloatArray) -> bool:
    """Czy obie reguły odrzucają w większości te same transakcje. To ta sama próba pod inną nazwą:
    na prawdziwej historii pięć miar zmienności zużyło pięć prób na jeden pomysł."""
    out_a, out_b = ~a.keeps(x), ~b.keeps(x)
    smaller = min(int(out_a.sum()), int(out_b.sum()))  # węższa wersja reguły to też ten sam pomysł
    return int((out_a & out_b).sum()) > SAME_SHARE * smaller


def propose(
    registry: TrialRegistry, strategy: str, ep: FamilyEpisodes, split: Split
) -> tuple[Version, Cause] | None:
    """Następna wersja do sprawdzenia: najmocniejsza przyczyna, której jeszcze nie próbowano, także
    pod inną nazwą (`same_trades`)."""
    current, causes, _ = _untried(registry, strategy, ep, split)
    return (current.with_rule(causes[0].rule), causes[0]) if causes else None


def only_repeats(registry: TrialRegistry, strategy: str, ep: FamilyEpisodes, split: Split) -> bool:
    """Czy przyczyny strat jeszcze są, ale wszystkie to już sprawdzone pomysły pod inną nazwą."""
    _, causes, repeated = _untried(registry, strategy, ep, split)
    return repeated > 0 and not causes


def _untried(
    registry: TrialRegistry, strategy: str, ep: FamilyEpisodes, split: Split
) -> tuple[Version, list[Cause], int]:
    """(bieżąca wersja, przyczyny jeszcze niepróbowane, liczba pominiętych powtórek)."""
    current = current_version(registry, strategy)
    seen, _ = split_trades(ep, split)
    left = part(seen, current.keeps(seen.x))
    tried = [
        Rule(p["feature"], p["side"], p["threshold"])
        for p in (e["params"] for e in past_tries(registry, strategy))
    ]
    found = find_causes(left, skip={(r.feature, r.side) for r in tried})
    new = [c for c in found if not any(same_trades(c.rule, r, left.x) for r in tried)]
    return current, new, len(found) - len(new)


def attempt(  # noqa: PLR0913
    registry: TrialRegistry,
    new: Version,
    ep: FamilyEpisodes,
    split: Split,
    *,
    code_hash: str,
    data_hash: str,
) -> Outcome:
    """Jedna z MAX_TRIES prób: czy zmiana jednej reguły poprawia wynik na danych, których krytyk nie
    widział. Zapis w rejestrze jest przed wynikiem."""
    current = current_version(registry, new.strategy)
    rule = changed_rule(current, new)
    past = past_tries(registry, new.strategy)
    if len(past) >= MAX_TRIES:
        raise CriticError(f"strategia {new.strategy} zużyła {MAX_TRIES} prób")
    if any(split.at_ms < int(e["params"]["split_ms"]) for e in past):
        raise CriticError("sprawdzian na danych, które krytyk widział przy poprzedniej próbie")
    _, unseen = split_trades(ep, split)
    unseen = part(unseen, current.keeps(unseen.x))
    keep = new.keeps(unseen.x)
    _check_size(unseen, keep)
    trial = Trial(
        family=family_of(new.strategy),
        name=rule.describe(),
        params={
            "feature": rule.feature,
            "side": rule.side,
            "threshold": rule.threshold,
            "split_ms": split.at_ms,
            "embargo_ms": split.embargo_ms,
        },
        period=(int(unseen.decided[0]), int(unseen.known.max()) + 1),
        code_hash=code_hash,
        data_hash=data_hash,
    )
    level = ALPHA / MAX_TRIES

    def go() -> Outcome:
        p = gain_p_value(unseen.decided, unseen.y, keep)
        before, after = float(unseen.y.mean()), float(unseen.y[keep].mean())
        return Outcome(
            accepted=p <= level and _better_every_year(unseen, keep),
            rule=rule,
            tries=0,
            gain_r=after - before,
            p_value=p,
            level=level,
            mean_before=before,
            mean_after=after,
            trades_before=len(unseen.y),
            trades_after=int(keep.sum()),
        )

    _, outcome = run_trial(registry, trial, go, _metrics)
    used = len(past_tries(registry, new.strategy))
    if used > MAX_TRIES:  # dwa przebiegi naraz: wpis jest, wyniku nie oddajemy
        raise CriticError(f"strategia {new.strategy} zużyła {MAX_TRIES} prób")
    return replace(outcome, tries=used)


def _check_size(unseen: FamilyEpisodes, keep: BoolArray) -> None:
    """Czy sprawdzian ma sens; widać to bez patrzenia na wyniki."""
    left = int(keep.sum())
    periods = _periods(unseen.decided, max(PERIOD_DAYS)) if left else np.zeros(0, dtype=np.int64)
    if left < MIN_LEFT or left == keep.size or np.unique(periods).size < MIN_PERIODS:
        raise NotEnoughDataError(
            f"sprawdzian wymaga {MIN_LEFT} transakcji po zmianie (jest {left}), co najmniej jednej "
            f"odrzuconej i {MIN_PERIODS} okresów po {max(PERIOD_DAYS)} dni"
        )


def _periods(decided: npt.NDArray[np.int64], days: int) -> npt.NDArray[np.int64]:
    return (decided - decided[0]) // (days * DAY_MS)


def gain_p_value(decided: npt.NDArray[np.int64], y: FloatArray, keep: BoolArray) -> float:
    """Szansa na taką różnicę „zostawione − wszystkie” bez żadnego związku reguły z wynikiem.

    Transakcje z tego samego okresu mają wspólny rynek, więc niepewność liczymy z sum całych
    okresów (odchylenie klastrowe, rozkład t). Reżimy bywają długie: bierzemy najgorszy wynik
    z okresów po 21, 42 i 63 dni. Symulacja z reżimami 60 i 180 dni naraz w wynikach i w cesze
    (ADR-0014, BA-15): przy progu 0,1% fałszywych najwyżej 0,16%. Test laboratorium (M63) nie
    pasuje do różnicy: zakłada, że wspólny rynek nie skraca się w odejmowaniu, i odrzucał
    wszystkie prawdziwe poprawki."""
    left = int(keep.sum())
    gain = y[keep].mean() - y.mean()
    # wkład transakcji w różnicę średnich (suma wkładów = 0)
    push = np.where(keep, (y - y[keep].mean()) / left, 0.0) - (y - y.mean()) / y.size
    worst = 0.0
    for days in PERIOD_DAYS:
        sums = np.bincount(_periods(decided, days), weights=push)
        n = np.unique(_periods(decided, days)).size
        sd = math.sqrt(float((sums**2).sum()) * n / (n - 1)) if n > 1 else 0.0
        worst = max(worst, float(stdtr(n - 1, -gain / sd)) if sd > 0 else 1.0)  # pyright: ignore[reportUnknownArgumentType]
    return worst


def _better_every_year(unseen: FamilyEpisodes, keep: BoolArray, min_n: int = 30) -> bool:
    years = unseen.decided.astype("datetime64[ms]").astype("datetime64[Y]")
    for year in np.unique(years):
        inside = years == year
        if (inside & keep).sum() >= min_n and unseen.y[inside & keep].mean() <= (
            unseen.y[inside].mean()
        ):
            return False
    return True


def _metrics(o: Outcome) -> dict[str, Any]:
    return {
        "accepted": o.accepted,
        "gain_r": o.gain_r,
        "p": o.p_value,
        "level": o.level,
        "mean_before_r": o.mean_before,
        "mean_after_r": o.mean_after,
        "trades_before": o.trades_before,
        "trades_after": o.trades_after,
    }
