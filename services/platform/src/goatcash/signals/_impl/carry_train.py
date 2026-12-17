"""Trening carry: raport walk-forward i model z tych samych funkcji co na żywo (S9, S11).

Jedna procedura dla polecenia `python -m goatcash.signals carry` (model w pakiecie) i dla
cotygodniowego treningu w workerze (krok S11, decyzja S30): cechy `carry_panel`, etykieta
`carry_labels`, walk-forward z ostrożną kalibracją, polityka jak na żywo, strażnik S8/S20,
kryterium świeżości S26 (ostatnie 365 dni testu).

Recenzja S9, W3 (raport S11): te same sygnały modelu produkcyjnego (te same prognozy
walk-forward i ten sam wybór polityką) ocenione drugi raz przy wejściu godzinę po decyzji
(premia przy wejściu ze świecy zamkniętej w `as_of + 1 h`, funding w (wejście, wyjście],
wyjście 168 h po wejściu). Typ włącza się tylko, gdy przewaga w ostatnim roku jest także przy
takim wejściu; inaczej mogłaby pochodzić z krótkich skoków premii w chwili decyzji, których
nie da się wykonać.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from goatcash.signals._impl import report as rep
from goatcash.signals._impl.carry import (
    CARRY_COST,
    CARRY_HOURS,
    DAY_MS,
    DECISION_EVERY_H,
    FEATURES,
    FEATURES_VERSION,
    HOUR_MS,
    PARAMS,
    POLICY,
    RECENT_DAYS,
    carry_labels,
    carry_panel,
    recent_ok,
)
from goatcash.signals._impl.governor import Backtest, Status, status
from goatcash.signals._impl.model import FILES, FIRST_FOLD_MS, SignalModel, fit, walk_forward
from goatcash.signals._impl.model import load as load_model
from goatcash.signals._impl.model import save as save_model

ENTRY_CHECK_H = 1  # wejście godzinę po decyzji (recenzja S9, W3)
WARMUP_DAYS = 40  # pierwsza decyzja 40 dni po pierwszej świecy (30 dni z-score + zapas)
ARTIFACT_FILES = ("manifest.json", *FILES)


@dataclass(frozen=True, slots=True)
class Evaluation:
    """Walk-forward jednego wariantu wejścia: wynik przy progu, lata i ostatnie 365 dni."""

    backtest: Backtest
    by_year: dict[str, dict[str, float | int]]
    recent: dict[str, float | int]
    report: dict[str, Any]
    last_as_of: int


@dataclass(frozen=True, slots=True)
class TrainedCarry:
    doc: dict[str, Any]  # carry.json
    files: dict[str, str]  # artefakt modelu: manifest.json, model.txt, calibration.json
    report: dict[str, Any]  # carry-raport.json (wejście w chwili decyzji)

    @property
    def manifest_sha256(self) -> str:
        return str(self.doc["model"]["manifest_sha256"])


def carry_status(b0: Backtest, recent0: Mapping[str, float | int],
                 b1: Backtest, recent1: Mapping[str, float | int]) -> Status:  # fmt: skip
    """Status typu z walk-forward (bez rozliczeń na żywo): strażnik S8/S20 na wejściu
    w chwili decyzji, świeżość S26 przy obu wejściach i strażnik przy wejściu po godzinie."""
    fresh = recent_ok(dict(recent0)) and recent_ok(dict(recent1))
    if not fresh or status(b1, []) is Status.DISABLED:
        return Status.DISABLED
    return status(b0, [])


def decision_times(closes: pl.DataFrame) -> list[int]:
    step = DECISION_EVERY_H * HOUR_MS
    ts = closes["ts"].to_numpy()
    first = int(ts.min()) // step * step + WARMUP_DAYS * DAY_MS
    last = int(ts.max()) + HOUR_MS
    return list(range(first, last + 1, step))


def _years(as_of: np.ndarray) -> list[int]:
    return (as_of.astype("datetime64[ms]").astype("datetime64[Y]").astype(int) + 1970).tolist()


def labels_at(
    bases: list[str], as_ofs: list[int], funding: pl.DataFrame, premium: pl.DataFrame,
    delay_h: int,
) -> pl.DataFrame:  # fmt: skip
    """Etykieta dla wejścia `delay_h` godzin po decyzji (premia przy wejściu ze świecy
    zamkniętej w chwili wejścia, funding w (wejście, wyjście], wyjście 168 h po wejściu),
    przypisana do chwili decyzji; `known` = chwila wyjścia."""
    shift = delay_h * HOUR_MS
    lab = carry_labels(bases, [t + shift for t in as_ofs], funding, premium)
    return lab.with_columns((pl.col("as_of") - shift).alias("as_of"))


def evaluate(  # noqa: PLR0913 (prognozy i wynik jednego wariantu wejścia)
    p: np.ndarray,
    net: np.ndarray,
    as_of: np.ndarray,
    pair_idx: np.ndarray,
    exit_ms: np.ndarray,
    *,
    mask: np.ndarray,
) -> Evaluation:
    """Wynik sygnałów z prognoz `p` (walk-forward modelu produkcyjnego) polityką jak na żywo,
    przy wyniku transakcji `net` (wejście w chwili decyzji albo później). Wybór sygnałów
    zależy tylko od `p`, `as_of`, `pair_idx` i `exit_ms`, więc przy tych samych argumentach
    oba warianty wejścia oceniają te same sygnały (recenzja S11, B1)."""
    ev = np.isfinite(p) & mask & np.isfinite(net)
    if not ev.any():
        raise ValueError("carry: walk-forward bez żadnego wyniku (za krótka historia)")
    y = (net > 0).astype(np.int8)
    res = rep.summary(p[ev], y[ev], net[ev], as_of[ev], pair_idx=pair_idx[ev], exit_ms=exit_ms[ev])
    b = rep.backtest_at_threshold(res)
    sel = rep.policy_mask(p[ev], pair_idx[ev], as_of[ev], exit_ms[ev], 0.6)
    a_ev, n_ev, y_ev = as_of[ev][sel], net[ev][sel], y[ev][sel]
    years = np.array(_years(a_ev), dtype=np.int64)

    def stats(m: np.ndarray) -> dict[str, float | int]:
        k = int(m.sum())
        return {
            "n": k,
            "hit_rate": round(float(y_ev[m].mean()), 6) if k else 0.0,
            "mean_net": round(float(n_ev[m].mean()), 8) if k else 0.0,
        }

    last = int(as_of[ev].max())
    return Evaluation(
        backtest=b,
        by_year={str(yr): stats(years == yr) for yr in sorted(set(years.tolist()))},
        recent=stats(a_ev >= last - RECENT_DAYS * DAY_MS),
        report=res,
        last_as_of=last,
    )


def _wf(b: Backtest) -> dict[str, float | int]:
    return {
        "n": b.n,
        "hit_rate": round(b.hit_rate, 6),
        "mean_net": round(b.mean_net, 8),
        "months": b.months,
        "months_positive": b.months_positive,
        "mean_p": round(b.mean_p, 6),
    }


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).date().isoformat()


def train_carry(  # noqa: PLR0913 (dane i opis wyniku)
    funding: pl.DataFrame,
    premium: pl.DataFrame,
    closes: pl.DataFrame,
    *,
    version: str,
    source: str,
    exchange: str,
    trained_at: datetime,
    threads: int = 4,
    log: Callable[[str], None] = lambda _: None,
) -> TrainedCarry:
    """Walk-forward (wejście w chwili decyzji i godzinę po niej), model na całej historii
    i `carry.json`. Wejście: `funding` (base, ts, funding), `premium` (base, ts, close),
    `closes` (base, ts, close), `ts` w ms UTC."""
    bases = sorted(set(closes["base"].to_list()) & set(funding["base"].to_list()))
    as_ofs = decision_times(closes)
    panel = carry_panel(bases, as_ofs, funding, premium, closes)
    log(f"carry: {panel.height} wierszy, {len(bases)} par")
    lab0 = labels_at(bases, as_ofs, funding, premium, 0)
    lab1 = labels_at(bases, as_ofs, funding, premium, ENTRY_CHECK_H).select(
        "base", "as_of", pl.col("net").alias("net_1h")
    )
    df = (
        panel.join(lab0, on=["base", "as_of"], how="left")
        .join(lab1, on=["base", "as_of"], how="left")
        .sort("as_of", "base")
    )
    x = df.select(FEATURES).to_numpy().astype(np.float64)
    net = df["net"].to_numpy().astype(np.float64)
    net_1h = df["net_1h"].to_numpy().astype(np.float64)
    known_lab = np.isfinite(net)
    y = (np.nan_to_num(net, nan=-1.0) > 0).astype(np.int8)
    as_of = df["as_of"].to_numpy().astype(np.int64)
    known = np.where(known_lab, df["known"].to_numpy(), -1).astype(np.int64)
    pair_idx = np.array([bases.index(b) for b in df["base"].to_list()], dtype=np.int64)
    exit_ms = (as_of + CARRY_HOURS * HOUR_MS).astype(np.int64)
    valid = np.ones(as_of.shape[0], dtype=bool)
    p = walk_forward(x, y, as_of, known, valid, threads=threads, conservative=True, params=PARAMS)
    # Recenzja S9, W3 (S11, recenzja B1): te same prognozy i ten sam wybór sygnałów, wynik
    # przy wejściu godzinę później; wiersze z oboma wynikami znanymi
    both = known_lab & np.isfinite(net_1h)
    e0 = evaluate(p, net, as_of, pair_idx, exit_ms, mask=both)
    e1 = evaluate(p, net_1h, as_of, pair_idx, exit_ms, mask=both)
    model = fit(
        x, y, as_of, known, valid, feature_names=FEATURES, threads=threads, conservative=True,
        params=PARAMS,
    )  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        sha = save_model(model, Path(tmp), meta={"type": "carry_168h", "exchange": exchange})
        files = {n: (Path(tmp) / n).read_bytes().decode("utf-8") for n in ARTIFACT_FILES}
    st = carry_status(e0.backtest, e0.recent, e1.backtest, e1.recent)
    doc: dict[str, Any] = {
        "version": version,
        "source": source,
        "trained_at": trained_at.astimezone(UTC).isoformat(timespec="seconds"),
        "exchange": exchange,
        "hours": CARRY_HOURS,
        "features_version": FEATURES_VERSION,
        "cost": CARRY_COST,
        "period": {"from": _iso(FIRST_FOLD_MS), "to": _iso(e0.last_as_of - 1)},
        "policy": POLICY,
        "walk_forward": _wf(e0.backtest),
        "recent_365d": e0.recent,
        "by_year": e0.by_year,
        "entry_1h": {
            "walk_forward": _wf(e1.backtest),
            "recent_365d": e1.recent,
            "by_year": e1.by_year,
        },
        "status": st.value,
        "model": {"artifact_id": f"carry_168h_{sha[:12]}", "manifest_sha256": sha},
    }
    return TrainedCarry(doc=doc, files=files, report=e0.report)


def model_from_files(files: Mapping[str, str], expected_sha256: str) -> SignalModel:
    """Model z plików artefaktu (z bazy): ta sama kontrola SHA-256 co przy artefakcie z pakietu
    (manifest przypięty w `carry.json`, pliki przypięte w manifeście)."""
    if set(files) != set(ARTIFACT_FILES):
        raise ValueError("artefakt carry: niepełna lista plików")
    with tempfile.TemporaryDirectory() as tmp:
        for name in ARTIFACT_FILES:
            (Path(tmp) / name).write_bytes(files[name].encode("utf-8"))
        return load_model(Path(tmp), expected_sha256=expected_sha256)


def write_package(t: TrainedCarry, out: Path) -> None:
    """`carry.json`, `carry-raport.json` i `model/` (polecenie `python -m goatcash.signals
    carry`)."""
    (out / "model").mkdir(parents=True, exist_ok=True)
    for name, text in t.files.items():
        (out / "model" / name).write_bytes(text.encode("utf-8"))
    (out / "carry.json").write_text(json.dumps(t.doc, ensure_ascii=False, indent=2) + "\n", "utf-8")
    (out / "carry-raport.json").write_text(json.dumps(t.report, indent=1) + "\n", "utf-8")
