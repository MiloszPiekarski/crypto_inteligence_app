"""Badanie rodziny na historii (Mózg AI, krok M3 c): od świec do porównania „z ML − bez ML”.

Kolejność (karta M3, decyzje M15, M17, M18, M23, M53):

1. skaner rodziny na świecach 1 min albo 1 h (M60; chwila decyzji = chwila poznania świecy,
   M44), etykieta zawsze na świecach 1 min;
2. etykieta potrójnej bariery w R po kosztach, epizody (jeden kandydat do rozliczenia);
3. cechy **archiwalne** `fm-1` (M15) w chwili decyzji (`features_asof` przez złączenie
   po `known_at_ms`);
4. trzy okna z embargiem (M17): trening zespołu → kalibracja (ACI, zgodność) → dowód;
5. w oknie dowodu: „bez ML” = wszystkie epizody rodziny, „z ML” = epizody z zgodnością
   zespołu ≥ `min_agree` i medianą prognozy > 0; dolna granica różnicy i obu średnich z
   `families_evidence` (Holm, M53); pokrycie przedziału 80% po ACI.

Wynik to słownik do raportu (bez decyzji o kartach: klasy dopiero na zamrożonym okresie,
jedna próba z wpisem w rejestrze, G20c).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.brain._impl.context import CONTEXT, Context, context_at
from goatcash.brain._impl.ensemble import EnsembleConfig, QuantileEnsemble
from goatcash.brain._impl.evidence import (
    MIN_BLOCKS,
    AdaptiveConformal,
    Decision,
    SubsetStat,
    difference_stat,
    holm_decisions,
    selected_stat,
    subset_stat,
    with_dependence,
)
from goatcash.brain._impl.labels import (
    Candidate,
    Costs,
    Entry,
    FundingRates,
    MinuteBars,
    label_episodes,
)
from goatcash.brain._impl.scanners import ScanParams, affordable, scan_all
from goatcash.brain._impl.windows import three_windows
from goatcash.features.api import MINUTE_FEATURES, compute_minute_features

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
ARCHIVAL = tuple(f.name for f in MINUTE_FEATURES if f.origin == "archival")
REGIME_FEATURE = "rv_240"
DAY_MS = 86_400_000
BLOCK_DAYS = 21  # zasada 12: bloki bootstrapu 2–4 tygodnie


@dataclass(frozen=True, slots=True)
class StudyConfig:
    family: str
    t_calib: int  # ms: początek okna kalibracji
    t_proof: int  # ms: początek okna dowodu
    embargo_ms: int
    perp: bool = True
    min_agree: int = 14
    costs: Costs = field(default_factory=Costs)
    entry_mode: Entry = "market"  # "limit": wejście zleceniem z limitem (M61)
    fill_minutes: int = 60
    ensemble: EnsembleConfig = field(default_factory=EnsembleConfig)
    scan_params: ScanParams = field(default_factory=ScanParams)
    # warunek ≥ MIN_BLOCKS bloków 21 dni w oknie dowodu (zasada 12); zamrożony okres (182 dni)
    # go nie spełni, więc tam 0, a zależność w czasie daje pomiar z okna treningu (M63)
    min_blocks: int = MIN_BLOCKS


def bootstrap_block(n: int, span_days: float) -> float:
    """Długość bloku bootstrapu stacjonarnego w epizodach całej serii: tyle, ile przypada
    średnio na BLOCK_DAYS dni okna (zasada 12), co najmniej 1."""
    return max(1.0, n * BLOCK_DAYS / max(span_days, 1.0))


def chosen_periods(decided: IntArray, chosen: npt.NDArray[np.bool_]) -> int:
    """Liczba różnych okresów BLOCK_DAYS dni (od pierwszej decyzji okna) z co najmniej jednym
    wybranym epizodem: miara rozłożenia „z ML” w czasie (M62, recenzja M62 P1)."""
    if not len(decided) or not chosen.any():
        return 0
    t0 = int(decided.min())
    return int(np.unique((decided[chosen] - t0) // (BLOCK_DAYS * DAY_MS)).size)


DEPENDENCE_DAYS = (21, 63, 126)  # okresy współczynnika wariancji (M63, diagnostyka)
# M63 (po recenzji M63, P1-a i P2-a): kowariancja wyników par epizodów odległych o h dni,
# h = 0..KERNEL_DAYS, z okna treningu i kalibracji (bez dowodu), zsumowana po parach dni okna
# dowodu; jackknife po JACKKNIFE_BLOCKS blokach okna estymacji daje stopnie swobody rozkładu t
# (Satterthwaite). Symulacja (reżimy AR(1) 21 i 60 dni, przełączane co 90 i 180 dni):
# walk-forward α = 0,005 → 0,3–0,7% fałszywych, zamrożony α = 0,05 → 4–6%; bloki 63–126 dni
# dawały do 5,7% i 11%.
KERNEL_DAYS = 182
TRUNCATIONS = (21, 63, 126, KERNEL_DAYS)  # obcięcia jądra (maksimum efektu schematu)
JACKKNIFE_BLOCKS = 10
MIN_ESTIMATION_DAYS = 7 * KERNEL_DAYS  # okno estymacji: co najmniej 7 szerokości jądra
MIN_REGIME_SHARE = 0.1  # reżim z co najmniej 10% wybranych liczy się do granicy „z ML”


def lag_products(a: FloatArray, b: FloatArray, lags: int) -> FloatArray:
    """Σ_d a_d · b_{d+h} dla h = 0..lags (krótsza seria uzupełniona zerami)."""
    full = np.correlate(b, a, mode="full")
    out = np.zeros(lags + 1)
    got = full[a.size - 1 : a.size + lags]
    out[: got.size] = got
    return out


def kernel_gamma(day: IntArray, y: FloatArray, n_days: int) -> tuple[FloatArray, float] | None:
    """Kowariancja gamma(h) wyników dwóch różnych epizodów odległych o h dni (h = 0: ten sam dzień)
    i wariancja σ² pojedynczego wyniku: gamma(0) = (Σ_d e_d² − Σ_i r_i²) / Σ_d C_d(C_d − 1),
    gamma(h) = Σ_d e_d e_{d+h} / Σ_d C_d C_{d+h}, gdzie r_i = y_i − m, e_d = Σ r_i dnia d, C_d =
    liczba epizodów dnia d. Reszty wokół średniej okna zaniżają każdą kowariancję o wariancję
    tej średniej (recenzja M63: 0,7–0,87 prawdziwej), więc dodajemy jej oszacowanie
    V = (n σ² + Σ_par gamma) / n² w trzech przybliżeniach (gamma poza KERNEL_DAYS = 0). None przy
    stałych wynikach albo braku par."""
    n = int(y.size)
    if n < 2:  # noqa: PLR2004
        return None
    m = float(y.mean())
    r = y - m
    r2 = float((r**2).sum())
    if r2 <= 0:
        return None
    e = np.bincount(day, weights=r, minlength=n_days).astype(float)
    c = np.bincount(day, minlength=n_days).astype(float)
    ee = lag_products(e, e, KERNEL_DAYS)
    cc = lag_products(c, c, KERNEL_DAYS)
    same = float((c * (c - 1)).sum())
    if same <= 0 and cc[1:].sum() <= 0:
        return None
    raw = np.zeros(KERNEL_DAYS + 1)
    raw[0] = (ee[0] - r2) / same if same > 0 else 0.0
    raw[1:] = ee[1:] / np.maximum(cc[1:], 1.0)
    s2 = r2 / n
    gamma = raw.copy()
    for _ in range(3):
        pairs = gamma[0] * same + 2.0 * float((gamma[1:] * cc[1:]).sum())
        gamma = raw + (n * s2 + pairs) / n**2
    return gamma, s2


def _design(gamma: FloatArray, s2: float, counts: FloatArray) -> float:
    """Efekt schematu z jądra obciętego na każdej z TRUNCATIONS (maksimum): krótkie obcięcia
    są stabilne, długie chwytają długą pamięć; sam ujemny szum kowariancji przy dużych
    opóźnieniach nie zbija efektu do 1."""
    n = float(counts.sum())
    if n <= 0 or s2 <= 0:
        return 1.0
    cc = lag_products(counts, counts, KERNEL_DAYS)
    terms = gamma * cc
    terms[0] = gamma[0] * float((counts * (counts - 1)).sum())
    best = 1.0
    for lags in TRUNCATIONS:
        extra = terms[0] + 2.0 * float(terms[1 : lags + 1].sum())
        best = max(best, 1.0 + extra / (n * s2))
    return best


@dataclass(frozen=True, slots=True)
class Dependence:
    """Zależność w czasie z okna estymacji (trening i kalibracja): jądro gamma(h) i jego wersje
    z jackknife (bez kolejnych bloków okna)."""

    gamma: FloatArray
    s2: float
    jack: tuple[tuple[FloatArray, float], ...]

    def design_effect(self, counts: FloatArray) -> float:
        """Efekt schematu dla liczności dziennych `counts` (okno dowodu): Var(Σ y) / (n σ²)
        z jądra, co najmniej 1. Liczności z okna dowodu, więc inna gęstość niż w treningu
        (np. rzadkie „z ML”) jest uwzględniona."""
        return _design(self.gamma, self.s2, counts)

    def df(self, counts: FloatArray) -> int:
        """Stopnie swobody rozkładu t (Satterthwaite): 2·deff² / wariancja jackknife deff,
        w przedziale [2, 3·JACKKNIFE_BLOCKS]."""
        d = self.design_effect(counts)
        ds = np.array([_design(g, s, counts) for g, s in self.jack])
        k = ds.size
        if k < 2:  # noqa: PLR2004 (bez jackknife: górna granica)
            return 3 * JACKKNIFE_BLOCKS
        var = (k - 1) / k * float(((ds - ds.mean()) ** 2).sum())
        top = 3 * JACKKNIFE_BLOCKS
        if var <= 0:
            return top
        return int(min(max(2.0 * d * d / var, 2.0), top))


def measure_dependence(decided: IntArray, y: FloatArray) -> Dependence | None:
    """Jądro zależności z okna estymacji (M63); None, gdy okno krótsze niż
    MIN_ESTIMATION_DAYS albo jądra nie da się policzyć (wtedy żaden podzbiór nie ma „dość
    danych”)."""
    if len(y) < 2:  # noqa: PLR2004
        return None
    day = (decided - int(decided.min())) // DAY_MS
    n_days = int(day.max()) + 1
    if n_days < MIN_ESTIMATION_DAYS:
        return None
    full = kernel_gamma(day, y, n_days)
    if full is None:
        return None
    edges = np.linspace(0, n_days, JACKKNIFE_BLOCKS + 1).astype(np.int64)
    jack: list[tuple[FloatArray, float]] = []
    for j in range(JACKKNIFE_BLOCKS):
        keep = (day < edges[j]) | (day >= edges[j + 1])
        got = kernel_gamma(day[keep], y[keep], n_days)
        if got is None:
            return None
        jack.append(got)
    return Dependence(full[0], full[1], tuple(jack))


def day_counts(decided: IntArray, t0: int, n_days: int) -> FloatArray:
    """Liczba epizodów w kolejnych dniach od `t0`."""
    return np.bincount((decided - t0) // DAY_MS, minlength=n_days).astype(float)


def day_counts_of(decided: IntArray) -> FloatArray:
    """Liczby dzienne od pierwszej decyzji (całe okno)."""
    t0 = int(decided.min())
    return day_counts(decided, t0, int((int(decided.max()) - t0) // DAY_MS) + 1)


@dataclass(frozen=True, slots=True)
class DependenceModel:
    """Jądro całości i jądra w tercylach reżimu zmienności z okna treningu (recenzja M63,
    P1-b: model może wybierać okresy, w których wspólny reżim waży więcej)."""

    overall: Dependence
    by_regime: dict[str, Dependence]


def dependence_floors(
    model: DependenceModel | None,
    decided: IntArray,
    base: FloatArray,
    chosen: npt.NDArray[np.bool_],
    regime: npt.NDArray[np.str_],
) -> tuple[dict[str, float], dict[str, int]]:
    """Dolne granice odchylenia średniej (M63) i stopnie swobody dla „bez ML”, „z ML”
    i różnicy: klasyczne odchylenie razy √(efekt schematu) z liczności dziennych okna dowodu.
    Dla „z ML” i różnicy efekt to maksimum z jądra całości i jąder reżimów, w których jest
    ≥ MIN_REGIME_SHARE wybranych (stopnie swobody: najmniejsze z użytych). Różnica „wybrane −
    wszystkie” (wybrane ⊂ wszystkie) ma klasyczną wariancję s²_w (1/n_w − 1/n). Bez pomiaru:
    zera i df = 0 (za mało danych)."""
    keys = ("bez ML", "z ML", "z ML − bez ML")
    if model is None or base.size < 2:  # noqa: PLR2004
        return dict.fromkeys(keys, 0.0), dict.fromkeys(keys, 0)
    n = base.size
    t0 = int(decided.min())
    n_days = int((int(decided.max()) - t0) // DAY_MS) + 1
    all_counts = day_counts(decided, t0, n_days)
    floors = {
        "bez ML": float(base.std(ddof=1))
        / math.sqrt(n)
        * math.sqrt(model.overall.design_effect(all_counts))
    }
    dfs = {"bez ML": model.overall.df(all_counts)}
    n_c = int(chosen.sum())
    if n_c < 2:  # noqa: PLR2004
        floors["z ML"] = floors["z ML − bez ML"] = 0.0
        dfs["z ML"] = dfs["z ML − bez ML"] = 0
        return floors, dfs
    counts = day_counts(decided[chosen], t0, n_days)
    used = [model.overall]
    labels, freq = np.unique(regime[chosen], return_counts=True)
    for label, k in zip(labels.tolist(), freq.tolist(), strict=True):
        dep = model.by_regime.get(str(label))
        if k >= MIN_REGIME_SHARE * n_c and dep is not None:
            used.append(dep)
    deff = max(d.design_effect(counts) for d in used)
    df = min(d.df(counts) for d in used)
    s = float(base[chosen].std(ddof=1))
    floors["z ML"] = s / math.sqrt(n_c) * math.sqrt(deff)
    floors["z ML − bez ML"] = s * math.sqrt(max(1.0 / n_c - 1.0 / n, 0.0)) * math.sqrt(deff)
    dfs["z ML"] = dfs["z ML − bez ML"] = df
    return floors, dfs


def measure_model(
    decided: IntArray, y: FloatArray, regime: npt.NDArray[np.str_]
) -> DependenceModel | None:
    """Jądro całości (None = za mało danych) i jądra tercyli reżimu, które da się policzyć."""
    overall = measure_dependence(decided, y)
    if overall is None:
        return None
    by_regime: dict[str, Dependence] = {}
    for label in ("niska", "średnia", "wysoka"):
        mask = regime == label
        dep = measure_dependence(decided[mask], y[mask]) if mask.sum() >= 2 else None  # noqa: PLR2004
        if dep is not None:
            by_regime[label] = dep
    return DependenceModel(overall, by_regime)


def years_positive(by_year: dict[str, dict[str, float]], min_n: int = 30) -> dict[str, bool]:
    """Zasada 12 („decyzja opiera się na najgorszym roku”) i recenzja M63 P1-a: w każdym roku
    kalendarzowym okna dowodu z co najmniej `min_n` epizodami podzbioru średnia podzbioru > 0
    (różnica: średnia wybranych > średnia wszystkich). Warunek bez założeń o modelu zależności,
    przeciw długim reżimom."""
    ok = {"bez ML": True, "z ML": True, "z ML − bez ML": True}
    for row in by_year.values():
        if row["n"] >= min_n and row["sum_r"] <= 0:
            ok["bez ML"] = False
        if row["n_ml"] >= min_n:
            mean_ml = row["sum_r_ml"] / row["n_ml"]
            if mean_ml <= 0:
                ok["z ML"] = False
            if mean_ml <= row["sum_r"] / row["n"]:
                ok["z ML − bez ML"] = False
    return ok


def variance_ratio(decided: IntArray, y: FloatArray, days: int) -> float | None:
    """Współczynnik wariancji średniej (M63): wariancja sum okresów `days` dni wokół średniej
    względem wariancji przy niezależnych epizodach, Σ_k (S_k − m·C_k)² / Σ_i (y_i − m)².
    Około 1: brak zależności w czasie; > 1: wyniki w tym samym okresie są skorelowane (wspólny
    reżim), więc niezależny bootstrap krótkich bloków zaniża odchylenie średniej. None przy
    mniej niż 10 okresach z epizodami albo stałych wynikach."""
    if len(y) < 2:  # noqa: PLR2004
        return None
    period = (decided - int(decided.min())) // (days * DAY_MS)
    counts = np.bincount(period).astype(float)
    sums = np.bincount(period, weights=y)
    if int((counts > 0).sum()) < 10:  # noqa: PLR2004
        return None
    m = float(y.mean())
    den = float(((y - m) ** 2).sum())
    if den <= 0:
        return None
    return float(((sums - m * counts) ** 2).sum()) / den


def _year(ms: int) -> int:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).year


WARMUP = 1_441  # najdłuższe okno cech (1440 minut) + zwrot 1 min


def features_at(
    frame: pl.DataFrame, decided_ms: Sequence[int], chunk: int = 200_000
) -> pl.DataFrame:
    """Cechy archiwalne `fm-1` w chwilach decyzji (ostatni wiersz z `known_at_ms` ≤ decyzja),
    liczone partiami z rozgrzewką `WARMUP` minut: lata minut bez macierzy wszystkich cech
    w pamięci. Wynik w kolejności `decided_ms`, kolumna `i` = indeks decyzji."""
    cols = ("ts_ms", "open", "high", "low", "close", "volume", "known_at_ms")
    base = frame.select(cols)
    decisions = pl.DataFrame({"decided_ms": list(decided_ms)}, schema={"decided_ms": pl.Int64})
    decisions = decisions.with_row_index("i").sort("decided_ms")
    parts: list[pl.DataFrame] = []
    n = base.height
    for start in range(0, n, chunk):
        lo = max(0, start - WARMUP)
        feats = compute_minute_features(base.slice(lo, start + chunk - lo)).slice(start - lo)
        if feats.height == 0:
            continue
        first, last = int(feats["known_at_ms"].min()), int(feats["known_at_ms"].max())  # pyright: ignore[reportArgumentType]
        upper = last if start + chunk >= n else int(base["known_at_ms"][start + chunk])
        mine = decisions.filter(
            (pl.col("decided_ms") >= first) & (pl.col("decided_ms") < upper)
            if start + chunk < n
            else pl.col("decided_ms") >= first
        )
        if mine.height:
            parts.append(
                mine.join_asof(
                    feats.select("known_at_ms", *ARCHIVAL).sort("known_at_ms"),
                    left_on="decided_ms",
                    right_on="known_at_ms",
                    strategy="backward",
                )
            )
    if not parts:
        return decisions.with_columns(*(pl.lit(None, pl.Float64).alias(a) for a in ARCHIVAL))
    return pl.concat(parts).sort("i")


@dataclass(frozen=True, slots=True)
class FamilyEpisodes:
    """Epizody jednej rodziny gotowe do oceny: cechy archiwalne w chwili decyzji, wynik
    w R po kosztach, sam koszt w R (prowizja i poślizg, bez fundingu), chwile decyzji
    i poznania etykiety (rosnąco po decyzji)."""

    x: FloatArray
    y: FloatArray
    cost: FloatArray
    decided: IntArray
    known: IntArray
    candidates_raw: int
    candidates: int
    pairs: int = 1


def minute_bars(frame: pl.DataFrame) -> MinuteBars:
    """Świece 1 min (posortowane po `ts_ms`) dla etykiet."""
    return MinuteBars(
        frame["ts_ms"].to_numpy().astype(np.int64),
        frame["open"].to_numpy().astype(np.float64),
        frame["high"].to_numpy().astype(np.float64),
        frame["low"].to_numpy().astype(np.float64),
        frame["close"].to_numpy().astype(np.float64),
    )


def funding_rates(funding: pl.DataFrame | None) -> FundingRates | None:
    if funding is None or not funding.height:
        return None
    return FundingRates(
        funding["ts_ms"].to_numpy().astype(np.int64),
        funding["value"].to_numpy().astype(np.float64),
    )


def family_episodes(
    candles: pl.DataFrame,
    cfg: StudyConfig,
    funding: pl.DataFrame | None = None,
    candidates: Sequence[Candidate] | None = None,
    context: Context | None = None,
) -> FamilyEpisodes:
    """Kroki 1–3: skaner (albo gotowi kandydaci `scan_all`), próg kosztu M57, epizody
    z etykietami i cechy archiwalne w chwili decyzji (`fm-1`, z `context` także `fc-1`
    za nimi, decyzja M64)."""
    frame = candles.sort("ts_ms")
    bars = minute_bars(frame)
    found = (
        candidates
        if candidates is not None
        else scan_all(frame, perp=cfg.perp, funding=funding, params=cfg.scan_params)
    )
    raw = [c for c in found if c.family == cfg.family]
    cands = [c for c in raw if affordable(c, cfg.scan_params)]
    rates = funding_rates(funding) if cfg.perp else None
    eps = label_episodes(
        bars,
        cands,
        cfg.costs,
        rates,
        entry_mode=cfg.entry_mode,
        fill_minutes=cfg.fill_minutes,
        exits=cfg.scan_params.exits,
    )
    if not eps:
        empty = np.zeros(0, dtype=np.int64)
        return FamilyEpisodes(
            np.zeros((0, len(ARCHIVAL) + (len(CONTEXT) if context is not None else 0))),
            np.zeros(0),
            np.zeros(0),
            empty,
            empty.copy(),
            len(raw),
            len(cands),
        )
    decided = [c.decided_ms for c, _ in eps]
    x = features_at(frame, decided).select(ARCHIVAL).to_numpy().astype(np.float64)
    if context is not None:
        x = np.hstack([x, context_at(frame, decided, context)])
    return FamilyEpisodes(
        x,
        np.array([lab.r_net for _, lab in eps], dtype=np.float64),
        np.array([lab.cost_r for _, lab in eps], dtype=np.float64),
        np.array([c.decided_ms for c, _ in eps], dtype=np.int64),
        np.array([lab.known_ms for _, lab in eps], dtype=np.int64),
        len(raw),
        len(cands),
    )


def pool_episodes(parts: Sequence[FamilyEpisodes]) -> FamilyEpisodes:
    """Epizody wielu par jednej rodziny w jednym zbiorze, rosnąco po chwili decyzji
    (sortowanie stabilne; bloki bootstrapu w dowodzie idą po czasie, nie po parach).
    Okna liczone potem na wspólnym kalendarzu: trening żadnej pary nie widzi okresu dowodu
    innej (ruchy rynku są wspólne dla par)."""
    if not parts:
        raise ValueError("brak par do połączenia")
    x = np.concatenate([p.x for p in parts], axis=0)
    decided = np.concatenate([p.decided for p in parts])
    order = np.argsort(decided, kind="stable")
    return FamilyEpisodes(
        x[order],
        np.concatenate([p.y for p in parts])[order],
        np.concatenate([p.cost for p in parts])[order],
        decided[order],
        np.concatenate([p.known for p in parts])[order],
        sum(p.candidates_raw for p in parts),
        sum(p.candidates for p in parts),
        sum(p.pairs for p in parts),
    )


def study_family(
    candles: pl.DataFrame,
    cfg: StudyConfig,
    funding: pl.DataFrame | None = None,
    candidates: Sequence[Candidate] | None = None,
    context: Context | None = None,
) -> dict[str, Any]:
    """`candles`: ts_ms, open, high, low, close, volume, known_at_ms (jedna para);
    `candidates`: wynik `scan_all` (przed progiem kosztu M57, próg stosowany tutaj)."""
    return evaluate_episodes(family_episodes(candles, cfg, funding, candidates, context), cfg)


def proof_stats(
    base: FloatArray, chosen: npt.NDArray[np.bool_], proof_dec: IntArray, mb: int
) -> tuple[list[SubsetStat], float, int | None]:
    """Podzbiory okna dowodu przed poprawką zależności: „bez ML”, „z ML” i różnica (blok
    bootstrapu, liczba okresów 21 dni z wybranymi)."""
    span_days = max((int(proof_dec.max()) - int(proof_dec.min())) / DAY_MS, 1.0)
    block = bootstrap_block(base.size, span_days)
    # rozłożenie wybranych w czasie: ≥ MIN_BLOCKS okresów 21 dni w walk-forward; w zamrożonym
    # okresie (ok. 9 okresów) ≥ 70% okresów okna z epizodami (recenzja M63, P1-c)
    windows21 = chosen_periods(proof_dec, np.ones(proof_dec.size, dtype=bool))
    need = mb if mb > 0 else math.ceil(0.7 * windows21)
    stats = [subset_stat("bez ML", base.tolist(), block=block, min_blocks=mb)]
    ml_periods = None
    if chosen.any():
        ml_periods = chosen_periods(proof_dec, chosen)
        values, picks = base.tolist(), chosen.tolist()
        stats.append(
            selected_stat(
                "z ML",
                values,
                picks,
                periods=ml_periods,
                block=block,
                min_blocks=mb,
                min_periods=need,
            )
        )
        stats.append(
            difference_stat(
                "z ML − bez ML",
                values,
                picks,
                block=block,
                min_blocks=mb,
                periods=ml_periods,
                min_periods=need,
            )
        )
    return stats, block, ml_periods


def evaluate_episodes(ep: FamilyEpisodes, cfg: StudyConfig) -> dict[str, Any]:
    """Kroki 4–5: trzy okna z embargiem, zespół, ACI, podzbiory w oknie dowodu."""
    out: dict[str, Any] = {
        "family": cfg.family,
        "candidates_raw": ep.candidates_raw,
        "candidates": ep.candidates,
        "episodes": len(ep.y),
    }
    if ep.pairs > 1:
        out["pairs"] = ep.pairs
    if not len(ep.y):
        return {**out, "status": "brak epizodów"}
    x, y, dec, known = ep.x, ep.y, ep.decided, ep.known
    w = three_windows(dec, known, cfg.t_calib, cfg.t_proof, cfg.embargo_ms)
    out.update(train=len(w.train), calib=len(w.calib), proof=len(w.proof))
    if len(w.train) < 200 or len(w.calib) < 50 or len(w.proof) < 50:  # noqa: PLR2004
        return {**out, "status": "za mało epizodów w oknach"}
    periods = np.array(
        [
            _year(int(t)) * 100 + datetime.fromtimestamp(t / 1000, tz=UTC).month
            for t in dec[w.train]
        ],
        dtype=np.int64,
    )
    model = QuantileEnsemble(cfg.ensemble).fit(x[w.train], y[w.train], periods)
    # kalibracja: ACI na przedziale 10–90% zespołu (cel pokrycia 80%)
    cal = model.predict(x[w.calib])
    lo_c, _, hi_c = cal.band()
    aci = AdaptiveConformal(alpha=0.2)
    aci.calibrate(lo_c.tolist(), hi_c.tolist(), y[w.calib].tolist())
    # dowód: rozliczenia w kolejności czasu, ACI tylko na rozliczonych wynikach
    proof = model.predict(x[w.proof])
    lo_p, med_p, hi_p = proof.band()
    order = np.argsort(dec[w.proof], kind="stable")
    hit_of = np.zeros(len(w.proof), dtype=bool)
    for k in order:
        hit_of[k] = aci.settle(float(lo_p[k]), float(hi_p[k]), float(y[w.proof][k]))
    hits = hit_of.tolist()
    # reżim zmienności: tercyle `rv_240` z okna treningu (bez zaglądania w dowód)
    rv = ARCHIVAL.index(REGIME_FEATURE)
    regime = regime_labels(x[w.train][:, rv], x[w.proof][:, rv])
    agree = proof.agreement()
    chosen = (agree >= cfg.min_agree) & (med_p > 0)
    base = y[w.proof]
    # blok bootstrapu: epizody z 3 tygodni (zasada 12), co najmniej 1; „z ML” i różnica z prób
    # pełnej serii (bloki w czasie kalendarza), „z ML” dodatkowo z warunkiem rozłożenia
    # w czasie: ≥ MIN_BLOCKS różnych okresów 21 dni z wybranymi (M62, recenzja M62 P1)
    proof_dec = dec[w.proof]
    stats, block, ml_periods = proof_stats(base, chosen, proof_dec, cfg.min_blocks)
    by_year: dict[str, dict[str, float]] = {}
    by_regime: dict[str, dict[str, float]] = {}
    for t, r, c, h, g in zip(dec[w.proof], base, chosen, hit_of, regime, strict=True):
        for table, key in ((by_year, str(_year(int(t)))), (by_regime, str(g))):
            row = table.setdefault(
                key, {"n": 0, "sum_r": 0.0, "n_ml": 0, "sum_r_ml": 0.0, "covered": 0}
            )
            row["n"] += 1
            row["sum_r"] += float(r)
            row["covered"] += int(h)
            if c:
                row["n_ml"] += 1
                row["sum_r_ml"] += float(r)
    # M63: zależność w czasie z okna treningu i kalibracji (bez zaglądania w dowód) jako dolna
    # granica odchylenia i rozkład t; bez pomiaru żaden podzbiór nie ma „dość danych”;
    # do tego dodatni wynik w każdym roku okna dowodu (zasada 12, recenzja M63 P1-a)
    est = np.sort(np.concatenate([w.train, w.calib]))
    est_regime = regime_labels(x[w.train][:, rv], x[est][:, rv])
    model_dep = measure_model(dec[est], y[est], est_regime)
    floors, dfs = dependence_floors(model_dep, proof_dec, base, chosen, regime)
    years_ok = years_positive(by_year)
    stats = [
        with_dependence(
            replace(s, enough=s.enough and years_ok[s.key]), floor_sd=floors[s.key], df=dfs[s.key]
        )
        for s in stats
    ]
    return {
        **out,
        "status": "ok",
        "block": round(block, 2),
        # zależność w czasie z okna treningu (bez zaglądania w dowód), M63
        "dependence": {
            **{
                f"vr_{d}": _round_or_none(variance_ratio(dec[w.train], y[w.train], d))
                for d in DEPENDENCE_DAYS
            },
            **(
                {
                    "deff": round(model_dep.overall.design_effect(day_counts_of(proof_dec)), 3),
                    "df": dfs["bez ML"],
                    "regimes": sorted(model_dep.by_regime),
                }
                if model_dep is not None
                else {}
            ),
        },
        "years_ok": years_ok,
        **({"ml_periods": ml_periods} if ml_periods is not None else {}),
        # BA-14: te same transakcje z podwojoną prowizją i poślizgiem; nie wpływa na decyzję
        "costs_x2": {
            key: round(float(np.mean((base - ep.cost[w.proof])[mask])), 4)
            for key, mask in (("bez ML", np.ones(len(base), dtype=bool)), ("z ML", chosen))
            if mask.any()
        },
        "coverage_80": round(float(np.mean(hits)), 4),
        # podzbiory z decyzją Holma w obrębie tej rodziny i pary; `cli` liczy jeden Holm
        # krokowy na wszystkie podzbiory przebiegu i nadpisuje `decision`
        "subsets": [
            {"stat": stat_dict(d.stat), "decision": decision_dict(d)} for d in holm_decisions(stats)
        ],
        "years": _rounded(by_year),
        "regimes": _rounded(by_regime),
    }


def _round_or_none(v: float | None) -> float | None:
    return None if v is None else round(v, 3)


def regime_labels(train_rv: FloatArray, proof_rv: FloatArray) -> npt.NDArray[np.str_]:
    """Reżim zmienności okna dowodu z tercyli okna **treningu** (granice nie zależą od
    dowodu; recenzja G20c, Ś7)."""
    cuts = np.nanquantile(train_rv, [1 / 3, 2 / 3])
    out: npt.NDArray[np.str_] = np.where(
        np.isnan(proof_rv),
        "brak",
        np.where(proof_rv <= cuts[0], "niska", np.where(proof_rv <= cuts[1], "średnia", "wysoka")),
    )
    return out


def stat_dict(st: SubsetStat) -> dict[str, Any]:
    return {
        "key": st.key,
        "n": st.n,
        "mean": st.mean,
        "sd": st.sd,
        "skew": st.skew,
        "enough": st.enough,
        "df": st.df,
    }


def stat_from_dict(d: dict[str, Any]) -> SubsetStat:
    # bez `df` (raport sprzed M63) = błąd, nie cichy rozkład normalny (recenzja M63, P3)
    return SubsetStat(d["key"], d["n"], d["mean"], d["sd"], d["skew"], d["enough"], int(d["df"]))


def decision_dict(d: Decision) -> dict[str, Any]:
    return {
        "p": d.p_value,
        "level": d.level,
        "rejected": d.rejected,
        "lower_r": None if math.isnan(d.lower_r) else d.lower_r,
    }


def _rounded(table: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """Wiersze tabeli z pokryciem warunkowym (zasada 7: w każdym roku i koszyku wahań)."""
    out: dict[str, dict[str, float]] = {}
    for key, row in sorted(table.items()):
        out[key] = {k: round(v, 4) for k, v in row.items()}
        out[key]["coverage_80"] = round(row["covered"] / row["n"], 4) if row["n"] else 0.0
    return out
