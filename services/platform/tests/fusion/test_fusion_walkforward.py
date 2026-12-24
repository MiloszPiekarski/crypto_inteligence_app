"""Walk-forward fuzji bez zaglądania w przyszłość (G9p, check `walk-forward`).

Każda warstwa ochrony ma osobny test, który pada po jej osłabieniu, także gdy inna warstwa
by to złapała (lekcje E7 i E8):
1. wybór agentów (P1) i najlepszy agent (P3) tylko z wierszy z wynikiem znanym w T:
   „wyrocznia” w przyszłości (agent znający wynik od dnia T) nie zmienia wyboru;
2. wagi rdzenia tylko z części uczącej: atrapa `fit_weights` zapisuje wiersze;
3. kalibracja izotoniczna i korekta conformal tylko na fragmencie kalibracji: atrapy
   `fit_calibration` i `conformal_offsets` zapisują wiersze;
4. klimatologia i wagi kwantyli tylko z części uczącej: atrapy zapisują wiersze;
5. progi ryzyka tylko z okresu rozgrzewki: atrapa i zmiana VaR w okresie ocenianym;
6. dzień d oceniany parametrami foldu, który zaczyna się nie później niż d; zmiana danych od
   dnia X nie zmienia ocen dni przed X (całość).
Do tego reguły P1 i P3 na granicach (próg 0,001, minimum 30 wierszy) i decyzja o regule
awaryjnej liczona w teście niezależnie od kodu.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

import pytest
from fu_helpers import RULES, T0, forecast, rows_with, synthetic_settlements

from goatcash.fusion._impl import walkforward as wf
from goatcash.fusion.api import (
    BEST,
    FUSION,
    FusionConfig,
    FusionResult,
    Row,
    agent_stats,
    best_agent,
    build_rows,
    fit_at,
    run_on_rows,
    select_agents,
    split_known,
)
from goatcash.ledger.api import DAY_MS, settle

CFG = FusionConfig(warmup_days=120, refit_days=30)
DAYS = 360


@pytest.fixture(scope="module")
def rows() -> list[Row]:
    return build_rows(synthetic_settlements(days=DAYS, seed=4))


def kw(rows: Sequence[Row]) -> dict[str, Any]:
    return {
        "candidates": wf.candidates_of(rows),
        "quantile_agents": wf.quantile_agents_of(rows),
        "config": CFG,
    }


def oracle(rows: Sequence[Row], agent: str, from_day: int) -> list[Row]:
    """Od dnia `from_day` agent zna wynik (p = 0,99 przy wzroście, 0,01 przy spadku)."""
    return [
        r if r.day < from_day else replace(r, p={**r.p, agent: 0.99 if r.y else 0.01}) for r in rows
    ]


def day(n: int) -> int:
    return T0 + n * DAY_MS


def same_fit(a: wf.Fitted, b: wf.Fitted) -> bool:
    return (
        a.selected == b.selected
        and a.best == b.best
        and dict(a.weights) == dict(b.weights)
        and (a.iso_x, a.iso_y) == (b.iso_x, b.iso_y)
        and dict(a.quantile_weights) == dict(b.quantile_weights)
        and a.climatology == b.climatology
        and dict(a.offsets) == dict(b.offsets)
    )


# ---------------------------------------------------------------- warstwa 1: wybór agentów


def test_layer1_selection_ignores_future_oracle(rows: list[Row]) -> None:
    t = day(200)
    base = fit_at(rows, t, **kw(rows))
    assert "regime" not in base.selected  # szum nie ma przewagi
    leaked = fit_at(oracle(rows, "regime", t), t, **kw(rows))
    assert same_fit(base, leaked)
    # kontrola testu: z wiedzą o przyszłości (T + 60 dni) wyrocznia byłaby wybrana i najlepsza
    later = fit_at(oracle(rows, "regime", t), t + 60 * DAY_MS, **kw(rows))
    assert "regime" in later.selected
    assert later.best == "regime"


def test_layer1_boundary_row_known_exactly_at_t(rows: list[Row]) -> None:
    """Wiersz z dnia T − 24 h ma wynik znany dokładnie w T: wchodzi do statystyk; dzień T nie."""
    t = day(200)
    seen = wf.known(rows, t)
    assert max(r.day for r in seen) == t - DAY_MS
    assert all(r.day + DAY_MS <= t for r in seen)
    stats_a = agent_stats(seen, ["trend"])
    changed = oracle(rows, "trend", t - DAY_MS)
    stats_b = agent_stats(wf.known(changed, t), ["trend"])
    assert stats_a["trend"].brier != stats_b["trend"].brier


# ---------------------------------------------------------------- warstwa 2: wagi rdzenia


def recorder(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    real: Callable[..., Any] = getattr(wf, name)

    def spy(*args: Any, **kwargs: Any) -> Any:
        calls.append((args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(wf, name, spy)
    return calls


def expected_parts(rows: Sequence[Row], t: int) -> tuple[list[Row], list[Row], int]:
    """Część ucząca i fragment kalibracji liczone w teście od zera (bez `split_known`)."""
    seen = [r for r in rows if r.day + DAY_MS <= t]
    days = sorted({r.day for r in seen})
    cal_start = days[len(days) - math.ceil(0.2 * len(days))]
    fit = [r for r in seen if r.day < cal_start]
    cal = [r for r in seen if r.day >= cal_start]
    return fit, cal, cal_start


def test_layer2_weights_fitted_on_training_part_only(
    rows: list[Row], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = recorder(monkeypatch, "fit_weights")
    t = day(250)
    fit_at(rows, t, **kw(rows))
    fit, _, cal_start = expected_parts(rows, t)
    used: list[Row] = list(calls[0][0][0])
    assert used == fit
    assert all(r.day + DAY_MS <= cal_start for r in used)


# ---------------------------------------------------------------- warstwa 3: kalibracja


def test_layer3_calibration_and_conformal_on_calibration_fragment_only(
    rows: list[Row], monkeypatch: pytest.MonkeyPatch
) -> None:
    iso = recorder(monkeypatch, "fit_calibration")
    conf = recorder(monkeypatch, "conformal_offsets")
    t = day(250)
    f = fit_at(rows, t, **kw(rows))
    _, cal, cal_start = expected_parts(rows, t)
    weighted = [a for a, w in f.weights.items() if w > 0]
    expected = [r for r in cal if all(a in r.p for a in weighted)]
    core, ys = iso[0][0]
    assert list(ys) == [r.y for r in expected]
    assert len(core) == len(expected)
    assert list(conf[0][0][0]) == cal
    assert all(r.day >= cal_start and r.day + DAY_MS <= t for r in cal)


# ---------------------------------------------------------------- warstwa 4: kwantyle


def test_layer4_climatology_and_quantile_weights_from_training_part(
    rows: list[Row], monkeypatch: pytest.MonkeyPatch
) -> None:
    clim = recorder(monkeypatch, "climatology")
    qw = recorder(monkeypatch, "quantile_weights")
    t = day(250)
    fit_at(rows, t, **kw(rows))
    fit, _, _ = expected_parts(rows, t)
    assert list(clim[0][0][0]) == fit
    assert list(qw[0][0][0]) == fit


# ---------------------------------------------------------------- warstwa 5: progi ryzyka


def test_layer5_thresholds_from_warmup_only(
    rows: list[Row], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = recorder(monkeypatch, "risk_thresholds")
    res = run_on_rows(rows, until_ms=day(DAYS), rules=RULES, config=CFG)
    used: list[Row] = list(calls[0][0][0])
    assert used
    assert all(r.day + DAY_MS <= res.eval_start_ms for r in used)
    # VaR 10 razy większy w okresie ocenianym nie zmienia progów
    big = [
        r
        if r.day < res.eval_start_ms
        else replace(r, q={**r.q, "risk": tuple(10 * v for v in r.q["risk"])})  # type: ignore[dict-item]
        for r in rows
    ]
    monkeypatch.undo()
    other = run_on_rows(big, until_ms=day(DAYS), rules=RULES, config=CFG)
    assert other.thresholds == res.thresholds


# ---------------------------------------------------------------- warstwa 6: ocena dnia


@pytest.fixture(scope="module")
def result(rows: list[Row]) -> FusionResult:
    return run_on_rows(rows, until_ms=day(DAYS), rules=RULES, config=CFG)


def test_layer6_day_scored_with_params_of_its_fold(rows: list[Row], result: FusionResult) -> None:
    starts = [f.t_ms for f in result.folds]
    assert starts == sorted(starts)
    assert starts[0] == result.eval_start_ms == rows[0].day + CFG.warmup_days * DAY_MS
    for s in result.scored[:: max(1, len(result.scored) // 60)]:
        k = s.fold
        assert starts[k] <= s.row.day
        assert k + 1 == len(starts) or s.row.day < starts[k + 1]
        again = fit_at(rows, starts[k], **kw(rows))
        assert s.fused == again.direction(s.row.p)
        assert s.best == again.best
        assert s.quantiles == again.quantiles(s.row.q)
    assert all(s.row.day >= result.eval_start_ms for s in result.scored)


def test_layer6_future_changes_do_not_change_past_scores(
    rows: list[Row], result: FusionResult
) -> None:
    x = day(250)
    changed = rows_with(oracle(rows, "regime", x), from_day=x, change={"trend": 1.0})
    other = run_on_rows(changed, until_ms=day(DAYS), rules=RULES, config=CFG)
    before = [s for s in result.scored if s.row.day < x]
    before_other = [s for s in other.scored if s.row.day < x]
    assert before
    assert [(s.fused, s.best, s.quantiles, s.risk_level) for s in before] == [
        (s.fused, s.best, s.quantiles, s.risk_level) for s in before_other
    ]
    # kontrola testu: oceny po X się zmieniły
    after = [(s.fused, s.quantiles) for s in result.scored if s.row.day >= x + 40 * DAY_MS]
    after_other = [(s.fused, s.quantiles) for s in other.scored if s.row.day >= x + 40 * DAY_MS]
    assert after != after_other


# ---------------------------------------------------------------- reguły P1 i P3, decyzja


def _rows_for_rule(advantage: float, n: int) -> list[Row]:
    """n wierszy: baseline_freq = 0,5, agent `a` = 0,5 + d przy wzroście i 0,5 − d przy
    spadku, z d dobranym tak, że Brier agenta = 0,25 − advantage."""
    d = 0.5 - math.sqrt(0.25 - advantage)
    out: list[Row] = []
    for i in range(n):
        y = i % 2
        out.append(
            Row(
                "BTC",
                day(i),
                0.01 if y else -0.01,
                y,
                {"baseline_freq": 0.5, "a": 0.5 + d if y else 0.5 - d},
                {},
                None,
            )
        )
    return out


@pytest.mark.parametrize(
    ("advantage", "n", "selected"),
    [
        (0.0011, 30, True),
        (0.0009, 30, False),
        (0.0011, 29, False),
        (0.05, 400, True),
        (-0.01, 400, False),
    ],
)
def test_rule_p1_margin_and_minimum(advantage: float, n: int, selected: bool) -> None:
    rs = _rows_for_rule(advantage, n)
    stats = agent_stats(rs, ["a"])
    assert abs(stats["a"].advantage - advantage) < 1e-12
    assert ("a" in select_agents(stats, CFG)) is selected


def test_rule_p3_best_agent() -> None:
    stats = {
        "x": wf.AgentStat("x", 100, 0.240, 0.250),
        "y": wf.AgentStat("y", 100, 0.230, 0.250),
        "z": wf.AgentStat("z", 100, 0.200, 0.250),
    }
    assert best_agent(stats, ("x", "y")) == "y"  # z ma niższy Brier, ale nie jest wybrany
    assert best_agent(stats, ()) == "baseline_freq"


def test_fallback_decision_matches_independent_brier(result: FusionResult) -> None:
    both = [s for s in result.scored if s.fused is not None and s.best_p is not None]
    b_f = sum((s.fused - s.row.y) ** 2 for s in both if s.fused is not None) / len(both)
    b_b = sum((s.best_p - s.row.y) ** 2 for s in both if s.best_p is not None) / len(both)
    assert result.decision_n == len(both)
    assert abs((result.decision_brier_fusion or 0) - b_f) < 1e-12
    assert abs((result.decision_brier_best or 0) - b_b) < 1e-12
    assert result.method == ("fusion" if b_f <= b_b else "best_agent")
    # rozliczenia Ledgera = te same oceny
    assert result.metrics(FUSION).n == sum(1 for s in result.scored if s.fused is not None)
    assert result.metrics(BEST).n == sum(1 for s in result.scored if s.best_p is not None)


def _scored(fused: float | None, best_p: float | None, y: int) -> wf.Scored:
    row = Row("BTC", day(0), 0.01 if y else -0.01, y, {}, {}, None)
    return wf.Scored(row, 0, fused, "trend", best_p, None, None, "niskie", ())


def test_fallback_triggers_only_when_fusion_worse() -> None:
    """Reguła awaryjna na ocenach ułożonych ręcznie (Brier liczony na kartce)."""
    # fuzja: (0,6 − 1)² = 0,16 i (0,4 − 0)² = 0,16 → 0,16; agent: 0,09 i 0,09 → 0,09
    worse = [_scored(0.6, 0.7, 1), _scored(0.4, 0.3, 0), _scored(None, 0.9, 1)]
    assert wf.decide(worse) == ("best_agent", 2, pytest.approx(0.16), pytest.approx(0.09))
    # remis: fuzja zostaje (gorsza = ściśle większy Brier)
    tie = [_scored(0.7, 0.7, 1), _scored(0.3, 0.3, 0)]
    assert wf.decide(tie)[0] == "fusion"
    better = [_scored(0.8, 0.7, 1), _scored(0.2, 0.3, 0), _scored(0.5, None, 1)]
    assert wf.decide(better) == ("fusion", 2, pytest.approx(0.04), pytest.approx(0.09))
    with pytest.raises(ValueError, match="brak wspólnych"):
        wf.decide([_scored(None, 0.5, 1)])


# ---------------------------------------------------------------- wiersze


def test_build_rows_rules() -> None:
    a = settle(forecast("trend", "BTC", day(1), p=0.6, regime="range"), 0.01)
    b = settle(forecast("ml_forecaster", "BTC", day(1), p=0.55), 0.01)
    rows = build_rows([a, b, settle(forecast("trend", "BTC", day(1) + 3_600_000, p=0.6), 0.02)])
    assert len(rows) == 1
    assert rows[0].regime == "range"
    assert rows[0].p == {"trend": 0.6, "ml_forecaster": 0.55}
    with pytest.raises(ValueError, match="różne zwroty"):
        build_rows([a, settle(forecast("risk", "BTC", day(1), q=(-1, -0.5, 0, 0.5, 1)), 0.02)])
    with pytest.raises(ValueError, match="dwie prognozy"):
        build_rows([a, a])


def test_defaults_match_owner_decisions() -> None:
    """Decyzje właściciela 03.12.2026 (P1, P4, P5): rozgrzewka 365 dni, co 91 dni, kalibracja
    na 20% dni, próg przewagi 0,001, minimum 30 wierszy, progi ryzyka = 90. percentyl."""
    d = FusionConfig()
    assert (d.warmup_days, d.refit_days, d.cal_share) == (365, 91, 0.2)
    assert (d.margin, d.min_rows, d.threshold_quantile) == (0.001, 30, 0.9)


def test_thresholds_are_90th_percentile_by_hand() -> None:
    """Próg = 90. percentyl z interpolacją liniową, liczony pętlą na posortowanych wartościach."""
    rs = [
        Row(
            "BTC",
            day(i),
            0.0,
            0,
            {"trend": 0.5 + i / 100, "historical": 0.5},
            {"risk": (-v, -v / 2, 0.0, v / 2, v)},
            None,
        )
        for i, v in enumerate([0.03, 0.01, 0.05, 0.02, 0.04, 0.10, 0.07, 0.06, 0.08, 0.09, 0.0])
    ]
    th = wf.risk_thresholds(rs, 0.9)

    def pct90(values: list[float]) -> float:
        xs = sorted(values)
        pos = 0.9 * (len(xs) - 1)
        lo = math.floor(pos)
        return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (pos - lo)

    assert abs(th["var_95"] - pct90([-r.q["risk"][0] for r in rs])) < 1e-15
    js: list[float] = []
    for r in rs:
        d = wf.row_disagreement(r)
        assert d is not None
        js.append(d.js)
    assert abs(th["disagreement_js"] - pct90(js)) < 1e-15


def test_split_known_is_disjoint_in_time(rows: list[Row]) -> None:
    seen = wf.known(rows, day(200))
    fit, cal, cal_start = split_known(seen, 0.2)
    assert fit
    assert cal
    assert max(r.day for r in fit) + DAY_MS <= cal_start <= min(r.day for r in cal)
    assert len(fit) + len(cal) == len(seen)


# ---------------------------------------------------------------- audyt E9 (04.12.2026): P1, D5
# Warstwy i reguły, których osłabienie przeżyło zestaw bramki (mutacje audytora M09, M17, M21,
# M22, M24, M64–M67). Wzorce liczone w teście, bez funkcji testowanego modułu.

TAUS = (0.05, 0.25, 0.50, 0.75, 0.95)  # poziomy kwantyli kontraktu, zapisane w teście


def _percentile(values: Sequence[float], p: float) -> float:
    """Percentyl z interpolacją liniową (definicja numpy „linear”), pętla na kartce."""
    xs = sorted(values)
    pos = p * (len(xs) - 1)
    lo = math.floor(pos)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (pos - lo)


def _pinball_by_hand(q: Sequence[float], r: float) -> float:
    losses = [max(t * (r - v), (t - 1.0) * (r - v)) for t, v in zip(TAUS, q, strict=True)]
    return sum(losses) / len(losses)


def _js_by_hand(ps: Sequence[float]) -> float:
    def h(p: float) -> float:
        return -sum(x * math.log2(x) for x in (p, 1.0 - p) if x > 0)

    return h(sum(ps) / len(ps)) - sum(h(p) for p in ps) / len(ps)


def test_production_params_fitted_at_data_cutoff(rows: list[Row], result: FusionResult) -> None:
    """P1 „na żywo ta sama reguła na całej historii”: parametry produkcyjne w chwili granicy
    danych, ze wszystkich wierszy znanych w niej (nie z początku ostatniego foldu)."""
    until = day(DAYS)
    prod = result.production
    assert prod.t_ms == until > result.folds[-1].t_ms
    assert same_fit(prod, fit_at(rows, until, **kw(rows)))
    seen = [r for r in rows if r.day + DAY_MS <= until]
    cal_days = sorted({r.day for r in seen})[
        -math.ceil(CFG.cal_share * len({r.day for r in seen})) :
    ]
    assert prod.n_fit == sum(1 for r in seen if r.day + DAY_MS <= cal_days[0])
    assert prod.n_fit + prod.n_cal == len(seen)


def test_best_p_is_forecast_of_fold_best_agent(result: FusionResult) -> None:
    """P3: `best_p` = prognoza agenta wybranego w foldzie (nie `baseline_freq`), a Brier
    decyzji o regule awaryjnej liczony w teście z `row.p[najlepszy agent foldu]`."""
    best = [f.best for f in result.folds]
    assert any(b != "baseline_freq" for b in best), best  # dane z agentem z przewagą
    pairs: list[tuple[float, float, int]] = []
    for s in result.scored:
        agent = best[s.fold]
        assert s.best == agent
        assert s.best_p == s.row.p.get(agent)
        if s.fused is not None and agent in s.row.p:
            pairs.append((s.fused, s.row.p[agent], s.row.y))
    b_b = sum((b - y) ** 2 for _, b, y in pairs) / len(pairs)
    assert result.decision_n == len(pairs)
    assert abs((result.decision_brier_best or 0.0) - b_b) < 1e-12


def _q_rows(n: int) -> list[Row]:
    rets = [(-1) ** i * 0.01 * (1 + i % 5) for i in range(n)]
    return [
        Row(
            "BTC",
            day(i),
            r,
            1 if r > 0 else 0,
            {},
            {
                # dobry: przedziały wokół zwrotu dnia; zły: klimatologia przesunięta o 5 pkt proc.
                "good": (r - 0.02, r - 0.005, r, r + 0.005, r + 0.02),
                "bad": (0.03, 0.04, 0.05, 0.06, 0.08),
            },
            None,
        )
        for i, r in enumerate(rets)
    ]


def test_quantile_weight_zero_when_not_better_than_climatology() -> None:
    """P6: waga kwantyli = 1/pinball tylko agenta lepszego od klimatologii, inaczej 0."""
    rs = _q_rows(40)
    clim = tuple(_percentile([r.ret for r in rs], t) for t in TAUS)
    w = wf.quantile_weights(rs, ["good", "bad"], clim, 30)  # type: ignore[arg-type]
    pin_good = sum(_pinball_by_hand(r.q["good"], r.ret) for r in rs) / len(rs)
    pin_bad = sum(_pinball_by_hand(r.q["bad"], r.ret) for r in rs) / len(rs)
    pin_clim = sum(_pinball_by_hand(clim, r.ret) for r in rs) / len(rs)
    assert pin_good < pin_clim < pin_bad  # kontrola danych testu
    assert w["good"] == pytest.approx(1.0 / pin_good, rel=1e-12)
    assert w["bad"] == 0.0
    assert wf.quantile_weights(rs[:29], ["good"], clim, 30) == {"good": 0.0}  # type: ignore[arg-type]


def test_climatology_levels_are_contract_quantiles() -> None:
    rs = _q_rows(21)
    expected = [_percentile([r.ret for r in rs], t) for t in TAUS]
    assert wf.climatology(rs) == pytest.approx(expected, abs=1e-15)


def test_conformal_offsets_by_hand_on_assessment_quantiles() -> None:
    """P6 „jak E8”: korekta CQR na kwantylach oceny (mediana ważona agentów, nie
    klimatologia), α = 0,5 dla q25–q75 i α = 0,1 dla q05–q95; k-ta najmniejsza wartość
    E_i = max(lo − r, r − hi), k = ⌈(1 − α)(n + 1)⌉."""
    rets = [0.031, -0.012, 0.004, -0.027, 0.018, 0.0, -0.006, 0.022, -0.04]
    rs = [
        Row(
            "BTC", day(i), r, 1 if r > 0 else 0, {}, {"risk": (-0.03, -0.01, 0.0, 0.01, 0.03)}, None
        )
        for i, r in enumerate(rets)
    ]
    clim = (-0.5, -0.2, 0.0, 0.2, 0.5)  # celowo inna niż kwantyle agenta
    off = wf.conformal_offsets(rs, {"risk": 1.0}, clim)  # type: ignore[arg-type]

    def kth(lo: float, hi: float, alpha: float) -> float:
        scores = sorted(max(lo - r, r - hi) for r in rets)
        k = math.ceil((1 - alpha) * (len(rets) + 1))
        return scores[k - 1]

    assert off["q25-q75"] == pytest.approx(kth(-0.01, 0.01, 0.5), abs=1e-15)
    assert off["q05-q95"] == pytest.approx(kth(-0.03, 0.03, 0.1), abs=1e-15)
    assert off["q25-q75"] != off["q05-q95"]


def test_split_known_calibration_days_round_up() -> None:
    """P2: fragment kalibracji = ⌈20% dni⌉ (251 dni → 51, nie 50)."""
    rs = [Row("BTC", day(i), 0.01, 1, {}, {}, None) for i in range(251)]
    fit, cal, cal_start = split_known(rs, 0.2)
    assert len({r.day for r in cal}) == 51
    assert cal_start == day(200)
    # wynik dnia 199 jest znany dokładnie w cal_start (purging 24 h), dni 200–250 to kalibracja
    assert len(fit) == 200
    assert len(fit) + len(cal) == 251


def test_rule_p1_advantage_exactly_at_margin_is_selected() -> None:
    """P1 „co najmniej 0,001”: przewaga równa progowi wchodzi (porównanie ≥, nie >)."""
    stats = {"a": wf.AgentStat("a", 30, 0.249, 0.25)}
    at = FusionConfig(margin=stats["a"].advantage)
    assert select_agents(stats, at) == ("a",)
    above = FusionConfig(margin=math.nextafter(stats["a"].advantage, 1.0))
    assert select_agents(stats, above) == ()


def test_row_disagreement_ignores_baselines_by_hand() -> None:
    """P6: niezgoda tylko agentów z `p_up` bez punktów odniesienia (także w progach z
    rozgrzewki); punkt odniesienia daleko od agentów nie zmienia wyniku."""
    row = Row(
        "BTC",
        day(0),
        0.0,
        0,
        {"trend": 0.6, "historical": 0.4, "baseline_50": 0.5, "baseline_freq": 0.99},
        {"risk": (-0.07, -0.02, 0.0, 0.02, 0.07)},
        None,
    )
    d = wf.row_disagreement(row)
    assert d is not None
    assert d.n == 2
    assert d.js == pytest.approx(_js_by_hand([0.6, 0.4]), abs=1e-15)
    assert d.spread == pytest.approx(0.1, abs=1e-15)
    assert wf.row_var(row) == 0.07  # VaR 95% = −q05 agenta Ryzyko


# ---------------------------------------------------------------- drugi audyt E9 (04.12.2026)
# Dane, na których mutacja zmienia wynik (lekcja E8: siatka 2 kombinacji).


def test_expanding_window_every_fold_learns_from_first_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P4 „okno rozszerzające” (drugi audyt E9, D1): na 600 dniach (dłużej niż rok) każdy fold
    dopasowuje się na wszystkich wierszach znanych w T, od pierwszego dnia danych; liczba
    wierszy rośnie z foldem. Okno przesuwne (np. 365 dni) odcięłoby początek historii."""
    long_rows = build_rows(synthetic_settlements(days=600, seed=7))
    seen: list[tuple[int, int, int]] = []
    real = wf.split_known

    def spy(rows: Sequence[Row], cal_share: float) -> Any:
        seen.append((min(r.day for r in rows), len(rows), max(r.day for r in rows)))
        return real(rows, cal_share)

    monkeypatch.setattr(wf, "split_known", spy)
    res = run_on_rows(long_rows, until_ms=day(600), rules=RULES, config=CFG)
    first = long_rows[0].day
    assert len(seen) == len(res.folds) + 1  # foldy + parametry produkcyjne
    assert all(lo == first for lo, _, _ in seen)
    sizes = [n for _, n, _ in seen]
    assert sizes == sorted(sizes)
    for (_, n, _), fold in zip(seen, [*res.folds, res.production], strict=True):
        assert n == sum(1 for r in long_rows if r.day + DAY_MS <= fold.t_ms)
    assert res.folds[-1].t_ms - first > 365 * DAY_MS  # kontrola danych: historia > rok


