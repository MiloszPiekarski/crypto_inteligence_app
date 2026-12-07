"""Typy klienta API w panelu pochodzą z OpenAPI (E12b, G12p).

Sprawdza źródła `apps/web` (sam `tsc` nie wykryje ręcznie napisanego typu ani wywołania
API z pominięciem klienta):

- każdy typ w `lib/typy.ts` jest wzięty z `components["schemas"]` pakietu
  `@goatcash/contracts` (generowanego z `openapi.json`);
- z API rozmawia tylko `lib/api.ts`, przez `createApiClient` z tego pakietu: poza nim nie ma
  `fetch`, `XMLHttpRequest` ani importu kontraktu;
- `lib/typy.kontrola.ts` ma asercje `@ts-expect-error`, które `tsc` rozlicza.

    uv run python scripts/web_types_check.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"
SOURCE_DIRS = ("app", "components", "lib")
CONTRACTS = "@goatcash/contracts"
MIN_EXPECT_ERRORS = 7
_EXPORT = re.compile(r"^export type (\w+) = (.+);$")
# Eksport z `typy.ts` to czysty alias typu z OpenAPI: S["X"], S["X"]["y"] albo NonNullable<…>
# (audyt E12b, nr 7: samo wystąpienie S["…"] przepuszczało `{ p_up: number } & S["Asset"]`).
_PURE_ALIAS = re.compile(r'^(NonNullable<S(?:\["\w+"\])+>|S(?:\["\w+"\])+)$')
# `any` wyłącza sprawdzanie typów (np. `(ocena as any).p_up` przechodzi tsc i biome)
_ANY = re.compile(r"\bas\s+any\b|:\s*any\b|<any>|\bany\[\]")
# pole w stylu API (snake_case) z adnotacją typu: ręcznie napisany typ odpowiedzi API
_HANDWRITTEN_FIELD = re.compile(
    r"(?<![.\w])[a-z][a-z0-9]*_[a-z0-9_]+\??[ \t]*:[ \t]*(?:number|string|boolean)\b"
)
_TYPE_DECL = re.compile(r"\b(?:type|interface)\s+(\w+)\b")
SPEC = ROOT / "packages" / "contracts" / "openapi" / "openapi.json"
_DIRECT_CALL = re.compile(
    r"\bfetch\s*\(|\bXMLHttpRequest\b|\baxios\b|\bWebSocket\b|\bEventSource\b"
)


def sources(web: Path, *, tests: bool = False) -> list[Path]:
    out: list[Path] = []
    for name in (*SOURCE_DIRS, "e2e", "test") if tests else SOURCE_DIRS:
        if not (web / name).is_dir():
            continue
        out += [
            p
            for p in sorted((web / name).rglob("*.ts*"))
            if p.suffix in {".ts", ".tsx"}
            and (tests or ".test." not in p.name)
            and "/.out/" not in p.as_posix()
        ]
    return out


def check(web: Path) -> list[str]:  # noqa: PLR0912
    errors: list[str] = []
    types = (web / "lib" / "typy.ts").read_text(encoding="utf-8")
    if f'import type {{ components }} from "{CONTRACTS}";' not in types:
        errors.append(f"lib/typy.ts: brak importu typów z {CONTRACTS}")
    if 'type S = components["schemas"];' not in types:
        errors.append('lib/typy.ts: brak `type S = components["schemas"]`')
    exported = 0
    for line in types.splitlines():
        if not line.startswith("export "):
            continue
        m = _EXPORT.match(line)
        if m is None:
            errors.append(f"lib/typy.ts: eksport inny niż typ z OpenAPI: {line[:80]}")
        elif not _PURE_ALIAS.match(m.group(2).strip()):
            errors.append(f"lib/typy.ts: typ {m.group(1)} nie pochodzi z OpenAPI")
        else:
            exported += 1
    if exported == 0:
        errors.append("lib/typy.ts: brak typów")
    schemas = set(json.loads(SPEC.read_text(encoding="utf-8"))["components"]["schemas"])
    for path in sources(web, tests=True):
        rel = path.relative_to(web).as_posix()
        text = path.read_text(encoding="utf-8")
        if _ANY.search(text):
            errors.append(f"{rel}: typ `any` (wyłącza sprawdzanie typów z OpenAPI)")
    for path in sources(web):
        rel = path.relative_to(web).as_posix()
        text = path.read_text(encoding="utf-8")
        if rel not in {"lib/typy.ts", "lib/typy.kontrola.ts"}:
            own = [n for n in _TYPE_DECL.findall(text) if n in schemas]
            if own:
                errors.append(f"{rel}: własny typ o nazwie schematu OpenAPI: {', '.join(own)}")
            field = _HANDWRITTEN_FIELD.search(text)
            if field:
                errors.append(f"{rel}: ręcznie napisane pole odpowiedzi API: {field.group(0)}")
        if rel != "lib/api.ts" and _DIRECT_CALL.search(text):
            errors.append(f"{rel}: wywołanie sieciowe poza lib/api.ts")
        if rel not in {"lib/api.ts", "lib/typy.ts"} and CONTRACTS in text:
            errors.append(f"{rel}: import {CONTRACTS} poza lib/api.ts i lib/typy.ts")
    api = (web / "lib" / "api.ts").read_text(encoding="utf-8")
    if f'import {{ createApiClient }} from "{CONTRACTS}";' not in api:
        errors.append(f"lib/api.ts: brak klienta createApiClient z {CONTRACTS}")
    if _DIRECT_CALL.search(api):
        errors.append("lib/api.ts: wywołanie sieciowe z pominięciem klienta OpenAPI")
    control = web / "lib" / "typy.kontrola.ts"
    found = (
        control.read_text(encoding="utf-8").count("// @ts-expect-error") if control.is_file() else 0
    )
    if found < MIN_EXPECT_ERRORS:
        errors.append(
            f"lib/typy.kontrola.ts: {found} asercji @ts-expect-error (min. {MIN_EXPECT_ERRORS})"
        )
    return errors


def main() -> int:
    errors = check(WEB)
    for e in errors:
        print(f"FAIL {e}")
    if errors:
        return 1
    print("PASS typy panelu pochodzą z OpenAPI, API tylko przez klienta z kontraktu")
    return 0


if __name__ == "__main__":
    sys.exit(main())
