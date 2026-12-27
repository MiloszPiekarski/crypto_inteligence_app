"""Silnik decyzji i dziennik z odtwarzaniem (Mózg AI, krok M4, bramka G21a, BA2)."""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections.abc import Callable
from dataclasses import fields, replace
from decimal import ROUND_UP, Decimal, localcontext
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from jsonschema import Draft202012Validator

from goatcash.bot_core.api import (
    Approval,
    CoinQuality,
    GuardState,
    LimitBook,
    MarketState,
    OpenPosition,
    OrderCard,
    Reason,
    halt,
)
from goatcash.brain._impl import decision, journal, proven
from goatcash.brain._impl.decision import MAX_HOLD_MS, SURE_REGIME, HoldEvent, NewsHold
from goatcash.brain.api import (
    ALLOWED_REGIMES,
    FAMILIES,
    Assessment,
    Candidate,
    CycleInput,
    DecisionCard,
    JournalError,
    MinuteBars,
    Opportunity,
    Regime,
    decide_cycle,
    describe,
    label_r,
    record,
    replay,
)

D = Decimal
MIN = 60_000
# powody, które ma poruszyć wzorzec decyzji
CODES = {
    "signal_age",
    "levels",
    "price_step",
    "regime",
    "regime_age",
    "regime_unknown",
    "market",
    "news_hold",
    "halt",
    "daily_loss",
    "drawdown",
    "drawdown_half",
    "cooldown",
    "equity_stale",
    "input",
    "btc_move",
    "depeg",
    "exchange",
    "data_age",
    "market_unknown",
    "age",
    "liquidity",
    "volume_quality",
    "universe",
    "coin_open",
    "max_positions",
    "class_half",
    "no_risk",
    "coin_exposure",
    "group_exposure",
    "market_exposure",
    "leverage",
    "open_risk",
    "size",
}
NOW = 20_000 * 86_400_000 + 3_600_000
CONTRACT = Path(__file__).parents[4] / "packages/contracts/decision/decision-card.v1.schema.json"
GOLDEN = Path(__file__).parent / "fixtures" / "decision-golden.json"
CARD_SCHEMA = Draft202012Validator(json.loads(CONTRACT.read_text(encoding="utf-8")))
CALM = MarketState(1_000, D("0.001"), D("1.0002"), exchange_ok=True)
GOOD = CoinQuality(True, D(500_000_000), 3000, volume_credible=True)
BEST = Assessment(lower_r=0.5, agree=20, known=True, similar=5000, healthy=True)
UP = Regime("calm_up", D("0.9"), NOW, "rg")
# limit 100, stop 95, cel 2 R = 110; strata na sztuce 5
OPP = Opportunity(
    exchange="okx",
    market="perp",
    symbol="ETH-USDT",
    family="breakout",
    horizon="1h",
    direction="long",
    decided_ms=NOW - 5_000,
    reference=D(100),
    stop=D(95),
    target_r=D(2),
    max_minutes=750,
    assessment=None,
    model=None,
    std_r=None,
    cost_fraction=D(0),
    beta_btc=D(1),
    group="l1",
    price_step=D("0.01"),
    lot_step=D("0.001"),
    min_notional=D(5),
    quality=GOOD,
)
CYCLE = CycleInput(NOW, UP, CALM, GuardState.start(D(10_000), NOW), LimitBook(), (), (OPP,))


def rated(assessment: Assessment | None, opp: Opportunity = OPP, **kw: Any) -> Opportunity:
    """Okazja z oceną i wersją modelu pasującą do jej setupu."""
    family = kw.get("family", opp.family)
    model = None if assessment is None else f"{family}/{opp.horizon}/limit@t1"
    return replace(opp, assessment=assessment, model=model, **kw)


def one(opp: Opportunity = OPP, **kw: Any) -> DecisionCard:
    out = decide_cycle(replace(CYCLE, opportunities=(opp,), **kw))
    assert len(out.cards) == 1
    return out.cards[0]


def rejected(card: DecisionCard) -> set[str]:
    assert not card.accepted
    assert card.approval is None, "odrzucone przez silnik nie pyta strażnika o zgodę"
    return {r.code for r in card.rejections}


# --- plan i wielkość ----------------------------------------------------------------------


def test_scaled_family_gets_the_first_target_half_way(monkeypatch: pytest.MonkeyPatch) -> None:
    """BA-18; dziś żadna rodzina nie ma takiego planu."""
    assert frozenset() == decision.SCALED_FAMILIES
    monkeypatch.setattr(decision, "SCALED_FAMILIES", frozenset({OPP.family}))
    card = one()
    assert card.accepted
    assert card.order.targets == (105, 110)
    assert "zamyka się połowa" in describe(card)
    short = one(replace(OPP, direction="short", stop=D(105)))
    assert short.order.targets == (95, 90)


def test_plan_and_size_by_hand() -> None:
    card = one()
    order = card.order
    assert (order.entry_low, order.entry_high, order.stop, order.targets) == (100, 100, 95, (110,))
    assert (order.mode, order.klass, card.klass) == ("shadow", "Obserwacja", "Obserwacja")
    assert order.valid_until_ms == NOW + 60 * MIN
    # zgoda o pełnej minucie działa od następnej, a okno zlecenia liczy się od okazji
    assert card.enter_from_ms == NOW + MIN
    late = one(replace(OPP, decided_ms=NOW - 2 * MIN)).enter_from_ms
    assert late == NOW + MIN, "spóźniona zgoda nie wypełnia się w minutach sprzed niej"
    assert order.exchange_stop
    assert (card.order_type, card.max_minutes) == ("limit", 750)
    # 0,5% z 10 000 = 50, połowa bez klasy A = 25, strata na sztuce 5: 5 sztuk
    assert card.approval is not None
    assert (card.approval.qty, card.approval.planned_risk) == (5, 25)


def test_prices_round_away_from_the_entry() -> None:
    opp = replace(OPP, reference=D("100.07"), stop=D("95.03"), price_step=D("0.1"))
    order = one(opp).order  # odległość 5,04, cel 110,15
    assert (order.entry_low, order.stop, order.targets) == (100, 95, (D("110.2"),))
    short = replace(opp, direction="short", stop=D("105.03"))
    order = one(short, regime=Regime("down", D(1), NOW, "rg")).order  # odległość 4,96, cel 90,15
    assert (order.entry_low, order.stop, order.targets) == (D("100.1"), D("105.1"), (D("90.1"),))