def test_rule_p1_brier_on_common_rows_only() -> None:
    """P1 „Brier na wspólnych (aktyw, dzień)” (drugi audyt E9, D2): wiersze, w których jest
    tylko `baseline_freq` (tu z bardzo złą prognozą), nie wchodzą do porównania. Wzorzec
    liczony w teście; na wszystkich wierszach `baseline_freq` agent dostałby fałszywą
    przewagę i zostałby wybrany."""
    rows: list[Row] = []
    for i in range(40):  # wspólne: baseline_freq 0,5, agent minimalnie lepszy (0,0005)
        y = i % 2
        d = 0.5 - math.sqrt(0.25 - 0.0005)
        p = {"baseline_freq": 0.5, "a": 0.5 + d if y else 0.5 - d}
        rows.append(Row("BTC", day(i), 0.01 if y else -0.01, y, p, {}, None))
    for i in range(40, 60):  # tylko baseline_freq, bardzo źle (0,9 przy spadku)
        rows.append(Row("BTC", day(i), -0.01, 0, {"baseline_freq": 0.9}, {}, None))
    common = [r for r in rows if "a" in r.p]
    ref = sum((r.p["baseline_freq"] - r.y) ** 2 for r in common) / len(common)
    own = sum((r.p["a"] - r.y) ** 2 for r in common) / len(common)
    stats = agent_stats(rows, ["a"])
    assert stats["a"].n == len(common) == 40
    assert stats["a"].brier_reference == pytest.approx(ref, abs=1e-15)
    assert stats["a"].brier == pytest.approx(own, abs=1e-15)
    assert select_agents(stats, CFG) == ()  # przewaga 0,0005 < 0,001


