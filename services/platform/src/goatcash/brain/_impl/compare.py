"""Czy biurko na żywo robi to samo co badanie na historii (BA4: „te same dni różnią się o < 1%”).

Badanie dostaje świece i stawki pobrane jeszcze raz z historii giełdy, sam skaner i etykietę
laboratorium (`scan`, `label_r`). Z dziennika bierze tylko to, co zdecydował mózg. Dwa pytania:
- **okazje:** czy w minutach, w których mózg pracował, skaner widzi na historii te same okazje;
- **transakcje:** czy każda karta ze zgodą strażnika skończyła się tak samo, w tej samej minucie
  i z tym samym wynikiem. Punktem wyjścia są karty, nie zakończenia: transakcja, którą biurko
  zgubiło albo trzyma za długo, też jest niezgodnością.

Porównanie liczy badanie na cenach z karty, czyli zaokrąglonych do kroku ceny giełdy, i od minuty,
od której karta wolno było wejść. Badania rodzin kroku ceny nie znają, a jeden krok potrafi zamienić
cel na stop, więc osobno, już bez oceny, jest wynik na cenach skanera. Transakcje, które skończył
strażnik, zatrzymanie albo dziura w danych, nie mają odpowiednika w badaniu: też liczą się osobno.

Obie strony mają wspólny skaner i stawki kosztów, więc wspólnego błędu to nie wykryje (od tego są
testy). Zgodność nic nie mówi o zysku.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

import numpy as np
import polars as pl

from goatcash.brain._impl.chances import cycle_of, is_accepted
from goatcash.brain._impl.decision import ENTRY_VALID_MS, LATENCY_MS
from goatcash.brain._impl.desk import Closed
from goatcash.brain._impl.labels import Candidate, FundingRates, MinuteBars, RLabel, label_r
from goatcash.brain._impl.live import (
    DAY_MS,
    HOUR_MS,
    HOUR_ROWS,
    MINUTE_MS,
    MINUTE_ROWS,
    after_hole,
    hour_as_minutes,
)
from goatcash.brain._impl.results import by_strategy
from goatcash.brain._impl.scanners import HOURLY, ScanParams, scan

MAX_DIFFERENCE = 0.01  # kryterium BA4
MIN_CHANCES = 0.99  # spóźniona stawka fundingu zmienia pojedyncze okazje `carry`
LATE_RATE_MS = 10 * MINUTE_MS  # tyle po rozliczeniu mózg może jeszcze nie znać nowej stawki
OVERDUE_MS = 10 * MINUTE_MS  # tyle biurko ma na zapisanie końca, który badanie już zna
WORST = 10
WARMUP_MS = {"1m": MINUTE_ROWS * MINUTE_MS, "1h": HOUR_ROWS * HOUR_MS}
WIDTH_MS = {"1m": MINUTE_MS, "1h": HOUR_MS}
_RESULTS = frozenset({"target", "stop", "time"})


@dataclass(frozen=True, slots=True, order=True)
class Key:
    """Jedna okazja; `decided_ms` to koniec świecy, z której powstała."""

    decided_ms: int
    symbol: str
    family: str
    horizon: str
    side: str


@dataclass(frozen=True, slots=True)
class Order:
    """Zlecenie z karty, na którą zgodził się strażnik."""

    entry: Decimal
    stop: Decimal
    target: Decimal
    qty: Decimal
    enter_from_ms: int
    valid_until_ms: int
    max_minutes: int
    parts: int  # ile celów ma karta

    @property
    def fill_minutes(self) -> int:
        return (self.valid_until_ms - self.enter_from_ms) // MINUTE_MS


@dataclass(frozen=True, slots=True)
class History:
    """Świece i stawki jednej pary pobrane po fakcie; te same kolumny co na żywo."""

    minutes: pl.DataFrame
    hours: pl.DataFrame
    funding: pl.DataFrame


@dataclass(frozen=True, slots=True)
class Seen:
    """Co mózg widział: minuty z cyklem decyzji, okazje dla silnika i zlecenia ze zgodą."""

    cycles: frozenset[int]  # numery minut
    chances: frozenset[Key]
    orders: Mapping[Key, Order]


@dataclass(frozen=True, slots=True)
class Pair:
    """Transakcja z dziennika i ta sama okazja w badaniu (`None` = badanie jej nie zna).
    `raw_net` to badanie na cenach skanera, bez kroku ceny giełdy."""

    key: Key
    live_end: str
    live_opened_ms: int | None
    live_ms: int
    live_net: float
    lab: RLabel | None
    lab_net: float
    raw_net: float

    @property
    def gap(self) -> float:
        return abs(self.live_net - self.lab_net)

    @property
    def same(self) -> bool:
        """Ten sam koniec w tej samej minucie."""
        if self.lab is None:
            return False
        if self.live_opened_ms is None:
            return self.lab.reason == "unfilled"
        lab = (self.lab.reason, self.lab.entry_ms, self.lab.exit_ms)
        return lab == (self.live_end, self.live_opened_ms, self.live_ms)


def _decided(valid_until_ms: int) -> int:
    """Ważność zlecenia liczy się od pełnej minuty po okazji (`decision._enter_from`)."""
    return valid_until_ms - ENTRY_VALID_MS - MINUTE_MS


def key_of(done: Closed) -> Key:
    t = done.trade
    return Key(_decided(t.valid_until_ms), t.symbol, t.family, t.horizon, t.direction)


def seen(bodies: Iterable[str], from_ms: int, to_ms: int) -> Seen:
    """Okazje z wpisów cykli, każda raz, choć godzinową skaner powtarza przez całą godzinę."""
    cycles: set[int] = set()
    chances: set[Key] = set()
    orders: dict[Key, Order] = {}
    for body in bodies:
        cycle = cycle_of(body)
        cycles.add(int(cycle["input"]["now_ms"]) // MINUTE_MS)
        for o in cycle["input"]["opportunities"]:
            key = Key(int(o["decided_ms"]), o["symbol"], o["family"], o["horizon"], o["direction"])
            if from_ms <= key.decided_ms < to_ms:
                chances.add(key)
        for card in filter(is_accepted, cycle["output"]["cards"]):
            o = card["order"]
            until = int(o["valid_until_ms"])
            key = Key(_decided(until), o["symbol"], card["family"], card["horizon"], o["direction"])
            if from_ms <= key.decided_ms < to_ms:
                orders[key] = Order(
                    entry=Decimal(o["entry_high"]),
                    stop=Decimal(o["stop"]),
                    target=Decimal(o["targets"][-1]),
                    qty=Decimal(card["approval"]["qty"]),
                    enter_from_ms=int(card["enter_from_ms"]),
                    valid_until_ms=until,
                    max_minutes=int(card["max_minutes"]),
                    parts=len(o["targets"]),
                )
    return Seen(frozenset(cycles), frozenset(chances), orders)


def candidates(symbol: str, history: History, from_ms: int, to_ms: int) -> dict[Key, Candidate]:
    """Okazje skanera na historii; chwila poznania świecy to jej koniec, jak w pętli na żywo."""
    frames: tuple[tuple[str, pl.DataFrame, ScanParams], ...] = (
        ("1m", history.minutes, ScanParams()),
        ("1h", hour_as_minutes(after_hole(history.hours)), HOURLY),
    )
    out: dict[Key, Candidate] = {}
    for horizon, frame, params in frames:
        found = scan(
            frame.with_columns((pl.col("ts_ms") + MINUTE_MS).alias("known_at_ms")),
            perp=True,
            funding=history.funding,
            params=params,
        )
        for c in found:
            if from_ms <= c.decided_ms < to_ms:
                out[Key(c.decided_ms, symbol, c.family, horizon, c.side)] = c
    return out


def watched(key: Key, cycles: frozenset[int]) -> bool:
    """Czy mózg miał cykl, w którym ta świeca była ostatnią zamkniętą."""
    first = key.decided_ms // MINUTE_MS
    return any(m in cycles for m in range(first, first + WIDTH_MS[key.horizon] // MINUTE_MS))


def lab_result(cand: Candidate, order: Order, history: History) -> RLabel:
    """Etykieta od minuty wejścia z karty, na świecach do dziś. Gdy limit czasu wypada w
    przyszłości, etykieta byłaby nieznana (`unknown`), choć stop albo cel mógł już paść: wtedy
    liczymy do ostatniej znanej świecy."""
    m = history.minutes
    bars = MinuteBars(*(m[name].to_numpy() for name in ("ts_ms", "open", "high", "low", "close")))
    # rozliczenie bywa zapisane z milisekundami po pełnej minucie; biurko też liczy je w niej
    rates = (
        history.funding.with_columns(pl.col("ts_ms") // MINUTE_MS * MINUTE_MS)
        .unique("ts_ms", keep="last")
        .sort("ts_ms")
    )
    paid = FundingRates(rates["ts_ms"].to_numpy(), rates["value"].to_numpy())
    start = replace(cand, decided_ms=order.enter_from_ms - LATENCY_MS)

    def label(minutes: int) -> RLabel:
        return label_r(
            bars,
            replace(start, max_minutes=minutes),
            funding=paid,
            latency_ms=LATENCY_MS,
            entry_mode="limit",
            fill_minutes=order.fill_minutes,
        )

    full = label(cand.max_minutes)
    if full.reason != "unknown":
        return full
    filled = label(1)
    if filled.reason in {"unknown", "unfilled", "invalid"}:
        return filled
    known = int(np.searchsorted(bars.ts, filled.entry_ms, side="left"))
    short = label(len(bars.ts) - known)
    return replace(short, reason="unknown") if short.reason == "time" else short


def on_card(cand: Candidate, order: Order) -> Candidate:
    """Ta sama okazja z cenami karty. Etykieta sama liczy cel z R, a zapis R ma skończoną liczbę
    cyfr: najbliższa większa liczba stawia cel o ułamek kroku dalej, więc cena równa celowi nadal
    go nie przechodzi, a następny krok już tak."""
    reward = abs(order.target - order.entry) / abs(order.entry - order.stop)
    return replace(
        cand,
        reference=float(order.entry),
        stop=float(order.stop),
        target_r=math.nextafter(float(reward), math.inf),
    )


@dataclass(slots=True)
class _Trades:
    """Karty okresu rozłożone na to, co da się porównać, i na resztę, z której nic nie ginie."""

    pairs: list[Pair]
    outside: Counter[str]
    problems: list[str]
    running: int = 0  # na żywo i w badaniu jeszcze trwa
    late_entries: int = 0  # karta pozwoliła wejść minutę albo dwie później niż badanie
    late_rates: int = 0  # karta `carry` na stawce sprzed rozliczenia, której mózg jeszcze nie znał
    unchecked: int = 0  # brak historii pary


def _walk(  # noqa: PLR0913, PLR0917
    closed: Sequence[Closed],
    orders: Mapping[Key, Order],
    lab: Mapping[Key, Candidate],
    histories: Mapping[str, History],
    span: tuple[int, int],
    worked_ms: int,
) -> _Trades:
    out = _Trades([], Counter(), [])
    ended = _ended(out, closed, orders, span)
    for key, order in sorted(orders.items()):
        done = ended.get(key)
        if done is not None and done.end != "expired" and not by_strategy(done):
            out.outside["po anomalii" if done.trade.tightened else done.end] += 1
        elif key.symbol not in histories:
            out.unchecked += 1
        elif order.parts > 1:
            out.problems.append(f"wyjścia na raty ten sprawdzian nie liczy: {name(key)}")
        else:
            history = histories[key.symbol]
            cand = lab.get(key)
            if cand is None and _late_rate(key, history):
                cand = from_card(key, order)
                out.late_rates += 1
            if done is None:
                _still_open(out, key, order, cand, history, worked_ms)
                continue
            pair = _pair(done, key, order, cand, history)
            out.pairs.append(pair)
            out.late_entries += order.valid_until_ms - order.enter_from_ms < ENTRY_VALID_MS
            if pair.lab is None:
                out.problems.append(f"badanie nie zna tej okazji: {name(key)}")
            elif not pair.same:
                out.problems.append(f"inny koniec albo inna minuta: {name(key)}")
    return out


def _late_rate(key: Key, history: History) -> bool:
    """Okazja `carry` tuż po rozliczeniu: mózg mógł znać tylko starą stawkę, a historia ma nową."""
    if key.family != "carry":
        return False
    age = key.decided_ms - history.funding["ts_ms"] // MINUTE_MS * MINUTE_MS
    return bool(((age >= 0) & (age < LATE_RATE_MS)).any())


def from_card(key: Key, order: Order) -> Candidate:
    """Okazja odczytana z samej karty: badanie jej nie widzi, ale jej koniec nadal umie policzyć."""
    reward = abs(order.target - order.entry) / abs(order.entry - order.stop)
    return Candidate(
        family=key.family,
        side="long" if key.side == "long" else "short",
        decided_ms=key.decided_ms,
        reference=float(order.entry),
        stop=float(order.stop),
        target_r=float(reward),
        max_minutes=order.max_minutes,
    )


def _ended(
    out: _Trades, closed: Sequence[Closed], orders: Mapping[Key, Order], span: tuple[int, int]
) -> dict[Key, Closed]:
    ended: dict[Key, Closed] = {}
    for done in closed:
        key = key_of(done)
        if not span[0] <= key.decided_ms < span[1]:
            out.outside["zaczęte przed okresem"] += 1
        elif key in ended:
            out.problems.append(f"dwie transakcje z jednej karty: {name(key)}")
        else:
            ended[key] = done
            if key not in orders:
                out.problems.append(f"transakcja bez karty ze zgodą strażnika: {name(key)}")
    return ended


def _still_open(  # noqa: PLR0913, PLR0917
    out: _Trades,
    key: Key,
    order: Order,
    cand: Candidate | None,
    history: History,
    worked_ms: int,
) -> None:
    """Karta bez zakończenia w dzienniku. Jeśli w badaniu skończyła się na długo przed ostatnim
    cyklem mózgu, biurko ją zgubiło; mózg, który stoi, dopisze koniec po starcie."""
    if cand is None:
        out.problems.append(f"badanie nie zna tej okazji: {name(key)}")
        return
    found = lab_result(on_card(cand, order), order, history)
    last = min(int(history.minutes["ts_ms"][-1]), worked_ms)
    end = found.known_ms if found.reason == "unfilled" else found.exit_ms
    if found.reason == "unknown" or end > last - OVERDUE_MS:
        out.running += 1
    else:
        out.problems.append(
            f"w badaniu skończona ({_ENDS[found.reason]}), a na żywo bez końca: {name(key)}"
        )


def compare(  # noqa: PLR0913, PLR0917
    closed: Sequence[Closed],
    brain: Seen,
    histories: Mapping[str, History],
    from_ms: int,
    to_ms: int,
    missing: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Raport zgodności okazji z [from_ms, to_ms) i transakcji, które z nich powstały. `missing` to
    pary, których historii nie udało się pobrać, z powodem."""
    lab: dict[Key, Candidate] = {}
    for symbol, history in histories.items():
        lab |= candidates(symbol, history, from_ms, to_ms)
    mine = {k for k in brain.chances if k.symbol in histories}
    there = {k for k in lab if watched(k, brain.cycles)}
    worked_ms = max(brain.cycles, default=0) * MINUTE_MS
    trades = _walk(closed, brain.orders, lab, histories, (from_ms, to_ms), worked_ms)
    pairs, problems = trades.pairs, trades.problems
    # Suma różnic bez znaku, bo przeciwne błędy dwóch transakcji nie mogą się znosić, a miarą jest
    # wielkość wyników, bo ich suma bywa bliska zera.
    gaps, scale = sum(p.gap for p in pairs), sum(abs(p.lab_net) for p in pairs)
    if gaps and gaps >= MAX_DIFFERENCE * scale:
        problems.append(f"różnice wyników to {_percent(gaps, scale)} ich wielkości (limit 1%)")
    most = max(len(mine), len(there))
    if most and len(mine & there) < MIN_CHANCES * most:
        problems.append(f"wspólnych okazji tylko {_percent(len(mine & there), most)} (limit 99%)")
    filled = [p for p in pairs if p.live_opened_ms is not None]
    return {
        "from_ms": from_ms,
        "to_ms": to_ms,
        "cycles": len(brain.cycles),
        "missing": dict(missing or {}),
        "chances_live": len(mine),
        "chances_lab": len(there),
        "chances_both": len(mine & there),
        "only_live": sorted(mine - there),
        "only_lab": sorted(there - mine),
        "orders": len(brain.orders),
        "trades": len(filled),
        "unfilled": len(pairs) - len(filled),
        "running": trades.running,
        "unchecked": trades.unchecked,
        "late_entries": trades.late_entries,
        "late_rates": trades.late_rates,
        "stopped_ms": worked_ms if 0 < worked_ms <= to_ms - OVERDUE_MS else None,
        "outside": dict(sorted(trades.outside.items())),
        "same": sum(p.same for p in pairs),
        "live_net": sum(p.live_net for p in pairs),
        "lab_net": sum(p.lab_net for p in pairs),
        "raw_net": sum(p.raw_net for p in pairs),
        "gaps": gaps,
        "scale": scale,
        "worst": sorted((p for p in pairs if not p.same or p.gap), key=lambda p: -p.gap)[:WORST],
        "problems": problems,
        # niezgodność zawsze wygrywa z brakiem danych
        "passed": False if problems else None if trades.unchecked or not filled else True,
    }


