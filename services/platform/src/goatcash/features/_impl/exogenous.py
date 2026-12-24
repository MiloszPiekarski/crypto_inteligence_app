"""Cechy `fs-1` spoza świec (E5-1): dane dzienne rynku i makro oraz derywaty pary.

Roadmapa E5, zakres 2: „funding i jego z-score, zmiana OI, …, Fear & Greed, TVL”. Cechy
z arkusza i przepływu zleceń (nierównowaga, rozpiętość, głębokość) liczy zbiór minutowy Mózgu
AI (M2), więc tu ich nie ma (koordynacja: bez drugiego silnika cech). Dominacja BTC wymaga
kapitalizacji całego rynku, której platforma nie zbiera (CoinGecko bez API w czasie działania,
decyzja 26.11.2026): cecha poza `fs-1`, jawnie w stanie rozmowy 03.

**Punktowo w czasie (bez zaglądania w przyszłość):** każda wartość ma chwilę dostępności
`available_ms` (kiedy platforma mogła ją znać) i, w odtwarzaniu okresu zbieranego na żywo,
chwilę zobaczenia `seen_ms` (`ext_daily_values.seen_at`; warunek `seen_ms ≤ known_at`, jak
`ingested_at` świec). Cecha w chwili `as_of` bierze ostatnią wartość z `available_ms ≤ as_of`.
Dostępność wartości dziennej dnia D (początek dnia `day_ms`):

- strach i chciwość (alternative.me): publikowana o 00:00 UTC dnia D → `day_ms + 1 h`;
- DefiLlama (podaż stablecoinów, TVL): dzień zamknięty → `day_ms + 1 d + 1 h`;
- FRED, serie dzienne (DGS10 i T10Y2Y z H.15, VIXCLS): publikacja w następnym dniu roboczym
  USA po dniu D, ok. 16:15 czasu Nowego Jorku → następny dzień roboczy (bez weekendów i świąt
  federalnych USA) o 22:00 UTC; piątek jest dostępny w poniedziałek wieczorem, nie w niedzielę;
- FRED, szeroki indeks dolara (DTWEXBGS z H.10): publikacja raz w tygodniu, w poniedziałek
  (po święcie we wtorek), z wartościami dziennymi za poprzedni tydzień → pierwszy dzień
  roboczy po piątku tygodnia dnia D, 22:00 UTC (środa jest dostępna w następny poniedziałek).

Ta sama wartość dnia może mieć poprawki (`ext_daily_values`: kilka wersji z różnym `seen_ms`).
W chwili `t` cecha bierze wersję widzianą najpóźniej do `t`; gdy żadnej jeszcze nie widziano
(historia dociągnięta wstecz), pierwszą zobaczoną, bo tylko ona przybliża to, co było znane
wtedy, a późniejsze poprawki byłyby zaglądaniem w przyszłość. Reguły dostępności, progi
wieku i okna wchodzą do definicji zbioru, więc ich zmiana daje nową wersję `fs-1`.

Wartość starsza niż `max_age` (brak nowych danych źródła, np. weekend FRED albo awaria) daje
`NaN` ze statusem `missing_data`, nigdy przeniesienie w nieskończoność. Zmiana w k dniach:
`ln(v_t / v_{t-k})` (albo różnica dla wielkości, które mogą być ujemne lub bliskie zera, np.
rentowność i spread), gdzie `v_{t-k}` to wartość dostępna w chwili `as_of - k dni`.

Derywaty pary (tabele E19 `funding_rates` i `open_interest`, kontrakty wieczyste OKX i Bybit):
stopa funding przeliczona na 8 h (`stopa / interwał_h × 8`, interwał = odstęp od poprzedniego
rozliczenia tej giełdy, bo Bybit i OKX zmieniają go między 1, 2, 4 i 8 h; pierwsze rozliczenie
bez poprzedniego jest pomijane), średnia obu giełd, dostępna w chwili rozliczenia; z-score tej
stopy wobec rozliczeń z ostatnich 30 dni liczonych po czasie (co najmniej 30 rozliczeń, okno
pokryte od 29 dni), zmiana OI w 24 h (średnia giełd z `ln(OI_t / OI_{t-24h})`,
dostępna godzinę po pomiarze).
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cache
from itertools import pairwise
from typing import Protocol

from goatcash.features._impl.definitions import (
    FS_1P,
    FeatureDef,
    definition_hash,
    feature_set_definition,
)
from goatcash.features._impl.types import HOUR_MS, FeatureStatus, Pair

DAY_MS = 24 * HOUR_MS


@dataclass(frozen=True, slots=True)
class ExoPoint:
    """Wartość z chwilą dostępności (`available_ms`) i zobaczenia (`seen_ms`)."""

    available_ms: int
    value: float
    seen_ms: int


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n-ty (1..) dzień tygodnia `weekday` w miesiącu; n = -1 to ostatni."""
    if n > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)  # noqa: PLR2004
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    """Święto w sobotę obchodzone w piątek, w niedzielę w poniedziałek (rezerwa federalna)."""
    if d.weekday() == 5:  # noqa: PLR2004
        return d - timedelta(days=1)
    if d.weekday() == 6:  # noqa: PLR2004
        return d + timedelta(days=1)
    return d


