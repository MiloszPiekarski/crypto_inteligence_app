"""Eksperyment przewagi sygnałów (ADR-0011, krok S0; raport: docs/praca/raport-sygnaly.md).

Odtworzenie (dane nie są w repo):

    # świece: artefakt `ml-candles` przebiegu ml-report.yml (gh run download <id> -n ml-candles)
    # derywaty: publiczne API Bybit, `python ml/sygnaly/derywaty.py derywaty.parquet`
    uv run python ml/sygnaly/eksperyment.py --candles candles.parquet \
        [--derivatives derywaty.parquet] --out wynik.json

Dla każdego wariantu barier (horyzont H, k) i strony (long, short): etykieta trzech barier
z `goatcash.signals.api.label` (ta sama funkcja co w produkcji), cechy `fs-1p` przez
`goatcash.ml.api.build_dataset`, rangi przekrojowe 20 par, kontekst BTC i (opcjonalnie)
cechy derywatów; LightGBM walk-forward co 91 dni od 2024-01-01, trening tylko na etykietach
znanych 24 h przed początkiem walidacji, kalibracja izotoniczna na ostatnich 20% czasu
treningu; kandydaci co 4 h. Wynik: N, częstość celu, AUC, Brier, tabela progów pewności
(liczba, trafność, średni wynik po kosztach, statystyka t, miesiące z wynikiem > 0).
Wariant przekrojowy (`--rank`): czy para wypadnie lepiej niż średnia 20 par w H.
"""

from __future__ import annotations

import argparse
import itertools
import json
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score

from goatcash.ml.api import build_dataset, parquet_source
from goatcash.signals.api import HOUR_MS, TIME, TP, BarrierSpec, Side, label

DAY = 86_400_000
FIRST_FOLD = 1_704_067_200_000  # 2024-01-01
FOLD_DAYS = 91
STEP_HOURS = 4
MIN_TRAIN = 20_000
MIN_T = 3
THRESHOLDS = (0.55, 0.6, 0.65, 0.7, 0.75)
VARIANTS = ((12, 0.5), (24, 0.5), (24, 1.0), (48, 1.0), (72, 1.25), (168, 1.0))
RANK_COLS = (
    "ret_log_24h",
    "ret_log_168h",
    "zscore_close_168h",
    "vol_realized_24h",
    "volume_rel_168h",
    "rsi_14",
)
PARAMS = {
    "objective": "binary",
    "learning_rate": 0.03,
    "num_leaves": 31,
    "min_child_samples": 1000,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "n_estimators": 400,
    "verbose": -1,
    "n_jobs": 8,
    "random_state": 20261213,
}


def features(candles: Path) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray, list[str]]:
    last = int(pl.read_parquet(candles).cast({"ts": pl.Int64})["ts"].max())
    until = (last + HOUR_MS) // DAY * DAY
    data = build_dataset(parquet_source(candles), until, pit_samples=0)
    pairs = [f"{p.base}/{p.quote}" for p in data.pairs]
    names = list(data.feature_names)
    fi = {n: i for i, n in enumerate(names)}
    df = pl.DataFrame(
        {"as_of": data.as_of, "pi": data.pair_idx} | {c: data.X[:, fi[c]] for c in RANK_COLS}
    )
    df = df.with_columns(
        [
            (pl.col(c).rank("average").over("as_of") / pl.len().over("as_of")).alias(f"xs_{c}")
            for c in RANK_COLS
        ]
    )
    btc = df.filter(pl.col("pi") == pairs.index("BTC/USDT")).select(
        "as_of",
        pl.col("ret_log_24h").alias("btc_ret_24h"),
        pl.col("ret_log_168h").alias("btc_ret_168h"),
        pl.col("vol_realized_24h").alias("btc_vol_24h"),
    )
    df = df.join(btc, on="as_of", how="left")
    extra = [f"xs_{c}" for c in RANK_COLS] + ["btc_ret_24h", "btc_ret_168h", "btc_vol_24h"]
    x = np.hstack([data.X, df.select(extra).to_numpy().astype(np.float64)])
    return pairs, data.pair_idx, data.as_of, x, names + extra


