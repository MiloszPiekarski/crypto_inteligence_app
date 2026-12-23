"""Wykresy przyszłości i kalkulator stopu (ADR-0011, E19b, pkt 6 i 7; krok S3).

Symulacja ścieżek ceny na H godzin (24 h albo 168 h) z historii pary, bez modelu kierunku:

- zwroty logarytmiczne 1 h z ostatnich `WINDOW_H` = 720 godzin (30 dni), wycentrowane
  (średnia 0: wykres pokazuje rozrzut, nie kierunek);
- zmienność bieżąca: EWMA kwadratów zwrotów (λ = 0,94, RiskMetrics) na całej dostępnej
  historii; zwroty z okna przeskalowane przez σ_EWMA / σ_okna (zamiast GARCH z karty E19b:
  jeden parametr bez dopasowania, stabilny na krótkiej historii; decyzja asystenta, zgoda
  ogólna właściciela 13.12.2026);
- `N_SIMS` = 2000 ścieżek bootstrapem (losowanie godzin ze zwracaniem, stałe ziarno z chwili
  ostatniej świecy, więc wynik jest powtarzalny); kwantyle ceny w każdym kroku (5, 25, 50,
  75, 95%), `N_SHOWN` = 100 ścieżek do rysowania, szansa dotknięcia poziomów (najniższa cena
  w horyzoncie ≤ cena · (1 − x) albo najwyższa ≥ cena · (1 + x)) dla siatki `TOUCH_GRID`;
- z `highs` i `lows` każda wylosowana godzina niesie też swój knot (najwyższą i najniższą cenę
  względem poprzedniego zamknięcia, przeskalowane tak samo), więc dotknięcie liczy się
  z knotów, jak stop na giełdzie; bez nich tylko z zamknięć, co zaniża szansę o 4–7 pkt proc.
  (audyt 14.12.2026, W2).

Funkcja jest czysta (wejście: zamknięcia rosnąco), wartości referencyjne liczy test.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from functools import cache
from importlib.resources import files
from typing import Any, cast

import numpy as np

WINDOW_H = 720
EWMA_LAMBDA = 0.94
N_SIMS = 2000
N_SHOWN = 100
LEVELS = (0.05, 0.25, 0.5, 0.75, 0.95)
TOUCH_GRID = (0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3)
HOUR_MS = 3_600_000


@dataclass(frozen=True, slots=True)
class FuturePaths:
    hours: int
    step_hours: int
    price: float
    sigma_h: float  # σ 1 h po skalowaniu (EWMA)
    steps: tuple[int, ...]  # godziny od teraz (0 … H co step)
    quantiles: tuple[tuple[float, ...], ...]  # [poziom][krok], ceny
    paths: tuple[tuple[float, ...], ...]  # [ścieżka][krok], ceny
    touch_down: tuple[float, ...]  # P(min ≤ cena·(1−x)) dla TOUCH_GRID
    touch_up: tuple[float, ...]  # P(max ≥ cena·(1+x))
    vol_daily_median_30d: float = math.nan  # mediana σ 1 h z 30 kolejnych dób (prognoza wahań)
    recal_bucket: str | None = None  # koszyk wahań mapy rekalibracji (S27c); None: bez mapy


@cache
def _recal_doc() -> dict[str, Any]:
    """Mapa rekalibracji wachlarza i szans dotknięcia (S27c, decyzja S47;
    `docs/praca/raport-sygnaly-s27c-pomiar.md`, warianty R2 i T1b): w każdym koszyku wahań
    poziomy kwantyli, na których czytamy pasma (np. „90%” z poziomów 0,0095 i 0,9865 zamiast
    0,05 i 0,95), i mapa surowej szansy dotknięcia z symulacji na szansę zmierzoną."""
    text = files("goatcash.signals").joinpath("config/future_recal.json").read_text("utf-8")
    return cast(dict[str, Any], json.loads(text))


def recal_map(hours: int, sigma_h: float, vol_median: float) -> tuple[str, dict[str, Any]] | None:
    """Koszyk wahań i jego mapa; None, gdy koszyk nieznany albo brak mapy (wtedy bez zmian)."""
    doc = _recal_doc()
    b = bucket_of(sigma_h, vol_median, cast(list[float], doc["bucket_edges"]))
    m = cast(dict[str, Any], doc["horizons"].get(str(hours), {})).get(b) if b else None
    return None if b is None or m is None else (b, cast(dict[str, Any], m))


def _recal_touch(
    raw: Sequence[float], knots: Sequence[float], mapped: Sequence[float]
) -> tuple[float, ...]:
    """Surowa szansa z symulacji → szansa zmierzona (interpolacja liniowa po węzłach mapy)."""
    out = np.interp(np.asarray(raw), np.asarray(knots), np.asarray(mapped))
    return tuple(float(min(max(v, 0.0), 1.0)) for v in out)


def ewma_sigma(returns: np.ndarray, lam: float = EWMA_LAMBDA) -> float:
    """σ EWMA: v_t = λ·v_{t−1} + (1−λ)·r_t², start od wariancji z próby pierwszych 24 zwrotów."""
    if returns.shape[0] < 24:  # noqa: PLR2004
        raise ValueError("za mało zwrotów")
    v = float(np.var(returns[:24], ddof=1))
    for r in returns[24:]:
        v = lam * v + (1 - lam) * float(r) ** 2
    return math.sqrt(v)


def hour_moves(
    arr: np.ndarray,
    ts_ms: Sequence[int] | None,
    highs: Sequence[float] | None,
    lows: Sequence[float] | None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Zwroty zamknięć 1 h oraz knot w górę i w dół względem poprzedniego zamknięcia (bez
    knotów: część dodatnia i ujemna zwrotu); bez godzin po luce, gdy podano `ts_ms`."""
    log_c = np.log(arr)
    r_all = np.diff(log_c)
    if highs is not None and lows is not None:
        hi = np.asarray(highs, dtype=np.float64)
        lo = np.asarray(lows, dtype=np.float64)
        if hi.shape != arr.shape or lo.shape != arr.shape:
            raise ValueError("highs, lows i closes różnej długości")
        if not (np.all(np.isfinite(hi)) and np.all(np.isfinite(lo)) and np.all(lo > 0)):
            raise ValueError("knot nieskończony albo ≤ 0")
        # knot godziny względem poprzedniego zamknięcia, nie mniej niż sam zwrot zamknięcia
        u_all = np.maximum(np.log(hi[1:]) - log_c[:-1], np.maximum(r_all, 0.0))
        d_all = np.minimum(np.log(lo[1:]) - log_c[:-1], np.minimum(r_all, 0.0))
    else:
        u_all = np.maximum(r_all, 0.0)
        d_all = np.minimum(r_all, 0.0)
    if ts_ms is not None:
        ts = np.asarray(ts_ms, dtype=np.int64)
        if ts.shape[0] != arr.shape[0]:
            raise ValueError("ts_ms i closes różnej długości")
        keep = np.diff(ts) == HOUR_MS
        r_all, u_all, d_all = r_all[keep], u_all[keep], d_all[keep]
    return r_all, u_all, d_all


