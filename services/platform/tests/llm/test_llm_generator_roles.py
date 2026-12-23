"""Generator: rola liczby ze słowa za liczbą (#293) i przyimek kierunku za liczbą (#295, N10).

Bez modelu: `parse_numbers` i `check_draft` na zdaniach PL i EN. Rola za liczbą działa tylko
dla liczby procentowej, gdy słowo roli stoi zaraz za nią, a słowo przed liczbą należy do
innej liczby (albo go nie ma); bez słowa za liczbą zachowanie jest jak wcześniej. Przyimek
„or above / lub poniżej” za liczbą dotyczy tej liczby, chyba że stoi przed następną liczbą.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from test_llm_generator_v4 import draft, problems

from goatcash.llm.api import Doubt, parse_numbers


def roles(sentence: str) -> list[tuple[str, str | None]]:
    return [(n.text, n.role) for n in parse_numbers(sentence)]


def directions(sentence: str) -> list[tuple[str, str | None]]:
    return [(n.text, n.direction) for n in parse_numbers(sentence)]


def violations(d: dict[str, Any], sentence: str) -> list[str]:
    return [p for p in problems(d, sentence) if not isinstance(p, Doubt)]


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("Buy and hold ETH with a 3% stop loss", [("3%", "stop")]),
        ("EMA 12/26 on BTC, 0.1% fee", [("12", "ema"), ("26", "ema"), ("0.1%", "fee")]),
        (
            "EMA 12/26 on BTC with 3% stop loss and 6% take profit",
            [("12", "ema"), ("26", "ema"), ("3%", "stop"), ("6%", "take")],
        ),
        ("3% stop loss and 6% take profit", [("3%", "stop"), ("6%", "take")]),
        ("0.1% fee and 0.05% slippage", [("0.1%", "fee"), ("0.05%", "slip")]),
        ("3 % stop loss", [("3 %", "stop")]),
        (
            "EMA 12/26 na ETH, stop loss 3% i 5% take profit",
            [("12", "ema"), ("26", "ema"), ("3%", "stop"), ("5%", "take")],
        ),
        # bez zmian: słowo przed liczbą jest jej własne
        ("stop loss at 3% take profit at 6%", [("3%", "stop"), ("6%", "take")]),
        ("stop loss 3% fee 0.1%", [("3%", "stop"), ("0.1%", "fee")]),
        ("stop loss 4%, take profit 8%", [("4%", "stop"), ("8%", "take")]),
        ("prowizja 0,1%, poślizg 0,05%", [("0,1%", "fee"), ("0,05%", "slip")]),
        # liczba bez % nie bierze roli zza siebie: „21” zostaje EMA
        ("EMA 9 i 21 stop loss 3%", [("9", "ema"), ("21", "ema"), ("3%", "stop")]),
        ("wejście powyżej 60% stop loss 4%", [("60%", "threshold"), ("4%", "stop")]),
    ],
)
def test_role_after_percent(sentence: str, expected: list[tuple[str, str | None]]) -> None:
    assert roles(sentence) == expected


@pytest.mark.parametrize(
    ("sentence", "d"),
    [
        (
            "EMA 12/26 on BTC, 0.1% fee",
            draft(
                "ema_cross", asset="BTC", asset_text="BTC", ema_fast=12, ema_slow=26,
                taker_fee_pct=0.1,
            ),
        ),
        (
            "EMA 12/26 on BTC with 3% stop loss and 6% take profit",
            draft(
                "ema_cross", asset="BTC", asset_text="BTC", ema_fast=12, ema_slow=26,
                stop_loss_pct=3, take_profit_pct=6,
            ),
        ),
    ],
)  # fmt: skip
def test_english_draft_with_role_after_number_passes(sentence: str, d: dict[str, Any]) -> None:
    """Poprawny szkic zdania z rolą za liczbą nie dostaje naruszenia (#293)."""
    assert violations(d, sentence) == []


def test_swapped_roles_after_numbers_are_a_violation() -> None:
    """Zamiana stop lossa z take profitem ze słów za liczbami jest wykrywana."""
    sentence = "EMA 12/26 on BTC with 3% stop loss and 6% take profit"
    swapped = draft(
        "ema_cross", asset="BTC", asset_text="BTC", ema_fast=12, ema_slow=26,
        stop_loss_pct=6, take_profit_pct=3,
    )  # fmt: skip
    assert violations(swapped, sentence)


_ROLE_WORD = {"stop": "stop loss", "take": "take profit", "fee": "fee", "slip": "slippage"}


@given(
    st.lists(st.sampled_from(sorted(_ROLE_WORD)), min_size=1, max_size=3, unique=True),
    st.lists(st.integers(1, 30), min_size=3, max_size=3),
    st.booleans(),
    st.sampled_from([" and ", ", ", " i "]),
)
def test_role_property_before_or_after(
    kinds: list[str], values: list[int], after: bool, join: str
) -> None:
    """Każda liczba procentowa dostaje rolę ze swojego słowa, stojącego przed nią albo za nią
    (cała lista w jednym szyku)."""
    parts = [
        f"{v}% {_ROLE_WORD[k]}" if after else f"{_ROLE_WORD[k]} {v}%"
        for k, v in zip(kinds, values, strict=False)
    ]
    sentence = "EMA 12/26 on BTC with " + join.join(parts)
    got = [r for _, r in roles(sentence)][2:]
    assert got == kinds


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        (
            "ETH assessment threshold: enter at 60% or above and exit at 45% or below",
            [("60%", "enter"), ("45%", "exit")],
        ),
        (
            "próg oceny BTC: wejście przy 60% i powyżej, wyjście przy 45% lub poniżej",
            [("60%", "enter"), ("45%", "exit")],
        ),
        ("enter at 60% or above, exit at 45%", [("60%", "enter"), ("45%", "exit")]),
        # przyimek zużyty przez 60% nie przechodzi na 45% w tym samym członie
        ("enter at 60% or above and exit at 45%", [("60%", "enter"), ("45%", None)]),
        # przyimek przed następną liczbą zostaje przy niej
        ("enter at 60% and above 45% exit", [("60%", "enter"), ("45%", "enter")]),
        ("wejście przy 60% i poniżej 45% wyjście", [("60%", "enter"), ("45%", "exit")]),
        ("wejście powyżej 60%, wyjście poniżej 45%", [("60%", "enter"), ("45%", "exit")]),
        ("enter above 60% and exit below 45%", [("60%", "enter"), ("45%", "exit")]),
    ],
)
def test_direction_preposition_after_number(
    sentence: str, expected: list[tuple[str, str | None]]
) -> None:
    assert directions(sentence) == expected


