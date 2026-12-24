"""Detektor reżimu: nazwy z definicji, dokładne progi, brak zaglądania w przyszłość."""

from __future__ import annotations

import math
from dataclasses import replace
from decimal import Decimal

import numpy as np
import pytest

from goatcash.brain._impl import regime as rg
from goatcash.brain._impl.decision import ALLOWED_REGIMES, REGIME_NAMES, SURE_REGIME, Regime

HOUR = rg.HOUR_MS
NOW = 100_000 * HOUR
USUAL = 0.04
WEEK = USUAL * math.sqrt(7)  # zwykły tydzień: 10,6%
D = Decimal


def market(
    day: float, *, vol: float = USUAL, funding: float = 0.0001, hours: int = 721
) -> rg.Observations:
    """Rynek, w którym każda doba daje `day`, a zmienność jest zwykła."""
    values = np.tile([day, math.log(vol), funding], (hours, 1))
    return rg.Observations(values, np.ones(hours, dtype=bool), NOW)


def last(obs: rg.Observations, hours: int = 1, **change: float) -> rg.Observations:
    """Ostatnie `hours` godzin z innym trendem, zmiennością albo fundingiem."""
    values = obs.values.copy()
    for key, value in change.items():
        values[-hours:, rg.FEATURES.index(key)] = value
    return replace(obs, values=values)


def name(obs: rg.Observations) -> str | None:
    got = rg.current_regime(obs)
    return None if got is None else got.name


@pytest.mark.parametrize(
    ("obs", "want"),
    [
        (market(1.01 * WEEK / 7), "calm_up"),
        (market(0.99 * WEEK / 7), "range"),
        (market(0.0), "range"),
        (market(-0.99 * WEEK / 7), "range"),
        (market(-1.01 * WEEK / 7), "down"),
        (market(1.01 * WEEK / 7, funding=0.0002), "hot_up"),
        (market(1.01 * WEEK / 7, funding=0.000199), "calm_up"),
        (last(market(1.01 * WEEK / 7), volatility=math.log(1.501 * USUAL)), "hot_up"),
        (last(market(1.01 * WEEK / 7), volatility=math.log(1.499 * USUAL)), "calm_up"),
        (market(-1.01 * WEEK / 7, funding=0.001), "down"),
        (last(market(0.02), trend=rg.PANIC_TREND), "panic"),
        (last(market(0.02), trend=rg.PANIC_TREND + 1e-9), None),
        (last(market(-0.03), trend=rg.PANIC_TREND + 1e-9), "down"),
        (market(1.01 * WEEK / 7, funding=math.nan), None),
        (market(0.0, funding=math.nan), "range"),
    ],
)
def test_names_follow_the_definition(obs: rg.Observations, want: str | None) -> None:
    assert name(obs) == want


def test_the_week_is_the_sum_of_seven_days() -> None:
    """Liczy się siedem pełnych dób o tej samej porze, a nie godziny między nimi."""
    obs = market(0.0)
    values = obs.values.copy()
    values[-1 - 24 * np.arange(7), 0] = [0.0, 0.02, 0.03, 0.01, 0.02, 0.01, 0.02]  # razem 0,11
    assert name(replace(obs, values=values)) == "calm_up"
    values[-1 - 24 * 6, 0] = 0.015  # razem 0,105, mniej niż 0,1058
    assert name(replace(obs, values=values)) == "range"
    values[-1 - 24 * 7, 0] = 1.0  # ósma doba się nie liczy
    assert name(replace(obs, values=values)) == "range"


def test_a_day_against_the_week_gives_no_name() -> None:
    up, down = market(0.03), market(-0.03)
    assert name(last(up, trend=-0.0399)) == "calm_up"
    assert name(last(up, trend=-0.0401)) is None
    assert name(last(down, trend=0.0399)) == "down"
    assert name(last(down, trend=0.0401)) is None
    side = market(0.0)
    assert name(last(side, trend=0.0799)) == "range"
    assert name(last(side, trend=0.0801)) is None
    assert name(last(side, trend=rg.CALM_FLOOR + 1e-9)) == "range"
    assert name(last(side, trend=rg.CALM_FLOOR)) is None
    assert name(last(side, volatility=math.log(1.499 * USUAL))) == "range"
    assert name(last(side, volatility=math.log(1.501 * USUAL))) is None
    # miarą doby jest zwykły dzień, a nie bieżąca zmienność
    assert name(last(up, trend=-0.0401, volatility=math.log(0.08))) is None


def test_a_five_percent_day_never_allows_a_buy() -> None:
    """Na dzikim rynku zwykły dzień to 10%, a i tak po −5% nie ma nazwy dopuszczającej kupno."""
    for week in (0.05, 0.0):
        wild = market(week, vol=0.1)
        assert name(last(wild, trend=-0.0512)) in {"calm_up", "range"}
        assert name(last(wild, trend=-0.0514)) is None


def test_no_name_for_a_day_after_a_crash() -> None:
    obs = market(0.0)
    values = obs.values.copy()
    values[-24, 0] = -0.09
    assert name(replace(obs, values=values)) is None
    values = obs.values.copy()
    values[-25, 0] = -0.09
    assert name(replace(obs, values=values)) == "range"


