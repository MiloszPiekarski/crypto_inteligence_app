"""`infra/compose/staging/install-model.sh` (E8, lista „Po G7p”, punkt 6) z atrapą `docker`.

Logika skryptu bez serwera: na wejściu tylko pełny SHA-256 manifestu (64 znaki hex), archiwum
z limitem rozmiaru i tylko z 9 oczekiwanymi plikami zwykłymi (bez dowiązań, katalogów,
`../`, ścieżek absolutnych i nazw ze spacją), weryfikacja w kontenerze (atrapa: kod wyjścia)
przed atomowym przeniesieniem, sprzątanie katalogu tymczasowego po błędzie, idempotencja (bez
SIGPIPE u nadawcy), odmowa przed rozpakowaniem, gdy obraz nie przypina tego SHA-256 (audyt E8),
restart workera po sprawdzeniu przypiętego artefaktu na wolumenie.
Prawdziwe wczytanie artefaktu w obrazie sprawdza test Compose (G3). Ustalenia recenzji
bezpieczeństwa: docs/gates/G8p.md.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "infra" / "compose" / "staging" / "install-model.sh"
SHA = "0123456789abcdef" * 4
ID = SHA[:16]
OTHER = "fedcba9876543210" * 4
FILES = [
    "direction.txt",
    "manifest.json",
    *(f"q{n:02d}.txt" for n in (5, 10, 25, 50, 75, 90, 95)),
]
FAKE_DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$FAKE_LOG"
# Jak prawdziwe `docker compose run`: kontener czyta stdin (bez </dev/null zjadłby archiwum).
case "$*" in *"compose run"*) cat >/dev/null ;; esac
case "$*" in
  *"--dir /incoming"*)
    # Kontener (uid 10001) musi móc czytać montowany katalog i artefakt.
    src="$(printf '%s\\n' "$@" | sed -n 's#:/incoming:ro$##p')"
    mode() { stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"; }  # GNU albo BSD (macOS)
    [ "$(mode "$src")" = 755 ] || { echo "niedostępny dla kontenera: $src" >&2; exit 3; }
    for f in "$src"/*/*; do [ "$(mode "$f")" = 644 ] || exit 3; done
    exit "${FAKE_CHECK:-0}" ;;
  *"ml-check --id"*) exit "${FAKE_MOUNTED:-0}" ;;
  *"load_ml_config"*)
    [ -z "${FAKE_PIN_FAIL:-}" ] || exit 125
    printf 'log kontenera\\r\\n%s\\r\\n' "${FAKE_PINNED_SHA:-}" ;;
  *"ml-check"*) exit "${FAKE_PINNED_CHECK:-0}" ;;
  *) exit 0 ;;
esac
"""


def archive(
    names: list[str],
    *,
    symlink: bool = False,
    subdir: bool = False,
    hardlink: bool = False,
    dot: bool = False,
) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tar:
        if dot:  # format CI: `tar -C dir -cf - .`
            d = tarfile.TarInfo(".")
            d.type = tarfile.DIRTYPE
            d.mode = 0o755
            tar.addfile(d)
        for name in names:
            data = f"treść {name}\n".encode()
            info = tarfile.TarInfo(f"./{name}" if dot else name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if symlink:  # obok plików (q99) albo zamiast brakującego (q95)
            link = tarfile.TarInfo("q99.txt" if "q95.txt" in names else "q95.txt")
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            tar.addfile(link)
        if hardlink:
            link = tarfile.TarInfo("q99.txt")
            link.type = tarfile.LNKTYPE
            link.linkname = "/etc/passwd"
            tar.addfile(link)
        if subdir:
            d = tarfile.TarInfo("extra")
            d.type = tarfile.DIRTYPE
            tar.addfile(d)
    return buf.getvalue()


def prepare(tmp: Path) -> tuple[Path, dict[str, str]]:
    compose = tmp / "compose"
    compose.mkdir(exist_ok=True)
    (compose / "install-model.sh").write_bytes(SCRIPT.read_bytes())
    (compose / "install-model.sh").chmod(0o755)
    (compose / ".image-tag").write_text("sha-test\n")
    (tmp / "models" / "ml_forecaster").mkdir(parents=True, exist_ok=True)
    bindir = tmp / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "docker").write_text(FAKE_DOCKER)
    (bindir / "docker").chmod(0o755)
    # Rozpakowanie i katalog tymczasowy zapisują wywołanie (potem prawdziwe narzędzie), żeby
    # test odmowy sprawdzał wprost, że nic z archiwum nie zostało ruszone (recenzja, M16).
    for tool in ("tar", "mktemp"):
        real = shutil.which(tool)
        assert real is not None
        (bindir / tool).write_text(
            f'#!/usr/bin/env bash\necho "{tool} $*" >> "$FAKE_LOG"\nexec {real} "$@"\n'
        )
        (bindir / tool).chmod(0o755)
    log = tmp / "docker.log"
    log.unlink(missing_ok=True)
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "FAKE_LOG": str(log)}
    return compose / "install-model.sh", env


