"""`python -m goatcash.ml <polecenie>`: trening i raport modelu ML (roadmapa E8, ścieżka pracy).

- `export-candles --until ISO|today --out PLIK|-`: migawka `candles_ref` do Parquet z bazy
  (`GOATCASH_DATABASE_URL`; na staging jednorazowy kontener worker z kontem `goatcash_worker`,
  jak raport E7) w sesji tylko do odczytu. Na stdout (`-`) dla SSH.
  `today` = 00:00 UTC bieżącej doby (liczone tam, gdzie działa eksport).
- `train --candles PLIK --until ISO|auto --out KATALOG`: zbiór (cechy fs-1p, etykiety 24 h,
  strażnik wycieku), walk-forward z siatką, ocena na zbiorze zamkniętym, artefakt agenta
  `ml_forecaster` (`KATALOG/artifact`) i raport (`KATALOG/raport.md`, też na stdout).
  Kod 1, gdy raport jest niekompletny (brak sekcji), więc zielony przebieg = raport gotowy.
  `auto` = 00:00 UTC doby zamknięcia ostatniej świecy w pliku. Opcje `--holdout-days`,
  `--min-train-days`, `--val-days`, `--grid`, `--rounds` zmieniają konfigurację (testy);
  raport podaje użyte wartości.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from goatcash.features.api import RefCandleSource
    from goatcash.ml.api import TrainResult


def _ms(text: str) -> int:
    if text == "today":
        now = round(time.time() * 1000)
        return now - now % 86_400_000
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise SystemExit("czas wymaga strefy (np. 2026-12-01T00:00:00Z)")
    return round(moment.timestamp() * 1000)


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"brak zmiennej środowiska {name}")
    return value


def export_main(until: str, out: str) -> int:
    from goatcash.features.api import PostgresRefSource  # noqa: PLC0415
    from goatcash.ml._impl.export import (  # noqa: PLC0415
        candles_frame,
        connect_readonly,
        write_parquet,
    )

    conn = connect_readonly(_env("GOATCASH_DATABASE_URL"))
    data = write_parquet(candles_frame(PostgresRefSource(conn), _ms(until)))
    if out == "-":
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    else:
        Path(out).write_bytes(data)
    print(
        f"export-candles: {len(data)} B, sha256 {hashlib.sha256(data).hexdigest()}", file=sys.stderr
    )
    return 0


def compare_e7(source: RefCandleSource, result: TrainResult, commit: str) -> str:
    """Walk-forward agentów E7 na tych samych świecach i porównanie na zbiorze zamkniętym."""
    from goatcash.agents.api import load_registry, run_walk_forward  # noqa: PLC0415
    from goatcash.ml._impl.compare import compare, ml_settlements, render  # noqa: PLC0415
    from goatcash.ml._impl.report import utc  # noqa: PLC0415

    data, plan = result.data, result.plan
    print("walk-forward agentów E7 (te same świece)", file=sys.stderr, flush=True)
    agents = run_walk_forward(
        source, data.pairs, until_ms=data.until_ms, specs=load_registry(), code_version=commit
    )
    if agents.data_hash != data.candles_hash:
        raise SystemExit(
            f"hash świec E7 {agents.data_hash} ≠ hash zbioru ML {data.candles_hash}: inne dane"
        )
    rows = compare(
        ml_settlements(result.holdout, data.pairs),
        agents.settlements(),
        start_ms=plan.holdout_start_ms,
        end_ms=data.until_ms,
    )
    window = f"{utc(plan.holdout_start_ms)} – {utc(data.until_ms)}"
    return render(rows, data_hash=data.candles_hash, window=window)


def train_main(args: argparse.Namespace) -> int:
    from goatcash.ml._impl.artifact import save  # noqa: PLC0415
    from goatcash.ml._impl.compare import SECTION as COMPARE  # noqa: PLC0415
    from goatcash.ml._impl.dataset import build_dataset  # noqa: PLC0415
    from goatcash.ml._impl.export import auto_until, parquet_source  # noqa: PLC0415
    from goatcash.ml._impl.labels import HORIZON_HOURS_BY_NAME  # noqa: PLC0415
    from goatcash.ml._impl.pipeline import GRID, TrainConfig, run  # noqa: PLC0415
    from goatcash.ml._impl.report import (  # noqa: PLC0415
        SECTIONS,
        missing_sections,
        out_of_sample_calibration,
        render,
    )
    from goatcash.ml._impl.splits import SplitConfig  # noqa: PLC0415

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    source = parquet_source(Path(args.candles))
    config = TrainConfig(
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
    until = auto_until(source) if args.until == "auto" else _ms(args.until)
    hours = HORIZON_HOURS_BY_NAME[args.horizon]
    if args.compare_e7 and args.horizon != "1d":
        print("porównanie z agentami E7 tylko dla horyzontu 1d", file=sys.stderr)
        return 2
    agent = "ml_forecaster" if args.horizon == "1d" else f"ml_forecaster_{args.horizon}"
    data = build_dataset(source, until, seed=config.seed, horizon_hours=hours)
    print(f"zbiór: {data.n} wierszy, {len(data.pairs)} par", file=sys.stderr, flush=True)
    result = run(data, config, log=lambda m: print(m, file=sys.stderr, flush=True))
    artifact = save(result, out / "artifact", commit=args.commit)
    extra = compare_e7(source, result, args.commit) if args.compare_e7 else ""
    text = render(result, run=args.run, commit=args.commit, extra=extra)
    experimental = out_of_sample_calibration(result).experimental
    # Pełny SHA-256 manifestu: przypięcie wymaga go w `agents/config/<agent>.json`
    # (lekcja E8: z sesji nie da się pobrać artefaktu przebiegu, więc musi być w raporcie).
    text += (
        f"\nArtefakt `{agent}` (horyzont {args.horizon}): `{artifact.artifact_id}`, SHA-256"
        f" manifestu `{artifact.manifest_sha256}`.\n\n"
        f"Przypięcie (`agents/config/{agent}.json`, tylko po przeglądzie raportu):\n\n"
        "```json\n"
        f'{{"artifact_id": "{artifact.artifact_id}",'
        f' "manifest_sha256": "{artifact.manifest_sha256}",'
        f' "experimental": {"true" if experimental else "false"}}}\n'
        "```\n"
    )
    (out / "raport.md").write_text(text, encoding="utf-8")
    print(text)
    missing = missing_sections(text, (*SECTIONS, *((COMPARE,) if args.compare_e7 else ())))
    if missing:
        print(f"raport niekompletny: brak {missing}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    from goatcash.ml._impl.models import NUM_BOOST_ROUND  # noqa: PLC0415
    from goatcash.ml._impl.pipeline import DEFAULT_SEED, DEFAULT_THREADS, GRID  # noqa: PLC0415
    from goatcash.ml._impl.splits import SplitConfig  # noqa: PLC0415

    parser = argparse.ArgumentParser(prog="python -m goatcash.ml")
    sub = parser.add_subparsers(dest="command", required=True)
    exp = sub.add_parser("export-candles", help="migawka candles_ref do Parquet (tylko odczyt)")
    exp.add_argument("--until", required=True, help="granica danych, ISO 8601 ze strefą")
    exp.add_argument("--out", required=True, help="plik albo - (stdout)")
    tr = sub.add_parser("train", help="trening walk-forward, artefakt i raport")
    tr.add_argument("--candles", required=True)
    tr.add_argument("--until", required=True)
    tr.add_argument("--out", required=True)
    tr.add_argument("--seed", type=int, default=DEFAULT_SEED)
    tr.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    defaults = SplitConfig()
    tr.add_argument("--holdout-days", type=int, default=defaults.holdout_days)
    tr.add_argument("--min-train-days", type=int, default=defaults.min_train_days)
    tr.add_argument("--val-days", type=int, default=defaults.val_days)
    tr.add_argument("--grid", type=int, default=len(GRID), help="liczba kombinacji siatki")
    tr.add_argument("--rounds", type=int, default=NUM_BOOST_ROUND)
    tr.add_argument(
        "--horizon",
        choices=("4h", "1d", "7d"),
        default="1d",
        help="horyzont etykiety (E8 pełne: także 4h i 7d)",
    )
    tr.add_argument(
        "--compare-e7",
        action="store_true",
        help="porównanie z agentami E7 i punktami odniesienia (walk-forward E7, te same świece)",
    )
    tr.add_argument("--run", default="lokalnie", help="opis przebiegu do raportu (np. ID)")
    tr.add_argument("--commit", default=os.environ.get("GITHUB_SHA", ""))
    args = parser.parse_args(argv)
    if args.command == "export-candles":
        return export_main(args.until, args.out)
    return train_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
