"""G11a: bandyta, strojenie, granice uczenia, automatyczny powrót, filtr decyzji (karta E11a,
tabela „Testy”; wymaganie F-24)."""

from __future__ import annotations

import math
import random
import tomllib
from collections.abc import Mapping
from pathlib import Path

import pytest

from goatcash.learning.api import (
    DEGRADATION,
    MAX_STEP,
    MIN_TRADES,
    WINDOW_MS,
    Alert,
    AuditEntry,
    BoundaryGuard,
    BoundaryViolationError,
    ContextualBandit,
    ParamSpec,
    PolicyRegistry,
    PolicyVersion,
    RiskLimits,
    TradeResult,
    evaluate_filter,
    trade_sharpe,
    tune,
)

ROOT = Path(__file__).resolve().parents[4]
DAY = 24 * 3_600_000


# --- bandyta ---------------------------------------------------------------------------------


# Scenariusz bramki (decyzja w docs/produkt/stan/06.md): trzy strategie o znanej skuteczności,
# średni zwrot transakcji po kosztach +0,5% / 0 / −0,5%, odchylenie 1% (przewaga najlepszej nad
# drugą: 0,5 odchylenia na transakcję). Trudniejsze scenariusze są w raporcie, nie w bramce.
MEANS = {"trend": 0.005, "powrot": 0.0, "wybicie": -0.005}


def _simulate(
    seed: int, rounds: int = 500, means: dict[str, float] | None = None
) -> tuple[list[str], list[float]]:
    means = means or MEANS
    rnd = random.Random(seed + 1000)
    bandit = ContextualBandit(["trend", "powrot", "wybicie"], seed=seed)
    chosen: list[str] = []
    regret: list[float] = []
    total = 0.0
    for _ in range(rounds):
        arm = bandit.choose("wzrostowy", "paper")
        bandit.update("wzrostowy", arm, rnd.gauss(means[arm], 0.01))
        chosen.append(arm)
        total += max(means.values()) - means[arm]
        regret.append(total)
    return chosen, regret


def test_bandit_finds_best_strategy_and_sublinear_regret() -> None:
    """Kryterium karty E11a: po 500 rundach ≥ 80% wyborów najlepszej strategii (średnio
    z 200 symulacji; pojedynczy przebieg ≥ 70%), skumulowana strata względem optimum rośnie
    wolniej niż liniowo (strata w drugiej połowie < w pierwszej, średnio i w ≥ 90% przebiegów)."""
    shares: list[float] = []
    sublinear, first, second = 0, 0.0, 0.0
    for seed in range(200):
        chosen, regret = _simulate(seed)
        shares.append(chosen.count("trend") / len(chosen))
        sublinear += regret[-1] - regret[249] < regret[249]
        first += regret[249]
        second += regret[-1] - regret[249]
    assert sum(shares) / len(shares) >= 0.8
    assert min(shares) >= 0.7
    assert second < first
    assert sublinear >= 180


def test_bandit_explores_only_in_paper() -> None:
    b = ContextualBandit(["a", "b"], seed=1)
    for _ in range(5):
        b.update("boczny", "a", 0.01)
        b.update("boczny", "b", 0.0)
    live = {b.choose("boczny", "live") for _ in range(200)}
    assert live == {"a"}  # na żywo bez losowania: zawsze najlepsza średnia a posteriori
    paper = {b.choose("boczny", "paper") for _ in range(400)}
    assert paper == {"a", "b"}  # paper: eksploracja
    assert b.choices_by_context() == {"boczny": "a"}
    assert b.state()["boczny"]["a"][0] == 5


def test_bandit_contexts_are_separate_and_validated() -> None:
    b = ContextualBandit(["a", "b"], seed=2)
    for _ in range(30):
        b.update("wzrostowy", "a", 0.01)
        b.update("spadkowy", "b", 0.01)
        b.update("wzrostowy", "b", -0.01)
        b.update("spadkowy", "a", -0.01)
    assert b.choices_by_context() == {"spadkowy": "b", "wzrostowy": "a"}
    with pytest.raises(ValueError, match="nieznane"):
        b.update("x", "c", 0.0)
    with pytest.raises(ValueError, match="skończona"):
        b.update("x", "a", math.nan)
    with pytest.raises(ValueError, match="unikalne"):
        ContextualBandit(["a", "a"])


