"""Migracja 0014 (S11, decyzja S30): modele carry z cotygodniowego treningu
(`db-migration-test`, Docker).

- identyfikator = `carry_168h_` + 12 znaków SHA-256 manifestu, zgodny z `config`;
- `config.status` z listy statusów, `files` z trzema plikami artefaktu;
- `trained_at` zaraz przed zapisem (bez dat z przyszłości i dopisywania starych wyników);
- drugi zapis tego samego artefaktu odrzucony; zapisany wiersz się nie zmienia;
- w dół i z powrotem w górę bez błędów.
Marker `migration`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
SHA = "ab" * 32
INSERT = (
    "INSERT INTO carry_models (artifact_id, manifest_sha256, trained_at, config, files) "
    "VALUES (%(id)s, %(sha)s, now() - %(ago)s::interval, %(config)s::jsonb, %(files)s::jsonb)"
)
KEYS = ("trained_at", "walk_forward", "recent_365d", "entry_1h", "features_version")
FILES = {"manifest.json": "{}", "model.txt": "tree", "calibration.json": "{}"}


def row(**kw: Any) -> dict[str, Any]:
    sha = kw.pop("sha", SHA)
    config: dict[str, Any] = {
        "status": "wyłączony",
        "model": {"artifact_id": f"carry_168h_{sha[:12]}", "manifest_sha256": sha},
        **dict.fromkeys(KEYS, 0),
    }
    config.update(kw.pop("config", {}))
    out = {
        "id": f"carry_168h_{sha[:12]}",
        "sha": sha,
        "ago": "1 minute",
        "config": json.dumps(config),
        "files": json.dumps(kw.pop("files", FILES)),
    }
    out.update(kw)
    return out


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


def alembic(db_url: str, target: str, *, down: bool = False) -> None:
    cfg = Config(str(PLATFORM / "alembic.ini"))
    os.environ["GOATCASH_DATABASE_URL"] = db_url.replace("postgresql://", "postgresql+psycopg://")
    (command.downgrade if down else command.upgrade)(cfg, target)


def execute(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0014")
    return db_url


def test_row_checks_key_and_immutability(migrated: str) -> None:
    execute(migrated, INSERT, row())
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, INSERT, row())
    other = "cd" * 32
    bad = [
        row(sha=other, id="carry_168h_xyz"),  # identyfikator nie z SHA-256
        row(sha=other, id=f"carry_168h_{SHA[:12]}"),  # identyfikator innego manifestu
        row(sha=other, config={"status": "włączony"}),
        row(
            sha=other,
            config={"model": {"artifact_id": f"carry_168h_{other[:12]}", "manifest_sha256": SHA}},
        ),
        row(sha=other, files={"manifest.json": "{}", "model.txt": "tree"}),
        row(sha=other, ago="-1 hour"),  # z przyszłości
        row(sha=other, ago="2 days"),  # stary wynik dopisany po fakcie
        row(sha="AB" * 32),
    ]
    # bez kluczy: NULL w CHECK nie może przepuścić wiersza (recenzja S11, D1)
    no_status = json.loads(row(sha=other)["config"])
    del no_status["status"]
    for config in ("{}", json.dumps(no_status)):
        bad.append({**row(sha=other), "config": config})
    for params in bad:
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(migrated, INSERT, params)
    with pytest.raises(psycopg.errors.RaiseException, match="nie zmienia"):
        execute(migrated, "UPDATE carry_models SET config = '{}'::jsonb")
    assert execute(migrated, "SELECT count(*) FROM carry_models")[0][0] == 1


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0013", down=True)
    assert execute(db_url, "SELECT to_regclass('public.carry_models')")[0][0] is None
    alembic(db_url, "0014")
    assert execute(db_url, "SELECT count(*) FROM carry_models")[0][0] == 0
