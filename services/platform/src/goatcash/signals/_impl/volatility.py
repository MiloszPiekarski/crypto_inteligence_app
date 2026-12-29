"""Prognoza wahań „jutro spokojniej czy burzliwiej” (krok S27b, decyzja S47).

Preregistracja `docs/praca/preregistracja-s27b.md` (zgłoszenie #405), wynik
`docs/praca/raport-sygnaly-s27b.md`: twierdzenie trafiało w teście 2024–2026 w ok. 81%. Tu to samo
na żywo: po zamknięciu dnia UTC t (najpóźniej 00:15 UTC dnia t+1) model HAR z
`config/wahania.json` liczy prognozę logarytmu zakresu dnia t+1 z 22 dni zakresów ze świec 1 h
Binance spot (`ext_klines`, te same świece co w teście) i zapisuje decyzję do
`volatility_ledger` przed faktem. Po końcu dnia t+1 decyzja jest rozliczana (brak kompletu świec
po 2 dniach = pudło). Funkcja zakresu i projekt cech są te same co w
`ml/sygnaly/s27b_wahania.py` (pilnuje test na tych samych danych).

Dopasowanie co 30 dni jak w preregistracji (S27f, 21.12.2026; wcześniej jawne odstępstwo):
współczynniki z pliku typu obowiązują do dnia `fitted_until_day` + 30, potem worker dopasowuje
model HAR (`fit_coef`, ta sama metoda co `fit` w `ml/sygnaly/s27b_wahania.py`, pilnuje test) na
świecach z bazy, na wszystkich dniach z celem przed dniem dopasowania, i zapisuje decyzje
z wersją `s27b-<dzień dopasowania>`. Gdy dopasowanie się nie uda, zostaje poprzedni model, a po
`max_model_age_days` dniach bez nowego prognoza się wyłącza („model nieaktualny”).

Strażnik na żywo (preregistracja): obserwacja = dzień (trafność twierdzeń wszystkich par tego
dnia), quasi-SPRT H0 p = trafność z testu, H1 p = 0,75, α = β = 0,05; „potwierdzone” po ≥ 100
dniach przy przyjęciu H0, „wyłączone” przy przyjęciu H1 albo trafności na żywo < 72% po ≥ 30
dniach.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from importlib.resources import files
from typing import Any, Literal, LiteralString, Protocol, cast

import numpy as np
import psycopg

from goatcash.signals._impl.h2 import Klines
from goatcash.signals._impl.store import ReconnectingConnection

HOUR_MS = 3_600_000
DAY_MS = 86_400_000
HOURS = 24
WINDOW = 22  # dni zakresu w cechach HAR (x_t, średnia 5 i 22 dni)
DECIDE_UNTIL_MS = 15 * 60_000  # decyzja do 00:15 UTC (preregistracja S27b)
VOID_AFTER_DAYS = 2  # dzień bez kompletu świec po 2 dniach: pudło
RETRY_EVERY_MS = 60_000
LATE_DAYS = 3  # spóźnione decyzje uzupełniamy najwyżej 3 dni wstecz
H1_P = 0.75
ALPHA = BETA = 0.05
CONFIRM_DAYS = 100
GUARD_DAYS = 30
GUARD_MIN = 0.72
CONFIG = "wahania.json"
FIT_START_DAY = 18_262  # 2020-01-01: początek danych w teście S27b
REFIT_DAYS = 30
MIN_FIT_ROWS = 30_000  # pełne dane: ok. 20 par × 2 500 dni ≈ 45–50 tys. (recenzja S27f, D6)
FIT_GRACE_MS = 6 * HOUR_MS  # na pełny dzień r−1 czekamy najwyżej 6 h po północy (recenzja W6)
REFIT_RETRY_MS = HOUR_MS

Side = Literal[-1, 1]
Status = Literal["testowy", "potwierdzony", "wyłączony"]
SIDE_NAME: Mapping[int, str] = {-1: "spokojniej", 1: "burzliwiej"}


@dataclass(frozen=True, slots=True)
class PairTest:
    n: int
    accuracy: float | None
    shown: bool


@dataclass(frozen=True, slots=True)
class VolatilityConfig:
    version: str
    coef: tuple[float, ...]
    m: float
    fitted_until_day: int
    max_model_age_days: int
    test_from_day: int
    test_to_day: int
    live_from_day: int  # pierwszy dzień pracy na żywo: stały przy odświeżaniu modelu (recenzja W2)
    aggregate: Mapping[str, Mapping[str, Any]]
    pairs: Mapping[str, Mapping[str, PairTest]]

    def stale(self, day: int) -> bool:
        return day - self.fitted_until_day > self.max_model_age_days

    def shown(self, asset: str, side: int) -> bool:
        t = self.pairs.get(asset, {}).get(SIDE_NAME[side])
        return t is not None and t.shown

    def test_accuracy(self) -> float:
        """Trafność twierdzeń w teście (obie strony razem): H0 strażnika na żywo."""
        n = sum(int(a["n"]) for a in self.aggregate.values())
        hits = sum(float(a["accuracy"]) * int(a["n"]) for a in self.aggregate.values())
        return hits / n


def load_volatility(name: str = CONFIG) -> VolatilityConfig:
    doc = cast(
        dict[str, Any],
        json.loads(files("goatcash.signals").joinpath(f"config/{name}").read_text("utf-8")),
    )
    coef = tuple(float(c) for c in cast(list[float], doc["coef"]))
    if len(coef) != 4 + 6:  # wyraz wolny, x, m5, m22 i 6 dni tygodnia
        raise ValueError(f"{name}: zła liczba współczynników")
    pairs = {
        str(p): {
            str(s): PairTest(int(v["n"]), v.get("accuracy"), bool(v["shown"]))
            for s, v in cast(dict[str, dict[str, Any]], d).items()
        }
        for p, d in cast(dict[str, Any], doc["pairs"]).items()
    }
    return VolatilityConfig(
        version=str(doc["version"]),
        coef=coef,
        m=float(doc["m"]),
        fitted_until_day=int(doc["fitted_until_day"]),
        max_model_age_days=int(doc["max_model_age_days"]),
        test_from_day=int(doc["test_from_day"]),
        test_to_day=int(doc["test_to_day"]),
        live_from_day=int(doc["live_from_day"]),
        aggregate=cast(dict[str, dict[str, Any]], doc["aggregate"]),
        pairs=pairs,
    )


# --- zakres dnia i decyzja (to samo co ml/sygnaly/s27b_wahania.py) -----------------------


def day_ranges(k: Klines) -> dict[int, float | None]:
    """Zakres dnia UTC `ln(max high / min low)` z kompletu 24 świec 1 h; inaczej None."""
    out: dict[int, float | None] = {}
    if len(k) == 0:
        return out
    days = k.ts // DAY_MS
    for d in np.unique(days):
        sel = days == d
        hi, lo = float(k.high[sel].max()), float(k.low[sel].min())
        full = int(sel.sum()) == HOURS and lo > 0 and hi > lo
        out[int(d)] = math.log(hi / lo) if full else None
    return out


def weekday(day: int) -> int:
    """Dzień tygodnia dnia `day` (dni od 1970-01-01, który był czwartkiem); 0 = poniedziałek."""
    return (day + 3) % 7


@dataclass(frozen=True, slots=True)
class Decision:
    target_day: int
    r_today: float
    xhat: float
    delta: float
    side: Side | None


def decide(cfg: VolatilityConfig, ranges: Mapping[int, float | None], t: int) -> Decision | None:
    """Decyzja na dzień t+1 z zakresów dni t−21 … t (wszystkie muszą być); inaczej None."""
    xs: list[float] = []
    for d in range(t - WINDOW + 1, t + 1):
        r = ranges.get(d)
        if r is None or r <= 0:
            return None
        xs.append(math.log(r))
    x = xs[-1]
    m5 = sum(xs[-5:]) / 5
    m22 = sum(xs) / WINDOW
    dow = weekday(t + 1)
    row = [1.0, x, m5, m22] + [1.0 if dow == k else 0.0 for k in range(1, 7)]
    xhat = float(sum(c * v for c, v in zip(cfg.coef, row, strict=True)))
    delta = xhat - x
    side: Side | None = None
    if delta <= -cfg.m:
        side = -1
    elif delta >= cfg.m:
        side = 1
    return Decision(t + 1, math.exp(x), xhat, delta, side)


def refit_day(cfg: VolatilityConfig, day: int) -> int:
    """Dzień dopasowania modelu dla decyzji na dzień `day`: co 30 dni od `fitted_until_day`."""
    if day <= cfg.fitted_until_day:
        return cfg.fitted_until_day
    return cfg.fitted_until_day + REFIT_DAYS * ((day - cfg.fitted_until_day) // REFIT_DAYS)


def fit_coef(
    ranges: Mapping[str, Mapping[int, float | None]], before_day: int
) -> tuple[float, ...]:
    """Współczynniki HAR (wyraz wolny, x, m5, m22, 6 dni tygodnia jutra) metodą najmniejszych
    kwadratów na wierszach para × dzień t z 22 kolejnymi zakresami do t i zakresem t+1, gdy
    t+1 < `before_day` (jak `fit` w `ml/sygnaly/s27b_wahania.py`)."""
    rows: list[list[float]] = []
    ys: list[float] = []
    for rg in ranges.values():
        if not rg:
            continue
        lo, hi = min(rg), max(rg)
        x = np.full(hi - lo + 1, np.nan)
        for d, r in rg.items():
            if r is not None and r > 0:
                x[d - lo] = math.log(r)
        for i in range(WINDOW - 1, len(x) - 1):
            t = lo + i
            if t + 1 >= before_day:
                break
            w = x[i - WINDOW + 1 : i + 1]
            if not (np.all(np.isfinite(w)) and math.isfinite(x[i + 1])):
                continue
            dow = weekday(t + 1)
            rows.append(
                [1.0, float(w[-1]), float(w[-5:].mean()), float(w.mean())]
                + [1.0 if dow == k else 0.0 for k in range(1, 7)]
            )
            ys.append(float(x[i + 1]))
    if len(rows) < MIN_FIT_ROWS:
        raise ValueError(f"za mało wierszy do dopasowania ({len(rows)})")
    coef, *_ = np.linalg.lstsq(np.asarray(rows), np.asarray(ys), rcond=None)
    return tuple(float(c) for c in coef)


class ModelPending(Exception):  # noqa: N818 (stan, nie błąd)
    """Dopasowanie czeka na komplet świec dnia przed dniem dopasowania (recenzja S27f, W6)."""


def unfinished_pairs(ranges: Mapping[str, Mapping[int, float | None]], r: int) -> list[str]:
    """Pary, które miały pełny dzień r−2, a dnia r−1 jeszcze nie (świeca 23:00 dociera
    z opóźnieniem cyklu ingestu). Dopasowanie bez nich dałoby po restarcie inne współczynniki
    pod tą samą wersją `s27b-r` (recenzja W6)."""
    return sorted(
        p for p, rg in ranges.items() if rg.get(r - 2) is not None and rg.get(r - 1) is None
    )


def fitted_day(cfg: VolatilityConfig, rows: Sequence[LedgerRow]) -> int:
    """Najnowszy dzień dopasowania: z wersji decyzji w dzienniku (worker dopasowuje co 30 dni)
    albo z pliku typu; wersje w innym formacie pomijamy (recenzja D7)."""
    days = [
        int(r.version[5:])
        for r in rows
        if r.version.startswith("s27b-") and r.version[5:].isdigit()
    ]
    return max([cfg.fitted_until_day, *days])


def hit(side: int, r_today: float, r_next: float | None) -> bool:
    """Trafienie (preregistracja): brak zakresu jutra = pudło."""
    if r_next is None:
        return False
    return r_next < r_today if side == -1 else r_next > r_today


# --- dziennik i strażnik ------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LedgerRow:
    decision_id: int
    asset: str
    target_day: int
    made_at_ms: int
    r_today: float
    xhat: float
    side: int | None
    status: str  # open, hit, miss, abstain
    r_next: float | None = None
    late: bool = False  # decyzja uzupełniona po oknie 00:15 (recenzja S27b, W1)
    version: str = ""  # wersja modelu decyzji (`s27b-<dzień dopasowania>`)


class VolatilityStore(Protocol):
    def decided(self, target_day: int) -> set[str]: ...
    def insert(self, version: str, asset: str, d: Decision, made_at_ms: int) -> None: ...
    def insert_late(self, version: str, asset: str, d: Decision, made_at_ms: int) -> None: ...
    def first_day(self) -> int | None: ...
    def open_rows(self, until_day: int) -> list[LedgerRow]: ...
    def settle(self, decision_id: int, status: str, r_next: float | None) -> None: ...
    def rows(self, since_day: int) -> list[LedgerRow]: ...


@dataclass
class InMemoryVolatilityStore:
    data: list[LedgerRow] = field(default_factory=list[LedgerRow])

    def decided(self, target_day: int) -> set[str]:
        return {r.asset for r in self.data if r.target_day == target_day}

    def insert(self, version: str, asset: str, d: Decision, made_at_ms: int) -> None:
        if (
            made_at_ms - d.target_day * DAY_MS >= DECIDE_UNTIL_MS
            or made_at_ms < d.target_day * DAY_MS
        ):
            raise ValueError("volatility_ledger: decyzja poza 00:00–00:15 UTC dnia prognozy")
        if asset in self.decided(d.target_day):
            raise ValueError("volatility_ledger: decyzja już zapisana")
        status = "abstain" if d.side is None else "open"
        self.data.append(
            LedgerRow(
                len(self.data) + 1,
                asset,
                d.target_day,
                made_at_ms,
                d.r_today,
                d.xhat,
                d.side,
                status,
                version=version,
            )
        )

    def insert_late(self, version: str, asset: str, d: Decision, made_at_ms: int) -> None:
        if made_at_ms < (d.target_day + 1) * DAY_MS:
            raise ValueError("volatility_ledger: spóźniona decyzja dopiero po końcu dnia")
        if asset in self.decided(d.target_day):
            raise ValueError("volatility_ledger: decyzja już zapisana")
        status = "abstain" if d.side is None else "miss"
        self.data.append(
            LedgerRow(
                len(self.data) + 1,
                asset,
                d.target_day,
                made_at_ms,
                d.r_today,
                d.xhat,
                d.side,
                status,
                None,
                late=True,
                version=version,
            )
        )

    def first_day(self) -> int | None:
        return min((r.target_day for r in self.data), default=None)

    def open_rows(self, until_day: int) -> list[LedgerRow]:
        return [r for r in self.data if r.status == "open" and r.target_day <= until_day]

    def settle(self, decision_id: int, status: str, r_next: float | None) -> None:
        for i, r in enumerate(self.data):
            if r.decision_id == decision_id:
                if r.status != "open":
                    raise ValueError("volatility_ledger: rozliczona decyzja się nie zmienia")
                self.data[i] = LedgerRow(
                    r.decision_id,
                    r.asset,
                    r.target_day,
                    r.made_at_ms,
                    r.r_today,
                    r.xhat,
                    r.side,
                    status,
                    r_next,
                )

    def rows(self, since_day: int) -> list[LedgerRow]:
        return [r for r in self.data if r.target_day >= since_day]


class KlineSource(Protocol):
    def klines(
        self, source: str, base: str, quote: str, since_ms: int, until_ms: int
    ) -> Klines: ...


@dataclass(frozen=True, slots=True)
class VolatilityRun:
    recorded: int
    abstained: int
    settled: int
    missing: list[str]
    reason: str = ""


@dataclass
class VolatilityJob:
    """Decyzja 00:00–00:15 UTC i rozliczenie (w każdym kroku workera; zapis idempotentny)."""

    cfg: VolatilityConfig
    store: VolatilityStore
    data: KlineSource
    bases: Sequence[str]
    quote: str = "USDT"
    _next_retry_ms: int = 0
    _models: dict[int, VolatilityConfig] = field(default_factory=dict[int, VolatilityConfig])
    _refit_after_ms: int = 0
    _pending: int | None = None

    def model(self, day: int, now_ms: int | None = None) -> VolatilityConfig:
        """Model dla decyzji na dzień `day`: plik typu, a od `fitted_until_day` + 30 dopasowanie
        co 30 dni na świecach z bazy (pamięć procesu; po błędzie ponowienie najwcześniej za
        godzinę, do tego czasu poprzedni model). Do 6 h po północy dnia dopasowania czeka na
        komplet dnia poprzedniego (`ModelPending`, ponowienie co minutę; recenzja W6): świece
        zapisuje się raz, więc po restarcie to samo dopasowanie daje te same współczynniki."""
        r = refit_day(self.cfg, day)
        if r <= self.cfg.fitted_until_day:
            return self.cfg
        if r in self._models:
            return self._models[r]
        earlier = [k for k in self._models if k < r]
        fallback = self._models[max(earlier)] if earlier else self.cfg
        if now_ms is not None and now_ms < self._refit_after_ms:
            if self._pending == r:
                raise ModelPending(f"s27b-{r}")
            return fallback
        try:
            ranges = {
                p: day_ranges(
                    self.data.klines("binance", p, self.quote, FIT_START_DAY * DAY_MS, r * DAY_MS)
                )
                for p in self.cfg.pairs
            }
            waiting = unfinished_pairs(ranges, r)
            if waiting and now_ms is not None and now_ms < r * DAY_MS + FIT_GRACE_MS:
                self._pending = r
                self._refit_after_ms = now_ms + RETRY_EVERY_MS
                raise ModelPending(", ".join(waiting))
            coef = fit_coef(ranges, r)
        except ModelPending:
            raise
        except Exception:
            logging.getLogger("goatcash.signals").exception("prognoza wahań: dopasowanie modelu")
            self._refit_after_ms = (now_ms or 0) + REFIT_RETRY_MS
            return fallback
        fitted = replace(self.cfg, version=f"s27b-{r}", coef=coef, fitted_until_day=r)
        self._models[r] = fitted
        self._pending = None
        return fitted

    def run(self, now_ms: int) -> VolatilityRun:
        """Decyzja w oknie (najpierw, recenzja D1), rozliczenie i uzupełnienie brakujących
        decyzji z minionych dni jako pudła (recenzja W1)."""
        day = now_ms // DAY_MS
        rec = abst = 0
        missing: list[str] = []
        reason = ""
        cfg: VolatilityConfig | None = None
        if now_ms - day * DAY_MS >= DECIDE_UNTIL_MS:
            reason = "poza oknem decyzji"
        else:
            try:
                cfg = self.model(day, now_ms)
            except ModelPending as exc:
                reason = f"model czeka na świece ({exc})"
        if cfg is None:
            pass
        elif cfg.stale(day):
            reason = "model nieaktualny"
        else:
            done = self.store.decided(day)
            for base in self.bases:
                if base in done:
                    continue
                d = self._decision(cfg, base, day)
                if d is None:
                    missing.append(base)
                    continue
                self.store.insert(cfg.version, base, d, now_ms)
                if d.side is None:
                    abst += 1
                else:
                    rec += 1
        settled = self._settle(day) + self._late(day, now_ms)
        return VolatilityRun(rec, abst, settled, missing, reason)

    def _decision(self, cfg: VolatilityConfig, base: str, target: int) -> Decision | None:
        k = self.data.klines(
            "binance", base, self.quote, (target - WINDOW) * DAY_MS, target * DAY_MS
        )
        return decide(cfg, day_ranges(k), target - 1)

    def _late(self, day: int, now_ms: int) -> int:
        """Pary bez decyzji na miniony dzień (od początku pracy na żywo, najwyżej `LATE_DAYS`
        wstecz): decyzja policzona teraz z tych samych świec; twierdzenie = pudło, bo nie
        zostało zapisane przed faktem (preregistracja: „później: void, pudło”)."""
        n = 0
        started = self.store.first_day()
        if started is None:
            return 0  # prognoza jeszcze nie działała: dni sprzed startu się nie liczą
        first = max(self.cfg.live_from_day, started, day - LATE_DAYS)
        for target in range(first, day):
            done = self.store.decided(target)
            if not set(self.bases) - done:
                continue  # komplet: bez dopasowania modelu (recenzja D8)
            try:
                cfg = self.model(target, now_ms)
            except ModelPending:
                continue
            if cfg.stale(target):
                continue
            for base in self.bases:
                if base in done:
                    continue
                d = self._decision(cfg, base, target)
                if d is None:
                    continue  # brak świec: nie da się policzyć, ślad w logu workera
                self.store.insert_late(cfg.version, base, d, now_ms)
                n += 1 if d.side is not None else 0
        return n

    def retry_due(self, now_ms: int) -> bool:
        """W oknie decyzji, gdy brakuje decyzji którejś pary (świece spóźnione); najwyżej raz na
        minutę (pętla workera kręci się co sekundę)."""
        day = now_ms // DAY_MS
        if now_ms - day * DAY_MS >= DECIDE_UNTIL_MS or now_ms < self._next_retry_ms:
            return False
        try:
            if self.model(day, now_ms).stale(day):
                return False
        except ModelPending:
            self._next_retry_ms = now_ms + RETRY_EVERY_MS
            return True
        self._next_retry_ms = now_ms + RETRY_EVERY_MS
        return bool(set(self.bases) - self.store.decided(day))

    def _settle(self, day: int) -> int:
        n = 0
        for r in self.store.open_rows(day - 1):
            if r.side is None:
                continue
            k = self.data.klines(
                "binance", r.asset, self.quote, r.target_day * DAY_MS, (r.target_day + 1) * DAY_MS
            )
            r_next = day_ranges(k).get(r.target_day)
            if r_next is None and day < r.target_day + VOID_AFTER_DAYS:
                continue  # świece mogą jeszcze dojść
            self.store.settle(
                r.decision_id, "hit" if hit(r.side, r.r_today, r_next) else "miss", r_next
            )
            n += 1
        return n


@dataclass(frozen=True, slots=True)
class LiveState:
    days: int  # dni z co najmniej jednym rozliczonym twierdzeniem
    statements: int
    hits: int
    llr: float
    status: Status
    reason: str | None


def live_state(cfg: VolatilityConfig, rows: Sequence[LedgerRow]) -> LiveState:
    """Strażnik na żywo (preregistracja S27b): dzień jako obserwacja, quasi-SPRT na trafności
    dnia; pierwsze przekroczenie granicy jest ostateczne."""
    p0, p1 = cfg.test_accuracy(), H1_P
    upper = math.log((1 - BETA) / ALPHA)  # przyjęcie H1: trafność jak 75% → wyłączenie
    lower = math.log(BETA / (1 - ALPHA))  # przyjęcie H0: trafność jak w teście
    by_day: dict[int, list[bool]] = {}
    for r in rows:
        if r.status in ("hit", "miss"):
            by_day.setdefault(r.target_day, []).append(r.status == "hit")
    llr = 0.0
    decided: Status | None = None
    # recenzja S27b, B1: liczba dni do bieżącego dnia pętli (nie wszystkich w danych), żeby
    # „potwierdzony” nie zapadał z mocą wsteczną i nie blokował późniejszego wyłączenia
    for n_days, d in enumerate(sorted(by_day), start=1):
        a = sum(by_day[d]) / len(by_day[d])
        llr += a * math.log(p1 / p0) + (1 - a) * math.log((1 - p1) / (1 - p0))
        if decided is None and llr >= upper:
            decided = "wyłączony"
        elif decided is None and llr <= lower and n_days >= CONFIRM_DAYS:
            decided = "potwierdzony"
    statements = sum(len(v) for v in by_day.values())
    hits = sum(sum(v) for v in by_day.values())
    days = len(by_day)
    reason: str | None = None
    status: Status = decided or "testowy"
    if decided == "wyłączony":
        reason = "test sekwencyjny: trafność na żywo bliżej 75% niż wyniku z testu"
    elif days >= GUARD_DAYS and statements and hits / statements < GUARD_MIN:
        status, reason = "wyłączony", "trafność na żywo poniżej 72% po 30 dniach"
    return LiveState(days, statements, hits, llr, status, reason)


# --- Postgres -----------------------------------------------------------------------------


def _day(d: int) -> date:
    return datetime.fromtimestamp(d * 86_400, UTC).date()


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def _num(d: date) -> int:
    return (d - date(1970, 1, 1)).days


_SELECT: LiteralString = (
    "SELECT decision_id, asset, target_day, (extract(epoch FROM made_at) * 1000)::bigint, "
    "r_today, xhat, side, status, r_next, late, config_version FROM volatility_ledger "
)
_ORDER: LiteralString = "ORDER BY target_day, asset"


class PostgresVolatilityStore:
    """Zapis kontem workera (INSERT bez chwili zapisu, UPDATE tylko wyniku), odczyt kontem api."""

    def __init__(self, db: ReconnectingConnection) -> None:
        self._db = db

    @classmethod
    def connect(cls, connect: Callable[[], psycopg.Connection[Any]]) -> PostgresVolatilityStore:
        return cls(ReconnectingConnection(connect))

    def decided(self, target_day: int) -> set[str]:
        sql = "SELECT asset FROM volatility_ledger WHERE target_day = %s"
        rows = self._db.run(lambda c: c.execute(sql, (_day(target_day),)).fetchall())  # pyright: ignore[reportArgumentType]
        return {str(r[0]) for r in rows}

    def insert(self, version: str, asset: str, d: Decision, made_at_ms: int) -> None:
        sql = (
            "INSERT INTO volatility_ledger (config_version, asset, target_day, made_at, r_today, "
            "xhat, side, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (asset, target_day) DO NOTHING"
        )
        status = "abstain" if d.side is None else "open"
        args = (
            version,
            asset,
            _day(d.target_day),
            _dt(made_at_ms),
            d.r_today,
            d.xhat,
            d.side,
            status,
        )

        def op(conn: psycopg.Connection[Any]) -> None:
            with conn.transaction():
                conn.execute(sql, args)

        self._db.run(op)

    def insert_late(self, version: str, asset: str, d: Decision, made_at_ms: int) -> None:
        """Decyzja uzupełniona po końcu dnia (recenzja W1): pudło albo abstencja od razu;
        chwilę zapisu i rozliczenia ustawia baza (CHECK: dopiero po końcu dnia prognozy)."""
        sql = (
            "INSERT INTO volatility_ledger (config_version, asset, target_day, made_at, r_today, "
            "xhat, side, status, late) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, true) "
            "ON CONFLICT (asset, target_day) DO NOTHING"
        )
        status = "abstain" if d.side is None else "miss"
        args = (
            version,
            asset,
            _day(d.target_day),
            _dt(made_at_ms),
            d.r_today,
            d.xhat,
            d.side,
            status,
        )

        def op(conn: psycopg.Connection[Any]) -> None:
            with conn.transaction():
                conn.execute(sql, args)

        self._db.run(op)

    def first_day(self) -> int | None:
        sql = "SELECT min(target_day) FROM volatility_ledger"
        row = self._db.run(lambda c: c.execute(sql).fetchone())  # pyright: ignore[reportArgumentType]
        return None if row is None or row[0] is None else _num(cast(date, row[0]))

    def _rows(self, sql: LiteralString, arg: date) -> list[LedgerRow]:
        rows = self._db.run(lambda c: c.execute(sql, (arg,)).fetchall())  # pyright: ignore[reportArgumentType]
        return [
            LedgerRow(
                int(r[0]),
                str(r[1]),
                _num(cast(date, r[2])),
                int(r[3]),
                float(r[4]),
                float(r[5]),
                None if r[6] is None else int(r[6]),
                str(r[7]),
                None if r[8] is None else float(r[8]),
                bool(r[9]),
                str(r[10]),
            )
            for r in rows
        ]

    def open_rows(self, until_day: int) -> list[LedgerRow]:
        sql = _SELECT + "WHERE status = 'open' AND target_day <= %s " + _ORDER
        return self._rows(sql, _day(until_day))

    def rows(self, since_day: int) -> list[LedgerRow]:
        return self._rows(_SELECT + "WHERE target_day >= %s " + _ORDER, _day(since_day))

    def settle(self, decision_id: int, status: str, r_next: float | None) -> None:
        sql = (
            "UPDATE volatility_ledger SET status = %s, r_next = %s "
            "WHERE decision_id = %s AND status = 'open'"
        )

        def op(conn: psycopg.Connection[Any]) -> None:
            with conn.transaction():
                conn.execute(sql, (status, r_next, decision_id))

        self._db.run(op)
