"""Testy sprawdzenia tokenów design systemu (E12a, bramka G12p).

Wartości referencyjne liczone niezależnie od `scripts/design_tokens.py`:
- CIEDE2000: dane testowe Sharma, Wu, Dalal (2005), Color Res. Appl. 30(1), tab. 1
  (przypadek 14 pominięty: odcień dokładnie 180°, wynik zależy od platformy, jak w colour-science);
- Lab, symulacja daltonizmu (Machado 2009) i ΔE2000 par po symulacji: colour-science 0.4.7,
  symulacja potwierdzona drugą biblioteką colorspacious 1.1.2
  (`scripts/tests/fixtures/design_tokens_reference.json`, generator
  `docs/praca/gui/narzedzia/referencje_kolorow.py`);
- kontrast: przykłady z definicji WCAG (czarny na białym 21:1, #767676 na białym 4,54:1,
  #777777 na białym 4,48:1, czyli tuż poniżej 4,5:1).
"""

import copy
import json
from pathlib import Path
from typing import Any

import design_tokens as dt
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[2]
REF = json.loads(
    (Path(__file__).parent / "fixtures" / "design_tokens_reference.json").read_text("utf-8")
)
TOKENS: dict[str, Any] = json.loads(dt.TOKENS.read_text("utf-8"))

# Sharma (2005): (L1, a1, b1), (L2, a2, b2), ΔE00; bez przypadku 14.
SHARMA: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = [
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
    ((50.0, 2.8361, -74.0200), (50.0, 0.0, -82.7485), 3.4412),
    ((50.0, -1.3802, -84.2814), (50.0, 0.0, -82.7485), 1.0000),
    ((50.0, -1.1848, -84.8006), (50.0, 0.0, -82.7485), 1.0000),
    ((50.0, -0.9009, -85.5211), (50.0, 0.0, -82.7485), 1.0000),
    ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
    ((50.0, -1.0, 2.0), (50.0, 0.0, 0.0), 2.3669),
    ((50.0, 2.49, -0.001), (50.0, -2.49, 0.0009), 7.1792),
    ((50.0, 2.49, -0.001), (50.0, -2.49, 0.0010), 7.1792),
    ((50.0, 2.49, -0.001), (50.0, -2.49, 0.0011), 7.2195),
    ((50.0, 2.49, -0.001), (50.0, -2.49, 0.0012), 7.2195),
    ((50.0, -0.001, 2.49), (50.0, 0.0009, -2.49), 4.8045),
    ((50.0, -0.001, 2.49), (50.0, 0.0011, -2.49), 4.7461),
    ((50.0, 2.5, 0.0), (50.0, 0.0, -2.5), 4.3065),
    ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
    ((50.0, 2.5, 0.0), (61.0, -5.0, 29.0), 22.8977),
    ((50.0, 2.5, 0.0), (56.0, -27.0, -3.0), 31.9030),
    ((50.0, 2.5, 0.0), (58.0, 24.0, 15.0), 19.4535),
    ((50.0, 2.5, 0.0), (50.0, 3.1736, 0.5854), 1.0000),
    ((50.0, 2.5, 0.0), (50.0, 3.2972, 0.0), 1.0000),
    ((50.0, 2.5, 0.0), (50.0, 1.8634, 0.5757), 1.0000),
    ((50.0, 2.5, 0.0), (50.0, 3.2592, 0.3350), 1.0000),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((63.0109, -31.0961, -5.8663), (62.8187, -29.7946, -4.0864), 1.2630),
    ((61.2901, 3.7196, -5.3901), (61.4292, 2.2480, -4.9620), 1.8731),
    ((35.0831, -44.1164, 3.7933), (35.0232, -40.0716, 1.5901), 1.8645),
    ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373),
    ((36.4612, 47.8580, 18.3852), (36.2715, 50.5065, 21.2231), 1.4146),
    ((90.8027, -2.0831, 1.4410), (91.1528, -1.6435, 0.0447), 1.4441),
    ((90.9257, -0.5406, -0.9208), (88.6381, -0.8985, -0.7239), 1.5381),
    ((6.7747, -0.2908, -2.4247), (5.8714, -0.0985, -2.2286), 0.6377),
    ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
]

hex_colors = st.integers(min_value=0, max_value=0xFFFFFF).map(lambda n: f"#{n:06X}")


