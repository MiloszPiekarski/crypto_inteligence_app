"""Prognoza fundingu w kolejnym rozliczeniu (krok S10b, decyzja S27).

Procedura jest ta sama co w sprawdzeniu walk-forward (`ml/sygnaly/funding_prognoza.py`):
koszyk stawki ostatniej (`ujemny`, `niski`, `bazowy` = 0,01%, `wysoki`), kalibracja na żywo
z rozliczeń wszystkich par z ostatnich 90 dni o wyniku znanym przed chwilą prognozy (tylko
rozliczenia odległe o 8 h): kwantyle zmiany stawki i częstość dodatniej następnej stawki.
Z konfiguracji `config/funding.json` produkcja bierze tylko pomiar tej procedury (pokrycie,
lata, dolna granica przedziału) i parametry; zamrożone kwantyle traciły pewność po 1–3
miesiącach (niezależna recenzja S10b, B1).

Pokazujemy tylko prognozy spełniające regułę S27 (`paths.reliable`); znak dodatkowo tylko przy
obietnicy ≥ 60% i według pomiaru dokładnie tego poziomu obietnicy (`by_level`), najwyżej 95%.
Prognozy nie ma: bez pełnych 90 dni rozliczeń w bazie, przy interwale innym niż 8 h, gdy
kolejne rozliczenie już minęło (dane jeszcze nie dotarły) albo bez kalibracji koszyka.
"""

from __future__ import annotations

import json
import math
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from itertools import pairwise
from typing import Any, Literal, LiteralString, Protocol, cast

import numpy as np
import psycopg

from goatcash.signals._impl.carry import DAY_MS, HOUR_MS
from goatcash.signals._impl.paths import reliable
from goatcash.signals._impl.store import ReconnectingConnection, make_connector

BUCKETS = ("ujemny", "niski", "bazowy", "wysoki")
LEVELS = (0.9, 0.95)
MIN_SIGN_LEVEL = 0.60  # warunek właściciela (ADR-0011): żadnej „pewności” w okolicy 50%
SignOmitted = Literal["ponizej_60", "nie_przeszedl_testu", "brak_pomiaru"]


@dataclass(frozen=True, slots=True)
class FundingConfig:
    exchange: str
    base_rate: float
    calibration_days: int
    min_cases: int
    interval_h: int
    max_sign_level: float
    by_bucket: dict[str, dict[str, Any]]  # pomiar walk-forward procedury (`walk_forward`)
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
        calibration_days=int(doc["calibration_days"]),
        min_cases=int(doc["min_calibration_cases"]),
        interval_h=int(doc["interval_hours"]),
        max_sign_level=float(doc["max_sign_level"]),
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


def sign_level(p: float, cap: float) -> float:
    """Obiecana pewność znaku: max(p, 1 − p) w dół do 5 pkt proc., najwyżej `cap`."""
    return min(math.floor(max(p, 1 - p) * 20 + 1e-9) / 20, cap)


@dataclass(frozen=True, slots=True)
class Calibration:
    """Kalibracja koszyka w chwili prognozy (procedura testu)."""

    quantiles: dict[float, float]  # kwantyle zmiany stawki
    p_positive: float
    cases: int


