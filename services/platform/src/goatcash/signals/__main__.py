"""`python -m goatcash.signals <polecenie>` (ADR-0011, E19a).

- `report --candles PLIK --out KATALOG [--derivatives PLIK] [--variants 24:1,168:1]
  [--threads N]`: raport
  przewagi (walk-forward każdego wariantu barier i strony) na świecach z eksportu
  (`goatcash.ml export`, artefakt `ml-candles` przebiegu `ml-report.yml`). Zapisuje
  `KATALOG/wyniki.json` (pełne liczby), `KATALOG/raport.md` (tabela) i
  `KATALOG/types.json` (propozycja statusów strażnika przy progu 0,60; do repo trafia tylko
  po przeglądzie, z przypiętym modelem dla typu włączonego).
- `train --candles PLIK --type H24_k1 --side long --out KATALOG`: model produkcyjny typu
  (artefakt bez pickle); wypisuje identyfikator i SHA-256 manifestu do `types.json`.
- `check`: wczytuje `types.json` (status równy wynikowi strażnika) i wypisuje typy.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _variants(text: str) -> list[tuple[int, float]]:
    out: list[tuple[int, float]] = []
    for item in text.split(","):
        h, k = item.split(":")
        out.append((int(h), float(k)))
    return out


def report(args: argparse.Namespace) -> int:
    from goatcash.signals._impl import report as rep  # noqa: PLC0415 (ciężkie importy)
    from goatcash.signals._impl.model import FIRST_FOLD_MS  # noqa: PLC0415

    t0 = time.time()
    f = rep.dataset_features(args.candles)
    if args.derivatives is not None:
        f = rep.with_derivatives(f, args.derivatives)
    _log(f"cechy {f.x.shape} ({time.time() - t0:.0f} s)")
    candles = pl.read_parquet(args.candles).cast({"ts": pl.Int64})
    results = rep.run_variants(candles, f, _variants(args.variants), threads=args.threads, log=_log)
    args.out.mkdir(parents=True, exist_ok=True)
    first = datetime.fromtimestamp(FIRST_FOLD_MS / 1000, UTC).date()
    last = datetime.fromtimestamp((int(f.as_of.max()) - 1) / 1000, UTC).date()  # ostatnia świeca
    period = (first.isoformat(), last.isoformat())
    doc = {
        "candles": args.candles.name,
        "period": {"from": period[0], "to": period[1]},
        "policy": rep.POLICY,
        "features": list(f.names),
        "results": results,
    }
    (args.out / "wyniki.json").write_text(json.dumps(doc, indent=1), "utf-8")
    table = rep.markdown(results)
    (args.out / "raport.md").write_text(table, "utf-8")
    types = rep.types_doc(
        results,
        args.version,
        f"python -m goatcash.signals report (świece {args.candles.name} do {period[1]}; "
        "pełny wynik: wyniki.json, raport.md)",
        period,
    )
    (args.out / "types.json").write_text(
        json.dumps(types, ensure_ascii=False, indent=1) + "\n", "utf-8"
    )
    print(table)
    return 0


def train(args: argparse.Namespace) -> int:
    from goatcash.signals._impl import report as rep  # noqa: PLC0415
    from goatcash.signals._impl.barriers import TP, BarrierSpec  # noqa: PLC0415
    from goatcash.signals._impl.model import fit, save  # noqa: PLC0415
    from goatcash.signals._impl.store import spec_of  # noqa: PLC0415

    spec: BarrierSpec = spec_of(args.type)
    f = rep.dataset_features(args.candles)
    candles = pl.read_parquet(args.candles).cast({"ts": pl.Int64})
    candles = candles.with_columns((pl.col("base") + "/" + pl.col("quote")).alias("pair"))
    outcome, _, known = rep.row_labels(candles, f, spec, args.side)
    valid = ((f.as_of % (rep.STEP_HOURS * 3_600_000)) == 0) & (outcome >= 0)
    hit = (outcome == TP).astype(np.int8)
    model = fit(f.x, hit, f.as_of, known, valid, feature_names=f.names, threads=args.threads)
    sha = save(model, args.out, meta={"type": spec.key, "side": args.side})
    print(json.dumps({"artifact_id": f"{spec.key}_{args.side}_{sha[:12]}", "manifest_sha256": sha}))
    return 0


def carry(args: argparse.Namespace) -> int:
    """Raport walk-forward i model carry (S9): cechy i etykiety z `signals._impl.carry`
    (te same funkcje co na żywo), polityka z produkcji, strażnik S8/S20."""
    import numpy as np  # noqa: PLC0415

    from goatcash.signals._impl import carry as cr  # noqa: PLC0415
    from goatcash.signals._impl import report as rep  # noqa: PLC0415
    from goatcash.signals._impl.governor import status  # noqa: PLC0415
    from goatcash.signals._impl.model import FIRST_FOLD_MS, fit, walk_forward  # noqa: PLC0415
    from goatcash.signals._impl.model import save as save_model  # noqa: PLC0415

    t0 = time.time()
    funding = pl.read_parquet(args.funding).cast({"ts": pl.Int64})
    premium = pl.read_parquet(args.premium).cast({"ts": pl.Int64})
    closes = pl.read_parquet(args.candles).cast({"ts": pl.Int64})
    bases = sorted(set(closes["base"].to_list()) & set(funding["base"].to_list()))
    step = cr.DECISION_EVERY_H * cr.HOUR_MS
    ts = closes["ts"].to_numpy()
    first = int(ts.min()) // step * step + 40 * cr.DAY_MS
    last = int(ts.max()) + cr.HOUR_MS
    as_ofs = list(range(first, last + 1, step))
    panel = cr.carry_panel(bases, as_ofs, funding, premium, closes)
    lab = cr.carry_labels(bases, as_ofs, funding, premium)
    df = panel.join(lab, on=["base", "as_of"], how="left").sort("as_of", "base")
    _log(f"carry: {df.height} wierszy ({time.time() - t0:.0f} s)")
    x = df.select(cr.FEATURES).to_numpy().astype(np.float64)
    net = df["net"].to_numpy().astype(np.float64)
    known_lab = np.isfinite(net)
    y = (np.nan_to_num(net, nan=-1.0) > 0).astype(np.int8)
    as_of = df["as_of"].to_numpy().astype(np.int64)
    known = np.where(known_lab, df["known"].to_numpy(), -1).astype(np.int64)
    pair_idx = np.array([bases.index(b) for b in df["base"].to_list()], dtype=np.int64)
    exit_ms = (as_of + cr.CARRY_HOURS * cr.HOUR_MS).astype(np.int64)
    valid = np.ones(as_of.shape[0], dtype=bool)
    p = walk_forward(
        x, y, as_of, known, valid, threads=args.threads, conservative=True, params=cr.PARAMS
    )
    ev = np.isfinite(p) & known_lab
    res = rep.summary(p[ev], y[ev], net[ev], as_of[ev], pair_idx=pair_idx[ev], exit_ms=exit_ms[ev])
    b = rep.backtest_at_threshold(res)
    sel = rep.policy_mask(p[ev], pair_idx[ev], as_of[ev], exit_ms[ev], 0.6)
    a_ev, n_ev, y_ev = as_of[ev][sel], net[ev][sel], y[ev][sel]
    years = (a_ev.astype("datetime64[ms]").astype("datetime64[Y]").astype(int) + 1970).tolist()

    def stats(m: np.ndarray) -> dict[str, float | int]:
        k = int(m.sum())
        return {
            "n": k,
            "hit_rate": round(float(y_ev[m].mean()), 6) if k else 0.0,
            "mean_net": round(float(n_ev[m].mean()), 8) if k else 0.0,
        }

    by_year = {str(yr): stats(np.array(years) == yr) for yr in sorted(set(years))}
    recent = stats(a_ev >= int(as_of[ev].max()) - cr.RECENT_DAYS * cr.DAY_MS)
    period = (
        datetime.fromtimestamp(FIRST_FOLD_MS / 1000, UTC).date().isoformat(),
        datetime.fromtimestamp((int(as_of[ev].max()) - 1) / 1000, UTC).date().isoformat(),
    )
    model = fit(
        x,
        y,
        as_of,
        known,
        valid,
        feature_names=cr.FEATURES,
        threads=args.threads,
        conservative=True,
        params=cr.PARAMS,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    sha = save_model(model, args.out / "model", meta={"type": "carry_168h", "exchange": "bybit"})
    doc = {
        "version": args.version,
        "source": f"python -m goatcash.signals carry (funding i premia {args.exchange}, "
        f"świece {args.candles.name}; pełny wynik: carry-raport.json)",
        "exchange": args.exchange,
        "hours": cr.CARRY_HOURS,
        "cost": cr.CARRY_COST,
        "period": {"from": period[0], "to": period[1]},
        "policy": cr.POLICY,
        "walk_forward": {
            "n": b.n,
            "hit_rate": round(b.hit_rate, 6),
            "mean_net": round(b.mean_net, 8),
            "months": b.months,
            "months_positive": b.months_positive,
            "mean_p": round(b.mean_p, 6),
        },
        "recent_365d": recent,
        "by_year": by_year,
        "status": status(b, []).value if cr.recent_ok(recent) else "wyłączony",
        "model": {"artifact_id": f"carry_168h_{sha[:12]}", "manifest_sha256": sha},
    }
    (args.out / "carry.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", "utf-8"
    )
    (args.out / "carry-raport.json").write_text(json.dumps(res, indent=1) + "\n", "utf-8")
    print(json.dumps(doc["walk_forward"]), doc["status"], f"carry_168h_{sha[:12]}")
    return 0


def check(_: argparse.Namespace) -> int:
    from goatcash.signals.api import load_types  # noqa: PLC0415

    cfg = load_types()
    for t in cfg.types:
        print(f"{t.key} {t.side}: {t.status.value} (walk-forward n={t.walk_forward.n})")
    print(f"włączone: {len(cfg.enabled)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m goatcash.signals", description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("report")
    r.add_argument("--candles", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--derivatives", type=Path, help="funding, OI i long/short (parquet)")
    r.add_argument("--variants", default="12:0.5,24:0.5,24:1,48:1,72:1.25,168:1")
    r.add_argument("--threads", type=int, default=4)
    r.add_argument("--version", default="raport")
    r.set_defaults(func=report)
    t = sub.add_parser("train")
    t.add_argument("--candles", type=Path, required=True)
    t.add_argument("--type", required=True)
    t.add_argument("--side", choices=("long", "short"), required=True)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--threads", type=int, default=4)
    t.set_defaults(func=train)
    k = sub.add_parser("carry")
    k.add_argument("--funding", type=Path, required=True)
    k.add_argument("--premium", type=Path, required=True)
    k.add_argument("--candles", type=Path, required=True)
    k.add_argument("--out", type=Path, required=True)
    k.add_argument("--exchange", default="bybit")
    k.add_argument("--threads", type=int, default=4)
    k.add_argument("--version", default="carry")
    k.set_defaults(func=carry)
    c = sub.add_parser("check")
    c.set_defaults(func=check)
    args = ap.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
