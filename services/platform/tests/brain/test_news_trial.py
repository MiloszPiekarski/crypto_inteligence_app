"""Uruchamiacz płatnej próby analityka newsów, sprawdzony na atrapie modelu i za darmo."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import news_trial
import pytest
from news_eval import SETS, Title, load
from news_trial import MAX_FAULTS, MAX_S, MAX_USD, PAUSE_S, main

from goatcash.brain._impl.news import RUNS, Answer
from goatcash.brain._impl.news_model import news_config
from goatcash.llm.api import Completion, ProviderError, QueueProvider, Request

TITLES = {t.item.title: t for path in SETS.values() for t in load(path)}
ALL = len(TITLES)
CAP = ["--cap-usd", "0.5"]


def about(request: Request) -> Title:
    text = str(request.messages[0]["content"])
    data = json.loads(text.removeprefix("<dane>\n").removesuffix("\n</dane>"))
    return TITLES[data["tytul"]]


def said(answer: Answer, tokens: int = 40) -> Completion:
    text = answer.model_dump_json()
    return Completion(({"type": "text", "text": text},), "end_turn", 900, tokens, "atrapa")


def answer(event: str, coins: tuple[str, ...]) -> Answer:
    return Answer.model_validate(
        {"coins": list(coins), "event": event, "lean": "down", "strength": 3, "urgent": True}
    )


CALM = Answer(coins=[], event="market", lean="none", strength=1, urgent=False)


def good(request: Request) -> Completion:
    t = about(request)
    return said(CALM if t.event is None else answer(t.event, t.coins))


def go(
    tmp_path: Path, script: Callable[[Request], Any]
) -> tuple[int, dict[str, Any], str, QueueProvider, list[float]]:
    provider, slept = QueueProvider(script), list[float]()
    out, summary = tmp_path / "o.json", tmp_path / "s.md"
    argv = [*CAP, "--out", str(out), "--summary", str(summary)]
    code = main(argv, provider, slept.append)
    return code, json.loads(out.read_text("utf-8")), summary.read_text("utf-8"), provider, slept


def test_perfect_model_passes_and_every_title_is_asked_five_times(tmp_path: Path) -> None:
    code, data, text, provider, slept = go(tmp_path, good)
    assert (code, slept) == (0, [])
    assert len(provider.requests) == ALL * RUNS
    assert set(data["tytuly"]) == set(TITLES)
    model = news_config().role("news").model
    assert data["koszt_usd"] == pytest.approx(
        ALL * RUNS * (900 * model.input_usd_per_mtok + 40 * model.output_usd_per_mtok) / 1e6
    )
    assert "| v1 | 28 z 28 | 0 z 52 | 0 | 0 | spełnione |" in text
    assert "| v2 | 0 z 0 | 0 z 100 | 0 | 0 | spełnione |" in text


def test_false_holds_on_real_titles_fail_although_the_invented_set_passes(tmp_path: Path) -> None:
    """Sześć z stu prawdziwych tytułów: razem z wymyślonymi byłoby poniżej 5%."""
    bad = [t.item.title for t in load(SETS["v2"])][:6]

    def reply(request: Request) -> Completion:
        t = about(request)
        return said(answer("hack", t.coins)) if t.item.title in bad else good(request)

    code, data, text, *_ = go(tmp_path, reply)
    assert (code, data["kod"]) == (1, 1)
    assert "| v1 | 28 z 28 | 0 z 52 | 0 | 0 | spełnione |" in text
    assert "| v2 | 0 z 0 | 6 z 100 | 0 | 0 | NIE |" in text
    assert text.count("- bez powodu: ") == 6


def test_silent_model_fails_and_the_report_names_what_was_missed(tmp_path: Path) -> None:
    code, _, text, *_ = go(tmp_path, lambda _: said(CALM))
    assert code == 1
    assert text.count("- przeoczony (") == 28


def test_unreadable_answers_are_a_grade_not_a_break(tmp_path: Path) -> None:
    def reply(request: Request) -> Completion:
        return Completion(({"type": "text", "text": "nie wiem"},), "end_turn", 900, 5, "atrapa")

    code, data, _, provider, slept = go(tmp_path, reply)
    assert (code, data["przerwa"], slept) == (1, "", [])
    assert len(provider.requests) == ALL * 2  # pierwsza zła odpowiedź i jedno ponowienie bramki


def test_short_outage_does_not_change_the_grade(tmp_path: Path) -> None:
    left = [2]

    def reply(request: Request) -> Any:
        if left[0]:
            left[0] -= 1
            raise ProviderError("server", "x")
        return good(request)

    code, data, _, _, slept = go(tmp_path, reply)
    assert (code, slept) == (0, [PAUSE_S] * 2)
    assert data["awarie"] == ["server"] * 2


def test_long_outage_ends_without_a_grade(tmp_path: Path) -> None:
    def reply(_: Request) -> Any:
        raise ProviderError("rejected", "HTTP 401")

    code, data, text, provider, _ = go(tmp_path, reply)
    assert (code, data["przerwa"]) == (2, "breaker")
    assert len(provider.requests) == 3
    assert "bez oceny" in text
    assert "spełnione" not in text


def test_expensive_model_stops_at_the_limit_without_a_grade(tmp_path: Path) -> None:
    def reply(request: Request) -> Completion:
        t = about(request)
        body = (CALM if t.event is None else answer(t.event, t.coins)).model_dump_json()
        return Completion(({"type": "text", "text": body},), "end_turn", 20_000, 200, "atrapa")

    code, data, *_ = go(tmp_path, reply)
    assert (code, data["przerwa"]) == (2, "budget")
    assert 0.4 < data["koszt_usd"] <= MAX_USD


def test_scattered_outages_end_without_a_grade_and_keep_the_answers(tmp_path: Path) -> None:
    asked = [0]

    def reply(request: Request) -> Any:
        asked[0] += 1
        if asked[0] % 20 == 0:
            raise ProviderError("server", "x")
        return good(request)

    code, data, text, *_ = go(tmp_path, reply)
    assert (code, data["kod"], len(data["awarie"])) == (2, 2, MAX_FAULTS)
    assert 20 < len(data["tytuly"]) < ALL
    assert "za dużo awarii" in text


def test_slow_model_ends_with_a_report_before_the_workflow_is_killed(tmp_path: Path) -> None:
    now = [0.0]

    def reply(request: Request) -> Completion:
        now[0] += 10
        return good(request)

    out = tmp_path / "o.json"
    assert main([*CAP, "--out", str(out)], QueueProvider(reply), clock=lambda: now[0]) == 2
    data = json.loads(out.read_text("utf-8"))
    assert data["przerwa"] == "limit czasu"
    assert len(data["tytuly"]) == MAX_S / (10 * RUNS)


@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError])
def test_interrupted_trial_keeps_paid_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[BaseException]
) -> None:
    real, left = news_trial.analyse, [50]

    def analyse(*args: Any) -> Any:
        left[0] -= 1
        if left[0] < 0:
            raise error
        return real(*args)

    monkeypatch.setattr(news_trial, "analyse", analyse)
    out = tmp_path / "o.json"
    argv = [*CAP, "--out", str(out)]
    if error is RuntimeError:
        assert main(argv, QueueProvider(good)) == 2
    else:
        with pytest.raises(KeyboardInterrupt):
            main(argv, QueueProvider(good))
    data = json.loads(out.read_text("utf-8"))
    assert len(data["tytuly"]) == 50
    assert data["kod"] == (2 if error is RuntimeError else None)
    assert data["koszt_usd"] > 0


def test_unanswered_titles_are_named_even_when_the_limits_hold(tmp_path: Path) -> None:
    lost = load(SETS["v2"])[0].item.title

    def reply(request: Request) -> Completion:
        if about(request).item.title == lost:
            return Completion(({"type": "text", "text": "?"},), "end_turn", 900, 5, "atrapa")
        return good(request)

    code, _, text, *_ = go(tmp_path, reply)
    assert code == 0
    assert f"Ocenione tytuły: {ALL - 1} z {ALL}" in text
    assert f"- bez odpowiedzi: `{lost}`" in text


def test_empty_set_is_not_a_pass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    empty = tmp_path / "v.yaml"
    empty.write_text("hold: {}\npass: {}\n", encoding="utf-8")
    provider = QueueProvider(good)
    monkeypatch.setattr(news_trial, "SETS", {**SETS, "v2": empty})
    assert main(CAP, provider) == 2
    assert provider.requests == []


def test_nothing_is_asked_above_the_limit_or_without_a_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    provider = QueueProvider(good)
    for cap in ("0", "-1", "0.51", "nan"):
        assert main([f"--cap-usd={cap}"], provider) == 2
    assert main(["--cap-usd", "0.1"], provider) == 2  # za mało na wszystkie tytuły
    assert provider.requests == []
    monkeypatch.setattr(news_trial, "provider_from_env", lambda: None)
    assert main(CAP) == 2
    assert "brak ANTHROPIC_API_KEY" in capsys.readouterr().out
