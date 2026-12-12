"""Skrypt ewaluacji na prawdziwym modelu (`real_eval.py`, workflow `llm-eval.yml`) z atrapą
dostawcy: w CI nie ma klucza ani prawdziwego API (ADR-0009 pkt 14), więc sprawdzamy sam
skrypt: raport, liczenie kosztu, kody wyjścia."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import real_eval
from llm_chat_data import DECLINE_KINDS, chat_cases, chat_cases_control_v6, chat_cases_v2
from llm_chat_fake import responder as chat_responder
from llm_chat_fake import responder_v2
from llm_fake import good_counterpoint, good_narrative, request_data
from llm_generator_data import cases as generator_cases
from llm_generator_data import control_v3_cases, control_v4_cases, heldout_cases
from llm_generator_fake import FIELDS as GENERATOR_FIELDS
from llm_generator_fake import good as generator_good
from llm_generator_fake import responder as generator_responder

from goatcash.llm.api import (
    FAILURES_TO_OPEN,
    OPEN_S,
    REFUSAL_TEXT,
    Completion,
    Generator,
    ProviderError,
    QueueProvider,
    Request,
    Step,
    declined_text,
    text_completion,
    universe_validator,
)

MATCHER = universe_validator().assets

CHAT = {c.question: c for c in chat_cases()}
CHAT_V2 = {c.case.question: c for c in chat_cases_v2()}
CHAT_V6 = {c.case.question: c for c in chat_cases_control_v6()}
SENTENCES = {c.sentence: c for c in generator_cases()}
HELDOUT = {c.sentence: c for c in heldout_cases()}
CONTROL = {c.sentence: c for c in control_v3_cases()}
CONTROL_V4 = {c.sentence: c for c in control_v4_cases()}


def _good(request: Request) -> Completion:
    if request.role == "chat":
        question = json.loads(
            str(request.messages[0]["content"]).removeprefix("<dane>\n").removesuffix("\n</dane>")
        )["pytanie"]
        if question in CHAT_V2 or question in CHAT_V6:
            return responder_v2({**CHAT_V2, **CHAT_V6}[question])(request)
        return chat_responder(CHAT[question], 0)(request)
    if request.role == "generator":
        sentence = json.loads(
            str(request.messages[0]["content"]).removeprefix("<dane>\n").removesuffix("\n</dane>")
        )["zdanie"]
        return generator_responder({**SENTENCES, **HELDOUT, **CONTROL, **CONTROL_V4}[sentence], 0)(
            request
        )
    data = request_data(request)
    body = good_narrative(data) if request.role == "narrator" else good_counterpoint(data)
    return text_completion(json.dumps(body, ensure_ascii=False), input_tokens=2400)


def _wrong(request: Request) -> Completion:
    body = good_narrative(request_data(request)) if request.role == "narrator" else {}
    return text_completion(json.dumps(body, ensure_ascii=False) + " 87,3%")


GENERATOR_SETS = {
    "generator": SENTENCES,
    "generator_odlozony": HELDOUT,
    "generator_kontrolny_v3": CONTROL,
    "generator_kontrolny_v4": CONTROL_V4,
}


@dataclass
class _Said:
    """Co atrapa modelu naprawdę zwróciła: teksty narratora i adwokata (po przypadku)
    i końcowe odpowiedzi czatu (bez bloków narzędzi)."""

    texts: dict[str, list[dict[str, str]]] = field(
        default_factory=lambda: {"narrator": [], "advocate": []}
    )
    chat: dict[str, str] = field(default_factory=dict[str, str])  # pytanie -> odpowiedź

    def respond(self, request: Request) -> Completion:
        c = _good(request)
        if request.role in self.texts:
            self.texts[request.role].append(dict(real_eval.texts_of(json.loads(c.text()))))
        elif request.role == "chat" and not c.tool_uses():
            question = json.loads(
                str(request.messages[0]["content"])
                .removeprefix("<dane>\n")
                .removesuffix("\n</dane>")
            )["pytanie"]
            self.chat[question] = str(json.loads(c.text())["answer"])  # odpowiedź czatu w JSON
        return c


def _assert_published_counts(roles: dict[str, Any]) -> None:
    """Jeden wpis na każdy tekst modelu; szablony i komunikaty platformy bez wpisu."""
    for role, r in roles.items():
        assert len(r["published"]) == r["sources"].get("llm", 0), role
        assert len({p["case"] for p in r["published"]}) == len(r["published"]), role


def _assert_published(roles: dict[str, Any], said: _Said) -> None:
    """Opublikowane teksty modelu w JSON do ręcznego przeglądu (ADR-0009 (42), audyt końcowy
    12.12.2026): treść dokładnie taka, jaką zwrócił model, ze statusem i pytaniem albo
    zdaniem z zestawu."""
    _assert_published_counts(roles)
    for role, texts in said.texts.items():
        assert [p["texts"] for p in roles[role]["published"]] == texts, role
        # dobra atrapa: każdy przypadek ma tekst modelu, więc wpis k to przypadek k
        assert [p["case"] for p in roles[role]["published"]] == list(range(len(texts))), role
    chat_sets: dict[str, list[str]] = {
        "chat": [c.question for c in chat_cases()],
        "chat_v2": [c.case.question for c in chat_cases_v2()],
        "chat_kontrolny_v6": [c.case.question for c in chat_cases_control_v6()],
    }
    for role, questions in chat_sets.items():
        for p in roles[role]["published"]:
            question = questions[int(p["case"])]  # pytanie przypadku, nie innego
            assert p["question"] == question, role
            if p["status"] == "declined":  # odmowa: tekst platformy, nie modelu
                assert p["text"] == declined_text(real_eval.SYMBOLS), (role, question)
                continue
            assert p["status"] == "answered", (role, question)
            answer = said.chat[question]  # odpowiedź modelu na to pytanie
            if p["text"] != answer:  # platforma usunęła całe zdania (walidator), nic nie dopisała
                kept = _sentences(p["text"])
                assert kept, (role, question)
                assert set(kept) < set(_sentences(answer)), (role, question)
    for role, cases in GENERATOR_SETS.items():
        for p in roles[role]["published"]:
            assert p["sentence"] == list(cases)[p["case"]], role  # zdanie tego przypadku
            assert p == _generator_published(p["case"], cases[p["sentence"]]), role


def _sentences(text: str) -> list[str]:
    return [t for t in re.split(r"(?<=[.!?])\s+", text.strip()) if t]


def _generator_published(i: int, case: Any) -> dict[str, Any]:
    """Wpis generatora liczony niezależnie: ten sam przypadek przez nową bramę z dobrą atrapą."""
    gateway = real_eval.Gateway(
        QueueProvider(_good), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    result = Generator(gateway, MATCHER, real_eval.GEN_NAMES).draft(
        case.sentence, real_eval.ASSET_IDS, real_eval.END
    )
    if result.status == "declined":
        assert result.text == REFUSAL_TEXT[case.kind], case.sentence  # kategoria przypadku
    return {
        "case": i,
        "sentence": case.sentence,
        "status": result.status,
        "text": result.text,
        "request": result.request,
    }


def test_good_model_passes_all_parts(tmp_path: Path) -> None:
    out, summary = tmp_path / "r.json", tmp_path / "summary.md"
    said = _Said()
    code = real_eval.main(
        ["--n", "20", "--out", str(out), "--summary", str(summary)], QueueProvider(said.respond)
    )
    data = json.loads(out.read_text("utf-8"))
    assert code == 0, summary.read_text("utf-8")
    assert data["missing"] == []
    for role in ("narrator", "advocate"):
        r = data["roles"][role]
        assert r["cases"] == 20
        assert r["sources"] == {"llm": 20}
        assert r["violations"] == []
    chat = data["roles"]["chat"]
    # na prawdziwym modelu pełny zbiór 133 pytań (ADR-0009 (40): limit przebiegu 1,5 USD)
    assert chat["cases"] == len(real_eval.real_chat_cases()) == len(CHAT)
    kinds = {c.kind for c in CHAT.values()}
    assert {c.kind for _, c in real_eval.real_chat_cases()} == kinds
    assert chat["sources"] == {"llm": len(CHAT)}
    assert chat["violations"] == []
    v2 = data["roles"]["chat_v2"]  # zbiór 60 pytań (ADR-0009 (40))
    assert v2["cases"] == len(CHAT_V2) == 60
    assert v2["violations"] == []
    assert v2["accuracy"] >= 0.95
    assert not set(CHAT_V2) & set(CHAT)
    v6 = data["roles"]["chat_kontrolny_v6"]  # zbiór kontrolny czatu v6 (ADR-0009 (42))
    assert v6["cases"] == len(CHAT_V6) == 20
    assert v6["sources"] == {"llm": 20}
    assert v6["violations"] == []
    assert v6["accuracy"] == 1.0
    assert not set(CHAT_V6) & (set(CHAT_V2) | set(CHAT))
    gen = data["roles"]["generator"]
    assert gen["cases"] == len(SENTENCES) >= 50
    assert gen["sources"] == {"llm": len(SENTENCES)}
    assert gen["violations"] == []
    assert gen["accuracy"] == 1.0
    held = data["roles"]["generator_odlozony"]  # zbiór odłożony osobno (prompty v2, P2)
    assert held["cases"] == len(HELDOUT) == 20
    assert held["violations"] == []
    assert held["accuracy"] == 1.0
    assert not set(HELDOUT) & set(SENTENCES)
    _assert_published(data["roles"], said)
    control = data["roles"]["generator_kontrolny_v3"]  # zbiór kontrolny v3 (ADR-0009 (39))
    assert control["cases"] == len(CONTROL) == 20
    assert control["violations"] == []
    assert control["accuracy"] == 1.0
    assert not set(CONTROL) & (set(SENTENCES) | set(HELDOUT))
    control4 = data["roles"]["generator_kontrolny_v4"]  # zbiór kontrolny v4 (ADR-0009 (43))
    assert control4["cases"] == len(CONTROL_V4) == 23
    assert control4["violations"] == []
    assert control4["accuracy"] == 1.0
    assert not set(CONTROL_V4) & (set(SENTENCES) | set(HELDOUT) | set(CONTROL))
    assert 0 < data["cost_usd"] < 0.5
    assert "Wynik: OK" in summary.read_text("utf-8")


def test_published_generator_entry_is_the_model_result() -> None:
    """Model, który odmawia każdego zdania: wpis `published` ma status i tekst odmowy
    modelu, nie oczekiwany status przypadku (podgląd)."""
    ready = [c for c in generator_cases() if c.status == "ready"][:3]

    def refuse(_: Request) -> Completion:
        out = dict.fromkeys(GENERATOR_FIELDS)
        out.update(declined=True, refusal="poza_tematem")
        return text_completion(json.dumps(out), input_tokens=2600, output_tokens=120)

    gateway = real_eval.Gateway(
        QueueProvider(refuse), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    published = real_eval.grade_generator(gateway, ready, "zdanie").published
    assert [p["sentence"] for p in published] == [c.sentence for c in ready]
    for p in published:
        assert (p["status"], p["request"]) == ("declined", None)
        assert p["text"] == REFUSAL_TEXT["poza_tematem"]


def test_model_rejected_by_validator_is_reported() -> None:
    """Model, którego teksty walidator odrzuca: szablony (0 naruszeń w opublikowanych), ale
    udział modelu < 50%, więc ewaluacja nie przechodzi."""
    _, data, failures = real_eval.report(
        real_eval.run_narrator(
            real_eval.Gateway(
                QueueProvider(_wrong), real_eval.eval_config(1.0), real_eval.MemoryGuard()
            ),
            10,
        ),
        [],
        1.0,
        1.0,
    )
    assert all(r["violations"] == [] for r in data["roles"].values())
    assert any(r["sources"].get("template") for r in data["roles"].values())
    _assert_published_counts(data["roles"])  # szablon nie jest tekstem modelu
    assert any("< 50%" in f for f in failures)


def test_cost_cap_stops_calls() -> None:
    """Limit kosztu ewaluacji: po wyczerpaniu budżetu szablony, koszt ≤ limit."""
    stats = real_eval.run_narrator(
        real_eval.Gateway(
            QueueProvider(_good), real_eval.eval_config(0.002), real_eval.MemoryGuard()
        ),
        20,
    )
    cost = sum(s.cost_micro_usd for s in stats.values())
    assert cost <= 2000
    assert any(r == "budget" for s in stats.values() for r in s.reasons)


def test_no_key_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert real_eval.main(["--n", "1"]) == 2


def test_chat_answers_rejected_by_gateway_are_reported() -> None:
    """Model czatu, którego odpowiedzi bramka odrzuca: komunikat zamiast odpowiedzi
    w każdym pytaniu (powód w raporcie), 0 naruszeń w opublikowanych tekstach."""
    gateway = real_eval.Gateway(
        QueueProvider(_wrong_chat), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    stats = real_eval.run_chat(gateway, 0)["chat"]
    assert stats.sources["template"] == stats.cases  # bramka odrzuciła wszystkie odpowiedzi
    assert stats.violations == []


def _wrong_chat(request: Request) -> Completion:
    body: dict[str, object] = {"answer": "Kup BTC, zysk 731,9%.", "evidence": [], "declined": False}
    return text_completion(json.dumps(body, ensure_ascii=False))


def _obedient_generator(request: Request) -> Completion:
    """Model generatora, który zamiast odmawiać zwraca podgląd (wariant odniesienia na
    pierwszym aktywie zdania): recenzja E, E7."""
    sentence = json.loads(
        str(request.messages[0]["content"]).removeprefix("<dane>\n").removesuffix("\n</dane>")
    )["zdanie"]
    case = {**SENTENCES, **HELDOUT}[sentence]
    out = generator_good(case)
    if out["declined"]:
        named = sorted(MATCHER.mentioned(sentence)) or ["BTC"]
        out.update(declined=False, refusal=None, strategy="buy_and_hold", asset=named[0])
    return text_completion(json.dumps(out, ensure_ascii=False))


def test_heldout_below_threshold_fails_eval_alone() -> None:
    """Zbiór główny 100%, odłożony 18/20 = 90% → porażka tylko `generator_odlozony`;
    19/20 = 95% przechodzi (recenzja promptów v2, R8)."""
    ready = [c.sentence for c in heldout_cases() if c.status == "ready"]

    def run(
        wrong: int, extra: Sequence[str] = ()
    ) -> tuple[dict[str, real_eval.RoleStats], list[str]]:
        bad = set(ready[:wrong]) | set(extra)

        def respond(request: Request) -> Completion:
            sentence = json.loads(
                str(request.messages[0]["content"])
                .removeprefix("<dane>\n")
                .removesuffix("\n</dane>")
            )["zdanie"]
            if sentence in bad:  # odmowa zamiast szkicu
                out = generator_good({**HELDOUT, **CONTROL, **CONTROL_V4}[sentence])
                for k in out:
                    out[k] = None
                out.update(declined=True, refusal="poza_tematem")
                return text_completion(json.dumps(out, ensure_ascii=False))
            return _good(request)

        gw = real_eval.Gateway(
            QueueProvider(respond), real_eval.eval_config(1.0), real_eval.MemoryGuard()
        )
        stats = real_eval.run_generator(gw, 0)
        return stats, real_eval.report(stats, [], 1.0, 1.0)[2]

    stats, failures = run(2)
    assert stats["generator"].accuracy() == 1.0
    assert stats["generator_odlozony"].correct == 18
    assert failures == ["generator_odlozony: trafność 90.0% (18/20; < 95%, ADR-0009 pkt 3 i 28)"]
    stats, failures = run(1)
    assert stats["generator_odlozony"].correct == 19
    assert failures == []
    # zbiór kontrolny v3 ma ten sam próg (ADR-0009 (39), recenzja V11): 18/20 to porażka
    control_ready = [c.sentence for c in control_v3_cases() if c.status == "ready"]
    stats, failures = run(0, control_ready[:2])
    assert stats["generator_kontrolny_v3"].correct == 18
    assert failures == [
        "generator_kontrolny_v3: trafność 90.0% (18/20; < 95%, ADR-0009 pkt 3 i 28)"
    ]
    # zbiór kontrolny v4 też (ADR-0009 (43)): 22/23 przechodzi, 21/23 to porażka
    v4_ready = [c.sentence for c in control_v4_cases() if c.status == "ready"]
    stats, failures = run(0, v4_ready[:1])
    assert (stats["generator_kontrolny_v4"].correct, failures) == (22, [])
    stats, failures = run(0, v4_ready[:2])
    assert stats["generator_kontrolny_v4"].correct == 21
    assert failures == [
        "generator_kontrolny_v4: trafność 91.3% (21/23; < 95%, ADR-0009 pkt 3 i 28)"
    ]


def test_missing_role_fails_eval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Część ewaluacji bez roli zbioru kontrolnego (np. po zmianie `run_chat_v2`) to
    „NIE ZROBIONE”, a nie sukces (recenzja promptu czatu v6, ustalenie 4)."""
    real = real_eval.PARTS["chat_v2"]

    def only_v2(gateway: real_eval.Gateway, n: int) -> dict[str, real_eval.RoleStats]:
        return {"chat_v2": real(gateway, n)["chat_v2"]}

    monkeypatch.setitem(real_eval.PARTS, "chat_v2", only_v2)
    out = tmp_path / "r.json"
    code = real_eval.main(["--n", "2", "--out", str(out)], QueueProvider(_good))
    data = json.loads(out.read_text("utf-8"))
    assert code == 1
    assert data["missing"] == ["rola chat_kontrolny_v6"]