def test_match_is_the_share_of_the_last_day() -> None:
    """Zmiana nazwy przed trzema godzinami: 3 z 24 godzin, czyli stan niepewny."""
    got = rg.current_regime(last(market(0.03), 3, funding=0.0005))
    assert got is not None
    assert got == Regime("hot_up", D("0.125"), NOW, rg.VERSION)
    assert got.match < SURE_REGIME
    long = rg.current_regime(last(market(0.03), 22, funding=0.0005))
    assert long is not None
    assert long.match == D("0.9166")
    assert long.match >= SURE_REGIME
    steady = rg.current_regime(last(market(0.03), 500, funding=0.0005))
    assert steady is not None
    assert steady.match == 1


def test_the_usual_day_is_a_median_and_needs_twenty_days() -> None:
    obs = market(0.0)
    wild = last(obs, 300, volatility=math.log(0.11))  # 300 z 720 godzin nie zmienia mediany
    assert rg.usual_day(wild) == pytest.approx(USUAL)
    seen = obs.mask.copy()
    seen[: 721 - 480] = False
    assert name(replace(obs, mask=seen)) == "range"
    junk = obs.values.copy()
    junk[: 721 - 480, 1] = 50.0  # godziny bez obserwacji nie wchodzą do mediany
    assert rg.usual_day(replace(obs, values=junk, mask=seen)) == pytest.approx(USUAL)
    seen[: 721 - 479] = False
    assert name(replace(obs, mask=seen)) is None
    old = obs.values.copy()
    old[0, 1] = 50.0  # godzina sprzed 30 dni się nie liczy
    assert rg.usual_day(replace(obs, values=old)) == pytest.approx(USUAL)


def test_crash_is_panic_from_the_first_hour_without_history() -> None:
    got = rg.current_regime(last(market(0.03, hours=30), trend=-0.09, volatility=math.log(0.3)))
    assert got == Regime("panic", D(1), NOW, rg.VERSION)


def test_missing_data_means_unknown() -> None:
    obs = market(0.0)
    empty = rg.Observations(np.zeros((0, 3)), np.zeros(0, dtype=bool), NOW)
    assert name(empty) is None
    for hour in (1, 1 + 24 * 6):  # ostatnia godzina i najstarsza doba tygodnia
        seen = obs.mask.copy()
        seen[-hour] = False
        assert name(replace(obs, mask=seen)) is None
    seen = obs.mask.copy()
    seen[-2] = False  # brak innej godziny obniża tylko pewność
    got = rg.current_regime(replace(obs, mask=seen))
    assert got is not None
    assert got.match == D("0.9583")


def test_reads_only_the_live_window() -> None:
    """Dłuższa historia nie zmienia odczytu: pomiar i pętla na żywo mówią to samo."""
    rng = np.random.default_rng(4)
    n = 1500
    values = np.column_stack(
        [rng.normal(0.01, 0.03, n), rng.normal(-3.2, 0.3, n), rng.normal(0.00015, 0.0001, n)]
    )
    seen = rng.random(n) > 0.001
    found = 0
    for t in range(800, n):
        full = rg.Observations(values[:t], seen[:t], NOW)
        part = rg.Observations(values[t - 721 : t], seen[t - 721 : t], NOW)
        got = rg.current_regime(full)
        assert got == rg.current_regime(part)
        found += got is not None
    assert found > 300


# --- obserwacje ---------------------------------------------------------------------------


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
    returns = np.median(np.diff(np.log(closes[t - 24 : t + 1]), axis=0), axis=1)
    expected = (
        np.median(np.log(closes[t] / closes[t - 24])),
        np.log(np.sqrt((returns**2).sum())),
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
        np.testing.assert_allclose(obs[30, :2], others[:2], rtol=1e-12)
    closes[20, 1] = 0.0  # cena zerowa = brak ceny
    assert not seen_at(closes, funding)[1][30]
    closes, funding = prices(40, 6)
    funding[30, :2] = np.nan  # brak fundingu zostawia ceny
    obs, seen = seen_at(closes, funding)
    assert seen[30]
    assert np.isnan(obs[30, 2])
    assert np.isfinite(obs[31]).all()
    closes[:, :5] = 5.0  # większość coinów stoi: zmienności rynku nie ma
    assert not seen_at(closes, funding)[1][31]


def test_observation_needs_most_of_the_listed_market() -> None:
    closes, funding = prices(800, 20)
    closes[770, :4] = np.nan
    assert seen_at(closes, funding)[1][780]  # 16 z 20
    closes[770, 4] = np.nan
    assert not seen_at(closes, funding)[1][780]
    closes[:, :5] = np.nan  # coin bez notowań od 30 dni nie należy do rynku
    closes[59, :5] = 100.0
    seen = seen_at(closes, funding)[1]
    assert not seen[778]
    assert seen[779]


def test_names_match_decision_engine() -> None:
    assert {*rg.NAMES, "panic"} == set(REGIME_NAMES)
    assert set().union(*ALLOWED_REGIMES.values()) <= set(rg.NAMES)  # w panice nic nowego
