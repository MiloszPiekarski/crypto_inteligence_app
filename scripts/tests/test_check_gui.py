"""Testy kompletności projektu GUI (E12a, bramka G12p, F-38) i makiet niskiej wierności."""

import random
import re
import shutil
import struct
import zlib
from pathlib import Path

import check_gui as cg
import gui_wireframes as gw
import pytest
import yaml


@pytest.fixture
def gui(tmp_path: Path) -> Path:
    dst = tmp_path / "gui"
    shutil.copytree(cg.GUI, dst, ignore=shutil.ignore_patterns("eksport"))
    # Kopia bez eksportu i bez linku do Figmy: testy nie zależą od tego, czy prawdziwy link
    # jest już w repo (dopisany w PR makiet).
    readme = dst / "README.md"
    readme.write_text(cg.FIGMA_LINK.sub("", readme.read_text("utf-8")), "utf-8")
    return dst


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text("utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), "utf-8")


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _png(width: int, height: int = 900, seed: str = "x", density: float = 0.02) -> bytes:
    """PNG z blokiem IDAT o zadanej gęstości (B/px); seed daje różną treść plików.

    Kontrola nie dekoduje obrazu, więc wystarczą pseudolosowe bajty o właściwej długości.
    """
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    idat = random.Random(seed).randbytes(int(width * height * density) + 1)
    return cg.PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _blank_png(width: int = 1440, height: int = 900) -> bytes:
    """Prawdziwy, jednolicie biały PNG (RGBA), jak pusta ramka z Figmy."""
    raw = b"".join(b"\x00" + b"\xff" * width * 4 for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        cg.PNG_SIGNATURE
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )


def _exports(gui: Path, width: int = 1440) -> None:
    for rel in cg.expected_exports(cg.load_manifest(gui)):
        p = gui / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"%PDF-1.7\n" if rel.endswith(".pdf") else _png(width, seed=rel))
    _edit(
        gui / "README.md",
        "Link (tylko do podglądu)",
        "https://www.figma.com/design/AbC123/GoatCash Link (tylko do podglądu)",
    )


# ---------------- specyfikacja ----------------


def test_repo_spec_complete() -> None:
    assert cg.check_spec(cg.GUI) == []


def test_manifest_matches_scope() -> None:
    m = cg.load_manifest(cg.GUI)
    assert [t[0] for t in m.tasks] == ["Z1", "Z2", "Z3", "Z4"]
    assert {v.id for v in m.views} == {"przeglad", "aktywo", "laboratorium", "metody"}
    assert all(set(cg.REQUIRED_STATES) <= set(v.states) for v in m.views)
    assert {
        "karta-agenta",
        "pasek-ryzyka",
        "stozek-scenariuszy",
        "wykres-kalibracji",
        "baner-porady",
    } <= set(m.components)


def test_mutation_missing_state(gui: Path) -> None:
    _edit(
        gui / "ekrany.md",
        "### Stan: brak-danych\n\nAgent z za małą",
        "### Stan: inny\n\nAgent z za małą",
    )
    assert any("metody: brak opisu '### Stan: brak-danych'" in e for e in cg.check_spec(gui))


def test_mutation_empty_state(gui: Path) -> None:
    _edit(gui / "ekrany.md", "Tabela i wykresy jako szkielety.", "")
    assert any("Stan: ladowanie" in e for e in cg.check_spec(gui))


def test_mutation_missing_disclaimer(gui: Path) -> None:
    text = (gui / "ekrany.md").read_text("utf-8")
    start = text.index("## Laboratorium (`laboratorium`)")
    end = text.index("## Metody i wiarygodność")
    section = text[start:end].replace("`baner-porady`", "`naglowek`")
    (gui / "ekrany.md").write_text(text[:start] + section + text[end:], "utf-8")
    assert any("widok laboratorium: brak banera" in e for e in cg.check_spec(gui))


def test_mutation_manifest_without_required_state(gui: Path) -> None:
    _edit(
        gui / "widoki.yaml",
        "stany: [pusty, dane, ladowanie, brak-danych]",
        "stany: [pusty, dane, ladowanie]",
    )
    assert any(
        "laboratorium: brak obowiązkowego stanu 'brak-danych'" in e for e in cg.check_spec(gui)
    )


