# Wzorce niezależne z bibliotek bez plików typów (arch, statsmodels, scikit-learn): ich API
# jest dla pyright nieznane, więc w tym pliku wyłączamy reguły o nieznanych typach.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
"""Forecast Ledger zgodny z ręcznym przeliczeniem 200 prognoz do 1e-12 (bramka G7p, F-13).

Arkusz referencyjny: `ledger_reference_200.json` (JSON, bo `*.csv` jest w `.gitignore`)
(200 prognoz: 120 tylko z `p_up`, 40 tylko
z kwantylami, 40 z obiema; wartości brzegowe p = 0, 1, 1e−16, progi koszyków ECE 0,1…0,9;
zwrot dokładnie 0 i dokładnie na granicy przedziału kwantyli). Przeliczenie niezależne od kodu
Ledgera: arytmetyka dokładna (`fractions.Fraction`) dla Briera, pinball, pokrycia i ECE,
logarytm w `decimal` z 50 cyframi dla log-loss; drugi wzorzec: `sklearn.metrics`.
Tolerancja dokładnie jak w kryterium: |różnica| ≤ 1e-12 dla każdej prognozy i każdej metryki
zbiorczej (per agent × reżim × horyzont i łącznie). Do tego zasady Ledgera: zapis przed faktem,
idempotencja, zmieniona treść, brak ceny.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import brier_score_loss, log_loss, mean_pinball_loss

from goatcash.ledger.api import (
    ECE_EDGES,
    LOG_LOSS_EPS,
    Forecast,
    ForecastKey,
    Ledger,
    LedgerError,
    Settlement,
    by_agent_regime_horizon,
    compute_metrics,
    ece,
    ece_bin,
    group_metrics,
    non_overlapping,
)

SHEET = Path(__file__).with_name("ledger_reference_200.json")
TOL = 1e-12
DAY = 86_400_000
LEVELS = (
    Fraction(5, 100),
    Fraction(25, 100),
    Fraction(50, 100),
    Fraction(75, 100),
    Fraction(95, 100),
)
# Precyzja logarytmu wzorca: lokalny kontekst Decimal (globalna zmiana precyzji psuła testy
# DQ z E4, które liczą na domyślnych 28 cyfrach).
PREC = 50


def _rows() -> list[dict[str, str]]:
    doc = json.loads(SHEET.read_text("utf-8"))
    columns: list[str] = doc["kolumny"]
    return [dict(zip(columns, row, strict=True)) for row in doc["wiersze"]]


def _forecast(row: dict[str, str]) -> Forecast:
    q = tuple(float(row[k]) for k in ("q05", "q25", "q50", "q75", "q95")) if row["q05"] else None
    return Forecast(
        key=ForecastKey(row["agent"], "1.0.0", row["asset"], "1d", int(row["as_of_ms"])),
        content_hash=f"hash-{row['id']}",
        recorded_at_ms=int(row["as_of_ms"]),
        p_up=float(row["p_up"]) if row["p_up"] else None,
        quantiles=q,  # type: ignore[arg-type]
        regime=row["regime"],
        source="walk_forward",
    )


def _settled() -> tuple[list[dict[str, str]], list[Settlement]]:
    rows = _rows()
    ledger = Ledger()
    for row in rows:
        ledger.record(_forecast(row))
    realized = {
        (r["asset"], int(r["as_of_ms"]), int(r["as_of_ms"]) + DAY): float(r["realized_return"])
        for r in rows
    }
    now = max(int(r["as_of_ms"]) for r in rows) + DAY
    done = ledger.settle_due(now, realized)
    assert len(done) == 200
    by_id = {f"hash-{r['id']}": r for r in rows}
    ordered = sorted(done, key=lambda s: int(by_id[s.forecast.content_hash]["id"]))
    return rows, ordered


# ---------------------------------------------------------------- wzorce dokładne


def _y(row: dict[str, str]) -> int:
    return 1 if Fraction(float(row["realized_return"])) > 0 else 0


def ref_brier(row: dict[str, str]) -> Fraction:
    return (Fraction(float(row["p_up"])) - _y(row)) ** 2


def ref_log_loss(row: dict[str, str]) -> Decimal:
    # Obcięcie p do [ε, 1 − ε] w arytmetyce dokładnej (ε = float 1e-15 zamieniony dokładnie).
    with localcontext() as ctx:
        ctx.prec = PREC
        p = Decimal(float(row["p_up"]))
        eps = Decimal(LOG_LOSS_EPS)
        p = min(max(p, eps), Decimal(1) - eps)
        return -(p.ln() if _y(row) == 1 else (Decimal(1) - p).ln())


def _qs(row: dict[str, str]) -> list[Fraction]:
    return [Fraction(float(row[k])) for k in ("q05", "q25", "q50", "q75", "q95")]


def ref_pinball(row: dict[str, str]) -> Fraction:
    r = Fraction(float(row["realized_return"]))
    losses = [
        max(tau * (r - q), (tau - 1) * (r - q)) for tau, q in zip(LEVELS, _qs(row), strict=True)
    ]
    return sum(losses, Fraction(0)) / len(losses)


def ref_covered(row: dict[str, str], lo: int, hi: int) -> bool:
    r = Fraction(float(row["realized_return"]))
    q = _qs(row)
    return q[lo] <= r <= q[hi]


def ref_bin(p: Fraction) -> int:
    return sum(1 for e in ECE_EDGES if p >= Fraction(e))


def ref_ece(rows: Sequence[dict[str, str]]) -> Fraction:
    groups: dict[int, list[dict[str, str]]] = {}
    for row in rows:
        groups.setdefault(ref_bin(Fraction(float(row["p_up"]))), []).append(row)
    total = Fraction(0)
    for items in groups.values():
        mean_p = sum((Fraction(float(r["p_up"])) for r in items), Fraction(0)) / len(items)
        freq = Fraction(sum(_y(r) for r in items), len(items))
        total += Fraction(len(items), len(rows)) * abs(freq - mean_p)
    return total


def _mean(values: Sequence[Fraction]) -> Fraction:
    return sum(values, Fraction(0)) / len(values)


# ---------------------------------------------------------------- testy


def test_sheet_has_200_forecasts_with_edge_cases() -> None:
    rows = _rows()
    assert len(rows) == 200
    with_p = [r for r in rows if r["p_up"]]
    with_q = [r for r in rows if r["q05"]]
    assert len(with_p) == 160
    assert len(with_q) == 80
    ps = {float(r["p_up"]) for r in with_p}
    assert {0.0, 1.0, 1e-16, 0.1, 0.5, 0.9} <= ps
    assert any(float(r["realized_return"]) == 0.0 for r in rows)
    assert any(r["q05"] and float(r["realized_return"]) == float(r["q95"]) for r in rows)
    assert len({(r["agent"], r["asset"], r["as_of_ms"]) for r in rows}) == 200


def test_each_forecast_equals_hand_computation() -> None:
    rows, settled = _settled()
    for row, s in zip(rows, settled, strict=True):
        assert s.outcome_up == bool(_y(row))
        assert s.realized_return == float(row["realized_return"])
        if row["p_up"]:
            assert s.brier is not None
            assert s.log_loss is not None
            assert abs(Fraction(s.brier) - ref_brier(row)) <= TOL
            assert abs(Decimal(s.log_loss) - ref_log_loss(row)) <= Decimal(TOL)
        else:
            assert s.brier is None
            assert s.log_loss is None
        if row["q05"]:
            assert s.pinball is not None
            assert abs(Fraction(s.pinball) - ref_pinball(row)) <= TOL
            assert s.covered_90 == ref_covered(row, 0, 4)
            assert s.covered_50 == ref_covered(row, 1, 3)
        else:
            assert s.pinball is None
            assert s.covered_90 is None


def _check_group(rows: Sequence[dict[str, str]], settled: Sequence[Settlement]) -> None:
    m = compute_metrics(settled)
    with_p = [r for r in rows if r["p_up"]]
    with_q = [r for r in rows if r["q05"]]
    assert m.n == len(rows)
    assert m.n_p == len(with_p)
    assert m.n_q == len(with_q)
    if with_p:
        assert m.brier is not None
        assert m.log_loss is not None
        assert m.ece is not None
        assert abs(Fraction(m.brier) - _mean([ref_brier(r) for r in with_p])) <= TOL
        with localcontext() as ctx:
            ctx.prec = PREC
            ll = sum((ref_log_loss(r) for r in with_p), Decimal(0)) / len(with_p)
        assert abs(Decimal(m.log_loss) - ll) <= Decimal(TOL)
        assert abs(Fraction(m.ece) - ref_ece(with_p)) <= TOL
    if with_q:
        assert m.pinball is not None
        assert m.coverage_90 is not None
        assert m.coverage_50 is not None
        assert abs(Fraction(m.pinball) - _mean([ref_pinball(r) for r in with_q])) <= TOL
        assert (
            abs(
                Fraction(m.coverage_90)
                - Fraction(sum(ref_covered(r, 0, 4) for r in with_q), len(with_q))
            )
            <= TOL
        )
        assert (
            abs(
                Fraction(m.coverage_50)
                - Fraction(sum(ref_covered(r, 1, 3) for r in with_q), len(with_q))
            )
            <= TOL
        )


def test_aggregates_equal_hand_computation_overall_and_per_group() -> None:
    rows, settled = _settled()
    _check_group(rows, settled)
    groups = group_metrics(settled, by_agent_regime_horizon)
    assert len(groups) > 10
    for key in groups:
        idx = [i for i, s in enumerate(settled) if by_agent_regime_horizon(s) == key]
        _check_group([rows[i] for i in idx], [settled[i] for i in idx])


def test_aggregates_equal_sklearn() -> None:
    rows, settled = _settled()
    with_p = [(r, s) for r, s in zip(rows, settled, strict=True) if r["p_up"]]
    y = np.asarray([_y(r) for r, _ in with_p])
    p = np.asarray([float(r["p_up"]) for r, _ in with_p])
    m = compute_metrics([s for _, s in with_p])
    assert m.brier == pytest.approx(float(brier_score_loss(y, p)), abs=TOL)
    # sklearn obcina p do [eps maszynowe, 1 − eps]; porównanie na p bez obcięcia (0 < p < 1).
    inner = (p > LOG_LOSS_EPS) & (p < 1 - LOG_LOSS_EPS)
    m_inner = compute_metrics([s for (_, s), keep in zip(with_p, inner, strict=True) if keep])
    assert m_inner.log_loss == pytest.approx(
        float(log_loss(y[inner], p[inner], labels=[0, 1])), abs=TOL
    )
    with_q = [(r, s) for r, s in zip(rows, settled, strict=True) if r["q05"]]
    r_arr = np.asarray([float(r["realized_return"]) for r, _ in with_q])
    per_level = [
        mean_pinball_loss(r_arr, np.asarray([float(r[k]) for r, _ in with_q]), alpha=a)
        for k, a in (("q05", 0.05), ("q25", 0.25), ("q50", 0.5), ("q75", 0.75), ("q95", 0.95))
    ]
    mq = compute_metrics([s for _, s in with_q])
    assert mq.pinball == pytest.approx(math.fsum(per_level) / 5, abs=TOL)


def test_hand_examples() -> None:
    # Ręcznie: p = 0,7, wzrost → Brier 0,09, log-loss −ln 0,7; spadek → 0,49, −ln 0,3.
    s = compute_metrics(_settle_one(0.7, 0.01))
    assert s.brier == pytest.approx(0.09, abs=1e-15)
    assert s.log_loss == pytest.approx(-math.log(0.7), abs=1e-15)
    s = compute_metrics(_settle_one(0.7, -0.01))
    assert s.brier == pytest.approx(0.49, abs=1e-15)
    # Zwrot dokładnie 0 to „nie wzrost” (y = 0).
    assert compute_metrics(_settle_one(0.5, 0.0)).up_rate == 0.0
    # ECE: dwie prognozy 0,25 (koszyk 2) i 0,95 (koszyk 9), wyniki 1 i 1:
    # (1/2)|1 − 0,25| + (1/2)|1 − 0,95| = 0,4.
    e, bins = ece([0.25, 0.95], [1, 1])
    assert e == pytest.approx(0.4, abs=1e-15)
    assert [b.index for b in bins] == [2, 9]
    assert [ece_bin(v) for v in (0.0, 0.0999, 0.1, 0.6, 0.95, 1.0)] == [0, 0, 1, 6, 9, 9]
    # Pinball dla kwantyli (−2, −1, 0, 1, 2) i r = 1,5: straty τ(r − q) albo (τ − 1)(r − q).
    q = (-2.0, -1.0, 0.0, 1.0, 2.0)
    expected = (0.05 * 3.5 + 0.25 * 2.5 + 0.5 * 1.5 + 0.75 * 0.5 + 0.05 * 0.5) / 5
    assert compute_metrics(_settle_one(None, 1.5, q)).pinball == pytest.approx(expected, abs=1e-15)


def _settle_one(
    p: float | None, r: float, q: tuple[float, float, float, float, float] | None = None
) -> list[Settlement]:
    ledger = Ledger()
    ledger.record(
        Forecast(ForecastKey("a", "1.0.0", "BTC", "1d", 0), "h", 0, p, q, "range", "live")
    )
    return ledger.settle_due(DAY, {("BTC", 0, DAY): r})


# ---------------------------------------------------------------- zasady Ledgera


def _f(as_of: int = 0, recorded: int = 0, h: str = "h", p: float | None = 0.6) -> Forecast:
    return Forecast(
        ForecastKey("trend", "1.0.0", "BTC", "1d", as_of), h, recorded, p, None, "range", "live"
    )


def test_record_after_horizon_rejected() -> None:
    ledger = Ledger()
    with pytest.raises(LedgerError, match="po fakcie"):
        ledger.record(_f(recorded=DAY))
    ledger.record(_f(recorded=DAY - 1))  # przed końcem horyzontu: przyjęte


def test_record_is_idempotent_and_rejects_changed_content() -> None:
    ledger = Ledger()
    first = ledger.record(_f())
    assert ledger.record(_f(recorded=5)) is first
    with pytest.raises(LedgerError, match="inna treść"):
        ledger.record(_f(h="other"))
    with pytest.raises(LedgerError, match="bez p_up"):
        ledger.record(_f(as_of=DAY, p=None))


def test_settlement_waits_for_horizon_and_checks_hash() -> None:
    ledger = Ledger()
    ledger.record(_f())
    assert ledger.settle_due(DAY - 1, {("BTC", 0, DAY): 0.01}) == []
    with pytest.raises(LedgerError, match="zmieniona"):
        ledger.settle_due(DAY, {("BTC", 0, DAY): 0.01}, {_f().key: "inny"})
    done = ledger.settle_due(DAY, {("BTC", 0, DAY): 0.01}, {_f().key: "h"})
    assert len(done) == 1
    assert ledger.settle_due(2 * DAY, {("BTC", 0, DAY): 0.01}) == []  # bez podwójnego rozliczenia


def test_missing_price_is_unsettleable_not_dropped() -> None:
    ledger = Ledger()
    ledger.record(_f())
    assert ledger.settle_due(DAY, {}) == []
    assert list(ledger.unsettleable) == [_f().key]


def test_non_overlapping_subset_is_midnight_utc() -> None:
    _, settled = _settled()
    subset = non_overlapping(settled)
    assert subset
    assert all(s.forecast.key.as_of_ms % DAY == 0 for s in subset)
    assert len(subset) < len(settled)