def derivative_features(
    path: Path, pairs: list[str], pair_idx: np.ndarray, as_of: np.ndarray
) -> tuple[np.ndarray, list[str]]:
    """Cechy derywatów point-in-time (wartość z chwili ts użyta od ts + 1 h; funding od chwili
    rozliczenia). OI i proporcja long/short co 4 h, funding co 8 h."""
    d = pl.read_parquet(path)
    rows = pl.DataFrame(
        {
            "row": np.arange(as_of.shape[0]),
            "base": [pairs[i].split("/")[0] for i in pair_idx],
            "as_of": as_of,
        }
    )
    parts = []
    for base in sorted({p.split("/")[0] for p in pairs}):
        r = rows.filter(pl.col("base") == base).sort("as_of")
        sel = d.filter(pl.col("base") == base)
        oi = (
            sel.filter(pl.col("kind") == "oi")
            .sort("ts")
            .with_columns(
                (pl.col("ts") + HOUR_MS).alias("avail_oi"), pl.col("value").log().alias("loi")
            )
        )
        oi = oi.with_columns(
            (pl.col("loi") - pl.col("loi").shift(1)).alias("oi_chg_4h"),
            (pl.col("loi") - pl.col("loi").shift(6)).alias("oi_chg_24h"),
            (pl.col("loi") - pl.col("loi").shift(42)).alias("oi_chg_168h"),
            (
                (pl.col("loi") - pl.col("loi").rolling_mean(42)) / pl.col("loi").rolling_std(42)
            ).alias("oi_z_168h"),
        )
        ls = (
            sel.filter(pl.col("kind") == "ls")
            .sort("ts")
            .with_columns((pl.col("ts") + HOUR_MS).alias("avail_ls"))
        )
        ls = ls.with_columns(
            pl.col("value").alias("ls_buy"),
            (pl.col("value") - pl.col("value").shift(6)).alias("ls_chg_24h"),
            (
                (pl.col("value") - pl.col("value").rolling_mean(42))
                / pl.col("value").rolling_std(42)
            ).alias("ls_z_168h"),
        )
        fr = (
            sel.filter(pl.col("kind") == "fr")
            .sort("ts")
            .with_columns(pl.col("ts").alias("avail_fr"))
        )
        fr = fr.with_columns(
            pl.col("value").alias("fr_last"),
            pl.col("value").rolling_mean(3).alias("fr_24h"),
            pl.col("value").rolling_sum(21).alias("fr_7d"),
            (
                (pl.col("value") - pl.col("value").rolling_mean(90))
                / pl.col("value").rolling_std(90)
            ).alias("fr_z_30d"),
        )
        j = r.join_asof(
            oi.select("avail_oi", "oi_chg_4h", "oi_chg_24h", "oi_chg_168h", "oi_z_168h"),
            left_on="as_of",
            right_on="avail_oi",
            strategy="backward",
            tolerance=9 * HOUR_MS,
        )
        j = j.join_asof(
            ls.select("avail_ls", "ls_buy", "ls_chg_24h", "ls_z_168h"),
            left_on="as_of",
            right_on="avail_ls",
            strategy="backward",
            tolerance=9 * HOUR_MS,
        )
        j = j.join_asof(
            fr.select("avail_fr", "fr_last", "fr_24h", "fr_7d", "fr_z_30d"),
            left_on="as_of",
            right_on="avail_fr",
            strategy="backward",
            tolerance=12 * HOUR_MS,
        )
        parts.append(j.drop([c for c in j.columns if c.startswith("avail")]))
    allp = pl.concat(parts).sort("row")
    base_cols = [
        "oi_chg_4h",
        "oi_chg_24h",
        "oi_chg_168h",
        "oi_z_168h",
        "ls_buy",
        "ls_chg_24h",
        "ls_z_168h",
        "fr_last",
        "fr_24h",
        "fr_7d",
        "fr_z_30d",
    ]
    xs = ("oi_chg_24h", "fr_24h", "ls_buy", "fr_z_30d")
    allp = allp.with_columns(
        [
            (pl.col(c).rank("average").over("as_of") / pl.len().over("as_of")).alias(f"xs_{c}")
            for c in xs
        ]
    )
    names = base_cols + [f"xs_{c}" for c in xs]
    return allp.select(names).to_numpy().astype(np.float64), names


def walk_forward(
    x: np.ndarray, y: np.ndarray, as_of: np.ndarray, known: np.ndarray, valid: np.ndarray
) -> np.ndarray:
    """Skalibrowane prognozy poza próbą (NaN poza walidacją)."""
    out = np.full(as_of.shape[0], np.nan)
    start = FIRST_FOLD
    while start < int(as_of.max()):
        end = start + FOLD_DAYS * DAY
        tr = np.nonzero(valid & (known > 0) & (known + DAY <= start))[0]
        te = np.nonzero(valid & (as_of >= start) & (as_of < end))[0]
        if tr.shape[0] >= MIN_TRAIN and te.shape[0] > 0:
            cut = float(np.quantile(as_of[tr], 0.8))
            fit_i = tr[(as_of[tr] < cut) & (known[tr] <= cut)]
            cal_i = tr[as_of[tr] >= cut]
            model = lgb.LGBMClassifier(**PARAMS).fit(x[fit_i], y[fit_i])
            iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)
            iso.fit(model.predict_proba(x[cal_i])[:, 1], y[cal_i])
            out[te] = iso.predict(model.predict_proba(x[te])[:, 1])
        start = end
    return out


