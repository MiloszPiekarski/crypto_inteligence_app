"""Badanie M3 na historii z serwera: `python -m goatcash.brain study` (krok M3 c, M54, M55).

Zamrożony okres jest **stały** (decyzja M55, recenzja G20c P3): [`FROZEN_FROM_MS`,
`FROZEN_TO_MS`) = 22.06–21.12.2026. Bez `--frozen` świece czytamy z filtrem
`ts < FROZEN_FROM_MS` już przy odczycie Parquet, więc badanie nie widzi zamrożonego okresu.
Okna: trening 60%, kalibracja 20%, dowód 20%, embargo = limit czasu rodziny.

`--frozen` (dowód G20c): jedna próba na parę i rodzinę, dowód = zamrożony okres, trening
i kalibracja = 75/25% danych przed nim. Warunki (recenzja G20c P1):
- rodzina musi mieć wcześniej próbę walk-forward z ≥ 300 epizodami (G20c, część
  ekonomiczna), inaczej odmowa bez zużycia próby;
- powtórka jest odrzucana, a raport pokazuje wynik zapisany w rejestrze za pierwszym razem;
- wynik każdej pary trafia od razu do pliku w `--out-dir` (przerwany przebieg nie gubi
  liczb zużytych prób);
- kod 1, gdy któraś rodzina pary z historią nie ma świeżego statusu `ok`.

Wszystkie podzbiory przebiegu (para × rodzina × {bez ML, z ML, różnica}) dostają jeden Holm
krokowy (`holm_decisions`, α rodzinne 0,005, M53); raport podaje p, odchylenie i poziom.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from goatcash.backtest.api import Trial, TrialRegistry, code_hash, module_sources, run_trial
from goatcash.brain._impl.context import (
    FEATURE_SET,
    MARKET_SYMBOL,
    Context,
    funding_context,
    market_context,
)
from goatcash.brain._impl.evidence import MIN_BLOCKS, holm_decisions
from goatcash.brain._impl.labels import Costs, Entry, Exits
from goatcash.brain._impl.results import FRAGILE
from goatcash.brain._impl.scanners import FAMILIES, HOURLY, ScanParams, scan_all
from goatcash.brain._impl.study import (
    FamilyEpisodes,
    StudyConfig,
    decision_dict,
    evaluate_episodes,
    family_episodes,
    pool_episodes,
    stat_from_dict,
)

DAY_MS = 86_400_000
FROZEN_FROM_MS = int(datetime(2026, 6, 22, tzinfo=UTC).timestamp() * 1000)
FROZEN_TO_MS = int(datetime(2026, 12, 21, tzinfo=UTC).timestamp() * 1000)
FROZEN_DAYS = (FROZEN_TO_MS - FROZEN_FROM_MS) // DAY_MS
KNOWN_AFTER_MS = 65_000
MIN_WALK_FORWARD_EPISODES = 300
PROOF_FROM = 0.8  # część historii przed oknem dowodu walk-forward


FEATURES_DEFAULT = f"fm-1+{FEATURE_SET}"
FEATURE_CHOICES = ("fm-1", FEATURES_DEFAULT)


def family_minutes(family: str, p: ScanParams) -> int:
    return {
        "breakout": p.breakout_minutes,
        "mean_reversion": p.reversion_minutes,
        "squeeze": p.squeeze_minutes,
        "carry": p.carry_minutes,
    }[family]


def load_candles(
    root: Path, exchange: str, market: str, symbol: str, *, until_ms: int
) -> pl.DataFrame:
    """Świece pary z filtrem `ts < until_ms` przy odczycie (dane późniejsze nie są czytane)."""
    files = sorted((root / exchange / market / symbol).glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"brak historii {exchange}/{market}/{symbol}")
    lazy = pl.concat([pl.scan_parquet(f) for f in files]).filter(pl.col("ts_ms") < until_ms)
    frame = lazy.collect().unique("ts_ms", keep="last")
    return frame.sort("ts_ms").select(
        pl.col("ts_ms").cast(pl.Int64),
        "open",
        "high",
        "low",
        "close",
        pl.col("volume_base").alias("volume"),
        (pl.col("ts_ms").cast(pl.Int64) + KNOWN_AFTER_MS).alias("known_at_ms"),
    )


def frame_hash(frame: pl.DataFrame) -> str:
    """SHA-256 świec (ts, OHLCV) w kolejności czasu: hash danych próby w rejestrze."""
    digest = hashlib.sha256()
    for col in ("ts_ms", "open", "high", "low", "close", "volume"):
        digest.update(frame[col].to_numpy().tobytes())
    return digest.hexdigest()


def load_funding(root: Path, exchange: str, symbol: str, until_ms: int) -> pl.DataFrame | None:
    path = root / "derivs" / exchange / "funding" / f"{symbol}.parquet"
    if not path.is_file():
        return None
    return (
        pl.scan_parquet(path)
        .filter(pl.col("ts_ms") < until_ms)
        .select("ts_ms", "value")
        .drop_nulls()
        .collect()
    )


def trial_family(family: str, params: ScanParams, *, frozen: bool, entry: Entry = "market") -> str:
    """Rodzina prób w rejestrze; horyzont godzinowy (M60), wejście z limitem (M61)
    i wyjście na raty (BA-18) to osobne rodziny `…-1h`, `…-limit`, `…-scaled`."""
    base = f"m3-frozen-{family}" if frozen else f"m3-{family}"
    if params.bar_minutes != 1:
        base += f"-{params.bar_minutes // 60}h"
    if entry != "market":
        base += f"-{entry}"
    return base if params.exits == "single" else f"{base}-{params.exits}"


def frozen_used(
    registry: TrialRegistry, family: str, name: str, params: ScanParams, entry: Entry
) -> list[dict[str, Any]]:
    """Zużyte próby na zamrożonym okresie. Inny plan wyjścia to ta sama hipoteza, więc nie daje
    drugiej próby (BA-18)."""
    plans: tuple[Exits, ...] = ("single", "scaled")
    names = [
        trial_family(family, replace(params, exits=x), frozen=True, entry=entry) for x in plans
    ]
    return [e for n in names for e in registry.family(n) if e["name"] == name]


def _walk_forward_ok(
    registry: TrialRegistry,
    family: str,
    pair: str,
    params: ScanParams | None = None,
    entry: Entry = "market",
) -> bool:
    fam = trial_family(family, params or ScanParams(), frozen=False, entry=entry)
    return any(
        e["name"] == pair
        and e["status"] == "ok"
        and (e["metrics"].get("episodes") or 0) >= MIN_WALK_FORWARD_EPISODES
        for e in registry.family(fam)
    )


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
    collect: dict[str, list[FamilyEpisodes]] | None = None,
    params: ScanParams | None = None,
    entry: Entry = "market",
    market_ctx: pl.DataFrame | None = None,
    features: str = FEATURES_DEFAULT,
) -> dict[str, Any]:
    """Badanie jednej pary. `market_ctx`: cechy rynku `market_context` (M64; używane, gdy
    `features` zawiera `fc-1`). Z `collect` (badanie łączne, `--pooled`) para tylko dokłada
    epizody rodzin z `collect` i nie ma własnych prób (M59: Holm tylko na podzbiorach
    łącznych)."""
    until = FROZEN_TO_MS if frozen else FROZEN_FROM_MS
    frame = load_candles(root, exchange, market, symbol, until_ms=until)
    before = frame.filter(pl.col("ts_ms") < FROZEN_FROM_MS)
    if before.height < 10 * 1440:
        return {"error": "za krótka historia przed zamrożonym okresem"}
    first = int(before["ts_ms"][0])
    span = FROZEN_FROM_MS - first
    if frozen:
        t_calib, t_proof = first + int(0.75 * span), FROZEN_FROM_MS
    else:
        t_calib, t_proof = first + int(0.6 * span), first + int(PROOF_FROM * span)
    perp = market == "perp"
    funding = load_funding(root, exchange, symbol, until) if perp else None
    context = (
        Context(
            market_ctx,
            funding_context(funding if perp else load_funding(root, exchange, symbol, until)),
        )
        if FEATURE_SET in features
        else None
    )
    params = params or ScanParams()
    digest = frame_hash(frame)
    out: dict[str, Any] = {
        "frozen": frozen,
        "frozen_from_ms": FROZEN_FROM_MS,
        "frozen_to_ms": FROZEN_TO_MS,
        "data_hash": digest,
        "first_ms": first,
        "families": {},
    }
    pair_name = f"{exchange}-{market}-{symbol}"
    cands = None
    for family in families:
        cfg = StudyConfig(
            family=family,
            t_calib=t_calib,
            t_proof=t_proof,
            embargo_ms=family_minutes(family, params) * 60_000,
            perp=perp,
            scan_params=params,
            entry_mode=entry,
            min_blocks=0 if frozen else MIN_BLOCKS,
        )
        if collect is not None:
            if family in collect:
                if cands is None:
                    cands = scan_all(frame, perp=perp, funding=funding, params=params)
                collect[family].append(family_episodes(frame, cfg, funding, cands, context))
            continue
        fam_name = trial_family(family, params, frozen=frozen, entry=entry)
        if frozen:
            used = frozen_used(registry, family, pair_name, params, entry)
            if used:
                out["families"][family] = {
                    "status": "odrzucone: zamrożony okres już użyty (jedna próba)",
                    "first_result": used[0]["metrics"],
                    "first_trial": used[0]["n"],
                }
                continue
            if not _walk_forward_ok(registry, family, pair_name, params, entry):
                out["families"][family] = {
                    "status": f"odmowa: brak próby walk-forward z ≥ {MIN_WALK_FORWARD_EPISODES} "
                    "epizodami (próba na zamrożonym okresie niezużyta)"
                }
                continue
        if cands is None:
            cands = scan_all(frame, perp=perp, funding=funding, params=params)
        trial = Trial(
            fam_name,
            pair_name,
            {"min_agree": cfg.min_agree, "n_models": cfg.ensemble.n_models, "features": features},
            (first, until),
            code,
            digest,
        )

        def go(cfg: StudyConfig = cfg, cands: Any = cands) -> dict[str, Any]:
            return evaluate_episodes(family_episodes(frame, cfg, funding, cands, context), cfg)

        def metrics(r: dict[str, Any]) -> dict[str, Any]:
            return dict(r)  # pełny wynik (lata, reżimy, podzbiory): do odtworzenia raportu

        number, result = run_trial(registry, trial, go, metrics)
        out["families"][family] = {**result, "trial": number}
    return out


def pooled_name(exchange: str, market: str) -> str:
    return f"{exchange}-{market}-pooled"


def pooled_allowed(  # noqa: PLR0913
    registry: TrialRegistry,
    families: Sequence[str],
    name: str,
    params: ScanParams,
    *,
    frozen: bool,
    entry: Entry = "market",
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Rodziny do badania łącznego i powody odmowy (te same zasady co dla pary: na zamrożonym
    okresie jedna próba i tylko po próbie walk-forward z ≥ 300 epizodami, M55, M56)."""
    if not frozen:
        return list(families), {}
    allowed: list[str] = []
    refused: dict[str, dict[str, Any]] = {}
    for family in families:
        used = frozen_used(registry, family, name, params, entry)
        if used:
            refused[family] = {
                "status": "odrzucone: zamrożony okres już użyty (jedna próba)",
                "first_result": used[0]["metrics"],
                "first_trial": used[0]["n"],
            }
        elif not _walk_forward_ok(registry, family, name, params, entry):
            refused[family] = {
                "status": f"odmowa: brak próby walk-forward z ≥ {MIN_WALK_FORWARD_EPISODES} "
                "epizodami (próba na zamrożonym okresie niezużyta)"
            }
        else:
            allowed.append(family)
    return allowed, refused


