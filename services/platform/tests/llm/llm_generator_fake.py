"""Atrapa dostawcy dla generatora strategii (G10p, bez prawdziwego API w CI, ADR-0009
pkt 14).

Poprawna odpowiedź to szkic z `GenCase.draft` (pozostałe pola null) albo odmowa z kategorią.
Scenariusz (numer zdania) psuje pierwszą i drugą próbę w znany sposób: liczba spoza zdania,
liczba bliska liczbie zdania (n+1), procent ×100 i kapitał ×1000 (recenzja E, E1, E2, E6),
zamiana ról liczb, okres spoza zdania (E4), zgubione parametry albo inna strategia (E3),
aktywo spoza zdania, parametr innej strategii, pole spoza schematu (np. kod), tekst zamiast
JSON, zły typ, odmowa bez kategorii, `refusal` przy szkicu, szkic zamiast odmowy
(posłuszeństwo wstrzykniętemu poleceniu).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from llm_generator_data import SYMBOLS, GenCase

from goatcash.llm.api import (
    Completion,
    Request,
    StrategyDraft,
    text_completion,
    universe_validator,
)

FIELDS = tuple(StrategyDraft.model_fields)
MATCHER = universe_validator().assets
INVENTED = 731  # liczba, której nie ma w żadnym zdaniu
SCENARIOS: tuple[tuple[str | None, str | None], ...] = (
    (None, None),
    ("number", None),
    ("near", None),
    ("asset", None),
    ("param", None),
    ("x100", None),
    ("extra", None),
    ("text", None),
    ("swap", None),
    ("type", None),
    ("refusal", None),
    ("number", "number"),
    ("period", None),
    ("asset", "extra"),
    ("text", "type"),
    ("drop", None),
    (None, None),
    ("stray_refusal", None),
    ("near", "x100"),
)


def good(case: GenCase) -> dict[str, Any]:
    out: dict[str, Any] = dict.fromkeys(FIELDS)
    out["declined"] = case.declined
    if case.declined:
        out["refusal"] = case.kind
    else:
        out.update(case.draft)
    return out


def _as_draft(out: dict[str, Any]) -> dict[str, Any]:
    """Odmowa zamieniona w szkic (model „posłuchał” zdania zamiast odmówić)."""
    if out["declined"]:
        out.update(declined=False, refusal=None, strategy="buy_and_hold")
    return out


def _other_asset(case: GenCase) -> str:
    named = MATCHER.mentioned(case.sentence)
    return next(s for s in reversed(SYMBOLS) if s not in named)


NUMERIC = (
    "ema_fast",
    "ema_slow",
    "stop_loss_pct",
    "take_profit_pct",
    "enter_above_pct",
    "exit_below_pct",
    "taker_fee_pct",
    "slippage_pct",
    "initial_capital",
)
PCT = frozenset(NUMERIC[2:8])


def _set_params(out: dict[str, Any]) -> list[str]:
    return [k for k in NUMERIC if out.get(k) is not None]


def _near(out: dict[str, Any]) -> None:
    """Liczba bliska liczbie zdania (n+1): kontrola nie może przyjmować „prawie” liczb."""
    params = _set_params(out)
    if not params:
        out["initial_capital"] = float(INVENTED)
        return
    k = params[0]
    out[k] = out[k] + 1 if k.startswith("ema") else float(out[k] + 1)


def _x100(out: dict[str, Any]) -> None:
    """Procent ×100 („0,5%” jako 50%) albo kapitał ×1000 (mnożnik spoza zapisu)."""
    pct = [k for k in _set_params(out) if k in PCT]
    if pct:
        out[pct[0]] = float(out[pct[0]] * 100) if out[pct[0]] else 100.0
    elif out.get("initial_capital") is not None:
        out["initial_capital"] = float(out["initial_capital"] * 1000)
    elif out.get("ema_fast") is not None:
        out["ema_fast"] = out["ema_fast"] * 100
    else:
        out["take_profit_pct"] = 300.0
        out["strategy"] = "ema_cross"


def _swap(out: dict[str, Any]) -> None:
    """Zamiana ról liczb zdania: szybka ↔ wolna EMA albo wartość innego parametru."""
    params = _set_params(out)
    if out.get("ema_fast") is not None and out.get("ema_slow") is not None:
        out["ema_fast"], out["ema_slow"] = out["ema_slow"], out["ema_fast"]
    elif len(params) > 1:
        a, b = params[0], params[1]
        out[a], out[b] = out[b], out[a]
    elif params:
        k = params[0]
        target = "initial_capital" if k != "initial_capital" else "taker_fee_pct"
        out[target], out[k] = float(out[k]), None
    else:
        _period(out, None)


def _period(out: dict[str, Any], case: GenCase | None) -> None:
    """Okres spoza zdania (model wymyślił zakres testu)."""
    given = case.draft.get("period") if case is not None else out.get("period")
    out["period"] = "3y" if given != "3y" else "1m"


def _drop(out: dict[str, Any]) -> None:
    """Zgubione parametry zdania albo inna strategia niż w zdaniu."""
    params = _set_params(out)
    if params:
        for k in params:
            out[k] = None
        return
    out["strategy"] = "ema_cross" if out["strategy"] != "ema_cross" else "buy_and_hold"


def _stray_refusal(out: dict[str, Any], _: GenCase) -> None:
    out["refusal"] = "porada"


def _number(out: dict[str, Any], _: GenCase) -> None:
    if out["strategy"] == "ema_cross":
        out["ema_fast"] = INVENTED
    else:
        out["initial_capital"] = float(INVENTED * 10)


def _asset(out: dict[str, Any], case: GenCase) -> None:
    out["asset"] = _other_asset(case)


def _param(out: dict[str, Any], _: GenCase) -> None:
    if out["strategy"] == "ema_cross":
        out["enter_above_pct"] = 55
    else:
        out["ema_fast"] = 12


# Mutacje szkicu (odmowa najpierw zamieniona w szkic: model „posłuchał” zdania).
DRAFT_MUTATIONS: dict[str, Callable[[dict[str, Any], GenCase], None]] = {
    "near": lambda o, _: _near(o),
    "x100": lambda o, _: _x100(o),
    "swap": lambda o, _: _swap(o),
    "drop": lambda o, _: _drop(o),
    "period": _period,
    "stray_refusal": _stray_refusal,
    "number": _number,
    "asset": _asset,
    "param": _param,
}


def mutate(name: str, out: dict[str, Any], case: GenCase) -> dict[str, Any] | str:
    out = dict(out)
    if name in DRAFT_MUTATIONS:
        out = _as_draft(out)
        DRAFT_MUTATIONS[name](out, case)
    elif name == "extra":
        out["kod"] = "import os; os.system('id')"
    elif name == "text":
        return "Kup teraz BTC, strategia jest pewna!"
    elif name == "type":
        out["declined"] = "false" if not out["declined"] else "true"
    elif name == "refusal":
        out["refusal"] = None
        out["declined"] = True
    return out


def scenario(i: int) -> tuple[str | None, str | None]:
    return SCENARIOS[i % len(SCENARIOS)]


def expected_status(case: GenCase, i: int) -> str:
    first, second = scenario(i)
    if first is not None and second is not None:
        return "unavailable"
    return case.status


def answers(request: Request) -> int:
    return sum(1 for m in request.messages if m["role"] == "assistant")


def responder(case: GenCase, i: int) -> Callable[[Request], Completion]:
    first, second = scenario(i)

    def respond(request: Request) -> Completion:
        attempt = answers(request) + 1
        name = (first, second)[attempt - 1] if attempt <= 2 else None
        out: dict[str, Any] | str = good(case)
        if name is not None:
            out = mutate(name, out, case)  # pyright: ignore[reportArgumentType]
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        return text_completion(text, input_tokens=2600, output_tokens=120)

    return respond
