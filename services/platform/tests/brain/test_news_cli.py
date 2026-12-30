"""Usługa analityka newsów (BA6, część 3) na atrapie modelu: co kosztuje, a co nie."""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest

from goatcash.brain.__main__ import main
from goatcash.brain._impl import news_cli, news_model
from goatcash.brain._impl.news import RUNS, Answer, NewsItem, NewsRecord
from goatcash.brain._impl.news_cli import count, run_loop, why_off
from goatcash.brain._impl.news_model import DAY_MS, MAX_TRIES, REST_MS, Analyst, news_config
from goatcash.brain._impl.service import URL_VAR
from goatcash.llm._impl.guard import FAILURE_WINDOW_S
from goatcash.llm.api import (
    MAX_ATTEMPTS,
    SDK_RETRIES,
    Completion,
    Gateway,
    MemoryGuard,
    ProviderError,
    QueueProvider,
    Request,
)
from goatcash.stream.api import RawArchive

NOW = 1_800_000_000_000
FIND = news_cli.finder()
HACK = Answer(coins=["ETH-USDT"], event="hack", lean="down", strength=3, urgent=True)
KEY = "ANTHROPIC_API_KEY"


def item(title: str = "Ethereum bridge hacked", at: int = NOW) -> NewsItem:
    return NewsItem("theblock", title, "", at, at)


def paid(usd: float) -> Any:
    config = news_model.news_config()
    role = replace(config.role("news"), budget_micro_usd=round(usd * 1_000_000))
    return replace(config, roles={"news": role})


def said(_: Request) -> Completion:
    text = HACK.model_dump_json()
    return Completion(({"type": "text", "text": text},), "end_turn", 900, 40, "atrapa")


def broken(kind: Any) -> Callable[[Request], Completion]:
    def reply(_: Request) -> Completion:
        raise ProviderError(kind, "x")

    return reply


