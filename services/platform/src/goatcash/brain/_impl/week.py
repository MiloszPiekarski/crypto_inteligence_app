"""Raport tygodnia z dziennika Mózgu AI (BA8, część 5). Tylko odczyt, bez modelu językowego.

Tydzień to siedem dób UTC od poniedziałku. Dobę czyta się osobno, a zakończoną tylko raz: wpisów
nie da się zmienić, więc raport nie obciąża serwera przy każdym otwarciu. Okazja liczy się raz,
w dobie, od której wolno było w nią wejść, choć mózg widzi ją przez kilka minut.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from types import MappingProxyType
from typing import Any, LiteralString

import psycopg

from goatcash.brain._impl.chances import LATE, cycle_of, is_accepted, is_late
from goatcash.brain._impl.decision import ENTRY_VALID_MS, FAMILY_NAMES
from goatcash.brain._impl.desk import ZERO, Closed, Desk
from goatcash.brain._impl.results import FEW, SIGNATURE, report

MINUTE_MS = 60_000
DAY_MS = 86_400_000
GAP_MS = 5 * MINUTE_MS  # tyle samo ciszy znaczy na ekranie „mózg nie działa”
# Okazję z końca doby mózg widzi po północy, a skaner powtarza ją przez godzinę.
BEFORE_MS, AFTER_MS = 2 * MINUTE_MS, 65 * MINUTE_MS
PART_MS = 4 * 60 * MINUTE_MS  # tyle naraz, więc limit czasu bazy dotyczy kawałka doby
SETTLED_MS = AFTER_MS + MINUTE_MS  # wpis dostaje czas przed zatwierdzeniem transakcji
MAX_BACK = 520
KEEP_DAYS = 60

# Wpis rozbiera Python, nie baza: jest taniej niż `jsonb`, a zepsuty wpis nie przerywa odczytu.
_PART: LiteralString = """
SELECT seq, floor(extract(epoch FROM created_at) * 1000)::bigint, body FROM brain_ledger
 WHERE portfolio = 'shadow' AND kind = 'cycle'
   AND created_at >= to_timestamp(%s) AND created_at < to_timestamp(%s)"""
_FIRST: LiteralString = """
SELECT floor(extract(epoch FROM min(created_at)) * 1000)::bigint FROM brain_ledger
 WHERE portfolio = 'shadow'"""
_EVENTS: LiteralString = """
SELECT kind, count(*) FROM brain_ledger
 WHERE portfolio = 'shadow' AND kind = ANY(%s)
   AND created_at >= to_timestamp(%s) AND created_at < to_timestamp(%s)
 GROUP BY kind"""
_VOTES: LiteralString = """
WITH heard AS (
  SELECT body FROM brain_evidence
    JOIN unnest(%s::bigint[], %s::int[]) AS shown (seq, card) USING (seq, card)
   WHERE portfolio = 'shadow')
SELECT vote ->> 'agent', vote ->> 'stance', count(*)
  FROM heard, jsonb_path_query(body, '$.votes[*]') AS vote GROUP BY 1, 2
 UNION ALL
SELECT gone ->> 'agent', 'missing', count(*)
  FROM heard, jsonb_path_query(body, '$.missing[*]') AS gone GROUP BY 1
 UNION ALL
