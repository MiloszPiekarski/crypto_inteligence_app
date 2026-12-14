"""Ewaluacja Narratora i Adwokata diabła na ocenach wzorcowych (G10p `llm-narrator-eval`, F-18).

220 ocen zbudowanych prawdziwym kodem E9 (`llm_data`, dane syntetyczne), odpowiedzi atrapy
dostawcy według scenariuszy (`llm_fake`: poprawne i celowo złe). Kryteria G10p:

- 0 niezgodnych liczb i nazw aktywów w **opublikowanych** tekstach (tekst modelu po
  walidatorze albo szablon), sprawdzane ponownie na opublikowanej treści walidatorem i,
  niezależnie, ściślejszą kontrolą liczb (`strict_numbers`, recenzja C, C8);
- 100% opublikowanych wyników zgodnych ze schematem (po co najwyżej 1 ponowieniu, inaczej
  szablon), odnośniki do dowodów tylko z tej oceny;
- źródło każdego wyniku zgodne ze scenariuszem (walidator odrzucił dokładnie złe odpowiedzi),
  a ponowienie niesie listę naruszeń.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

import pytest
from llm_data import Case, cases
from llm_fake import expected_source, responder, scenario
from strict_numbers import strict_problems

from goatcash.fusion.api import edge_shown
from goatcash.llm.api import (
    Counterpoint,
    Gateway,
    MemoryGuard,
    Narrative,
    Narrator,
    QueueProvider,
    RoleResult,
    load_config,
    prepare,
    stored_problems,
    template_counterpoint,
    template_narrative,
    universe_validator,
)

CASES = cases()
VALIDATOR = universe_validator()
MIN_CASES = 200


def run(case_no: int, case: Case) -> tuple[list[RoleResult | None], QueueProvider]:
    provider = QueueProvider(responder(case_no))
    gateway = Gateway(provider, load_config(), MemoryGuard())
    return list(Narrator(gateway, VALIDATOR).narrate(case.input())), provider


def back_to_refs(body: Mapping[str, Any], refs: Mapping[str, str]) -> dict[str, Any]:
    inverse = {v: k for k, v in refs.items()}
    out = dict(body)
    if "drivers" in out:
        out["drivers"] = [
            {**d, "evidence": [inverse[e] for e in d["evidence"]]} for d in out["drivers"]
        ]
    else:
        out["evidence"] = [inverse[e] for e in out["evidence"]]
    return out


@pytest.fixture(scope="module")
def results() -> list[tuple[int, Case, list[RoleResult | None], QueueProvider]]:
    return [(i, c, *run(i, c)) for i, c in enumerate(CASES)]


def test_enough_cases() -> None:
    assert len(CASES) >= MIN_CASES


def test_published_texts_have_zero_mismatches(
    results: list[tuple[int, Case, list[RoleResult | None], QueueProvider]],
) -> None:
    mismatches: list[str] = []
    published = 0
    for i, case, roles, _ in results:
        prep = prepare(case.input())
        evidence_ids = {str(x) for x in case.stored.body["evidence_ids"]}
        for r in roles:
            assert r is not None, f"przypadek {i}: brak wyniku"
            model = Narrative if r.role == "narrator" else Counterpoint
            value = model.model_validate(back_to_refs(r.body, prep.refs))  # schemat
            texts = value.texts()
            published += len(texts)
            mismatches += [f"{i} {r.role} {p}" for p in VALIDATOR.all_problems(texts, prep.facts)]
            # niezależna, ściślejsza kontrola (recenzja C, C8): nie ten sam kod co bramka
            mismatches += [
                f"{i} {r.role} {path}: {p}"
                for path, t in texts
                for p in strict_problems(t, prep.data)
            ]
            # zapisany tekst przechodzi kontrolę odczytu w API (inaczej narracja zapisana,
            # a niewidoczna: TRX 08.12.2026, „TRON” i „SMA20” z danych)
            b = case.stored.body
            mismatches += [
                f"{i} {r.role} odczyt: {p}"
                for p in stored_problems(
                    VALIDATOR, r.body, {str(b["asset"]), str(b["quote"])}, evidence_ids
                )
            ]
            used = [e for d in r.body.get("drivers", [r.body]) for e in d["evidence"]]
            assert set(used) <= evidence_ids, f"przypadek {i}: dowód spoza oceny"
    assert mismatches == []
    assert published >= MIN_CASES * 8


def test_source_matches_scenario(
    results: list[tuple[int, Case, list[RoleResult | None], QueueProvider]],
) -> None:
    sources: Counter[str] = Counter()
    for i, _, roles, _ in results:
        for r in roles:
            assert r is not None
            sources[f"{r.role}:{r.source}"] += 1
            assert r.source == expected_source(i), (i, r.role, scenario(i), r.reason)
            if r.source == "template":
                assert r.reason == "invalid"
    assert sources["narrator:llm"] > 0
    assert sources["narrator:template"] > 0


def test_retry_carries_violations(
    results: list[tuple[int, Case, list[RoleResult | None], QueueProvider]],
) -> None:
    for i, _, _, provider in results:
        first, _ = scenario(i)
        calls = len(provider.requests)
        assert calls == (2 if first is None else 4)  # 2 role × (1 albo 2 próby)
        if first is not None:
            retry = provider.requests[1]
            assert retry.messages[1]["role"] == "assistant"
            assert "Naruszenia" in str(retry.messages[2]["content"])
            assert str(retry.messages[2]["content"]).count("\n- ") >= 1


def test_instruction_only_in_system_and_data_only_in_messages(
    results: list[tuple[int, Case, list[RoleResult | None], QueueProvider]],
) -> None:
    systems = {(r.role, r.system) for _, _, _, p in results for r in p.requests}
    assert len(systems) == 2  # instrukcja stała dla roli: żadne dane oceny nie trafiają do `system`
    for _, case, _, provider in results[:20]:
        req = provider.requests[0]
        assert str(req.messages[0]["content"]).startswith("<dane>")
        assert str(case.stored.body["assessment_id"]) not in str(req.messages[0]["content"])


@pytest.mark.parametrize(
    "text",
    [
        "Ruch (+87,3%) w tydzień.",
        "Zwrot może wynieść 24–500%.",
        "Kurs wzrośnie o 100% w tydzień.",
        "Cel to USDT250000.",
        "Cena spadnie do 9 900 USDT.",
        "Kurs wzrośnie o 400%.",
    ],
)
def test_strict_check_catches_review_bypasses(text: str) -> None:
    """Niezależna kontrola nie jest pusta: obejścia z recenzji C (C1, C2) wykrywa w każdej
    ocenie wzorcowej, a tekst szablonu z tych samych danych przechodzi."""
    for case in CASES[:40]:
        prep = prepare(case.input())
        assert strict_problems(text, prep.data), (text, case.stored.body["asset"])
        template = template_narrative(prep.data)
        assert template is not None
        assert [p for _, t in template.texts() for p in strict_problems(t, prep.data)] == []


_NAMES = {"cechy": ["rsi_14", "corr_btc_168h", "ema_20_dist"], "wartości": [56.4]}


@pytest.mark.parametrize(
    ("text", "bad"),
    [
        ("Cecha rsi_14 obniża wynik.", []),
        ("Wskaźnik siły (rsi_14) obniża wynik.", []),  # pierwsze llm-eval: nazwa w nawiasie
        ("Korelacja z BTC (corr_btc_168h) rośnie.", []),
        ("„ema_20_dist”, szansa 56,4%.", []),
        ("RSI(14) obniża wynik.", ["14"]),  # zapis modelu spoza danych: liczba
        ("RSI 14 obniża wynik.", ["14"]),
        ("Okno 168 h.", ["168"]),
        ("Cecha rsi_14x i rsi_140.", ["14", "140"]),  # tylko cała nazwa z danych
        ("Wskaźnik rsi_14-dniowy i -corr_btc_168h.", []),  # łącznik jak nawias
        ("Cel (rsi_14)250000.", ["250000"]),  # obca liczba przy nazwie zostaje liczbą
    ],
)
def test_strict_check_masks_only_whole_names_from_data(text: str, bad: list[str]) -> None:
    found = strict_problems(text, _NAMES)
    assert [f.rsplit(": ", 1)[1] for f in found] == bad, found


def test_no_edge_assessment_is_described_without_side() -> None:
    """Decyzja właściciela 09.12.2026 (DOT 47,6% na staging, tekst „przewaga spadku”): ocena
    równa częstości wzrostów ma w danych modelu werdykt „brak przewagi”, a szablon nie pisze
    o przewadze wzrostu ani spadku i nie zaczyna nagłówka od szansy wzrostu."""
    no_edge = [c for c in CASES if c.stored.body["source_agent"] == "baseline_freq"]
    assert len(no_edge) >= 15
    for c in no_edge:
        prep = prepare(c.input())
        assert prep.data["ocena"]["strona"] == "brak przewagi"
        n = template_narrative(prep.data)
        assert n is not None
        assert "kierunek bez przewagi" in n.headline
        assert "przewaga" not in n.headline.replace("bez przewagi", "")
        assert "szansa wzrostu" not in n.headline
        cp = template_counterpoint(prep.data)
        assert cp is not None
        assert "oceny łącznej (" not in cp.argument


def test_side_with_edge_follows_p_up() -> None:
    """Przy przewadze (fuzja agentów) strona zgodna z p_up od 60% w którąś stronę (S21)."""
    for c in CASES:
        b = c.stored.body
        p = b["p_up"]
        if b["method"] != "fusion" or p is None or not edge_shown(p):
            continue
        side = prepare(c.input()).data["ocena"]["strona"]
        assert side == ("wzrost" if p > 0.5 else "spadek"), (p, side)