def simulate(  # noqa: PLR0913 (kolumny świec)
    closes: Sequence[float],
    hours: int,
    *,
    seed: int,
    ts_ms: Sequence[int] | None = None,
    highs: Sequence[float] | None = None,
    lows: Sequence[float] | None = None,
    recalibrate: bool = False,
) -> FuturePaths:
    """Ścieżki z zamknięć 1 h rosnąco (ostatnie = cena teraz). Z `ts_ms` (początki świec)
    zwroty tylko między kolejnymi godzinami (zwrot przez lukę pominięty); z `highs` i `lows`
    dotknięcie poziomów z knotów świec. `recalibrate` (S27c, wykres na stronie): pasma czytane
    na poziomach z mapy koszyka wahań i szanse dotknięcia przez mapę zmierzoną na świecach
    (symulacja trzyma zmienność stałą, a ta wraca do średniej: w spokoju pasmo było za wąskie,
    w burzy za szerokie)."""
    if hours not in (24, 168):
        raise ValueError("horyzont 24 h albo 168 h")
    arr = np.asarray(closes, dtype=np.float64)
    if not np.all(np.isfinite(arr)) or np.any(arr <= 0):
        raise ValueError("cena nieskończona albo ≤ 0")
    r_all, u_all, d_all = hour_moves(arr, ts_ms, highs, lows)
    if r_all.shape[0] < WINDOW_H:
        raise ValueError("za mało świec (30 dni)")
    window = r_all[-WINDOW_H:]
    vol_median = float(np.median(window.reshape(-1, 24).std(axis=1, ddof=1)))
    mean = window.mean()
    window = window - mean
    sd = float(window.std(ddof=1))
    if not sd > 0:
        raise ValueError("zerowa zmienność")
    sigma = ewma_sigma(r_all)
    scale = sigma / sd
    scaled = window * scale
    up_w = (u_all[-WINDOW_H:] - mean) * scale
    down_w = (d_all[-WINDOW_H:] - mean) * scale
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, scaled.shape[0], size=(N_SIMS, hours))
    draws = scaled[pick]
    cum = np.cumsum(draws, axis=1)
    log_paths = np.concatenate([np.zeros((N_SIMS, 1)), cum], axis=1)
    price = float(arr[-1])
    prices = price * np.exp(log_paths)
    step = 1 if hours == 24 else 4  # noqa: PLR2004
    idx = np.arange(0, hours + 1, step)
    recal = recal_map(hours, sigma, vol_median) if recalibrate else None
    levels = LEVELS if recal is None else tuple(float(v) for v in recal[1]["levels"])
    q = np.quantile(prices[:, idx], levels, axis=0)
    # najniższa i najwyższa cena w godzinie = poprzednie zamknięcie ścieżki + knot tej godziny
    before = log_paths[:, :-1]
    low = price * np.exp(np.minimum((before + down_w[pick]).min(axis=1), 0.0))
    high = price * np.exp(np.maximum((before + up_w[pick]).max(axis=1), 0.0))
    down = tuple(float((low <= price * (1 - x)).mean()) for x in TOUCH_GRID)
    up = tuple(float((high >= price * (1 + x)).mean()) for x in TOUCH_GRID)
    if recal is not None:
        knots = cast(list[float], _recal_doc()["touch_knots_p"])
        down = _recal_touch(down, knots, cast(list[float], recal[1]["touch_down"]))
        up = _recal_touch(up, knots, cast(list[float], recal[1]["touch_up"]))
    shown = prices[:N_SHOWN][:, idx]
    return FuturePaths(
        hours=hours,
        step_hours=step,
        price=price,
        sigma_h=sigma,
        steps=tuple(int(i) for i in idx),
        quantiles=tuple(tuple(float(v) for v in row) for row in q),
        paths=tuple(tuple(float(v) for v in row) for row in shown),
        touch_down=down,
        touch_up=up,
        vol_daily_median_30d=vol_median,
        recal_bucket=None if recal is None else recal[0],
    )


