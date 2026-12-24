"""Detektor reżimu: zgodność z ukrytym modelem, prawdziwe nazwy, brak zaglądania w przyszłość."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from decimal import Decimal
from itertools import permutations
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from goatcash.agents.api import GaussianHMM
from goatcash.brain._impl import regime as rg
from goatcash.brain._impl.decision import ALLOWED_REGIMES, REGIME_NAMES

IntArray = npt.NDArray[np.int64]
Fitted = tuple[rg.RegimeModel, rg.Observations, IntArray]
HOUR = rg.HOUR_MS
TRAINED = 100_000 * HOUR
NOW = TRAINED + 24 * HOUR
# średnie stanów w jednostkach surowych (trend, ln zmienności, korelacja, funding);
# kolejność inna niż NAMES, żeby nazwa nie wynikała z numeru stanu
RAW = {
    "panic": (-0.110, math.log(0.110), 0.85, -0.00030),
    "range": (0.001, math.log(0.018), 0.35, 0.00005),
    "hot_up": (0.060, math.log(0.065), 0.50, 0.00060),
    "down": (-0.030, math.log(0.040), 0.65, 0.00000),
    "calm_up": (0.022, math.log(0.025), 0.45, 0.00012),
}
ORDER = tuple(RAW)
SIGMA = np.array([0.004, 0.12, 0.04, 0.00004])


def path(days: int, rng: np.random.Generator, stay: float = 0.92) -> IntArray:
    """Stan na każdą godzinę; zmienia się najwyżej raz na dobę."""
    states = np.empty(days, dtype=np.int64)
    states[0] = rng.integers(0, 5)
    for d in range(1, days):
        states[d] = states[d - 1] if rng.random() < stay else rng.integers(0, 5)
    return np.repeat(states, 24)


def hidden(days: int, seed: int, end_ms: int = TRAINED) -> tuple[rg.Observations, IntArray]:
    """Obserwacje godzinowe z ukrytego modelu pięciu stanów."""
    rng = np.random.default_rng(seed)
    states = path(days, rng)
    means = np.array([RAW[n] for n in ORDER])
    values = means[states] + rng.normal(size=(days * 24, 4)) * SIGMA
    return rg.Observations(values, np.ones(days * 24, dtype=bool), end_ms), states


def steady(point: Any, days: int = 31, end_ms: int = NOW) -> rg.Observations:
    """Ta sama obserwacja przez cały czas."""
    values = np.tile(np.array(point, dtype=np.float64), (days * 24, 1))
    return rg.Observations(values, np.ones(len(values), dtype=bool), end_ms)


def then(obs: rg.Observations, point: Any, hours: int = 1) -> rg.Observations:
    """Ostatnie `hours` godzin zamienione na `point`."""
    values = obs.values.copy()
    values[-hours:] = np.array(point)
    return replace(obs, values=values)


@pytest.fixture(scope="module")
def fitted() -> Fitted:
    obs, states = hidden(900, 7)
    return rg.fit_regimes(obs), obs, states


def test_states_are_separated_by_two_sigma() -> None:
    """Założenie bramki G21a: każda para stanów różni się o ≥ 2σ co najmniej jedną cechą."""
    means = np.array([RAW[n] for n in ORDER]) / SIGMA
    for i in range(5):
        for j in range(i):
            assert np.max(np.abs(means[i] - means[j])) >= 2


def test_recovers_hidden_states_on_unseen_data(fitted: Fitted) -> None:
    model, *_ = fitted
    days = 120
    obs, states = hidden(days, 99)
    panic = np.array([rg.is_panic(v) for v in obs.values])
    assert panic.tolist() == (states == ORDER.index("panic")).tolist()
    shape = (days, 24)
    probs = model.hmm.filter_batch(
        model.scaled(obs.values).reshape(*shape, 4), ~panic.reshape(shape), model.hmm.stationary()
    )
    found = np.where(panic, 4, np.argmax(probs, axis=2).reshape(-1))
    table = np.zeros((5, 5))
    np.add.at(table, (found, states), 1)
    # najlepsze przypisanie ze 120 możliwych (to samo co metoda węgierska z karty G21a)
    best = max(permutations(range(5)), key=lambda p: sum(table[i, j] for i, j in enumerate(p)))
    assert sum(table[i, j] for i, j in enumerate(best)) / len(states) >= 0.90
    # najlepsze przypisanie zgadza się z nazwami, a nie tylko z numerami
    assert [ORDER[j] for j in best] == [*rg.NAMES, "panic"]


def test_reading_follows_the_hidden_states(fitted: Fitted) -> None:
    """Cały odczyt, z uśrednianiem: poza pierwszymi godzinami po zmianie trafia prawie zawsze."""
    model, *_ = fitted
    obs, states = hidden(90, 5, NOW + 90 * 24 * HOUR)
    good, total = 0, 0
    for t in range(31 * 24, 90 * 24, 7):
        got = rg.current_regime(model, rg.Observations(obs.values[: t + 1], obs.mask[: t + 1], NOW))
        if states[t] == states[t - rg.SMOOTH]:
            total += 1
            good += int(got is not None and got.name == ORDER[int(states[t])])
    assert good / total > 0.95


def test_current_regime_names_each_state(fitted: Fitted) -> None:
    model, *_ = fitted
    for name, mean in RAW.items():
        got = rg.current_regime(model, steady(mean))
        assert got is not None
        assert (got.name, got.known_ms, got.model) == (name, NOW, model.model_id)
        assert Decimal("0.9") < got.match <= 1


# --- nazwa ma mówić prawdę ----------------------------------------------------------------


@pytest.mark.parametrize(
    "crash",
    [
        (-0.12, math.log(0.12), 0.93, 0.0005),  # funding jeszcze dodatni
        (-0.20, math.log(0.20), 0.95, 0.0006),
        (-0.40, math.log(0.45), 0.97, -0.0005),
        (rg.PANIC_TREND, math.log(0.05), 0.85, 0.0001),
    ],
)
@pytest.mark.parametrize("before", ["calm_up", "hot_up", "range", "down"])
def test_crash_is_panic_from_the_first_hour(
    fitted: Fitted, crash: tuple[float, ...], before: str
) -> None:
    model, *_ = fitted
    got = rg.current_regime(model, then(steady(RAW[before]), crash))
    assert got is not None
    assert (got.name, got.match) == ("panic", 1)


def test_panic_is_known_even_when_the_model_is_old(fitted: Fitted) -> None:
    model, *_ = fitted
    edge = TRAINED + rg.MAX_MODEL_AGE_MS
    assert rg.current_regime(model, steady(RAW["range"], end_ms=edge)) is not None
    assert rg.current_regime(model, steady(RAW["range"], end_ms=edge + 1)) is None
    got = rg.current_regime(model, steady(RAW["panic"], end_ms=edge + 1))
    assert got is not None
    assert got.name == "panic"


@pytest.mark.parametrize(
    ("before", "last_day"),
    [
        ("calm_up", (rg.UP_FLOOR, math.log(0.03), 0.5, 0.00012)),
        ("calm_up", (-0.03, math.log(0.037), 0.6, 0.0001)),  # recenzja R7
        ("hot_up", (-0.06, math.log(0.065), 0.5, 0.0006)),
        ("range", (rg.FLAT_BAND, math.log(0.018), 0.35, 0.00005)),
        ("range", (-rg.FLAT_BAND, math.log(0.018), 0.35, 0.00005)),
        ("down", (rg.DOWN_CEILING, math.log(0.04), 0.65, 0.0)),
        ("hot_up", (0.25, math.log(0.15), 0.9, 0.0005)),  # skok bez spadku
        ("hot_up", (0.06, rg.WILD_VOLATILITY, 0.5, 0.0006)),
    ],
)
def test_last_day_that_contradicts_the_name_gives_no_reading(
    fitted: Fitted,
    before: str,
    last_day: tuple[float, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model, *_ = fitted
    monkeypatch.setattr(rg, "MAX_DISTANCE", math.inf)  # ma wystarczyć sama kontrola nazwy
    # jedna godzina, więc średnia z sześciu nadal wskazuje poprzedni stan
    assert rg.current_regime(model, then(steady(RAW[before]), last_day)) is None


def test_contradiction_limits_are_exact() -> None:
    quiet = math.log(0.03)
    for name, trend, wrong in (
        ("calm_up", rg.UP_FLOOR, -1e-9),
        ("hot_up", rg.UP_FLOOR, -1e-9),
        ("down", rg.DOWN_CEILING, 1e-9),
        ("range", rg.FLAT_BAND, 1e-9),
        ("range", -rg.FLAT_BAND, -1e-9),
    ):
        contradicts: Any = rg._contradicts  # pyright: ignore[reportPrivateUsage]
        assert contradicts(name, np.array([trend + wrong, quiet, 0.5, 0.0]))
        assert not contradicts(name, np.array([trend - 100 * wrong, quiet, 0.5, 0.0]))
        wild = np.array([0.0, rg.WILD_VOLATILITY, 0.5, 0.0])
        assert contradicts(name, wild)


def _means(**change: tuple[float, float, float, float]) -> rg.FloatArray:
    return np.array([(RAW | change)[n] for n in rg.NAMES])


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ({"calm_up": (0.002, math.log(0.025), 0.45, 0.00012)}, "wzrosty"),
        ({"hot_up": (0.002, math.log(0.065), 0.5, 0.0006)}, "wzrosty"),
        ({"down": (-0.004, math.log(0.04), 0.65, 0.0)}, "spadek ma"),
        ({"range": (-0.015, math.log(0.018), 0.35, 0.00005)}, "stoi w miejscu"),
        (
            {"range": (0.0069, math.log(0.018), 0.35, 0.0), "calm_up": (0.005, -3.6, 0.4, 0.0001)},
            "stoi",
        ),
        ({"range": (0.001, math.log(0.09), 0.35, 0.00005)}, "mniejsze wahania niż spadek"),
        ({"range": (0.001, math.log(0.05), 0.35, 0.00005)}, "mniejsze wahania niż spadek"),
        (
            {
                "range": (0.001, math.log(0.05), 0.35, 0.00005),
                "down": (-0.03, math.log(0.06), 0.65, 0.0),
                "hot_up": (0.06, math.log(0.045), 0.5, 0.0006),
            },
            "mniejsze wahania niż spadek",
        ),
        ({"calm_up": (0.022, math.log(0.12), 0.45, 0.00012)}, "spokojny wzrost ma mniejsze"),
        ({"hot_up": (0.060, math.log(0.065), 0.5, 0.0001)}, "wyższy funding"),
    ],
)
def test_each_name_rule_refuses_a_false_name(
    change: dict[str, tuple[float, float, float, float]], rule: str
) -> None:
    check: Any = rg._check_names  # pyright: ignore[reportPrivateUsage]
    check(_means())
    with pytest.raises(rg.RegimeError, match=rule):
        check(_means(**change))


def test_match_drops_between_states(fitted: Fitted) -> None:
    """Obserwacja w połowie drogi między stanami pasuje gorzej niż w środku stanu."""
    model, *_ = fitted
    a, b = rg.NAMES.index("range"), rg.NAMES.index("calm_up")
    middle = (model.hmm.means[a] + model.hmm.means[b]) / 2 * model.scale + model.mean
    probs = model.hmm.filter(
        np.tile(model.scaled(middle), (rg.STEPS, 1)),
        np.ones(rg.STEPS, dtype=bool),
        model.hmm.stationary(),
    )
    smoothed: Any = rg._smoothed(model, steady(middle))  # pyright: ignore[reportPrivateUsage]
    np.testing.assert_allclose(smoothed, probs[-1], atol=1e-12)
    assert max(smoothed) < 0.999


def test_reading_is_the_mean_of_the_last_hours(fitted: Fitted) -> None:
    """Jedna godzina zmiany nie przestawia nazwy, sześć już tak; dopasowanie w dół do 4 miejsc."""
    model, *_ = fitted
    base = steady(RAW["range"])
    # tuż obok stanu „range”, ale już po stronie „calm_up”
    near = np.array(RAW["calm_up"])
    names: list[str | None] = []
    for hours in range(1, 7):
        got = rg.current_regime(model, then(base, near, hours))
        names.append(None if got is None else got.name)
        if got is not None and hours == 6:
            assert got.match.as_tuple().exponent == -4
    assert names[-1] == "calm_up"
    assert "calm_up" not in names[:2]


@pytest.mark.parametrize(
    "strange",
    [
        (0.001, math.log(0.018), -0.9, 0.00005),
        (0.001, math.log(0.0005), 0.35, 0.00005),  # rynek zamarł
    ],
)
def test_unusual_last_hour_gives_no_reading(fitted: Fitted, strange: tuple[float, ...]) -> None:
    """Nazwa się zgadza, ale takiej doby model nigdy nie widział."""
    model, *_ = fitted
    assert rg.current_regime(model, then(steady(RAW["range"]), strange)) is None


def test_missing_and_panic_hours_do_not_count(fitted: Fitted) -> None:
    """Średnia bierze tylko godziny z obserwacją bez paniki."""
    model, *_ = fitted
    fresh = then(steady(RAW["range"]), RAW["calm_up"])
    mask = fresh.mask.copy()
    mask[-rg.SMOOTH : -1] = False
    panic = fresh.values.copy()
    panic[-rg.SMOOTH : -1] = RAW["panic"]
    for obs in (replace(fresh, mask=mask), replace(fresh, values=panic)):
        got = rg.current_regime(model, obs)
        assert got is not None
        assert got.name == "calm_up"


def test_past_panic_days_do_not_enter_the_filter(fitted: Fitted) -> None:
    model, *_ = fitted
    obs, _ = hidden(31, 5, NOW)
    values = (
        np.tile(np.array(RAW["down"]), (31 * 24, 1)) + (obs.values - obs.values.mean(axis=0)) / 50
    )
    days = len(values) - 24 * np.arange(1, 6)
    for lag in range(1, rg.SMOOTH + 1):
        values[days - lag] = RAW["panic"]
    mask = obs.mask.copy()
    for lag in range(1, rg.SMOOTH + 1):
        mask[days - lag] = False
    smoothed: Any = rg._smoothed  # pyright: ignore[reportPrivateUsage]
    seen = smoothed(model, rg.Observations(values, obs.mask, NOW))
    without = smoothed(model, rg.Observations(values, mask, NOW))
    np.testing.assert_array_equal(seen, without)


def test_one_wild_value_is_cut(fitted: Fitted) -> None:
    model, *_ = fitted
    wild = model.scaled(np.array([[9.0, -99.0, 0.5, 1.0]]))
    assert np.max(np.abs(wild)) == rg.CLIP


def test_unknown_when_data_missing(fitted: Fitted) -> None:
    model, *_ = fitted
    base = steady(RAW["down"])
    last = base.mask.copy()
    last[-1] = False
    assert rg.current_regime(model, replace(base, mask=last)) is None
    days = np.arange(len(base.mask) - 1, -1, -24)
    for observed, known in ((rg.MIN_OBSERVED, True), (rg.MIN_OBSERVED - 1, False)):
        mask = np.zeros(len(base.mask), dtype=bool)
        mask[days[:observed]] = True
        assert (rg.current_regime(model, replace(base, mask=mask)) is not None) is known
    # dni starsze niż okno filtru nie liczą się do minimum
    early = steady(RAW["down"], 50)
    mask = early.mask.copy()
    mask[np.arange(len(mask) - 1, -1, -24)[5:25]] = False
    assert rg.current_regime(model, replace(early, mask=mask)) is None
    empty = rg.Observations(base.values[:0], base.mask[:0], NOW)
    assert rg.current_regime(model, empty) is None


def test_reads_only_the_filter_window(fitted: Fitted) -> None:
    model, *_ = fitted
    obs, _ = hidden(40, 5, NOW)
    base = rg.current_regime(model, obs)
    changed = obs.values.copy()
    changed[: 40 * 24 - (rg.STEPS - 1) * 24 - rg.SMOOTH] = 9.0
    assert rg.current_regime(model, replace(obs, values=changed)) == base


def test_model_from_the_future_is_refused(fitted: Fitted) -> None:
    model, obs, _ = fitted
    assert model.trained_to_ms == obs.end_ms == TRAINED
    rg.current_regime(model, obs)
    with pytest.raises(rg.RegimeError, match="późniejszych"):
        rg.current_regime(model, replace(obs, end_ms=TRAINED - 1))


# --- plik modelu --------------------------------------------------------------------------


def test_model_round_trip(fitted: Fitted) -> None:
    model, obs, _ = fitted
    again = rg.RegimeModel.from_json(model.to_json())
    assert again.to_json() == model.to_json()
    assert again.model_id == model.model_id
    assert model.model_id.startswith(f"{rg.VERSION}-")
    assert rg.current_regime(again, obs) == rg.current_regime(model, obs)


def _with_new_id(doc: dict[str, Any]) -> str:
    """Zmieniony model z poprawnie przeliczonym skrótem: mają zadziałać pozostałe kontrole."""
    m = doc["model"]
    arrays = {k: np.array(m[k]) for k in ("startprob", "transmat", "means", "covars")}
    hmm = GaussianHMM(**arrays)
    model = rg.RegimeModel(hmm, np.array(m["mean"]), np.array(m["scale"]), m["trained_to_ms"])
    return json.dumps(doc | {"id": model.model_id})


def test_damaged_or_changed_model_is_refused(fitted: Fitted) -> None:
    text = fitted[0].to_json()

    def change(**fields: Any) -> dict[str, Any]:
        doc = json.loads(text)
        doc["model"] |= fields
        return doc

    raw = json.loads(text)["model"]
    tiny, negative, skewed = (np.array(raw["covars"]) for _ in range(3))
    tiny[3] *= 1e-6
    negative[3] = -np.eye(4)
    skewed[3][0][1] += 0.5
    structural = [
        change(means=[raw["means"][i] for i in (3, 1, 2, 0)]),  # „spokojny wzrost” = spadek
        change(covars=tiny.tolist()),
        change(covars=negative.tolist()),
        change(covars=skewed.tolist()),
        change(scale=[1.0, 1.0, 0.0, 1.0]),
        change(startprob=[0.5, 0.1, 0.1, 0.1]),
        change(startprob=[1.5, -0.5, 0.0, 0.0]),
        change(trained_to_ms=-5),
        change(trained_to_ms=0),
        change(trained_to_ms="7"),
        change(trained_to_ms=True),
    ]
    for doc in structural:
        with pytest.raises(rg.RegimeError):
            rg.RegimeModel.from_json(_with_new_id(doc))
    # przestawione kowariancje i przejścia przechodzą kontrole kształtu: łapie je skrót
    swapped = change(covars=raw["covars"][::-1], transmat=raw["transmat"][::-1])
    with pytest.raises(rg.RegimeError, match="skrót"):
        rg.RegimeModel.from_json(json.dumps(swapped))
    with pytest.raises(rg.RegimeError, match="skrót"):
        rg.RegimeModel.from_json(json.dumps(change(trained_to_ms=TRAINED - HOUR)))
    missing = json.loads(text)
    del missing["model"]["covars"]
    for bad in (
        json.dumps(missing),
        json.dumps(change(version="rg-1")),
        json.dumps(change(names=list(reversed(rg.NAMES)))),
        json.dumps(change(mean=[0.0, 0.0, 0.0])),
        json.dumps(change(mean=[0.0, 0.0, 0.0, None])),
        "[]",
        "null",
        "{",
        "{}",
        "[" * 200_000,
    ):
        with pytest.raises(rg.RegimeError):
            rg.RegimeModel.from_json(bad)


# --- uczenie ------------------------------------------------------------------------------


def test_market_without_falls_gets_no_false_names() -> None:
    """Rynek tylko rosnący: żaden stan nie może dostać nazwy „spadek”."""
    obs, _ = hidden(450, 11)
    obs.values[:, 0] = np.abs(obs.values[:, 0]) + 0.01
    with pytest.raises(rg.RegimeError, match="nie pasują do nazw"):
        rg.fit_regimes(obs, seeds=(0,), max_iter=30)


def test_rare_panic_does_not_block_training() -> None:
    """Panika przez 0,5% czasu: uczenie się udaje, a krach dalej jest rozpoznany."""
    obs, states = hidden(700, 21)
    rows = np.flatnonzero(states == ORDER.index("panic"))
    calm = np.array(RAW["range"]) + (obs.values[rows] - np.array(RAW["panic"]))
    kept = len(states) // 200
    obs.values[rows[kept:]] = calm[kept:]
    share = float(np.mean([rg.is_panic(v) for v in obs.values]))
    assert 0 < share < 0.006
    model = rg.fit_regimes(obs, seeds=(0, 1))
    got = rg.current_regime(model, then(steady(RAW["hot_up"]), RAW["panic"]))
    assert got is not None
    assert got.name == "panic"


def test_indistinguishable_states_are_refused(fitted: Fitted) -> None:
    """Dane z dwóch stanów: czterech nazw nie wolno wymyślić."""
    _, obs, states = fitted
    two = obs.values.copy()
    for name, like in (("calm_up", "range"), ("hot_up", "range")):
        rows = states == ORDER.index(name)
        two[rows] += np.array(RAW[like]) - np.array(RAW[name])
    with pytest.raises(rg.RegimeError):
        rg.fit_regimes(replace(obs, values=two), seeds=(0, 1))


def test_empty_or_twin_states_are_refused(fitted: Fitted) -> None:
    model, obs, _ = fitted
    seen = obs.mask & (obs.values[:, 0] > rg.PANIC_TREND)
    scaled = model.scaled(obs.values).reshape(-1, 24, 4)
    days = seen.reshape(-1, 24)
    rg.check_states(model.hmm, scaled, days)
    covars = model.hmm.covars.copy()
    covars[1] = covars[0] * 400  # stan 1 rozlany po całym zakresie stanu 0
    means = model.hmm.means.copy()
    means[1] = means[0] + 0.2 * np.sqrt(np.diag(covars[0]))
    twin = replace(model.hmm, means=means, covars=covars)
    with pytest.raises(rg.RegimeError, match="nie da się odróżnić"):
        rg.check_states(twin, scaled, days)
    far = model.hmm.means.copy()
    far[2] = 50.0
    with pytest.raises(rg.RegimeError, match="prawie nie występuje"):
        rg.check_states(replace(model.hmm, means=far), scaled, days)


def test_training_checks_the_states(fitted: Fitted, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object) -> None:
        raise rg.RegimeError("stany nie do odróżnienia")

    monkeypatch.setattr(rg, "check_states", refuse)
    with pytest.raises(rg.RegimeError, match="nie do odróżnienia"):
        rg.fit_regimes(fitted[1], seeds=(), max_iter=3)


def test_too_little_history_is_refused() -> None:
    obs, _ = hidden(rg.MIN_FIT_DAYS - 1, 1)
    with pytest.raises(rg.RegimeError, match="za mało historii"):
        rg.fit_regimes(obs)
    obs, _ = hidden(rg.MIN_FIT_DAYS + 30, 1)
    obs.values[:, 0] = np.maximum(obs.values[:, 0], -0.05)
    obs.mask[: 31 * 24] = False  # dni są, obserwacji brakuje
    with pytest.raises(rg.RegimeError, match="za mało historii"):
        rg.fit_regimes(obs)


def test_training_uses_the_newest_days_when_the_day_is_not_full(
    fitted: Fitted,
) -> None:
    """Niepełna doba odpada z początku historii, a ceny i maska zostają zgodne w czasie."""
    _, obs, _ = fitted
    head = np.full((5, 4), 7.0)
    longer = rg.Observations(
        np.vstack([head, obs.values]), np.concatenate([np.ones(5, dtype=bool), obs.mask]), TRAINED
    )
    a = rg.fit_regimes(longer, seeds=(), max_iter=3)
    b = rg.fit_regimes(obs, seeds=(), max_iter=3)
    assert a.model_id == b.model_id


def prices(hours: int, coins: int, seed: int = 0) -> tuple[rg.FloatArray, rg.FloatArray]:
    rng = np.random.default_rng(seed)
    common = rng.normal(0, 0.004, (hours, 1))
    logs = np.cumsum(common + rng.normal(0, 0.004, (hours, coins)), axis=0)
    return 100 * np.exp(logs), np.full((hours, coins), 0.0001) * rng.uniform(0.5, 2, coins)


def seen_at(closes: rg.FloatArray, funding: rg.FloatArray) -> tuple[rg.FloatArray, rg.BoolArray]:
    obs = rg.observations(closes, funding, 77 * HOUR)
    assert obs.end_ms == 77 * HOUR
    return obs.values, obs.mask


def test_observations_match_definition() -> None:
    closes, funding = prices(60, 7)
    obs, mask = seen_at(closes, funding)
    assert mask.tolist() == [False] * 24 + [True] * 36
    t = 41
    returns = np.diff(np.log(closes[t - 24 : t + 1]), axis=0)
    corr = np.corrcoef(returns.T)
    expected = (
        np.median(np.log(closes[t] / closes[t - 24])),
        np.log(np.median(np.sqrt((returns**2).sum(axis=0)))),
        np.mean(corr[np.triu_indices(7, 1)]),
        np.median(funding[t]),
    )
    np.testing.assert_allclose(obs[t], expected, rtol=1e-10)


def test_observations_never_look_ahead() -> None:
    closes, funding = prices(80, 6)
    full, seen = seen_at(closes, funding)
    closes2, funding2 = closes.copy(), funding.copy()
    closes2[51:], funding2[51:] = 1.0, 9.0
    part, seen2 = seen_at(closes2, funding2)
    np.testing.assert_array_equal(full[:51], part[:51])
    np.testing.assert_array_equal(seen[:51], seen2[:51])


def test_observation_needs_enough_complete_coins() -> None:
    closes, funding = prices(40, 6)
    for bad in (np.nan, 0.0, -1.0):
        closes[20, 0] = bad  # pięć pełnych coinów wystarcza
        obs, seen = seen_at(closes, funding)
        assert seen[30]
        others = seen_at(closes[:, 1:], funding[:, 1:])[0][30]
        np.testing.assert_allclose(obs[30, :3], others[:3], rtol=1e-12)
    still = closes.copy()
    still[:, 0] = 5.0  # coin bez ruchu nie psuje korelacji pozostałych
    assert seen_at(still, funding)[1][30]
    closes[20, 1] = 0.0  # cena zerowa = brak ceny
    seen = seen_at(closes, funding)[1]
    assert not seen[30]
    closes, funding = prices(40, 6)
    funding[30, :2] = np.nan
    assert not seen_at(closes, funding)[1][30]
    assert seen_at(closes, funding)[1][31]
    closes[:, :2] = 5.0  # coin bez ruchu nie ma korelacji
    assert not seen_at(closes, funding)[1][31]


def test_names_match_decision_engine() -> None:
    assert {*rg.NAMES, "panic"} == set(REGIME_NAMES)
    assert set().union(*ALLOWED_REGIMES.values()) <= set(rg.NAMES)  # w panice nic nowego
