"""Kontrola listy ASVS L2 (E15-1, bramka G15, NF-05): `make asvs-check`.

Sprawdza `docs/bezpieczenstwo/asvs-l2.yaml`:
- rozdziały V1–V14, każdy niepusty; identyfikatory unikalne i z prefiksem rozdziału;
- status z listy; luka (`częściowo`, `niespełnione`) ma ważność i opis, wiersz bez luki ich
  nie ma; `nd` ma powód w dowodzie;
- każda ścieżka repozytorium w dowodzie istnieje, każdy `make <cel>` jest celem w Makefile
  (dowód, który wskazuje nieistniejący plik, nie jest dowodem);
- komplet wymagań L1 i L2 ASVS 4.0.3 (`asvs-4.0.3-l1-l2.txt`, z oficjalnego pliku OWASP);
  wiersz spoza tej listy tylko z `poziom3: true`; pola tylko z listy (bez literówek);
  zduplikowany klucz YAML w wierszu to błąd (PyYAML po cichu brałby ostatni);
- wiersz `spełnione` ma w dowodzie co najmniej jedną ścieżkę albo cel make;
- kod 1, gdy otwarte jest ustalenie o ważności `wysoka` albo `krytyczna` (G15: 0 wysokich
  i krytycznych). Podsumowanie liczb na wyjściu.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, cast

import yaml

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "docs" / "bezpieczenstwo" / "asvs-l2.yaml"
IDS = ROOT / "docs" / "bezpieczenstwo" / "asvs-4.0.3-l1-l2.txt"
FIELDS = frozenset({"id", "tytul", "status", "dowod", "waznosc", "luka", "poziom3"})
CHAPTERS = tuple(f"V{i}" for i in range(1, 15))
STATUSES = ("spełnione", "częściowo", "niespełnione", "nd")
GAPS = ("częściowo", "niespełnione")
SEVERITIES = ("krytyczna", "wysoka", "średnia", "niska")
BLOCKING = ("krytyczna", "wysoka")
PATH_RE = re.compile(
    r"(?<![\w/.-])((?:apps|services|infra|docs|scripts|packages|\.github|gates)/[^\s,;()]*[^\s,;():.])"
)
ROOT_FILES = re.compile(r"(?<![\w/.-])(uv\.lock|pnpm-lock\.yaml|CLAUDE\.md|Makefile)(?![\w/.-])")
MAKE_RE = re.compile(r"make ([a-z0-9-]+)")


class _NoDuplicates(yaml.SafeLoader):
    """SafeLoader, który odrzuca powtórzony klucz w mapie (recenzja PR 1 E15, R5)."""


def _mapping(loader: _NoDuplicates, node: yaml.MappingNode) -> dict[Any, Any]:
    keys: set[object] = set()
    pairs = cast(list[tuple[yaml.Node, yaml.Node]], node.value)
    for key_node, _ in pairs:
        key = cast(object, loader.construct_object(key_node))  # pyright: ignore[reportUnknownMemberType]
        if key in keys:
            raise yaml.constructor.ConstructorError(
                None, None, f"powtórzony klucz {key!r}", key_node.start_mark
            )
        keys.add(key)
    return loader.construct_mapping(node)


_NoDuplicates.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _mapping,  # pyright: ignore[reportArgumentType]
)


def load(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], yaml.load(path.read_text(encoding="utf-8"), Loader=_NoDuplicates))  # noqa: S506 (SafeLoader)


def required_ids(path: Path = IDS) -> set[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def make_targets(root: Path) -> set[str]:
    text = (root / "Makefile").read_text(encoding="utf-8")
    return set(re.findall(r"^([a-z0-9][a-z0-9-]*):", text, flags=re.MULTILINE))


def check(  # noqa: PLR0912, PLR0915 (jedna lista reguł wiersza, czytelniej w jednym miejscu)
    data: dict[str, Any], root: Path = ROOT, required: set[str] | None = None
) -> tuple[list[str], Counter[str], list[str]]:
    """(błędy, liczniki statusów i ważności, otwarte ustalenia blokujące)."""
    errors: list[str] = []
    counts: Counter[str] = Counter()
    blocking: list[str] = []
    chapters = cast(dict[str, list[dict[str, Any]]], data.get("rozdzialy") or {})
    if tuple(chapters) != CHAPTERS:
        errors.append(
            f"rozdziały muszą być dokładnie {CHAPTERS[0]}…{CHAPTERS[-1]} po kolei: {list(chapters)}"
        )
    targets = make_targets(root)
    seen: set[str] = set()
    for chapter, rows in chapters.items():
        if not rows:
            errors.append(f"{chapter}: pusty rozdział")
            continue
        for row in rows:
            rid = str(row.get("id", ""))
            where = rid or f"{chapter}:?"
            unknown = sorted(set(row) - FIELDS)
            if unknown:
                errors.append(f"{where}: nieznane pola {unknown}")
            if row.get("poziom3") and rid in (required or set()):
                errors.append(f"{where}: wymaganie z L1/L2 oznaczone jako poziom3")
            if required is not None and rid not in required and not row.get("poziom3"):
                errors.append(f"{where}: spoza L1/L2 ASVS 4.0.3 (brak `poziom3: true`)")
            if not re.fullmatch(rf"{chapter}\.\d+\.\d+", rid):
                errors.append(f"{where}: identyfikator spoza rozdziału {chapter}")
            if rid in seen:
                errors.append(f"{where}: powtórzony identyfikator")
            seen.add(rid)
            status = str(row.get("status"))
            if status not in STATUSES:
                errors.append(f"{where}: status {status!r} spoza {STATUSES}")
                continue
            counts[status] += 1
            evidence = str(row.get("dowod") or "").strip()
            if not evidence or not row.get("tytul"):
                errors.append(f"{where}: brak tytułu albo dowodu")
            if status in GAPS:
                sev = str(row.get("waznosc"))
                if sev not in SEVERITIES or not row.get("luka"):
                    errors.append(f"{where}: luka bez ważności z {SEVERITIES} albo bez opisu")
                else:
                    counts[f"ważność {sev}"] += 1
                    if sev in BLOCKING:
                        blocking.append(f"{rid} ({sev}): {row['luka']}")
            elif "waznosc" in row or "luka" in row:
                errors.append(f"{where}: ważność i luka tylko przy statusie {GAPS}")
            for path in PATH_RE.findall(evidence):
                clean = path.split(":")[0].rstrip("/")
                if not (root / clean).exists():
                    errors.append(f"{where}: dowód wskazuje nieistniejącą ścieżkę {clean}")
            for name in ROOT_FILES.findall(evidence):
                if not (root / name).exists():
                    errors.append(f"{where}: brak pliku {name}")
            for target in MAKE_RE.findall(evidence):
                if target not in targets:
                    errors.append(f"{where}: dowód wskazuje nieistniejący cel make {target}")
            anchors = PATH_RE.findall(evidence) + ROOT_FILES.findall(evidence)
            if status == "spełnione" and not anchors and not MAKE_RE.findall(evidence):
                errors.append(f"{where}: `spełnione` bez ścieżki ani celu make w dowodzie")
    if required is not None:
        missing = sorted(required - seen)
        if missing:
            errors.append(f"brak {len(missing)} wymagań L1/L2: {missing[:20]}")
    return errors, counts, blocking


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else LIST
    try:
        data = load(path)
    except yaml.YAMLError as exc:
        print(f"ASVS: błąd YAML: {exc}", file=sys.stderr)
        return 1
    errors, counts, blocking = check(data, required=required_ids())
    for e in errors:
        print(f"ASVS: {e}", file=sys.stderr)
    total = sum(counts[s] for s in STATUSES)
    summary = ", ".join(f"{s} {counts[s]}" for s in STATUSES)
    sev = ", ".join(f"{s} {counts['ważność ' + s]}" for s in SEVERITIES)
    print(f"ASVS L2: {total} wymagań ({summary}); otwarte luki według ważności: {sev}")
    for b in blocking:
        print(f"ASVS: otwarte ustalenie blokujące G15: {b}", file=sys.stderr)
    return 1 if errors or blocking else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