class Db:
    """Baza w pamięci zamiast `known_news` i `save_news`."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.rows: dict[str, NewsRecord] = {}
        self.reads = 0
        self.down = False
        monkeypatch.setattr(news_model, "known_news", self.known)
        monkeypatch.setattr(news_model, "save_news", self.save)

    def known(self, _conn: Any, keys: Sequence[str]) -> frozenset[str]:
        self.reads += 1
        return frozenset(self.rows).intersection(keys)

    def save(self, _conn: Any, item: NewsItem, record: NewsRecord) -> None:
        if self.down:
            raise psycopg.OperationalError("adres i hasło")
        self.rows[item.key] = record


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> Db:
    return Db(monkeypatch)


def analyst(
    reply: Callable[[Request], Completion], usd: float = 1
) -> tuple[Analyst, QueueProvider, MemoryGuard]:
    provider, guard = QueueProvider(reply), MemoryGuard()
    clock = lambda: datetime(2026, 12, 30, tzinfo=UTC)  # noqa: E731
    model = Gateway(provider, paid(usd), guard, clock, news_model.news_prompt)
    return Analyst(model, FIND), provider, guard


def go(a: Analyst, items: Sequence[NewsItem], now: int = NOW) -> news_model.Pass | None:
    waiting = a.waiting(items, now)
    if not waiting:
        return None
    return a.run(cast("psycopg.Connection", None), waiting, lambda: now, lambda: True)


def test_each_news_is_paid_once_also_after_a_restart(db: Db) -> None:
    first, provider, _ = analyst(said)
    done = go(first, [item()])
    assert done is not None
    assert (done.saved, len(provider.requests)) == (1, RUNS)
    assert go(first, [item()]) is None  # nawet baza nie jest już pytana
    assert db.reads == 1
    again, provider, _ = analyst(said)
    done = go(again, [item()])
    assert done is not None
    assert (done.saved, provider.requests) == (0, [])
    assert again.waiting([item()], NOW) == []


def test_old_and_foreign_news_cost_nothing(db: Db) -> None:
    a, _, _ = analyst(said)
    fresh = item("Solana halts", NOW - DAY_MS + 1)
    assert a.waiting([item(at=NOW - DAY_MS), item("Fed holds rates"), fresh], NOW) == [fresh]


def test_bad_title_is_tried_twice_and_does_not_block_others(db: Db) -> None:
    def reply(request: Request) -> Completion:
        if "Ethereum" in str(request.messages[0]["content"]):
            raise ProviderError("refusal", "x")
        text = HACK.model_copy(update={"coins": []}).model_dump_json()
        return Completion(({"type": "text", "text": text},), "end_turn", 900, 40, "atrapa")

    a, provider, _ = analyst(reply)
    news = [item(), item("Solana halts", NOW - 1)]
    for _ in range(5):
        go(a, news)
    asked = [r for r in provider.requests if "Ethereum" in str(r.messages[0]["content"])]
    assert len(asked) == MAX_TRIES
    assert set(db.rows) == {news[1].key}


@pytest.mark.parametrize("kind", ["timeout", "rate_limit", "server", "connection", "rejected"])
def test_provider_failure_rests_longer_than_the_shared_breaker_counts(db: Db, kind: str) -> None:
    """Wyłącznik jest wspólny z Narratorem i czatem: analityk sam go nie otworzy."""
    a, provider, guard = analyst(broken(kind))
    news = [item(f"Ethereum {i}", NOW - i) for i in range(5)]
    done = go(a, news)
    assert done is not None
    assert (done.stopped, len(provider.requests), guard.failures) == (kind, 1, 1)
    assert REST_MS > FAILURE_WINDOW_S * 1000
    assert a.waiting(news, NOW + REST_MS - 1) == []
    for i in range(1, 20):  # news, na którym dostawca zawsze pada, w końcu ustępuje następnemu
        guard.failures = 0  # licznik błędów wygasa w Valkey przed końcem przerwy
        go(a, news, NOW + i * REST_MS)
    assert len(provider.requests) == MAX_TRIES * len(news)


def test_empty_budget_is_not_a_failed_try(db: Db) -> None:
    a, provider, _ = analyst(said, usd=0)
    for i in range(4):
        done = go(a, [item()], NOW + i * REST_MS)
        assert done == news_model.Pass(stopped="budget")
    assert provider.requests == []


def test_the_monthly_limit_is_the_one_shared_by_the_whole_product(db: Db) -> None:
    """W3: 3,5 USD na wszystkie role. Pełny licznik miesiąca zatrzymuje też newsy."""
    a, provider, guard = analyst(said)
    assert paid(1).role("news").month_micro_usd == 3_500_000
    guard.budgets["__miesiac__", "202612"] = 3_500_000
    done = go(a, [item()])
    assert done is not None
    assert (done.stopped, provider.requests) == ("budget", [])


def test_lost_write_is_paid_at_most_twice(db: Db) -> None:
    a, provider, _ = analyst(said)
    db.down = True
    for _ in range(MAX_TRIES):
        with pytest.raises(psycopg.OperationalError):
            go(a, [item()])
    assert go(a, [item()]) is None
    assert len(provider.requests) == MAX_TRIES * RUNS


# --- pętla ----------------------------------------------------------------------------------


class Conn:
    def __enter__(self) -> Conn:
        return self

    def __exit__(self, *_: object) -> None:
        pass


def write(folder: Path, *titles: str) -> Path:
    rows = [
        {"source": "theblock", "title": t, "published_ms": NOW - 5, "received_at_ms": NOW - i}
        for i, t in enumerate(titles)
    ]
    path = folder / "news.json"
    path.write_text(json.dumps({"recent": rows}), encoding="utf-8")
    return path


def test_loop_survives_a_missing_file_and_a_dead_database(
    db: Db, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    a, _, _ = analyst(said)
    stop, passes = threading.Event(), 0
    file = tmp_path / "news.json"

    def connect() -> Any:
        nonlocal passes
        passes += 1
        if passes == 1:
            raise psycopg.OperationalError("postgresql://konto:haslo@baza")
        return Conn()

    def clock() -> int:
        if not file.exists() and caplog.records:
            write(tmp_path, "Ethereum hacked")
        if db.rows:
            stop.set()
        return NOW

    with caplog.at_level(logging.INFO):
        run_loop(
            a,
            connect,
            news=file,
            heartbeat=tmp_path / "puls",
            stop=stop,
            clock=clock,
            pause_s=0,
        )
    text = caplog.text
    assert len(db.rows) == 1
    assert (tmp_path / "puls").exists()
    assert "newsy: baza (OperationalError)" in text
    assert "haslo" not in text
    assert "zapisane 1, bez rekordu 0, koszt 0.0" in text
    assert "Ethereum" not in text  # obcy tekst nie trafia do logu


def test_stop_ends_the_pass_before_the_next_news(db: Db, tmp_path: Path) -> None:
    stop = threading.Event()

    def reply(request: Request) -> Completion:
        stop.set()
        return said(request)

    a, provider, _ = analyst(reply)
    file = write(tmp_path, "Ethereum 1", "Ethereum 2")
    run_loop(
        a,
        lambda: cast("psycopg.Connection", Conn()),
        news=file,
        heartbeat=tmp_path / "puls",
        stop=stop,
        clock=lambda: NOW,
        pause_s=0,
    )
    assert (len(db.rows), len(provider.requests)) == (1, RUNS)


def test_sign_of_life_before_every_news_not_only_every_pass(db: Db, tmp_path: Path) -> None:
    beat, stop = tmp_path / "puls", threading.Event()
    seen: list[bool] = []

    def reply(request: Request) -> Completion:
        if len(seen) % RUNS == 0:  # pierwsze pytanie o każdy news: znak życia jest świeży
            seen.append(beat.exists())
        else:
            seen.append(True)
        beat.unlink(missing_ok=True)
        if len(seen) == 2 * RUNS:
            stop.set()
        return said(request)

    a, _, _ = analyst(reply)
    run_loop(
        a,
        lambda: cast("psycopg.Connection", Conn()),
        news=write(tmp_path, "Ethereum 1", "Ethereum 2"),
        heartbeat=beat,
        stop=stop,
        clock=lambda: NOW,
        pause_s=0,
    )
    assert seen == [True] * 2 * RUNS


def test_slowest_possible_news_is_still_healthy() -> None:
    compose = Path(__file__).resolve().parents[4] / "infra/compose/staging/compose.yaml"
    limit = re.search(r"brain-news-heartbeat'\) < (\d+)", compose.read_text("utf-8"))
    assert limit
    slowest = RUNS * MAX_ATTEMPTS * (SDK_RETRIES + 1) * news_config().role("news").timeout_s
    assert slowest < int(limit[1])


# --- polecenie ------------------------------------------------------------------------------


def test_service_is_off_without_a_budget_even_with_a_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Kwota w `news.yaml` to osobna zmiana po „tak” właściciela (W3, pkt 11)."""
    monkeypatch.setenv(KEY, "sk-ant-atrapa")
    for args in (["news", "--check"], ["news"]):
        assert main(args) == 5
        assert capsys.readouterr().out == "analiza newsów wyłączona: budżet roli to 0 USD\n"


