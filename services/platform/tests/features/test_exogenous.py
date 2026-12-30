"""Cechy `fs-1` spoza świec (E5-1): punktowo w czasie, wartości referencyjne, live = replay.

- brak zaglądania w przyszłość (Hypothesis, 300 losowych chwil): wartości z pełnych danych
  = wartości z danych obciętych do tego, co było dostępne (`available_ms ≤ t`) i, w replay,
  zobaczone (`seen_ms ≤ known_at`);
- wartości referencyjne liczone niezależnie (`statistics`): zmiana w k dniach, z-score
  funding z rozliczeń 30 dni, zmiana OI w 24 h, zbyt stare dane = NaN ze statusem
  `missing_data`;
- reguły dostępności sprawdzone na datach z kalendarza publikacji (wartości wpisane ręcznie,
  nie liczone tą samą regułą): FRED w następny dzień roboczy USA o 22:00 UTC, indeks dolara
  H.10 w poniedziałek po tygodniu, święta rezerwy federalnej 2024;
- poprawki wartości dziennych: przed zobaczeniem poprawki pierwsza wersja, nie późniejsza;
- funding z mieszanymi interwałami (8 h i 1 h) przeliczany na 8 h;
- zmiana reguły punktowości zmienia wersję `fs-1`;
- cechy na żywo (`features_at`) = pełne przeliczenie (`recompute_history`) w tej samej chwili,
  także w oknie zakotwiczonym na historii dłuższej niż okno (granice bloków, luki), bit w bit;
  na żywo czytane są tylko świece okna.
"""

from __future__ import annotations

import itertools
import math
import statistics
import struct
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime

import pytest
from fs_helpers import BTC, ETH, T0, H, gbm_bars
from hypothesis import example, given, settings
from hypothesis import strategies as st

