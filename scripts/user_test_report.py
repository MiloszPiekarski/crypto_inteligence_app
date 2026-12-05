"""Raport testu z 3 osobami (E12b, G12p): kompletność i rachunki.

Sprawdza `docs/praca/test-uzytkownikow.md`: status „przeprowadzono”, brak pól
„DO UZUPEŁNIENIA”, 3 uczestników, wynik każdego z 4 zadań dla każdego uczestnika,
odpowiedzi SUS 1–5 i wynik SUS przeliczony z odpowiedzi (także średnia), obserwacje i wnioski.
Kontrola nie potrafi stwierdzić, czy sesje się odbyły: to potwierdza oświadczenie w raporcie.

    uv run python scripts/user_test_report.py
"""

from __future__ import annotations

import re
import sys
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "praca" / "test-uzytkownikow.md"
PARTICIPANTS = ("U1", "U2", "U3")
TASKS = ("Z1", "Z2", "Z3", "Z4")
OUTCOMES = ("wykonane", "wykonane z pomocą", "niewykonane")
PLACEHOLDER = "DO UZUPEŁNIENIA"
SUS_ITEMS = 10
_DATE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")


def sus_score(answers: list[int]) -> Decimal:
    """Wynik SUS 0–100 z 10 odpowiedzi 1–5 (Brooke 1996)."""
    if len(answers) != SUS_ITEMS or any(a not in range(1, 6) for a in answers):
        raise ValueError("SUS: 10 odpowiedzi z zakresu 1–5")
    odd = sum(a - 1 for a in answers[0::2])
    even = sum(5 - a for a in answers[1::2])
    return Decimal(odd + even) * Decimal("2.5")


def _section(text: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return m.group(1) if m else ""


def _rows(section: str) -> list[list[str]]:
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in section.splitlines()
        if line.lstrip().startswith("|")
    ]
    return [r for r in rows[2:] if r]  # bez nagłówka i linii oddzielającej


def _number(cell: str) -> Decimal | None:
    try:
        return Decimal(cell.replace(",", ".").replace(" ", ""))
    except ArithmeticError:
        return None


def _bullets(section: str) -> list[str]:
    return [ln[2:].strip() for ln in section.splitlines() if ln.startswith("- ")]


def check(text: str) -> list[str]:  # noqa: PLR0912
    errors: list[str] = []
    if not re.search(r"^Status: przeprowadzono$", text, re.MULTILINE):
        errors.append("status inny niż „przeprowadzono” (test jeszcze się nie odbył)")
    if PLACEHOLDER in text:
        errors.append(f"pola „{PLACEHOLDER}”: {text.count(PLACEHOLDER)}")
    if errors:
        return errors  # szablon: bez listy braków w każdej komórce

    people = {r[0]: r for r in _rows(_section(text, "Uczestnicy"))}
    if tuple(people) != PARTICIPANTS:
        errors.append(f"uczestnicy: oczekiwani {', '.join(PARTICIPANTS)}")
    for name, row in people.items():
        if len(row) < 4 or not _DATE.match(row[1]):  # noqa: PLR2004
            errors.append(f"{name}: data sesji w formacie DD.MM.RRRR")
        elif row[2] not in {"brak", "podstawowe", "zaawansowane"}:
            errors.append(f"{name}: doświadczenie: brak, podstawowe albo zaawansowane")

    tasks = {(r[0], r[1]): r for r in _rows(_section(text, "Zadania")) if len(r) >= 4}  # noqa: PLR2004
    for person in PARTICIPANTS:
        for task in TASKS:
            row = tasks.get((person, task))
            if row is None:
                errors.append(f"{person} {task}: brak wiersza")
                continue
            if row[2] not in OUTCOMES:
                errors.append(f"{person} {task}: wynik spoza listy: {row[2]}")
            seconds = _number(row[3])
            if seconds is None or seconds <= 0:
                errors.append(f"{person} {task}: czas w sekundach")
    if len(tasks) != len(PARTICIPANTS) * len(TASKS):
        errors.append(f"zadania: {len(tasks)} wierszy, oczekiwane 12")

    sus_section = _section(text, "SUS")
    scores: list[Decimal] = []
    sus = {r[0]: r for r in _rows(sus_section)}
    for person in PARTICIPANTS:
        row = sus.get(person)
        if row is None or len(row) != SUS_ITEMS + 2:
            errors.append(f"SUS {person}: brak wiersza z 10 odpowiedziami i wynikiem")
            continue
        try:
            expected = sus_score([int(c) for c in row[1 : SUS_ITEMS + 1]])
        except ValueError:
            errors.append(f"SUS {person}: odpowiedzi muszą być liczbami 1–5")
            continue
        scores.append(expected)
        if _number(row[-1]) != expected:
            errors.append(f"SUS {person}: wynik {row[-1]}, z odpowiedzi wychodzi {expected}")
    mean = re.search(r"^Średni wynik SUS: (\S+)$", sus_section, re.MULTILINE)
    if len(scores) == len(PARTICIPANTS):
        expected_mean = (sum(scores, Decimal(0)) / len(scores)).quantize(
            Decimal("0.1"), ROUND_HALF_EVEN
        )
        if mean is None or _number(mean.group(1)) != expected_mean:
            errors.append(f"średni wynik SUS: z odpowiedzi wychodzi {expected_mean}")

    for title in ("Obserwacje", "Wnioski i zmiany"):
        if not [b for b in _bullets(_section(text, title)) if len(b) >= 20]:  # noqa: PLR2004
            errors.append(f"sekcja „{title}”: brak punktów")
    return errors


def main() -> int:
    if not REPORT.is_file():
        print(f"FAIL brak raportu {REPORT.relative_to(ROOT)}")
        return 1
    errors = check(REPORT.read_text(encoding="utf-8"))
    for e in errors:
        print(f"FAIL raport testu z 3 osobami: {e}")
    if errors:
        return 1
    print("PASS raport testu z 3 osobami: 3 uczestników, 12 wyników zadań, SUS przeliczony")
    return 0


if __name__ == "__main__":
    sys.exit(main())
