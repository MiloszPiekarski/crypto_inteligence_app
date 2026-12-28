"""1000 ocen wzorcowych (golden files; bramka G9, E9-7; tabela testów E9, „Regresja”).

Przypadki są generowane deterministycznie (stałe ziarno): parametry fuzji (fuzja z różnymi
wagami albo reguła awaryjna z różnym najlepszym agentem), stan jakości danych, podzbiór
agentów z aktualnym dowodem (braki, dowód nieaktualny, inny horyzont), wartości `p_up`,
kwantyle, reżim. Wynik `build_assessment` (cała ocena: szansa, metoda, kwantyle, niezgoda,
ryzyko z powodami, komunikaty z tekstem, brakujący agenci) jest porównywany z zapisanym
plikiem `golden/assessments.jsonl.gz`: struktura, teksty i liczby całkowite dokładnie, liczby
zmiennoprzecinkowe z tolerancją względną 1e-9. Decyzja asystenta (zgoda ogólna właściciela
16.12.2026): pierwotne porównanie co do bitu padło na macOS w CI #541 (6 z 1000 ocen różniło
się na ostatnich bitach: inna biblioteka matematyczna niż na Linuksie, na którym plik powstał);
1e-9 jest o rzędy wielkości mniejsze od każdej różnicy, którą zmiana logiki mogłaby dać.

Zmiana kodu fuzji, reguł ryzyka albo szablonów, która zmienia którąkolwiek ocenę, wymaga
świadomego przepisania pliku (`GOATCASH_GOLDEN_UPDATE=1 make fusion-golden-test`) i uzasadnienia
różnicy w opisie PR (karta E9: „Brak zmian lub zmiany uzasadnione w PR”).
"""

from __future__ import annotations

import dataclasses
import gzip
import json
import math
import os
import random
from pathlib import Path
from typing import Any, cast

from fu_helpers import RULES, TEMPLATES, evidence, params, quantiles

from goatcash.fusion.api import EvidenceIn, build_assessment

GOLDEN = Path(__file__).parent / "golden" / "assessments.jsonl.gz"
N_CASES = 1000
SEED = 20261221
T = 1_766_275_200_000  # 2025-12-21T00:00:00Z
AGENTS = ("baseline_50", "baseline_freq", "trend", "regime", "historical", "risk", "ml_forecaster")
REGIMES = ("trend_up", "trend_down", "range", "high_volatility", "crisis")
DQ = ("ok", "ok", "ok", "degraded", "stale", None)


def _case(rng: random.Random) -> dict[str, Any]:
    if rng.random() < 0.5:
        fp = params(
            method="fusion",
            weights={"trend": rng.uniform(0, 2), "ml_forecaster": rng.uniform(0, 2)},
            var=rng.choice((0.03, 0.05, 0.08)),
            js=rng.choice((0.005, 0.02, 0.05)),
        )
    else:
        fp = params(
            method="best_agent",
            best=rng.choice(("trend", "baseline_freq", "ml_forecaster", "historical")),
            var=rng.choice((0.03, 0.05, 0.08)),
            js=rng.choice((0.005, 0.02, 0.05)),
        )
    ev: list[EvidenceIn] = []
    for a in AGENTS:
        if rng.random() < 0.15:
            continue  # brak dowodu agenta
        as_of = T if rng.random() > 0.05 else T - 3_600_000  # czasem dowód nieaktualny
        horizon = "1d" if rng.random() > 0.03 else "4h"
        p = None if a == "risk" else round(rng.uniform(0.2, 0.8), 6)
        q = (
            quantiles(rng.uniform(-0.01, 0.01), rng.uniform(0.005, 0.06))
            if a in {"risk", "historical", "ml_forecaster"}
            else None
        )
        regime = rng.choice(REGIMES) if a == "regime" else None
        e = evidence(a, as_of, p=p, q=q, regime=regime)
        ev.append(dataclasses.replace(e, horizon=horizon))
    return {"params": fp, "evidence": ev, "dq": rng.choice(DQ)}


