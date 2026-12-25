"""Raport ciągłości dowodów (bramka G7, E7-9): luki liczone wprost, wyjątki jawne."""

from __future__ import annotations

import pytest
from ag_helpers import T0, H

from goatcash.agents._impl.continuity import continuity, markdown

DAY = 24 * H


def test_full_coverage_passes_and_gap_fails() -> None:
    start, end = T0, T0 + 2 * DAY
    hours = range(start, end, H)
    rows = [(a, b, t + 1234) for a in ("trend", "levels") for b in ("BTC", "ETH") for t in hours]
    ok = continuity(rows, ["trend", "levels"], ["BTC", "ETH"], start_ms=start, end_ms=end)
    assert ok.passed
    assert ok.agents["trend"].expected == 96
    assert ok.agents["trend"].present == 96
    gap = [
        r for r in rows if not (r[0] == "levels" and r[1] == "ETH" and r[2] - 1234 == T0 + 5 * H)
    ]
    bad = continuity(gap, ["trend", "levels"], ["BTC", "ETH"], start_ms=start, end_ms=end)
    assert not bad.passed
    assert bad.agents["levels"].gaps == [("ETH", T0 + 5 * H)]
    assert "luki" in markdown(bad)


def test_excluded_pairs_and_rows_outside_window() -> None:
    start, end = T0, T0 + DAY
    rows = [("derivatives", "BTC", t) for t in range(start, end, H)]
    rows += [("derivatives", "BTC", end), ("derivatives", "BTC", start - H)]
    res = continuity(
        rows,
        ["derivatives"],
        ["BTC", "USDC"],
        start_ms=start,
        end_ms=end,
        excluded={"derivatives": {"USDC"}},
    )
    assert res.passed
    assert res.agents["derivatives"].excluded_pairs == ["USDC"]
    assert res.agents["derivatives"].expected == 24


def test_agent_without_any_evidence_fails() -> None:
    res = continuity([], ["trend"], ["BTC"], start_ms=T0, end_ms=T0 + H)
    assert not res.passed
    with pytest.raises(ValueError, match="pełnych godzinach"):
        continuity([], ["trend"], ["BTC"], start_ms=T0 + 1, end_ms=T0 + H)