@cache
def us_holidays(year: int) -> frozenset[date]:
    """Dni wolne systemu rezerwy federalnej USA (publikacje H.10 i H.15 tego dnia nie wychodzą).

    Rezerwa federalna nie przesuwa święta z soboty na piątek (wtedy dzień jest roboczy), ale
    przyjęcie tego przesunięcia tylko opóźnia dostępność o dzień, czyli jest bezpieczne.
    Juneteenth od 2021.
    """
    days = {
        _observed(date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),  # Martin Luther King
        _nth_weekday(year, 2, 0, 3),  # Washington
        _nth_weekday(year, 5, 0, -1),  # Memorial Day
        _observed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),  # Labor Day
        _nth_weekday(year, 10, 0, 2),  # Columbus
        _observed(date(year, 11, 11)),
        _nth_weekday(year, 11, 3, 4),  # Thanksgiving
        _observed(date(year, 12, 25)),
    }
    if year >= 2021:  # noqa: PLR2004
        days.add(_observed(date(year, 6, 19)))
    return frozenset(days)


def _business_day_after(d: date) -> date:
    nxt = d + timedelta(days=1)
    while nxt.weekday() >= 5 or nxt in us_holidays(nxt.year):  # noqa: PLR2004
        nxt += timedelta(days=1)
    return nxt


def _ms_at(d: date, hour: int) -> int:
    return int(datetime(d.year, d.month, d.day, hour, tzinfo=UTC).timestamp() * 1000)


US_RELEASE_HOUR_UTC = 22  # 16:15 w Nowym Jorku to 20:15 lub 21:15 UTC; zapas na opóźnienie


def available_ms(rule: str, day: date) -> int:
    """Chwila, od której wartość dnia `day` mogła być znana platformie (reguła serii)."""
    if rule == "same_day_1h":
        return _ms_at(day, 1)
    if rule == "next_day_1h":
        return _ms_at(day + timedelta(days=1), 1)
    if rule == "us_next_business_22h":
        return _ms_at(_business_day_after(day), US_RELEASE_HOUR_UTC)
    if rule == "us_weekly_h10_22h":
        friday = day + timedelta(days=(4 - day.weekday()) % 7)
        return _ms_at(_business_day_after(friday), US_RELEASE_HOUR_UTC)
    raise ValueError(f"nieznana reguła dostępności {rule!r}")


@dataclass(frozen=True, slots=True)
class DailySeries:
    """Seria dzienna `ext_daily`, reguła jej publikacji i maksymalny wiek wartości."""

    source: str
    series: str
    rule: str
    max_age_ms: int

    def available_ms(self, day: date) -> int:
        return available_ms(self.rule, day)


