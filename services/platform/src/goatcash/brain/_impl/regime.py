"""Detektor reżimu: jaki jest teraz rynek (Mózg AI, moduł 3, krok M4, BA2).

Cztery obserwacje całego rynku, liczone z zamkniętych godzin:
- trend: mediana po coinach log-zwrotu z 24 h,
- zmienność: ln mediany po coinach pierwiastka z sumy kwadratów zwrotów godzinowych z 24 h,
- korelacja: średnia korelacja par coinów na zwrotach godzinowych z 24 h,
- funding: mediana ostatnich znanych stawek.

**Panika to jawna reguła** (`is_panic`), a nie stan modelu: jest rzadka, więc model gubił ją albo
dawał jej nazwę innemu stanowi (recenzja, T1 i T4). Pozostałe cztery nazwy daje model ukrytych
stanów (HMM z `goatcash.agents.api`, ten sam co agent Reżim), uczony na godzinach bez paniki.

Kroki modelu są co 24 h (okna się nie nakładają), odczyt co godzinę: filtr idzie po godzinach
o tej samej porze dnia, wyłącznie wstecz, a wynik to średnia z ostatnich `SMOOTH` godzin.

Nazwa ma mówić prawdę, więc jest sprawdzana trzy razy: przy uczeniu i wczytaniu (`_check_names`:
średnie stanów z odstępem), przy odczycie (`_contradicts`: ostatnia doba nie może przeczyć nazwie)
i na końcu (obserwacja nie może leżeć daleko od stanu, który dostała). Gdy coś się nie zgadza,
wynikiem jest `RegimeError` przy uczeniu albo `None` przy odczycie, czyli brak nowych pozycji.

`Regime.match` mówi, jak dobrze stan pasuje do modelu. To nie jest prawdopodobieństwo trafienia:
model zakłada niezależne dni i rozkład normalny, więc liczba jest zawyżona (recenzja, T2).
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from itertools import permutations
from typing import Any, cast

import numpy as np
import numpy.typing as npt

from goatcash.agents.api import GaussianHMM, fit_hmm, permute
from goatcash.brain._impl.decision import Regime, RegimeName

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]

HOUR_MS = 3_600_000
DAY_HOURS = 24
STEPS = 30  # dni filtru
SMOOTH = 6  # ostatnie godziny, z których liczona jest średnia
MIN_OBSERVED = 20
MIN_COINS = 5
MIN_FIT_DAYS = 365
MAX_MODEL_AGE_MS = 45 * DAY_HOURS * HOUR_MS
MIN_SHARE = 0.03  # każdy stan ma co najmniej 3% godzin uczenia
MIN_VARIANCE = 1e-4  # najmniejszy rozrzut stanu w jednostkach standaryzowanych
MIN_SEPARATION = 1.0  # odległość dwóch stanów we wspólnych odchyleniach standardowych
SEEDS = tuple(range(8))  # EM łatwo utyka w gorszym rozwiązaniu, więc startów jest dużo
VERSION = "rg-2"

FEATURES = ("trend", "volatility", "correlation", "funding")
NAMES: tuple[RegimeName, ...] = ("calm_up", "hot_up", "range", "down")
# Wzorce w odchyleniach standardowych obserwacji; ustalone z definicji, nie dobrane na danych.
PROTOTYPES: FloatArray = np.array(
    [
        [0.6, -0.5, 0.0, 0.2],
        [1.3, 0.7, 0.0, 1.5],
        [0.0, -0.9, -0.4, 0.0],
        [-0.8, 0.3, 0.3, -0.3],
    ]
)

# Progi w jednostkach surowych, ustalone przed pomiarem na prawdziwej historii.
PANIC_TREND = math.log(0.92)  # mediana coinów straciła co najmniej 8% w dobę
WILD_VOLATILITY = math.log(0.12)  # przy takich wahaniach bez spadku żadna nazwa nie pasuje
CLIP = 5.0  # obserwacje przycięte do ±5 odchyleń: jeden skok nie przesądza o stanie
MAX_DISTANCE = 4.5  # odległość ostatniej obserwacji od stanu w jego odchyleniach
MIN_UP, MIN_DOWN, MAX_FLAT = 0.003, -0.005, 0.007  # średni zwrot dobowy stanu
# Zwrot ostatniej doby, przy którym nazwa byłaby nieprawdą (recenzja, R7).
UP_FLOOR, DOWN_CEILING, FLAT_BAND = -0.01, 0.01, 0.03


class RegimeError(ValueError):
    """Danych nie da się opisać nazwanymi stanami albo model jest uszkodzony."""


@dataclass(frozen=True, slots=True)
class Observations:
    """Kolejne godziny bez przerw; `end_ms` = koniec ostatniej. Czas idzie razem z danymi, więc
    starych obserwacji nie da się podać jako świeżych."""

    values: FloatArray  # (T, 4)
    mask: BoolArray  # (T,)
    end_ms: int


@dataclass(frozen=True, slots=True)
class RegimeModel:
    """Stany w kolejności `NAMES`, obserwacje standaryzowane średnią i skalą z uczenia."""

    hmm: GaussianHMM
    mean: FloatArray
    scale: FloatArray
    trained_to_ms: int

    def scaled(self, values: FloatArray) -> FloatArray:
        return np.clip((values - self.mean) / self.scale, -CLIP, CLIP)

    def _payload(self) -> str:
        h = self.hmm
        return json.dumps(
            {
                "version": VERSION,
                "names": list(NAMES),
                "features": list(FEATURES),
                "startprob": h.startprob.tolist(),
                "transmat": h.transmat.tolist(),
                "means": h.means.tolist(),
                "covars": h.covars.tolist(),
                "mean": self.mean.tolist(),
                "scale": self.scale.tolist(),
                "trained_to_ms": self.trained_to_ms,
            },
            sort_keys=True,
            allow_nan=False,
        )

    @property
    def model_id(self) -> str:
        """Wersja i skrót modelu; trafia do karty i dziennika razem z reżimem."""
        return f"{VERSION}-{hashlib.sha256(self._payload().encode()).hexdigest()[:12]}"

    def to_json(self) -> str:
        return json.dumps({"id": self.model_id, "model": json.loads(self._payload())})

    @classmethod
    def from_json(cls, text: str) -> RegimeModel:
        """Wczytaj i sprawdź: skrót, kształty, prawdopodobieństwa, kowariancje i nazwy stanów."""
        try:
            doc = cast(dict[str, Any], json.loads(text))
            model = cls._parse(cast(dict[str, Any], doc["model"]))
            if doc["id"] != model.model_id:
                raise RegimeError("model reżimu: skrót nie zgadza się z treścią")
        except RegimeError:
            raise
        except (ValueError, TypeError, LookupError, AttributeError, RecursionError) as exc:
            raise RegimeError(f"model reżimu uszkodzony: {type(exc).__name__}") from exc
        return model

    @classmethod
    def _parse(cls, raw: dict[str, Any]) -> RegimeModel:
        expected = (VERSION, list(NAMES), list(FEATURES))
        if (raw.get("version"), raw.get("names"), raw.get("features")) != expected:
            raise RegimeError("model reżimu w innej wersji, z innymi stanami albo cechami")
        trained_to: object = raw["trained_to_ms"]
        if type(trained_to) is not int or trained_to <= 0:
            raise RegimeError("model reżimu: zła chwila końca uczenia")
        s, d = len(NAMES), len(FEATURES)
        shapes = {
            "startprob": (s,),
            "transmat": (s, s),
            "means": (s, d),
            "covars": (s, d, d),
            "mean": (d,),
            "scale": (d,),
        }
        arrays: dict[str, FloatArray] = {}
        for key, shape in shapes.items():
            value = np.asarray(raw[key], dtype=np.float64)
            if value.shape != shape or not bool(np.all(np.isfinite(value))):
                raise RegimeError(f"model reżimu: złe pole {key}")
            arrays[key] = value
        hmm = GaussianHMM(
            arrays["startprob"], arrays["transmat"], arrays["means"], arrays["covars"]
        )
        model = cls(hmm, arrays["mean"], arrays["scale"], trained_to)
        check_model(model)
        return model


def check_model(model: RegimeModel) -> None:
    """Kontrole wspólne dla uczenia i wczytania."""
    h = model.hmm
    rows = np.vstack([h.startprob, h.transmat])
    if bool(np.any(rows < 0)) or not np.allclose(rows.sum(axis=1), 1.0):
        raise RegimeError("model reżimu: prawdopodobieństwa nie sumują się do 1")
    if bool(np.any(model.scale <= 0)):
        raise RegimeError("model reżimu: skala musi być dodatnia")
    for name, cov in zip(NAMES, h.covars, strict=True):
        own: FloatArray = np.asarray(np.linalg.eigvalsh(cov), dtype=np.float64)
        if not np.allclose(cov, cov.T) or float(np.min(own)) < MIN_VARIANCE:
            raise RegimeError(f"model reżimu: zła kowariancja stanu „{name}”")
    _check_names(h.means * model.scale + model.mean)


def _correlation(returns: FloatArray) -> float:
    """Średnia korelacja par kolumn (24, C); kolumny bez ruchu nie mają korelacji."""
    centered = returns - returns.mean(axis=0)
    norm = np.sqrt(np.sum(centered**2, axis=0))
    unit = centered[:, norm > 0] / norm[norm > 0]
    n = int(unit.shape[1])
    if n < MIN_COINS:
        return math.nan
    # suma wszystkich korelacji = |Σ wektorów jednostkowych|²; przekątna to n jedynek
    total = float(np.sum(np.sum(unit, axis=1) ** 2))
    return (total - n) / (n * (n - 1))


def observations(closes: FloatArray, funding: FloatArray, end_ms: int) -> Observations:
    """Obserwacje rynku dla każdej godziny; `end_ms` = koniec ostatniej.

    `closes` i `funding` mają kształt (T, C): wiersze to kolejne godziny bez przerw (brak danych
    = NaN), kolumny to coiny. `funding[t]` to ostatnia stawka znana na końcu godziny t, więc
    rozliczenia co 8 h wywołujący przenosi do przodu. Wiersz t korzysta tylko z wierszy
    t−24..t. Coin wchodzi do godziny, gdy ma komplet 25 cen; poniżej `MIN_COINS` coinów albo
    stawek obserwacji nie ma.
    """
    if closes.ndim != 2 or closes.shape != funding.shape:  # noqa: PLR2004
        raise ValueError("ceny i funding w kształcie (godziny, coiny)")
    t_len = closes.shape[0]
    out = np.zeros((t_len, len(FEATURES)))
    mask = np.zeros(t_len, dtype=np.bool_)
    good = np.isfinite(closes) & (closes > 0)
    logs = np.log(np.where(good, closes, 1.0))
    for t in range(DAY_HOURS, t_len):
        rows = slice(t - DAY_HOURS, t + 1)
        full = np.all(good[rows], axis=0)
        rates = funding[t][np.isfinite(funding[t])]
        if int(np.sum(full)) < MIN_COINS or rates.size < MIN_COINS:
            continue
        window = logs[rows][:, full]
        returns = np.diff(window, axis=0)
        vol = float(np.median(np.sqrt(np.sum(returns**2, axis=0))))
        corr = _correlation(returns)
        if vol <= 0 or not math.isfinite(corr):
            continue
        out[t] = (
            float(np.median(window[-1] - window[0])),
            math.log(vol),
            corr,
            float(np.median(rates)),
        )
        mask[t] = True
    return Observations(out, mask, end_ms)


def is_panic(observation: FloatArray) -> bool:
    return float(observation[0]) <= PANIC_TREND


def _check_names(raw_means: FloatArray) -> None:
    """Czy nazwy mówią prawdę: średnie stanów w jednostkach surowych, kolejność `NAMES`."""
    calm, hot, flat, down = raw_means
    rules = {
        "wzrosty mają wyraźnie dodatni zwrot": min(calm[0], hot[0]) >= MIN_UP,
        "spadek ma wyraźnie ujemny zwrot": down[0] <= MIN_DOWN,
        "rynek boczny stoi w miejscu": (
            abs(flat[0]) <= MAX_FLAT and down[0] < flat[0] < min(calm[0], hot[0])
        ),
        "rynek boczny ma mniejsze wahania niż spadek i przegrzany wzrost": (
            flat[1] < min(down[1], hot[1])
        ),
        "spokojny wzrost ma mniejsze wahania niż przegrzany": calm[1] < hot[1],
        "przegrzany wzrost ma wyższy funding niż spokojny": hot[3] > calm[3],
    }
    broken = [name for name, ok in rules.items() if not bool(ok)]
    if broken:
        raise RegimeError("stany nie pasują do nazw: nie zachodzi „" + "”, „".join(broken) + "”")


def _contradicts(name: RegimeName, observation: FloatArray) -> bool:
    """Czy ostatnia doba przeczy nazwie stanu."""
    trend, volatility = float(observation[0]), float(observation[1])
    if volatility >= WILD_VOLATILITY:
        return True
    return {
        "calm_up": trend <= UP_FLOOR,
        "hot_up": trend <= UP_FLOOR,
        "range": abs(trend) >= FLAT_BAND,
        "down": trend >= DOWN_CEILING,
    }[name]


def name_order(means: FloatArray) -> list[int]:
    """Numer stanu dla każdej nazwy z `NAMES` (średnie w odchyleniach standardowych)."""
    if means.shape != PROTOTYPES.shape:
        raise RegimeError(f"potrzeba {len(NAMES)} stanów i {len(FEATURES)} cech")
    distance = np.sum((PROTOTYPES[:, None, :] - means[None, :, :]) ** 2, axis=2)
    # 4! = 24 przypisania: pełny przegląd daje to samo co metoda węgierska

    def cost(order: tuple[int, ...]) -> float:
        return sum(float(distance[i, j]) for i, j in enumerate(order))

    return list(min(permutations(range(len(NAMES))), key=cost))


def _distance(gap: FloatArray, covar: FloatArray) -> float:
    """Odległość Mahalanobisa."""
    solved: FloatArray = np.asarray(np.linalg.solve(covar, gap), dtype=np.float64)
    return math.sqrt(float(np.sum(gap * solved)))


def check_states(model: GaussianHMM, scaled: FloatArray, seen: BoolArray) -> None:
    """Prawdziwe stany: żaden prawie pusty i żadne dwa takie same."""
    found: npt.NDArray[np.int64] = np.argmax(model.filter_batch(scaled, seen), axis=2)[seen]
    share = np.bincount(found, minlength=model.n_states) / found.size
    for i, name in enumerate(NAMES):
        if share[i] < MIN_SHARE:
            raise RegimeError(f"stan „{name}” prawie nie występuje w historii: {share[i]:.2%}")
        for j in range(i):
            gap: FloatArray = np.asarray(model.means[i] - model.means[j], dtype=np.float64)
            common = np.asarray((model.covars[i] + model.covars[j]) / 2, dtype=np.float64)
            if _distance(gap, common) < MIN_SEPARATION:
                raise RegimeError(f"stanów „{name}” i „{NAMES[j]}” nie da się odróżnić")


def fit_regimes(
    obs: Observations, *, seeds: tuple[int, ...] = SEEDS, max_iter: int = 200
) -> RegimeModel:
    """Dopasowanie na godzinach bez paniki; koniec obserwacji to koniec wiedzy modelu."""
    days = obs.values.shape[0] // DAY_HOURS
    calm = obs.mask & (obs.values[:, 0] > PANIC_TREND)
    if int(np.sum(calm)) < MIN_FIT_DAYS * DAY_HOURS:
        raise RegimeError(f"za mało historii: potrzeba {MIN_FIT_DAYS} dni pełnych obserwacji")
    keep = days * DAY_HOURS
    daily = obs.values[-keep:].reshape(days, DAY_HOURS, len(FEATURES))
    seen = calm[-keep:].reshape(days, DAY_HOURS)
    points = daily[seen]
    mean: FloatArray = np.mean(points, axis=0)
    scale: FloatArray = np.std(points, axis=0)
    if bool(np.any(scale <= 0)):
        raise RegimeError("cecha bez zmienności w historii uczenia")
    scaled = np.where(seen[..., None], np.clip((daily - mean) / scale, -CLIP, CLIP), 0.0)
    result = fit_hmm(
        scaled, seen, len(NAMES), seeds=seeds, max_iter=max_iter, init_means=PROTOTYPES
    )
    hmm = permute(result.model, name_order(result.model.means))
    check_states(hmm, scaled, seen)
    model = RegimeModel(hmm, mean, scale, obs.end_ms)
    check_model(model)
    return model


def current_regime(model: RegimeModel, obs: Observations) -> Regime | None:
    """Reżim w ostatniej godzinie `obs` albo `None`, gdy nieznany.

    Panika nie wymaga modelu. Model uczony na danych późniejszych niż odczyt jest błędem
    (zaglądanie w przyszłość), a starszy niż `MAX_MODEL_AGE_MS` nic już nie mówi.
    """
    age = obs.end_ms - model.trained_to_ms
    if age < 0:
        raise RegimeError("model reżimu był uczony na danych późniejszych niż odczyt")
    if not obs.values.shape[0] or not bool(obs.mask[-1]):
        return None
    last = obs.values[-1]
    if is_panic(last):
        return Regime("panic", Decimal(1), obs.end_ms, model.model_id)
    if age > MAX_MODEL_AGE_MS:
        return None
    probs = _smoothed(model, obs)
    if probs is None:
        return None
    state = int(np.argmax(probs))
    name = NAMES[state]
    gap = (last - model.mean) / model.scale - model.hmm.means[state]
    if _contradicts(name, last) or _distance(gap, model.hmm.covars[state]) > MAX_DISTANCE:
        return None
    match = Decimal(repr(float(probs[state]))).quantize(Decimal("0.0001"), ROUND_FLOOR)
    return Regime(name, match, obs.end_ms, model.model_id)


def _smoothed(model: RegimeModel, obs: Observations) -> FloatArray | None:
    """Średnia odczytów z ostatnich `SMOOTH` godzin; każda godzina ma własny łańcuch dni."""
    readings: list[FloatArray] = []
    for lag in range(SMOOTH):
        rows = list(range(obs.values.shape[0] - 1 - lag, -1, -DAY_HOURS))[:STEPS][::-1]
        if not rows:
            continue
        # panika w przeszłości to dla modelu dzień bez obserwacji
        known = obs.mask[rows]
        seen = known & (obs.values[rows, 0] > PANIC_TREND)
        if int(np.sum(known)) < MIN_OBSERVED:
            if lag == 0:
                return None
            continue
        if not bool(seen[-1]):
            continue
        scaled = np.where(seen[:, None], model.scaled(obs.values[rows]), 0.0)
        readings.append(model.hmm.filter(scaled, seen, start=model.hmm.stationary())[-1])
    if not readings:
        return None
    probs: FloatArray = np.mean(np.array(readings), axis=0)
    return probs if bool(np.all(np.isfinite(probs))) else None