def test_walk_forward_direction_none_without_weighted_agent() -> None:
    """Drugi audyt E9 (D3): w walk-forward, gdy ważony agent nie ma prognozy w wierszu, fuzja
    nie daje kierunku (None) i wiersz nie wchodzi do decyzji o regule awaryjnej (jak na żywo)."""
    fitted = wf.Fitted(
        t_ms=day(0), stats={}, selected=("trend",), best="trend", weights={"trend": 1.0},
        iso_x=(0.0, 1.0), iso_y=(0.0, 1.0), quantile_weights={},
        climatology=(-0.05, -0.01, 0.0, 0.01, 0.05),
        offsets={"q25-q75": 0.0, "q05-q95": 0.0}, n_fit=0, n_cal=0, cal_start=day(0),
    )  # fmt: skip
    th = {"var_95": 0.1, "disagreement_js": 0.1}
    without = Row("BTC", day(1), 0.01, 1, {"regime": 0.6, "baseline_freq": 0.5}, {}, None)
    with_trend = replace(without, p={**without.p, "trend": 0.7})
    assert wf.score(without, 0, fitted, RULES, th).fused is None
    assert wf.score(with_trend, 0, fitted, RULES, th).fused == pytest.approx(0.7)
    scored = [wf.score(without, 0, fitted, RULES, th), wf.score(with_trend, 0, fitted, RULES, th)]
    assert wf.decide(scored)[1] == 1  # wiersz bez kierunku fuzji poza decyzją