SERIES: Mapping[str, DailySeries] = {
    "fng": DailySeries("alternative", "fng", "same_day_1h", 3 * DAY_MS),
    "stable": DailySeries("defillama", "stable_usd", "next_day_1h", 4 * DAY_MS),
    "tvl": DailySeries("defillama", "tvl_total", "next_day_1h", 4 * DAY_MS),
    "dgs10": DailySeries("fred", "DGS10", "us_next_business_22h", 6 * DAY_MS),
    # tydzień między publikacjami plus święto: 9 dni
    "dxy": DailySeries("fred", "DTWEXBGS", "us_weekly_h10_22h", 9 * DAY_MS),
    "vix": DailySeries("fred", "VIXCLS", "us_next_business_22h", 6 * DAY_MS),
    "t10y2y": DailySeries("fred", "T10Y2Y", "us_next_business_22h", 6 * DAY_MS),
}
FUNDING_MAX_AGE_MS = 12 * HOUR_MS  # najdłuższy interwał 8 h plus zapas
OI_MAX_AGE_MS = 3 * HOUR_MS
OI_DELAY_MS = HOUR_MS  # OI dostępne godzinę po pomiarze
FUNDING_Z_DAYS = 30
FUNDING_Z_MIN_N = 30
FUNDING_BASIS_H = 8  # stopa przeliczona na 8 h

# Okno zakotwiczone `fs-1` (E5-5): cechy świecowe godziny L liczone ze świec od
# `początek bloku L − rozgrzewka`, bloki co 30 dni od 1970-01-01. Na żywo i w pełnym
# przeliczeniu to dokładnie te same świece, więc wynik jest identyczny bit w bit, a koszt
# liczenia nie rośnie z długością historii (historia od 2019 r. to ok. 61 tys. godzin na parę).
# Rozgrzewka 60 dni: waga startu rekurencji EMA 50 i Wildera 14 to < 1e-25, okna kroczące
# (najdłuższe 168 h) liczą się w całości.
FS1_BLOCK_MS = 720 * HOUR_MS
FS1_WARMUP_MS = 1440 * HOUR_MS


def fs1_window_since(last_bar_ts_ms: int) -> int:
    """Początek okna świec dla godziny `last_bar_ts_ms` (okno zakotwiczone `fs-1`)."""
    return last_bar_ts_ms - last_bar_ts_ms % FS1_BLOCK_MS - FS1_WARMUP_MS


def _src(key: str) -> str:
    s = SERIES[key]
    return f"ext_daily:{s.source}:{s.series}"


def _e(
    name: str, formula: str, sources: tuple[str, ...], description: str, **params: int
) -> FeatureDef:
    return FeatureDef(
        name=name,
        formula=formula,
        params=tuple(sorted(params.items())),
        window=1,
        sources=sources,
        description=description,
    )


EXO: tuple[FeatureDef, ...] = (
    _e(
        "fng_value",
        "daily_level",
        (_src("fng"),),
        "strach i chciwość 0..100 (alternative.me)",
        series=0,
    ),
    _e(
        "fng_chg_7d",
        "daily_diff",
        (_src("fng"),),
        "zmiana strachu i chciwości w 7 dni",
        series=0,
        days=7,
    ),
    _e(
        "stable_supply_chg_7d",
        "daily_logchg",
        (_src("stable"),),
        "ln podaży stablecoinów t / t-7 dni",
        series=1,
        days=7,
    ),
    _e(
        "tvl_chg_7d",
        "daily_logchg",
        (_src("tvl"),),
        "ln TVL DeFi t / t-7 dni (DefiLlama)",
        series=2,
        days=7,
    ),
    _e(
        "dgs10_level",
        "daily_level",
        (_src("dgs10"),),
        "rentowność obligacji USA 10 lat, %",
        series=3,
    ),
    _e(
        "dgs10_chg_5d",
        "daily_diff",
        (_src("dgs10"),),
        "zmiana rentowności 10 lat w 5 dni, p.p.",
        series=3,
        days=5,
    ),
    _e(
        "dxy_chg_5d",
        "daily_logchg",
        (_src("dxy"),),
        "ln szerokiego indeksu dolara t / t-5 dni",
        series=4,
        days=5,
    ),
    _e("vix_level", "daily_level", (_src("vix"),), "VIX (CBOE przez FRED)", series=5),
    _e("t10y2y_level", "daily_level", (_src("t10y2y"),), "spread 10 lat - 2 lata, p.p.", series=6),
    _e(
        "funding_rate",
        "funding",
        ("funding_rates:perp",),
        "średnia ostatnich stóp funding OKX i Bybit przeliczonych na 8 h",
    ),
    _e(
        "funding_z_30d",
        "funding_z",
        ("funding_rates:perp",),
        "z-score stopy funding (na 8 h) wobec rozliczeń z 30 dni",
        days=FUNDING_Z_DAYS,
    ),
    _e(
        "oi_chg_24h",
        "oi_change",
        ("open_interest:perp",),
        "średnia giełd ln OI t / t-24 h",
        hours=24,
    ),
)
SERIES_ORDER: tuple[str, ...] = ("fng", "stable", "tvl", "dgs10", "dxy", "vix", "t10y2y")
EXO_NAMES: tuple[str, ...] = tuple(f.name for f in EXO)