SELECT NULL, NULL, count(*) FROM heard"""
OWNER_KINDS: Mapping[str, str] = MappingProxyType(
    {
        "stop": "zatrzymania",
        "restart": "wznowienia",
        "limit": "zmiany limitów",
        "reduce_risk": "zmniejszenia ryzyka",
        "cash": "zmiany kapitału",
    }
)
STANCES = ("supports", "opposes", "neutral", "missing")

# Powód odmowy po ludzku i bez szczegółów jednej okazji (nazwy waluty, liczby)
REASONS: Mapping[str, str] = MappingProxyType(
    {
        "regime": "strategia nie działa w takim stanie rynku",
        "regime_unknown": "stan rynku nieznany",
        "regime_age": "stan rynku policzony zbyt dawno",
        "market": "tej transakcji nie da się zrobić na rynku spot",
        "news_hold": "waluta wstrzymana po newsie",
        "levels": "poziomy planu w złej kolejności",
        "price_step": "krok ceny na giełdzie za bardzo zmienia plan",
        "size": "po limitach pozycja mniejsza niż najmniejsze zlecenie",
        "input": "złe dane wejściowe",
        "equity": "brak kapitału",
        "equity_stale": "brak świeżej wyceny kapitału",
        "halt": "handel zatrzymany",
        "drawdown": "za duży spadek kapitału",
        "daily_loss": "dzienny limit straty",
        "cooldown": "wyciszenie po gwałtownym ruchu rynku",
        "btc_move": "gwałtowny ruch BTC",
        "depeg": "stablecoin odkleił się od 1 USD",
        "exchange": "giełda zgłasza problem",
        "data_age": "za stare dane",
        "market_unknown": "brak ceny BTC, stablecoina albo stanu giełdy",
        "class": "klasa karty nie pasuje do trybu",
        "expired": "karta straciła ważność",
        "stop_order": "stop nie jest składany razem z wejściem",
        "no_risk": "brak ryzyka do podjęcia",
        "universe": "waluta spoza listy dozwolonych",
        "liquidity": "za mały albo nieznany dzienny obrót",
        "age": "waluta notowana za krótko",
        "volume_quality": "obrót niewiarygodny albo niesprawdzony",
        "max_positions": "za dużo otwartych pozycji",
        "coin_open": "na tej walucie jest już pozycja albo zlecenie",
        "risk_per_trade": "limit ryzyka jednej transakcji",
        "open_risk": "limit ryzyka wszystkich pozycji",
        "coin_exposure": "limit jednej waluty",
        "group_exposure": "limit grupy walut, które chodzą razem",
        "market_exposure": "limit jednej strony rynku",
        "leverage": "limit wartości wszystkich pozycji",
    }
)
HALVED = frozenset({"class_half", "drawdown_half"})  # zmniejszają pozycję, ale nie odmawiają

Key = tuple[Any, ...]
Entry = tuple[int, int, str]  # numer, chwila zapisu i treść wpisu cyklu


@dataclass(frozen=True, slots=True)
class Seen:
    """Okazja po wszystkich minutach, w których mózg ją widział."""

    strategy: str
    seq: int
    card: int
    accepted: bool
    late: bool  # mózg zobaczył ją dopiero po czasie, np. po przerwie w pracy
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DayPart:
    minutes: tuple[int, ...]  # chwile decyzji
    equity: tuple[Decimal, Decimal, Decimal] | None  # pierwsza, najniższa i ostatnia wycena
    chances: tuple[Seen, ...]
    unreadable: int


def monday(now_ms: int, back: int) -> int:
    """Początek tygodnia UTC, `back` tygodni temu (1.01.1970 to czwartek)."""
    day = now_ms // DAY_MS
    return (day - (day + 3) % 7 - 7 * back) * DAY_MS


class Days:
    """Doby dziennika. Zakończoną czytamy raz; jej wpisów nie da się już zmienić."""

    def __init__(self) -> None:
        self._known: dict[int, DayPart] = {}

    def missing(self, now_ms: int, back: int, first_ms: int | None) -> int | None:
        """Pierwsza zakończona doba tygodnia, której jeszcze nie znamy."""
        start = monday(now_ms, back)
        for day in range(start, start + 7 * DAY_MS, DAY_MS):
            if day in self._known or first_ms is None or day + DAY_MS + AFTER_MS <= first_ms:
                continue
            return day if day + DAY_MS + SETTLED_MS <= now_ms else None
        return None

    def read(self, conn: psycopg.Connection[Any], day_ms: int, now_ms: int) -> DayPart:
        if day_ms in self._known:
            return self._known[day_ms]
        part = day_part(_entries(conn, day_ms - BEFORE_MS, day_ms + DAY_MS + AFTER_MS), day_ms)
        if day_ms + DAY_MS + SETTLED_MS <= now_ms:
            self._known[day_ms] = part
            while len(self._known) > KEEP_DAYS:
                del self._known[next(iter(self._known))]
        return part


def _entries(conn: psycopg.Connection[Any], from_ms: int, to_ms: int) -> Iterator[Entry]:
    for start in range(from_ms, to_ms, PART_MS):
        span = (start / 1000, min(start + PART_MS, to_ms) / 1000)
        yield from sorted(conn.execute(_PART, span).fetchall(), key=lambda r: r[0])


def day_part(rows: Iterable[Entry], day_ms: int) -> DayPart:
    minutes: list[int] = []
    equity: list[Decimal] = []
    found: dict[Key, Seen] = {}
    unreadable = 0
    for seq, at, body in rows:
        inside = day_ms <= at < day_ms + DAY_MS
        if inside:
            minutes.append(at)
        try:
            cycle = cycle_of(body)
            seen = [_seen(seq, i, card) for i, card in enumerate(cycle["output"]["cards"])]
            worth = Decimal(str(cycle["input"]["guard"]["equity"]))
            if not worth.is_finite():
                raise ValueError("kapitał")
        except (ValueError, TypeError, LookupError, AttributeError, ArithmeticError):
            unreadable += inside
            continue
        if inside:
            equity.append(worth)
        for start, key, one in seen:
            if day_ms <= start < day_ms + DAY_MS:
                found[key] = one if key not in found else _better(found[key], one)
    return DayPart(
        tuple(minutes),
        (equity[0], min(equity), equity[-1]) if equity else None,
        tuple(found.values()),
        unreadable,
    )


def _seen(seq: int, number: int, card: dict[str, Any]) -> tuple[int, Key, Seen]:
    order, approval = card["order"], card["approval"]
    refused = card["rejections"] if approval is None else approval["vetoes"]
    late = is_late(card)
    codes = {str(r["code"]) for r in refused} - HALVED - {LATE}
    family, horizon, until = card["family"], card["horizon"], int(order["valid_until_ms"])
    key = (card["exchange"], order["symbol"], order["direction"], family, horizon, until)
    return (
        until - ENTRY_VALID_MS,
        key,
        Seen(
            f"{family}/{horizon}",
            seq,
            number,
            is_accepted(card),
            late,
            () if late else tuple(sorted(codes)),
        ),
    )


def _better(old: Seen, new: Seen) -> Seen:
    """Liczy się minuta, w której mózg okazję przyjął, a bez takiej ostatnia odmowa na czas."""
    if old.accepted or (new.late and not old.late):
        return old
    return new


def outages(minutes: Sequence[int], from_ms: int, to_ms: int) -> list[dict[str, int]]:
    """Przerwy dłuższe niż pięć minut, także na początku i na końcu okresu."""
    points = [from_ms, *sorted(minutes), to_ms]
    return [{"from_ms": a, "to_ms": b} for a, b in pairwise(points) if b - a > GAP_MS]


def first_entry(conn: psycopg.Connection[Any]) -> int | None:
    found = conn.execute(_FIRST).fetchone()
    return None if found is None or found[0] is None else int(found[0])


def week(  # noqa: PLR0913, PLR0917
    conn: psycopg.Connection[Any],
    days: Days,
    now_ms: int,
    back: int,
    first_ms: int | None,
    closed: Sequence[Closed] | None,
) -> dict[str, Any]:
    """Raport jednego tygodnia. `closed` puste (`None`) = wyniku nie da się odczytać."""
    start = monday(now_ms, back)
    end = min(start + 7 * DAY_MS, now_ms)
    since = end if first_ms is None else min(max(start, first_ms), end)  # wcześniej mózgu nie było
    parts = [
        days.read(conn, day, now_ms)
        for day in range(start, end, DAY_MS)
        if day + DAY_MS + AFTER_MS > since and since < end
    ]
    minutes = [at for p in parts for at in p.minutes if at < end]
    chances = [c for p in parts for c in p.chances]
    in_time = [c for c in chances if not c.late]
    refused = [c for c in in_time if not c.accepted]
    money = [p.equity for p in parts if p.equity is not None]
    events = dict(conn.execute(_EVENTS, (list(OWNER_KINDS), start / 1000, end / 1000)).fetchall())
    out: dict[str, Any] = {
        "weeks_ago": back,
        "from_ms": start,
        "to_ms": start + 7 * DAY_MS,
        "finished": start + 7 * DAY_MS <= now_ms,
        "since_ms": since,
        "until_ms": end,
        # minuty z decyzją i wszystkie, które już minęły
        "worked": len({at // MINUTE_MS for at in minutes} & set(_slots(since, end))),
        "expected": len(_slots(since, end)),
        "outages": outages(minutes, since, end),
        "unreadable": sum(p.unreadable for p in parts),
        "found": len(chances),
        "accepted": sum(c.accepted for c in chances),
        "refused": len(refused),
        "late": len(chances) - len(in_time),
        "reasons": [
            {"code": code, "text": REASONS.get(code, code), "count": n}
            for code, n in _by_count(Counter(r for c in refused for r in c.reasons))
        ],
        "equity": None
        if not money
        else {
            "first": float(money[0][0]),
            "lowest": float(min(m[1] for m in money)),
            "last": float(money[-1][2]),
        },
        **_results(chances, closed, start, end),
        **_team(conn, in_time),
        "owner": [{"kind": k, "count": events[k]} for k in OWNER_KINDS if k in events],
    }
    return {**out, "summary": summary(out)}


def _slots(from_ms: int, to_ms: int) -> range:
    """Minuty okresu bez tej, która jeszcze trwa."""
    return range(from_ms // MINUTE_MS, max(from_ms // MINUTE_MS, to_ms // MINUTE_MS))


def _by_count(counts: Counter[str]) -> list[tuple[str, int]]:
    return sorted(counts.items(), key=lambda x: (-x[1], x[0]))


def _results(
    chances: Sequence[Seen], closed: Sequence[Closed] | None, start: int, end: int
) -> dict[str, Any]:
    """Wynik transakcji zakończonych w tym tygodniu i to samo na strategię."""
    mine = [c for c in closed or [] if start <= c.at_ms < end]
    done = report(mine, Desk(ZERO))  # pozycje jeszcze otwarte pokazuje ekran na żywo
    names = sorted({c.strategy for c in chances} | set(done["strategies"]))
    filled = sorted((c for c in mine if c.price is not None), key=lambda c: c.net)
    return {
        "note": done["label"],
        "result": None if closed is None else done["all"],
        "strategies": [
            {
                "name": name,
                "found": sum(c.strategy == name for c in chances),
                "accepted": sum(c.strategy == name and c.accepted for c in chances),
                "result": done["strategies"].get(name),
            }
            for name in names
        ],
        "best": _trade(filled[-1]) if filled and filled[-1].net > 0 else None,
        "worst": _trade(filled[0]) if filled and filled[0].net < 0 else None,
    }


def _trade(done: Closed) -> dict[str, Any]:
    return {
        "symbol": done.trade.symbol,
        "direction": done.trade.direction,
        "family": done.trade.family,
        "end": done.end,
        "at_ms": done.at_ms,
        "net": float(done.net),
    }


def _team(conn: psycopg.Connection[Any], chances: Sequence[Seen]) -> dict[str, Any]:
    """Ile razy każdy agent miał dowód przy okazjach tygodnia i po której stronie."""
    rows = conn.execute(_VOTES, ([c.seq for c in chances], [c.card for c in chances])).fetchall()
    heard = next((int(n) for agent, stance, n in rows if agent is None and stance is None), 0)
    counts: dict[str, dict[str, int]] = {}
    for agent, stance, n in rows:
        if agent is not None and stance in STANCES:
            counts.setdefault(agent, dict.fromkeys(STANCES, 0))[stance] = int(n)
    return {
        "heard": heard,  # okazje, które zespół zdążył ocenić
        "agents": [{"agent": name, **n} for name, n in sorted(counts.items())],
    }


# --- zdania -------------------------------------------------------------------------------


def _number(value: float, digits: int = 2) -> str:
    text = f"{abs(value):,.{digits}f}".replace(",", " ").replace(".", ",")
    return text if round(value, digits) >= 0 else f"−{text}"


def _span(ms: int) -> str:
    hours, minutes = divmod(ms // MINUTE_MS, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def summary(w: dict[str, Any]) -> list[str]:
    """Raport w kilku zdaniach. Każda liczba pochodzi z pól raportu."""
    if not w["expected"]:
        return ["W tym tygodniu mózg nie pracował."]
    out = [
        f"Mózg podjął decyzję w {_number(w['worked'], 0)} z {_number(w['expected'], 0)} minut "
        f"({_number(100 * w['worked'] / w['expected'], 1)}%).",
    ]
    if w["outages"]:
        total = sum(o["to_ms"] - o["from_ms"] for o in w["outages"])
        out.append(f"Przerwy dłuższe niż 5 minut: {len(w['outages'])}, razem {_span(total)}.")
    if w["found"]:
        out.append(
            f"Znalezione okazje: {_number(w['found'], 0)}. Przyjęte {_number(w['accepted'], 0)}, "
            f"odrzucone {_number(w['refused'], 0)}, zauważone za późno {_number(w['late'], 0)}."
        )
    elif w["worked"] and not w["unreadable"]:
        out.append("Skanery nie znalazły żadnej okazji.")
    else:
        out.append("Nie wiadomo, ile było okazji.")
    if w["unreadable"]:
        out.append(
            f"Nieczytelne wpisy w dzienniku: {_number(w['unreadable'], 0)}. Ich okazji tu nie ma."
        )
    if w["reasons"]:
        top = w["reasons"][0]
        out.append(
            f"Najczęstszy powód odmowy: {top['text']} ({_number(top['count'], 0)} "
            f"z {_number(w['refused'], 0)} odrzuconych)."
        )
    out += _money_lines(w)
    if w["owner"]:
        done = ", ".join(f"{OWNER_KINDS[o['kind']]} {o['count']}" for o in w["owner"])
        out.append(f"Polecenia właściciela: {done}.")
    out.append(f"Pieniądze są {SIGNATURE}.")
    return out


def _money_lines(w: dict[str, Any]) -> list[str]:
    done, equity, out = w["result"], w["equity"], list[str]()
    if done is None:
        out.append("Wyniku transakcji nie da się odczytać, więc go nie podajemy.")
    elif not done["trades"]:
        out.append("Żadna transakcja się w tym tygodniu nie zakończyła.")
    else:
        out.append(
            f"Zakończone transakcje: {done['trades']}, wynik po kosztach "
            f"{_number(float(done['net']))} USD, a przy kosztach ×2 "
            f"{_number(float(done['net_double_cost']))} USD."
        )
        if done["warning"]:
            out.append(f"To {FEW}.")
    if equity is not None:
        out.append(
            f"Kapitał razem z otwartymi pozycjami: z {_number(equity['first'])} na "
            f"{_number(equity['last'])} USD, najniżej {_number(equity['lowest'])} USD."
        )
    return out


def text(w: dict[str, Any]) -> str:
    """Raport do logu serwera: te same liczby co na ekranie."""
    lines = [f"Tydzień {'zakończony' if w['finished'] else 'w toku'}", *w["summary"]]
    lines += [f"  odmowa: {r['text']}: {r['count']}" for r in w["reasons"]]
    for s in w["strategies"]:
        done = s["result"]
        family, _, horizon = s["name"].partition("/")
        tail = "" if done is None else f", transakcje {done['trades']}, wynik {done['net']} USD"
        name = FAMILY_NAMES.get(family, family)
        lines.append(f"  {name} {horizon}: okazje {s['found']}, przyjęte {s['accepted']}{tail}")
    lines.append(f"  okazje ocenione przez zespół: {w['heard']}")
    lines += [
        f"  agent {a['agent']}: za {a['supports']}, przeciw {a['opposes']}, "
        f"neutralny {a['neutral']}, bez danych {a['missing']}"
        for a in w["agents"]
    ]
    return "\n".join(lines) + "\n"
