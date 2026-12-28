"""Proces worker agentów (roadmapa E7; przepływ: `features.ready` → agenci → dowody → Ledger).

- **Dowody:** po zdarzeniu `features.ready` (para, `as_of`) każdy agent z rejestru liczy
  dowód z `MarketView(as_of)` (bez `known_at`: dane na żywo), dowód przechodzi walidację
  schematem Evidence v1 i trafia do bazy z `evidence.published` v2 w jednej transakcji.
  Dowód jest zapisywany tylko przed końcem swojego horyzontu (zapis prognozy przed faktem);
  zaległe zdarzenie po końcu horyzontu jest pomijane z wpisem w logu.
- **Evaluator** (w tym procesie co godzinę, bez procesu `scheduler`: decyzja właściciela
  1.12.2026, jawne odstępstwo od `fundamenty.md`, sekcja 2): dowody po końcu horyzontu
  i dwugodzinnym zapasie na spóźnione świece są rozliczane; skrót treści jest liczony ponownie
  i porównywany z zapisanym; brak ceny po 48 h = prognoza nierozliczalna z powodem.
- **Ocena (E9):** po zapisaniu dowodów wszystkich agentów dla (para, `as_of`) worker
  przekazuje je zadaniu oceny (`goatcash.fusion.api.AssessmentJob`): fuzja, ocena ryzyka,
  komunikaty, zapis `assessments` z `assessment.updated` v2. Ocena widzi tylko dowody z tej
  chwili (te właśnie policzone, przy duplikacie zdarzenia: już zapisane o tej samej treści),
  nigdy starsze. Błąd oceny jest logowany i liczony, nie wstrzymuje dowodów i Ledgera.
- **Narracja (rozszerzenie 07.12.2026, ADR-0009 pkt 6):** po zapisanej ocenie worker zleca
  narrację aktywa (`narrations`, w workerze `goatcash.llm.api.BackgroundNarrations`: osobny
  wątek, pętla workera nie czeka na model). Zlecenie nigdy nie przerywa obsługi zdarzenia.
- **Data Quality (E7 pełne):** przed agentami kontrola jakości danych pary
  (`quality.DataQualityAgent`): luki w ostatnich 24 h albo martwy rynek = brak dowodów pary
  z powodem w logu (licznik `dq_blocked`), skok ceny tylko jako ostrzeżenie w logu.
- Panel wszystkich par dla chwili `as_of` jest liczony raz (agent Historyczny potrzebuje
  wszystkich par), a para ze zdarzenia jest czytana ponownie (jej świeca mogła dojść później).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from goatcash.agents._impl.contract import validate_evidence
from goatcash.agents._impl.derivatives import DerivativesCache, attach_pair
from goatcash.agents._impl.evidence import ms_to_dt
from goatcash.agents._impl.panel import (
    HORIZON_MS,
    InsufficientDataError,
    Panel,
    pair_history,
    require_unique_bases,
)
from goatcash.agents._impl.pgstore import PostgresEvidenceStore, StoredEvidence
from goatcash.agents._impl.quality import DataQualityAgent
from goatcash.agents._impl.registry import AgentSet
from goatcash.features.api import MarketView, Pair, RefCandleSource
from goatcash.fusion.api import AssessmentJob, EvidenceIn
from goatcash.ledger.api import HORIZON_MS as LEDGER_HORIZON_MS
from goatcash.ledger.api import Forecast, ForecastKey, Outcome, PostgresLedgerStore, settle

log = logging.getLogger("goatcash.agents.worker")
SETTLE_GRACE = timedelta(hours=2)
UNSETTLEABLE_AFTER = timedelta(hours=48)


FUTURE_TOLERANCE_MS = (
    5 * 60_000
)  # rozjazd zegarów procesów; features.ready dotyczy zamkniętej godziny


@dataclass
class WorkerStats:
    saved: int = 0
    duplicates: int = 0
    skipped: dict[str, int] = field(default_factory=dict[str, int])
    stale: int = 0
    future: int = 0
    settled: int = 0
    unsettleable: int = 0
    assessments: int = 0
    assessment_errors: int = 0
    narrations: int = 0
    dq_blocked: int = 0


class AgentWorker:
    def __init__(  # noqa: PLR0913 (zależności procesu)
        self,
        *,
        source: RefCandleSource,
        evidence: PostgresEvidenceStore,
        ledger: PostgresLedgerStore,
        agents: AgentSet,
        universe: Sequence[Pair],
        now_ms: Callable[[], int],
        assessments: AssessmentJob | None = None,
        narrations: Callable[[str], object] | None = None,
        quality: DataQualityAgent | None = None,
        derivatives: DerivativesCache | None = None,
    ) -> None:
        require_unique_bases(universe)
        self.source = source
        self.evidence = evidence
        self.ledger = ledger
        self.agents = agents
        self.universe = tuple(sorted(universe))
        self.now_ms = now_ms
        self.assessments = assessments
        self.narrations = narrations
        self.quality = quality if quality is not None else DataQualityAgent()
        self.derivatives = derivatives
        self.stats = WorkerStats()
        self._panels: dict[int, Panel] = {}

    def _panel(self, as_of_ms: int, pair: Pair) -> Panel:
        view = MarketView(self.source, as_of_ms)
        cached = self._panels.get(as_of_ms)
        if cached is None:
            cached = Panel.from_view(view, self.universe)
            self._panels = {as_of_ms: cached}  # tylko bieżąca chwila
            self._refresh_derivatives()
        histories = dict(cached.histories)
        histories[pair] = pair_history(view, pair)
        panel = Panel(as_of_ms, histories)
        if self.derivatives is None:
            return panel
        return attach_pair(panel, pair, self.derivatives)

    def _refresh_derivatives(self) -> None:
        """Doczytanie fundingu i OI raz na chwilę as_of; błąd bazy nie zatrzymuje innych
        agentów (agent Derivatives bez świeżych danych sam zgłosi brak dowodu)."""
        if self.derivatives is None:
            return
        try:
            self.derivatives.refresh(self.now_ms())
        except Exception:
            log.exception("derywaty: odczyt fundingu i OI nieudany")

    def on_features_ready(self, event: dict[str, Any]) -> int:
        payload = event["payload"]
        pair = Pair(str(payload["base"]), str(payload["quote"]))
        as_of = datetime.fromisoformat(str(payload["as_of"]).replace("Z", "+00:00"))
        as_of_ms = round(as_of.timestamp() * 1000)
        now = self.now_ms()
        if as_of_ms + HORIZON_MS <= now:
            self.stats.stale += 1
            log.warning("pomijam zaległe features.ready %s %s (po końcu horyzontu)", pair, as_of)
            return 0
        if as_of_ms > now + FUTURE_TOLERANCE_MS:
            # Valkey bez ACL: zdarzenie mógł wstawić inny proces; dowód z as_of w przyszłości
            # nie może trafić do Ledgera (recenzja #165, M5)
            self.stats.future += 1
            log.warning("odrzucam features.ready %s %s: as_of w przyszłości", pair, as_of)
            return 0
        if pair not in self.universe:
            log.warning("para spoza uniwersum: %s", pair)
            return 0
        panel = self._panel(as_of_ms, pair)
        saved = 0
        produced: list[EvidenceIn] = []
        rows: dict[str, int] = {}
        if not self._quality_ok(panel, pair, as_of):
            self._assess(pair, as_of_ms, produced, rows, event, now)
            return 0
        for agent in self.agents.agents:
            if as_of_ms + LEDGER_HORIZON_MS[agent.horizon] <= now:
                # horyzont krótszy niż 24 h (E8 pełne, 4 h): zaległe zdarzenie po jego końcu
                self.stats.skipped[agent.name] = self.stats.skipped.get(agent.name, 0) + 1
                continue
            try:
                ev = agent.evaluate(panel, pair)
            except InsufficientDataError as exc:
                self.stats.skipped[agent.name] = self.stats.skipped.get(agent.name, 0) + 1
                log.info("%s %s %s: brak dowodu (%s)", agent.name, pair, as_of, exc)
                continue
            validate_evidence(ev.to_contract())
            inserted, row_id, public_id = self.evidence.save_with_id(
                ev, pair, correlation_id=event.get("event_id"), now_ms=now
            )
            if inserted:
                saved += 1
            else:
                self.stats.duplicates += 1
            q = ev.quantiles
            produced.append(
                EvidenceIn(
                    agent=ev.agent.name,
                    evidence_id=public_id,
                    as_of_ms=round(ev.as_of.timestamp() * 1000),
                    horizon=ev.horizon,
                    p_up=ev.p_up,
                    quantiles=None if q is None else q.as_tuple(),
                    regime_view=ev.regime_view,
                )
            )
            rows[public_id] = row_id
        self.stats.saved += saved
        self._assess(pair, as_of_ms, produced, rows, event, now)
        return saved

    def _quality_ok(self, panel: Panel, pair: Pair, as_of: datetime) -> bool:
        """Agent Data Quality przed pozostałymi (karta E7: DQ → Regime → pozostali)."""
        try:
            hist, i = panel.current(pair)
        except InsufficientDataError:
            return True  # brak świecy w as_of: każdy agent sam zgłosi brak dowodu
        verdict = self.quality.check(hist, i)
        for flag in verdict.flags:
            log.warning("DQ %s %s: %s (dowody wydane)", pair, as_of, flag)
        if verdict.ok:
            return True
        self.stats.dq_blocked += 1
        log.warning("DQ %s %s: brak dowodów (%s)", pair, as_of, "; ".join(verdict.reasons))
        return False

    def _assess(  # noqa: PLR0913, PLR0917 (stan zdarzenia jawnie)
        self,
        pair: Pair,
        as_of_ms: int,
        produced: Sequence[EvidenceIn],
        rows: dict[str, int],
        event: dict[str, Any],
        now: int,
    ) -> None:
        if self.assessments is None:
            return
        try:
            done = self.assessments.run(
                pair.base,
                pair.quote,
                as_of_ms,
                produced,
                rows,
                correlation_id=event.get("event_id"),
                now_ms=now,
            )
        except Exception:
            self.stats.assessment_errors += 1
            log.exception("ocena %s %s: błąd (dowody zapisane, ocena pominięta)", pair, as_of_ms)
            return
        if done is None:
            return
        self.stats.assessments += 1
        if self.narrations is None:
            return
        try:
            self.narrations(pair.base)
        except Exception:
            log.exception("narracja %s: zlecenie nieudane (ocena zapisana)", pair)
            return
        self.stats.narrations += 1

    def _outcome(self, s: StoredEvidence, now: datetime) -> Outcome | None:
        regime = s.regime or "unknown"
        due = s.evidence.as_of + timedelta(milliseconds=LEDGER_HORIZON_MS[s.evidence.horizon])
        if s.evidence.content_hash() != s.stored_hash:
            log.error("treść dowodu %s zmieniona po zapisie prognozy", s.evidence.evidence_id)
            return Outcome(s.row_id, s.stored_hash, regime, None, "treść zmieniona po zapisie")
        r = self.ledger.realized_return(s.asset_ids, s.evidence.as_of, due)
        if r is None or not math.isfinite(r):
            if now < due + UNSETTLEABLE_AFTER:
                return None  # cena może jeszcze dojść (ingest uzupełnia luki)
            reason = "brak ceny w as_of albo w as_of + horyzont"
            return Outcome(s.row_id, s.stored_hash, regime, None, reason)
        q = s.evidence.quantiles
        forecast = Forecast(
            key=ForecastKey(
                s.evidence.agent.name,
                s.evidence.agent.version,
                s.evidence.asset,
                s.evidence.horizon,
                round(s.evidence.as_of.timestamp() * 1000),
            ),
            content_hash=s.stored_hash,
            recorded_at_ms=round(s.recorded_at.timestamp() * 1000),
            p_up=s.evidence.p_up,
            quantiles=None if q is None else q.as_tuple(),
            regime=regime,
            source="live",
        )
        return Outcome(s.row_id, s.stored_hash, regime, settle(forecast, r))

    def settle_due(self) -> tuple[int, int]:
        """Rozlicza dowody po horyzoncie (z zapasem); zwraca (rozliczone, nierozliczalne)."""
        now = ms_to_dt(self.now_ms())
        outcomes = [
            o for s in self.evidence.due(now - SETTLE_GRACE) if (o := self._outcome(s, now))
        ]
        if not outcomes:
            return 0, 0
        self.ledger.save(outcomes, settled_at=now)
        settled = sum(1 for o in outcomes if o.settlement is not None)
        unsettleable = len(outcomes) - settled
        self.stats.settled += settled
        self.stats.unsettleable += unsettleable
        return settled, unsettleable


def utc_now_ms() -> int:
    return round(datetime.now(tz=UTC).timestamp() * 1000)
