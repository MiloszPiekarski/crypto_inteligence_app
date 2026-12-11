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

from goatcash.llm.api import Doubt, parse_numbers, parse_period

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
