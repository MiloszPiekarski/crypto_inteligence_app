"""Prognoza fundingu w kolejnym rozliczeniu (krok S10b, decyzja S27).

Konfiguracja `config/funding.json` powstaje skryptem `ml/sygnaly/funding_prognoza.py`
(kwantyle zmiany stawki i częstość dodatniego znaku w koszykach stawki ostatniej, z pomiarem
walk-forward). Prognoza z danych znanych w chwili ostatniego rozliczenia: przedział „z 90 / 95%
pewnością następna stawka między A i B” i znak („dodatni: płacą kupujący kontrakt”). Pokazujemy
tylko prognozy spełniające regułę S27 (`paths.reliable`): pokrycie w całym teście, w każdym
roku i w dolnej granicy przedziału; znak dodatkowo tylko przy obietnicy ≥ 60% i według pomiaru
dokładnie tego poziomu obietnicy (`by_level`). Bez świeżego rozliczenia (dłużej niż interwał
i 2 h zapasu) prognozy nie ma: liczyłaby się ze stawki, która już nie jest ostatnia.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Any, LiteralString, Protocol, cast

import psycopg

from goatcash.signals._impl.carry import HOUR_MS
from goatcash.signals._impl.paths import reliable
from goatcash.signals._impl.store import ReconnectingConnection, make_connector

BUCKETS = ("ujemny", "niski", "bazowy", "wysoki")
LEVELS = (0.9, 0.95)
MIN_SIGN_LEVEL = 0.60  # warunek właściciela (ADR-0011): żadnej „pewności” w okolicy 50%
INTERVALS_H = (1, 2, 4, 8)  # interwały rozliczeń Bybit
STALE_SLACK_MS = 2 * HOUR_MS
HISTORY = 4  # ostatnie rozliczenia do odczytu (interwał z dwóch ostatnich)


@dataclass(frozen=True, slots=True)
class FundingConfig:
    exchange: str
    base_rate: float
    by_bucket: dict[str, dict[str, Any]]
    period_from: date
    period_to: date


def load_funding() -> FundingConfig:
    text = files("goatcash.signals").joinpath("config/funding.json").read_text("utf-8")
    doc = cast(dict[str, Any], json.loads(text))
    per = cast(dict[str, str], doc["period"])
    if tuple(doc["buckets"]) != BUCKETS:
        raise ValueError("funding.json: inne koszyki niż w kodzie")
    return FundingConfig(
        exchange=str(doc["exchange"]),
        base_rate=float(doc["base_rate"]),
        by_bucket=cast(dict[str, dict[str, Any]], doc["by_bucket"]),
        period_from=date.fromisoformat(per["from"]),
        period_to=date.fromisoformat(per["to"]),
    )


def bucket_of(rate: float, base_rate: float) -> str:
    """Koszyk stawki ostatniej jak w `ml/sygnaly/funding_prognoza.py`."""
    if rate < 0:
        return "ujemny"
    if math.isclose(rate, base_rate, rel_tol=0.0, abs_tol=1e-9):
        return "bazowy"
    return "niski" if rate < base_rate else "wysoki"


@dataclass(frozen=True, slots=True)
class FundingBand:
    level: float
    low: float  # stawka na jedno rozliczenie (0,0001 = 0,01%)
    high: float
    measured: float
    cases: int
    worst_year: float
    months: int


@dataclass(frozen=True, slots=True)
class FundingSign:
    positive: bool  # True: dodatni (płacą kupujący kontrakt), False: zero albo ujemny
    level: float
    measured: float
    cases: int
    worst_year: float
    months: int


@dataclass(frozen=True, slots=True)
class FundingView:
    exchange: str
    last_rate: float
    last_ms: int
    next_ms: int
    interval_h: int
    regime: str
    bands: tuple[FundingBand, ...]
    sign: FundingSign | None
    omitted: int  # prognozy pominięte: w teście nie trzymały pewności (przedziały i znak)
    period_from: date
    period_to: date


def _interval_h(rows: Sequence[tuple[int, float]]) -> int:
    """Interwał z dwóch ostatnich rozliczeń; spoza listy Bybit: 8 h (najczęstszy)."""
    if len(rows) < 2:  # noqa: PLR2004
        return 8
    h = (rows[-1][0] - rows[-2][0]) // HOUR_MS
    return int(h) if h in INTERVALS_H else 8


def funding_forecast(
    cfg: FundingConfig, rows: Sequence[tuple[int, float]], now_ms: int
) -> FundingView | None:
    """Prognoza z rozliczeń `rows` (ts ms, stawka) rosnąco; None bez świeżego rozliczenia
    albo bez pomiaru dla koszyka stawki ostatniej (wtedy strona nic nie obiecuje)."""
    if not rows:
        return None
    last_ms, last = rows[-1]
    if not math.isfinite(last):
        return None
    interval = _interval_h(rows)
    if now_ms - last_ms > interval * HOUR_MS + STALE_SLACK_MS or now_ms < last_ms:
        return None
    regime = bucket_of(last, cfg.base_rate)
    per = cfg.by_bucket.get(regime)
    if per is None:
        return None
    q = {float(k): float(v) for k, v in cast(dict[str, Any], per["quantiles_change"]).items()}
    wf = cast(dict[str, dict[str, Any]], per["walk_forward"])
    bands: list[FundingBand] = []
    for a in LEVELS:
        e = wf.get(f"przedzial_{a}")
        if e is None or not reliable(a, e):
            continue
        years = cast(dict[str, float], e["by_year"])
        bands.append(
            FundingBand(
                level=a,
                low=last + q[round((1 - a) / 2, 4)],
                high=last + q[round(1 - (1 - a) / 2, 4)],
                measured=float(e["coverage"]),
                cases=int(e["cases"]),
                worst_year=float(min(years.values())),
                months=int(e["months"]),
            )
        )
    sign = None
    level = float(per["sign_level"])
    by_level = cast(dict[str, dict[str, Any]], wf["znak"].get("by_level") or {})
    e = by_level.get(str(level))
    if level >= MIN_SIGN_LEVEL and e is not None and reliable(level, e):
        years = cast(dict[str, float], e["by_year"])
        sign = FundingSign(
            positive=float(per["p_positive"]) >= 0.5,  # noqa: PLR2004
            level=level,
            measured=float(e["coverage"]),
            cases=int(e["cases"]),
            worst_year=float(min(years.values())),
            months=int(e["months"]),
        )
    return FundingView(
        exchange=cfg.exchange,
        last_rate=last,
        last_ms=last_ms,
        next_ms=last_ms + interval * HOUR_MS,
        interval_h=interval,
        regime=regime,
        bands=tuple(bands),
        sign=sign,
        omitted=len(LEVELS) + 1 - len(bands) - (sign is not None),
        period_from=cfg.period_from,
        period_to=cfg.period_to,
    )


class FundingReader(Protocol):
    def last(self, asset: str, quote: str, exchange: str, n: int) -> list[tuple[int, float]]:
        """Ostatnie `n` rozliczeń kontraktu wieczystego (ts ms, stawka) rosnąco."""
        ...


class InMemoryFundingReader:
    """Rozliczenia w pamięci (testy i atrapy): klucz (aktywo, quote, giełda)."""

    def __init__(self, rows: dict[tuple[str, str, str], list[tuple[int, float]]]) -> None:
        self._rows = rows

    def last(self, asset: str, quote: str, exchange: str, n: int) -> list[tuple[int, float]]:
        return sorted(self._rows.get((asset, quote, exchange), []))[-n:]


_LAST: LiteralString = (
    "SELECT ts_ms, rate FROM (SELECT (extract(epoch FROM f.ts) * 1000)::bigint AS ts_ms, "
    "f.rate::float8 AS rate FROM funding_rates f "
    "JOIN instruments i ON i.instrument_id = f.instrument_id "
    "JOIN assets b ON b.asset_id = i.base_asset_id "
    "JOIN assets q ON q.asset_id = i.quote_asset_id "
    "WHERE i.exchange = %(ex)s AND i.kind = 'perp' AND b.symbol = %(asset)s "
    "AND q.symbol = %(quote)s ORDER BY f.ts DESC LIMIT %(n)s) x ORDER BY ts_ms"
)


class PostgresFundingReader:
    """Funding z bazy tylko do odczytu (konto goatcash_api: SELECT na `funding_rates`)."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._db = ReconnectingConnection(connect)

    @classmethod
    def from_url(cls, url: str) -> PostgresFundingReader:
        return cls(make_connector(url, read_only=True))

    def close(self) -> None:
        self._db.close()

    def last(self, asset: str, quote: str, exchange: str, n: int) -> list[tuple[int, float]]:
        params = {"ex": exchange, "asset": asset, "quote": quote, "n": n}

        def op(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
            return conn.execute(_LAST, params).fetchall()

        return [(int(t), float(r)) for t, r in self._db.run(op)]
