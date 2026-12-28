"""Okazje z wpisu cyklu w postaci dla ekranu: wspólne dla listy na żywo i dziennika (BA8)."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from typing import Any

LATE = "signal_age"  # skaner powtarza okazję przez godzinę; po trzech minutach jest spóźniona


def cycle_of(body: str) -> dict[str, Any]:
    return json.loads(body)["cycle"]


def texts(reasons: list[dict[str, str]]) -> list[str]:
    return [r["text"] for r in reasons]


def is_late(card: dict[str, Any]) -> bool:
    return any(r["code"] == LATE for r in card["rejections"])


def is_accepted(card: dict[str, Any]) -> bool:
    return card["approval"] is not None and card["approval"]["approved"]


def shown_card(
    seq: int, number: int, at_ms: int, card: dict[str, Any], votes: Mapping[tuple[int, int], Any]
) -> dict[str, Any]:
    order, approval = card["order"], card["approval"]
    return {
        "id": f"{seq}-{number}",
        "at_ms": at_ms,
        "symbol": order["symbol"],
        "direction": order["direction"],
        "family": card["family"],
        "horizon": card["horizon"],
        "klass": card["klass"],
        "entry": float(order["entry_high"]),
        "stop": float(order["stop"]),
        "target": float(order["targets"][-1]),
        "accepted": is_accepted(card),
        "reasons": texts(card["rejections"] if approval is None else approval["vetoes"]),
        "votes": votes.get((seq, number)),
    }


def chances_of(
    seq: int, body: str, votes: Mapping[tuple[int, int], Any]
) -> Iterator[tuple[tuple[Any, ...], dict[str, Any]]]:
    """Okazje cyklu bez spóźnionych, każda z kluczem, po którym poznać ją w następnej minucie."""
    cycle = cycle_of(body)
    for i, card in enumerate(cycle["output"]["cards"]):
        if is_late(card):
            continue
        order = card["order"]
        # ważność zlecenia liczy się od chwili okazji, więc odróżnia dwie okazje tej samej strategii
        key = (
            card["exchange"],
            order["symbol"],
            order["direction"],
            card["family"],
            card["horizon"],
            order["valid_until_ms"],
        )
        yield key, shown_card(seq, i, cycle["input"]["now_ms"], card, votes)
