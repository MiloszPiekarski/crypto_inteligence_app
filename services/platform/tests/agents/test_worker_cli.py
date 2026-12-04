"""Proces worker (`python -m goatcash.agents worker`): heartbeat po każdym zdarzeniu.

Recenzja #165 (M6): przy zaległościach w strumieniu (pierwszy start) jeden obieg pętli może
trwać dłużej niż próg healthchecku Compose (900 s), więc heartbeat jest odświeżany po każdym
obsłużonym zdarzeniu, a błąd obsługi go nie odświeża (zdarzenie wraca do kolejki).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from goatcash.agents import __main__ as worker_cli


def test_heartbeat_after_each_handled_event(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    beat = tmp_path / "heartbeat"
    monkeypatch.setattr(worker_cli, "HEARTBEAT", beat)
    seen: list[dict[str, Any]] = []

    def handler(event: dict[str, Any]) -> int:
        seen.append(event)
        return 7

    handle = worker_cli.beating(handler)
    assert handle({"n": 1}) == 7
    assert seen == [{"n": 1}]
    assert beat.exists()
    os.utime(beat, (0, 0))
    assert handle({"n": 2}) == 7
    assert beat.stat().st_mtime > 0

    def broken(event: dict[str, Any]) -> int:
        raise RuntimeError("błąd obsługi")

    os.utime(beat, (0, 0))
    with pytest.raises(RuntimeError):
        worker_cli.beating(broken)({})
    assert beat.stat().st_mtime == 0


def test_worker_relays_assessment_events() -> None:
    """E9: worker publikuje z outbox swoje dowody i oceny (`assessment.updated`), inaczej
    oceny zapisane w bazie nie dotarłyby do słuchaczy (cache przeglądu rynku w api)."""
    from goatcash.agents.api import EVIDENCE_PUBLISHED  # noqa: PLC0415
    from goatcash.fusion.api import ASSESSMENT_UPDATED  # noqa: PLC0415

    assert set(worker_cli.AGENT_EVENTS) == {EVIDENCE_PUBLISHED, ASSESSMENT_UPDATED}
    source = Path(worker_cli.__file__).read_text("utf-8")
    assert "types=AGENT_EVENTS" in source