def test_threshold_with_preposition_after_has_no_direction_doubt() -> None:
    """„enter at 60% or above and exit at 45% or below” z poprawnym szkicem: bez wątpliwości
    kierunku (N10 dawało zbędne drugie wywołanie)."""
    sentence = "ETH assessment threshold: enter at 60% or above and exit at 45% or below"
    d = draft(
        "assessment_threshold", asset="ETH", asset_text="ETH", enter_above_pct=60,
        exit_below_pct=45,
    )  # fmt: skip
    assert problems(d, sentence) == []


# --- recenzja #293/#295 (docs/recenzje/E10-generator-role.md): etykiety, progi EN, liczby
# bez roli, „obce” słowo przed liczbą, przeczenie i zaimek za przyimkiem


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        # etykieta z „:” i nowa linia: fraza należy do następnej liczby (ustalenie 1)
        ("Buy and hold ETH. Fee: 0.1% slippage: 0.05%", [("0.1%", None), ("0.05%", None)]),
        ("Stop loss: 3% take profit: 6%", [("3%", None), ("6%", None)]),
        ("SL: 3% TP: 6%", [("3%", None), ("6%", None)]),
        ("Stop loss\n3%\nTake profit\n6%", [("3%", None), ("6%", None)]),
        # próg EN z własnym kierunkiem nie bierze słowa kosztu (ustalenie 2)
        (
            "Threshold on ETH: enter above 60% and exit below 45% fee 0.1%",
            [("60%", None), ("45%", None), ("0.1%", "fee")],
        ),
        # bez liczby za słowem kosztu: kierunek progu i tak chroni 45% (ustalenie 2)
        (
            "Threshold on ETH: enter above 60% and exit below 45% fees included",
            [("60%", None), ("45%", None)],
        ),
        # liczba bez roli przed frazą następnej liczby (ustalenie 3)
        (
            "EMA 9/21 on BTC, risk 2% take profit 6%",
            [("9", "ema"), ("21", "ema"), ("2%", None), ("6%", "take")],
        ),
        ("ryzyko 2% stop loss 1%", [("2%", None), ("1%", "stop")]),
        ("max drawdown 10% stop loss 3%", [("10%", None), ("3%", "stop")]),
        # „obce” słowo przed liczbą i brak słowa za nią: bez roli (ustalenie 4)
        (
            "Threshold on ETH enter above 60% with a 0.1% fee and exit below 45%",
            [("60%", None), ("0.1%", "fee"), ("45%", None)],
        ),
        # lista bez spójnika ze słowami za liczbami dalej działa
        ("3% stop loss 6% take profit", [("3%", "stop"), ("6%", "take")]),
        ("3% stop-loss and 6% take profit", [("3%", "stop"), ("6%", "take")]),
        # bez odstępu „3%stop” to nie fraza za liczbą
        ("3%stop loss", [("3%", None)]),
    ],
)
def test_review_role_cases(sentence: str, expected: list[tuple[str, str | None]]) -> None:
    assert roles(sentence) == expected


