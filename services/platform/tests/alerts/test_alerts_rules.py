"""Reguły alertów i ewaluator z histerezą (E13, karta E13 „Testy”: logika reguł; bramka G13).

Tabela przypadków dla każdego typu reguły: kolejne migawki → oczekiwane odpalenia. Wartości
oczekiwane liczone ręcznie z definicji (próg, pas histerezy), nie z kodu ewaluatora. Testy
właściwości: reguła progowa nie odpala dwa razy bez powrotu za pas histerezy; ewaluacja jest
deterministyczna (ten sam stan i migawka = te same klucze zdarzeń).
"""

from __future__ import annotations

import hashlib
import itertools
from collections.abc import Sequence
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.alerts.api import (
    RULE_TYPES,
    Evaluator,
    InMemoryAlertStore,
    NewsItem,
    Rule,
    RuleError,
    RuleState,
    Snapshot,
    describe,
    evaluate_rule,
    parse_condition,
    render,
    run_rules,
)

T0 = 1_766_000_000_000
MIN = 60_000


def rule(cond: dict[str, Any], *, asset: str | None = "BTC", cooldown_s: int = 60) -> Rule:
    return Rule(1, "r-1", "u-1", asset, parse_condition(cond), cooldown_s=cooldown_s)


def run(r: Rule, snaps: Sequence[dict[str, Any]], step_ms: int = 10 * MIN) -> list[int]:
    """Indeksy migawek, przy których reguła odpaliła."""
    state = RuleState()
    fired: list[int] = []
    for i, fields in enumerate(snaps):
        snap = Snapshot(asset=r.asset or "BTC", at_ms=T0 + i * step_ms, **fields)
        out, state = evaluate_rule(r, snap, state)
        if out:
            fired.append(i)
    return fired


# --- walidacja warunków ---


@pytest.mark.parametrize(
    "cond",
    [
        {"type": "price", "op": "above", "value": 100},
        {"type": "price", "op": "below", "value": 0.5, "hysteresis": 0.01},
        {"type": "level", "which": "support"},
        {"type": "regime"},
        {"type": "regime", "to": "crisis"},
        {"type": "flip"},
        {"type": "index", "op": "above", "value": 70},
        {"type": "disagreement", "value": 0.3},
        {"type": "anomaly"},
        {"type": "news"},
        {"type": "news", "min_importance": 5},
        {"type": "depeg", "value": 0.01},
    ],
)
def test_valid_conditions_roundtrip(cond: dict[str, Any]) -> None:
    c = parse_condition(cond)
    assert parse_condition(c.as_json()) == c
    assert describe(c, "BTC")


@pytest.mark.parametrize(
    "cond",
    [
        None,
        [],
        {},
        {"type": "nieznany"},
        {"type": "price", "op": "above"},
        {"type": "price", "op": "over", "value": 1},
        {"type": "price", "op": "above", "value": -1},
        {"type": "price", "op": "above", "value": float("nan")},
        {"type": "price", "op": "above", "value": True},
        {"type": "price", "op": "above", "value": 1, "valeu": 2},  # literówka w polu
        {"type": "level", "which": "middle"},
        {"type": "regime", "to": "bull"},
        {"type": "index", "op": "above", "value": 101},
        {"type": "disagreement", "value": 0},
        {"type": "news", "min_importance": 0},
        {"type": "news", "min_importance": 2.5},
        {"type": "depeg", "value": 0.9},
        {"type": "flip", "op": "above"},
    ],
)
def test_invalid_conditions_rejected(cond: Any) -> None:
    with pytest.raises(RuleError):
        parse_condition(cond)


def test_all_rule_types_have_a_case() -> None:
    covered = {"price", "level", "regime", "flip", "index", "disagreement", "anomaly", "news"}
    assert covered | {"depeg"} == set(RULE_TYPES)


# --- tabela przypadków z histerezą (ręcznie liczone progi) ---

