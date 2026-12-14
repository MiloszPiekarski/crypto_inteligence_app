"""Zadanie narracji w workerze (ADR-0009 pkt 6): kiedy powstaje nowa narracja."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from llm_data import Case, cases
from llm_fake import responder

from goatcash.fusion.api import InMemoryAssessmentReader, StoredAssessment, direction_verdict
from goatcash.llm.api import (
    BackgroundNarrations,
    Gateway,
    InMemoryNarrativeStore,
    MemoryGuard,
    Narrated,
    NarrationJob,
    Narrator,
    QueueProvider,
    due,
    load_config,
    narrated,
    universe_validator,
)

T0 = datetime(2026, 12, 7, 8, tzinfo=UTC)


def n(
    aid: str, hour: int, risk: str = "niskie", p: float | None = 0.6, method: str = "fusion"
) -> Narrated:
    source = "baseline_freq" if method == "best_agent" else None
    return Narrated(
        aid, T0.replace(hour=hour), risk, p, direction=direction_verdict(p, method, source, ())
    )


def test_due_rules() -> None:
    last = n("a", 8)
    assert due(n("b", 9), None)  # brak narracji
    assert not due(n("a", 8), last)  # ta sama ocena: bez drugiego kosztu
    assert due(n("b", 12), last)  # 4 h od ostatniej opisanej oceny
    assert not due(n("b", 11), last)  # 3 h, bez zmian
    assert not due(n("b", 9), last)  # bez zmian
    assert due(n("b", 13), n("a", 9))  # 4 h, choć 13:00 nie jest podzielna przez 4
    assert due(n("b", 9, risk="wysokie"), last)  # zmiana poziomu ryzyka
    assert due(n("b", 9, p=0.4), last)  # zmiana werdyktu: przewaga wzrostu → spadku
    assert due(n("b", 9, p=None), last)  # brak oceny kierunku
    assert due(n("b", 9, p=0.5), last)  # brak przewagi
    assert not due(n("b", 9, p=0.65), last)  # ten sam werdykt
    # werdykt, nie położenie względem 50% (recenzja werdyktu, R5; próg 60%, decyzja S21):
    # 0,61 → 0,58 to zmiana z przewagi wzrostu na brak przewagi, a punkt odniesienia
    # 0,499 → 0,501 to bez zmiany
    assert due(n("b", 9, p=0.58), n("a", 8, p=0.61))
    assert not due(n("b", 9, p=0.58), n("a", 8, p=0.45))  # oba „brak przewagi”
    assert not due(n("b", 9, p=0.501, method="best_agent"), n("a", 8, p=0.499, method="best_agent"))
    assert not due(n("b", 9, p=0.62, method="best_agent"), n("a", 8, p=0.38, method="best_agent"))


def at(case: Case, when: datetime, aid: str, **change: Any) -> StoredAssessment:
    body = {
        **case.stored.body,
        "as_of": when.isoformat().replace("+00:00", "Z"),
        "assessment_id": aid,
        **change,
    }
    return StoredAssessment(body, case.stored.risk_reasons)


class Live:
    """Czytnik ocen nad listą zmienianą w teście (InMemoryAssessmentReader kopiuje listę)."""

    def __init__(self, items: list[StoredAssessment]) -> None:
        self.items = items

    def latest(self, asset: str, horizon: str, *, since: datetime) -> StoredAssessment | None:
        return InMemoryAssessmentReader(self.items).latest(asset, horizon, since=since)

    def latest_all(self, horizon: str, *, since: datetime) -> dict[str, StoredAssessment]:
        return InMemoryAssessmentReader(self.items).latest_all(horizon, since=since)


def test_job_narrates_once_per_rule_and_keeps_evidence_links() -> None:
    case = cases(1)[0]
    store = InMemoryNarrativeStore()
    provider = QueueProvider(responder(0))
    clock = [T0]
    items: list[StoredAssessment] = []
    job = NarrationJob(
        narrator=Narrator(Gateway(provider, load_config(), MemoryGuard()), universe_validator()),
        store=store,
        assessments=Live(items),
        evidence=lambda asset, horizon: case.evidence,
        names={"BTC": "Bitcoin"},
        clock=lambda: clock[0],
    )
    asset = str(case.stored.body["asset"])
    assert job.run(asset) == 0  # brak oceny

    items.append(at(case, T0, "00000000-0000-7000-8000-000000000001"))
    assert job.run(asset) == 2  # narrator i adwokat
    assert job.run(asset) == 0  # ta sama ocena

    clock[0] = T0 + timedelta(hours=1)
    items.append(at(case, clock[0], "00000000-0000-7000-8000-000000000002"))
    assert job.run(asset) == 0  # 9:00, bez zmian

    clock[0] = T0 + timedelta(hours=2)
    level = "wysokie" if case.stored.body["risk_level"] != "wysokie" else "niskie"
    items.append(at(case, clock[0], "00000000-0000-7000-8000-000000000003", risk_level=level))
    assert job.run(asset) == 2  # zmiana poziomu ryzyka

    clock[0] = T0 + timedelta(hours=5)  # ostatnia ocena sprzed 3 h: nieaktualna
    assert job.run(asset) == 0
    assert len(provider.requests) == 4

    latest = store.latest(asset, "1d", since=T0)
    assert {s.role for s in latest} == {"narrator", "advocate"}
    evidence_ids = {str(x) for x in case.stored.body["evidence_ids"]}
    for s in latest:
        drivers = s.body.get("drivers", [s.body])
        assert {e for d in drivers for e in d["evidence"]} <= evidence_ids


def test_background_narrations_queue_each_asset_once_and_count_errors() -> None:
    """Zlecenia z pętli workera: aktywo czekające w kolejce nie jest dodawane drugi raz, błąd
    zadania jest liczony i nie wychodzi poza wątek, `close` czeka na bieżące zadanie."""
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    gate = threading.Event()
    started = threading.Event()
    done: list[str] = []

    def job(asset: str) -> int:
        if asset == "BTC":
            started.set()
            assert gate.wait(5)
        if asset == "ETH":
            raise RuntimeError("baza niedostępna")
        done.append(asset)
        return 2

    runner = BackgroundNarrations(job)
    assert runner.submit("BTC")
    assert started.wait(5)  # BTC w toku, już nie w kolejce
    assert runner.submit("BTC")  # następna ocena BTC: nowe zlecenie
    assert runner.submit("SOL")
    assert not runner.submit("SOL")  # SOL czeka: bez duplikatu
    assert runner.submit("ETH")
    gate.set()
    deadline = time.monotonic() + 5
    while runner.saved + 2 * runner.errors < 8 and time.monotonic() < deadline:
        time.sleep(0.01)
    runner.close()
    assert done == ["BTC", "BTC", "SOL"]
    assert runner.saved == 6
    assert runner.errors == 1


def test_hourly_assessments_always_have_current_narrative() -> None:
    """Oceny co godzinę przez dobę (stałe ryzyko i strona), jedna ocena zgubiona: o każdej
    godzinie zapisana narracja opisuje bieżącą ocenę według reguły `due`, którą stosuje też
    API (recenzja C, C7), a narracje powstają co 4 h od ostatniej opisanej, nie co godzinę."""
    case = cases(1)[0]
    store = InMemoryNarrativeStore()
    clock = [T0]
    items: list[StoredAssessment] = []
    job = NarrationJob(
        narrator=Narrator(Gateway(None, load_config(), MemoryGuard()), universe_validator()),
        store=store,
        assessments=Live(items),
        evidence=lambda asset, horizon: case.evidence,
        names={"BTC": "Bitcoin"},
        clock=lambda: clock[0],
    )
    asset = str(case.stored.body["asset"])
    narrated_at: list[int] = []
    for h in range(24):
        clock[0] = T0 + timedelta(hours=h)
        if h == 12:  # przerwa workera: ocena z tej godziny nie powstała
            continue
        current = at(case, clock[0], f"00000000-0000-7000-8000-{h:012d}")
        items.append(current)
        if job.run(asset):
            narrated_at.append(h)
        shown = store.last(asset, "1d")
        assert shown is not None
        assert not due(narrated(current), shown), h  # API pokaże narrację (nie 404)
    assert narrated_at == [0, 4, 8, 13, 17, 21]
