"""`brain compare` kontem `goatcash_brain` na prawdziwej bazie: ten sam wynik co z pamięci i tylko
odczyt. Marker `db` (Docker)."""

from __future__ import annotations

import json
from collections.abc import Sequence

import psycopg
import pytest
from test_compare import (
    LIVED,
    Lived,
    lived,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)
from test_screen_db import (
    empty_ledger,
    rewrite,
    urls,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)
from test_search_db import times

from goatcash.brain.__main__ import main
from goatcash.brain._impl import compare_cli, service
from goatcash.brain._impl.compare import History
from goatcash.brain._impl.ledger import Row
from goatcash.brain._impl.live import DAY_MS
from goatcash.brain._impl.store import BrainLedger

pytestmark = pytest.mark.db


def moment(row: Row) -> int:
    doc = json.loads(row.body)
    return doc["cycle"]["input"]["now_ms"] if row.kind == "cycle" else doc["command"]["at_ms"]


@pytest.fixture
def server(
    urls: tuple[str, str],  # noqa: F811
    lived: Lived,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> Lived:
    """Dziennik w bazie, zegar tuż po ostatniej minucie i historia giełdy bez sieci."""
    empty_ledger()
    with psycopg.connect(urls[0], autocommit=True) as conn:
        for row in lived.rows:
            BrainLedger(conn).append(row)
    times([(r.seq, moment(r)) for r in lived.rows])

    async def download(_symbols: Sequence[str], from_ms: int, now_ms: int) -> dict[str, History]:
        assert now_ms - from_ms >= DAY_MS
        return lived.market

    monkeypatch.setattr(compare_cli, "_download", download)
    monkeypatch.setattr(compare_cli, "wall_clock_ms", lambda: lived.to_ms + 5_000)
    return lived


def ask(url: str, *args: str) -> int:
    """Polecenie kontem mózgu; poza nim zmienna środowiska zostaje kontem administratora."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(service.URL_VAR, url)
        return main(["compare", *args])


def test_command_reads_the_journal_and_agrees(
    server: Lived,
    urls: tuple[str, str],  # noqa: F811
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert ask(urls[0], "--days", "1") == 0
    said = capsys.readouterr().out
    known = server.report()
    assert f"1 dni, {LIVED} minut z decyzją" in said
    assert f"na żywo {known['chances_live']}, na historii {known['chances_lab']}, " in said
    assert f"transakcje według planu: {known['trades']}, " in said
    assert "zgodne: różnica poniżej 1%" in said

    # ten sam dziennik, ale wynik jednej transakcji poprawiony po fakcie
    row = next(r for r in server.rows if r.kind == "prices" and '"closed":[]' not in r.body)
    doc = json.loads(row.body)
    doc["closed"][0]["net"] = "5000"
    rewrite(row.seq, json.dumps(doc, separators=(",", ":")))
    assert ask(urls[0], "--days", "1") == 1
    assert "NIEZGODNE" in capsys.readouterr().out


def test_silent_exchange_is_not_an_answer(
    server: Lived,
    urls: tuple[str, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def silent(*_: object) -> dict[str, History]:
        raise TimeoutError

    monkeypatch.setattr(compare_cli, "_download", silent)
    assert ask(urls[0], "--days", "1") == 2
    got = capsys.readouterr()
    assert got.out == ""
    assert "historia giełdy niedostępna: TimeoutError" in got.err


def test_empty_journal_is_too_little(
    server: Lived,
    urls: tuple[str, str],  # noqa: F811
    capsys: pytest.CaptureFixture[str],
) -> None:
    empty_ledger()
    assert ask(urls[0]) == compare_cli.TOO_LITTLE
    assert "za mało danych" in capsys.readouterr().out
