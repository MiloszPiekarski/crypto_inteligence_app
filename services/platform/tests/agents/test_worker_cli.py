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


# ---------------------------------------------------------------- oczekiwani agenci oceny (E9)


def _agent_set_without_ml() -> Any:
    """Agenci jak w workerze na staging, ale bez artefaktu modelu ML (wyłączony przy starcie)."""
    from goatcash.agents._impl.registry import (  # noqa: PLC0415
        build_agents,
        load_params,
        load_registry,
    )

    return build_agents(
        load_registry(),
        load_params(),
        worker_cli._universe(),  # pyright: ignore[reportPrivateUsage]
        ml_artifact=None,
        ml_missing="brak artefaktu modelu ML (test)",
    )


def test_expected_agents_include_agents_disabled_at_start() -> None:
    """Trzeci audyt E9 (P1): oczekiwani agenci oceny = wszyscy z rejestru, także wyłączeni
    przy starcie workera (np. `ml_forecaster` bez artefaktu): aktywni w kolejności rejestru,
    potem wyłączeni posortowani."""
    from goatcash.agents._impl.registry import load_registry  # noqa: PLC0415

    agent_set = _agent_set_without_ml()
    active = tuple(a.name for a in agent_set.agents)
    assert "ml_forecaster" in agent_set.disabled
    assert "ml_forecaster" not in active
    # agenci ML 4 h i 7 d (E8 pełne) poza oceną: fuzja czyta tylko horyzont 24 h
    other = {"ml_forecaster_4h", "ml_forecaster_7d"}
    assert agent_set.expected() == active + tuple(sorted(set(agent_set.disabled) - other))
    assert sorted(agent_set.expected()) == sorted(
        s.name for s in load_registry() if s.name not in other
    )


def _job_without_database(monkeypatch: pytest.MonkeyPatch, agent_set: Any) -> Any:
    """Zadanie oceny z `worker_cli.assessment_job` (to samo wywołanie co w `worker_main`);
    każda próba połączenia z bazą przerywa test (konstrukcja nie łączy się z bazą)."""

    def no_connect(*_: object, **__: object) -> Any:
        pytest.fail("assessment_job nie powinien łączyć się z bazą przy konstrukcji")

    monkeypatch.setattr(worker_cli, "_connect", no_connect)
    return worker_cli.assessment_job("postgresql://nikt@127.0.0.1:1/brak", object(), agent_set)


def test_assessment_job_expects_disabled_agents(monkeypatch: pytest.MonkeyPatch) -> None:
    agent_set = _agent_set_without_ml()
    job = _job_without_database(monkeypatch, agent_set)
    assert list(job.expected_agents) == list(agent_set.expected())
    assert "ml_forecaster" in job.expected_agents


def test_worker_passes_agent_set_to_assessment_job() -> None:
    """Okablowanie w `wire_worker`: zadanie oceny dostaje cały `AgentSet` (oczekiwani liczeni
    z `expected()`), nie listę samych aktywnych agentów (mutacja audytu B02)."""
    source = Path(worker_cli.__file__).read_text("utf-8")
    assert "assessments=assessment_job(url, evidence, agent_set)," in source
    assert "expected_agents=list(agent_set.expected())," in source


def test_worker_wires_background_narrations(monkeypatch: pytest.MonkeyPatch) -> None:
    """Okablowanie narracji (rozszerzenie 07.12.2026): worker zleca narrację przez kolejkę
    w tle (nie wywołuje modelu w pętli), zamyka ją przy wyjściu; konstrukcja bez klucza LLM
    nie łączy się z bazą ani z Valkey (szablony)."""
    source = Path(worker_cli.__file__).read_text("utf-8")
    assert "narrations=narrations.submit," in source
    assert "narrations.close()" in source
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    runner = worker_cli.narration_runner(
        worker_cli.narration_job("postgresql://nikt@127.0.0.1:1/brak", "redis://127.0.0.1:1")
    )
    try:
        assert runner.saved == 0
        assert runner.errors == 0
    finally:
        runner.close()


