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
