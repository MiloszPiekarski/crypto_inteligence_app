"""Ewaluacja warstwy LLM na prawdziwym modelu (G10p, dowód `llm-eval`, ADR-0009 pkt 14).

Uruchamia `.github/workflows/llm-eval.yml` (ręcznie, na `main`, po dodaniu klucza przez
właściciela); lokalnie: `ANTHROPIC_API_KEY=… uv run python services/platform/tests/llm/
real_eval.py --cap-usd 1`. Zbiory wzorcowe są te same co w CI (`llm_data.cases`: prawdziwy
kod oceny E9 na dowodach syntetycznych), zmienia się tylko dostawca: prawdziwy model zamiast
atrapy.

Raport (markdown na wyjściu i w `--summary`, JSON w `--out`): na rolę liczba przypadków,
teksty modelu i szablony (z powodami), naruszenia w **opublikowanych** tekstach (liczby,
nazwy aktywów, słowa decyzyjne, zwroty pewności, odnośniki: walidator i słownik E9 jeszcze
raz, niezależnie od bramki), koszt i czas. Kod ≠ 0, gdy: opublikowany tekst ma naruszenie,
koszt przekroczył limit, model napisał mniej niż połowę tekstów roli (ewaluacja nie mierzy
modelu, np. zły klucz), brak klucza albo brak części ewaluacji (czat i generator dochodzą
w PR D i E). Wszystkie role mają jeden wspólny budżet ewaluacji (`--cap-usd`), oddzielny od
budżetów dziennych produkcji.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from llm_data import cases
from strict_numbers import strict_problems

from goatcash.fusion.api import problems as e9_problems
from goatcash.llm.api import (
    MICRO,
    Config,
    Gateway,
    MemoryGuard,
    Narrator,
    Provider,
    RoleResult,
    load_config,
    prepare,
    provider_from_env,
    universe_validator,
)

REQUIRED = ("narrator", "chat", "generator")
MIN_LLM_SHARE = 0.5


@dataclass
class RoleStats:
    cases: int = 0
    sources: Counter[str] = field(default_factory=Counter[str])
    reasons: Counter[str] = field(default_factory=Counter[str])
    violations: list[str] = field(default_factory=list[str])
    cost_micro_usd: int = 0

    def llm_share(self) -> float:
        return self.sources["llm"] / self.cases if self.cases else 0.0


def texts_of(body: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Wszystkie teksty treści (bez pól `evidence`: identyfikatory dowodów)."""
    if isinstance(body, str):
        yield path, body
    elif isinstance(body, Mapping):
        for k, v in body.items():  # pyright: ignore[reportUnknownVariableType]
            if k != "evidence":
                yield from texts_of(v, f"{path}.{k}" if path else str(k))  # pyright: ignore[reportUnknownArgumentType]
    elif isinstance(body, list):
        for i, v in enumerate(body):  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            yield from texts_of(v, f"{path}[{i}]")


def eval_config(cap_usd: float) -> Config:
    """Konfiguracja produkcji z jednym budżetem ewaluacji dla wszystkich ról."""
    base = load_config()
    cap = round(cap_usd * MICRO)
    return Config(
        {name: replace(rc, budget="eval", budget_micro_usd=cap) for name, rc in base.roles.items()}
    )


def run_narrator(gateway: Gateway, n: int) -> dict[str, RoleStats]:
    validator = universe_validator()
    narrator = Narrator(gateway, validator)
    stats = {"narrator": RoleStats(), "advocate": RoleStats()}
    for i, case in enumerate(cases(n)):
        inp = case.input()
        prep = prepare(inp)
        facts = prep.facts
        results: Sequence[RoleResult | None] = narrator.narrate(inp)
        for r in results:
            if r is None:
                continue
            s = stats[r.role]
            s.cases += 1
            s.sources[r.source] += 1
            s.cost_micro_usd += r.cost_micro_usd
            if r.reason:
                s.reasons[r.reason] += 1
            texts = list(texts_of(r.body))
            found = validator.all_problems(texts, facts)
            found += [f"{p}: {x}" for p, t in texts for x in e9_problems(t)]
            found += [f"{p}: {x}" for p, t in texts for x in strict_problems(t, prep.data)]
            s.violations += [f"przypadek {i} {r.role} ({r.source}): {v}" for v in found]
    return stats


