"""Kup spot, sprzedaj kontrakt kwartalny i trzymaj do wygaśnięcia (krok S12a, decyzja S27).

W dniu wygaśnięcia (08:00 UTC) kontrakt rozlicza się po cenie indeksu spot, więc zysk z premii
jest znany w chwili wejścia: premia b = F_t / S_t − 1 minus koszty. Ruch ceny znosi się
(1 BTC spot kupiony, 1 BTC kontraktu sprzedany). Eksperyment sprawdza na historii Binance
(2021–2026, BTC i ETH), czy zysk „zamknięty” przy wejściu się realizował:

- wejście codziennie o 00:00 UTC w kontrakt z 14–120 dniami do wygaśnięcia;
- wynik zrealizowany = (S_wyjście − S_t + F_t − R) / S_t − koszty, gdzie R to cena rozliczenia
  (oficjalna Binance, a dla kontraktów spoza API zastępcza: średnia indeksu z okna rozliczenia)
  i S_wyjście to średnia minutowych zamknięć spot z tego okna (60 min do IX 2024, 30 min od
  XII 2024; sprzedaż spotu w równych częściach w oknie);
- koszty: spot 0,1% × 2 i kontrakt 0,02% (zlecenie z limitem) + 0,05% opłaty za rozliczenie
  (pobierana jak taker; niezależna recenzja S12a, B2) = 0,27%;
- premia w skali roku = (b − koszty) · 365 / dni do wygaśnięcia;
- najgorszy ruch kontraktu przeciw krótkiej nodze w trakcie (depozyt potrzebny bez liczenia
  spotu jako zabezpieczenia).

Użycie: `uv run python ml/sygnaly/kwartalne_eksperyment.py --dir katalog_z_danymi --out wynik.json`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import polars as pl

H = 3_600_000
DAY = 24 * H
COST = 0.0027  # spot 0,1% × 2, kontrakt 0,02% + opłata za rozliczenie 0,05% (recenzja B2)
MIN_DAYS, MAX_DAYS = 14, 120
THRESHOLDS = (0.0, 0.03, 0.05, 0.08, 0.10)  # premia po kosztach w skali roku
# próg sygnału (decyzja S28), ustalony na tych samych danych, na których go mierzymy (W4)
SIGNAL_THRESHOLD = 0.05


def _date(ms: int) -> str:
    import datetime as dt  # noqa: PLC0415

    return dt.datetime.fromtimestamp(ms / 1000, dt.UTC).date().isoformat()


def cases(fut: pl.DataFrame, spot: pl.DataFrame, settle: pl.DataFrame) -> pl.DataFrame:
    s = spot.rename({"close": "spot"})
    st = {(r["base"], r["expiry_ms"]): r for r in settle.iter_rows(named=True)}
    rows = []
    for (contract,), raw in fut.group_by("contract", maintain_order=True):
        g = raw.sort("ts").join(s, on=["base", "ts"], how="inner")
        expiry = int(g["expiry_ms"][0])
        r = st.get((g["base"][0], expiry))
        if r is None or r["spot_exit"] is None or r["delivery"] is None:
            continue  # kontrakt jeszcze nie wygasł albo brak minut spot w oknie rozliczenia
        delivery, s_exit = float(r["delivery"]), float(r["spot_exit"])
        ts, f, sp = g["ts"].to_numpy(), g["close"].to_numpy(), g["spot"].to_numpy()
        for i in np.flatnonzero(ts % DAY == 0):
            days = (expiry - ts[i]) / DAY
            if not MIN_DAYS <= days <= MAX_DAYS:
                continue
            b = f[i] / sp[i] - 1
            path = f[i:][ts[i:] < expiry]
            worst = float((path.max() - f[i]) / sp[i])  # strata krótkiej nogi w szczycie
            realized = (s_exit - sp[i] + f[i] - delivery) / sp[i] - COST
            rows.append((g["base"][0], contract, int(ts[i]), days, b, b - COST, realized,
                         (delivery / s_exit - 1), worst))  # fmt: skip
    return pl.DataFrame(
        rows,
        schema=["base", "contract", "t", "days", "basis", "locked", "realized", "conv_gap",
                "worst_short"],
        orient="row",
    )  # fmt: skip


def summary(df: pl.DataFrame) -> dict[str, object]:
    d = df.with_columns(
        (pl.col("locked") * 365 / pl.col("days")).alias("annual"),
        (pl.col("realized") - pl.col("locked")).alias("err"),
        pl.from_epoch("t", time_unit="ms").dt.year().alias("year"),
    )
    pos = d.filter(pl.col("locked") > 0)
    out: dict[str, object] = {
        "entries": d.height,
        "contracts": d["contract"].n_unique(),
        "locked_positive": pos.height,
        "realized_positive_when_locked_positive": round(
            float((pos["realized"] > 0).mean()) if pos.height else 0.0, 4
        ),
        "err_mean": round(float(d["err"].mean()), 6),
        "err_p01": round(float(d["err"].quantile(0.01)), 6),
        "err_p99": round(float(d["err"].quantile(0.99)), 6),
        "conv_gap_abs_max": round(float(d["conv_gap"].abs().max()), 6),
        "worst_short_p99": round(float(d["worst_short"].quantile(0.99)), 4),
        "worst_short_max": round(float(d["worst_short"].max()), 4),
        "by_threshold": {},
        "by_year": {},
    }
    for th in THRESHOLDS:
        sel = d.filter(pl.col("annual") >= th)
        out["by_threshold"][str(th)] = {  # type: ignore[index]
            "entries": sel.height,
            "share_of_days": round(sel["t"].n_unique() / d["t"].n_unique(), 4),
            "realized_positive": round(float((sel["realized"] > 0).mean()), 4)
            if sel.height
            else None,
            "realized_mean": round(float(sel["realized"].mean()), 6) if sel.height else None,
            "realized_min": round(float(sel["realized"].min()), 6) if sel.height else None,
            "worst_short_max": round(float(sel["worst_short"].max()), 4) if sel.height else None,
        }
    for (y,), g in d.group_by("year", maintain_order=True):
        out["by_year"][str(y)] = {  # type: ignore[index]
            "entries": g.height,
            "annual_median": round(float(g["annual"].median()), 4),
            "share_annual_ge_5pct": round(float((g["annual"] >= THRESHOLDS[2]).mean()), 4),
            "share_annual_ge_10pct": round(float((g["annual"] >= THRESHOLDS[4]).mean()), 4),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args()
    fut = pl.read_parquet(a.dir / "kwartalne.parquet")
    spot = pl.read_parquet(a.dir / "spot.parquet")
    df = cases(fut, spot, pl.read_parquet(a.dir / "rozliczenia.parquet"))
    res = {b: summary(df.filter(pl.col("base") == b)) for b in sorted(set(df["base"]))}
    res["razem"] = summary(df)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", "utf-8")
    if a.config is not None:
        th = str(SIGNAL_THRESHOLD)
        days = sorted(df["t"].unique().to_list())
        sig = df.filter(pl.col("locked") * 365 / pl.col("days") >= SIGNAL_THRESHOLD)
        cfg = {
            "source": "ml/sygnaly/kwartalne_eksperyment.py (archiwum Binance; pełny wynik: "
            "docs/praca/raport-sygnaly-s12/kwartalne-wynik.json)",
            "exchange": "binance",
            "bases": sorted(set(df["base"])),
            "cost": COST,
            "threshold_annual": SIGNAL_THRESHOLD,
            "min_days": MIN_DAYS,
            "max_days": MAX_DAYS,
            "exit_window": "okno rozliczenia (30 min do 08:00 UTC; do IX 2024 60 min)",
            "period": {
                "from": _date(int(days[0])),
                "to": _date(int(days[-1])),
            },
            "test": {
                **res["razem"]["by_threshold"][th],  # type: ignore[index]
                "contracts": sig["contract"].n_unique(),
                "err_p01": res["razem"]["err_p01"],  # type: ignore[index]
                # dolne oszacowanie (zamknięcia godzinowe ostatniej transakcji, nie cena
                # znacznikowa ani szczyty): ruch przeciw krótkiej nodze w trakcie (recenzja B3)
                "worst_short_max": round(float(sig["worst_short"].max()), 4),
                "worst_short_p99": round(float(sig["worst_short"].quantile(0.99)), 4),
                # różnica sprzedaży spotu w oknie rozliczenia od ceny rozliczenia (najwyżej)
                "exit_gap_max": res["razem"]["conv_gap_abs_max"],  # type: ignore[index]
            },
        }
        a.config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(res["razem"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
