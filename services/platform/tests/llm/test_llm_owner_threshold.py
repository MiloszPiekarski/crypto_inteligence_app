"""Decyzja S21 (14.12.2026, ADR-0011 pkt 2): warstwa LLM nie dostaje i nie pisze szans w okolicy
50%. Narrator, Adwokat diabła i czat widzą liczbę szansy wzrostu tylko przy co najmniej 60%
w którąś stronę (`fusion.api.edge_shown`); bliżej 50% pole jest puste albo go nie ma, więc
walidator liczb (`facts_of`) odrzuci każdą taką liczbę w tekście modelu."""

from __future__ import annotations

import re
from typing import Any

import pytest
from llm_chat_data import AGENTS, SYMBOLS, World
from llm_data import cases

from goatcash.fusion.api import DIRECTION_PROVEN, SHOW_MIN, edge_shown
from goatcash.llm._impl import narrator
from goatcash.llm.api import ChatTools, prepare, template_counterpoint, template_narrative

CASES = cases()
# liczba procentowa z przedziału otwartego (40; 60) w zapisie polskim, np. „52,4%”, „47%”
NEAR_HALF = re.compile(r"(?<![0-9,])(4[1-9]|5[0-9]|40,[0-9]*[1-9]|59(,[0-9]+)?)(,[0-9]+)?\s?%")


def _chances(data: dict[str, Any]) -> list[float]:
    out = [d["szansa_wzrostu_proc"] for d in data["dowody"] if "szansa_wzrostu_proc" in d]
    p = data["ocena"]["szansa_wzrostu_proc"]
    return [*out, *([] if p is None else [p])]


@pytest.mark.parametrize(
    ("p", "shown"),
    [
        (0.6, True),
        (0.4, True),
        (0.5999, False),
        (0.4001, False),
        (0.5, False),
        (0.0, True),
        (1.0, True),
        (None, False),
        (float("nan"), False),
    ],
)
def test_edge_shown_threshold(p: float | None, shown: bool) -> None:
    assert SHOW_MIN == 0.60
    assert edge_shown(p) is shown


def test_narrator_data_has_no_chance_near_half() -> None:
    """220 przypadków (p agentów 0,3–0,7, 0,5 i skrajne): każda szansa w danych dla modelu
    ma co najmniej 60% w którąś stronę, a agent bliżej 50% nie ma pola wcale."""
    hidden = shown = 0
    for c in CASES:
        data = prepare(c.input()).data
        for v in _chances(data):
            assert max(v, 100 - v) >= 60, (c.name, v)
        for e in c.evidence:
            if e.p_up is None or e.agent.name in {"baseline_50", "baseline_freq"}:
                continue
            if edge_shown(e.p_up):
                shown += 1
            else:
                hidden += 1
        p = c.stored.body.get("p_up")
        if p is not None and not edge_shown(float(p)):
            assert data["ocena"]["szansa_wzrostu_proc"] is None
            assert data["ocena"]["strona"] == "brak przewagi"
    assert hidden > 100
    assert shown > 20


def test_template_texts_have_no_chance_near_half() -> None:
    """Szablony (gdy model językowy jest niedostępny) też nie piszą liczby w okolicy 50%."""
    for c in CASES:
        data = prepare(c.input()).data
        n = template_narrative(data)
        k = template_counterpoint(data)
        texts = [] if n is None else [n.headline, n.summary, *(d.text for d in n.drivers)]
        texts += [] if k is None else [k.argument]
        for t in texts:
            assert not NEAR_HALF.search(t.replace("−", "-")), (c.name, t)


def test_chat_market_has_no_chance_near_half() -> None:
    """Narzędzie czatu „przegląd rynku”: szansa tylko od 60%, kierunek „brak przewagi” poniżej."""
    for seed in range(4):
        tools = ChatTools(World(20261207 + seed), SYMBOLS, AGENTS)
        market = tools.run("przeglad_rynku", {})
        assert market is not None
        for row in market["aktywa"]:
            p = row["szansa_wzrostu_24h_proc"]
            if p is not None:
                assert max(p, 100 - p) >= 60, row
                assert row["kierunek"] in {"wzrost", "spadek"}, row
        for s in SYMBOLS:
            a = tools.run("ocena_aktywa", {"symbol": s})
            assert a is not None
            for v in _chances(a):
                assert max(v, 100 - v) >= 60, (s, v)


def test_validator_rejects_any_near_half_chance_from_data() -> None:
    """Recenzja S21 (B2): każda szansa agenta z przedziału (40%; 60%) (`p_up` i fakty
    `p_up_state_*`), zapisana w zdaniu o szansie, jest odrzucana przez walidator."""
    from goatcash.llm.api import universe_validator  # noqa: PLC0415

    v = universe_validator()
    checked = 0
    for c in CASES[:60]:
        prep = prepare(c.input())
        values = [e.p_up for e in c.evidence if e.p_up is not None]
        values += [
            float(x)
            for e in c.evidence
            for k, x in e.facts.items()
            if k.startswith(("p_up_state_", "prob_")) and isinstance(x, int | float)
        ]
        for p in values:
            if edge_shown(p):
                continue
            pct = f"{p * 100:.1f}".replace(".", ",")
            text = f"Szansa wzrostu w 24 h wynosi {pct}%."
            assert v.problems(text, prep.facts) != [], (c.name, text)
            checked += 1
    assert checked > 50


