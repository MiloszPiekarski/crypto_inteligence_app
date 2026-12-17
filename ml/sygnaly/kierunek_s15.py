"""Krok S15 (decyzja S33): kierunek „kup / sprzedaj” z nowych darmowych źródeł i modeli.

Prośba właściciela 16.12.2026: „kup / sprzedaj, bo cena pójdzie w górę – mamy to zrobić i ma
być wysoka pewność”, „wykorzystać topowe rozwiązania”. Warunek bez zmian (ADR-0011, S7):
sygnał tylko przy skalibrowanej pewności ≥ 60% i dodatnim wyniku po kosztach; liczby z testu
raportujemy uczciwie, także gdy przewagi nie ma.

Źródła nowe względem S0–S13 (wszystkie darmowe, z historią od 2018–2019):

- on-chain Coin Metrics Community (BTC i ETH): przepływy na giełdy i z giełd, podaż na giełdach,
  MVRV, aktywne adresy, transakcje, opłaty, hashrate; wartość dnia D znana ok. 03:00 UTC D+1
  („flash”), więc decyzja o 06:00 UTC bierze dzień D−1 (ryzyko późniejszych poprawek wartości
  historycznych opisane w raporcie);
- podaż stablecoinów (DefiLlama): zmiana 1, 7 i 30 dni (dodruk = kapitał wchodzący na rynek);
- indeks strachu i chciwości (alternative.me), wartość z 00:00 UTC dnia decyzji;
- premia Coinbase: cena BTC-USD i ETH-USD na Coinbase wobec BTCUSDT i ETHUSDT na Binance
  (średnia z 24 h i z-score wobec 30 dni);
- z ceny Binance: zwroty, zmienność, wolumen i udział agresorów kupna (taker buy).

Protokół (jeden dla wszystkich wariantów, ustalony przed patrzeniem na test):

- decyzja raz dziennie o 06:00 UTC, wejście po otwarciu świecy 06:00 (= zamknięcie 05:00);
- etykieta jak silnik sygnałów (S5, S6): bariery symetryczne k·σ (σ zwrotów 1 h ze 168 h · √H),
  cel przed stopem = trafienie, świeca dotykająca obu = stop, po H wyjście po zamknięciu;
  koszty 2 × 0,15%; horyzonty 24, 72 i 168 h, strona long i short;
- model: LightGBM (walk-forward, ponowny trening co miesiąc na wszystkim, czego etykieta była
  znana przed początkiem miesiąca: purging), kalibracja izotoniczna na ostatnich 20% treningu;
- okresy: trening od 2019 r., wybór progu pewności (0,55–0,75) i reguły na 2023–2024,
  test 2025-01-01 → koniec danych, raz;
- zaliczenie (test): trafność ≥ 60%, średni wynik po kosztach > 0 łącznie i w każdym roku,
  ≥ 30 sygnałów, dolna granica Wilsona ≥ 50% przy poziomie skorygowanym Bonferronim na liczbę
  wariantów (horyzont × strona × zestaw cech), bo przy wielu próbach jeden wygrywa przypadkiem.

Uruchomienie: `uv run python ml/sygnaly/kierunek_s15.py --dane <katalog> --out <plik.json>`.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from scipy.stats import norm
from sklearn.isotonic import IsotonicRegression

HOUR = 3_600_000
DAY = 24 * HOUR
DECISION_HOUR = 6
COST = 0.003
K = 1.0
HORIZONS = (24, 72, 168)
SIDES = ("long", "short")
LABELS = ("bariery", "kierunek")  # cel przed stopem (silnik S5) albo zysk po H
THRESHOLDS = (0.55, 0.6, 0.65, 0.7, 0.75)
MIN_HIT = 0.6
MIN_SIGNALS = 30
MIN_MONTHS = 6
MIN_MONTH_SHARE = 0.6
TRAIN_FROM = "2019-07-01"
SELECT_FROM = "2023-01-01"
TEST_FROM = "2025-01-01"
CAL_SHARE = 0.2
SEED = 7


def ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso).replace(tzinfo=UTC).timestamp() * 1000)


def wilson_low(k: int, n: int, z: float) -> float:
    if n == 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - r) / d


# ---------------------------------------------------------------- dane


def binance(dane: Path, sym: str) -> pl.DataFrame:
    rows = json.loads((dane / f"bn_{sym}USDT.json").read_text())
    return pl.DataFrame(
        rows, schema=["ts", "open", "high", "low", "close", "volume", "taker_buy"], orient="row"
    ).with_columns(pl.col("ts").cast(pl.Int64))


def coinbase(dane: Path, sym: str) -> pl.DataFrame | None:
    p = dane / f"cb_{sym}-USD.json"
    if not p.exists():
        return None
    rows = json.loads(p.read_text())  # [czas s, low, high, open, close, volume]
    return pl.DataFrame(
        [(int(r[0]) * 1000, float(r[4])) for r in rows], schema=["ts", "cb_close"], orient="row"
    )


def coinmetrics(dane: Path, asset: str) -> pl.DataFrame | None:
    p = dane / f"cm_{asset}.json"
    if not p.exists():
        return None
    rows = json.loads(p.read_text())
    cols = [
        "AdrActCnt", "CapMVRVCur", "FeeTotNtv", "FlowInExNtv", "FlowOutExNtv", "HashRate",
        "SplyExNtv", "SplyCur", "TxCnt",
    ]  # fmt: skip

    def f(r: dict[str, str], c: str) -> float:
        v = r.get(c)
        return float(v) if v not in (None, "") else math.nan

    df = pl.DataFrame(
        {
            "day": [ms(r["time"][:10]) for r in rows],
            **{c: [f(r, c) for r in rows] for c in cols},
        }
    ).sort("day")
    net = (pl.col("FlowInExNtv") - pl.col("FlowOutExNtv")) / pl.col("SplyCur")
    return df.with_columns(
        net.alias("oc_net1"),
        net.rolling_sum(7).alias("oc_net7"),
        ((net - net.rolling_mean(90)) / net.rolling_std(90)).alias("oc_net_z90"),
        (pl.col("SplyExNtv") / pl.col("SplyExNtv").shift(7) - 1).alias("oc_exsup7"),
        (pl.col("SplyExNtv") / pl.col("SplyExNtv").shift(30) - 1).alias("oc_exsup30"),
        pl.col("CapMVRVCur").alias("oc_mvrv"),
        (
            (pl.col("CapMVRVCur") - pl.col("CapMVRVCur").rolling_mean(365))
            / pl.col("CapMVRVCur").rolling_std(365)
        ).alias("oc_mvrv_z"),
        (pl.col("AdrActCnt").rolling_mean(7) / pl.col("AdrActCnt").rolling_mean(30) - 1).alias(
            "oc_adr"
        ),
        (pl.col("TxCnt").rolling_mean(7) / pl.col("TxCnt").rolling_mean(30) - 1).alias("oc_tx"),
        (
            (pl.col("FeeTotNtv") - pl.col("FeeTotNtv").rolling_mean(90))
            / pl.col("FeeTotNtv").rolling_std(90)
        ).alias("oc_fee_z"),
        (pl.col("HashRate").rolling_mean(7) / pl.col("HashRate").rolling_mean(60) - 1).alias(
            "oc_hash"
        ),
    ).select(["day", *ONCHAIN])


def market_daily(dane: Path) -> pl.DataFrame:
    """Strach i chciwość (dzień D, opublikowany o 00:00 UTC D) i stablecoiny (dzień D−1)."""
    fng = json.loads((dane / "fng.json").read_text())["data"]
    f = pl.DataFrame(
        {"day": [int(r["timestamp"]) * 1000 for r in fng], "fng": [float(r["value"]) for r in fng]}
    ).sort("day")
    f = f.with_columns(
        (pl.col("fng") - pl.col("fng").shift(7)).alias("fng_d7"),
        pl.col("fng").rolling_mean(7).alias("fng_m7"),
    )
    st = json.loads((dane / "stable.json").read_text())
    s = pl.DataFrame(
        {
            "day": [int(r["date"]) * 1000 for r in st],
            "sc": [float(r["totalCirculatingUSD"]["peggedUSD"]) for r in st],
        }
    ).sort("day")
    s = s.with_columns(
        (pl.col("sc") / pl.col("sc").shift(1) - 1).alias("sc1"),
        (pl.col("sc") / pl.col("sc").shift(7) - 1).alias("sc7"),
        (pl.col("sc") / pl.col("sc").shift(30) - 1).alias("sc30"),
    ).with_columns(
        ((pl.col("sc7") - pl.col("sc7").rolling_mean(180)) / pl.col("sc7").rolling_std(180)).alias(
            "sc7_z"
        ),
        (pl.col("day") + DAY).alias("day"),  # wartość dnia D−1 dostępna w dniu D
    )
    return f.join(s.select("day", "sc1", "sc7", "sc30", "sc7_z"), on="day", how="full",
                  coalesce=True).sort("day")  # fmt: skip


def btc_market(dane: Path) -> pl.DataFrame:
    """Wskaźniki ogólnorynkowe z BTC dla wszystkich par (dzień D, decyzja 06:00 UTC):
    premia Coinbase ze średniej 24 h przed 06:00 i jej z-score wobec 30 dni, on-chain BTC
    z dnia D−1."""
    bn = binance(dane, "BTC").select("ts", "close")
    cb = coinbase(dane, "BTC")
    assert cb is not None  # noqa: S101
    j = (
        bn.join(cb, on="ts", how="left")
        .sort("ts")
        .with_columns((pl.col("cb_close") / pl.col("close") - 1).alias("prem"))
    )
    # okno [D−1 06:00, D 06:00): świece o początku od 06:00 dnia D−1 do 05:00 dnia D
    j = j.with_columns(((pl.col("ts") - DECISION_HOUR * HOUR) // DAY * DAY + DAY).alias("day"))
    d = j.group_by("day").agg(pl.col("prem").mean().alias("m_cbp24")).sort("day")
    d = d.with_columns(
        (
            (pl.col("m_cbp24") - pl.col("m_cbp24").rolling_mean(30, min_samples=20))
            / pl.col("m_cbp24").rolling_std(30, min_samples=20)
        ).alias("m_cbp_z")
    )
    oc = coinmetrics(dane, "btc")
    assert oc is not None  # noqa: S101
    oc = oc.with_columns((pl.col("day") + DAY).alias("day")).rename({c: f"m_{c}" for c in ONCHAIN})
    return d.join(oc, on="day", how="full", coalesce=True).sort("day")


# ---------------------------------------------------------------- przypadki


def labels(  # noqa: PLR0913, PLR0917 (kolumny świec)
    ts: np.ndarray, o: np.ndarray, h: np.ndarray, lo: np.ndarray, c: np.ndarray,
    i: int, hours: int, sigma: float,
) -> dict[str, tuple[int, float]]:  # fmt: skip
    """Wejście po otwarciu świecy `i`; (trafienie, wynik po kosztach) dla long i short."""
    entry = o[i]
    width = K * sigma * math.sqrt(hours)
    out: dict[str, tuple[int, float]] = {}
    for side in SIDES:
        sgn = 1 if side == "long" else -1
        tgt = entry * math.exp(sgn * width)
        stp = entry * math.exp(-sgn * width)
        res = None
        for j in range(i, i + hours):
            hit_t = h[j] >= tgt if sgn > 0 else lo[j] <= tgt
            hit_s = lo[j] <= stp if sgn > 0 else h[j] >= stp
            if hit_s:
                res = (0, sgn * (stp / entry - 1) - COST)
                break
            if hit_t:
                res = (1, sgn * (tgt / entry - 1) - COST)
                break
        if res is None:
            last = c[i + hours - 1]
            res = (0, sgn * (last / entry - 1) - COST)
        out[side] = res
        # „kup / sprzedaj teraz, zamknij po H”: trafienie = zysk po kosztach
        net_dir = sgn * (c[i + hours - 1] / entry - 1) - COST
        out[f"{side}_dir"] = (int(net_dir > 0), net_dir)
    return out


def cases(dane: Path, base: str, daily: pl.DataFrame) -> pl.DataFrame:
    bn = binance(dane, base).sort("ts")
    ts = bn["ts"].to_numpy()
    o, h, lo, c = (bn[k].to_numpy() for k in ("open", "high", "low", "close"))
    vol = bn["volume"].to_numpy()
    tb = bn["taker_buy"].to_numpy()
    pos = {int(t): k for k, t in enumerate(ts)}
    lr = np.diff(np.log(c), prepend=np.nan)
    cb = coinbase(dane, base)
    cbmap: dict[int, float] = {}
    if cb is not None:
        cbmap = dict(zip(cb["ts"].to_list(), cb["cb_close"].to_list(), strict=True))
    prem = np.array([cbmap.get(int(t), math.nan) / cc - 1 for t, cc in zip(ts, c, strict=True)])
    oc = coinmetrics(dane, base.lower())
    ocd = {} if oc is None else {int(r["day"]): r for r in oc.iter_rows(named=True)}
    dd = {int(r["day"]): r for r in daily.iter_rows(named=True)}
    rows = []
    first = ms(TRAIN_FROM) - 400 * DAY
    for t in range(first - first % DAY + DECISION_HOUR * HOUR, int(ts[-1]) - 170 * HOUR, DAY):
        i = pos.get(t)  # świeca 06:00 (wejście po jej otwarciu)
        if i is None or i < 24 * 31:
            continue
        if ts[i - 168] != t - 168 * HOUR or ts[i + 168] != t + 168 * HOUR:
            continue  # luka w świecach: bez przypadku
        win = lr[i - 168 : i]
        sigma = float(np.std(win, ddof=1))
        if not sigma > 0:
            continue
        day = t - t % DAY
        feat: dict[str, float] = {
            "r1": math.log(c[i - 1] / c[i - 25]),
            "r3": math.log(c[i - 1] / c[i - 73]),
            "r7": math.log(c[i - 1] / c[i - 169]),
            "r30": math.log(c[i - 1] / c[i - 721]),
            "vol7": sigma * math.sqrt(24),
            "vol_ratio": sigma / float(np.std(lr[i - 720 : i], ddof=1)),
            "hi30": c[i - 1] / float(h[i - 720 : i].max()) - 1,
            "lo30": c[i - 1] / float(lo[i - 720 : i].min()) - 1,
            "volu": math.log(vol[i - 24 : i].sum() / (vol[i - 720 : i].sum() / 30)),
            "taker": float(tb[i - 24 : i].sum() / max(vol[i - 24 : i].sum(), 1e-12)),
            "cbp24": float(np.nanmean(prem[i - 24 : i])) if cb is not None else math.nan,
            "cbp1": float(prem[i - 1]) if cb is not None else math.nan,
        }
        if cb is not None:
            p30 = prem[i - 720 : i]
            sd = float(np.nanstd(p30))
            feat["cbp_z"] = (feat["cbp24"] - float(np.nanmean(p30))) / sd if sd > 0 else math.nan
        else:
            feat["cbp_z"] = math.nan
        m = dd.get(day, {})
        for k in ("fng", "fng_d7", "fng_m7", "sc1", "sc7", "sc30", "sc7_z", *MARKET):
            v = m.get(k)
            feat[k] = math.nan if v is None else float(v)
        ocr = ocd.get(day - DAY, {})  # on-chain dnia D−1 (flash ok. 03:00 UTC dnia D)
        for k in ("oc_net1", "oc_net7", "oc_net_z90", "oc_exsup7", "oc_exsup30", "oc_mvrv",
                  "oc_mvrv_z", "oc_adr", "oc_tx", "oc_fee_z", "oc_hash"):  # fmt: skip
            v = ocr.get(k)
            feat[k] = math.nan if v is None else float(v)
        lab = {hh: labels(ts, o, h, lo, c, i, hh, sigma) for hh in HORIZONS}
        row = {"base": base, "t": t, **feat}
        for hh, v in lab.items():
            for side, (hit, net) in v.items():
                row[f"y_{side}_{hh}"] = hit
                row[f"n_{side}_{hh}"] = net
        rows.append(row)
    return pl.DataFrame(rows)


# ---------------------------------------------------------------- model

PRICE = ["r1", "r3", "r7", "r30", "vol7", "vol_ratio", "hi30", "lo30", "volu", "taker"]
FLOW = [
    "cbp24",
    "cbp1",
    "cbp_z",
    "fng",
    "fng_d7",
    "fng_m7",
    "sc1",
    "sc7",
    "sc30",
    "sc7_z",
    "m_cbp24",
    "m_cbp_z",
]
ONCHAIN = ["oc_net1", "oc_net7", "oc_net_z90", "oc_exsup7", "oc_exsup30", "oc_mvrv", "oc_mvrv_z",
           "oc_adr", "oc_tx", "oc_fee_z", "oc_hash"]  # fmt: skip
MARKET = ["m_cbp24", "m_cbp_z", *[f"m_{c}" for c in ONCHAIN]]
SETS = {
    "cena": PRICE,
    "cena+przeplywy": PRICE + FLOW,
    "wszystko": PRICE + FLOW + ONCHAIN + [f"m_{c}" for c in ONCHAIN],
}


MODEL = {"name": "lightgbm"}


def make_model() -> object:
    """LightGBM (domyślnie) albo TabPFN (model bazowy do danych tabelarycznych, Prior Labs;
    wagi na licencji `priorlabs-1-1`, środowisko z torch: `--model tabpfn`)."""
    if MODEL["name"] == "tabpfn":
        from tabpfn import TabPFNClassifier  # noqa: PLC0415

        return TabPFNClassifier(random_state=SEED, n_estimators=4)
    return lgb.LGBMClassifier(
        n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=40,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
        random_state=SEED, verbose=-1, n_jobs=4,
    )  # fmt: skip


def walk_forward(df: pl.DataFrame, feats: list[str], col: str, hours: int) -> np.ndarray:
    """Pewność poza próbą: model na każdy miesiąc od `SELECT_FROM`, trenowany na przypadkach,
    których wynik był znany przed początkiem miesiąca (t + H ≤ start), kalibracja izotoniczna
    na ostatnich 20% tych przypadków (model z pierwszych 80%)."""
    t = df["t"].to_numpy()
    x = df.select(feats).to_numpy().astype(np.float64)
    y = df[f"y_{col}_{hours}"].to_numpy()
    p = np.full(t.shape[0], np.nan)
    start = ms(SELECT_FROM)
    months = sorted(
        {datetime.fromtimestamp(v / 1000, UTC).strftime("%Y-%m") for v in t if v >= start}
    )
    for mo in months:
        m0 = ms(mo + "-01")
        y_, m_ = int(mo[:4]), int(mo[5:])
        m1 = ms(f"{y_ + (m_ == 12)}-{m_ % 12 + 1:02d}-01")  # noqa: PLR2004 (grudzień)
        tr = np.where((t + hours * HOUR <= m0) & (t >= ms(TRAIN_FROM)))[0]
        te = np.where((t >= m0) & (t < m1))[0]
        if te.shape[0] == 0 or tr.shape[0] < 300:  # noqa: PLR2004
            continue
        tr = tr[np.argsort(t[tr])]
        cut = int(tr.shape[0] * (1 - CAL_SHARE))
        fit, cal = tr[:cut], tr[cut:]
        model = make_model()
        model.fit(x[fit], y[fit])
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)
        iso.fit(model.predict_proba(x[cal])[:, 1], y[cal])
        p[te] = iso.predict(model.predict_proba(x[te])[:, 1])
    return p


def stats(hit: np.ndarray, net: np.ndarray, years: np.ndarray, z: float) -> dict[str, object]:
    n = int(hit.shape[0])
    k = int(hit.sum())
    return {
        "signals": n,
        "hit": round(k / n, 4) if n else None,
        "mean_net": round(float(net.mean()), 5) if n else None,
        "wilson_low": round(wilson_low(k, n, z), 4),
        "by_year": {
            str(y): {
                "signals": int((years == y).sum()),
                "hit": round(float(hit[years == y].mean()), 4),
                "mean_net": round(float(net[years == y].mean()), 5),
            }
            for y in sorted(set(years.tolist()))
        },
    }


def thin(t: np.ndarray, base: np.ndarray, idx: np.ndarray, hours: int) -> np.ndarray:
    """Sygnały bez nakładania: na parę następny dopiero po zamknięciu poprzedniego (po H).
    Codzienne decyzje na H > 24 h nakładają się, a trafność z nakładających się przypadków
    zawyża pewność przedziału (S15, warunek ustalony po pierwszym przebiegu BTC i ETH;
    ostrzejszy od poprzedniego, więc nie tworzy sukcesu)."""
    keep: list[int] = []
    last: dict[str, int] = {}
    for i in idx[np.argsort(t[idx], kind="stable")]:
        b = str(base[i])
        if b in last and t[i] < last[b] + hours * HOUR:
            continue
        last[b] = int(t[i])
        keep.append(int(i))
    return np.array(keep, dtype=np.int64)


def strict(t: np.ndarray, hit: np.ndarray, net: np.ndarray, z: float) -> dict[str, object]:
    """Statystyki sygnałów bez nakładania: trafność, wynik, Wilson, miesiące z zyskiem oraz
    to samo po dniach decyzji (sygnały wielu par z jednego dnia to jedna obserwacja: dzień
    trafiony, gdy średni wynik sygnałów tego dnia > 0; warunek dodany po analizie pierwszego
    przebiegu na 20 parach, 313 sygnałów z 53 dni; ostrzejszy, więc nie tworzy sukcesu)."""
    n = int(hit.shape[0])
    day = t // DAY
    ud = np.unique(day)
    day_win = np.array([net[day == d].mean() > 0 for d in ud])
    months = np.array([datetime.fromtimestamp(v / 1000, UTC).strftime("%Y-%m") for v in t])
    um = sorted(set(months.tolist()))
    pos = [m for m in um if net[months == m].sum() > 0]
    return {
        "signals": n,
        "hit": round(float(hit.mean()), 4) if n else None,
        "mean_net": round(float(net.mean()), 5) if n else None,
        "wilson_low": round(wilson_low(int(hit.sum()), n, z), 4),
        "months": len(um),
        "months_positive": len(pos),
        "days": int(ud.shape[0]),
        "days_positive": int(day_win.sum()),
        "days_wilson_low": round(wilson_low(int(day_win.sum()), int(ud.shape[0]), z), 4),
    }


def passes_strict(s: dict[str, object]) -> bool:
    n = int(s["signals"])  # type: ignore[arg-type]
    if n < MIN_SIGNALS:
        return False
    return (
        float(s["hit"]) >= MIN_HIT  # type: ignore[arg-type]
        and float(s["mean_net"]) > 0  # type: ignore[arg-type]
        and float(s["wilson_low"]) >= 0.5  # type: ignore[arg-type]  # noqa: PLR2004
        and int(s["months"]) >= MIN_MONTHS  # type: ignore[arg-type]
        and int(s["months_positive"]) >= MIN_MONTH_SHARE * int(s["months"])  # type: ignore[arg-type]
        and int(s["days"]) >= MIN_SIGNALS  # type: ignore[arg-type]
        and float(s["days_wilson_low"]) >= 0.5  # type: ignore[arg-type]  # noqa: PLR2004
    )


def passes(s: dict[str, object]) -> bool:
    if not s["signals"] or int(s["signals"]) < MIN_SIGNALS:  # type: ignore[arg-type]
        return False
    by = s["by_year"]
    return (
        float(s["hit"]) >= MIN_HIT  # type: ignore[arg-type]
        and float(s["mean_net"]) > 0  # type: ignore[arg-type]
        and float(s["wilson_low"]) >= 0.5  # type: ignore[arg-type]  # noqa: PLR2004
        and all(v["mean_net"] > 0 for v in by.values())  # type: ignore[union-attr]
    )


def main() -> None:  # noqa: PLR0915 (skrypt badawczy, jeden przebieg)
    ap = argparse.ArgumentParser()
    ap.add_argument("--dane", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pary", default="BTC,ETH")
    ap.add_argument("--model", choices=("lightgbm", "tabpfn"), default="lightgbm")
    ap.add_argument("--etykiety", default=",".join(LABELS))
    ap.add_argument("--zestawy", default=",".join(SETS))
    ap.add_argument("--rodzina", type=int, default=0, help="łączna liczba wariantów S15")
    a = ap.parse_args()
    MODEL["name"] = a.model
    daily = market_daily(a.dane).join(btc_market(a.dane), on="day", how="full", coalesce=True)
    df = pl.concat([cases(a.dane, b, daily) for b in a.pary.split(",")], how="diagonal_relaxed")
    df = df.filter(pl.col("t") >= ms(TRAIN_FROM)).sort(["t", "base"])
    variants = [
        (hh, side, name, lab)
        for lab in a.etykiety.split(",") for hh in HORIZONS for side in SIDES
        for name in a.zestawy.split(",")
    ]  # fmt: skip
    z = float(
        norm.ppf(1 - 0.05 / max(len(variants), a.rodzina))
    )  # Wilson z skorygowany Bonferronim
    t = df["t"].to_numpy()
    base = df["base"].to_numpy()
    years = np.array([datetime.fromtimestamp(v / 1000, UTC).year for v in t])
    sel = (t >= ms(SELECT_FROM)) & (t < ms(TEST_FROM))
    tst = t >= ms(TEST_FROM)
    out: dict[str, object] = {
        "pairs": a.pary.split(","),
        "cases": int(df.height),
        "period": {
            "train_from": TRAIN_FROM,
            "select_from": SELECT_FROM,
            "test_from": TEST_FROM,
            "test_to": datetime.fromtimestamp(int(t.max()) / 1000, UTC).date().isoformat(),
        },
        "variants": len(variants),
        "wilson_z": round(z, 3),
        "results": [],
    }
    res: list[dict[str, object]] = []
    for hh, side, name, lab in variants:
        col = side if lab == "bariery" else f"{side}_dir"
        p = walk_forward(df, SETS[name], col, hh)
        y = df[f"y_{col}_{hh}"].to_numpy()
        net = df[f"n_{col}_{hh}"].to_numpy()
        best = None
        for thr in THRESHOLDS:
            m = sel & (p >= thr)
            if m.sum() < MIN_SIGNALS or net[m].mean() <= 0:
                continue
            score = float(net[m].mean()) * math.sqrt(m.sum())
            if best is None or score > best[1]:
                best = (thr, score)
        base_rate = float(y[tst].mean())
        entry: dict[str, object] = {
            "horizon": hh, "side": side, "features": name, "label": lab,
            "max_confidence_select": None if np.all(np.isnan(p[sel])) else round(
                float(np.nanmax(p[sel])), 4),
            "base_rate_test": round(base_rate, 4),
            "selection_all": stats(y[sel & ~np.isnan(p)], net[sel & ~np.isnan(p)],
                                   years[sel & ~np.isnan(p)], z),
        }  # fmt: skip
        if best is None:
            entry["threshold"] = None
            entry["passes"] = False
        else:
            thr = best[0]
            ms_ = sel & (p >= thr)
            mt = tst & (p >= thr)
            entry["threshold"] = thr
            entry["selection"] = stats(y[ms_], net[ms_], years[ms_], z)
            entry["test"] = stats(y[mt], net[mt], years[mt], z)
            ti = thin(t, base, np.where(mt)[0], hh)
            entry["test_nonoverlap"] = strict(t[ti], y[ti], net[ti], z) if ti.size else None
            entry["passes"] = (
                passes(entry["test"])
                and ti.size > 0
                and passes_strict(  # type: ignore[arg-type]
                    entry["test_nonoverlap"]  # type: ignore[arg-type]
                )
            )
        res.append(entry)
        tl = entry.get("test", {})
        nl = entry.get("test_nonoverlap") or {}
        print(
            lab,
            hh,
            side,
            name,
            entry["threshold"],
            entry["max_confidence_select"],
            tl.get("signals"),
            tl.get("hit"),
            nl.get("signals"),
            nl.get("hit"),  # type: ignore[union-attr]
            tl.get("mean_net"),
            entry["passes"],
            flush=True,
        )  # type: ignore[union-attr]
    out["results"] = res
    out["any_pass"] = any(r["passes"] for r in res)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
