"""Raport walk-forward fuzji (G9p: „raport Brier fuzji vs najlepszy agent”, reguła awaryjna).

Wszystkie chwile w UTC (decyzja właściciela 03.12.2026). Liczby po polsku (przecinek).
Metryki ocen (Brier, log-loss, ECE, pinball, pokrycie) liczy Forecast Ledger E7
(`goatcash.ledger.api`, jedno źródło definicji). Raport kończy się parametrami produkcyjnymi
fuzji (JSON do przypięcia w repo) i blokiem walk-forward modelu ML (JSON do
`/v1/agents/ml_forecaster/metrics`, decyzja właściciela 03.12.2026 i P10).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from goatcash.fusion._impl.assessment import COIN_FLIP, FusionParams
from goatcash.fusion._impl.risk import LEVELS
from goatcash.fusion._impl.walkforward import BEST, FUSION, FusionResult
from goatcash.ledger.api import (
    EXPERIMENTAL_ECE,
    Metrics,
    Settlement,
    compute_metrics,
    pinball,
)

# Zastrzeżenia z decyzji P4 i P10 (karta E9; audyt E9, D4): każdy raport je zawiera.
ML_CAVEAT = (
    "Zastrzeżenie (P4): hiperparametry modelu ML wybrano na tych samych foldach walidacji"
    " (siatka 8 kombinacji), z których pochodzą jego prognozy poza próbą, co lekko zawyża"
    " wyniki ML."
)
ML_VS_G8P = (
    "Liczby mogą nieco różnić się od raportu G8p (P10): tu połączona próba poza próbą (foldy"
    " i zbiór zamknięty, od początku walidacji), w G8p sam zbiór zamknięty."
)
SECTIONS: tuple[str, ...] = (
    "## 1. Dane i prognozy poza próbą",
    "## 2. Foldy fuzji",
    "## 3. Brier: fuzja i najlepszy agent (reguła awaryjna)",
    "## 4. Kalibracja oceny łącznej",
    "## 5. Kwantyle oceny",
    "## 6. Ocena ryzyka",
    "## 7. Niezgoda agentów",
    "## 8. Parametry produkcyjne fuzji",
    "## 9. Model ML: wynik walk-forward",
)
ML_AGENT = "ml_forecaster"


def utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%d %H:%M UTC")


def f(x: float | None, digits: int = 4) -> str:
    if x is None or not math.isfinite(x):
        return "–"
    return f"{x:.{digits}f}".replace(".", ",")


def pct(x: float | None, digits: int = 1) -> str:
    if x is None or not math.isfinite(x):
        return "–"
    return f"{100 * x:.{digits}f}%".replace(".", ",")


def missing_sections(text: str) -> list[str]:
    return [s for s in SECTIONS if s not in text]


def metrics_json(m: Metrics) -> dict[str, Any]:
    """Metryki w formacie `agents/config/walkforward.json` (E7)."""
    return {
        "n": m.n,
        "n_p": m.n_p,
        "brier": m.brier,
        "log_loss": m.log_loss,
        "ece": m.ece,
        "n_q": m.n_q,
        "pinball": m.pinball,
        "coverage_90": m.coverage_90,
        "coverage_50": m.coverage_50,
        "up_rate": m.up_rate,
        "bins": [
            {"bin": b.index, "n": b.n, "mean_p": b.mean_p, "freq_up": b.freq_up} for b in m.bins
        ],
    }


def _baseline_brier(
    own: Sequence[Settlement], reference: Sequence[Settlement], baseline: str
) -> tuple[float | None, int]:
    keys = {(s.forecast.key.asset, s.forecast.key.as_of_ms) for s in own if s.brier is not None}
    values = [
        s.brier
        for s in reference
        if s.forecast.key.agent == baseline
        and s.brier is not None
        and (s.forecast.key.asset, s.forecast.key.as_of_ms) in keys
    ]
    return (math.fsum(values) / len(values), len(values)) if values else (None, 0)


def ml_walk_forward_block(
    ml: Sequence[Settlement], reference: Sequence[Settlement], *, run: str, data_hash: str
) -> dict[str, Any]:
    """Wynik walk-forward `ml_forecaster` (prognozy poza próbą z 00:00 UTC: walidacja foldów
    i zbiór zamknięty modelu rozwojowego), punkty odniesienia na tych samych (aktyw, dzień)."""
    own = sorted(
        (s for s in ml if s.forecast.key.as_of_ms % 86_400_000 == 0),
        key=lambda s: (s.forecast.key.as_of_ms, s.forecast.key.asset),
    )
    if not own:
        raise ValueError("brak prognoz modelu ML poza próbą")
    m = compute_metrics(own)
    b50, n50 = _baseline_brier(own, reference, "baseline_50")
    bfreq, nfreq = _baseline_brier(own, reference, "baseline_freq")
    return {
        "agent": ML_AGENT,
        "metrics": metrics_json(m),
        "brier_baseline_50": b50,
        "brier_baseline_50_n": n50,
        "brier_baseline_freq": bfreq,
        "brier_baseline_freq_n": nfreq,
        "experimental": m.experimental,
        "period": f"{utc(own[0].forecast.key.as_of_ms)} – {utc(own[-1].forecast.key.as_of_ms)}",
        "source": run,
        "data_hash": data_hash,
    }


def _fold_table(result: FusionResult) -> list[str]:
    lines = [
        "| Fold | Początek (T) | Kalibracja od | Część ucząca | Kalibracja | Oceniane |"
        " Wybrani (P1) i wagi | Najlepszy agent (P3) | Przewaga nad baseline_freq |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    counts: dict[int, int] = {}
    for s in result.scored:
        counts[s.fold] = counts.get(s.fold, 0) + 1
    for k, fit in enumerate(result.folds):
        weights = ", ".join(f"`{a}` {f(w, 3)}" for a, w in sorted(fit.weights.items())) or "brak"
        adv = ", ".join(
            f"`{a}` {f(st.advantage)} (N = {st.n})" for a, st in sorted(fit.stats.items())
        )
        lines.append(
            f"| {k + 1} | {utc(fit.t_ms)} | {utc(fit.cal_start)} | {fit.n_fit} | {fit.n_cal} |"
            f" {counts.get(k, 0)} | {weights} | `{fit.best}` | {adv or '–'} |"
        )
    return lines


def _decision(result: FusionResult) -> list[str]:
    fallback = result.method == "best_agent"
    lines = [
        f"Na wspólnych ocenianych wierszach (N = {result.decision_n}): Brier fuzji"
        f" {f(result.decision_brier_fusion)}, Brier najlepszego agenta (wybieranego"
        f" walk-forward regułą P3) {f(result.decision_brier_best)}.",
        "",
        (
            "**Reguła awaryjna: TAK.** Fuzja ma gorszy Brier niż najlepszy agent, więc ocena"
            " łączna = najlepszy agent"
            f" (w parametrach produkcyjnych: `{result.production.best}`)."
            if fallback
            else "**Reguła awaryjna: NIE.** Fuzja nie jest gorsza od najlepszego agenta;"
            " ocena łączna = fuzja."
        ),
        "",
        "| Agent | N | Brier agenta | Brier fuzji | Różnica (agent − fuzja) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in result.comparisons:
        name = "najlepszy agent (walk-forward)" if c.agent == BEST else f"`{c.agent}`"
        lines.append(
            f"| {name} | {c.n} | {f(c.brier_agent)} | {f(c.brier_fusion)} |"
            f" {f(c.brier_agent - c.brier_fusion)} |"
        )
    return lines


def _calibration(result: FusionResult) -> list[str]:
    m = result.metrics(FUSION)
    lo, hi = COIN_FLIP
    near = [s for s in result.scored if s.fused is not None and lo < s.fused < hi]
    total = sum(1 for s in result.scored if s.fused is not None)
    status = (
        "–"
        if m.ece is None
        else ("powyżej 0,05" if m.ece > EXPERIMENTAL_ECE else "nie więcej niż 0,05")
    )
    lines = [
        f"Ocena łączna (fuzja) poza próbą: N = {m.n}, Brier {f(m.brier)}, log-loss"
        f" {f(m.log_loss)}, ECE {f(m.ece)} ({status}). Ocen w przedziale 40–60% (poniżej progu"
        f" 60%, decyzja S21): {len(near)} z {total} ({pct(len(near) / total if total else None)}).",
        "",
        "| Koszyk p | N | średnie p | częstość wzrostów |",
        "| --- | --- | --- | --- |",
    ]
    lines += [
        f"| {b.index / 10:.1f}–{(b.index + 1) / 10:.1f} | {b.n} | {f(b.mean_p, 3)} |"
        f" {f(b.freq_up, 3)} |".replace(".", ",")
        for b in m.bins
    ]
    return lines


def _quantiles(result: FusionResult) -> list[str]:
    m = result.metrics(FUSION)
    rows = [s for s in result.scored if s.quantiles is not None]
    clim = [pinball(result.folds[s.fold].climatology, s.row.ret) for s in rows]
    clim_pin = math.fsum(clim) / len(clim) if clim else None
    lines = [
        f"Kwantyle oceny (mediana ważona + korekta conformal): N = {m.n_q}, pinball"
        f" {f(m.pinball, 5)} wobec {f(clim_pin, 5)} klimatologii foldu (kwantyle zwrotów części"
        f" uczącej), pokrycie q05–q95 {pct(m.coverage_90)} (nominalnie 90%), q25–q75"
        f" {pct(m.coverage_50)} (nominalnie 50%).",
        "",
        "| Fold | Wagi kwantyli (1/pinball, 0 = nie lepszy od klimatologii) | Korekta q25–q75 |"
        " Korekta q05–q95 |",
        "| --- | --- | --- | --- |",
    ]
    for k, fit in enumerate(result.folds):
        w = ", ".join(f"`{a}` {f(v, 1)}" for a, v in sorted(fit.quantile_weights.items()))
        lines.append(
            f"| {k + 1} | {w or '–'} | {f(fit.offsets['q25-q75'], 5)} |"
            f" {f(fit.offsets['q05-q95'], 5)} |"
        )
    return lines


def _risk(result: FusionResult) -> list[str]:
    th = result.thresholds
    lines = [
        f"Progi z okresu rozgrzewki ({utc(result.rows[0].day)} – {utc(result.eval_start_ms)},"
        f" wiersze z wynikiem znanym przed pierwszym foldem: {result.threshold_rows}),"
        f" {f(result.config.threshold_quantile * 100, 0)}. percentyl: VaR 95%"
        f" {pct(th['var_95'], 2)},"
        f" niezgoda (JS) {f(th['disagreement_js'], 5)} bitu. Status DQ historycznych chwil nie"
        " jest zapisany, więc raport ocenia ryzyko bez reguł DQ (wejście „ok”); reguły DQ"
        " sprawdza tabela przypadków G9p.",
        "",
        "| Poziom | N | Udział | Średnie abs(r24) | Najniższy r24 |",
        "| --- | --- | --- | --- | --- |",
    ]
    total = len(result.scored)
    for level in LEVELS:
        items = [s for s in result.scored if s.risk_level == level]
        mean_abs = math.fsum(abs(s.row.ret) for s in items) / len(items) if items else None
        worst = min((s.row.ret for s in items), default=None)
        lines.append(
            f"| {level} | {len(items)} | {pct(len(items) / total if total else None)} |"
            f" {pct(mean_abs, 2)} | {pct(worst, 2)} |"
        )
    codes: dict[str, int] = {}
    for s in result.scored:
        for c in s.risk_codes:
            codes[c] = codes.get(c, 0) + 1
    lines += ["", "Powody (liczba ocen): " + (", ".join(
        f"`{c}` {n}" for c, n in sorted(codes.items())
    ) or "brak")]  # fmt: skip
    return lines


def _disagreement(result: FusionResult) -> list[str]:
    ds = [s.disagreement for s in result.scored if s.disagreement is not None]
    if not ds:
        return ["Brak ocen z co najmniej dwoma agentami z `p_up`."]
    above = sum(1 for d in ds if d.js > result.thresholds["disagreement_js"])
    return [
        f"Oceny z niezgodą (co najmniej 2 agentów z `p_up`, bez punktów odniesienia): {len(ds)};"
        f" średni rozrzut {f(100 * math.fsum(d.spread for d in ds) / len(ds), 2)} pkt proc.,"
        f" średnia JS {f(math.fsum(d.js for d in ds) / len(ds), 5)} bitu, powyżej progu:"
        f" {above} ({pct(above / len(ds))}).",
    ]


def render(  # noqa: PLR0913 (opis przebiegu jawnie)
    result: FusionResult,
    params: FusionParams,
    ml_block: Mapping[str, Any],
    *,
    run: str,
    commit: str,
    data_hash: str,
    setup: str,
) -> str:
    rows = result.rows
    agents_p = sorted({a for r in rows for a in r.p})
    agents_q = sorted({a for r in rows for a in r.q})
    lines = [
        "# Raport fuzji walk-forward 24 h (E9, bramka G9p)",
        "",
        f"Przebieg: {run}. Commit: `{commit}`. Hash świec: `{data_hash}`.",
        f"Granica danych: {utc(result.until_ms)}. {setup}",
        "",
        SECTIONS[0],
        "",
        f"Wiersze (aktyw, dzień o 00:00 UTC) z prognozami poza próbą: {len(rows)}, aktywa:"
        f" {len({r.asset for r in rows})}, dni {utc(rows[0].day)} – {utc(rows[-1].day)}.",
        f"Agenci z `p_up`: {', '.join(f'`{a}`' for a in agents_p)}; z kwantylami:"
        f" {', '.join(f'`{a}`' for a in agents_q)}. Prognozy agentów E7 z ich walk-forward"
        " (parametry foldu z danych znanych na jego początku), `ml_forecaster` z walidacji foldów"
        " E8 i zbioru zamkniętego modelu rozwojowego (nigdy z artefaktu produkcyjnego). "
        + ML_CAVEAT,
        f"Rozgrzewka fuzji {result.config.warmup_days} dni (do {utc(result.eval_start_ms)}),"
        f" ponowne dopasowanie co {result.config.refit_days} dni, fragment kalibracji"
        f" {pct(result.config.cal_share, 0)} dni znanych w T, próg przewagi"
        f" {f(result.config.margin, 3)}, minimum {result.config.min_rows} wierszy; ocenianych"
        f" wierszy: {len(result.scored)}.",
        "",
        SECTIONS[1],
        "",
        *_fold_table(result),
        "",
        SECTIONS[2],
        "",
        *_decision(result),
        "",
        SECTIONS[3],
        "",
        *_calibration(result),
        "",
        SECTIONS[4],
        "",
        *_quantiles(result),
        "",
        SECTIONS[5],
        "",
        *_risk(result),
        "",
        SECTIONS[6],
        "",
        *_disagreement(result),
        "",
        SECTIONS[7],
        "",
        f"Wersja fuzji `{params.version}`, metoda `{params.method}`, najlepszy agent"
        f" `{params.best_agent}`; dopasowanie w {params.cutoff} na wszystkich prognozach poza"
        " próbą. Do przypięcia (`goatcash/fusion/config/params.json`, tylko po przeglądzie"
        " raportu):",
        "",
        "```json",
        params.dumps().rstrip("\n"),
        "```",
        "",
        SECTIONS[8],
        "",
        f"`ml_forecaster` poza próbą (00:00 UTC, {ml_block['period']}): N ="
        f" {ml_block['metrics']['n']}, Brier {f(ml_block['metrics']['brier'])} (baseline_freq"
        f" {f(ml_block['brier_baseline_freq'])}), ECE {f(ml_block['metrics']['ece'])},"
        f" pinball {f(ml_block['metrics']['pinball'], 5)}. Blok `walk_forward` do"
        " `/v1/agents/ml_forecaster/metrics` (plik `agents/config/ml_walkforward.json`). "
        + ML_CAVEAT
        + " "
        + ML_VS_G8P,
        "",
        "```json",
        json.dumps(ml_block, sort_keys=True, indent=2, ensure_ascii=False),
        "```",
        "",
    ]
    return "\n".join(lines)
