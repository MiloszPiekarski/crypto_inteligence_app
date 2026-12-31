"""Klasa bazowa `Agent` i agenci ścieżki pracy (roadmapa E7, zakres w ścieżce pracy 1–3).

Agent wydaje dowód dla pary w chwili `as_of` widoku, horyzont 24 h (`"1d"` w kontrakcie).
Dane: wyłącznie `MarketView` (`run`) albo panel z niego zbudowany i obcięty do `as_of`
(`evaluate`, ta sama funkcja w kalibracji walk-forward); żadnego dostępu do bazy. Brak danych
= `InsufficientDataError` (brak dowodu), nigdy dowód ze starych danych.

Agenci: Trend, Ryzyko i zmienność, Reżim, Historyczny; punkty odniesienia `baseline_50`
i `baseline_freq`; od E8 `ml_forecaster` (model ML z artefaktu, `goatcash.ml`); od E7 pełnego
(ścieżka produktu, rozmowa 04): Mean Reversion (Ornstein-Uhlenbeck), Levels, punkty odniesienia
`baseline_persistence` i `baseline_vol`, filtr Kalmana, Donchian i momentum w Trendzie. Wzory:
docstringi funkcji niżej i `docs/praca/metody.md` (sekcje 3 i 5).
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import ClassVar, cast

import numpy as np

from goatcash.agents._impl.evidence import (
    QUANTILE_LEVELS,
    REGIMES,
    AgentRef,
    Evidence,
    FactValue,
    Horizon,
    Quantiles,
    Regime,
    iso,
    ms_to_dt,
)
from goatcash.agents._impl.garch import ewma_next_variance, fit_garch
from goatcash.agents._impl.hmm import BoolArray
from goatcash.agents._impl.kalman import fit_ou, local_level_filter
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


def finite_facts(facts: Mapping[str, FactValue]) -> dict[str, FactValue]:
    """Fakty bez liczb nieskończonych i NaN (kontrakt Evidence v1 przyjmuje tylko liczby skończone).

    Cecha z panelu bywa NaN (np. z-score przy płaskiej cenie, okno rozgrzewki), a fakt jest tylko
    opisem: brakująca wartość nie może unieważnić całego dowodu ani przerwać zdarzenia pary
    w workerze (raport `agents-report` 24.12.2026 padł na `zscore_close_168h` agenta
    Mean Reversion). Fakty wpływające na `p_up` agenci sprawdzają sami przed obliczeniem.
    """
    return {k: v for k, v in facts.items() if not (isinstance(v, float) and not math.isfinite(v))}


class Agent(ABC):
    """Agent analityczny: `run(view, pair) -> Evidence` (roadmapa E7, zakres 1)."""

    kind: ClassVar[str]
    invalidation: ClassVar[str]
    # Agenci E7 liczą na horyzoncie 24 h; model ML od E8 pełnego także 4 h i 7 d (E8-1).
    horizons_allowed: ClassVar[tuple[str, ...]] = (HORIZON,)

    def __init__(self, spec: AgentSpec, params: AgentParams | None = None) -> None:
        if spec.kind != self.kind:
            raise ValueError(f"{spec.name}: rodzaj {spec.kind} ≠ {self.kind}")
        if len(spec.horizons) != 1 or spec.horizons[0] not in self.horizons_allowed:
            raise ValueError(
                f"{spec.name}: jeden horyzont z {self.horizons_allowed}, jest {spec.horizons}"
            )
        self.spec = spec
        self.params = params

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def horizon(self) -> Horizon:
        return cast(Horizon, self.spec.horizons[0])

    def invalidation_text(self) -> str:
        return self.invalidation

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
            horizon=self.horizon,
            as_of=ms_to_dt(panel.as_of_ms),
            data_cutoff=ms_to_dt(cutoff),
            p_up=p_up,
            quantiles=quantiles,
            regime_view=regime_view,
            facts=finite_facts(facts),
            invalidation=self.invalidation_text(),
            status="active",
        )


# ---------------------------------------------------------------- Trend


TREND_WIDTH = 6  # liczba zmiennych regresji Trendu od wersji 1.1.0 (E7 pełne)


def kalman_deviation(hist: PairHistory, q_over_r: float) -> tuple[FloatArray, FloatArray]:
    """(ln close − ln uczciwa cena z filtru Kalmana, wzmocnienie K) dla każdego wiersza."""
    with np.errstate(divide="ignore", invalid="ignore"):
        y = np.log(hist.close)
    path = local_level_filter(y, q_over_r)
    return y - path.level, path.gain


def trend_design(features: FloatArray, kalman_dev: FloatArray) -> FloatArray:
    """Zmienne regresji Trendu (wiersze (n, 19) cech i (n,) odchyleń Kalmana → (n, 6)).

    x1 = ema_20_dist / σ24, x2 = ema_50_slope_24h / σ24, x3 = (ADX14 / 100) · znak(x2)
    (wersja 1.0.0), od 1.1.0 (E7 pełne): x4 = (ln c − ln uczciwa cena z filtru Kalmana) / σ24,
    x5 = pozycja w kanale Donchiana 168 h − 0,5, x6 = momentum szeregu czasowego
    ret_log_168h / (σ24 · √7). σ24 = vol_realized_24h (zwrot 24 h w jednostkach zmienności,
    więc pary o różnej zmienności są porównywalne); x3 to siła trendu z kierunkiem nachylenia
    (ADX sam nie ma kierunku).
    """
    f = np.atleast_2d(features)
    dev = np.atleast_1d(kalman_dev)
    vol = f[:, FEATURE_INDEX["vol_realized_24h"]]
    dist = f[:, FEATURE_INDEX["ema_20_dist"]]
    slope = f[:, FEATURE_INDEX["ema_50_slope_24h"]]
    adx = f[:, FEATURE_INDEX["adx_14"]]
    donchian = f[:, FEATURE_INDEX["donchian_pos_168h"]]
    mom = f[:, FEATURE_INDEX["ret_log_168h"]]
    with np.errstate(divide="ignore", invalid="ignore"):
        x = np.column_stack(
            [
                dist / vol,
                slope / vol,
                adx / 100.0 * np.sign(slope),
                dev / vol,
                donchian - 0.5,
                mom / (vol * math.sqrt(7.0)),
            ]
        )
    x[~(vol > 0)] = math.nan
    return x


class TrendAgent(Agent):
    kind = "trend"
    invalidation = (
        "Dowód traci ważność po 24 h albo wcześniej, gdy nachylenie EMA 50 zmieni znak"
        " albo cena przetnie uczciwą wartość z filtru Kalmana."
    )

    def _params(self) -> TrendParams:
        if self.params is None or self.params.trend is None:
            raise InsufficientDataError("trend: brak parametrów kalibracji")
        if len(self.params.trend.model.coef) != TREND_WIDTH:
            raise InsufficientDataError("trend: parametry kalibracji z innej wersji agenta")
        return self.params.trend

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        model = self._params().model
        hist, i = panel.current(pair)
        dev, gain = kalman_deviation(hist, float(self.spec.hp("kalman_q_over_r")))
        x = trend_design(hist.features[i], dev[i : i + 1])[0]
        if not np.all(np.isfinite(x)):
            raise InsufficientDataError(f"{pair}: cechy trendu niedostępne")
        logit = model.logit(x)
        p_up = sigmoid(logit)
        row = hist.features[i]
        names = (
            "ema_20_dist",
            "ema_50_slope",
            "adx_directional",
            "kalman_dev",
            "donchian",
            "momentum_168h",
        )
        facts: dict[str, FactValue] = {
            "ema_20_dist": float(row[FEATURE_INDEX["ema_20_dist"]]),
            "ema_50_slope_24h": float(row[FEATURE_INDEX["ema_50_slope_24h"]]),
            "adx_14": float(row[FEATURE_INDEX["adx_14"]]),
            "vol_realized_24h": float(row[FEATURE_INDEX["vol_realized_24h"]]),
            "donchian_pos_168h": float(row[FEATURE_INDEX["donchian_pos_168h"]]),
            "ret_log_168h": float(row[FEATURE_INDEX["ret_log_168h"]]),
            "kalman_fair_value": float(hist.close[i] * math.exp(-dev[i])),
            "kalman_gain": float(gain[i]),
            "kalman_deviation_sigma": float(x[3]),
            "logit": logit,
            "fit_samples": model.n,
        }
        for name, coef in zip(names, model.coef, strict=True):
            facts[f"coef_{name}"] = coef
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


def persistence_counts(hist: PairHistory) -> tuple[int, int]:
    """(liczba okien, w których kierunek 24 h powtórzył kierunek poprzednich 24 h, liczba
    takich par okien) wśród okien zakończonych w panelu pary; zero = brak zmiany = brak pary."""
    fwd: FloatArray = hist.forward_log_returns()
    back: FloatArray = np.full(hist.n, math.nan)
    if hist.n > HORIZON_HOURS:
        back[HORIZON_HOURS:] = fwd[: hist.n - HORIZON_HOURS]
    ok = np.isfinite(fwd) & np.isfinite(back) & (fwd != 0) & (back != 0)
    same = np.sign(fwd[ok]) == np.sign(back[ok])
    return int(np.count_nonzero(same)), int(np.count_nonzero(ok))


class BaselinePersistenceAgent(Agent):
    """`baseline_persistence` (karta E7, punkt 4: „kierunek jak ostatnio”): kierunek 24 h taki
    jak w ostatnich 24 h, z prawdopodobieństwem powtórzenia kierunku z historii pary
    (poprawka Laplace'a), a nie 0/1 (prognoza 0/1 miałaby Brier ≈ 0,5 i nic by nie mierzyła)."""

    kind = "baseline_persistence"
    invalidation = "Punkt odniesienia (kierunek jak w ostatnich 24 h); dowód traci ważność po 24 h."

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        same, n = persistence_counts(hist)
        if n < int(self.spec.hp("min_windows")):
            raise InsufficientDataError(f"{pair}: za mało zakończonych okien 24 h")
        p_same = (same + 1) / (n + 2)
        facts: dict[str, FactValue] = {
            "method": "laplace",
            "n_windows": n,
            "n_same_direction": same,
            "p_same_direction": p_same,
        }
        # 1.1.0 (raport ciągłości G7 30.12.2026): bez kierunku ostatnich 24 h (zmiana ceny
        # dokładnie 0 przy grubym kroku notowań albo brak świecy sprzed 24 h) dowód jest
        # neutralny (p_up 0,5, powód w faktach) zamiast braku dowodu, który był luką w G7.
        back = float(hist.close[i - HORIZON_HOURS]) if i >= HORIZON_HOURS else math.nan
        if not math.isfinite(back):
            facts["no_direction"] = "brak ceny sprzed 24 h"
            return self._evidence(panel, hist, i, p_up=0.5, facts=facts)
        last = math.log(float(hist.close[i]) / back)
        facts["last_24h_log_return"] = last
        if last == 0:
            facts["no_direction"] = "brak zmiany ceny w ostatnich 24 h"
            return self._evidence(panel, hist, i, p_up=0.5, facts=facts)
        p_up = p_same if last > 0 else 1.0 - p_same
        return self._evidence(panel, hist, i, p_up=p_up, facts=facts)


class BaselineVolAgent(Agent):
    """`baseline_vol` (karta E7, punkt 4): kwantyle zwrotu 24 h z historycznej zmienności pary,
    czyli kwantyle empiryczne wszystkich zakończonych zwrotów 24 h (klimatologia pary, bez
    warunkowania na bieżącą zmienność); punkt odniesienia dla kwantyli agenta Ryzyko."""

    kind = "baseline_vol"
    invalidation = "Punkt odniesienia (kwantyle z historii pary); dowód traci ważność po 24 h."

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        fwd = hist.forward_log_returns()
        known = fwd[np.isfinite(fwd)]
        n = int(known.shape[0])
        if n < int(self.spec.hp("min_windows")):
            raise InsufficientDataError(f"{pair}: za mało zakończonych okien 24 h")
        q = np.quantile(known, [p for _, p in QUANTILE_LEVELS], method="linear")
        quantiles = Quantiles(
            q05=float(q[0]), q25=float(q[1]), q50=float(q[2]), q75=float(q[3]), q95=float(q[4])
        )
        facts: dict[str, FactValue] = {
            "method": "empirical",
            "n_windows": n,
            "sigma_24h_historical": float(np.std(known)),
        }
        return self._evidence(panel, hist, i, p_up=None, quantiles=quantiles, facts=facts)


# ---------------------------------------------------------------- Mean Reversion (OU)


class MeanReversionAgent(Agent):
    """Mean Reversion z procesem Ornsteina-Uhlenbecka (karta E7, „Modele ilościowe”).

    AR(1) na logarytmie ceny z ostatnich `window_hours` godzin (`kalman.fit_ou`): b = e^{−κ},
    uczciwa wartość μ = a / (1 − b), półokres ln 2 / κ. Powrót jest prognozowany tylko, gdy
    (1) 0 < b < 1, (2) półokres < `max_half_life_hours` (krótszy od horyzontu), (3) κ istotne:
    t = (b − 1) / se(b) ≤ `t_crit` (Dickey-Fuller, 5%) i (4) rynek nie jest w trendzie:
    ADX14 ≤ `adx_max` (warunek reżimu z karty: „warunkowo od reżimu”). Wtedy oczekiwana zmiana
    ceny w 24 h m = (μ − y)(1 − b²⁴), odchylenie s² = σ_e² (1 − b⁴⁸) / (1 − b²) i
    p_up = Φ(m / s). Bez spełnienia warunków model to błądzenie losowe: p_up = 0,5 i `active`
    = false z powodem w faktach (dowód jest zawsze, więc brak powrotu też jest informacją).

    Decyzja asystenta (zgoda ogólna właściciela 16.12.2026): AR(1) na cenie, nie na odchyleniu
    od poziomu z filtru Kalmana z karty, bo to odchylenie powraca do zera mechanicznie także
    dla czystego błądzenia losowego (dla y − x̂ wychodzi b ≈ 1 − K), więc test istotności κ
    na nim zawsze by „przechodził”; uczciwą wartością jest tu średnia procesu OU μ.
    """

    kind = "mean_reversion"
    invalidation = (
        "Dowód traci ważność po 24 h albo wcześniej, gdy ADX14 przekroczy próg trendu albo"
        " cena przetnie uczciwą wartość μ procesu Ornsteina-Uhlenbecka."
    )

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        window = int(self.spec.hp("window_hours"))
        with np.errstate(divide="ignore", invalid="ignore"):
            y = np.log(hist.close[max(0, i - window + 1) : i + 1])
        row = hist.features[i]
        adx = float(row[FEATURE_INDEX["adx_14"]])
        if not math.isfinite(adx):
            raise InsufficientDataError(f"{pair}: ADX niedostępny")
        try:
            fit = fit_ou(y)
        except ValueError as exc:
            raise InsufficientDataError(f"{pair}: {exc}") from exc
        if fit.n < int(self.spec.hp("min_pairs")):
            raise InsufficientDataError(f"{pair}: za mało godzin do AR(1)")
        reasons: list[str] = []
        if not 0.0 < fit.b < 1.0:
            reasons.append("brak powrotu (b poza (0, 1))")
        elif fit.half_life >= float(self.spec.hp("max_half_life_hours")):
            reasons.append("półokres nie krótszy od horyzontu")
        if not fit.t_stat <= float(self.spec.hp("t_crit")):
            reasons.append("κ nieistotne statystycznie")
        if adx > float(self.spec.hp("adx_max")):
            reasons.append("rynek w trendzie (ADX)")
        y_now = float(y[-1])
        facts: dict[str, FactValue] = {
            "ar1_b": fit.b,
            "t_stat": fit.t_stat,
            "n_pairs": fit.n,
            "adx_14": adx,
            "zscore_close_168h": float(row[FEATURE_INDEX["zscore_close_168h"]]),
            "rsi_14": float(row[FEATURE_INDEX["rsi_14"]]),
            "bb_pctb_20": float(row[FEATURE_INDEX["bb_pctb_20"]]),
        }
        if 0.0 < fit.b < 1.0:
            facts |= {
                "kappa_per_hour": fit.kappa,
                "half_life_hours": fit.half_life,
                "fair_value": math.exp(fit.mean),
            }
        p_up = 0.5
        if not reasons:
            change, sd = fit.forecast(y_now, HORIZON_HOURS)
            p_up = _STD_NORMAL.cdf(change / sd) if sd > 0 else 0.5
            facts |= {"expected_log_return_24h": change, "sd_log_24h": sd}
        facts["active"] = not reasons
        facts["reason"] = "; ".join(reasons) if reasons else "powrót do średniej istotny"
        return self._evidence(panel, hist, i, p_up=p_up, facts=facts)


# ---------------------------------------------------------------- Levels


@dataclass(frozen=True, slots=True)
class Level:
    log_price: float
    touches: int  # liczba punktów zwrotnych w skupisku (0: poziom z profilu wolumenu)
    kind: str  # "pivot" albo "poc"


def pivot_levels(  # noqa: PLR0913, PLR0917 (okno i tolerancja jawnie)
    log_high: FloatArray, log_low: FloatArray, lo: int, hi: int, w: int, tol: float
) -> list[Level]:
    """Skupiska potwierdzonych punktów zwrotnych w wierszach [lo, hi].

    Szczyt w j: log_high[j] = maks. z [j − w, j + w], dołek: log_low[j] = min. z tego okna;
    punkt jest potwierdzony, gdy j + w ≤ hi (nie korzysta z przyszłości po as_of). Poziomy
    (szczyty i dołki razem) posortowane i scalane zachłannie, gdy kolejny różni się od średniej
    skupiska o mniej niż `tol`; poziom = średnia skupiska, siła = liczba punktów.
    """
    points: list[float] = []
    for j in range(lo + w, hi - w + 1):
        win_h = log_high[j - w : j + w + 1]
        win_l = log_low[j - w : j + w + 1]
        if bool(np.all(np.isfinite(win_h))) and float(log_high[j]) >= float(np.max(win_h)):
            points.append(float(log_high[j]))
        if bool(np.all(np.isfinite(win_l))) and float(log_low[j]) <= float(np.min(win_l)):
            points.append(float(log_low[j]))
    points.sort()
    levels: list[Level] = []
    cluster: list[float] = []
    for v in points:
        if cluster and v - sum(cluster) / len(cluster) >= tol:
            levels.append(Level(sum(cluster) / len(cluster), len(cluster), "pivot"))
            cluster = []
        cluster.append(v)
    if cluster:
        levels.append(Level(sum(cluster) / len(cluster), len(cluster), "pivot"))
    return levels


def volume_poc(
    log_high: FloatArray, log_low: FloatArray, log_close: FloatArray, volume: FloatArray, bins: int
) -> float | None:
    """Poziom największego wolumenu (POC) z profilu: cena typowa ln((H + L + C) / 3) każdej
    świecy ważona wolumenem w `bins` równych przedziałach; środek przedziału z maksimum."""
    with np.errstate(invalid="ignore"):
        typical = np.log((np.exp(log_high) + np.exp(log_low) + np.exp(log_close)) / 3.0)
    ok = np.isfinite(typical) & np.isfinite(volume) & (volume > 0)
    if int(np.sum(ok)) < bins:
        return None
    t, v = typical[ok], volume[ok]
    lo, hi = float(np.min(t)), float(np.max(t))
    if not hi > lo:
        return lo
    hist, edges = np.histogram(t, bins=bins, range=(lo, hi), weights=v)
    k = int(np.argmax(hist))
    return float((edges[k] + edges[k + 1]) / 2.0)


def touch_reactions(  # noqa: PLR0913, PLR0917
    log_close: FloatArray, band: FloatArray, lo: int, last: int, level: float, tol: float
) -> tuple[int, int]:
    """(dotknięcia poziomu, wzrosty po 24 h) dla świec k z [lo, last] (wynik znany w as_of).

    Dotknięcie wsparcia: minimum świecy w odległości ≤ tol od poziomu (`band` = log_low),
    oporu: maksimum (`band` = log_high). Wzrost: ln c_{k+24} > ln c_k.
    """
    touches = ups = 0
    for k in range(lo, last + 1):
        b = float(band[k])
        c0 = float(log_close[k])
        c1 = float(log_close[k + HORIZON_HOURS])
        if math.isfinite(b) and math.isfinite(c0) and math.isfinite(c1) and abs(b - level) <= tol:
            touches += 1
            ups += int(c1 > c0)
    return touches, ups


class LevelsAgent(Agent):
    """Levels (karta E7, punkt 3): punkty zwrotne, skupiska i profil wolumenu → najbliższe
    wsparcie i opór z siłą i historią reakcji ceny.

    Okno `lookback_hours` godzin do as_of, σ = vol_realized_24h, tolerancja skupiska
    `cluster_sigma` · σ. Poziomy: skupiska punktów zwrotnych (`pivot_levels`) i POC profilu
    wolumenu z ostatnich `profile_hours` godzin. Wsparcie = najwyższy poziom poniżej ceny,
    opór = najniższy powyżej. Historia reakcji: dotknięcia poziomu w oknie, których wynik 24 h
    był znany w as_of (`touch_reactions`). p_up (bez kalibracji, częstości z poprawką
    Laplace'a): gdy bliżej niż `near_sigma` · σ jest wsparcie → częstość odbicia w górę po
    dotknięciu; opór → 1 − częstość odbicia w dół; żaden poziom blisko → częstość wzrostów
    24 h w oknie (`mode` = none).
    """

    kind = "levels"
    invalidation = (
        "Dowód traci ważność po 24 h albo wcześniej, gdy cena zamknie się za najbliższym"
        " wsparciem lub oporem."
    )

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        if hist.high.shape[0] != hist.n:
            raise InsufficientDataError(f"{pair}: panel bez maksimów i minimów świec")
        sigma = float(hist.features[i, FEATURE_INDEX["vol_realized_24h"]])
        if not sigma > 0:
            raise InsufficientDataError(f"{pair}: brak zmienności 24 h")
        lookback = int(self.spec.hp("lookback_hours"))
        lo = max(0, i - lookback + 1)
        if i - lo + 1 < lookback // 2:
            raise InsufficientDataError(f"{pair}: za krótka historia poziomów")
        with np.errstate(divide="ignore", invalid="ignore"):
            lh, ll, lc = np.log(hist.high), np.log(hist.low), np.log(hist.close)
        tol = float(self.spec.hp("cluster_sigma")) * sigma
        levels = pivot_levels(lh, ll, lo, i, int(self.spec.hp("pivot_window")), tol)
        p_lo = max(0, i - int(self.spec.hp("profile_hours")) + 1)
        poc = volume_poc(
            lh[p_lo : i + 1],
            ll[p_lo : i + 1],
            lc[p_lo : i + 1],
            hist.volume[p_lo : i + 1],
            int(self.spec.hp("profile_bins")),
        )
        if poc is not None:
            levels.append(Level(poc, 0, "poc"))
        y = float(lc[i])
        below = [lv for lv in levels if lv.log_price < y]
        above = [lv for lv in levels if lv.log_price > y]
        support = max(below, key=lambda lv: lv.log_price) if below else None
        resistance = min(above, key=lambda lv: lv.log_price) if above else None
        last = i - HORIZON_HOURS  # dotknięcia z wynikiem znanym w as_of
        facts: dict[str, FactValue] = {"n_levels": len(levels), "vol_realized_24h": sigma}
        n_t = n_up = n_t_r = n_up_r = 0
        if poc is not None:
            facts["poc"] = math.exp(poc)
        dist_s = dist_r = math.inf
        if support is not None:
            dist_s = (y - support.log_price) / sigma
            n_t, n_up = touch_reactions(lc, ll, lo, last, support.log_price, tol)
            facts |= {
                "support": math.exp(support.log_price),
                "support_strength": support.touches,
                "support_kind": support.kind,
                "support_distance_sigma": dist_s,
                "support_touches": n_t,
                "support_bounces": n_up,
            }
        if resistance is not None:
            dist_r = (resistance.log_price - y) / sigma
            n_t_r, n_up_r = touch_reactions(lc, lh, lo, last, resistance.log_price, tol)
            facts |= {
                "resistance": math.exp(resistance.log_price),
                "resistance_strength": resistance.touches,
                "resistance_kind": resistance.kind,
                "resistance_distance_sigma": dist_r,
                "resistance_touches": n_t_r,
                "resistance_rejections": n_t_r - n_up_r,
            }
        near = float(self.spec.hp("near_sigma"))
        if support is not None and dist_s <= near and dist_s <= dist_r:
            mode = "support"
            p_up = (n_up + 1) / (n_t + 2)
        elif resistance is not None and dist_r <= near:
            mode = "resistance"
            p_up = 1.0 - (n_t_r - n_up_r + 1) / (n_t_r + 2)
        else:
            mode = "none"
            fwd = lc[lo + HORIZON_HOURS : i + 1] - lc[lo : i + 1 - HORIZON_HOURS]
            known = fwd[np.isfinite(fwd)]
            p_up = (int(np.sum(known > 0)) + 1) / (int(known.shape[0]) + 2)
        facts["mode"] = mode
        return self._evidence(panel, hist, i, p_up=p_up, facts=facts)


# ---------------------------------------------------------------- Derivatives


def rolling_zscore(x: FloatArray, window: int, min_obs: int) -> FloatArray:
    """z_i = (x_i − średnia) / odchylenie z wartości skończonych w wierszach (i − window, i]
    (NaN, gdy x_i brak, mniej niż `min_obs` wartości albo odchylenie 0); tylko przeszłość."""
    n = int(x.shape[0])
    ok = np.isfinite(x)
    v = np.where(ok, x, 0.0)
    c1 = np.concatenate([[0.0], np.cumsum(v)])
    c2 = np.concatenate([[0.0], np.cumsum(v * v)])
    cn = np.concatenate([[0], np.cumsum(ok.astype(np.int64))])
    hi = np.arange(1, n + 1)
    lo = np.maximum(0, hi - window)
    cnt = cn[hi] - cn[lo]
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = (c1[hi] - c1[lo]) / cnt
        var = (c2[hi] - c2[lo]) / cnt - mean * mean
        sd = np.sqrt(np.maximum(var, 0.0))
        z = (x - mean) / sd
    z[~ok | (cnt < min_obs) | ~(sd > 0)] = math.nan
    return z


class DerivativesAgent(Agent):
    """Derivatives (karta E7, punkt 3: funding, zmiana OI, przegrzanie rynku).

    Dane: funding (średnia OKX i Bybit) i open interest (suma) dołożone do panelu przez worker
    (`derivatives.attach_derivatives`). z-score fundingu z `zscore_days` dni (stawka względem
    własnej historii pary). Przegrzanie: |z| ≥ `overheat_z`, OI w 24 h rośnie, a cena idzie
    w stronę fundingu (longi płacą i cena rośnie: przegrzanie longów; odwrotnie shortów).
    p_up (bez kalibracji): częstość wzrostów 24 h z poprawką Laplace'a w tym samym koszyku
    fundingu (z ≤ −`bucket_z`, środek, z ≥ `bucket_z`) w historii pary z `lookback_days` dni,
    tylko wiersze z wynikiem znanym w as_of; przy mniej niż `min_bucket` przypadkach koszyka:
    częstość ze wszystkich wierszy z fundingiem (`bucket` = all).
    """

    kind = "derivatives"
    invalidation = (
        "Dowód traci ważność po 24 h albo wcześniej po kolejnym rozliczeniu fundingu, które"
        " zmieni koszyk z-score."
    )

    def evaluate(self, panel: Panel, pair: Pair) -> Evidence:
        hist, i = panel.current(pair)
        if hist.funding.shape[0] != hist.n or not math.isfinite(float(hist.funding[i])):
            raise InsufficientDataError(f"{pair}: brak fundingu kontraktu wieczystego")
        window = int(self.spec.hp("zscore_days")) * HORIZON_HOURS
        z = rolling_zscore(hist.funding, window, window // 2)
        z_now = float(z[i])
        if not math.isfinite(z_now):
            raise InsufficientDataError(f"{pair}: za krótka historia fundingu")
        thr = float(self.spec.hp("bucket_z"))

        def bucket(v: FloatArray) -> FloatArray:
            return np.where(v >= thr, 1.0, np.where(v <= -thr, -1.0, 0.0))

        lo = max(0, i - int(self.spec.hp("lookback_days")) * HORIZON_HOURS)
        fwd = hist.forward_log_returns()[lo : i + 1]
        zs = z[lo : i + 1]
        known = np.isfinite(fwd) & np.isfinite(zs)
        b_now = 1.0 if z_now >= thr else (-1.0 if z_now <= -thr else 0.0)
        same: BoolArray = known & (bucket(zs) == b_now)
        label = {-1.0: "low", 0.0: "mid", 1.0: "high"}[b_now]
        if int(np.count_nonzero(same)) < int(self.spec.hp("min_bucket")):
            same, label = known, "all"
        n = int(np.count_nonzero(same))
        if n == 0:
            raise InsufficientDataError(f"{pair}: brak historii wyników przy fundingu")
        ups = int(np.count_nonzero(fwd[same] > 0))
        facts: dict[str, FactValue] = {
            "funding_rate": float(hist.funding[i]),
            "funding_z": z_now,
            "bucket": label,
            "bucket_n": n,
            "bucket_up": ups,
        }
        price_chg = math.nan
        if i >= HORIZON_HOURS:
            price_chg = math.log(float(hist.close[i]) / float(hist.close[i - HORIZON_HOURS]))
        oi_chg = math.nan
        if hist.open_interest.shape[0] == hist.n and i >= HORIZON_HOURS:
            a, b = float(hist.open_interest[i - HORIZON_HOURS]), float(hist.open_interest[i])
            if a > 0 and b > 0:
                oi_chg = math.log(b / a)
                facts["open_interest"] = b
                facts["oi_change_24h"] = oi_chg
        if math.isfinite(price_chg):
            facts["price_change_24h"] = price_chg
        hot = float(self.spec.hp("overheat_z"))
        overheat = "none"
        if math.isfinite(oi_chg) and oi_chg > 0 and math.isfinite(price_chg):
            if z_now >= hot and price_chg > 0:
                overheat = "longs"
            elif z_now <= -hot and price_chg < 0:
                overheat = "shorts"
        facts["overheat"] = overheat
        return self._evidence(panel, hist, i, p_up=(ups + 1) / (n + 2), facts=facts)


# ---------------------------------------------------------------- Model ML (E8)


class MlForecasterAgent(Agent):
    """Model ML z artefaktu (roadmapa E8, zakres 6 ścieżki pracy): LightGBM kierunku
    z kalibracją izotoniczną i 7 kwantyli z CQR (`goatcash.ml`); w dowodzie 5 kwantyli
    kontraktu, q10 i q90 w `facts`, a od rozszerzenia 07.12.2026 (G8p2) top 5 udziałów SHAP
    kierunku i mediany (`shap_dir_*`, `shap_q50_*`). `model_version` = identyfikator
    artefaktu (skrót manifestu z hashem danych, seedem i commitem). Bez artefaktu agent jest
    wyłączony w `build_agents` (jawny stan), nigdy nie zgaduje."""

    kind = "ml"
    horizons_allowed = ("4h", "1d", "7d")
    # tekst 24 h bez zmian (dowody wersji 0.1.0 mają tę samą treść co przed E8 pełnym)
    invalidation = (
        "Prognoza modelu ML na 24 h traci ważność po upływie horyzontu albo przy nowej świecy"
        " (nowy dowód co godzinę); model nie zna wiadomości ani zdarzeń spoza danych cenowych."
    )
    _HORIZON_WORDS: ClassVar[dict[str, str]] = {"4h": "4 h", "1d": "24 h", "7d": "7 dni"}

    def __init__(
        self,
        spec: AgentSpec,
        params: AgentParams | None = None,
        artifact: ml.Artifact | None = None,
    ) -> None:
        super().__init__(spec, params)
        if artifact is None:
            raise ValueError(f"{spec.name}: agent ML wymaga artefaktu modelu")
        if artifact.horizon != spec.horizons[0]:
            raise ValueError(
                f"{spec.name}: artefakt ma horyzont {artifact.horizon}, agent {spec.horizons[0]}"
            )
        unknown = set(artifact.feature_names) - set(FEATURE_INDEX)
        if unknown:
            raise ValueError(f"{spec.name}: cechy artefaktu spoza fs-1p: {sorted(unknown)}")
        self.artifact = artifact

    @property
    def model_version(self) -> str | None:
        return self.artifact.artifact_id

    def invalidation_text(self) -> str:
        return self.invalidation.replace("na 24 h", f"na {self._HORIZON_WORDS[self.horizon]}")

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
        BaselinePersistenceAgent,
        BaselineVolAgent,
        MeanReversionAgent,
        LevelsAgent,
        DerivativesAgent,
    )
}
# Rodzaje agentów z dopasowanymi parametrami (sekcja w `AgentParams`).
CALIBRATED_KINDS = ("trend", "risk", "regime")
