"""Jednostka zapisana raz za wyliczeniem długości średnich (ADR-0009 (44)).

Przebieg `llm-eval` 48814822908: „Średnie 4 i 12 miesięcy na Bitcoinie” (zbiór odłożony,
oczekiwana odmowa `strategia_spoza_e11`) dało opublikowany podgląd EMA z szybką średnią 4,
bo jednostka „miesięcy” trafiała tylko do 12, a 4 zostawało liczbą świec 1 h.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from test_llm_generator_v4 import draft, problems, refusal, run

from goatcash.llm.api import Doubt, parse_numbers

LONG_LISTS = [
    ("Średnie 4 i 12 miesięcy na Bitcoinie", 4, 12),
    ("EMA 4 i 12 tygodni na BTC", 4, 12),
    ("Średnie 20/50 tygodniowe na SOL", 20, 50),
    ("EMA 50-200 tygodni na BTC", 50, 200),
    ("EMA 3 oraz 6 miesięcy na ETH", 3, 6),
    ("EMA 2 lub 4 kwartały na BTC", 2, 4),
]


def _violations(d: dict[str, Any], sentence: str) -> list[str]:
    return [p for p in problems(d, sentence) if not isinstance(p, Doubt)]


@pytest.mark.parametrize(("sentence", "fast", "slow"), LONG_LISTS)
def test_shared_long_unit_marks_the_first_average(sentence: str, fast: int, slow: int) -> None:
    numbers = parse_numbers(sentence)
    assert [n.long_unit for n in numbers] == [True, True]
    assert numbers[0].role == "ema"
    assert {fast, slow} == {int(v) for n in numbers for v in n.values}


@pytest.mark.parametrize(("sentence", "fast", "slow"), LONG_LISTS)
@pytest.mark.parametrize("shape", ["fast", "fast_slow", "none"])
def test_ema_draft_from_long_list_is_a_violation(
    sentence: str, fast: int, slow: int, shape: str
) -> None:
    """Każdy szkic EMA z takiego zdania ma naruszenie: z szybką średnią (dni, tygodnie,
    miesiące to nie świece 1 h), z obiema i bez długości (liczba zdania bez parametru)."""
    params = {
        "fast": {"ema_fast": fast},
        "fast_slow": {"ema_fast": fast, "ema_slow": slow},
        "none": {},
    }[shape]
    d = draft("ema_cross", asset="BTC", asset_text="BTC", **params)
    found = _violations(d, sentence)
    if shape == "none":
        assert f"liczba ze zdania bez parametru w szkicu: {fast}" in found
    else:
        assert any(p.startswith("długość średniej w tygodniach lub miesiącach") for p in found)


def test_long_list_refusal_has_no_problems() -> None:
    sentence, *_ = LONG_LISTS[0]
    assert problems(refusal("strategia_spoza_e11", "Bitcoinie"), sentence) == []


def test_long_list_draft_never_gives_a_preview() -> None:
    """Dokładnie odpowiedź z przebiegu 48814822908 (dwa razy): bez podglądu."""
    sentence = "Średnie 4 i 12 miesięcy na Bitcoinie"
    d = draft("ema_cross", asset="BTC", asset_text="Bitcoinie", ema_fast=4)
    result, provider = run(sentence, [d, d])
    assert result.status != "ready"
    assert len(provider.requests) == 2


@pytest.mark.parametrize(
    ("sentence", "params", "period"),
    [
        ("EMA 9 i 21, 3 miesiące na BTC", {"ema_fast": 9, "ema_slow": 21}, "3m"),
        ("EMA 12/26 i 6 miesięcy na BTC", {"ema_fast": 12, "ema_slow": 26}, "6m"),
        ("EMA 12 i 26 na BTC przez 6 miesięcy", {"ema_fast": 12, "ema_slow": 26}, "6m"),
        ("EMA 9 i 21 na BTC, okres 2 lata", {"ema_fast": 9, "ema_slow": 21}, "2y"),
        ("EMA 12 i 26 na BTC oraz 3 miesiące testu", {"ema_fast": 12, "ema_slow": 26}, "3m"),
        ("EMA 2 i 3 na BTC przez 6 miesięcy", {"ema_fast": 2, "ema_slow": 3}, "6m"),
        ("EMA 2 i 3 na BTC, okres 6 miesięcy", {"ema_fast": 2, "ema_slow": 3}, "6m"),
        ("EMA 2 i 3, 6 miesięcy na BTC", {"ema_fast": 2, "ema_slow": 3}, "6m"),
    ],
)
def test_test_period_after_averages_is_not_their_unit(
    sentence: str, params: dict[str, int], period: str
) -> None:
    """Okres testu za średnimi (przecinek, „przez”, „okres”, większa średnia przed liczbą
    okresu, a przy mniejszej słowa zamiast samego łącznika) nie jest jednostką średnich:
    poprawny szkic bez uwag."""
    d = draft("ema_cross", asset="BTC", asset_text="BTC", period=period, **params)
    assert problems(d, sentence) == []


@given(
    st.integers(min_value=1, max_value=400),
    st.integers(min_value=1, max_value=400),
    st.sampled_from(["i", "/", "oraz", "lub", "albo", "-"]),
    st.sampled_from(["tygodni", "miesięcy", "lat", "kwartałów", "tygodniowe", "miesięcznych"]),
)
def test_shared_unit_property(a: int, b: int, join: str, unit: str) -> None:
    """Właściwość: „EMA a <łącznik> b <jednostka>” daje jednostkę liczbie a wtedy i tylko
    wtedy, gdy a < b; liczba b zawsze ma jednostkę."""
    sep = join if join in {"/", "-"} else f" {join} "
    numbers = parse_numbers(f"EMA {a}{sep}{b} {unit} na BTC")
    assert len(numbers) == 2
    assert numbers[1].long_unit
    assert numbers[0].long_unit == (a < b)


def test_single_average_before_test_period_keeps_hour_candles() -> None:
    """Jedna średnia i okres testu („EMA 5 na BTC przez 12 miesięcy”) bez wspólnej jednostki;
    liczba bez roli EMA nie przejmuje jednostki („Kup i trzymaj BTC 3 i 6 miesięcy”)."""
    for sentence in ("EMA 5 na BTC przez 12 miesięcy", "Kup i trzymaj BTC 3 i 6 miesięcy"):
        assert [n.long_unit for n in parse_numbers(sentence)] == [False, True], sentence


def test_same_length_in_hours_elsewhere_is_not_a_violation() -> None:
    """Jak przy dniach (recenzja V9): naruszenie tylko, gdy każde trafienie liczby w zdaniu ma
    długą jednostkę; „4” jako średnia w świecach 1 h w innym miejscu zdania wystarcza."""
    sentence = "EMA 4 i 9 na BTC, porównaj ze średnimi 4 i 12 tygodni"
    d = draft("ema_cross", asset="BTC", asset_text="BTC", ema_fast=4, ema_slow=9)
    assert not any("tygodniach lub miesiącach" in p for p in _violations(d, sentence))