@dataclass(frozen=True, slots=True)
class FutureCheck:
    """Sprawdzenie symulacji na prawdziwych świecach (`ml/sygnaly/kalibracja_przyszlosci.py`,
    audyt 14.12.2026, W2; recenzja S24): pokrycie pasm, błąd szans dotknięcia na poziomach do
    5% (tam stoi stop), największe zaniżenie szansy w dół i w górę oraz rzadkie ruchy."""

    period_from: date
    period_to: date
    cases: int
    pairs: int
    coverage_90: float  # odsetek, w którym cena po H była między kwantylami 5 i 95%
    coverage_50: float  # między kwantylami 25 i 75%
    touch_mean_abs_error: float  # średni |przewidziana − zrealizowana| na poziomach do 5%
    down_underestimate_max: float  # największe (zrealizowana − przewidziana), ruch w dół
    up_underestimate_max: float
    rare_predicted: float  # przypadki z przewidzianą szansą < 10%: średnia przewidziana
    rare_realized: float  # … i odsetek, w którym poziom naprawdę został dotknięty


@dataclass(frozen=True, slots=True)
class RegimeCheck:
    """Wachlarz i szanse dotknięcia w jednym stanie rynku (S27e, etykiety z walk-forward):
    pokrycie pasma 90% i największy błąd szansy dotknięcia w teście; `reliable` tylko przy
    pokryciu w ±3 pkt i błędzie ≤ 3 pkt (`ml/sygnaly/s27e_sprawdzenie.py`)."""

    regime: str
    days: int
    coverage_90: float
    touch_max_abs_error: float
    reliable: bool