def _pair(done: Closed, key: Key, order: Order, cand: Candidate | None, history: History) -> Pair:
    lab = raw = None
    if cand is not None:
        lab, raw = (
            lab_result(on_card(cand, order), order, history),
            lab_result(cand, order, history),
        )
    qty = float(order.qty)
    return Pair(
        key,
        done.end,
        done.trade.opened_ms,
        done.at_ms,
        float(done.net),
        lab,
        _net(lab, qty),
        _net(raw, qty),
    )


def _net(lab: RLabel | None, qty: float) -> float:
    return 0.0 if lab is None or lab.reason not in _RESULTS else lab.r_net * lab.risk * qty


def holes(frame: pl.DataFrame, width_ms: int) -> int:
    """Ile świec brakuje w środku: etykieta liczy minuty po wierszach."""
    if not frame.height:
        return 0
    first, last = int(frame["ts_ms"][0]), int(frame["ts_ms"][-1])
    return (last - first) // width_ms + 1 - frame.height


# --- tekst --------------------------------------------------------------------------------

_ENDS = {
    "target": "cel",
    "stop": "stop",
    "time": "koniec czasu",
    "expired": "bez wypełnienia",
    "unfilled": "bez wypełnienia",
    "unknown": "jeszcze trwa",
    "invalid": "zły plan",
}


