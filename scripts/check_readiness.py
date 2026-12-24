"""check_readiness.py [PLIK]: lista gotowości G16 odhaczona w 100% (E16, karta „Bramka G16”).

Pozycja to wiersz `- [ ] **G-NN** opis. dowód: …` albo `- [x] …`. Kod 0 tylko wtedy, gdy:
- lista ma dokładnie pozycje G-01…G-24 (brak albo nadmiarowa pozycja = błąd; usunięcie
  otwartej pozycji nie zalicza listy), każdą raz;
- każda pozycja jest odhaczona i ma dowód: istniejącą ścieżkę w repozytorium albo adres
  przebiegu lub PR tego repozytorium (https://github.com/<repo>/actions/runs/<nr>, …/pull/<nr>);
- pozycje bety G-22…G-24 (30 dni, dostępność ≥ 99,5%, 0 incydentów, 0 otwartych błędów
  krytycznych) wskazują raport docs/gates/G16/beta.json, który spełnia te progi.
Domyślny plik: docs/produkcja/gotowosc.md. Uruchomienie: make production-readiness-check
(bramka G16). Recenzja: docs/recenzje/produkt-10-produkcja-recenzja.md.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "docs" / "produkcja" / "gotowosc.md"
REPO = "MiloszPiekarski/crypto_inteligence_app"
REQUIRED = [f"G-{n:02d}" for n in range(1, 25)]
BETA_ITEMS = {"G-22", "G-23", "G-24"}
BETA_REPORT = "docs/gates/G16/beta.json"
MIN_DAYS = 30
MIN_AVAILABILITY = 99.5
ITEM = re.compile(r"^- \[(?P<mark>[ xX])\] \*\*(?P<id>G-\d{2})\*\* (?P<rest>.*)$")
LOOSE = re.compile(r"^\s*[-*] \[[^\]]*\]")
URL = re.compile(rf"https://github\.com/{re.escape(REPO)}/(?:actions/runs|pull)/\d+(?![\w/])")
PATH = re.compile(r"`([^`\s]+)`")


def proof_ok(proof: str, root: Path) -> bool:
    if URL.search(proof):
        return True
    return any((root / p).exists() for p in PATH.findall(proof) if ".." not in p)


def beta_problems(root: Path) -> list[str]:
    path = root / BETA_REPORT
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [f"{BETA_REPORT}: brak albo niepoprawny JSON"]
    if not isinstance(data, dict):
        return [f"{BETA_REPORT}: oczekiwano obiektu"]
    report = cast(dict[str, object], data)
    out: list[str] = []
    days, avail = report.get("days"), report.get("availability_pct")
    if not is_number(days, integer=True) or cast(int, days) < MIN_DAYS:
        out.append(f"{BETA_REPORT}: days < {MIN_DAYS}")
    if not is_number(avail) or cast(float, avail) < MIN_AVAILABILITY:
        out.append(f"{BETA_REPORT}: availability_pct < {MIN_AVAILABILITY}")
    for key in ("security_incidents", "open_critical_bugs"):
        value = report.get(key)
        if not is_number(value, integer=True) or value != 0:
            out.append(f"{BETA_REPORT}: {key} != 0")
    return out


def is_number(value: object, *, integer: bool = False) -> bool:
    """Liczba JSON bez wartości logicznych (True to w Pythonie int)."""
    if isinstance(value, bool):
        return False
    return isinstance(value, int) or (not integer and isinstance(value, float))


def check(text: str, root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    seen: list[str] = []
    beta_checked = False
    for no, line in enumerate(text.splitlines(), 1):
        m = ITEM.match(line)
        if not m:
            if LOOSE.match(line):
                problems.append(f"wiersz {no}: pozycja w złym formacie: {line.strip()}")
            continue
        ident = m["id"]
        if ident in seen:
            problems.append(f"{ident}: powtórzony identyfikator")
        seen.append(ident)
        _, sep, proof = m["rest"].partition("dowód:")
        if m["mark"] == " ":
            problems.append(f"{ident}: nieodhaczone")
        elif not sep or not proof_ok(proof, root):
            problems.append(
                f"{ident}: odhaczone bez dowodu (ścieżka w repo albo adres przebiegu/PR)"
            )
        elif ident in BETA_ITEMS:
            if BETA_REPORT not in proof:
                problems.append(f"{ident}: dowodem musi być {BETA_REPORT}")
            beta_checked = True
    missing = [i for i in REQUIRED if i not in seen]
    extra = sorted({i for i in seen if i not in REQUIRED})
    if missing:
        problems.append(f"brak pozycji: {', '.join(missing)}")
    if extra:
        problems.append(f"nadmiarowe pozycje: {', '.join(extra)}")
    if beta_checked:
        problems.extend(beta_problems(root))
    return problems


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else DEFAULT
    problems = check(path.read_text(encoding="utf-8"))
    for p in problems:
        print(f"  FAIL {p}")
    if problems:
        print(f"lista gotowości: {len(problems)} problemów ({path.name})")
        return 1
    print("lista gotowości: 100%")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