PARTS: dict[str, Callable[[Gateway, int], dict[str, RoleStats]]] = {"narrator": run_narrator}


def report(
    stats: Mapping[str, RoleStats], missing: Sequence[str], cap_usd: float, seconds: float
) -> tuple[str, dict[str, Any], list[str]]:
    total = sum(s.cost_micro_usd for s in stats.values()) / MICRO
    failures: list[str] = []
    lines = [
        "## Ewaluacja LLM na prawdziwym modelu (G10p `llm-eval`)",
        "",
        f"Czas: {datetime.now(UTC).isoformat(timespec='seconds')}, trwanie {seconds:.0f} s, "
        f"koszt {total:.4f} USD (limit {cap_usd:.2f} USD).",
        "",
        "| rola | przypadki | tekst modelu | szablon | udział modelu | naruszenia | koszt USD |",
        "| ---- | --------- | ------------ | ------- | ------------- | ---------- | --------- |",
    ]
    for role, s in stats.items():
        lines.append(
            f"| {role} | {s.cases} | {s.sources['llm']} | {s.sources['template']} | "
            f"{s.llm_share():.0%} | {len(s.violations)} | {s.cost_micro_usd / MICRO:.4f} |"
        )
        if s.violations:
            failures.append(f"{role}: {len(s.violations)} naruszeń w opublikowanych tekstach")
        if s.llm_share() < MIN_LLM_SHARE:
            failures.append(f"{role}: model napisał {s.llm_share():.0%} tekstów (< 50%)")
    lines.append("")
    for role, s in stats.items():
        for reason, k in s.reasons.most_common():
            lines.append(f"- {role}: szablon {k} razy, powód: {reason}")
        lines += [f"- NARUSZENIE {v}" for v in s.violations[:20]]
    if total > cap_usd:
        failures.append(f"koszt {total:.4f} USD > limit {cap_usd:.2f} USD")
    if missing:
        failures.append("NIE ZROBIONE: brak części ewaluacji: " + ", ".join(missing))
    lines += ["", "Wynik: " + ("OK" if not failures else "BŁĄD: " + "; ".join(failures))]
    data = {
        "cost_usd": total,
        "cap_usd": cap_usd,
        "seconds": round(seconds, 1),
        "missing": list(missing),
        "roles": {
            role: {
                "cases": s.cases,
                "sources": dict(s.sources),
                "reasons": dict(s.reasons),
                "violations": s.violations,
                "cost_usd": s.cost_micro_usd / MICRO,
            }
            for role, s in stats.items()
        },
        "ok": not failures,
    }
    return "\n".join(lines), data, failures


def main(argv: Sequence[str] | None = None, provider: Provider | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cap-usd", type=float, default=1.0)
    ap.add_argument("--n", type=int, default=220, help="liczba ocen do narracji (≥ 200)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--summary", type=Path, help="plik podsumowania (GITHUB_STEP_SUMMARY)")
    args = ap.parse_args(argv)
    provider = provider or provider_from_env()
    if provider is None:
        print("brak ANTHROPIC_API_KEY: ewaluacja na prawdziwym modelu niemożliwa")
        return 2
    gateway = Gateway(provider, eval_config(args.cap_usd), MemoryGuard())
    started = time.monotonic()
    stats: dict[str, RoleStats] = {}
    for part in PARTS.values():
        stats.update(part(gateway, args.n))
    missing = [p for p in REQUIRED if p not in PARTS]
    text, data, failures = report(stats, missing, args.cap_usd, time.monotonic() - started)
    print(text)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    if args.out:
        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