def _percent(part: float, whole: float) -> str:
    return "brak" if not whole else f"{100 * part / whole:.2f}%".replace(".", ",")


def text(r: Mapping[str, Any]) -> str:
    """Raport do logu serwera."""
    days = (r["to_ms"] - r["from_ms"]) / DAY_MS
    lines = [
        f"Zgodność z badaniem na historii: {days:g} dni, {r['cycles']} minut z decyzją",
        f"okazje: na żywo {r['chances_live']}, na historii {r['chances_lab']}, "
        f"wspólne {r['chances_both']} "
        f"({_percent(r['chances_both'], max(r['chances_live'], r['chances_lab']))})",
        f"karty ze zgodą: {r['orders']}; transakcje według planu: {r['trades']}, zlecenia bez "
        f"wypełnienia: {r['unfilled']}, jeszcze trwa: {r['running']}",
        f"ten sam koniec w tej samej minucie: {r['same']} z {r['trades'] + r['unfilled']}",
        f"wynik na żywo {r['live_net']:.2f} USD, w badaniu {r['lab_net']:.2f} USD",
        f"różnice transakcji razem {r['gaps']:.2f} USD, czyli {_percent(r['gaps'], r['scale'])} "
        "ich wielkości",
        f"to samo badanie bez kroku ceny giełdy: {r['raw_net']:.2f} USD",
    ]
    if r["late_entries"]:
        lines.append(f"  wejście możliwe później niż w badaniu: {r['late_entries']}")
    if r["late_rates"]:
        lines.append(f"  carry na stawce sprzed rozliczenia: {r['late_rates']}")
    if r["stopped_ms"]:
        lines.append(f"  mózg nie pracuje od {_when(r['stopped_ms'])} UTC")
    lines += [f"  poza porównaniem ({why}): {n}" for why, n in r["outside"].items()]
    lines += [f"  brak historii {symbol}: {why}" for symbol, why in r["missing"].items()]
    if r["unchecked"]:
        lines.append(f"  karty bez historii pary: {r['unchecked']}")
    for label, keys in (("tylko na żywo", r["only_live"]), ("tylko na historii", r["only_lab"])):
        lines += [f"  okazja {label}: {name(k)}" for k in keys[:WORST]]
    lines += [
        f"  {name(p.key)}: na żywo {_ENDS.get(p.live_end, p.live_end)} {p.live_net:.2f} USD, "
        f"w badaniu {'nie ma okazji' if p.lab is None else _ENDS[p.lab.reason]} "
        f"{p.lab_net:.2f} USD"
        for p in r["worst"]
    ]
    lines += [f"  NIEZGODNOŚĆ: {p}" for p in r["problems"][:WORST]]
    lines.append(_verdict(r))
    return "\n".join([*lines, "To porównanie sposobu liczenia, nie dowód zysku."]) + "\n"


def _verdict(r: Mapping[str, Any]) -> str:
    if r["passed"] is None:
        return "nie da się ocenić: " + (
            "brakuje historii par, na których mózg handlował"
            if r["unchecked"]
            else "żadna transakcja według planu nie skończyła się w tym okresie"
        )
    if r["passed"]:
        return "zgodne: każda transakcja tak samo jak w badaniu, różnica wyników poniżej 1%"
    return f"NIEZGODNE: powodów {len(r['problems'])}"


def name(k: Key) -> str:
    return f"{_when(k.decided_ms)} {k.symbol} {k.family}/{k.horizon} {k.side}"


def _when(ts_ms: int) -> str:
    return str(np.datetime64(ts_ms, "ms").astype("datetime64[m]"))
