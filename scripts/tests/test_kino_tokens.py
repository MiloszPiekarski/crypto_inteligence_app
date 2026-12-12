"""Kontrola tokenów sceny (E12d, G12p3, `web-kino-tokeny`): wartości referencyjne liczone
ręcznie i mutacje, które kontrola musi złapać."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import kino_tokens as kt  # noqa: E402

CSS = kt.CSS.read_text("utf-8")


def failed(css: str, tokens: dict[str, kt.Token] | None = None) -> list[str]:
    return [r.text for r in kt.check(tokens or kt.load_tokens(), css) if not r.ok]


def test_repo_tokens_and_css_pass() -> None:
    assert failed(CSS) == []


def test_composite_hand_computed() -> None:
    # #090D16 z kryciem 0,74 nad bielą: 0,74·9 + 0,26·255 = 72,96 → 73 (0x49),
    # 0,74·13 + 66,3 = 75,92 → 76 (0x4C), 0,74·22 + 66,3 = 82,58 → 83 (0x53)
    assert kt.composite(kt.Token("#090D16", 0.74), "#FFFFFF") == "#494C53"
    assert kt.composite(kt.Token("#F3F5F9", 1.0), "#000000") == "#F3F5F9"
    assert kt.css_value(kt.Token("#D6E2FF", 0.12)) == "rgba(214, 226, 255, 0.12)"
    assert kt.css_value(kt.Token("#F2B84B", 1.0)) == "#f2b84b"


def test_css_value_differs_from_token_fails() -> None:
    zmieniony = CSS.replace("--kino-zloto: #f2b84b;", "--kino-zloto: #ffcc00;")
    assert any("--kino-zloto" in f for f in failed(zmieniony))


def test_extra_color_variable_fails() -> None:
    dodany = CSS.replace("--kino-tlo: #04060b;", "--kino-tlo: #04060b;\n  --kino-roz: #ff00aa;")
    assert any("--kino-roz: kolor spoza tokenów" in f for f in failed(dodany))


def test_literal_text_color_fails() -> None:
    dopisany = CSS + "\n.cos {\n  color: #ff0000;\n}\n"
    assert any("kolor tekstu spoza tokenów" in f for f in failed(dopisany))


def test_too_transparent_glass_fails_contrast() -> None:
    tokens = dict(kt.load_tokens())
    tokens["szklo"] = kt.Token(tokens["szklo"].hex, 0.66)
    css = CSS.replace("rgba(9, 13, 22, 0.74);", "rgba(9, 13, 22, 0.66);", 1)
    assert any("kontrast tekst-2 na szklo nad #FFFFFF" in f for f in failed(css, tokens))