def calibrate_funding(
    cfg: FundingConfig, series: Mapping[str, Sequence[tuple[int, float]]], now_ms: int
) -> dict[str, Calibration] | None:
    """Kwantyle zmiany i częstość dodatniej stawki w koszykach z rozliczeń wszystkich par
    o wyniku znanym najpóźniej w chwili ostatniego rozliczenia przed `now_ms`, z ostatnich
    `calibration_days` dni, tylko kolejne rozliczenia odległe o `interval_h` (ta sama procedura
    co `final_config` skryptu). None, gdy któraś para nie obejmuje całego okna (kalibracja
    byłaby inna niż w teście)."""
    gap = cfg.interval_h * HOUR_MS
    anchor = now_ms - now_ms % gap  # chwila ostatniego rozliczenia, jak w teście (recenzja D1')
    start = anchor - cfg.calibration_days * DAY_MS
    firsts = [rows[0][0] for rows in series.values() if rows]
    # każda para musi obejmować całe okno: test mierzył 20 par po 90 dni (recenzja W1')
    if not firsts or max(firsts) > start + gap:
        return None
    by: dict[str, tuple[list[float], list[bool]]] = {b: ([], []) for b in BUCKETS}
    for rows in series.values():
        for (t0, f0), (t1, f1) in pairwise(rows):
            if t1 - t0 != gap or t1 > anchor or t0 < start:
                continue
            if not (math.isfinite(f0) and math.isfinite(f1)):
                continue
            ch, pos = by[bucket_of(f0, cfg.base_rate)]
            ch.append(f1 - f0)
            pos.append(f1 > 0)
    levels = sorted(
        {round((1 - a) / 2, 4) for a in LEVELS} | {round(1 - (1 - a) / 2, 4) for a in LEVELS}
    )
    out: dict[str, Calibration] = {}
    for b, (ch, pos) in by.items():
        if len(ch) < cfg.min_cases:
            continue
        q = np.quantile(np.asarray(ch), levels)
        out[b] = Calibration(
            quantiles=dict(zip(levels, (float(x) for x in q), strict=True)),
            p_positive=float(np.mean(pos)),
            cases=len(ch),
        )
    return out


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
    sign_omitted: SignOmitted | None  # powód braku znaku (None: znak pokazany)
    omitted: int  # prognozy pominięte (przedziały i znak)
    period_from: date
    period_to: date


def _measured(e: Mapping[str, Any]) -> tuple[float, int, float, int]:
    years = cast(dict[str, float], e["by_year"])
    return float(e["coverage"]), int(e["cases"]), float(min(years.values())), int(e["months"])


def funding_forecast(
    cfg: FundingConfig,
    calib: Mapping[str, Calibration] | None,
    rows: Sequence[tuple[int, float]],
    now_ms: int,
) -> FundingView | None:
    """Prognoza z rozliczeń pary `rows` (ts ms, stawka) rosnąco i kalibracji z chwili `now_ms`;
    None, gdy nic nie da się uczciwie obiecać (zob. opis modułu)."""
    if calib is None or len(rows) < 2:  # noqa: PLR2004
        return None
    (prev_ms, _), (last_ms, last) = rows[-2], rows[-1]
    gap = cfg.interval_h * HOUR_MS
    if last_ms - prev_ms != gap or not math.isfinite(last):
        return None  # interwał inny niż w pomiarze (recenzja S10b, W1)
    next_ms = last_ms + gap
    if not last_ms <= now_ms < next_ms:
        return None  # kolejne rozliczenie minęło, a dane jeszcze nie dotarły (D1)
    regime = bucket_of(last, cfg.base_rate)
    per, c = cfg.by_bucket.get(regime), calib.get(regime)
    if per is None or c is None:
        return None
    wf = cast(dict[str, dict[str, Any]], per["walk_forward"])
    bands: list[FundingBand] = []
    for a in LEVELS:
        e = wf.get(f"przedzial_{a}")
        if e is None or not reliable(a, e):
            continue
        lo, hi = c.quantiles[round((1 - a) / 2, 4)], c.quantiles[round(1 - (1 - a) / 2, 4)]
        bands.append(FundingBand(a, last + lo, last + hi, *_measured(e)))
    level = sign_level(c.p_positive, cfg.max_sign_level)
    e = cast(dict[str, dict[str, Any]], wf["znak"].get("by_level") or {}).get(str(level))
    sign: FundingSign | None = None
    omitted_sign: SignOmitted | None = None
    if level < MIN_SIGN_LEVEL:
        omitted_sign = "ponizej_60"
    elif e is None:
        omitted_sign = "brak_pomiaru"  # ten poziom obietnicy miał w teście < 300 przypadków
    elif not reliable(level, e):
        omitted_sign = "nie_przeszedl_testu"
    else:
        sign = FundingSign(c.p_positive >= 0.5, level, *_measured(e))  # noqa: PLR2004
    return FundingView(
        exchange=cfg.exchange,
        last_rate=last,
        last_ms=last_ms,
        next_ms=next_ms,
        interval_h=cfg.interval_h,
        regime=regime,
        bands=tuple(bands),
        sign=sign,
        sign_omitted=omitted_sign,
        omitted=len(LEVELS) + 1 - len(bands) - (sign is not None),
        period_from=cfg.period_from,
        period_to=cfg.period_to,
    )


