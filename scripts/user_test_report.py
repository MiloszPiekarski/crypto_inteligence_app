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
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "praca" / "test-uzytkownikow.md"
PARTICIPANTS = ("U1", "U2", "U3")
TASKS = ("Z1", "Z2", "Z3", "Z4")
OUTCOMES = ("wykonane", "wykonane z pomocą", "niewykonane")
PLACEHOLDER = "DO UZUPEŁNIENIA"
SUS_ITEMS = 10
_DATE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
# Panel jest pod app.goatcash.app od 05.12.2026 (#195): wcześniejsza sesja nie testowała go.
PANEL_LIVE = date(2026, 12, 5)
# Zadanie trwa najwyżej 5 min (instrukcja moderatora, potem „niewykonane”); poniżej 5 s to
# nie jest wykonanie zadania (audyt E12b, nr 8).
TASK_SECONDS = (Decimal(5), Decimal(600))
_COMMIT = re.compile(r"\b[0-9a-f]{7,40}\b")
_NAME = r"[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż-]+"
_MODERATOR = re.compile(rf"przeprowadził[a-z]*\s+({_NAME}\s+{_NAME})")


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


def _session_date(cell: str, today: date) -> str | None:
    """Błąd daty sesji albo None (data prawdziwa, od wdrożenia panelu, nie z przyszłości)."""
    m = _DATE.match(cell)
    if m is None:
        return "data sesji w formacie DD.MM.RRRR"
    try:
        day = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return f"nieistniejąca data {cell}"
    if not PANEL_LIVE <= day <= today:
        return f"data {cell} spoza okresu od wdrożenia panelu ({PANEL_LIVE:%d.%m.%Y}) do dziś"
    return None


def _check_course(text: str) -> list[str]:
    """Sekcja „Przebieg”: wersja panelu (commit) i oświadczenie z moderatorem (audyt E12b, nr 8:
    bez tej sekcji raport nie ma jedynego zabezpieczenia przed zmyślonymi danymi)."""
    course = _section(text, "Przebieg")
    errors: list[str] = []
    version = next((b for b in _bullets(course) if b.startswith("Wersja panelu")), "")
    if not _COMMIT.search(version.split(":", 1)[-1]):
        errors.append("Przebieg: brak wersji panelu (commit)")
    statement = re.search(r"^- Oświadczenie: (.+?)(?=^- |\Z)", course, re.MULTILINE | re.DOTALL)
    if statement is None or "pochodzą z sesji" not in statement.group(1):
        errors.append("Przebieg: brak oświadczenia o pochodzeniu danych")
    elif not _MODERATOR.search(" ".join(statement.group(1).split())):
        errors.append("Przebieg: oświadczenie bez imienia i nazwiska moderatora")
    return errors


def _check_people(text: str, today: date) -> list[str]:
    errors: list[str] = []
    people = {r[0]: r for r in _rows(_section(text, "Uczestnicy"))}
    if tuple(people) != PARTICIPANTS:
        errors.append(f"uczestnicy: oczekiwani {', '.join(PARTICIPANTS)}")
    for name, row in people.items():
        problem = (
            "brak kolumn" if len(row) < 4 else _session_date(row[1], today)  # noqa: PLR2004
        )
        if problem:
            errors.append(f"{name}: {problem}")
        elif row[2] not in {"brak", "podstawowe", "zaawansowane"}:
            errors.append(f"{name}: doświadczenie: brak, podstawowe albo zaawansowane")
    return errors


def check(text: str, today: date | None = None) -> list[str]:  # noqa: PLR0912
    today = today or date.today()
    errors: list[str] = []
    if not re.search(r"^Status: przeprowadzono$", text, re.MULTILINE):
        errors.append("status inny niż „przeprowadzono” (test jeszcze się nie odbył)")
    left = len(re.findall(re.escape(PLACEHOLDER), text, re.IGNORECASE))
    if left:
        errors.append(f"pola „{PLACEHOLDER}”: {left}")
    if errors:
        return errors  # szablon: bez listy braków w każdej komórce

    errors.extend(_check_course(text))
    errors.extend(_check_people(text, today))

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
            if seconds is None or not TASK_SECONDS[0] <= seconds <= TASK_SECONDS[1]:
                errors.append(f"{person} {task}: czas w sekundach od 5 do 600")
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
