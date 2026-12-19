"""Krok S24 (decyzja S44, `docs/praca/preregistracja-s24.md`): reguła carry S12a bez zmian na
kontraktach z datą wygaśnięcia Deribit (BTC, ETH; kontrakty odwrotne, rozliczane w BTC/ETH).

Kupujesz B = N / F BTC na spot i sprzedajesz kontrakt o wartości N USD. W dniu wygaśnięcia
masz B + N(1/R − 1/F) = N / R BTC i sprzedajesz je po P (średnia minutowych zamknięć spot
Binance z 07:30–08:00 UTC). Wynik = (F / S) · (P / R) − 1 − koszty; zysk zamknięty przy
wejściu = F / S − 1 − koszty; premia w skali roku = zamknięty · 365 / dni. Sygnał przy premii
≥ 5% rocznie, 14–120 dni do wygaśnięcia, wejście na świecy 1 h o 00:00 UTC z wolumenem > 0.

Użycie: `uv run python ml/sygnaly/s24_deribit.py --dir dane_s24 --binance dane_s12a
--out wynik.json`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import polars as pl

H = 3_600_000
DAY = 24 * H
COST = 0.0024  # spot 0,1% × 2, kontrakt 0,015% z limitem, rozliczenie 0,025%
COST_INFO = 0.0030  # kontrakt zleceniem rynkowym i zapas na dawne stawki
MIN_DAYS, MAX_DAYS = 14, 120
THRESHOLD = 0.05  # próg S28 bez zmian
WORST_MIN = -0.0010  # warunek D1: najgorsze wejście przy kosztach 0,24%
MIN_CONTRACTS = 30
MIN_HIT = 0.99
MIN_YEAR_N = 5
# okres wspólny z S12a (D2): wejścia 2021-02-04 – 2026-09-11
COMMON = (1_612_396_800_000, 1_789_084_800_000)


def _mod(name: str) -> ModuleType:
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def cases(fut: pl.DataFrame, spot: pl.DataFrame, settle: pl.DataFrame) -> pl.DataFrame:
    """Wszystkie wejścia (14–120 dni, świeca 00:00 z obrotem) z wynikiem przy kosztach COST."""
    s = spot.rename({"close": "spot"})
    st = {(r["base"], r["expiry_ms"]): r for r in settle.iter_rows(named=True)}
    rows = []
    for (contract,), raw in fut.group_by("contract", maintain_order=True):
        g = raw.sort("ts").join(s, on=["base", "ts"], how="inner")
        if g.is_empty():
            continue
        base, expiry = g["base"][0], int(g["expiry_ms"][0])
        r = st.get((base, expiry))
        if r is None or r["delivery"] is None or r["spot_exit"] is None:
            continue
        delivery, p_exit = float(r["delivery"]), float(r["spot_exit"])
        ts, f, sp = g["ts"].to_numpy(), g["close"].to_numpy(), g["spot"].to_numpy()
        vol = g["volume"].to_numpy()
        for i in np.flatnonzero((ts % DAY == 0) & (vol > 0)):
            days = (expiry - ts[i]) / DAY
            if not MIN_DAYS <= days <= MAX_DAYS:
                continue
            b = f[i] / sp[i] - 1
            path = f[i:][ts[i:] < expiry]
            worst = float((path.max() - f[i]) / sp[i])  # strata krótkiej nogi w USD (jak S12a)
            realized = f[i] / sp[i] * (p_exit / delivery) - 1 - COST
            rows.append((base, contract, g["period"][0], int(ts[i]), days, b, b - COST,
                         realized, p_exit / delivery - 1, worst))  # fmt: skip
    return pl.DataFrame(
        rows,
        schema=["base", "contract", "period", "t", "days", "basis", "locked", "realized",
                "exit_gap", "worst_short"],
        orient="row",
    ).with_columns(
        (pl.col("locked") * 365 / pl.col("days")).alias("annual"),
        pl.from_epoch("t", time_unit="ms").dt.year().alias("year"),
    )  # fmt: skip


def d1(df: pl.DataFrame) -> dict[str, object]:
    sig = df.filter(pl.col("annual") >= THRESHOLD)
    info = sig["realized"] - (COST_INFO - COST)
    years = {}
    for (y,), g in sig.group_by("year", maintain_order=True):
        years[str(y)] = {
            "entries": g.height,
            "contracts": g["contract"].n_unique(),
            "positive": round(float((g["realized"] > 0).mean()), 4),
            "mean": round(float(g["realized"].mean()), 6),
            "min": round(float(g["realized"].min()), 6),
        }
    by_contract = sig.group_by("contract").agg(pl.col("realized").min().alias("mn"))
    out: dict[str, object] = {
        "entries": sig.height,
        "contracts": sig["contract"].n_unique(),
        "days": sig["t"].n_unique(),
        "positive": round(float((sig["realized"] > 0).mean()), 4) if sig.height else None,
        "mean": round(float(sig["realized"].mean()), 6) if sig.height else None,
        "min": round(float(sig["realized"].min()), 6) if sig.height else None,
        "contracts_all_positive": round(float((by_contract["mn"] > 0).mean()), 4)
        if sig.height
        else None,
        "info_cost_positive": round(float((info > 0).mean()), 4) if sig.height else None,
        "info_cost_min": round(float(info.min()), 6) if sig.height else None,
        "by_period": {p: g.height for (p,), g in sig.group_by("period", maintain_order=True)},
        "by_year": years,
        "worst_short_max": round(float(sig["worst_short"].max()), 4) if sig.height else None,
    }
    ok = (
        sig.height > 0
        and out["contracts"] >= MIN_CONTRACTS  # type: ignore[operator]
        and out["positive"] >= MIN_HIT  # type: ignore[operator]
        and out["min"] >= WORST_MIN  # type: ignore[operator]
        and all(v["mean"] > 0 for v in years.values() if v["entries"] >= MIN_YEAR_N)
        and float((info > 0).mean()) >= MIN_HIT
        and float(info.min()) >= WORST_MIN - (COST_INFO - COST)
    )
    out["passes"] = bool(ok)
    return out


def d2(der: pl.DataFrame, bin_: pl.DataFrame) -> dict[str, object]:
    lo, hi = COMMON

    def days(df: pl.DataFrame) -> dict[tuple[str, int], float]:
        d = df.filter((pl.col("t") >= lo) & (pl.col("t") <= hi))
        best = d.group_by("base", "t").agg(pl.col("annual").max())
        return {(r["base"], r["t"]): r["annual"] for r in best.iter_rows(named=True)}

    a, b = days(der), days(bin_)
    keys = sorted(set(a) | set(b))
    sd = {k for k in keys if a.get(k, -1) >= THRESHOLD}
    sb = {k for k in keys if b.get(k, -1) >= THRESHOLD}
    both = [k for k in keys if k in a and k in b]
    diff = np.array([a[k] - b[k] for k in both])
    out: dict[str, object] = {
        "base_days": len(keys),
        "deribit_signal_share": round(len(sd) / len(keys), 4),
        "binance_signal_share": round(len(sb) / len(keys), 4),
        "any_signal_share": round(len(sd | sb) / len(keys), 4),
        "only_deribit_days": len(sd - sb),
        "only_binance_days": len(sb - sd),
        "best_annual_diff_median": round(float(np.median(diff)), 4),
        "best_annual_diff_p10": round(float(np.quantile(diff, 0.1)), 4),
        "best_annual_diff_p90": round(float(np.quantile(diff, 0.9)), 4),
        "by_year": {},
    }
    for y in sorted({int(np.datetime64(k[1], "ms").astype("datetime64[Y]").astype(int)) + 1970
                     for k in keys}):  # fmt: skip
        ky = [k for k in keys if np.datetime64(k[1], "ms").astype("datetime64[Y]").astype(int)
              + 1970 == y]  # fmt: skip
        out["by_year"][str(y)] = {  # type: ignore[index]
            "days": len(ky),
            "deribit": round(sum(k in sd for k in ky) / len(ky), 4),
            "binance": round(sum(k in sb for k in ky) / len(ky), 4),
            "any": round(sum(k in sd or k in sb for k in ky) / len(ky), 4),
        }
    return out


def d3(df: pl.DataFrame) -> dict[str, object]:
    g = df.unique("contract")["exit_gap"]
    return {
        "contracts": g.len(),
        "exit_gap_mean": round(float(g.mean()), 6),  # type: ignore[arg-type]
        "exit_gap_p01": round(float(g.quantile(0.01)), 6),  # type: ignore[arg-type]
        "exit_gap_p99": round(float(g.quantile(0.99)), 6),  # type: ignore[arg-type]
        "exit_gap_abs_max": round(float(g.abs().max()), 6),  # type: ignore[arg-type]
    }


def config(df: pl.DataFrame) -> dict[str, object]:
    """Plik typu „kontrakt z datą wygaśnięcia” dla Deribit (S25), w formacie S12a; aplikacja
    pobiera tylko kontrakty miesięczne i kwartalne (`month`), więc wynik testu też tylko z nich
    (3171 z 3172 wejść z sygnałem; jedno było w kontrakcie tygodniowym)."""
    sig = df.filter((pl.col("annual") >= THRESHOLD) & (pl.col("period") == "month"))
    day = lambda ms: str(np.datetime64(int(ms), "ms").astype("datetime64[D]"))  # noqa: E731
    return {
        "source": "ml/sygnaly/s24_deribit.py (historia Deribit; pełny wynik: "
        "docs/praca/raport-sygnaly-s24/wynik.json)",
        "exchange": "deribit",
        "contract_type": "inverse",
        "periods": ["month"],
        "bases": sorted(set(df["base"])),
        "cost": COST,
        "threshold_annual": THRESHOLD,
        "min_days": MIN_DAYS,
        "max_days": MAX_DAYS,
        "exit_window": "okno rozliczenia (07:30–08:00 UTC, średnia indeksu Deribit)",
        "period": {"from": day(df["t"].min()), "to": day(df["t"].max())},
        "test": {
            "entries": sig.height,
            "realized_positive": round(float((sig["realized"] > 0).mean()), 4),
            "realized_mean": round(float(sig["realized"].mean()), 6),
            "realized_min": round(float(sig["realized"].min()), 6),
            "contracts": sig["contract"].n_unique(),
            # liczona w USD jak S12a; przy depozycie w BTC/ETH na Deribit konto ma N / F_t
            "worst_short_max": round(float(sig["worst_short"].max()), 4),
            "worst_short_p99": round(float(sig["worst_short"].quantile(0.99)), 4),  # type: ignore[arg-type]
            "exit_gap_max": round(float(df.unique("contract")["exit_gap"].abs().max()), 6),  # type: ignore[arg-type]
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--binance", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path, help="plik typu dla aplikacji (S25)")
    a = ap.parse_args()
    df = cases(
        pl.read_parquet(a.dir / "kontrakty.parquet"),
        pl.read_parquet(a.dir / "spot.parquet"),
        pl.read_parquet(a.dir / "rozliczenia.parquet"),
    )
    kw = _mod("kwartalne_eksperyment")
    bn = kw.cases(
        pl.read_parquet(a.binance / "kwartalne.parquet"),
        pl.read_parquet(a.binance / "spot.parquet"),
        pl.read_parquet(a.binance / "rozliczenia.parquet"),
    ).with_columns((pl.col("locked") * 365 / pl.col("days")).alias("annual"))
    res = {
        "entries_all": df.height,
        "contracts_all": df["contract"].n_unique(),
        "period": [
            str(np.datetime64(int(df["t"].min()), "ms")),
            str(np.datetime64(int(df["t"].max()), "ms")),
        ],
        "D1": {b: d1(df.filter(pl.col("base") == b)) for b in ("BTC", "ETH")} | {"razem": d1(df)},
        # aplikacja (S25) pobiera tylko kontrakty miesięczne i kwartalne: D1 tylko z nich
        "D1_month": d1(df.filter(pl.col("period") == "month")),
        "D2": d2(df, bn),
        "D3": d3(df),
    }
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", "utf-8")
    if a.config is not None:
        a.config.write_text(json.dumps(config(df), ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
