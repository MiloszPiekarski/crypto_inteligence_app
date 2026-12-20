"""S23 (decyzja S42): plan zakresu z granic dotknięcia, zlecenia z limitem, 4 hipotezy.

Wszystko według `docs/praca/preregistracja-s23.md` (zapisana przed tym kodem i wynikami):
- granice dotknięcia 24 h dokładnie procedurą S10a (`pasma_conformal.cases`,
  `calibration_mask`, koszyk wahań, ≥ 500 przypadków, 730 dni, wszystkie pary);
- decyzja codziennie o 00:00 UTC dnia D, okno: świece otwarte od D 00:00 do D 23:00;
- long: kupno z limitem po L (dołek ściśle niżej), sprzedaż z limitem po C_t od następnej
  świecy (szczyt ściśle wyżej), inaczej zamknięcie okna; short lustrzanie przy U;
- koszt 0,20% (informacyjnie 0,30%); obserwacja = dzień (średnia par z wypełnieniem);
- statystyka jak w S22 (bootstrap stacjonarny, blok 5, B 10 000, ziarno 23, Holm m = 4).

Uruchomienie: `uv run python ml/sygnaly/s23_zakres.py --swiece <katalog S15> --out <plik.json>`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl


def _mod(name: str) -> Any:
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


S19 = _mod("s19_fabryka")
PC = _mod("pasma_conformal")

HOUR = 3_600_000
DAY = 24 * HOUR
OKNO_H = 24
COST = 0.002
COST_INFO = 0.003
SEED = 23
MIN_N = 30
MIN_HIT = 0.6
ALPHA = 0.05
MIN_ROK = 5
START = int(datetime(2021, 1, 1, tzinfo=UTC).timestamp() * 1000)
EXIT_MAX = int(datetime(2026, 12, 16, 11, tzinfo=UTC).timestamp() * 1000)
POZIOMY = (0.9, 0.95)


@dataclass(frozen=True)
class Hipoteza:
    nr: str
    strona: str  # "long" albo "short"
    poziom: float
    opis: str


HIPOTEZY = (
    Hipoteza("R1", "long", 0.9, "kupno z limitem na dolnej granicy dotknięcia 90%"),
    Hipoteza("R2", "long", 0.95, "kupno z limitem na dolnej granicy dotknięcia 95%"),
    Hipoteza("R3", "short", 0.9, "sprzedaż z limitem na górnej granicy dotknięcia 90%"),
    Hipoteza("R4", "short", 0.95, "sprzedaż z limitem na górnej granicy dotknięcia 95%"),
)


@dataclass(frozen=True)
class Decyzja:
    """Granice dla pary w chwili t (00:00 UTC) i świece okna (otwarte t … t + 23 h)."""

    base: str
    t: int
    c0: float  # zamknięcie świecy otwartej o t − 1 h
    dolna: dict[float, float]
    gorna: dict[float, float]
    o: np.ndarray
    h: np.ndarray
    lo: np.ndarray
    c: np.ndarray


@dataclass(frozen=True)
class Wynik:
    zwrot: float  # przed kosztem
    wyjscie: str  # "cel" albo "czas"


def transakcja(  # noqa: PLR0913, PLR0917 (świece okna i parametry planu)
    o: np.ndarray,
    h: np.ndarray,
    lo: np.ndarray,
    c: np.ndarray,
    c0: float,
    granica: float,
    strona: str,
) -> Wynik | None:
    """Plan zakresu w jednym oknie; None, gdy zlecenie się nie wypełniło."""
    n = len(c)
    if strona == "long":
        hit = np.flatnonzero(lo < granica)
        if hit.size == 0:
            return None
        j = int(hit[0])
        wej = min(granica, float(o[j]))
        for k in range(j + 1, n):
            if h[k] > c0:
                return Wynik(max(c0, float(o[k])) / wej - 1, "cel")
        return Wynik(float(c[n - 1]) / wej - 1, "czas")
    hit = np.flatnonzero(h > granica)
    if hit.size == 0:
        return None
    j = int(hit[0])
    wej = max(granica, float(o[j]))
    for k in range(j + 1, n):
        if lo[k] < c0:
            return Wynik(wej / min(c0, float(o[k])) - 1, "cel")
    return Wynik(wej / float(c[n - 1]) - 1, "czas")


Granice = dict[str, tuple[dict[float, float], dict[float, float]]]


def kolumny(cs: pl.DataFrame) -> dict[str, np.ndarray]:
    return {k: cs[k].to_numpy() for k in ("base", "t", "known", "bucket", "zmin", "zmax", "sigma")}


def granice(k: dict[str, np.ndarray], t_dec: int) -> Granice:
    """Mnożniki dolnej i górnej granicy dotknięcia 24 h (granica = C_t · mnożnik) dla par
    z przypadkiem w chwili `t_dec`; procedura S10a: kalibracja z przypadków o wyniku znanym
    w `t_dec`, z 730 dni, wszystkich par, tego samego koszyka, co najmniej 500."""
    t, bucket, zmin, zmax, sigma = k["t"], k["bucket"], k["zmin"], k["zmax"], k["sigma"]
    m = PC.calibration_mask(t, k["known"], t_dec)
    out: Granice = {}
    sel = np.flatnonzero(t == t_dec)
    for b in np.unique(bucket[sel]):
        if b < 0:
            continue
        cal = m & (bucket == b)
        if cal.sum() < PC.MIN_CAL:
            continue
        q_lo = {a: float(np.quantile(zmin[cal], round(1 - a, 4))) for a in POZIOMY}
        q_hi = {a: float(np.quantile(zmax[cal], round(a, 4))) for a in POZIOMY}
        for i in sel[bucket[sel] == b]:
            skala = float(sigma[i]) * math.sqrt(OKNO_H)
            out[str(k["base"][i])] = (
                {a: math.exp(q_lo[a] * skala) for a in POZIOMY},
                {a: math.exp(q_hi[a] * skala) for a in POZIOMY},
            )
    return out


def decyzje(swiece: pl.DataFrame, cs: pl.DataFrame) -> list[Decyzja]:
    """Decyzje o 00:00 UTC od `START` z oknem zamkniętym najpóźniej `EXIT_MAX`."""
    tablice = {}
    for (base,), g in swiece.group_by("base", maintain_order=True):
        ts = g["ts"].to_numpy()
        tablice[base] = (
            {int(x): i for i, x in enumerate(ts)},
            g["open"].to_numpy(),
            g["high"].to_numpy(),
            g["low"].to_numpy(),
            g["close"].to_numpy(),
        )
    k = kolumny(cs)
    dni = sorted({int(x) for x in k["t"] if x % DAY == 0 and x >= START})
    out: list[Decyzja] = []
    for t_dec in dni:
        if t_dec + DAY > EXIT_MAX:
            break
        for base, (mn, mx) in sorted(granice(k, t_dec).items()):
            pos, o, h, lo, c = tablice[base]
            last = pos[t_dec - HOUR]
            okno = slice(last + 1, last + 1 + OKNO_H)
            c0 = float(c[last])
            out.append(
                Decyzja(
                    base,
                    t_dec,
                    c0,
                    {a: c0 * v for a, v in mn.items()},
                    {a: c0 * v for a, v in mx.items()},
                    o[okno],
                    h[okno],
                    lo[okno],
                    c[okno],
                )
            )
    return out


def obserwacje(ds: list[Decyzja], hip: Hipoteza, koszt: float = COST) -> list[Any]:
    """Obserwacja = dzień: średni wynik po kosztach par z wypełnionym zleceniem."""
    dzien: dict[int, list[Wynik]] = {}
    for d in ds:
        gr = d.dolna[hip.poziom] if hip.strona == "long" else d.gorna[hip.poziom]
        w = transakcja(d.o, d.h, d.lo, d.c, d.c0, gr, hip.strona)
        if w is not None:
            dzien.setdefault(d.t, []).append(w)
    return [
        S19.Obs(t, t + DAY, float(np.mean([w.zwrot for w in ws]) - koszt), len(ws))
        for t, ws in sorted(dzien.items())
    ]


def wyjscia(ds: list[Decyzja], hip: Hipoteza) -> dict[str, Any]:
    ws = []
    for d in ds:
        gr = d.dolna[hip.poziom] if hip.strona == "long" else d.gorna[hip.poziom]
        w = transakcja(d.o, d.h, d.lo, d.c, d.c0, gr, hip.strona)
        if w is not None:
            ws.append(w)
    return {
        "decyzje_par": len(ds),
        "wypelnione": len(ws),
        "odsetek_wypelnien": len(ws) / len(ds) if ds else None,
        "odsetek_wyjsc_z_celem": float(np.mean([w.wyjscie == "cel" for w in ws])) if ws else None,
        "trafnosc_transakcji": float(np.mean([w.zwrot - COST > 0 for w in ws])) if ws else None,
    }


def statystyka(obs: list[Any], rng: np.random.Generator) -> dict[str, Any]:
    out = S19.summary(obs)
    x = np.array([o.net for o in obs])
    if len(x) < 2:  # noqa: PLR2004
        return {**out, "p": 1.0, "p5": None, "lata": {}}
    bm: np.ndarray = S19.bootstrap_means(x, rng)
    mean = float(x.mean())
    out["p"] = float((np.sum(bm - mean >= mean) + 1) / (len(bm) + 1))
    out["p5"] = float(np.quantile(bm, 0.05))
    out["najgorszy_dzien"] = float(x.min())
    lata: dict[str, Any] = {}
    for y in sorted({S19.day_of(o.t).year for o in obs}):
        xs = [o.net for o in obs if S19.day_of(o.t).year == y]
        lata[str(y)] = {
            "n": len(xs),
            "srednia": float(np.mean(xs)),
            "trafnosc": float(np.mean(np.array(xs) > 0)),
        }
    out["lata"] = lata
    out["od"] = str(S19.day_of(obs[0].t))
    out["do"] = str(S19.day_of(obs[-1].t))
    return out


def przechodzi(s: dict[str, Any]) -> bool:
    lata = [v for v in s.get("lata", {}).values() if v["n"] >= MIN_ROK]
    return bool(
        s["n"] >= MIN_N
        and s.get("p_holm", 1.0) < ALPHA
        and (s.get("p5") or -1) > 0
        and s.get("trafnosc", 0) >= MIN_HIT
        and all(v["srednia"] > 0 for v in lata)
    )


def run(ds: list[Decyzja]) -> dict[str, Any]:
    rng = np.random.default_rng(SEED)
    wyniki: dict[str, dict[str, Any]] = {}
    for hip in HIPOTEZY:
        obs = obserwacje(ds, hip)
        info = obserwacje(ds, hip, COST_INFO)
        wyniki[hip.nr] = {
            "opis": hip.opis,
            **statystyka(obs, rng),
            **wyjscia(ds, hip),
            "srednia_przy_koszcie_0_30": float(np.mean([o.net for o in info])) if info else None,
            "obserwacje": [[str(S19.day_of(o.t)), o.net, o.legs] for o in obs],
        }
    adj = S19.holm([wyniki[h.nr]["p"] for h in HIPOTEZY])
    for hip, p in zip(HIPOTEZY, adj, strict=True):
        wyniki[hip.nr]["p_holm"] = p
        wyniki[hip.nr]["przechodzi"] = przechodzi(wyniki[hip.nr])
    return {
        "krok": "S23",
        "m": len(HIPOTEZY),
        "koszt": COST,
        "wyniki": wyniki,
        "przeszli": [h.nr for h in HIPOTEZY if wyniki[h.nr]["przechodzi"]],
    }


def load(swiece: Path) -> pl.DataFrame:
    ramki = []
    for f in sorted(swiece.glob("bn_*USDT.json")):
        a = np.array(json.loads(f.read_text()), dtype=float)
        ramki.append(
            pl.DataFrame(
                {
                    "base": f.stem[3:-4],
                    "ts": a[:, 0].astype(np.int64),
                    "open": a[:, 1],
                    "high": a[:, 2],
                    "low": a[:, 3],
                    "close": a[:, 4],
                }
            )
        )
    return pl.concat(ramki).sort("base", "ts")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--swiece", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    sw = load(a.swiece)
    cs = PC.cases(sw, OKNO_H)
    res = run(decyzje(sw, cs))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    for nr, s in res["wyniki"].items():
        lata = " ".join(
            f"{y}:{v['srednia'] * 100:+.2f}%({v['n']})" for y, v in s.get("lata", {}).items()
        )
        print(
            f"{nr} n={s['n']} traf={s.get('trafnosc', 0):.3f} "
            f"śr={s.get('srednia', 0) * 100:+.3f}% p={s['p']:.4f} holm={s['p_holm']:.4f} "
            f"p5={(s.get('p5') or 0) * 100:+.3f}% wyp={s['wypelnione']} "
            f"cel={s['odsetek_wyjsc_z_celem']} przechodzi={s['przechodzi']} | {lata}"
        )
    print("przeszli:", res["przeszli"])


if __name__ == "__main__":
    main()
