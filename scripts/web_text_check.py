"""Język tekstów panelu (E12b, G12p): teksty zebrane z widoków przez Playwright
(`apps/web/e2e/.out/teksty/*.txt`) przechodzą tę samą kontrolę co komunikaty E9
(`goatcash.fusion.api.problems`): bez słów decyzyjnych, słów porady i trybu rozkazującego.

Wyjątki są nazwami własnymi z metodologii, nie zwrotami do użytkownika, i są zapisane tutaj
jawnie: „kup i trzymaj” (nazwa strategii odniesienia, F-25) oraz „zbiór zamknięty”
(nazwa zbioru testowego modelu ML w opisie agenta z API).

    uv run python scripts/web_text_check.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from goatcash.fusion.api import problems

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "apps" / "web" / "e2e" / ".out" / "teksty"
# Widoki i stany, których tekst musi być zebrany (brak pliku = test nie doszedł do widoku).
REQUIRED = (
    "z1-przeglad",
    "z2-aktywo",
    "z4-laboratorium-pusty",
    "z4-laboratorium-wynik",
    "z4-laboratorium-blad",
    "z4-laboratorium-bez-transakcji",
    "metody",
    "stan-braki-przeglad",
    "stan-braki-aktywo",
    "stan-braki-metody",
    "stan-pusto-przeglad",
    "stan-pusto-aktywo",
    "stan-pusto-metody",
    "stan-ocena-stara",
    "stan-blad",
    "stan-404",
)
MIN_LINES = 3
ALLOWED_PHRASES = (
    re.compile(r"\bkup i trzymaj\b", re.IGNORECASE),
    re.compile(r"\bzbi(?:ór|oru|orze) zamknięt(?:y|ego|ym)\b", re.IGNORECASE),
)


def line_problems(line: str) -> list[str]:
    for phrase in ALLOWED_PHRASES:
        line = phrase.sub(" ", line)
    return problems(line)


def check(texts: Path) -> list[str]:
    errors: list[str] = []
    for name in REQUIRED:
        path = texts / f"{name}.txt"
        if not path.is_file():
            errors.append(f"{name}: brak tekstu widoku (uruchom testy Playwright)")
            continue
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if len(lines) < MIN_LINES:
            errors.append(f"{name}: za mało tekstu ({len(lines)} wierszy)")
    for path in sorted(texts.glob("*.txt")):
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            errors.extend(f"{path.stem}:{no}: {p}: {line[:120]}" for p in line_problems(line))
    return errors


def main() -> int:
    errors = check(TEXTS)
    for e in errors:
        print(f"FAIL {e}")
    if errors:
        return 1
    count = len(list(TEXTS.glob("*.txt")))
    print(f"PASS język tekstów panelu: {count} widoków i stanów bez słów decyzyjnych i porady")
    return 0


if __name__ == "__main__":
    sys.exit(main())
