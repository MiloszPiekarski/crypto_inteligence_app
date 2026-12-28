"""Zespół agentów (BA6): co mówią liczby o każdej parze, za i przeciw okazji.

Każdy agent podaje jedną liczbę ze źródłem i chwilą albo powód, dla którego jej nie ma. Nigdy nie
wstawia zera ani ostatniej znanej wartości. Czyste funkcje: te same dane dają te same dowody.

Dowód opisuje liczbę, a nie szansę na zysk: żaden agent nie ma zmierzonej przewagi. Dlatego ten
moduł nie wchodzi do silnika decyzji (`decision` go nie importuje), a progi `NOTABLE` są opisem
słownym („to już dużo”), a nie strategią dobraną do wyników. Zmiana progu = nowa `TEAM_VERSION`.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.brain._impl.decision import REGIME_NAMES, Direction, Regime
from goatcash.brain._impl.live import (
    BTC,
    DAY_MS,
    FUNDING_MAX_AGE_MS,
    HOUR_MS,
    MINUTE_MS,
    Snapshot,
    after_hole,
    per_eight_hours,
)
from goatcash.brain._impl.news import Known
from goatcash.brain._impl.tape import PairTape, Row, Tape
from goatcash.stream.api import CONTRACT, FLOW

LOG = logging.getLogger("goatcash.brain")

TEAM_VERSION = "team-1"
SCHEMA_VERSION = 1
HOUR, QUARTER, FOUR_HOURS = 60, 15, 240  # okna w minutach
COVERED = 0.9  # tyle minut okna musi być znanych, żeby liczba coś znaczyła
FRESH_MS = 3 * MINUTE_MS
SIGMA_ROWS, MIN_SIGMA_ROWS = 1_440, 720
MACRO_SOON_H = 2.0
EVEN = 0.01  # poniżej 1% nie mówimy, kto przeważa
MACRO_NAMES = {"FOMC": "decyzja Fed", "CPI": "dane o inflacji w USA"}
# Od tej wartości liczba jest warta uwagi; poniżej agent jest neutralny.
NOTABLE: Mapping[str, float] = MappingProxyType(
    {
        "trend": 1.0,  # zwykłych wahań z 4 h
        "vwap": 1.0,  # zwykłych wahań z godziny
        "bitcoin": 1.0,  # zwykłych wahań BTC z godziny
        "book": 0.15,  # (kupno − sprzedaż) / razem
        "flow": 0.10,  # (kupujący − sprzedający) / razem
        "spread": 10.0,  # punktów bazowych
        "funding": 0.03,  # % za 8 h
        "open_interest": 2.0,  # % w godzinę
        "basis": 10.0,  # punktów bazowych
        "liquidations": 1.0,  # % godzinowego obrotu
        "news": 2.0,  # przewaga siły newsów w jedną stronę z doby
        "stablecoins": 1.0,  # % podaży w 7 dni
    }
)
DAILY_MAX_AGE_DAYS = 3  # dane dzienne pojawiają się z opóźnieniem do dwóch dni
MOODS = ((25, "skrajny strach"), (45, "strach"), (55, "równowaga"), (75, "chciwość"))
EXCHANGE_NAMES = {"okx": "OKX", "bybit": "Bybit"}

Lean = Literal["up", "down", "none", "caution"]
Stance = Literal["supports", "opposes", "neutral"]
Window = list[tuple[int, tuple[float, ...]]]  # (od kiedy znane, liczby)


@dataclass(frozen=True, slots=True)
class Reading:
    """Odczyt pary, jeszcze bez kierunku okazji. `caution` przeczy każdej okazji."""

    agent: str
    value: float
    unit: str
    lean: Lean
    strength: float  # ile razy przekroczony próg `NOTABLE`; tylko do wyboru najmocniejszego głosu
    source: str
    as_of_ms: int
    text: str


@dataclass(frozen=True, slots=True)
class Missing:
    agent: str
    reason: str


@dataclass(frozen=True, slots=True)
class Sources:
    """Wszystko, co zespół widzi w jednym cyklu."""

    snap: Snapshot
    tape: Tape | None
    tape_problem: str  # powód, gdy `tape` jest `None`
    regime: Regime | None
    macro: Callable[[int], tuple[str, int] | None]  # (rodzaj, chwila) najbliższej publikacji
    news: tuple[Known, ...] = ()  # rekordy z ostatniej doby
    daily: Mapping[str, Mapping[int, float]] = field(  # seria → dzień (od 1970) → wartość
        default_factory=dict[str, Mapping[int, float]]
    )


class NoDataError(Exception):
    """Agent nie ma z czego policzyć liczby; treść to powód dla właściciela."""


# --- wspólne -------------------------------------------------------------------------------


def _pl(value: float, digits: int = 1) -> str:
    return f"{abs(value):.{digits}f}".replace(".", ",")


def _lean(value: float, limit: float) -> Lean:
    if abs(value) < limit:
        return "none"
    return "up" if value > 0 else "down"


def _moved(change: float) -> str:
    return "wzrosła" if change >= 0 else "spadła"


def _candles(sources: Sources, symbol: str) -> pl.DataFrame:
    """Świece bez dziur, tylko poznane do teraz, z ostatnią zamkniętą minutą."""
    now, frame = sources.snap.now_ms, sources.snap.minutes.get(symbol)
    if frame is not None:
        frame = frame.filter((pl.col("known_at_ms") <= now) & (pl.col("ts_ms") + MINUTE_MS <= now))
    if frame is None or not frame.height:
        raise NoDataError("brak świec z OKX")
    frame = after_hole(frame, MINUTE_MS)
    late = now - int(frame["ts_ms"][-1]) - MINUTE_MS
    if late > FRESH_MS:
        raise NoDataError(f"ostatnia świeca z OKX sprzed {late // MINUTE_MS} min")
    return frame


def _move(frame: pl.DataFrame, minutes: int) -> tuple[float, float]:
    """Zmiana ceny z `minutes` minut: ułamek i liczba zwykłych wahań z takiego okna."""
    if frame.height <= minutes:
        raise NoDataError(f"tylko {frame.height} minut świec bez dziury, potrzeba {minutes + 1}")
    close: npt.NDArray[np.float64] = frame["close"].to_numpy()
    change = float(close[-1] / close[-1 - minutes])
    return change - 1, math.log(change) / _usual(frame, minutes)


def _usual(frame: pl.DataFrame, minutes: int) -> float:
    """Zwykłe wahanie ceny w oknie `minutes`, z ostatniej doby."""
    close: npt.NDArray[np.float64] = frame["close"].to_numpy()[-SIGMA_ROWS - 1 :]
    if close.size <= MIN_SIGMA_ROWS:
        raise NoDataError(f"tylko {close.size} minut świec bez dziury do policzenia wahań")
    usual = float(np.std(np.diff(np.log(close)))) * math.sqrt(minutes)
    if usual <= 0:
        raise NoDataError("cena stoi w miejscu od doby")
    return usual


def _pairs(sources: Sources, symbol: str) -> dict[str, PairTape]:
    if sources.tape is None:
        raise NoDataError(sources.tape_problem)
    found = {
        e: p for (e, s), p in sources.tape.pairs.items() if s == symbol and e in EXCHANGE_NAMES
    }
    if not found:
        raise NoDataError("proces zbierania nie ma tej pary")
    return found


def _known(
    rows: Sequence[Row], columns: Sequence[int], now_ms: int, minutes: int, lag_ms: int
) -> Window:
    """Wiersze okna z kompletem podanych kolumn, każdy z chwilą, od której był znany (`lag_ms` po
    znaczniku); pusto, gdy jest ich za mało albo ostatni jest stary."""
    since = now_ms // MINUTE_MS * MINUTE_MS - minutes * MINUTE_MS
    out: Window = []
    for ts, row in rows:
        if not since < ts + lag_ms <= now_ms:
            continue
        values = tuple(v for i in columns if (v := row[i]) is not None)
        if len(values) == len(columns):
            out.append((ts + lag_ms, values))
    fresh = bool(out) and now_ms - out[-1][0] <= FRESH_MS
    return out if fresh and len(out) >= COVERED * minutes else []


def _windows(
    sources: Sources, symbol: str, table: Literal["flow", "contracts"], names: Sequence[str], n: int
) -> dict[str, Window]:
    """Giełda → okno `n` minut; tylko giełdy, które mają je prawie w całości."""
    header, lag = (FLOW, MINUTE_MS) if table == "flow" else (CONTRACT, 0)
    columns = [header.index(name) for name in names]
    found = {
        exchange: rows
        for exchange, pair in _pairs(sources, symbol).items()
        if (rows := _known(getattr(pair, table), columns, sources.snap.now_ms, n, lag))
    }
    if not found:
        raise NoDataError(f"za mało minut z ostatnich {n}")
    return found


def _source(windows: Mapping[str, Any], what: str) -> str:
    return f"{what} {' i '.join(EXCHANGE_NAMES[e] for e in sorted(windows, reverse=True))}"


def _newest(windows: Mapping[str, Window]) -> int:
    """Chwila ostatniej liczby; przy dwóch giełdach starszej z nich."""
    return min(rows[-1][0] for rows in windows.values())


def _mean(windows: Mapping[str, Window]) -> float:
    """Średnia po minutach każdej giełdy, potem po giełdach."""
    return float(np.mean([np.mean([v[0] for _, v in rows]) for rows in windows.values()]))


# --- agenci --------------------------------------------------------------------------------


def trend(sources: Sources, symbol: str) -> Reading:
    frame = _candles(sources, symbol)
    change, moves = _move(frame, FOUR_HOURS)
    return Reading(
        "trend",
        moves,
        "zwykłych wahań",
        _lean(moves, NOTABLE["trend"]),
        abs(moves) / NOTABLE["trend"],
        "świece OKX",
        int(frame["ts_ms"][-1]) + MINUTE_MS,
        f"Cena {_moved(change)} o {_pl(change * 100)}% w 4 h; "
        f"to {_pl(moves)} raza tyle co zwykle w takim czasie.",
    )


def bitcoin(sources: Sources, symbol: str) -> Reading:
    if symbol == BTC:
        raise NoDataError("okazja dotyczy samego Bitcoina")
    frame = _candles(sources, BTC)
    change, moves = _move(frame, HOUR)
    return Reading(
        "bitcoin",
        change * 100,
        "%",
        _lean(moves, NOTABLE["bitcoin"]),
        abs(moves) / NOTABLE["bitcoin"],
        "świece OKX",
        int(frame["ts_ms"][-1]) + MINUTE_MS,
        f"Cena Bitcoina {_moved(change)} o {_pl(change * 100, 2)}% w godzinę; "
        f"to {_pl(moves)} raza tyle co zwykle w godzinę.",
    )


def vwap(sources: Sources, symbol: str) -> Reading:
    windows = _windows(sources, symbol, "flow", ("buy", "sell"), HOUR)
    usual = _usual(_candles(sources, symbol), HOUR)
    price_at = FLOW.index("vwap")
    found: list[tuple[int, float, float]] = []  # chwila, odległość od średniej, obrót
    for exchange, window in windows.items():
        prices = {
            ts + MINUTE_MS: row[price_at] for ts, row in _pairs(sources, symbol)[exchange].flow
        }
        traded = [
            (at, price, bought + sold)
            for at, (bought, sold) in window
            if (price := prices[at]) is not None and bought + sold > 0
        ]
        paid = sum(price * size for _, price, size in traded)
        volume = sum(size for *_, size in traded)
        if paid > 0:
            at, price, _ = traded[-1]
            found.append((at, price / (paid / volume) - 1, volume))
    if not found:
        raise NoDataError("brak transakcji w ostatniej godzinie")
    # każda giełda wobec własnej średniej: ceny giełd różnią się stale o ułamek procenta
    fresh = [f for f in found if sources.snap.now_ms - f[0] <= FRESH_MS]
    if not fresh:
        raise NoDataError("brak świeżej transakcji")
    at = min(moment for moment, *_ in fresh)
    away = sum(gap * size for _, gap, size in fresh) / sum(size for *_, size in fresh)
    moves = math.log1p(away) / usual
    side = "nad" if away >= 0 else "pod"
    return Reading(
        "vwap",
        away * 100,
        "%",
        _lean(moves, NOTABLE["vwap"]),
        abs(moves) / NOTABLE["vwap"],
        _source(windows, "transakcje spot"),
        at,
        f"Cena jest {_pl(away * 100, 2)}% {side} średnią ceną transakcji z ostatniej godziny.",
    )


def book(sources: Sources, symbol: str) -> Reading:
    windows = _windows(sources, symbol, "flow", ("imbalance",), QUARTER)
    value = _mean(windows)
    side = "kupna" if value >= 0 else "sprzedaży"
    return Reading(
        "book",
        value * 100,
        "%",
        _lean(value, NOTABLE["book"]),
        abs(value) / NOTABLE["book"],
        _source(windows, "arkusz spot"),
        _newest(windows),
        "W arkuszu blisko ceny zlecenia kupna i sprzedaży są w równowadze."
        if abs(value) < EVEN
        else f"W arkuszu blisko ceny przeważają zlecenia {side} "
        f"(o {_pl(value * 100, 0)}% całości, średnio z 15 min).",
    )


def flow(sources: Sources, symbol: str) -> Reading:
    windows = _windows(sources, symbol, "flow", ("buy", "sell"), HOUR)
    bought = sum(v[0] for rows in windows.values() for _, v in rows)
    sold = sum(v[1] for rows in windows.values() for _, v in rows)
    if bought + sold <= 0:
        raise NoDataError("brak transakcji w ostatniej godzinie")
    value = (bought - sold) / (bought + sold)
    who = "kupujący" if value >= 0 else "sprzedający"
    return Reading(
        "flow",
        value * 100,
        "%",
        _lean(value, NOTABLE["flow"]),
        abs(value) / NOTABLE["flow"],
        _source(windows, "transakcje spot"),
        _newest(windows),
        "W ostatniej godzinie kupujący i sprzedający byli w równowadze."
        if abs(value) < EVEN
        else f"W ostatniej godzinie przeważali {who} (o {_pl(value * 100, 0)}% obrotu).",
    )


def spread(sources: Sources, symbol: str) -> Reading:
    windows = _windows(sources, symbol, "flow", ("spread_bps",), QUARTER)
    value = _mean(windows)
    wide = value >= NOTABLE["spread"]
    return Reading(
        "spread",
        value,
        "pb",
        "caution" if wide else "none",
        abs(value) / NOTABLE["spread"],
        _source(windows, "arkusz spot"),
        _newest(windows),
        f"Różnica między ceną kupna i sprzedaży to {_pl(value / 100, 3)}%"
        + (", czyli wejście i wyjście są drogie." if wide else ", czyli niewiele."),
    )


def funding(sources: Sources, symbol: str) -> Reading:
    now, rates = sources.snap.now_ms, sources.snap.funding.get(symbol)
    if rates is not None:
        rates = rates.filter(pl.col("ts_ms") <= now).sort("ts_ms")
    if rates is None or not rates.height:
        raise NoDataError("brak stawek fundingu z OKX")
    at: npt.NDArray[np.int64] = rates["ts_ms"].to_numpy()
    if now - int(at[-1]) > FUNDING_MAX_AGE_MS:
        raise NoDataError(f"ostatnia stawka sprzed {(now - int(at[-1])) // HOUR_MS} h")
    value = float(per_eight_hours(at, rates["value"].to_numpy())[-1]) * 100
    payer = "kupujący płacą sprzedającym" if value >= 0 else "sprzedający płacą kupującym"
    return Reading(
        "funding",
        value,
        "% za 8 h",
        _lean(-value, NOTABLE["funding"]),  # drogo płaci ta strona, po której jest tłok
        abs(value) / NOTABLE["funding"],
        "funding OKX",
        int(at[-1]),
        f"Na kontraktach {payer} {_pl(value, 3)}% co 8 h.",
    )


def open_interest(sources: Sources, symbol: str) -> Reading:
    windows = _windows(sources, symbol, "contracts", ("open_interest",), HOUR)
    first = sum(rows[0][1][0] for rows in windows.values())
    last = sum(rows[-1][1][0] for rows in windows.values())
    if first <= 0:
        raise NoDataError("giełdy podają zero otwartych pozycji")
    change = (last / first - 1) * 100
    price, _ = _move(_candles(sources, symbol), HOUR)
    grows = change >= NOTABLE["open_interest"]
    return Reading(
        "open_interest",
        change,
        "%",
        ("up" if price > 0 else "down") if grows and price else "none",
        abs(change) / NOTABLE["open_interest"],
        _source(windows, "kontrakty"),
        _newest(windows),
        f"Liczba otwartych pozycji {_moved(change)} o {_pl(change)}% w godzinę, "
        f"a cena {_moved(price)} o {_pl(price * 100, 2)}%.",
    )


def basis(sources: Sources, symbol: str) -> Reading:
    windows = _windows(sources, symbol, "contracts", ("mark_price", "index_price"), QUARTER)
    if any(index <= 0 for rows in windows.values() for _, (_, index) in rows):
        raise NoDataError("giełda podaje zerową cenę spot")
    gaps: dict[str, Window] = {
        e: [(at, ((mark / index - 1) * 10_000,)) for at, (mark, index) in rows]
        for e, rows in windows.items()
    }
    value = _mean(gaps)
    side = "droższy od" if value >= 0 else "tańszy od"
    return Reading(
        "basis",
        value,
        "pb",
        _lean(-value, NOTABLE["basis"]),
        abs(value) / NOTABLE["basis"],
        _source(windows, "kontrakty"),
        _newest(windows),
        f"Kontrakt jest {side} zwykłego rynku o {_pl(value / 100, 3)}%.",
    )


def liquidations(sources: Sources, symbol: str) -> Reading:
    """Tylko Bybit: OKX podaje próbkę. Cisza w likwidacjach znaczy zero tylko wtedy, gdy tym samym
    połączeniem płynęły dane kontraktów."""
    pair = _pairs(sources, symbol).get("bybit")
    now = sources.snap.now_ms
    mark = [CONTRACT.index("mark_price")]
    alive = [] if pair is None else _known(pair.contracts, mark, now, HOUR, 0)
    if pair is None or not alive:
        raise NoDataError(f"za mało minut z ostatnich {HOUR}")
    turnover = sources.snap.turnover.get(symbol, (None, None))[1]
    if turnover is None or turnover <= 0:
        raise NoDataError("nieznany obrót kontraktu na Bybit")
    end = now // MINUTE_MS * MINUTE_MS
    window = [row for ts, row in pair.liquidations if end - HOUR * MINUTE_MS <= ts < end]
    longs, shorts = (sum(row[i] or 0.0 for row in window) for i in (0, 1))
    share = (longs - shorts) / (float(turnover) / 24) * 100
    who = "kupujących" if longs >= shorts else "sprzedających"
    return Reading(
        "liquidations",
        share,
        "% obrotu",
        _lean(-share, NOTABLE["liquidations"]),
        abs(share) / NOTABLE["liquidations"],
        "likwidacje Bybit",
        alive[-1][0],
        "W ostatniej godzinie nie było likwidacji."
        if longs + shorts <= 0
        else f"W ostatniej godzinie giełda zamknęła siłą więcej pozycji {who} "
        f"(różnica to {_pl(share, 2)}% godzinowego obrotu).",
    )


def regime(sources: Sources, symbol: str) -> Reading:
    _ = symbol  # stan rynku jest wspólny dla wszystkich par
    now, found = sources.snap.now_ms, sources.regime
    if found is None:
        raise NoDataError("stan rynku nieznany: detektor nie ma zaliczonego pomiaru albo danych")
    if found.known_ms > now:
        raise NoDataError("stan rynku z przyszłości")
    leans: dict[str, Lean] = {"calm_up": "up", "down": "down", "panic": "caution"}
    return Reading(
        "regime",
        float(found.match),
        "dopasowanie",
        leans.get(found.name, "none"),
        1.0 if found.name in leans else 0.0,
        "detektor stanu rynku",
        found.known_ms,
        f"Stan rynku: {REGIME_NAMES[found.name]}.",
    )


def macro(sources: Sources, symbol: str) -> Reading:
    _ = symbol
    now = sources.snap.now_ms
    event = sources.macro(now)
    if event is None:
        raise NoDataError("kalendarz publikacji się skończył")
    kind, at_ms = event
    hours = (at_ms - now) / HOUR_MS
    soon = hours <= MACRO_SOON_H
    return Reading(
        "macro",
        hours,
        "h",
        "caution" if soon else "none",
        MACRO_SOON_H / max(hours, 0.1),
        "kalendarz Fed i BLS",
        now,
        f"Najbliższa publikacja ({MACRO_NAMES.get(kind, kind)}) za {_pl(hours, 1)} h"
        + ("; wtedy ceny potrafią skoczyć w obie strony." if soon else "."),
    )


def news(sources: Sources, symbol: str) -> Reading:
    """Przewaga dobrych albo złych newsów o coinie z doby. Kierunek podał model językowy i źródło
    mówi to wprost. News bez zgodnego kierunku liczy się tylko do liczby newsów."""
    now = sources.snap.now_ms
    known = [k for k in sources.news if now - DAY_MS < k.published_ms <= now]
    if not known:
        raise NoDataError("analiza newsów wyłączona: brak rekordów z ostatniej doby")
    ours = [k.record for k in known if symbol in k.record.coins]
    good = sum(r.strength for r in ours if r.lean == "up")
    bad = sum(r.strength for r in ours if r.lean == "down")
    score = float(good - bad)
    who = "przeważają złe" if score < 0 else "przeważają dobre" if score > 0 else "bez przewagi"
    return Reading(
        "news",
        score,
        "siła newsów",
        _lean(score, NOTABLE["news"]),
        abs(score) / NOTABLE["news"],
        "tytuły newsów z doby, ocena modelu językowego",
        max(k.published_ms for k in known),
        f"Newsy o tej walucie z ostatniej doby: {len(ours)}, {who}."
        if ours
        else "W ostatniej dobie nie było newsa o tej walucie.",
    )


def _daily(sources: Sources, series: str, back: int) -> tuple[int, float, float | None]:
    """Ostatni znany dzień serii, jego wartość i wartość `back` dni wcześniej."""
    today = sources.snap.now_ms // DAY_MS
    days = {d: v for d, v in sources.daily.get(series, {}).items() if d <= today}
    if not days:
        raise NoDataError("brak danych dziennych w bazie")
    last = max(days)
    if today - last > DAILY_MAX_AGE_DAYS:
        raise NoDataError(f"dane dzienne sprzed {today - last} dni")
    return last, days[last], days.get(last - back)


def mood(sources: Sources, symbol: str) -> Reading:
    """Tło, a nie argument: indeks zmienia się raz dziennie, a okazja trwa godziny."""
    _ = symbol
    day, value, _before = _daily(sources, "fng", 0)
    name = next((n for limit, n in MOODS if value < limit), "skrajna chciwość")
    return Reading(
        "mood",
        value,
        "od 0 do 100",
        "none",
        0.0,
        "indeks strachu i chciwości, alternative.me",
        day * DAY_MS,
        f"Nastroje na rynku: {name} ({value:.0f} na 100). To tło, a nie argument.",
    )


def stablecoins(sources: Sources, symbol: str) -> Reading:
    """Ile nowych dolarów czeka na rynku: zmiana podaży stablecoinów w 7 dni."""
    _ = symbol
    day, value, before = _daily(sources, "stable_usd", 7)
    if before is None or before <= 0 or value <= 0:
        raise NoDataError("brak podaży stablecoinów sprzed 7 dni")
    change = (value / before - 1) * 100
    return Reading(
        "stablecoins",
        change,
        "% w 7 dni",
        _lean(change, NOTABLE["stablecoins"]),
        abs(change) / NOTABLE["stablecoins"],
        "podaż stablecoinów, DefiLlama",
        (day + 1) * DAY_MS,  # dzień jest policzony dopiero po jego końcu
        f"Podaż stablecoinów {_moved(change)} w 7 dni o {_pl(change, 2)}%.",
    )


AGENTS: Mapping[str, Callable[[Sources, str], Reading]] = MappingProxyType(
    {
        "trend": trend,
        "vwap": vwap,
        "bitcoin": bitcoin,
        "regime": regime,
        "book": book,
        "flow": flow,
        "spread": spread,
        "funding": funding,
        "open_interest": open_interest,
        "basis": basis,
        "liquidations": liquidations,
        "macro": macro,
        "news": news,
        "mood": mood,
        "stablecoins": stablecoins,
    }
)


BIGGEST = 1e6  # większa liczba to zepsute dane, a nie rynek


def readings(sources: Sources, symbol: str) -> tuple[Reading | Missing, ...]:
    """Odczyty całego zespołu dla jednej pary, zawsze w tej samej kolejności."""
    out: list[Reading | Missing] = []
    for name, agent in AGENTS.items():
        try:
            found = agent(sources, symbol)
            if not math.isfinite(found.value) or not math.isfinite(found.strength):
                raise NoDataError("wynik nie jest liczbą")
            if max(abs(found.value), found.strength) > BIGGEST:
                raise NoDataError("wynik poza rozsądnym zakresem")
        except NoDataError as exc:
            out.append(Missing(name, str(exc)))
        except Exception:  # błąd jednego agenta nie zabiera głosu pozostałym
            LOG.exception("agent %s, %s", name, symbol)
            out.append(Missing(name, "błąd obliczeń"))
        else:
            out.append(found)
    return tuple(out)


# --- głosy przy okazji ---------------------------------------------------------------------


def stance(reading: Reading, direction: Direction) -> Stance:
    if reading.lean == "none":
        return "neutral"
    if reading.lean == "caution":
        return "opposes"
    return "supports" if (reading.lean == "up") is (direction == "long") else "opposes"


NOTHING_AGAINST = (
    "Żaden agent nie ma argumentu przeciw. To nie znaczy, że okazja jest dobra: "
    "agenci opisują rynek, a nie szansę na zysk."
)


def skeptic(direction: Direction, team: Sequence[Reading | Missing]) -> dict[str, Any]:
    """Najmocniejszy argument przeciw i to, czego zespół nie wie. Sceptyk dostaje tylko kierunek
    i odczyty, bez rodziny i uzasadnienia skanera, żeby go nie powtarzał."""
    against = [r for r in team if isinstance(r, Reading) and stance(r, direction) == "opposes"]
    unknown = [m.agent for m in team if isinstance(m, Missing)]
    worst = max(against, key=lambda r: r.strength, default=None)
    return {
        "agent": None if worst is None else worst.agent,
        "text": NOTHING_AGAINST if worst is None else worst.text,
        "against": len(against),
        "unknown": unknown,
    }


def _number(value: float) -> float:
    return float(f"{value:.6g}")


def reading_document(item: Reading | Missing) -> dict[str, Any]:
    if isinstance(item, Missing):
        return {"agent": item.agent, "reason": item.reason}
    return {
        "agent": item.agent,
        "value": _number(item.value),
        "unit": item.unit,
        "lean": item.lean,
        "strength": _number(item.strength),
        "source": item.source,
        "as_of_ms": item.as_of_ms,
        "text": item.text,
    }


def evidence_document(
    symbol: str, direction: Direction, team: Sequence[Reading | Missing], now_ms: int
) -> dict[str, Any]:
    """Dowód jednej okazji według `packages/contracts/decision/desk-evidence.v1`."""
    return {
        "schema_version": SCHEMA_VERSION,
        "team_version": TEAM_VERSION,
        "symbol": symbol,
        "direction": direction,
        "as_of_ms": now_ms,
        "votes": [
            {**reading_document(r), "stance": stance(r, direction)}
            for r in team
            if isinstance(r, Reading)
        ],
        "missing": [reading_document(m) for m in team if isinstance(m, Missing)],
        "skeptic": skeptic(direction, team),
    }


def team_document(symbol: str, team: Sequence[Reading | Missing], now_ms: int) -> dict[str, Any]:
    """Ostatni odczyt pary do ekranu, bez kierunku okazji."""
    return {
        "team_version": TEAM_VERSION,
        "symbol": symbol,
        "as_of_ms": now_ms,
        "readings": [reading_document(r) for r in team if isinstance(r, Reading)],
        "missing": [reading_document(m) for m in team if isinstance(m, Missing)],
    }


def next_macro(now_ms: int) -> tuple[str, int] | None:
    """Najbliższa publikacja z kalendarza w repozytorium; `None` = kalendarz się skończył."""
    from goatcash.signals.api import macro_calendar  # noqa: PLC0415 (ciężki moduł, tylko tu)

    events, valid_until = macro_calendar()
    event = next((e for e in events if e.at_ms >= now_ms), None)
    if event is None or now_ms >= valid_until:
        return None
    return event.kind, event.at_ms