def calls_of(tmp: Path) -> list[str]:
    log = tmp / "docker.log"
    return log.read_text().splitlines() if log.exists() else []


def run(
    tmp: Path, ident: str, data: bytes, **env: str
) -> tuple[subprocess.CompletedProcess[bytes], list[str]]:
    script, base = prepare(tmp)
    proc = subprocess.run(  # noqa: S603 (skrypt z repo, argumenty testu)
        [str(script)],
        input=ident.encode() + b"\n" + data,
        capture_output=True,
        env={**base, **env},
        timeout=60,
        check=False,
    )
    return proc, calls_of(tmp)


def leftovers(tmp: Path) -> list[str]:
    return sorted(p.name for p in (tmp / "models" / "ml_forecaster").iterdir())


def restarted(calls: list[str]) -> bool:
    return any(c.endswith("restart worker") for c in calls)


def beyond_pin_check(calls: list[str]) -> list[str]:
    """Wywołania Dockera poza odczytem przypięcia z obrazu (ten nie dotyka archiwum)."""
    return [c for c in calls if "load_ml_config" not in c and not c.startswith(("tar ", "mktemp "))]


def unpacked(calls: list[str]) -> bool:
    return any(c.startswith(("tar ", "mktemp ")) for c in calls)


@pytest.mark.parametrize(
    "ident",
    ["", SHA.upper(), "../../etc/passwd", SHA[:-1], SHA + "a", ID, SHA[:-1] + ";", SHA + ";id"],
    ids=[
        "pusty",
        "wielkie-litery",
        "sciezka",
        "63-znaki",
        "65-znakow",
        "16-znakow",
        "srednik",
        "polecenie",
    ],
)
def test_rejects_bad_sha256(tmp_path: Path, ident: str) -> None:
    proc, calls = run(tmp_path, ident, archive(FILES))
    assert proc.returncode == 2
    assert calls == []
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize("dot", [False, True], ids=["nazwy", "format-ci"])
def test_installs_after_check_and_restarts_when_pinned(tmp_path: Path, dot: bool) -> None:
    proc, calls = run(tmp_path, SHA, archive(FILES, dot=dot), FAKE_PINNED_SHA=SHA)
    assert proc.returncode == 0, proc.stderr
    target = tmp_path / "models" / "ml_forecaster" / ID
    assert sorted(p.name for p in target.iterdir()) == sorted(FILES)
    assert oct(target.stat().st_mode & 0o777) == "0o755"
    assert all(oct(p.stat().st_mode & 0o777) == "0o644" for p in target.iterdir())
    assert leftovers(tmp_path) == [ID]  # bez katalogu tymczasowego
    check = next(i for i, c in enumerate(calls) if "--dir /incoming" in c)
    assert f"--id {SHA}" in calls[check]  # pełny SHA-256, nie 16 znaków
    assert ":/incoming:ro worker" in calls[check]
    assert any(c.endswith(f"ml-check --id {SHA}") for c in calls[check + 1 :])
    assert restarted(calls[check:])


def test_other_pin_refused_before_unpacking(tmp_path: Path) -> None:
    """Obraz przypina inny artefakt albo żaden (audyt E8): odmowa z kodem 3, zanim archiwum
    zostanie rozpakowane i sprawdzone parserem LightGBM; nic nie zostaje na wolumenie."""
    for pinned in (OTHER, "", SHA[:-1] + "0"):
        proc, calls = run(tmp_path, SHA, archive(FILES), FAKE_PINNED_SHA=pinned)
        assert proc.returncode == 3, proc.stderr
        assert b"obraz przypina" in proc.stderr
        assert (pinned or "brak").encode() in proc.stderr
        assert beyond_pin_check(calls) == []
        assert not unpacked(calls)  # odmowa przed katalogiem tymczasowym i rozpakowaniem
        assert leftovers(tmp_path) == []