class ExoSource(Protocol):
    """Dane spoza świec dla cech `fs-1` (pamięć w testach, Postgres na żywo)."""

    def daily(self, key: str) -> Sequence[ExoPoint]:
        """Seria dzienna (`SERIES[key]`) rosnąco po `available_ms` (z opóźnieniem publikacji)."""
        ...

    def funding(self, pair: Pair, since_ms: int | None = None) -> Mapping[str, Sequence[ExoPoint]]:
        """Stopy funding kontraktów wieczystych pary: giełda → rozliczenia rosnąco.

        `since_ms`: rozliczenia z `available_ms ≥ since_ms` i ostatnie przed tą chwilą (jego
        odstęp normalizuje pierwsze w zakresie); `None` = cała historia.
        """
        ...

    def open_interest(
        self, pair: Pair, since_ms: int | None = None
    ) -> Mapping[str, Sequence[ExoPoint]]:
        """OI kontraktów wieczystych pary: giełda → pomiary rosnąco (dostępność +1 h);
        `since_ms`: tylko pomiary z `available_ms ≥ since_ms`."""
        ...


def funding_since(first_as_of_ms: int) -> int:
    """Dolna granica rozliczeń funding potrzebnych dla chwil od `first_as_of_ms`: okno
    z-score (`FUNDING_Z_DAYS`) plus dzień zapasu. Rozliczenia wcześniejsze nie wchodzą ani
    do okna, ani jako ostatnia wartość (wiek ≤ `FUNDING_MAX_AGE_MS`), więc wynik jest taki
    sam jak z całej historii (test `test_bounded_sources_give_the_same_values`)."""
    return first_as_of_ms - (FUNDING_Z_DAYS + 1) * DAY_MS


def oi_since(first_as_of_ms: int) -> int:
    """Dolna granica pomiarów OI: najdłuższa zmiana w `EXO` plus `OI_MAX_AGE_MS`; pomiar
    starszy byłby odrzucony jako zbyt stary, więc wynik jest taki sam jak z całej historii."""
    hours = max(f.param("hours") for f in EXO if f.formula == "oi_change")
    return first_as_of_ms - hours * HOUR_MS - OI_MAX_AGE_MS


def _visible(points: Sequence[ExoPoint], known_at_ms: int | None) -> list[ExoPoint]:
    if known_at_ms is None:
        return list(points)
    return [p for p in points if p.seen_ms <= known_at_ms]


def _at(points: Sequence[ExoPoint], keys: Sequence[int], t: int) -> ExoPoint | None:
    """Ostatnia wartość z `available_ms ≤ t` (`keys` = lista `available_ms`, punkty rosnąco
    po `(available_ms, seen_ms)`): z wersji tej samej chwili dostępności ostatnia widziana do
    `t`, a gdy żadnej jeszcze nie widziano (dociągnięta historia), pierwsza zobaczona."""
    i = bisect_right(keys, t)
    if i == 0:
        return None
    j = bisect_right(keys, keys[i - 1] - 1)  # początek grupy wersji tej chwili
    chosen = points[j]
    for p in points[j + 1 : i]:
        if p.seen_ms <= t:
            chosen = p
    return chosen


Value = tuple[float, FeatureStatus]
NAN_MISSING: Value = (math.nan, "missing_data")


