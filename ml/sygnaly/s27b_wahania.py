"""S27b (decyzja S47): „jutro spokojniej czy burzliwiej” — test według preregistracji.

Preregistracja: `docs/praca/preregistracja-s27b.md` (commit 33ea771, zgłoszenie #405 z SHA-256,
założone przed tym kodem). Zakres dnia UTC `r = ln(max high / min low)` z 24 świec 1 h Binance
spot, `x = ln r`; model HAR na `x` z dniem tygodnia jutra (jeden dla 20 par, dopasowanie co 30
dni rozszerzającym się oknem), reguła porównawcza „średnia z 30 dni + dzień tygodnia”, próg
abstencji `m` wybrany na 2021–2023, test 2024-01-01 – ostatni dzień t, dla którego dzień t+1 mieści
się w danych.

Uruchomienie:
  uv run python ml/sygnaly/s27b_wahania.py pobierz --out <katalog>
  uv run python ml/sygnaly/s27b_wahania.py ocen --dir <katalog> --out <wynik.json>
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import numpy as np
import polars as pl

H = 3_600_000
DAY = 86_400_000
PAIRS: tuple[str, ...] = (
    "BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "LTC", "LINK", "DOT", "AVAX",
    "TRX", "BCH", "ATOM", "XLM", "UNI", "ETC", "FIL", "NEAR", "AAVE", "APT",
)  # fmt: skip
START_DAY = 18_262  # 2020-01-01 jako dni od 1970-01-01
FIRST_PRED = 18_628  # 2021-01-01
SEL_END = 19_722  # 2023-12-31 (ostatni dzień t okresu wyboru)
TEST_START = 19_723  # 2024-01-01
DATA_END_MS = 1_797_638_400_000  # 2026-12-19 00:00 UTC (koniec danych: świeca 2026-12-18 23:00)
REFIT_DAYS = 30
HOURS = 24
MIN_TRAIN = 100
GRID = tuple(round(0.05 * k, 2) for k in range(1, 13))  # 0,05 … 0,60
TARGET = 0.78  # S47: trafność twierdzenia i 5. percentyl przy wyborze progu
H0_P = 0.75
YEAR_MIN = 0.72
YEAR_N = 100
BASE_MARGIN = 0.10
COVERAGE_MIN = 0.25
ATTRIBUTION_MIN = 0.02
MIN_PAIR_N = 30
BLOCK = 10
REPS = 2000
SEED = 20261219
ALPHA = 0.05


def _mod(name: str) -> ModuleType:
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


# --- dane --------------------------------------------------------------------------------


def daily_ranges(candles: pl.DataFrame) -> pl.DataFrame:
    """Zakres dnia UTC z 24 świec 1 h: kolumny pair, day, r, x; dzień bez kompletu 24 świec
    albo z r ≤ 0 ma r i x null (wiersz zostaje, żeby dziura była widoczna)."""
    d = (
        candles.with_columns((pl.col("ts") // DAY).alias("day"))
        .group_by("pair", "day")
        .agg(
            pl.len().alias("n"),
            pl.col("high").max().alias("hi"),
            pl.col("low").min().alias("lo"),
        )
        .with_columns(
            pl.when((pl.col("n") == HOURS) & (pl.col("lo") > 0) & (pl.col("hi") > pl.col("lo")))
            .then((pl.col("hi") / pl.col("lo")).log())
            .otherwise(None)
            .alias("r")
        )
        .with_columns(pl.col("r").log().alias("x"))
        .select("pair", "day", "r", "x")
    )
    return d.sort("pair", "day")


def features(daily: pl.DataFrame) -> pl.DataFrame:
    """Wiersz = para × dzień t (ciągłe dni kalendarza, dziury jako null) z cechami HAR,
    średnią z 30 dni, dniem tygodnia jutra i celem dnia t+1."""
    out: list[pl.DataFrame] = []
    for (pair,), g in daily.group_by("pair", maintain_order=True):
        lo, hi = int(g["day"].min()), int(g["day"].max())  # type: ignore[arg-type]
        full = pl.DataFrame({"day": pl.int_range(lo, hi + 1, eager=True)}).join(
            g.select("day", "r", "x"), on="day", how="left"
        )
        f = full.with_columns(
            pl.lit(pair).alias("pair"),
            pl.col("x").rolling_mean(5, min_samples=5).alias("m5"),
            pl.col("x").rolling_mean(22, min_samples=22).alias("m22"),
            pl.col("x").rolling_mean(30, min_samples=30).alias("m30"),
            pl.col("r").shift(-1).alias("r_next"),
            pl.col("x").shift(-1).alias("x_next"),
            ((pl.col("day") + 1 + 3) % 7).alias("dow_next"),  # 1970-01-01 to czwartek; 0 = pon.
            (pl.col("day") + 1 <= hi).alias("next_in_data"),
        )
        out.append(f)
    return pl.concat(out).sort("pair", "day")


# --- model i reguła ----------------------------------------------------------------------


def fit(feats: pl.DataFrame, before_day: int) -> np.ndarray:
    """Współczynniki HAR z wierszy, których dzień t+1 < `before_day` (jak przy dopasowaniu)."""
    train = feats.filter(
        pl.col("x").is_not_null()
        & pl.col("m5").is_not_null()
        & pl.col("m22").is_not_null()
        & pl.col("x_next").is_not_null()
        & (pl.col("day") + 1 < before_day)
    )
    coef, *_ = np.linalg.lstsq(_design(train), train["x_next"].to_numpy(), rcond=None)
    return coef


def _design(f: pl.DataFrame) -> np.ndarray:
    dow = f["dow_next"].to_numpy()
    cols = [np.ones(f.height), f["x"].to_numpy(), f["m5"].to_numpy(), f["m22"].to_numpy()]
    cols += [(dow == k).astype(float) for k in range(1, 7)]
    return np.column_stack(cols)


def predict(
    feats: pl.DataFrame, first_day: int = FIRST_PRED, last_day: int | None = None
) -> pl.DataFrame:
    """Prognozy HAR i reguły dla dni t ≥ `first_day`, model dopasowany co `REFIT_DAYS` dni na
    wierszach z celem znanym przed chwilą dopasowania (dzień t+1 < dzień dopasowania)."""
    last = int(feats["day"].max()) if last_day is None else last_day  # type: ignore[arg-type]
    usable = feats.filter(
        pl.col("x").is_not_null() & pl.col("m5").is_not_null() & pl.col("m22").is_not_null()
    )
    parts: list[pl.DataFrame] = []
    for refit in range(first_day, last + 1, REFIT_DAYS):
        train = usable.filter((pl.col("day") + 1 < refit) & pl.col("x_next").is_not_null())
        if train.height < MIN_TRAIN:
            continue
        coef, *_ = np.linalg.lstsq(_design(train), train["x_next"].to_numpy(), rcond=None)
        tr30 = train.filter(pl.col("m30").is_not_null())
        dev = tr30.with_columns((pl.col("x_next") - pl.col("m30")).alias("e"))
        dk = {
            int(k): float(v)
            for k, v in dev.group_by("dow_next").agg(pl.col("e").mean()).iter_rows()
        }
        block = usable.filter((pl.col("day") >= refit) & (pl.col("day") < refit + REFIT_DAYS))
        block = block.filter(pl.col("day") <= last)
        if block.height == 0:
            continue
        xhat = _design(block) @ coef
        rule = block["m30"].to_numpy() + np.array(
            [dk.get(int(k), 0.0) for k in block["dow_next"].to_numpy()]
        )
        parts.append(
            block.with_columns(
                pl.Series("xhat", xhat), pl.Series("xrule", rule), pl.lit(refit).alias("refit")
            )
        )
    p = pl.concat(parts)
    return p.with_columns(
        (pl.col("xhat") - pl.col("x")).alias("delta"),
        (pl.col("xrule") - pl.col("x")).alias("delta_rule"),
    )


def statements(pred: pl.DataFrame, m: float, col: str = "delta") -> pl.DataFrame:
    """Twierdzenia przy progu `m`: side = -1 („spokojniej”), +1 („burzliwiej”); trafienie
    według preregistracji (brak zakresu dnia t+1 przy twierdzeniu = pudło)."""
    s = pred.filter(pl.col(col).is_not_null() & (pl.col(col).abs() >= m)).with_columns(
        pl.when(pl.col(col) < 0).then(-1).otherwise(1).alias("side")
    )
    return s.with_columns(
        pl.when(pl.col("r_next").is_null())
        .then(False)
        .when(pl.col("side") == -1)
        .then(pl.col("r_next") < pl.col("r"))
        .otherwise(pl.col("r_next") > pl.col("r"))
        .alias("hit")
    )


# --- statystyka --------------------------------------------------------------------------


def block_bootstrap(st: pl.DataFrame, reps: int = REPS, seed: int = SEED) -> np.ndarray:
    """Trafność w `reps` losowaniach bloków po `BLOCK` dni kalendarzowych (ze zwracaniem)."""
    if st.height == 0:
        return np.zeros(reps)
    g = (
        st.with_columns((pl.col("day") // BLOCK).alias("b"))
        .group_by("b")
        .agg(pl.col("hit").sum().alias("h"), pl.len().alias("n"))
        .sort("b")
    )
    h, n = g["h"].to_numpy().astype(float), g["n"].to_numpy().astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(h), size=(reps, len(h)))
    return h[idx].sum(axis=1) / n[idx].sum(axis=1)


def holm(pvals: dict[str, float], alpha: float = ALPHA) -> dict[str, bool]:
    """Odrzucenia H0 metodą Holma (krokowo w dół)."""
    order = sorted(pvals, key=lambda k: pvals[k])
    out = dict.fromkeys(pvals, False)
    k = len(order)
    for i, key in enumerate(order):
        if pvals[key] <= alpha / (k - i):
            out[key] = True
        else:
            break
    return out


def _f(v: object) -> float:
    """Liczba z wyniku polars (średnia, mediana) jako float."""
    return float(cast(float, v))


def summary(st: pl.DataFrame) -> dict[str, Any]:
    n = st.height
    boot = block_bootstrap(st)
    hits = int(st["hit"].sum()) if n else 0
    return {
        "n": n,
        "hits": hits,
        "accuracy": hits / n if n else None,
        "p5": float(np.percentile(boot, 5)) if n else None,
        "p_h0": float((boot <= H0_P).mean()) if n else 1.0,
    }


def choose_m(pred: pl.DataFrame, col: str = "delta") -> tuple[float | None, list[dict[str, Any]]]:
    """Najmniejsze m z siatki, przy którym 5. percentyl bootstrapu w okresie wyboru ≥ 0,78."""
    sel = pred.filter((pl.col("day") >= FIRST_PRED) & (pl.col("day") <= SEL_END))
    grid: list[dict[str, Any]] = []
    chosen: float | None = None
    for m in GRID:
        s = summary(statements(sel, m, col))
        s["m"] = m
        s["coverage"] = s["n"] / sel.height if sel.height else 0.0
        grid.append(s)
        if chosen is None and s["n"] > 0 and s["p5"] is not None and s["p5"] >= TARGET:
            chosen = m
    return chosen, grid


def evaluate(pred: pl.DataFrame, m: float, m_rule: float | None, last_t: int) -> dict[str, Any]:
    test = pred.filter((pl.col("day") >= TEST_START) & (pl.col("day") <= last_t))
    st = statements(test, m)
    st = st.with_columns((pl.col("day") * DAY).cast(pl.Datetime("ms")).dt.year().alias("year"))
    names = {-1: "spokojniej", 1: "burzliwiej"}
    pvals: dict[str, float] = {}
    agg: dict[str, Any] = {}
    pairs: dict[str, dict[str, Any]] = {}
    for side, name in names.items():
        s = st.filter(pl.col("side") == side)
        a = summary(s)
        valid = test.filter(pl.col("r_next").is_not_null() & pl.col("r").is_not_null())
        bc = (valid["r_next"] < valid["r"]) if side == -1 else (valid["r_next"] > valid["r"])
        a["base_rate"] = _f(bc.mean()) if valid.height else None
        a["years"] = {
            str(y): {"n": g.height, "accuracy": _f(g["hit"].mean())}
            for (y,), g in s.group_by("year", maintain_order=True)
        }
        a["effect_median_ratio"] = (
            float((s["r_next"] / s["r"]).drop_nulls().median()) if s.height else None  # type: ignore[arg-type]
        )
        agg[name] = a
        pvals[f"razem:{name}"] = a["p_h0"]
        for (pair,), g in s.group_by("pair", maintain_order=True):
            ps = summary(g)
            pairs.setdefault(str(pair), {})[name] = ps
            pvals[f"{pair}:{name}"] = ps["p_h0"] if ps["n"] >= MIN_PAIR_N else 1.0
    for pair in PAIRS:
        for name in names.values():
            pvals.setdefault(f"{pair}:{name}", 1.0)
    rej = holm(pvals)
    days_pair = test.group_by("pair").agg(pl.len().alias("d"))
    cov_pair = {
        str(p): (st.filter(pl.col("pair") == p).height / int(d)) if d else 0.0
        for p, d in days_pair.iter_rows()
    }
    coverage = st.height / test.height if test.height else 0.0
    for name, a in agg.items():
        a["holm_reject"] = rej[f"razem:{name}"]
        years_ok = all(v["accuracy"] >= YEAR_MIN for v in a["years"].values() if v["n"] >= YEAR_N)
        a["years_ok"] = years_ok
        a["nontrivial"] = (
            a["accuracy"] is not None
            and a["base_rate"] is not None
            and a["accuracy"] >= a["base_rate"] + BASE_MARGIN
        )
        a["passes"] = bool(
            a["accuracy"] is not None
            and a["accuracy"] >= TARGET
            and a["holm_reject"]
            and a["p5"] is not None
            and a["p5"] >= H0_P
            and years_ok
            and a["nontrivial"]
            and coverage >= COVERAGE_MIN
        )
    shown: dict[str, list[str]] = {}
    for pair, d in pairs.items():
        for name, ps in d.items():
            ps["holm_reject"] = rej[f"{pair}:{name}"]
            ok = (
                agg[name]["passes"]
                and ps["accuracy"] is not None
                and ps["accuracy"] >= TARGET
                and ps["holm_reject"]
                and cov_pair.get(pair, 0.0) >= COVERAGE_MIN
            )
            ps["shown"] = bool(ok)
            if ok:
                shown.setdefault(pair, []).append(name)
    attribution: dict[str, Any] = {}
    if m_rule is not None:
        sr = statements(test, m_rule, "delta_rule")
        for side, name in names.items():
            r = summary(sr.filter(pl.col("side") == side))
            diff = (
                agg[name]["accuracy"] - r["accuracy"]
                if agg[name]["accuracy"] is not None and r["accuracy"] is not None
                else None
            )
            attribution[name] = {
                "rule": r,
                "model_minus_rule": diff,
                "label": "model" if diff is not None and diff >= ATTRIBUTION_MIN else "reguła",
            }
    shock = st.join(
        test.group_by("pair").agg(pl.col("r").quantile(0.9).alias("q90")), on="pair"
    ).filter(pl.col("r") >= pl.col("q90"))
    return {
        "test_from_day": TEST_START,
        "test_to_day": last_t,
        "pair_days": test.height,
        "coverage": coverage,
        "coverage_pair": cov_pair,
        "aggregate": agg,
        "pairs": pairs,
        "shown": shown,
        "attribution": attribution,
        "after_shock": summary(shock) if shock.height else None,
    }


# --- uruchomienie -------------------------------------------------------------------------


def load(dirpath: Path, end_ms: int = DATA_END_MS) -> pl.DataFrame:
    frames: list[pl.DataFrame] = []
    for p in PAIRS:
        rows = json.loads((dirpath / f"bn_{p}.json").read_text())
        frames.append(
            pl.DataFrame(
                {
                    "pair": p,
                    "ts": [int(r[0]) for r in rows],
                    "high": [float(r[2]) for r in rows],
                    "low": [float(r[3]) for r in rows],
                }
            )
        )
    df = pl.concat(frames)
    return df.filter((pl.col("ts") >= START_DAY * DAY) & (pl.col("ts") < end_ms))


def run(candles: pl.DataFrame) -> dict[str, Any]:
    daily = daily_ranges(candles)
    feats = features(daily)
    last_data_day = DATA_END_MS // DAY - 1
    last_t = last_data_day - 1  # dzień t+1 musi mieścić się w danych
    pred = predict(feats, last_day=last_t)
    m, grid = choose_m(pred)
    m_rule, grid_rule = choose_m(pred, "delta_rule")
    res: dict[str, Any] = {
        "m": m,
        "m_rule": m_rule,
        "grid": grid,
        "grid_rule": grid_rule,
        "pairs": list(PAIRS),
    }
    if m is None:
        res["verdict"] = "nie przechodzi: żaden próg nie daje 5. percentyla ≥ 0,78 w okresie wyboru"
        return res
    ev = evaluate(pred, m, m_rule, last_t)
    res["test"] = ev
    ok = [n for n, a in ev["aggregate"].items() if a["passes"]]
    res["verdict"] = (
        f"przechodzi: {', '.join(ok)}" if ok else "nie przechodzi: żadne twierdzenie zbiorcze"
    )
    return res


def _json(x: object) -> object:
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        d = cast(dict[object, object], x)
        return {str(k): _json(v) for k, v in d.items()}
    if isinstance(x, list | tuple):
        seq = cast(Sequence[object], x)
        return [_json(v) for v in seq]
    return x


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("pobierz")
    a.add_argument("--out", type=Path, required=True)
    b = sub.add_parser("ocen")
    b.add_argument("--dir", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--config", type=Path, help="plik typu dla aplikacji (S27b)")
    c = sub.add_parser("odswiez", help="nowe współczynniki do pliku typu (wynik testu bez zmian)")
    c.add_argument("--dir", type=Path, required=True)
    c.add_argument("--config", type=Path, required=True)
    c.add_argument("--koniec", required=True, help="pierwszy dzień UTC poza danymi, RRRR-MM-DD")
    args = ap.parse_args(argv)
    if args.cmd == "odswiez":
        end_day = int(np.datetime64(args.koniec, "D").astype(np.int64))
        doc = json.loads(args.config.read_text())
        args.config.write_text(
            json.dumps(
                _json(refresh(doc, load(args.dir, end_day * DAY), end_day)),
                ensure_ascii=False,
                indent=1,
            )
            + "\n"
        )
        return
    if args.cmd == "pobierz":
        s15 = _mod("dane_s15")
        args.out.mkdir(parents=True, exist_ok=True)
        for p in PAIRS:
            path = args.out / f"bn_{p}.json"
            if path.exists():
                continue
            path.write_text(json.dumps(s15.binance(p, DATA_END_MS)))
            print(p, flush=True)
        return
    candles = load(args.dir)
    res = run(candles)
    args.out.write_text(json.dumps(_json(res), ensure_ascii=False, indent=1))
    print(res["verdict"])
    if args.config is not None and res.get("m") is not None:
        args.config.write_text(
            json.dumps(_json(app_config(candles, res)), ensure_ascii=False, indent=1) + "\n"
        )


def refresh(doc: dict[str, Any], candles: pl.DataFrame, end_day: int) -> dict[str, Any]:
    """Comiesięczne odświeżenie (recenzja S27b, W2): tylko współczynniki, data dopasowania
    i wersja; wynik testu, pary z zaliczeniem i początek pracy na żywo bez zmian (strażnik na
    żywo liczy dalej od `live_from_day`)."""
    if end_day <= int(doc["fitted_until_day"]):
        raise ValueError("odświeżenie tylko na nowszych danych")
    coef = fit(features(daily_ranges(candles)), end_day)
    return doc | {
        "version": f"s27b-{end_day}",
        "coef": [float(c) for c in coef],
        "fitted_until_day": end_day,
    }


def app_config(candles: pl.DataFrame, res: dict[str, Any]) -> dict[str, Any]:
    """Plik typu dla aplikacji (S27b): współczynniki modelu dopasowane na wszystkich dniach
    z celem w danych, próg, wynik testu każdej pary i twierdzenia (tylko z oceny)."""
    feats = features(daily_ranges(candles))
    end_day = DATA_END_MS // DAY
    coef = fit(feats, end_day)
    t = res["test"]
    pairs = {
        p: {
            name: {
                "n": v["n"],
                "accuracy": v["accuracy"],
                "shown": v["shown"],
            }
            for name, v in t["pairs"].get(p, {}).items()
        }
        for p in PAIRS
    }
    agg = {
        name: {
            "n": a["n"],
            "accuracy": a["accuracy"],
            "p5": a["p5"],
            "effect_median_ratio": a["effect_median_ratio"],
            "passes": a["passes"],
        }
        for name, a in t["aggregate"].items()
    }
    return {
        "version": f"s27b-{end_day}",
        "source": "ml/sygnaly/s27b_wahania.py, preregistracja S27b (#405)",
        "exchange": "binance",
        "coef": [float(c) for c in coef],
        "features": ["1", "x", "m5", "m22", "wt", "sr", "czw", "pt", "sob", "nd"],
        "m": res["m"],
        "fitted_until_day": end_day,
        "max_model_age_days": 45,
        "test_from_day": t["test_from_day"],
        "test_to_day": t["test_to_day"],
        "live_from_day": end_day + 1,
        "aggregate": agg,
        "pairs": pairs,
    }


if __name__ == "__main__":
    main()
