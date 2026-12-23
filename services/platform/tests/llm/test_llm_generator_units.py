"""Długość średniej w tygodniach, miesiącach, kwartałach i latach (ADR-0009 (44)).

Przebieg `llm-eval` 48814822908: „Średnie 4 i 12 miesięcy na Bitcoinie” (zbiór odłożony,
oczekiwana odmowa `strategia_spoza_e11`) dało opublikowany podgląd EMA z szybką średnią 4,
bo jednostka „miesięcy” trafiała tylko do 12, a 4 zostawało liczbą świec 1 h. Przykłady
pozytywne i negatywne z niezależnej recenzji: `docs/recenzje/generator-jednostka-sredniej.md`.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from test_llm_generator_v4 import draft, problems, refusal, run

from goatcash.llm.api import Doubt, candle_interval, parse_numbers, parse_period

DAYS = "długość średniej w dniach"
JOINS = (
    *("i", "/", "oraz", "lub", "albo", "-", "–", ",", "x", "vs", "&", "do", "and"),
    *("kontra", "czy", "+", "×", "—", "a", "bądź", "versus"),
)
LONG = "długość średniej w tygodniach, miesiącach, kwartałach lub latach"
PERIODS = (None, "1m", "3m", "6m", "1y", "2y", "3y")

# zdanie, szybka, wolna: każdy szkic EMA z tych zdań ma naruszenie
LONG_AVERAGES = [
    ("Średnie 4 i 12 miesięcy na Bitcoinie", 4, 12),
    ("EMA 4 i 12 tygodni na BTC", 4, 12),
    ("Średnie 20/50 tygodniowe na SOL", 20, 50),
    ("EMA 50-200 tygodni na BTC", 50, 200),
    ("EMA 50–200 tygodni na BTC", 50, 200),
    ("EMA 3 oraz 6 miesięcy na ETH", 3, 6),
    ("EMA 2 lub 4 kwartały na BTC", 2, 4),
    ("EMA 1 i 2 lata na BTC", 1, 2),
    ("EMA 4 tygodnie i 12 tygodni na BTC", 4, 12),
    ("EMA 50-tygodniowa i 200-tygodniowa na BTC", 50, 200),
    ("Średnia 50-tygodniowa i 200-tygodniowa na BTC", 50, 200),
    ("EMA 50W i 200W na BTC", 50, 200),
    ("EMA 4 and 12 weeks on BTC", 4, 12),
    ("EMA 4 or 12 weeks on BTC", 4, 12),
    ("EMA 4 and 12 miesięcy na BTC", 4, 12),
    ("EMA 4/12 tyg. na BTC", 4, 12),
    ("EMA 4 i 12 m-cy na BTC", 4, 12),
    ("EMA 4, 12 tygodni na BTC", 4, 12),
    ("EMA 4 x 12 tygodni na BTC", 4, 12),
    ("EMA 4 vs 12 tygodni na BTC", 4, 12),
    ("EMA 4 & 12 tygodni na BTC", 4, 12),
    ("EMA od 4 do 12 tygodni na BTC", 4, 12),
    ("MA 50 i 200 tygodni na BTC", 50, 200),
    ("Golden cross 50/200 tygodni na BTC", 50, 200),
    ("Przecięcie średnich na BTC: 4 i 12 miesięcy", 4, 12),
    ("EMA 20 i 50 tygodni przez 2 lata na BTC", 20, 50),
    # liczba przed wyliczeniem z rolą inną niż średnia (kapitał) nie tworzy pary z 4
    ("Średnie kroczące na BTC, kapitał 1000, 4 i 12 tygodni", 4, 12),
    # skróty i odmiany jednostek (recenzja rundy 2, D3 i mutacje R2, R3, R5, R13)
    ("EMA 4 i 12 tyg na BTC", 4, 12),
    ("EMA 4 i 12 mies. na BTC", 4, 12),
    ("EMA 4 i 12 msc na BTC", 4, 12),
    ("EMA 4 i 12 mc na BTC", 4, 12),
    ("EMA 2 i 4 kw. na BTC", 2, 4),
    ("EMA 4 and 12 wks on BTC", 4, 12),
    ("EMA 1 i 2-letnia na BTC", 1, 2),
    ("EMA 1 i 2 latach na BTC", 1, 2),
    ("EMA 1 and 2 years on BTC", 1, 2),
    ("EMA 2 and 4 quarters on BTC", 2, 4),
    ("EMA 4 to 12 weeks on BTC", 4, 12),
    # liczba przed wyliczeniem nie tworzy pary: bez roli i bez łącznika (numer wariantu)
    # albo średnia, która ma już długą jednostkę
    ("Golden cross 2 średnich na BTC: 4 i 12 miesięcy", 4, 12),
    ("EMA 50 tygodni, 4 i 12 miesięcy na BTC", 4, 12),
    # skróty średnich pisane wielką literą (recenzja rundy 3, Z2)
    ("SMA 20 i 50 tygodni na BTC", 20, 50),
    ("WMA 20 i 50 tygodni na BTC", 20, 50),
    # łączniki i skróty z recenzji rundy 6 (Z2, D1)
    ("EMA 4 kontra 12 miesięcy na BTC", 4, 12),
    ("EMA 4 versus 12 miesięcy na BTC", 4, 12),
    ("EMA 4 czy 12 miesięcy na BTC", 4, 12),
    ("EMA 4 bądź 12 miesięcy na BTC", 4, 12),
    ("EMA 4 a 12 miesięcy na BTC", 4, 12),
    ("EMA 4 + 12 miesięcy na BTC", 4, 12),
    ("EMA 4 — 12 miesięcy na BTC", 4, 12),
    ("EMA 4 × 12 miesięcy na BTC", 4, 12),
    ("EMA 4 i 12 mcy na BTC", 4, 12),
    ("EMA 4 i 12 mscy na BTC", 4, 12),
    # nawias, cudzysłów i skróty angielskie (recenzja rundy 7, Z3 i Z4)
    ("EMA (4 i 12) tygodni na BTC", 4, 12),
    ("Średnie 4 i 12 (miesięcy) na BTC", 4, 12),
    ("EMA 4 i 12 [miesiące] na BTC", 4, 12),
    ("EMA „4” i „12” tygodni na BTC", 4, 12),
    ('EMA "4" i "12" tygodni na BTC', 4, 12),
    ("EMA [4 i 12] miesięcy na BTC", 4, 12),
    ("EMA «4» i «12» tygodni na BTC", 4, 12),
    ("EMA \u20184\u2019 i \u201812\u2019 tygodni na BTC", 4, 12),
    ("EMA '4' i '12' tygodni na BTC", 4, 12),
    ("EMA 4 i 12 mths na BTC", 4, 12),
    ("EMA 4 i 12 mth na BTC", 4, 12),
    ("EMA 4 i 12 mos na BTC", 4, 12),
    ("EMA 4 i 12 yrs na BTC", 4, 12),
    ("EMA 1 i 2 yr na BTC", 1, 2),
    ("EMA 21W i 50W na BTC", 21, 50),
    ("EMA 21-W i 50-W na BTC", 21, 50),
    # cudzysłowy „“, »«, «» i nawiasy ze spacjami (recenzja rundy 8, Z3 i D1)
    ("EMA \u201e4\u201c i \u201e12\u201c miesięcy na BTC", 4, 12),
    ("EMA »4« i »12« tygodni na BTC", 4, 12),
    ("Średnie 4 i 12 «miesięcy» na BTC", 4, 12),
    ("EMA ( 4 i 12 ) tygodni na BTC", 4, 12),
    ("EMA (4 i 12) (tygodni) na BTC", 4, 12),
]

# zdanie, szybka, wolna, okres: poprawny szkic bez uwag (okres testu za średnimi w świecach)
HOUR_AVERAGES = [
    ("EMA 9 i 21, 3 miesiące na BTC", 9, 21, "3m"),
    ("EMA 9 i 21 na BTC, 3 miesiące", 9, 21, "3m"),
    ("EMA 12/26 i 6 miesięcy na BTC", 12, 26, "6m"),
    ("EMA 12/26, 6 miesięcy na BTC", 12, 26, "6m"),
    ("EMA 12 i 26 na BTC przez 6 miesięcy", 12, 26, "6m"),
    ("EMA 9 i 21 na BTC, okres 2 lata", 9, 21, "2y"),
    ("EMA 12 i 26 na BTC oraz 3 miesiące testu", 12, 26, "3m"),
    ("EMA 2 i 3 na BTC przez 6 miesięcy", 2, 3, "6m"),
    ("EMA 2 i 3 na BTC, okres 6 miesięcy", 2, 3, "6m"),
    ("EMA 2 i 3, 6 miesięcy na BTC", 2, 3, "6m"),
    ("EMA 2 i 3 oraz okres 6 miesięcy na BTC", 2, 3, "6m"),
    ("EMA 9 i 21 oraz test przez 24 miesiące na BTC", 9, 21, "2y"),
    ("EMA 9/21 i 24 miesiące na BTC", 9, 21, "2y"),
    ("EMA 9 i 21 i 24 miesiące na BTC", 9, 21, "2y"),
    ("EMA 12 i 26 oraz 36 miesięcy na BTC", 12, 26, "3y"),
    ("EMA 2 i 3 i 6 miesięcy na BTC", 2, 3, "6m"),
    ("EMA 2/3 i 6 miesięcy na BTC", 2, 3, "6m"),
    ("EMA 2/3/6 miesięcy na BTC", 2, 3, "6m"),
    ("BTC EMA 5 i 10 - 12 miesięcy", 5, 10, "1y"),
    ("BTC EMA 5 i 10 – 12 miesięcy", 5, 10, "1y"),
    ("BTC: EMA 5/10 – 12 miesięcy", 5, 10, "1y"),
    ("EMA 9 i 21 na BTC w ostatnim roku", 9, 21, "1y"),
    ("EMA 12/26 przez 30 dni na BTC", 12, 26, "1m"),
    # średnie nazwane osobno, okres po przecinku (recenzja rundy 2, B1)
    ("Szybka EMA 9, wolna EMA 21, 24 miesiące na BTC", 9, 21, "2y"),
    ("Szybka EMA 12, wolna 26, 36 miesięcy na BTC", 12, 26, "3y"),
    ("EMA 9 i EMA 21, 24 miesiące na BTC", 9, 21, "2y"),
    ("EMA9 i EMA21, 24 miesiące na BTC", 9, 21, "2y"),
    ("EMA 9 a EMA 21, 24 miesiące na BTC", 9, 21, "2y"),
    ("Szybka średnia 9, wolna średnia 21, 24 miesiące na BTC", 9, 21, "2y"),
    ("EMA fast 9, slow 21, 24 miesiące, BTC", 9, 21, "2y"),
    ("Bitcoin, EMA szybka 3 i wolna 8, 12 miesięcy", 3, 8, "1y"),
    ("MA 9 i 21, 24 miesiące na BTC", 9, 21, "2y"),
    # okres w dalszej części zdania ze słowem średniej, po pełnej parze (recenzja rundy 3, B1)
    ("EMA 9 i 21 na BTC, okres testu EMA 6 miesięcy", 9, 21, "6m"),
    ("Test EMA 9/21 na BTC, okres EMA 6 miesięcy", 9, 21, "6m"),
    ("EMA 9 i 21 na BTC, backtest EMA 2 lata", 9, 21, "2y"),
    ("EMA 9 i 21 na BTC. Test EMA 2 lata.", 9, 21, "2y"),
    ("EMA 9 i 21 na BTC, średnie liczone 6 miesięcy", 9, 21, "6m"),
    ("Przecięcie średnich 9 i 21 na BTC, przecięcie z 1 roku", 9, 21, "1y"),
    ("Średnie 9 i 21 na BTC, test średnich z 6 miesięcy", 9, 21, "6m"),
    # para liczb bez roli EMA przed okresem ze słowem średniej (recenzja rundy 4, B1)
    ("MA 9 i 21 na BTC, test średnich z 6 miesięcy", 9, 21, "6m"),
    ("SMA 50 i 200 na BTC, backtest średnich 2 lata", 50, 200, "2y"),
    ("Golden cross 50/200 na BTC, test EMA 2 lata", 50, 200, "2y"),
    ("Cross 9/21 na BTC, okres testu EMA 6 miesięcy", 9, 21, "6m"),
    ("Szybka 9 i wolna 21 na BTC, test średnich z 6 miesięcy", 9, 21, "6m"),
    # jeden kwartał i 3 lata to obsługiwane okresy (recenzja rundy 5, Z3)
    ("EMA 9 i 21 na BTC, test EMA 1 kwartał", 9, 21, "3m"),
    ("EMA 9 i 21 na BTC, test EMA 3 lata", 9, 21, "3y"),
    # liczba mnoga średnich, ale przed okresem jest już para (recenzja rundy 5, Z2)
    ("Średnie 9 i 21 i 24 miesiące na BTC", 9, 21, "2y"),
    ("Szybka 9 a wolna 21 na BTC, test średnich z 6 miesięcy", 9, 21, "6m"),
    # słowo testu tuż przed słowem średniej, także ze słowem średnich (recenzja rundy 7, Z1)
    ("EMA 20 i 50 na BTC, test średnich EMA 1 rok", 20, 50, "1y"),
    ("EMA 20 i 50 na BTC, test srednich EMA 1 rok", 20, 50, "1y"),
    # okres w nawiasie (recenzja rundy 7, Z3)
    ("EMA 9 i 21 na BTC (6 miesięcy)", 9, 21, "6m"),
    ("EMA 9 i 21 na BTC przez (6 miesięcy)", 9, 21, "6m"),
    # wielkie „W” ze spacją to przyimek, „dowolne” to nie „wolna” (recenzja rundy 8, Z2 i D3)
    ("EMA 9 I 21 W BTC PRZEZ 6 MIESIĘCY", 9, 21, "6m"),
    ("Przecięcie EMA 12 i 26 W BTC w ostatnim roku", 12, 26, "1y"),
    ("EMA 9 i 21\nW BTC przez 6 miesięcy", 9, 21, "6m"),
    ("EMA 9 i 21 na BTC przez dowolne 6 miesięcy", 9, 21, "6m"),
]


def _violations(d: dict[str, Any], sentence: str) -> list[str]:
    return [p for p in problems(d, sentence) if not isinstance(p, Doubt)]


def _ema(period: str | None = None, **params: int) -> dict[str, Any]:
    return draft("ema_cross", asset="BTC", asset_text="BTC", period=period, **params)


@pytest.mark.parametrize(("sentence", "fast", "slow"), LONG_AVERAGES)
def test_fast_average_in_long_unit_is_named(sentence: str, fast: int, slow: int) -> None:
    """Szybka średnia z takiego zdania ma długą jednostkę i rolę EMA: szkic z nią ma właśnie
    to naruszenie (nie inne, przypadkowe). Wyjątek: jednostka wprost za liczbą w słowie
    okresu („4 tygodnie”) daje rolę okresu i naruszenie „liczba spoza zdania”."""
    number = next(n for n in parse_numbers(sentence) if fast in n.values)
    assert number.long_unit
    want = "liczba spoza zdania" if number.role == "period" else LONG
    for period in PERIODS:
        assert any(p.startswith(want) for p in _violations(_ema(period, ema_fast=fast), sentence))


@pytest.mark.parametrize(("sentence", "fast", "slow"), LONG_AVERAGES)
def test_every_ema_draft_from_long_averages_is_a_violation(
    sentence: str, fast: int, slow: int
) -> None:
    """Każdy szkic EMA (szybka, obie, bez długości) z każdym okresem ma naruszenie."""
    shapes: list[dict[str, int]] = [{"ema_fast": fast}, {"ema_fast": fast, "ema_slow": slow}, {}]
    for period in PERIODS:
        for params in shapes:
            assert _violations(_ema(period, **params), sentence), (period, params)


@pytest.mark.parametrize(("sentence", "fast", "slow", "period"), HOUR_AVERAGES)
def test_test_period_after_averages_is_not_their_unit(
    sentence: str, fast: int, slow: int, period: str
) -> None:
    """Okres testu za średnimi w świecach 1 h (przecinek, „przez”, „okres”, liczba większa od
    obu średnich, druga liczba pary złączonej łącznikiem) nie jest ich jednostką."""
    assert problems(_ema(period, ema_fast=fast, ema_slow=slow), sentence) == []


def test_long_average_refusal_has_no_problems() -> None:
    sentence = "Średnie 4 i 12 miesięcy na Bitcoinie"
    assert problems(refusal("strategia_spoza_e11", "Bitcoinie"), sentence) == []


def test_long_average_draft_never_gives_a_preview() -> None:
    """Dokładnie odpowiedź z przebiegu 48814822908 (dwa razy): bez podglądu."""
    sentence = "Średnie 4 i 12 miesięcy na Bitcoinie"
    d = draft("ema_cross", asset="BTC", asset_text="Bitcoinie", ema_fast=4)
    result, provider = run(sentence, [d, d])
    assert result.status != "ready"
    assert len(provider.requests) == 2


def test_three_numbers_before_the_unit_are_not_decided() -> None:
    """Znane ograniczenie (ADR-0009 (44)): w „EMA 4 i 8 i 12 miesięcy” para 4/8 może być
    średnimi w świecach, a 12 miesięcy okresem; kod tego nie rozstrzyga (decyduje model),
    więc szkic 4/8 z okresem 1y przechodzi. Przy tygodniach (nigdy okres testu) 12 zostaje
    średnią i ten sam szkic ma naruszenie (recenzja rundy 4)."""
    numbers = parse_numbers("EMA 4 i 8 i 12 miesięcy na BTC")
    assert [(n.role, n.long_unit) for n in numbers] == [("ema", False)] * 2 + [("period", True)]
    assert _violations(_ema("1y", ema_fast=4, ema_slow=8), "EMA 4 i 8 i 12 miesięcy na BTC") == []
    weeks = "EMA 4 i 8 i 12 tygodni na BTC"
    assert [(n.role, n.long_unit) for n in parse_numbers(weeks)] == [("ema", False)] * 2 + [
        ("ema", True)
    ]
    for period in PERIODS:
        assert _violations(_ema(period, ema_fast=4, ema_slow=8), weeks), period


@pytest.mark.parametrize(
    "sentence",
    [
        "EMA 5 na BTC przez 12 miesięcy",  # bez łącznika
        "EMA 50, 2024 rok na BTC",  # rok jako data
        "Kup i trzymaj BTC, kapitał 3 i 6 miesięcy",  # liczba z rolą kapitału
    ],
)
def test_unit_is_not_shared_without_an_average_list(sentence: str) -> None:
    assert [n.long_unit for n in parse_numbers(sentence)] == [False, True]


def test_same_length_in_hours_elsewhere_is_not_a_violation() -> None:
    """Jak przy dniach (recenzja V9): naruszenie tylko, gdy każde trafienie liczby w zdaniu ma
    długą jednostkę; „4” jako średnia w świecach 1 h w innym miejscu zdania wystarcza."""
    d = _ema(ema_fast=4, ema_slow=9)
    for sentence in (
        "EMA 4 i 9 na BTC, porównaj ze średnimi 4 i 12 tygodni",
        "EMA 4 i 9 na BTC, porównaj z EMA 4 tygodnie",
    ):
        assert not any(p.startswith(LONG) for p in _violations(d, sentence))


def test_slow_average_in_long_unit_is_a_violation() -> None:
    """Wolna średnia z jednostką zapisaną wprost („200-tygodniowa”) też jest naruszeniem."""
    d = _ema(ema_fast=9, ema_slow=200)
    found = _violations(d, "EMA 9 na BTC i średnia 200-tygodniowa")
    assert any(p.startswith(LONG) and "200" in p for p in found)


@given(
    st.integers(min_value=1, max_value=400),
    st.integers(min_value=1, max_value=400),
    st.sampled_from(JOINS),
    st.sampled_from(
        ["tygodni", "miesięcy", "lat", "kwartałów", "tygodniowe", "miesięcznych", "weeks", "tyg."]
    ),
)
def test_shared_unit_property(a: int, b: int, join: str, unit: str) -> None:
    """Właściwość: „EMA a <łącznik> b <jednostka>” daje jednostkę liczbie a wtedy i tylko
    wtedy, gdy a < b; liczba b zawsze ma jednostkę."""
    sep = {"/": "/", "-": "-", "–": "–", ",": ", "}.get(join, f" {join} ")
    numbers = parse_numbers(f"EMA {a}{sep}{b} {unit} na BTC")
    assert len(numbers) == 2
    assert numbers[1].long_unit
    assert numbers[0].long_unit == (a < b)


@pytest.mark.parametrize(
    ("sentence", "length"),
    [
        ("EMA 50 tygodni na BTC", 50),
        ("Średnia 4 miesiące na BTC", 4),
        ("EMA 200W na BTC", 200),
        ("EMA 20 weeks on BTC", 20),
        # świadomy kompromis (ADR-0009 (44)): samotne „EMA 6 miesięcy” to długość średniej
        ("EMA 6 miesięcy na BTC", 6),
    ],
)
def test_single_average_in_long_unit_is_a_violation(sentence: str, length: int) -> None:
    """Jedna średnia w długiej jednostce zostaje EMA: szkic z nią i szkic z domyślnymi
    średnimi (bez niej) mają naruszenie."""
    for period in PERIODS:
        found = _violations(_ema(period, ema_fast=length), sentence)
        assert any(p.startswith(LONG) for p in found)
        assert not any(p.startswith(DAYS) for p in found)  # bez komunikatu o dniach
        assert f"liczba ze zdania bez parametru w szkicu: {length}" in _violations(
            _ema(period), sentence
        )


@pytest.mark.parametrize(
    ("sentence", "params", "period"),
    [
        ("EMA 50 na BTC ostatnie 6 miesięcy", {"ema_fast": 50}, "6m"),
        ("EMA 20 na BTC na 3 miesiące", {"ema_fast": 20}, "3m"),
        ("EMA 50 na BTC przez 6 miesięcy", {"ema_fast": 50}, "6m"),
        ("EMA 50 na BTC w ciągu 6 miesięcy", {"ema_fast": 50}, "6m"),
        ("EMA 50 na BTC przez ostatnie 6 miesięcy", {"ema_fast": 50}, "6m"),
        # bez przecinka: przecinek zamyka człon, więc liczba za nim i tak nie ma roli EMA
        ("EMA 50 na BTC okres 6 miesięcy", {"ema_fast": 50}, "6m"),
        ("EMA 50 na BTC od 2 lat", {"ema_fast": 50}, "2y"),
        ("EMA 50 na BTC za 6 miesięcy", {"ema_fast": 50}, "6m"),
        ("EMA 50 na BTC test 1 rok", {"ema_fast": 50}, "1y"),
        ("EMA 50 na BTC, test 1 rok", {"ema_fast": 50}, "1y"),
        # przecinek, a za nim słowa: to nie łącznik wyliczenia (cały odstęp, nie jego początek)
        ("EMA 5, okres testu 12 miesięcy na BTC", {"ema_fast": 5}, "1y"),
        ("EMA 12/26 w ciągu 3 miesięcy na BTC", {"ema_fast": 12, "ema_slow": 26}, "3m"),
        ("EMA 12/26 przez 3 miesiące na BTC", {"ema_fast": 12, "ema_slow": 26}, "3m"),
        # zdania angielskie z dniami (#291): okres testu jak „przez 30 dni” (#284)
        ("EMA 12/26 over 30 days on BTC", {"ema_fast": 12, "ema_slow": 26}, "1m"),
        ("EMA 12/26 on BTC for the last 30 days", {"ema_fast": 12, "ema_slow": 26}, "1m"),
        ("EMA 12/26 on BTC over the past 90 days", {"ema_fast": 12, "ema_slow": 26}, "3m"),
        # jedna średnia, a za nią obsługiwany okres bez słowa okresu (recenzja rundy 4, Z1)
        ("EMA 50 na BTC z 6 miesięcy", {"ema_fast": 50}, "6m"),
        ("EMA 50 na BTC 6 miesięcy", {"ema_fast": 50}, "6m"),
        ("EMA 50 BTC 1 rok", {"ema_fast": 50}, "1y"),
        ("EMA 200 na BTC po 6 miesiącach", {"ema_fast": 200}, "6m"),
        ("EMA 50 na BTC, test EMA z 6 miesięcy", {"ema_fast": 50}, "6m"),
        # jedna średnia w liczbie pojedynczej i okres złączony łącznikiem (jak `main`)
        ("EMA 50 i 6 miesięcy na BTC", {"ema_fast": 50}, "6m"),
        # stop loss między parą a okresem nie zrywa pary (recenzja rundy 4, Z2, mutacja M7)
        (
            "EMA 9 i 21 na BTC, stop loss 5%, okres testu EMA 6 miesięcy",
            {"ema_fast": 9, "ema_slow": 21, "stop_loss_pct": 5},
            "6m",
        ),
    ],
)
def test_period_word_keeps_test_period(sentence: str, params: dict[str, int], period: str) -> None:
    """Słowo okresu przed liczbą z długą jednostką albo obsługiwany okres za średnią: okres
    testu, nie długość średniej, więc poprawny szkic nie ma żadnej uwagi."""
    assert problems(_ema(period, **params), sentence) == []


def test_range_of_averages_keeps_both_as_averages() -> None:
    """„od 4 do 12 tygodni” to wyliczenie średnich, nie okres testu: „do” nie jest słowem
    okresu, więc obie liczby mają rolę EMA i długą jednostkę (ADR-0009 (44))."""
    numbers = parse_numbers("EMA od 4 do 12 tygodni na BTC")
    assert [(n.role, n.long_unit) for n in numbers] == [("ema", True), ("ema", True)]


@pytest.mark.parametrize(
    "sentence",
    [
        "EMA 50 na BTC w 2024 roku",
        "EMA 50 na BTC 2024 rok",
        "Przecięcie EMA w 2024 roku na BTC, 9 i 21",
        "EMA w 2023 roku: 9 i 21 na BTC",
    ],
)
def test_year_is_a_period_even_next_to_ema(sentence: str) -> None:
    """Rok jest okresem także w członie ze słowem EMA (recenzja rundy 2, Z1)."""
    years = [n for n in parse_numbers(sentence) if min(n.values) >= 2000]
    assert years
    assert all(n.role == "period" for n in years)


@pytest.mark.parametrize(
    "sentence",
    [
        "Trzymaj BTC od 1 do 2 lat",
        "Kup i trzymaj BTC przez 1 albo 2 lata",
        # „ma” małą literą to czasownik, nie skrót średniej
        "Kup BTC, który ma 1 albo 2 lata",
    ],
)
def test_unit_is_not_shared_without_average_words(sentence: str) -> None:
    """Bez słowa średniej liczba bez roli nie przejmuje jednostki ani roli EMA, więc szkic
    „kup i trzymaj” nie ma uwag (recenzja rundy 2, D1)."""
    hold = draft("buy_and_hold", asset="BTC", asset_text="BTC", period="2y")
    assert problems(hold, sentence) == []


def test_numeral_before_the_averages_is_not_decided() -> None:
    """Znane ograniczenie (ADR-0009 (44), recenzja rundy 3, Z1): liczebnik z rolą EMA przed
    wyliczeniem („Przecięcie 2 EMA: 4 i 12 tygodni”) tworzy parę z 4, więc 4 nie przejmuje
    jednostki; szkice 4/12, 4 i pusty mają naruszenie, a szkice z liczebnikiem 2 jako szybką
    średnią (2 albo 2/4) przechodzą bez naruszenia (recenzja rundy 4, D1)."""
    sentence = "Przecięcie 2 EMA: 4 i 12 tygodni na BTC"
    assert [n.long_unit for n in parse_numbers(sentence)] == [False, False, True]
    for params in ({"ema_fast": 4, "ema_slow": 12}, {"ema_fast": 4}, {}):
        assert _violations(_ema("1y", **params), sentence), params
    for params in ({"ema_fast": 2}, {"ema_fast": 2, "ema_slow": 4}):
        assert _violations(_ema(None, **params), sentence) == [], params


def test_long_averages_do_not_form_a_pair() -> None:
    """Średnie w długiej jednostce nie tworzą pary, która zrobiłaby z następnej średniej okres
    testu: w „EMA 4 tygodnie, EMA 8 tygodni i EMA 12 tygodni” wszystkie trzy to EMA."""
    numbers = parse_numbers("EMA 4 tygodnie, EMA 8 tygodni i EMA 12 tygodni na BTC")
    assert [(n.role, n.long_unit) for n in numbers] == [("ema", True)] * 3


@pytest.mark.parametrize(
    "sentence",
    [
        # filtr trendu w długiej jednostce za parą (recenzja rundy 4, B2)
        "EMA 9 i 21 na BTC, filtr trendu EMA 50 tygodni",
        "EMA 9 i 21 na BTC, tylko gdy cena nad EMA 200 tygodni",
        "EMA 9 i 21 na BTC oraz średnia 4 miesiące",
        "EMA 9 i 21 na BTC, EMA 50 tygodni jako filtr",
        "EMA 9 i 21 na BTC przez 1 rok, filtr trendu EMA 50 tygodni",
        "EMA 9 i 21 na BTC, porównaj z EMA 50 tygodni",
        # liczba z jednostką, która nie daje obsługiwanego okresu, zostaje średnią;
        # świadomy kompromis przy „test EMA 12 tygodni” (ADR-0009 (44))
        "EMA 9 i 21 na BTC, test EMA 12 tygodni",
        "EMA 9 i 21 na BTC, test EMA 2 kwartały",
        "EMA 9 i 21 na BTC, test EMA 4 miesiące",
        "EMA 9 i 21 na BTC, test EMA 5 lat",
        "EMA 9 i 21 na BTC, test EMA 2 tygodnie",
        "EMA 9 i 21 na BTC, test EMA 3 kwartały",
        "EMA 9 i 21 na BTC, test EMA 5 miesięcy",
        # średnia nazwana wprost tuż przed liczbą, bez słowa testu: świadomy kompromis przy
        # dwuznacznym filtrze (ADR-0009 (44), recenzja rundy 5, B1)
        "EMA 9 i 21 na BTC, filtr EMA 6 miesięcy",
        "EMA 9 i 21 na BTC, EMA 1 rok",
        "EMA 9 i 21 na BTC oraz średnia 6 miesięcy",
        "EMA 9 i 21 na BTC, wolniejsza średnia SMA 6 miesięcy",
        # słowo testu albo okresu gdzieś dalej w zdaniu nie robi z filtra okresu; liczy się
        # tylko słowo tuż przed słowem średniej (recenzja rundy 7, Z1)
        "EMA 9 i 21 na BTC (backtest), filtr EMA 12 miesięcy",
        "EMA 9 i 21 na BTC, przetestuj z filtrem EMA 12 miesięcy",
        "EMA 9 i 21 na BTC, a w okresach spadków filtr EMA 12 miesięcy",
        "EMA 9 i 21 na BTC, testowo dodaj filtr EMA 6 miesięcy",
        "EMA 9 i 21 na BTC, okresowo sprawdzaj filtr EMA 1 rok",
        # średnia krocząca i zapis z łącznikiem (recenzja rundy 7, B2 i B3)
        "EMA 9 i 21 na BTC z filtrem średniej kroczącej 12 miesięcy",
        "EMA 9 i 21 na BTC z filtrem EMA-6 miesięcy",
    ],
)
def test_long_average_after_a_pair_is_not_a_period(sentence: str) -> None:
    """Średnia w długiej jednostce za parą w świecach nie staje się okresem testu: szkic 9/21
    z każdym okresem ma naruszenie, więc nie ma podglądu bez filtra (recenzja rundy 4, B2)."""
    assert parse_numbers(sentence)[-1].role == "ema"
    for period in PERIODS:
        assert _violations(_ema(period, ema_fast=9, ema_slow=21), sentence), period


@pytest.mark.parametrize(
    "sentence",
    [
        # bez słowa średniej tuż przed liczbą („EMA na BTC z 6 miesięcy”), więc decyduje to,
        # czy wcześniej jest średnia w świecach: jedna liczba bez roli (ilość) to nie średnia
        "Kup 2 BTC, EMA na BTC z 6 miesięcy",
        # średnia w dniach albo w długiej jednostce to nie średnia w świecach
        "EMA 30 dni na BTC, EMA na BTC z 6 miesięcy",
        "EMA 4 tygodnie i EMA na BTC z 6 miesięcy",
        # procenty bez roli to nie para średnich
        "Kup BTC 10% i 20%, EMA na BTC z 6 miesięcy",
        "Kup BTC, gdy EMA rośnie o 5%, EMA na BTC z 6 miesięcy",
        # para wymaga dwóch liczb bez roli (1000 to kapitał)
        "Kapitał 1000, 7 transakcji, EMA na BTC z 6 miesięcy",
        # liczby bez roli niezłączone w parę, lata, kapitał i okres to nie średnie w świecach
        # (recenzja rundy 5, Z1 i Z3)
        "Top 10 i top 20, EMA na BTC z 12 miesięcy",
        "Na świecach 1 h i 4 h, EMA na BTC z 6 miesięcy",
        "W latach 2020 i 2024, EMA na BTC z 6 miesięcy",
        "Od 2020 do 2024 roku, EMA na BTC z 6 miesięcy",
        "Kapitał 1000 USD i 2000 USD, EMA na BTC z 6 miesięcy",
    ],
)
def test_supported_period_needs_an_hour_average_before(sentence: str) -> None:
    """Obsługiwany okres bez słowa okresu jest okresem testu tylko za średnią w świecach 1 h
    (liczba z rolą EMA albo para liczb bez roli, bez dni, procentów i długiej jednostki);
    inaczej „EMA 6 miesięcy” zostaje długością średniej (ADR-0009 (44))."""
    assert (parse_numbers(sentence)[-1].role, parse_numbers(sentence)[-1].long_unit) == (
        "ema",
        True,
    )


@pytest.mark.parametrize(
    "sentence",
    [
        # druga średnia nazwana wprost słowem średniej (recenzja rundy 5, B1): ta sama treść
        # co „Średnie 4 i 12 miesięcy” z przebiegu 48814822908
        "EMA 4 i EMA 12 miesięcy na BTC",
        "Test EMA 4 i EMA 12 miesięcy na BTC",
        "Średnia 4 i średnia 12 miesięcy na BTC",
        "Szybka EMA 3, wolna EMA 12 miesięcy na BTC",
        "EMA 3 i EMA 6 miesięcy na Bitcoinie",
        "Średnia 1 i średnia 3 miesiące na BTC",
        "EMA 50 na BTC z filtrem EMA 12 miesięcy",
        "EMA 3 na BTC i EMA 12 miesięcy jako filtr",
        "EMA 4 a wolna 12 miesięcy na BTC",
        # słowa krótkiej i długiej średniej (recenzja rundy 6, Z2)
        "Krótka średnia 4 i długa 12 miesięcy na BTC",
        "EMA 4 i dłuższa 12 miesięcy na BTC",
        "Pierwsza średnia 4 i druga 12 miesięcy na BTC",
        "Szybka średnia 4 i powolna 12 miesięcy na BTC",
        # średnie w liczbie mnogiej od największej (recenzja rundy 5, Z2)
        "Średnie 12 i 6 miesięcy na Bitcoinie",
        "Średnie kroczące 12 i 6 miesięcy na Bitcoinie",
        "Średnie 2 i 1 rok na BTC",
        "Średnie 3 i 1 kwartał na BTC",
        "Przecięcie średnich 12 i 6 miesięcy na BTC",
        "Długa EMA 12 i krótka 3 miesiące na BTC",
        # bez polskich znaków, „krótsza” i słowa angielskie (recenzja rundy 7, D1)
        "Krotka srednia 4 i dluga 12 miesiecy na BTC",
        "Dluga EMA 12 i krotka 3 miesiace na BTC",
        "EMA 4 i dluzsza 12 miesiecy na BTC",
        "Dłuższa EMA 12 i krótsza 3 miesiące na BTC",
        "Dluzsza EMA 12 i krotsza 3 miesiace na BTC",
        "EMA short 4 i long 12 miesięcy na BTC",
        "EMA long 12 i short 3 miesiące na BTC",
        # słowo średniej z łącznikiem albo „=” przed liczbą (recenzja rundy 7, B2)
        "EMA 4 i EMA-12 miesięcy na BTC",
        "EMA-4 i EMA-12 miesięcy na BTC",
        "EMA 4 i EMA=12 miesięcy na BTC",
        "EMA 4 i EMA - 12 miesięcy na BTC",
        "Szybka EMA-3, wolna EMA-12 miesięcy na BTC",
        "Średnia-1 i średnia-3 miesiące na BTC",
        # półpauza i pauza po słowie średniej (recenzja rundy 8, Z1)
        "EMA 4 i EMA – 12 miesięcy na BTC",
        "EMA 4 i EMA—12 miesięcy na BTC",
        "EMA 4 i EMA–12 miesięcy na BTC",
        "EMA 50 na BTC z filtrem EMA-12 miesięcy",
        # średnia krocząca i ruchoma (recenzja rundy 7, B3)
        "Średnia krocząca 4 i średnia krocząca 12 miesięcy na Bitcoinie",
        "Srednia kroczaca 4 i srednia kroczaca 12 miesiecy na Bitcoinie",
        "EMA 4 i średnia krocząca 12 miesięcy na BTC",
        "Przecięcie średniej kroczącej 4 i średniej kroczącej 12 miesięcy na BTC",
        "Kup BTC, gdy średnia krocząca 4 przetnie średnią kroczącą 12 miesięcy",
        "Średnia ruchoma 4 i średnia ruchoma 12 miesięcy na BTC",
        # dwie liczby bez roli to nie para średnich, gdy średnia stoi tuż przed okresem
        "Top 10 i top 20: EMA 12 miesięcy na BTC",
        "Na świecach 1 h i 4 h średnia 6 miesięcy na BTC",
        "Za 1000 na świecach 1 h kupuj BTC nad średnią 12 miesięcy",
        "Strategia 1/2: EMA 6 miesięcy na BTC",
    ],
)
def test_named_long_average_is_not_a_period(sentence: str) -> None:
    """Liczba z długą jednostką, którą zdanie nazywa średnią, zostaje średnią: każdy szkic EMA
    z liczb zdania (szybka, wolna, obie, żadna) z każdym okresem ma naruszenie."""
    _assert_every_ema_draft_is_a_violation(sentence)


def _assert_every_ema_draft_is_a_violation(sentence: str) -> None:
    numbers = sorted({int(v) for n in parse_numbers(sentence) for v in n.values if v < 1000})
    shapes: list[dict[str, int]] = [{}]
    shapes += [{"ema_fast": a} for a in numbers] + [{"ema_slow": a} for a in numbers]
    shapes += [{"ema_fast": a, "ema_slow": b} for a in numbers for b in numbers if a < b]
    for period in PERIODS:
        for params in shapes:
            assert _violations(_ema(period, **params), sentence), (period, params)


@pytest.mark.parametrize(
    "sentence",
    [
        "Na BTC EMA 20 i EMA 50 tygodni przez ostatnie 90 dni, maksymalnie 50 transakcji",
        "Maks 6 transakcji; EMA 9 i EMA 6 miesięcy przez 30 dni na BTC",
        "Kup 2 BTC; EMA 9 i EMA 2 lata przez 30 dni",
        "Kup 1 BTC; EMA 9 i średnia 1 rok przez 30 dni",
    ],
)
def test_days_after_a_long_average_are_not_a_period(sentence: str) -> None:
    """Średnia w długiej jednostce nie tworzy z drugą liczbą EMA pary, po której „przez N dni”
    jest okresem testu: dni zostają długością średniej (jak na `main`), więc każdy szkic EMA
    ma naruszenie, także gdy ta sama liczba bez roli stoi gdzie indziej w zdaniu (recenzja
    rundy 7, B1)."""
    _assert_every_ema_draft_is_a_violation(sentence)


@pytest.mark.parametrize(
    ("sentence", "params"),
    [
        ("Kupuj BTC, gdy cena jest nad średnią 200 dni i średnią 200 tygodni", {"ema_fast": 200}),
        ("Średnie 200 dni i 200 tygodni na BTC", {"ema_fast": 200}),
        ("EMA 50 dni na BTC z filtrem EMA 50 tygodni", {"ema_fast": 50}),
        ("Średnia 12 dni i średnia 12 miesięcy na BTC", {"ema_fast": 12}),
        ("EMA 50 i 200 dni na BTC oraz EMA 200 tygodni", {"ema_fast": 50, "ema_slow": 200}),
        ("EMA 200D i EMA 200W na BTC", {"ema_fast": 200}),
        ("Kupuj BTC nad średnią 200 D i 200-W", {"ema_fast": 200}),
    ],
)
def test_same_length_in_days_and_long_unit_is_a_violation(
    sentence: str, params: dict[str, int]
) -> None:
    """Ta sama liczba w dniach i w długiej jednostce nie wyłącza obu kontroli: żadne trafienie
    nie jest w świecach 1 h, więc to naruszenie (recenzja rundy 6, B1)."""
    for period in PERIODS:
        assert any(p.startswith(LONG) for p in _violations(_ema(period, **params), sentence))


@pytest.mark.parametrize(
    ("sentence", "fast", "slow"),
    [
        ("EMA 21 i 9 na BTC, filtr trendu EMA 21 tygodni", 9, 21),
        ("EMA 26 i 12 na BTC, filtr EMA 26 dni", 12, 26),
        ("Średnie 26 i 12 na BTC oraz średnia 26 tygodni", 12, 26),
        # filtr przed parą (recenzja rundy 7, D1)
        ("Filtr EMA 9 tygodni; EMA 21 i 9 na BTC", 9, 21),
        # bez trafień w świecach 1 h kolejność porównuje wszystkie trafienia
        ("EMA 26 i 12 dni na BTC", 12, 26),
    ],
)
def test_order_is_checked_on_hour_averages(sentence: str, fast: int, slow: int) -> None:
    """Kolejność EMA liczy się wśród trafień w świecach 1 h: filtr w dniach albo w długiej
    jednostce z tą samą liczbą nie maskuje odwrotnej kolejności (recenzja rundy 6, Z1)."""
    found = _violations(_ema(None, ema_fast=fast, ema_slow=slow), sentence)
    assert "okresy EMA w odwrotnej kolejności niż w zdaniu (szybka jest pierwsza)" in found


def test_same_length_in_days_and_long_unit_has_both_messages() -> None:
    """„200 dni i 200 tygodni”: szkic z 200 dostaje oba komunikaty, o dniach i o długiej
    jednostce (recenzja rundy 7, D1)."""
    found = _violations(_ema(None, ema_fast=200), "EMA 200 dni i EMA 200 tygodni na BTC")
    assert any(p.startswith(DAYS) for p in found)
    assert any(p.startswith(LONG) for p in found)


def test_days_alone_have_no_long_unit_message() -> None:
    """Średnie w samych dniach dają tylko komunikat o dniach, nie o długiej jednostce."""
    found = _violations(_ema(None, ema_fast=50, ema_slow=200), "EMA 50 i 200 dni na BTC")
    assert any(p.startswith(DAYS) for p in found)
    assert not any(p.startswith(LONG) for p in found)


@pytest.mark.parametrize(
    ("sentence", "params", "period"),
    [
        (
            "Cross 9/30 na BTC przez 30 dni, filtr EMA 30 tygodni",
            {"ema_fast": 9, "ema_slow": 30},
            "1m",
        ),
        (
            "Szybka 30 i wolna 90 na BTC przez 90 dni, filtr EMA 90 tygodni",
            {"ema_fast": 30, "ema_slow": 90},
            "3m",
        ),
        ("MA 30 na BTC przez 30 dni i filtr EMA 30 tygodni", {"ema_slow": 30}, "1m"),
        ("Golden cross 30/90 BTC, ostatnie 90 dni, nad EMA 90 tygodni", {"ema_fast": 30}, "3m"),
        ("MA 30 na BTC przez 30 dni, filtr EMA 30 mies.", {"ema_slow": 30}, "1m"),
        ("MA 30 na BTC przez 30 dni, filtr EMA 30 kwartałów", {"ema_slow": 30}, "1m"),
    ],
)
def test_long_average_does_not_hide_the_days_period(
    sentence: str, params: dict[str, int], period: str
) -> None:
    """Średnia w długiej jednostce o tej samej wartości co „N dni” nie zabiera zdaniu okresu
    testu: szkic bez okresu ma uwagę „zdanie podaje okres”, a z tym okresem nie ma uwagi
    o okresie (jak na `main`; recenzja rundy 8, B1)."""
    assert f"zdanie podaje okres: {period}" in _violations(_ema(None, **params), sentence)
    assert not any("okres" in p for p in _violations(_ema(period, **params), sentence))


@pytest.mark.parametrize(
    ("sentence", "periods"),
    [
        # średnia w tygodniach zapisanych „W”, „tyg.” albo „weeks” miała rolę EMA także przed
        # zmianą, więc „30 dni” o tej samej wartości dalej nie jest okresem testu
        ("MA 30 na BTC przez 30 dni, filtr EMA 30W", set[str]()),
        ("MA 30 na BTC przez 30 dni, filtr EMA 30 tyg.", set[str]()),
        ("MA 30 na BTC przez 30 dni, filtr EMA 30 weeks", set[str]()),
        # para z taką średnią robi z dni okres testu jak przed zmianą
        ("EMA 20 i EMA 50W przez 90 dni na BTC", {"3m"}),
        ("EMA 20 i EMA 50 weeks przez 90 dni na BTC", {"3m"}),
        # średnie w dniach nie tworzą pary, więc „przez 30 dni” to długość średniej
        ("EMA 50 dni i EMA 200 dni na BTC przez 30 dni", set[str]()),
        # rok bez słowa „roku” nie wchodzi do pary „jak przed zmianą” (recenzja rundy 9, B1)
        ("EMA 9 na BTC w 2024 przez 30 dni", set[str]()),
        ("EMA 9 na BTC od 2024 przez 30 dni, MA 30", set[str]()),
        # para „jak przed zmianą” nie liczy średniej w tygodniach (recenzja rundy 9, Z1)
        ("EMA 20 i EMA 50 tygodni na BTC przez 30 dni", set[str]()),
        ("EMA 20 i EMA 30 tygodni przez 30 dni, MA 30, BTC", set[str]()),
        # liczba, która przejęła jednostkę listy, nie zabiera okresu (recenzja rundy 9, Z1)
        ("MA 30 i 90 tygodni na BTC, Cross 30/50, przez 30 dni", {"1m"}),
        ("Cross 30/90 tygodni na BTC przez 30 dni", {"1m"}),
        # bez słowa okresu dni po parze zostają długością średniej (recenzja rundy 9, Z1)
        ("EMA 12/26 BTC ostatnie 180 dni filtr średnia 180 tygodni", set[str]()),
    ],
)
def test_days_period_is_read_as_before_long_units(sentence: str, periods: set[str]) -> None:
    """Okres „N dni” `parse_period` czyta tak jak przed regułami długiej jednostki: ani
    więcej okresów (szkic z okresem przeszedłby bez uwagi), ani mniej (szkic bez okresu
    przeszedłby bez uwagi „zdanie podaje okres”; recenzja rundy 8, B1)."""
    assert parse_period(sentence, parse_numbers(sentence)).periods == periods


@pytest.mark.parametrize(
    "sentence",
    ["EMA 20 i EMA 50W przez 90 dni na BTC", "EMA 20 i EMA 50 weeks przez 90 dni na BTC"],
)
def test_days_after_a_pair_with_a_long_unit_stay_an_average(sentence: str) -> None:
    """Po parze z długą jednostką „90 dni” zostaje średnią (rola EMA), choć `parse_period`
    czyta je jako okres jak na `main` (recenzja rundy 9, Z1)."""
    assert parse_numbers(sentence)[2].role == "ema"


def test_glued_w_needs_a_word_boundary() -> None:
    """„W” jako tygodnie tylko jako osobny znak („200W”), nie początek słowa (recenzja
    rundy 8, D1)."""
    assert not parse_numbers("EMA 9 i 21Wtedy kup BTC")[1].long_unit


# Interwał świec inny niż 1 h (audyt końcowy 12.12.2026, ADR-0009 (46)): klasa przepuszczeń
# z sondy audytu (szkic EMA w świecach 1 h dla zdania z innym interwałem), też na `main`;
# przykłady z niezależnej recenzji (46) (`docs/recenzje/generator-interwal-swiec.md`), co
# najmniej jeden na każdą część reguły (mutacje).
INTERVALS = [
    ("EMA 4M i 12M na BTC", "4M"),
    ("EMA 4/12M na BTC", "12M"),
    ("EMA 4 i 12 na świecach tygodniowych na BTC", "tygodniowych"),
    ("EMA 20 i 50 na świecach dziennych na BTC", "dziennych"),
    ("EMA 4 i 12 na wykresie dziennym BTC", "dziennym"),
    ("EMA 50 i 200 sesji na BTC", "200 sesji"),
    ("EMA 4 i 12 minut na BTC", "12 minut"),
    ("Średnie miesięczne 4 i 12 na BTC", "miesięczne"),
    ("EMA 9 i 21 na BTC na interwale miesięcznym", "miesięcznym"),
    ("Tygodniowe EMA 20 i 50 na BTC", "Tygodniowe"),
    ("EMA 9 i 21 na BTC na świecach 4h", "4h"),
    ("EMA 9 i 21 w 15-minutowych świecach na BTC", "15-minutowych"),
    ("EMA 9/21 H4 BTC", "H4"),
    ("EMA 9 i 21 na BTC, timeframe 1D", "1D"),
    ("50/200 weekly EMA cross on BTC", "weekly"),
    ("EMA 4 i 12 na BTC, interwał kwartalny", "kwartalny"),
    ("EMA 12 i 26 na BTC, świece roczne", "roczne"),
    ("EMA 9 i 21 na BTC, wykres dzienny, okres 1 rok", "dzienny"),
    ("EMA 9 i 21 na BTC, świece tygodniowe; test 2 lata", "tygodniowe"),
    ("EMA 9 i 21 na świecach BTC dziennych", "dziennych"),
    ("EMA 9 i 21 na BTC, timeframe dzienny", "dzienny"),
    ("EMA 4 i 12 w tygodniach na BTC", "tygodniach"),
    ("EMA 4 and 12 in weeks on BTC", "weeks"),
    ("EMA 9/21 dzienne BTC", "dzienne"),
    ("EMA 50/200 daily BTC", "daily"),
    ("EMA 50 and 200 daily on BTC", "daily"),
    ("EMA 50/200 weekly na BTC", "weekly"),
    ("Daily 9/21 EMA crossover on BTC", "Daily"),
    ("EMA 9 i 21 na BTC, wykres dzienny test 1 rok", "dzienny"),
    ("EMA 9 i 21 na BTC świece dzienne test", "dzienne"),
    ("EMA 9 i 21 na BTC, dzienny test na świecach", "dzienny"),
    ("EMA 9 i 21 na BTC na dziennym", "dziennym"),
    ("EMA 9 i 21 na BTC on the daily", "daily"),
    ("EMA 9 and 21 cross on BTC daily", "daily"),
    ("EMA 9 i 21 na BTC na D", "D"),
    ("EMA 9 i 21 na BTC, wykres W", "W"),
    ("EMA 9 i 21 na BTC (W)", "W"),
    ("EMA 50 i 200 W na BTC", "200 W"),
    ("EMA 20 i 50w na BTC", "50w"),
    ("EMA 4 i 12mo na BTC", "12mo"),
    ("EMA 1y i 2y na BTC", "1y"),
    ("EMA 9 i 21 na BTC na świecach dobowych", "dobowych"),
    ("EMA 9 i 21 na BTC, świece jednodniowe", "jednodniowe"),
    ("EMA 9 i 21 na BTC, świece 1-dniowe", "dniowe"),
    ("EMA 9 i 21 na BTC, świece dwutygodniowe", "dwutygodniowe"),
    ("EMA 9 i 21 na BTC na świecach czterogodzinnych", "czterogodzinnych"),
    ("EMA 9 i 21 na BTC na świecach piętnastominutowych", "piętnastominutowych"),
    ("EMA 9 i 21 na BTC na świecach półgodzinnych", "półgodzinnych"),
    ("EMA 9 i 21 na BTC, na tygodniówce", "tygodniówce"),
    ("EMA 9 i 21 na BTC na dniówkach", "dniówkach"),
    ("EMA 9 i 21 na BTC na minutówkach", "minutówkach"),
    ("EMA 9 i 21 na BTC na dniach", "dniach"),
    ("EMA 9 i 21 na BTC, interwał: dzień", "dzień"),
    ("EMA 9 i 21 na BTC, świece 1 dzień", "dzień"),
    ("EMA 9 i 21 na BTC, każda świeca to dzień", "dzień"),
    ("EMA 9 i 21 na BTC na interwale jednego dnia", "dnia"),
    ("EMA 9 and 21 on BTC, candles of one day", "day"),
    ("EMA 9 and 21 on BTC, day candles", "day"),
    ("Day EMA 9/21 crossover BTC", "Day"),
    ("EMA 9 i 21 na BTC, interwał 240", "240"),
    ("EMA 9 i 21 na BTC, interwał 1 wk", "wk"),
    ("EMA 9 i 21 na BTC, interval daily", "daily"),
    ("EMA 9 and 21 on BTC, 4-hour candles", "4-hour"),
    ("EMA 9 and 21 on BTC, four-hour candles", "four-hour"),
    ("EMA 9 and 21 on BTC, 15 minute bars", "15 minute"),
    ("EMA 9 and 21 on BTC, 2 hourly", "2 hourly"),
    ("EMA 9 i 21 na BTC, 4\u2011h", "4-h"),
    ("EMA 9 i 21 na BTC na świecach 4 – godzinnych", "4-godzinnych"),
    ("EMA 9 i 21 na BTC na 4 h", "4 h"),
    ("Przecięcie EMA 9 i 21 BTC co 4 godziny", "4 godziny"),
    ("Przecięcie EMA 9 i 21 BTC co dzień", "dzień"),
    ("EMA 9 i 21 na BTC, świece \uff14h", "4h"),
    ("EMA 9 i 21 na BTC, świece \uff24\uff3a\uff29\uff25\uff2e\uff2e\uff25", "DZIENNE"),
    ("EMA 9 i 21 na BTC na \uff28\uff14", "H4"),
    ("EMA 9 i 21 na BTC d1", "d1"),
    ("EMA 9 i 21 na BTC MN", "MN"),
    ("EMA 9 i 21 na BTC na M15", "M15"),
    ("EMA 9 i 21 na BTC 4hr", "4hr"),
    ("EMA 9 i 21 na BTC tf=1d", "1d"),
    ("EMA 9 i 21 na BTC 15min", "15min"),
    ("EMA 9 i 21 na BTC, 15m", "15m"),
    ("EMA 9 i 21 na BTC na świecach 1m", "1m"),
    ("EMA 4m i 12m na BTC", "4m"),
    ("EMA 9 i 21 na BTC w ujęciu dziennym", "dziennym"),
    ("EMA 9 i 21 na BTC w skali dziennej", "dziennej"),
    ("EMA 9 i 21 na BTC na barach dziennych", "dziennych"),
    ("EMA 9 i 21 na BTC na słupkach dziennych", "dziennych"),
    ("EMA 9 i 21 na BTC na kreskach dziennych", "dziennych"),
    ("EMA 9 i 21 na BTC, rama czasowa dzienna", "dzienna"),
    ("EMA 9 i 21 na BTC w ramach dziennych", "dziennych"),
    ("EMA 9 i 21 na BTC na zamknięciach dziennych", "dziennych"),
    ("EMA 9 i 21 na BTC liczone z dziennych cen", "dziennych"),
    ("EMA 9 and 21 on BTC using daily closes", "daily"),
    ("EMA 9 i 21 na BTC — sesje dzienne", "dzienne"),
    ("EMA 9 i 21 na BTC, świece z sesji", "sesji"),
    ("Golden cross 50/200 dzienny na BTC", "dzienny"),
    ("Death cross tygodniowy na BTC", "tygodniowy"),
    ("Średnie kroczące 9 i 21 na BTC, dzienne", "dzienne"),
    ("EMA 9 i 21 na BTC, użyj świec, ale dziennych", "dziennych"),
    ("Codzienne EMA 9 i 21 na BTC", "Codzienne"),
    ("Dziennie EMA 9 i 21 na BTC", "Dziennie"),
    ("EMA 9 i 21 na BTC, liczone tygodniowo", "tygodniowo"),
    ("EMA 9 i 21 na BTC monthly", "monthly"),
    ("EMA 9 i 21 na BTC, świece miesieczne", "miesieczne"),
    ("EMA 9 i 21 na BTC na swiecach dziennych", "dziennych"),
    ("EMA 9 i 21 na BTC, interwał 2D", "2D"),
    ("EMA 9 i 21 na BTC, wykres H12", "H12"),
    ("EMA 9 i 21 na BTC (świece: dzień)", "dzień"),
    ("EMA 9 i 21 na BTC, świeca = tydzień", "tydzień"),
    ("EMA 9 i 21 na BTC w timeframe'ie dziennym", "dziennym"),
    ("EMA 9 i 21 na BTC na świecach 1M", "1M"),
    ("EMA 9 i 21 na BTC, świece dzienne", "dzienne"),
    # mutacje reguły (audyt 12.12.2026): godziny w wyliczeniu przy świecach, „1D” bez sąsiedztwa
    ("EMA 9 i 21 na BTC na świecach 4 lub 12 h", "12 h"),
    ("EMA 9 i 21 na BTC, 1D", "1D"),
    # druga runda recenzji (12.12.2026): synonimy świec, kod po tickerze, minuty, „the 4-hour”
    ("Day EMA 9/21 crossover BTC", "Day"),
    ("EMA 9 i 21 na BTC w ramach dziennych świec", "dziennych"),
    ("EMA 9/21 na BTC D", "D"),
    ("EMA 9/21 na BTC D", "D"),
    ("EMA 9 and 21 crossover on BTC, time frame: daily", "daily"),
    ("EMA 9 and 21 on BTC, time frame daily", "daily"),
    ("EMA 9 and 21 on BTC on the 4-hour", "4-hour"),
    ("EMA 9 and 21 on BTC on the four-hour", "four-hour"),
    ("EMA 9/21 4-hour BTC", "4-hour"),
    ("EMA 9 and 21 on BTC 4 hour", "4 hour"),
    ("EMA 9 i 21 BTC 4 h", "4 h"),
    ("EMA 9/21 BTC 4 godziny", "4 godziny"),
    ("EMA 9 i 21 na BTC, świece 2 dni", "2 dni"),
    ("EMA 9 i 21 na BTC, świece 2 tygodnie", "2 tygodnie"),
    ("EMA 9 i 21 na BTC, świece 3 dni", "3 dni"),
    ("EMA 9 i 21 na BTC/D", "D"),
    ("EMA 9 i 21 na BTC @ D", "D"),
    ("EMA 9 and 21 on BTC, D timeframe", "D"),
    ("EMA 9 and 21 on BTC, W timeframe", "W"),
    ("EMA 9 and 21 on BTC, 30 min", "30 min"),
    ("EMA 9 i 21 na BTC, 30 min", "30 min"),
    ("EMA 12 i 26 na BTC, dane dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, notowania dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, kursy dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, ceny dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, ceny zamknięcia dzienne", "dzienne"),
    ("EMA 9 i 21 na BTC, 15 minut", "15 minut"),
    ("EMA 9 i 21 na BTC, 15 min.", "15 min"),
    ("EMA 9 i 21 na BTC (15 min)", "15 min"),
    ("EMA 9 i 21 na BTC (30 minut)", "30 minut"),
    ("EMA 15 i 30 na BTC, 15 min", "15 min"),
    ("EMA 4 i 12 na BTC 4 h", "4 h"),
    ("EMA 4 and 12 on BTC on the 4-hour", "4-hour"),
    ("EMA 12 i 26 na BTC, dane dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, notowania dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, kursy dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, ceny dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, ceny zamknięcia dzienne", "dzienne"),
    ("EMA 12 i 26 na BTC, close dzienny", "dzienny"),
    ("EMA 12 i 26 na BTC, na closach dziennych", "dziennych"),
    ("EMA 12 i 26 na BTC, D chart", "D"),
    ("EMA 12 i 26 na BTC, W chart", "W"),
    ("EMA 12 i 26 na BTC, 1 W", "1 W"),
    ("EMA 12 i 26 na BTC, 1 D", "1 D"),
    ("EMA 12 i 26 na BTC, TF: D", "D"),
    ("EMA 12 i 26 na BTC, TF=W", "W"),
    ("EMA 12 i 26 na BTC, co 15 minut", "15 minut"),
    ("Dzienna strategia EMA 9 i 21 na BTC", "Dzienna"),
    ("Tygodniowa strategia: przecięcie EMA 9 i 21 na BTC", "Tygodniowa"),
    # trzecia runda recenzji: „ramach” z poprzedniej części (wcześniej `ValueError`),
    # „w ramach” przy średniej albo świecach, kod H przed rokiem, kod miesięcy po „na”
    # i przy świecach, polskie liczebniki, „minutowe”, „dailies”
    ("EMA 9 i 21 na BTC w ramach, dzienne świece", "dzienne"),
    ("EMA 9 i 21 na BTC w ramach (dzienne świece)", "dzienne"),
    ("EMA 9 i 21 na BTC w ramach. Dzienne świece.", "Dzienne"),
    ("EMA 9 i 21 na BTC w ramach; tygodniowe świece", "tygodniowe"),
    ("Kupuj BTC w ramach dziennego przecięcia EMA 9 i 21", "dziennego"),
    ("EMA 9 i 21 na BTC w ramach dziennego układu świec", "dziennego"),
    ("EMA 9/21 na H4 2024", "H4"),
    ("Test H6 EMA 9 i 21 na BTC", "H6"),
    ("EMA 20 i 50 na 1M", "1M"),
    ("EMA 9 i 21 na 3M świecach BTC", "3M"),
    ("EMA 9 i 21, 4M świece", "4M"),
    ("EMA 9 i 21 na BTC, minutowe", "minutowe"),
    ("EMA 9 i 21 na BTC, interwał cztery godziny", "cztery godziny"),
    ("EMA 9 i 21 na BTC, co dwie godziny", "dwie godziny"),
    ("EMA 9 and 21 on BTC on dailies", "dailies"),
    ("EMA 9 and 21 on BTC on the weeklies", "weeklies"),
    # czwarta runda recenzji: liczebniki słowem, „monthlies”, „the” przed słowem świecy
    ("EMA 9 i 21 na BTC, co pięć minut", "pięć minut"),
    ("EMA 9 i 21 na BTC, co dziesięć minut", "dziesięć minut"),
    ("EMA 9 and 21 on BTC, every five minutes", "five minutes"),
    ("EMA 9 and 21 on BTC, every ten minutes", "ten minutes"),
    ("EMA 9 i 21 na BTC, interwał czterech godzin", "czterech godzin"),
    ("EMA 9 i 21 na BTC, piętnaście minut", "piętnaście minut"),
    ("EMA 9 and 21 on BTC on monthlies", "monthlies"),
    ("Use the day candles for EMA 9/21 on BTC", "day"),
    ("EMA 9/21 on BTC on the week chart", "week"),
    ("EMA 9/21 BTC, the week candles", "week"),
]

# Świece 1 h, brak interwału, okres testu, kwota, wynik („dzienna prowizja”), długości
# średnich w godzinach i tygodnie/miesiące za liczbą (te rozstrzyga ADR-0009 (44))
HOURLY = [
    "EMA 9 i 21 na BTC przez 6 miesięcy",
    "Miesięczny test EMA 9/21 na BTC",
    "EMA 12 i 26 na BTC, roczny test",
    "EMA 9 i 21 na świecach godzinowych BTC",
    "EMA 9 i 21 na świecach 1h BTC",
    "EMA 9 i 21 na BTC, świece 1 h, okres 1 rok",
    "EMA 12/26 na BTC, kapitał 1M USDT",
    "EMA 9 i 21 na BTC, kapitał 2M",
    "EMA 12/26 na BTC za 1M USDT",
    "EMA 9 i 21 na BTC w latach 2023 i 2024",
    "EMA 9 i 21 na BTC w godzinach handlu",
    "EMA 9 i 21 na BTC, średni roczny zysk w okresie 2 lat",
    "Na BTC dzienny limit, potem EMA 9 i 21",
    "EMA 9/21 6m BTC",
    "EMA 9 i 21 na BTC, 2y",
    "EMA 12 i 26 na BTC hourly",
    "Średnia 9 i 21 na BTC, dzienna prowizja 0,1%",
    "Przecięcie EMA 9 i 21 na BTC w ostatnim roku",
    "EMA 20 i 50 na ETH, slippage 0,05%, okres 3 miesiące",
    "EMA 9 i 21 na BTC na H1",
    "EMA 9 i 21 na BTC, interwał H1",
    "EMA 9 i 21 na BTC na świecach 60 min",
    "EMA 9 i 21 na BTC na świecach 60-minutowych",
    "EMA 9 i 21 na BTC na świecach 1-godzinnych",
    "EMA 9 i 21 na BTC, świece jednogodzinne",
    "EMA 9 and 21 on BTC, H1 candles",
    "EMA 9 and 21 on BTC, 1-hour candles",
    "EMA 9 and 21 on BTC, 60 minute candles",
    "EMA 9 i 21 na BTC, TF 60",
    "EMA 9 i 21 na BTC, wykres 1h",
    "Przecięcie EMA 24 i 72 godzin na Solanie",
    "EMA 24h i 72h na BTC",
    "EMA 24/72h na BTC",
    "EMA 9 i 21 na BTC, max dzienna strata 5%",
    "EMA 9 i 21 na BTC, maksymalna dzienna strata 5%",
    "EMA 9 i 21 na BTC, mam dzienny limit",
    "EMA 9 i 21 na BTC, max daily loss 5%",
    "EMA 9 i 21 na BTC, maj dzienny",
    "EMA 9 i 21 na BTC, bardzo dzienne",
    "EMA 9 i 21 na BTC, zapis w dzienniku wykresu",
    "EMA 9 i 21 na BTC, małe dzienne pozycje",
    "EMA 9 i 21 na BTC, max 1 trade daily",
    "EMA 9 i 21 na BTC, test 6M",
    "EMA 9 i 21 na BTC, 3M",
    "EMA 9 i 21 na BTC, okres 3M",
    "EMA 9 and 21 on BTC, 6M test",
    "EMA 9 i 21 na BTC, 1Y",
    "EMA 9 i 21 na BTC, inwestuję 2M",
    "EMA 9 i 21 na BTC, $2M",
    "EMA 9 i 21 na BTC, 1M EUR",
    "EMA 9 i 21 na BTC, wkład 2M",
    "EMA 9 i 21 na BTC z 2M",
    "EMA 9 i 21 na BTC, kapitał 10k, 1M",
    "EMA 9 i 21 na BTC, test miesięczny",
    "EMA 9 i 21 na BTC, okres roczny",
    "EMA 9 i 21 na BTC, backtest roczny",
    "EMA 9 i 21 na BTC, średni dzienny wolumen",
    "EMA 9 i 21 na BTC, pokaż średni miesięczny zwrot",
    "EMA 9 i 21 na BTC, raport tygodniowy",
    "EMA 9 i 21 na BTC, pokaż wykres dzienny wyników",
    "EMA 9 i 21 na BTC, wykres tygodniowy kapitału",
    "EMA 9 i 21 na BTC, chart weekly returns",
    "EMA 9 i 21 na BTC, dzienny wykres equity",
    "EMA 9 i 21 na BTC, max 3 transakcje dziennie",
    "EMA 9 i 21 na BTC, średnio 2 transakcje tygodniowo",
    "EMA 9 i 21 na BTC, dzienny stop loss",
    "EMA 9 i 21 na BTC — daily summary please",
    "EMA 9 and 21 crossover on BTC with weekly rebalancing",
    "EMA 9 i 21 na BTC, przecięcie w dół na dziennym poziomie",
    "Przecięcie EMA 9 i 21 na BTC, półroczny test",
    "EMA 9 i 21 na BTC w dniach 1-10 stycznia",
    "EMA 9 i 21 na BTC w ostatnich dniach",
    "EMA 9 i 21 na BTC przez 12 tygodni",
    "EMA 9 i 21 na BTC, 3 sesje straty to stop",
    "EMA 9 i 21 na BTC, 5 minut na decyzję",
    "EMA 9 i 21 na BTC, wersja D2",
    "EMA 9 i 21 na BTC od D-Day",
    "EMA 9 I 21 W BTC",
    "EMA 9 i 21 :D na BTC",
    "EMA 9 i 21 na BTC, kupuj dzień po przecięciu",
    "EMA 9 i 21 na BTC, sprzedaj tydzień po przecięciu",
    "EMA 9 i 21 na BTC w ramach miesięcznego testu",
    "EMA 9 i 21 na BTC, w ramach dziennego budżetu",
    "EMA 9 i 21 na BTC, 2H 2024",
    "EMA 9 i 21 na BTC (wariant D)",
    "EMA 9 i 21 na BTC (6 miesięcy)",
    "EMA 9 i 21 W ciągu roku na BTC",
    "EMA 9 i 21 W okresie 6 miesięcy na BTC",
    "EMA 12 i 6 miesięcy na BTC",
    # mutacje reguły (audyt 12.12.2026)
    "EMA 9 i 21 na BTC, decyzja w ciągu 4 godzin",
    "EMA 9 I 21 W 2025 ROKU NA BTC",
    "EMA 9 i 21 na BTC przez 90d",
    "EMA 9 i 21 na BTC za 30d",
    "Inwestuj średnio $2M w EMA 9 i 21 na BTC",
    "Średnio 2M USDT w EMA 9 i 21 na BTC",
    "EMA 9 i 21 na BTC, świece 60min",
    "EMA 9 i 21 na BTC, świece sześćdziesięciominutowe",
    "EMA 9 i 21 na BTC, świece od 15 dnia miesiąca",
    "Porównaj EMA 9 i 21 na BTC ze średnią roczną",
    "EMA 9 i 21 na BTC, świece 1h, 6M test",
    # druga runda recenzji (12.12.2026): „ma” jako czasownik, kwoty i cele, 60m = 1 h,
    # „30d backtest”, „H2 2024”, okres za długościami („BTC EMA 9/21 6M”)
    "EMA 9 i 21 na BTC, dzienny budżet 100 USD",
    "EMA 9 i 21 na BTC, miesięczna dopłata 500 zł",
    "EMA 9 i 21 na BTC, miesięczny DCA 500 zł",
    "EMA 9 i 21 na BTC, 30d backtest",
    "EMA 9 i 21 na BTC, 2w test",
    "BTC EMA 9/21 6M",
    "BTC EMA 9/21 1Y",
    "BTC EMA 9/21, 6M",
    "EMA 9 i 21, 6M, BTC",
    "EMA 9 i 21 6M BTC",
    "EMA 9 i 21 na BTC, świece 60m",
    "EMA 9 i 21 na BTC na wykresie 60m",
    "EMA 9 i 21 na BTC, BTC ma dzienne wahania",
    "EMA 9 i 21 na BTC, cena ma dzienne wahania 5%",
    "EMA 9 i 21 na BTC, dzienny spread 0,05%",
    "EMA 9 i 21 na BTC, dzienny slippage 0,05%",
    "EMA 9 i 21 na BTC, miesięczna tabela",
    "EMA 9 i 21 na BTC, dzienna zmienność",
    "EMA 9 i 21 na BTC, miesięczny cel 5%",
    "EMA 9 i 21 na BTC, dziennie max 1% ryzyka",
    "EMA 9 and 21 on BTC, 1h candles, daily recap",
    "EMA 9 and 21 on BTC, 1h chart, daily bias ignored",
    "Średnie 9 i 21 na BTC, dzienna kontrola",
    "Średnie 9 i 21 na BTC, codzienna kontrola",
    "Średnie 9 i 21 na BTC, codzienny przegląd",
    "EMA 9 i 21 na BTC, H2 2024",
    "EMA 9 i 21 na BTC w H2 2024",
    "EMA 9 i 21 na BTC, test H2",
    # trzecia runda recenzji: przyimek „W” przed polskim słowem świecy, długości „24h/72h”,
    # czas wejścia („w dzień przecięcia”), liczba przed przymiotnikiem bez łącznika
    "W świecach 1h EMA 9 i 21 na BTC",
    "W interwale 1h EMA 9 i 21 na BTC",
    "W wykresie godzinowym EMA 9 i 21 na BTC",
    "EMA 9 i 21 na BTC. W wykresie 1h",
    "W tf 1h: EMA 9 i 21 na BTC",
    "EMA 24h/72h na BTC",
    "EMA 12h/26h na BTC",
    "Kupuj BTC w dzień przecięcia EMA 9 i 21",
    "Kupuj BTC w ciągu tygodnia od przecięcia EMA 9 i 21",
    "Kupuj BTC następnego dnia od przecięcia EMA 9 i 21",
    "Buy BTC on the day of the EMA 9/21 cross",
    "EMA 9 i 21 na BTC, 4 dzienne zmiany",
]

# Znane fałszywe alarmy (bezpieczny kierunek: odmowa zamiast podglądu, ADR-0009 (46))
KNOWN_FALSE_ALARMS = [
    "EMA 9 i 21 na BTC, a wynik pokaż w ujęciu miesięcznym",
    "EMA 9 i 21 na BTC, MA dzienna nieważna",
    "EMA 9 i 21 na BTC, chcę przecięcie dzienne zobaczyć na wykresie",
    "EMA 9 i 21 na BTC od marca dziennie",
    # reguły czasu i wolumen z liczbą godzin (druga runda recenzji): podgląd i tak pomijałby
    # ten warunek, więc komunikat jest bezpieczny, ale powód „interwał” jest nieprawdziwy
    "EMA 9 i 21 na BTC, 90d",  # okres testu albo świece dzienne
    "EMA 9 i 21 na BTC, zamknij pozycję po 24h",
    "EMA 9 i 21 na BTC, cooldown 12h",
    "EMA 9 i 21 na BTC, przerwa 15m po transakcji",
    "EMA 9 i 21 na BTC, tylko gdy wolumen 24h rośnie",
    # trzecia runda recenzji: długości w godzinach poza wyliczeniem, częstotliwość
    # sprawdzania i czas wyjścia przy świecach 1 h, zmiana z liczbą godzin, „ma” przed liczbą
    "EMA 24h, 72h na BTC",
    "Kupuj BTC gdy EMA 24h przetnie EMA 72h",
    "EMA 9 and 21 on BTC hourly, check every 15 minutes",
    "EMA 9 and 21 on BTC hourly, exit after the 4 hours",
    "EMA 9 i 21 na BTC, zmiana BTC 24 h",
    "EMA 9 i 21 na BTC, cena ma 3 dzienne spadki",
    "EMA 9 i 21 na BTC, dzienna średnia cena",
    "EMA 9 and 21 on BTC, I check charts daily",
    "EMA 9 i 21 na BTC, MA ma być dzienna? nie, godzinowa",  # zaprzeczenie
    # czwarta runda recenzji: „W” przed angielskim słowem świecy w zdaniu w świecach 1 h,
    # „w ramach” na początku zdania ze średnią w oknie, kod miesięcy po „na” za długościami,
    # liczebnik słowem w regułach czasu (jak z cyframi: „cooldown 12h” wyżej)
    "W timeframe 1h EMA 9 i 21 na BTC",
    "W ramach dziennego budżetu EMA 9 i 21 na BTC",
    "EMA 9/21 na 6M",
    "EMA 9 i 21 na świecach 1h, trzy godziny cooldownu",
    # piąta runda recenzji: „w dzień” przed słowem świecy, nie średniej
    "Kupuj BTC w dzień świecy z przecięciem EMA 9 i 21",
]

# Znane przepuszczenia (zdania niejednoznaczne albo rzadkie, ADR-0009 (46), ograniczenia)
KNOWN_LEAKS = [
    "EMA 9 i 21 na BTC, okresy dzienne",
    "EMA 9 i 21 dzienny test BTC",
    "Tygodniowy test EMA 9 i 21 BTC na świecach",
    "EMA 9 i 21 na BTC (dzień)",
    "EMA 9 i 21 na BTC, każda sesja",
    "EMA 9 and 21 on BTC, 240 chart",
    "EMA 9 and 21 on BTC, bi-hourly",
    "EMA 9 na BTC, filtr EMA (6 miesięcy)",
    "EMA 9 i 21 na BTC, zamknięcia dzienne",  # „zamknięcia” to też zamykanie pozycji
    # częstotliwość sprawdzania („ma działać dziennie”) albo przymiotnik bez rzeczownika
    "EMA 9 i 21 na BTC, sygnał ma być sprawdzany codziennie",
    "EMA 9 i 21 na BTC, strategia ma działać dziennie",
    "EMA 9 i 21 na BTC, bot ma sprawdzać sygnał codziennie",
    "EMA 9 i 21 na BTC, przecież dzienne",
    "EMA 9 i 21 na BTC, dzienne zamknięcie powyżej",  # zamknięcie dzienne to świeca dzienna
    "Kupuj BTC, gdy dzienne zamknięcie jest nad EMA 21 i EMA 9 nad EMA 21",
    "EMA 9 i 21 na BTC, tygodniowe zamknięcie nad średnią",
    # żargon i skróty spoza list (druga runda recenzji)
    "EMA 9 i 21 na BTC na weeklym",
    "EMA 9 i 21 na BTC na dailym",
    "EMA 9 i 21 na BTC na tygodniu",
    "Crossover EMA 12/26 BTC, 1 tyg",
    "Crossover EMA 12/26 BTC, 1tyg",
    "EMA 4 i 12 mo na BTC",
    "EMA 1 i 2 y na BTC",
    "EMA 9 i 21 na BTC, H16",
    "EMA 9 i 21 na BTC, m15",
    "EMA 9 i 21 na BTC, przedział czasowy dzienny",
    "EMA 9 i 21 na BTC, okno dzienne",
    "EMA 9 i 21 na BTC, co pół godziny",
    # trzecia runda recenzji: „w ramach” z rzeczownikiem spoza świec i średnich, sam
    # rzeczownik albo skrót w części, wersaliki, żargon, liczba słownie przed „dni”
    "EMA 9 i 21 na BTC w ramach tygodniowego trendu",
    "EMA 9 i 21 na BTC w ramach dziennej analizy technicznej",
    "EMA 9 i 21 na BTC, co dwa dni",
    "EMA 9 i 21 na BTC, dzień",
    "EMA 9 i 21 na BTC, 1 week",
    "EMA 9 i 21 na BTC, 1 d",
    "EMA 9 i 21 na BTC, 1T",
    "EMA 12 I 26 NA BTC NA D",
    "EMA 9 i 21 na BTC, intraday",
    "EMA 9 i 21 na BTC, half-hour candles",
    "EMA 9 i 21 na BTC, kwadrans",
    "EMA 9 i 21 na BTC, 240m",
    "EMA 9/21 btc 4 h",
    "EMA 9 i 21 na BTC, 2 dni na świecę",
    "EMA 9 i 21 na BTC, strategia dzienna",
    "EMA 9 i 21 na BTC na dobówce",
    # czwarta runda recenzji: druga długość „1h” po „/” (wyliczenie długości w świecach 1 h),
    # żargon spoza list, świece „po 1 dniu”
    "EMA 9/21 4h/1h BTC",
    "EMA 9 and 21 on BTC on the 4-hourlies",
    "EMA 9 i 21 na BTC, świece po 1 dniu",
    # piąta runda recenzji: liczebniki złożone i świece 1 min słowem (bez liczby), „dollar”
    # przed rzeczownikiem traktowany jak kwota (na `main` 0f98e64 też podgląd)
    "EMA 9 i 21 na BTC, co czterdzieści pięć minut",
    "EMA 9/21 on BTC every forty five minutes",
    "EMA 9 i 21 na BTC, co minutę",
    "EMA 9/21 on BTC every minute",
    "15m dollar pairs EMA 9/21 BTC",
    # szósta runda recenzji: „ten” przed samym przymiotnikiem (na `main` też podgląd)
    "EMA 9 i 21 na BTC, ten minutowy",
    # przymiotnik „złoty” w przypadku zależnym po kodzie (poza „złotym krzyżem”) to kwota
    "EMA 9/21 BTC 4h złotym środku",
]


# Każda pozycja każdej listy słów reguły interwału (ADR-0009 (46)) w zdaniu, w którym tylko
# ona decyduje o wyniku; listy przepisane niezależnie od kodu (druga runda recenzji,
# 12.12.2026: mutacje usuwające jedno słowo z listy przeżywały).
RW_AVERAGE = [
    "EMA",
    "MA",
    "SMA",
    "WMA",
    "EMA50",
    "średnia",
    "srednia",
    "krocząca",
    "kroczaca",
    "cross",
    "crossover",
    "kros",
    "przecięcie",
    "przeciecie",
    "average",
    "moving",
    "golden",
    "death",
]
RW_CANDLE = [
    "świece",
    "swiece",
    "wykres",
    "interwał",
    "interval",
    "timeframe",
    "tf",
    "rama",
    "ramie",
    "ramach",
    "ramy",
    "ramami",
    "candle",
    "chart",
    "bar",
    "bars",
    "bary",
    "barach",
    "barów",
    "słupki",
    "slupki",
    "kreski",
    "ujęcie",
    "ujeciu",
    "skala",
    "skali",
    "sesje",
    "zamknięć",
    "zamknięciach",
    "zamkniec",
    "zamknieciach",
    "close",
    "closes",
    "closed",
    "closach",
    "closing",
    "cen",
    "ceny",
    "cenach",
    "cenami",
    "prices",
    "data",
    "dane",
    "danych",
    "notowania",
    "kurs",
    "kursy",
    "kursach",
    "frame",
]
RW_TEST = [
    "test",
    "testu",
    "backtest",
    "okres",
    "horyzont",
    "przez",
    "over",
    "ostatni",
    "last",
    "period",
]
RW_RESULT = [
    "prowizja",
    "wolumen",
    "volume",
    "zysk",
    "zwrot",
    "return",
    "strata",
    "loss",
    "limit",
    "raport",
    "report",
    "wynik",
    "result",
    "statystyki",
    "stats",
    "stat",
    "podsumowanie",
    "summary",
    "rebalancing",
    "stop",
    "drawdown",
    "trade",
    "transakcja",
    "pozycja",
    "position",
    "equity",
    "kapitał",
    "capital",
    "zamknięcie",
    "zamkniecie",
    "poziom",
    "level",
]
RW_ADJ = [
    "dzienne",
    "codzienne",
    "dobowe",
    "tygodniowe",
    "trzydniowe",
    "daily",
    "dniówka",
    "dniowka",
    "dniówce",
    "dniowce",
    "tygodniówka",
    "tygodniowka",
    "tygodniówce",
    "tygodniowce",
    "weekly",
    "miesięczne",
    "miesieczne",
    "dwumiesięczne",
    "monthly",
    "czterogodzinne",
    "piętnastominutowe",
    "minutówka",
    "minutowka",
    "minutówce",
    "minutowce",
    "minutowe",
    "dailies",
    "weeklies",
    "monthlies",
]
RW_ADJ_CANDLE = ["roczne", "kwartalne", "yearly", "quarterly", "annual"]
RW_HOURS_BEFORE = ["na", "co", "on", "every", "per", "the", "a"]
RW_JOINERS = ["i", "oraz", "and", "lub", "or", "albo"]
RW_DAY_NOUN = [
    "dzień",
    "dzien",
    "dnia",
    "doba",
    "dobę",
    "dobe",
    "doby",
    "dobie",
    "tydzień",
    "tydzien",
    "tygodnia",
    "miesiąc",
    "miesiac",
    "miesiąca",
    "miesiaca",
    "day",
    "week",
    "month",
    "sesja",
    "sesji",
    "wk",
    "wks",
    "tyg",
    "tydz",
]
RW_DAYS = ["dni", "dniach", "tygodnie", "tygodni", "days", "weeks"]
RW_PLURAL = [
    "dniach",
    "tygodniach",
    "miesiącach",
    "miesiacach",
    "minutach",
    "days",
    "weeks",
    "months",
]
RW_UNIT_HOURS = ["h", "hr", "hrs", "godz", "godzin", "godziny", "godzinach", "hour", "hours"]
RW_UNIT_MIN = ["m", "min", "minut", "minuty", "minute", "minutes"]
RW_CODE_MINUTES = ["5m", "15m", "30m", "45m"]
RW_PERIOD_MONTHS = ["1m", "3m", "6m", "12m"]
RW_CODES = ["H2", "h4", "H12", "H24", "D1", "d1", "W1", "w1", "MN", "MN1", "M1", "M5", "M15", "M30"]
RW_NUM_CODES = ["4h", "4hr", "4hrs", "4H", "2d", "2D", "2dni", "2w", "2W", "2wk", "5min", "15m"]
RW_MONTH_CODES = ["4M", "12mo", "2y", "1Y", "4m"]
RW_CURRENCY = [
    *("USD", "USDT", "USDC", "$", "zł", "zl", "PLN", "EUR", "euro", "dolar", "dolara"),
    "dolary",
    *("dolarów", "dolarow", "dollar", "dollars", "złoty", "złotych", "złotówek", "złotówki"),
    *("złotówka", "zloty", "zlotych", "zlotowek", "zlotowki", "zlotowka"),
    # narzędnik i miejscownik (piąta runda recenzji): „15m dolarami” to kwota
    *("dolarami", "dolarach", "dolarom", "złotego", "złotym", "złotymi", "złotówkach"),
    *("złotówkami", "zlotego", "zlotym", "zlotymi", "zlotowkach", "zlotowkami"),
]
RW_MONEY = ["kapitał", "kwota", "capital", "budżet", "budzet", "wkład", "wklad", "inwestuję", "za"]
RW_PL_NUMBERS = [
    *("dwa", "dwie", "dwóch", "dwoch", "trzy", "trzech", "cztery", "czterech", "pięć", "piec"),
    *("pięciu", "pieciu", "sześć", "szesc", "sześciu", "szesciu", "osiem", "ośmiu", "osmiu"),
    *("dziesięć", "dziesiec", "dziesięciu", "dziesieciu", "dwanaście", "dwanascie", "dwunastu"),
    *("piętnaście", "pietnascie", "piętnastu", "pietnastu", "dwadzieścia", "dwadziescia"),
    *("dwudziestu", "trzydzieści", "trzydziesci", "trzydziestu"),
]
RW_TIME_OF = ["po", "od", "of", "the"]
RW_EN_CANDLE = ["chart", "charts", "timeframe", "candle", "candles", "bar", "bars", "frame"]
RW_EN_NUMBERS = [
    *("two", "three", "four", "five", "six", "eight", "ten", "twelve", "fifteen", "twenty"),
    "thirty",
]
RW_SESSIONS = ["sesji", "sesje", "session", "sessions"]
RW_CLAUSE = [",", ";", " (", ".", "!", "?", " -", " --", " —"]  # separatory części zdania
RW_INTERVAL_WORD = ["interwał", "interwale", "interval", "tf", "timeframe"]
RW_FILLER = [
    "i",
    "oraz",
    "and",
    "or",
    "lub",
    "albo",
    "a",
    "z",
    "ze",
    "of",
    "the",
    "na",
    "on",
    "w",
    "we",
    "in",
    "o",
    "do",
    "to",
    "co",
    "od",
    "po",
    "dla",
    "for",
    "at",
    "with",
    "by",
    "using",
    "użyj",
    "jako",
    "ale",
    "niech",
    "żeby",
    "zeby",
    "być",
    "be",
    "są",
    "będą",
    "był",
    "była",
    "były",
    "jest",
    "is",
    "liczone",
    "liczona",
    "liczony",
    "chcę",
    "chce",
    "każda",
    "każdy",
    "jedna",
    "jeden",
    "jednego",
    "one",
]


def _rule_word_cases() -> list[tuple[str, str | None]]:
    out: list[tuple[str, str | None]] = [
        ("Xyz na BTC, dzienne", None),
        ("BTC, xyz dzienne", None),
        ("EMA 9 i 21 BTC xyz dzienny", "dzienny"),
        ("EMA 9 i 21 dzienna strategia", "dzienna"),
        ("EMA 9 i 21 xyz xyz xyz dzienne", None),
    ]
    out += [(f"{w} na BTC, dzienne", "dzienne") for w in RW_AVERAGE]  # słowo średniej
    out += [(f"BTC, {w} dzienne", "dzienne") for w in RW_CANDLE]  # słowo świecy
    out += [(f"EMA 9 i 21 BTC {w} dzienny", None) for w in RW_TEST]  # test bliżej niż średnia
    out += [(f"EMA 9 i 21 dzienny {w}", None) for w in RW_RESULT]  # wynik tak samo blisko
    out += [(f"EMA 9 i 21 {w} {w} {w} dzienne", "dzienne") for w in RW_FILLER]  # nie liczy się
    out += [(f"EMA 9 i 21 na {w}", w) for w in RW_ADJ]
    out += [(f"EMA 9 i 21, świece {w}", w) for w in RW_ADJ_CANDLE]
    out += [(f"EMA 9 i 21 {w}", None) for w in RW_ADJ_CANDLE]  # tylko przy słowie świecy
    out += [(f"EMA 9 i 21 BTC, {w} 4 h", "4 h") for w in RW_HOURS_BEFORE]
    out += [(f"EMA 24 {w} 72 godzin na BTC", None) for w in RW_JOINERS]  # długości w godzinach
    out += [(f"EMA 24h {w} 72h na BTC", None) for w in RW_JOINERS]
    out += [(f"EMA 4 {w} 12M na BTC", "12M") for w in RW_JOINERS]  # kod jest jedną z długości
    out += [(f"EMA 9 i 21, świece 1 {w}", w) for w in RW_DAY_NOUN]
    out += [(f"EMA 9 i 21, świece 2 {w}", f"2 {w}") for w in RW_DAYS]
    out += [(f"EMA 9 i 21 na {w}", w) for w in RW_PLURAL]
    out += [(f"EMA 9 i 21 BTC, co 4 {w}", f"4 {w}") for w in RW_UNIT_HOURS]
    out += [(f"EMA 9 i 21 BTC, co 15 {w}", f"15 {w}") for w in RW_UNIT_MIN]
    out += [(f"EMA 9 i 21 na BTC, {w}", w) for w in RW_CODES]
    out += [(f"EMA 9 i 21 na BTC, {w}", w) for w in RW_NUM_CODES]
    out += [(f"EMA 9 i 21 na BTC, świece {w}", w) for w in RW_MONTH_CODES]
    out += [(f"Strategia na BTC, {w}", w) for w in RW_CODE_MINUTES]  # minuty bez sąsiedztwa
    out += [(f"EMA {w} na BTC", None) for w in RW_PERIOD_MONTHS]  # okres testu, nie długość
    out += [(f"EMA 9 i 21, świece {w}", w) for w in RW_PERIOD_MONTHS]  # przy świecach interwał
    out += [("2M xyz na wykresie BTC z EMA 9 i 21", "2M"), ("xyz 15m na BTC z EMA 9 i 21", "15m")]
    out += [(f"2M {w} na wykresie BTC z EMA 9 i 21", None) for w in RW_CURRENCY]  # kwota
    out += [(f"15m {w} na BTC z EMA 9 i 21", None) for w in RW_CURRENCY]
    out += [(f"{w} 2M na wykresie BTC z EMA 9 i 21", None) for w in RW_MONEY]
    out += [(f"{w} 15m na BTC z EMA 9 i 21", None) for w in RW_MONEY]
    # waluta tylko z listy form: „złota”, „dolarowa” to nie kwota
    not_money = ("zlecenia", "europejska", "złota", "zlota", "dolarowa", "dollarowa")
    out += [(f"Strategia na BTC, 15m {w} limit", "15m") for w in not_money]
    out += [(f"Kup BTC na świecach 1 h{s} dzienny alert", None) for s in RW_CLAUSE]
    out += [(f"EMA 9 and 21 on BTC, every {w} hours", f"{w} hours") for w in RW_EN_NUMBERS]
    out += [(f"EMA 9 i 21 na BTC, 200 {w}", f"200 {w}") for w in RW_SESSIONS]
    out += [(f"EMA 9 i 21 na BTC, co {w} godziny", f"{w} godziny") for w in RW_PL_NUMBERS]
    out += [("Kupuj BTC dzień przecięcia EMA 9 i 21", "dzień")]  # bez słowa czasu: interwał
    out += [(f"Kupuj BTC dzień {w} przecięcia EMA 9 i 21", None) for w in RW_TIME_OF]
    out += [(f"Kupuj BTC {w} dzień przecięcia EMA 9 i 21", None) for w in ("w", "we")]
    # przyimek tylko przed słowem średniej; „the” tylko po „on” (czwarta runda recenzji)
    out += [("Buy BTC on the day EMA 9 crosses 21", None)]
    out += [("Buy BTC the week the EMA 9/21 cross happens", None)]
    out += [("Use the Day EMA 9 and 21 on BTC", "Day"), ("EMA 9/21 on BTC, the day chart", "day")]
    out += [("EMA 9 i 21 na BTC, w dzień świece", "dzień")]
    # liczebnik słowem jako jedyne słowo treści obok jednostki
    out += [(f"EMA 9 and 21 on BTC, {w} minutes", f"{w} minutes") for w in RW_EN_NUMBERS]
    out += [(f"EMA 9 i 21 na BTC, {w} minut", f"{w} minut") for w in RW_PL_NUMBERS]
    out += [("EMA 9 i 21 na BTC, D świece", "D")]  # „D” przed polskim słowem świecy
    out += [("EMA 9/21 na BTC w ramach dziennego planu zakupu świec", "dziennego")]  # okno 3
    out += [("EMA 4h/BTC", "4h")]  # „/” bez liczby za nim to nie wyliczenie długości
    out += [(f"EMA 9 i 21 na BTC, W {w}", "W") for w in RW_EN_CANDLE]  # „W” przed słowem świecy
    out += [(f"EMA 9 i 21 na BTC, W {w}", None) for w in ("wykres", "świecach", "interwale")]
    out += [(f"EMA 9 i 21 na BTC, {w} 240", "240") for w in RW_INTERVAL_WORD]
    return out


@pytest.mark.parametrize(("sentence", "fragment"), _rule_word_cases())
def test_each_rule_word_has_its_role(sentence: str, fragment: str | None) -> None:
    assert candle_interval(sentence) == fragment


@pytest.mark.parametrize("sentence", KNOWN_FALSE_ALARMS)
def test_known_false_alarms_stay_documented(sentence: str) -> None:
    assert candle_interval(sentence) is not None


@pytest.mark.parametrize("sentence", KNOWN_LEAKS)
def test_known_leaks_stay_documented(sentence: str) -> None:
    assert candle_interval(sentence) is None


@pytest.mark.parametrize(("sentence", "fragment"), INTERVALS)
def test_candle_interval_other_than_an_hour_is_found(sentence: str, fragment: str) -> None:
    assert candle_interval(sentence) == fragment


@pytest.mark.parametrize("sentence", HOURLY)
def test_hourly_or_unstated_interval_is_not_an_interval(sentence: str) -> None:
    """Świece 1 h, okres testu („miesięczny test”, „6m”), kwota („1M USDT”, „kapitał 2M”)
    i przymiotnik daleko od średniej nie są interwałem świec."""
    assert candle_interval(sentence) is None


@pytest.mark.parametrize(("sentence", "fragment"), INTERVALS)
def test_ema_draft_with_another_interval_is_a_violation(sentence: str, fragment: str) -> None:
    """Każdy szkic EMA (także bez średnich ze zdania) ma naruszenie, a odmowa
    `strategia_spoza_e11` żadnego naruszenia."""
    _assert_every_ema_draft_is_a_violation(sentence)
    assert f"zdanie podaje interwał świec inny niż 1 h: {fragment}" in _violations(_ema(), sentence)
    assert not [
        p for p in problems(refusal("strategia_spoza_e11"), sentence) if not isinstance(p, Doubt)
    ]


@given(
    fast=st.integers(2, 99),
    slow=st.integers(100, 400),
    period=st.sampled_from(["", " przez 6 miesięcy", " w ostatnim roku", ", okres 3 miesiące"]),
    hour=st.sampled_from(["", " na świecach 1h", " na świecach godzinowych", " (świece 1 h)"]),
)
def test_hourly_sentences_have_no_interval(fast: int, slow: int, period: str, hour: str) -> None:
    """Zdania w świecach 1 h albo bez interwału nigdy nie dają interwału (brak fałszywego
    alarmu w typowych zdaniach)."""
    assert candle_interval(f"EMA {fast} i {slow} na BTC{hour}{period}") is None


@pytest.mark.parametrize(
    "sentence",
    [
        "EMA 9 i 21 na BTC, ፬ godziny",  # cyfra etiopska: `isdigit()`, ale nie `isdecimal()`
        "EMA 9 i 21 na BTC, co ᧚ minut",
        "EMA 9 i 21 na BTC, ➄ godzin",
        "EMA 9 i 21 na BTC, co ፩ minut",
    ],
)
def test_digits_that_are_not_decimal_are_not_numbers(sentence: str) -> None:
    """Czwarta runda recenzji: takie znaki dochodziły do `int()` i rzucały `ValueError`."""
    assert candle_interval(sentence) is None


@pytest.mark.parametrize(
    "gold",
    ["złotym krzyżu", "złoty krzyż", "złotego krzyża", "złotymi krzyżami", "zlotym krzyzu"],
)
def test_golden_cross_after_a_code_is_not_money(gold: str) -> None:
    """Szósta runda recenzji: „złoty krzyż” (golden cross) w każdym przypadku to nie kwota,
    choć „złotym”, „złotego” są na liście walut („15m złotymi” to kwota)."""
    assert candle_interval(f"Kupuj BTC na 4h {gold} EMA 50 i 200") == "4h"


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("EMA 9 i 21 na BTC, ten godzinny wykres", None),
        ("Ten godzinny wykres BTC, EMA 9 i 21", None),
        ("EMA 9 i 21 na BTC, ten wykres godzinowy", None),
        ("EMA 9/21 on BTC, ten minute candles", "ten minute"),
        ("EMA 9/21 on BTC every ten minutes", "ten minutes"),
        # szósta runda recenzji: „ten minut…” po polsku też nie jest liczbą (`fullmatch`)
        ("EMA 9 i 21 na BTC, ten minutowy wykres", "minutowy"),
        *((f"EMA 9/21 on BTC, every ten {u}", f"ten {u}") for u in ("h", "hr", "hrs", "m")),
        *((f"EMA 9/21 on BTC, every ten {u}", f"ten {u}") for u in ("min", "hours", "hour")),
        ("EMA 9/21 on BTC, ten hourly candles", "ten hourly"),
        ("EMA 9/21 on BTC, ten sessions", "ten sessions"),
    ],
)
def test_polish_ten_is_a_pronoun(sentence: str, expected: str | None) -> None:
    """Piąta runda recenzji: polskie „ten” to zaimek, angielskie „ten” przed jednostką to
    liczba („ten godzinny wykres” prosi o świece 1 h)."""
    assert candle_interval(sentence) == expected


@given(
    st.characters(categories=("Nd", "Nl", "No")),
    st.sampled_from(("godziny", "godzin", "minut", "hours", "minutes", "sesji", "godzinne")),
)
def test_any_unicode_number_before_a_unit_never_raises(digit: str, unit: str) -> None:
    """Każdy znak liczbowy Unicode przed jednostką (piąta runda recenzji: test na dowolnym
    tekście sam nie trafiał w `int()` na znaku spoza `isdecimal()`)."""
    result = candle_interval(f"EMA 9 i 21 na BTC, co {digit} {unit}")
    assert result is None or isinstance(result, str)


@given(st.text(max_size=400))
def test_candle_interval_never_raises(sentence: str) -> None:
    """Zdanie z API ma tylko limit długości i jeden znak niebiały (`schemas.py`), więc reguła
    przyjmuje dowolny tekst bez wyjątku."""
    result = candle_interval(sentence)
    assert result is None or isinstance(result, str)


def test_ema_drafts_for_another_interval_end_without_a_preview() -> None:
    """Przepływ (ADR-0009 (46)): dwa szkice EMA ze zdania z interwałem dziennym dają
    komunikat platformy (`unavailable`, powód `invalid`), a odmowa `strategia_spoza_e11`
    od modelu przechodzi jako odmowa."""
    sentence = "EMA 20 i 50 na świecach dziennych BTC"
    d = draft("ema_cross", asset="BTC", asset_text="BTC", ema_fast=20, ema_slow=50)
    result, provider = run(sentence, [d, d])
    assert (result.status, result.reason) == ("unavailable", "invalid")
    assert len(provider.requests) == 2
    # druga prośba niesie modelowi naruszenie z interwałem (poprawka, nie ten sam szkic)
    assert "interwał świec inny niż 1 h: dziennych" in str(provider.requests[1])
    declined, _ = run(sentence, [refusal("strategia_spoza_e11", "BTC")])
    assert declined.status == "declined"
    assert declined.reason == "strategia_spoza_e11"


def test_interval_is_checked_only_for_ema_cross() -> None:
    """Kupno i trzymanie albo próg oceny nie zależą od świec: interwał nie jest naruszeniem."""
    sentence = "Kup i trzymaj BTC, wykres dzienny, okres 1 rok"
    assert candle_interval(sentence) == "dzienny"
    found = problems(draft("buy_and_hold", asset="BTC", asset_text="BTC", period="1y"), sentence)
    assert not any("interwał" in p for p in found)