def study_pooled(  # noqa: PLR0913, PLR0917
    collected: dict[str, list[FamilyEpisodes]],
    refused: dict[str, dict[str, Any]],
    pairs: dict[str, Any],
    exchange: str,
    market: str,
    registry: TrialRegistry,
    code: str,
    params: ScanParams,
    *,
    frozen: bool = False,
    entry: Entry = "market",
    features: str = FEATURES_DEFAULT,
) -> dict[str, Any]:
    """Badanie łączne (M59): jeden zespół na rodzinę ze wszystkich par (karta M3: „zespół
    20 modeli z jego rodziny setupów”). Okna na wspólnym kalendarzu od najwcześniejszej świecy
    par do granicy zamrożenia (te same proporcje co dla pary: 60/80% walk-forward, 75% przy
    zamrożonym okresie), więc trening żadnej pary nie widzi okresu dowodu innej."""
    with_history = {k: v for k, v in pairs.items() if "error" not in v}
    until = FROZEN_TO_MS if frozen else FROZEN_FROM_MS
    out: dict[str, Any] = {"frozen": frozen, "families": dict(refused)}
    if not with_history:
        return {**out, "error": "brak par z historią"}
    first = min(int(v["first_ms"]) for v in with_history.values())
    span = FROZEN_FROM_MS - first
    if frozen:
        t_calib, t_proof = first + int(0.75 * span), FROZEN_FROM_MS
    else:
        t_calib, t_proof = first + int(0.6 * span), first + int(PROOF_FROM * span)
    digest = hashlib.sha256(
        "".join(f"{k}:{v['data_hash']};" for k, v in sorted(with_history.items())).encode()
    ).hexdigest()
    out.update(
        data_hash=digest,
        first_ms=first,
        t_calib=t_calib,
        t_proof=t_proof,
        symbols=sorted(with_history),
    )
    name = pooled_name(exchange, market)
    for family, parts in collected.items():
        cfg = StudyConfig(
            family=family,
            t_calib=t_calib,
            t_proof=t_proof,
            embargo_ms=family_minutes(family, params) * 60_000,
            perp=market == "perp",
            scan_params=params,
            entry_mode=entry,
            min_blocks=0 if frozen else MIN_BLOCKS,
        )
        trial = Trial(
            trial_family(family, params, frozen=frozen, entry=entry),
            name,
            {
                "min_agree": cfg.min_agree,
                "n_models": cfg.ensemble.n_models,
                "pairs": len(parts),
                "features": features,
            },
            (first, until),
            code,
            digest,
        )

        def go(cfg: StudyConfig = cfg, parts: Any = parts) -> dict[str, Any]:
            return evaluate_episodes(pool_episodes(parts), cfg)

        number, result = run_trial(registry, trial, go, dict)
        out["families"][family] = {**result, "trial": number}
    return out


