"""Testy kompletności projektu GUI (E12a, bramka G12p, F-38) i makiet niskiej wierności."""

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


def _png(width: int, height: int = 900) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return cg.PNG_SIGNATURE + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


def _exports(gui: Path, width: int = 1440) -> None:
    for rel in cg.expected_exports(cg.load_manifest(gui)):
        p = gui / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"%PDF-1.7\n" if rel.endswith(".pdf") else _png(width))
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
    _edit(gui / "README.md", "](komponenty.md)", "](komponent.md)")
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
