"""Dziennik prognoz na żywo i strażnik pewności (krok S14, decyzja S32).

Prognozy z pewnością (pasma conformal, granice dotknięcia, S8, S10, S13) obiecują pokrycie
zmierzone w teście. Dziennik zapisuje je przed faktem i rozlicza po czasie na prawdziwych
świecach, a strażnik ukrywa prognozę, która na żywo przestaje trzymać obiecaną pewność:

- zapis co 6 h (00, 06, 12 i 18 UTC, jak decyzje w teście `ml/sygnaly/pasma_conformal.py`)
  dla każdej pary i horyzontu 24 h i 7 dni (oraz 30 dni z wykresu 24 h): każda prognoza,
  która przeszła test (także w dni z publikacją makro), z flagą `shown` (czy strona ją
  pokazała, czy ukrył ją strażnik); te same świece i ta sama funkcja co API
  (`simulate`, `confident`), więc granice są dokładnie te, które widział użytkownik;
- rozliczenie, gdy minie horyzont: świece od chwili decyzji przez H godzin (H kolejnych),
  `close` = zamknięcie ostatniej (pasma i prognozy „za H nie niżej / nie wyżej”), `touch` =
  najniższy dołek albo najwyższy szczyt (granice dotknięcia), jak w teście; brak pełnych
  świec dobę po terminie = `void` (bez wyniku, liczone osobno);
- strażnik (CUSUM Page'a z przyrostami testu SPRT Walda, α = β = 0,05): hipoteza zerowa
  „prognoza trzyma obiecaną pewność a”, alternatywa „trzyma a − 5 pkt proc.”; przyrost
  ln(b/a) za trafienie i ln((1 − b)/(1 − a)) za pudło (b = a − 0,05), alarm przy sumie
  > ln((1 − β)/α) ≈ 2,944 wyłącza prognozę, ten sam test z odwrotnym znakiem włącza ją
  z powrotem. Obserwacje bez nakładania w obrębie pary (24 h: decyzje o 00:00, 7 dni:
  co 7. dzień, 30 dni: co 30. dzień, licząc dni od 1970-01-01), wszystkie pary razem
  w kolejności terminu. Pary są ze sobą skorelowane, więc alarm przychodzi szybciej, niż
  wynikałoby z niezależnych obserwacji: to błąd w stronę ukrycia, nie pokazania prognozy;
- strona pokazuje przy prognozie wynik na żywo z ostatnich `LIVE_DAYS` dni (wszystkie
  rozliczone zapisy) i ile prognoz ukrył strażnik.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from goatcash.signals._impl.paths import (
    HOUR_MS,
    LIVE_DAYS,
    MONTH_HOURS,
    Band,
    ConfidentSet,
    ConfidentView,
    LiveStat,
    confident,
    live_off,
    simulate,
)
from goatcash.signals._impl.settle import Bar

DAY_MS = 24 * HOUR_MS
RECORD_EVERY_H = 6
FUTURE_CANDLES = 2000  # świece wykresu przyszłości (API: `GET /assets/{id}/future`)
HORIZONS = (24, 168)
VOID_AFTER_MS = DAY_MS  # brak pełnych świec dobę po terminie: zapis bez wyniku
GUARD_DROP = 0.05  # alternatywa: pewność niższa o 5 pkt proc.
GUARD_ALPHA = 0.05
GUARD_BETA = 0.05
GUARD_LIMIT = math.log((1 - GUARD_BETA) / GUARD_ALPHA)  # ≈ 2,944
THIN_DAYS = {24: 1, 168: 7, MONTH_HOURS: 30}  # siatka obserwacji strażnika (dni)

PREFIXES = (
    "nie_dotknie_ponizej_",
    "nie_dotknie_powyzej_",
    "dwustronne_",
    "nie_ponizej_",
    "nie_powyzej_",
)


def kind_of(key: str) -> str:
    """`touch` (granica dotknięcia: dołek albo szczyt w horyzoncie) albo `close`."""
    if not key.startswith(PREFIXES):
        raise ValueError(f"nieznany klucz prognozy {key!r}")
    return "touch" if key.startswith("nie_dotknie_") else "close"


@dataclass(frozen=True, slots=True)
class ForecastRecord:
    asset: str
    quote: str
    horizon_h: int
    key: str
    level: float
    made_ms: int  # chwila decyzji (koniec ostatniej zamkniętej świecy)
    price: float
    low: float | None
    high: float | None
    regime: str
    macro: bool  # prognoza z filtrem publikacji makro (S13)
    shown: bool  # pokazana na stronie (False: ukrył ją strażnik)

    @property
    def due_ms(self) -> int:
        return self.made_ms + self.horizon_h * HOUR_MS


@dataclass(frozen=True, slots=True)
class StoredForecast:
    record: ForecastRecord
    forecast_id: int
    status: str  # open | hit | miss | void
    observed: float | None


def _from_band(  # noqa: PLR0913, PLR0917 (pola zapisu)
    b: Band, asset: str, quote: str, hours: int, made_ms: int, price: float, regime: str,
    *, macro: bool, live: Mapping[tuple[int, str], LiveStat],
) -> ForecastRecord:  # fmt: skip
    if not b.key:
        raise ValueError("prognoza bez klucza")
    return ForecastRecord(
        asset=asset,
        quote=quote,
        horizon_h=hours,
        key=b.key,
        level=b.level,
        made_ms=made_ms,
        price=price,
        low=b.low,
        high=b.high,
        regime=regime,
        macro=macro,
        shown=not live_off(b.level, live.get((hours, b.key))),
    )


def _bands(s: ConfidentSet | ConfidentView) -> Iterable[Band]:
    yield from s.bands
    yield from s.floors
    yield from s.ceilings
    yield from s.touch_floors
    yield from s.touch_ceilings


def records(  # noqa: PLR0913, PLR0917 (wejście wykresu i wynik strażnika)
    asset: str,
    quote: str,
    view: ConfidentView,
    hours: int,
    made_ms: int,
    price: float,
    live: Mapping[tuple[int, str], LiveStat],
) -> list[ForecastRecord]:
    """Zapisy z kandydatów (`confident(f, now)` bez wyniku na żywo: wszystkie prognozy, które
    przeszły test) z flagą `shown` ze stanu strażnika. Sekcja 30 dni tylko z wykresu 24 h."""
    if view.regime is None:
        return []
    macro = view.macro_event is not None or view.macro_unknown
    out = [
        _from_band(b, asset, quote, hours, made_ms, price, view.regime, macro=macro, live=live)
        for b in _bands(view)
    ]
    if hours == 24 and view.month is not None:  # noqa: PLR2004
        out += [
            _from_band(
                b, asset, quote, MONTH_HOURS, made_ms, price, view.regime, macro=False, live=live
            )
            for b in _bands(view.month)
        ]
    return out


def observe(rec: ForecastRecord, bars: Sequence[Bar], now_ms: int) -> tuple[str, float | None]:
    """Wynik prognozy ze świec 1 h rosnąco: `open` (za wcześnie), `void` (brak pełnych świec
    dobę po terminie) albo `hit` / `miss` z wartością (zamknięcie, dołek albo szczyt)."""
    window = [b for b in bars if rec.made_ms <= b.ts_ms < rec.due_ms]
    full = len(window) == rec.horizon_h and all(
        b.ts_ms == rec.made_ms + i * HOUR_MS for i, b in enumerate(window)
    )
    if not full:
        return ("void", None) if now_ms >= rec.due_ms + VOID_AFTER_MS else ("open", None)
    if kind_of(rec.key) == "close":
        x = window[-1].close
        ok = (rec.low is None or x >= rec.low) and (rec.high is None or x <= rec.high)
    elif rec.low is not None:
        x = min(b.low for b in window)
        ok = x >= rec.low
    else:
        x = max(b.high for b in window)
        ok = rec.high is not None and x <= rec.high
    return ("hit" if ok else "miss"), x


def llr(level: float, hit: bool) -> float:
    """Przyrost logarytmu ilorazu wiarygodności (alternatywa a − 5 pkt proc. wobec a)."""
    b = level - GUARD_DROP
    return math.log(b / level) if hit else math.log((1 - b) / (1 - level))


def guard(level: float, outcomes: Iterable[bool]) -> bool:
    """Stan strażnika po obserwacjach (True: wyłączona). CUSUM z przyrostami SPRT: suma
    dowodów za alternatywą powyżej `GUARD_LIMIT` wyłącza, suma dowodów za hipotezą zerową
    powyżej tej samej granicy włącza z powrotem."""
    off = False
    s = 0.0
    for o in outcomes:
        x = llr(level, o)
        s = max(0.0, s + (-x if off else x))
        if s > GUARD_LIMIT:
            off = not off
            s = 0.0
    return off


def on_grid(horizon_h: int, made_ms: int) -> bool:
    """Czy zapis należy do siatki obserwacji strażnika (bez nakładania w obrębie pary)."""
    if made_ms % DAY_MS != 0:
        return False
    return (made_ms // DAY_MS) % THIN_DAYS[horizon_h] == 0


def live_stats(settled: Iterable[StoredForecast], now_ms: int) -> dict[tuple[int, str], LiveStat]:
    """Wynik na żywo każdego klucza: okno `LIVE_DAYS` dni (wszystkie rozliczone) i strażnik
    z całej historii (obserwacje z siatki, w kolejności terminu)."""
    since = now_ms - LIVE_DAYS * DAY_MS
    win: dict[tuple[int, str], list[StoredForecast]] = defaultdict(list)
    grid: dict[tuple[int, str], list[StoredForecast]] = defaultdict(list)
    levels: dict[tuple[int, str], float] = {}
    for s in settled:
        if s.status not in ("hit", "miss"):
            continue
        r = s.record
        k = (r.horizon_h, r.key)
        levels[k] = r.level
        if r.made_ms >= since:
            win[k].append(s)
        if on_grid(r.horizon_h, r.made_ms):
            grid[k].append(s)
    out: dict[tuple[int, str], LiveStat] = {}
    for k, level in levels.items():
        g = sorted(grid[k], key=lambda s: (s.record.due_ms, s.record.asset))
        w = win[k]
        out[k] = LiveStat(
            cases=len(w),
            hits=sum(1 for s in w if s.status == "hit"),
            days=len({s.record.made_ms // DAY_MS for s in w}),
            first_ms=min((s.record.made_ms for s in w), default=0),
            off=guard(level, (s.status == "hit" for s in g)),
        )
    return out


class ForecastStore(Protocol):
    def insert_forecasts(self, rs: Sequence[ForecastRecord], *, now_ms: int) -> int: ...
    def open_forecasts(self, due_before_ms: int) -> list[StoredForecast]: ...
    def settle_forecast(self, forecast_id: int, status: str, observed: float | None) -> None: ...
    def settled_forecasts(self, since_ms: int) -> list[StoredForecast]:
        """Rozliczone zapisy z decyzją od `since_ms` oraz wszystkie z siatki strażnika."""
        ...

    def save_guard(self, stats: Mapping[tuple[int, str], LiveStat], *, now_ms: int) -> None: ...


class BarSource(Protocol):
    def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]: ...
    def last_bars(self, asset: str, quote: str, until_ms: int, limit: int) -> list[Bar]: ...


@dataclass
class ForecastRun:
    settled: int = 0
    void: int = 0
    recorded: int = 0
    skipped: list[str] | None = None  # pary bez świecy decyzji albo bez historii
    hidden: int = 0  # zapisy ukryte przez strażnika


class ForecastJob:
    """Krok workera co godzinę: rozliczenie, zapis co 6 h i stan strażnika."""

    def __init__(
        self,
        store: ForecastStore,
        source: BarSource,
        assets: Sequence[str],
        *,
        quote: str,
        view: Callable[..., ConfidentView] = confident,
    ) -> None:
        self.store = store
        self.source = source
        self.assets = list(assets)
        self.quote = quote
        self._view = view

    def settle(self, now_ms: int, run: ForecastRun) -> None:
        for s in self.store.open_forecasts(now_ms):
            r = s.record
            status, x = observe(r, self.source.bars(r.asset, r.quote, r.made_ms, r.due_ms), now_ms)
            if status == "open":
                continue
            self.store.settle_forecast(s.forecast_id, status, x)
            if status == "void":
                run.void += 1
            else:
                run.settled += 1

    def record(
        self, made_ms: int, live: Mapping[tuple[int, str], LiveStat], run: ForecastRun
    ) -> list[ForecastRecord]:
        out: list[ForecastRecord] = []
        skipped: list[str] = []
        for asset in self.assets:
            bars = self.source.last_bars(asset, self.quote, made_ms, FUTURE_CANDLES)
            if not bars or bars[-1].ts_ms != made_ms - HOUR_MS:
                skipped.append(asset)  # bez świecy decyzji: API pokazywało starszą chwilę
                continue
            for hours in HORIZONS:
                try:
                    f = simulate(
                        [b.close for b in bars],
                        hours,
                        seed=bars[-1].ts_ms // HOUR_MS,
                        ts_ms=[b.ts_ms for b in bars],
                        highs=[b.high for b in bars],
                        lows=[b.low for b in bars],
                    )
                except ValueError:
                    skipped.append(asset)
                    break
                out += records(asset, self.quote, self._view(f, made_ms), hours, made_ms,
                               f.price, live)  # fmt: skip
        run.skipped = skipped
        return out

    def run(self, now_ms: int) -> ForecastRun:
        run = ForecastRun()
        self.settle(now_ms, run)
        made_ms = now_ms // HOUR_MS * HOUR_MS
        settled = self.store.settled_forecasts(made_ms - LIVE_DAYS * DAY_MS)
        live = live_stats(settled, made_ms)
        if made_ms % (RECORD_EVERY_H * HOUR_MS) == 0:
            rs = self.record(made_ms, live, run)
            run.recorded = self.store.insert_forecasts(rs, now_ms=now_ms)
            run.hidden = sum(1 for r in rs if not r.shown)
        self.store.save_guard(live, now_ms=now_ms)
        return run


class InMemoryForecastStore:
    """Dziennik w pamięci (testy): ten sam kontrakt co tabela `forecast_ledger`."""

    def __init__(self) -> None:
        self.rows: list[StoredForecast] = []
        self.guard: dict[tuple[int, str], LiveStat] = {}

    def insert_forecasts(self, rs: Sequence[ForecastRecord], *, now_ms: int) -> int:
        seen = {
            (s.record.asset, s.record.quote, s.record.horizon_h, s.record.key, s.record.made_ms)
            for s in self.rows
        }
        n = 0
        for r in rs:
            if not (r.made_ms <= now_ms < r.made_ms + HOUR_MS):
                raise ValueError("zapis poza godziną decyzji")
            k = (r.asset, r.quote, r.horizon_h, r.key, r.made_ms)
            if k in seen:
                continue
            seen.add(k)
            self.rows.append(StoredForecast(r, len(self.rows) + 1, "open", None))
            n += 1
        return n

    def open_forecasts(self, due_before_ms: int) -> list[StoredForecast]:
        return [s for s in self.rows if s.status == "open" and s.record.due_ms <= due_before_ms]

    def settle_forecast(self, forecast_id: int, status: str, observed: float | None) -> None:
        i = forecast_id - 1
        if self.rows[i].status != "open":
            raise ValueError("zapis już rozliczony")
        self.rows[i] = replace(self.rows[i], status=status, observed=observed)

    def settled_forecasts(self, since_ms: int) -> list[StoredForecast]:
        return [
            s
            for s in self.rows
            if s.status != "open"
            and (s.record.made_ms >= since_ms or on_grid(s.record.horizon_h, s.record.made_ms))
        ]

    def save_guard(self, stats: Mapping[tuple[int, str], LiveStat], *, now_ms: int) -> None:
        self.guard = dict(stats)