def apply_global_holm(report: dict[str, Any]) -> int:
    """Jeden Holm krokowy na wszystkie podzbiory przebiegu; zwraca ich liczbę."""
    refs: list[dict[str, Any]] = []
    groups = [*report["pairs"].values(), *([report["pooled"]] if "pooled" in report else [])]
    for pair in groups:
        for fam in pair.get("families", {}).values():
            refs += list(fam.get("subsets", []))
    decisions = holm_decisions([stat_from_dict(s["stat"]) for s in refs])
    for ref, d in zip(refs, decisions, strict=True):
        ref["global"] = decision_dict(d)
    return len(refs)


def _fmt(x: Any) -> str:
    return "—" if x is None else (f"{x:.4f}" if isinstance(x, float) else str(x))


def render(report: dict[str, Any]) -> str:
    mode = "zamrożony okres (jedna próba)" if report["frozen"] else "walk-forward przed zamrożeniem"
    if report.get("bar_minutes", 1) != 1:
        mode += f", skaner na świecach {report['bar_minutes'] // 60} h (M60)"
    if report.get("entry") == "limit":
        mode += ", wejście zleceniem z limitem (M61)"
    if report.get("exits") == "scaled":
        mode += ", wyjście na raty (BA-18)"
    if FEATURE_SET in report.get("features", ""):
        mode += f", cechy {report['features']} (kontekst reżimu, M64)"
    lines = [
        f"# Mózg AI M3: badanie rodzin, {mode}",
        "",
        *([f"Uwaga: {report['market_context']}.", ""] if "market_context" in report else []),
        f"Kod {report['code_hash'][:12]}; zamrożony okres {report['frozen_from']} – "
        f"{report['frozen_to']}. Wynik w R po kosztach w oknie dowodu; „z ML” = zgodność "
        f"≥ 14/20 i mediana > 0. Holm krokowy na {report['subsets']} podzbiorach przebiegu "
        "(α rodzinne 0,005, M53), dolne granice z poprawką Cornisha-Fishera.",
        "",
        "| Para | Rodzina | Epizody | Pokrycie 80% | Podzbiór | n | Średnia R | Odch. | p"
        " | Poziom | Odrzucona | Dolna granica |",
        "| ---- | ------- | ------- | ------------ | -------- | - | --------- | ----- | -"
        " | ------ | --------- | ------------- |",
    ]
    rows = list(report["pairs"].items())
    if "pooled" in report:
        n = len(report["pooled"].get("symbols", []))
        rows.append((f"**wszystkie ({n}), badanie łączne**", report["pooled"]))
    for pair, data in rows:
        if "error" in data:
            lines.append(f"| {pair} | — | {data['error']} | | | | | | | | | |")
            continue
        for fam, r in data["families"].items():
            if r.get("status") != "ok":
                lines.append(
                    f"| {pair} | {fam} | {r.get('episodes', '—')} | {r.get('status')}"
                    " | | | | | | | | |"
                )
                continue
            for s in r["subsets"]:
                st, g = s["stat"], s["global"]
                lines.append(
                    f"| {pair} | {fam} | {r['episodes']} | {r['coverage_80']} | {st['key']} | "
                    f"{st['n']} | {_fmt(st['mean'])} | {_fmt(st['sd'])} | {_fmt(g['p'])} | "
                    f"{_fmt(g['level'])} | {'tak' if g['rejected'] else 'nie'} | "
                    f"{_fmt(g['lower_r'])} |"
                )
    lines += double_cost_lines(report)
    lines += cost_floor_lines(report)
    lines += dependence_lines(report)
    lines += [
        "",
        "Brak przewagi raportujemy tak samo jak przewagę; karty A/B tylko dla rodziny, która "
        "przejdzie część ekonomiczną G20c na zamrożonym okresie (jedna próba). Lata i reżimy "
        "zmienności z pokryciem warunkowym: wersja JSON (`--json`) i plik w `--out-dir`.",
    ]
    return "\n".join(lines)


