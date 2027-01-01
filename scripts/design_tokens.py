"""Sprawdzenie tokenów design systemu GoatCash (E12a, bramka G12p, F-38, NF-06).

Źródło tokenów: `apps/web/design/tokens.json` (format W3C Design Tokens: `$type`, `$value`).
Reguły (zaakceptowane przez właściciela 30.11.2026; wymaganie F-39 w `docs/wymagania.yaml`):

- kontrast WCAG 2.2 AA: tekst ≥ 4,5:1 (SC 1.4.3), elementy graficzne i obramowania
  kontrolek ≥ 3:1 (SC 1.4.11) względem każdego tła, na którym występują;
- kolory wzrostu i spadku rozróżnialne dla osób z daltonizmem: CIEDE2000 ≥ 20 po symulacji
  protanopii, deuteranopii i tritanopii (Machado, Oliveira, Fernandes 2009, nasilenie 1,0);
- kierunek zmiany nigdy tylko kolorem: wzrost i spadek mają różne znaki (▲/▼) i prefiksy.

Implementacja w czystym Pythonie (bez zależności): wartości referencyjne liczone niezależnie
(dane testowe Sharmy dla CIEDE2000, colour-science i colorspacious dla symulacji, przykłady
WCAG) są w `scripts/tests/test_design_tokens.py`.

Uruchomienie: `uv run python scripts/design_tokens.py [ścieżka]` (domyślnie tokeny aplikacji).
"""

from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parent.parent
TOKENS = ROOT / "apps" / "web" / "design" / "tokens.json"

MIN_TEXT = 4.5
MIN_GRAPHIC = 3.0
MIN_DELTA_E_CVD = 20.0

Matrix = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]
Vec = tuple[float, float, float]

# Machado, Oliveira, Fernandes (2009), tabela macierzy dla nasilenia 1,0; działają na sRGB
# liniowym. Tritanopia w tym modelu jest przybliżeniem (zastrzeżenie autorów).
MACHADO_2009: dict[str, Matrix] = {
    "protanopia": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deuteranopia": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritanopia": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}

# sRGB liniowe → XYZ: macierz normatywna IEC 61966-2-1 (4 miejsca po przecinku); biel D65
# z chromatyczności x = 0,3127, y = 0,3290 (biel odniesienia dla CIELAB).
SRGB_TO_XYZ: Matrix = (
    (0.4124, 0.3576, 0.1805),
    (0.2126, 0.7152, 0.0722),
    (0.0193, 0.1192, 0.9505),
)
WHITE_D65: Vec = (0.3127 / 0.3290, 1.0, (1 - 0.3127 - 0.3290) / 0.3290)

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# Wymagane pary (token koloru, token tła). Zapisane tu, a nie w pliku tokenów, żeby
# usunięcie pary z tokenów nie wyłączało sprawdzenia.
BACKGROUNDS = ("tlo", "powierzchnia")
TEXT_TOKENS = (
    "tekst",
    "tekst-drugorzedny",
    "akcent",
    "wzrost",
    "spadek",
    "neutralny",
    "blad",
    "ryzyko-niskie",
    "ryzyko-podwyzszone",
    "ryzyko-wysokie",
)
GRAPHIC_TOKENS = (
    "obramowanie-kontrolki",
    "wykres-os",
    "fokus",
    "stozek-mediana",
    "kalibracja-idealna",
)
EXTRA_PAIRS_TEXT = (
    ("ostrzezenie-tekst", "ostrzezenie-tlo"),
    ("tekst", "ostrzezenie-tlo"),
)
# E12b: scena (moneta, lina agentów); te same progi. Tylko w grupie `color`.
SCENE_PAIRS_TEXT = (
    ("scena-tekst", "scena-tlo"),
    ("scena-tekst-drugorzedny", "scena-tlo"),
    ("scena-zloto", "scena-tlo"),
    ("scena-wzrost", "scena-tlo"),
    ("scena-spadek", "scena-tlo"),
)
SCENE_PAIRS_GRAPHIC = (("scena-linia", "scena-tlo"),)
DISTINGUISHABLE = (("wzrost", "spadek"),)
SCENE_DISTINGUISHABLE = (("scena-wzrost", "scena-spadek"),)
# E12b: motyw aplikacji (grupa `motyw`): te same nazwy i reguły co `color`; tło przycisku
# głównego to `akcent`, a jego tekst to `tlo`.
THEME_GROUP = "motyw"
# E12-6: tryb jasny (grupa `motyw-jasny`, atrybut data-motyw="jasny"): te same reguły co `motyw`.
LIGHT_THEME_GROUP = "motyw-jasny"
THEME_PAIRS_TEXT = (("tlo", "akcent"),)


def parse_hex(value: str) -> Vec:
    if not HEX_RE.match(value):
        raise ValueError(f"kolor musi mieć postać #RRGGBB: {value!r}")
    return (int(value[1:3], 16) / 255, int(value[3:5], 16) / 255, int(value[5:7], 16) / 255)


