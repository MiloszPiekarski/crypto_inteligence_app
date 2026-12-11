"""Język tekstów panelu (E12b, G12p): teksty zebrane z widoków przez Playwright
(`apps/web/e2e/.out/teksty/*.txt`) przechodzą tę samą kontrolę co komunikaty E9
(`goatcash.fusion.api.problems`): bez słów decyzyjnych, słów porady i trybu rozkazującego.

Wyjątki są nazwami własnymi z metodologii, nie zwrotami do użytkownika, i są zapisane tutaj
jawnie: „kup i trzymaj” jako nazwa strategii odniesienia (F-25; cała linia, przed dwukropkiem
albo nawiasem, w cudzysłowie) oraz „zbiór zamknięty” (nazwa zbioru testowego modelu ML
w opisie agenta z API).

    uv run python scripts/web_text_check.py        # widoki E12b (G12p)
    uv run python scripts/web_text_check.py --ai   # widoki AI i konta E12c (G12p2)
    uv run python scripts/web_text_check.py --kino # zakładki sceny E12d (G12p3)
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
MIN_LINES = 3
# „kup i trzymaj” tylko jako nazwa strategii: cała linia, przed dwukropkiem, nawiasem albo
# w cudzysłowie; „Kup i trzymaj BTC.” jako zdanie nie przechodzi (audyt E12b, nr 6).
ALLOWED_PHRASES = (
    re.compile(r"^kup i trzymaj$", re.IGNORECASE),
    re.compile(r"\bkup i trzymaj(?=\s*[:(])", re.IGNORECASE),
    re.compile(r"„kup i trzymaj”", re.IGNORECASE),
    re.compile(r"\bzbi(?:ór|oru|orze) zamknięt(?:y|ego|ym)\b", re.IGNORECASE),
)


# Linie z tekstem sterowania (przyciski, odnośniki, etykiety pól; znacznik z e2e/pomoc.ts):
# etykieta przycisku w trybie rozkazującym („Pokaż dane”, „Szukaj”) nie jest poradą, więc
# ta jedna reguła ich nie dotyczy; słowa decyzyjne i porady tak („Kupuj BTC” nie przejdzie).
CONTROL_MARK = "⟦S⟧ "


def line_problems(line: str) -> list[str]:
    control = line.startswith(CONTROL_MARK)
    if control:
        line = line[len(CONTROL_MARK) :]
    for phrase in ALLOWED_PHRASES:
        line = phrase.sub(" ", line)
    found = problems(line)
    if control:
        found = [p for p in found if not p.startswith("tryb rozkazujący")]
    return found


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
    else:
        required = REQUIRED
    errors = check(TEXTS, required)
    for e in errors:
        print(f"FAIL {e}")
    if errors:
        return 1
    count = len(list(TEXTS.glob("*.txt")))
    print(f"PASS język tekstów panelu: {count} widoków i stanów bez słów decyzyjnych i porady")
    return 0


if __name__ == "__main__":
    sys.exit(main())