# ---------------------------------------------------------------- trzeci audyt E9 (D6)


def test_row_label_is_ledger_outcome_also_for_zero_return() -> None:
    """Mutacja W17: etykieta wiersza = `outcome_up` z Ledgera (wzrost = zwrot > 0), także
    przy zwrocie dokładnie 0 (brak zmiany ceny to nie wzrost); jedna definicja z Ledgerem."""
    flat = settle(forecast("trend", "BTC", day(1), p=0.6), 0.0)
    tiny = settle(forecast("trend", "BTC", day(2), p=0.6), 1e-15)
    down = settle(forecast("trend", "BTC", day(3), p=0.6), -1e-15)
    rows = build_rows([flat, tiny, down])
    assert [r.y for r in rows] == [0, 1, 0]
    assert [r.y for r in rows] == [int(s.outcome_up) for s in (flat, tiny, down)]


def _fitted(best: str, weights: dict[str, float]) -> wf.Fitted:
    return wf.Fitted(
        t_ms=day(0), stats={}, selected=tuple(weights), best=best, weights=weights,
        iso_x=(0.0, 1.0), iso_y=(0.0, 1.0), quantile_weights={},
        climatology=(-0.05, -0.01, 0.0, 0.01, 0.05),
        offsets={"q25-q75": 0.0, "q05-q95": 0.0}, n_fit=0, n_cal=0, cal_start=day(0),
    )  # fmt: skip


