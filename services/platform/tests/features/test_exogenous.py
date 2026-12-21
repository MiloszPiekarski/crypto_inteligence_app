"""Cechy `fs-1` spoza świec (E5-1): punktowo w czasie, wartości referencyjne, live = replay.

- brak zaglądania w przyszłość (Hypothesis, 300 losowych chwil): wartości z pełnych danych
  = wartości z danych obciętych do tego, co było dostępne (`available_ms ≤ t`) i, w replay,
  zobaczone (`seen_ms ≤ known_at`);
- wartości referencyjne liczone niezależnie (`statistics`): opóźnienie FRED (dzień D od D+2),
  zmiana w k dniach, z-score funding z 90 rozliczeń, zmiana OI w 24 h, zbyt stare dane =
  NaN ze statusem `missing_data`;
- cechy na żywo (`features_at`) = pełne przeliczenie (`recompute_history`) w tej samej chwili.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Sequence

from fs_helpers import BTC, ETH, T0, H, gbm_bars
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.features._impl.exogenous import (
    DAY_MS,
    EXO_NAMES,
    FS1_NAMES,
    ExoPoint,
    InMemoryExoSource,
    exo_values,
    fs1_version,
)
from goatcash.features.api import (
    InMemoryRefSource,
    MarketView,
    feature_set_version,
    features_at,
    recompute_history,
)

DAYS = 60
D0 = T0 - T0 % DAY_MS


def daily(key_lag: int, values: list[float], seen_delay: int = 0) -> list[ExoPoint]:
    return [
        ExoPoint(D0 + i * DAY_MS + key_lag, v, D0 + i * DAY_MS + key_lag + seen_delay)
        for i, v in enumerate(values)
    ]


def source(seen_delay: int = 0) -> InMemoryExoSource:
    fng = [float(20 + (i * 7) % 60) for i in range(DAYS)]
    lvl = [4.0 + 0.01 * i for i in range(DAYS)]
    pos = [1e9 * (1 + 0.01 * i) for i in range(DAYS)]
    funding = [
        ExoPoint(T0 + k * 8 * H, 0.0001 * math.sin(k / 5), T0 + k * 8 * H + seen_delay)
        for k in range(DAYS * 3)
    ]
    oi = [ExoPoint(T0 + k * H + H, 1e6 * (1 + 0.001 * k), T0 + k * H + H) for k in range(DAYS * 24)]
    return InMemoryExoSource(
        daily={
            "fng": daily(H, fng, seen_delay),
            "stable": daily(DAY_MS + H, pos, seen_delay),
            "tvl": daily(DAY_MS + H, pos, seen_delay),
            "dgs10": daily(2 * DAY_MS, lvl, seen_delay),
            "dxy": daily(2 * DAY_MS, pos, seen_delay),
            "vix": daily(2 * DAY_MS, lvl, seen_delay),
            "t10y2y": daily(2 * DAY_MS, lvl, seen_delay),
        },
        funding={ETH: {"okx": funding, "bybit": funding}},
        open_interest={ETH: {"okx": oi}},
    )


KEYS = ("fng", "stable", "tvl", "dgs10", "dxy", "vix", "t10y2y")


def filtered(src: InMemoryExoSource, keep: Callable[[ExoPoint], bool]) -> InMemoryExoSource:
    def sel(points: Sequence[ExoPoint]) -> list[ExoPoint]:
        return [p for p in points if keep(p)]

    return InMemoryExoSource(
        daily={k: sel(src.daily(k)) for k in KEYS},
        funding={ETH: {ex: sel(p) for ex, p in src.funding(ETH).items()}},
        open_interest={ETH: {ex: sel(p) for ex, p in src.open_interest(ETH).items()}},
    )


def truncated(src: InMemoryExoSource, t: int) -> InMemoryExoSource:
    return filtered(src, lambda p: p.available_ms <= t)


def same(a: tuple[float, str], b: tuple[float, str]) -> bool:
    return a[1] == b[1] and (a[0] == b[0] or (math.isnan(a[0]) and math.isnan(b[0])))


@settings(max_examples=300, deadline=None)
@given(hours=st.integers(min_value=0, max_value=DAYS * 24))
def test_no_look_ahead(hours: int) -> None:
    src = source()
    t = T0 + hours * H
    full = exo_values(src, ETH, [t])
    cut = exo_values(truncated(src, t), ETH, [t])
    assert all(same(full[n][0], cut[n][0]) for n in EXO_NAMES)


@settings(max_examples=100, deadline=None)
@given(hours=st.integers(min_value=24 * 10, max_value=DAYS * 24), delay_h=st.integers(0, 48))
def test_replay_sees_only_values_seen_before_known_at(hours: int, delay_h: int) -> None:
    src = source(seen_delay=delay_h * H)
    t = T0 + hours * H
    replay = exo_values(src, ETH, [t], known_at_ms=t)
    seen_only = filtered(src, lambda p: p.seen_ms <= t)
    expected = exo_values(seen_only, ETH, [t])
    assert all(same(replay[n][0], expected[n][0]) for n in EXO_NAMES)


def test_reference_values() -> None:
    src = source()
    day = 30
    t = D0 + day * DAY_MS + 3 * H  # 03:00 UTC dnia 30
    v = {n: x[0] for n, x in exo_values(src, ETH, [t]).items()}
    lvl = [4.0 + 0.01 * i for i in range(DAYS)]
    fng = [float(20 + (i * 7) % 60) for i in range(DAYS)]
    # FRED: w dniu 30 o 03:00 dostępny jest dzień 28 (D + 2 dni), DefiLlama dzień 29
    assert v["dgs10_level"][0] == lvl[28]
    assert math.isclose(v["dgs10_chg_5d"][0], lvl[28] - lvl[23], abs_tol=1e-12)
    assert v["fng_value"][0] == fng[30]
    assert v["fng_chg_7d"][0] == fng[30] - fng[23]
    assert math.isclose(
        v["tvl_chg_7d"][0], math.log((1 + 0.01 * 29) / (1 + 0.01 * 22)), rel_tol=1e-12
    )
    # funding: średnia dwóch giełd = ta sama seria; z-score z 90 ostatnich rozliczeń
    rates = [0.0001 * math.sin(k / 5) for k in range(DAYS * 3)]
    k = (t - T0) // (8 * H)
    window = rates[k - 89 : k + 1]
    z = (window[-1] - statistics.fmean(window)) / statistics.pstdev(window)
    assert math.isclose(v["funding_rate"][0], rates[k], rel_tol=1e-12)
    assert math.isclose(v["funding_z_30d"][0], z, rel_tol=1e-9)
    hrs = (t - T0) // H - 1
    assert math.isclose(
        v["oi_chg_24h"][0], math.log((1 + 0.001 * hrs) / (1 + 0.001 * (hrs - 24))), rel_tol=1e-9
    )


def test_stale_source_gives_missing_data() -> None:
    src = source()
    late = D0 + (DAYS + 10) * DAY_MS
    out = exo_values(src, ETH, [late])
    assert all(out[n][0][1] == "missing_data" for n in EXO_NAMES)
    assert all(math.isnan(out[n][0][0]) for n in EXO_NAMES)
    early = exo_values(src, BTC, [T0 + 10 * DAY_MS])  # BTC bez derywatów w źródle
    assert early["funding_rate"][0][1] == "missing_data"


def test_live_equals_full_recomputation_and_new_version() -> None:
    n = DAYS * 24
    refs = InMemoryRefSource({BTC: gbm_bars(n, seed=1), ETH: gbm_bars(n, seed=2)})
    exo = source()
    until = T0 + n * H
    full = recompute_history(refs, until_ms=until, pairs=[ETH], exo=exo)
    assert set(full["feature"].unique()) == set(FS1_NAMES)
    for as_of in (until - 5 * 24 * H, until):
        live = features_at(MarketView(refs, as_of), ETH, exo)
        rows = full.filter(full["as_of"] == as_of)
        for feature, value, status in rows.select("feature", "value", "status").iter_rows():
            assert live.statuses[feature] == status
            assert value == live.values[feature] or (
                math.isnan(value) and math.isnan(live.values[feature])
            )
    assert fs1_version() != feature_set_version()
