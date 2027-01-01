"""Zmienne CSS aplikacji z tokenów design systemu (E12b, bramka G12p).

`apps/web/design/tokens.json` jest jedynym źródłem kolorów, typografii i odstępów;
`apps/web/app/tokens.css` powstaje z niego tym skryptem i nie jest edytowany ręcznie.

Uruchomienie: `uv run python scripts/web_tokens.py` (zapis) albo `--check` (porównanie,
kod 1 przy różnicy; cel `make web-component-test`).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parent.parent
TOKENS = ROOT / "apps" / "web" / "design" / "tokens.json"
OUTPUT = ROOT / "apps" / "web" / "app" / "tokens.css"

Node = dict[str, object]


def _value(node: object) -> str:
    value = cast(Node, node)["$value"]
    if isinstance(value, list):
        return ", ".join(f'"{v}"' if " " in str(v) else str(v) for v in cast(list[object], value))
    return str(value)


def _group(data: Node, name: str, prefix: str) -> list[str]:
    return [
        f"  --{prefix}-{key}: {_value(tok)};"
        for key, tok in cast(Node, data[name]).items()
        if not key.startswith("$")
    ]


def _theme(data: Node) -> list[str]:
    """Kolory aplikacji: motyw (E12b) pod nazwami z makiet, do tego tokeny sceny z `color`."""
    theme = _group(data, "motyw", "kolor")
    scene = [line for line in _group(data, "color", "kolor") if "--kolor-scena-" in line]
    return [*theme, *scene]


def render(tokens: Path = TOKENS) -> str:
    data = cast(Node, json.loads(tokens.read_text("utf-8")))
    typo = cast(Node, data["typografia"])
    lines = [
        "/* Plik generowany: uv run python scripts/web_tokens.py (źródło: design/tokens.json). */",
        ":root {",
        *_theme(data),
        f"  --rodzina: {_value(typo['rodzina'])};",
        f"  --rodzina-mono: {_value(typo['rodzina-mono'])};",
        *_group(typo, "rozmiar", "rozmiar"),
        *_group(typo, "waga", "waga"),
        f"  --interlinia: {_value(typo['interlinia'])};",
        *_group(data, "odstep", "odstep"),
        *_group(data, "promien", "promien"),
        *[line for line in _group(data, "siatka", "siatka") if "kolumny" not in line],
        "}",
        # E12-6: tryb jasny z jawnego wyboru (ciasteczko `motyw`, atrybut na <html> z serwera);
        # w @scope jak cały arkusz jasny: przeglądarka bez @scope zostaje w całości przy ciemnym
        '@scope (:root[data-motyw="jasny"]) {',
        "  :scope {",
        *[f"  {line}" for line in _group(data, "motyw-jasny", "kolor")],
        "  }",
        "}",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv[1:]:
        if not OUTPUT.is_file() or OUTPUT.read_text("utf-8") != text:
            print(
                f"FAIL  {OUTPUT.relative_to(ROOT)} nieaktualny: uv run python scripts/web_tokens.py"
            )
            return 1
        print(f"PASS  {OUTPUT.relative_to(ROOT)} zgodny z tokenami")
        return 0
    OUTPUT.write_text(text, "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
