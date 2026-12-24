#!/usr/bin/env python3
"""render.py STAGING_DIR OUT_DIR: katalog wdrożenia produkcji z plików stagingu (E16, ADR-0014).

Produkcja to ten sam stos co staging (ADR-0014, decyzja wspólna 5): zamiast kopii plików,
które z czasem by się rozjechały, wdrożenie produkcji bierze `infra/compose/staging/`
i podmienia w nim tylko to, co się różni. Każda podmiana ma ścisłą liczbę wystąpień: gdy
staging zmieni dany wiersz (np. nowy adres w Caddyfile), skrypt kończy się błędem, zamiast
po cichu wdrożyć produkcję z adresem stagingu. Na końcu kontrola: w niekomentowanych
wierszach wyniku nie może zostać żaden adres ani zasób stagingu.

Uruchamia go deploy-production.yml na runnerze (bez sekretów; pliki *.enc.yaml, *.key i env/
są pomijane, dowiązania i pliki nietekstowe odrzucane). Test: scripts/tests/test_production.py.
Tylko biblioteka standardowa Pythona.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Adresy bety (ADR-0014, decyzja wspólna 1); te same wartości są w deploy-hosts.env.
WEB_HOST = "beta.goatcash.app"
API_HOST = "beta-api.goatcash.app"

# (plik względem katalogu stagingu, wzorzec wiersza, zamiana, liczba wystąpień)
SUBSTITUTIONS: tuple[tuple[str, str, str, int], ...] = (
    ("caddy/Caddyfile", r"^api\.goatcash\.app:443 \{$", f"{API_HOST}:443 {{", 1),
    ("caddy/Caddyfile", r"^app\.goatcash\.app:443 \{$", f"{WEB_HOST}:443 {{", 1),
    ("postgres/pgbackrest.conf", r"^repo1-path=/staging$", "repo1-path=/production", 1),
    (
        "postgres/pgbackrest.conf",
        r"^repo1-s3-bucket=goatcash-staging-backups$",
        "repo1-s3-bucket=goatcash-production-backups",
        1,
    ),
    ("otel/collector.yaml", r"^(\s+)value: staging$", r"\1value: production", 1),
    (
        "compose.login.yaml",
        r"^(\s+)BETTER_AUTH_URL: https://app\.goatcash\.app$",
        rf"\1BETTER_AUTH_URL: https://{WEB_HOST}",
        1,
    ),
    (
        "compose.login.yaml",
        r"^(\s+)GOATCASH_AUTH_ISSUER: https://app\.goatcash\.app$",
        rf"\1GOATCASH_AUTH_ISSUER: https://{WEB_HOST}",
        1,
    ),
)

# Pliki nakładki produkcji kopiowane do wyniku (deploy.sh czyta deploy-hosts.env).
OVERLAY = ("deploy-hosts.env",)

# Czego nie kopiujemy: sekrety i stan serwera (jak --exclude w deploy-staging.yml); każdy plik
# *.enc.yaml i *.key niezależnie od nazwy.
SKIP_NAMES = {"env", "env.example", ".env", ".image-tag"}
SKIP_SUFFIXES = (".enc.yaml", ".key")

# Po podmianach żaden niekomentowany wiersz nie może wskazywać stagingu.
# Bez rozróżniania wielkości liter (DNS jej nie rozróżnia; recenzja, ustalenie 7).
FORBIDDEN = re.compile(
    r"(?<![a-z0-9-])(?:api|app)\.goatcash\.app|goatcash-staging-backups|repo1-path=/staging"
    r"|value: staging",
    re.IGNORECASE,
)


class RenderError(Exception):
    pass


def comment_free(line: str) -> str:
    """Wiersz do kontroli: pomijamy tylko wiersze, które w całości są komentarzem (# albo ;).
    Komentarz na końcu wiersza jest sprawdzany razem z wierszem, bo `#` w cudzysłowie nie jest
    komentarzem (recenzja, ustalenie 7)."""
    if line.lstrip().startswith(("#", ";")):
        return ""
    return line


def ignore(_dir: str, names: list[str]) -> set[str]:
    return {n for n in names if n in SKIP_NAMES or n.endswith(SKIP_SUFFIXES)}


def render(staging: Path, out: Path) -> list[str]:
    if out.exists() and any(out.iterdir()):
        raise RenderError(f"katalog wyniku nie jest pusty: {out}")
    # symlinks=True: dowiązanie zostaje dowiązaniem, a niżej każde jest odrzucane (inaczej
    # copytree skopiowałby jego cel, np. katalog sekretów; recenzja, ustalenie 6).
    shutil.copytree(staging, out, dirs_exist_ok=True, symlinks=True, ignore=ignore)
    for path in sorted(out.rglob("*")):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise RenderError(f"{path.relative_to(out)}: dowiązanie albo plik specjalny")
    log: list[str] = []
    for rel, pattern, repl, count in SUBSTITUTIONS:
        path = out / rel
        if not path.is_file():
            raise RenderError(f"brak pliku stagingu: {rel}")
        text = path.read_text(encoding="utf-8")
        new, n = re.subn(pattern, repl, text, flags=re.MULTILINE)
        if n != count:
            raise RenderError(f"{rel}: wzorzec {pattern!r} wystąpił {n} razy, oczekiwano {count}")
        path.write_text(new, encoding="utf-8")
        log.append(f"{rel}: {pattern} -> {repl} ({n})")
    for name in OVERLAY:
        shutil.copy2(HERE / name, out / name)
        log.append(f"nakładka: {name}")
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError as exc:
            raise RenderError(f"{path.relative_to(out)}: plik nie jest tekstem UTF-8") from exc
        for no, line in enumerate(lines, 1):
            if FORBIDDEN.search(comment_free(line)):
                raise RenderError(f"{path.relative_to(out)}:{no}: zostało odwołanie do stagingu")
    return log


def main(argv: list[str]) -> int:
    if len(argv) != 3:  # noqa: PLR2004  # program, STAGING_DIR, OUT_DIR
        print("Użycie: render.py STAGING_DIR OUT_DIR", file=sys.stderr)
        return 2
    try:
        for entry in render(Path(argv[1]), Path(argv[2])):
            print(entry)
    except RenderError as exc:
        print(f"render produkcji: BŁĄD: {exc}", file=sys.stderr)
        return 1
    print("render produkcji: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
