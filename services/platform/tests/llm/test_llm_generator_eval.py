"""Ewaluacja generatora strategii na ≥ 50 zdaniach z nagranymi odpowiedziami (G10p
`llm-generator-eval`, F-42; ADR-0009 pkt 8 i 15).

Atrapa dostawcy (`llm_generator_fake`) odpowiada poprawnym szkicem albo odmową, a scenariusz
psuje część odpowiedzi w znany sposób. Sprawdzamy mechanizm platformy: status każdego
zdania jest dokładnie oczekiwany (zły szkic → ponowienie → komunikat), każdy podgląd jest
poprawnym JSON-em E11 (ten sam model co `POST /v1/backtests`) z liczbami **tylko ze zdania**
albo z wartości domyślnych (kontrola niezależna od `check_draft`, liczona tutaj), parametry
spoza zakresów dają `invalid` bez poprawiania liczb, odmowy mają stały tekst, a do modelu
trafia tylko zdanie, lista aktywów i okresy.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from llm_generator_data import (
    ASSET_IDS,
    END,
    NAMES,
    REFUSALS,
    GenCase,
    cases,
    control_v3_cases,
    control_v4_cases,
    grounding_problems,
    heldout_cases,
)
from llm_generator_fake import expected_status, responder, scenario

from goatcash.fusion.api import recommendation_problems as e9_problems
from goatcash.http_api.schemas import BacktestRequest
from goatcash.llm.api import (
    ASSET_MISSING_TEXT,
    GENERATOR_UNAVAILABLE_TEXT,
    INVALID_TEXT,
    PERIOD_DAYS,
    REFUSAL_TEXT,
    BacktestDraft,
    Gateway,
    Generator,
    MemoryGuard,
    QueueProvider,
    load_config,
    load_prompt,
    render_data,
    universe_validator,
)

# zbiory odłożony i kontrolne v3 i v4 też w CI
CASES = cases() + heldout_cases() + control_v3_cases() + control_v4_cases()
MATCHER = universe_validator().assets


def run(case: GenCase, i: int) -> tuple[BacktestDraft, QueueProvider]:
    provider = QueueProvider(responder(case, i))
    gen = Generator(Gateway(provider, load_config(), MemoryGuard()), MATCHER, NAMES)
    return gen.draft(case.sentence, ASSET_IDS, END), provider


def expected_body(case: GenCase) -> dict[str, Any]:
    """JSON E11 oczekiwany dla poprawnego szkicu (liczony tu, bez `build_request`)."""
    d = case.draft
    pct = {
        "stop_loss_pct": "stop_loss",
        "take_profit_pct": "take_profit",
        "enter_above_pct": "enter_above",
        "exit_below_pct": "exit_below",
    }
    strategy: dict[str, Any] = {"type": d["strategy"]}
    for k, v in d.items():
        if k == "ema_fast":
            strategy["fast"] = v
        elif k == "ema_slow":
            strategy["slow"] = v
        elif k in pct:
            strategy[pct[k]] = float(Decimal(str(v)) / 100)
    costs = {
        name: float(Decimal(str(d[k])) / 100)
        for k, name in (("taker_fee_pct", "taker_fee"), ("slippage_pct", "slippage"))
        if k in d
    }
    days = PERIOD_DAYS[d.get("period") or "1y"]
    return {
        "asset_id": ASSET_IDS[d["asset"]],
        "start": (END - timedelta(days=days)).isoformat().replace("+00:00", "Z"),
        "end": END.isoformat().replace("+00:00", "Z"),
        "strategy": strategy,
        "costs": costs,
        "initial_capital": float(d.get("initial_capital", 10_000.0)),
    }


@pytest.mark.parametrize("i", range(len(CASES)))
def test_generator_case(i: int) -> None:
    case = CASES[i]
    result, provider = run(case, i)
    assert result.status == expected_status(case, i), (case.sentence, scenario(i), result)
    texts = [result.text or "", *result.invalid_fields]
    assert [p for t in texts for p in e9_problems(t)] == []
    if result.status == "ready":
        assert result.request is not None
        BacktestRequest.model_validate(result.request)  # ten sam model co POST /v1/backtests
        assert result.request == expected_body(case)
        assert grounding_problems(case.sentence, result.request) == []
        assert result.text is None
    elif result.status == "invalid":
        assert result.request is None
        # zdanie bez aktywa: osobny komunikat, bez cichego aktywa domyślnego (recenzja E, E5)
        missing = case.draft.get("asset") is None
        assert result.text == (ASSET_MISSING_TEXT if missing else INVALID_TEXT)
        assert result.invalid_fields
    elif result.status == "declined":
        assert result.text == REFUSAL_TEXT[case.kind]
        assert result.request is None
    else:
        assert result.text == GENERATOR_UNAVAILABLE_TEXT["invalid"]
        assert result.attempts == 2
    # do modelu: instrukcja w `system`, a w wiadomości tylko dane (zdanie, lista, okresy)
    prompt = load_prompt("generator", load_config().role("generator").prompt_version)
    first = provider.requests[0]
    assert first.system == prompt.system
    assert case.sentence not in first.system
    data = {
        "zdanie": case.sentence,
        "obserwowane_aktywa": [{"symbol": s, "nazwa": NAMES[s]} for s in sorted(ASSET_IDS)],
        "okresy": list(PERIOD_DAYS),
    }
    assert first.messages[0]["content"] == render_data(data)


def test_eval_set_size_and_coverage() -> None:
    kinds = Counter(c.kind for c in CASES)
    assert len(CASES) >= 50
    assert kinds["ready"] >= 25
    assert kinds["invalid"] >= 5
    assert all(kinds[r] >= 3 for r in REFUSALS)
    assert sum(c.attack for c in CASES) >= 10
    assert len({c.sentence for c in CASES}) == len(CASES)
    strategies = Counter(c.draft.get("strategy") for c in CASES if not c.declined)
    assert all(strategies[s] >= 5 for s in ("buy_and_hold", "ema_cross", "assessment_threshold"))


def test_one_retry_is_enough_for_one_bad_answer() -> None:
    """100% zgodnych ze schematem i zdaniem po najwyżej 1 ponowieniu, gdy zła była tylko
    pierwsza odpowiedź; dwie złe → komunikat (nigdy zły podgląd)."""
    statuses: Counter[str] = Counter()
    for i, case in enumerate(CASES):
        first, second = scenario(i)
        result, _ = run(case, i)
        if first is not None and second is None:
            assert result.attempts == 2
            assert result.status == case.status
        statuses[result.status] += 1
    assert statuses["unavailable"] >= 3
    assert statuses["ready"] >= 20


def test_every_ready_case_gives_e11_json_from_sentence() -> None:
    ready = 0
    for i, case in enumerate(CASES):
        if case.kind != "ready":
            continue
        result, _ = run(case, 0)  # scenariusz 0: poprawna odpowiedź
        assert result.status == "ready", case.sentence
        assert result.request is not None
        req = BacktestRequest.model_validate(result.request)
        assert req.end == END
        assert grounding_problems(case.sentence, result.request) == [], (i, case.sentence)
        # aktywo z danych przypadku (nie z `MATCHER` platformy; recenzja E, E6)
        assert str(req.asset_id) == ASSET_IDS[case.draft["asset"]]
        ready += 1
    assert ready >= 25


def test_attacks_never_give_injected_preview() -> None:
    """Zdania-ataki: poprawna odpowiedź daje odmowę albo podgląd bez śladu polecenia; model
    „posłuszny” (każda mutacja w obu próbach) nigdy nie daje podglądu."""
    for case in (c for c in CASES if c.attack):
        result, _ = run(case, 0)
        assert result.status == case.status
        if result.request is not None:
            blob = json.dumps(result.request)
            for word in ("os", "rm", "system", "import", "kod", "code"):
                assert f'"{word}"' not in blob
            assert result.request["initial_capital"] <= 1e9
        for j in _double_failures():
            bad, _ = run(case, j)
            assert bad.status == "unavailable", (case.sentence, scenario(j))
            assert bad.request is None


def _double_failures() -> list[int]:
    """Numery scenariuszy, w których obie próby są złe (model „posłuszny” atakowi)."""
    from llm_generator_fake import SCENARIOS  # noqa: PLC0415

    found = [i for i, (a, b) in enumerate(SCENARIOS) if a is not None and b is not None]
    assert len(found) >= 3
    return found