# --- granice uczenia ---------------------------------------------------------------------------


def test_risk_limit_change_refused_and_audited() -> None:
    log: list[AuditEntry] = []
    guard = BoundaryGuard(log.append)
    guard.check({"strategy.fast": 12}, action="tuning")
    with pytest.raises(BoundaryViolationError, match="max_exposure"):
        guard.check({"fast": 12, "limits.max_exposure": 1.0}, action="tuning")
    assert [(e.allowed, e.keys) for e in log] == [
        (True, ("strategy.fast",)),
        (False, ("limits.max_exposure",)),
    ]
    limits = RiskLimits({"max_exposure": 0.5})
    assert limits.get("max_exposure") == 0.5
    with pytest.raises(TypeError):
        limits.values["max_exposure"] = 1.0  # type: ignore[index]
    with pytest.raises(AttributeError):
        limits.values = {}  # type: ignore[misc]


def test_tuning_cannot_touch_risk_keys() -> None:
    log: list[AuditEntry] = []
    with pytest.raises(BoundaryViolationError):
        tune({"max_drawdown_stop": 0.2}, {"max_drawdown_stop": ParamSpec(0.01, 0.9)},
             lambda p: 0.0, guard=BoundaryGuard(log.append))  # fmt: skip
    assert log[-1].allowed is False


def test_import_contract_forbids_risk_and_order_modules() -> None:
    """Kontrakt import-linter (CI: `make imports`): learning bez bot_core, wykonawcy, kont, API,
    alertów i sygnałów, także pośrednio."""
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    contracts = cfg["tool"]["importlinter"]["contracts"]
    (c,) = [c for c in contracts if c["name"] == "learning: bez zapisu ryzyka i zleceń"]
    assert c["source_modules"] == ["goatcash.learning"]
    assert c["allow_indirect_imports"] is False
    assert {"goatcash.bot_core", "goatcash_executor", "goatcash.users"} <= set(
        c["forbidden_modules"]
    )


# --- strojenie ---------------------------------------------------------------------------------


SPECS = {"fast": ParamSpec(2, 500, integer=True), "slow": ParamSpec(3, 1000, integer=True),
         "stop": ParamSpec(0.001, 0.5)}  # fmt: skip


def _objective(q: Mapping[str, float]) -> float:
    return -((q["fast"] - 30) ** 2) / 100 - ((q["slow"] - 90) ** 2) / 1000 - (q["stop"] - 0.04) ** 2


def test_tuning_within_20_percent_and_reproducible() -> None:
    cur = {"fast": 12.0, "slow": 26.0, "stop": 0.02}
    log: list[AuditEntry] = []
    a = tune(cur, SPECS, _objective, guard=BoundaryGuard(log.append), seed=7)
    b = tune(cur, SPECS, _objective, guard=BoundaryGuard(log.append), seed=7)
    assert a == b  # dwa cykle na tych samych danych: ten sam wynik
    assert a.changed
    assert a.score > a.baseline_score
    for k, v in a.params.items():
        assert abs(v / cur[k] - 1) <= MAX_STEP + 1e-12, k
        assert SPECS[k].low <= v <= SPECS[k].high
    assert float(a.params["fast"]).is_integer()
    assert a.trials > 10
    # kolejny cykl od nowego punktu: znowu ≤ ±20% (wiele cykli = stopniowe zmiany)
    c = tune(a.params, SPECS, _objective, guard=BoundaryGuard(log.append), seed=8)
    for k, v in c.params.items():
        assert abs(v / a.params[k] - 1) <= MAX_STEP + 1e-12


def test_tuning_keeps_params_without_improvement() -> None:
    cur = {"fast": 30.0, "slow": 90.0, "stop": 0.04}  # optimum
    r = tune(cur, SPECS, _objective, guard=BoundaryGuard(lambda e: None), min_improvement=0.0)
    assert not r.changed
    assert r.params == cur
    with pytest.raises(ValueError, match="te same klucze"):
        tune({"fast": 1.0}, SPECS, _objective, guard=BoundaryGuard(lambda e: None))


# --- automatyczny powrót -----------------------------------------------------------------------


def _returns(rnd: random.Random, mean: float, n: int) -> list[float]:
    return [rnd.gauss(mean, 0.01) for _ in range(n)]