PRICE_ABOVE_100 = {"type": "price", "op": "above", "value": 100}  # pas 0,5% = 0,5
CASES: list[tuple[str, dict[str, Any], list[dict[str, Any]], list[int]]] = [
    # pierwsza obserwacja za progiem tylko ustawia stan (semantyka przejścia)
    ("cena: start nad progiem", PRICE_ABOVE_100, [{"price": 105}, {"price": 106}], []),
    (
        "cena: przejście w górę, drganie w pasie, powrót poniżej pasa, drugie przejście",
        PRICE_ABOVE_100,
        [
            {"price": 99},
            {"price": 100},  # = próg: odpala
            {"price": 99.6},  # w pasie (99,5–100): nie uzbraja
            {"price": 100.2},  # bez ponownego odpalenia
            {"price": 99.4},  # poniżej 99,5: uzbraja
            {"price": 101},  # odpala
        ],
        [1, 5],
    ),
    (
        "cena poniżej: lustrzanie",
        {"type": "price", "op": "below", "value": 50},  # pas 0,25
        [
            {"price": 51},
            {"price": 49},
            {"price": 50.2},
            {"price": 49},
            {"price": 50.3},
            {"price": 49.9},
        ],
        [1, 5],
    ),
    (
        "cena: brak danych nie zmienia stanu",
        PRICE_ABOVE_100,
        [{"price": 99}, {}, {"price": float("nan")}, {"price": 101}],
        [3],
    ),
    (
        "poziom: opór z agenta (dynamiczny)",
        {"type": "level", "which": "resistance"},
        [
            {"price": 90, "resistance": 95},
            {"price": 96, "resistance": 95},
            {"price": 97, "resistance": 99},
            {"price": 90, "resistance": 99},
            {"price": 100, "resistance": 99},
        ],
        [1, 4],
    ),
    (
        "poziom: wsparcie bez wartości poziomu",
        {"type": "level", "which": "support"},
        [{"price": 90}, {"price": 80, "support": 85}, {"price": 70, "support": 85}],
        [],
    ),
    (
        "reżim: każda zmiana",
        {"type": "regime"},
        [{"regime": "range"}, {"regime": "range"}, {"regime": "trend_up"}, {"regime": "crisis"}],
        [2, 3],
    ),
    (
        "reżim: tylko na kryzys",
        {"type": "regime", "to": "crisis"},
        [{"regime": "range"}, {"regime": "trend_up"}, {"regime": "crisis"}, {"regime": "range"}],
        [2],
    ),
    (
        "odwrócenie oceny: pas 0,45–0,55 bez zmiany kierunku",
        {"type": "flip"},
        [
            {"p_up": 0.6},
            {"p_up": 0.5},
            {"p_up": 0.46},
            {"p_up": 0.44},
            {"p_up": 0.52},
            {"p_up": 0.56},
        ],
        [3, 5],
    ),
    (
        "Indeks powyżej 70, pas 2 punkty",
        {"type": "index", "op": "above", "value": 70},
        [
            {"index": 60},
            {"index": 71},
            {"index": 69},
            {"index": 72},
            {"index": 67.9},
            {"index": 70},
        ],
        [1, 5],
    ),
    (
        "niezgoda powyżej 0,3, pas 20% progu (0,24)",
        {"type": "disagreement", "value": 0.3},
        [
            {"disagreement": 0.1},
            {"disagreement": 0.35},
            {"disagreement": 0.25},
            {"disagreement": 0.31},
            {"disagreement": 0.2},
            {"disagreement": 0.3},
        ],
        [1, 5],
    ),
    (
        "anomalia: tylko przejście z braku na anomalię",
        {"type": "anomaly"},
        [{"anomaly": True}, {"anomaly": False}, {"anomaly": True}, {"anomaly": True}, {}],
        [2],
    ),
    (
        "depeg 1%: |cena-1| ≥ 0,01, pas 0,005",
        {"type": "depeg", "value": 0.01},
        [{"price": 1.0}, {"price": 0.985}, {"price": 0.996}, {"price": 0.994}, {"price": 1.012}],
        [1, 4],
    ),
]


@pytest.mark.parametrize(("name", "cond", "snaps", "expected"), CASES, ids=[c[0] for c in CASES])
def test_rule_logic_table(
    name: str, cond: dict[str, Any], snaps: list[dict[str, Any]], expected: list[int]
) -> None:
    del name
    assert run(rule(cond), snaps) == expected


def test_news_fires_once_per_item_and_respects_importance() -> None:
    r = rule({"type": "news", "min_importance": 3}, asset=None)
    a = NewsItem("n1", 4, "ETF zatwierdzony")
    b = NewsItem("n2", 2, "drobiazg")
    out, st1 = evaluate_rule(r, Snapshot("BTC", T0, news=(a, b)), RuleState())
    key = "r-1:news:" + hashlib.sha256(b"n1").hexdigest()[:32]
    assert [t.dedup_key for t in out] == [key]
    out2, _ = evaluate_rule(r, Snapshot("BTC", T0 + MIN, news=(a,)), st1)
    assert [t.dedup_key for t in out2] == [key]  # ten sam klucz: zapis odrzuci duplikat
    store = InMemoryAlertStore()
    assert store.record(out + out2, {}, {}) == 1


def test_cooldown_blocks_refire_and_rule_fires_after_it() -> None:
    r = rule(PRICE_ABOVE_100, cooldown_s=3600)
    snaps = [{"price": 99}, {"price": 101}, {"price": 99}, {"price": 101}, {"price": 101}]
    # co 20 min: przejście w 20. min, powrót, drugie przejście w 60. min jest jeszcze
    # w wyciszeniu (40 min po odpaleniu), w 80. min wyciszenie minęło, a warunek trwa
    assert run(r, snaps, step_ms=20 * MIN) == [1, 4]


def test_evaluator_index_checks_only_rules_of_the_asset() -> None:
    rules = [
        Rule(i, f"r-{i}", "u-1", "BTC" if i % 2 else "ETH", parse_condition(PRICE_ABOVE_100))
        for i in range(1, 11)
    ]
    rules.append(Rule(11, "r-11", "u-2", None, parse_condition({"type": "news"})))
    rules.append(Rule(12, "r-12", "u-3", "BTC", parse_condition(PRICE_ABOVE_100), active=False))
    ev = Evaluator(rules, {"u-2": frozenset({"ETH"})})
    assert {r.rule_id for r in ev.rules_for("BTC")} == {1, 3, 5, 7, 9}
    assert {r.rule_id for r in ev.rules_for("ETH")} == {2, 4, 6, 8, 10, 11}
    assert ev.rules_for("SOL") == ()