def load_regime_check(hours: int, regime: str | None) -> RegimeCheck | None:
    """Wynik testu w stanie `regime` (nazwa z agenta Reżim); None bez stanu albo pomiaru."""
    if regime is None:
        return None
    text = files("goatcash.signals").joinpath("config/future_check.json").read_text("utf-8")
    doc = cast(dict[str, Any], json.loads(text))
    by = cast(dict[str, Any], doc["horizons"][str(hours)].get("by_regime", {}))
    cell = cast(dict[str, Any] | None, by.get(regime))
    if cell is None:
        return None
    return RegimeCheck(
        regime=regime,
        days=int(cell["days"]),
        coverage_90=float(cell["coverage_90"]),
        touch_max_abs_error=float(cell["touch_max_abs_error"]),
        reliable=bool(cell["reliable"]),
    )


def load_future_check(hours: int) -> FutureCheck:
    text = files("goatcash.signals").joinpath("config/future_check.json").read_text("utf-8")
    doc = cast(dict[str, Any], json.loads(text))
    h = cast(dict[str, Any], doc["horizons"][str(hours)])
    per = cast(dict[str, str], h["period"])
    return FutureCheck(
        period_from=date.fromisoformat(per["from"]),
        period_to=date.fromisoformat(per["to"]),
        cases=int(h["cases"]),
        pairs=int(h["pairs"]),
        coverage_90=float(h["coverage_90"]),
        coverage_50=float(h["coverage_50"]),
        touch_mean_abs_error=float(h["touch_mean_abs_error"]),
        down_underestimate_max=float(h["down_underestimate_max"]),
        up_underestimate_max=float(h["up_underestimate_max"]),
        rare_predicted=float(h["rare_predicted"]),
        rare_realized=float(h["rare_realized"]),
    )


@dataclass(frozen=True, slots=True)
class Band:
    level: float  # obiecana pewność (0,9 = 90%)
    low: float | None  # cena; None = bez dolnej granicy (prognoza jednostronna „nie powyżej”)
    high: float | None
    measured: float  # pokrycie w sprawdzeniu walk-forward (poza próbą), w bieżącym koszyku
    cases: int
    worst_year: float  # najniższe pokrycie roczne
    months: int  # miesiące testu (przypadki w miesiącu są zależne)
    key: str = ""  # klucz prognozy z pomiaru (`dwustronne_0.9`, `nie_dotknie_ponizej_0.95` …)
    live: LiveStat | None = None  # rozliczenia na żywo (krok S14), None: bez dziennika


