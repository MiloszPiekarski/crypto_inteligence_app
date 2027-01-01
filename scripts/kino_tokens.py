"""Tokeny sceny frontendu kinowego „Grań” (E12d, bramka G12p3, `web-kino-tokeny`, NF-06).

Źródło: `apps/web/design/kino-tokens.json` (grupa `kino`; szkło i krawędzie z kryciem
`alpha`). Sprawdza:

- zmienne `--kino-<nazwa>` w bloku `.kino { … }` w `apps/web/app/kino.css` mają dokładnie
  wartości tokenów (każdy token kolorystyczny ma zmienną, żadnej zmiennej koloru spoza
  tokenów);
- każda deklaracja `color:` w `kino.css` używa zmiennej tekstu sceny (`--kino-tekst`,
  `--kino-tekst-2`, `--kino-zloto`) albo `inherit`/`currentColor` (bez kolorów wpisanych
  wprost);
- kontrast WCAG 2.2 AA (≥ 4,5:1) tekstu na każdym szkle, złożonym z najgorszym podkładem:
  bielą (najjaśniejszy piksel teł sceny, pomiar w `docs/gates/G12p3.md`) i tłem sceny.

Kontrast i parsowanie kolorów: te same funkcje co `scripts/design_tokens.py` (wartości
referencyjne w `scripts/tests/test_design_tokens.py`).

Tryb jasny (E12-6): grupa `kino-jasny` i blok `.kino { … }` w pierwszym `@scope
(:root[data-motyw="jasny"]) …` w `apps/web/app/jasny.css` (generator
`apps/web/scripts/motyw-jasny.mjs`), te same reguły; jasne szkło leży też nad ciemnymi
obrazami sal, więc najgorszy podkład to czerń i tło sceny.

Uruchomienie: `uv run python scripts/kino_tokens.py`.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import cast

sys.path.insert(0, str(Path(__file__).resolve().parent))
from design_tokens import contrast_ratio, parse_hex

ROOT = Path(__file__).resolve().parent.parent
TOKENS = ROOT / "apps" / "web" / "design" / "kino-tokens.json"
CSS = ROOT / "apps" / "web" / "app" / "kino.css"
CSS_JASNY = ROOT / "apps" / "web" / "app" / "jasny.css"
MIN_TEXT = 4.5
TEXT = ("tekst", "tekst-2", "zloto")
GLASS = ("szklo", "szklo-mocne")
WORST_UNDER = ("#FFFFFF", "tlo")
WORST_UNDER_LIGHT = ("#000000", "tlo")
LIGHT_BLOCK = re.compile(
    r'^/\* tokeny sceny w trybie jasnym[^\n]*\*/\n@scope \(:root\[data-motyw="jasny"\]\)[^{\n]*\{\n'
    r"  \.kino \{(.*?)^  \}",
    re.S | re.M,
)
COLOR_OK = re.compile(r"var\(--kino-(?:tekst|tekst-2|zloto)\)|inherit|currentColor", re.I)


@dataclass(frozen=True)
class Token:
    hex: str
    alpha: float


@dataclass(frozen=True)
class Result:
    ok: bool
    text: str


def load_tokens(path: Path = TOKENS, group_name: str = "kino") -> dict[str, Token]:
    raw = cast(dict[str, object], json.loads(path.read_text("utf-8")))
    group = raw.get(group_name)
    if not isinstance(group, dict):
        raise ValueError(f"brak grupy '{group_name}' w tokenach sceny")
    out: dict[str, Token] = {}
    for name, tok in cast(dict[str, object], group).items():
        if name.startswith("$"):
            continue
        if not isinstance(tok, dict):
            raise ValueError(f"token kino.{name} nie jest obiektem")
        d = cast(dict[str, object], tok)
        value, alpha = d.get("$value"), d.get("alpha", 1.0)
        if d.get("$type") != "color" or not isinstance(value, str):
            raise ValueError(f"token kino.{name}: wymagane $type 'color' i $value")
        if not isinstance(alpha, int | float) or not 0 < float(alpha) <= 1:
            raise ValueError(f"token kino.{name}: alpha musi być w (0, 1]")
        parse_hex(value)
        out[name] = Token(hex=value.upper(), alpha=float(alpha))
    return out


def css_value(tok: Token) -> str:
    """Wartość zmiennej CSS dla tokenu: hex małymi literami albo rgba(r, g, b, a)."""
    if tok.alpha == 1.0:
        return tok.hex.lower()
    r, g, b = (int(tok.hex[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {tok.alpha:g})"


def composite(tok: Token, under_hex: str) -> str:
    """Kolor szkła `tok` złożony (alpha) z nieprzezroczystym podkładem."""
    fg = [int(tok.hex[i : i + 2], 16) for i in (1, 3, 5)]
    bg = [int(under_hex[i : i + 2], 16) for i in (1, 3, 5)]
    mixed = (round(tok.alpha * f + (1 - tok.alpha) * b) for f, b in zip(fg, bg, strict=True))
    return "#" + "".join(f"{c:02X}" for c in mixed)


def scene_block(css: str) -> str:
    m = re.search(r"^\.kino \{(.*?)^\}", css, re.S | re.M)
    if m is None:
        raise ValueError("kino.css: brak bloku `.kino { … }`")
    return m.group(1)


def light_block(css: str) -> str:
    m = LIGHT_BLOCK.search(css)
    if m is None:
        raise ValueError("jasny.css: brak bloku tokenów `.kino { … }` w @scope trybu jasnego")
    return m.group(1)


def check_light(tokens: dict[str, Token], dark: dict[str, Token], css: str) -> list[Result]:
    """Tryb jasny: zmienne bloku jasnego = tokeny `kino-jasny`, te same nazwy co w ciemnym,
    kontrast tekstu na jasnym szkle nad czernią i nad tłem sceny."""
    results = [
        Result(ok=False, text=f"kino-jasny.{n}: nazwa tylko w jednym trybie")
        for n in sorted(set(tokens) ^ set(dark))
    ]
    declared = dict(re.findall(r"--kino-([a-z0-9-]+):\s*([^;]+);", light_block(css)))
    for name, tok in tokens.items():
        want, got = css_value(tok), declared.get(name, "").strip() or None
        results.append(Result(ok=got == want, text=f"[jasny] --kino-{name}: {got} (token: {want})"))
    results.extend(_contrast(tokens, WORST_UNDER_LIGHT, "[jasny] "))
    return results


def _contrast(tokens: dict[str, Token], under_list: tuple[str, str], label: str) -> list[Result]:
    results: list[Result] = []
    for fg in TEXT:
        for glass in GLASS:
            for under in under_list:
                if fg not in tokens or glass not in tokens:
                    results.append(Result(ok=False, text=f"brak tokenu kino.{fg} albo {glass}"))
                    continue
                base = tokens[under].hex if under in tokens else under
                bg = composite(tokens[glass], base)
                ratio = contrast_ratio(tokens[fg].hex, bg)
                results.append(
                    Result(
                        ok=ratio >= MIN_TEXT,
                        text=f"{label}kontrast {fg} na {glass} nad {under}: {ratio:.2f}:1 "
                        f"(min. {MIN_TEXT}:1)",
                    )
                )
    return results


def check(tokens: dict[str, Token], css: str) -> list[Result]:
    results: list[Result] = []
    declared = dict(re.findall(r"--kino-([a-z0-9-]+):\s*([^;]+);", scene_block(css)))
    color_vars = {k: v.strip() for k, v in declared.items() if re.match(r"#|rgba?\(", v.strip())}
    for name, tok in tokens.items():
        want, got = css_value(tok), color_vars.get(name)
        results.append(
            Result(ok=got == want, text=f"--kino-{name}: {got} (token: {want})"),
        )
    for name in sorted(set(color_vars) - set(tokens)):
        results.append(Result(ok=False, text=f"--kino-{name}: kolor spoza tokenów sceny"))
    for no, line in enumerate(css.splitlines(), start=1):
        m = re.match(r"\s*color:\s*([^;]+);", line)
        if m and not COLOR_OK.fullmatch(m.group(1).strip()):
            results.append(Result(ok=False, text=f"kino.css:{no}: kolor tekstu spoza tokenów"))
    results.extend(_contrast(tokens, WORST_UNDER, ""))
    return results


def main() -> int:
    dark = load_tokens()
    results = check(dark, CSS.read_text("utf-8"))
    results.extend(
        check_light(load_tokens(group_name="kino-jasny"), dark, CSS_JASNY.read_text("utf-8"))
    )
    for r in results:
        print(f"{'PASS' if r.ok else 'FAIL'} {r.text}")
    failed = [r for r in results if not r.ok]
    print(f"== tokeny sceny: {len(results) - len(failed)} PASS, {len(failed)} FAIL ==")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