# ---------------- wartości referencyjne ----------------


@pytest.mark.parametrize(("lab1", "lab2", "expected"), SHARMA)
def test_ciede2000_sharma(lab1: dt.Vec, lab2: dt.Vec, expected: float) -> None:
    assert dt.delta_e_2000(lab1, lab2) == pytest.approx(expected, abs=1e-4)
    assert dt.delta_e_2000(lab2, lab1) == pytest.approx(expected, abs=1e-4)


def test_sharma_complete() -> None:
    assert len(SHARMA) == 33  # 34 przypadki Sharmy bez 14.


@pytest.mark.parametrize(
    ("fg", "bg", "expected"),
    [
        ("#000000", "#FFFFFF", 21.0),
        ("#767676", "#FFFFFF", 4.54),
        ("#777777", "#FFFFFF", 4.48),
        ("#FFFFFF", "#FFFFFF", 1.0),
    ],
)
def test_contrast_wcag_examples(fg: str, bg: str, expected: float) -> None:
    assert round(dt.contrast_ratio(fg, bg), 2) == expected
    assert dt.contrast_ratio(bg, fg) == dt.contrast_ratio(fg, bg)


def test_contrast_threshold_boundary() -> None:
    # #767676 przechodzi 4,5:1, #777777 już nie: granica liczona bez zaokrąglania.
    assert dt.contrast_ratio("#767676", "#FFFFFF") >= dt.MIN_TEXT
    assert dt.contrast_ratio("#777777", "#FFFFFF") < dt.MIN_TEXT


@pytest.mark.parametrize("color", sorted(REF["kolory"]))
def test_lab_and_cvd_match_reference(color: str) -> None:
    entry = REF["kolory"][color]
    assert dt.lab_from_linear(dt.linear_rgb(color)) == pytest.approx(entry["lab"], abs=1e-6)
    assert set(entry["cvd"]) == set(dt.MACHADO_2009)
    for kind, ref in entry["cvd"].items():
        sim = dt.simulate_cvd(color, kind)
        assert sim == pytest.approx(ref["rgb_liniowe"], abs=1e-9)
        assert dt.lab_from_linear(sim) == pytest.approx(ref["lab"], abs=1e-6)


@pytest.mark.parametrize("pair", REF["pary_cvd_delta_e2000"], ids=lambda p: f"{p['a']}-{p['b']}")
def test_cvd_delta_e_matches_reference(pair: dict[str, Any]) -> None:
    for kind in dt.MACHADO_2009:
        assert dt.cvd_delta_e(pair["a"], pair["b"], kind) == pytest.approx(pair[kind], abs=1e-6)


def test_classic_green_red_is_not_distinguishable() -> None:
    # Zielony/czerwony (#0B6E4F/#C0392B) przy protanopii: ΔE00 ok. 8,7 < 20 (wartość referencyjna).
    pair = next(p for p in REF["pary_cvd_delta_e2000"] if p["a"] == "#0B6E4F")
    assert pair["protanopia"] < dt.MIN_DELTA_E_CVD
    assert dt.cvd_delta_e("#0B6E4F", "#C0392B", "protanopia") < dt.MIN_DELTA_E_CVD


# ---------------- właściwości ----------------


@settings(max_examples=300, deadline=None)
@given(hex_colors, hex_colors)
def test_properties_contrast(a: str, b: str) -> None:
    r = dt.contrast_ratio(a, b)
    assert 1.0 <= r <= 21.0 + 1e-9
    assert r == dt.contrast_ratio(b, a)
    assert dt.contrast_ratio(a, a) == 1.0


@settings(max_examples=300, deadline=None)
@given(hex_colors, hex_colors, st.sampled_from(sorted(dt.MACHADO_2009)))
def test_properties_cvd_delta_e(a: str, b: str, kind: str) -> None:
    sim = dt.simulate_cvd(a, kind)
    assert all(0.0 <= c <= 1.0 for c in sim)
    d = dt.cvd_delta_e(a, b, kind)
    assert d >= 0.0
    assert d == pytest.approx(dt.cvd_delta_e(b, a, kind), abs=1e-9)
    assert dt.cvd_delta_e(a, a, kind) == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize("bad", ["1565C0", "#1565C", "#1565CG", "#1565C0FF", ""])