def test_mutation_three_tasks(gui: Path) -> None:
    data = yaml.safe_load((gui / "widoki.yaml").read_text("utf-8"))
    data["zadania"] = data["zadania"][:3]
    (gui / "widoki.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), "utf-8")
    assert any("4 zadania kluczowe" in e for e in cg.check_spec(gui))


def test_mutation_task_unknown_view(gui: Path) -> None:
    _edit(gui / "widoki.yaml", "widoki: [laboratorium]", "widoki: [lab]")
    assert any("Z4: nieznany widok 'lab'" in e for e in cg.check_spec(gui))


def test_mutation_task_section_missing(gui: Path) -> None:
    _edit(gui / "zadania.md", "## Z3: Jakie jest ryzyko", "## Z3: Inne ryzyko")
    assert any("brak sekcji '## Z3" in e for e in cg.check_spec(gui))


def test_mutation_persona_missing(gui: Path) -> None:
    _edit(gui / "persony.md", "## P2: Średniozaawansowany", "## P2: Zaawansowany")
    assert any("P2" in e for e in cg.check_spec(gui))


def test_mutation_component_missing(gui: Path) -> None:
    _edit(gui / "komponenty.md", "## Pasek ryzyka (`pasek-ryzyka`)", "## Pasek ryzyka")
    assert any("'pasek-ryzyka'" in e for e in cg.check_spec(gui))


def test_mutation_unknown_component_reference(gui: Path) -> None:
    _edit(gui / "ekrany.md", "(`tabela-przegladu`)", "(`tabela-rynku`)")
    assert any("'tabela-rynku'" in e for e in cg.check_spec(gui))


def test_mutation_lofi_missing_or_stale(gui: Path) -> None:
    (gui / "lofi" / "aktywo.svg").unlink()
    _edit(gui / "lofi" / "metody.svg", "3 z 5 agentów", "4 z 5 agentów")
    errors = cg.check_spec(gui)
    assert any("aktywo.svg" in e and "brak makiety" in e for e in errors)
    assert any("metody.svg: nieaktualny" in e for e in errors)


def test_mutation_lofi_without_disclaimer(gui: Path) -> None:
    _edit(gui / "lofi" / "przeglad.svg", "ⓘ To nie jest porada inwestycyjna.", "ⓘ Informacja.")
    _edit(
        gui / "lofi" / "przeglad.svg", "To nie jest porada inwestycyjna.</text>", "Koniec.</text>"
    )
    assert any("przeglad.svg: brak tekstu" in e for e in cg.check_spec(gui))


def test_mutation_lofi_invalid_xml(gui: Path) -> None:
    (gui / "lofi" / "laboratorium.svg").write_text("<svg><text>", "utf-8")
    assert any("laboratorium.svg: niepoprawny SVG" in e for e in cg.check_spec(gui))


def test_mutation_readme_link(gui: Path) -> None:
    # Wszystkie wystąpienia: README odsyła do komponenty.md także z tabeli decyzji.
    readme = gui / "README.md"
    text = readme.read_text("utf-8")
    assert "](komponenty.md)" in text
    readme.write_text(text.replace("](komponenty.md)", "](komponent.md)"), "utf-8")
    assert any("README.md: brak odnośnika do komponenty.md" in e for e in cg.check_spec(gui))


def test_sections_nested() -> None:
    text = "## A (`a`)\nx\n### Stan: dane\ny\n## B\nz\n### Stan: pusty\nw\n# C\n"
    top = cg.sections(text, 2)
    assert set(top) == {"A (`a`)", "B"}
    assert cg.sections(top["A (`a`)"], 3) == {"Stan: dane": "\ny\n"}
    assert "C" not in top["B"]


# ---------------- makiety niskiej wierności ----------------


def test_wireframes_deterministic_and_current() -> None:
    for view, build in gw.VIEWS.items():
        assert build() == build()
        assert (gw.OUT / f"{view}.svg").read_text("utf-8") == build()
    assert gw.main(["x", "--check"]) == 0


def test_wireframes_grid() -> None:
    x1, _ = gw.col(1, 1)
    x12, w12 = gw.col(12, 1)
    assert x1 == gw.MARGIN
    assert x12 + w12 == pytest.approx(gw.WIDTH - gw.MARGIN)
    assert gw.col(1, 12)[1] == pytest.approx(gw.WIDTH - 2 * gw.MARGIN)


# ---------------- eksport z Figmy ----------------


def test_exports_missing(gui: Path) -> None:
    errors = cg.check_exports(gui)
    assert len([e for e in errors if e.startswith("brak eksportu")]) == 18
    assert any("linku do pliku w Figmie" in e for e in errors)


def test_exports_complete(gui: Path) -> None:
    _exports(gui)
    assert cg.check_exports(gui) == []


def test_exports_retina_width_ok(gui: Path) -> None:
    _exports(gui, width=2880)
    assert cg.check_exports(gui) == []


def test_mutation_export_narrow(gui: Path) -> None:
    _exports(gui)
    (gui / "eksport" / "hifi" / "aktywo-dane.png").write_bytes(_png(1280))
    assert any("aktywo-dane.png: szerokość 1280" in e for e in cg.check_exports(gui))


def test_mutation_export_duplicate(gui: Path) -> None:
    _exports(gui)
    src = gui / "eksport" / "hifi" / "przeglad-ladowanie.png"
    shutil.copyfile(src, gui / "eksport" / "hifi" / "metody-dane.png")
    errors = cg.check_exports(gui)
    assert any("metody-dane.png: ta sama treść co" in e for e in errors)


def test_mutation_export_blank(gui: Path) -> None:
    _exports(gui)
    (gui / "eksport" / "hifi" / "metody-dane.png").write_bytes(_blank_png())
    assert any("metody-dane.png: obraz prawie pusty" in e for e in cg.check_exports(gui))


def test_mutation_export_too_short(gui: Path) -> None:
    _exports(gui)
    (gui / "eksport" / "lofi" / "aktywo.png").write_bytes(_png(1440, 10, seed="krótki"))
    assert any("aktywo.png: wysokość 10 px" in e for e in cg.check_exports(gui))


def test_blank_png_below_density_and_real_exports_above() -> None:
    """Próg gęstości rozdziela pusty obraz i najrzadszą prawdziwą makietę (szkielety)."""
    blank = _blank_png(1440, 720)
    idat = cg.png_idat_bytes(blank)
    assert idat is not None
    assert idat / (1440 * 720) < cg.MIN_IDAT_BYTES_PER_PX
    real = sorted((cg.GUI / "eksport").glob("*/*.png"))
    assert len(real) == 17
    for path in real:
        size = cg.png_size(path)
        assert size is not None
        idat = cg.png_idat_bytes(path.read_bytes())
        assert idat is not None
        assert idat / (size[0] * size[1]) >= 2 * cg.MIN_IDAT_BYTES_PER_PX


def test_mutation_export_not_png_or_pdf(gui: Path) -> None:
    _exports(gui)
    (gui / "eksport" / "lofi" / "metody.png").write_bytes(b"GIF89a" + b"\0" * 30)
    (gui / "eksport" / "design-system.pdf").write_bytes(b"not a pdf")
    errors = cg.check_exports(gui)
    assert any("metody.png: to nie jest plik PNG" in e for e in errors)
    assert any("design-system.pdf: to nie jest plik PDF" in e for e in errors)


def test_mutation_export_missing_state(gui: Path) -> None:
    _exports(gui)
    (gui / "eksport" / "hifi" / "przeglad-brak-danych.png").unlink()
    assert cg.check_exports(gui) == [
        "brak eksportu z Figmy: docs/praca/gui/eksport/hifi/przeglad-brak-danych.png"
    ]


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert cg.main(["x", "--spec"]) == 0
    assert "GUI spec: OK" in capsys.readouterr().out
    assert cg.main(["x"]) == 2


# ---------------- instrukcja Figmy: tabela zmiennych = tokeny ----------------


def test_figma_colors_match_tokens() -> None:
    assert cg._check_figma_colors(cg.GUI) == []  # pyright: ignore[reportPrivateUsage]


def test_mutation_figma_color_value(gui: Path) -> None:
    text = (gui / "figma.md").read_text("utf-8")
    old = next(line for line in text.splitlines() if line.startswith("| `spadek`"))
    _edit(gui / "figma.md", old, old.replace("#BF360C", "#C0392B"))
    assert any("zmienna spadek = #C0392B, w tokenach #BF360C" in e for e in cg.check_spec(gui))


def test_mutation_figma_color_missing_and_extra(gui: Path) -> None:
    text = (gui / "figma.md").read_text("utf-8")
    old = next(line for line in text.splitlines() if line.startswith("| `wzrost`"))
    _edit(gui / "figma.md", old, old.replace("`wzrost`", "`wzrost-stary`"))
    errors = cg.check_spec(gui)
    assert any("zmienna wzrost = brak" in e for e in errors)
    assert any("zmienna wzrost-stary nie istnieje w tokenach" in e for e in errors)


def test_mutation_figma_scene_note_required(gui: Path) -> None:
    # tokeny sceny (E12b) są poza tabelą tylko wtedy, gdy figma.md mówi o tym wprost
    _edit(gui / "figma.md", "`scena-zloto`", "`scena-zolto`")
    errors = cg.check_spec(gui)
    assert "figma.md: brak zapisu, że tokenu scena-zloto nie ma w Figmie" in errors


def test_mutation_figma_missing(gui: Path) -> None:
    (gui / "figma.md").unlink()
    assert "brak instrukcji figma.md" in cg.check_spec(gui)


# ---------------- lo-fi: spacje po imporcie do Figmy (audyt E12a) ----------------


def test_lofi_keep_spaces() -> None:
    nb = "\N{NO-BREAK SPACE}"
    assert gw.keep_spaces("[   ]   x") == f"[{nb * 3}]{nb * 3}x"
    assert gw.keep_spaces("   ( ) y") == f"{nb * 3}( ) y"
    assert gw.keep_spaces("a b c") == "a b c"


def test_lofi_svg_bez_zwijanych_spacji() -> None:
    nb = "\N{NO-BREAK SPACE}"
    svg = (cg.GUI / "lofi" / "laboratorium.svg").read_text("utf-8")
    assert f"Take-profit %: [{nb * 3}]" in svg
    for view in ("przeglad", "aktywo", "laboratorium", "metody"):
        text = (cg.GUI / "lofi" / f"{view}.svg").read_text("utf-8")
        assert re.search(r">[^<]*  [^<]*</text>", text) is None, view


def test_mutation_export_padded_blank(gui: Path) -> None:
    """Pusty obraz „napompowany” blokiem pomocniczym nie przechodzi: liczy się tylko IDAT."""
    _exports(gui)
    blank = _blank_png()
    pad = _chunk(b"tEXt", b"Comment\x00" + random.Random(1).randbytes(200_000))
    padded = blank[:-12] + pad + blank[-12:]
    (gui / "eksport" / "hifi" / "metody-dane.png").write_bytes(padded)
    assert any("metody-dane.png: obraz prawie pusty" in e for e in cg.check_exports(gui))


def test_mutation_export_truncated(gui: Path) -> None:
    """Obcięty eksport: blok IDAT deklaruje 500 000 B, a w pliku jest 10 (przegląd PR #163)."""
    _exports(gui)
    ihdr = struct.pack(">IIBBBBB", 1440, 900, 8, 6, 0, 0, 0)
    head = cg.PNG_SIGNATURE + _chunk(b"IHDR", ihdr)
    truncated = head + struct.pack(">I", 500_000) + b"IDAT" + bytes(10)
    (gui / "eksport" / "hifi" / "aktywo-dane.png").write_bytes(truncated)
    assert any("aktywo-dane.png: uszkodzony PNG" in e for e in cg.check_exports(gui))


def test_mutation_export_bad_crc(gui: Path) -> None:
    _exports(gui)
    path = gui / "eksport" / "hifi" / "aktywo-dane.png"
    data = bytearray(path.read_bytes())
    data[-20] ^= 0xFF  # bajt danych IDAT (przed CRC IDAT i blokiem IEND): CRC się nie zgadza
    path.write_bytes(bytes(data))
    assert any("aktywo-dane.png: uszkodzony PNG" in e for e in cg.check_exports(gui))


def test_mutation_export_missing_iend(gui: Path) -> None:
    _exports(gui)
    path = gui / "eksport" / "hifi" / "aktywo-dane.png"
    path.write_bytes(path.read_bytes()[:-12])
    assert any("aktywo-dane.png: uszkodzony PNG" in e for e in cg.check_exports(gui))