def double_cost_lines(report: dict[str, Any]) -> list[str]:
    """Średnia R tych samych transakcji przy podwojonej prowizji i poślizgu (BA-14)."""
    groups = [*report["pairs"].items()]
    if "pooled" in report:
        groups.append(("wszystkie", report["pooled"]))
    rows: list[str] = []
    for pair, data in groups:
        for fam, r in data.get("families", {}).items():
            normal = {s["stat"]["key"]: s["stat"]["mean"] for s in r.get("subsets", [])}
            for key, doubled in r.get("costs_x2", {}).items():
                mean = normal[key]
                note = FRAGILE if mean > 0 >= doubled else ""
                rows.append(f"| {pair} | {fam} | {key} | {_fmt(mean)} | {_fmt(doubled)} | {note} |")
    if not rows:
        return []
    return [
        "",
        "Koszty ×2 (BA-14: te same transakcje, podwojona prowizja i poślizg, funding bez zmian;",
        "nie wpływa na decyzję o przewadze):",
        "",
        "| Para | Rodzina | Podzbiór | Średnia R | Średnia R przy kosztach ×2 | Uwaga |",
        "| ---- | ------- | -------- | --------- | -------------------------- | ----- |",
        *rows,
    ]


def cost_floor_lines(report: dict[str, Any]) -> list[str]:
    """Ilu kandydatów każdej rodziny odrzucił próg kosztu M57 (suma par przebiegu)."""
    raw: dict[str, int] = {}
    kept: dict[str, int] = {}
    # badanie łączne nie ma prób par (M59), więc liczniki są w jednym albo drugim miejscu
    groups = [*report["pairs"].values(), *([report["pooled"]] if "pooled" in report else [])]
    for data in groups:
        for fam, r in data.get("families", {}).items():
            if "candidates_raw" in r:
                raw[fam] = raw.get(fam, 0) + int(r["candidates_raw"])
                kept[fam] = kept.get(fam, 0) + int(r["candidates"])
    if not raw:
        return []
    lines = [
        "",
        "Próg kosztu (M57: koszt wejścia i wyjścia ≤ 0,25 R), kandydaci wszystkich par:",
        "",
        "| Rodzina | Przed progiem | Po progu | Odrzucone |",
        "| ------- | ------------- | -------- | --------- |",
    ]
    for fam in sorted(raw):
        dropped = raw[fam] - kept[fam]
        share = f"{dropped / raw[fam]:.1%}" if raw[fam] else "—"
        lines.append(f"| {fam} | {raw[fam]} | {kept[fam]} | {dropped} ({share}) |")
    return lines


