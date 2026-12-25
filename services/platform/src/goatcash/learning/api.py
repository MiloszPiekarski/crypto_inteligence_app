"""Publiczny interfejs modułu learning (roadmapa E11a: pętla samouczenia; rozmowa 06)."""

from goatcash.learning._impl.bandit import ContextualBandit, Mode
from goatcash.learning._impl.collector import (
    SettledSignal,
    collect_once,
    outcome_from_signal,
    regime_at,
    signal_features,
)
from goatcash.learning._impl.guard import (
    RISK_KEYS,
    AuditEntry,
    BoundaryGuard,
    BoundaryViolationError,
    RiskLimits,
)
from goatcash.learning._impl.outcomes import (
    Barrier,
    FeatureValue,
    Label,
    Source,
    TradeOutcome,
    check_features,
    outcomes_from_backtest,
    triple_barrier,
)
from goatcash.learning._impl.policies import (
    DEGRADATION,
    MIN_TRADES,
    WINDOW_MS,
    Alert,
    FilterDecision,
    PolicyRegistry,
    PolicyVersion,
    TradeResult,
    evaluate_filter,
    trade_sharpe,
)
from goatcash.learning._impl.tuning import MAX_STEP, ParamSpec, TuningResult, tune

__all__ = [
    "DEGRADATION",
    "MAX_STEP",
    "MIN_TRADES",
    "RISK_KEYS",
    "WINDOW_MS",
    "Alert",
    "AuditEntry",
    "Barrier",
    "BoundaryGuard",
    "BoundaryViolationError",
    "ContextualBandit",
    "FeatureValue",
    "FilterDecision",
    "Label",
    "Mode",
    "ParamSpec",
    "PolicyRegistry",
    "PolicyVersion",
    "RiskLimits",
    "SettledSignal",
    "Source",
    "TradeOutcome",
    "TradeResult",
    "TuningResult",
    "check_features",
    "collect_once",
    "evaluate_filter",
    "outcome_from_signal",
    "outcomes_from_backtest",
    "regime_at",
    "signal_features",
    "trade_sharpe",
    "triple_barrier",
    "tune",
]
