"""Teksty panelu (E12b, G12p; E12c, G12p2; E12d, G12p3): teksty zebrane z widoków przez
Playwright (`apps/web/e2e/.out/teksty/*.txt`) przechodzą kontrolę integralności tekstu
(`goatcash.fusion.api.problems`: znaki niewidoczne, znaki łączące, litery udające łacinę),
a każdy wymagany widok i stan musi być zebrany.

Od ADR-0011 (13.12.2026, decyzja S12) słowa „kup”, „sprzedaj”, „zamknij” i tryb
rozkazujący są na stronie dozwolone (plan transakcji z silnika sygnałów); dawna kontrola
słów decyzyjnych i porady nie dotyczy już tekstów strony.

    uv run python scripts/web_text_check.py        # widoki E12b (G12p)
    uv run python scripts/web_text_check.py --ai   # widoki AI i konta E12c (G12p2)
    uv run python scripts/web_text_check.py --kino # zakładki sceny E12d (G12p3)
    uv run python scripts/web_text_check.py --biurko # biurko Mózgu AI (G21b)
"""

from __future__ import annotations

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
    # drugi audyt E12b, U9: błąd aplikacji (error.tsx) i szkielety ładowania (loading.tsx)
    "stan-awaria-widoku",
    "stan-ladowanie-przeglad",
    "stan-ladowanie-aktywo",
)
# E12c (G12p2, `--ai`): widoki AI i konta w stanach z e2e/ai.spec.ts
REQUIRED_AI = tuple(
    f"ai-{name}"
    for name in (
        "aktywo-niezalogowany",
        "aktywo-zalogowany",
        "aktywo-llm-niedostepny",
        "aktywo-brak",
        "czat-niezalogowany",
        "czat-logowanie-wylaczone",
        "czat-zalogowany",
        "czat-odmowa",
        "czat-limit",
        "czat-llm-niedostepny",
        "generator-niezalogowany",
        "generator-podglad",
        "generator-wynik",
        "generator-poza-zakresem",
        "generator-limit",
        "generator-llm-niedostepny",
        "konto-niezalogowany",
        "konto-zalogowany",
        "konto-logowanie-wylaczone",
        # „Moje konto” (08.12.2026): stany z e2e/konto.spec.ts
        "konto-logowanie-email",
        "konto-profil",
        "konto-reset",
        "konto-nowe-haslo",
        "konto-bezpieczenstwo",
        "konto-dane",
        "konto-poczta",  # tematy i treści wiadomości (e2e/konto.spec.ts)
    )
)
# E12d (G12p3, `--kino`): zakładki sceny w stanach z e2e/kino.spec.ts
REQUIRED_KINO = tuple(
    f"kino-{name}"
    for name in (
        # poprawki interfejsu 10.12.2026: strona główna `/`
        "start",
        "przeglad",
        "aktywo",
        "laboratorium-pusty",
        "laboratorium-wynik",
        "laboratorium-blad",
        "metody",
        "404",
        "braki-przeglad",
        "blad",
        "aktywo-ai",
        "czat-niezalogowany",
        "konto-niezalogowany",
        "konto-zalogowany",
        "czat-zalogowany",
        "generator-wynik",
        # audyt końcowy rozszerzenia 09.12.2026 (K1): polityka prywatności
        "prywatnosc",
    )
)
# E21b (`--biurko`): ekran biurka Mózgu AI w stanach z e2e/biurko.spec.ts
REQUIRED_DESK = tuple(
    f"kino-biurko-{name}" for name in ("dane", "prosby", "puste", "nie-dziala", "awaria", "telefon")
)
MIN_LINES = 3
# Linie z tekstem sterowania (przyciski, odnośniki, etykiety pól) mają znacznik z e2e/pomoc.ts.
CONTROL_MARK = "⟦S⟧ "


def line_problems(line: str) -> list[str]:
    if line.startswith(CONTROL_MARK):
        line = line[len(CONTROL_MARK) :]
    return problems(line)


def check(texts: Path, required: tuple[str, ...] = REQUIRED) -> list[str]:
    errors: list[str] = []
    for name in required:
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
    if "--kino" in sys.argv:
        required = REQUIRED_KINO
    elif "--ai" in sys.argv:
        required = REQUIRED_AI
    elif "--biurko" in sys.argv:
        required = REQUIRED_DESK
    else:
        required = REQUIRED
    errors = check(TEXTS, required)
    for e in errors:
        print(f"FAIL {e}")
    if errors:
        return 1
    count = len(list(TEXTS.glob("*.txt")))
    print(f"PASS teksty panelu: {count} widoków i stanów, integralność tekstu bez naruszeń")
    return 0


if __name__ == "__main__":
    sys.exit(main())
