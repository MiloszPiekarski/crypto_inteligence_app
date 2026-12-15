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
    """Raport walk-forward i model carry (S9, S11): ta sama procedura co cotygodniowy trening
    w workerze (`signals._impl.carry_train`); wynik do `config/carry` w pakiecie."""
    from goatcash.signals._impl.carry_train import train_carry, write_package  # noqa: PLC0415

    t0 = time.time()
    t = train_carry(
        pl.read_parquet(args.funding).cast({"ts": pl.Int64}),
        pl.read_parquet(args.premium).cast({"ts": pl.Int64}).select("base", "ts", "close"),
        pl.read_parquet(args.candles).cast({"ts": pl.Int64}).select("base", "ts", "close"),
        version=args.version,
        source=f"python -m goatcash.signals carry (funding i premia {args.exchange}, "
        f"świece {args.candles.name}; pełny wynik: carry-raport.json)",
        exchange=args.exchange,
        trained_at=datetime.now(UTC),
        threads=args.threads,
        log=_log,
    )
    write_package(t, args.out)
    _log(f"carry: gotowe ({time.time() - t0:.0f} s)")
    print(json.dumps(t.doc["walk_forward"]), json.dumps(t.doc["entry_1h"]["recent_365d"]),
          t.doc["status"], t.doc["model"]["artifact_id"])  # fmt: skip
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
