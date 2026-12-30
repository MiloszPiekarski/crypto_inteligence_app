"""Stan systemu (światła) i pogoda rynkowa na ekranie biurka (BA8, część 4).

Oba wynikają z wejścia zapisanych decyzji i z granic strażnika oraz silnika. Progów rynku tu
nie ma: światło „stoi” znaczy, że z tego powodu mózg nie otworzy nowej pozycji.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal, LiteralString, cast

import psycopg

from goatcash.bot_core.api import Limits, MarketState
from goatcash.brain._impl.decision import (
    ALLOWED_REGIMES,
    MAX_REGIME_AGE_MS,
    REGIME_NAMES,
    SURE_REGIME,
    guard_refusals,
)
from goatcash.brain._impl.journal import decode
from goatcash.brain._impl.ledger import State

Light = Literal["ok", "warn", "bad", "unknown"]
HOUR_MS = 3_600_000
HOURS = 7 * 24
SETTLED_MS = 60_000  # wpis z końca godziny mógł dostać czas przed zatwierdzeniem transakcji
OFF, UNKNOWN = "off", "unknown"  # godzina bez decyzji; decyzje były, ale stan rynku nieznany

_HOURLY: LiteralString = """
SELECT floor(extract(epoch FROM h) * 1000)::bigint,
       (SELECT jsonb_build_object('regime', CASE WHEN pg_input_is_valid(body, 'jsonb')
                                                 THEN body::jsonb #> '{cycle,input,regime}' END)
          FROM brain_ledger
         WHERE portfolio = 'shadow' AND kind = 'cycle'
           AND created_at >= h AND created_at < h + interval '1 hour'
         ORDER BY created_at DESC LIMIT 1)
  FROM generate_series(to_timestamp(%s), to_timestamp(%s), interval '1 hour') h
 ORDER BY h"""


# --- światła ------------------------------------------------------------------------------

_BY_CODE = {"data_age": "data", "market_unknown": "data", "exchange": "exchange"}
# odmowy, które nie zależą od okazji; każdy inny powód znaczy, że zabrakło miejsca w limicie
_GUARD_CODES = frozenset(
    {
        "input",
        "equity",
        "equity_stale",
        "halt",
        "drawdown",
        "daily_loss",
        "cooldown",
        "btc_move",
        "depeg",
    }
)


def lights(  # noqa: PLR0913, PLR0917
    last: dict[str, Any] | None,
    state: State | None,
    now_ms: int,
    held: tuple[bool, str],
    full: list[str],
    silent: str = "mózg nie działa",
) -> list[dict[str, str]]:
    """Cztery światła z ostatniej decyzji. `held`: czy właściciel albo zatrzask strażnika wstrzymał
    handel i zdanie o tym; `full`: limity prawie wyczerpane; `silent`: czemu nie ma decyzji.

    Powodów odmowy nie zgadujemy: strażnik dostaje próbną okazję bez wad i mówi, czy by ją wpuścił.
    """
    if last is None or state is None:
        text = f"Nie wiadomo: {silent}."
        return [_light(name, "unknown", text) for name in ("data", "regime", "exchange", "risk")]
    market = decode(MarketState, last["market"])
    limits = state.book.at(now_ms).active
    at = state.times.at_ms  # chwila ostatniego wpisu: na niej strażnik mierzy wiek wyceny
    refusals = guard_refusals(state.desk.positions(), market, state.guard, state.book, at)
    return [
        _light("data", *_data(market, limits, refusals)),
        _light("regime", *_regime(last["regime"], last["now_ms"])),
        _light("exchange", *_exchange(market.exchange_ok, refusals)),
        _light("risk", *_risk(state, limits, held, full, refusals)),
    ]


def _light(name: str, state: Light, text: str) -> dict[str, str]:
    return {"name": name, "state": state, "text": text}


def _data(market: MarketState, limits: Limits, refusals: dict[str, str]) -> tuple[Light, str]:
    age = market.data_age_ms
    if "data_age" in refusals:
        if age is None or age < 0:
            return "bad", "Brak ceny BTC."
        return "bad", (
            f"Najnowsza cena BTC miała {age // 1000} s, a strażnik przyjmuje "
            f"najwyżej {limits.max_data_age_ms // 1000} s."
        )
    if market.btc_move_15m is None:
        return "bad", "Nie wiadomo, jak BTC ruszył się w 15 minut: w świecach jest przerwa."
    if market.stablecoin_price is None:
        return "bad", "Brak świeżego kursu USDC do USDT."
    return "ok", "Ceny są świeże."


def _regime(regime: dict[str, Any] | None, now_ms: int) -> tuple[Light, str]:
    if regime is None or regime["name"] not in REGIME_NAMES:
        return "bad", "Stan rynku nieznany: mózg odrzuca każdą okazję."
    if not 0 <= now_ms - regime["known_ms"] <= MAX_REGIME_AGE_MS:
        return "bad", "Stan rynku policzony zbyt dawno: mózg odrzuca każdą okazję."
    name = REGIME_NAMES[regime["name"]]
    if Decimal(regime["match"]) < SURE_REGIME:
        return "warn", f"Stan rynku ({name}) jest chwiejny: mózg ryzykuje o połowę mniej."
    return "ok", f"Stan rynku znany: {name}."


def _exchange(ok: bool | None, refusals: dict[str, str]) -> tuple[Light, str]:
    if ok is None:
        return "bad", "Nie wiadomo, czy OKX działa: brak pełnej odpowiedzi giełdy."
    if "exchange" in refusals:
        return "bad", "OKX ogłasza przerwę w handlu albo nie podaje świeżych świec."
    return "ok", "OKX odpowiada."


def _risk(
    state: State, limits: Limits, held: tuple[bool, str], full: list[str], refusals: dict[str, str]
) -> tuple[Light, str]:
    if held[0]:
        return "bad", held[1]
    if "equity_stale" in refusals:
        why = (
            "Brak świeżej ceny otwartej pozycji, więc nie wiadomo, ile jest kapitału"
            if state.desk.positions()
            else "Kapitał nie jest jeszcze dziś wyceniony"
        )
        return "bad", f"{why}: strażnik nie wpuszcza nowych pozycji."
    if stops := [text for code, text in refusals.items() if code in _GUARD_CODES]:
        return "bad", f"Strażnik nie wpuszcza nowych pozycji: {'; '.join(stops)}."
    if full or refusals.keys() - _BY_CODE.keys():
        return (
            "warn",
            "Limit prawie wyczerpany: strażnik nie wpuści pozycji, która by go przekroczyła.",
        )
    return _reduced(state, limits)


def _reduced(state: State, limits: Limits) -> tuple[Light, str]:
    if state.guard.drawdown >= limits.drawdown_reduce:
        return "warn", "Kapitał spadł od szczytu na tyle, że strażnik ryzykuje o połowę mniej."
    if limits != Limits():
        return "warn", "Limity są inne niż domyślne, na przykład po „zmniejsz ryzyko”."
    return "ok", "Strażnik wpuszcza nowe pozycje w granicach limitów."


# --- pogoda -------------------------------------------------------------------------------


class Hours:
    """Stan rynku z ostatniej decyzji każdej godziny. Minione godziny czytamy raz."""

    def __init__(self) -> None:
        self._known: dict[int, str] = {}

    def read(self, conn: psycopg.Connection[Any], now_ms: int) -> list[tuple[int, str]]:
        last = now_ms // HOUR_MS * HOUR_MS
        first = last - (HOURS - 1) * HOUR_MS
        self._known = {h: name for h, name in self._known.items() if first <= h}
        start = next((h for h in range(first, last, HOUR_MS) if h not in self._known), last)
        fresh = {
            int(h): _name(found)
            for h, found in conn.execute(_HOURLY, (start / 1000, last / 1000)).fetchall()
        }
        found = self._known | fresh
        self._known = {h: n for h, n in found.items() if h + HOUR_MS + SETTLED_MS <= now_ms}
        return sorted(found.items())


def _name(found: dict[str, Any] | None) -> str:
    if found is None:
        return OFF
    return _regime_name(found["regime"])


def _regime_name(regime: Any) -> str:
    """Nazwa, której ta wersja nie zna, i zepsuty wpis to stan nieznany, a nie błąd ekranu."""
    name = cast("dict[str, Any]", regime).get("name") if isinstance(regime, dict) else None
    return name if isinstance(name, str) and name in REGIME_NAMES else UNKNOWN


def weather(
    hours: list[tuple[int, str]], last: dict[str, Any] | None, now_ms: int
) -> dict[str, Any]:
    """Odcinki tego samego stanu od najstarszego i stan teraz (z ostatniej decyzji).

    `last` jest puste, gdy mózg nie działa. Gdy działa, bieżąca godzina ma stan z ostatniej
    decyzji: zaraz po pełnej godzinie nowej decyzji jeszcze nie ma, ale to nie jest przerwa."""
    if last is not None and hours:
        hours = [*hours[:-1], (hours[-1][0], _regime_name(last["regime"]))]
    parts: list[dict[str, Any]] = []
    for start, name in hours:
        end = min(start + HOUR_MS, now_ms)
        if parts and parts[-1]["name"] == name:
            parts[-1]["to_ms"] = end
        elif parts or name != OFF:  # przed pierwszą decyzją mózgu nie było, więc nie było przerwy
            parts.append({"name": name, "from_ms": start, "to_ms": end})
    regime = None if last is None else last["regime"]
    name = _regime_name(regime)
    if regime is None or name == UNKNOWN or not parts:
        return {"now": None, "history": parts}
    return {
        "now": {
            "name": name,
            "since_ms": parts[-1]["from_ms"],
            "from_start": parts[-1]["from_ms"] == hours[0][0],
            "steady": Decimal(regime["match"]) >= SURE_REGIME,
            "allowed": [
                {"family": family, "direction": direction}
                for (family, direction), names in ALLOWED_REGIMES.items()
                if name in names
            ],
        },
        "history": parts,
    }
