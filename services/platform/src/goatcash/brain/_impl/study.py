"""Badanie rodziny na historii (Mózg AI, krok M3 c): od świec do porównania „z ML − bez ML”.

Kolejność (karta M3, decyzje M15, M17, M18, M23, M53):

1. skaner rodziny na świecach 1 min (chwila decyzji = chwila poznania świecy, M44);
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

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.brain._impl.ensemble import EnsembleConfig, QuantileEnsemble
from goatcash.brain._impl.evidence import (
    AdaptiveConformal,
    difference_lower_bound,
    families_evidence,
)
from goatcash.brain._impl.labels import Candidate, Costs, MinuteBars, label_episodes
from goatcash.brain._impl.scanners import ScanParams, scan
from goatcash.brain._impl.windows import three_windows
from goatcash.features.api import MINUTE_FEATURES, compute_minute_features

FloatArray = npt.NDArray[np.float64]
ARCHIVAL = tuple(f.name for f in MINUTE_FEATURES if f.origin == "archival")
REGIME_FEATURE = "rv_240"


@dataclass(frozen=True, slots=True)
class StudyConfig:
    family: str
    t_calib: int  # ms: początek okna kalibracji
    t_proof: int  # ms: początek okna dowodu
    embargo_ms: int
    perp: bool = True
    min_agree: int = 14
    costs: Costs = field(default_factory=Costs)
    ensemble: EnsembleConfig = field(default_factory=EnsembleConfig)
    scan_params: ScanParams = field(default_factory=ScanParams)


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


def study_family(
    candles: pl.DataFrame,
    cfg: StudyConfig,
    funding: pl.DataFrame | None = None,
    candidates: Sequence[Candidate] | None = None,
) -> dict[str, Any]:
    """`candles`: ts_ms, open, high, low, close, volume, known_at_ms (jedna para)."""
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
        else scan(frame, perp=cfg.perp, funding=funding, params=cfg.scan_params)
    )
    cands = [c for c in found if c.family == cfg.family]
    eps = label_episodes(bars, cands, cfg.costs)
    out: dict[str, Any] = {"family": cfg.family, "candidates": len(cands), "episodes": len(eps)}
    if not eps:
        return {**out, "status": "brak epizodów"}
    joined = features_at(frame, [c.decided_ms for c, _ in eps])
    x: FloatArray = joined.select(ARCHIVAL).to_numpy().astype(np.float64)
    y = np.array([lab.r_net for _, lab in eps], dtype=np.float64)
    dec = np.array([c.decided_ms for c, _ in eps], dtype=np.int64)
    known = np.array([lab.known_ms for _, lab in eps], dtype=np.int64)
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
    cuts = np.nanquantile(x[w.train][:, rv], [1 / 3, 2 / 3])
    regime = np.where(
        np.isnan(x[w.proof][:, rv]),
        "brak",
        np.where(
            x[w.proof][:, rv] <= cuts[0],
            "niska",
            np.where(x[w.proof][:, rv] <= cuts[1], "średnia", "wysoka"),
        ),
    )
    agree = proof.agreement()
    chosen = (agree >= cfg.min_agree) & (med_p > 0)
    base = y[w.proof]
    with_ml = base[chosen]
    series: list[Sequence[float]] = [base.tolist()]
    if with_ml.size >= 2:  # noqa: PLR2004
        series.append(with_ml.tolist())
    ev = families_evidence(series)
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
        "coverage_80": round(float(np.mean(hits)), 4),
        "without_ml": {
            "n": int(base.size),
            "mean_r": round(ev[0].mean_r, 4),
            "lower_r": round(ev[0].lower_r, 4),
        },
        "with_ml": (
            {
                "n": int(with_ml.size),
                "mean_r": round(ev[1].mean_r, 4),
                "lower_r": round(ev[1].lower_r, 4),
            }
            if len(ev) > 1
            else {"n": int(with_ml.size)}
        ),
        "difference": _difference(base, chosen),
        "years": _rounded(by_year),
        "regimes": _rounded(by_regime),
    }


def _rounded(table: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """Wiersze tabeli z pokryciem warunkowym (zasada 7: w każdym roku i koszyku wahań)."""
    out: dict[str, dict[str, float]] = {}
    for key, row in sorted(table.items()):
        out[key] = {k: round(v, 4) for k, v in row.items()}
        out[key]["coverage_80"] = round(row["covered"] / row["n"], 4) if row["n"] else 0.0
    return out


def _difference(base: FloatArray, chosen: npt.NDArray[np.bool_]) -> dict[str, float] | None:
    if not chosen.any():
        return None
    diff, sd, lower = difference_lower_bound(base.tolist(), chosen.tolist())
    return {"diff_r": round(diff, 4), "sd": round(sd, 4), "lower_r": round(lower, 4)}
