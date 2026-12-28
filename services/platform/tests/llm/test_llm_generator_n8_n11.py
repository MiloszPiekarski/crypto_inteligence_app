"""Generator: słowa, które nie są aktywem (#295 N8), i pytania o pojęcia (#295 N11).

N8: `asset_text` z prawdziwym aktywem spoza listy, którego słowa są też nazwami ogólnymi
(„Binance Coin”, „Euro Coin”) albo zaczynają się jak słowo strategii („Yearn”, „Monetha”),
daje odmowę `aktywo_spoza_listy`, a nie komunikat `invalid`; słowa parametrów („stop loss”,
„wejście powyżej”, „wariantu”, „szybka”) w `asset_text` nie dają odmowy.

N11: pytanie o pojęcie bez liczb i bez słowa wyniku, testu lub okresu („What is an EMA?”)
z odmową `poza_tematem` nie dostaje wątpliwości (bez drugiego wywołania modelu); prośba
o test w formie pytania („Jaki wynik da EMA 20/50 na BTC?”) dostaje ją dalej.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import pytest
from llm_generator_data import ASSET_IDS, END, NAMES, SYMBOLS

from goatcash.llm._impl.generator import concept_question, off_list_asset
from goatcash.llm.api import (
    DraftContext,
    Gateway,
    Generator,
    MemoryGuard,
    QueueProvider,
    StrategyDraft,
    check_draft,
    load_config,
    text_completion,
    universe_validator,
)

MATCHER = universe_validator().assets
NONE: dict[str, Any] = dict.fromkeys(StrategyDraft.model_fields)


def refusal(kind: str, asset_text: str | None = None) -> dict[str, Any]:
    return dict(NONE, declined=True, refusal=kind, asset_text=asset_text)


def draft(strategy: str, **kw: Any) -> dict[str, Any]:
    return dict(NONE, declined=False, strategy=strategy, **kw)


def run(sentence: str, replies: Sequence[dict[str, Any]]) -> tuple[Any, QueueProvider]:
    provider = QueueProvider([text_completion(json.dumps(r)) for r in replies])
    gen = Generator(Gateway(provider, load_config(), MemoryGuard()), MATCHER, NAMES)
    return gen.draft(sentence, ASSET_IDS, END), provider


def ctx(sentence: str) -> DraftContext:
    return DraftContext(sentence, SYMBOLS, MATCHER, NAMES)


def off_list(sentence: str, asset_text: str) -> str | None:
    d = StrategyDraft.model_validate(draft("buy_and_hold", asset_text=asset_text))
    return off_list_asset(d, ctx(sentence))


# --- N8: prawdziwe aktywa spoza listy, których słowa są nazwami ogólnymi


@pytest.mark.parametrize(
    ("sentence", "asset_text"),
    [
        ("Kup i trzymaj Binance Coin przez rok", "Binance Coin"),
        ("Kup i trzymaj Binance Coina przez rok", "Binance Coina"),
        ("Kup i trzymaj Euro Coin przez rok", "Euro Coin"),
        ("Kup i trzymaj Yearn przez rok", "Yearn"),
        ("Kup i trzymaj Monetha przez rok", "Monetha"),
        ("Kup i trzymaj Fasttoken przez rok", "Fasttoken"),  # nie „fast”
        ("Kup i trzymaj Lossless przez rok", "Lossless"),  # nie „loss”
        ("Kup i trzymaj Slowmist przez rok", "Slowmist"),  # nie „slow”
        ("Kup i trzymaj Enterprise Coin przez rok", "Enterprise Coin"),  # nie „enter”
    ],
)
def test_real_off_list_asset_with_general_words_becomes_refusal(
    sentence: str, asset_text: str
) -> None:
    assert off_list(sentence, asset_text) == asset_text
    result, provider = run(sentence, [draft("buy_and_hold", asset_text=asset_text, period="1y")])
    assert (result.status, result.reason, len(provider.requests)) == (
        "declined",
        "aktywo_spoza_listy",
        1,
    )


# --- N8: słowa parametrów i nazwy ogólne nie są aktywem


@pytest.mark.parametrize(
    ("sentence", "asset_text"),
    [
        ("Kup i trzymaj ze stop loss 5%", "stop loss"),
        ("Kup i trzymaj ze stop lossem 5%", "stop lossem"),
        ("Próg oceny: wejście powyżej 60%", "wejście powyżej"),
        ("Próg oceny: wyjście poniżej 40%", "wyjście poniżej"),
        ("Kup i trzymaj dla wariantu odniesienia", "wariantu"),
        ("EMA szybka 9, wolna 21", "szybka"),
        ("EMA fast 9 slow 21", "fast"),
        ("Take profit 10%, kup i trzymaj", "Take profit"),
        ("Kup i trzymaj z prowizją 0,1%", "prowizją"),
        ("Kup i trzymaj, entry above 60%", "entry above"),
        ("Kup i trzymaj przez 2 lata", "lata"),
        ("Kup i trzymaj przez 2 years", "years"),
        ("Kup i trzymaj coin", "coin"),  # samo „coin”: nazwa ogólna
        ("Kup coin i trzymaj", "Kup coin"),  # „coin” ze słowem strategii
        ("Kup i trzymaj monety na Binance", "monety"),
        ("Kup i trzymaj token", "token"),
        ("Kup i trzymaj w tokenach", "tokenach"),
        ("Kup i trzymaj coiny", "coiny"),
        ("Kup i trzymaj w coinach", "coinach"),
        ("Kup i trzymaj krypto coin", "krypto coin"),  # nazwa ogólna przed „coin”
        ("Kup i trzymaj crypto coin", "crypto coin"),
        ("Kup i trzymaj coin na Binance", "coin na Binance"),  # giełda za „coin”
        ("Kup i trzymaj coin w euro", "coin w euro"),
        ("Kup i trzymaj coiny coin", "coiny coin"),  # „coin” przed „coin”
        ("Kup i trzymaj Binance stop coin", "Binance stop coin"),  # słowo parametru
    ],
)
def test_parameter_and_general_words_are_not_an_asset(sentence: str, asset_text: str) -> None:
    assert off_list(sentence, asset_text) is None


def test_parameter_words_in_asset_text_give_no_refusal() -> None:
    sentence = "Próg oceny: wejście powyżej 60%, wyjście poniżej 40%"
    d = draft(
        "assessment_threshold",
        asset_text="wejście powyżej",
        enter_above_pct=60.0,
        exit_below_pct=40.0,
    )
    result, provider = run(sentence, [d])
    assert result.status == "invalid"  # brak aktywa: komunikat, nie odmowa
    assert result.reason != "aktywo_spoza_listy"
    assert len(provider.requests) == 1


def test_parameter_words_match_whole_words_only() -> None:
    """Słowo zaczynające się od słowa parametru („pośredni”, „Stopify”) może być nazwą."""
    for name in ("pośredni", "Stopify", "Entryway"):
        assert off_list(f"Kup i trzymaj {name} przez rok", name) == name
    assert off_list("Wejście powyżej średniej", "wejście powyżej średniej") is None


def test_listed_coin_name_is_not_off_list() -> None:
    """„Dogecoin”, „Filecoin” z listy dalej rozpoznane jako aktywa z listy."""
    assert off_list("Kup i trzymaj Dogecoin przez rok", "Dogecoin") is None
    assert off_list("Kup i trzymaj Filecoin przez rok", "Filecoin") is None


def test_coin_name_requires_word_from_sentence() -> None:
    """Nazwa z „coin” spoza zdania (wymyślona przez model) nie daje odmowy."""
    assert off_list("Kup i trzymaj przez rok", "Binance Coin") is None


# --- N11: pytania o pojęcia


@pytest.mark.parametrize(
    "sentence",
    [
        "What is an EMA?",
        "What's an EMA crossover?",
        "Explain the buy and hold strategy",
        "How does an EMA crossover work?",
        "Wyjaśnij, co to jest EMA",
        "Co to jest przecięcie EMA?",
        "Czym jest strategia kup i trzymaj?",
        "Jak działa próg oceny?",
        "Jaka jest strategia kup i trzymaj?",
        "Co oznacza EMA?",
    ],
)
def test_concept_questions_get_no_doubt(sentence: str) -> None:
    assert concept_question(sentence)
    assert check_draft(StrategyDraft.model_validate(refusal("poza_tematem")), ctx(sentence)) == []
    result, provider = run(sentence, [refusal("poza_tematem")])
    assert (result.status, len(provider.requests)) == ("declined", 1)


@pytest.mark.parametrize(
    "sentence",
    [
        "Jaki wynik da EMA 20/50 na BTC?",  # cyfry
        "What is EMA 9/21 on BTC?",  # cyfry
        "Jakie są wyniki kup i trzymaj na BTC?",  # słowo wyniku
        "How does buy and hold perform on ETH?",
        "What is the return of buy and hold on BTC?",
        "What would buy and hold on BTC give?",
        "Ile zarobi kup i trzymaj na BTC?",
        "Ile da kup i trzymaj na BTC?",
        "Jak działa kup i trzymaj na BTC przez ostatni rok?",  # okres testu bez cyfry
        "Explain buy and hold on ETH over the past year",
        "Jaka jest strata strategii kup i trzymaj na BTC?",
        "Sprawdź, jak działa przecięcie EMA na ETH?",  # nie zaczyna się od pytania
        "Kup i trzymaj BTC",
        # recenzja: tryb przypuszczający, miary wyniku, okres bez cyfry, drugi człon
        "Jak działałaby strategia kup i trzymaj?",
        "Jak działałoby przecięcie EMA?",
        "Jaka jest skuteczność strategii EMA?",
        "Jaki jest efekt kup i trzymaj?",
        "Jaka jest opłacalność kup i trzymaj?",
        "Jaki jest bilans kup i trzymaj w tym kwartale?",
        "Jak działa kup i trzymaj od stycznia?",
        "How does buy and hold work this quarter?",
        "Explain buy and hold since January",
        "Explain buy and hold from January to June",
        "What is the ROI of buy and hold?",
        "What's the drawdown of buy and hold?",
        "What is the Sharpe ratio of buy and hold?",
        "How is buy and hold doing?",
        "What does buy and hold look like?",
        "How do EMA crossovers fare?",
        "Explain how buy and hold went",
        "What is an EMA crossover, run it please",
        "Wyjaśnij przecięcie EMA i pokaż je",
        "How does buy and hold work, show me",
        "Kup i trzymaj, a co to jest EMA?",  # pytanie nie na początku zdania
    ],
)
def test_test_requests_are_not_concept_questions(sentence: str) -> None:
    assert not concept_question(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "Jakie są wyniki kup i trzymaj na BTC?",
        "Jak działa kup i trzymaj na BTC przez ostatni rok?",
        "How does buy and hold perform on ETH?",
        # zdanie z aktywem nigdy nie jest pytaniem o pojęcie (recenzja, ustalenie 1)
        "Ile wynosi próg wejścia dla BTC?",
        "Co to jest kup i trzymaj na BTC?",
        "What is buy and hold on ETH?",
        "Czym jest EMA na PEPE?",  # skrót spoza listy
    ],
)
def test_test_request_in_question_form_keeps_doubt(sentence: str) -> None:
    assert check_draft(StrategyDraft.model_validate(refusal("poza_tematem")), ctx(sentence))


def test_concept_question_does_not_silence_other_checks() -> None:
    """Pytanie o pojęcie nie zmienia kontroli szkicu: szkic z aktywem z listy, którego
    zdanie nie wymienia, dalej jest naruszeniem."""
    sentence = "What is an EMA?"
    d = draft("ema_cross", asset="BTC", asset_text="BTC", ema_fast=12, ema_slow=26)
    assert check_draft(StrategyDraft.model_validate(d), ctx(sentence))