def _daily_value(
    f: FeatureDef, pts: Sequence[ExoPoint], keys: Sequence[int], t: int, max_age: int
) -> Value:
    now = _at(pts, keys, t)
    if now is None or t - now.available_ms > max_age:
        return NAN_MISSING
    if f.formula == "daily_level":
        return now.value, "ok"
    back = _at(pts, keys, t - f.param("days") * DAY_MS)
    if back is None or (t - f.param("days") * DAY_MS) - back.available_ms > max_age:
        return NAN_MISSING
    if f.formula == "daily_diff":
        return now.value - back.value, "ok"
    if now.value <= 0 or back.value <= 0:
        return math.nan, "undefined"
    return math.log(now.value / back.value), "ok"


Indexed = list[tuple[list[ExoPoint], list[int]]]


def _index(series: Mapping[str, Sequence[ExoPoint]], known_at_ms: int | None) -> Indexed:
    """Giełdy w stałej kolejności, wartości widoczne i klucze `available_ms` (raz na wywołanie)."""
    out: Indexed = []
    for ex in sorted(series):
        out.append(_sorted_index(_visible(series[ex], known_at_ms)))
    return out


def _sorted_index(points: Sequence[ExoPoint]) -> tuple[list[ExoPoint], list[int]]:
    pts = sorted(points, key=lambda p: (p.available_ms, p.seen_ms))
    return pts, [p.available_ms for p in pts]


def per_basis(series: Indexed) -> Indexed:
    """Funding przeliczony na `FUNDING_BASIS_H` godzin wg odstępu od poprzedniego rozliczenia
    (wersje tego samego rozliczenia łączone w pierwszą; pierwsze rozliczenie pomijane)."""
    out: Indexed = []
    for pts, _ in series:
        settled: list[ExoPoint] = []
        for p in pts:
            if not settled or p.available_ms != settled[-1].available_ms:
                settled.append(p)
        norm = [
            ExoPoint(
                cur.available_ms,
                cur.value / (cur.available_ms - prev.available_ms) * FUNDING_BASIS_H * HOUR_MS,
                cur.seen_ms,
            )
            for prev, cur in pairwise(settled)
        ]
        out.append((norm, [p.available_ms for p in norm]))
    return out


def _funding(series: Indexed, t: int, z_days: int | None) -> Value:
    latest: list[float] = []
    zs: list[float] = []
    for pts, keys in series:
        i = bisect_right(keys, t)
        if i == 0 or t - pts[i - 1].available_ms > FUNDING_MAX_AGE_MS:
            continue
        latest.append(pts[i - 1].value)
        if z_days is not None:
            start = t - z_days * DAY_MS
            j = bisect_right(keys, start)
            window = [p.value for p in pts[j:i]]
            if len(window) < FUNDING_Z_MIN_N or keys[j] > start + DAY_MS:
                continue
            mean = math.fsum(window) / len(window)
            sd = math.sqrt(math.fsum((x - mean) ** 2 for x in window) / len(window))
            if sd > 0:
                zs.append((pts[i - 1].value - mean) / sd)
    if z_days is None:
        return (math.fsum(latest) / len(latest), "ok") if latest else NAN_MISSING
    return (math.fsum(zs) / len(zs), "ok") if zs else NAN_MISSING


def _oi_change(series: Indexed, t: int, hours: int) -> Value:
    changes: list[float] = []
    for pts, keys in series:
        now = _at(pts, keys, t)
        back = _at(pts, keys, t - hours * HOUR_MS)
        if now is None or back is None or t - now.available_ms > OI_MAX_AGE_MS:
            continue
        if t - hours * HOUR_MS - back.available_ms > OI_MAX_AGE_MS:
            continue
        if now.value > 0 and back.value > 0:
            changes.append(math.log(now.value / back.value))
    return (math.fsum(changes) / len(changes), "ok") if changes else NAN_MISSING


