"""Konta zapisujące ze staging w testach: prawdziwy `infra/compose/staging/ensure-writer-role.sh`.

Skrypt uruchamiany bez zmian w katalogu tymczasowym; atrapa `docker` w PATH przekazuje wejście
i opcje `psql` skryptu do bazy testowej (po `alembic upgrade head`). Testy bazy ingestu (G4p),
cech (G5p) i workera (G7p) łączą się potem kontem `goatcash_ingest` albo `goatcash_worker`, więc
sprawdzają, że lista uprawnień w skrypcie wystarcza prawdziwemu kodowi procesu (zgłoszenie
#155). Wymaga `psql` (klient PostgreSQL) w PATH.
"""

from __future__ import annotations

import os
import secrets
import shutil
import stat
import subprocess
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "infra/compose/staging/ensure-writer-role.sh"
BASH = shutil.which("bash") or "/bin/bash"
FAKE_DOCKER = """#!/bin/bash
printf '%s\\n' "$*" >> "$GOATCASH_FAKE_DOCKER_LOG"
[ "$1 $2 $3 $4 $5" = "compose exec -T postgres psql" ] || { echo "nieoczekiwane: $*" >&2; exit 97; }
shift 5
args=()
while [ $# -gt 0 ]; do
  case "$1" in
    -U | -d) shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
exec psql "$GOATCASH_FAKE_DOCKER_DB" "${args[@]}"
"""


def deploy_dir(work: Path) -> Path:
    """Katalog jak `compose/` na serwerze: skrypt, `env/` i atrapa `bin/docker`."""
    if shutil.which("psql") is None:
        raise RuntimeError("brak psql (klient PostgreSQL) w PATH")
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SCRIPT, work / SCRIPT.name)
    (work / "env").mkdir(exist_ok=True)
    (work / "bin").mkdir(exist_ok=True)
    fake = work / "bin/docker"
    fake.write_text(FAKE_DOCKER, "utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return work


def run_writer_role(
    db_url: str, work: Path, kind: str, password: str
) -> subprocess.CompletedProcess[str]:
    (work / f"env/{kind}-db.env").write_text(f"PGPASSWORD={password}\n", "utf-8")
    env = {
        **os.environ,
        "PATH": f"{work / 'bin'}:{os.environ['PATH']}",
        "GOATCASH_FAKE_DOCKER_DB": db_url,
        "GOATCASH_FAKE_DOCKER_LOG": str(work / "docker-args.log"),
    }
    return subprocess.run(  # noqa: S603 - stała ścieżka skryptu z repo
        [BASH, str(work / SCRIPT.name), kind, "sha-test"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def account_url(db_url: str, kind: str, password: str) -> str:
    params = conninfo_to_dict(db_url)
    params.update(user=f"goatcash_{kind}", password=password)
    return make_conninfo(**params)  # pyright: ignore[reportArgumentType]


def writer_account(db_url: str, work: Path, kind: str) -> str:
    """Zakłada konto skryptem (hasło losowe) i zwraca adres połączenia tym kontem."""
    password = secrets.token_hex(24)
    result = run_writer_role(db_url, deploy_dir(work), kind, password)
    if result.returncode != 0:
        raise RuntimeError(f"ensure-writer-role.sh {kind}: {result.stdout}{result.stderr}")
    return account_url(db_url, kind, password)