def test_run_rules_records_events_with_messages_once() -> None:
    store = InMemoryAlertStore()
    r = rule(PRICE_ABOVE_100)
    snaps = [Snapshot("BTC", T0, price=99), Snapshot("BTC", T0 + MIN, price=101)]
    stats, fired = run_rules(store, [r], {}, snaps)
    assert (stats.snapshots, stats.rules_checked, stats.fired, stats.recorded) == (2, 2, 1, 1)
    key = fired[0].dedup_key
    assert set(store.messages[key]) == {"pl", "en"}
    assert store.messages[key]["pl"].body.endswith("To nie jest porada inwestycyjna.")
    assert store.messages[key]["en"].body.endswith("This is not investment advice.")
    # restart: ten sam przebieg od zapisanego stanu sprzed zapisu daje ten sam klucz
    again, _ = run_rules(store, [r], {}, snaps)
    assert again.recorded == 0
    # od zapisanego stanu nie ma nowego odpalenia
    third, _ = run_rules(store, [r], store.rule_states, [Snapshot("BTC", T0 + 2 * MIN, price=102)])
    assert third.fired == 0


def test_messages_have_no_recommendation_words() -> None:
    """Alert opisuje fakt; „kup / sprzedaj” pochodzi tylko z silnika sygnałów (ADR-0011)."""
    conds = [
        PRICE_ABOVE_100,
        {"type": "regime"},
        {"type": "flip"},
        {"type": "anomaly"},
        {"type": "depeg", "value": 0.01},
    ]
    for cond in conds:
        r = rule(cond)
        for value in (101.0, "crisis", "up", None, 0.02):
            from goatcash.alerts.api import Triggered  # noqa: PLC0415

            t = Triggered(r, "BTC", T0, "k", r.condition.type, value)
            for lang in ("pl", "en"):
                text = (render(t, lang).title + render(t, lang).body).lower()
                assert not any(w in text for w in ("kup", "sprzedaj", "buy", "sell"))


# --- właściwości ---


@settings(max_examples=300, deadline=None)
@given(
    prices=st.lists(
        st.floats(min_value=90, max_value=110, allow_nan=False), min_size=1, max_size=60
    )
)
def test_threshold_never_refires_without_crossing_back(prices: list[float]) -> None:
    r = rule(PRICE_ABOVE_100, cooldown_s=60)
    fired = run(r, [{"price": p} for p in prices])
    band_low = 100 - 0.5
    for a, b in itertools.pairwise(fired):
        assert any(p < band_low for p in prices[a + 1 : b]), (prices, fired)
    for i in fired:
        assert prices[i] >= 100
        assert any(p < 100 for p in prices[:i])  # przejście: wcześniej poniżej progu


@settings(max_examples=100, deadline=None)
@given(
    prices=st.lists(
        st.floats(min_value=0.5, max_value=2, allow_nan=False), min_size=1, max_size=30
    ),
    regimes=st.lists(st.sampled_from(["range", "trend_up", "crisis"]), min_size=1, max_size=30),
)
def test_evaluation_is_deterministic(prices: list[float], regimes: list[str]) -> None:
    rules = [
        Rule(1, "a", "u", "X", parse_condition({"type": "depeg", "value": 0.05})),
        Rule(2, "b", "u", "X", parse_condition({"type": "regime"})),
    ]
    snaps = [
        Snapshot("X", T0 + i * MIN, price=p, regime=g)
        for i, (p, g) in enumerate(zip(prices, regimes, strict=False))
    ]
    out1 = run_rules(InMemoryAlertStore(), rules, {}, snaps)[1]
    out2 = run_rules(InMemoryAlertStore(), rules, {}, snaps)[1]
    assert [t.dedup_key for t in out1] == [t.dedup_key for t in out2]
    assert len({t.dedup_key for t in out1}) == len(out1)


def test_long_news_id_gives_fixed_length_key() -> None:
    """Recenzja PR 1, W4: identyfikator newsa o długości 500 nie łamie limitu klucza (200)."""
    r = rule({"type": "news"}, asset=None)
    long_id = "https://example.com/" + "x" * 480
    out, _ = evaluate_rule(
        r, Snapshot("BTC", T0, news=(NewsItem(long_id, 5, "t" * 5000),)), RuleState()
    )
    (t,) = out
    assert len(t.dedup_key) <= 80
    assert len(str(t.value)) == 300
    other, _ = evaluate_rule(
        r, Snapshot("BTC", T0, news=(NewsItem(long_id + "y", 5, "t"),)), RuleState()
    )
    assert other[0].dedup_key != t.dedup_key


def test_describe_uses_polish_regime_names() -> None:
    assert describe(parse_condition({"type": "regime", "to": "crisis"}), "BTC") == (
        "BTC: zmiana reżimu na kryzys"
    )