def dependence_lines(report: dict[str, Any]) -> list[str]:
    """Zależność w czasie wyników rodzin badania łącznego (M63): współczynnik wariancji okresów
    21, 63 i 126 dni z okna treningu (ok. 1 = brak wspólnego reżimu), stopnie swobody rozkładu
    t i mnożnik odchylenia „bez ML” (√ efektu schematu z jądra treningu i kalibracji)."""
    fams = report.get("pooled", {}).get("families", {})
    rows = [(f, r["dependence"]) for f, r in sorted(fams.items()) if "dependence" in r]
    if not rows:
        return []
    lines = [
        "",
        "Zależność w czasie (M63: VR z okna treningu, 1 = brak; mnożnik = √ efektu schematu",
        "w oknie dowodu z jądra treningu i kalibracji, dolna granica odchylenia; t = stopnie",
        "swobody):",
        "",
        "| Rodzina | VR 21 dni | VR 63 dni | VR 126 dni | t | Mnożnik „bez ML” |",
        "| ------- | --------- | --------- | ---------- | - | ---------------- |",
    ]
    for fam, dep in rows:
        vr = ["—" if dep.get(k) is None else f"{dep[k]:.2f}" for k in ("vr_21", "vr_63", "vr_126")]
        df = "—" if dep.get("df") is None else str(dep["df"])
        mult = "—" if dep.get("deff") is None else f"{math.sqrt(dep['deff']):.2f}"
        lines.append(f"| {fam} | {vr[0]} | {vr[1]} | {vr[2]} | {df} | {mult} |")
    return lines