@dataclass(frozen=True, slots=True)
class LiveStat:
    """Wynik prognozy jednego klucza i horyzontu na żywo (krok S14, decyzja S32): rozliczenia
    z ostatnich `LIVE_DAYS` dni (wszystkie pary i koszyki wahań) do pokazania na stronie
    i stan strażnika z całej historii dziennika (`forecast_ledger.guard`)."""

    cases: int
    hits: int
    days: int  # różne dni (UTC) decyzji: przypadki z jednego dnia są zależne
    first_ms: int  # najstarsza decyzja w oknie
    off: bool = False  # strażnik: na żywo trafia rzadziej, niż obiecuje (CUSUM, S32)


LIVE_DAYS = 90


def live_off(stat: LiveStat | None) -> bool:
    """Czy prognoza przestała trzymać obiecaną pewność na żywo (stan strażnika dziennika)."""
    return stat is not None and stat.off


# Reguła pokazywania prognoz (krok S10, decyzja S27; recenzja S10a, D1 i W2): prognoza trafia na
# stronę tylko wtedy, gdy w sprawdzeniu walk-forward w bieżącym koszyku zmienności trafiała
# najwyżej 1 pkt proc. rzadziej, niż obiecuje, w każdym roku najwyżej 5 pkt proc. rzadziej,
# a dolna granica 95% przedziału z bootstrapu blokowego (bloki 3 miesięcy) jest najwyżej
# 2 pkt proc. poniżej obietnicy. Brak któregoś pomiaru = prognoza niepokazywana.
RELIABLE_TOL = 0.01
RELIABLE_YEAR_TOL = 0.05
RELIABLE_CI_TOL = 0.02
MONTH_HOURS = 720
BUCKETS = ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie")


def reliable(level: float, entry: dict[str, Any]) -> bool:
    """Czy prognoza z obiecaną pewnością `level` trzymała ją w teście (całość, każdy rok,
    dolna granica przedziału); bez pełnego pomiaru: nie."""
    years = cast(dict[str, float] | None, entry.get("by_year"))
    low = entry.get("ci_low")
    if not years or low is None or "coverage" not in entry:
        return False

    def short(x: float) -> float:  # niedobór w pkt proc., bez szumu zmiennoprzecinkowego
        return round(level - float(x), 9)

    return (
        short(entry["coverage"]) <= RELIABLE_TOL
        and all(short(v) <= RELIABLE_YEAR_TOL for v in years.values())
        and short(low) <= RELIABLE_CI_TOL
    )


def bucket_of(sigma_h: float, vol_median: float, edges: Sequence[float]) -> str | None:
    """Koszyk zmienności r = σ_EWMA / mediana σ dobowej z 30 dni (jak w eksperymencie);
    None, gdy r nieznane (wtedy bez prognoz)."""
    if not (math.isfinite(sigma_h) and math.isfinite(vol_median) and vol_median > 0):
        return None
    r = sigma_h / vol_median
    return BUCKETS[sum(1 for e in edges if r >= e)]


@dataclass(frozen=True, slots=True)
class ConfidentSet:
    """Prognozy conformal jednego horyzontu, tylko te, które trzymały pewność w teście."""

    hours: int
    bands: tuple[Band, ...]  # dwustronne 80, 90, 95%
    floors: tuple[Band, ...]  # „za H nie będzie niżej niż” 90 i 95%
    ceilings: tuple[Band, ...]  # „za H nie będzie wyżej niż” 90 i 95%
    touch_floors: tuple[Band, ...]  # „w ciągu H ani razu nie spadnie poniżej” 90 i 95% (S10)
    touch_ceilings: tuple[Band, ...]  # „w ciągu H ani razu nie wzrośnie powyżej” 90 i 95%
    omitted: int  # prognozy pominięte (test, publikacja makro albo wynik na żywo)
    months: int  # miesiące testu w tym koszyku (0: koszyk bez pomiaru)
    macro_omitted: int = 0  # w teście tak, ale nie w dni z publikacją makro (S13)
    live_omitted: int = 0  # w teście tak, ale na żywo za rzadko (S14)