def to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4  # noqa: PLR2004


def linear_rgb(value: str) -> Vec:
    r, g, b = parse_hex(value)
    return (to_linear(r), to_linear(g), to_linear(b))


def relative_luminance(value: str) -> float:
    """Luminancja względna WCAG 2.x."""
    r, g, b = linear_rgb(value)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: str, b: str) -> float:
    """Kontrast WCAG 2.x: (L1 + 0,05) / (L2 + 0,05), L1 jaśniejszy."""
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _mul(m: Matrix, v: Vec) -> Vec:
    return (
        m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
        m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
        m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2],
    )


def simulate_cvd(value: str, kind: str) -> Vec:
    """Kolor widziany przy danym typie daltonizmu, w sRGB liniowym przyciętym do [0, 1]."""
    sim = _mul(MACHADO_2009[kind], linear_rgb(value))
    return (min(max(sim[0], 0.0), 1.0), min(max(sim[1], 0.0), 1.0), min(max(sim[2], 0.0), 1.0))


def lab_from_linear(rgb: Vec) -> Vec:
    x, y, z = _mul(SRGB_TO_XYZ, rgb)

    def f(t: float) -> float:
        d = 6 / 29
        return t ** (1 / 3) if t > d**3 else t / (3 * d * d) + 4 / 29

    fx, fy, fz = f(x / WHITE_D65[0]), f(y / WHITE_D65[1]), f(z / WHITE_D65[2])
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def delta_e_2000(lab1: Vec, lab2: Vec) -> float:
    """CIEDE2000 (kL = kC = kH = 1), wzory jak w Sharma, Wu, Dalal (2005)."""
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c_bar = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(c_bar**7 / (c_bar**7 + 25**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0

    dlp = l2 - l1
    dcp = c2p - c1p
    if c1p * c2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:  # noqa: PLR2004
        dhp = h2p - h1p
    elif h2p - h1p > 180:  # noqa: PLR2004
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    d_hp = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dhp / 2))

    lp_bar = (l1 + l2) / 2
    cp_bar = (c1p + c2p) / 2
    if c1p * c2p == 0:
        hp_bar = h1p + h2p
    elif abs(h1p - h2p) <= 180:  # noqa: PLR2004
        hp_bar = (h1p + h2p) / 2
    elif h1p + h2p < 360:  # noqa: PLR2004
        hp_bar = (h1p + h2p + 360) / 2
    else:
        hp_bar = (h1p + h2p - 360) / 2

    t = (
        1
        - 0.17 * math.cos(math.radians(hp_bar - 30))
        + 0.24 * math.cos(math.radians(2 * hp_bar))
        + 0.32 * math.cos(math.radians(3 * hp_bar + 6))
        - 0.20 * math.cos(math.radians(4 * hp_bar - 63))
    )
    d_theta = 30 * math.exp(-(((hp_bar - 275) / 25) ** 2))
    r_c = 2 * math.sqrt(cp_bar**7 / (cp_bar**7 + 25**7))
    s_l = 1 + 0.015 * (lp_bar - 50) ** 2 / math.sqrt(20 + (lp_bar - 50) ** 2)
    s_c = 1 + 0.045 * cp_bar
    s_h = 1 + 0.015 * cp_bar * t
    r_t = -math.sin(math.radians(2 * d_theta)) * r_c
    return math.sqrt(
        (dlp / s_l) ** 2 + (dcp / s_c) ** 2 + (d_hp / s_h) ** 2 + r_t * (dcp / s_c) * (d_hp / s_h)
    )


def cvd_delta_e(a: str, b: str, kind: str) -> float:
    return delta_e_2000(
        lab_from_linear(simulate_cvd(a, kind)), lab_from_linear(simulate_cvd(b, kind))
    )


@dataclass(frozen=True)
class Result:
    ok: bool
    text: str


def _colors(tokens: dict[str, object], group_name: str = "color") -> dict[str, str]:
    group = tokens.get(group_name)
    if not isinstance(group, dict):
        raise ValueError(f"brak grupy '{group_name}' w tokenach")
    out: dict[str, str] = {}
    for name, tok in cast(dict[str, object], group).items():
        if name.startswith("$"):
            continue
        if not isinstance(tok, dict):
            raise ValueError(f"token {group_name}.{name} nie jest obiektem")
        tok_d = cast(dict[str, object], tok)
        if tok_d.get("$type") != "color" or not isinstance(tok_d.get("$value"), str):
            raise ValueError(f"token {group_name}.{name}: wymagane $type 'color' i $value")
        value = cast(str, tok_d["$value"])
        parse_hex(value)
        out[name] = value
    return out