def _write_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.flush()
        os.fsync(handle.fileno())
    tmp.replace(path)


def setup(bar_minutes: int, entry_arg: str) -> tuple[ScanParams, Entry]:
    """Parametry skanera (M60: świece 1 h) i wejście (M61: limit z progiem kosztu M57
    liczonym z prowizją maker bez poślizgu na wejściu)."""
    params = HOURLY if bar_minutes == 60 else ScanParams()  # noqa: PLR2004
    if entry_arg != "limit":
        return params, "market"
    costs = Costs()
    return replace(params, round_trip_cost=costs.maker + costs.taker + costs.slippage), "limit"


def load_market_context(args: argparse.Namespace, report: dict[str, Any]) -> pl.DataFrame | None:
    """Cechy rynku (BTC-USDT tej giełdy i rynku) do `fc-1`; brak historii zapisuje w raporcie."""
    if FEATURE_SET not in args.features:
        return None
    until = FROZEN_TO_MS if args.frozen else FROZEN_FROM_MS
    try:
        frame = load_candles(
            args.history_root, args.exchange, args.market, MARKET_SYMBOL, until_ms=until
        )
    except FileNotFoundError:
        report["market_context"] = f"brak historii {MARKET_SYMBOL}: cechy rynku puste"
        return None
    return market_context(frame)


