"""Raport przewagi sygnałów (ADR-0011, krok S0 i każdy następny; E19a, pkt 4).

Dla każdego wariantu barier (H, k) i strony: etykieta trzech barier (`label`, ta sama funkcja
co w rozliczeniu), cechy (`features.cross_section` na `fs-1p` z `build_dataset`, opcjonalnie
derywaty), walk-forward (`model.walk_forward`), kandydaci co 4 h. Wynik: N, częstość celu,
AUC, Brier względem częstości, tabela progów 0,55–0,75 (liczba, trafność, średnia pewność,
średni wynik po kosztach, statystyka t, miesiące z wynikiem dodatnim) i status strażnika
przy progu 0,60 (`types.json` do przeglądu; przypięcie w repo tylko ręcznie, jak parametry
fuzji E9).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.signals._impl.barriers import HOUR_MS, TIME, TP, BarrierSpec, Side, label
from goatcash.signals._impl.features import cross_section
from goatcash.signals._impl.governor import Backtest, status
from goatcash.signals._impl.model import DAY_MS, walk_forward

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

STEP_HOURS = 4
MIN_T = 3
THRESHOLDS = (0.55, 0.6, 0.65, 0.7, 0.75)
DECISION_THRESHOLD = "0.6"
VARIANTS: tuple[tuple[int, float], ...] = (
    (12, 0.5),
    (24, 0.5),
    (24, 1.0),
    (48, 1.0),
    (72, 1.25),
    (168, 1.0),
)
MONTH_MS = 30 * DAY_MS


@dataclass(frozen=True, slots=True)
class Features:
    pairs: tuple[str, ...]
    pair_idx: IntArray
    as_of: IntArray
    x: FloatArray
    names: tuple[str, ...]


def dataset_features(candles: Path) -> Features:
    from goatcash.ml.api import build_dataset, parquet_source  # noqa: PLC0415 (ciężki import)

    last = int(pl.read_parquet(candles).cast({"ts": pl.Int64})["ts"].max())  # pyright: ignore[reportArgumentType]
    until = (last + HOUR_MS) // DAY_MS * DAY_MS
    data = build_dataset(parquet_source(candles), until, pit_samples=0)
    pairs = tuple(f"{p.base}/{p.quote}" for p in data.pairs)
    pair_idx = data.pair_idx.astype(np.int64)
    as_of = data.as_of.astype(np.int64)
    x, names = cross_section(as_of, pair_idx, data.X, data.feature_names, pairs.index("BTC/USDT"))
    return Features(pairs, pair_idx, as_of, x, names)


def segmented_label(
    c: pl.DataFrame, spec: BarrierSpec, side: Side
) -> tuple[npt.NDArray[np.int8], FloatArray, IntArray]:
    """Etykiety na ciągłych odcinkach siatki 1 h (luka dzieli serię; etykieta nie przechodzi
    przez lukę)."""
    ts = c["ts"].to_numpy()
    n = ts.shape[0]
    outcome = np.full(n, -1, dtype=np.int8)
    net = np.full(n, np.nan)
    known = np.full(n, -1, dtype=np.int64)
    cuts = [0, *(np.nonzero(np.diff(ts) != HOUR_MS)[0] + 1).tolist(), n]
    for a, b in itertools.pairwise(cuts):
        lab = label(
            ts[a:b],
            c["open"].to_numpy()[a:b],
            c["high"].to_numpy()[a:b],
            c["low"].to_numpy()[a:b],
            c["close"].to_numpy()[a:b],
            spec=spec,
            side=side,
        )
        outcome[a:b], net[a:b], known[a:b] = lab.outcome, lab.net, lab.known_ms
    return outcome, net, known


def row_labels(
    candles: pl.DataFrame, f: Features, spec: BarrierSpec, side: Side
) -> tuple[npt.NDArray[np.int8], FloatArray, IntArray]:
    """Etykieta każdego wiersza cech: świeca zamknięta w `as_of` to świeca o początku
    `as_of − 1 h`."""
    outcome = np.full(f.as_of.shape[0], -1, dtype=np.int8)
    net = np.full(f.as_of.shape[0], np.nan)
    known = np.full(f.as_of.shape[0], -1, dtype=np.int64)
    for pi, pair in enumerate(f.pairs):
        c = candles.filter(pl.col("pair") == pair).sort("ts")
        if c.height == 0:
            continue
        ts = c["ts"].to_numpy()
        lab = segmented_label(c, spec, side)
        rows = np.nonzero(f.pair_idx == pi)[0]
        idx = np.searchsorted(ts, f.as_of[rows] - HOUR_MS)
        ok = (idx < ts.shape[0]) & (ts[np.minimum(idx, ts.shape[0] - 1)] == f.as_of[rows] - HOUR_MS)
        rr, ii = rows[ok], idx[ok]
        outcome[rr], net[rr], known[rr] = lab[0][ii], lab[1][ii], lab[2][ii]
    return outcome, net, known


def _auc(p: FloatArray, y: npt.NDArray[np.int8]) -> float | None:
    pos, neg = int(y.sum()), int(y.shape[0] - y.sum())
    if pos == 0 or neg == 0:
        return None
    ranks = pl.Series(p).rank("average").to_numpy()
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def summary(
    p: FloatArray, hit: npt.NDArray[np.int8], net: FloatArray, as_of: IntArray
) -> dict[str, Any]:
    base = float(hit.mean()) if hit.shape[0] else math.nan
    res: dict[str, Any] = {
        "n": int(p.shape[0]),
        "base_rate": base,
        "auc": _auc(p, hit),
        "brier": float(np.mean((p - hit) ** 2)) if p.shape[0] else None,
        "brier_base": float(np.mean((base - hit) ** 2)) if p.shape[0] else None,
        "mean_net_all": float(net.mean()) if p.shape[0] else None,
    }
    months = as_of // MONTH_MS
    table: dict[str, Any] = {}
    for th in THRESHOLDS:
        s = p >= th
        if not s.any():
            table[str(th)] = {"n": 0}
            continue
        m = net[s]
        by = pl.DataFrame({"m": months[s], "r": m}).group_by("m").agg(pl.col("r").sum())
        sd = float(m.std(ddof=1)) if m.shape[0] >= MIN_T else 0.0
        table[str(th)] = {
            "n": int(s.sum()),
            "hit": float(hit[s].mean()),
            "mean_p": float(p[s].mean()),
            "mean_net": float(m.mean()),
            "t": float(m.mean() / (sd / math.sqrt(m.shape[0]))) if sd > 0 else None,
            "months": int(by.height),
            "months_pos": int((by["r"] > 0).sum()),
        }
    res["thresholds"] = table
    return res


def backtest_at_threshold(r: dict[str, Any]) -> Backtest:
    t = r["thresholds"][DECISION_THRESHOLD]
    if t["n"] == 0:
        return Backtest(0, 0.0, 0.0, 0, 0)
    return Backtest(t["n"], t["hit"], t["mean_net"], t["months"], t["months_pos"])


def run_variants(
    candles: pl.DataFrame,
    f: Features,
    variants: Sequence[tuple[int, float]],
    *,
    threads: int = 4,
    log: Any = None,
) -> dict[str, dict[str, Any]]:
    """Wyniki wszystkich wariantów i stron (klucz `H…_k…_long|short`)."""
    candles = candles.with_columns((pl.col("base") + "/" + pl.col("quote")).alias("pair"))
    step = (f.as_of % (STEP_HOURS * HOUR_MS)) == 0
    out: dict[str, dict[str, Any]] = {}
    for h, k in variants:
        spec = BarrierSpec(h, k)
        sides: tuple[Side, Side] = ("long", "short")
        for side in sides:
            outcome, net, known = row_labels(candles, f, spec, side)
            valid = step & (outcome >= 0)
            hit = (outcome == TP).astype(np.int8)
            p = walk_forward(f.x, hit, f.as_of, known, valid, threads=threads)
            ev = np.isfinite(p) & valid
            r = summary(p[ev], hit[ev], net[ev], f.as_of[ev])
            r["share_time"] = float((outcome[ev] == TIME).mean()) if ev.any() else None
            r["status"] = status(backtest_at_threshold(r), []).value
            out[f"{spec.key}_{side}"] = r
            if log is not None:
                log(f"{spec.key} {side}: n={r['n']} auc={r['auc']} status={r['status']}")
    return out


def types_doc(results: dict[str, dict[str, Any]], version: str, source: str) -> dict[str, Any]:
    """Propozycja `types.json` (status z wyniku przy progu 0,60; model do przypięcia ręcznie)."""
    types: list[dict[str, Any]] = []
    for name, r in results.items():
        if "thresholds" not in r:
            continue
        key, side = name.rsplit("_", 1)
        h, k = key[1:].split("_k")
        b = backtest_at_threshold(r)
        types.append(
            {
                "key": key,
                "side": side,
                "hours": int(h),
                "k": float(k),
                "walk_forward": {
                    "n": b.n,
                    "hit_rate": round(b.hit_rate, 6),
                    "mean_net": round(b.mean_net, 8),
                    "months": b.months,
                    "months_positive": b.months_positive,
                },
                "status": status(b, []).value,
                "model": None,
            }
        )
    return {"version": version, "source": source, "types": types}


def markdown(results: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| Typ | N | Częstość celu | AUC | Brier / bazowy | Próg 0,60: N, trafność, wynik "
        "| Status |",
        "| --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for name, r in results.items():
        if "thresholds" not in r:
            continue
        t = r["thresholds"][DECISION_THRESHOLD]
        cell = (
            "0"
            if t["n"] == 0
            else f"{t['n']}, {t['hit']:.1%}, {t['mean_net']:+.2%} "
            f"({t['months_pos']}/{t['months']} mies.)"
        )
        auc = "—" if r["auc"] is None else f"{r['auc']:.3f}"
        brier = "—" if r["brier"] is None else f"{r['brier']:.4f} / {r['brier_base']:.4f}"
        lines.append(
            f"| {name} | {r['n']} | {r['base_rate']:.1%} | {auc} | {brier} | {cell} "
            f"| {r['status']} |"
        )
    return "\n".join(lines) + "\n"
