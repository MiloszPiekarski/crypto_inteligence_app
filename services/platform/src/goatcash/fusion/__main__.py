"""`python -m goatcash.fusion report`: raport fuzji walk-forward (roadmapa E9; G9p, P4).

`report --candles PLIK --until ISO|auto --out KATALOG`: na tych samych świecach (ten sam hash)
1. model ML jak `python -m goatcash.ml train` (walk-forward E8 z siatką); do fuzji trafiają
   tylko prognozy poza próbą z 00:00 UTC: walidacja foldów (wybrana kombinacja) i zbiór
   zamknięty modelu rozwojowego, nigdy model produkcyjny;
2. walk-forward agentów E7 (parametry foldu z danych znanych na jego początku);
3. walk-forward fuzji (`goatcash.fusion.api.run_fusion`), reguła awaryjna, ocena ryzyka;
4. raport `KATALOG/raport.md` (też na stdout, więc w logu przebiegu), parametry produkcyjne
   `KATALOG/params.json` i blok walk-forward modelu ML `KATALOG/ml_walkforward.json`.
Kod 1, gdy raport jest niekompletny. Opcje konfiguracji (krótsze okna, mniejsza siatka) służą
testom; raport podaje użyte wartości. Wszystkie chwile w UTC.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from goatcash.fusion.api import FusionParams, FusionResult
    from goatcash.ledger.api import Settlement
    from goatcash.ml.api import TrainResult


def _ms(text: str) -> int:
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise SystemExit("czas wymaga strefy (np. 2026-12-01T00:00:00Z)")
    return round(moment.timestamp() * 1000)


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


@dataclass
class Computed:
    """Wynik przebiegu (do zapisu i testów): fuzja, parametry, blok ML i jego źródła."""

    result: FusionResult
    params: FusionParams
    ml_block: dict[str, Any]
    ml_oos: list[Settlement]
    agents: list[Settlement]
    trained: TrainResult
    data_hash: str
    setup: str


def compute(args: argparse.Namespace) -> Computed:
    from goatcash.agents.api import (  # noqa: PLC0415
        WalkForwardConfig,
        load_registry,
        run_walk_forward,
    )
    from goatcash.fusion.api import (  # noqa: PLC0415
        FusionConfig,
        FusionParams,
        load_rules,
        load_templates,
        ml_walk_forward_block,
        production_params,
        run_fusion,
    )
    from goatcash.ml.api import (  # noqa: PLC0415
        AGENT_NAME,
        GRID,
        SplitConfig,
        TrainConfig,
        auto_until,
        build_dataset,
        ml_settlements,
        parquet_source,
        run,
    )

    t0 = time.perf_counter()
    rules = load_rules()
    load_templates(r.code for r in rules.rules)  # szablony sprawdzone przed długim przebiegiem
    source = parquet_source(Path(args.candles))
    until = auto_until(source) if args.until == "auto" else _ms(args.until)
    ml_config = TrainConfig(
        split=SplitConfig(
            holdout_days=args.holdout_days,
            min_train_days=args.min_train_days,
            val_days=args.val_days,
        ),
        grid=GRID[: args.grid],
        seed=args.seed,
        threads=args.threads,
        rounds=args.rounds,
    )
    data = build_dataset(source, until, seed=ml_config.seed)
    _log(f"zbiór ML: {data.n} wierszy, {len(data.pairs)} par")
    trained = run(data, ml_config, log=_log)
    # Prognozy ML poza próbą: walidacja foldów (wybrana kombinacja) i zbiór zamknięty modelu
    # rozwojowego; model produkcyjny (uczony na wszystkich danych) nigdy nie trafia do fuzji.
    ml_oos = [
        s for fold in trained.folds if fold.chosen for s in ml_settlements(fold.chosen, data.pairs)
    ]
    ml_oos += ml_settlements(trained.holdout, data.pairs)
    _log("walk-forward agentów E7 (te same świece)")
    e7 = run_walk_forward(
        source,
        data.pairs,
        until_ms=data.until_ms,
        specs=[s for s in load_registry() if s.name != AGENT_NAME],
        code_version=args.commit,
        config=WalkForwardConfig(warmup_days=args.e7_warmup_days, refit_days=args.e7_refit_days),
    )
    if e7.data_hash != data.candles_hash:
        raise SystemExit(f"hash świec E7 {e7.data_hash} ≠ hash zbioru ML {data.candles_hash}")
    agents = [s for s in e7.settlements() if s.forecast.key.agent != AGENT_NAME]
    config = FusionConfig(warmup_days=args.warmup_days, refit_days=args.refit_days)
    result = run_fusion(
        [*agents, *ml_oos], until_ms=data.until_ms, rules=rules, config=config, log=_log
    )
    period = f"{_iso(result.rows[0].day)} – {_iso(result.eval_start_ms)}"
    params = production_params(
        result,
        data_hash=data.candles_hash,
        cutoff=_iso(data.until_ms),
        code_version=args.commit,
        run=args.run,
        threshold_period=period,
    )
    if FusionParams.loads(params.dumps()).version != params.version:
        raise SystemExit("parametry fuzji nie przechodzą zapisu i odczytu bez zmian")
    ml_block = ml_walk_forward_block(ml_oos, agents, run=args.run, data_hash=data.candles_hash)
    setup = (
        f"Konfiguracja: ML zbiór zamknięty {args.holdout_days} dni, trening min."
        f" {args.min_train_days} dni, walidacja {args.val_days} dni, siatka {len(ml_config.grid)},"
        f" drzew {args.rounds}; E7 rozgrzewka {args.e7_warmup_days} dni, ponowne dopasowanie co"
        f" {args.e7_refit_days} dni; czas obliczeń {time.perf_counter() - t0:.0f} s."
    )
    return Computed(result, params, ml_block, ml_oos, agents, trained, data.candles_hash, setup)


def report_main(args: argparse.Namespace) -> int:
    from goatcash.fusion._impl.ablation import ablate  # noqa: PLC0415
    from goatcash.fusion._impl.ablation import markdown as ablation_markdown  # noqa: PLC0415
    from goatcash.fusion.api import load_rules, missing_sections, render  # noqa: PLC0415

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    c = compute(args)
    text = render(
        c.result,
        c.params,
        c.ml_block,
        run=args.run,
        commit=args.commit,
        data_hash=c.data_hash,
        setup=c.setup,
    )
    # E9-4: ablacje i udział Shapleya na tych samych wierszach poza próbą (pełny walk-forward
    # na każdą koalicję agentów)
    ablation = ablate(
        c.result.rows, until_ms=c.result.until_ms, rules=load_rules(), config=c.result.config
    )
    text += "\n\n" + ablation_markdown(ablation) + "\n"
    (out / "raport.md").write_text(text, encoding="utf-8")
    (out / "params.json").write_text(c.params.dumps(), encoding="utf-8")
    (out / "ml_walkforward.json").write_text(
        json.dumps(c.ml_block, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(text)
    missing = missing_sections(text)
    if missing:
        _log(f"raport niekompletny: brak {missing}")
        return 1
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    from goatcash.agents.api import WalkForwardConfig  # noqa: PLC0415
    from goatcash.fusion.api import FusionConfig  # noqa: PLC0415
    from goatcash.ml.api import (  # noqa: PLC0415
        DEFAULT_SEED,
        DEFAULT_THREADS,
        GRID,
        NUM_BOOST_ROUND,
        SplitConfig,
    )

    parser = argparse.ArgumentParser(prog="python -m goatcash.fusion")
    sub = parser.add_subparsers(dest="command", required=True)
    rep = sub.add_parser("report", help="walk-forward fuzji, reguła awaryjna, raport G9p")
    rep.add_argument("--candles", required=True)
    rep.add_argument("--until", required=True, help="granica danych ISO 8601 ze strefą albo auto")
    rep.add_argument("--out", required=True)
    rep.add_argument("--seed", type=int, default=DEFAULT_SEED)
    rep.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    split = SplitConfig()
    rep.add_argument("--holdout-days", type=int, default=split.holdout_days)
    rep.add_argument("--min-train-days", type=int, default=split.min_train_days)
    rep.add_argument("--val-days", type=int, default=split.val_days)
    rep.add_argument("--grid", type=int, default=len(GRID))
    rep.add_argument("--rounds", type=int, default=NUM_BOOST_ROUND)
    e7 = WalkForwardConfig()
    rep.add_argument("--e7-warmup-days", type=int, default=e7.warmup_days)
    rep.add_argument("--e7-refit-days", type=int, default=e7.refit_days)
    fusion = FusionConfig()
    rep.add_argument("--warmup-days", type=int, default=fusion.warmup_days)
    rep.add_argument("--refit-days", type=int, default=fusion.refit_days)
    rep.add_argument("--run", default="lokalnie", help="opis przebiegu do raportu (np. ID)")
    rep.add_argument("--commit", default=os.environ.get("GITHUB_SHA", ""))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    return report_main(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
