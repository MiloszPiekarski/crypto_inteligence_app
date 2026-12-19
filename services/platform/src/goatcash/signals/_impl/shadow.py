"""Tryb cienia dla preregistrowanych hipotez kierunkowych (krok S16, decyzja S34).

Hipotezy z `config/cien.json` (opis i uzasadnienie: `docs/praca/preregistracja-s16.md`,
zapisane przed testem) działają bez pokazywania sygnałów „kup / sprzedaj”: worker zapisuje
decyzję przed faktem (w godzinie decyzji; baza nie przyjmie zapisu wstecz), rozlicza ją po
czasie na prawdziwych świecach, a strona pokazuje tylko wynik obserwacji i stan testu
sekwencyjnego. Parametry są czytane z pliku preregistracji, a nie wpisane w kod, żeby kod
nie mógł się od niej po cichu różnić.

H1 (`momentum_ranking_7d`, ranking momentum z literatury):

- decyzja w poniedziałek 00:00 UTC; uniwersum: pary z pełnymi świecami 1 h z ostatnich
  `lookback_hours` + 1 godzin przed decyzją (świeca odniesienia i każda kolejna);
- wynik pary = zamknięcie ostatniej świecy przed decyzją / zamknięcie `lookback_hours`
  wcześniej − 1; równe wyniki rozstrzyga symbol (kolejność zawsze ta sama);
- kup `long` par z najwyższym wynikiem, sprzedaj (short) `short` par z najniższym; bez
  decyzji, gdy pełne świece ma mniej niż `long + short` par (decyzja zapada przed wynikiem,
  więc pominięcie tygodnia nie zależy od wyniku);
- uniwersum nie zależy od spóźnionych świec (recenzja S16, W3): dopóki któraś para nie ma
  świecy niedziela 23:00, worker czeka (ponowienie co 5 min) do `FINAL_AFTER_MS` po decyzji;
  potem decyduje z tym, co jest, a pary bez pełnych świec zapisuje w decyzji (`excluded`);
- rozliczenie po `hold_hours`: zwrot nogi = zamknięcie ostatniej świecy okna / otwarcie
  pierwszej − 1 (wejście po otwarciu świecy 00:00, wyjście po zamknięciu świecy niedziela
  23:00); wynik = średni zwrot nóg long − średni zwrot nóg short − 2 · `cost_per_leg`
  (erratum preregistracji z 16.12.2026, przed pierwszą decyzją: 0,30% na każdą stronę
  portfela, recenzja S16, W4); trafienie: wynik > 0;
- brak pełnych świec którejkolwiek nogi dobę po terminie = `void`, liczony w teście jak
  pudło, tak samo decyzja, której nikt nie rozliczył dobę po terminie (brak danych nie może
  poprawić wyniku; recenzja S16, W2).

Test sekwencyjny (SPRT Walda, parametry z `sprt` w preregistracji): trafienie dodaje
ln(p1/p0), pudło ln((1 − p1)/(1 − p0)); suma ≥ ln((1 − β)/α) = potwierdzenie, suma
≤ ln(β/(1 − α)) = odrzucenie. Pierwsze przekroczenie granicy jest ostateczne. Po odrzuceniu
worker przestaje zapisywać nowe decyzje tej hipotezy (koniec obserwacji); po potwierdzeniu
zapisuje dalej (więcej danych dla właściciela), ale stan testu się nie zmienia. Potwierdzenie
nie włącza sygnałów: to wymaga decyzji właściciela i niezależnej recenzji (preregistracja).
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from importlib.resources import files
from typing import Any, Protocol, cast

from goatcash.signals._impl.paths import HOUR_MS
from goatcash.signals._impl.settle import Bar

DAY_MS = 24 * HOUR_MS
WEEK_MS = 7 * DAY_MS
MONDAY_OFFSET_MS = 4 * DAY_MS  # 1970-01-01 to czwartek: poniedziałki to 4 dni po nim
VOID_AFTER_MS = DAY_MS
RETRY_EVERY_MS = 5 * 60_000
RETRY_UNTIL_MS = 50 * 60_000  # zapis w godzinie decyzji (CHECK w bazie)
FINAL_AFTER_MS = 40 * 60_000  # potem decyzja bez par, których świece się spóźniają
RANKING = "momentum_ranking_7d"
MODEL_H2 = "short_24h_s15"
STABLE_H3 = "stablecoin_7d_s19"
# wejście godzinę po decyzji: H2 (erratum 2, S18) i H3 (preregistracja S20)
ENTRY_DELAY_H = {MODEL_H2: 1, STABLE_H3: 1}
_log = logging.getLogger("goatcash.signals")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


@dataclass(frozen=True, slots=True)
class Sprt:
    p0: float
    p1: float
    alpha: float
    beta: float

    @property
    def upper(self) -> float:
        return math.log((1 - self.beta) / self.alpha)

    @property
    def lower(self) -> float:
        return math.log(self.beta / (1 - self.alpha))

    @property
    def hit_step(self) -> float:
        return math.log(self.p1 / self.p0)

    @property
    def miss_step(self) -> float:
        return math.log((1 - self.p1) / (1 - self.p0))


@dataclass(frozen=True, slots=True)
class RankingConfig:
    hypothesis: str
    weekday: int  # 0 = poniedziałek
    hour_utc: int
    lookback_h: int
    hold_h: int
    long: int
    short: int
    cost: float


@dataclass(frozen=True, slots=True)
class ModelConfig:
    """H2 (S18): decyzja codziennie o `hour_utc` z modelu miesiąca, short par z pewnością
    ≥ `threshold`, wejście `delay_h` godzin po decyzji, trzymanie `hold_h`; `cost` to koszt
    całej pozycji (wejście i wyjście); wynik dnia = −średni zwrot nóg − `cost`."""

    hypothesis: str
    version: str
    hour_utc: int
    delay_h: int
    hold_h: int
    threshold: float
    cost: float


@dataclass(frozen=True, slots=True)
class StableConfig:
    """H3 (S20, `docs/praca/preregistracja-s20.md`): decyzja codziennie o `hour_utc`;
    wzrost podaży stablecoinów z `growth_days` dni do dnia D − `lag_days` w górnym kwantylu
    `quantile` wartości z `history_days` dni przed nim (co najmniej `min_history`) → long
    `assets`; wejście `delay_h` godzin po decyzji, trzymanie `hold_h`, bez nakładania; wynik
    = średni zwrot nóg − `cost`."""

    hypothesis: str
    version: str
    hour_utc: int
    lag_days: int
    growth_days: int
    history_days: int
    min_history: int
    quantile: float
    assets: tuple[str, ...]
    delay_h: int
    hold_h: int
    cost: float


@dataclass(frozen=True, slots=True)
class Pending:
    """Hipoteza zapisana, ale nieuruchomiona (czeka na dane, np. H2 na krok S17)."""

    hypothesis: str
    requires: str


@dataclass(frozen=True, slots=True)
class ShadowConfig:
    version: str
    preregistered: str
    document: str
    family: int
    sprt: Sprt
    ranking: RankingConfig | None
    pending: tuple[Pending, ...]
    model: ModelConfig | None = None
    stable: StableConfig | None = None

    def version_of(self, hypothesis: str) -> str:
        """Wersja preregistracji hipotezy (H2 i H3 mają własne, bez zmiany H1)."""
        if self.model is not None and hypothesis == self.model.hypothesis:
            return self.model.version
        if self.stable is not None and hypothesis == self.stable.hypothesis:
            return self.stable.version
        return self.version


def parse_shadow(doc: Mapping[str, Any]) -> ShadowConfig:
    """Konfiguracja z preregistracji; nieznana albo niepełna hipoteza = błąd (bez zgadywania)."""
    s = cast(dict[str, Any], doc["sprt"])
    hyps = cast(list[dict[str, Any]], doc["hypotheses"])
    if int(doc["family"]) != len(hyps):
        raise ValueError("cien.json: rodzina różna od liczby hipotez")
    # erratum 3 (recenzja S20, B1): α każdej hipotezy = łączne α rodziny / liczba hipotez
    # (Bonferroni), więc dopisanie hipotezy samo zaostrza test wszystkich
    family_alpha = float(s["alpha_family"])
    if not 0 < family_alpha <= 0.05:  # noqa: PLR2004 (łączny błąd fałszywego potwierdzenia)
        raise ValueError("cien.json: łączne α rodziny poza (0; 0,05]")
    alpha = family_alpha / len(hyps)
    sprt = Sprt(float(s["p0"]), float(s["p1"]), alpha, float(s["beta"]))
    if not (0 < sprt.p0 < sprt.p1 < 1 and 0 < sprt.beta < 1):
        raise ValueError("cien.json: niepoprawne parametry SPRT")
    ranking: RankingConfig | None = None
    model: ModelConfig | None = None
    stable: StableConfig | None = None
    pending: list[Pending] = []
    for h in hyps:
        name = str(h["hypothesis"])
        if not bool(h["active"]):
            pending.append(Pending(name, str(h.get("requires", ""))))
            continue
        if str(h["kind"]) == "model":
            model = _model_config(h, str(doc["version"]))
            continue
        if str(h["kind"]) == "stablecoin":
            stable = _stable_config(h)
            continue
        if str(h["kind"]) != "ranking" or name != RANKING or str(h["hit"]) != "portfolio_net_gt_0":
            raise ValueError(f"cien.json: aktywna hipoteza {name!r} bez implementacji")
        d = cast(dict[str, Any], h["decision"])
        ranking = RankingConfig(
            hypothesis=name,
            weekday=WEEKDAYS.index(str(d["weekday"])),
            hour_utc=int(d["hour_utc"]),
            lookback_h=int(h["lookback_hours"]),
            hold_h=int(h["hold_hours"]),
            long=int(h["long"]),
            short=int(h["short"]),
            cost=float(h["cost_per_leg"]),
        )
        if ranking.long < 1 or ranking.short < 1 or ranking.lookback_h < 1:
            raise ValueError("cien.json: niepoprawny ranking")
    return ShadowConfig(
        version=str(doc["version"]),
        preregistered=str(doc["preregistered"]),
        document=str(doc["document"]),
        family=int(doc["family"]),
        sprt=sprt,
        ranking=ranking,
        pending=tuple(pending),
        model=model,
        stable=stable,
    )


def _model_config(h: Mapping[str, Any], default_version: str) -> ModelConfig:
    """H2 z preregistracji; inna strona, cechy, trafienie albo trening = błąd (kod realizuje
    tylko to, co zapisano przed testem)."""
    name = str(h["hypothesis"])
    if (
        name != MODEL_H2
        or str(h["side"]) != "short"
        or str(h["features"]) != "wszystko"
        or str(h["hit"]) != "day_mean_net_gt_0"
        or str(h.get("retrain")) != "monthly"
    ):
        raise ValueError(f"cien.json: aktywna hipoteza {name!r} bez implementacji")
    d = cast(dict[str, Any], h["decision"])
    m = ModelConfig(
        hypothesis=name,
        version=str(h.get("version", default_version)),
        hour_utc=int(d["hour_utc"]),
        delay_h=int(h["entry_delay_hours"]),
        hold_h=int(h["hold_hours"]),
        threshold=float(h["threshold"]),
        cost=float(h["cost_per_leg"]),
    )
    if (m.hour_utc, m.delay_h, m.hold_h) != (6, ENTRY_DELAY_H[MODEL_H2], 24) or not (
        0.5 < m.threshold < 1  # noqa: PLR2004 (pewność powyżej połowy)
    ):
        raise ValueError("cien.json: H2 niezgodna z implementacją (06:00, +1 h, 24 h)")
    return m


def _stable_config(h: Mapping[str, Any]) -> StableConfig:
    """H3 z preregistracji S20; każda wartość inna niż zapisana przed testem = błąd (kod
    realizuje tylko tę jedną regułę)."""
    name = str(h["hypothesis"])
    d = cast(dict[str, Any], h["decision"])
    c = StableConfig(
        hypothesis=name,
        version=str(h["version"]),
        hour_utc=int(d["hour_utc"]),
        lag_days=int(h["data_lag_days"]),
        growth_days=int(h["growth_days"]),
        history_days=int(h["history_days"]),
        min_history=int(h["min_history"]),
        quantile=float(h["quantile"]),
        assets=tuple(str(a) for a in cast(list[Any], h["assets"])),
        delay_h=int(h["entry_delay_hours"]),
        hold_h=int(h["hold_hours"]),
        cost=float(h["cost_per_leg"]),
    )
    want = StableConfig(
        STABLE_H3, "cien-2026-12-17a", 0, 2, 30, 365, 300, 0.8, ("BTC", "ETH"),
        ENTRY_DELAY_H[STABLE_H3], 168, 0.003,
    )  # fmt: skip
    if (
        c != want
        or str(h["side"]) != "long"
        or str(h["hit"]) != "mean_net_gt_0"
        or h.get("no_overlap") is not True
    ):
        raise ValueError(f"cien.json: aktywna hipoteza {name!r} niezgodna z implementacją (S20)")
    return c


def load_shadow() -> ShadowConfig:
    text = files("goatcash.signals").joinpath("config/cien.json").read_text("utf-8")
    return parse_shadow(cast(dict[str, Any], json.loads(text)))


def is_decision(cfg: RankingConfig, made_ms: int) -> bool:
    """Czy pełna godzina `made_ms` jest chwilą decyzji (dzień tygodnia i godzina UTC)."""
    at = cfg.weekday * DAY_MS + cfg.hour_utc * HOUR_MS
    return (made_ms - MONDAY_OFFSET_MS - at) % WEEK_MS == 0


@dataclass(frozen=True, slots=True)
class Pick:
    asset: str
    side: str  # long | short
    score: float  # zwrot z okna `lookback_h`


@dataclass(frozen=True, slots=True)
class ShadowDecision:
    hypothesis: str
    version: str
    made_ms: int
    hold_h: int
    cost: float  # koszt na stronę portfela (`cost_per_leg`)
    picks: tuple[Pick, ...]
    excluded: tuple[str, ...] = ()  # pary uniwersum bez pełnych świec w chwili decyzji
    delay_h: int = 0  # wejście po otwarciu świecy `delay_h` godzin po decyzji (H2: 1)
    model_id: int | None = None  # model miesiąca (H2, tabela `shadow_models`)

    @property
    def entry_ms(self) -> int:
        return self.made_ms + self.delay_h * HOUR_MS

    @property
    def due_ms(self) -> int:
        return self.entry_ms + self.hold_h * HOUR_MS


@dataclass(frozen=True, slots=True)
class Leg:
    asset: str
    side: str
    entry: float  # otwarcie pierwszej świecy okna
    exit: float  # zamknięcie ostatniej świecy okna
    ret: float


@dataclass(frozen=True, slots=True)
class StoredDecision:
    decision: ShadowDecision
    decision_id: int
    status: str  # open | hit | miss | void
    net: float | None
    legs: tuple[Leg, ...] = ()


def _full(bars: Sequence[Bar], start_ms: int, n: int) -> list[Bar] | None:
    """`n` kolejnych świec 1 h od `start_ms` (bez dziur) albo None."""
    window = [b for b in bars if start_ms <= b.ts_ms < start_ms + n * HOUR_MS]
    if len(window) != n or any(b.ts_ms != start_ms + i * HOUR_MS for i, b in enumerate(window)):
        return None
    return window


def score(cfg: RankingConfig, bars: Sequence[Bar], made_ms: int) -> float | None:
    """Zwrot z `lookback_h` godzin przed decyzją; None bez pełnych świec."""
    w = _full(bars, made_ms - (cfg.lookback_h + 1) * HOUR_MS, cfg.lookback_h + 1)
    if w is None or w[0].close <= 0:
        return None
    return w[-1].close / w[0].close - 1


def rank(
    cfg: RankingConfig, version: str, made_ms: int, bars: Mapping[str, Sequence[Bar]]
) -> ShadowDecision | None:
    """Decyzja H1 w chwili `made_ms` ze świec sprzed decyzji (świece od `made_ms` są
    ignorowane, więc nie ma zaglądania w przyszłość)."""
    if not is_decision(cfg, made_ms):
        raise ValueError("to nie jest chwila decyzji")
    past = {a: [b for b in bs if b.ts_ms + HOUR_MS <= made_ms] for a, bs in bars.items()}
    scores = {a: s for a, bs in past.items() if (s := score(cfg, bs, made_ms)) is not None}
    if len(scores) < cfg.long + cfg.short:
        return None
    order = sorted(scores, key=lambda a: (-scores[a], a))
    longs = order[: cfg.long]
    shorts = order[::-1][: cfg.short]  # ta sama kolejność od końca: nogi zawsze rozłączne
    picks = tuple(Pick(a, "long", scores[a]) for a in longs) + tuple(
        Pick(a, "short", scores[a]) for a in shorts
    )
    excluded = tuple(sorted(a for a in bars if a not in scores))
    return ShadowDecision(cfg.hypothesis, version, made_ms, cfg.hold_h, cfg.cost, picks, excluded)


def settle(
    d: ShadowDecision, bars: Mapping[str, Sequence[Bar]], now_ms: int
) -> tuple[str, float | None, tuple[Leg, ...]]:
    """`open` (za wcześnie albo czeka na świece), `void` (brak pełnych świec dobę po terminie)
    albo `hit` / `miss` z wynikiem po kosztach i zwrotami nóg."""
    legs: list[Leg] = []
    for p in d.picks:
        w = _full(bars.get(p.asset, ()), d.made_ms, d.hold_h)
        if w is None or w[0].open <= 0:
            return ("void", None, ()) if now_ms >= d.due_ms + VOID_AFTER_MS else ("open", None, ())
        legs.append(Leg(p.asset, p.side, w[0].open, w[-1].close, w[-1].close / w[0].open - 1))
    longs = [x.ret for x in legs if x.side == "long"]
    shorts = [x.ret for x in legs if x.side == "short"]
    net = sum(longs) / len(longs) - sum(shorts) / len(shorts) - 2 * d.cost
    return ("hit" if net > 0 else "miss"), net, tuple(legs)


@dataclass(frozen=True, slots=True)
class SprtState:
    status: str  # obserwacja | potwierdzona | odrzucona
    llr: float
    weeks: int  # rozliczone decyzje (void liczony jak pudło)
    hits: int
    void: int
    decided_ms: int | None  # decyzja, przy której test przekroczył granicę


def outcome(x: StoredDecision, now_ms: int) -> str:
    """Stan decyzji do testu: rozliczony albo `void`, gdy dobę po terminie nikt jej nie
    rozliczył (recenzja S16, W2: nierozliczona decyzja nie może zniknąć z testu)."""
    if x.status == "open" and now_ms >= x.decision.due_ms + VOID_AFTER_MS:
        return "void"
    return x.status


def sprt_state(
    sprt: Sprt, rows: Sequence[StoredDecision], *, now_ms: int, version: str
) -> SprtState:
    """Stan testu z decyzji tej wersji preregistracji (inna wersja = inna hipoteza; recenzja
    S16, D2) w kolejności chwil decyzji; pierwsze przekroczenie granicy jest ostateczne
    (dalsze decyzje są liczone w `weeks`, ale nie zmieniają stanu)."""
    s = 0.0
    status = "obserwacja"
    decided: int | None = None
    weeks = hits = void = 0
    mine = [x for x in rows if x.decision.version == version]
    for x in sorted(mine, key=lambda x: x.decision.made_ms):
        o = outcome(x, now_ms)
        if o == "open":
            continue
        weeks += 1
        hits += o == "hit"
        void += o == "void"
        if status != "obserwacja":
            continue
        s += sprt.hit_step if o == "hit" else sprt.miss_step
        if s >= sprt.upper:
            status, decided = "potwierdzona", x.decision.made_ms
        elif s <= sprt.lower:
            status, decided = "odrzucona", x.decision.made_ms
    return SprtState(status, s, weeks, hits, void, decided)


class ShadowStore(Protocol):
    def insert_decision(self, d: ShadowDecision, *, now_ms: int) -> bool: ...
    def decisions(self, hypothesis: str) -> list[StoredDecision]: ...
    def settle_decision(
        self, decision_id: int, status: str, net: float | None, legs: Sequence[Leg]
    ) -> None: ...


class BarSource(Protocol):
    def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]: ...


@dataclass
class ShadowRun:
    settled: int = 0
    void: int = 0
    recorded: bool = False
    skipped: list[str] = field(default_factory=lambda: [])  # pary bez pełnych świec
    state: SprtState | None = None


class ShadowJob:
    """Krok workera co godzinę: rozliczenie decyzji po terminie i zapis decyzji H1
    w godzinie decyzji (z ponowieniem w tej godzinie, gdy za mało par ma pełne świece)."""

    def __init__(
        self, cfg: ShadowConfig, store: ShadowStore, source: BarSource,
        assets: Sequence[str], *, quote: str,
    ) -> None:  # fmt: skip
        self.cfg = cfg
        self.store = store
        self.source = source
        self.assets = list(assets)
        self.quote = quote
        self._retry: tuple[int, int] | None = None  # (chwila decyzji, ostatnia próba)

    def retry_due(self, now_ms: int) -> bool:
        if self._retry is None:
            return False
        made, last = self._retry
        return now_ms - made < RETRY_UNTIL_MS and now_ms - last >= RETRY_EVERY_MS

    def _bars(self, since_ms: int, until_ms: int) -> dict[str, list[Bar]]:
        return {a: self.source.bars(a, self.quote, since_ms, until_ms) for a in self.assets}

    def settle(self, rows: Sequence[StoredDecision], now_ms: int, out: ShadowRun) -> None:
        for x in rows:
            d = x.decision
            if x.status != "open" or now_ms < d.due_ms:
                continue
            bars = {p.asset: self.source.bars(p.asset, self.quote, d.made_ms, d.due_ms)
                    for p in d.picks}  # fmt: skip
            status, net, legs = settle(d, bars, now_ms)
            if status == "open":
                continue
            self.store.settle_decision(x.decision_id, status, net, legs)
            if status == "void":
                out.void += 1
            else:
                out.settled += 1

    def run(self, now_ms: int) -> ShadowRun:
        out = ShadowRun()
        r = self.cfg.ranking
        if r is None:
            return out
        if self._retry is not None:
            # następne ponowienie najwcześniej za `RETRY_EVERY_MS`, także gdy niżej poleci
            # wyjątek (recenzja S18, W2: bez tego pętla workera ponawiała w każdym obrocie)
            self._retry = (self._retry[0], now_ms)
        try:  # błąd rozliczenia nie może zabrać zapisu decyzji (recenzja S16, D3)
            self.settle(self.store.decisions(r.hypothesis), now_ms, out)
        except Exception:
            _log.exception("tryb cienia: rozliczenie (ponowienie w następnej godzinie)")
        rows = self.store.decisions(r.hypothesis)
        out.state = sprt_state(self.cfg.sprt, rows, now_ms=now_ms, version=self.cfg.version)
        made = now_ms // HOUR_MS * HOUR_MS
        if not is_decision(r, made) or now_ms - made >= RETRY_UNTIL_MS:
            self._retry = None
            return out
        if out.state.status == "odrzucona" or any(x.decision.made_ms == made for x in rows):
            self._retry = None
            return out
        bars = self._bars(made - (r.lookback_h + 1) * HOUR_MS, made)
        out.skipped = [a for a in self.assets if score(r, bars[a], made) is None]
        late = any(not bs or bs[-1].ts_ms != made - HOUR_MS for bs in bars.values())
        if late and now_ms - made < FINAL_AFTER_MS:
            self._retry = (made, now_ms)  # świece spóźnione: czekamy (recenzja S16, W3)
            return out
        d = rank(r, self.cfg.version, made, bars)
        if d is None:
            self._retry = (made, now_ms)  # za mało par z pełnymi świecami: ponowienie
            return out
        out.recorded = self.store.insert_decision(d, now_ms=now_ms)
        self._retry = None
        return out


class InMemoryShadowStore:
    """Dziennik cienia w pamięci (testy): ten sam kontrakt co tabela `shadow_ledger`."""

    def __init__(self) -> None:
        self.rows: list[StoredDecision] = []

    def insert_decision(self, d: ShadowDecision, *, now_ms: int) -> bool:
        if not (d.made_ms <= now_ms < d.made_ms + HOUR_MS):
            raise ValueError("zapis poza godziną decyzji")
        if any(
            x.decision.hypothesis == d.hypothesis and x.decision.made_ms == d.made_ms
            for x in self.rows
        ):
            return False
        self.rows.append(StoredDecision(d, len(self.rows) + 1, "open", None))
        return True

    def decisions(self, hypothesis: str) -> list[StoredDecision]:
        return sorted(
            (x for x in self.rows if x.decision.hypothesis == hypothesis),
            key=lambda x: x.decision.made_ms,
        )

    def settle_decision(
        self, decision_id: int, status: str, net: float | None, legs: Sequence[Leg]
    ) -> None:
        i = decision_id - 1
        if self.rows[i].status != "open":
            raise ValueError("decyzja już rozliczona")
        self.rows[i] = replace(self.rows[i], status=status, net=net, legs=tuple(legs))
