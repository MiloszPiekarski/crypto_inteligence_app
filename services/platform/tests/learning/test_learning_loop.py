"""G11a: bandyta, strojenie, granice uczenia, automatyczny powrót, filtr decyzji (karta E11a,
tabela „Testy”; wymaganie F-24)."""

from __future__ import annotations

import ast
import math
import random
import tomllib
from collections.abc import Mapping
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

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
        arm = bandit.explore("wzrostowy")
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
    rnd = random.Random(3)
    b = ContextualBandit(["a", "b"], seed=1)
    assert b.choose("boczny", "live") is None  # bez danych: brak sygnału, nie eksploracja
    for _ in range(12):
        b.update("boczny", "a", 0.01 + rnd.gauss(0, 0.002))
        b.update("boczny", "b", rnd.gauss(0, 0.002))
    live = {b.choose("boczny", "live") for _ in range(200)}
    assert live == {"a"}  # na żywo bez losowania: najlepsza średnia z przewagą
    paper = {b.explore("boczny") for _ in range(400)}
    assert paper == {"a", "b"}  # paper: eksploracja
    assert b.choices_by_context() == {"boczny": "a"}
    assert b.state()["boczny"]["a"][0] == 12


def test_bandit_live_needs_positive_lower_bound_and_data() -> None:
    """Recenzja E11a, uwaga 1: ramię bez danych (prior 0) nie wygrywa z ramieniem ze stratą,
    a ramię ze stratą albo bez pewnej przewagi nie jest wybierane na żywo."""
    b = ContextualBandit(["a", "b"], seed=4)
    for _ in range(30):
        b.update("spadkowy", "a", -0.01)
    assert b.choose("spadkowy", "live") is None
    c = ContextualBandit(["a"], seed=5)
    for _ in range(5):  # przewaga, ale za mało wyników
        c.update("x", "a", 0.02)
    assert c.choose("x", "live") is None
    rnd = random.Random(6)
    for _ in range(20):  # dużo szumu: dolna granica ≤ 0
        c.update("y", "a", 0.001 + rnd.gauss(0, 0.05))
    assert c.choose("y", "live") is None


def test_bandit_contexts_are_separate_and_validated() -> None:
    b = ContextualBandit(["a", "b"], seed=2)
    rnd = random.Random(2)
    for _ in range(30):
        b.update("wzrostowy", "a", 0.01 + rnd.gauss(0, 0.002))
        b.update("spadkowy", "b", 0.01 + rnd.gauss(0, 0.002))
        b.update("wzrostowy", "b", -0.01 + rnd.gauss(0, 0.002))
        b.update("spadkowy", "a", -0.01 + rnd.gauss(0, 0.002))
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
    reg = PolicyRegistry(alerts.append, BoundaryGuard(lambda e: None))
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
    reg = PolicyRegistry(lambda a: None, BoundaryGuard(lambda e: None))
    t = 100 * DAY
    reg.register(PolicyVersion(1, {}, {}, 0), at_ms=0)
    assert reg.monitor(t) is False
    for i, r in enumerate(_returns(rnd, 0.005, 60)):
        reg.record(TradeResult(t - 20 * DAY + i * 3_600_000, r, 1))
    reg.register(PolicyVersion(2, {}, {}, 0), at_ms=t - 14 * DAY)
    for i, r in enumerate(_returns(rnd, -0.01, MIN_TRADES - 1)):  # za mało transakcji
        reg.record(TradeResult(t - 13 * DAY + i * 3_600_000, r, 2))
    assert reg.monitor(t) is False
    reg2 = PolicyRegistry(lambda a: None, BoundaryGuard(lambda e: None))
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


# --- poprawki recenzji E11a (docs/recenzje/produkt-06-learning-recenzja.md) -------------------


@pytest.mark.parametrize(
    "proposal",
    [
        {"Max_Leverage": 2},
        {"MAX_EXPOSURE": 1},
        {"max-leverage": 2},
        {"bot": {"max_leverage": 9}},
        {"max_leverage_x": 1},
        {"risk_per_trade": 0.5},
        {"strategy": {"Kill-Switch": 0}},
        {1: 2},
    ],
)
def test_guard_bypass_attempts_refused_and_audited(proposal: dict[object, object]) -> None:
    log: list[AuditEntry] = []
    with pytest.raises(BoundaryViolationError):
        BoundaryGuard(log.append).check(proposal, action="tuning")
    assert log[-1].allowed is False


