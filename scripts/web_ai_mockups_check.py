"""Makiety nowych widoków i stanów E12c w `docs/praca/gui/ai/` (G12p2, F-43).

Lista stanów jest w tabeli `docs/praca/gui/ai/README.md`; każdy wpis musi mieć prawdziwy,
nieuszkodzony PNG o szerokości ramki (1440 px) i wysokości całego widoku (≥ 700 px), bez
duplikatów treści (ta sama kontrola PNG co eksport makiet E12a w `scripts/check_gui.py`).

    uv run python scripts/web_ai_mockups_check.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from check_gui import MIN_PNG_HEIGHT, MIN_PNG_WIDTH, _check_png  # pyright: ignore[reportPrivateUsage]

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "docs" / "praca" / "gui" / "ai"
MIN_STATES = 18


def listed(readme: str) -> list[str]:
    """Pliki z kolumny tabeli; Prettier wyrównuje kolumny spacjami, więc ich liczba jest dowolna."""
    return re.findall(r"\|\s*`([a-z0-9-]+\.png)`\s*\|", readme)


def main() -> int:
    files = listed((AI / "README.md").read_text(encoding="utf-8"))
    errors: list[str] = []
    if len(files) < MIN_STATES:
        errors.append(f"tabela stanów ma {len(files)} wpisów, oczekiwane ≥ {MIN_STATES}")
    seen: dict[str, str] = {}
    for name in files:
        path = AI / name
        rel = f"docs/praca/gui/ai/{name}"
        if not path.is_file():
            errors.append(f"brak makiety {rel}")
            continue
        errors.extend(_check_png(rel, path, seen))
    extra = sorted({p.name for p in AI.glob("*.png")} - set(files))
    errors.extend(f"docs/praca/gui/ai/{n}: brak wpisu w tabeli README" for n in extra)
    for e in errors:
        print(f"FAIL {e}")
    if errors:
        return 1
    print(
        f"PASS makiety E12c: {len(files)} stanów, PNG ≥ {MIN_PNG_WIDTH}×{MIN_PNG_HEIGHT} px, "
        "bez duplikatów"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
