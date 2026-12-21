"""Badanie M3 na historii z serwera: `python -m goatcash.brain study` (krok M3 c).

Dla każdej pary historii (świece 1 min z REST, znane od t + 65 s, M44) i każdej rodziny:
`study_family` na danych **przed zamrożonym okresem** (ostatnie `FROZEN_DAYS` dni historii,
używane raz, na końcu, do części ekonomicznej G20c). Okna: trening 60%, kalibracja 20%,
dowód 20% okresu przed zamrożeniem, embargo = limit czasu rodziny. Każda próba ma wpis
w rejestrze prób M2 (DSR i Holm liczą próby). Raport w Markdown albo JSON; kod 1, gdy
żadna para nie ma historii.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import polars as pl

from goatcash.backtest.api import Trial, TrialRegistry, code_hash, module_sources, run_trial
from goatcash.brain._impl.scanners import FAMILIES, ScanParams, scan
from goatcash.brain._impl.study import StudyConfig, study_family

DAY_MS = 86_400_000
FROZEN_DAYS = 182
KNOWN_AFTER_MS = 65_000


def family_minutes(family: str, p: ScanParams) -> int:
    return {
        "breakout": p.breakout_minutes,
        "mean_reversion": p.reversion_minutes,
        "squeeze": p.squeeze_minutes,
        "carry": p.carry_minutes,
    }[family]


def load_candles(root: Path, exchange: str, market: str, symbol: str) -> pl.DataFrame:
    files = sorted((root / exchange / market / symbol).glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"brak historii {exchange}/{market}/{symbol}")
    frame = pl.concat([pl.read_parquet(f) for f in files]).unique("ts_ms", keep="last")
    return frame.sort("ts_ms").select(
        pl.col("ts_ms").cast(pl.Int64),
        "open",
        "high",
        "low",
        "close",
        pl.col("volume_base").alias("volume"),
        (pl.col("ts_ms").cast(pl.Int64) + KNOWN_AFTER_MS).alias("known_at_ms"),
    )


def load_funding(root: Path, exchange: str, symbol: str) -> pl.DataFrame | None:
    path = root / "derivs" / exchange / "funding" / f"{symbol}.parquet"
    return pl.read_parquet(path).select("ts_ms", "value").drop_nulls() if path.is_file() else None


def study_pair(  # noqa: PLR0913, PLR0917
    root: Path,
    exchange: str,
    market: str,
    symbol: str,
    families: Sequence[str],
    registry: TrialRegistry,
    code: str,
    *,
    frozen: bool = False,
) -> dict[str, Any]:
    """Bez `frozen`: dane przed zamrożonym okresem, okna 60/20/20%. Z `frozen`: jedna próba
    na zamrożonym okresie (dowód = ostatnie `FROZEN_DAYS` dni, trening i kalibracja = 75/25%
    okresu wcześniej); powtórka dla tej samej pary i rodziny jest odrzucana."""
    full = load_candles(root, exchange, market, symbol)
    end = int(full["ts_ms"][-1])
    frozen_start = end - FROZEN_DAYS * DAY_MS
    before = full.filter(pl.col("ts_ms") < frozen_start)
    if before.height < 10 * 1440:
        return {"error": "za krótka historia przed zamrożonym okresem"}
    first = int(before["ts_ms"][0])
    span = frozen_start - first
    if frozen:
        frame = full
        t_calib, t_proof = first + int(0.75 * span), frozen_start
    else:
        frame = before  # zamrożony okres nietknięty
        t_calib, t_proof = first + int(0.6 * span), first + int(0.8 * span)
    perp = market == "perp"
    funding = load_funding(root, exchange, symbol) if perp else None
    params = ScanParams()
    cands = scan(frame, perp=perp, funding=funding, params=params)
    out: dict[str, Any] = {"frozen_from_ms": frozen_start, "frozen": frozen, "families": {}}
    pair_name = f"{exchange}-{market}-{symbol}"
    for family in families:
        trial_family = f"m3-frozen-{family}" if frozen else f"m3-{family}"
        if frozen and any(e["name"] == pair_name for e in registry.family(trial_family)):
            out["families"][family] = {
                "status": "odrzucone: zamrożony okres już użyty (jedna próba)"
            }
            continue
        cfg = StudyConfig(
            family=family,
            t_calib=t_calib,
            t_proof=t_proof,
            embargo_ms=family_minutes(family, params) * 60_000,
            perp=perp,
        )
        trial = Trial(
            trial_family,
            pair_name,
            {"min_agree": cfg.min_agree, "n_models": cfg.ensemble.n_models},
            (first, end + 60_000 if frozen else frozen_start),
            code,
            f"{exchange}/{market}/{symbol}:{frame.height}",
        )

        def go(cfg: StudyConfig = cfg) -> dict[str, Any]:
            return study_family(frame, cfg, funding, cands)

        def metrics(r: dict[str, Any]) -> dict[str, Any]:
            keep = ("status", "episodes", "coverage_80", "without_ml", "with_ml", "difference")
            return {k: r.get(k) for k in keep}

        _, result = run_trial(registry, trial, go, metrics)
        out["families"][family] = result
    return out


def render(report: dict[str, Any]) -> str:
    lines = [
        "# Mózg AI M3: badanie rodzin na historii przed zamrożonym okresem",
        "",
        f"Kod {report['code_hash'][:12]}; zamrożony okres: ostatnie {FROZEN_DAYS} dni historii "
        "(nietknięty). Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność ≥ 14/20 "
        "i mediana > 0. Dolne granice z korektą Holma (α rodzinne 0,005, M53).",
        "",
        "| Para | Rodzina | Epizody | Pokrycie 80% | Bez ML: n / śr. / dolna"
        " | Z ML: n / śr. / dolna | Różnica / dolna |",
        "| ---- | ------- | ------- | ------------ | -----------------------"
        " | ---------------------- | --------------- |",
    ]
    for pair, data in report["pairs"].items():
        if "error" in data:
            lines.append(f"| {pair} | — | {data['error']} | | | | |")
            continue
        for fam, r in data["families"].items():
            if r.get("status") != "ok":
                lines.append(f"| {pair} | {fam} | {r.get('episodes')} | {r.get('status')} | | | |")
                continue
            wo: dict[str, Any] = r["without_ml"]
            wm: dict[str, Any] = r["with_ml"]
            d: dict[str, Any] = r["difference"] or {}
            lines.append(
                f"| {pair} | {fam} | {r['episodes']} | {r['coverage_80']} | "
                f"{wo['n']} / {wo['mean_r']} / {wo['lower_r']} | "
                f"{wm.get('n')} / {wm.get('mean_r', '—')} / {wm.get('lower_r', '—')} | "
                f"{d.get('diff_r', '—')} / {d.get('lower_r', '—')} |"
            )
    lines += [
        "",
        "Brak przewagi raportujemy tak samo jak przewagę; karty A/B dopiero po "
        "części ekonomicznej G20c na zamrożonym okresie (jedna próba).",
    ]
    return "\n".join(lines)


def study_from_args(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain study")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--exchange", default="okx", choices=("okx", "bybit"))
    parser.add_argument("--market", default="perp", choices=("spot", "perp"))
    parser.add_argument("--symbols", nargs="+")
    parser.add_argument("--families", nargs="+", default=list(FAMILIES), choices=FAMILIES)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--frozen", action="store_true", help="jedna próba na zamrożonym okresie (G20c)"
    )
    args = parser.parse_args(argv)
    started = time.monotonic()
    registry = TrialRegistry(args.registry)
    registry.verify()
    base = args.history_root / args.exchange / args.market
    symbols = args.symbols or sorted(p.name for p in base.iterdir() if p.is_dir())
    code = code_hash(module_sources(Path(__file__).parent))
    report: dict[str, Any] = {"code_hash": code, "frozen": args.frozen, "pairs": {}}
    for symbol in symbols:
        try:
            report["pairs"][symbol] = study_pair(
                args.history_root,
                args.exchange,
                args.market,
                symbol,
                args.families,
                registry,
                code,
                frozen=args.frozen,
            )
        except FileNotFoundError as exc:
            report["pairs"][symbol] = {"error": str(exc)}
    report["seconds"] = round(time.monotonic() - started, 1)
    sys.stdout.write(
        json.dumps(report, ensure_ascii=False, indent=1) if args.json else render(report)
    )
    sys.stdout.write("\n")
    ok = [p for p in report["pairs"].values() if "error" not in p]
    return 0 if ok else 1
