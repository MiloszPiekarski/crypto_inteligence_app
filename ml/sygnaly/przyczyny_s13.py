"""Krok S13 (decyzja S27): kierunek tylko z przyczyną. Sprawdza na prawdziwych świecach 20 par,
czy trzy darmowe źródła przyczyn dają przewagę kierunku po kosztach albo lepsze pasma ceny.

1. Kalendarz makro (FOMC, CPI; daty z federalreserve.gov i bls.gov,
   `services/platform/src/goatcash/signals/config/macro_calendar.json`, ten sam plik co API):
   (a) kierunek: cztery reguły (podążaj za reakcją w godzinie publikacji, graj przeciw niej,
   graj przeciw ruchowi z 3 dni przed, long od godziny przed publikacją przez 27 h), wybór
   reguły tylko na 2023 r., test od 2024 r.; (b) filtr zmienności dla pasm z S10a: czy
   prognozy na 24 h i 7 dni, w których horyzoncie wypada publikacja, trafiają rzadziej niż
   obiecują (te same kwantyle walk-forward co `pasma_conformal.py`), i czy osobna kalibracja
   przypadków z publikacją to naprawia.
2. Odblokowania tokenów (zbiór DefiLlama `defillama-datasets.llama.fi/emissions/<projekt>`,
   bez klucza): jednorazowe odblokowania (cliff) APT, AVAX i LINK; zwrot przed i po
   odblokowaniu, bezwzględny i względem BTC; okno wybrane tylko na 2023 r., test od 2024 r.
3. Przepływy ETF BTC (Farside, tabela dzienna, US$ mln): kierunek BTC po dniu z napływem albo
   odpływem, decyzja dzień po sesji o 14:00 UTC (dane dostępne po zamknięciu sesji w USA);
   wybór reguły tylko na 2024 r., test od 2025 r.

Koszt transakcji kierunkowej: 2 × 0,15% (S6). Wynik raportujemy niezależnie od znaku.

Użycie: `uv run python ml/sygnaly/przyczyny_s13.py --candles candles.parquet
--makro services/platform/src/goatcash/signals/config/macro_calendar.json --unlocks-dir
<katalog z em_<projekt>.json> --etf etf_btc.txt --out wynik.json [--config
services/platform/src/goatcash/signals/config/conformal.json]` (`--config` dopisuje do
konfiguracji pasm pokrycie prognoz w horyzontach z publikacją, `horizons.<H>.macro`).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pasma_conformal as pc
import polars as pl

HOUR = 3_600_000
DAY = 86_400_000
COST = 2 * 0.0015  # kierunek: dwie strony po 0,15% (S6)
TRAIN_END = 1_704_067_200_000  # 2024-01-01: wybór reguł makro i odblokowań przed tą chwilą
ETF_TRAIN_END = 1_735_689_600_000  # 2025-01-01: ETF od 2024-01-11, wybór na 2024 r.
UNLOCK_PROJECTS = {"aptos": "APT", "avalanche": "AVAX", "chainlink": "LINK"}
MIN_UNLOCK_SHARE = 0.001  # odblokowanie ≥ 0,1% podaży (mniejsze pomijamy jako szum)
Z95 = 1.959964
MIN_HIT = 0.6  # warunek właściciela (ADR-0011): pewność ≥ 60%
COIN = 0.5


def wilson_low(k: int, n: int, z: float = Z95) -> float:
    """Dolna granica 95% przedziału Wilsona dla trafności k/n."""
    if n == 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - r) / d


def stats(net: np.ndarray, ts: np.ndarray) -> dict[str, object]:
    """Trafność (wynik po kosztach > 0), średni wynik, dolna granica Wilsona, lata."""
    n = int(net.shape[0])
    if n == 0:
        return {"n": 0}
    hit = net > 0
    years = (ts.astype("datetime64[ms]").astype("datetime64[Y]").astype(int) + 1970).astype(str)
    return {
        "n": n,
        "hit": round(float(hit.mean()), 4),
        "hit_wilson_low": round(wilson_low(int(hit.sum()), n), 4),
        "mean_net": round(float(net.mean()), 5),
        "t": round(float(net.mean() / (net.std(ddof=1) / math.sqrt(n))), 2) if n > 2 else None,  # noqa: PLR2004
        "by_year": {
            y: {"n": int((years == y).sum()), "hit": round(float(hit[years == y].mean()), 4),
                "mean_net": round(float(net[years == y].mean()), 5)}
            for y in sorted(set(years))
        },
    }  # fmt: skip


def passes(s: dict[str, object]) -> bool:
    """Warunek właściciela (ADR-0011, S7): trafność ≥ 60% i wynik po kosztach > 0, w każdym
    roku testu także; dolna granica Wilsona ≥ 50% (inaczej różnica od rzutu monetą nieustalona)."""
    if not s.get("n"):
        return False
    years = s["by_year"].values()  # type: ignore[union-attr]
    return (
        s["hit"] >= MIN_HIT  # type: ignore[operator]
        and s["mean_net"] > 0  # type: ignore[operator]
        and s["hit_wilson_low"] >= COIN  # type: ignore[operator]
        and all(y["hit"] >= MIN_HIT and y["mean_net"] > 0 for y in years)  # type: ignore[index]
    )


# --- świece -------------------------------------------------------------------------------


class Closes:
    """Zamknięcia godzinowe pary: cena w chwili `t` = zamknięcie świecy kończącej się w `t`."""

    def __init__(self, c: pl.DataFrame) -> None:
        self.by: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for (base,), g in c.group_by("base", maintain_order=True):
            self.by[str(base)] = (g["ts"].to_numpy() + HOUR, g["close"].to_numpy())

    def at(self, base: str, t: int) -> float:
        ts, cl = self.by[base]
        i = int(np.searchsorted(ts, t))
        if i < ts.shape[0] and ts[i] == t:
            return float(cl[i])
        return math.nan

    def ret(self, base: str, t0: int, t1: int) -> float:
        a, b = self.at(base, t0), self.at(base, t1)
        return math.log(b / a) if a > 0 and b > 0 else math.nan


# --- 1. makro -----------------------------------------------------------------------------


def macro_events(path: Path) -> list[tuple[int, str]]:
    """(chwila publikacji w ms UTC, rodzaj) z kalendarza pakietu (FOMC 14:00, CPI 8:30 czasu
    Nowego Jorku, przeliczone na UTC przy tworzeniu pliku)."""
    d = json.loads(path.read_text("utf-8"))
    out = []
    for e in d["events"]:
        at = dt.datetime.fromisoformat(e["at"].replace("Z", "+00:00"))
        out.append((int(at.timestamp() * 1000), str(e["kind"])))
    return sorted(out)


def macro_direction(
    cl: Closes, events: list[tuple[int, str]], bases: list[str]
) -> dict[str, object]:
    """Kierunek po publikacji: wejście na zamknięciu pierwszej pełnej godziny po publikacji
    (reakcja znana), wyjście po 24 h. Reguły: `za_reakcja` (znak zwrotu od godziny przed
    publikacją do wejścia), `przeciw_reakcji`, `przeciw_3d` (przeciw zwrotowi z 3 dni przed
    publikacją), `long_przez_publikacje` (long od początku godziny przed godziną publikacji
    do 24 h po wejściu, razem 27 h; pasma z S10a pokazały, że w dni publikacji cena częściej
    rośnie ponad górną granicę). Wybór reguły na przypadkach przed `TRAIN_END`, ocena po nim."""
    rules = ("za_reakcja", "przeciw_reakcji", "przeciw_3d", "long_przez_publikacje")
    rows: dict[str, list[tuple[int, float]]] = {r: [] for r in rules}
    for t, _kind in events:
        start = t - t % HOUR  # początek godziny z publikacją
        entry = start + 2 * HOUR  # pełna godzina po publikacji już zamknięta
        for b in bases:
            react = cl.ret(b, start, entry)
            pre = cl.ret(b, start - 3 * DAY, start)
            fwd = cl.ret(b, entry, entry + DAY)
            through = cl.ret(b, start - HOUR, entry + DAY)
            if not (math.isfinite(react) and math.isfinite(pre) and math.isfinite(fwd)):
                continue
            if math.isfinite(through):
                rows["long_przez_publikacje"].append((start - HOUR, float(through - COST)))
            for r, sgn in (("za_reakcja", np.sign(react)), ("przeciw_reakcji", -np.sign(react)),
                           ("przeciw_3d", -np.sign(pre))):  # fmt: skip
                if sgn != 0:
                    rows[r].append((entry, float(sgn * fwd - COST)))
    out: dict[str, object] = {}
    for r in rules:
        a = np.array(rows[r], dtype=np.float64).reshape(-1, 2)
        ts = a[:, 0].astype(np.int64)
        tr, te = ts < TRAIN_END, ts >= TRAIN_END
        out[r] = {"train_2023": stats(a[tr, 1], ts[tr]), "test_2024_plus": stats(a[te, 1], ts[te])}
    best = max(rules, key=lambda r: out[r]["train_2023"].get("mean_net", -1))  # type: ignore[union-attr]
    out["wybrana_na_2023"] = best
    out["przechodzi"] = passes(out[best]["test_2024_plus"])  # type: ignore[index]
    return out


def event_in_horizon(t: np.ndarray, hours: int, ev: np.ndarray) -> np.ndarray:
    """Czy w [t, t + H) wypada publikacja (dla każdej chwili decyzji t). Publikacja dokładnie
    w chwili t jest już po decyzji (świeca decyzji kończy się w t), więc liczy się do horyzontu;
    tak samo `goatcash.signals.api.macro_event_in`."""
    i0 = np.searchsorted(ev, t, side="left")
    i1 = np.searchsorted(ev, t + hours * HOUR, side="left")
    return i1 > i0


def band_hits(df: pl.DataFrame, flag: np.ndarray, split: bool) -> dict[str, np.ndarray]:
    """Trafienia walk-forward każdej prognozy z S10a dla przypadków od 2024 r. (procedura
    `pasma_conformal.walk_forward`). `split`: kwantyle osobno dla przypadków z publikacją
    w horyzoncie i bez (ta sama flaga znana w chwili decyzji, bo kalendarz jest znany)."""
    t = df["t"].to_numpy()
    known = df["known"].to_numpy()
    bucket = df["bucket"].to_numpy()
    cols = {k: df[k].to_numpy() for k in ("z", "zmin", "zmax")}
    keys = pc._keys()
    levels = pc.quantile_levels()
    hits = {k[0]: np.full(t.shape[0], -1, dtype=np.int8) for k in keys}
    groups = (flag, ~flag) if split else (np.ones_like(flag),)
    for day in np.unique(t[t >= pc.START]):
        m = pc.calibration_mask(t, known, int(day))
        sel = t == day
        for b in range(len(pc.BUCKETS)):
            for g in groups:
                cal_m = m & (bucket == b) & g
                test_m = sel & (bucket == b) & g
                if not test_m.any() or cal_m.sum() < pc.MIN_CAL:
                    continue
                qs = {
                    col: dict(zip(lv, np.quantile(cols[col][cal_m], lv).tolist(), strict=True))
                    for col, lv in levels.items()
                }
                for key, a, col, kind in keys:
                    hits[key][test_m] = pc._hit(kind, a, qs[col], cols[col][test_m])
    return hits


def macro_bands(c: pl.DataFrame, events: list[tuple[int, str]]) -> dict[str, object]:
    """Pokrycie prognoz S10a osobno dla przypadków z publikacją w horyzoncie i bez niej.
    `wspolne_kwantyle`: kwantyle produkcji (koszyk wahań, wszystkie przypadki), pełne
    podsumowanie jak w `pasma_conformal` (rok, miesiące, dolna granica przedziału), łącznie
    (`razem`) i **w każdym koszyku wahań** (`by_bucket`; produkcja ocenia prognozę w bieżącym
    koszyku, więc filtr też musi; recenzja S13, B1). `osobne_kwantyle`: kontrola, czy osobna
    kalibracja dni z publikacją by to naprawiła (łącznie)."""
    ev = np.array([t for t, _ in events], dtype=np.int64)
    out: dict[str, object] = {}
    for h in (24, 168):
        df = pc.cases(c, h)
        t = df["t"].to_numpy()
        bucket = df["bucket"].to_numpy()
        stamp = t.astype("datetime64[ms]")
        years = (stamp.astype("datetime64[Y]").astype(int) + 1970).astype(str)
        months = stamp.astype("datetime64[M]").astype(int)
        flag = event_in_horizon(t, h, ev)
        res: dict[str, object] = {"share_with_event": round(float(flag[t >= pc.START].mean()), 4)}

        def summ(
            hv: np.ndarray, m: np.ndarray, years: np.ndarray = years, months: np.ndarray = months
        ) -> dict[str, object]:
            return pc._summary(hv[m].astype(bool), years[m], months[m])

        for name, split in (("wspolne_kwantyle", False), ("osobne_kwantyle", True)):
            hits = band_hits(df, flag, split)
            per: dict[str, object] = {}
            for key, hv in hits.items():
                ok = hv >= 0
                per[key] = {
                    grp: summ(hv, ok & m)
                    for grp, m in (("z_publikacja", flag), ("bez_publikacji", ~flag))
                }
            res[name] = per
            if split:
                continue
            res["by_bucket"] = {
                name_b: {
                    key: {
                        grp: summ(hv, (hv >= 0) & (bucket == b) & m)
                        for grp, m in (("z_publikacja", flag), ("bez_publikacji", ~flag))
                        if ((hv >= 0) & (bucket == b) & m).any()
                    }
                    for key, hv in hits.items()
                }
                for b, name_b in enumerate(pc.BUCKETS)
            }
        out[f"{h}h"] = res
        print("pasma", h, json.dumps(res)[:400], flush=True)
    return out


def patch_config(path: Path, bands: dict[str, object]) -> None:
    """Dopisuje do `conformal.json` (`horizons.<H>.macro.by_bucket.<koszyk>.walk_forward`)
    pokrycie walk-forward przypadków z publikacją w horyzoncie, w każdym koszyku wahań,
    z kwantylami produkcji (krok S13, decyzja S31). API w chwili z publikacją w horyzoncie
    pokazuje prognozę tylko, gdy przechodzi `reliable` w swoim koszyku i w tym pomiarze,
    i podaje liczby z tego pomiaru; koszyk albo prognoza bez pomiaru = bez prognozy."""
    cfg = json.loads(path.read_text("utf-8"))
    for h, res in bands.items():
        by_bucket = res["by_bucket"]  # type: ignore[index]
        cfg["horizons"][h.removesuffix("h")]["macro"] = {
            "source": "ml/sygnaly/przyczyny_s13.py (docs/praca/raport-sygnaly-s13.md)",
            "calendar": "config/macro_calendar.json",
            "share_with_event": res["share_with_event"],  # type: ignore[index]
            "by_bucket": {
                b: {
                    "walk_forward": {
                        k: v["z_publikacja"] for k, v in per.items() if "z_publikacja" in v
                    }
                }
                for b, per in by_bucket.items()  # type: ignore[union-attr]
            },
        }
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", "utf-8")


# --- 2. odblokowania ----------------------------------------------------------------------


def unlock_events(folder: Path) -> list[tuple[str, int, float]]:
    """(para, chwila, udział w podaży): jednorazowe odblokowania z tego samego dnia zsumowane,
    udział względem `adjustedSupply` z DefiLlama (przybliżenie; podaż w chwili odblokowania
    była mniejsza, więc udział jest raczej zaniżony)."""
    out: list[tuple[str, int, float]] = []
    for proj, base in UNLOCK_PROJECTS.items():
        a = json.loads((folder / f"em_{proj}.json").read_text("utf-8"))
        supply = float(a["supplyMetrics"]["adjustedSupply"])
        by_day: dict[int, float] = {}
        first: dict[int, int] = {}
        for e in a["metadata"]["events"]:
            # tylko zaplanowane z góry; `continuous` (np. LINK) to przelewy widziane po fakcie,
            # których daty nie były znane w chwili decyzji (zaglądanie w przyszłość)
            if e.get("unlockType") != "cliff" or e.get("kind") != "scheduled":
                continue
            t = int(e["timestamp"]) * 1000
            d = t - t % DAY
            by_day[d] = by_day.get(d, 0.0) + float(sum(e["noOfTokens"]))
            first[d] = min(first.get(d, t), t)
        for d, tok in sorted(by_day.items()):
            if tok / supply >= MIN_UNLOCK_SHARE:
                t = first[d]
                out.append((base, t - t % HOUR, tok / supply))
    return out


def base_rate(  # noqa: PLR0913
    cl: Closes, pairs: list[str], k: int, *, rel: bool, t_from: int, t_to: int
) -> float:
    """Trafność tego samego shortu w każdym oknie k dni (start co dobę) tych samych par
    w okresie testu, bez względu na odblokowania: przewaga musi być ponad tę częstość
    (inaczej to trend pary, nie przyczyna)."""
    hits: list[bool] = []
    for b in pairs:
        for t in range(t_from - t_from % DAY, t_to - k * DAY, DAY):
            r = cl.ret(b, t, t + k * DAY)
            if rel:
                r -= cl.ret("BTC", t, t + k * DAY)
            if math.isfinite(r):
                hits.append(-r - (2 * COST if rel else COST) > 0)
    return round(float(np.mean(hits)), 4) if hits else math.nan


def unlocks(cl: Closes, ev: list[tuple[str, int, float]]) -> dict[str, object]:
    """Short przed odblokowaniem (od t − k do t) i po nim (od t do t + k), k ∈ {1, 3, 7} dni,
    bezwzględnie i względem BTC (short pary, long BTC; koszt 2 × 2 strony). Wybór na 2023 r.
    Przechodzi tylko, gdy spełnia warunek właściciela i dolna granica Wilsona trafności jest
    powyżej częstości bazowej (`base_rate`)."""
    windows = {f"{s}_{k}d": (s, k) for s in ("przed", "po") for k in (1, 3, 7)}
    end = max(int(ts[-1]) for ts, _ in cl.by.values())
    ev = [e for e in ev if e[1] - 7 * DAY >= min(int(ts[0]) for ts, _ in cl.by.values())]
    ev = [e for e in ev if e[1] + 7 * DAY <= end]
    out: dict[str, object] = {"events": len(ev), "by_pair": {}}
    for base in UNLOCK_PROJECTS.values():
        out["by_pair"][base] = sum(1 for b, *_ in ev if b == base)  # type: ignore[index]
    pairs = sorted({b for b, *_ in ev})
    for rel in (False, True):
        res: dict[str, object] = {}
        for name, (side, k) in windows.items():
            rows = []
            for base, t, _share in ev:
                t0, t1 = (t - k * DAY, t) if side == "przed" else (t, t + k * DAY)
                r = cl.ret(base, t0, t1)
                if rel:
                    r -= cl.ret("BTC", t0, t1)
                if math.isfinite(r):
                    rows.append((t0, -r - (2 * COST if rel else COST)))
            a = np.array(rows, dtype=np.float64).reshape(-1, 2)
            ts = a[:, 0].astype(np.int64)
            tr, te = ts < TRAIN_END, ts >= TRAIN_END
            res[name] = {"train_2023": stats(a[tr, 1], ts[tr]),
                         "test_2024_plus": stats(a[te, 1], ts[te]),
                         "base_rate_test": base_rate(cl, pairs, k, rel=rel, t_from=TRAIN_END,
                                                     t_to=end)}  # fmt: skip
        best = max(windows, key=lambda w: res[w]["train_2023"].get("mean_net", -1))  # type: ignore[union-attr]
        te_best = res[best]["test_2024_plus"]  # type: ignore[index]
        res["wybrane_na_2023"] = best
        res["przechodzi"] = passes(te_best) and (
            te_best["hit_wilson_low"] > res[best]["base_rate_test"]  # type: ignore[index]
        )
        out["wzgledem_btc" if rel else "bezwzglednie"] = res
    return out


# --- 3. ETF -------------------------------------------------------------------------------


def etf_flows(path: Path) -> list[tuple[int, float]]:
    """(dzień sesji w ms UTC, przepływ netto US$ mln); dni bez sesji (0,0 w święta) pominięte."""
    out = []
    for tok in path.read_text("utf-8").split():
        d, v = tok.split(":")
        t = int(dt.datetime(int(d[:4]), int(d[4:6]), int(d[6:]), tzinfo=dt.UTC).timestamp() * 1000)
        if float(v) != 0.0:
            out.append((t, float(v)))
    return out


def etf(cl: Closes, flows: list[tuple[int, float]]) -> dict[str, object]:
    """Decyzja dzień po sesji o 14:00 UTC (wynik sesji znany), BTC 24 h i 72 h. Reguły:
    `za_przeplywem` (znak przepływu), `za_duzym` (tylko |przepływ| ≥ 90. percentyl z 60
    poprzednich sesji), `przeciw_duzemu`. Wybór reguły i horyzontu na 2024 r., test od 2025 r."""
    v = np.array([f for _, f in flows])
    res: dict[str, object] = {"sessions": len(flows)}
    cand: dict[str, list[tuple[int, float]]] = {}
    for i, (d, f) in enumerate(flows):
        entry = d + DAY + 14 * HOUR
        past = np.abs(v[max(0, i - 60) : i])
        big = past.shape[0] >= 20 and abs(f) >= np.quantile(past, 0.9)  # noqa: PLR2004
        for h in (24, 72):
            r = cl.ret("BTC", entry, entry + h * HOUR)
            if not math.isfinite(r):
                continue
            s = float(np.sign(f))
            cand.setdefault(f"za_przeplywem_{h}h", []).append((entry, s * r - COST))
            if big:
                cand.setdefault(f"za_duzym_{h}h", []).append((entry, s * r - COST))
                cand.setdefault(f"przeciw_duzemu_{h}h", []).append((entry, -s * r - COST))
    for name, rows in cand.items():
        a = np.array(rows, dtype=np.float64)
        ts = a[:, 0].astype(np.int64)
        tr, te = ts < ETF_TRAIN_END, ts >= ETF_TRAIN_END
        res[name] = {
            "train_2024": stats(a[tr, 1], ts[tr]),
            "test_2025_plus": stats(a[te, 1], ts[te]),
        }
    best = max(cand, key=lambda r: res[r]["train_2024"].get("mean_net", -1))  # type: ignore[union-attr]
    res["wybrana_na_2024"] = best
    res["przechodzi"] = passes(res[best]["test_2025_plus"])  # type: ignore[index]
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candles", type=Path, required=True)
    ap.add_argument("--makro", type=Path, required=True)
    ap.add_argument("--unlocks-dir", type=Path, required=True)
    ap.add_argument("--etf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--skip-bands", action="store_true")
    ap.add_argument("--config", type=Path)
    a = ap.parse_args()
    c = pl.read_parquet(a.candles).cast({"ts": pl.Int64}).sort("base", "ts")
    cl = Closes(c)
    bases = sorted(cl.by)
    events = macro_events(a.makro)
    out: dict[str, object] = {
        "period_candles": {
            "from": dt.datetime.fromtimestamp(int(c["ts"].min()) / 1000, dt.UTC).date().isoformat(),
            "to": dt.datetime.fromtimestamp(int(c["ts"].max()) / 1000, dt.UTC).date().isoformat(),
        },
        "cost": COST,
        "makro": {"events": len(events), "kierunek": macro_direction(cl, events, bases)},
    }
    print("makro kierunek", json.dumps(out["makro"])[:800], flush=True)
    ev = unlock_events(a.unlocks_dir)
    out["odblokowania"] = unlocks(cl, ev)
    print("odblokowania", json.dumps(out["odblokowania"])[:800], flush=True)
    out["etf"] = etf(cl, etf_flows(a.etf))
    print("etf", json.dumps(out["etf"])[:800], flush=True)
    if not a.skip_bands:
        bands = macro_bands(c, events)
        out["makro"]["pasma"] = bands  # type: ignore[index]
        if a.config is not None:
            patch_config(a.config, bands)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