def test_row_without_fold_best_agent_has_no_best_p() -> None:
    """Mutacja W18: wiersz bez prognozy najlepszego agenta foldu ma `best_p` None (nie
    podmianę na `baseline_freq`) i wypada z porównania fuzji z najlepszym agentem (decyzja
    o regule awaryjnej, rozliczenia `best_agent_wf`)."""
    fitted = _fitted("trend", {"historical": 1.0})
    th = {"var_95": 0.1, "disagreement_js": 0.1}
    without = Row("BTC", day(1), 0.01, 1, {"historical": 0.6, "baseline_freq": 0.2}, {}, None)
    with_best = replace(without, day=day(2), p={**without.p, "trend": 0.7})
    s_without = wf.score(without, 0, fitted, RULES, th)
    s_with = wf.score(with_best, 0, fitted, RULES, th)
    assert s_without.fused is not None
    assert s_without.best_p is None
    assert s_with.best_p == 0.7
    method, n, b_f, b_b = wf.decide([s_without, s_with])
    assert n == 1  # tylko wiersz z prognozą najlepszego agenta
    assert b_b == pytest.approx((0.7 - 1) ** 2)
    assert b_f == pytest.approx((0.6 - 1) ** 2)
    assert method == "best_agent"


def test_baselines_are_never_fusion_candidates() -> None:
    """Mutacja B05 (P1: punkty odniesienia nie są wejściem fuzji): `baseline_50` nie jest
    kandydatem, choć w tych danych bije `baseline_freq` o wiele więcej niż próg przewagi."""
    rows: list[Row] = []
    for i in range(80):
        y = i % 2
        p = {
            "baseline_50": 0.5,
            "baseline_freq": 0.1 if y else 0.9,
            # E7 pełne: kierunek jak ostatnio też jest punktem odniesienia, nie kandydatem
            "baseline_persistence": 0.95 if y else 0.05,
            "a": 0.6 if y else 0.4,
        }
        rows.append(Row("BTC", day(i), 0.01 if y else -0.01, y, p, {}, None))
    stats_50 = agent_stats(rows, ["baseline_50"])["baseline_50"]
    assert stats_50.advantage > 0.5  # kontrola danych
    assert stats_50.n >= CFG.min_rows
    assert wf.candidates_of(rows) == ("a",)
    selected = select_agents(agent_stats(rows, wf.candidates_of(rows)), CFG)
    assert selected == ("a",)
    assert best_agent(agent_stats(rows, wf.candidates_of(rows)), selected) == "a"