def test_other_pin_refused_also_for_existing_artifact(tmp_path: Path) -> None:
    """Artefakt już jest na wolumenie, obraz przypina inny: też odmowa (kod 3), bez restartu
    i bez zmian na wolumenie (recenzja, M17)."""
    run(tmp_path, SHA, archive(FILES), FAKE_PINNED_SHA=SHA)
    target = tmp_path / "models" / "ml_forecaster" / ID / "q50.txt"
    before = target.read_bytes()
    proc, calls = run(tmp_path, SHA, archive(FILES), FAKE_PINNED_SHA=OTHER)
    assert proc.returncode == 3, proc.stderr
    assert beyond_pin_check(calls) == []
    assert target.read_bytes() == before


def test_pin_read_failure_drains_stdin(tmp_path: Path) -> None:
    """Błąd odczytu przypięcia (np. obraz nie startuje): kod 1 z powodem, nadawca bez SIGPIPE,
    nic nie rozpakowane (recenzja)."""
    script, env = prepare(tmp_path)
    proc = subprocess.run(
        [
            "/bin/bash",
            "-c",
            'set -uo pipefail; { printf "%s\\n" "$SHA"; head -c 16777216 /dev/zero; } | "$S";'
            ' echo "${PIPESTATUS[0]} ${PIPESTATUS[1]}"',
        ],
        capture_output=True,
        env={**env, "SHA": SHA, "S": str(script), "FAKE_PIN_FAIL": "1"},
        timeout=60,
        check=False,
    )
    assert proc.stdout.strip() == b"0 1", proc.stderr
    assert "przypięcia".encode() in proc.stderr
    assert not unpacked(calls_of(tmp_path))


def test_refusal_drains_stdin_no_sigpipe(tmp_path: Path) -> None:
    """Odmowa przy dużym strumieniu (jak w ml-model.yml): skrypt czyta strumień do końca, więc
    nadawca kończy się normalnie (0), a nie przez SIGPIPE (141); kod skryptu 3."""
    script, env = prepare(tmp_path)
    proc = subprocess.run(
        [
            "/bin/bash",
            "-c",
            'set -uo pipefail; { printf "%s\\n" "$SHA"; head -c 16777216 /dev/zero; } | "$S";'
            ' echo "${PIPESTATUS[0]} ${PIPESTATUS[1]}"',
        ],
        capture_output=True,
        env={**env, "SHA": SHA, "S": str(script), "FAKE_PINNED_SHA": OTHER},
        timeout=60,
        check=False,
    )
    assert proc.stdout.strip() == b"0 3", proc.stderr


def test_pinned_check_failure_is_an_error(tmp_path: Path) -> None:
    """Przypięty artefakt nie przechodzi ml-check: błąd z powodem, nie cichy brak restartu."""
    proc, calls = run(tmp_path, SHA, archive(FILES), FAKE_PINNED_SHA=SHA, FAKE_PINNED_CHECK="1")
    assert proc.returncode != 0
    assert not restarted(calls)


def test_failed_check_leaves_nothing(tmp_path: Path) -> None:
    proc, calls = run(tmp_path, SHA, archive(FILES), FAKE_CHECK="1", FAKE_PINNED_SHA=SHA)
    assert proc.returncode != 0
    assert leftovers(tmp_path) == []
    assert not restarted(calls)