def test_service_needs_a_key_in_the_right_format(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config = paid(0.01)
    monkeypatch.setattr(news_model, "news_config", lambda: config)
    assert [why_off({}), why_off({KEY: " "}), why_off({KEY: "haslo"})] == ["brak klucza modelu"] * 3
    assert why_off({KEY: "sk-ant-x"}) == ""
    monkeypatch.setenv(KEY, "sk-ant-x")
    assert main(["news", "--check"]) == 0
    assert "sk-ant" not in capsys.readouterr().out
    monkeypatch.delenv(URL_VAR, raising=False)
    assert main(["news"]) == 2


# --- koszt z archiwum -----------------------------------------------------------------------


def archive(root: Path, received_ms: int, *rows: dict[str, Any]) -> None:
    store = RawArchive(root)
    for r in rows:
        raw = json.dumps({"source": "theblock", "received_at_ms": received_ms, **r})
        store.add("news", "news:theblock", received_ms, raw)
    store.flush(received_ms, force=True)


def test_count_reads_the_archive_and_asks_nobody(tmp_path: Path) -> None:
    today = NOW // DAY_MS * DAY_MS
    archive(
        tmp_path,
        today - DAY_MS,
        {"title": "Ethereum ##[error] hacked", "published_ms": today - DAY_MS},
        {"title": "Ethereum ##[error] hacked"},  # drugi raz ten sam news
        {"title": "Solana old", "published_ms": today - 5 * DAY_MS},
        {"title": "Fed holds rates"},
    )
    archive(tmp_path, today - 2 * DAY_MS, {"title": "Solana halts"})
    archive(tmp_path, today - 9 * DAY_MS, {"title": "Solana before"})
    archive(tmp_path, today, {"title": "Solana today"})  # doba jeszcze trwa
    lines = count(tmp_path, 7, NOW).splitlines()
    assert [line.partition(": ")[2] for line in lines[:2]] == [
        "newsów 1, o naszych walutach 1",
        "newsów 3, o naszych walutach 1",
    ]
    usual, worst = [float(re.findall(r"([\d.]+) USD na dobę", line)[0]) for line in lines[2:4]]
    assert 0 < 4 * usual < worst < 6 * usual  # ponowienie każdej odpowiedzi i druga próba newsa
    assert [line.split(" ", 2)[2] for line in lines[4:]] == [
        "theblock: Solana halts",
        "theblock: Ethereum [error] hacked",
    ]
    assert count(tmp_path / "pusto", 7, NOW) == "archiwum bez newsów"


def test_estimate_is_not_below_what_the_gateway_reserves_per_answer(db: Db) -> None:
    a, _, guard = analyst(broken("server"))
    a.run(cast("psycopg.Connection", None), [item()], lambda: NOW, lambda: True)
    (reserved,) = {v for (group, _), v in guard.budgets.items() if group == "news"}
    assert news_cli.price_micro_usd(item().title)[0] >= RUNS * reserved // 3