@pytest.mark.parametrize(
    ("sentence", "d"),
    [
        (
            "Kup i trzymaj ETH. Prowizja: 0,1% poślizg: 0,05%",
            draft("buy_and_hold", asset="ETH", asset_text="ETH", taker_fee_pct=0.1,
                  slippage_pct=0.05),
        ),
        (
            "Threshold on ETH: enter above 60% and exit below 45% fee 0.1%",
            draft("assessment_threshold", asset="ETH", asset_text="ETH", enter_above_pct=60,
                  exit_below_pct=45, taker_fee_pct=0.1),
        ),
        (
            "EMA 9/21 on BTC, risk 2% take profit 6%",
            draft("ema_cross", asset="BTC", asset_text="BTC", ema_fast=9, ema_slow=21,
                  take_profit_pct=6),
        ),
        (
            "Threshold on ETH enter above 60% with a 0.1% fee and exit below 45%",
            draft("assessment_threshold", asset="ETH", asset_text="ETH", enter_above_pct=60,
                  exit_below_pct=45, taker_fee_pct=0.1),
        ),
    ],
)  # fmt: skip
def test_review_drafts_pass(sentence: str, d: dict[str, Any]) -> None:
    """Poprawne szkice zdań z ustaleń 1–4 przechodzą (przed poprawką: naruszenie)."""
    assert violations(d, sentence) == []


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("nie wchodź przy 60% lub powyżej", [("60%", None)]),  # przeczenie (ustalenie 5)
        ("don't enter at 60% or above", [("60%", None)]),
        (  # zaimek za przyimkiem (ustalenie 6)
            "enter at 60% and below that exit at 45%",
            [("60%", "enter"), ("45%", "exit")],
        ),
        (  # spójnik „and” zużywa przyimek (ustalenie 7, M12)
            "enter at 60% and above and exit at 45%",
            [("60%", "enter"), ("45%", None)],
        ),
    ],
)
def test_review_direction_cases(sentence: str, expected: list[tuple[str, str | None]]) -> None:
    assert directions(sentence) == expected


_SWAP = {"stop": "take", "take": "stop", "fee": "slip", "slip": "fee"}
_FIELD = {"stop": "stop_loss_pct", "take": "take_profit_pct", "fee": "taker_fee_pct",
          "slip": "slippage_pct"}  # fmt: skip


@given(
    st.sampled_from([("stop", "take"), ("fee", "slip")]),
    st.tuples(st.integers(1, 9), st.integers(11, 19)),
    st.sampled_from(["before", "after", "mixed"]),
)
def test_swapped_pair_is_always_a_violation(
    pair: tuple[str, str], values: tuple[int, int], order: str
) -> None:
    """Każdy szyk (słowa przed liczbami, za nimi albo mieszany): szkic z zamienionymi
    wartościami pary ma naruszenie, a poprawny go nie ma."""
    (a, b), (x, y) = pair, values
    first = f"{_ROLE_WORD[a]} {x}%" if order != "after" else f"{x}% {_ROLE_WORD[a]}"
    second = f"{y}% {_ROLE_WORD[b]}" if order != "before" else f"{_ROLE_WORD[b]} {y}%"
    sentence = f"EMA 12/26 on BTC, {first} and {second}"
    base = {"asset": "BTC", "asset_text": "BTC", "ema_fast": 12, "ema_slow": 26}
    good = draft("ema_cross", **base, **{_FIELD[a]: x, _FIELD[b]: y})
    swapped = draft("ema_cross", **base, **{_FIELD[a]: y, _FIELD[b]: x})
    assert violations(good, sentence) == []
    assert violations(swapped, sentence)
