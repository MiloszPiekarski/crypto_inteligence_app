"""Poprawność danych względem giełdy (E4-10, E4-11): `marketdata report --verify`.

Roadmapa E4, tabela „Testy”:

- **E4-10 „Poprawność danych vs źródło”:** losowe 500 świec z bazy porównane z ponownym
  pobraniem z giełdy tym samym adapterem; wynik poprawny: identyczne OHLCV (porównanie
  `Decimal`, bez tolerancji). Różnica wskazuje strefę czasową, agregację albo zaokrąglenie.
- **E4-11 „Agregaty”:** karta mówi o świecach 1 h z agregatu ciągłego (z 1 min) wobec świec 1 h
  giełdy; świec 1 min w bazie jeszcze nie ma (M1 zapisuje je do Parquet, decyzja M41), więc ta
  sama zasada sprawdza agregację, której platforma dziś używa: świece 4 h złożone z naszych
  świec 1 h (jak `read.aggregate`: open pierwszej, high maks., low min., close ostatniej,
  wolumen suma; tylko pełne okresy) wobec świec 4 h giełdy (UTC). Wynik poprawny: różnica
  close = 0, high i low identyczne, wolumen < 0,5%.

Tylko odczyt bazy (sesja raportu tylko do odczytu) i publiczne API giełd.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

from goatcash.marketdata._impl.types import HOUR_MS, Candle, TimeRange

SAMPLE = 500
AGG_PAIRS = 8
AGG_COVERAGE = 0.99  # porównane okresy 4 h / oczekiwane (pary × giełdy × 14 dni / 4 h)
AGG_HOURS = 14 * 24
VOLUME_TOLERANCE = Decimal("0.005")
FOUR_H = 4 * HOUR_MS


class SampleStore(Protocol):
    def sample_candles(self, n: int, seed: int, before_ms: int) -> list[Candle]: ...

    def hourly(self, exchange: str, symbol: str, time_range: TimeRange) -> list[Candle]: ...


@dataclass(slots=True)
class VerifyResult:
    sampled: int = 0
    matched: int = 0
    missing_at_source: list[str] = field(default_factory=list[str])
    mismatched: list[str] = field(default_factory=list[str])
    agg_periods: int = 0
    agg_unmatched: int = 0  # nasze pełne okresy 4 h bez świecy 4 h na giełdzie
    agg_expected: int = 0  # okresy 4 h w oknie dla sprawdzanych par i giełd
    agg_mismatched: list[str] = field(default_factory=list[str])
    wanted: int = SAMPLE
    errors: list[str] = field(default_factory=list[str])

    @property
    def ok(self) -> bool:
        """Kryterium bez furtek (niezależna recenzja G4, ustalenie 4): pełna próbka 500 świec,
        żadnej różnej, świece już niedostępne na giełdzie najwyżej 1% próbki, żadnego błędu
        zapytania; agregaty: porównane co najmniej 99% oczekiwanych okresów 4 h (luki w naszych
        świecach albo brak świecy giełdy obniżają pokrycie), żadnego niezgodnego."""
        missing_limit = max(1, self.sampled // 100)
        return (
            self.sampled >= self.wanted
            and self.matched + len(self.missing_at_source) == self.sampled
            and not self.mismatched
            and len(self.missing_at_source) <= missing_limit
            and not self.errors
            and self.agg_expected > 0
            and self.agg_periods >= AGG_COVERAGE * self.agg_expected
            and not self.agg_mismatched
        )


def _fields(c: Candle) -> tuple[Decimal, ...]:
    return (c.open, c.high, c.low, c.close, c.volume)


def sample_vs_source(  # noqa: PLR0913 (parametry próbki jawnie nazwane)
    store: SampleStore, sources: Mapping[str, Any], result: VerifyResult, *, n: int, seed: int,
    before_ms: int,
) -> None:  # fmt: skip
    """E4-10: każda wylosowana świeca pobrana ponownie z jej giełdy, OHLCV identyczne."""
    for c in store.sample_candles(n, seed, before_ms):
        result.sampled += 1
        key = f"{c.exchange} {c.symbol} {c.ts_ms}"
        try:
            again = sources[c.exchange].candles(
                c.symbol, "1h", TimeRange(c.ts_ms, c.ts_ms + HOUR_MS)
            )
        except Exception as exc:  # błąd giełdy: zapisany, nie liczony jako zgodność
            result.errors.append(f"{key}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        found = [x for x in again if x.ts_ms == c.ts_ms]
        if not found:
            result.missing_at_source.append(key)
        elif _fields(found[0]) == _fields(c):
            result.matched += 1
        else:
            result.mismatched.append(f"{key}: baza {_fields(c)} giełda {_fields(found[0])}")


def aggregate_4h(hourly: Iterable[Candle]) -> dict[int, Candle]:
    """Pełne okresy 4 h (UTC) z czterech świec 1 h; okres z luką pominięty."""
    buckets: dict[int, list[Candle]] = {}
    for c in sorted(hourly, key=lambda x: x.ts_ms):
        buckets.setdefault(c.ts_ms - c.ts_ms % FOUR_H, []).append(c)
    out: dict[int, Candle] = {}
    for start, bars in buckets.items():
        if [b.ts_ms for b in bars] != [start + i * HOUR_MS for i in range(4)]:
            continue
        out[start] = Candle(
            exchange=bars[0].exchange, symbol=bars[0].symbol, timeframe="4h", ts_ms=start,
            open=bars[0].open, high=max(b.high for b in bars), low=min(b.low for b in bars),
            close=bars[-1].close, volume=sum((b.volume for b in bars), Decimal(0)),
        )  # fmt: skip
    return out


def aggregate_vs_source(
    store: SampleStore, sources: Mapping[str, Any], symbols: Sequence[str], result: VerifyResult,
    *, end_ms: int,
) -> None:  # fmt: skip
    """E4-11: nasze 4 h z 1 h wobec 4 h giełdy (ostatnie 14 dni)."""
    end = end_ms - end_ms % FOUR_H
    window = TimeRange(end - AGG_HOURS * HOUR_MS, end)
    for exchange, source in sources.items():
        for symbol in symbols:
            result.agg_expected += AGG_HOURS // 4
            ours = aggregate_4h(store.hourly(exchange, symbol, window))
            try:
                theirs = {c.ts_ms: c for c in source.candles(symbol, "4h", window)}
            except Exception as exc:
                result.errors.append(f"4h {exchange} {symbol}: {type(exc).__name__}: {exc}"[:200])
                continue
            for ts, mine in ours.items():
                other = theirs.get(ts)
                if other is None:
                    result.agg_unmatched += 1
                    continue
                result.agg_periods += 1
                vol_dev = abs(mine.volume - other.volume) / max(other.volume, Decimal("1e-18"))
                same = (mine.open, mine.high, mine.low, mine.close) == (
                    other.open, other.high, other.low, other.close
                )  # fmt: skip
                if not same or vol_dev >= VOLUME_TOLERANCE:
                    result.agg_mismatched.append(
                        f"{exchange} {symbol} {ts}: nasze {_fields(mine)} giełda {_fields(other)}"
                    )


def run_verify(  # noqa: PLR0913 (zależności wstrzykiwane w testach)
    store: SampleStore, sources: Mapping[str, Any], symbols: Sequence[str], *, now_ms: int,
    n: int = SAMPLE, seed: int | None = None,
) -> VerifyResult:  # fmt: skip
    result = VerifyResult(wanted=n)
    chosen = seed if seed is not None else random.SystemRandom().randrange(1, 2**31)
    # bez ostatnich 2 h (świeca mogła jeszcze nie przejść detektora luk)
    sample_vs_source(store, sources, result, n=n, seed=chosen, before_ms=now_ms - 2 * HOUR_MS)
    aggregate_vs_source(store, sources, symbols[:AGG_PAIRS], result, end_ms=now_ms - 2 * HOUR_MS)
    return result


def print_verify(result: VerifyResult, out: Callable[[str], None] = print) -> int:
    out(
        f"WERYFIKACJA E4-10: {result.matched}/{result.sampled} świec identycznych z giełdą, "
        f"{len(result.mismatched)} różnych, {len(result.missing_at_source)} już niedostępnych "
        f"na giełdzie, {len(result.errors)} błędów zapytań"
    )
    out(
        f"WERYFIKACJA E4-11: {result.agg_periods} okresów 4 h, "
        f"{len(result.agg_mismatched)} niezgodnych z giełdą, {result.agg_unmatched} bez świecy "
        "na giełdzie"
    )
    for line in (result.mismatched + result.agg_mismatched + result.errors)[:30]:
        out(f"  - {line}")
    out(f"WERYFIKACJA WYNIK: {'OK' if result.ok else 'NIE SPEŁNIA KRYTERIÓW'}")
    return 0 if result.ok else 1