class _Sink:
    def __init__(self) -> None:
        self.saved: list[Any] = []

    def save(self, a: Any, **_: Any) -> bool:
        self.saved.append(a)
        return True


def test_assessment_with_disabled_ml_agent_has_annotation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worker z wyłączonym `ml_forecaster` (brak artefaktu): ocena z dowodów aktywnych agentów
    ma `missing_agents == ('ml_forecaster',)` i adnotację „Ocena bez agenta ml_forecaster …”
    (kryterium G9p: brak dowodu agenta → ocena z adnotacją)."""
    from goatcash.fusion.api import EvidenceIn  # noqa: PLC0415

    agent_set = _agent_set_without_ml()
    job = _job_without_database(monkeypatch, agent_set)
    assert job.params is not None  # przypięte parametry fuzji z repo
    sink = _Sink()
    job.store = sink

    def dq_status(base: str, quote: str) -> str:
        return "ok"

    def asset_ids(base: str, quote: str) -> tuple[int, int]:
        return (1, 2)

    job.dq_status = dq_status
    job.asset_ids = asset_ids
    as_of = 1_764_806_400_000  # 2025-12-04T00:00:00Z
    q = (-0.04, -0.01, 0.0, 0.01, 0.04)
    evidence = [
        EvidenceIn(
            agent=a.name,
            evidence_id=f"e-{a.name}",
            as_of_ms=as_of,
            horizon="1d",
            p_up=None if a.name == "risk" else 0.5,
            quantiles=q if a.name in ("risk", "historical") else None,
            regime_view="range" if a.name == "regime" else None,
        )
        for a in agent_set.agents
    ]
    rows = {e.evidence_id: k + 1 for k, e in enumerate(evidence)}
    a = job.run("BTC", "USDT", as_of, evidence, rows, now_ms=as_of + 60_000)
    assert a is not None
    assert sink.saved == [a]
    # Trend 1.1.0 (E7 pełne, 6 zmiennych) jest wyłączony, dopóki `config/params.json` ma
    # parametry wersji 1.0.0 (3 zmienne): do ponownej kalibracji (`agents-report.yml`).
    trend_waits = "trend" in agent_set.disabled
    missing = ("ml_forecaster", "trend") if trend_waits else ("ml_forecaster",)
    assert a.missing_agents == missing
    notes = [m.text for m in a.messages if m.id == "brak_agenta"]
    assert notes == [f"Ocena bez agenta {m} (brak aktualnego dowodu)." for m in missing]


class _Carry:
    """Atrapa CarryJob do kroku workera (S11): przeładowanie, krok i trening."""

    def __init__(self, *, reload_error: bool = False, train_error: Exception | None = None) -> None:
        from goatcash.signals.api import CarryRun, load_carry  # noqa: PLC0415

        self.config, _ = load_carry()
        self.calls: list[str] = []
        self.reload_error = reload_error
        self.train_error = train_error
        self.run_result = CarryRun()

    def reload(self, now: int) -> str | None:
        self.calls.append("reload")
        if self.reload_error:
            raise ValueError("SHA-256 manifestu inny niż przypięty")
        return None

    def run(self, now: int) -> Any:
        self.calls.append("run")
        return self.run_result

    def train_due(self, now: int) -> bool:
        return True

    def train(self, now: int) -> str | None:
        self.calls.append("train")
        if self.train_error is not None:
            raise self.train_error
        return "carry_168h_000000000000"

    def status(self, now: int) -> Any:
        return self.config.live_status([], now_ms=now)


@pytest.mark.parametrize(
    "carry",
    [
        _Carry(),
        _Carry(reload_error=True),
        _Carry(train_error=RuntimeError("baza niedostępna")),
    ],
)
def test_carry_step_reloads_runs_then_trains_and_errors_do_not_fail_step(
    carry: _Carry, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """S11: przeładowanie przed krokiem, trening po nim (decyzje tej godziny zapisane
    wcześniej); zły model z bazy albo nieudany trening nie psują kroku carry."""
    monkeypatch.setattr(worker_cli, "HEARTBEAT", tmp_path / "hb")
    w = worker_cli.WorkerWiring(None, None, None, None, None, carry=carry)
    assert worker_cli.carry_step(w, 1_797_321_600_000)
    assert carry.calls == ["reload", "run", "train"]


def test_carry_step_postpones_training_without_full_history(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from goatcash.signals.api import IncompleteHistoryError  # noqa: PLC0415

    monkeypatch.setattr(worker_cli, "HEARTBEAT", tmp_path / "hb")
    carry = _Carry(train_error=IncompleteHistoryError("carry: pełna historia u 3 z 20 par"))
    w = worker_cli.WorkerWiring(None, None, None, None, None, carry=carry)
    assert worker_cli.carry_step(w, 1_797_321_600_000)
    assert carry.calls == ["reload", "run", "train"]


class _Shadow:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def run(self, now: int) -> Any:
        self.calls += 1
        if self.error is not None:
            raise self.error
        from goatcash.signals.api import ShadowRun  # noqa: PLC0415

        return ShadowRun(settled=1, recorded=True)


def test_shadow_step_logs_and_errors_do_not_fail(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S16: krok trybu cienia wypisuje wynik, a błąd (np. baza) nie przerywa kroku sygnałów."""
    monkeypatch.setattr(worker_cli, "HEARTBEAT", tmp_path / "hb")
    ok = _Shadow()
    worker_cli.shadow_step(worker_cli.WorkerWiring(None, None, None, None, None, shadow=ok), 0)
    assert "tryb cienia: rozliczone 1" in capsys.readouterr().out
    bad = _Shadow(RuntimeError("baza niedostępna"))
    worker_cli.shadow_step(worker_cli.WorkerWiring(None, None, None, None, None, shadow=bad), 0)
    assert bad.calls == 1
    worker_cli.shadow_step(worker_cli.WorkerWiring(None, None, None, None, None), 0)