def test_uncertain_regime_halves_the_risk_exactly_below_the_threshold() -> None:
    sure = one(regime=Regime("calm_up", SURE_REGIME, NOW, "rg"))
    unsure = one(regime=Regime("calm_up", SURE_REGIME - D("0.0001"), NOW, "rg"))
    assert sure.approval is not None
    assert unsure.approval is not None
    assert (sure.approval.qty, unsure.approval.qty) == (5, D("2.5"))


def test_proven_family_uses_quarter_kelly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1h/limit"}))
    # ¼ × 0,016 / 2² = 0,001 kapitału = 10; klasa B: połowa = 5; strata na sztuce 5: 1 sztuka
    b = one(rated(replace(BEST, lower_r=0.016), std_r=D(2)))
    assert (b.klass, b.order.mode, b.order.risk_fraction) == ("B", "paper", D("0.001"))
    assert b.approval is not None
    assert b.approval.qty == 1
    a = one(rated(BEST, std_r=D(1)))  # Kelly 12,5%, przycięte do 0,5%
    assert (a.klass, a.approval.qty if a.approval else None) == ("A", 10)
    blind = one(rated(BEST, std_r=None))
    assert not blind.accepted, "bez rozrzutu wyników nie ma wielkości pozycji"


@pytest.mark.parametrize("family", FAMILIES)
def test_best_assessment_without_proof_stays_virtual(family: str) -> None:
    if proven.is_proven(family, "1h"):
        pytest.skip("rodzina ma dowód")
    card = one(rated(BEST, family=family, std_r=D(1)))
    assert (card.klass, card.order.klass, card.order.mode) == ("Obserwacja", "Obserwacja", "shadow")
    assert card.class_reasons[0] == proven.NOT_PROVEN


def test_instrument_data_reaches_the_guard() -> None:
    opp = replace(
        OPP,
        cost_fraction=D("0.0016"),
        beta_btc=D("1.7"),
        group="stare",
        lot_step=D("0.1"),
        min_notional=D(7),
        quality=replace(GOOD, listed_days=400),
    )
    order = one(opp).order
    assert (order.cost_fraction, order.beta_btc, order.group) == (D("0.0016"), D("1.7"), "stare")
    assert (order.lot_step, order.min_notional, order.quality) == (D("0.1"), 7, opp.quality)


def test_virtual_risk_follows_the_limits_in_force() -> None:
    book = LimitBook().reduce_risk(NOW - 10)
    assert one(book=book).order.risk_fraction == D("0.0025")
    # poluzowanie zgłoszone przed dobą już obowiązuje, choć księga jest sprzed zmiany
    old = book.request("risk_per_trade", D("0.004"), NOW - 86_400_000)
    assert one(book=old).order.risk_fraction == D("0.0025")
    due = LimitBook().reduce_risk(NOW - 2 * 86_400_000)
    due = due.request("risk_per_trade", D("0.004"), NOW - 86_400_000)
    assert one(book=due).order.risk_fraction == D("0.004")


# --- odrzucenia silnika -------------------------------------------------------------------


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("direction", ["long", "short"])
def test_regime_table(family: str, direction: Any) -> None:
    opp = replace(
        OPP, family=family, direction=direction, stop=D(95 if direction == "long" else 105)
    )
    names: tuple[Any, ...] = ("calm_up", "hot_up", "range", "down", "panic")
    allowed = {n for n in names if one(opp, regime=Regime(n, D(1), NOW, "rg")).accepted}
    assert allowed == ALLOWED_REGIMES[family, direction]
    assert "panic" not in allowed
    assert allowed, "rodzina bez żadnego reżimu nigdy nie zagra"
    assert rejected(one(opp, regime=Regime("panic", D(1), NOW, "rg"))) == {"regime"}


def test_missing_assessment_is_named() -> None:
    assert one().class_reasons == ("brak oceny modelu",)


def test_unknown_regime_is_a_refusal() -> None:
    assert rejected(one(regime=None)) == {"regime_unknown"}


def test_signal_age_exactly_at_the_limit() -> None:
    assert one(replace(OPP, decided_ms=NOW - 3 * MIN)).accepted
    assert one(replace(OPP, decided_ms=NOW)).accepted
    assert rejected(one(replace(OPP, decided_ms=NOW - 3 * MIN - 1))) == {"signal_age"}
    assert rejected(one(replace(OPP, decided_ms=NOW + 1))) == {"signal_age"}


def test_stop_on_the_wrong_side_or_equal_after_rounding() -> None:
    assert rejected(one(replace(OPP, stop=D(105)))) == {"levels"}
    # 100,07 i 100,04 przy kroku 0,1 dają ten sam poziom
    tight = replace(OPP, reference=D("100.07"), stop=D("100.04"), price_step=D("0.1"))
    assert rejected(one(tight)) == {"levels"}
    short = replace(tight, direction="short", reference=D("100.04"), stop=D("100.07"))
    assert rejected(one(short, regime=Regime("down", D(1), NOW, "rg"))) == {"levels"}


