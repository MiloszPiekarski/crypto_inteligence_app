"""Dziennik decyzji do przeszukania i odtworzenia (BA8, część 4). Tylko odczyt.

Jedno zapytanie obejmuje najwyżej dobę (z zapasem na zmianę czasu) i czyta najwyżej `READ` wpisów,
więc koszt nie rośnie z wiekiem dziennika. Minuty bez okazji z tym samym powodem są jednym wierszem.
"""

from __future__ import annotations

import json
from typing import Any, Literal, LiteralString

import psycopg

from goatcash.brain._impl.chances import cycle_of, is_accepted, is_late, shown_card, texts
from goatcash.brain._impl.decision import describe
from goatcash.brain._impl.journal import JournalError, canonical, engine_id, replay
from goatcash.brain._impl.ledger import chain_digest

Show = Literal["chances", "accepted", "events", "all"]
READ = 300
GAP_MS = 5 * 60_000  # tyle samo ciszy znaczy na ekranie „mózg nie działa”
MAX_SPAN_MS = 25 * 3_600_000  # doba z cofnięciem zegara

_SPAN: LiteralString = """
WITH span AS MATERIALIZED (
  SELECT seq FROM brain_ledger
   WHERE portfolio = 'shadow' AND created_at >= to_timestamp(%s) AND created_at < to_timestamp(%s))
SELECT min(seq), max(seq) FROM span"""
# Kolejność i kursor po numerze wpisu, a nie po czasie: zegar bazy może się cofnąć. Granice
# numerów z `_SPAN` pilnują, żeby baza nie czytała wpisów spoza pytanej doby.
_PAGE: LiteralString = """
SELECT seq, kind, floor(extract(epoch FROM created_at) * 1000)::bigint, body
  FROM brain_ledger
 WHERE portfolio = 'shadow'
   AND created_at >= to_timestamp(%(from)s) AND created_at < to_timestamp(%(to)s)
   AND seq >= %(first)s AND seq <= %(last)s AND seq < %(before)s
   AND CASE kind
         WHEN 'prices' THEN %(events)s
           AND (body NOT LIKE '%%"closed":[]%%' OR body NOT LIKE '%%"late":[]%%')
         WHEN 'cycle' THEN CASE
           WHEN %(idle)s THEN true
           WHEN NOT %(cards)s OR body LIKE '%%"output":{"cards":[]%%' THEN false
           WHEN %(accepted)s AND body NOT LIKE '%%"approved":true%%' THEN false
           WHEN strpos(body, %(symbol)s) = 0 THEN false
           WHEN NOT pg_input_is_valid(body, 'jsonb') THEN true  -- wiersz „nieczytelny wpis”
           ELSE jsonb_path_exists(body::jsonb,
             '$.cycle.output.cards[*] ? (!exists(@.rejections[*] ? (@.code == "signal_age")))')
         END
         ELSE %(events)s AND %(symbol)s = ''
       END
 ORDER BY seq DESC LIMIT %(limit)s"""
_VOTES: LiteralString = """
SELECT seq, card, body FROM brain_evidence WHERE portfolio = 'shadow' AND seq = ANY(%s)"""
_ONE: LiteralString = """
SELECT floor(extract(epoch FROM created_at) * 1000)::bigint, prev_digest, digest, body
  FROM brain_ledger WHERE portfolio = 'shadow' AND seq = %s AND kind = 'cycle'"""


class UnreadableEntryError(RuntimeError):
    """Wpisu nie da się pokazać: zepsuty albo z wersji o innym zapisie."""


def page(  # noqa: PLR0913, PLR0917
    conn: psycopg.Connection[Any],
    from_ms: int,
    to_ms: int,
    show: Show,
    symbol: str | None,
    before: int | None,
) -> dict[str, Any]:
    """Wiersze od najnowszego i numer, od którego czytać dalej (`None` = to już wszystko)."""
    if not 0 < to_ms - from_ms <= MAX_SPAN_MS:
        raise ValueError("okres dziennika: najwyżej 25 h")
    first, last = conn.execute(_SPAN, (from_ms / 1000, to_ms / 1000)).fetchone() or (None, None)
    if first is None:
        return {"entries": [], "next": None}
    rows = conn.execute(
        _PAGE,
        {
            "first": first,
            "last": last,
            "from": from_ms / 1000,
            "to": to_ms / 1000,
            "before": 2**62 if before is None else before,
            "events": show in {"events", "all"},
            "cards": show != "events",
            "accepted": show == "accepted",
            "symbol": "" if symbol is None else f'"symbol":"{symbol}"',
            "idle": show == "all" and symbol is None,
            "limit": READ,
        },
    ).fetchall()
    cycles = [seq for seq, kind, _, _ in rows if kind == "cycle"]
    votes = {(s, c): body for s, c, body in conn.execute(_VOTES, (cycles,))}
    out: list[dict[str, Any]] = []
    for seq, kind, at, body in rows:
        try:
            entry = _entry(seq, kind, at, body, votes, show, symbol)
        except (ValueError, TypeError, LookupError, AttributeError):
            entry = unreadable(seq, at)
        if entry is None:
            continue
        if out and _same_quiet(out[-1], entry):
            out[-1]["from_ms"], out[-1]["minutes"] = at, out[-1]["minutes"] + 1
            continue
        out.append(entry)
    return {"entries": out, "next": rows[-1][0] if len(rows) == READ else None}


def unreadable(seq: int, at_ms: int) -> dict[str, Any]:
    """Jeden zepsuty albo za stary wpis nie może zabrać całego dnia."""
    return _row(seq, "unreadable", at_ms)


