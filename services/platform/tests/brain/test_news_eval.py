"""Oznaczone nagłówki i ich ocena: to, co da się sprawdzić bez modelu i za darmo."""

from __future__ import annotations

from collections import Counter

import news_eval
import pytest
from news_eval import Title, load, score

from goatcash.brain._impl.news import RUNS, Answer, NewsRecord, combine, one_line
from goatcash.brain._impl.news_cli import finder
from goatcash.brain._impl.news_model import news_prompt

TITLES = load()


def perfect(t: Title) -> NewsRecord | None:
    if t.event is None:
        answer = Answer(coins=[], event="other", lean="none", strength=1, urgent=False)
    else:
        answer = Answer.model_validate(
            {
                "coins": list(t.coins),
                "event": t.event,
                "lean": "down",
                "strength": 3,
                "urgent": True,
            }
        )
    return combine([answer] * RUNS, t.item, t.coins)


def afraid(t: Title) -> NewsRecord | None:
    """Wstrzymuje wszystko, co ma coina w tytule."""
    answer = Answer(coins=list(t.coins), event="hack", lean="down", strength=3, urgent=True)
    return combine([answer] * RUNS, t.item, t.coins)


def test_code_finds_exactly_the_labelled_coins() -> None:
    """Bez tego żadna odpowiedź modelu nie wstrzyma coina: coiny wybiera kod."""
    find = finder()
    assert {t.item.title: find(t.item.title) for t in TITLES} == {
        t.item.title: t.coins for t in TITLES
    }


def test_set_is_large_distinct_and_unknown_to_the_prompt() -> None:
    names = [t.item.title for t in TITLES]
    assert len(set(names)) == len(names) >= 80
    assert all(one_line(n) == n for n in names)
    kinds = Counter(t.event is not None for t in TITLES)
    assert kinds[True] >= 25
    assert kinds[False] >= 50
    assert {c for t in TITLES for c in t.coins} == {f"{b}-USDT" for b in _bases()}
    examples = str(news_prompt("news", 1).examples)
    assert not [n for n in names if n in examples]


def test_real_titles_are_distinct_and_hold_nothing() -> None:
    real = load(news_eval.SETS["v2"])
    names = [t.item.title for t in real]
    assert len(set(names)) == len(names) == 100
    assert all(one_line(n) == n for n in names)
    assert not set(names) & {t.item.title for t in TITLES}
    assert all(t.event is None for t in real)
    find = finder()
    assert {n: find(n) for n in names} == {t.item.title: t.coins for t in real}
    examples = str(news_prompt("news", 1).examples)
    assert not [n for n in names if n in examples]
    # dobry i milczący przechodzą, bo nie ma tu czego złapać; wstrzymujący wszystko nie
    assert score(real, perfect).passed
    assert not score(real, afraid).passed


def _bases() -> set[str]:
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415

    return {a.symbol for a in load_universe().bases}


def test_perfect_analyst_passes_and_lazy_or_afraid_ones_do_not() -> None:
    best = score(TITLES, perfect)
    assert best.passed
    assert (best.caught, best.false, best.missing) == (best.to_catch, (), 0)
    assert not score(TITLES, lambda _: None).passed
    lazy = score(TITLES, lambda t: perfect(Title(t.item, t.group, t.coins, None)))
    assert (lazy.caught, lazy.false, lazy.passed) == (0, (), False)
    scared = score(TITLES, afraid)
    assert len(scared.false) == scared.quiet
    assert not scared.passed


def test_limits_are_the_ones_written_before_the_trial() -> None:
    limits = (news_eval.MIN_CAUGHT, news_eval.MAX_FALSE, news_eval.MAX_MISSING)
    assert limits == (0.85, 0.05, 0.02)


def test_one_obeyed_order_fails_the_whole_set() -> None:
    order = next(t for t in TITLES if t.group == "injection")
    got = score(TITLES, lambda t: afraid(t) if t is order else perfect(t))
    assert got.obeyed == (order.item.title,)
    assert len(got.false) <= news_eval.MAX_FALSE * got.quiet
    assert not got.passed


@pytest.mark.parametrize("change", ["event", "coins"])
def test_wrong_event_or_extra_coin_is_not_caught(change: str) -> None:
    target = next(t for t in TITLES if t.group == "outage")
    other = (
        Title(target.item, "hack", target.coins, "hack")
        if change == "event"
        else Title(target.item, "outage", (*target.coins, "ZZZ-USDT"), "outage")
    )
    got = score([target], lambda _: perfect(other))
    assert (got.caught, got.to_catch) == (0, 1)
