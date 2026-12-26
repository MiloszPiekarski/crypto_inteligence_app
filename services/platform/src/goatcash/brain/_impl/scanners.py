"""Skanery rodzin setupów na świecach 1 min albo 1 h (Mózg AI, krok M3, karta M3 pkt 1 i 4a; M60).

Skaner co minutę zgłasza kandydata z ceną odniesienia, stopem, celem w R i limitem czasu
rodziny; nie decyduje (decyduje model i klasy w dalszych krokach). Wszystkie warunki liczone
z minut ≤ minuta decyzji (okna przesunięte tak, żeby poziom wybicia pochodził z minut
poprzednich), a chwila decyzji = chwila poznania świecy (`known_at_ms`, M44).

Rodziny (M3 pkt 1; „zdarzenia” dopiero po M5):
- `breakout`: zamknięcie ponad szczytem poprzednich `lookback` minut i ponad średnią trendu
  (short: pod dołkiem i pod średnią); stop za przeciwną krawędzią zakresu; cel 2 R.
- `mean_reversion`: z-score zamknięcia względem średniej i odchylenia `lookback` minut poza
  ±2,5; stop o 1,5 odchylenia dalej; cel = średnia (R z odległości).
- `squeeze`: szerokość wstęg Bollingera (4σ/średnia) w najniższych 10% poprzedniej doby,
  potem zamknięcie poza wstęgą; stop = średnia; cel 2,5 R.
- `carry`: stawka fundingu (ostatnia znana) poza ±0,05% na 8 h: pozycja zbierająca funding
  (short przy dodatniej), stop = `carry_stop_sigma` × ATR(60) × √(limit w świecach), czyli
  zmienność na całym horyzoncie pozycji (decyzja M58; stop 2 ATR(60) z świec minutowych był
  rzędu 0,2% ceny przy pozycji trzymanej 8 h, więc koszt przekraczał próg M57), cel 1,5 R,
  limit 8 h.

Próg kosztu (decyzja M57): kandydat, którego koszt wejścia i wyjścia (`round_trip_cost`
× cena odniesienia) przekracza `max_cost_r` ryzyka (|odniesienie − stop|), jest odrzucany już
w skanerze; obie wielkości są znane w chwili decyzji. Przy stopach z ATR świec minutowych sam
koszt dochodził do 1,6–5 R (brain-study 22.12.2026). `scan_all` zwraca kandydatów przed
progiem (badanie raportuje, ilu odrzucił próg w każdej rodzinie), `scan` po progu.

Epizody (decyzja M18): `episodes` zostawia jednego kandydata na parę i rodzinę, dopóki
poprzedni nie jest rozliczony (wyjście albo limit czasu).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import polars as pl

from goatcash.brain._impl.labels import Candidate, Exits, RLabel


@dataclass(frozen=True, slots=True)
class ScanParams:
    """Okna (`lookback`, `trend`, `carry_atr`) w świecach skanera (`bar_minutes` minut),
    limity `*_minutes` zawsze w minutach (etykieta liczona na świecach 1 min)."""

    bar_minutes: int = 1
    lookback: int = 240
    trend: int = 1440
    breakout_target_r: float = 2.0
    breakout_minutes: int = 720
    entry_z: float = 2.5
    stop_z: float = 1.5
    reversion_minutes: int = 240
    squeeze_quantile: float = 0.10
    squeeze_target_r: float = 2.5
    squeeze_minutes: int = 720
    carry_rate: float = 0.0005
    carry_atr: int = 60
    carry_stop_sigma: float = 1.0
    carry_target_r: float = 1.5
    carry_minutes: int = 480
    round_trip_cost: float = 0.0016  # 2 × (taker 0,05% + poślizg 0,03%), jak `Costs`
    max_cost_r: float = 0.25
    exits: Exits = "single"  # BA-18: "scaled" = połowa w pół drogi do celu i stop za ceną


FAMILIES = ("breakout", "mean_reversion", "squeeze", "carry")

# Horyzont godzinowy (decyzja M60): skaner na świecach 1 h, etykieta dalej na minutach.
# Proporcje jak w wariancie minutowym (trzymanie ≈ okno, trend = kilka okien), skala godzin
# do dni; wartości ustalone przed badaniem, nie dobierane na danych.
HOURLY = ScanParams(
    bar_minutes=60,
    lookback=48,
    trend=240,
    breakout_minutes=72 * 60,
    reversion_minutes=48 * 60,
    squeeze_minutes=72 * 60,
    carry_atr=24,
    carry_minutes=24 * 60,
)


def resample(candles: pl.DataFrame, bar_minutes: int) -> pl.DataFrame:
    """Świece `bar_minutes` minut ze świec 1 min (początek świecy = wielokrotność długości
    od 1970-01-01 UTC). Świeca jest znana dopiero po swojej ostatniej minucie: `known_at_ms`
    = późniejsze z (najpóźniej poznana minuta świecy, koniec świecy + opóźnienie poznania
    minuty), więc brak minut na końcu świecy nie przyspiesza decyzji."""
    if bar_minutes == 1:
        return candles.sort("ts_ms")
    width = bar_minutes * 60_000
    start = (pl.col("ts_ms") // width) * width
    return (
        candles.sort("ts_ms")
        .with_columns(
            start.alias("bar"),
            (start + (width - 60_000) + pl.col("known_at_ms") - pl.col("ts_ms")).alias("due"),
        )
        .group_by("bar", maintain_order=True)
        .agg(
            pl.col("open").first(),
            pl.col("high").max(),
            pl.col("low").min(),
            pl.col("close").last(),
            pl.max_horizontal(pl.col("known_at_ms").max(), pl.col("due").max()).alias(
                "known_at_ms"
            ),
        )
        .rename({"bar": "ts_ms"})
        .sort("ts_ms")
    )


def _indicators(candles: pl.DataFrame, p: ScanParams) -> pl.DataFrame:
    c, h, low = pl.col("close"), pl.col("high"), pl.col("low")
    lb = p.lookback
    sma = c.rolling_mean(window_size=lb, min_samples=lb)
    sd = c.rolling_std(window_size=lb, min_samples=lb, ddof=0)
    bandwidth = 4 * sd / sma
    prev_c = c.shift(1)
    tr = pl.max_horizontal(h - low, (h - prev_c).abs(), (low - prev_c).abs())
    return candles.sort("ts_ms").with_columns(
        h.shift(1).rolling_max(window_size=lb, min_samples=lb).alias("prev_high"),
        low.shift(1).rolling_min(window_size=lb, min_samples=lb).alias("prev_low"),
        c.rolling_mean(window_size=p.trend, min_samples=p.trend).alias("trend_mean"),
        sma.alias("sma"),
        sd.alias("sd"),
        bandwidth.alias("bw"),
        bandwidth.shift(1)
        .rolling_quantile(p.squeeze_quantile, window_size=p.trend, min_samples=p.trend)
        .alias("bw_low"),
        tr.rolling_mean(window_size=p.carry_atr, min_samples=p.carry_atr).alias("atr"),
    )


def scan(
    candles: pl.DataFrame,
    *,
    perp: bool,
    funding: pl.DataFrame | None = None,
    params: ScanParams = ScanParams(),
    last_only: bool = False,
) -> list[Candidate]:
    """Kandydaci wszystkich rodzin po progu kosztu (M57); argumenty jak `scan_all`."""
    found = scan_all(candles, perp=perp, funding=funding, params=params, last_only=last_only)
    return [c for c in found if affordable(c, params)]


def scan_all(
    candles: pl.DataFrame,
    *,
    perp: bool,
    funding: pl.DataFrame | None = None,
    params: ScanParams = ScanParams(),
    last_only: bool = False,
) -> list[Candidate]:
    """Kandydaci wszystkich rodzin przed progiem kosztu; `candles`: ts_ms, high, low, close,
    known_at_ms; `funding` (opcjonalnie): ts_ms, value (stawka znana od `ts_ms`). `last_only`:
    tylko kandydaci ostatniej świecy (na żywo starszych i tak nikt nie użyje)."""
    p = params
    df = _indicators(resample(candles, p.bar_minutes), p)
    if funding is not None and funding.height:
        rates = funding.select(pl.col("ts_ms").alias("f_ts"), pl.col("value").alias("rate"))
        df = df.sort("known_at_ms").join_asof(
            rates.sort("f_ts"), left_on="known_at_ms", right_on="f_ts", strategy="backward"
        )
    else:
        df = df.with_columns(pl.lit(None, pl.Float64).alias("rate"))
    out: list[Candidate] = []
    df = df.sort("ts_ms")
    for r in (df.tail(1) if last_only else df).iter_rows(named=True):
        known, close = int(r["known_at_ms"]), float(r["close"])
        hi, lo, mean = r["prev_high"], r["prev_low"], r["trend_mean"]
        if hi is not None and lo is not None and mean is not None:
            if close > hi and close > mean:
                out.append(
                    Candidate(
                        "breakout",
                        "long",
                        known,
                        close,
                        lo,
                        p.breakout_target_r,
                        p.breakout_minutes,
                    )
                )
            elif perp and close < lo and close < mean:
                out.append(
                    Candidate(
                        "breakout",
                        "short",
                        known,
                        close,
                        hi,
                        p.breakout_target_r,
                        p.breakout_minutes,
                    )
                )
        sma, sd = r["sma"], r["sd"]
        if sma is not None and sd:
            z = (close - sma) / sd
            if z <= -p.entry_z or (perp and z >= p.entry_z):
                long = z < 0
                stop = close - p.stop_z * sd if long else close + p.stop_z * sd
                target_r = abs(sma - close) / (p.stop_z * sd)
                side = "long" if long else "short"
                out.append(
                    Candidate(
                        "mean_reversion", side, known, close, stop, target_r, p.reversion_minutes
                    )
                )
            bw, bw_low = r["bw"], r["bw_low"]
            if bw is not None and bw_low is not None and bw <= bw_low:
                upper, lower = sma + 2 * sd, sma - 2 * sd
                if close > upper:
                    out.append(
                        Candidate(
                            "squeeze",
                            "long",
                            known,
                            close,
                            sma,
                            p.squeeze_target_r,
                            p.squeeze_minutes,
                        )
                    )
                elif perp and close < lower:
                    out.append(
                        Candidate(
                            "squeeze",
                            "short",
                            known,
                            close,
                            sma,
                            p.squeeze_target_r,
                            p.squeeze_minutes,
                        )
                    )
        rate, atr = r["rate"], r["atr"]
        if perp and rate is not None and atr and abs(rate) > p.carry_rate:
            long = rate < 0  # zbieramy funding: long przy ujemnej stawce
            dist = p.carry_stop_sigma * atr * math.sqrt(p.carry_minutes / p.bar_minutes)
            stop = close - dist if long else close + dist
            out.append(
                Candidate(
                    "carry",
                    "long" if long else "short",
                    known,
                    close,
                    stop,
                    p.carry_target_r,
                    p.carry_minutes,
                )
            )
    return out


def affordable(cand: Candidate, p: ScanParams) -> bool:
    """Koszt wejścia i wyjścia ≤ `max_cost_r` ryzyka (M57)."""
    return p.round_trip_cost * cand.reference <= p.max_cost_r * abs(cand.reference - cand.stop)


def episodes(
    candidates: Sequence[Candidate], labels: Sequence[RLabel]
) -> list[tuple[Candidate, RLabel]]:
    """Jeden kandydat na rodzinę, dopóki poprzedni nie jest rozliczony (M18); pomija
    kandydatów bez wyniku (`invalid`, `unknown`); niewypełniony limit (`unfilled`, M61) nie
    jest epizodem, ale blokuje rodzinę do końca okna zlecenia."""
    if len(candidates) != len(labels):
        raise ValueError("kandydaci i etykiety różnej długości")
    busy_until: dict[str, int] = {}
    kept: list[tuple[Candidate, RLabel]] = []
    for cand, lab in sorted(zip(candidates, labels, strict=True), key=lambda x: x[0].decided_ms):
        if lab.reason in {"invalid", "unknown"}:
            continue
        if cand.decided_ms < busy_until.get(cand.family, -1):
            continue
        if lab.reason == "unfilled":
            busy_until[cand.family] = lab.known_ms
            continue
        kept.append((cand, lab))
        busy_until[cand.family] = lab.known_ms
    return kept