class _ShadowH3:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def run(self, now: int) -> Any:
        self.calls += 1
        if self.error is not None:
            raise self.error
        from goatcash.signals.api import H3Run  # noqa: PLC0415

        return H3Run(reason="brak danych", missing=["podaż stablecoinów"])


def test_shadow_h3_step_logs_reason_and_missing_and_errors_do_not_fail(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S20 (recenzja D3): krok H3 wypisuje powód braku decyzji i brakujące dane, a błąd nie
    przerywa kroku sygnałów."""
    monkeypatch.setattr(worker_cli, "HEARTBEAT", tmp_path / "hb")
    ok = _ShadowH3()
    wiring = worker_cli.WorkerWiring(None, None, None, None, None, shadow_h3=ok)
    worker_cli.shadow_h3_step(wiring, 0)
    out = capsys.readouterr().out
    assert "tryb cienia H3: rozliczone 0" in out
    assert "(brak danych)" in out
    assert "brak danych: podaż stablecoinów" in out
    bad = _ShadowH3(RuntimeError("baza niedostępna"))
    worker_cli.shadow_h3_step(
        worker_cli.WorkerWiring(None, None, None, None, None, shadow_h3=bad), 0
    )
    assert bad.calls == 1
    worker_cli.shadow_h3_step(worker_cli.WorkerWiring(None, None, None, None, None), 0)


def test_shadow_h3_job_off_without_btc_eth_logs_warning(caplog: pytest.LogCaptureFixture) -> None:
    """S20 (recenzja D3): bez BTC albo ETH w uniwersum H3 się wyłącza ze śladem w logu."""
    from types import SimpleNamespace  # noqa: PLC0415

    signals = SimpleNamespace(store=SimpleNamespace(connection=None))
    with caplog.at_level("WARNING", logger="goatcash.signals"):
        job = worker_cli.shadow_h3_job(signals, [SimpleNamespace(base="BTC")])
    assert job is None
    assert "brak w uniwersum ETH" in caplog.text