def test_guard_allowlist() -> None:
    log: list[AuditEntry] = []
    guard = BoundaryGuard(log.append)
    guard.check({"fast": 12, "slow": 26}, action="x", allowed=frozenset({"fast", "slow"}))
    with pytest.raises(BoundaryViolationError, match="other"):
        guard.check({"fast": 12, "other": 1}, action="x", allowed=frozenset({"fast", "slow"}))
    assert [e.allowed for e in log] == [True, False]


def test_registry_refuses_risk_params() -> None:
    log: list[AuditEntry] = []
    reg = PolicyRegistry(lambda a: None, BoundaryGuard(log.append), allowed=frozenset({"fast"}))
    with pytest.raises(BoundaryViolationError):
        reg.register(PolicyVersion(1, {"max_leverage": 3.0}, {}, 0), at_ms=0)
    with pytest.raises(BoundaryViolationError):
        reg.register(PolicyVersion(1, {"slow": 3.0}, {}, 0), at_ms=0)
    assert reg.active is None
    assert [e.allowed for e in log] == [False, False]


def _fill(  # noqa: PLR0913, PLR0917
    reg: PolicyRegistry, version: int, start: int, mean: float, n: int, seed: int
) -> None:
    rnd = random.Random(seed)
    for i in range(n):
        reg.record(TradeResult(start + i * 3_600_000, rnd.gauss(mean, 0.01), version))


def test_rollback_never_returns_to_rejected_version() -> None:
    """Recenzja E11a, B2: v1, v2, powrót do v1, rejestracja v3; pogorszenie v3 wraca do v1,
    nie do odrzuconej v2."""
    alerts: list[Alert] = []
    reg = PolicyRegistry(alerts.append, BoundaryGuard(lambda e: None))
    t = 100 * DAY
    reg.register(PolicyVersion(1, {}, {}, 0), at_ms=0)
    _fill(reg, 1, t - 20 * DAY, 0.006, 60, 1)
    reg.register(PolicyVersion(2, {}, {}, 0), at_ms=t - 14 * DAY)
    _fill(reg, 2, t - 13 * DAY, -0.004, 40, 2)
    assert reg.monitor(t)
    assert reg.active == 1
    reg.register(PolicyVersion(3, {}, {}, 0), at_ms=t)
    assert reg.previous() == 1
    _fill(reg, 3, t + DAY, -0.004, 40, 3)
    assert reg.monitor(t + 13 * DAY)
    assert reg.active == 1
    assert [(a.from_version, a.to_version) for a in alerts] == [(2, 1), (3, 1)]
    assert reg.rejected == {2, 3}


def test_rollback_on_constant_loss_and_nonpositive_previous() -> None:
    t = 100 * DAY
    reg = PolicyRegistry(lambda a: None, BoundaryGuard(lambda e: None))
    reg.register(PolicyVersion(1, {}, {}, 0), at_ms=0)
    _fill(reg, 1, t - 20 * DAY, 0.006, 60, 4)
    reg.register(PolicyVersion(2, {}, {}, 0), at_ms=t - 14 * DAY)
    for i in range(40):  # stała strata: odchylenie 0, Sharpe −∞
        reg.record(TradeResult(t - 13 * DAY + i * 3_600_000, -0.02, 2))
    assert reg.monitor(t)
    reg2 = PolicyRegistry(lambda a: None, BoundaryGuard(lambda e: None))
    reg2.register(PolicyVersion(1, {}, {}, 0), at_ms=0)
    _fill(reg2, 1, t - 20 * DAY, -0.001, 60, 5)  # poprzednia też na minusie
    reg2.register(PolicyVersion(2, {}, {}, 0), at_ms=t - 14 * DAY)
    _fill(reg2, 2, t - 13 * DAY, -0.01, 40, 6)  # dużo gorzej
    assert reg2.monitor(t)


def test_degraded_rule() -> None:
    from goatcash.learning._impl.policies import degraded, monitor_sharpe  # noqa: PLC0415

    assert degraded(0.69, 1.0)
    assert not degraded(0.71, 1.0)
    assert degraded(-1.3, -1.0)
    assert not degraded(-1.2, -1.0)
    assert degraded(-0.1, 0.0)
    assert not degraded(0.0, 0.0)
    assert degraded(5.0, math.inf)
    assert not degraded(0.0, -math.inf)
    assert monitor_sharpe([-0.02, -0.02]) == -math.inf
    assert monitor_sharpe([0.0, 0.0]) == 0.0


