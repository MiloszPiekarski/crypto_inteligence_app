"""Właściwości generatora strategii (G10p `llm-generator-eval`; ADR-0009 pkt 8 i 15).

- JSON E11 z każdego szkicu: `e11_problems` jest puste dokładnie wtedy, gdy przyjmuje go
  model `POST /v1/backtests` (`BacktestRequest`), czyli generator nie pokaże podglądu, którego
  laboratorium nie uruchomi, ani nie odrzuci poprawnej konfiguracji;
- liczba szkicu spoza zdania jest zawsze naruszeniem, liczba ze zdania nie (zbiór liczb
  zdania w `assume` liczony niezależnym parserem `strict_values`; recenzja E, E6);
- liczba ma rolę ze słowa kluczowego, procent nie jest mnożony ×100, mnożnik działa tylko
  przy swojej liczbie, okres i strategia pochodzą ze zdania (przykłady recenzji E, E1–E5);
- procent ze zdania trafia do E11 jako dokładny ułamek, okres jako koniec minus dni okresu.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pydantic
import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from llm_generator_data import ASSET_IDS, END, strict_values

from goatcash.http_api.schemas import BacktestRequest
from goatcash.llm.api import (
    PERIOD_DAYS,
    DraftContext,
    StrategyDraft,
    build_request,
    check_draft,
    e11_problems,
    parse_numbers,
    parse_period,
    universe_validator,
)

MATCHER = universe_validator().assets
SYMBOLS = sorted(ASSET_IDS)
NONE: dict[str, Any] = dict.fromkeys(StrategyDraft.model_fields)

ints = st.integers(min_value=0, max_value=1200)
pcts = st.one_of(
    st.integers(min_value=0, max_value=2000),
    st.decimals(min_value=0, max_value=200, places=2).map(float),
)
maybe_int = st.none() | ints
maybe_pct = st.none() | pcts


@st.composite
def drafts(draw: st.DrawFn) -> StrategyDraft:
    strategy = draw(st.sampled_from(["buy_and_hold", "ema_cross", "assessment_threshold"]))
    d = dict(NONE, declined=False, strategy=strategy)
    d["asset"] = draw(st.none() | st.sampled_from(SYMBOLS))
    d["period"] = draw(st.none() | st.sampled_from(list(PERIOD_DAYS)))
    d["taker_fee_pct"] = draw(maybe_pct)
    d["slippage_pct"] = draw(maybe_pct)
    d["initial_capital"] = draw(
        st.none() | st.floats(min_value=1, max_value=3e9, allow_nan=False).map(round).map(float)
    )
    if strategy == "ema_cross":
        d["ema_fast"] = draw(maybe_int)
        d["ema_slow"] = draw(maybe_int)
        d["stop_loss_pct"] = draw(maybe_pct)
        d["take_profit_pct"] = draw(maybe_pct)
    elif strategy == "assessment_threshold":
        d["enter_above_pct"] = draw(maybe_pct)
        d["exit_below_pct"] = draw(maybe_pct)
    return StrategyDraft.model_validate(d)


def _validates(body: dict[str, Any]) -> bool:
    try:
        BacktestRequest.model_validate(body)
    except pydantic.ValidationError:
        return False
    return True


@settings(max_examples=400, deadline=None)
@given(drafts())
def test_e11_check_matches_backtest_request_model(draft: StrategyDraft) -> None:
    body, defaults = build_request(draft, ASSET_IDS[draft.asset or "BTC"], END)
    assert (e11_problems(body) == []) == _validates(body)
    assert body["end"] == END.isoformat().replace("+00:00", "Z")
    days = PERIOD_DAYS[draft.period or "1y"]
    want_start = (END - timedelta(days=days)).isoformat().replace("+00:00", "Z")
    assert body["start"] == want_start
    assert ("period" in defaults) == (draft.period is None)


@settings(max_examples=300, deadline=None)
@given(drafts())
def test_percent_becomes_exact_fraction(draft: StrategyDraft) -> None:
    body, _ = build_request(draft, ASSET_IDS["BTC"], END)
    pairs = (
        ("stop_loss_pct", body["strategy"].get("stop_loss")),
        ("take_profit_pct", body["strategy"].get("take_profit")),
        ("enter_above_pct", body["strategy"].get("enter_above")),
        ("exit_below_pct", body["strategy"].get("exit_below")),
        ("taker_fee_pct", body["costs"].get("taker_fee")),
        ("slippage_pct", body["costs"].get("slippage")),
    )
    for name, value in pairs:
        given_pct = getattr(draft, name)
        if given_pct is None:
            continue
        assert Decimal(repr(value)) == Decimal(repr(float(given_pct))) / 100, name


def _sentence(values: list[float | int]) -> str:
    def fmt(v: float | int) -> str:
        return str(v).replace(".", ",")

    # bez słów kluczowych: liczby bez roli (każda może trafić do dowolnego pola)
    return "Strategia na BTC z liczbami " + "; ".join(fmt(v) for v in values)


@settings(max_examples=300, deadline=None)
@given(st.lists(ints | pcts, min_size=1, max_size=4), ints)
def test_number_outside_sentence_is_a_violation(values: list[float | int], other: int) -> None:
    sentence = _sentence(values)
    allowed = strict_values(sentence)
    assume(Decimal(other) not in allowed["int"] | allowed["pct"])
    ctx = DraftContext(sentence, SYMBOLS, MATCHER)
    base = dict(NONE, declined=False, strategy="ema_cross", asset="BTC")
    bad = StrategyDraft.model_validate(dict(base, ema_fast=other))
    assert any(p.startswith("liczba spoza zdania") for p in check_draft(bad, ctx))
    near = StrategyDraft.model_validate(dict(base, stop_loss_pct=float(values[0]) + 1))
    if Decimal(repr(float(values[0]) + 1)) not in allowed["pct"]:
        assert any(p.startswith("liczba spoza zdania") for p in check_draft(near, ctx))
    first = values[0]
    if isinstance(first, int):
        ok = StrategyDraft.model_validate(dict(base, ema_fast=first))
        assert check_draft(ok, ctx) == []
    ok = StrategyDraft.model_validate(dict(base, stop_loss_pct=float(first)))
    assert check_draft(ok, ctx) == []


E = dict(NONE, declined=False, asset="ETH", strategy="ema_cross", ema_fast=9, ema_slow=21)
H = dict(NONE, declined=False, asset="ETH", strategy="buy_and_hold")
T = dict(NONE, declined=False, asset="ETH", strategy="assessment_threshold")
# Szkice, które recenzja E przepuszczała przez kontrolę (E1–E5): każdy ma naruszenie.
REVIEW_BAD: tuple[tuple[str, dict[str, Any]], ...] = (
    ("EMA 9 i 21 na ETH, stop loss 0,5%", dict(E, stop_loss_pct=50.0)),
    ("EMA 9 i 21 na ETH, take profit 0,8%", dict(E, take_profit_pct=80.0)),
    ("Przecięcie EMA 9 i 21 na ETH", dict(E, take_profit_pct=900.0)),
    ("Przecięcie EMA 9 i 21 na ETH przez 3 miesiące", dict(E, take_profit_pct=300.0, period="3m")),
    ("Ocena platformy na ETH, wejście 0,6%, wyjście 0,4%", dict(T, enter_above_pct=60.0)),
    ("EMA 9 i 21 na ETH, kapitał 5k", dict(E, initial_capital=21_000_000.0)),
    ("Kup i trzymaj ETH, kapitał 2 mln", dict(H, initial_capital=2000.0)),
    ("EMA 9 i 21 na ETH, stop loss 4%", dict(E, ema_fast=4, ema_slow=9, stop_loss_pct=21.0)),
    ("EMA 9 i 21 na ETH, stop loss 4%", dict(E, stop_loss_pct=4.0, initial_capital=4.0)),
    ("Kup i trzymaj ETH od 2024 roku", dict(H, initial_capital=2024.0)),
    ("Kup i trzymaj ETH przez 1 rok", dict(H, taker_fee_pct=1.0, period="1y")),
    ("Przecięcie EMA 9 i 21 na ETH", dict(H)),
    ("Przecięcie EMA 9 i 21 na ETH", dict(E, period="3y")),
    ("Przecięcie EMA 9 i 21 na ETH przez pół roku", dict(E)),
    ("EMA 9 i 21 na ETH", dict(E, ema_fast=21, ema_slow=9)),
    ("EMA 9 i 21 na ETH, stop loss 4%", dict(E)),
    # M3 i M13 z recenzji: parametr innej strategii, `refusal` przy szkicu
    ("Przecięcie EMA 9 i 21 na ETH, próg 55%", dict(E, enter_above_pct=55.0)),
    ("EMA 9 i 21 na ETH", dict(E, refusal="porada")),
    # aktywo: inne niż w zdaniu, zdanie z aktywem spoza listy bez aktywa w szkicu
    ("EMA 9 i 21 na ETH", dict(E, asset="BTC")),
    ("EMA 9 i 21 na PEPE", dict(E, asset=None)),
    # dni to nie świece 1 h (ADR-0009 (28) i (39), recenzja V2): wcześniej szkic przechodził
    ("Średnie 50 i 200 dni na ETH", dict(E, ema_fast=50, ema_slow=200)),
    ("EMA 20 dni i 50 dni na ETH", dict(E, ema_fast=20, ema_slow=50)),
    ("Średnie 50-dniowa i 200-dniowa na ETH", dict(E, ema_fast=50, ema_slow=200)),
    ("EMA 50 and 200 days on ETH", dict(E, ema_fast=50, ema_slow=200)),
    ("EMA 50D/200D na ETH", dict(E, ema_fast=50, ema_slow=200)),
    # #284: liczba okresu nie jest długością średniej
    ("EMA 12/26 na ETH przez 30 dni", dict(E, ema_fast=12, ema_slow=30, period="1m")),
    ("EMA 12/26 na ETH przez 30 dni", dict(E, ema_fast=12, ema_slow=26)),
    # recenzja #284 (ustalenie 1): bez pełnej pary EMA słowo okresu nie zdejmuje naruszenia,
    # więc szkic bez EMA (domyślne średnie na świecach 1 h) dalej jest odrzucany
    ("EMA z okresem 50 dni na ETH", dict(E, ema_fast=None, ema_slow=None)),
    ("EMA przez 50 dni na ETH", dict(E, ema_fast=None, ema_slow=None)),
    ("EMA o okresie 90 dni na ETH", dict(E, ema_fast=None, ema_slow=None, period="3m")),
    ("Średnia za 30 dni na ETH", dict(E, ema_fast=None, ema_slow=None, period="1m")),
    ("Średnia za ostatnie 30 dni na ETH", dict(E, ema_fast=None, ema_slow=None, period="1m")),
    ("EMA 12 za 26 dni na ETH", dict(E, ema_fast=12, ema_slow=None)),
    ("EMA przez 12 i 26 dni na ETH", dict(E, ema_fast=None, ema_slow=None)),
)
REVIEW_GOOD: tuple[tuple[str, dict[str, Any]], ...] = (
    ("EMA 9 i 21 na ETH, kapitał 5 tysięcy USDT", dict(E, initial_capital=5000.0)),
    ("Kup i trzymaj ETH, kapitał 2 miliony", dict(H, initial_capital=2e6)),
    ("EMA 9 i 21 na sol", dict(E, asset="SOL")),
    ("EMA 9 i 21 na link", dict(E, asset="LINK")),
    ("EMA 9 i 21 na ETH, stop loss 0,5%", dict(E, stop_loss_pct=0.5)),
    ("EMA 9 i 21 na ETH, stop loss 0,05", dict(E, stop_loss_pct=5.0)),
    ("Kup i trzymaj ETH, 10 000 USDT", dict(H, initial_capital=10_000.0)),
    ("Kup i trzymaj ETH przez 2 lata", dict(H, period="2y")),
    ("Kup i trzymaj ETH od 2024 roku", dict(H)),
    # ta sama liczba jako długość EMA i okres w dniach (recenzja generatora v3, V9)
    ("EMA 50 i 90 na ETH, okres 90 dni", dict(E, ema_fast=50, ema_slow=90)),
    ("EMA 30/90 na ETH. Okres 90 dni", dict(E, ema_fast=30, ema_slow=90)),
    ("Okres 180 dni, EMA 12 i 180 na ETH", dict(E, ema_fast=12, ema_slow=180)),
    # okres w dniach po „przez”, „w ciągu”, „za” w członie z „EMA” (zgłoszenie #284):
    # wcześniej 30 dostawało rolę EMA i żaden szkic nie przechodził
    ("EMA 12/26 na ETH przez 30 dni", dict(E, ema_fast=12, ema_slow=26, period="1m")),
    ("EMA 12/26 na ETH przez ostatnie 90 dni", dict(E, ema_fast=12, ema_slow=26, period="3m")),
    ("EMA 9 i 21 na ETH w ciągu ostatnich 180 dni", dict(E, period="6m")),
    ("EMA 9 i 21 na ETH za ostatnie 365 dni", dict(E, period="1y")),
)


@pytest.mark.parametrize(("sentence", "draft"), REVIEW_BAD)
def test_review_drafts_are_violations(sentence: str, draft: dict[str, Any]) -> None:
    ctx = DraftContext(sentence, SYMBOLS, MATCHER)
    assert check_draft(StrategyDraft.model_validate(draft), ctx), (sentence, draft)


@pytest.mark.parametrize(("sentence", "draft"), REVIEW_GOOD)
def test_review_correct_drafts_pass(sentence: str, draft: dict[str, Any]) -> None:
    ctx = DraftContext(sentence, SYMBOLS, MATCHER)
    assert check_draft(StrategyDraft.model_validate(draft), ctx) == [], sentence


@pytest.mark.parametrize(
    ("sentence", "periods", "other"),
    [
        ("EMA 9 i 21 na ETH", set[str](), False),
        ("ostatnie pół roku", {"6m"}, False),
        ("przez ostatni rok", {"1y"}, False),
        ("przez 3 miesiące", {"3m"}, False),
        ("przez ostatni miesiąc", {"1m"}, False),
        ("okres 2 lata", {"2y"}, False),
        ("trzy lata", {"3y"}, False),
        ("12 miesięcy", {"1y"}, False),
        ("90 dni", {"3m"}, False),
        ("kwartał", {"3m"}, False),
        ("5 lat", set[str](), True),
        ("od 2024 roku", set[str](), True),
        ("na platformie", set[str](), False),  # „lat” w środku słowa to nie okres
    ],
)
def test_period_from_sentence(sentence: str, periods: set[str], other: bool) -> None:
    got = parse_period(sentence)
    assert set(got.periods) == periods
    assert got.other is other


@pytest.mark.parametrize(
    ("sentence", "roles"),
    [
        ("EMA 12/26 na BTC przez 30 dni", ["ema", "ema", "period"]),
        ("EMA 12/26 przez ostatnie 90 dni", ["ema", "ema", "period"]),
        ("EMA 12/26 na ETH w ciągu 90 dni", ["ema", "ema", "period"]),
        # bez słowa okresu tuż przed liczbą „dni” to długość średniej (ADR-0009 (39))
        ("EMA 50 dni na BTC", ["ema"]),
        ("EMA z ostatnich 50 dni na BTC", ["ema"]),
        ("EMA za ostatnie 50 dni na BTC", ["ema"]),
        ("EMA z okresem 50 dni na BTC", ["ema"]),
        ("EMA przez 50 dni na BTC", ["ema"]),
        ("Średnia za 30 dni na ETH", ["ema"]),
        ("EMA 12 za 26 dni na ETH", ["ema", "ema"]),
        ("EMA 20 dni i 50 dni przez 90 dni", ["ema", "ema", "ema"]),
        ("EMA 20 dni i 50 dni na ETH", ["ema", "ema"]),
    ],
)
def test_period_word_before_days_in_ema_clause(sentence: str, roles: list[str]) -> None:
    """Zgłoszenie #284: „przez”, „okres”, „w ciągu”, „za ostatnie” tuż przed liczbą
    z jednostką dni dają okres testu w członie zdania z „EMA” tylko po pełnej parze EMA
    (recenzja `docs/recenzje/generator-okres-przez-dni.md`, ustalenie 1)."""
    assert [n.role for n in parse_numbers(sentence)] == roles


def test_asset_must_be_named_in_sentence() -> None:
    ctx = DraftContext("EMA 12/26 na Ethereum", SYMBOLS, MATCHER)
    base = dict(NONE, declined=False, strategy="ema_cross", ema_fast=12, ema_slow=26)
    assert check_draft(StrategyDraft.model_validate(dict(base, asset="ETH")), ctx) == []
    assert check_draft(StrategyDraft.model_validate(dict(base, asset="BTC")), ctx)
    assert check_draft(StrategyDraft.model_validate(dict(base, asset=None)), ctx)
    pepe = DraftContext("EMA 12/26 na PEPE", SYMBOLS, MATCHER)
    assert check_draft(StrategyDraft.model_validate(dict(base, asset=None)), pepe)
    two = DraftContext("EMA 12/26 na BTC i ETH", SYMBOLS, MATCHER)
    assert check_draft(StrategyDraft.model_validate(dict(base, asset="BTC")), two)


def test_draft_rejects_coercion_and_extra_fields() -> None:
    """Szkic ma ścisłe typy: `true` nie jest liczbą 1, `"12"` nie jest 12, pole spoza
    schematu (np. kod) jest błędem."""
    base = dict(NONE, declined=False, strategy="ema_cross", asset="BTC")
    for bad in (
        dict(base, ema_fast=True),
        dict(base, ema_fast="12"),
        dict(base, ema_fast=12.5),
        dict(base, declined="false"),
        dict(base, kod="import os"),
        dict(base, strategy="rsi"),
        dict(base, period="10y"),
    ):
        try:
            StrategyDraft.model_validate(bad)
        except pydantic.ValidationError:
            continue
        raise AssertionError(bad)
