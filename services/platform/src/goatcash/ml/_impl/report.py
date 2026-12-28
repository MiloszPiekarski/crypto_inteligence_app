"""Raport walk-forward 24 h (roadmapa E8, zakres 7 ścieżki pracy; kryterium G8p).

Raport jest kompletny, gdy ma wszystkie sekcje z `SECTIONS` (sprawdza `missing_sections`):
dane z hashami, podziały, wyniki foldów i siatki, ocena na zbiorze zamkniętym względem
punktów odniesienia (Brier, log-loss, AUC, ECE, pinball, pokrycie q10–q90 z celem 75–85%,
q05–q95 i q25–q75), tabela kalibracji, wnioski (także „brak przewagi”) i ograniczenia.
Metryki główne na podzbiorze bez nakładania (prognozy z `as_of` o 00:00 UTC, jak w E7);
metryki ze wszystkich godzin z adnotacją. Wszystkie chwile w UTC.

Status „eksperymentalny” (ECE > 0,05) liczony jak w E7: ECE połączonych prognoz poza próbą
(walidacja wszystkich foldów walk-forward i zbiór zamknięty, 00:00 UTC), nie tylko zbioru
zamkniętego (audyt E8, P2). Przewaga w Brierze dopiero od różnicy `BRIER_MARGIN` (D4).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
import numpy.typing as npt

from goatcash.ml._impl.labels import DAY_MS
from goatcash.ml._impl.metrics import (
    BRIER_MARGIN,
    EXPERIMENTAL_ECE,
    auc,
    brier,
    brier_advantage,
    coverage,
    ece,
    log_loss,
    pinball,
)
from goatcash.ml._impl.models import CONTRACT_LEVELS, QUANTILE_LEVELS, columns
from goatcash.ml._impl.pipeline import Predictions, Reference, TrainResult, grid_means

FloatArray = npt.NDArray[np.float64]
COVERAGE_TARGET = (0.75, 0.85)  # q10–q90, kryterium G8p (cel, wynik raportowany uczciwie)
HALF = 0.5
LAST_BIN = 9  # koszyk [0,9; 1] jest domknięty z prawej
SECTIONS: tuple[str, ...] = (
    "## 1. Dane",
    "## 2. Walidacja walk-forward",
    "## 3. Zbiór zamknięty",
    "## 4. Kalibracja",
    "## 5. Wnioski",
    "## 6. Ograniczenia",
)


def utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M UTC")


def day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%d")


def fmt(x: float | None, digits: int = 4) -> str:
    if x is None or not math.isfinite(x):
        return "–"
    return f"{x:.{digits}f}".replace(".", ",")


def pct(x: float | None) -> str:
    if x is None or not math.isfinite(x):
        return "–"
    return f"{100 * x:.1f}%".replace(".", ",")


@dataclass(frozen=True, slots=True)
class ProbScore:
    n: int
    brier: float
    log_loss: float
    auc: float
    ece: float


@dataclass(frozen=True, slots=True)
class QuantScore:
    n: int
    pinball7: float
    pinball5: float
    cov_80: float
    cov_90: float
    cov_50: float
    width_80: float


def prob_score(p: FloatArray, y: npt.NDArray[np.int8]) -> ProbScore:
    if p.shape[0] == 0:
        return ProbScore(0, math.nan, math.nan, math.nan, math.nan)
    return ProbScore(p.shape[0], brier(p, y), log_loss(p, y), auc(p, y), ece(p, y)[0])


def quant_score(q: FloatArray, r: FloatArray) -> QuantScore:
    if r.shape[0] == 0:
        return QuantScore(0, *(math.nan,) * 6)
    i = {lv: QUANTILE_LEVELS.index(lv) for lv in QUANTILE_LEVELS}
    return QuantScore(
        n=r.shape[0],
        pinball7=pinball(q, r, QUANTILE_LEVELS),
        pinball5=pinball(q[:, columns(CONTRACT_LEVELS)], r, CONTRACT_LEVELS),
        cov_80=coverage(q[:, i[0.10]], q[:, i[0.90]], r),
        cov_90=coverage(q[:, i[0.05]], q[:, i[0.95]], r),
        cov_50=coverage(q[:, i[0.25]], q[:, i[0.75]], r),
        width_80=float(np.mean(q[:, i[0.90]] - q[:, i[0.10]])),
    )


def midnight(pred: Predictions) -> npt.NDArray[np.bool_]:
    """Podzbiór bez nakładania: prognozy z `as_of` o 00:00 UTC (okna 24 h rozłączne)."""
    return pred.as_of % DAY_MS == 0


@dataclass(frozen=True, slots=True)
class Calibration:
    """ECE połączonych prognoz poza próbą (foldy + zbiór zamknięty, 00:00 UTC), jak w E7."""

    n: int
    ece: float

    @property
    def experimental(self) -> bool:
        return self.ece > EXPERIMENTAL_ECE


def out_of_sample_calibration(result: TrainResult) -> Calibration:
    ps: list[FloatArray] = []
    ys: list[npt.NDArray[np.int8]] = []
    for f in result.folds:
        if f.chosen is None:
            raise ValueError(f"fold {f.index}: brak prognoz wybranej kombinacji")
        m = midnight(f.chosen)
        ps.append(f.chosen.p_up[m])
        ys.append(f.chosen.y[m])
    m = midnight(result.holdout)
    ps.append(result.holdout.p_up[m])
    ys.append(result.holdout.y[m])
    p, y = np.concatenate(ps), np.concatenate(ys)
    return Calibration(int(p.shape[0]), ece(p, y)[0] if p.shape[0] else math.nan)


@dataclass(frozen=True, slots=True)
class Comparison:
    label: str
    mask_name: str
    model: ProbScore
    const: ProbScore
    freq: ProbScore
    model_q: QuantScore
    clim_q: QuantScore


def compare(
    pred: Predictions, ref: Reference, mask: npt.NDArray[np.bool_], label: str, mask_name: str
) -> Comparison:
    y, p, r, q = pred.y[mask], pred.p_up[mask], pred.ret[mask], pred.quantiles[mask]
    n = y.shape[0]
    clim = np.tile(ref.quantiles, (n, 1))
    return Comparison(
        label=label,
        mask_name=mask_name,
        model=prob_score(p, y),
        const=prob_score(np.full(n, 0.5), y),
        freq=prob_score(np.full(n, ref.freq_up), y),
        model_q=quant_score(q, r),
        clim_q=quant_score(clim, r),
    )


def _prob_rows(c: Comparison) -> list[str]:
    rows = [
        ("ml_forecaster (LightGBM + izotoniczna)", c.model),
        ("punkt odniesienia E8: stała 0,5", c.const),
        ("punkt odniesienia E8: częstość wzrostów w treningu", c.freq),
    ]
    return [
        f"| {name} | {s.n} | {fmt(s.brier)} | {fmt(s.log_loss)} | {fmt(s.auc, 3)} | {fmt(s.ece)} |"
        for name, s in rows
    ]


def _quant_rows(c: Comparison) -> list[str]:
    rows = [
        ("ml_forecaster (LightGBM + CQR)", c.model_q),
        ("punkt odniesienia E8: klimatologia (kwantyle z treningu)", c.clim_q),
    ]
    return [
        f"| {name} | {s.n} | {fmt(s.pinball7, 5)} | {fmt(s.pinball5, 5)} | {pct(s.cov_80)}"
        f" | {pct(s.cov_90)} | {pct(s.cov_50)} | {fmt(s.width_80)} |"
        for name, s in rows
    ]


def conclusions(main: Comparison, calibration: Calibration) -> list[str]:
    m, best_ref = main.model, min(main.const.brier, main.freq.brier)
    lines: list[str] = []
    if brier_advantage(m.brier, best_ref):
        lines.append(
            f"- Kierunek: Brier modelu {fmt(m.brier)} jest niższy od najlepszego punktu"
            f" odniesienia E8 ({fmt(best_ref)}): przewaga {fmt(best_ref - m.brier)}"
            f" (co najmniej {fmt(BRIER_MARGIN, 3)}; bez testu istotności w ścieżce pracy)."
        )
    else:
        why = (
            f"różnica {fmt(best_ref - m.brier)} poniżej progu {fmt(BRIER_MARGIN, 3)}"
            if math.isfinite(m.brier) and m.brier < best_ref
            else "model nie jest lepszy"
        )
        lines.append(
            f"- Kierunek: **brak przewagi** nad punktem odniesienia ({why}): Brier modelu"
            f" {fmt(m.brier)}, najlepszy punkt odniesienia E8 {fmt(best_ref)}. Wynik raportowany"
            " uczciwie; w fuzji (E9) agent bez przewagi nad punktem odniesienia dostaje wagę 0."
        )
    rule = (
        f"ECE połączonych prognoz poza próbą (foldy walk-forward i zbiór zamknięty, 00:00 UTC,"
        f" N = {calibration.n}) {fmt(calibration.ece)}"
    )
    if calibration.experimental:
        lines.append(
            f"- Kalibracja: {rule} > {fmt(EXPERIMENTAL_ECE, 2)}: agent **eksperymentalny**"
            f" (reguła jak w E7); ECE na samym zbiorze zamkniętym {fmt(m.ece)}."
        )
    else:
        lines.append(
            f"- Kalibracja: {rule} ≤ {fmt(EXPERIMENTAL_ECE, 2)} (reguła jak w E7); ECE na samym"
            f" zbiorze zamkniętym {fmt(m.ece)}."
        )
    cov = main.model_q.cov_80
    lo, hi = COVERAGE_TARGET
    verdict = "w celu" if lo <= cov <= hi else "**poza celem**"
    lines.append(f"- Pokrycie q10–q90: {pct(cov)} ({verdict} {pct(lo)}–{pct(hi)}; nominalnie 80%).")
    if main.model_q.pinball7 < main.clim_q.pinball7:
        lines.append(
            f"- Kwantyle: pinball modelu {fmt(main.model_q.pinball7, 5)} niższy od klimatologii"
            f" ({fmt(main.clim_q.pinball7, 5)})."
        )
    else:
        lines.append(
            "- Kwantyle: **brak przewagi** nad klimatologią (pinball"
            f" {fmt(main.model_q.pinball7, 5)} vs {fmt(main.clim_q.pinball7, 5)})."
        )
    return lines


def render(result: TrainResult, *, run: str = "lokalnie", commit: str = "", extra: str = "") -> str:
    """Raport Markdown; `extra`: dodatkowa sekcja po zbiorze zamkniętym (porównanie z E7)."""
    d, pl_ = result.data, result.plan
    h = result.holdout
    dev_rows = int(pl_.dev.sum())
    main = compare(h, result.holdout_reference, midnight(h), "zbiór zamknięty", "00:00 UTC")
    every = compare(
        h,
        result.holdout_reference,
        np.ones(h.y.shape[0], bool),
        "zbiór zamknięty",
        "wszystkie godziny",
    )
    out: list[str] = [
        f"# Raport walk-forward modelu ML, horyzont {d.horizon_hours} h (E8)",
        "",
        f"- Przebieg: {run}; commit: `{commit or 'nieznany'}`.",
        f"- Granica danych (`until`): {utc(d.until_ms)}; wszystkie chwile w UTC.",
        f"- Seed: {result.config.seed}; wątki LightGBM: {result.config.threads}.",
        "",
        SECTIONS[0],
        "",
        f"- Pary ({len(d.pairs)}): {', '.join(str(p) for p in d.pairs)}.",
        f"- Wiersze z etykietą: {d.n} (od {utc(int(d.as_of.min()))} do {utc(int(d.as_of.max()))});"
        f" rozwojowe: {dev_rows}, zbiór zamknięty: {int(pl_.holdout.sum())}.",
        f"- Odsetek wzrostów (y = 1): {pct(float(d.y.mean()))}.",
        f"- Hash świec (SHA-256, definicja jak `data_hash` E7): `{d.candles_hash}`.",
        f"- Hash zbioru (cechy, etykiety, definicje): `{result.dataset_hash}`.",
        f"- Wersja `fs-1p`: `{d.fs_version}`; cechy w modelu ({len(d.feature_names)}):"
        f" {', '.join(d.feature_names)}.",
    ]
    if d.rejected:
        out.append("- Cechy odrzucone przez strażnika wycieku:")
        out.extend(f"  - `{name}`: {why}" for name, why in sorted(d.rejected.items()))
    else:
        out.append("- Cechy odrzucone przez strażnika wycieku: brak.")
    out += [
        "",
        SECTIONS[1],
        "",
        f"- Zbiór zamknięty od {utc(pl_.holdout_start_ms)} (ostatnie"
        f" {result.config.split.holdout_days} dni); nie bierze udziału w wyborze.",
        f"- Purging = horyzont {d.horizon_hours} h; przerwa embarga {pl_.embargo_ms // 3_600_000} h"
        f" ({pct(result.config.split.embargo_frac)} długości szeregu) między etykietami"
        " treningu a walidacją i fragmentem kalibracji.",
        f"- Foldy: {len(result.folds)} (walidacja co {result.config.split.val_days} dni,"
        f" pierwszy trening ≥ {result.config.split.min_train_days} dni, okno rozszerzające);"
        f" fragment kalibracji: ostatnie {pct(result.config.split.cal_frac)} czasu treningu.",
        f"- Wybrane parametry kierunku: `{dict(result.direction_params)}`; kwantyli:"
        f" `{dict(result.quantile_params)}`.",
        "",
        "| Fold | Walidacja (UTC) | Uczenie | Kalibracja | Walidacja | Brier (00:00 UTC) | AUC |"
        " ECE | Pokrycie q10–q90 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for f in result.folds:
        if f.chosen is None:
            raise ValueError(f"fold {f.index}: brak prognoz wybranej kombinacji")
        m = midnight(f.chosen)
        ps = prob_score(f.chosen.p_up[m], f.chosen.y[m])
        qs = quant_score(f.chosen.quantiles[m], f.chosen.ret[m])
        out.append(
            f"| {f.index + 1} | {day(f.val_start_ms)} – {day(f.val_end_ms - 1)} | {f.n_fit} |"
            f" {f.n_cal} | {f.n_val} | {fmt(ps.brier)} | {fmt(ps.auc, 3)} | {fmt(ps.ece)} |"
            f" {pct(qs.cov_80)} |"
        )
    out += [
        "",
        "Siatka (średnia na walidacji foldów, wszystkie godziny):",
        "",
        "| Kombinacja | log-loss (kierunek) | pinball (7 kwantyli) |",
        "| --- | --- | --- |",
    ]
    out += [f"| `{dict(c)}` | {fmt(ll, 5)} | {fmt(pb, 6)} |" for c, ll, pb in grid_means(result)]
    head_p = "| Prognoza | N | Brier | log-loss | AUC | ECE |"
    sep_p = "| --- | --- | --- | --- | --- | --- |"
    head_q = (
        "| Kwantyle | N | pinball (7) | pinball (5 z kontraktu) | pokrycie q10–q90 | q05–q95"
        " | q25–q75 | średnia szerokość q10–q90 |"
    )
    sep_q = "| --- | --- | --- | --- | --- | --- | --- | --- |"
    out += ["", SECTIONS[2], ""]
    for c, note in (
        (main, "metryki główne, prognozy bez nakładania"),
        (
            every,
            "prognozy co godzinę nakładają się: efektywna liczba niezależnych prognoz"
            " ok. 24 razy mniejsza niż N",
        ),
    ):
        out += [
            f"### {c.mask_name} ({note})",
            "",
            head_p,
            sep_p,
            *_prob_rows(c),
            "",
            head_q,
            sep_q,
            *_quant_rows(c),
            "",
        ]
    m0 = midnight(h)
    main_p = h.p_up[m0]
    q50_up: npt.NDArray[np.bool_] = h.quantiles[m0][:, QUANTILE_LEVELS.index(0.50)] > 0
    sign = float((main_p > HALF).mean()) if main_p.size else math.nan
    consistent = float(((main_p > HALF) == q50_up).mean()) if main_p.size else math.nan
    out += [
        f"- Odsetek prognoz `p_up` > 0,5 (00:00 UTC): {pct(sign)}; zgodność znaku `p_up` − 0,5"
        f" i mediany q50: {pct(consistent)} (model kierunku i kwantyli są osobne).",
        "",
        *([extra] if extra else []),
        SECTIONS[3],
        "",
        "Koszyki ECE na zbiorze zamkniętym (00:00 UTC):",
        "",
        "| Koszyk p | N | średnie p | częstość wzrostów |",
        "| --- | --- | --- | --- |",
    ]
    for b in ece(h.p_up[m0], h.y[m0])[1]:
        lo = b.index / 10
        out.append(
            f"| [{fmt(lo, 1)}; {fmt(lo + 0.1, 1)}{']' if b.index == LAST_BIN else ')'} | {b.n} |"
            f" {fmt(b.mean_p, 3)} | {fmt(b.freq_up, 3)} |"
        )
    calibration = out_of_sample_calibration(result)
    out += [
        "",
        f"ECE połączonych prognoz poza próbą (walidacja foldów i zbiór zamknięty, 00:00 UTC,"
        f" N = {calibration.n}): {fmt(calibration.ece)}; status agenta:"
        f" {'**eksperymentalny**' if calibration.experimental else 'nie eksperymentalny'}"
        f" (ECE > {fmt(EXPERIMENTAL_ECE, 2)} = eksperymentalny, jak w E7).",
    ]
    out += ["", SECTIONS[4], "", *conclusions(main, calibration), ""]
    out += [
        SECTIONS[5],
        "",
        "- Punkty odniesienia E8 w sekcji 3 (stała 0,5, częstość wzrostów, klimatologia) są"
        " dodatkowe; porównanie z `baseline_50`, `baseline_freq` i agentami E7 na tych samych"
        " świecach i dniach: sekcja 3a (raport z `--compare-e7`).",
        "- Etykiety godzinowe nakładają się (24 h): metryki główne na 00:00 UTC; korekta"
        " conformal zakłada wymienność danych, której szereg czasowy nie spełnia, więc"
        " pokrycie na zbiorze zamkniętym może odbiegać od nominalnego.",
        "- Bez testu istotności różnic (Diebold-Mariano: ścieżka produktu); model oceniany na"
        " zbiorze zamkniętym jest uczony raz, na danych rozwojowych, bez retreningu w jego"
        " trakcie.",
        "- Artefakt agenta `ml_forecaster` to inny model: te same wybrane parametry, ale uczony"
        " ponownie na wszystkich wierszach z etykietą znaną w `until` (także z okresu zbioru"
        " zamkniętego), z własnym fragmentem kalibracji na końcu historii. Metryki z sekcji 3 i 4"
        " dotyczą modelu rozwojowego; kalibracja artefaktu nie ma oceny poza próbą (sprawdzi ją"
        " dopiero Ledger na prognozach na żywo).",
        "",
        "Czas obliczeń: "
        + ", ".join(f"{k} {fmt(v, 1)} s" for k, v in sorted(result.timings.items()))
        + ".",
        "",
    ]
    return "\n".join(out)


def missing_sections(text: str, sections: Sequence[str] = SECTIONS) -> list[str]:
    return [s for s in sections if s not in text]