def _raw_tar(entries: list[tuple[str, bytes]]) -> bytes:
    """Archiwum z dowolnymi nazwami (tarfile w Pythonie nie normalizuje ścieżek)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for name, data in entries:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.mark.parametrize(
    "data",
    [
        archive([*FILES, "evil.py"]),
        archive([*FILES[:-1], "evil.py"]),
        archive(FILES[:-1]),
        archive(FILES, symlink=True),
        archive(FILES[:-1], symlink=True),
        archive(FILES, hardlink=True),
        archive(FILES, subdir=True),
        archive(["direction.txt manifest.json", *FILES[2:]]),
        _raw_tar([(n, b"x") for n in FILES] + [("../evil.txt", b"x")]),
        _raw_tar([(n, b"x") for n in FILES] + [("/var/goatcash-evil.txt", b"x")]),
        b"to nie jest tar",
    ],
    ids=[
        "obcy-plik",
        "zla-nazwa",
        "brak-pliku",
        "dowiazanie",
        "dowiazanie-zamiast-pliku",
        "dowiazanie-twarde",
        "katalog",
        "nazwa-ze-spacja",
        "wyjscie-w-gore",
        "sciezka-absolutna",
        "smieci",
    ],
)
def test_rejects_unexpected_archive(tmp_path: Path, data: bytes) -> None:
    proc, calls = run(tmp_path, SHA, data, FAKE_PINNED_SHA=SHA)
    assert proc.returncode != 0
    assert leftovers(tmp_path) == []
    assert not (tmp_path / "models" / "evil.txt").exists()
    assert beyond_pin_check(calls) == []  # bez weryfikacji i bez restartu


def test_rejects_oversized_archive(tmp_path: Path) -> None:
    data = archive(FILES)
    proc, calls = run(
        tmp_path, SHA, data, GOATCASH_MODEL_MAX_BYTES=str(len(data) - 1), FAKE_PINNED_SHA=SHA
    )
    assert proc.returncode != 0
    assert b"wi\xc4\x99ksze ni\xc5\xbc" in proc.stderr
    assert leftovers(tmp_path) == []
    assert beyond_pin_check(calls) == []
    proc, _ = run(tmp_path, SHA, data, GOATCASH_MODEL_MAX_BYTES=str(len(data)), FAKE_PINNED_SHA=SHA)
    assert proc.returncode == 0, proc.stderr


def test_idempotent_existing_artifact(tmp_path: Path) -> None:
    run(tmp_path, SHA, archive(FILES), FAKE_PINNED_SHA=SHA)
    target = tmp_path / "models" / "ml_forecaster" / ID / "q50.txt"
    before = target.read_bytes()
    proc, calls = run(tmp_path, SHA, archive(FILES), FAKE_PINNED_SHA=SHA)
    assert proc.returncode == 0, proc.stderr
    assert b"ju\xc5\xbc jest" in proc.stdout
    assert target.read_bytes() == before
    assert not any("--dir /incoming" in c for c in calls)
    assert any(f"ml-check --id {SHA}" in c for c in calls)  # zamontowany wolumen


def test_existing_artifact_drains_stdin_no_sigpipe(tmp_path: Path) -> None:
    """Ponowna instalacja z dużym strumieniem jak w ml-model.yml (pipefail): kod 0 nadawcy."""
    run(tmp_path, SHA, archive(FILES), FAKE_PINNED_SHA=SHA)
    script, env = prepare(tmp_path)
    proc = subprocess.run(
        [
            "/bin/bash",
            "-c",
            'set -euo pipefail; { printf "%s\\n" "$SHA"; head -c 16777216 /dev/zero; } | "$S"',
        ],
        capture_output=True,
        env={**env, "SHA": SHA, "S": str(script), "FAKE_PINNED_SHA": SHA},
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_missing_mounted_artifact_fails(tmp_path: Path) -> None:
    proc, calls = run(tmp_path, SHA, archive(FILES), FAKE_MOUNTED="1", FAKE_PINNED_SHA=SHA)
    assert proc.returncode != 0
    assert not restarted(calls)


def test_first_line_read_is_bounded(tmp_path: Path) -> None:
    """Pierwsza linia bez końca (32 MiB bez nowej linii): odmowa w czasie testu, bez wywołań
    Dockera i bez echa całej linii w komunikacie. Limit `read -n 65` chroni pamięć przy
    jeszcze dłuższej linii; tej różnicy test nie mierzy (mutacja równoważna, G8p.md)."""
    script, env = prepare(tmp_path)
    proc = subprocess.run(  # noqa: S603 (skrypt z repo, argumenty testu)
        [str(script)],
        input=b"a" * (32 * 1024 * 1024),
        capture_output=True,
        env=env,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 2
    assert len(proc.stderr) < 1000
    assert calls_of(tmp_path) == []