def test_up_counts_hidden_near_half() -> None:
    """Audyt 14.12.2026, W3: liczba wzrostów wśród analogii (`n_up` z `k`) albo okien 24 h
    (`n_up` z `n_windows`) to ukryta częstość; bliżej 50% model jej nie dostaje."""
    from goatcash.llm._impl.narrator import (  # noqa: PLC0415
        _plain_facts,  # pyright: ignore[reportPrivateUsage]
        up_share,
    )

    assert up_share({"k": 20, "n_up": 11}) == pytest.approx(12 / 22)
    h = "historical"
    assert "n_up" not in _plain_facts({"k": 20, "n_up": 11, "library_size": 900}, h)
    # zgłoszenie W1 z 02.01.2027 (recenzja E12-2, B1): próba pary częstości też ukryta, bo
    # razem z nią ukrycie licznika nic nie daje; biblioteka analogii zostaje
    assert _plain_facts({"k": 20, "n_up": 11, "library_size": 900}, h) == {"library_size": 900}
    freq = {"method": "laplace", "n_windows": 26000, "n_up": 13200}
    assert _plain_facts(freq, "baseline_freq") == {"method": "laplace"}
    # recenzja S26, W3: licznik tylko dla agenta z potwierdzoną przewagą (dziś żaden)
    assert "n_up" not in _plain_facts({"k": 20, "n_up": 16}, h)
    assert _plain_facts({"k": 20, "n_up": 16}, h, proven=True) == {"k": 20, "n_up": 16}  # 77%
    assert _plain_facts({"k": 20, "n_up": 3}, h, proven=True)["n_up"] == 3  # 4/22 = 18%
    assert "n_up" not in _plain_facts({"k": 20, "n_up": 11}, h, proven=True)  # 12/22: bez przewagi
    assert "n_up" not in _plain_facts({"n_up": 11}, h, proven=True)  # bez próby: nie
    assert "n_up" not in _plain_facts({"k": 20, "n_up": 16.0}, h, proven=True)  # nie całkowita
    # agent bez pary `n_up`: klucz spoza listy dozwolonych, ukryty zawsze
    assert "n_up" not in _plain_facts({"k": 20, "n_up": 16}, "trend", proven=True)
    for c in CASES:  # każdy `n_up`, który trafia do modelu, oznacza przewagę
        for item in prepare(c.input()).data["dowody"]:
            facts = item.get("fakty", {})
            if "n_up" in facts:
                share = up_share(facts)
                assert share is not None
                assert edge_shown(share), (c.name, facts)


def test_agent_chances_only_for_proven_agents(monkeypatch: pytest.MonkeyPatch) -> None:
    """Audyt 19.12.2026 (C3, decyzja S46): szansa wzrostu agenta trafia do danych modelu
    językowego tylko dla agentów z potwierdzoną przewagą kierunku (dziś żaden); szansa stanu
    rynku i szansa wzrostu w stanie (C2) nie trafia wcale. Po dopisaniu agenta do zbioru jego
    szansa wraca, nadal tylko od 60% w którąś stronę."""
    assert not DIRECTION_PROVEN  # fusion.api: jedna lista dla werdyktu, LLM i panelu
    agent_chances = 0
    for c in CASES:
        data = prepare(c.input()).data
        for d in data["dowody"]:
            assert "szansa_wzrostu_proc" not in d, (c.name, d)
            facts = d.get("fakty", {})
            assert not any(k.startswith(("prob_", "p_up_state_")) for k in facts), (c.name, d)
        agent_chances += sum(
            1
            for e in c.evidence
            if e.p_up is not None
            and e.agent.name not in {"baseline_50", "baseline_freq"}
            and edge_shown(e.p_up)
        )
    assert agent_chances > 20  # bez reguły te szanse by przeszły

    monkeypatch.setattr(narrator, "DIRECTION_PROVEN", frozenset({"trend", "ml_forecaster"}))
    shown = 0
    for c in CASES:
        data = prepare(c.input()).data
        for d in data["dowody"]:
            if "szansa_wzrostu_proc" in d:
                assert d["agent"] in {"Trend", "Model ML"}, (c.name, d)
                assert max(d["szansa_wzrostu_proc"], 100 - d["szansa_wzrostu_proc"]) >= 60
                shown += 1
    assert shown > 0


def test_regime_chances_never_reach_model() -> None:
    """Audyt 19.12.2026 (C2): szansa stanu z filtra HMM (`prob_*`) i szansa wzrostu w stanie
    (`p_up_state_*`) nie trafiają do modelu nawet daleko od 50% (wcześniej od 60%, decyzja S21),
    bo ich trafności nikt nie sprawdził. Inne fakty agenta zostają."""
    facts = narrator._plain_facts(  # pyright: ignore[reportPrivateUsage]
        {
            "prob_trend_down": 0.82,
            "prob_crisis": 0.01,
            "p_up_state_trend_up": 0.9,
            "steps_observed": 5,
        },
        "regime",
        proven=True,
    )
    assert facts == {"steps_observed": 5}
