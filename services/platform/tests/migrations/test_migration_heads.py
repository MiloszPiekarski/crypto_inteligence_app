"""Jedna linia migracji Alembic (koordynacja równoległych rozmów, docs/produkt/koordynacja.md).

Kilka rozmów dodaje migracje naraz (ścieżka sygnałów, Mózg AI, ścieżka produktu). Dwie migracje
z tym samym `down_revision` dają dwie głowy, a `alembic upgrade head` na stagingu kończy się
wtedy błędem dopiero przy wdrożeniu. Ten test (bez bazy, każdy PR) łapie to wcześniej: głowa jest
jedna, numery idą po kolei bez luk i powtórzeń, a nazwa pliku zaczyna się od numeru wersji.
"""

import re
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

PLATFORM = Path(__file__).resolve().parents[2]
VERSIONS = PLATFORM / "src/goatcash/migrations/versions"


def script() -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(str(PLATFORM / "alembic.ini")))


def test_single_head() -> None:
    heads = script().get_heads()
    assert len(heads) == 1, (
        f"kilka głów migracji {sorted(heads)}: przenumeruj własną migrację na kolejny wolny numer "
        "po aktualnym main (docs/produkt/koordynacja.md, „Migracje Alembic”)"
    )


def test_revisions_are_consecutive_and_match_file_names() -> None:
    revisions = list(script().walk_revisions())  # od głowy do początku
    numbers = sorted(int(r.revision) for r in revisions)
    assert numbers == list(range(1, len(numbers) + 1)), numbers
    for rev in revisions:
        assert rev.down_revision in (None, f"{int(rev.revision) - 1:04d}"), rev.revision
        name = Path(str(rev.path)).name
        assert re.fullmatch(rf"v{rev.revision}_[a-z0-9_]+\.py", name), name
    files = {p.name for p in VERSIONS.glob("v*.py")}
    assert len(files) == len(revisions), sorted(files)
