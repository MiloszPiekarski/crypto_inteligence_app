"""Dziennik prognoz na żywo i strażnik pewności (krok S14, decyzja S32).

Prognozy z pewnością (pasma conformal, granice dotknięcia, S8, S10, S13) obiecują pokrycie
zmierzone w teście. Dziennik zapisuje je przed faktem i rozlicza po czasie na prawdziwych
świecach, a strażnik ukrywa prognozę, która na żywo przestaje trzymać obiecaną pewność:

- zapis co 6 h (00, 06, 12 i 18 UTC, jak decyzje w teście `ml/sygnaly/pasma_conformal.py`)
  dla każdej pary i horyzontu 24 h i 7 dni (oraz 30 dni z wykresu 24 h): każda prognoza,
  która przeszła test (także w dni z publikacją makro), z flagą `shown` (czy strażnik
  pozwalał ją pokazać w chwili zapisu); te same świece i ta sama funkcja co API (`simulate`,
  `confident`), więc granice są dokładnie te, które widział użytkownik; para bez świecy
  decyzji jest ponawiana w tej samej godzinie (recenzja S14, W3);
- rozliczenie, gdy minie horyzont: świece od chwili decyzji przez H godzin (H kolejnych),
  `close` = zamknięcie ostatniej (pasma i prognozy „za H nie niżej / nie wyżej”), `touch` =
  najniższy dołek albo najwyższy szczyt (granice dotknięcia), jak w teście; brak pełnych
  świec dobę po terminie = `void`, liczone jak pudło (brak danych nie może poprawić wyniku;
  recenzja S14, W3); chwilę rozliczenia ustawia baza (wyzwalacz, recenzja S14, W2);
- strażnik (CUSUM Page'a z przyrostami testu SPRT Walda, α = β = 0,05): hipoteza zerowa
  „prognoza trzyma obiecaną pewność a”, alternatywa „trzyma a − 5 pkt proc.”. Pary są ze
  sobą silnie skorelowane (recenzja S14, B1: przy 20 parach liczonych osobno strażnik
  wyłączał dobrą prognozę przez 31% dni, a złą pokazywał przez 22%), więc obserwacją jest
  **dzień decyzji**, nie para: przyrost = x · ln(b/a) + (1 − x) · ln((1 − b)/(1 − a)), gdzie
  x = odsetek par trafionych tego dnia (b = a − 0,05). Dni z siatki bez nakładania
  (24 h: decyzje o 00:00, 7 dni: co 7. dzień, 30 dni: co 30. dzień od 1970-01-01). Alarm
  przy sumie > ln((1 − β)/α) ≈ 2,944 wyłącza prognozę; powrót wymaga dowodu dwa razy
  silniejszego (suma > 2 · 2,944), żeby prognoza nie migała. Strażnik łączy pary, koszyki
  wahań i dni z publikacją (wynik na żywo tak samo; strona to mówi); spadku o mniej niż ok.
  2,5 pkt proc. nie wykrywa (decyzja S32, recenzja S14, W5);
- strona pokazuje przy prognozie wynik na żywo z ostatnich `LIVE_DAYS` dni i ile prognoz
  ukrył strażnik.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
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
RETRY_EVERY_MS = 5 * 60_000  # ponowienie par bez świecy decyzji w tej samej godzinie
RETRY_UNTIL_MS = 50 * 60_000  # zapis musi się zmieścić w godzinie decyzji (CHECK w bazie)
FUTURE_CANDLES = 2000  # świece wykresu przyszłości (API: `GET /assets/{id}/future`)
HORIZONS = (24, 168)
VOID_AFTER_MS = DAY_MS  # brak pełnych świec dobę po terminie: zapis bez wyniku
GUARD_DROP = 0.05  # alternatywa: pewność niższa o 5 pkt proc.
GUARD_ALPHA = 0.05
GUARD_BETA = 0.05
GUARD_LIMIT = math.log((1 - GUARD_BETA) / GUARD_ALPHA)  # ≈ 2,944
GUARD_REENTRY = 2.0  # powrót wymaga dowodu tyle razy silniejszego niż wyłączenie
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


def level_of(key: str) -> float:
    """Obiecana pewność z klucza (`dwustronne_0.9` → 0,9)."""
    kind_of(key)
    return float(key.rsplit("_", 1)[1])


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
        shown=not live_off(live.get((hours, b.key))),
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


def day_llr(level: float, cases: int, hits: int) -> float:
    """Przyrost logarytmu ilorazu wiarygodności za jeden dzień (alternatywa a − 5 pkt proc.):
    jedna obserwacja z odsetkiem trafionych par x (pary tego dnia jako jedna obserwacja;
    recenzja S14, B1)."""
    if cases <= 0:
        return 0.0
    b = level - GUARD_DROP
    x = hits / cases
    return x * math.log(b / level) + (1 - x) * math.log((1 - b) / (1 - level))


def guard(level: float, days: Iterable[tuple[int, int]]) -> bool:
    """Stan strażnika po dniach (przypadki, trafienia) w kolejności (True: wyłączona). CUSUM
    z przyrostami SPRT: dowód za alternatywą > `GUARD_LIMIT` wyłącza, dowód za hipotezą
    zerową > `GUARD_REENTRY` · `GUARD_LIMIT` włącza z powrotem."""
    off = False
    s = 0.0
    for cases, hits in days:
        x = day_llr(level, cases, hits)
        s = max(0.0, s + (-x if off else x))
        if s > GUARD_LIMIT * (GUARD_REENTRY if off else 1.0):
            off = not off
            s = 0.0
    return off


def on_grid(horizon_h: int, made_ms: int) -> bool:
    """Czy zapis należy do siatki obserwacji strażnika (bez nakładania w obrębie pary)."""
    if made_ms % DAY_MS != 0:
        return False
    return (made_ms // DAY_MS) % THIN_DAYS[horizon_h] == 0


@dataclass(frozen=True, slots=True)
class WindowAgg:
    """Rozliczone zapisy jednego klucza w oknie `LIVE_DAYS` dni (`void` jak pudło)."""

    cases: int
    hits: int
    days: int
    first_ms: int


@dataclass(frozen=True, slots=True)
class GuardInputs:
    window: dict[tuple[int, str], WindowAgg] = field(default_factory=lambda: {})
    # dni z siatki w kolejności: (dzień ms, przypadki, trafienia)
    grid: dict[tuple[int, str], list[tuple[int, int, int]]] = field(default_factory=lambda: {})


def aggregate(settled: Iterable[StoredForecast], since_ms: int) -> GuardInputs:
    """Agregaty dla strażnika z rozliczonych zapisów (to samo liczy SQL w bazie)."""
    win: dict[tuple[int, str], list[StoredForecast]] = defaultdict(list)
    grid: dict[tuple[int, str], dict[int, list[int]]] = defaultdict(dict)
    for s in settled:
        if s.status == "open":
            continue
        r = s.record
        k = (r.horizon_h, r.key)
        if r.made_ms >= since_ms:
            win[k].append(s)
        if on_grid(r.horizon_h, r.made_ms):
            cell = grid[k].setdefault(r.made_ms, [0, 0])
            cell[0] += 1
            cell[1] += int(s.status == "hit")
    return GuardInputs(
        window={
            k: WindowAgg(
                cases=len(v),
                hits=sum(1 for s in v if s.status == "hit"),
                days=len({s.record.made_ms // DAY_MS for s in v}),
                first_ms=min(s.record.made_ms for s in v),
            )
            for k, v in win.items()
        },
        grid={k: [(d, c[0], c[1]) for d, c in sorted(v.items())] for k, v in grid.items()},
    )


def live_stats(inputs: GuardInputs) -> dict[tuple[int, str], LiveStat]:
    """Wynik na żywo każdego klucza: okno `LIVE_DAYS` dni i strażnik z całej historii dni."""
    out: dict[tuple[int, str], LiveStat] = {}
    for k in sorted(set(inputs.window) | set(inputs.grid)):
        w = inputs.window.get(k, WindowAgg(0, 0, 0, 0))
        days = [(c, h) for _, c, h in inputs.grid.get(k, [])]
        out[k] = LiveStat(
            cases=w.cases,
            hits=w.hits,
            days=w.days,
            first_ms=w.first_ms,
            off=guard(level_of(k[1]), days),
        )
    return out


class ForecastStore(Protocol):
    def insert_forecasts(self, rs: Sequence[ForecastRecord], *, now_ms: int) -> int: ...
    def open_forecasts(self, due_before_ms: int) -> list[StoredForecast]: ...
    def settle_forecast(self, forecast_id: int, status: str, observed: float | None) -> None: ...
    def guard_inputs(self, since_ms: int) -> GuardInputs: ...
    def save_guard(self, stats: Mapping[tuple[int, str], LiveStat], *, now_ms: int) -> None: ...


class BarSource(Protocol):
    def bars(self, asset: str, quote: str, since_ms: int, until_ms: int) -> list[Bar]: ...
    def last_bars(self, asset: str, quote: str, until_ms: int, limit: int) -> list[Bar]: ...


@dataclass
class ForecastRun:
    settled: int = 0
    void: int = 0
    recorded: int = 0
    skipped: list[str] = field(default_factory=lambda: [])  # pary bez świecy decyzji
    hidden: int = 0  # zapisy ukryte przez strażnika


class ForecastJob:
    """Krok workera co godzinę: rozliczenie, zapis co 6 h (z ponowieniem par bez świecy
    decyzji w tej godzinie) i stan strażnika."""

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
        self._pending: tuple[int, list[str], int] | None = None  # (decyzja, pary, próba)

    def settle(self, now_ms: int, run: ForecastRun) -> None:
        cache: dict[tuple[str, str, int, int], list[Bar]] = {}
        for s in self.store.open_forecasts(now_ms):
            r = s.record
            key = (r.asset, r.quote, r.made_ms, r.due_ms)
            if key not in cache:
                cache[key] = self.source.bars(r.asset, r.quote, r.made_ms, r.due_ms)
            status, x = observe(r, cache[key], now_ms)
            if status == "open":
                continue
            self.store.settle_forecast(s.forecast_id, status, x)
            if status == "void":
                run.void += 1
            else:
                run.settled += 1

    def record(
        self,
        made_ms: int,
        live: Mapping[tuple[int, str], LiveStat],
        run: ForecastRun,
        assets: Sequence[str],
    ) -> list[ForecastRecord]:
        out: list[ForecastRecord] = []
        for asset in assets:
            bars = self.source.last_bars(asset, self.quote, made_ms, FUTURE_CANDLES)
            if not bars or bars[-1].ts_ms != made_ms - HOUR_MS:
                run.skipped.append(asset)  # bez świecy decyzji: ponowienie w tej godzinie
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
                    break  # za mało historii: API też nie pokazuje wykresu
                out += records(asset, self.quote, self._view(f, made_ms), hours, made_ms,
                               f.price, live)  # fmt: skip
        return out

    def retry_due(self, now_ms: int) -> bool:
        """Czy ponowić zapis par, którym w tej godzinie decyzji brakowało świecy."""
        if self._pending is None:
            return False
        made, pairs, last = self._pending
        return bool(pairs) and now_ms - made < RETRY_UNTIL_MS and now_ms - last >= RETRY_EVERY_MS

    def run(self, now_ms: int) -> ForecastRun:
        """Pełny krok (rozliczenie, zapis w godzinie decyzji, strażnik) albo, gdy `retry_due`,
        tylko ponowiony zapis par bez świecy decyzji."""
        run = ForecastRun()
        made_ms = now_ms // HOUR_MS * HOUR_MS
        retry = self.retry_due(now_ms)
        if not retry:
            self.settle(now_ms, run)
        live = live_stats(self.store.guard_inputs(made_ms - LIVE_DAYS * DAY_MS))
        due = made_ms % (RECORD_EVERY_H * HOUR_MS) == 0 and now_ms - made_ms < RETRY_UNTIL_MS
        if due:
            pending = self._pending
            assets = pending[1] if retry and pending is not None else self.assets
            rs = self.record(made_ms, live, run, assets)
            run.recorded = self.store.insert_forecasts(rs, now_ms=now_ms)
            run.hidden = sum(1 for r in rs if not r.shown)
            self._pending = (made_ms, list(run.skipped), now_ms)
        else:
            self._pending = None
        if not retry:
            self.store.save_guard(live, now_ms=now_ms)
        return run


class InMemoryForecastStore:
    """Dziennik w pamięci (testy): ten sam kontrakt co tabele `forecast_ledger` i
    `forecast_guard` (także zerowanie kluczy spoza wyniku, recenzja S14, B2)."""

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

    def guard_inputs(self, since_ms: int) -> GuardInputs:
        return aggregate(self.rows, since_ms)

    def save_guard(self, stats: Mapping[tuple[int, str], LiveStat], *, now_ms: int) -> None:
        zero = {k: LiveStat(0, 0, 0, 0, off=False) for k in self.guard if k not in stats}
        self.guard = {**zero, **stats}
