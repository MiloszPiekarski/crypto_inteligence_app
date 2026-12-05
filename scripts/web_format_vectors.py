"""Wektory zgodności formatowania liczb: Python (API, komunikaty E9) i TypeScript (panel).

Panel formatuje liczby sam (`apps/web/lib/format.ts`), a komunikaty z API formatuje Python
(`goatcash.fusion.api.number` i `percent`). Ten skrypt zapisuje wyniki Pythona dla stałego
zestawu liczb (wartości brzegowe i losowe ze stałym ziarnem) do
`apps/web/lib/format.wektory.json`; test Vitest `format.test.ts` wymaga, żeby TypeScript dał
dokładnie te same napisy. `--check` sprawdza, że plik jest aktualny (cel `web-component-test`).
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from goatcash.fusion.api import number, percent

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "apps" / "web" / "lib" / "format.wektory.json"

EDGE = [
    0.0, -0.0, 0.5, 1.5, 2.5, -0.5, 0.125, 0.375, 0.005, 0.015, 0.025, 1.005, 2.675, 0.045,
    0.055, 0.45, 0.55, 0.4999999, 0.5186164801627671, 1e-9, -1e-9, -0.004, 0.004, 0.9999,
    0.99999, 1.0, 12345.678, -98765.4321, 0.1, 0.2, 0.3, 1 / 3, 2 / 3, 0.0824409551559384,
    -0.10263543088947619, 0.10496804728043574, 999.995, 0.285, 0.295, 123456789.125,
]  # fmt: skip


def vectors() -> dict[str, list[dict[str, object]]]:
    rng = random.Random(20261205)  # noqa: S311  (stałe ziarno wektorów testowych)
    xs = (
        EDGE
        + [rng.uniform(-1, 1) for _ in range(150)]
        + [rng.uniform(-1e5, 1e5) for _ in range(50)]
    )
    out: dict[str, list[dict[str, object]]] = {"liczba": [], "procent": []}
    for x in xs:
        for digits in (0, 1, 2, 3, 4):
            out["liczba"].append({"x": x, "digits": digits, "tekst": number(x, digits)})
            out["procent"].append({"x": x, "digits": digits, "tekst": percent(x, digits)})
    return out


def main(argv: list[str]) -> int:
    text = json.dumps(vectors(), ensure_ascii=False, separators=(",", ":")) + "\n"
    if "--check" in argv[1:]:
        if not OUTPUT.is_file() or OUTPUT.read_text("utf-8") != text:
            print(
                f"FAIL  {OUTPUT.relative_to(ROOT)} nieaktualny: uv run python {Path(__file__).name}"
            )
            return 1
        print(f"PASS  {OUTPUT.relative_to(ROOT)} zgodny z formatowaniem Pythona")
        return 0
    OUTPUT.write_text(text, "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