@dataclass(frozen=True, slots=True)
class ConfidentView:
    """Prognozy z wysoką i prawdziwą pewnością (krok S8, decyzja S25; S10, decyzja S27): pasma
    conformal (cena · e^(q · σ_EWMA · √H), kwantyle q zwrotu standaryzowanego z przypadków
    wszystkich par z ostatnich 730 dni, w tym samym koszyku zmienności, o wyniku znanym na koniec
    danych; `ml/sygnaly/pasma_conformal.py`) z pokryciem zmierzonym poza próbą w tym koszyku,
    granice dotknięcia z minimum i maksimum ścieżki (dołki i szczyty świec), sekcja na 30 dni
    oraz prognoza wahań na dobę (σ_EWMA wobec mediany σ dobowej z 30 dni) z jej trafnością.
    Tylko prognozy spełniające `reliable`."""

    bands: tuple[Band, ...]
    floors: tuple[Band, ...]
    ceilings: tuple[Band, ...]
    touch_floors: tuple[Band, ...]
    touch_ceilings: tuple[Band, ...]
    omitted: int
    month: ConfidentSet | None  # 30 dni (te same σ i cena), None: brak w konfiguracji
    regime: str | None  # koszyk zmienności (`BUCKETS`), None: nieznany (bez prognoz)
    vol_higher: bool | None  # None: horyzont bez prognozy wahań (tylko 24 h)
    vol_accuracy: float | None
    vol_cases: int | None
    period_from: date
    period_to: date
    # krok S13 (decyzja S31): publikacja makro w horyzoncie; prognozy, które w takie dni nie
    # trzymały pewności, są pominięte (`macro_omitted`, część `omitted`)
    macro_event: MacroEvent | None = None
    macro_unknown: bool = False  # horyzont poza znanym kalendarzem: jak z publikacją
    macro_omitted: int = 0
    live_omitted: int = 0  # krok S14: pominięte, bo na żywo trafiały za rzadko (`live_off`)


def _conformal_doc() -> dict[str, Any]:
    text = files("goatcash.signals").joinpath("config/conformal.json").read_text("utf-8")
    return cast(dict[str, Any], json.loads(text))


def _quantiles(h: dict[str, Any], key: str) -> dict[float, float]:
    return {float(k): float(v) for k, v in cast(dict[str, Any], h[key]).items()}


_TWO, _ONE = (0.8, 0.9, 0.95), (0.9, 0.95)


@dataclass(frozen=True, slots=True)
class MacroEvent:
    """Publikacja makro z kalendarza (krok S13, decyzja S31)."""

    kind: str  # "FOMC" (decyzja Fed) albo "CPI" (inflacja w USA)
    at_ms: int


@cache
def macro_calendar() -> tuple[tuple[MacroEvent, ...], int]:
    """Kalendarz publikacji z pakietu (`config/macro_calendar.json`): zdarzenia rosnąco i chwila,
    do której kalendarz jest znany (ms UTC)."""
    text = files("goatcash.signals").joinpath("config/macro_calendar.json").read_text("utf-8")
    doc = cast(dict[str, Any], json.loads(text))

    def ms(iso: str) -> int:
        return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)

    events = sorted(
        (MacroEvent(str(e["kind"]), ms(str(e["at"]))) for e in doc["events"]),
        key=lambda e: e.at_ms,
    )
    return tuple(events), ms(str(doc["valid_until"]))


def macro_event_in(now_ms: int, hours: int) -> tuple[MacroEvent | None, bool]:
    """Pierwsza publikacja w [now, now + H) (publikacja dokładnie w chwili prognozy jest już po
    niej: świeca zamknięta w `now`) i czy horyzont wychodzi poza znany kalendarz (wtedy
    traktujemy go jak horyzont z publikacją; fail-closed). Tak samo jak w eksperymencie
    (`ml/sygnaly/przyczyny_s13.py`, `event_in_horizon`)."""
    events, valid_until = macro_calendar()
    end = now_ms + hours * HOUR_MS
    first = next((e for e in events if now_ms <= e.at_ms < end), None)
    return first, end > valid_until


