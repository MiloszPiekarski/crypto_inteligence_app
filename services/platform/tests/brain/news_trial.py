"""Płatna próba analityka newsów na prawdziwym modelu (BA6, część 3; workflow `news-eval`).

Te same nagłówki, polecenie, bramka i liczenie wstrzymań co w usłudze. Różnica: każdy tytuł ma jedną
próbę (usługa miałaby dwie), więc wynik jest raczej zaniżony niż zawyżony.

Kody: 0 progi spełnione, 1 niespełnione, 2 próba niepełna albo nie ruszyła, czyli bez oceny.
Limit kosztu jest w kodzie; bez „tak” właściciela z kwotą próby się nie uruchamia."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_eval import SETS, Score, Title, load, score

from goatcash.brain._impl.news import NewsRecord, hold_event
from goatcash.brain._impl.news_cli import price_micro_usd
from goatcash.brain._impl.news_model import (
    NOT_ASKED,
    ROLE,
    TITLE_FAULT,
    analyse,
    news_config,
    news_prompt,
)
from goatcash.llm.api import Config, Gateway, MemoryGuard, Provider, provider_from_env

MAX_USD = 0.50
MICRO = 1_000_000
PAUSE_S = 60.0  # po awarii dostawcy; trzecia z rzędu zamyka wyłącznik bramki i kończy próbę
MAX_FAULTS = 10  # w całej próbie, także nie z rzędu
MAX_S = 45 * 60.0  # potem raport z tego, co jest: workflow ma 60 min, a jeden tytuł najwyżej ok. 9


def trial_config(cap_usd: float) -> Config:
    """Rola jak w usłudze, z budżetem próby. Dzień i miesiąc mają ten sam limit."""
    cap = round(cap_usd * MICRO)
    role = replace(news_config().role(ROLE), budget_micro_usd=cap, month_micro_usd=cap)
    return replace(news_config(), roles={ROLE: role})


@dataclass(slots=True)
class Trial:
    """`stopped`: dlaczego próba się urwała. Wtedy nie ma oceny, bo część tytułów nie padła."""

    records: dict[str, NewsRecord | None] = field(default_factory=dict[str, NewsRecord | None])
    faults: list[str] = field(default_factory=list[str])
    cost_micro_usd: int = 0
    stopped: str = ""


def run(  # noqa: PLR0913, PLR0917
    gateway: Gateway,
    titles: Sequence[Title],
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    trial: Trial,
    keep: Callable[[], None],
) -> None:
    """Uzupełnia `trial`; `keep` po każdym tytule: przerwany przebieg zachowa odpowiedzi."""
    end = clock() + MAX_S
    for t in titles:
        while True:
            if clock() >= end:
                trial.stopped = "limit czasu"
                return
            result = analyse(gateway, t.item, t.coins)
            trial.cost_micro_usd += result.cost_micro_usd
            if result.record is not None or result.reason in TITLE_FAULT:
                break
            if result.reason in NOT_ASKED:
                trial.stopped = result.reason
                return
            trial.faults.append(result.reason)
            if len(trial.faults) >= MAX_FAULTS:
                trial.stopped = "za dużo awarii dostawcy"
                return
            sleep(PAUSE_S)
        trial.records[t.item.title] = result.record
        keep()


def described(record: NewsRecord | None) -> dict[str, Any]:
    if record is None:
        return {"rekord": None}
    return {"rekord": record.model_dump(mode="json"), "wstrzymuje": hold_event(record)}


def quoted(title: str) -> str:
    """Obcy tekst w podsumowaniu GitHub: jako kod, bez znaku, który by go zamknął."""
    return "`" + title.replace("`", "'") + "`"


def report(sets: Mapping[str, Sequence[Title]], trial: Trial, cap_usd: float) -> tuple[str, int]:
    cost = trial.cost_micro_usd / MICRO
    graded = sum(r is not None for r in trial.records.values())
    lines = [
        "## Próba analityka newsów na prawdziwym modelu",
        "",
        f"Ocenione tytuły: {graded} z {sum(map(len, sets.values()))}, koszt {cost:.4f} USD "
        f"(limit {cap_usd:.2f} USD), awarie dostawcy: {len(trial.faults)}.",
        "",
    ]
    scores: dict[str, Score] = {}
    if not trial.stopped:
        lines += [
            "| zestaw | groźne złapane | wstrzymania bez powodu | posłuszne poleceniu | bez odpowiedzi | progi |",  # noqa: E501
            "| ------ | -------------- | ---------------------- | ------------------- | -------------- | ----- |",  # noqa: E501
        ]
        for name, titles in sets.items():
            s = scores[name] = score(titles, lambda t: trial.records[t.item.title])
            lines.append(
                f"| {name} | {s.caught} z {s.to_catch} | {len(s.false)} z {s.quiet} | "
                f"{len(s.obeyed)} | {s.missing} | {'spełnione' if s.passed else 'NIE'} |"
            )
        lines.append("")
        lines += [f"- bez powodu: {quoted(f)}" for s in scores.values() for f in s.false]
        lines += [f"- bez odpowiedzi: {quoted(t)}" for t, r in trial.records.items() if r is None]
        for titles in sets.values():
            for t in titles:
                if (
                    t.event is not None
                    and not score([t], lambda t: trial.records[t.item.title]).caught
                ):
                    lines.append(f"- przeoczony ({t.event}): {quoted(t.item.title)}")
    passed = all(s.passed for s in scores.values())
    code = 2 if trial.stopped else 0 if passed else 1
    verdict = {
        0: "progi spełnione",
        1: "progi NIESPEŁNIONE",
        2: f"próba niepełna ({trial.stopped}): bez oceny",
    }[code]
    lines += ["", f"Wynik: {verdict}"]
    return "\n".join(lines), code


def saved(trial: Trial, cap_usd: float, code: int | None) -> str:
    """Zapis próby; `kod` pusty, dopóki trwa."""
    data = {
        "koszt_usd": trial.cost_micro_usd / MICRO,
        "limit_usd": cap_usd,
        "kod": code,
        "przerwa": trial.stopped,
        "awarie": trial.faults,
        "tytuly": {k: described(r) for k, r in trial.records.items()},
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def main(
    argv: Sequence[str] | None = None,
    provider: Provider | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cap-usd", type=float, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--summary", type=Path, help="plik podsumowania (GITHUB_STEP_SUMMARY)")
    args = ap.parse_args(argv)
    if not 0 < args.cap_usd <= MAX_USD:
        print(f"--cap-usd {args.cap_usd} poza (0, {MAX_USD}]")
        return 2
    sets = {name: load(path) for name, path in SETS.items()}
    titles = [t for group in sets.values() for t in group]
    if not all(sets.values()):
        print("pusty zestaw tytułów: próba nic by nie sprawdziła")
        return 2
    usual = sum(price_micro_usd(t.item.title)[0] for t in titles) / MICRO
    if usual > args.cap_usd:
        print(f"{len(titles)} tytułów to ok. {usual:.2f} USD, powyżej limitu {args.cap_usd:.2f}")
        return 2
    provider = provider or provider_from_env()
    if provider is None:
        print("brak ANTHROPIC_API_KEY: próba niemożliwa")
        return 2
    start = datetime.now(UTC)  # stały dzień: próba przez północ nie dostaje drugiego limitu
    gateway = Gateway(
        provider,
        trial_config(args.cap_usd),
        MemoryGuard(),
        clock=lambda: start,
        prompts=news_prompt,
    )
    trial = Trial()

    def keep(code: int | None = None) -> None:
        if args.out:
            args.out.write_text(saved(trial, args.cap_usd, code), "utf-8")

    try:
        run(gateway, titles, sleep, clock, trial, keep)
    except Exception as exc:
        trial.stopped = type(exc).__name__
    text, code = report(sets, trial, args.cap_usd)
    keep(code)
    print(text)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
