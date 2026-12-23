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
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl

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


DEPENDENCE_DAYS = (21, 63)  # okresy współczynnika wariancji (M63, diagnostyka)
# M63: horyzonty korelacji wewnątrz okresów (symulacja: z 63 dniami samymi fałszywe „tak”
# 2–4× ponad α przy dryfie reżimu ~21 dni; maksimum z 63, 91 i 126 dni trzyma poziom)
DEPENDENCE_HORIZONS = (63, 91, 126)
MIN_DEPENDENCE_PERIODS = 10  # okresów najdłuższego horyzontu w oknie treningu


@dataclass(frozen=True, slots=True)
class Dependence:
    """Korelacja wyników wewnątrz okresów każdego horyzontu, zmierzona na oknie treningu."""

    rho: dict[int, float]
    periods: int  # okresy najdłuższego horyzontu z epizodami (stopnie swobody = periods − 1)

    @property
    def df(self) -> int:
        return self.periods - 1

    def design_effect(self, decided: IntArray) -> float:
        """Efekt schematu dla epizodów `decided` (okno dowodu): max po horyzontach
        z 1 + rho_H (Σ_k C_k² / n − 1), C_k = liczba epizodów w k-tym okresie H dni; co najmniej
        1. Liczności z okna dowodu, więc inna gęstość epizodów niż w treningu (np. rzadkie
        „z ML”) jest uwzględniona."""
        n = len(decided)
        if not n:
            return 1.0
        t0 = int(decided.min())
        best = 1.0
        for days, rho in self.rho.items():
            counts = np.bincount((decided - t0) // (days * DAY_MS)).astype(float)
            best = max(best, 1.0 + rho * (float((counts**2).sum()) / n - 1.0))
        return best


def intra_correlation(decided: IntArray, y: FloatArray, days: int) -> tuple[float, int] | None:
    """Korelacja wyników wewnątrz okresów `days` dni (estymator momentów z modelu efektu
    losowego okresu): rho = (Σ_k (S_k − m·C_k)² − Σ_i (y_i − m)²) / (σ² Σ_k C_k (C_k − 1)),
    σ² = Σ_i (y_i − m)² / n. Zwraca (rho, liczba okresów z epizodami); None przy mniej niż
    MIN_DEPENDENCE_PERIODS okresach albo stałych wynikach."""
    if len(y) < 2:  # noqa: PLR2004
        return None
    period = (decided - int(decided.min())) // (days * DAY_MS)
    counts = np.bincount(period).astype(float)
    sums = np.bincount(period, weights=y)
    k = int((counts > 0).sum())
    if k < MIN_DEPENDENCE_PERIODS:
        return None
    m = float(y.mean())
    resid = float(((y - m) ** 2).sum())
    pairs = float((counts * (counts - 1)).sum())
    if resid <= 0 or pairs <= 0:
        return None
    num = float(((sums - m * counts) ** 2).sum())
    return (num - resid) / (resid / len(y) * pairs), k


def measure_dependence(decided: IntArray, y: FloatArray) -> Dependence | None:
    """Zależność w czasie z okna treningu (M63); None, gdy któregoś horyzontu nie da się
    zmierzyć (wtedy żaden podzbiór nie ma „dość danych”)."""
    rho: dict[int, float] = {}
    periods = 0
    for days in DEPENDENCE_HORIZONS:
        got = intra_correlation(decided, y, days)
        if got is None:
            return None
        rho[days] = got[0]
        periods = got[1]  # ostatni = najdłuższy horyzont, najmniej okresów
    return Dependence(rho, periods)


def dependence_floors(
    dep: Dependence | None,
    decided: IntArray,
    base: FloatArray,
    chosen: npt.NDArray[np.bool_],
) -> tuple[dict[str, float], int]:
    """Dolne granice odchylenia średniej (M63) dla „bez ML”, „z ML” i różnicy: klasyczne
    odchylenie razy √(efekt schematu) z liczności okna dowodu; różnica „wybrane − wszystkie”
    (wybrane ⊂ wszystkie) ma klasyczną wariancję s²_w (1/n_w − 1/n). Bez pomiaru zależności:
    zera i df = 0 (za mało danych)."""
    if dep is None or base.size < 2:  # noqa: PLR2004
        return {"bez ML": 0.0, "z ML": 0.0, "z ML − bez ML": 0.0}, 0
    n = base.size
    floors = {
        "bez ML": float(base.std(ddof=1)) / math.sqrt(n) * math.sqrt(dep.design_effect(decided))
    }
    n_c = int(chosen.sum())
    if n_c > 1:
        picked = base[chosen]
        deff = math.sqrt(dep.design_effect(decided[chosen]))
        s = float(picked.std(ddof=1))
        floors["z ML"] = s / math.sqrt(n_c) * deff
        floors["z ML − bez ML"] = s * math.sqrt(max(1.0 / n_c - 1.0 / n, 0.0)) * deff
    else:
        floors["z ML"] = floors["z ML − bez ML"] = 0.0
    return floors, dep.df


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
    w R po kosztach, chwile decyzji i poznania etykiety (rosnąco po decyzji)."""

    x: FloatArray
    y: FloatArray
    decided: IntArray
    known: IntArray
    candidates_raw: int
    candidates: int
    pairs: int = 1


def family_episodes(
    candles: pl.DataFrame,
    cfg: StudyConfig,
    funding: pl.DataFrame | None = None,
    candidates: Sequence[Candidate] | None = None,
) -> FamilyEpisodes:
    """Kroki 1–3: skaner (albo gotowi kandydaci `scan_all`), próg kosztu M57, epizody
    z etykietami i cechy archiwalne w chwili decyzji."""
    frame = candles.sort("ts_ms")
    bars = MinuteBars(
        frame["ts_ms"].to_numpy().astype(np.int64),
        frame["open"].to_numpy().astype(np.float64),
        frame["high"].to_numpy().astype(np.float64),
        frame["low"].to_numpy().astype(np.float64),
        frame["close"].to_numpy().astype(np.float64),
    )
    found = (
        candidates
        if candidates is not None
        else scan_all(frame, perp=cfg.perp, funding=funding, params=cfg.scan_params)
    )
    raw = [c for c in found if c.family == cfg.family]
    cands = [c for c in raw if affordable(c, cfg.scan_params)]
    rates = (
        FundingRates(
            funding["ts_ms"].to_numpy().astype(np.int64),
            funding["value"].to_numpy().astype(np.float64),
        )
        if cfg.perp and funding is not None and funding.height
        else None
    )
    eps = label_episodes(
        bars, cands, cfg.costs, rates, entry_mode=cfg.entry_mode, fill_minutes=cfg.fill_minutes
    )
    if not eps:
        empty = np.zeros(0, dtype=np.int64)
        return FamilyEpisodes(
            np.zeros((0, len(ARCHIVAL))), np.zeros(0), empty, empty.copy(), len(raw), len(cands)
        )
    joined = features_at(frame, [c.decided_ms for c, _ in eps])
    return FamilyEpisodes(
        joined.select(ARCHIVAL).to_numpy().astype(np.float64),
        np.array([lab.r_net for _, lab in eps], dtype=np.float64),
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
) -> dict[str, Any]:
    """`candles`: ts_ms, open, high, low, close, volume, known_at_ms (jedna para);
    `candidates`: wynik `scan_all` (przed progiem kosztu M57, próg stosowany tutaj)."""
    return evaluate_episodes(family_episodes(candles, cfg, funding, candidates), cfg)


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
    span_days = max((int(proof_dec.max()) - int(proof_dec.min())) / DAY_MS, 1.0)
    block = bootstrap_block(base.size, span_days)
    mb = cfg.min_blocks
    stats = [subset_stat("bez ML", base.tolist(), block=block, min_blocks=mb)]
    ml_periods = None
    if chosen.any():
        ml_periods = chosen_periods(proof_dec, chosen)
        values, picks = base.tolist(), chosen.tolist()
        stats.append(
            selected_stat("z ML", values, picks, periods=ml_periods, block=block, min_blocks=mb)
        )
        stats.append(difference_stat("z ML − bez ML", values, picks, block=block, min_blocks=mb))
    # M63: zależność w czasie z okna treningu (bez zaglądania w dowód) jako dolna granica
    # odchylenia i rozkład t; bez pomiaru żaden podzbiór nie ma „dość danych”
    dep = measure_dependence(dec[w.train], y[w.train])
    floors, df = dependence_floors(dep, proof_dec, base, chosen)
    stats = [with_dependence(s, floor_sd=floors[s.key], df=df) for s in stats]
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
                    **{f"rho_{d}": round(r, 5) for d, r in dep.rho.items()},
                    "df": dep.df,
                    "deff": round(dep.design_effect(proof_dec), 3),
                }
                if dep is not None
                else {}
            ),
        },
        **({"ml_periods": ml_periods} if ml_periods is not None else {}),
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
    return SubsetStat(
        d["key"], d["n"], d["mean"], d["sd"], d["skew"], d["enough"], int(d.get("df", 0))
    )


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