def confident_set(  # noqa: PLR0913 (macro tylko nazwany)
    doc: dict[str, Any],
    hours: int,
    price: float,
    sigma_h: float,
    regime: str | None,
    *,
    macro: dict[str, Any] | None = None,
    live: Mapping[str, LiveStat] | None = None,
) -> ConfidentSet:
    """Prognozy horyzontu `hours` dla ceny `price`, zmienności godzinowej `sigma_h` i koszyka
    `regime` (kwantyle i pokrycie tego koszyka); bez koszyka żadnej prognozy. `macro`: pokrycie
    walk-forward przypadków z publikacją makro w horyzoncie **w tym samym koszyku**
    (`horizons.<H>.macro.by_bucket.<koszyk>.walk_forward`); gdy podane, prognoza musi przejść
    `reliable` także tam (brak pomiaru = nie pokazujemy), a pokrycie, najgorszy rok, przypadki
    i miesiące pochodzą z tego pomiaru (recenzja S13, B1 i W2). `live`: rozliczenia na żywo
    według klucza (krok S14); prognoza, która na żywo przestała trzymać pewność (`live_off`),
    jest pominięta (`live_omitted`), pozostałe niosą swój wynik na żywo."""
    total = len(_TWO) + 4 * len(_ONE)
    h = cast(dict[str, Any], doc["horizons"][str(hours)])
    per = cast(dict[str, Any], h["by_bucket"]).get(regime) if regime is not None else None
    if per is None:
        return ConfidentSet(hours, (), (), (), (), (), total, 0)
    q, qmin, qmax = (
        _quantiles(per, k) for k in ("quantiles_z", "quantiles_zmin", "quantiles_zmax")
    )
    wf = cast(dict[str, dict[str, Any]], per["walk_forward"])
    scale = sigma_h * math.sqrt(hours)

    def px(qs: dict[float, float], p: float) -> float:
        return price * math.exp(qs[round(p, 4)] * scale)

    dropped = {"macro": 0, "live": 0}

    def band(key: str, level: float, low: float | None, high: float | None) -> list[Band]:
        e = wf.get(key)
        if e is None or not reliable(level, e):
            return []
        if macro is not None:
            me = cast(dict[str, Any] | None, macro.get(key))
            if me is None or not reliable(level, me):
                dropped["macro"] += 1
                return []
            e = me  # liczby na stronie z dni z publikacją, nie ze wszystkich dni koszyka
        stat = None if live is None else live.get(key)
        if live_off(stat):
            dropped["live"] += 1
            return []
        years = cast(dict[str, float], e["by_year"])
        return [
            Band(
                level, low, high, float(e["coverage"]), int(e["cases"]),
                float(min(years.values())), int(e["months"]), key, stat,
            )
        ]  # fmt: skip

    out = ConfidentSet(
        hours=hours,
        bands=tuple(
            b
            for a in _TWO
            for b in band(f"dwustronne_{a}", a, px(q, (1 - a) / 2), px(q, 1 - (1 - a) / 2))
        ),
        floors=tuple(b for a in _ONE for b in band(f"nie_ponizej_{a}", a, px(q, 1 - a), None)),
        ceilings=tuple(b for a in _ONE for b in band(f"nie_powyzej_{a}", a, None, px(q, a))),
        touch_floors=tuple(
            b for a in _ONE for b in band(f"nie_dotknie_ponizej_{a}", a, px(qmin, 1 - a), None)
        ),
        touch_ceilings=tuple(
            b for a in _ONE for b in band(f"nie_dotknie_powyzej_{a}", a, None, px(qmax, a))
        ),
        omitted=0,
        months=max(int(e["months"]) for e in wf.values()),
    )
    shown = sum(
        len(x) for x in (out.bands, out.floors, out.ceilings, out.touch_floors, out.touch_ceilings)
    )
    return replace(
        out, omitted=total - shown, macro_omitted=dropped["macro"], live_omitted=dropped["live"]
    )


