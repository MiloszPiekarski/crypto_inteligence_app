"""Pasma ceny z wysoką i prawdziwą pewnością (krok S8, decyzja S25; krok S10, decyzja S27).

Prognoza „z 90% pewnością cena za H godzin będzie między A i B” jest prawdziwa tylko wtedy,
gdy w przeszłości takie pasmo trafiało w 90% przypadków. Conformal: zwrot standaryzowany
z = ln(C_{t+H} / C_t) / (σ_EWMA · √H), gdzie σ_EWMA to ta sama zmienność co w wykresie
przyszłości (`goatcash.signals.api.simulate`, λ = 0,94, zwroty przez lukę pominięte); pasmo
to kwantyle z z przeszłości: cena · e^(q · σ · √H). Krok S10 dodaje granice dotknięcia
„w ciągu H ani razu nie spadnie poniżej X / nie wzrośnie powyżej Y” z z_min i z_max (dołki
i szczyty świec 1 h w (t, t + H], ta sama skala) oraz horyzont 30 dni (720 h).

Po niezależnej recenzji S10a (`docs/recenzje/sygnaly-e19-recenzja-s10a.md`):
- **koszyki zmienności (B2):** σ_EWMA wraca do średniej, więc przy wahaniach niższych niż
  zwykle pasma z jednego zestawu kwantyli były za wąskie (pasmo 90% na 24 h: 85%). Kalibracja
  i pomiar osobno w trzech koszykach r = σ_EWMA / mediana σ dobowej z 30 dni (znane w chwili
  decyzji): `bardzo_niskie` r < 0,75, `niskie` 0,75–0,9, `zwykle` 0,9–1,15, `wysokie`
  1,15–1,5, `bardzo_wysokie` ≥ 1,5 (pięć koszyków po ponownej recenzji, W1: na skrajach
  trzech koszyków pewność nadal spadała, np. pasmo 90% na 24 h przy r < 0,75: 87%);
- **decyzje co 6 h (W3):** produkcja liczy o dowolnej godzinie, więc przypadki o 00, 06, 12
  i 18 UTC, nie tylko o północy;
- **te same kwantyle w produkcji co w teście (B1):** konfiguracja z przypadków o wyniku
  znanym na koniec danych z ostatnich 730 dni (`calibration_mask`), wszystkich par;
- **niezależność (W2):** przypadki nakładają się (decyzje co 6 h, horyzont do 30 dni, 20
  skorelowanych par), więc oprócz pokrycia: pokrycie według lat, liczba miesięcy i dolna
  granica 95% przedziału z bootstrapu blokowego (bloki 3 miesięcy kalendarzowych).

Sprawdzenie walk-forward od 2024-01-01 bez zaglądania w przyszłość: kwantyle dla chwili t
tylko z przypadków tego samego koszyka, których wynik był znany przed t (ostatnie 730 dni).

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
MIN_CAL = 500  # najmniej przypadków kalibracji w koszyku
LAMBDA = 0.94
TWO_SIDED = (0.8, 0.9, 0.95)
ONE_SIDED = (0.9, 0.95)
TOUCH = (0.9, 0.95)
HORIZONS = (24, 168, 720)
STEP_H = 6  # decyzje o 00, 06, 12 i 18 UTC
BUCKET_EDGES = (0.75, 0.9, 1.15, 1.5)  # r = σ_EWMA / mediana σ dobowej z 30 dni
BUCKETS = ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie")
BOOT_BLOCK_MONTHS = 3
BOOT_REPS = 2000
BOOT_SEED = 20261215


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


def bucket_of(ratio: np.ndarray) -> np.ndarray:
    """Koszyk zmienności 0–4 (`BUCKETS`); −1, gdy r nieznane."""
    b = np.digitize(ratio, BUCKET_EDGES)
    return np.where(np.isfinite(ratio) & (ratio > 0), b, -1)


def cases(c: pl.DataFrame, hours: int, step_h: int = STEP_H) -> pl.DataFrame:
    """Przypadki (para, decyzja co `step_h` godzin): σ_EWMA i mediana σ dobowej z 30 dni
    w chwili decyzji (zwroty przez lukę pominięte, jak `simulate`), z, z_min i z_max (dołki
    i szczyty świec w (t, t + H]), wynik znany w chwili t + H, wahania w kolejnej dobie."""
    rows = []
    for (base,), g in c.group_by("base", maintain_order=True):
        ts = g["ts"].to_numpy()
        cl = g["close"].to_numpy()
        lo_ = g["low"].to_numpy()
        hi_ = g["high"].to_numpy()
        r = np.diff(np.log(cl))
        keep = np.diff(ts) == HOUR_MS  # zwrot przez lukę nie wchodzi do σ (jak produkcja)
        rf = r[keep]
        sig_f = ewma_sigma_series(rf)
        upto = np.cumsum(keep) - 1  # indeks ostatniego zwrotu bez luki do zwrotu i włącznie
        pos = {int(t): i for i, t in enumerate(ts)}
        first = int(ts[0]) + 60 * DAY
        first -= first % (step_h * HOUR_MS)
        for t in range(first, int(ts[-1]) - hours * HOUR_MS, step_h * HOUR_MS):
            last = pos.get(t - HOUR_MS)  # świeca zamknięta w chwili decyzji
            if last is None or last < 1:
                continue
            end = last + hours
            if end >= ts.shape[0] or ts[end] != ts[last] + hours * HOUR_MS:
                continue
            k = int(upto[last - 1])  # zwroty do świecy decyzji włącznie
            if k < 720:  # noqa: PLR2004 (30 dni zwrotów do mediany)
                continue
            s = sig_f[k]
            if not np.isfinite(s) or s <= 0:
                continue
            past = rf[k + 1 - 720 : k + 1]
            med = float(np.median(past.reshape(-1, 24).std(axis=1, ddof=1)))
            scale = s * np.sqrt(hours)
            z = float(np.log(cl[end] / cl[last]) / scale)
            zmin = float(np.log(lo_[last + 1 : end + 1].min() / cl[last]) / scale)
            zmax = float(np.log(hi_[last + 1 : end + 1].max() / cl[last]) / scale)
            nxt = r[last : last + 24].std(ddof=1) if last + 24 <= r.shape[0] else np.nan
            rows.append((base, t, t + hours * HOUR_MS, s, z, zmin, zmax, med, nxt))
    df = pl.DataFrame(
        rows,
        schema=[
            "base", "t", "known", "sigma", "z", "zmin", "zmax", "vol_median_30d", "vol_next_24h"
        ],
        orient="row",
    )  # fmt: skip
    ratio = (df["sigma"] / df["vol_median_30d"]).to_numpy()
    return df.with_columns(pl.Series("bucket", bucket_of(ratio)))


def calibration_mask(t: np.ndarray, known: np.ndarray, day: int) -> np.ndarray:
    """Przypadki do kalibracji chwili `day`: wynik znany najpóźniej w chwili decyzji, z ostatnich
    `CAL_DAYS` dni (bez zaglądania w przyszłość)."""
    return (known <= day) & (t >= day - CAL_DAYS * DAY)


def calibration_set(z: np.ndarray, t: np.ndarray, known: np.ndarray, day: int) -> np.ndarray:
    return z[calibration_mask(t, known, day)]


def _keys() -> list[tuple[str, float, str, str]]:
    """(klucz, poziom, kolumna, rodzaj): rodzaj `two` pasmo, `low`/`high` jednostronne."""
    out = [(f"dwustronne_{a}", a, "z", "two") for a in TWO_SIDED]
    out += [(f"nie_ponizej_{a}", a, "z", "low") for a in ONE_SIDED]
    out += [(f"nie_powyzej_{a}", a, "z", "high") for a in ONE_SIDED]
    out += [(f"nie_dotknie_ponizej_{a}", a, "zmin", "low") for a in TOUCH]
    out += [(f"nie_dotknie_powyzej_{a}", a, "zmax", "high") for a in TOUCH]
    return out


def quantile_levels() -> dict[str, list[float]]:
    """Kwantyle potrzebne produkcji: z (pasma i jednostronne), z_min, z_max."""
    qz = {round((1 - a) / 2, 4) for a in TWO_SIDED} | {round(1 - (1 - a) / 2, 4) for a in TWO_SIDED}
    qz |= {round(1 - a, 4) for a in ONE_SIDED} | {round(a, 4) for a in ONE_SIDED}
    return {
        "z": sorted(qz),
        "zmin": sorted(round(1 - a, 4) for a in TOUCH),
        "zmax": sorted(round(a, 4) for a in TOUCH),
    }


def _hit(kind: str, a: float, q: dict[float, float], test: np.ndarray) -> np.ndarray:
    """Trafienie prognozy o poziomie `a` przy kwantylach kalibracji `q` (poziom → wartość)."""
    if kind == "two":
        return (test >= q[round((1 - a) / 2, 4)]) & (test <= q[round(1 - (1 - a) / 2, 4)])
    if kind == "low":
        return test >= q[round(1 - a, 4)]
    return test <= q[round(a, 4)]


def block_bootstrap_low(hits: np.ndarray, months: np.ndarray) -> float:
    """Dolna granica 95% przedziału pokrycia z bootstrapu bloków po `BOOT_BLOCK_MONTHS`
    kolejnych miesięcy kalendarzowych (przypadki w miesiącu i między parami są zależne)."""
    um = np.unique(months)
    blocks = [um[i : i + BOOT_BLOCK_MONTHS] for i in range(0, um.shape[0], BOOT_BLOCK_MONTHS)]
    k = np.array([hits[np.isin(months, b)].sum() for b in blocks], dtype=np.float64)
    n = np.array([np.isin(months, b).sum() for b in blocks], dtype=np.float64)
    rng = np.random.default_rng(BOOT_SEED)
    pick = rng.integers(0, len(blocks), size=(BOOT_REPS, len(blocks)))
    cov = k[pick].sum(axis=1) / n[pick].sum(axis=1)
    return float(np.quantile(cov, 0.025))


def _summary(hits: np.ndarray, years: np.ndarray, months: np.ndarray) -> dict[str, object]:
    return {
        "cases": int(hits.shape[0]),
        "coverage": round(float(hits.mean()), 4),
        "by_year": {y: round(float(hits[years == y].mean()), 4) for y in sorted(set(years))},
        "months": int(np.unique(months).shape[0]),
        "ci_low": round(block_bootstrap_low(hits, months), 4),
    }


def walk_forward(df: pl.DataFrame) -> dict[str, object]:
    """Pokrycie walk-forward w każdym koszyku zmienności i łącznie (`wszystkie`)."""
    t = df["t"].to_numpy()
    known = df["known"].to_numpy()
    bucket = df["bucket"].to_numpy()
    cols = {k: df[k].to_numpy() for k in ("z", "zmin", "zmax")}
    stamp = t.astype("datetime64[ms]")
    years = (stamp.astype("datetime64[Y]").astype(int) + 1970).astype(str)
    months = stamp.astype("datetime64[M]").astype(int)
    keys = _keys()
    levels = quantile_levels()
    got: dict[int, dict[str, list[np.ndarray]]] = {
        b: {k[0]: [] for k in keys} for b in range(len(BUCKETS))
    }
    idx: dict[int, list[np.ndarray]] = {b: [] for b in range(len(BUCKETS))}
    for day in np.unique(t[t >= START]):
        m = calibration_mask(t, known, int(day))
        sel = t == day
        for b in range(len(BUCKETS)):
            cal_m = m & (bucket == b)
            test_m = sel & (bucket == b)
            if not test_m.any() or cal_m.sum() < MIN_CAL:
                continue
            idx[b].append(np.flatnonzero(test_m))
            qs = {
                col: dict(zip(lv, np.quantile(cols[col][cal_m], lv).tolist(), strict=True))
                for col, lv in levels.items()
            }
            for key, a, col, kind in keys:
                got[b][key].append(_hit(kind, a, qs[col], cols[col][test_m]))
    out: dict[str, object] = {}
    all_hits: dict[str, list[np.ndarray]] = {k[0]: [] for k in keys}
    all_idx: list[np.ndarray] = []
    for b, name in enumerate(BUCKETS):
        if not idx[b]:
            continue
        ii = np.concatenate(idx[b])
        all_idx.append(ii)
        res = {}
        for key, *_ in keys:
            h = np.concatenate(got[b][key])
            all_hits[key].append(h)
            res[key] = _summary(h, years[ii], months[ii])
        out[name] = res
    ii = np.concatenate(all_idx)
    out["wszystkie"] = {
        key: _summary(np.concatenate(all_hits[key]), years[ii], months[ii]) for key, *_ in keys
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


def final_quantiles(df: pl.DataFrame, now: int) -> dict[str, dict[str, object]]:
    """Kwantyle do produkcji: ta sama procedura co w walk-forward (`calibration_mask` w chwili
    `now`, wszystkie pary, ten sam koszyk), recenzja S10a, B1."""
    t = df["t"].to_numpy()
    known = df["known"].to_numpy()
    bucket = df["bucket"].to_numpy()
    m = calibration_mask(t, known, now)
    levels = quantile_levels()
    out: dict[str, dict[str, object]] = {}
    for b, name in enumerate(BUCKETS):
        mb = m & (bucket == b)
        if mb.sum() < MIN_CAL:  # za mało przypadków: koszyk bez prognoz w produkcji
            continue
        out[name] = {
            "calibration_cases": int(mb.sum()),
            **{
                f"quantiles_{col}": {
                    str(q): round(float(np.quantile(df[col].to_numpy()[mb], q)), 4) for q in qs
                }
                for col, qs in levels.items()
            },
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candles", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args()
    c = pl.read_parquet(a.candles).cast({"ts": pl.Int64}).sort("base", "ts")
    end_ms = int(c["ts"].max()) + HOUR_MS  # koniec ostatniej świecy
    last = dt.datetime.fromtimestamp((end_ms - 1) / 1000, dt.UTC).date().isoformat()
    out: dict[str, object] = {"period": {"from": "2024-01-01", "to": last}}
    cfg: dict[str, object] = {
        "source": "ml/sygnaly/pasma_conformal.py (świece staging; sprawdzenie walk-forward: "
        "docs/praca/raport-sygnaly/pasma-conformal.json)",
        "period": {"from": "2024-01-01", "to": last},
        "calibration_days": CAL_DAYS,
        "decision_step_hours": STEP_H,
        "bucket_edges": list(BUCKET_EDGES),
        "buckets": list(BUCKETS),
        "horizons": {},
    }
    for h in HORIZONS:
        df = cases(c, h)
        wf = walk_forward(df)
        res: dict[str, object] = {"walk_forward": wf}
        if h == HORIZONS[0]:
            res["volatility"] = vol_check(df)
        out[f"{h}h"] = res
        fq = final_quantiles(df, end_ms)
        cfg["horizons"][str(h)] = {  # type: ignore[index]
            "by_bucket": {
                name: {**fq[name], "walk_forward": wf[name]}
                for name in BUCKETS
                if name in wf and name in fq
            },
            **({"volatility": res["volatility"]} if "volatility" in res else {}),
        }
        print(h, json.dumps(wf["wszystkie"])[:600], flush=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    if a.config is not None:
        a.config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
