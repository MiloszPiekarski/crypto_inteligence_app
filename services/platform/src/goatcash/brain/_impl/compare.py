"""Czy biurko na żywo robi to samo co badanie na historii (BA4: „te same dni różnią się o < 1%”).

Badanie dostaje świece i stawki pobrane jeszcze raz z historii giełdy, sam skaner i etykietę
laboratorium (`scan`, `label_r`). Z dziennika bierze tylko to, co zdecydował mózg. Dwa pytania:
- **okazje:** czy w minutach, w których mózg pracował, skaner widzi na historii te same okazje;
- **transakcje:** czy każda zakończona według planu dałaby w badaniu ten sam koniec i wynik.

Porównanie liczy badanie na cenach z karty, czyli zaokrąglonych do kroku ceny giełdy. Badania
rodzin kroku ceny nie znają, a jeden krok potrafi zamienić cel na stop, więc osobno, już bez oceny,
jest wynik na cenach skanera. Transakcje, które skończył strażnik, zatrzymanie albo dziura w danych,
nie mają odpowiednika w badaniu: też liczą się osobno. Zgodność nic nie mówi o zysku.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import polars as pl

from goatcash.brain._impl.chances import cycle_of
from goatcash.brain._impl.decision import ENTRY_VALID_MS
from goatcash.brain._impl.desk import Closed
from goatcash.brain._impl.labels import (
    Candidate,
    FundingRates,
    MinuteBars,
    RLabel,
    label_r,
)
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
FILL_MINUTES = ENTRY_VALID_MS // MINUTE_MS
WORST = 10
WARMUP_MS = {"1m": MINUTE_ROWS * MINUTE_MS, "1h": HOUR_ROWS * HOUR_MS}
WIDTH_MS = {"1m": MINUTE_MS, "1h": HOUR_MS}


@dataclass(frozen=True, slots=True, order=True)
class Key:
    """Jedna okazja; `decided_ms` to koniec świecy, z której powstała."""

    decided_ms: int
    symbol: str
    family: str
    horizon: str
    side: str


@dataclass(frozen=True, slots=True)
class History:
    """Świece i stawki jednej pary pobrane po fakcie; te same kolumny co na żywo."""

    minutes: pl.DataFrame
    hours: pl.DataFrame
    funding: pl.DataFrame


@dataclass(frozen=True, slots=True)
class Seen:
    """Co mózg widział: minuty z cyklem decyzji i okazje, które w nich dostał silnik."""

    cycles: frozenset[int]  # numery minut
    chances: frozenset[Key]
    accepted: frozenset[Key]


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


def key_of(done: Closed) -> Key:
    """Ważność zlecenia liczy się od pełnej minuty po okazji (`decision._enter_from`)."""
    t = done.trade
    decided = t.valid_until_ms - ENTRY_VALID_MS - MINUTE_MS
    return Key(decided, t.symbol, t.family, t.horizon, t.direction)


def seen(bodies: Iterable[str], from_ms: int, to_ms: int) -> Seen:
    """Okazje z wpisów cykli, każda raz, choć godzinową skaner powtarza przez całą godzinę."""
    cycles: set[int] = set()
    chances: set[Key] = set()
    accepted: set[Key] = set()
    for body in bodies:
        cycle = cycle_of(body)
        cycles.add(int(cycle["input"]["now_ms"]) // MINUTE_MS)
        for o in cycle["input"]["opportunities"]:
            decided = int(o["decided_ms"])
            if from_ms <= decided < to_ms:
                chances.add(Key(decided, o["symbol"], o["family"], o["horizon"], o["direction"]))
        for card in cycle["output"]["cards"]:
            if card["approval"] is not None and card["approval"]["approved"]:
                order = card["order"]
                decided = int(order["valid_until_ms"]) - ENTRY_VALID_MS - MINUTE_MS
                accepted.add(
                    Key(
                        decided,
                        order["symbol"],
                        card["family"],
                        card["horizon"],
                        order["direction"],
                    )
                )
    return Seen(frozenset(cycles), frozenset(chances), frozenset(accepted))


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


def lab_result(cand: Candidate, history: History) -> RLabel:
    """Etykieta na świecach do dziś. Gdy limit czasu wypada w przyszłości, etykieta byłaby nieznana
    (`unknown`), choć stop albo cel mógł już paść: wtedy liczymy do ostatniej znanej świecy."""
    m = history.minutes
    bars = MinuteBars(*(m[name].to_numpy() for name in ("ts_ms", "open", "high", "low", "close")))
    # rozliczenie bywa zapisane z milisekundami po pełnej minucie; biurko też liczy je w niej
    rates = (
        history.funding.with_columns(pl.col("ts_ms") // MINUTE_MS * MINUTE_MS)
        .unique("ts_ms", keep="last")
        .sort("ts_ms")
    )
    paid = FundingRates(rates["ts_ms"].to_numpy(), rates["value"].to_numpy())

    def label(minutes: int) -> RLabel:
        return label_r(
            bars,
            replace(cand, max_minutes=minutes),
            funding=paid,
            entry_mode="limit",
            fill_minutes=FILL_MINUTES,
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


def compare(
    closed: Sequence[Closed],
    brain: Seen,
    histories: Mapping[str, History],
    from_ms: int,
    to_ms: int,
) -> dict[str, Any]:
    """Raport zgodności okazji z [from_ms, to_ms) i transakcji, które z nich powstały."""
    lab: dict[Key, Candidate] = {}
    for symbol, history in histories.items():
        lab |= candidates(symbol, history, from_ms, to_ms)
    mine = {k for k in brain.chances if k.symbol in histories}
    there = {k for k in lab if watched(k, brain.cycles)}
    pairs: list[Pair] = []
    outside: Counter[str] = Counter()
    no_card = 0
    for done in closed:
        key = key_of(done)
        if not from_ms <= key.decided_ms < to_ms:
            continue
        no_card += key not in brain.accepted
        if done.end != "expired" and not by_strategy(done):
            outside["po anomalii" if done.trade.tightened else done.end] += 1
            continue
        if key.symbol not in histories:
            outside["brak historii"] += 1
            continue
        pairs.append(_pair(done, key, lab.get(key), histories[key.symbol]))
    live_net = sum(p.live_net for p in pairs)
    lab_net = sum(p.lab_net for p in pairs)
    # Suma różnic bez znaku, bo przeciwne błędy dwóch transakcji nie mogą się znosić, a miarą jest
    # wielkość wyników, bo ich suma bywa bliska zera.
    gaps, scale = sum(p.gap for p in pairs), sum(abs(p.lab_net) for p in pairs)
    filled = [p for p in pairs if p.live_opened_ms is not None]
    difference = gaps / scale if scale else None
    return {
        "from_ms": from_ms,
        "to_ms": to_ms,
        "cycles": len(brain.cycles),
        "chances_live": len(mine),
        "chances_lab": len(there),
        "chances_both": len(mine & there),
        "only_live": sorted(mine - there),
        "only_lab": sorted(there - mine),
        "trades": len(filled),
        "unfilled": len(pairs) - len(filled),
        "same": sum(p.same for p in pairs),
        "live_net": live_net,
        "lab_net": lab_net,
        "gaps": gaps,
        "raw_net": sum(p.raw_net for p in pairs),
        "scale": scale,
        "difference": difference,
        "worst": sorted((p for p in pairs if not p.same or p.gap), key=lambda p: -p.gap)[:WORST],
        "outside": dict(sorted(outside.items())),
        "no_card": no_card,
        "passed": None
        if difference is None or not filled
        else difference < MAX_DIFFERENCE and not no_card,
    }


def _pair(done: Closed, key: Key, cand: Candidate | None, history: History) -> Pair:
    if cand is None:
        lab = raw = None
    else:
        lab, raw = lab_result(on_card(cand, done), history), lab_result(cand, history)
    qty = float(done.trade.first_qty)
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
    if lab is None or lab.reason not in {"target", "stop", "time"}:
        return 0.0
    return lab.r_net * lab.risk * qty


def on_card(cand: Candidate, done: Closed) -> Candidate:
    """Ta sama okazja z cenami karty. Etykieta sama liczy cel z R, a zapis R ma skończoną liczbę
    cyfr: najbliższa większa liczba stawia cel o ułamek kroku dalej, więc cena równa celowi nadal
    go nie przechodzi, a następny krok już tak."""
    t = done.trade
    reward = abs(t.target - t.entry) / abs(t.entry - t.first_stop)
    return replace(
        cand,
        reference=float(t.entry),
        stop=float(t.first_stop),
        target_r=math.nextafter(float(reward), math.inf),
    )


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
        f"transakcje według planu: {r['trades']}, zlecenia bez wypełnienia: {r['unfilled']}, "
        f"ten sam koniec w tej samej minucie: {r['same']} z {r['trades'] + r['unfilled']}",
        f"wynik na żywo {r['live_net']:.2f} USD, w badaniu {r['lab_net']:.2f} USD",
        f"różnice transakcji razem {r['gaps']:.2f} USD, czyli {_percent(r['gaps'], r['scale'])} "
        "ich wielkości",
        f"to samo badanie bez kroku ceny giełdy: {r['raw_net']:.2f} USD",
    ]
    lines += [f"  poza porównaniem ({name}): {n}" for name, n in r["outside"].items()]
    if r["no_card"]:
        lines.append(f"  BŁĄD: transakcje bez karty ze zgodą strażnika: {r['no_card']}")
    for name, keys in (("tylko na żywo", r["only_live"]), ("tylko na historii", r["only_lab"])):
        lines += [f"  okazja {name}: {_name(k)}" for k in keys[:WORST]]
    lines += [
        f"  {_name(p.key)}: na żywo {_ENDS.get(p.live_end, p.live_end)} {p.live_net:.2f} USD, "
        f"w badaniu {'nie ma okazji' if p.lab is None else _ENDS[p.lab.reason]} "
        f"{p.lab_net:.2f} USD"
        for p in r["worst"]
    ]
    verdict = {
        None: "za mało danych: żadna transakcja według planu nie skończyła się w tym okresie",
        True: "zgodne: różnica poniżej 1%",
        False: "NIEZGODNE: różnica co najmniej 1% albo transakcja bez karty",
    }[r["passed"]]
    return "\n".join([*lines, verdict, "To porównanie sposobu liczenia, nie dowód zysku."]) + "\n"


def _name(k: Key) -> str:
    when = np.datetime64(k.decided_ms, "ms").astype("datetime64[m]")
    return f"{when} {k.symbol} {k.family}/{k.horizon} {k.side}"