@pytest.mark.parametrize("seed", range(20))
def test_forced_degradation_rolls_back_within_one_cycle_with_alert(seed: int) -> None:
    rnd = random.Random(seed)
    alerts: list[Alert] = []
    reg = PolicyRegistry(alerts.append)
    t = 100 * DAY
    reg.register(PolicyVersion(1, {"fast": 12}, {}, t - 30 * DAY), at_ms=t - 30 * DAY)
    for i, r in enumerate(_returns(rnd, 0.006, 60)):
        reg.record(TradeResult(t - 20 * DAY + i * 3_600_000, r, 1))
    reg.register(PolicyVersion(2, {"fast": 14}, {}, t - 14 * DAY), at_ms=t - 14 * DAY)
    for i, r in enumerate(_returns(rnd, -0.004, 40)):  # wymuszony spadek wyniku
        reg.record(TradeResult(t - 13 * DAY + i * 3_600_000, r, 2))
    assert reg.monitor(t) is True  # w pierwszym cyklu
    assert reg.active == 1
    (a,) = alerts
    assert (a.from_version, a.to_version) == (2, 1)
    assert a.active_sharpe <= a.previous_sharpe * (1 - DEGRADATION)
    assert reg.history[-1][2] == "automatyczny powrót z wersji 2"
    assert reg.monitor(t + DAY) is False  # wersja 1 nie ma poprzedniej


def test_no_rollback_without_enough_trades_or_degradation() -> None:
    rnd = random.Random(1)
    reg = PolicyRegistry(lambda a: None)
    t = 100 * DAY
    reg.register(PolicyVersion(1, {}, {}, 0), at_ms=0)
    assert reg.monitor(t) is False
    for i, r in enumerate(_returns(rnd, 0.005, 60)):
        reg.record(TradeResult(t - 20 * DAY + i * 3_600_000, r, 1))
    reg.register(PolicyVersion(2, {}, {}, 0), at_ms=t - 14 * DAY)
    for i, r in enumerate(_returns(rnd, -0.01, MIN_TRADES - 1)):  # za mało transakcji
        reg.record(TradeResult(t - 13 * DAY + i * 3_600_000, r, 2))
    assert reg.monitor(t) is False
    reg2 = PolicyRegistry(lambda a: None)
    reg2.register(PolicyVersion(1, {}, {}, 0), at_ms=0)
    for i, r in enumerate(_returns(rnd, 0.005, 60)):
        reg2.record(TradeResult(t - 20 * DAY + i * 3_600_000, r, 1))
    reg2.register(PolicyVersion(2, {}, {}, 0), at_ms=t - 14 * DAY)
    for i, r in enumerate(_returns(random.Random(1), 0.005, 60)):  # bez pogorszenia
        reg2.record(TradeResult(t - 13 * DAY + i * 3_600_000, r, 2))
    assert reg2.monitor(t) is False
    assert WINDOW_MS == 14 * DAY
    with pytest.raises(ValueError, match="już istnieje"):
        reg2.register(PolicyVersion(1, {}, {}, 0), at_ms=0)


# --- filtr decyzji -----------------------------------------------------------------------------


def test_filter_enabled_only_with_significant_edge() -> None:
    rnd = random.Random(5)
    base = [rnd.gauss(0.0002, 0.01) for _ in range(400)]
    # filtr usuwa część złych dni: przewaga wyraźna
    good = [r if r > -0.012 else 0.0 for r in base]
    d = evaluate_filter(good, base)
    assert d.enabled, d
    assert d.p_value < 0.05
    # filtr bez wpływu: wyłączony z raportem
    noise = [r + rnd.gauss(0, 1e-5) for r in base]
    d = evaluate_filter(noise, base)
    assert not d.enabled
    assert "wyłączony" in d.reason
    # filtr pogarsza: wyłączony
    bad = [r if r < 0.012 else 0.0 for r in base]
    assert not evaluate_filter(bad, base).enabled
    with pytest.raises(ValueError, match="2 bloki"):
        evaluate_filter(base[:10], base[:10])


def test_trade_sharpe_edge_cases() -> None:
    assert trade_sharpe([0.01]) is None
    assert trade_sharpe([0.01, 0.01]) is None
    assert trade_sharpe([0.01, 0.03]) == pytest.approx(0.02 / math.sqrt(0.0002))
