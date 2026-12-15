"""Pasma ceny z wysoką i prawdziwą pewnością (krok S8, decyzja S25): conformal prediction.

Prognoza „z 90% pewnością cena za H godzin będzie między A i B” jest prawdziwa tylko wtedy,
gdy w przeszłości takie pasmo trafiało w 90% przypadków. Bootstrap z 30 dni trafiał w 87%
(24 h) i 85% (7 dni), bo ogony są grubsze niż w 30 dniach historii. Conformal: zwrot
standaryzowany z = ln(C_{t+H} / C_t) / (σ_EWMA · √H), gdzie σ_EWMA to ta sama zmienność co
w wykresie przyszłości (`goatcash.signals.api.simulate`, λ = 0,94); pasmo to kwantyle z
z przeszłości (wszystkie pary, wynik znany przed decyzją): cena · e^(q · σ · √H).

Sprawdzenie walk-forward (bez zaglądania w przyszłość): dla każdej doby od 2024-01-01 kwantyle
z liczone tylko z przypadków, których wynik był znany przed chwilą decyzji (ostatnie 730 dni),
potem pokrycie zrealizowanej ceny. Poziomy: dwustronne 80, 90, 95% i jednostronne „nie spadnie
poniżej” i „nie wzrośnie powyżej” 90 i 95%. Do tego trafność prognozy wahań: „wahania w kolejnej
dobie wyższe niż zwykle”, gdy σ_EWMA > mediana σ dobowej z 30 dni.

Krok S10 (decyzja S27): granice dotknięcia „w ciągu H ani razu nie spadnie poniżej X / nie
wzrośnie powyżej Y” z minimum dołków i maksimum szczytów świec w (t, t + H] (ten sam zwrot
standaryzowany, kwantyle z_min i z_max z przeszłości) oraz horyzont 30 dni (720 h). Przypadki
na 7 i 30 dni nakładają się (decyzja co dobę), więc pokrycie podajemy też według lat.

Użycie: `uv run python ml/sygnaly/pasma_conformal.py --candles candles.parquet --out wynik.json
[--config services/platform/src/goatcash/signals/config/conformal.json]`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import numpy as np
import polars as pl

from goatcash.signals.api import HOUR_MS

DAY = 86_400_000
START = 1_704_067_200_000  # 2024-01-01: początek oceny
CAL_DAYS = 730  # okno kalibracji (2 lata wstecz)
MIN_CAL = 2000
LAMBDA = 0.94
TWO_SIDED = (0.8, 0.9, 0.95)
ONE_SIDED = (0.9, 0.95)
HORIZONS = (24, 168, 720)
TOUCH = (0.9, 0.95)


def ewma_sigma_series(r: np.ndarray) -> np.ndarray:
    """σ EWMA po każdym zwrocie (jak `paths.ewma_sigma`: start z wariancji 24 pierwszych)."""
    out = np.full(r.shape[0], np.nan)
    if r.shape[0] < 24:  # noqa: PLR2004
        return out
    v = float(np.var(r[:24], ddof=1))
    out[23] = np.sqrt(v)
    for i in range(24, r.shape[0]):
        v = LAMBDA * v + (1 - LAMBDA) * float(r[i]) ** 2
        out[i] = np.sqrt(v)
    return out


def cases(c: pl.DataFrame, hours: int) -> pl.DataFrame:
    """Przypadki (para, decyzja o 00:00 UTC): σ_EWMA w chwili decyzji, z zrealizowane, z_min
    i z_max (dołki i szczyty świec w (t, t + H]), wynik znany w chwili t + H, wahania: σ
    zrealizowana w kolejnej dobie i mediana z 30 dni."""
    rows = []
    for (base,), g in c.group_by("base", maintain_order=True):
        ts = g["ts"].to_numpy()
        cl = g["close"].to_numpy()
        lo_ = g["low"].to_numpy()
        hi_ = g["high"].to_numpy()
        r = np.diff(np.log(cl))
        r[np.diff(ts) != HOUR_MS] = 0.0  # zwrot przez lukę nie wchodzi do σ
        sig = ewma_sigma_series(r)  # sig[i] po zwrocie r[i] = do świecy i + 1
        pos = {int(t): i for i, t in enumerate(ts)}
        for t in range(int(ts[0]) + 60 * DAY, int(ts[-1]) - hours * HOUR_MS, DAY):
            last = pos.get(t - HOUR_MS)  # świeca zamknięta w chwili decyzji
            end = None if last is None else last + hours
            if last is None or end is None or end >= ts.shape[0]:
                continue
            if ts[end] != ts[last] + hours * HOUR_MS or last < 721:  # noqa: PLR2004
                continue
            s = sig[last - 1]
            if not np.isfinite(s) or s <= 0:
                continue
            scale = s * np.sqrt(hours)
            z = float(np.log(cl[end] / cl[last]) / scale)
            zmin = float(np.log(lo_[last + 1 : end + 1].min() / cl[last]) / scale)
            zmax = float(np.log(hi_[last + 1 : end + 1].max() / cl[last]) / scale)
            past = r[last - 720 : last]
            daily = np.array([past[i : i + 24].std(ddof=1) for i in range(0, 720, 24)])
            nxt = r[last : last + 24].std(ddof=1) if last + 24 <= r.shape[0] else np.nan
            rows.append(
                (base, t, t + hours * HOUR_MS, s, z, zmin, zmax, float(np.median(daily)), nxt)
            )
    return pl.DataFrame(
        rows,
        schema=[
            "base",
            "t",
            "known",
            "sigma",
            "z",
            "zmin",
            "zmax",
            "vol_median_30d",
            "vol_next_24h",
        ],
        orient="row",
    )


def calibration_mask(t: np.ndarray, known: np.ndarray, day: int) -> np.ndarray:
    """Przypadki do kalibracji doby `day`: wynik znany najpóźniej w chwili decyzji, z ostatnich
    `CAL_DAYS` dni (bez zaglądania w przyszłość)."""
    return (known <= day) & (t >= day - CAL_DAYS * DAY)


def calibration_set(z: np.ndarray, t: np.ndarray, known: np.ndarray, day: int) -> np.ndarray:
    return z[calibration_mask(t, known, day)]


def walk_forward(df: pl.DataFrame) -> dict[str, object]:
    t = df["t"].to_numpy()
    known = df["known"].to_numpy()
    z = df["z"].to_numpy()
    zmin = df["zmin"].to_numpy()
    zmax = df["zmax"].to_numpy()
    years = (t.astype("datetime64[ms]").astype("datetime64[Y]").astype(int) + 1970).astype(str)
    days = np.unique(t[t >= START])
    hits: dict[str, list[bool]] = {}
    hit_years: dict[str, list[str]] = {}
    widths: dict[str, list[float]] = {}

    def add(key: str, ok: np.ndarray, yrs: np.ndarray) -> None:
        hits.setdefault(key, []).extend(ok.tolist())
        hit_years.setdefault(key, []).extend(yrs.tolist())

    for day in days:
        m = calibration_mask(t, known, int(day))
        cal, cal_min, cal_max = z[m], zmin[m], zmax[m]
        if cal.shape[0] < MIN_CAL:
            continue
        sel = t == day
        test, tmin, tmax, ty = z[sel], zmin[sel], zmax[sel], years[sel]
        for a in TWO_SIDED:
            lo, hi = np.quantile(cal, [(1 - a) / 2, 1 - (1 - a) / 2])
            add(f"dwustronne_{a}", (test >= lo) & (test <= hi), ty)
            widths.setdefault(f"dwustronne_{a}", []).append(float(hi - lo))
        for a in ONE_SIDED:
            add(f"nie_ponizej_{a}", test >= np.quantile(cal, 1 - a), ty)
            add(f"nie_powyzej_{a}", test <= np.quantile(cal, a), ty)
        for a in TOUCH:
            add(f"nie_dotknie_ponizej_{a}", tmin >= np.quantile(cal_min, 1 - a), ty)
            add(f"nie_dotknie_powyzej_{a}", tmax <= np.quantile(cal_max, a), ty)
    out: dict[str, object] = {}
    for k, v in hits.items():
        arr = np.array(v)
        yrs = np.array(hit_years[k])
        out[k] = {
            "cases": len(v),
            "coverage": round(float(arr.mean()), 4),
            "mean_width_z": round(float(np.mean(widths[k])), 3) if k in widths else None,
            "by_year": {
                y: round(float(arr[yrs == y].mean()), 4) for y in sorted(set(yrs.tolist()))
            },
        }
    return out


def vol_check(df: pl.DataFrame) -> dict[str, object]:
    d = df.filter((pl.col("t") >= START) & pl.col("vol_next_24h").is_finite())
    pred_high = d["sigma"].to_numpy() > d["vol_median_30d"].to_numpy()
    real_high = d["vol_next_24h"].to_numpy() > d["vol_median_30d"].to_numpy()
    acc = float(np.mean(pred_high == real_high))
    return {
        "cases": int(d.height),
        "accuracy": round(acc, 4),
        "when_high_predicted": round(float(np.mean(real_high[pred_high])), 4),
        "when_low_predicted": round(float(np.mean(~real_high[~pred_high])), 4),
        "base_rate_high": round(float(np.mean(real_high)), 4),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candles", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args()
    c = pl.read_parquet(a.candles).cast({"ts": pl.Int64}).sort("base", "ts")
    last = dt.datetime.fromtimestamp(int(c["ts"].max()) / 1000, dt.UTC).date().isoformat()
    out: dict[str, object] = {"period": {"from": "2024-01-01", "to": last}}
    cfg: dict[str, object] = {
        "source": "ml/sygnaly/pasma_conformal.py (świece staging; sprawdzenie walk-forward: "
        "docs/praca/raport-sygnaly/pasma-conformal.json)",
        "period": {"from": "2024-01-01", "to": last},
        "horizons": {},
    }
    for h in HORIZONS:
        df = cases(c, h)
        res = {"walk_forward": walk_forward(df)}
        if h == HORIZONS[0]:
            res["volatility"] = vol_check(df)
        out[f"{h}h"] = res
        cal = df.filter(pl.col("known") <= int(c["ts"].max()) + HOUR_MS)["z"].to_numpy()
        cal = cal[-min(cal.shape[0], CAL_DAYS * 20) :]
        qs = sorted(
            {round((1 - x) / 2, 4) for x in TWO_SIDED} | {round(1 - x, 4) for x in ONE_SIDED}
        )
        qs = sorted(set(qs) | {round(1 - q, 4) for q in qs})
        known_now = df.filter(pl.col("known") <= int(c["ts"].max()) + HOUR_MS)
        cmin = known_now["zmin"].to_numpy()[-min(known_now.height, CAL_DAYS * 20) :]
        cmax = known_now["zmax"].to_numpy()[-min(known_now.height, CAL_DAYS * 20) :]
        cfg["horizons"][str(h)] = {  # type: ignore[index]
            "quantiles_z": {str(q): round(float(np.quantile(cal, q)), 4) for q in qs},
            "quantiles_zmin": {
                str(round(1 - a, 4)): round(float(np.quantile(cmin, 1 - a)), 4) for a in TOUCH
            },
            "quantiles_zmax": {str(a): round(float(np.quantile(cmax, a)), 4) for a in TOUCH},
            "walk_forward": res["walk_forward"],
            **({"volatility": res["volatility"]} if "volatility" in res else {}),
        }
        print(h, json.dumps(res)[:900], flush=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    if a.config is not None:
        a.config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