def summary(
    p: np.ndarray, hit: np.ndarray, net: np.ndarray, as_of: np.ndarray
) -> dict[str, object]:
    base = float(hit.mean())
    res: dict[str, object] = {
        "n": int(p.shape[0]),
        "base_rate": base,
        "auc": float(roc_auc_score(hit, p)),
        "brier": float(np.mean((p - hit) ** 2)),
        "brier_base": float(np.mean((base - hit) ** 2)),
        "mean_net_all": float(net.mean()),
    }
    months = as_of // (30 * DAY)
    table: dict[str, object] = {}
    for th in THRESHOLDS:
        s = p >= th
        if not s.any():
            table[str(th)] = {"n": 0}
            continue
        m = net[s]
        by = pl.DataFrame({"m": months[s], "r": m}).group_by("m").agg(pl.col("r").sum())
        table[str(th)] = {
            "n": int(s.sum()),
            "hit": float(hit[s].mean()),
            "mean_p": float(p[s].mean()),
            "mean_net": float(m.mean()),
            "t": float(m.mean() / (m.std(ddof=1) / np.sqrt(m.shape[0])))
            if m.shape[0] >= MIN_T
            else None,
            "months": int(by.height),
            "months_pos": int((by["r"] > 0).sum()),
        }
    res["thresholds"] = table
    return res


def segmented_label(
    c: pl.DataFrame, spec: BarrierSpec, side: Side
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Etykiety na ciągłych odcinkach siatki 1 h (luka w świecach dzieli serię; etykieta nie
    przechodzi przez lukę)."""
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--candles", type=Path, required=True)
    ap.add_argument("--derivatives", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--variants", default=",".join(f"{h}:{k}" for h, k in VARIANTS))
    args = ap.parse_args()
    t0 = time.time()
    pairs, pair_idx, as_of, x, names = features(args.candles)
    if args.derivatives:
        dx, dnames = derivative_features(args.derivatives, pairs, pair_idx, as_of)
        x, names = np.hstack([x, dx]), names + dnames
    print(f"cechy {x.shape} ({time.time() - t0:.0f} s)", flush=True)
    candles = pl.read_parquet(args.candles).cast({"ts": pl.Int64})
    candles = candles.with_columns((pl.col("base") + "/" + pl.col("quote")).alias("pair")).sort(
        ["pair", "ts"]
    )
    step = (as_of % (STEP_HOURS * HOUR_MS)) == 0
    results: dict[str, object] = {"features": names, "derivatives": bool(args.derivatives)}
    for item in args.variants.split(","):
        h, k = item.split(":")
        spec = BarrierSpec(int(h), float(k))
        for side in ("long", "short"):
            outcome = np.full(as_of.shape[0], -1, dtype=np.int8)
            net = np.full(as_of.shape[0], np.nan)
            known = np.full(as_of.shape[0], -1, dtype=np.int64)
            for pi, pair in enumerate(pairs):
                c = candles.filter(pl.col("pair") == pair)
                ts = c["ts"].to_numpy()
                lab = segmented_label(c, spec, side)
                rows = np.nonzero(pair_idx == pi)[0]
                idx = np.searchsorted(ts, as_of[rows] - HOUR_MS)  # świeca zamknięta w as_of
                ok = (idx < ts.shape[0]) & (
                    ts[np.minimum(idx, ts.shape[0] - 1)] == as_of[rows] - HOUR_MS
                )
                rr, ii = rows[ok], idx[ok]
                outcome[rr], net[rr], known[rr] = lab[0][ii], lab[1][ii], lab[2][ii]
            valid = step & (outcome >= 0)
            hit = (outcome == TP).astype(np.int8)
            p = walk_forward(x, hit, as_of, known, valid)
            ev = np.isfinite(p) & valid
            r = summary(p[ev], hit[ev], net[ev], as_of[ev])
            r["share_time"] = float((outcome[ev] == TIME).mean())
            results[f"{spec.key}_{side}"] = r
            print(spec.key, side, json.dumps(r)[:300], f"({time.time() - t0:.0f} s)", flush=True)
    args.out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
