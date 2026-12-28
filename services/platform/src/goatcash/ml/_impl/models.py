"""Modele E8 (roadmapa E8, zakres 4 i 5 ścieżki pracy, decyzja o kwantylach 01.12.2026).

- **Kierunek:** LightGBM (cel binarny) na części uczącej + kalibracja izotoniczna (regresja
  izotoniczna z scikit-learn, wynik zapisany jako progi i interpolacja liniowa) na osobnym
  fragmencie kalibracji. `p_up` obcięte do [0,01; 0,99]: model nie ogłasza pewności.
- **Kwantyle:** 7 modeli LightGBM ze stratą kwantylową (q05, q10, q25, q50, q75, q90, q95),
  korekta conformal (CQR, Romano i in. 2019) osobno dla przedziałów 50% (q25–q75), 80%
  (q10–q90) i 90% (q05–q95) na fragmencie kalibracji, potem porządkowanie (sortowanie
  wartości w wierszu; Chernozhukov i in. 2010), żeby kwantyle były niemalejące.
  Do `Evidence` v1 trafia 5 kwantyli kontraktu, q10 i q90 do `facts` i do raportu (pokrycie
  q10–q90 z kryterium G8p).

Determinizm (G8p): `deterministic`, `force_col_wise`, stała liczba wątków i ziarna
wyprowadzone z `seed`; te same dane i ten sam seed = te same predykcje bit w bit.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import numpy.typing as npt
from sklearn.isotonic import IsotonicRegression  # pyright: ignore[reportMissingTypeStubs]

FloatArray = npt.NDArray[np.float64]
Params = Mapping[str, float | int]

QUANTILE_LEVELS: tuple[float, ...] = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
CONTRACT_LEVELS: tuple[float, ...] = (0.05, 0.25, 0.50, 0.75, 0.95)  # Evidence v1
# Przedziały korygowane przez CQR: (dolny, górny) poziom, nominalne pokrycie 1 − α.
INTERVALS: tuple[tuple[float, float], ...] = ((0.25, 0.75), (0.10, 0.90), (0.05, 0.95))
P_MIN, P_MAX = 0.01, 0.99
NUM_BOOST_ROUND = 300

# Parametry wspólne (nie są strojone): determinizm i umiarkowana regularyzacja.
BASE_PARAMS: dict[str, float | int | str | bool] = {
    "verbose": -1,
    "deterministic": True,
    "force_col_wise": True,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "max_bin": 255,
}


def level_key(level: float) -> str:
    return f"q{round(level * 100):02d}"


def lgb_params(
    objective: str, tuned: Params, *, seed: int, threads: int, alpha: float | None = None
) -> dict[str, float | int | str | bool]:
    params: dict[str, float | int | str | bool] = {**BASE_PARAMS, **tuned}
    params.update(
        objective=objective,
        seed=seed,
        bagging_seed=seed + 1,
        feature_fraction_seed=seed + 2,
        data_random_seed=seed + 3,
        num_threads=threads,
    )
    if alpha is not None:
        params["alpha"] = alpha
    return params


def _train(
    params: Mapping[str, float | int | str | bool], x: FloatArray, target: FloatArray, rounds: int
) -> lgb.Booster:
    data = lgb.Dataset(x, label=target, free_raw_data=True, params={"verbose": -1})
    return lgb.train(dict(params), data, num_boost_round=rounds)  # pyright: ignore[reportUnknownMemberType]


def _predict(booster: lgb.Booster, x: FloatArray) -> FloatArray:
    """Predykcja; jeden wiersz (agent na żywo) na jednym wątku: wynik ten sam, a wątki OpenMP
    przy pojedynczym wierszu tylko rywalizują o CPU z innymi procesami (E8-9: 450 prognoz
    trwało 43 s zamiast 0,4 s, gdy obok liczył inny proces)."""
    if x.shape[0] == 1:
        return np.asarray(booster.predict(x, num_threads=1), dtype=np.float64)  # pyright: ignore[reportUnknownMemberType]
    return np.asarray(booster.predict(x), dtype=np.float64)  # pyright: ignore[reportUnknownMemberType]


@dataclass(frozen=True, slots=True)
class Isotonic:
    """Kalibracja izotoniczna jako funkcja kawałkami liniowa (progi z `IsotonicRegression`)."""

    x: FloatArray
    y: FloatArray

    @classmethod
    def fit(cls, raw: FloatArray, outcome: npt.NDArray[np.int8]) -> Isotonic:
        reg = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip")
        reg.fit(raw, outcome.astype(np.float64))  # pyright: ignore[reportUnknownMemberType]
        return cls(
            x=np.asarray(reg.X_thresholds_, dtype=np.float64),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
            y=np.asarray(reg.y_thresholds_, dtype=np.float64),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        )

    def __call__(self, raw: FloatArray) -> FloatArray:
        return np.interp(raw, self.x, self.y)


@dataclass(frozen=True, slots=True)
class DirectionModel:
    booster: lgb.Booster
    isotonic: Isotonic

    @classmethod
    def fit(  # noqa: PLR0913 (dane uczenia i kalibracji)
        cls,
        x_fit: FloatArray,
        y_fit: npt.NDArray[np.int8],
        x_cal: FloatArray,
        y_cal: npt.NDArray[np.int8],
        tuned: Params,
        *,
        seed: int,
        threads: int,
        rounds: int = NUM_BOOST_ROUND,
    ) -> DirectionModel:
        booster = _train(
            lgb_params("binary", tuned, seed=seed, threads=threads),
            x_fit,
            y_fit.astype(np.float64),
            rounds,
        )
        return cls(booster, Isotonic.fit(_predict(booster, x_cal), y_cal))

    def raw(self, x: FloatArray) -> FloatArray:
        return _predict(self.booster, x)

    def p_up(self, x: FloatArray) -> FloatArray:
        return np.clip(self.isotonic(self.raw(x)), P_MIN, P_MAX)


def conformal_offset(lo: FloatArray, hi: FloatArray, r: FloatArray, alpha: float) -> float:
    """Poprawka CQR: k-ta najmniejsza wartość E_i = max(lo_i − r_i, r_i − hi_i),
    k = ⌈(1 − α)(n + 1)⌉ (gwarancja pokrycia ≥ 1 − α dla danych wymiennych)."""
    scores = np.sort(np.maximum(lo - r, r - hi))
    n = scores.shape[0]
    k = math.ceil((1.0 - alpha) * (n + 1))
    if k > n:
        raise ValueError(f"za mało wierszy kalibracji ({n}) dla α = {alpha}")
    return float(scores[k - 1])


@dataclass(frozen=True, slots=True)
class QuantileModel:
    boosters: tuple[lgb.Booster, ...]  # w kolejności QUANTILE_LEVELS
    offsets: Mapping[str, float]  # poprawka CQR przedziału, klucz "q25-q75" itd.

    @classmethod
    def fit(  # noqa: PLR0913 (dane uczenia i kalibracji)
        cls,
        x_fit: FloatArray,
        r_fit: FloatArray,
        x_cal: FloatArray,
        r_cal: FloatArray,
        tuned: Params,
        *,
        seed: int,
        threads: int,
        rounds: int = NUM_BOOST_ROUND,
    ) -> QuantileModel:
        boosters = tuple(
            _train(
                lgb_params("quantile", tuned, seed=seed, threads=threads, alpha=level),
                x_fit,
                r_fit,
                rounds,
            )
            for level in QUANTILE_LEVELS
        )
        raw_cal = np.column_stack([_predict(b, x_cal) for b in boosters])
        offsets: dict[str, float] = {}
        for lo_level, hi_level in INTERVALS:
            lo = raw_cal[:, QUANTILE_LEVELS.index(lo_level)]
            hi = raw_cal[:, QUANTILE_LEVELS.index(hi_level)]
            alpha = 1.0 - (hi_level - lo_level)
            offsets[interval_key(lo_level, hi_level)] = conformal_offset(lo, hi, r_cal, alpha)
        return cls(boosters, offsets)

    def raw(self, x: FloatArray) -> FloatArray:
        return np.column_stack([_predict(b, x) for b in self.boosters])

    def predict(self, x: FloatArray) -> FloatArray:
        """Kwantyle po CQR i porządkowaniu (n × 7, kolumny jak `QUANTILE_LEVELS`)."""
        return adjust(self.raw(x), self.offsets)


def interval_key(lo: float, hi: float) -> str:
    return f"{level_key(lo)}-{level_key(hi)}"


def adjust(raw: FloatArray, offsets: Mapping[str, float]) -> FloatArray:
    out = raw.copy()
    for lo_level, hi_level in INTERVALS:
        q = offsets[interval_key(lo_level, hi_level)]
        out[:, QUANTILE_LEVELS.index(lo_level)] -= q
        out[:, QUANTILE_LEVELS.index(hi_level)] += q
    return np.sort(out, axis=1)


def columns(levels: Sequence[float]) -> list[int]:
    return [QUANTILE_LEVELS.index(level) for level in levels]