@pytest.mark.parametrize(
    "bad",
    [
        {"family": "wrozka"},
        {"direction": "up"},
        {"reference": D("NaN")},
        {"stop": D(0)},
        {"target_r": D(-1)},
        {"price_step": D(0)},
        {"max_minutes": 0},
        {"max_minutes": 2.5},
        {"market": "opcje"},
        {"horizon": "4h"},
        {"reference": 100.0},
        {"reference": D("1e999999")},
        {"stop": D("1e-16")},
        {"std_r": D("NaN")},
        {"std_r": D(0)},
        {"std_r": 1.0},
        {"assessment": BEST},  # ocena bez wersji modelu
        {"model": "breakout/1h/limit@t1"},  # wersja bez oceny
        {"assessment": BEST, "model": "breakout/1m/limit@t1"},
        {"assessment": BEST, "model": "carry/1h/limit@t1"},
        {"assessment": BEST, "model": "breakout/1h/market@t1"},
        {"assessment": BEST, "model": "breakout/1h/limit@"},
        *(
            {"assessment": replace(BEST, **{k: v}), "model": "breakout/1h/limit@t1"}
            for k, v in [
                ("lower_r", float("nan")),
                ("lower_r", 0),
                ("agree", 21),
                ("agree", -1),
                ("agree", float("nan")),
                ("known", "nie"),
                ("similar", float("nan")),
                ("similar", -1),
                ("similar", 200.5),
                ("healthy", "nie"),
                ("hit_rate", float("inf")),
                ("hit_rate", 1.01),
                ("hit_rate", 1),
            ]
        ),
    ],
)
def test_broken_opportunity_cannot_be_built(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        replace(OPP, **bad)


@pytest.mark.parametrize("confidence", [D("NaN"), D(-1), D("1.01"), D(90), 0.9, None])
def test_broken_regime_cannot_be_built(confidence: Any) -> None:
    with pytest.raises(ValueError, match="dopasowanie reżimu"):
        Regime("range", confidence, NOW, "rg")
    name: Any = "hossa"
    with pytest.raises(ValueError, match="nieznany reżim"):
        Regime(name, D(1), NOW, "rg")


def test_regime_age_exactly_at_the_limit() -> None:
    """Zatrzymany detektor nie może przepuszczać okazji bez końca."""
    for age in (0, 120 * MIN):
        assert one(regime=replace(UP, known_ms=NOW - age)).accepted
    for known in (NOW - 120 * MIN - 1, NOW + 1):
        assert rejected(one(regime=replace(UP, known_ms=known))) == {"regime_age"}


def test_spot_has_no_short_and_no_funding() -> None:
    spot = replace(OPP, market="spot")
    assert one(spot).accepted
    down = Regime("down", D(1), NOW, "rg")
    short = replace(spot, direction="short", stop=D(105))
    assert rejected(one(short, regime=down)) == {"market"}
    assert one(replace(short, market="perp"), regime=down).accepted
    assert rejected(one(replace(spot, family="carry"))) == {"market"}


def test_coarse_price_step_must_not_change_the_plan() -> None:
    # krok 0,35: ryzyko 1,00 → 1,05 (równo 5%), cel 107 → 107,1, czyli dalej 7 R
    edge = replace(OPP, stop=D(99), target_r=D(7), price_step=D("0.35"))
    assert (one(edge).order.entry_low, one(edge).order.stop) == (D("99.75"), D("98.70"))
    assert one(edge).accepted
    # ryzyko 0,96 → 1,05 (9% więcej), zysk 7,3 → 7 R mieści się w 5%
    risk = replace(edge, stop=D("99.04"), target_r=D("7.3"))
    order = one(risk).order
    assert (order.entry_low, order.stop, order.targets) == (
        D("99.75"),
        D("98.70"),
        (D("107.10"),),
    )
    assert rejected(one(risk)) == {"price_step"}
    # ryzyko bez zmian (1,0), zysk 0,51 R → 0,6 R
    reward = replace(OPP, stop=D(99), target_r=D("0.51"), price_step=D("0.1"))
    assert rejected(one(reward)) == {"price_step"}


def test_entry_window_is_the_same_as_in_the_laboratory() -> None:
    """60 pełnych minut od pierwszej minuty po decyzji i opóźnieniu 0,5 s (`label_r`)."""
    ts = np.arange(NOW - 5 * MIN, NOW + 70 * MIN, MIN, dtype=np.int64)
    flat = np.full(len(ts), 100.0)
    for shift in (0, 1, 499, 500, 501, 5_000, 59_499, 59_500, 59_501, 59_999):
        decided = NOW - 2 * MIN + shift
        card = one(replace(OPP, decided_ms=decided), now_ms=decided)
        filled: list[int] = []
        for i in range(len(ts)):  # cena przechodzi przez limit tylko w minucie i
            low = flat.copy()
            low[i] = 99.0
            bars = MinuteBars(ts, flat, flat, low, flat)
            cand = Candidate("breakout", "long", decided, 100.0, 95.0, 2.0, 3)
            label = label_r(bars, cand, entry_mode="limit")
            if label.reason not in {"unfilled", "unknown"}:
                filled.append(int(ts[i]))
        assert filled[0] == card.enter_from_ms
        assert filled[-1] + MIN == card.order.valid_until_ms
        assert len(filled) == 60


def test_uncertain_regime_halves_proven_classes_too(monkeypatch: pytest.MonkeyPatch) -> None:
    """¼ Kelly jest dużo większe od limitu, więc połowa liczona przed limitem by zniknęła."""
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1h/limit"}))
    unsure = Regime("calm_up", SURE_REGIME - D("0.0001"), NOW, "rg")
    for lower, full in ((0.5, D(10)), (0.1, D(5))):  # klasa A i B
        opp = rated(replace(BEST, lower_r=lower), std_r=D(1))
        sizes = [
            c.approval.qty for c in (one(opp), one(opp, regime=unsure)) if c.approval is not None
        ]
        assert sizes == [full, full / 2]


def test_handmade_card_cannot_claim_a_class(monkeypatch: pytest.MonkeyPatch) -> None:
    card = one()
    real = replace(card.order, klass="A", mode="paper")
    with pytest.raises(ValueError, match="bez dowodu"):
        replace(card, klass="A", order=real)
    with pytest.raises(ValueError, match="klasa karty"):
        replace(card, order=real)
    with pytest.raises(ValueError, match="tryb"):
        replace(card, order=replace(card.order, mode="paper"))
    with pytest.raises(ValueError, match="albo powody"):
        replace(card, approval=None)
    with pytest.raises(ValueError, match="albo powody"):
        replace(card, rejections=one(regime=None).rejections)
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1m/limit"}))
    with pytest.raises(ValueError, match="bez dowodu"):  # dowód dla innego horyzontu
        replace(card, klass="A", order=real)
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1h/limit"}))
    with pytest.raises(ValueError, match="tryb"):
        replace(card, klass="A", order=replace(real, mode="shadow"))


def test_same_setup_twice_gives_one_position() -> None:
    """Świece 1 min i 1 h albo dwie giełdy zgłaszają to samo: jedna pozycja, druga z powodem."""
    twins = (OPP, OPP, replace(OPP, horizon="1m", max_minutes=60), replace(OPP, exchange="bybit"))
    out = decide_cycle(replace(CYCLE, opportunities=twins))
    assert [c.accepted for c in out.cards] == [True, False, False, False]
    for card in out.cards[1:]:
        assert card.approval is not None
        assert {r.code for r in card.approval.vetoes} == {"coin_open"}
    assert decide_cycle(replace(CYCLE, opportunities=twins[::-1])) == out


# --- wybór najlepszych i portfel w cyklu --------------------------------------------------


def _many(lowers: dict[str, float | None]) -> tuple[Opportunity, ...]:
    return tuple(
        replace(
            OPP,
            symbol=f"{coin}-USDT",
            group=coin.lower(),
            assessment=None if low is None else replace(BEST, lower_r=low),
            model=None if low is None else "breakout/1h/limit@t1",
        )
        for coin, low in lowers.items()
    )


def test_best_opportunities_take_the_free_places() -> None:
    lowers = {"AAA": -0.3, "BBB": 0.2, "CCC": None, "DDD": 0.1, "EEE": 0.4, "FFF": 0.0, "GGG": 0.3}
    out = decide_cycle(replace(CYCLE, opportunities=_many(lowers)))
    assert [c.order.symbol[:3] for c in out.cards] == [
        "EEE",
        "GGG",
        "BBB",
        "DDD",
        "FFF",
        "AAA",
        "CCC",
    ]
    assert [c.accepted for c in out.cards] == [True] * 5 + [False] * 2
    last = out.cards[5].approval
    assert last is not None
    assert "max_positions" in {r.code for r in last.vetoes}
    assert out.idle == ()


def test_proven_class_goes_before_a_higher_number(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1h/limit"}))
    shadow = rated(replace(BEST, lower_r=9.0), symbol="AAA-USDT", family="squeeze")
    real = rated(replace(BEST, lower_r=0.2), symbol="ZZZ-USDT", std_r=D(1))
    out = decide_cycle(replace(CYCLE, opportunities=(shadow, real)))
    assert [c.klass for c in out.cards] == ["A", "Obserwacja"]


def test_second_family_on_the_same_coin_is_refused() -> None:
    out = decide_cycle(replace(CYCLE, opportunities=(OPP, replace(OPP, family="squeeze"))))
    first, second = out.cards
    assert first.accepted
    assert second.approval is not None
    assert {r.code for r in second.approval.vetoes} == {"coin_open"}


def test_quiet_cycle_says_why_and_still_remembers_a_crash() -> None:
    crash = replace(CALM, btc_move_15m=D("-0.08"))
    out = decide_cycle(replace(CYCLE, opportunities=(), market=crash))
    assert [r.code for r in out.idle] == ["btc_move", "no_opportunity"]
    assert out.guard.anomaly_until_ms > NOW
    later = replace(
        CYCLE, now_ms=NOW + MIN, guard=out.guard, opportunities=(replace(OPP, decided_ms=NOW),)
    )
    after = decide_cycle(later)
    assert after.cards[0].approval is not None
    assert {r.code for r in after.cards[0].approval.vetoes} == {"cooldown"}
    assert [r.code for r in after.idle] == ["all_rejected"]


def test_quiet_cycle_says_that_the_portfolio_stands() -> None:
    def codes(guard: GuardState) -> list[str]:
        out = decide_cycle(replace(CYCLE, opportunities=(), guard=guard))
        return [r.code for r in out.idle]

    guard = CYCLE.guard
    assert codes(guard) == ["no_opportunity"]
    assert codes(halt(guard, "stop", "owner", NOW, flatten=False)) == ["halt", "no_opportunity"]
    assert codes(replace(guard, observation=True)) == ["drawdown", "no_opportunity"]
    assert codes(replace(guard, daily_tripped=True)) == ["daily_loss", "no_opportunity"]


def test_daily_loss_found_in_the_cycle_is_kept() -> None:
    guard = replace(CYCLE.guard, equity=D(9_800))  # równo 2%
    out = decide_cycle(replace(CYCLE, guard=guard))
    assert out.guard.daily_tripped
    assert out.cards[0].approval is not None
    assert {r.code for r in out.cards[0].approval.vetoes} == {"daily_loss"}
    assert "Powód odmowy: dzienny limit straty" in describe(out.cards[0])


def test_owner_halt_blocks_everything() -> None:
    stopped = halt(CYCLE.guard, "stop", "owner", NOW, flatten=False)
    card = one(guard=stopped)
    assert card.approval is not None
    assert {r.code for r in card.approval.vetoes} == {"halt"}


# --- tekst karty --------------------------------------------------------------------------


def test_virtual_card_word_by_word() -> None:
    unsure = Regime("calm_up", D("0.899"), NOW, "rg")
    assert describe(one(rated(BEST), regime=unsure)).splitlines() == [
        "ETH-USDT: ruch w górę · wirtualne, bez dowodu przewagi",
        "Powód zgłoszenia: wybicie z zakresu, rynek: spokojny wzrost (niepewny)",
        "Plan: wejście 100 (limit ważny 60 min), stop 95, cel 110, najdłużej 12 h 30 min",
        "Strażnik: zgoda, ilość 2,5, strata przy stopie 12,50",
        "Limit ryzyka o połowę niższy, bo stan rynku jest niepewny",
        "Zmniejszone: bez klasy A: połowa pozycji",
        "Klasa: rodzina bez dowodu przewagi (część ekonomiczna G20c)",
    ]


def test_refused_card_says_so_in_the_first_line(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = describe(one(regime=None)).splitlines()
    assert lines[0] == "ETH-USDT: BEZ TRANSAKCJI, ruch w górę · wirtualne, bez dowodu przewagi"
    assert "rynek: nieznany" in lines[1]
    assert lines[3:] == ["Powód odmowy: reżim rynku nieznany", "Klasa: brak oceny modelu"]
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1h/limit"}))
    text = describe(one(rated(BEST, std_r=D(1)), regime=Regime("panic", D(1), NOW, "rg")))
    assert text.startswith("ETH-USDT: BEZ TRANSAKCJI, ruch w górę · klasa A\n")
    assert not re.search(r"kup|sprzeda", text, re.IGNORECASE)


def test_card_text_ignores_decimal_settings() -> None:
    opp = replace(OPP, reference=D("64123.45"), stop=D("61000.12"))
    text = describe(one(opp))
    assert "wejście 64123,45 " in text
    with localcontext(prec=4, rounding=ROUND_UP):
        assert describe(one(opp)) == text


def test_proven_card_says_the_side(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1h/limit"}))
    text = describe(one(rated(BEST, std_r=D(1))))
    assert text.startswith("ETH-USDT: KUPNO (long) · klasa A\n")
    short = rated(BEST, std_r=D(1), direction="short", stop=D(105))
    text = describe(one(short, regime=Regime("down", D(1), NOW, "rg")))
    assert text.startswith("ETH-USDT: SPRZEDAŻ (short) · klasa A\n")


# --- wstrzymanie coina po newsie -------------------------------------------------------------


def test_hold_blocks_only_its_coin_and_only_in_its_time() -> None:
    btc = replace(OPP, symbol="BTC-USDT")
    for start, end, blocked in (
        (NOW, NOW + 1, True),
        (NOW - MAX_HOLD_MS + 1, NOW + 1, True),
        (NOW + 1, NOW + 2, False),  # jeszcze się nie zaczęło
        (NOW - 5, NOW, False),  # właśnie się skończyło
    ):
        hold = NewsHold("ETH-USDT", "hack", start, end)
        cards = decide_cycle(replace(CYCLE, opportunities=(OPP, btc), holds=(hold,))).cards
        assert {c.order.symbol: c.accepted for c in cards} == {
            "ETH-USDT": not blocked,
            "BTC-USDT": True,
        }
        held = next(c for c in cards if c.order.symbol == "ETH-USDT")
        assert [r.text for r in held.rejections] == (
            ["coin wstrzymany po newsie: włamanie"] if blocked else []
        )


def test_hold_has_hard_limits() -> None:
    """Tytuł newsa może być fałszywy, więc granic nie przekroczy żaden autor wstrzymania."""
    NewsHold("ETH-USDT", "hack", NOW, NOW + MAX_HOLD_MS)
    for until in (NOW, NOW - 1, NOW + MAX_HOLD_MS + 1):
        with pytest.raises(ValueError, match="6 h"):
            NewsHold("ETH-USDT", "hack", NOW, until)
    holds = tuple(NewsHold(f"C{i}-USDT", "hack", NOW, NOW + 1) for i in range(6))
    assert replace(CYCLE, holds=holds[:5]).holds == holds[:5]
    for bad in (holds, (holds[0], holds[0])):
        with pytest.raises(ValueError, match="najwyżej 5"):
            replace(CYCLE, holds=bad)


# --- losowe cykle -------------------------------------------------------------------------

money = st.decimals(D("0.01"), D(50_000), places=2, allow_nan=False)
assessments = st.none() | st.builds(
    Assessment,
    lower_r=st.floats(-2, 2),
    agree=st.integers(0, 20),
    known=st.booleans(),
    similar=st.integers(0, 1000),
    healthy=st.booleans(),
    hit_rate=st.none() | st.floats(0, 1),
)


@st.composite
def cycles(draw: st.DrawFn) -> CycleInput:
    keys = draw(
        st.lists(
            st.tuples(
                st.sampled_from(["BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "LTC", "TRX"]),
                st.sampled_from(FAMILIES),
            ),
            max_size=10,
            unique=True,
        )
    )
    opps: list[Opportunity] = []
    for coin, family in keys:
        price = draw(money)
        long = draw(st.booleans())
        gap = draw(st.decimals(D("0.001"), D("0.3"), places=3))
        opps.append(
            rated(
                draw(assessments),
                symbol=f"{coin}-USDT",
                family=family,
                market=draw(st.sampled_from(["perp", "perp", "spot"])),
                direction="long" if long else "short",
                decided_ms=NOW - draw(st.integers(0, 4 * MIN)),
                reference=price,
                stop=price * (1 - gap if long else 1 + gap),
                target_r=draw(st.decimals(D("0.2"), D(4), places=2)),
                std_r=draw(st.none() | st.decimals(D("0.1"), D(5), places=2)),
                cost_fraction=draw(st.sampled_from([D(0), D("0.0016")])),
                price_step=draw(st.sampled_from([D("0.01"), D("0.1"), D("0.0001")])),
                group=draw(st.sampled_from([None, "l1", "stare"])),
            )
        )
    held = draw(st.lists(st.sampled_from(["UNI", "AVAX", "NEAR"]), max_size=3, unique=True))
    guard = GuardState.start(D(10_000), NOW)
    if draw(st.booleans()):
        guard = replace(guard, equity=draw(st.decimals(D(8_400), D(10_000), places=2)))
    names: Any = st.sampled_from(["calm_up", "hot_up", "range", "down", "panic"])
    sure = st.decimals(D(0), D(1), places=3)
    return CycleInput(
        now_ms=NOW,
        regime=draw(st.none() | st.builds(Regime, names, sure, st.just(NOW), st.just("rg"))),
        market=replace(
            CALM,
            btc_move_15m=draw(st.sampled_from([D(0), D("0.05"), D("-0.051"), None])),
            data_age_ms=draw(st.sampled_from([0, 30_000, 30_001])),
        ),
        guard=guard,
        book=draw(st.sampled_from([LimitBook(), LimitBook().reduce_risk(NOW)])),
        positions=tuple(
            OpenPosition(f"{c}-USDT", "long", D(500), D(20), D("1.2"), "l1") for c in held
        ),
        opportunities=tuple(opps),
        holds=tuple(
            NewsHold(f"{c}-USDT", "hack", NOW - 1, NOW + 1)
            for c in draw(st.lists(st.sampled_from(["BTC", "ETH", "SOL"]), max_size=2, unique=True))
        ),
    )


@settings(max_examples=400, deadline=None)
@given(cycles(), st.randoms(use_true_random=False))
def test_random_cycles(cycle: CycleInput, rng: Any) -> None:
    entry = record(cycle)
    out = entry.output
    # odtworzenie daje te same karty, a wynik nie zależy od kolejności skanerów ani od
    # ustawień dziesiętnych wywołującego
    assert replay(entry.text) == out
    shuffled = list(cycle.opportunities)
    rng.shuffle(shuffled)
    with localcontext(prec=9, rounding=ROUND_UP):
        assert decide_cycle(replace(cycle, opportunities=tuple(shuffled))) == out
    assert [e for c in out.cards for e in contract_errors(journal.encode(c))] == []
    # każda okazja ma kartę, a każda karta zgodę albo powód
    assert len(out.cards) == len(cycle.opportunities)
    for card in out.cards:
        if card.approval is None:
            assert card.rejections
        else:
            assert not card.rejections
            assert card.approval.approved or card.approval.vetoes
        assert (card.klass, card.order.mode) == ("Obserwacja", "shadow")
        assert describe(card)
    # wstrzymanie działa dokładnie tak, jakby skaner nie zgłosił tych okazji: nie dodaje zgód,
    # nie zmienia limitów ani pozostałych kart
    names = {h.symbol for h in cycle.holds}
    rest = tuple(o for o in cycle.opportunities if o.symbol not in names)
    without = decide_cycle(replace(cycle, opportunities=rest, holds=()))
    assert [c for c in out.cards if c.order.symbol not in names] == list(without.cards)
    assert out.guard == without.guard
    assert not any(c.accepted for c in out.cards if c.order.symbol in names)
    taken = [c for c in out.cards if c.accepted]
    assert bool(out.idle) is not bool(taken)
    # niezależne przeliczenie limitów całego portfela po cyklu
    limits = cycle.book.active
    equity = cycle.guard.equity
    risk = sum((c.approval.planned_risk for c in taken if c.approval), D(0))
    notional = sum((c.approval.notional for c in taken if c.approval), D(0))
    if taken:
        assert len(taken) + len(cycle.positions) <= limits.max_positions
        assert risk + 20 * len(cycle.positions) <= limits.open_risk * equity
        assert notional + 500 * len(cycle.positions) <= limits.leverage * equity
        assert cycle.regime is not None
        assert cycle.market.btc_move_15m is not None
        assert abs(cycle.market.btc_move_15m) <= D("0.05")
        assert cycle.market.data_age_ms is not None
        assert cycle.market.data_age_ms <= 30_000


# --- dziennik -----------------------------------------------------------------------------


def _reseal(doc: dict[str, Any]) -> str:
    """Wpis zmieniony razem z sumą: tak zrobiłby ktoś, kto zna format."""
    doc.pop("digest", None)

    def canon(v: Any) -> str:
        return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    return canon({**doc, "digest": hashlib.sha256(canon(doc).encode()).hexdigest()})


def _doc() -> dict[str, Any]:
    return json.loads(record(CYCLE).text)


def test_changed_entry_is_detected() -> None:
    text = record(CYCLE).text
    with pytest.raises(JournalError, match="suma"):
        replay(text.replace('"10000"', '"20000"', 1))
    doc = _doc()
    doc["output"]["cards"][0]["approval"]["qty"] = "50"
    with pytest.raises(JournalError, match="różnią się"):
        replay(_reseal(doc))


def test_forged_class_without_proof_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Druga kontrola, niezależna od karty: karta powstała, gdy rodzina była na liście."""
    with monkeypatch.context() as m:
        m.setattr(proven, "PROVEN_FAMILIES", frozenset({"breakout/1h/limit"}))
        forged = decide_cycle(replace(CYCLE, opportunities=(rated(BEST, std_r=D(1)),)))
    assert forged.cards[0].klass == "A"
    monkeypatch.setattr(journal, "decide_cycle", lambda _cycle: forged)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    with pytest.raises(JournalError, match="bez dowodu"):
        record(CYCLE)


NOT_NUMBERS = [D("NaN"), D("Infinity"), D("-Infinity")]


@pytest.mark.parametrize("value", NOT_NUMBERS)
@pytest.mark.parametrize(
    ("part", "name"),
    [
        ("market", "btc_move_15m"),
        ("market", "stablecoin_price"),
        ("guard", "equity"),
        ("guard", "peak"),
        ("opportunity", "cost_fraction"),
        ("opportunity", "beta_btc"),
        ("opportunity", "lot_step"),
        ("quality", "volume_24h_usd"),
    ],
)
def test_refusal_for_bad_data_can_be_replayed(part: str, name: str, value: Decimal) -> None:
    cycle = CYCLE
    if part == "market":
        cycle = replace(cycle, market=replace(CALM, **{name: value}))
    elif part == "guard":
        cycle = replace(cycle, guard=replace(CYCLE.guard, **{name: value}))
    elif part == "opportunity":
        cycle = replace(cycle, opportunities=(replace(OPP, **{name: value}),))
    else:
        bad = replace(OPP, quality=replace(GOOD, **{name: value}))
        cycle = replace(cycle, opportunities=(bad,))
    entry = record(cycle)
    card = entry.output.cards[0]
    assert not card.accepted
    assert card.approval is not None
    assert card.approval.vetoes
    assert repr(replay(entry.text)) == repr(entry.output)  # NaN ≠ NaN, więc porównanie zapisu


@pytest.mark.parametrize(
    "cycle",
    [
        replace(CYCLE, market=replace(CALM, btc_move_15m=0.01)),  # type: ignore[arg-type]
        replace(CYCLE, market=replace(CALM, data_age_ms=1.5)),  # type: ignore[arg-type]
        replace(CYCLE, market=replace(CALM, btc_move_15m=D("sNaN"))),
        replace(CYCLE, now_ms=float(NOW)),  # type: ignore[arg-type]
        replace(CYCLE, opportunities=[OPP]),  # type: ignore[arg-type]
        replace(CYCLE, guard=halt(CYCLE.guard, "\ud800", "owner", NOW, flatten=False)),
    ],
)
def test_input_that_cannot_be_replayed_is_refused_before_the_decision(
    cycle: CycleInput, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(journal, "decide_cycle", lambda _cycle: pytest.fail("policzone"))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    with pytest.raises(JournalError):
        record(cycle)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("exchange", None),
        ("symbol", 7),
        ("decided_ms", float(NOW)),
        ("cost_fraction", 0.0016),
        ("beta_btc", 1),
        ("lot_step", 0.001),
        ("min_notional", None),
        ("quality", None),
        ("group", 5),
    ],
)
def test_wrong_type_refuses_the_opportunity_not_the_cycle(field: str, value: object) -> None:
    change: dict[str, Any] = {field: value}
    with pytest.raises(ValueError, match=f"zły typ pól: {field}"):
        replace(OPP, **change)


@pytest.mark.parametrize("match", ["0.9999", "0.55"])
@pytest.mark.parametrize("best", [BEST, None])
def test_card_has_no_other_number_called_certainty(match: str, best: Assessment | None) -> None:
    """ADR-0012, W1: jedyna „pewność” na karcie to pewność przewagi."""
    text = describe(one(rated(best), regime=Regime("calm_up", D(match), NOW, "rg")))
    market = next(line for line in text.splitlines() if "rynek:" in line)
    assert "%" not in market
    assert "pewność" not in market
    assert ("niepewny" in market) is (match == "0.55")


BROKEN: list[tuple[Callable[[dict[str, Any]], object], str]] = [
    (lambda d: d.update(schema="inny"), "schemat"),
    (lambda d: d.update(engine="be-0-abc"), "innej wersji"),
    (lambda d: d["input"].pop("regime"), "inne pola"),
    (lambda d: d["input"].update(extra=1), "inne pola"),
    (lambda d: d["input"].update(now_ms="1"), "zły typ"),
    (lambda d: d["input"].update(now_ms=True), "zły typ"),
    (lambda d: d["input"]["guard"].update(equity=10000), "napisem"),
    (lambda d: d["input"]["guard"].update(equity="nan"), "niekanonicznym"),
    (lambda d: d["input"]["guard"].update(equity="sNaN"), "niekanonicznym"),
    (lambda d: d["input"]["guard"].update(equity="NaN"), "różnią się"),
    (lambda d: d["input"]["guard"].update(equity=" 1"), "niekanonicznym"),
    (lambda d: d["input"]["guard"].update(equity="x"), "nie jest liczba"),
    (lambda d: d["input"]["regime"].update(name="hossa"), "spoza zbioru"),
    (lambda d: d["input"].update(positions={}), "lista"),
    (lambda d: d["input"]["book"]["active"].update(leverage="50"), "poza zakresem"),
    (
        lambda d: d["input"]["book"].update(
            pending=[{"name": "cud", "value": "1", "effective_ms": 0}]
        ),
        "nie da się odczytać",
    ),
    (
        lambda d: d["input"]["book"].update(
            pending=[{"name": "leverage", "value": "100", "effective_ms": 0}]
        ),
        r"\w",
    ),
]


@pytest.mark.parametrize(("change", "message"), BROKEN)
def test_broken_entry_is_refused(change: Any, message: str) -> None:
    doc = _doc()
    change(doc)
    with pytest.raises(JournalError, match=message):
        replay(_reseal(doc))


@pytest.mark.parametrize(
    "text", ["", "[]", "{", "null", '{"schema":"brain-decision-1"}', "[" * 100_000]
)
def test_garbage_is_a_journal_error(text: str) -> None:
    with pytest.raises(JournalError):
        replay(text)


GUARD = CYCLE.guard
HELD: tuple[tuple[str, HoldEvent], ...] = (("BTC", "hack"), ("ETH", "outage"), ("SOL", "delisting"))
# rzadkie sytuacje, po jednej na co drugi cykl wzorcowy: reszta cyklu jest zwyczajna
ODD: list[dict[str, Any]] = [
    {"regime": None},
    {"regime": Regime("panic", D("0.9"), NOW, "rg")},
    {"regime": Regime("range", D("0.5"), NOW, "rg")},
    {"regime": replace(UP, known_ms=NOW - 7_200_001)},
    {"market": replace(CALM, btc_move_15m=D("-0.06"))},
    {"market": replace(CALM, stablecoin_price=D("0.98"))},
    {"market": replace(CALM, data_age_ms=30_001)},
    {"market": replace(CALM, exchange_ok=False)},
    {"market": replace(CALM, exchange_ok=None)},
    {"guard": replace(GUARD, equity=D(9_800))},
    {"guard": replace(GUARD, equity=D(9_000), day_start=D(9_050))},
    {"guard": replace(GUARD, equity=D(9_000), day_start=D(9_050))},
    {"guard": replace(GUARD, equity=D(8_500), day_start=D(8_550))},
    {"guard": replace(GUARD, anomaly_until_ms=NOW + 1)},
    {"guard": replace(GUARD, observation=True)},
    {"guard": replace(GUARD, daily_tripped=True)},
    {"guard": replace(GUARD, equity_at_ms=NOW - 300_001)},
    {"guard": halt(GUARD, "stop", "owner", NOW, flatten=False)},
    {"guard": replace(GUARD, peak=D("NaN"))},
    {"book": LimitBook().reduce_risk(NOW)},
    {"book": LimitBook().reduce_risk(NOW)},
    {"holds": tuple(NewsHold(f"{coin}-USDT", event, NOW - 1, NOW + 1) for coin, event in HELD)},
    {  # ceny odjechały: shorty ponad 100% kapitału, więc dźwignia wiąże przed ekspozycją
        "positions": (
            OpenPosition("UNI-USDT", "long", D(7_500), D(20), D(1), "inne"),
            OpenPosition("NEAR-USDT", "short", D(12_000), D(20), D(1), "inne"),
        )
    },
]


def _seeded_cycle(seed: int) -> CycleInput:
    """Cykl wzorcowy: razem mają ruszyć każdą regułę silnika i strażnika, także rzadkie."""
    rng = random.Random(seed)
    names: tuple[Any, ...] = ("calm_up", "range", "down", "hot_up")
    name = rng.choice(names)
    opps: list[Opportunity] = []
    for coin in rng.sample(["BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "LTC", "TRX"], 7):
        price = D(rng.randint(1_000, 9_000_000)) / 100
        fitting = [k for k, v in ALLOWED_REGIMES.items() if name in v or rng.random() < 0.1]
        family, direction = rng.choice(fitting)
        long = direction == "long"
        gap = D(rng.choice([5, 10, 30, 100, 200])) / 1000
        opps.append(
            rated(
                replace(
                    BEST,
                    lower_r=rng.randint(-10, 50) / 100,
                    agree=rng.randint(13, 20),
                    similar=rng.choice([50, 150, 5000, 5000]),
                ),
                symbol=f"{coin}-USDT",
                family=family,
                market=rng.choice(["perp"] * 9 + ["spot"]),
                direction=direction,
                decided_ms=NOW - rng.randint(0, 185_000),
                reference=price,
                stop=price * (1 - gap if long else 1 + gap),
                target_r=D(rng.randint(5, 40)) / 10,
                std_r=rng.choice([None, D(1), D("2.5"), D(9)]),
                price_step=rng.choice([D("0.01")] * 12 + [price / 40, price * 2]),
                cost_fraction=rng.choice([D("0.0016"), D("0.001")]),
                beta_btc=D(rng.randint(2, 25)) / 10,
                group=rng.choice([None, "l1", "stare", coin.lower()]),
                quality=rng.choice(
                    [GOOD] * 12
                    + [
                        replace(GOOD, listed_days=100),
                        replace(GOOD, volume_24h_usd=D(1)),
                        replace(GOOD, volume_credible=None),
                        replace(GOOD, in_universe=False),
                    ]
                ),
            )
        )
    held = rng.sample(["UNI", "AVAX", "BTC", "NEAR"], rng.randint(0, 4))
    usual = CycleInput(
        now_ms=NOW,
        regime=Regime(name, D(rng.randint(55, 100)) / 100, NOW, "rg"),
        market=CALM,
        guard=GUARD,
        book=LimitBook(),
        positions=tuple(
            OpenPosition(
                f"{c}-USDT",
                rng.choice(["long", "short"]),
                D(rng.choice([900, 3_000, 6_000])),
                D(rng.choice([20, 100])),
                D("1.6"),
                rng.choice(["l1", "inne"]),
            )
            for c in held
        ),
        opportunities=tuple(opps),
    )
    if seed % 5 == 0:  # minuta bez okazji: po kolei w każdym rzadkim stanie
        return replace(replace(usual, **ODD[seed // 5 % len(ODD)]), opportunities=())
    return replace(usual, **rng.choice(ODD)) if rng.random() < 0.5 else usual


def _digest(seed: int) -> tuple[str, Any]:
    """Suma decyzji i kart bez wejścia: pada dopiero, gdy zmienia się wynik."""
    output = decide_cycle(_seeded_cycle(seed))
    text = json.dumps(journal.encode(output), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16], output


def test_golden_decisions_need_a_new_engine_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """Zmiana reguł silnika albo strażnika bez nowej wersji psuje odtwarzanie starych wpisów.
    Gdy ten test pada po celowej zmianie: zapisz sumy od nowa i wpisz ich odcisk w
    `journal.RULES`; zmienia się wtedy `engine_id`, więc starych wpisów nie liczy nowy silnik.
    Druga lista liczy te same cykle z podstawionym dowodem, żeby objąć klasy A i B."""
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    engine = journal.engine_id()
    virtual = [_digest(seed) for seed in range(200)]
    every = frozenset(proven.setup_key(f, h) for f in FAMILIES for h in proven.HORIZONS)
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", every)
    paper = [_digest(seed) for seed in range(200)]
    # wzorzec ma mieć i zgody, i odmowy z każdego powodu, który da się tu wywołać
    codes = {
        r.code
        for _, out in virtual + paper
        for c in out.cards
        for r in (*c.rejections, *(c.approval.vetoes + c.approval.trims if c.approval else ()))
    }
    assert codes >= CODES, CODES - codes
    idle = {r.code for _, out in virtual if not out.cards for r in out.idle}
    assert idle == {
        "no_opportunity",
        "halt",
        "drawdown",
        "daily_loss",
        "btc_move",
        "depeg",
        "exchange",
    }
    klasses = {c.klass for _, out in paper for c in out.cards if c.accepted}
    assert klasses == {"A", "B", "Obserwacja"}
    sums = json.dumps([[d for d, _ in virtual], [d for d, _ in paper]])
    assert hashlib.sha256(sums.encode()).hexdigest()[:12] == journal.RULES
    assert golden == {
        "engine": engine,
        "virtual": [d for d, _ in virtual],
        "paper": [d for d, _ in paper],
    }


# --- kontrakt karty (JSON dla bota) ---------------------------------------------------------


def contract_errors(card: dict[str, Any]) -> list[str]:
    found: Any = CARD_SCHEMA.iter_errors(card)  # pyright: ignore[reportUnknownMemberType]
    return [f"{e.json_path}: {e.message}" for e in found]


def _stored(cards: Any) -> list[dict[str, Any]]:
    """Karty tak, jak czyta je bot: z tekstu dziennika."""
    return json.loads(journal.canonical([journal.encode(c) for c in cards]))


def test_every_golden_card_fits_the_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    cards = [c for seed in range(200) for c in _digest(seed)[1].cards]
    every = frozenset(proven.setup_key(f, h) for f in FAMILIES for h in proven.HORIZONS)
    monkeypatch.setattr(proven, "PROVEN_FAMILIES", every)
    cards += [c for seed in range(200) for c in _digest(seed)[1].cards]
    seen = {(c.klass, c.accepted, c.approval is None) for c in cards}
    assert {("A", True, False), ("B", True, False), ("Obserwacja", True, False)} <= seen
    assert {("Obserwacja", False, False), ("Obserwacja", False, True)} <= seen
    assert [e for card in _stored(cards) for e in contract_errors(card)] == []


def test_contract_has_exactly_the_fields_of_the_card() -> None:
    """Nowe pole w kodzie bez nowej wersji kontraktu pada tutaj."""
    doc = json.loads(CONTRACT.read_text(encoding="utf-8"))
    parts: dict[str, Any] = {"karta": doc, **doc["$defs"]}
    parts["quality"] = parts["order"]["properties"]["quality"]
    kinds: dict[str, Any] = {
        "karta": DecisionCard,
        "order": OrderCard,
        "quality": CoinQuality,
        "regime": Regime,
        "assessment": Assessment,
        "approval": Approval,
        "reason": Reason,
    }
    for name, kind in kinds.items():
        names = {f.name for f in fields(kind)}
        assert set(parts[name]["properties"]) == names, name
        assert set(parts[name]["required"]) == names, name
        assert parts[name]["additionalProperties"] is False, name


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("klass", "A"),
        ("klass", "C"),
        ("order.klass", "B"),
        ("order.mode", "paper"),
        ("order.mode", "live"),
        ("order.stop", 95.0),
        ("order.stop", "NaN"),
        ("order.stop", "0"),
        ("order.stop", "-95"),
        ("order.entry_high", "0.00"),
        ("order.targets", []),
        ("order.targets", ["101", "102", "103"]),
        ("order.targets", ["0"]),
        ("order.exchange_stop", False),
        ("order.leverage", "3"),
        ("order_type", "market"),
        ("regime", None),
        ("approval", None),
        ("approval.qty", "0"),
        ("approval.planned_risk", "-1"),
        ("approval.vetoes", [{"code": "halt", "text": "stop"}]),
        ("approval.approved", False),
        ("rejections", [{"code": "stale", "text": "stare"}]),
        ("max_minutes", 0),
    ],
)
def test_contract_refuses_a_broken_card(path: str, value: Any) -> None:
    card = _stored([one()])[0]
    assert contract_errors(card) == []
    assert card["approval"]["approved"] is True
    *parents, last = path.split(".")
    target = card
    for name in parents:
        target = target[name]
    target[last] = value
    assert contract_errors(card)


def test_contract_refuses_a_short_on_spot() -> None:
    card = _stored([one()])[0]
    card["market"] = "spot"
    assert contract_errors(card) == []
    card["order"]["direction"] = "short"
    assert contract_errors(card)


def test_contract_needs_a_reason_and_an_assessment() -> None:
    refused = _stored([one(regime=None)])[0]
    assert contract_errors(refused) == []
    assert contract_errors(refused | {"rejections": []})
    card = _stored([one()])[0]
    card["klass"] = card["order"]["klass"] = "A"
    card["order"]["mode"] = "paper"
    assert card["assessment"] is None
    assert contract_errors(card)