def _row(seq: int, kind: str, at_ms: int) -> dict[str, Any]:
    return {
        "seq": seq,
        "at_ms": at_ms,
        "from_ms": at_ms,
        "minutes": 1,
        "kind": kind,
        "reasons": [],
        "chances": [],
        "closed": [],
        "event": None,
    }


def _entry(  # noqa: PLR0913, PLR0917
    seq: int,
    kind: str,
    at_ms: int,
    body: str,
    votes: dict[tuple[int, int], Any],
    show: Show,
    symbol: str | None,
) -> dict[str, Any] | None:
    """Wiersz dziennika albo `None`, gdy po dokładnym sprawdzeniu nie pasuje do szukania."""
    entry = _row(seq, kind, at_ms)
    if kind == "prices":
        doc = json.loads(body)
        entry["closed"] = [
            _ended(c) for c in doc["closed"] if symbol in {None, c["trade"]["symbol"]}
        ]
        entry["event"] = {"late": sum(float(x["amount"]) for x in doc["late"])}
        late = doc["late"] and symbol is None  # korekta zna numer transakcji, a nie walutę
        return entry if entry["closed"] or late else None
    if kind != "cycle":
        entry["event"] = _event(json.loads(body)["command"])
        return entry
    cycle = cycle_of(body)
    now, cards = cycle["input"]["now_ms"], cycle["output"]["cards"]
    entry["chances"] = [
        shown_card(seq, i, now, card, votes)
        for i, card in enumerate(cards)
        if not is_late(card)
        and symbol in {None, card["order"]["symbol"]}
        and (show != "accepted" or is_accepted(card))
    ]
    if entry["chances"]:
        return entry
    if show != "all" or symbol is not None:
        return None
    if cards:
        again = sorted({card["order"]["symbol"] for card in cards})
        entry["reasons"] = [f"tylko powtórki okazji sprzed kilku minut: {', '.join(again)}"]
    else:
        entry["reasons"] = texts(cycle["output"]["idle"])
    return entry


def _same_quiet(later: dict[str, Any], earlier: dict[str, Any]) -> bool:
    return (
        later["kind"] == earlier["kind"] == "cycle"
        and not later["chances"]
        and not earlier["chances"]
        and later["reasons"] == earlier["reasons"]
        and later["from_ms"] - earlier["at_ms"] <= GAP_MS  # przerwa w pracy ma być widoczna
    )


def _ended(closed: dict[str, Any]) -> dict[str, Any]:
    trade = closed["trade"]
    return {
        "symbol": trade["symbol"],
        "direction": trade["direction"],
        "family": trade["family"],
        "end": closed["end"],
        "price": None if closed["price"] is None else float(closed["price"]),
        "net": float(closed["net"]),
        "net_r": float(closed["net_r"]),
    }


def _event(command: dict[str, Any]) -> dict[str, Any]:
    """Co zrobił właściciel. Identyfikator konta zostaje w bazie: ekran mówi tylko „z panelu”."""
    by = command.get("by")
    value = command.get("value", command.get("equity", command.get("amount")))
    return {
        "source": None if by is None else "panel" if by.startswith("panel:") else "server",
        "close_positions": command.get("flatten"),
        "limit": command.get("name"),
        "value": None if value is None else float(value),
    }


def one_entry(conn: psycopg.Connection[Any], seq: int) -> dict[str, Any] | None:
    """Decyzja z numerem `seq` policzona od nowa z zapisanego wejścia."""
    row = conn.execute(_ONE, (seq,)).fetchone()
    if row is None:
        return None
    votes = {(s, c): vote for s, c, vote in conn.execute(_VOTES, ([seq],))}
    at_ms, prev, digest, body = row
    try:
        return _decision(seq, at_ms, digest, body, votes, intact=chain_digest(prev, body) == digest)
    except (ValueError, TypeError, LookupError, AttributeError) as exc:
        raise UnreadableEntryError(f"wpis {seq}: {type(exc).__name__}") from exc


def _decision(  # noqa: PLR0913
    seq: int,
    at_ms: int,
    digest: str,
    body: str,
    votes: dict[tuple[int, int], Any],
    *,
    intact: bool,
) -> dict[str, Any]:
    cycle = cycle_of(body)
    given, cards = cycle["input"], cycle["output"]["cards"]
    # najpierw suma: wpis zmieniony po zapisie nie może uchodzić za zgodny ani za „dawną wersję”
    result, texts_ = _again(cycle) if intact else ("different", [])
    return {
        "seq": seq,
        "at_ms": at_ms,
        "digest": digest,
        "replay": result,
        "data_age_ms": given["market"]["data_age_ms"],
        "btc_move_15m": _number(given["market"]["btc_move_15m"]),
        "stablecoin_price": _number(given["market"]["stablecoin_price"]),
        "exchange_ok": given["market"]["exchange_ok"],
        "regime": None if given["regime"] is None else given["regime"]["name"],
        "equity": float(given["guard"]["equity"]),
        "open_positions": len(given["positions"]),
        "opportunities": len(given["opportunities"]),
        "reasons": texts(cycle["output"]["idle"]),
        "cards": [
            {
                "chance": shown_card(seq, i, given["now_ms"], card, votes),
                "text": texts_[i] if texts_ else None,
            }
            for i, card in enumerate(cards)
        ],
    }


def _number(value: str | None) -> float | None:
    return None if value is None else float(value)


def _again(
    cycle: dict[str, Any],
) -> tuple[Literal["same", "other_version", "different"], list[str]]:
    """Ten sam kod co w mózgu. Opisy kart tylko z decyzji, którą udało się odtworzyć."""
    if cycle.get("engine") != engine_id():
        return "other_version", []
    try:
        output = replay(canonical(cycle))
    except JournalError:
        return "different", []
    return "same", [describe(card) for card in output.cards]
