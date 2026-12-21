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
- FRED: publikacja w następnym dniu roboczym po południu czasu USA → `day_ms + 2 d`
  (zachowawczo; piątek dostępny w niedzielę).

Wartość starsza niż `max_age` (brak nowych danych źródła, np. weekend FRED albo awaria) daje
`NaN` ze statusem `missing_data`, nigdy przeniesienie w nieskończoność. Zmiana w k dniach:
`ln(v_t / v_{t-k})` (albo różnica dla wielkości, które mogą być ujemne lub bliskie zera, np.
rentowność i spread), gdzie `v_{t-k}` to wartość dostępna w chwili `as_of - k dni`.

Derywaty pary (tabele E19 `funding_rates` i `open_interest`, kontrakty wieczyste OKX i Bybit):
funding = średnia ostatnich stóp obu giełd (dostępna w chwili rozliczenia), z-score funding
wobec ostatnich 30 dni (90 rozliczeń), zmiana OI w 24 h (średnia giełd z `ln(OI_t / OI_{t-24h})`,
dostępna godzinę po pomiarze).
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class DailySeries:
    """Seria dzienna `ext_daily` i jej opóźnienie publikacji."""

    source: str
    series: str
    lag_ms: int
    max_age_ms: int


SERIES: Mapping[str, DailySeries] = {
    "fng": DailySeries("alternative", "fng", HOUR_MS, 3 * DAY_MS),
    "stable": DailySeries("defillama", "stable_usd", DAY_MS + HOUR_MS, 4 * DAY_MS),
    "tvl": DailySeries("defillama", "tvl_total", DAY_MS + HOUR_MS, 4 * DAY_MS),
    "dgs10": DailySeries("fred", "DGS10", 2 * DAY_MS, 6 * DAY_MS),
    "dxy": DailySeries("fred", "DTWEXBGS", 2 * DAY_MS, 6 * DAY_MS),
    "vix": DailySeries("fred", "VIXCLS", 2 * DAY_MS, 6 * DAY_MS),
    "t10y2y": DailySeries("fred", "T10Y2Y", 2 * DAY_MS, 6 * DAY_MS),
}
FUNDING_MAX_AGE_MS = 12 * HOUR_MS  # rozliczenia co 8 h (Bybit i OKX), zapas jednego cyklu
OI_MAX_AGE_MS = 3 * HOUR_MS
FUNDING_Z_N = 90  # 30 dni × 3 rozliczenia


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
        "średnia ostatnich stóp funding OKX i Bybit",
    ),
    _e(
        "funding_z_30d",
        "funding_z",
        ("funding_rates:perp",),
        "z-score funding wobec 30 dni (90 rozliczeń)",
        n=FUNDING_Z_N,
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

    def funding(self, pair: Pair) -> Mapping[str, Sequence[ExoPoint]]:
        """Stopy funding kontraktów wieczystych pary: giełda → rozliczenia rosnąco."""
        ...

    def open_interest(self, pair: Pair) -> Mapping[str, Sequence[ExoPoint]]:
        """OI kontraktów wieczystych pary: giełda → pomiary rosnąco (dostępność +1 h)."""
        ...


def _visible(points: Sequence[ExoPoint], known_at_ms: int | None) -> list[ExoPoint]:
    if known_at_ms is None:
        return list(points)
    return [p for p in points if p.seen_ms <= known_at_ms]


def _at(points: Sequence[ExoPoint], keys: Sequence[int], t: int) -> ExoPoint | None:
    """Ostatnia wartość z `available_ms ≤ t` (`keys` = lista `available_ms`)."""
    i = bisect_right(keys, t)
    return points[i - 1] if i else None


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
        pts = sorted(_visible(series[ex], known_at_ms), key=lambda p: p.available_ms)
        out.append((pts, [p.available_ms for p in pts]))
    return out


def _funding(series: Indexed, t: int, z_n: int | None) -> Value:
    latest: list[float] = []
    zs: list[float] = []
    for pts, keys in series:
        i = bisect_right(keys, t)
        if i == 0 or t - pts[i - 1].available_ms > FUNDING_MAX_AGE_MS:
            continue
        latest.append(pts[i - 1].value)
        if z_n is not None and i >= z_n:
            window = [p.value for p in pts[i - z_n : i]]
            mean = math.fsum(window) / z_n
            sd = math.sqrt(math.fsum((x - mean) ** 2 for x in window) / z_n)
            if sd > 0:
                zs.append((pts[i - 1].value - mean) / sd)
    if z_n is None:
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
        pts = sorted(_visible(source.daily(key), known_at_ms), key=lambda p: p.available_ms)
        daily[key] = (pts, [p.available_ms for p in pts])
    funding = _index(source.funding(pair), known_at_ms)
    oi = _index(source.open_interest(pair), known_at_ms)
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
                out[f.name].append(_funding(funding, t, f.param("n")))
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
        self._daily = {k: sorted(v, key=lambda p: p.available_ms) for k, v in (daily or {}).items()}
        self._funding = funding or {}
        self._oi = open_interest or {}

    def daily(self, key: str) -> Sequence[ExoPoint]:
        return self._daily.get(key, [])

    def funding(self, pair: Pair) -> Mapping[str, Sequence[ExoPoint]]:
        return self._funding.get(pair, {})

    def open_interest(self, pair: Pair) -> Mapping[str, Sequence[ExoPoint]]:
        return self._oi.get(pair, {})


FS1_NAME = "fs-1"
FS_1: tuple[FeatureDef, ...] = (*FS_1P, *EXO)
FS1_NAMES: tuple[str, ...] = tuple(f.name for f in FS_1)


def fs1_definition() -> dict[str, object]:
    """Kanoniczna definicja `fs-1` (te same reguły co `fs-1p` plus cechy spoza świec)."""
    base = feature_set_definition()
    return {**base, "name": FS1_NAME, "features": [f.as_json() for f in FS_1]}


def fs1_version() -> str:
    return definition_hash(fs1_definition())  # pyright: ignore[reportArgumentType]