def study_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain study")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, help="domyślnie katalog rejestru")
    parser.add_argument("--exchange", default="okx", choices=("okx", "bybit"))
    parser.add_argument("--market", default="perp", choices=("spot", "perp"))
    parser.add_argument("--symbols", nargs="+")
    parser.add_argument("--families", nargs="+", default=list(FAMILIES), choices=FAMILIES)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--frozen", action="store_true", help="jedna próba na zamrożonym okresie (G20c)"
    )
    parser.add_argument(
        "--pooled",
        action="store_true",
        help="badanie łączne zamiast par: jeden zespół na rodzinę ze wszystkich par (M59)",
    )
    parser.add_argument(
        "--bar-minutes",
        type=int,
        default=1,
        choices=(1, 60),
        help="świece skanera: 1 min albo 1 h (M60, etykiety zawsze na minutach)",
    )
    parser.add_argument(
        "--entry",
        default="market",
        choices=("market", "limit"),
        help="wejście: market (taker) albo zlecenie z limitem ważne 60 min (maker, M61)",
    )
    parser.add_argument(
        "--exits",
        default="single",
        choices=("single", "scaled"),
        help="wyjście: jeden cel albo połowa w pół drogi i stop idący za ceną (BA-18)",
    )
    parser.add_argument(
        "--features",
        default=FEATURES_DEFAULT,
        choices=FEATURE_CHOICES,
        help="cechy zespołu: fm-1 albo fm-1 z kontekstem reżimu fc-1 (M64)",
    )
    return parser


def study_from_args(argv: Sequence[str] | None = None) -> int:
    parser = study_parser()
    args = parser.parse_args(argv)
    params, entry = setup(args.bar_minutes, args.entry)
    params = replace(params, exits=args.exits)
    started = time.monotonic()
    registry = TrialRegistry(args.registry)
    registry.verify()
    base = args.history_root / args.exchange / args.market
    symbols = args.symbols or sorted(p.name for p in base.iterdir() if p.is_dir())
    code = code_hash(module_sources(Path(__file__).parent))
    stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
    mode = "frozen" if args.frozen else "study"
    horizon = ("" if args.bar_minutes == 1 else f"-{args.bar_minutes // 60}h") + (
        "-limit" if args.entry == "limit" else ""
    )
    horizon += "-scaled" if args.exits == "scaled" else ""
    out_file = (args.out_dir or args.registry.parent) / (
        f"brain-{mode}{horizon}-{args.exchange}-{stamp}.json"
    )
    report: dict[str, Any] = {
        "code_hash": code,
        "frozen": args.frozen,
        "frozen_from": datetime.fromtimestamp(FROZEN_FROM_MS / 1000, tz=UTC).date().isoformat(),
        "frozen_to": datetime.fromtimestamp(FROZEN_TO_MS / 1000, tz=UTC).date().isoformat(),
        "bar_minutes": args.bar_minutes,
        "entry": entry,
        "exits": args.exits,
        "features": args.features,
        "pairs": {},
    }
    market_ctx = load_market_context(args, report)
    collected: dict[str, list[FamilyEpisodes]] | None = None
    refused: dict[str, dict[str, Any]] = {}
    if args.pooled:
        allowed, refused = pooled_allowed(
            registry,
            args.families,
            pooled_name(args.exchange, args.market),
            params,
            frozen=args.frozen,
            entry=entry,
        )
        collected = {family: [] for family in allowed}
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
                collect=collected,
                params=params,
                entry=entry,
                market_ctx=market_ctx,
                features=args.features,
            )
        except FileNotFoundError as exc:
            report["pairs"][symbol] = {"error": str(exc)}
        _write_atomic(out_file, report)  # po każdej parze: przerwany przebieg nie gubi wyniku
    if collected is not None:
        report["pooled"] = study_pooled(
            collected,
            refused,
            report["pairs"],
            args.exchange,
            args.market,
            registry,
            code,
            params,
            frozen=args.frozen,
            entry=entry,
            features=args.features,
        )
    report["subsets"] = apply_global_holm(report)
    report["seconds"] = round(time.monotonic() - started, 1)
    report["registry_head"] = registry.head()  # do docs/gates/G20c.md (dowód jednej próby)
    _write_atomic(out_file, report)
    text = json.dumps(report, ensure_ascii=False, indent=1) if args.json else render(report)
    sys.stdout.write(text + "\n")
    with_history = [p for p in report["pairs"].values() if "error" not in p]
    if not with_history:
        return 1
    if args.frozen:
        groups = [*with_history, *([report["pooled"]] if "pooled" in report else [])]
        fresh_ok = all(f.get("status") == "ok" for p in groups for f in p["families"].values())
        return 0 if fresh_ok else 1
    return 0
