"""Publiczny interfejs modułu brain (Mózg AI, krok M3, etap E20c; ADR-0012)."""

from goatcash.brain._impl.calibration import Isotonic, VennAbersCalibrator
from goatcash.brain._impl.classes import (
    Assessment,
    ClassThresholds,
    MetaLabeler,
    Verdict,
    auc,
    classify,
)
from goatcash.brain._impl.cli import FROZEN_DAYS, study_from_args
from goatcash.brain._impl.ensemble import (
    LEVELS,
    EnsembleConfig,
    EnsemblePrediction,
    QuantileEnsemble,
)
from goatcash.brain._impl.evidence import (
    FAMILY_ALPHA,
    AdaptiveConformal,
    FamilyEvidence,
    bootstrap_p_value,
    difference_lower_bound,
    families_evidence,
    holm_levels,
    holm_reject,
    lower_bound,
    shrunk_mean,
    stationary_bootstrap_means,
)
from goatcash.brain._impl.labels import (
    KNOWN_AFTER_MS,
    Candidate,
    Costs,
    MinuteBars,
    RLabel,
    label_episodes,
    label_r,
)
from goatcash.brain._impl.novelty import NoveltyDetector
from goatcash.brain._impl.scanners import FAMILIES, ScanParams, episodes, scan
from goatcash.brain._impl.study import StudyConfig, study_family
from goatcash.brain._impl.windows import Windows, three_windows

__all__ = [
    "FAMILIES",
    "FAMILY_ALPHA",
    "FROZEN_DAYS",
    "KNOWN_AFTER_MS",
    "LEVELS",
    "AdaptiveConformal",
    "Assessment",
    "Candidate",
    "ClassThresholds",
    "Costs",
    "EnsembleConfig",
    "EnsemblePrediction",
    "FamilyEvidence",
    "Isotonic",
    "MetaLabeler",
    "MinuteBars",
    "NoveltyDetector",
    "QuantileEnsemble",
    "RLabel",
    "ScanParams",
    "StudyConfig",
    "VennAbersCalibrator",
    "Verdict",
    "Windows",
    "auc",
    "bootstrap_p_value",
    "classify",
    "difference_lower_bound",
    "episodes",
    "families_evidence",
    "holm_levels",
    "holm_reject",
    "label_episodes",
    "label_r",
    "lower_bound",
    "scan",
    "shrunk_mean",
    "stationary_bootstrap_means",
    "study_family",
    "study_from_args",
    "three_windows",
]
