"""Które fakty agentów trafiają do modelu językowego (lista dozwolonych).

Zgłoszenie W1 z 02.01.2027 (niezależna recenzja E12-2, PR #621; ADR-0011 pkt 2: żadnej
liczby szansy w okolicy 50%). Wcześniej narrator miał listę zakazanych (`shap_*`, `probe*`,
`n_up` bez przewagi, `prob_*`, `p_up_state_*`), więc do modelu trafiały fakty, które same są
szansą (`logit` Trend, `p_same_direction`) albo licznikiem i próbą częstości, z których szansa
agenta wynika wprost (`bucket_up`/`bucket_n`, dotknięcia i odbicia poziomów,
`n_same_direction`/`n_windows`). Teraz jest odwrotnie, tak jak w panelu
(`apps/web/lib/quant.ts`: `FAKTY_DOZWOLONE`, `PARY_CZESTOSCI`, `SZANSE_W_FAKTACH`):

1. para częstości agenta (licznik, próba): obie liczby tylko u agenta z potwierdzoną przewagą
   (`fusion.api.DIRECTION_PROVEN`) i przy udziale (licznik + 1) / (próba + 2) ≥ 60% w którąś
   stronę; próba też, bo razem z nią ukrycie licznika nic nie daje;
2. fakt, który sam jest szansą (wartość albo logit): na tych samych warunkach;
3. szanse stanu rynku (`prob_*`, `p_up_state_*`) i każdy klucz z `p_up`: nigdy;
4. liczba z listy dozwolonych: tak;
5. każda inna liczba: nie (nowy klucz agenta wymaga decyzji tutaj i w panelu; zgodność obu
   list pilnuje `tests/llm/test_llm_facts_policy.py`).

Teksty trafiają tylko jako identyfikatory bez liczby dziesiętnej i procentu (liczba zapisana
tekstem mogłaby nieść szansę, a dowolny tekst polecenie dla modelu).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Literal

from goatcash.fusion.api import DIRECTION_PROVEN, edge_shown

# Pary (licznik, próba) według agenta z rejestru (`agents/config/agents.yaml`), źródło wzorów:
# `agents/_impl/agents.py`. Kolejność i zawartość jak `PARY_CZESTOSCI` w `apps/web/lib/quant.ts`.
FREQ_PAIRS: Mapping[str, tuple[tuple[str, str], ...]] = {
    # p_up = (n_up + 1) / (k + 2)
    "historical": (("n_up", "k"),),
    # p_up = (n_up + 1) / (n_windows + 2)
    "baseline_freq": (("n_up", "n_windows"),),
    # p_same_direction = (n_same_direction + 1) / (n_windows + 2)
    "baseline_persistence": (("n_same_direction", "n_windows"),),
    # p_up = (bucket_up + 1) / (bucket_n + 2)
    "derivatives": (("bucket_up", "bucket_n"),),
    # support: p_up = (bounces + 1) / (touches + 2);
    # resistance: p_up = 1 − (rejections + 1) / (touches + 2)
    "levels": (
        ("support_bounces", "support_touches"),
        ("resistance_rejections", "resistance_touches"),
    ),
}

# Fakty, które same są szansą: wartość w [0, 1] albo logit (jak `SZANSE_W_FAKTACH`).
CHANCE_FACTS: Mapping[str, Literal["chance", "logit"]] = {
    "p_same_direction": "chance",  # baseline_persistence
    "logit": "logit",  # Trend: p_up = 1 / (1 + e^−logit)
    "shap_dir_base": "logit",  # ML: wartość bazowa SHAP kierunku
}

# Jedyne liczby faktów bez warunku; klucze i uzasadnienia jak `FAKTY_DOZWOLONE` w panelu.
FACTS_ALLOWED: frozenset[str] = frozenset(
    {
        # Trend: cechy wejściowe i parametry modelu
        "ema_20_dist",
        "ema_50_slope_24h",
        "adx_14",
        "vol_realized_24h",
        "donchian_pos_168h",
        "ret_log_168h",
        "kalman_fair_value",
        "kalman_gain",
        "kalman_deviation_sigma",
        "fit_samples",
        "coef_ema_20_dist",
        "coef_ema_50_slope",
        "coef_adx_directional",
        "coef_kalman_dev",
        "coef_donchian",
        "coef_momentum_168h",
        # Ryzyko: zmienność i straty w ogonie
        "sigma_24h",
        "sigma_24h_ewma",
        "sigma_24h_garch",
        "var_95",
        "cvar_95",
        "var_95_simple",
        "n_returns",
        "multipliers_samples",
        "garch_alpha",
        "garch_beta",
        "garch_persistence",
        # Stan rynku: tylko liczba obserwacji
        "steps_observed",
        # Historyczny: biblioteka i odległość analogii (bez ich wyników)
        "library_size",
        "mean_distance",
        # baseline_vol (w baseline_freq i baseline_persistence para ma pierwszeństwo)
        "n_windows",
        "sigma_24h_historical",
        # baseline_persistence: zwrot z przeszłości
        "last_24h_log_return",
        # Mean Reversion
        "ar1_b",
        "t_stat",
        "n_pairs",
        "zscore_close_168h",
        "rsi_14",
        "bb_pctb_20",
        "kappa_per_hour",
        "half_life_hours",
        "fair_value",
        "expected_log_return_24h",
        "sd_log_24h",
        # Levels: ceny, odległości i liczba pivotów (dotknięcia i odbicia są w parach)
        "n_levels",
        "poc",
        "support",
        "support_strength",
        "support_distance_sigma",
        "resistance",
        "resistance_strength",
        "resistance_distance_sigma",
        # Derivatives: dane rynku (bez wyników koszyka)
        "funding_rate",
        "funding_z",
        "open_interest",
        "oi_change_24h",
        "price_change_24h",
        # ML: kwantyle zwrotu, pochodzenie modelu, SHAP mediany i reszta SHAP kierunku
        "q10_ret_24h",
        "q90_ret_24h",
        "features_with_value",
        "features_total",
        "train_until_ms",
        "seed",
        "shap_q50_base",
        "shap_q50_rest",
        "shap_dir_rest",
    }
)
FACTS_ALLOWED_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^shap_(dir|q50)_[1-5]_contrib$"),
    re.compile(r"^shap_(dir|q50)_[1-5]_value$"),
)

CHANCE_FACT_PREFIXES = ("p_up_state_", "prob_")
_IDENT = re.compile(r"^[a-z][a-z0-9_.-]{0,39}$")
_NUMBER_IN_TEXT = re.compile(r"\d[.,]\d|\d\s*%")


def fact_allowed(key: str) -> bool:
    return key in FACTS_ALLOWED or any(p.match(key) for p in FACTS_ALLOWED_PATTERNS)


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def pair_share(facts: Mapping[str, object], pair: tuple[str, str]) -> float | None:
    """Udział (licznik + 1) / (próba + 2) jak szansa agenta; None bez obu liczb całkowitych."""
    num, den = _count(facts.get(pair[0])), _count(facts.get(pair[1]))
    if num is None or den is None or den <= 0 or not 0 <= num <= den:
        return None
    return (num + 1) / (den + 2)


def _chance(value: object, kind: Literal["chance", "logit"]) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    x = float(value)
    if not math.isfinite(x):
        return None
    if kind == "logit":
        return 1.0 / (1.0 + math.exp(-x)) if x >= 0 else math.exp(x) / (1.0 + math.exp(x))
    return x if 0.0 <= x <= 1.0 else None


def _shown(
    key: str,
    value: object,
    facts: Mapping[str, object],
    pairs: tuple[tuple[str, str], ...],
    proven: bool,
) -> bool:
    # SHAP ma osobną sekcję (`narrator._shap`), próbki kontrolne nie są faktami; szanse stanu
    # rynku i każdy klucz z `p_up` nigdy (audyt 19.12.2026, C2, C3)
    if key.startswith(("shap_", "probe", *CHANCE_FACT_PREFIXES)) or "p_up" in key:
        return False
    pair = next((p for p in pairs if key in p), None)
    if pair is not None:
        share = pair_share(facts, pair)
        return proven and share is not None and edge_shown(share)
    if key in CHANCE_FACTS:
        p = _chance(value, CHANCE_FACTS[key])
        return proven and p is not None and edge_shown(p)
    return _plain_value_ok(key, value)


def _plain_value_ok(key: str, value: object) -> bool:
    """Liczba tylko z listy dozwolonych; tekst tylko jako identyfikator bez liczby."""
    if isinstance(value, str):
        return bool(_IDENT.fullmatch(value)) and not _NUMBER_IN_TEXT.search(value)
    number = isinstance(value, int | float) and not isinstance(value, bool)
    return number and fact_allowed(key)


def shown_facts(
    facts: Mapping[str, object], agent: str, *, proven: bool | None = None
) -> dict[str, object]:
    """Fakty dowodu, które wolno dać modelowi (bez sekcji SHAP, liczby zaokrąglone do 4 miejsc).
    `proven`: agent z potwierdzoną przewagą kierunku (domyślnie `DIRECTION_PROVEN`)."""
    if proven is None:
        proven = agent in DIRECTION_PROVEN
    pairs = FREQ_PAIRS.get(agent, ())
    out: dict[str, object] = {}
    for key, value in facts.items():
        if not _shown(key, value, facts, pairs, proven):
            continue
        if isinstance(value, float):
            if math.isfinite(value):
                out[key] = round(value, 4)
        elif isinstance(value, int | str) and not isinstance(value, bool):
            out[key] = value
    return out
