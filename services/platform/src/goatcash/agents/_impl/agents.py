"""Klasa bazowa `Agent` i agenci ścieżki pracy (roadmapa E7, zakres w ścieżce pracy 1–3).

Agent wydaje dowód dla pary w chwili `as_of` widoku, horyzont 24 h (`"1d"` w kontrakcie).
Dane: wyłącznie `MarketView` (`run`) albo panel z niego zbudowany i obcięty do `as_of`
(`evaluate`, ta sama funkcja w kalibracji walk-forward); żadnego dostępu do bazy. Brak danych
= `InsufficientDataError` (brak dowodu), nigdy dowód ze starych danych.

Agenci: Trend, Ryzyko i zmienność, Reżim, Historyczny; punkty odniesienia `baseline_50`
i `baseline_freq`; od E8 `ml_forecaster` (model ML z artefaktu, `goatcash.ml`). Wzory:
docstringi funkcji niżej i `docs/praca/metody.md` (sekcje 3 i 5).
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import ClassVar

import numpy as np

from goatcash.agents._impl.evidence import (
    QUANTILE_LEVELS,
    REGIMES,
    AgentRef,
    Evidence,
    FactValue,
    Quantiles,
    Regime,
    iso,
    ms_to_dt,
)
from goatcash.agents._impl.garch import ewma_next_variance, fit_garch
from goatcash.agents._impl.hmm import BoolArray
from goatcash.agents._impl.knn import nearest, standardize
from goatcash.agents._impl.logistic import sigmoid
from goatcash.agents._impl.panel import (
    FEATURE_INDEX,
    HORIZON_HOURS,
    HORIZON_MS,
    FloatArray,
    InsufficientDataError,
    PairHistory,
    Panel,
)
from goatcash.agents._impl.params import AgentParams, RegimeParams, RiskParams, TrendParams
from goatcash.features.api import MarketView, Pair
from goatcash.marketdata.api import HOUR_MS, uuid7
from goatcash.ml import api as ml

HORIZON = "1d"
_STD_NORMAL = NormalDist()
NORMAL_MULTIPLIERS: tuple[float, float, float, float, float] = (
    _STD_NORMAL.inv_cdf(0.05),
    _STD_NORMAL.inv_cdf(0.25),
    0.0,
    _STD_NORMAL.inv_cdf(0.75),
    _STD_NORMAL.inv_cdf(0.95),
)
# E[z | z ≤ Φ⁻¹(0,05)] dla z ~ N(0, 1) = −φ(Φ⁻¹(0,05)) / 0,05.
NORMAL_ES = -_STD_NORMAL.pdf(_STD_NORMAL.inv_cdf(0.05)) / 0.05
NORMAL_RISK = RiskParams(NORMAL_MULTIPLIERS, NORMAL_ES, 0)
Number = int | float


@dataclass(frozen=True, slots=True)
class AgentSpec:
    """Wpis rejestru agentów (`goatcash/agents/config/agents.yaml`)."""

    name: str
    version: str
    kind: str
    calibrated: bool
    description: str
    horizons: tuple[str, ...]
    required_features: tuple[str, ...]
    hyperparameters: Mapping[str, Number]
    hyperparameters_hash: str

    def hp(self, key: str) -> Number:
        return self.hyperparameters[key]


class Agent(ABC):
    """Agent analityczny: `run(view, pair) -> Evidence` (roadmapa E7, zakres 1)."""

    kind: ClassVar[str]
    invalidation: ClassVar[str]

    def __init__(self, spec: AgentSpec, params: AgentParams | None = None) -> None:
        if spec.kind != self.kind:
            raise ValueError(f"{spec.name}: rodzaj {spec.kind} ≠ {self.kind}")
        if HORIZON not in spec.horizons:
            raise ValueError(f"{spec.name}: ścieżka pracy ma tylko horyzont 24 h ({HORIZON})")
        self.spec = spec
        self.params = params

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def model_version(self) -> str | None:
        if not self.spec.calibrated or self.params is None:
            return None
        return self.params.section_version(self.spec.kind)

    def pairs_needed(self, pair: Pair) -> Sequence[Pair]:
        return (pair,)

    def run(self, view: MarketView, pair: Pair) -> Evidence:
        """Dowód z danych widoku (jedyny dostęp agenta do danych rynkowych)."""
        return self.evaluate(Panel.from_view(view, self.pairs_needed(pair)), pair)

    @abstractmethod
    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        """Dowód w chwili `panel.as_of_ms` z danych panelu (obciętego do tej chwili)."""

    def _evidence(  # noqa: PLR0913 (pola kontraktu)
        self,
        panel: Panel,
        hist: PairHistory,
        i: int,
        *,
        p_up: float | None,
        quantiles: Quantiles | None = None,
        regime_view: Regime | None = None,
        facts: Mapping[str, FactValue],
    ) -> Evidence:
        cutoff = int(hist.data_cutoff_ms[i])
        if cutoff < 0:
            raise InsufficientDataError(f"{hist.pair}: brak danych")
        return Evidence(
            evidence_id=uuid7(panel.as_of_ms),
            agent=AgentRef(name=self.spec.name, version=self.spec.version),
            model_version=self.model_version,
            asset=hist.pair.base,
            horizon=HORIZON,
            as_of=ms_to_dt(panel.as_of_ms),
            data_cutoff=ms_to_dt(cutoff),
            p_up=p_up,
            quantiles=quantiles,
            regime_view=regime_view,
            facts=dict(facts),
            invalidation=self.invalidation,
            status="active",
        )


# ---------------------------------------------------------------- Trend


def trend_design(features: FloatArray) -> FloatArray:
    """Zmienne regresji Trendu z cech fs-1p (wiersze (n, 19) → (n, 3), NaN przy braku).

    x1 = ema_20_dist / σ24, x2 = ema_50_slope_24h / σ24, x3 = (ADX14 / 100) · znak(x2),
    σ24 = vol_realized_24h. Normalizacja zmiennością porównuje pary o różnej zmienności;
    x3 to siła trendu z kierunkiem nachylenia (ADX sam nie ma kierunku).
    """
    f = np.atleast_2d(features)
    vol = f[:, FEATURE_INDEX["vol_realized_24h"]]
    dist = f[:, FEATURE_INDEX["ema_20_dist"]]
    slope = f[:, FEATURE_INDEX["ema_50_slope_24h"]]
    adx = f[:, FEATURE_INDEX["adx_14"]]
    with np.errstate(divide="ignore", invalid="ignore"):
        x = np.column_stack([dist / vol, slope / vol, adx / 100.0 * np.sign(slope)])
    x[~(vol > 0)] = math.nan
    return x


class TrendAgent(Agent):
    kind = "trend"
    invalidation = "Dowód traci ważność po 24 h albo wcześniej, gdy nachylenie EMA 50 zmieni znak."

    def _params(self) -> TrendParams:
        if self.params is None or self.params.trend is None:
            raise InsufficientDataError("trend: brak parametrów kalibracji")
        return self.params.trend

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        model = self._params().model
        hist, i = panel.current(pair)
        x = trend_design(hist.features[i])[0]
        if not np.all(np.isfinite(x)):
            raise InsufficientDataError(f"{pair}: cechy trendu niedostępne")
        logit = model.logit(x)
        p_up = sigmoid(logit)
        row = hist.features[i]
        facts: dict[str, FactValue] = {
            "ema_20_dist": float(row[FEATURE_INDEX["ema_20_dist"]]),
            "ema_50_slope_24h": float(row[FEATURE_INDEX["ema_50_slope_24h"]]),
            "adx_14": float(row[FEATURE_INDEX["adx_14"]]),
            "vol_realized_24h": float(row[FEATURE_INDEX["vol_realized_24h"]]),
            "logit": logit,
            "coef_ema_20_dist": model.coef[0],
            "coef_ema_50_slope": model.coef[1],
            "coef_adx_directional": model.coef[2],
            "fit_samples": model.n,
        }
        return self._evidence(panel, hist, i, p_up=p_up, facts=facts)


# ---------------------------------------------------------------- Ryzyko i zmienność


@dataclass(frozen=True, slots=True)
class RiskForecast:
    sigma_24h: float
    sigma_garch: float | None
    sigma_ewma: float
    model: str
    alpha: float | None
    beta: float | None
    n_returns: int


def risk_forecast(hist: PairHistory, i: int, spec: AgentSpec) -> RiskForecast:
    """σ zwrotu 24 h z GARCH(1,1) (albo EWMA, gdy GARCH niestacjonarny lub nie zbiegł).

    Zwroty logarytmiczne kolejnych dostępnych świec z ostatnich `window_hours` godzin do
    wiersza i. Zwrot przez lukę (cena po luce / ostatnia cena przed nią) jest jedną obserwacją,
    więc ruch ceny w czasie luki nie ginie (uwaga recenzji automatycznej do PR E7). Brak dowodu,
    gdy w ostatnich 24 h była luka: prognoza opiera się na świeżych, ciągłych danych (jak reguła
    cech E5: po luce cecha czeka na pełne okno).
    """
    window = int(spec.hp("window_hours"))
    recent = hist.close[max(0, i - HORIZON_HOURS) : i + 1]
    if i < HORIZON_HOURS or not bool(np.all(np.isfinite(recent))):
        raise InsufficientDataError(f"{hist.pair}: luka w cenach z ostatnich 24 h")
    closes = hist.close[max(0, i - window) : i + 1]
    prices = closes[np.isfinite(closes)]
    r = np.diff(np.log(prices))
    if r.shape[0] < int(spec.hp("min_returns")) or not float(np.std(r)) > 0:
        raise InsufficientDataError(f"{hist.pair}: za mało zwrotów do GARCH")
    lam = float(spec.hp("ewma_lambda"))
    sigma_ewma = math.sqrt(HORIZON_HOURS * ewma_next_variance(r, lam))
    try:
        fit = fit_garch(r)
    except ValueError:
        fit = None
    if fit is not None and fit.converged and fit.stationary:
        sigma_garch = math.sqrt(fit.horizon_variance(r, HORIZON_HOURS))
        return RiskForecast(
            sigma_garch, sigma_garch, sigma_ewma, "garch", fit.alpha, fit.beta, int(r.shape[0])
        )
    return RiskForecast(sigma_ewma, None, sigma_ewma, "ewma", None, None, int(r.shape[0]))


class RiskAgent(Agent):
    kind = "risk"
    invalidation = (
        "Dowód traci ważność po 24 h albo wcześniej, gdy zwrot godzinowy przekroczy "
        "trzykrotność prognozowanego odchylenia godzinowego."
    )

    # Pamięć prognoz σ (kalibracja walk-forward: jeden panel, ta sama chwila = te same dane).
    cache: dict[tuple[Pair, int], RiskForecast] | None = None

    def _params(self) -> RiskParams:
        if self.params is None or self.params.risk is None:
            raise InsufficientDataError("risk: brak parametrów kalibracji")
        return self.params.risk

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        params = self._params()
        hist, i = panel.current(pair)
        cached = None if self.cache is None else self.cache.get((pair, hist.as_of_ms(i)))
        fc = cached if cached is not None else risk_forecast(hist, i, self.spec)
        q = [fc.sigma_24h * c for c in params.multipliers]
        quantiles = Quantiles(q05=q[0], q25=q[1], q50=q[2], q75=q[3], q95=q[4])
        facts: dict[str, FactValue] = {
            "sigma_24h": fc.sigma_24h,
            "sigma_24h_ewma": fc.sigma_ewma,
            "model": fc.model,
            "var_95": -q[0],
            "cvar_95": -fc.sigma_24h * params.es_multiplier,
            "var_95_simple": 1.0 - math.exp(q[0]),
            "n_returns": fc.n_returns,
            "multipliers_samples": params.n,
        }
        if fc.sigma_garch is not None and fc.alpha is not None and fc.beta is not None:
            facts |= {
                "sigma_24h_garch": fc.sigma_garch,
                "garch_alpha": fc.alpha,
                "garch_beta": fc.beta,
                "garch_persistence": fc.alpha + fc.beta,
            }
        return self._evidence(panel, hist, i, p_up=None, quantiles=quantiles, facts=facts)


# ---------------------------------------------------------------- Reżim


def regime_observations(
    features: FloatArray, obs_mean: Sequence[float], obs_scale: Sequence[float]
) -> tuple[FloatArray, BoolArray]:
    """Obserwacje HMM z wierszy cech: (ret_log_24h, ln vol_realized_24h), standaryzowane."""
    f = np.atleast_2d(features)
    ret = f[:, FEATURE_INDEX["ret_log_24h"]]
    vol = f[:, FEATURE_INDEX["vol_realized_24h"]]
    with np.errstate(divide="ignore", invalid="ignore"):
        obs = np.column_stack([ret, np.log(vol)])
    mask = np.isfinite(ret) & (vol > 0)
    obs = (obs - np.asarray(obs_mean)) / np.asarray(obs_scale)
    obs[~mask] = 0.0
    return obs, mask


def regime_window(hist: PairHistory, i: int, steps: int) -> FloatArray:
    """Wiersze cech co 24 h kończące się w wierszu i (najstarszy pierwszy), do `steps` kroków."""
    rows = np.arange(i, -1, -HORIZON_HOURS)[:steps][::-1]
    return hist.features[rows]


def label_states(means: FloatArray, covars: FloatArray) -> list[int]:
    """Stany HMM w kolejności `REGIMES` po średniej i wariancji zwrotu 24 h (wymiar 0).

    Dwa stany o największej wariancji: niższa średnia = `crisis`, druga = `high_volatility`.
    Pozostałe trzy po średniej: najwyższa = `trend_up`, najniższa = `trend_down`, środkowa
    = `range`. Remisy rozstrzyga numer stanu (deterministycznie).
    """
    s = int(means.shape[0])
    if s != len(REGIMES):
        raise ValueError(f"mapowanie etykiet wymaga {len(REGIMES)} stanów, jest {s}")
    mu = means[:, 0]
    var = covars[:, 0, 0]
    by_var = sorted(range(s), key=lambda j: (-float(var[j]), j))
    hi = sorted(by_var[:2], key=lambda j: (float(mu[j]), j))
    rest = sorted(by_var[2:], key=lambda j: (float(mu[j]), j))
    crisis, high_vol = hi[0], hi[1]
    down, rng, up = rest
    order = {
        "trend_up": up,
        "trend_down": down,
        "range": rng,
        "high_volatility": high_vol,
        "crisis": crisis,
    }
    return [order[label] for label in REGIMES]


class RegimeAgent(Agent):
    kind = "regime"
    invalidation = (
        "Dowód traci ważność po 24 h albo wcześniej, gdy filtr wskaże inny reżim "
        "z prawdopodobieństwem powyżej 0,5."
    )

    def _params(self) -> RegimeParams:
        if self.params is None or self.params.regime is None:
            raise InsufficientDataError("regime: brak parametrów kalibracji")
        return self.params.regime

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        params = self._params()
        hist, i = panel.current(pair)
        rows = regime_window(hist, i, int(self.spec.hp("steps")))
        obs, mask = regime_observations(rows, params.obs_mean, params.obs_scale)
        if not bool(mask[-1]) or int(np.sum(mask)) < int(self.spec.hp("min_observed")):
            raise InsufficientDataError(f"{pair}: za mało obserwacji reżimu")
        hmm = params.hmm
        current = hmm.filter(obs, mask, start=hmm.stationary())[-1]
        predicted = current @ hmm.transmat
        p_up = float(predicted @ np.asarray(params.p_up_state))
        state = int(np.argmax(current))
        facts: dict[str, FactValue] = {
            "regime": REGIMES[state],
            "steps_observed": int(np.sum(mask)),
        }
        for label, prob, f in zip(REGIMES, current, params.p_up_state, strict=True):
            facts[f"prob_{label}"] = float(prob)
            facts[f"p_up_state_{label}"] = float(f)
        return self._evidence(panel, hist, i, p_up=p_up, regime_view=REGIMES[state], facts=facts)


# ---------------------------------------------------------------- Historyczny (kNN)


@dataclass(frozen=True, slots=True)
class Analogs:
    returns: FloatArray
    as_of_ms: list[int]
    bases: list[str]
    distances: FloatArray
    library_size: int


def find_analogs(panel: Panel, pair: Pair, i: int, spec: AgentSpec) -> Analogs:
    """k najbliższych sytuacji w przestrzeni znormalizowanych cech, zakończonych przed as_of.

    Biblioteka: wiersze wszystkich par panelu o tej samej godzinie doby co as_of (kroki co
    24 h), z kompletem cech i ze znanym wynikiem: `as_of_j + 24 h ≤ as_of` (odstęp równy
    horyzontowi, wynik analogii był znany w chwili oceny). z-score cech statystykami biblioteki.
    """
    hist = panel.history(pair)
    t = hist.as_of_ms(i)
    cols = [FEATURE_INDEX[name] for name in spec.required_features]
    query = hist.features[i, cols]
    if not np.all(np.isfinite(query)):
        raise InsufficientDataError(f"{pair}: cechy analogii niedostępne")
    vectors: list[FloatArray] = []
    outcomes: list[FloatArray] = []
    times: list[np.ndarray] = []
    bases: list[str] = []
    for p in sorted(panel.histories):
        h = panel.histories[p]
        if h.n == 0:
            continue
        start = ((t - h.first_as_of_ms) // HOUR_MS) % HORIZON_HOURS
        rows = np.arange(start, h.n, HORIZON_HOURS)
        as_of = h.first_as_of_ms + rows * HOUR_MS
        rows = rows[as_of + HORIZON_MS <= min(t, panel.as_of_ms)]
        fwd = h.forward_log_returns()[rows]
        feats = h.features[np.ix_(rows, cols)]
        ok = np.isfinite(fwd) & np.all(np.isfinite(feats), axis=1)
        vectors.append(feats[ok])
        outcomes.append(fwd[ok])
        times.append(h.first_as_of_ms + rows[ok] * HOUR_MS)
        bases.extend([p.base] * int(np.sum(ok)))
    library = np.concatenate(vectors) if vectors else np.empty((0, len(cols)))
    if library.shape[0] < int(spec.hp("min_library")):
        raise InsufficientDataError(f"{pair}: za mała biblioteka analogii")
    returns = np.concatenate(outcomes)
    when = np.concatenate(times).astype(np.int64)
    lib, q, _ = standardize(library, query)
    pair_rank = {b: n for n, b in enumerate(sorted(set(bases)))}
    order_key = when * 64 + np.asarray([pair_rank[b] for b in bases], dtype=np.int64)
    idx = nearest(lib, q, int(spec.hp("k")), order_key)
    d = np.sqrt(np.sum((lib[idx] - q) ** 2, axis=1))
    return Analogs(
        returns=returns[idx],
        as_of_ms=[int(when[j]) for j in idx],
        bases=[bases[j] for j in idx],
        distances=d,
        library_size=int(library.shape[0]),
    )


class HistoricalAgent(Agent):
    kind = "historical"
    invalidation = (
        "Dowód traci ważność po 24 h; analogie obejmują tylko sytuacje, których wynik był "
        "znany przed chwilą oceny."
    )

    def __init__(
        self, spec: AgentSpec, params: AgentParams | None = None, universe: Sequence[Pair] = ()
    ) -> None:
        super().__init__(spec, params)
        self.universe = tuple(sorted(set(universe)))

    def pairs_needed(self, pair: Pair) -> Sequence[Pair]:
        return tuple(sorted({pair, *self.universe}))

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        a = find_analogs(panel, pair, i, self.spec)
        k = int(a.returns.shape[0])
        n_up = int(np.sum(a.returns > 0))
        q = np.quantile(a.returns, [p for _, p in QUANTILE_LEVELS], method="linear")
        quantiles = Quantiles(
            q05=float(q[0]), q25=float(q[1]), q50=float(q[2]), q75=float(q[3]), q95=float(q[4])
        )
        facts: dict[str, FactValue] = {
            "k": k,
            "n_up": n_up,
            "library_size": a.library_size,
            "mean_distance": float(np.mean(a.distances)),
            "first_analog": iso(ms_to_dt(min(a.as_of_ms))),
            "last_analog": iso(ms_to_dt(max(a.as_of_ms))),
        }
        for n, (when, base) in enumerate(zip(a.as_of_ms[:10], a.bases[:10], strict=True), 1):
            facts[f"analog_{n:02d}"] = f"{iso(ms_to_dt(when))} {base}"
        return self._evidence(
            panel, hist, i, p_up=(n_up + 1) / (k + 2), quantiles=quantiles, facts=facts
        )


# ---------------------------------------------------------------- Punkty odniesienia


class Baseline50Agent(Agent):
    kind = "baseline_50"
    invalidation = "Punkt odniesienia (stałe 50%); dowód traci ważność po 24 h."

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        return self._evidence(panel, hist, i, p_up=0.5, facts={"method": "constant"})


def up_frequency(hist: PairHistory) -> tuple[int, int]:
    """(liczba wzrostów, liczba okien 24 h) wśród okien zakończonych w panelu pary."""
    fwd = hist.forward_log_returns()
    known = fwd[np.isfinite(fwd)]
    return int(np.sum(known > 0)), int(known.shape[0])


class BaselineFreqAgent(Agent):
    kind = "baseline_freq"
    invalidation = "Punkt odniesienia (częstość historyczna); dowód traci ważność po 24 h."

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        n_up, n = up_frequency(hist)
        if n < int(self.spec.hp("min_windows")):
            raise InsufficientDataError(f"{pair}: za mało zakończonych okien 24 h")
        facts: dict[str, FactValue] = {"method": "laplace", "n_windows": n, "n_up": n_up}
        return self._evidence(panel, hist, i, p_up=(n_up + 1) / (n + 2), facts=facts)


# ---------------------------------------------------------------- Model ML (E8)


class MlForecasterAgent(Agent):
    """Model ML z artefaktu (roadmapa E8, zakres 6 ścieżki pracy): LightGBM kierunku
    z kalibracją izotoniczną i 7 kwantyli z CQR (`goatcash.ml`); w dowodzie 5 kwantyli
    kontraktu, q10 i q90 w `facts`, a od rozszerzenia 07.12.2026 (G8p2) top 5 udziałów SHAP
    kierunku i mediany (`shap_dir_*`, `shap_q50_*`). `model_version` = identyfikator
    artefaktu (skrót manifestu z hashem danych, seedem i commitem). Bez artefaktu agent jest
    wyłączony w `build_agents` (jawny stan), nigdy nie zgaduje."""

    kind = "ml"
    invalidation = (
        "Prognoza modelu ML na 24 h traci ważność po upływie horyzontu albo przy nowej świecy"
        " (nowy dowód co godzinę); model nie zna wiadomości ani zdarzeń spoza danych cenowych."
    )

    def __init__(
        self,
        spec: AgentSpec,
        params: AgentParams | None = None,
        artifact: ml.Artifact | None = None,
    ) -> None:
        super().__init__(spec, params)
        if artifact is None:
            raise ValueError(f"{spec.name}: agent ML wymaga artefaktu modelu")
        unknown = set(artifact.feature_names) - set(FEATURE_INDEX)
        if unknown:
            raise ValueError(f"{spec.name}: cechy artefaktu spoza fs-1p: {sorted(unknown)}")
        self.artifact = artifact

    @property
    def model_version(self) -> str | None:
        return self.artifact.artifact_id

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        row = hist.features[i]
        values = {name: float(row[FEATURE_INDEX[name]]) for name in self.artifact.feature_names}
        try:
            pred = ml.predict_one(self.artifact, values)
        except ml.InsufficientDataError as exc:
            raise InsufficientDataError(f"{pair}: {exc}") from exc
        facts: dict[str, FactValue] = dict(ml.facts(self.artifact, pred))
        # „Dlaczego?” (rozszerzenie 07.12.2026, G8p2): SHAP z tych samych cech w chwili as_of.
        facts.update(ml.shap_facts(ml.explain(self.artifact, values)))
        return self._evidence(
            panel,
            hist,
            i,
            p_up=pred.p_up,
            quantiles=Quantiles(**pred.contract_quantiles()),
            facts=facts,
        )


AGENT_CLASSES: dict[str, type[Agent]] = {
    cls.kind: cls
    for cls in (
        TrendAgent,
        RiskAgent,
        RegimeAgent,
        HistoricalAgent,
        Baseline50Agent,
        BaselineFreqAgent,
        MlForecasterAgent,
    )
}
# Rodzaje agentów z dopasowanymi parametrami (sekcja w `AgentParams`).
CALIBRATED_KINDS = ("trend", "risk", "regime")