def test_parse_hex_rejects(bad: str) -> None:
    with pytest.raises(ValueError, match="#RRGGBB"):
        dt.parse_hex(bad)


# ---------------- tokeny aplikacji i mutacje ----------------


def _failed(tokens: dict[str, Any]) -> list[str]:
    return [r.text for r in dt.check_tokens(tokens) if not r.ok]


def test_app_tokens_pass() -> None:
    results = dt.check_tokens(TOKENS)
    assert [r.text for r in results if not r.ok] == []
    # 10 tekstów x 2 tła + 2 pary + 5 grafik x 2 tła + 3 symulacje + znak (audyt E12a: neutralny,
    # kalibracja-idealna).
    # E12b: scena (5 par tekstu, 1 grafiki, 3 symulacje dla pary wzrost/spadek na scenie).
    scene = 5 + 1 + 3
    # E12b: motyw aplikacji (grupa `motyw`): te same reguły co `color` bez sceny, plus tekst
    # przycisku głównego (tlo na akcent).
    base = 20 + 2 + 10 + 3
    # E12-6: tryb jasny (grupa `motyw-jasny`), te same reguły co `motyw`.
    assert len(results) == base + scene + (base + 1) + (base + 1) + 1


def test_light_theme_missing_group_fails() -> None:
    t = copy.deepcopy(TOKENS)
    del t["motyw-jasny"]
    with pytest.raises(ValueError, match="motyw-jasny"):
        dt.check_tokens(t)


def test_light_theme_names_must_match_dark() -> None:
    t = copy.deepcopy(TOKENS)
    del t["motyw-jasny"]["neutralny"]
    t["motyw-jasny"]["nowy"] = {"$type": "color", "$value": "#000000"}
    bledy = _failed(t)
    assert any("[motyw-jasny] nazwa neutralny tylko w jednym trybie" in b for b in bledy)
    assert any("[motyw-jasny] nazwa nowy tylko w jednym trybie" in b for b in bledy)


def test_light_theme_low_contrast_fails() -> None:
    # złoto marki z ciemnego motywu na jasnym tle: 1,6:1 (dlatego akcent jasny to #8A5A00)
    t = copy.deepcopy(TOKENS)
    t["motyw-jasny"]["akcent"]["$value"] = "#F2B84B"
    assert any("[motyw-jasny] kontrast tekstu akcent na tlo" in b for b in _failed(t))


def _mutate(path: list[str], value: object) -> dict[str, Any]:
    t = copy.deepcopy(TOKENS)
    node = t
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return t


def test_mutation_green_red_pair_fails() -> None:
    t = _mutate(["color", "wzrost", "$value"], "#0B6E4F")
    t["color"]["spadek"]["$value"] = "#C0392B"
    failed = _failed(t)
    assert any("protanopia" in f for f in failed)


def test_mutation_low_text_contrast_fails() -> None:
    failed = _failed(_mutate(["color", "tekst-drugorzedny", "$value"], "#8A93A3"))
    assert any("tekst-drugorzedny na powierzchnia" in f for f in failed)


def test_mutation_new_pairs_guarded() -> None:
    """Pary dopisane po audycie E12a: neutralny (tekst) i kalibracja-idealna (grafika)."""
    failed = _failed(_mutate(["color", "neutralny", "$value"], "#9AA1AC"))
    assert any("tekstu neutralny na tlo" in f for f in failed)
    failed = _failed(_mutate(["color", "kalibracja-idealna", "$value"], "#C4C9D1"))
    assert any("grafiki kalibracja-idealna na powierzchnia" in f for f in failed)


def test_mutation_scene_pairs_guarded() -> None:
    """E12b: tokeny ciemnej sceny mają te same progi (tekst, grafika, daltonizm)."""
    failed = _failed(_mutate(["color", "scena-tekst-drugorzedny", "$value"], "#5A6272"))
    assert any("tekstu scena-tekst-drugorzedny na scena-tlo" in f for f in failed)
    failed = _failed(_mutate(["color", "scena-linia", "$value"], "#2A3347"))
    assert any("grafiki scena-linia na scena-tlo" in f for f in failed)
    t = _mutate(["color", "scena-wzrost", "$value"], "#4CAF7A")
    t["color"]["scena-spadek"]["$value"] = "#E0604F"
    assert any("scena-wzrost/scena-spadek" in f for f in _failed(t))
    t = copy.deepcopy(TOKENS)
    del t["color"]["scena-tlo"]
    assert any("brak wymaganego tokenu color.scena-tlo" in f for f in _failed(t))


