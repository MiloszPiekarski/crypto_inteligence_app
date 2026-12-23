"""Atrapy odpowiedzi AI dla testów panelu (E12c, G12p2) z prawdziwego kodu platformy.

Na staging funkcje AI są wyłączone do czasu kluczy właściciela, więc odpowiedzi nie da się
nagrać jak fixtures E12b. Skrypt składa je z modułów API: wyjaśnienie SHAP przez
`http_api.explanation.shap_part` z faktów w formacie forecastera, stałe teksty odmów
i komunikatów z `llm`, notki i informacja o braku porady z tras API; każda odpowiedź
przechodzi model pydantic odpowiedzi (`http_api.schemas`), a tekst modelu kontrolę tekstu
walidatora (`llm.api.universe_validator().text_problems`) i kontrolę języka E9. Dowody
i ocena pochodzą z fixtures BTC (`evidence-BTC.json`, `assessment-BTC.json`).

    uv run python scripts/web_ai_fixtures.py          # zapis
    uv run python scripts/web_ai_fixtures.py --check  # porównanie z plikami w repo
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from goatcash.fusion.api import recommendation_problems as language_problems
from goatcash.http_api import chat as chat_route
from goatcash.http_api import generator as generator_route
from goatcash.http_api import narrative as narrative_route
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.explanation import NOTE as EXPLANATION_NOTE
from goatcash.http_api.explanation import shap_part
from goatcash.http_api.schemas import (
    AssetNarrative,
    ChatAnswer,
    ForecastExplanation,
    Me,
    StrategyDraftAnswer,
)
from goatcash.llm._impl import chat as llm_chat
from goatcash.llm._impl import generator as llm_gen
from goatcash.llm.api import universe_validator

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "apps" / "web" / "e2e" / "fixtures"
BTC_ID = "2aa59170-4043-1bce-2e3f-7dec46717990"
ETH_ID = "5748fec5-6da9-cc4a-d82b-e5065796569c"
MODEL = "claude-haiku-4-5"


def load(name: str) -> Any:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


EVIDENCE = {e["agent"]["name"]: e for e in load("evidence-BTC")["items"]}
ASSESSMENT = load("assessment-BTC")
AS_OF = ASSESSMENT["as_of"]


def ev(agent: str) -> str:
    return str(EVIDENCE[agent]["evidence_id"])


def shap_facts(prefix: str, base: float, rest: float, top: list[tuple[str, float, float]]):
    facts: dict[str, object] = {f"{prefix}_base": base, f"{prefix}_rest": rest}
    for rank, (feature, contrib, value) in enumerate(top, start=1):
        facts[f"{prefix}_{rank}_feature"] = feature
        facts[f"{prefix}_{rank}_contrib"] = contrib
        facts[f"{prefix}_{rank}_value"] = value
    return facts


def explanation() -> dict[str, Any]:
    ml = EVIDENCE["ml_forecaster"]
    facts = {
        **shap_facts(
            "shap_dir",
            -0.0412,
            0.0187,
            [
                ("ret_log_24h", 0.1324, 0.0213),
                ("vol_realized_24h", -0.0981, 0.0281),
                ("rsi_14", 0.0617, 58.42),
                ("ema_50_slope_24h", 0.0402, 0.0034),
                ("corr_btc_168h", 0.0005, 1.0),
            ],
        ),
        **shap_facts(
            "shap_q50",
            0.00041,
            -0.00012,
            [
                ("zscore_close_168h", 0.00213, 1.214),
                ("ret_log_168h", -0.00158, -0.0342),
                ("bb_pctb_20", 0.00094, 0.781),
                ("volume_rel_168h", -0.00031, 0.62),
                ("atr_14_rel", 0.00002, 0.0092),
            ],
        ),
    }
    direction, median = shap_part(facts, "direction"), shap_part(facts, "q50")
    if direction is None or median is None:
        raise SystemExit("FAIL fakty SHAP odrzucone przez shap_part")
    return ForecastExplanation(
        asset="BTC",
        horizon="1d",
        as_of=ml["as_of"],
        evidence_id=ml["evidence_id"],
        model_version=ml["model_version"],
        p_up=ml["p_up"],
        direction=direction,
        median=median,
        note=EXPLANATION_NOTE,
        disclaimer=DISCLAIMER,
    ).model_dump(mode="json")


def narrative(source: str) -> dict[str, Any]:
    llm = source == "llm"
    block = {
        "source": source,
        "model": MODEL if llm else "szablon",
        "prompt": "narrator/v1" if llm else "szablon/v1",
        "generated_at": "2026-12-05T11:03:12Z",
    }
    content = {
        "headline": "BTC: ocena blisko równowagi przy podwyższonym ryzyku"
        if llm
        else "BTC: kierunek bez przewagi, ryzyko podwyższone",
        "summary": (
            "Większość agentów nie widzi przewagi kierunku, wyraźnie różnią się między sobą, "
            "a zmienność jest wysoka."
            if llm
            else "Ocena łączna platformy: brak przewagi kierunku, ryzyko podwyższone."
        ),
        "drivers": [
            {"text": "Agent trendu widzi dodatnie nachylenie średnich.", "evidence": [ev("trend")]},
            {
                "text": "Model ML ocenia kierunek blisko równowagi.",
                "evidence": [ev("ml_forecaster")],
            },
        ],
        "risks": ["Agenci wyraźnie różnią się w ocenie kierunku."],
        "invalidation": "Nowa ocena łączna po kolejnej pełnej świecy 1 h.",
        "confidence_text": "Niska: przewaga jednej strony jest mała.",
    }
    counter = {
        **block,
        "prompt": "adwokat/v1" if llm else "szablon/v1",
        "content": {
            "argument": "Reżim wysokiej zmienności w przeszłości często odwracał krótkie ruchy.",
            "evidence": [ev("regime")],
        },
    }
    return AssetNarrative(
        asset="BTC",
        horizon="1d",
        assessment_id=ASSESSMENT["assessment_id"],
        as_of=AS_OF,
        narrative={**block, "content": content},  # pyright: ignore[reportArgumentType]
        counterpoint=counter,  # pyright: ignore[reportArgumentType]
        note=narrative_route.NOTE,
        disclaimer=DISCLAIMER,
    ).model_dump(mode="json")


def chat(status: str) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    if status == "answered":
        answer = (
            "Ocena łączna BTC na dobę: brak przewagi kierunku przy podwyższonym ryzyku; "
            "agenci wyraźnie różnią się w ocenie kierunku."
        )
        steps = [
            {
                "tool": "ocena_aktywa",
                "label": "Ocena aktywa",
                "args": {"symbol": "BTC"},
                "ok": True,
            },
            {
                "tool": "metryki_agenta",
                "label": "Metryki agenta",
                "args": {"agent": "trend"},
                "ok": True,
            },
        ]
        evidence = [
            {"evidence_id": ev("trend"), "agent": "Agent trendu", "asset": "BTC"},
            {"evidence_id": ev("risk"), "agent": "Agent ryzyka", "asset": "BTC"},
        ]
    elif status == "general":
        # wiedza ogólna (ADR-0009, „Zmiany” 40): bez liczb rynku, bez kroków i dowodów
        answer = (
            "Stablecoin to kryptowaluta powiązana z kursem zwykłej waluty, zwykle dolara, "
            "więc jej cena prawie się nie zmienia. Przykładem jest USDT."
        )
    elif status == "declined":
        answer = llm_chat.declined_text(("BTC", "ETH"))
    else:
        answer = llm_chat.UNAVAILABLE_TEXT["disabled"]
    answered = status in {"answered", "general"}
    return ChatAnswer(
        status="answered" if answered else status,  # pyright: ignore[reportArgumentType]
        answer=answer,
        source=("general" if status == "general" else "data") if answered else None,
        evidence=evidence,  # pyright: ignore[reportArgumentType]
        steps=steps,  # pyright: ignore[reportArgumentType]
        note=chat_route.NOTE,
        disclaimer=DISCLAIMER,
    ).model_dump(mode="json")


# zdanie z okresem spoza listy (#291): tekst okresu liczy kod generatora, nie atrapa
PERIOD_SKIPPED_SENTENCE = "EMA 20/50 na ETH przez 45 dni, stop loss 5%"


def draft(status: str, *, period_skipped: bool = False) -> dict[str, Any]:
    request = None
    message: str | None = None
    defaults: list[str] = []
    invalid: list[str] = []
    if status == "ready":
        request = {
            "asset_id": ETH_ID,
            "start": "2025-12-05T00:00:00Z",
            "end": "2026-12-05T00:00:00Z",
            "strategy": {
                "type": "ema_cross",
                "fast": 20,
                "slow": 50,
                "stop_loss": 0.05,
                "take_profit": None,
            },
            "initial_capital": 10000.0,
            "costs": {"taker_fee": 0.001, "slippage": 0.0005},
        }
        defaults = ["initial_capital", "costs.taker_fee", "costs.slippage"]
        if period_skipped:
            defaults = ["period", *defaults]
    elif status == "declined":
        message = llm_gen.REFUSAL_TEXT["porada"]
    elif status == "invalid":
        message = llm_gen.INVALID_TEXT
        invalid = ["strategy.slow"]
    else:
        message = llm_gen.UNAVAILABLE_TEXT["disabled"]
    return StrategyDraftAnswer(
        status=status,  # pyright: ignore[reportArgumentType]
        message=message,
        request=request,  # pyright: ignore[reportArgumentType]
        defaults=defaults,
        invalid_fields=invalid,
        period_skipped=_skipped_text() if period_skipped else None,
        note=generator_route.NOTE,
        disclaimer=DISCLAIMER,
    ).model_dump(mode="json", exclude_none=False)


def _skipped_text() -> str:
    sentence = PERIOD_SKIPPED_SENTENCE
    found = llm_gen.parse_period(sentence, llm_gen.parse_numbers(sentence))
    return found.other_texts[0]


FILES: dict[str, Callable[[], dict[str, Any]]] = {
    "explanation-BTC": explanation,
    "narrative-BTC": lambda: narrative("llm"),
    "narrative-BTC-szablon": lambda: narrative("template"),
    "chat-answered": lambda: chat("answered"),
    "chat-general": lambda: chat("general"),
    "chat-declined": lambda: chat("declined"),
    "chat-unavailable": lambda: chat("unavailable"),
    "draft-ready": lambda: draft("ready"),
    "draft-period-skipped": lambda: draft("ready", period_skipped=True),
    "draft-declined": lambda: draft("declined"),
    "draft-invalid": lambda: draft("invalid"),
    "draft-unavailable": lambda: draft("unavailable"),
    "me": lambda: Me(role="user", created_at=AS_OF).model_dump(mode="json"),  # pyright: ignore[reportArgumentType]
}


def texts(body: object, skip: frozenset[str]) -> list[str]:
    if isinstance(body, str):
        return [body]
    if isinstance(body, dict):
        items = cast("dict[str, object]", body).items()
        return [t for k, v in items if k not in skip for t in texts(v, skip)]
    if isinstance(body, list):
        return [t for v in cast("list[object]", body) for t in texts(v, skip)]
    return []


SKIP = frozenset(
    {
        "evidence",
        "evidence_id",
        "assessment_id",
        "as_of",
        "generated_at",
        "model",
        "prompt",
        "source",
        "asset",
        "horizon",
        "status",
        "tool",
        "args",
        "label",
        "note",
        "disclaimer",
        "start",
        "end",
        "asset_id",
        "type",
        "feature",
        "description",
        "model_version",
        "space",
        "role",
        "created_at",
        "defaults",
        "invalid_fields",
        "request",
        "agent",
    }
)


def check_texts(name: str, body: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for t in texts(body, SKIP):
        out += [f"{name}: {p} ({t!r})" for p in language_problems(t)]
        out += [
            f"{name}: {p} ({t!r})"
            for p in universe_validator().text_problems(t, {"BTC", "ETH", "USDT"})
        ]
    return out


def main() -> int:
    check = "--check" in sys.argv
    errors: list[str] = []
    for name, build in FILES.items():
        body = build()
        errors += check_texts(name, body)
        text = json.dumps(body, ensure_ascii=False, indent=2) + "\n"
        path = FIX / f"{name}.json"
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                errors.append(f"{path.name}: inny niż wynik skryptu (uruchom bez --check)")
        else:
            path.write_text(text, encoding="utf-8")
    for e in errors:
        print(f"FAIL {e}")
    if not errors:
        print(f"PASS atrapy AI ({len(FILES)} plików) z kodu platformy")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
