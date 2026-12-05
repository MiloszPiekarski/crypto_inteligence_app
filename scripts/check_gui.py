"""Kompletność projektu GUI w repo (E12a, bramka G12p, F-38).

Dwa sprawdzenia (osobne pozycje bramki G12p):

- `--spec`: persony, 4 zadania kluczowe z widokami, specyfikacja każdego widoku i jego
  stanów (dane, ładowanie, brak danych) w `ekrany.md`, baner „to nie jest porada
  inwestycyjna” w każdym widoku, specyfikacja każdego komponentu, makiety niskiej wierności
  (SVG aktualne względem `scripts/gui_wireframes.py`, z banerem porady);
- `--eksport`: eksport z Figma Free: `eksport/lofi/<widok>.png`,
  `eksport/hifi/<widok>-<stan>.png` dla każdego stanu, `eksport/design-system.pdf`
  (prawdziwe pliki PNG o szerokości ≥ 1440 px i PDF) oraz link do pliku w Figmie w README.
  Treści obrazów automat nie rozumie; łapie tylko eksport pusty albo podmieniony: każdy PNG
  ma inną treść (SHA-256), wysokość ≥ 700 px i gęstość skompresowanych danych obrazu
  (IDAT) ≥ 0,01 B/px (pusty biały obraz 1440 x 720: ok. 0,0055; najrzadsza prawdziwa makieta,
  szkielety ładowania: 0,025). Zgodność obrazów z ekrany.md sprawdza przegląd (G12p.md).

Manifest: `docs/praca/gui/widoki.yaml`. Uruchomienie: `uv run python scripts/check_gui.py --spec`.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import design_tokens
import gui_wireframes
import yaml

ROOT = Path(__file__).resolve().parent.parent
GUI = ROOT / "docs" / "praca" / "gui"
REQUIRED_STATES = ("dane", "ladowanie", "brak-danych")
DISCLAIMER = "to nie jest porada inwestycyjna"
MIN_PNG_WIDTH = 1440
MIN_PNG_HEIGHT = 700
MIN_IDAT_BYTES_PER_PX = 0.01
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FIGMA_LINK = re.compile(r"https://www\.figma\.com/(design|file|proto)/[A-Za-z0-9]+")
FIGMA_COLOR_ROW = re.compile(r"^\| `([a-z0-9-]+)`\s*\| `(#[0-9A-Fa-f]{6})`\s*\|$", re.MULTILINE)
SCENE_PREFIX = "scena-"
COMPONENT_REF = re.compile(r"\(`([a-z][a-z0-9-]*)`\)")
README_FILES = (
    "persony.md",
    "zadania.md",
    "architektura-informacji.md",
    "ekrany.md",
    "komponenty.md",
    "design-system.md",
    "figma.md",
    "widoki.yaml",
)


@dataclass(frozen=True)
class View:
    id: str
    name: str
    states: tuple[str, ...]


@dataclass(frozen=True)
class Manifest:
    personas: list[tuple[str, str]]
    tasks: list[tuple[str, str, tuple[str, ...]]]
    views: list[View]
    components: list[str]


def _list(data: dict[str, object], key: str) -> list[dict[str, object]]:
    value = data.get(key)
    if not isinstance(value, list) or not all(
        isinstance(v, dict) for v in cast(list[object], value)
    ):
        raise ValueError(f"widoki.yaml: '{key}' musi być listą obiektów")
    return cast(list[dict[str, object]], value)


def _str(item: dict[str, object], key: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"widoki.yaml: brak tekstu '{key}' w {item}")
    return value


def _strs(item: dict[str, object], key: str) -> tuple[str, ...]:
    value = item.get(key)
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(v, str) for v in cast(list[object], value))
    ):
        raise ValueError(f"widoki.yaml: '{key}' musi być niepustą listą tekstów w {item}")
    return tuple(cast(list[str], value))


def load_manifest(gui: Path) -> Manifest:
    data = cast(object, yaml.safe_load((gui / "widoki.yaml").read_text("utf-8")))
    if not isinstance(data, dict):
        raise ValueError("widoki.yaml musi być mapą")
    d = cast(dict[str, object], data)
    comps = d.get("komponenty")
    if not isinstance(comps, list) or not all(
        isinstance(c, str) for c in cast(list[object], comps)
    ):
        raise ValueError("widoki.yaml: 'komponenty' musi być listą tekstów")
    return Manifest(
        personas=[(_str(p, "id"), _str(p, "nazwa")) for p in _list(d, "persony")],
        tasks=[
            (_str(t, "id"), _str(t, "pytanie"), _strs(t, "widoki")) for t in _list(d, "zadania")
        ],
        views=[
            View(_str(v, "id"), _str(v, "nazwa"), _strs(v, "stany")) for v in _list(d, "widoki")
        ],
        components=cast(list[str], comps),
    )


def sections(text: str, level: int) -> dict[str, str]:
    """Nagłówek → treść sekcji danego poziomu (do następnego nagłówka tego lub wyższego poziomu)."""
    marks = "#" * level
    pattern = re.compile(rf"^{marks} (.+)$", re.MULTILINE)
    found = list(pattern.finditer(text))
    out: dict[str, str] = {}
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(text)
        body = text[m.end() : end]
        stop = re.search(rf"^#{{1,{level - 1}}} ", body, re.MULTILINE) if level > 1 else None
        out[m.group(1).strip()] = body[: stop.start()] if stop else body
    return out


def check_spec(gui: Path) -> list[str]:  # noqa: PLR0912 (lista niezależnych sprawdzeń)
    errors: list[str] = []
    m = load_manifest(gui)
    view_ids = {v.id for v in m.views}

    if len(m.personas) < 2:  # noqa: PLR2004
        errors.append("wymagane 2 persony (początkujący, średniozaawansowany)")
    persony = sections((gui / "persony.md").read_text("utf-8"), 2)
    for pid, name in m.personas:
        if f"{pid}: {name}" not in persony:
            errors.append(f"persony.md: brak sekcji '## {pid}: {name}'")

    if len(m.tasks) != 4:  # noqa: PLR2004
        errors.append(f"wymagane 4 zadania kluczowe, jest {len(m.tasks)}")
    zadania = sections((gui / "zadania.md").read_text("utf-8"), 2)
    for tid, question, views in m.tasks:
        if f"{tid}: {question}" not in zadania:
            errors.append(f"zadania.md: brak sekcji '## {tid}: {question}'")
        errors.extend(f"zadanie {tid}: nieznany widok '{v}'" for v in views if v not in view_ids)

    ekrany_text = (gui / "ekrany.md").read_text("utf-8")
    ekrany = sections(ekrany_text, 2)
    known = set(m.components) | view_ids
    for ref in sorted(set(COMPONENT_REF.findall(ekrany_text)) - known):
        errors.append(f"ekrany.md: komponent '{ref}' nie ma wpisu w widoki.yaml")
    for v in m.views:
        errors.extend(
            f"widok {v.id}: brak obowiązkowego stanu '{s}' w widoki.yaml"
            for s in REQUIRED_STATES
            if s not in v.states
        )
        body = ekrany.get(f"{v.name} (`{v.id}`)")
        if body is None:
            errors.append(f"ekrany.md: brak sekcji '## {v.name} (`{v.id}`)'")
            continue
        if DISCLAIMER not in body.casefold() or "`baner-porady`" not in body:
            errors.append(
                f"ekrany.md, widok {v.id}: brak banera „To nie jest porada inwestycyjna” "
                "(`baner-porady`)"
            )
        states = sections(body, 3)
        for s in v.states:
            if f"Stan: {s}" not in states or not states[f"Stan: {s}"].strip():
                errors.append(f"ekrany.md, widok {v.id}: brak opisu '### Stan: {s}'")

    komponenty = sections((gui / "komponenty.md").read_text("utf-8"), 2)
    ids = {mm.group(1) for h in komponenty for mm in [re.search(r"\(`([a-z0-9-]+)`\)$", h)] if mm}
    errors.extend(
        f"komponenty.md: brak sekcji komponentu '{c}'" for c in m.components if c not in ids
    )

    for v in m.views:
        errors.extend(_check_lofi(gui, v.id))

    readme = (gui / "README.md").read_text("utf-8") if (gui / "README.md").is_file() else ""
    errors.extend(
        f"README.md: brak odnośnika do {f}" for f in README_FILES if f"]({f})" not in readme
    )
    errors.extend(_check_figma_colors(gui))
    return errors


def _check_figma_colors(gui: Path) -> list[str]:
    """Tabela zmiennych w figma.md = kolory z tokenów (nazwa i wartość, nic więcej)."""
    path = gui / "figma.md"
    if not path.is_file():
        return ["brak instrukcji figma.md"]
    rows = dict(FIGMA_COLOR_ROW.findall(path.read_text("utf-8")))
    data = cast(dict[str, object], json.loads(design_tokens.TOKENS.read_text("utf-8")))
    colors = {
        name: cast(dict[str, str], tok)["$value"].upper()
        for name, tok in cast(dict[str, object], data["color"]).items()
        if not name.startswith("$")
    }
    # Tokeny ciemnej sceny (E12b) powstały w kodzie po makietach E12a: nie ma ich w pliku
    # Figma, więc figma.md ma to mówić wprost, a tabela zmiennych ich nie zawiera.
    scene = sorted(n for n in colors if n.startswith(SCENE_PREFIX))
    colors = {n: v for n, v in colors.items() if not n.startswith(SCENE_PREFIX)}
    text = path.read_text("utf-8")
    missing_note = [
        f"figma.md: brak zapisu, że tokenu {n} nie ma w Figmie"
        for n in scene
        if f"`{n}`" not in text
    ]
    errors = missing_note + [
        f"figma.md: zmienna {name} = {rows.get(name, 'brak')}, w tokenach {value}"
        for name, value in colors.items()
        if rows.get(name, "").upper() != value
    ]
    errors.extend(f"figma.md: zmienna {n} nie istnieje w tokenach" for n in rows if n not in colors)
    return errors


def _check_lofi(gui: Path, view: str) -> list[str]:
    path = gui / "lofi" / f"{view}.svg"
    if not path.is_file():
        return [f"brak makiety niskiej wierności lofi/{path.name}"]
    text = path.read_text("utf-8")
    try:
        root = ET.fromstring(text)  # noqa: S314 (plik z repozytorium, generowany przez nas)
    except ET.ParseError as exc:
        return [f"{path.name}: niepoprawny SVG ({exc})"]
    texts = " ".join(t.text or "" for t in root.iter("{http://www.w3.org/2000/svg}text"))
    errors: list[str] = []
    if DISCLAIMER not in texts.casefold():
        errors.append(f"{path.name}: brak tekstu „To nie jest porada inwestycyjna”")
    build = gui_wireframes.VIEWS.get(view)
    if build is None:
        errors.append(f"{path.name}: brak układu w scripts/gui_wireframes.py")
    elif build() != text:
        errors.append(
            f"{path.name}: nieaktualny (uruchom: uv run python scripts/gui_wireframes.py)"
        )
    return errors


def png_size(path: Path) -> tuple[int, int] | None:
    head = path.read_bytes()[:24]
    if len(head) < 24 or not head.startswith(PNG_SIGNATURE) or head[12:16] != b"IHDR":  # noqa: PLR2004
        return None
    width, height = struct.unpack(">II", head[16:24])
    return int(width), int(height)


def png_idat_bytes(data: bytes) -> int | None:
    """Suma długości bloków IDAT (skompresowane dane obrazu, bez bloków pomocniczych).

    None, gdy plik jest uszkodzony: blok wychodzi poza koniec pliku (obcięty eksport), suma
    CRC bloku się nie zgadza albo brak końcowego bloku IEND. Liczą się tylko bajty, które
    są w pliku, a nie zadeklarowane długości (uwaga z przeglądu PR domknięcia E12a).
    """
    total, i = 0, len(PNG_SIGNATURE)
    while i + 12 <= len(data):
        (length,) = struct.unpack(">I", data[i : i + 4])
        kind = data[i + 4 : i + 8]
        end = i + 8 + int(length)
        if end + 4 > len(data):
            return None
        (crc,) = struct.unpack(">I", data[end : end + 4])
        if zlib.crc32(kind + data[i + 8 : end]) != crc:
            return None
        if kind == b"IDAT":
            total += int(length)
        if kind == b"IEND":
            return total
        i = end + 4
    return None


def _check_png(rel: str, path: Path, seen: dict[str, str]) -> list[str]:
    size = png_size(path)
    if size is None:
        return [f"{rel}: to nie jest plik PNG"]
    width, height = size
    errors: list[str] = []
    if width < MIN_PNG_WIDTH:
        errors.append(f"{rel}: szerokość {width} px < {MIN_PNG_WIDTH} px (ramka 1440)")
    if height < MIN_PNG_HEIGHT:
        errors.append(f"{rel}: wysokość {height} px < {MIN_PNG_HEIGHT} px (to nie jest cały widok)")
    data = path.read_bytes()
    idat = png_idat_bytes(data)
    if idat is None:
        return [*errors, f"{rel}: uszkodzony PNG (obcięty, zła suma CRC albo brak IEND)"]
    density = idat / max(1, width * height)
    if density < MIN_IDAT_BYTES_PER_PX:
        errors.append(
            f"{rel}: obraz prawie pusty ({density:.4f} B/px < {MIN_IDAT_BYTES_PER_PX} B/px)"
        )
    digest = hashlib.sha256(data).hexdigest()
    if digest in seen:
        errors.append(f"{rel}: ta sama treść co {seen[digest]} (duplikat eksportu)")
    seen.setdefault(digest, rel)
    return errors


def expected_exports(m: Manifest) -> list[str]:
    files = [f"eksport/lofi/{v.id}.png" for v in m.views]
    files += [f"eksport/hifi/{v.id}-{s}.png" for v in m.views for s in v.states]
    return [*files, "eksport/design-system.pdf"]


def check_exports(gui: Path) -> list[str]:
    errors: list[str] = []
    seen: dict[str, str] = {}
    m = load_manifest(gui)
    for rel in expected_exports(m):
        path = gui / rel
        if not path.is_file():
            errors.append(f"brak eksportu z Figmy: docs/praca/gui/{rel}")
        elif rel.endswith(".png"):
            errors.extend(_check_png(rel, path, seen))
        elif not path.read_bytes().startswith(b"%PDF-"):
            errors.append(f"{rel}: to nie jest plik PDF")
    readme = gui / "README.md"
    if not readme.is_file() or not FIGMA_LINK.search(readme.read_text("utf-8")):
        errors.append("README.md: brak linku do pliku w Figmie (https://www.figma.com/design/…)")
    return errors


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else ""
    checks = {"--spec": check_spec, "--eksport": check_exports}
    if mode not in checks:
        print("Użycie: scripts/check_gui.py --spec | --eksport")
        return 2
    try:
        errors = checks[mode](GUI)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        errors = [str(exc)]
    for e in errors:
        print(f"FAIL {e}")
    print(f"== GUI {mode[2:]}: {'OK' if not errors else f'{len(errors)} błędów'} ==")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