def test_mutation_theme_guarded() -> None:
    """E12b: motyw aplikacji jest obowiązkowy i ma te same progi co kolory makiet."""
    t = copy.deepcopy(TOKENS)
    del t["motyw"]
    with pytest.raises(ValueError, match="brak grupy 'motyw'"):
        dt.check_tokens(t)
    failed = _failed(_mutate(["motyw", "tekst-drugorzedny", "$value"], "#5A6272"))
    assert any("[motyw] kontrast tekstu tekst-drugorzedny na tlo" in f for f in failed)
    failed = _failed(_mutate(["motyw", "akcent", "$value"], "#3A2E0F"))
    assert any("[motyw] kontrast tekstu akcent na powierzchnia" in f for f in failed)
    assert any("[motyw] kontrast tekstu tlo na akcent" in f for f in failed)
    failed = _failed(_mutate(["motyw", "wykres-os", "$value"], "#26324A"))
    assert any("[motyw] kontrast grafiki wykres-os" in f for f in failed)
    t = _mutate(["motyw", "wzrost", "$value"], "#4CAF7A")
    t["motyw"]["spadek"]["$value"] = "#E0604F"
    assert any("[motyw] rozróżnialność wzrost/spadek" in f for f in _failed(t))
    t = copy.deepcopy(TOKENS)
    del t["motyw"]["blad"]
    assert any("brak wymaganego tokenu motyw.blad" in f for f in _failed(t))


def test_mutation_low_graphic_contrast_fails() -> None:
    failed = _failed(_mutate(["color", "obramowanie-kontrolki", "$value"], "#B0B6C0"))
    assert any("grafiki obramowanie-kontrolki" in f for f in failed)


def test_mutation_missing_token_fails() -> None:
    t = copy.deepcopy(TOKENS)
    del t["color"]["spadek"]
    assert any("color.spadek" in f for f in _failed(t))


def test_mutation_same_sign_fails() -> None:
    failed = _failed(_mutate(["kierunek", "spadek", "znak"], "▲"))
    assert any("znak inny niż kolor" in f for f in failed)


def test_mutation_missing_direction_fails() -> None:
    t = copy.deepcopy(TOKENS)
    del t["kierunek"]
    assert any("kierunek" in f for f in _failed(t))


def test_mutation_bad_type_raises() -> None:
    with pytest.raises(ValueError, match=r"color\.tlo"):
        dt.check_tokens(_mutate(["color", "tlo", "$type"], "dimension"))


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert dt.main(["x"]) == 0
    assert "0 FAIL" in capsys.readouterr().out
    bad = tmp_path / "t.json"
    bad.write_text(json.dumps(_mutate(["color", "spadek", "$value"], "#1565C1")), "utf-8")
    assert dt.main(["x", str(bad)]) == 1
    assert "FAIL rozróżnialność" in capsys.readouterr().out
    (tmp_path / "zly.json").write_text("[]", "utf-8")
    assert dt.main(["x", str(tmp_path / "zly.json")]) == 1


def test_cvd_threshold_boundary() -> None:
    """Drugi audyt E12b, U6 (S05): próg ΔE2000 20 z obu stron. Kolory policzone z obecnego
    `wzrost` (#1565C0): #6E4C61 ma najmniejsze ΔE po symulacjach 19,78, #6F4C60 ma 20,15."""
    assert dt.MIN_DELTA_E_CVD == 20.0
    near = "#6E4C61"
    assert 19.5 < min(dt.cvd_delta_e("#1565C0", near, k) for k in dt.MACHADO_2009) < 20
    failed = _failed(_mutate(["color", "spadek", "$value"], near))
    assert any("rozróżnialność wzrost/spadek" in f for f in failed)
    far = "#6F4C60"
    assert 20 <= min(dt.cvd_delta_e("#1565C0", far, k) for k in dt.MACHADO_2009) < 20.5
    failed = _failed(_mutate(["color", "spadek", "$value"], far))
    assert not any("rozróżnialność wzrost/spadek" in f for f in failed)
