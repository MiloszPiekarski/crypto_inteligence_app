"""S23: analizy dodatkowe po kontroli niezależnej (NIE z preregistracji, bez wpływu na wynik).

Preregistracja S23 liczy dzień jako średnią par, w których zlecenie się wypełniło. Waga 1/n
zależy od liczby wypełnień, znanej dopiero po końcu dnia, więc takiego portfela nie da się
prowadzić (uwaga niezależnej kontroli, raport S23). Ten skrypt liczy to samo trzema miarami,
które da się zrealizować albo które są ostrożniejsze:
- **na transakcję:** każda wypełniona para osobno, wynik po koszcie 0,20%;
- **kapitał 1/N:** kapitał dzielony z góry na N równych części, N = liczba par z decyzją
  danego dnia (znana o 00:00); wynik dnia = suma wyników par z wypełnieniem / N;
- **zapas 0,5%:** liczymy tylko pary, w których cena w oknie zeszła co najmniej 0,5% za
  granicę (zlecenie w kolejce mogło się nie wypełnić przy dotknięciu „na włos”).

Uruchomienie: `uv run python ml/sygnaly/s23_dodatkowe.py --swiece <katalog> --out <plik.json>`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np


def _s23() -> Any:
    path = Path(__file__).with_name("s23_zakres.py")
    spec = importlib.util.spec_from_file_location("s23_zakres", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["s23_zakres"] = mod
    spec.loader.exec_module(mod)
    return mod


S23 = _s23()
ZAPASY = (0.0, 0.005)


def transakcje(ds: list[Any], hip: Any, zapas: float) -> list[tuple[int, float]]:
    """(dzień, wynik po koszcie) każdej wypełnionej pary; przy `zapas` > 0 tylko pary, w których
    cena w oknie przeszła granicę co najmniej o `zapas`."""
    out = []
    for d in ds:
        gr = (d.dolna if hip.strona == "long" else d.gorna)[hip.poziom]
        if hip.strona == "long" and not (d.lo < gr * (1 - zapas)).any():
            continue
        if hip.strona == "short" and not (d.h > gr * (1 + zapas)).any():
            continue
        w = S23.transakcja(d.o, d.h, d.lo, d.c, d.c0, gr, hip.strona)
        if w is not None:
            out.append((d.t, w.zwrot - S23.COST))
    return out


def portfel(tr: list[tuple[int, float]], n_dec: dict[int, int]) -> dict[int, float]:
    """Wynik dnia przy kapitale 1/N (N = liczba par z decyzją tego dnia)."""
    dzien: dict[int, float] = defaultdict(float)
    for t, x in tr:
        dzien[t] += x / n_dec[t]
    return dict(sorted(dzien.items()))


def _lata(pary: list[tuple[int, float]]) -> dict[str, list[float]]:
    lata: dict[str, list[float]] = defaultdict(list)
    for t, x in pary:
        lata[str(S23.S19.day_of(t).year)].append(x)
    return {y: [len(v), float(np.mean(v))] for y, v in sorted(lata.items())}


def miary(ds: list[Any], hip: Any, zapas: float, rng: np.random.Generator) -> dict[str, Any]:
    n_dec: dict[int, int] = defaultdict(int)
    for d in ds:
        n_dec[d.t] += 1
    tr = transakcje(ds, hip, zapas)
    x = np.array([v for _, v in tr])
    dz = portfel(tr, n_dec)
    p = np.array(list(dz.values()))
    lat = (max(dz) - min(dz)) / S23.DAY / 365.25
    top = np.sort(x)[::-1][: max(1, len(x) // 100)].sum()
    return {
        "transakcje": len(x),
        "na_transakcje_srednia": float(x.mean()),
        "na_transakcje_trafnosc": float((x > 0).mean()),
        "na_transakcje_p5": float(np.quantile(S23.S19.bootstrap_means(x, rng), 0.05)),
        "na_transakcje_lata": _lata(tr),
        "kapital_1_N_dni": len(p),
        "kapital_1_N_srednia_dnia": float(p.mean()),
        "kapital_1_N_trafnosc_dni": float((p > 0).mean()),
        "kapital_1_N_p5": float(np.quantile(S23.S19.bootstrap_means(p, rng), 0.05)),
        "kapital_1_N_najgorszy_dzien": float(p.min()),
        "kapital_1_N_suma_rocznie": float(p.sum() / lat),
        "kapital_1_N_lata": _lata(list(dz.items())),
        "udzial_top1proc_w_zysku": float(top / x.sum()) if x.sum() > 0 else None,
    }


def run(ds: list[Any]) -> dict[str, Any]:
    rng = np.random.default_rng(S23.SEED)
    out: dict[str, Any] = {"pary": sorted({d.base for d in ds}), "decyzje_par": len(ds)}
    for hip in S23.HIPOTEZY:
        out[hip.nr] = {f"zapas_{z}": miary(ds, hip, z, rng) for z in ZAPASY}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--swiece", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    sw = S23.load(a.swiece)
    res = run(S23.decyzje(sw, S23.PC.cases(sw, S23.OKNO_H)))
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    for hip in S23.HIPOTEZY:
        r = res[hip.nr]["zapas_0.0"]
        print(
            f"{hip.nr} transakcje={r['transakcje']} "
            f"na_tr={r['na_transakcje_srednia'] * 100:+.2f}% "
            f"p5={r['na_transakcje_p5'] * 100:+.2f}% "
            f"1/N={r['kapital_1_N_srednia_dnia'] * 100:+.3f}% p5={r['kapital_1_N_p5'] * 100:+.3f}%"
        )


if __name__ == "__main__":
    main()