from goatcash.features._impl import exogenous
from goatcash.features._impl.exogenous import (
    DAY_MS,
    EXO_NAMES,
    FS1_NAMES,
    SERIES,
    ExoPoint,
    InMemoryExoSource,
    available_ms,
    exo_values,
    fs1_version,
    us_holidays,
)
from goatcash.features.api import (
    FEATURE_NAMES,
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
    # funding: średnia dwóch giełd = ta sama seria (interwał 8 h, więc przeliczenie na 8 h nie
    # zmienia wartości); z-score z rozliczeń z (t - 30 dni, t], bez pierwszego (brak interwału)
    rates = [0.0001 * math.sin(k / 5) for k in range(DAYS * 3)]
    k = (t - T0) // (8 * H)
    window = [rates[i] for i in range(1, k + 1) if T0 + i * 8 * H > t - 30 * DAY_MS]
    assert len(window) == 90
    z = (window[-1] - statistics.fmean(window)) / statistics.pstdev(window)
    assert math.isclose(v["funding_rate"][0], rates[k], rel_tol=1e-12)
    assert math.isclose(v["funding_z_30d"][0], z, rel_tol=1e-9)
    hrs = (t - T0) // H - 1
    assert math.isclose(
        v["oi_chg_24h"][0], math.log((1 + 0.001 * hrs) / (1 + 0.001 * (hrs - 24))), rel_tol=1e-9
    )


def test_stale_source_gives_missing_data() -> None:
    src = source()
    late = D0 + (DAYS + 12) * DAY_MS  # dłużej niż najdłuższy wiek (indeks dolara, 9 dni)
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


def _utc(*args: int) -> int:
    return int(datetime(*args, tzinfo=UTC).timestamp() * 1000)


@pytest.mark.parametrize(
    ("key", "day", "expected"),
    [
        ("fng", date(2024, 3, 1), _utc(2024, 3, 1, 1)),
        ("stable", date(2024, 3, 1), _utc(2024, 3, 2, 1)),
        ("dgs10", date(2024, 3, 6), _utc(2024, 3, 7, 22)),  # środa → czwartek
        ("dgs10", date(2024, 3, 1), _utc(2024, 3, 4, 22)),  # piątek → poniedziałek, nie niedziela
        ("vix", date(2024, 1, 12), _utc(2024, 1, 16, 22)),  # piątek przed MLK → wtorek
        ("t10y2y", date(2024, 11, 27), _utc(2024, 11, 29, 22)),  # przed Świętem Dziękczynienia
        ("dxy", date(2024, 3, 6), _utc(2024, 3, 11, 22)),  # środa → poniedziałek po tygodniu
        ("dxy", date(2024, 3, 8), _utc(2024, 3, 11, 22)),  # piątek → poniedziałek
        ("dxy", date(2024, 3, 11), _utc(2024, 3, 18, 22)),  # poniedziałek → za tydzień
        ("dxy", date(2024, 1, 10), _utc(2024, 1, 16, 22)),  # tydzień z MLK → wtorek
    ],
)
def test_availability_follows_publication_calendar(key: str, day: date, expected: int) -> None:
    assert SERIES[key].available_ms(day) == expected


def test_federal_reserve_holidays_2024() -> None:
    assert us_holidays(2024) == {
        date(2024, 1, 1),
        date(2024, 1, 15),
        date(2024, 2, 19),
        date(2024, 5, 27),
        date(2024, 6, 19),
        date(2024, 7, 4),
        date(2024, 9, 2),
        date(2024, 10, 14),
        date(2024, 11, 11),
        date(2024, 11, 28),
        date(2024, 12, 25),
    }
    assert date(2022, 6, 20) in us_holidays(2022)  # Juneteenth w niedzielę → poniedziałek
    with pytest.raises(ValueError, match="reguła"):
        available_ms("nieznana", date(2024, 1, 1))


def test_revision_is_not_used_before_it_was_seen() -> None:
    avail = _utc(2024, 3, 1, 1)
    first = ExoPoint(avail, 40.0, avail)
    revised = ExoPoint(avail, 99.0, avail + 2 * DAY_MS)
    src = InMemoryExoSource(daily={"fng": [revised, first]})  # kolejność wejścia bez znaczenia
    at = [avail + H, avail + 2 * DAY_MS - 1, avail + 2 * DAY_MS]
    got = [v for v, _ in exo_values(src, ETH, at)["fng_value"]]
    assert got == [40.0, 40.0, 99.0]
    # historia dociągnięta wstecz: obie wersje zobaczone później niż t → pierwsza zobaczona
    late = InMemoryExoSource(
        daily={
            "fng": [
                ExoPoint(avail, 40.0, avail + DAY_MS),
                ExoPoint(avail, 99.0, avail + 9 * DAY_MS),
            ]
        }
    )
    assert exo_values(late, ETH, [avail + H])["fng_value"][0][0] == 40.0


def test_funding_with_mixed_intervals_is_per_8h() -> None:
    hourly = 0.0001
    t0 = T0
    eight = [ExoPoint(t0 + k * 8 * H, hourly * 8, t0 + k * 8 * H) for k in range(4)]
    one = [ExoPoint(t0 + k * H, hourly, t0 + k * H) for k in range(25)]
    src = InMemoryExoSource(funding={ETH: {"okx": eight, "bybit": one}})
    value, status = exo_values(src, ETH, [t0 + 24 * H])["funding_rate"][0]
    assert status == "ok"
    assert math.isclose(value, hourly * 8, rel_tol=1e-12)
    # pierwsze rozliczenie bez poprzedniego nie ma znanego interwału → brak wartości
    single = InMemoryExoSource(funding={ETH: {"okx": eight[:1]}})
    assert exo_values(single, ETH, [t0 + H])["funding_rate"][0][1] == "missing_data"


def test_point_in_time_rules_are_part_of_the_version(monkeypatch: pytest.MonkeyPatch) -> None:
    before = fs1_version()
    monkeypatch.setattr(exogenous, "US_RELEASE_HOUR_UTC", 23)
    assert fs1_version() != before
    monkeypatch.undo()
    changed = dict(SERIES)
    changed["dxy"] = exogenous.DailySeries("fred", "DTWEXBGS", "us_next_business_22h", 9 * DAY_MS)
    monkeypatch.setattr(exogenous, "SERIES", changed)
    assert fs1_version() != before
    monkeypatch.undo()
    monkeypatch.setattr(exogenous, "OI_MAX_AGE_MS", 4 * H)
    assert fs1_version() != before


# --- okno zakotwiczone fs-1 (E5-5) i fs-1p (od 29.12.2026) ---

LONG_N = 6000  # ok. 8 bloków po 30 dni, więcej niż okno 90 dni
_LONG_GAPS = {1500, 1501, 1502, 2879, 4320}  # luka, granica bloku, środek historii


def _long_refs() -> InMemoryRefSource:
    btc = [b for i, b in enumerate(gbm_bars(LONG_N, seed=11)) if i not in _LONG_GAPS]
    eth = gbm_bars(LONG_N, seed=12, price=0.004, sigma=0.03)[300:]
    return InMemoryRefSource({BTC: btc, ETH: eth})


_LONG = _long_refs()
_LONG_FULL = recompute_history(_LONG, until_ms=T0 + LONG_N * H, exo=InMemoryExoSource())
_LONG_FULL_P = recompute_history(_LONG, until_ms=T0 + LONG_N * H)


def _block_edges() -> list[int]:
    edges: list[int] = []
    for k in range(1, 12):
        b = exogenous.FS1_BLOCK_MS * (T0 // exogenous.FS1_BLOCK_MS + k)
        edges += [b, b + H, b - H]
    return [e for e in edges if T0 + H < e <= T0 + LONG_N * H]


@settings(max_examples=80, deadline=None)
@given(
    as_of=st.one_of(
        st.sampled_from(_block_edges()), st.integers(1, LONG_N).map(lambda h: T0 + h * H)
    )
)
def test_anchored_live_equals_full_recomputation_bit_for_bit(as_of: int) -> None:
    sets = ((InMemoryExoSource(), _LONG_FULL, FS1_NAMES), (None, _LONG_FULL_P, FEATURE_NAMES))
    for (exo, full, names), pair in itertools.product(sets, (BTC, ETH)):
        live = features_at(MarketView(_LONG, as_of), pair, exo)
        rows = full.filter((full["base"] == pair.base) & (full["as_of"] == as_of))
        if live.data_cutoff_ms is None:
            assert rows.is_empty()
            continue
        assert rows.height == len(names)
        for feature, value, status in rows.select("feature", "value", "status").iter_rows():
            assert live.statuses[feature] == status, (pair, as_of, feature)
            assert struct.pack("<d", value) == struct.pack("<d", live.values[feature]), (
                pair,
                as_of,
                feature,
            )


@pytest.mark.parametrize("exo", [InMemoryExoSource(), None], ids=["fs-1", "fs-1p"])
def test_live_reads_only_the_anchored_window(exo: InMemoryExoSource | None) -> None:
    seen: list[int] = []

    class Spy(InMemoryRefSource):
        def ref_bars_since(self, pair, *, since_ms, close_until_ms, known_at_ms):  # type: ignore[override]
            seen.append(since_ms)
            return super().ref_bars_since(
                pair, since_ms=since_ms, close_until_ms=close_until_ms, known_at_ms=known_at_ms
            )

    spy = Spy({BTC: gbm_bars(LONG_N, seed=11), ETH: gbm_bars(LONG_N, seed=12)})
    as_of = T0 + LONG_N * H
    features_at(MarketView(spy, as_of), ETH, exo)
    last = as_of - H
    want = last - last % exogenous.FS1_BLOCK_MS - exogenous.FS1_WARMUP_MS
    assert seen == [want, want]  # para i BTC, oba od początku okna
    assert last - want <= exogenous.FS1_BLOCK_MS + exogenous.FS1_WARMUP_MS


class _Unbounded(InMemoryExoSource):
    """Źródło, które ignoruje dolną granicę (cała historia, jak przed E5-4)."""

    def funding(self, pair, since_ms=None):  # type: ignore[override]
        return super().funding(pair)

    def open_interest(self, pair, since_ms=None):  # type: ignore[override]
        return super().open_interest(pair)


def _gappy() -> InMemoryExoSource:
    """Funding z mieszanymi interwałami (8 h i 1 h) i 3-dniową przerwą, OI z lukami."""
    times = [T0 + k * 8 * H for k in range(15)]
    times += [times[-1] + 72 * H + k * H for k in range(1, 200)]  # przerwa, potem co 1 h
    times += [times[-1] + k * 8 * H for k in range(1, 150)]
    funding = [ExoPoint(t, 0.0001 * math.cos(i / 7), t + (i % 3) * H) for i, t in enumerate(times)]
    oi = [
        ExoPoint(T0 + k * H + H, 1e6 * (1 + 0.002 * math.sin(k / 9)), T0 + k * H + H)
        for k in range(DAYS * 24)
        if k % 17 not in (3, 4, 5, 6)
    ]
    return InMemoryExoSource(
        funding={ETH: {"okx": funding, "bybit": funding[::2]}}, open_interest={ETH: {"okx": oi}}
    )


@settings(max_examples=150, deadline=None)
@given(
    start=st.integers(min_value=0, max_value=DAYS * 24),
    n=st.integers(min_value=1, max_value=48),
    known=st.one_of(st.none(), st.integers(min_value=0, max_value=DAYS * 24)),
)
@example(start=37 * 24 + 5, n=24, known=None)  # granica w przerwie funding: liczy się poprzednie
def test_bounded_sources_give_the_same_values(start: int, n: int, known: int | None) -> None:
    """E5-4: dolna granica funding i OI (na żywo czytamy tylko potrzebny zakres) nie zmienia
    żadnej wartości ani statusu względem całej historii."""
    src = _gappy()
    full = _Unbounded(funding={ETH: src.funding(ETH)}, open_interest={ETH: src.open_interest(ETH)})
    as_of = [T0 + (start + i) * H for i in range(n)]
    known_at = None if known is None else T0 + known * H
    a = exo_values(src, ETH, as_of, known_at)
    b = exo_values(full, ETH, as_of, known_at)
    for name in EXO_NAMES:
        assert all(same(x, y) for x, y in zip(a[name], b[name], strict=True)), name


def test_bounds_read_only_the_needed_range() -> None:
    asked: dict[str, int | None] = {}

    class Spy(InMemoryExoSource):
        def funding(self, pair, since_ms=None):  # type: ignore[override]
            asked["funding"] = since_ms
            return super().funding(pair, since_ms)

        def open_interest(self, pair, since_ms=None):  # type: ignore[override]
            asked["oi"] = since_ms
            return super().open_interest(pair, since_ms)

    first = T0 + 40 * DAY_MS
    exo_values(Spy(), ETH, [first, first + H])
    assert asked == {"funding": first - 31 * DAY_MS, "oi": first - 24 * H - 3 * H}
    src = _gappy()
    bounded = src.funding(ETH, T0 + 5 * DAY_MS)["okx"]
    # ostatnie rozliczenie przed granicą zostaje (normalizuje pierwsze w zakresie)
    assert bounded[0].available_ms < T0 + 5 * DAY_MS <= bounded[1].available_ms