def test_tuning_rejects_current_outside_spec_and_noninteger() -> None:
    guard = BoundaryGuard(lambda e: None)
    for cur, spec, msg in (
        ({"a": 10.0}, {"a": ParamSpec(0, 5)}, "poza granicami"),
        ({"a": 0.0}, {"a": ParamSpec(0, 5)}, "poza granicami"),
        ({"a": 2.5}, {"a": ParamSpec(1, 5, integer=True)}, "całkowita"),
        ({"a": math.nan}, {"a": ParamSpec(1, 5)}, "poza granicami"),
    ):
        with pytest.raises(ValueError, match=msg):
            tune(cur, spec, lambda p: 0.0, guard=guard)


@settings(max_examples=200, deadline=None)
@given(
    cur=st.floats(0.01, 1000),
    lo_f=st.floats(0.0, 1.0),
    hi_f=st.floats(1.0, 3.0),
    integer=st.booleans(),
    seed=st.integers(0, 1000),
)
def test_tuning_step_property(
    cur: float, lo_f: float, hi_f: float, integer: bool, seed: int
) -> None:
    if integer:
        cur = float(max(1, round(cur)))
    spec = ParamSpec(cur * lo_f, cur * hi_f, integer=integer)
    r = tune({"a": cur}, {"a": spec}, lambda p: -abs(p["a"] - 3 * cur), seed=seed, trials=20,
             guard=BoundaryGuard(lambda e: None))  # fmt: skip
    new = r.params["a"]
    assert abs(new / cur - 1) <= MAX_STEP + 1e-12
    assert spec.low <= new <= spec.high
    assert type(new) is float
    if integer:
        assert new.is_integer()


def test_filter_rejects_non_finite_returns() -> None:
    with pytest.raises(ValueError, match="skończone"):
        evaluate_filter([0.01] * 47 + [math.nan], [0.0] * 48)
    with pytest.raises(ValueError, match="skończone"):
        evaluate_filter([0.01] * 47 + [-1.0], [0.0] * 48)


def test_learning_has_no_dynamic_imports() -> None:
    """Kontrakt import-linter nie widzi importów dynamicznych: zakaz w module learning."""
    src = ROOT / "services/platform/src/goatcash/learning"
    for path in src.rglob("*.py"):
        tree = ast.parse(path.read_text("utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(a.name.split(".")[0] != "importlib" for a in node.names), path
            if isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] != "importlib", path
            if isinstance(node, ast.Name):
                assert node.id not in {"__import__", "exec", "eval"}, path


ALLOWED_FOR_LEARNING = {"backtest", "features", "marketdata", "common", "learning"}


def test_learning_contract_covers_every_package() -> None:
    """Lista dozwolonych w kontrakcie import-linter: każdy inny pakiet platformy jest zakazany
    (nowy pakiet bez wpisu = błąd tego testu, nie cicha luka w granicy uczenia)."""
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    (c,) = [
        c
        for c in cfg["tool"]["importlinter"]["contracts"]
        if c["name"] == "learning: bez zapisu ryzyka i zleceń"
    ]
    src = ROOT / "services/platform/src/goatcash"
    packages = {p.name for p in src.iterdir() if (p / "__init__.py").exists()}
    expected = {f"goatcash.{p}" for p in packages - ALLOWED_FOR_LEARNING} | {"goatcash_executor"}
    assert set(c["forbidden_modules"]) == expected
    # Recenzja U2: każdy nowy wyjątek w grafie to świadoma zmiana tego testu.
    assert set(c.get("ignore_imports", [])) == {
        "goatcash.backtest._impl.baselines -> goatcash.bot_core.api",
        "goatcash.backtest._impl.lab -> goatcash.bot_core.api",
        "goatcash.backtest._impl.minute_engine -> goatcash.bot_core.api",
        "goatcash.backtest._impl.sources -> goatcash.bot_core.api",
        "goatcash.backtest._impl.sources -> goatcash.stream.api",
    }
    # Recenzja U1: zaplecze za wyjątkami (stream, bot_core) ma te same zakazy zapisu.
    (back,) = [
        c
        for c in cfg["tool"]["importlinter"]["contracts"]
        if c["name"] == "zaplecze learning (stream, bot_core) bez zapisu"
    ]
    assert back["allow_indirect_imports"] is False
    assert set(back["source_modules"]) == {"goatcash.stream", "goatcash.bot_core"}
    assert set(back["forbidden_modules"]) == (
        expected - {"goatcash.stream", "goatcash.bot_core"}
    ) | {"goatcash.learning"}