def _check_group(tokens: dict[str, object], group: str) -> list[Result]:
    """Reguły kontrastu i rozróżnialności dla jednej grupy kolorów (`color` albo `motyw`)."""
    colors = _colors(tokens, group)
    results: list[Result] = []
    scene = group == "color"
    label = "" if scene else f"[{group}] "
    # tryb jasny ma dokładnie te same nazwy co motyw ciemny (wykresy i CSS przełączają nazwy 1:1)
    if group == LIGHT_THEME_GROUP:
        dark = set(_colors(tokens, THEME_GROUP))
        for name in sorted(dark ^ set(colors)):
            results.append(Result(ok=False, text=f"{label}nazwa {name} tylko w jednym trybie"))

    def need(name: str) -> str | None:
        if name not in colors:
            results.append(Result(ok=False, text=f"brak wymaganego tokenu {group}.{name}"))
            return None
        return colors[name]

    def contrast(fg: str, bg: str, minimum: float, kind: str) -> None:
        a, b = need(fg), need(bg)
        if a is None or b is None:
            return
        ratio = contrast_ratio(a, b)
        results.append(
            Result(
                ok=ratio >= minimum,
                text=f"{label}kontrast {kind} {fg} na {bg}: {ratio:.2f}:1 (min. {minimum}:1)",
            )
        )

    for fg in TEXT_TOKENS:
        for bg in BACKGROUNDS:
            contrast(fg, bg, MIN_TEXT, "tekstu")
    for fg, bg in EXTRA_PAIRS_TEXT + (SCENE_PAIRS_TEXT if scene else THEME_PAIRS_TEXT):
        contrast(fg, bg, MIN_TEXT, "tekstu")
    for fg in GRAPHIC_TOKENS:
        for bg in BACKGROUNDS:
            contrast(fg, bg, MIN_GRAPHIC, "grafiki")
    for fg, bg in SCENE_PAIRS_GRAPHIC if scene else ():
        contrast(fg, bg, MIN_GRAPHIC, "grafiki")

    for a_name, b_name in DISTINGUISHABLE + (SCENE_DISTINGUISHABLE if scene else ()):
        a, b = need(a_name), need(b_name)
        if a is None or b is None:
            continue
        for kind in MACHADO_2009:
            d = cvd_delta_e(a, b, kind)
            results.append(
                Result(
                    ok=d >= MIN_DELTA_E_CVD,
                    text=f"{label}rozróżnialność {a_name}/{b_name} ({kind}): "
                    f"ΔE2000 {d:.1f} (min. {MIN_DELTA_E_CVD:.0f})",
                )
            )

    return results


def check_tokens(tokens: dict[str, object]) -> list[Result]:
    results = _check_group(tokens, "color")
    # Motyw aplikacji (E12b) jest obowiązkowy: bez grupy `motyw` kontrola pada.
    results.extend(_check_group(tokens, THEME_GROUP))
    # Tryb jasny (E12-6) też obowiązkowy: bez grupy `motyw-jasny` kontrola pada.
    results.extend(_check_group(tokens, LIGHT_THEME_GROUP))
    results.extend(_check_direction(tokens))
    return results


def _check_direction(tokens: dict[str, object]) -> list[Result]:
    """Wzrost i spadek oznaczone znakiem i prefiksem, nie tylko kolorem (WCAG SC 1.4.1)."""
    group = tokens.get("kierunek")
    if not isinstance(group, dict):
        return [Result(ok=False, text="brak grupy 'kierunek' (znak inny niż kolor)")]
    g = cast(dict[str, object], group)
    marks: dict[str, tuple[str, str]] = {}
    for name in ("wzrost", "spadek"):
        item = g.get(name)
        if not isinstance(item, dict):
            return [Result(ok=False, text=f"brak kierunek.{name}")]
        d = cast(dict[str, object], item)
        znak, prefiks = d.get("znak"), d.get("prefiks")
        if (
            not isinstance(znak, str)
            or not znak.strip()
            or not isinstance(prefiks, str)
            or not prefiks.strip()
        ):
            return [Result(ok=False, text=f"kierunek.{name}: wymagany niepusty 'znak' i 'prefiks'")]
        marks[name] = (znak.strip(), prefiks.strip())
    up, down = marks["wzrost"], marks["spadek"]
    ok = up[0] != down[0] and up[1] != down[1]
    return [
        Result(
            ok=ok, text=f"znak inny niż kolor: wzrost {up[0]} {up[1]}, spadek {down[0]} {down[1]}"
        )
    ]


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else TOKENS
    try:
        data = cast(object, json.loads(path.read_text(encoding="utf-8")))
        if not isinstance(data, dict):
            raise ValueError("plik tokenów musi być obiektem JSON")
        results = check_tokens(cast(dict[str, object], data))
    except (OSError, ValueError) as exc:
        print(f"FAIL {path}: {exc}")
        return 1
    for r in results:
        print(f"{'PASS' if r.ok else 'FAIL'} {r.text}")
    failed = sum(not r.ok for r in results)
    print(f"== tokeny: {len(results) - failed} PASS, {failed} FAIL ==")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