class FundingReader(Protocol):
    def since(self, quote: str, exchange: str, since_ms: int) -> dict[str, list[tuple[int, float]]]:
        """Rozliczenia kontraktów wieczystych wszystkich par od `since_ms`: para → (ts ms, stawka)
        rosnąco."""
        ...


class InMemoryFundingReader:
    """Rozliczenia w pamięci (testy i atrapy): klucz (aktywo, quote, giełda)."""

    def __init__(self, rows: dict[tuple[str, str, str], list[tuple[int, float]]]) -> None:
        self._rows = rows

    def since(self, quote: str, exchange: str, since_ms: int) -> dict[str, list[tuple[int, float]]]:
        return {
            a: sorted(r for r in rows if r[0] >= since_ms)
            for (a, q, ex), rows in self._rows.items()
            if q == quote and ex == exchange
        }


_SINCE: LiteralString = (
    "SELECT b.symbol, (extract(epoch FROM f.ts) * 1000)::bigint, f.rate::float8 "
    "FROM funding_rates f JOIN instruments i ON i.instrument_id = f.instrument_id "
    "JOIN assets b ON b.asset_id = i.base_asset_id "
    "JOIN assets q ON q.asset_id = i.quote_asset_id "
    "WHERE i.exchange = %(ex)s AND i.kind = 'perp' AND q.symbol = %(quote)s "
    "AND f.ts >= %(since)s ORDER BY 1, 2"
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

    def since(self, quote: str, exchange: str, since_ms: int) -> dict[str, list[tuple[int, float]]]:
        from datetime import UTC, datetime  # noqa: PLC0415

        params = {
            "ex": exchange,
            "quote": quote,
            "since": datetime.fromtimestamp(since_ms / 1000, UTC),
        }

        def op(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
            return conn.execute(_SINCE, params).fetchall()

        out: dict[str, list[tuple[int, float]]] = {}
        for sym, t, r in self._db.run(op):
            out.setdefault(str(sym), []).append((int(t), float(r)))
        return out


REFRESH_MS = 10 * 60_000  # odczyt i kalibracja co 10 min (ingest zapisuje funding kilka min po :00)


class FundingService:
    """Prognozy fundingu dla API: odczyt rozliczeń wszystkich par i kalibracja co `REFRESH_MS`
    (jedno zapytanie zamiast zapytania na każde żądanie; recenzja S10b, D5)."""

    def __init__(self, reader: FundingReader, cfg: FundingConfig, quote: str) -> None:
        self.reader = reader
        self.cfg = cfg
        self.quote = quote
        self._lock = threading.Lock()
        self._slot = -1
        self._series: dict[str, list[tuple[int, float]]] = {}
        self._calib: dict[str, Calibration] | None = None

    def forecast(self, asset: str, now_ms: int) -> FundingView | None:
        slot = now_ms // REFRESH_MS
        with self._lock:
            if slot != self._slot:
                self._slot = slot  # także po błędzie: bez ponawiania do następnego okna (D2')
                self._series, self._calib = {}, None
                since = now_ms - (self.cfg.calibration_days + 2) * DAY_MS
                self._series = self.reader.since(self.quote, self.cfg.exchange, since)
                self._calib = calibrate_funding(self.cfg, self._series, now_ms)
            rows = self._series.get(asset, [])
            calib = self._calib
        return funding_forecast(self.cfg, calib, [r for r in rows if r[0] <= now_ms], now_ms)

    def close(self) -> None:
        close = getattr(self.reader, "close", None)
        if callable(close):
            close()
