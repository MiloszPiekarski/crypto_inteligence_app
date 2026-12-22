"""Laboratorium: raport strategii odniesienia na historii według lat (krok M2, G20b; M48).

Dla każdej pary i strategii: świece 1 min z historii REST (`stream-history`, znane od t + 65 s,
M44), funding z archiwum derywatów (M45) na kontraktach, okna krachów (M13) z poślizgiem ×10,
prowizje `DEFAULT_FEES`, model bez arkusza (połowa spreadu `half_spread`, prawo pierwiastka
z dzienną zmiennością i obrotem pary). Każdy przebieg ma wpis w rejestrze prób, a DSR rodziny
korzysta z liczby prób i wariancji ich Sharpe'a.

Wynik w R (1 R = stała kwota ryzyka na transakcję): liczba transakcji, suma i średnia R po
kosztach według lat, udział wygranych, średnia wygrana i strata (fakty historyczne, ADR-0012
W1), Sharpe na transakcję, PSR i DSR. Brak przewagi raportujemy tak samo jak przewagę.
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import itertools
import json
import math
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl

from goatcash.backtest._impl.baselines import MeanReversion, TrendBreakout
from goatcash.backtest._impl.lab_stats import dsr, max_drawdown, moments, psr
from goatcash.backtest._impl.minute_engine import (
    EventStrategy,
    FundingEvent,
    MinuteEngine,
    SqrtParams,
    order_key,
)
from goatcash.backtest._impl.registry import (
    Trial,
    TrialRegistry,
    code_hash,
    module_sources,
    run_trial,
)
from goatcash.backtest._impl.sources import iter_bars_from_history
from goatcash.bot_core.api import DEFAULT_FEES, Instrument, RoundTrip

DAY_MS = 86_400_000
# Okna krachów ze specyfikacji (testy G21a): pełne dni UTC wokół dat 03.2020, 05.2021, Luna
# 05.2022, FTX 11.2022 i 08.2024 (decyzja M13: poślizg ×10).
CRASH_DAYS = (
    ("2020-03-12", "2020-03-14"),
    ("2021-05-19", "2021-05-21"),
    ("2022-05-09", "2022-05-13"),
    ("2022-11-08", "2022-11-11"),
    ("2024-08-04", "2024-08-06"),
)
DEFAULT_HALF_SPREAD = Decimal("0.0003")  # 3 pb: bez arkusza przed M1, ostrożniej niż BTC/ETH


def _day_ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)


CRASH_WINDOWS = tuple((_day_ms(a), _day_ms(b) + DAY_MS) for a, b in CRASH_DAYS)


def load_history(root: Path, exchange: str, market: str, symbol: str) -> pl.DataFrame:
    directory = root / exchange / market / symbol
    files = sorted(directory.glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"brak historii {directory}")
    frame = (
        pl.concat([pl.read_parquet(f) for f in files]).sort("ts_ms").unique("ts_ms", keep="last")
    )
    return frame.sort("ts_ms").with_columns(
        pl.lit(exchange).alias("exchange"),
        pl.lit(symbol).alias("symbol"),
        pl.lit(market).alias("market"),
        pl.col("volume_base").alias("volume"),
    )


def sqrt_params(frame: pl.DataFrame, half_spread: Decimal = DEFAULT_HALF_SPREAD) -> SqrtParams:
    """σ dzienna z dziennych zamknięć, obrót dzienny = mediana dziennej sumy obrotu w walucie."""
    daily = (
        frame.with_columns((pl.col("ts_ms") // DAY_MS).alias("day"))
        .group_by("day")
        .agg(pl.col("close").last(), pl.col("volume_quote").sum())
        .sort("day")
    )
    closes = daily["close"].to_list()
    rets = [math.log(b / a) for a, b in itertools.pairwise(closes) if a > 0 and b > 0]
    sigma = (sum(r * r for r in rets) / len(rets)) ** 0.5 if rets else 0.0
    median = daily["volume_quote"].median()
    volume = float(median) if isinstance(median, int | float) else 0.0
    return SqrtParams(half_spread, Decimal(repr(sigma)), Decimal(repr(max(volume, 1.0))))


def funding_events(
    root: Path, instrument: Instrument, frame: pl.DataFrame
) -> tuple[list[FundingEvent], int]:
    """Funding z archiwum derywatów i liczba stawek pominiętych (minuta rozliczenia bez świecy
    w historii, więc bez ceny znaku). Cena znaku = zamknięcie minuty rozliczenia (archiwum nie
    ma ceny znaku; różnica rzędu ułamka procenta wartości płatności)."""
    path = root / "derivs" / instrument.exchange / "funding" / f"{instrument.symbol}.parquet"
    if instrument.market != "perp" or not path.is_file():
        return [], 0
    funding = (
        pl.read_parquet(path)
        .select("ts_ms", "value")
        .drop_nulls()
        .with_columns((pl.col("ts_ms") - pl.col("ts_ms") % 60_000).alias("minute"))
    )
    start, end = int(frame["ts_ms"][0]), int(frame["ts_ms"][-1]) + 60_000
    inside = funding.filter((pl.col("ts_ms") >= start) & (pl.col("ts_ms") < end))
    marks = frame.select(pl.col("ts_ms").alias("minute"), pl.col("close"))
    joined = inside.join(marks, on="minute", how="inner").sort("ts_ms")
    events = [
        FundingEvent(instrument, int(ts), Decimal(repr(float(v))), Decimal(repr(float(c))))
        for ts, v, _, c in joined.iter_rows()
    ]
    return events, inside.height - joined.height


def data_hash(root: Path, exchange: str, market: str, symbol: str) -> str:
    """SHA-256 treści plików historii pary (i fundingu), nie opisu."""
    digest = hashlib.sha256()
    files = sorted((root / exchange / market / symbol).glob("*.parquet"))
    funding = root / "derivs" / exchange / "funding" / f"{symbol}.parquet"
    if market == "perp" and funding.is_file():
        files.append(funding)
    for path in files:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class Family:
    name: str
    build: Callable[[Instrument, Decimal], EventStrategy]
    params: dict[str, Any]


FAMILIES = (
    Family(
        "wybicie-z-trendem",
        TrendBreakout,
        {"lookback": 240, "trend": 1440, "target_r": 2, "max_bars": 720},
    ),
    Family(
        "powrot-do-sredniej",
        MeanReversion,
        {"lookback": 240, "entry_z": 2.5, "stop_z": 1.5, "max_bars": 240},
    ),
)


def trip_r(trips: Sequence[RoundTrip], risk: Decimal) -> list[tuple[int, float]]:
    return [(t.closed_ms, float(t.net_pnl / risk)) for t in trips]


def summarize(r: list[tuple[int, float]]) -> dict[str, Any]:
    values = [v for _, v in r]
    by_year: dict[int, list[float]] = defaultdict(list)
    for ts, v in r:
        by_year[datetime.fromtimestamp(ts / 1000, tz=UTC).year].append(v)
    wins = [v for v in values if v > 0]
    losses = [v for v in values if v <= 0]
    out: dict[str, Any] = {
        "trades": len(values),
        "sum_r": round(sum(values), 4),
        "mean_r": round(sum(values) / len(values), 4) if values else None,
        "win_rate": round(len(wins) / len(values), 4) if values else None,
        "avg_win_r": round(sum(wins) / len(wins), 4) if wins else None,
        "avg_loss_r": round(sum(losses) / len(losses), 4) if losses else None,
        "max_dd_r": round(max_drawdown(values), 4),
        "years": {
            str(y): {
                "trades": len(v),
                "sum_r": round(sum(v), 4),
                "mean_r": round(sum(v) / len(v), 4),
            }
            for y, v in sorted(by_year.items())
        },
        "sharpe": None,
        "psr": None,
    }
    if len(values) >= 3 and len(set(values)) > 1:  # noqa: PLR2004
        sr, skew, kurt = moments(values)
        out["sharpe"] = round(sr, 6)
        out["skew"] = round(skew, 4)
        out["kurt"] = round(kurt, 4)
        try:
            out["psr"] = round(psr(sr, len(values), skew, kurt), 4)
        except ValueError:
            out["psr"] = None
    return out


def run_pair(  # noqa: PLR0913, PLR0917
    root: Path,
    exchange: str,
    market: str,
    symbol: str,
    family: Family,
    risk: Decimal,
    registry: TrialRegistry,
    code: str,
) -> dict[str, Any]:
    frame = load_history(root, exchange, market, symbol)
    instrument = Instrument(exchange, symbol, "perp" if market == "perp" else "spot")
    funding, skipped = funding_events(root, instrument, frame)
    params = sqrt_params(frame)
    period = (int(frame["ts_ms"][0]), int(frame["ts_ms"][-1]) + 60_000)
    digest = data_hash(root, exchange, market, symbol)
    trial = Trial(family.name, f"{exchange}-{market}-{symbol}", family.params, period, code, digest)

    def go() -> list[tuple[int, float]]:
        engine = MinuteEngine(
            DEFAULT_FEES,
            sqrt_params={instrument: params},
            crash_windows=CRASH_WINDOWS,
            history_limit=2,
            equity_every_ms=DAY_MS,
        )
        events = heapq.merge(iter_bars_from_history(frame), funding, key=order_key)
        result = engine.run(events, family.build(instrument, risk), presorted=True)
        return trip_r(result.book.trips, risk)

    def metrics(r: list[tuple[int, float]]) -> dict[str, Any]:
        return {**summarize(r), "funding_events": len(funding), "funding_skipped": skipped}

    number, r = run_trial(registry, trial, go, metrics)
    return {**metrics(r), "trial": number}


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Laboratorium M2: strategie odniesienia na historii (R po kosztach)",
        "",
        f"Wygenerowano: {report['generated_at']}; kod {report['code_hash'][:12]}; ryzyko 1 R = "
        f"{report['risk']} USDT; prowizje VIP 0; model bez arkusza (prawo pierwiastka); "
        "krachy ×10.",
        "",
        "PSR i DSR to diagnostyka Sharpe'a transakcji, nie „pewność przewagi” z zasady W1 "
        "(ADR-0012); strategie odniesienia nie dają kart A/B.",
        "",
    ]
    for family, data in report["families"].items():
        lines += [
            f"## {family}",
            "",
            f"Prób rodziny w rejestrze: {data['n_trials']}; wariancja Sharpe'a prób: "
            f"{data['var_sharpe']}; DSR najlepszej pary przebiegu ({data['dsr_trial']}): "
            f"{data['dsr']}",
            "",
            "| Para | Transakcje | Suma R | Średnia R | Wygrane | Śr. wygrana | Śr. strata"
            " | Obsunięcie R | PSR |",
            "| ---- | ---------- | ------ | --------- | ------- | ----------- | ----------"
            " | ------------ | --- |",
        ]
        for name, s in data["pairs"].items():
            lines.append(
                f"| {name} | {s['trades']} | {s['sum_r']} | {s['mean_r']} | {s['win_rate']} | "
                f"{s['avg_win_r']} | {s['avg_loss_r']} | {s['max_dd_r']} | {s['psr']} |"
            )
        if data["missing"]:
            lines += ["", "Brak historii (pominięte, bez wpisu w rejestrze):", ""]
            lines += [f"- {k}: {v}" for k, v in sorted(data["missing"].items())]
        lines += ["", "Według lat (suma R / transakcje, wszystkie pary):", ""]
        for year, y in sorted(data["years"].items()):
            lines.append(f"- {year}: {y['sum_r']} R w {y['trades']} transakcjach")
        lines.append("")
    return "\n".join(lines)


def lab_report(  # noqa: PLR0913
    root: Path,
    registry: TrialRegistry,
    symbols: Sequence[str],
    *,
    exchange: str = "okx",
    market: str = "perp",
    risk: Decimal = Decimal(100),
    families: Sequence[Family] = FAMILIES,
) -> dict[str, Any]:
    code = code_hash(module_sources(Path(__file__).parent))
    report: dict[str, Any] = {
        "generated_at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
        "code_hash": code,
        "risk": str(risk),
        "families": {},
    }
    for family in families:
        pairs: dict[str, Any] = {}
        years: dict[str, dict[str, float]] = defaultdict(lambda: {"sum_r": 0.0, "trades": 0})
        for symbol in symbols:
            try:
                summary = run_pair(root, exchange, market, symbol, family, risk, registry, code)
            except FileNotFoundError as exc:
                pairs[symbol] = {"error": str(exc)}
                continue
            pairs[symbol] = summary
            for year, y in summary["years"].items():
                years[year]["sum_r"] = round(years[year]["sum_r"] + y["sum_r"], 4)
                years[year]["trades"] += y["trades"]
        n_trials = registry.n_trials(family.name)
        var_trials = registry.sharpe_variance(family.name)
        current = [(k, v) for k, v in pairs.items() if "error" not in v and v["sharpe"] is not None]
        best_name, dsr_value = None, None
        if current:
            best_name, top = max(current, key=lambda kv: kv[1]["sharpe"])
            try:
                dsr_value = round(
                    dsr(
                        float(top["sharpe"]),
                        int(top["trades"]),
                        float(top.get("skew", 0.0)),
                        float(top.get("kurt", 3.0)),
                        n_trials,
                        var_trials,
                    ),
                    4,
                )
            except ValueError:
                dsr_value = None
        report["families"][family.name] = {
            # DSR najlepszej pary tego przebiegu; N i wariancja Sharpe'a z całej rodziny
            # w rejestrze (wszystkie przebiegi i giełdy: ostrożniej, bo większa korekta)
            "n_trials": n_trials,
            "var_sharpe": round(var_trials, 8),
            "dsr_trial": best_name,
            "dsr": dsr_value,
            "pairs": {k: v for k, v in pairs.items() if "error" not in v},
            "missing": {k: v["error"] for k, v in pairs.items() if "error" in v},
            "years": dict(years),
        }
    return report


def lab_from_args(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.backtest lab")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", help="domyślnie wszystkie pary z historii")
    parser.add_argument("--exchange", default="okx", choices=("okx", "bybit"))
    parser.add_argument("--market", default="perp", choices=("spot", "perp"))
    parser.add_argument("--risk", type=Decimal, default=Decimal(100))
    parser.add_argument("--json", action="store_true", help="wypisz JSON zamiast Markdown")
    args = parser.parse_args(argv)
    started = time.monotonic()
    registry = TrialRegistry(args.registry)
    registry.verify()
    symbols = args.symbols or sorted(
        p.name for p in (args.history_root / args.exchange / args.market).iterdir() if p.is_dir()
    )
    report = lab_report(
        args.history_root,
        registry,
        symbols,
        exchange=args.exchange,
        market=args.market,
        risk=args.risk,
    )
    report["seconds"] = round(time.monotonic() - started, 1)
    incomplete = [
        name for name, data in report["families"].items() if not data["pairs"] or data["missing"]
    ]
    sys.stdout.write(
        json.dumps(report, ensure_ascii=False, indent=1) if args.json else render_markdown(report)
    )
    sys.stdout.write("\n")
    if incomplete:
        sys.stderr.write(f"raport niepełny (brak par albo historii): {', '.join(incomplete)}\n")
        return 1
    return 0