def exo_values(
    source: ExoSource, pair: Pair, as_of: Sequence[int], known_at_ms: int | None = None
) -> dict[str, list[Value]]:
    """Wartości cech `EXO` w podanych chwilach `as_of` (ms UTC, rosnąco)."""
    daily: dict[str, tuple[list[ExoPoint], list[int]]] = {}
    for key in SERIES_ORDER:
        daily[key] = _sorted_index(_visible(source.daily(key), known_at_ms))
    first = as_of[0] if as_of else 0
    funding = per_basis(_index(source.funding(pair, funding_since(first)), known_at_ms))
    oi = _index(source.open_interest(pair, oi_since(first)), known_at_ms)
    out: dict[str, list[Value]] = {name: [] for name in EXO_NAMES}
    for t in as_of:
        for f in EXO:
            if f.formula.startswith("daily_"):
                key = SERIES_ORDER[f.param("series")]
                pts, keys = daily[key]
                out[f.name].append(_daily_value(f, pts, keys, t, SERIES[key].max_age_ms))
            elif f.formula == "funding":
                out[f.name].append(_funding(funding, t, None))
            elif f.formula == "funding_z":
                out[f.name].append(_funding(funding, t, f.param("days")))
            else:
                out[f.name].append(_oi_change(oi, t, f.param("hours")))
    return out


class InMemoryExoSource:
    """`ExoSource` w pamięci (testy i odtwarzanie)."""

    def __init__(
        self,
        daily: Mapping[str, Sequence[ExoPoint]] | None = None,
        funding: Mapping[Pair, Mapping[str, Sequence[ExoPoint]]] | None = None,
        open_interest: Mapping[Pair, Mapping[str, Sequence[ExoPoint]]] | None = None,
    ) -> None:
        self._daily = {k: list(v) for k, v in (daily or {}).items()}
        self._funding = funding or {}
        self._oi = open_interest or {}

    def daily(self, key: str) -> Sequence[ExoPoint]:
        return self._daily.get(key, [])

    def funding(self, pair: Pair, since_ms: int | None = None) -> Mapping[str, Sequence[ExoPoint]]:
        series = self._funding.get(pair, {})
        if since_ms is None:
            return series
        out: dict[str, list[ExoPoint]] = {}
        for ex, pts in series.items():
            before = [p.available_ms for p in pts if p.available_ms < since_ms]
            lo = max(before) if before else since_ms
            kept = [p for p in pts if p.available_ms >= lo]
            if kept:  # jak zapytanie w bazie: giełda bez punktów w zakresie nie występuje
                out[ex] = kept
        return out

    def open_interest(
        self, pair: Pair, since_ms: int | None = None
    ) -> Mapping[str, Sequence[ExoPoint]]:
        series = self._oi.get(pair, {})
        if since_ms is None:
            return series
        out = {ex: [p for p in pts if p.available_ms >= since_ms] for ex, pts in series.items()}
        return {ex: pts for ex, pts in out.items() if pts}


FS1_NAME = "fs-1"
FS_1: tuple[FeatureDef, ...] = (*FS_1P, *EXO)
FS1_NAMES: tuple[str, ...] = tuple(f.name for f in FS_1)


def fs1_definition() -> dict[str, object]:
    """Kanoniczna definicja `fs-1` (te same reguły co `fs-1p` plus cechy spoza świec)."""
    base = feature_set_definition()
    return {
        **base,
        "name": FS1_NAME,
        "features": [f.as_json() for f in FS_1],
        "point_in_time": point_in_time_rules(),
        "window": {"anchor": "epoch_blocks", "block_ms": FS1_BLOCK_MS, "warmup_ms": FS1_WARMUP_MS},
    }


def point_in_time_rules() -> dict[str, object]:
    """Reguły dostępności i progi wieku: część definicji, więc ich zmiana zmienia wersję."""
    return {
        "daily": {
            key: {
                "source": s.source,
                "series": s.series,
                "rule": s.rule,
                "release_hour_utc": US_RELEASE_HOUR_UTC,
                "max_age_ms": s.max_age_ms,
            }
            for key, s in sorted(SERIES.items())
        },
        "funding": {
            "max_age_ms": FUNDING_MAX_AGE_MS,
            "basis_h": FUNDING_BASIS_H,
            "z_min_n": FUNDING_Z_MIN_N,
            "revisions": "first_seen_then_seen_by_t",
        },
        "open_interest": {"max_age_ms": OI_MAX_AGE_MS, "delay_ms": OI_DELAY_MS},
    }


def fs1_version() -> str:
    return definition_hash(fs1_definition())  # pyright: ignore[reportArgumentType]
