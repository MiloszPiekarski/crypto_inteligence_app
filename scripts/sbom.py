"""SBOM (Syft, CycloneDX) z kontrolą kompletności: `make sbom-test` (E15-3, bramka G15).

Tryby:
- `repo`: Syft skanuje źródła repozytorium (pliki blokad `uv.lock`, `pnpm-lock.yaml`)
  i zapisuje `reports/sbom/repo.cdx.json`; potem sprawdzenie jak w `verify-repo`.
- `verify-repo PLIK`: SBOM zawiera 100% pakietów z `uv.lock` i `pnpm-lock.yaml` (nazwa
  i wersja) oraz każdą bezpośrednią zależność `apps/web/package.json` w wersji z pliku
  (wersje są przypięte dokładnie, bez `^`), ma poprawny nagłówek CycloneDX i nie zawiera
  pakietów z katalogów narzędzi (`.tools`, `.venv`, `node_modules`), które nie należą do produktu.
- `verify-image PLIK`: SBOM obrazu (krok w `ci.yml`, job obrazów) ma nagłówek CycloneDX,
  co najmniej MIN_IMAGE_COMPONENTS składników i pakiety systemu oraz języka.

Brak dopasowania to kod 1 z listą brakujących pakietów (pierwsze 20).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any, cast

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "sbom" / "repo.cdx.json"
SPEC_VERSIONS = ("1.5", "1.6", "1.7")
MIN_IMAGE_COMPONENTS = 50
# Katalogi poza produktem: narzędzia bramek (.tools), środowiska i zależności zainstalowane
# lokalnie (dla nich źródłem prawdy są pliki blokad), raporty i wyniki testów.
EXCLUDES = (
    "./.tools",
    "./.venv",
    "**/.venv",
    "**/node_modules",
    "./reports",
    "**/.next",
    "./apps/web/e2e/.out",
    "./.git",
)


def norm_py(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("bomFormat") != "CycloneDX" or data.get("specVersion") not in SPEC_VERSIONS:
        raise SystemExit(f"{path}: to nie jest SBOM CycloneDX {'/'.join(SPEC_VERSIONS)}")
    return data


def components(data: dict[str, Any]) -> list[dict[str, Any]]:
    return list(data.get("components") or [])


def purl_type(c: dict[str, Any]) -> str:
    purl = str(c.get("purl") or "")
    return purl.split("/", 1)[0].removeprefix("pkg:") if purl.startswith("pkg:") else ""


def locations(c: dict[str, Any]) -> list[str]:
    props = cast(list[dict[str, Any]], c.get("properties") or [])
    out: list[str] = []
    for p in props:
        name = str(p.get("name", ""))
        if name.startswith("syft:location:") and name.endswith(":path"):
            out.append(str(p.get("value")))
    return out


def uv_lock_packages(root: Path) -> set[tuple[str, str]]:
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    out: set[tuple[str, str]] = set()
    for pkg in cast(list[dict[str, Any]], lock.get("package", [])):
        version = pkg.get("version")
        # Pakiety obszaru roboczego (źródło `editable`/`virtual`) nie mają wersji z rejestru.
        source = cast(dict[str, Any], pkg.get("source") or {})
        if version is None or "editable" in source or "virtual" in source:
            continue
        out.add((norm_py(str(pkg["name"])), str(version)))
    return out


def web_direct_deps(root: Path) -> set[tuple[str, str]]:
    manifest = cast(
        dict[str, dict[str, str]],
        json.loads((root / "apps/web/package.json").read_text(encoding="utf-8")),
    )
    out: set[tuple[str, str]] = set()
    for section in ("dependencies", "devDependencies"):
        for name, spec in (manifest.get(section) or {}).items():
            if str(spec).startswith("workspace:"):
                continue
            if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", str(spec)):
                raise SystemExit(
                    f"apps/web/package.json: {name}@{spec} nie jest przypięty dokładnie"
                )
            out.add((name, str(spec)))
    return out


def pnpm_lock_packages(root: Path) -> set[tuple[str, str]]:
    """(nazwa, wersja) każdego pakietu z sekcji `packages` wszystkich dokumentów pliku blokad
    (pnpm 11+ zapisuje kilka dokumentów YAML); sufiks `(peer@x)` nie należy do wersji."""
    out: set[tuple[str, str]] = set()
    text = (root / "pnpm-lock.yaml").read_text(encoding="utf-8")
    for doc in yaml.safe_load_all(text):
        body = cast(dict[str, Any], doc or {})
        packages = cast(dict[str, Any], body.get("packages") or {})
        for key in packages:
            spec = re.sub(r"\(.*$", "", key)
            name, _, version = spec.rpartition("@")
            out.add((name, version))
    return out


def verify_repo(path: Path, root: Path = ROOT) -> list[str]:
    data = load(path)
    comps = components(data)
    py = {
        (norm_py(str(c.get("name"))), str(c.get("version")))
        for c in comps
        if purl_type(c) == "pypi"
    }
    npm = {
        (
            str(c.get("name")) if not c.get("group") else f"{c['group']}/{c['name']}",
            str(c.get("version")),
        )
        for c in comps
        if purl_type(c) == "npm"
    }
    errors: list[str] = []
    missing_py = sorted(uv_lock_packages(root) - py)
    if missing_py:
        errors.append(f"brak {len(missing_py)} pakietów z uv.lock: {missing_py[:20]}")
    missing_npm = sorted(web_direct_deps(root) - npm)
    if missing_npm:
        errors.append(f"brak {len(missing_npm)} zależności apps/web: {missing_npm[:20]}")
    missing_lock = sorted(pnpm_lock_packages(root) - npm)
    if missing_lock:
        errors.append(f"brak {len(missing_lock)} pakietów z pnpm-lock.yaml: {missing_lock[:20]}")
    foreign = sorted(
        {
            loc
            for c in comps
            for loc in locations(c)
            if re.search(r"(^|/)(\.tools|\.venv|node_modules)/", loc)
        }
    )
    if foreign:
        errors.append(f"pakiety spoza produktu (katalogi narzędzi): {foreign[:20]}")
    return errors


def verify_image(path: Path) -> list[str]:
    comps = components(load(path))
    types = {purl_type(c) for c in comps}
    errors: list[str] = []
    if len(comps) < MIN_IMAGE_COMPONENTS:
        errors.append(f"za mało składników: {len(comps)} < {MIN_IMAGE_COMPONENTS}")
    if not types & {"deb", "apk", "rpm"}:
        errors.append(f"brak pakietów systemu obrazu (typy: {sorted(types)})")
    if not types & {"pypi", "npm"}:
        errors.append(f"brak pakietów języka (typy: {sorted(types)})")
    return errors


def generate_repo(out: Path = OUT) -> None:
    syft = os.environ.get("SYFT", str(ROOT / ".tools/bin/syft"))
    if not Path(syft).exists() and "/" in syft:
        raise SystemExit(f"brak {syft}: uruchom `make tools`")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [syft, "scan", "dir:.", "-q", "-o", f"cyclonedx-json={out}"]
    for ex in EXCLUDES:
        cmd += ["--exclude", ex]
    env = {**os.environ, "SYFT_CHECK_FOR_APP_UPDATE": "false"}
    subprocess.run(cmd, cwd=ROOT, check=True, env=env)  # noqa: S603 (stała lista argumentów)


def report(kind: str, path: Path, errors: list[str]) -> int:
    if errors:
        for e in errors:
            print(f"SBOM {kind} ({path}): {e}", file=sys.stderr)
        return 1
    n = len(components(load(path)))
    print(f"SBOM {kind}: {path} ({n} składników), kontrola kompletności OK")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 1 and argv[0] == "repo":
        generate_repo()
        return report("repozytorium", OUT, verify_repo(OUT))
    if len(argv) == 2 and argv[0] == "verify-repo":  # noqa: PLR2004 (tryb i plik)
        return report("repozytorium", Path(argv[1]), verify_repo(Path(argv[1])))
    if len(argv) == 2 and argv[0] == "verify-image":  # noqa: PLR2004 (tryb i plik)
        return report("obrazu", Path(argv[1]), verify_image(Path(argv[1])))
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
