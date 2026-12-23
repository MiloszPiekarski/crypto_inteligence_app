"""Okres ze zdania spoza listy (#291 pkt 1–2): `BacktestDraft.period_skipped` i
`SentencePeriod.other_texts`. Bez modelu (atrapa). Podgląd liczy okres domyślny, a użytkownik
dostaje tekst pominiętego okresu; bez podglądu, z okresem z listy albo bez liczby: None.
"""

from __future__ import annotations

from typing import Any

import pytest
from test_llm_generator_v4 import draft, run

from goatcash.llm.api import parse_numbers, parse_period

EMA = {"asset": "ETH", "asset_text": "ETH", "ema_fast": 12, "ema_slow": 26}


def other(sentence: str) -> tuple[str, ...]:
    return parse_period(sentence, parse_numbers(sentence)).other_texts


@pytest.mark.parametrize(
    ("sentence", "texts"),
    [
        ("EMA 12/26 na ETH przez 50 dni", ("50 dni",)),
        ("Kup i trzymaj ETH przez 5 lat", ("5 lat",)),
        ("EMA 12/26 on ETH over 45 days", ("45 days",)),
        ("EMA 12/26 na ETH przez 6 miesięcy", ()),  # okres z listy
        ("EMA 50 dni na ETH", ()),  # długość średniej, nie okres testu
        ("EMA 12/26 na ETH z ostatnich dni", ()),  # bez liczby
        # recenzja `E10-generator-okres.md`
        ("EMA 12/26 na ETH przez 1,5 roku", ("1,5 roku",)),  # pełna liczba (ustalenie 1)
        ("EMA 12/26 na ETH przez 1 000 dni", ("1 000 dni",)),
        ("EMA 12/26 na ETH przez tydzień", ("tydzień",)),  # bez liczby (ustalenie 2)
        ("Kup i trzymaj ETH przez dwa tygodnie", ("dwa tygodnie",)),
        ("EMA 12/26 na ETH przez 26 dni", ("26 dni",)),  # równe długości EMA
        ("EMA 30/90 na ETH przez 30 dni", ()),  # 30 dni = 1 miesiąc z listy
        ("EMA 12/26 na ETH, trzymaj pozycję 5 dni", ()),  # nie okres testu (ustalenie 3)
        ("Kup i trzymaj ETH od 2024 roku", ()),  # data, nie długość (ustalenie 4)
        ("EMA 12/26 na ETH przez 50 dni albo przez 5 lat", ("50 dni", "5 lat")),
        ("EMA 12/26 na ETH przez 50 dni albo 5 lat", ("50 dni",)),  # „5 lat” bez słowa okresu
    ],
)
def test_other_period_texts(sentence: str, texts: tuple[str, ...]) -> None:
    assert other(sentence) == texts


@pytest.mark.parametrize(
    ("sentence", "d", "skipped"),
    [
        ("EMA 12/26 na ETH przez 50 dni", draft("ema_cross", **EMA), "50 dni"),
        ("Kup i trzymaj ETH przez 5 lat",
         draft("buy_and_hold", asset="ETH", asset_text="ETH"), "5 lat"),
        ("EMA 12/26 on ETH over 45 days", draft("ema_cross", **EMA), "45 days"),
        ("EMA 12/26 na ETH", draft("ema_cross", **EMA), None),
        ("EMA 12/26 na ETH przez 6 miesięcy", draft("ema_cross", period="6m", **EMA), None),
    ],
)  # fmt: skip
def test_ready_draft_reports_skipped_period(
    sentence: str, d: dict[str, Any], skipped: str | None
) -> None:
    result, _ = run(sentence, [d])
    assert result.status == "ready"
    assert result.period_skipped == skipped
    assert ("period" in result.defaults) is (d.get("period") is None)


def test_no_preview_has_no_skipped_period() -> None:
    """Odmowa i komunikat nie podają pominiętego okresu (tylko podgląd liczy okres)."""
    declined = dict(draft("ema_cross"), declined=True, refusal="porada", strategy=None)
    result, _ = run("Czy kupić ETH przez 50 dni?", [declined])
    assert (result.status, result.period_skipped) == ("declined", None)


def test_skipped_text_is_short_and_canonical() -> None:
    """Tekst w stałej postaci i najwyżej `MAX_SKIPPED` znaków, z jednostką (ustalenie 5)."""
    from goatcash.llm._impl.generator import MAX_SKIPPED  # noqa: PLC0415

    (long,) = other("Kup i trzymaj ETH przez " + "9" * 300 + " dni")
    assert len(long) <= MAX_SKIPPED
    assert long.endswith("… dni")
    assert other("Kup i trzymaj ETH przez 45\t dni") == ("45 dni",)
    assert other("Kup i trzymaj ETH przez ٤٥ dni") == ("45 dni",)


def test_first_skipped_period_is_reported() -> None:
    """Kilka okresów spoza listy: pole podaje pierwszy ze zdania (ustalenie 6)."""
    result, _ = run("EMA 12/26 na ETH przez 50 dni lub przez 45 dni", [draft("ema_cross", **EMA)])
    assert (result.status, result.period_skipped) == ("ready", "50 dni")
