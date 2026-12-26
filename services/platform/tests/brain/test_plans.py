"""Jeden cel czy raty (BA-18): te same transakcje w obu planach, bez okna dowodu, jedno porównanie
na giełdę, a przypadkowa różnica nie wygrywa."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import numpy.typing as npt
import pytest
from test_cli import T0, write_history

from goatcash.backtest.api import TrialRegistry
from goatcash.brain import __main__ as command
from goatcash.brain._impl import plans
from goatcash.brain._impl.cli import FROZEN_FROM_MS, load_candles, setup
from goatcash.brain._impl.plans import LEVEL, Pairs, compare, mean_p_value, pairs_of, pool, review
from goatcash.brain._impl.scanners import scan_all
from goatcash.brain._impl.study import DAY_MS

HOUR = 3_600_000


def pairs(
    gain: float, seed: int = 1, n: int = 1200, days: int = 1500, regime: float = 0.2
) -> Pairs:
    """Różnice planów ze wspólnym rynkiem w kawałkach po 30 dni."""
    rng = np.random.default_rng(seed)
    decided = np.sort(rng.integers(0, days * 24, n)) * HOUR + T0
    common = rng.normal(0, regime, days // 30 + 1)[(decided - T0) // (30 * DAY_MS)]
    single = rng.normal(0, 1, n)
    return Pairs(decided, decided + HOUR, single, single + gain + common + rng.normal(0, 0.3, n))


def test_the_mean_gain_and_its_p_value_by_hand() -> None:
    """Osiem okresów po 63 dni, w każdym jedna transakcja: zwykły test t na 8 liczbach."""
    decided = np.arange(8, dtype=np.int64) * 63 * DAY_MS
    gain = np.array([1.0, 2.0, 3.0, 1.0, 2.0, 3.0, 1.0, 3.0])
    # średnia 2, odchylenie z próby 0,9258, t = 2 / (0,9258 / √8) = 6,110; P(T₇ > 6,110) = 0,000243
    assert mean_p_value(decided, gain) == pytest.approx(0.000243, rel=0.01)
    assert mean_p_value(decided, -gain) == pytest.approx(1 - 0.000243, rel=0.001)


def test_the_longest_shared_market_counts() -> None:
    """Te same 8 wyników, każdy powtórzony przez trzy okresy po 21 dni: to nadal 8 obserwacji."""
    decided = np.arange(24, dtype=np.int64) * 21 * DAY_MS
    gain = np.repeat([1.0, 2.0, 3.0, 1.0, 2.0, 3.0, 1.0, 3.0], 3)
    assert mean_p_value(decided, gain) == pytest.approx(0.000243, rel=0.01)


def test_one_lucky_period_is_not_enough() -> None:
    p = pairs(0.0, regime=0.0)
    lucky = np.where(p.decided < T0 + 60 * DAY_MS, 3.0, 0.0)
    got = compare(Pairs(p.decided, p.known, p.single, p.single + lucky))
    assert got.gain_r > 0.05
    assert not got.better


def test_chance_does_not_win_and_a_real_gain_does() -> None:
    assert sum(compare(pairs(0.0, seed)).better for seed in range(400)) <= 8  # 0,6% z 400 = 2,5
    assert all(compare(pairs(0.3, seed)).better for seed in range(20))
    assert not any(compare(pairs(-0.3, seed)).better for seed in range(20))


def test_both_exchanges_must_agree_and_each_has_one_comparison(tmp_path: Path) -> None:
    reg = TrialRegistry(tmp_path / "r.jsonl")

    def go(exchange: str, p: Pairs) -> str:
        return "\n".join(review(reg, "m3-carry-1h-limit", exchange, p, code="c", data="d"))

    assert "raty nie są lepsze" in go("bybit", pairs(0.0))
    assert "na obu" not in go("okx", pairs(0.3))
    assert not plans.scaled_wins(reg, "m3-carry-1h-limit")
    # drugie podejście na bybit, tym razem z „lepszymi” danymi: wynik zostaje pierwszy
    again = go("bybit", pairs(0.3))
    assert "było już zrobione" in again
    assert "raty nie są lepsze" in again
    assert len(reg.entries()) == 2
    assert not plans.scaled_wins(reg, "m3-carry-1h-limit")


def test_winning_on_both_exchanges_allows_the_plan(tmp_path: Path) -> None:
    reg = TrialRegistry(tmp_path / "r.jsonl")
    review(reg, "s", "okx", pairs(0.3), code="c", data="d")
    assert not plans.scaled_wins(reg, "s")
    lines = review(reg, "s", "bybit", pairs(0.3, 2), code="c", data="d")
    assert "obu giełdach" in lines[-1]
    assert plans.scaled_wins(reg, "s")
    assert not plans.scaled_wins(reg, "inna")


@pytest.mark.parametrize("few", [pairs(0.3, n=299), pairs(0.3, days=7 * 63)])
def test_too_little_data_keeps_one_target_and_is_not_a_trial(tmp_path: Path, few: Pairs) -> None:
    reg = TrialRegistry(tmp_path / "r.jsonl")
    assert "zostaje jeden cel" in review(reg, "s", "okx", few, code="c", data="d")[-1]
    empty = few.before(0)
    assert "zostaje jeden cel" in review(reg, "s", "okx", empty, code="c", data="d")[-1]
    assert reg.entries() == []


def test_a_crashed_comparison_shows_nothing_and_may_run_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg = TrialRegistry(tmp_path / "r.jsonl")
    with monkeypatch.context() as m:

        def boom(_: Pairs) -> plans.Compared:
            raise RuntimeError("brak pamięci")

        m.setattr(plans, "compare", boom)
        with pytest.raises(RuntimeError):
            review(reg, "s", "okx", pairs(0.3), code="c", data="d")
    assert plans.result(reg, "s", "okx") is None
    assert "raty lepsze" in review(reg, "s", "okx", pairs(0.3), code="c", data="d")[1]


def test_both_plans_get_the_same_trades(tmp_path: Path) -> None:
    write_history(tmp_path, "AAA-USDT", 60, 5)
    frame = load_candles(tmp_path, "okx", "perp", "AAA-USDT", until_ms=FROZEN_FROM_MS)
    params, _ = setup(1, "limit")
    cands = [c for c in scan_all(frame, perp=True, params=params) if c.family == "breakout"]
    got = pairs_of(frame, None, cands, params)
    assert got.single.size == got.scaled.size > 20
    assert np.all(got.known[:-1] <= got.decided[1:])
    assert not np.array_equal(got.single, got.scaled)
    # bez dojścia do pierwszego celu (1 R z 2 R) oba plany dają to samo
    same: npt.NDArray[np.bool_] = got.single == got.scaled
    assert same.any()
    assert np.all(got.single[same] < 1)
    assert np.all(got.single[got.single > 1.5] > got.scaled[got.single > 1.5])
    two = pool([got, got])
    assert np.all(np.diff(two.decided) >= 0)
    assert two.scaled.sum() == pytest.approx(2 * got.scaled.sum())


def test_the_command_stops_before_the_proof_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_history(tmp_path, "AAA-USDT", 120, 5)
    write_history(tmp_path, "BBB-USDT", 120, 6)
    monkeypatch.setattr(plans, "FROZEN_FROM_MS", T0 + 100 * DAY_MS)
    monkeypatch.setattr(plans, "MIN_TRADES", 30)
    monkeypatch.setattr(plans, "MIN_PERIODS", 1)
    seen: list[Pairs] = []

    def spy(p: Pairs) -> plans.Compared:
        seen.append(p)
        return compare(p)

    monkeypatch.setattr(plans, "compare", spy)
    args = ["plans", "--history-root", str(tmp_path), "--registry", str(tmp_path / "r.jsonl")]
    assert command.main([*args, "--bar-minutes", "1"]) == 0
    assert "## m3-breakout-limit, okx" in capsys.readouterr().out
    assert seen
    last = max(int(p.known.max()) for p in seen)
    assert T0 + 70 * DAY_MS < last <= T0 + 80 * DAY_MS  # 80% ze 100 dni
    entries = TrialRegistry(tmp_path / "r.jsonl").entries()
    assert {e["family"] for e in entries} >= {"plan-m3-breakout-limit"}
    assert all(e["metrics"]["level"] == LEVEL == 0.05 / 8 for e in entries)


def test_no_history_is_an_error(tmp_path: Path) -> None:
    write_history(tmp_path, "AAA-USDT", 5, 5)
    args = ["plans", "--history-root", str(tmp_path), "--registry", str(tmp_path / "r.jsonl")]
    assert command.main(args) == 1