def live_by_key(
    live: Mapping[tuple[int, str], LiveStat] | None, hours: int
) -> dict[str, LiveStat] | None:
    """Rozliczenia na żywo jednego horyzontu (klucz prognozy → wynik)."""
    if live is None:
        return None
    return {k: v for (h, k), v in live.items() if h == hours}


def confident(
    f: FuturePaths, now_ms: int, live: Mapping[tuple[int, str], LiveStat] | None = None
) -> ConfidentView:
    """Prognozy z pewnością w chwili `now_ms` (koniec ostatniej świecy). Gdy w horyzoncie
    wypada publikacja makro (FOMC, CPI) albo horyzont wychodzi poza znany kalendarz, a dla
    tego horyzontu jest pomiar dni z publikacją (`macro`: 24 h i 7 dni, w każdym koszyku
    wahań), pokazujemy tylko prognozy, które w takie dni w tym koszyku też trzymały pewność,
    z liczbami z tego pomiaru (krok S13, decyzja S31). `macro_unknown` tylko dla horyzontu
    z filtrem (recenzja S13, W4). `live`: rozliczenia z dziennika prognoz (horyzont, klucz) →
    wynik na żywo; bez niego (dziennik zapisuje kandydatów) tylko test (krok S14)."""
    doc = _conformal_doc()
    h = cast(dict[str, Any], doc["horizons"][str(f.hours)])
    regime = bucket_of(f.sigma_h, f.vol_daily_median_30d, cast(list[float], doc["bucket_edges"]))
    if regime is not None and regime not in h["by_bucket"]:
        regime = None  # koszyk bez pomiaru w konfiguracji: bez prognoz, nie „nie przeszły testu”
    event, unknown = macro_event_in(now_ms, f.hours)
    macro_doc = cast(dict[str, Any] | None, h.get("macro"))
    unknown = unknown and macro_doc is not None
    macro: dict[str, Any] | None = None
    if macro_doc is not None and (event is not None or unknown):
        by_bucket = cast(dict[str, dict[str, Any]], macro_doc["by_bucket"])
        per_bucket = by_bucket.get(regime) if regime is not None else None
        macro = cast(dict[str, Any], per_bucket["walk_forward"]) if per_bucket else {}
    main = confident_set(
        doc, f.hours, f.price, f.sigma_h, regime, macro=macro, live=live_by_key(live, f.hours)
    )
    month_doc = cast(dict[str, Any] | None, doc["horizons"].get(str(MONTH_HOURS)))
    month = (
        confident_set(
            doc, MONTH_HOURS, f.price, f.sigma_h, regime, live=live_by_key(live, MONTH_HOURS)
        )
        if month_doc is not None and regime is not None and regime in month_doc["by_bucket"]
        else None
    )
    vol = cast(dict[str, Any] | None, h.get("volatility"))
    higher = (
        None
        if vol is None or not math.isfinite(f.vol_daily_median_30d)
        else f.sigma_h > f.vol_daily_median_30d
    )
    acc = None
    if vol is not None and higher is not None:
        acc = float(vol["when_high_predicted"] if higher else vol["when_low_predicted"])
    per = cast(dict[str, str], doc["period"])
    return ConfidentView(
        bands=main.bands,
        floors=main.floors,
        ceilings=main.ceilings,
        touch_floors=main.touch_floors,
        touch_ceilings=main.touch_ceilings,
        omitted=main.omitted,
        month=month,
        regime=regime,
        vol_higher=higher,
        vol_accuracy=acc,
        vol_cases=None if vol is None else int(vol["cases"]),
        period_from=date.fromisoformat(per["from"]),
        period_to=date.fromisoformat(per["to"]),
        macro_event=event,
        macro_unknown=unknown,
        macro_omitted=main.macro_omitted,
        live_omitted=main.live_omitted,
    )