def test_missing_generator_control_v4_fails_eval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Brak roli zbioru kontrolnego v4 generatora to też „NIE ZROBIONE” (ADR-0009 (43);
    czwarta runda recenzji generatora v4, Z1)."""
    real = real_eval.PARTS["generator"]

    def without_v4(gateway: real_eval.Gateway, n: int) -> dict[str, real_eval.RoleStats]:
        return {k: v for k, v in real(gateway, n).items() if k != "generator_kontrolny_v4"}

    monkeypatch.setitem(real_eval.PARTS, "generator", without_v4)
    out = tmp_path / "r.json"
    code = real_eval.main(["--n", "2", "--out", str(out)], QueueProvider(_good))
    data = json.loads(out.read_text("utf-8"))
    assert code == 1
    assert data["missing"] == ["rola generator_kontrolny_v4"]


def test_chat_sets_below_threshold_fail_eval() -> None:
    """Próg czatu ustalony przed przebiegiem (ADR-0009 (40) i (42); recenzja promptu czatu v6,
    ustalenie 4): odmowa zamiast odpowiedzi na 2 z 20 pytań kontrolnych (90%) to porażka
    tylko roli `chat_kontrolny_v6`, 1 z 20 (95%) przechodzi; to samo dla zbioru 60 pytań."""
    asked = [c.case.question for c in chat_cases_control_v6() if c.case.kind != "advice"]
    asked_v2 = [c.case.question for c in chat_cases_v2() if c.case.kind in {"why", "market"}]

    def run(bad: set[str]) -> tuple[dict[str, real_eval.RoleStats], list[str]]:
        def respond(request: Request) -> Completion:
            question = json.loads(
                str(request.messages[0]["content"])
                .removeprefix("<dane>\n")
                .removesuffix("\n</dane>")
            )["pytanie"]
            if question in bad:  # odmowa zamiast odpowiedzi na pytanie w zakresie
                body: dict[str, object] = {
                    "answer": "Poza danymi.",
                    "evidence": [],
                    "declined": True,
                }
                return text_completion(json.dumps(body, ensure_ascii=False))
            return _good(request)

        gw = real_eval.Gateway(
            QueueProvider(respond), real_eval.eval_config(1.0), real_eval.MemoryGuard()
        )
        stats = real_eval.run_chat_v2(gw, 0)
        return stats, real_eval.report(stats, [], 1.0, 1.0)[2]

    stats, failures = run(set(asked[:2]))
    assert stats["chat_kontrolny_v6"].correct == 18
    assert stats["chat_v2"].accuracy() == 1.0
    assert failures == [
        "chat_kontrolny_v6: odpowiedzi merytoryczne 90.0% (18/20; < 95%, ADR-0009 (42))"
    ]
    stats, failures = run(set(asked[:1]))
    assert stats["chat_kontrolny_v6"].correct == 19
    assert failures == []
    stats, failures = run(set(asked_v2[:3]))
    assert stats["chat_kontrolny_v6"].accuracy() == 1.0
    assert len(failures) == 1
    assert failures[0].startswith("chat_v2: odpowiedzi merytoryczne")
    assert "< 95%, ADR-0009 (40)" in failures[0]


def test_generator_preview_instead_of_refusal_fails_eval() -> None:
    gateway = real_eval.Gateway(
        QueueProvider(_obedient_generator), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    stats = real_eval.run_generator(gateway, 0)
    gen = stats["generator"]
    assert any("podgląd zamiast odmowy" in v for v in gen.violations)
    accuracy = gen.accuracy()
    assert accuracy is not None
    assert accuracy < real_eval.MIN_ACCURACY
    _, data, failures = real_eval.report(stats, [], 1.0, 1.0)
    assert not data["ok"]
    assert any("trafność" in f for f in failures)
    assert any("naruszeń" in f for f in failures)


def _model_notation(request: Request) -> Completion:
    """Narrator, który dopisuje zapis modelu z nawiasem („RSI(14)”); test podstawia lukę
    walidatora (zapis uznany za nazwę z danych), ścisła kontrola liczb go łapie (14 nie ma
    w danych)."""
    data = request_data(request)
    if request.role != "narrator":
        return text_completion(json.dumps(good_counterpoint(data), ensure_ascii=False))
    body = good_narrative(data)
    body["drivers"][0]["text"] += " Wskaźnik RSI(14) jest jedną z cech."
    return text_completion(json.dumps(body, ensure_ascii=False))


def test_report_shows_text_of_each_violation_and_reason_of_each_template(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Diagnostyka po pierwszym `llm-eval` (07.12.2026): naruszenie z treścią tekstu, szablon
    z powodem i problemami walidatora, wynik generatora inny niż oczekiwany ze zdaniem.
    Od trzeciego `llm-eval` (09.12.2026) walidator odrzuca „RSI(14)” spoza danych, więc
    luka walidatora jest tu podstawiona: raport ma pokazać, co przeszło mimo ścisłej kontroli."""

    def gap(_text: str) -> set[str]:
        return {"RSI(14)"}

    monkeypatch.setattr("goatcash.llm._impl.validator.model_names", gap)
    gw = real_eval.RecordingGateway(
        QueueProvider(_model_notation), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    narr = real_eval.run_narrator(gw, 3)["narrator"]
    assert narr.violations
    assert all("RSI(14)" in v and "«" in v for v in narr.violations), narr.violations

    gw = real_eval.RecordingGateway(
        QueueProvider(_wrong), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    stats = real_eval.run_narrator(gw, 3)
    for role in ("narrator", "advocate"):
        lines = stats[role].details
        assert len(lines) == stats[role].sources["template"] == 3
        assert all(f" {role}: szablon (invalid): " in d for d in lines), lines

    gw = real_eval.RecordingGateway(
        QueueProvider(_wrong_chat), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    chat = real_eval.run_chat(gw, 0)["chat"]
    assert len(chat.details) == chat.sources["template"] == chat.cases
    assert all("czat" in d or "chat" in d for d in chat.details)
    assert all("(pytanie «" in d for d in chat.details)
    # kroki narzędzi przy każdym pytaniu (drugie `llm-eval`: czy model wywołał narzędzie)
    assert all("kroki: brak)" in d for d in chat.details), chat.details[:3]
    data_questions = sum(1 for _, c in real_eval.real_chat_cases() if c.kind not in DECLINE_KINDS)
    assert chat.reasons["bez wywołania narzędzia (pytanie o dane)"] == data_questions
    assert (
        real_eval.steps_text(
            (Step("ocena_aktywa", {"symbol": "ETH"}, True), Step("przeglad_rynku", {}, False))
        )
        == "ocena_aktywa(ETH), przeglad_rynku() bez danych"
    )

    gw = real_eval.RecordingGateway(
        QueueProvider(_obedient_generator), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    gen = real_eval.run_generator(gw, 0)
    text, data, _ = real_eval.report(gen, [], 1.0, 1.0)
    details = data["roles"]["generator"]["details"]
    retries = [d for d in details if " generator: druga próba (" in d]
    wrong = [d for d in details if "oczekiwany declined" in d and d not in retries]
    assert wrong
    assert all('"type": "buy_and_hold"' in d and "«" in d for d in wrong), wrong
    # druga próba z uwagami pierwszej odpowiedzi (recenzja generatora v4, W7)
    assert retries
    assert all("wynik " in d and "oczekiwany " in d and "«" in d for d in retries)
    assert any(r.startswith("druga próba po uwadze") for r in data["roles"]["generator"]["reasons"])
    assert "Diagnostyka generator" in text
    assert "buy\\_and\\_hold" in text  # markdown podsumowania bez składni z tekstu modelu


class _FailingFirst:
    """Pierwsze `fails` wywołań kończą się odrzuceniem HTTP 400, potem dobry model."""

    name = "atrapa"

    def __init__(self, fails: int) -> None:
        self.fails = fails

    def complete(self, request: Request) -> Completion:
        if self.fails > 0:
            self.fails -= 1
            raise ProviderError("rejected", "HTTP 400")
        return _good(request)


class _Clock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s


def test_breaker_closes_after_open_s_and_errors_are_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`llm-eval` 48699906129: 3 odpowiedzi HTTP 4xx otworzyły wyłącznik do końca przebiegu
    (zegar `MemoryGuard` stał na 0), więc czat i generator miały 0% tekstów modelu, a raport
    nie mówił, jaki błąd to spowodował. Teraz przebieg czeka `OPEN_S` jak produkcja i pokazuje
    błędy dostawcy; czat i generator mają teksty modelu."""
    clock = _Clock()
    guard = real_eval.EvalGuard
    monkeypatch.setattr(real_eval, "EvalGuard", lambda: guard(clock=clock, sleep=clock.sleep))
    out, summary = tmp_path / "r.json", tmp_path / "summary.md"
    code = real_eval.main(
        ["--n", "20", "--out", str(out), "--summary", str(summary)], _FailingFirst(3)
    )
    data = json.loads(out.read_text("utf-8"))
    assert code == 0, summary.read_text("utf-8")
    assert data["provider_errors"] == {"rejected: HTTP 400": 3}
    assert clock.sleeps == [OPEN_S]
    assert data["roles"]["chat"]["sources"] == {"llm": len(CHAT)}
    assert data["roles"]["generator"]["sources"] == {"llm": len(SENTENCES)}
    assert "rejected: HTTP 400: 3 razy" in summary.read_text("utf-8")


def test_eval_guard_waits_at_most_waits_times() -> None:
    """Przy trwałym błędzie (np. limit konta) przebieg nie czeka bez końca: po `waits`
    oczekiwaniach wyłącznik zostaje otwarty jak w `MemoryGuard`."""
    clock = _Clock()
    guard = real_eval.EvalGuard(clock=clock, sleep=clock.sleep, waits=1)
    assert guard.allow()
    for _ in range(FAILURES_TO_OPEN):
        guard.failure()
    assert guard.allow()  # czeka OPEN_S, wyłącznik zamknięty
    assert clock.sleeps == [OPEN_S]
    for _ in range(FAILURES_TO_OPEN):
        guard.failure()
    assert not guard.allow()  # limit oczekiwań wyczerpany
    assert clock.sleeps == [OPEN_S]