def _serialize(out: Any) -> dict[str, Any]:
    """Cała ocena z tekstami komunikatów (bez zastrzeżenia: stały tekst)."""
    if out is None:
        return {"assessment": None}
    d = dataclasses.asdict(out)
    d.pop("disclaimer", None)
    return d


def _read() -> list[str]:
    with gzip.open(GOLDEN, "rt", encoding="utf-8") as f:
        return f.read().splitlines()


def _write(lines: list[str]) -> None:
    """gzip z mtime = 0: ten sam plik bajt w bajt przy tych samych ocenach (limit repo 500 KB)."""
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    with GOLDEN.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write(("\n".join(lines) + "\n").encode("utf-8"))


def _lines() -> list[str]:
    rng = random.Random(SEED)
    lines: list[str] = []
    for i in range(N_CASES):
        c = _case(rng)
        out = build_assessment(
            f"A{i:04d}",
            T,
            c["evidence"],
            c["dq"],
            params=c["params"],
            rules=RULES,
            templates=TEMPLATES,
            expected_agents=AGENTS,
        )
        lines.append(
            json.dumps(_serialize(out), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        )
    return lines


def test_golden_assessments_unchanged() -> None:
    lines = _lines()
    if os.environ.get("GOATCASH_GOLDEN_UPDATE") == "1":
        _write(lines)
    saved = _read()
    assert len(saved) == N_CASES
    diffs = [
        i
        for i, (a, b) in enumerate(zip(lines, saved, strict=True))
        if not _same(json.loads(a), json.loads(b))
    ]
    assert not diffs, f"{len(diffs)} ocen innych niż wzorcowe, pierwsze: {diffs[:10]}"


REL_TOL = 1e-9


def _same(a: object, b: object) -> bool:
    """Równość struktury; liczby zmiennoprzecinkowe z tolerancją względną (różnice platform)."""
    same_type = type(a) is type(b)
    if isinstance(a, float) or isinstance(b, float):
        if isinstance(a, bool) or isinstance(b, bool):
            return a == b
        if not isinstance(a, int | float) or not isinstance(b, int | float):
            return False
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=1e-12)
    if isinstance(a, dict) and isinstance(b, dict):
        da, db = cast(dict[str, Any], a), cast(dict[str, Any], b)
        return da.keys() == db.keys() and all(_same(da[k], db[k]) for k in da)
    if isinstance(a, list) and isinstance(b, list):
        la, lb = cast(list[Any], a), cast(list[Any], b)
        return len(la) == len(lb) and all(_same(x, y) for x, y in zip(la, lb, strict=True))
    return same_type and a == b


def test_same_tolerates_last_bits_only() -> None:
    """Tolerancja łapie tylko ostatnie bity: zmiana w 7. cyfrze, tekst albo klucz to różnica."""
    assert _same({"p": 0.1 + 0.2, "t": "x"}, {"p": 0.3, "t": "x"})
    assert not _same({"p": 0.3}, {"p": 0.3000003})
    assert not _same({"p": 0.3, "t": "x"}, {"p": 0.3, "t": "y"})
    assert not _same({"p": 0.3}, {"q": 0.3})
    assert not _same([1, 2], [1, 2, 3])
    assert not _same({"n": 1}, {"n": 1.0000001})


def test_golden_cases_cover_paths() -> None:
    """Przypadki obejmują obie metody, poziomy ryzyka, brak oceny i agentów pominiętych."""
    rows = [json.loads(x) for x in _read()]
    done = [r for r in rows if r.get("assessment", 1) is not None]
    assert {r["method"] for r in done} == {"fusion", "best_agent"}
    assert len({r["risk"]["level"] for r in done}) >= 3
    assert any(r["missing_agents"] for r in done)
    assert any(r["p_up"] is None for r in done) or any(r["quantiles"] is None for r in done)
