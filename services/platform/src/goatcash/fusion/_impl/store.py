"""Oceny w Postgresie i zdarzenie `assessment.updated` v2 (roadmapa E9, zakres w ścieżce
pracy 6; migracja 0007; decyzje właściciela 03.12.2026: P8, P9).

- **Zapis** (proces worker, konto `goatcash_worker` z INSERT na kolumnach `assessments`):
  ocena i jej zdarzenie (outbox) w jednej transakcji, więc zdarzenie istnieje dokładnie
  wtedy, gdy istnieje ocena (ADR-0003). Idempotencja po kluczu (aktyw, kwotowanie, horyzont,
  as_of, wersja fuzji): to samo zdarzenie `features.ready` drugi raz nie dubluje oceny.
- **Odczyt** (proces api, konto `goatcash_api` z SELECT na `assessments`): ostatnia ocena
  aktywa (horyzont 24 h) z publicznymi identyfikatorami dowodów (`evidence.public_id`).
- **Parametry fuzji** przypięte w repo (`config/params.json`, z przebiegu `fusion-report`
  po przeglądzie właściciela); brak pliku = brak ocen (jawny stan w logu workera).
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any, LiteralString, Protocol, cast
from uuid import UUID

import psycopg

from goatcash.fusion._impl.assessment import Assessment, FusionParams
from goatcash.marketdata.api import OutboxEvent, uuid7

log = logging.getLogger("goatcash.fusion.store")
ATTEMPTS = 2  # pierwsza próba + jedno ponowienie na nowym połączeniu
ASSESSMENT_UPDATED = "assessment.updated"
ASSESSMENT_UPDATED_VERSION = 2
QUANTILE_KEYS = ("q05", "q25", "q50", "q75", "q95")


def load_params() -> FusionParams | None:
    """Przypięte parametry fuzji (`config/params.json`); None przed przypięciem."""
    path = files("goatcash.fusion").joinpath("config/params.json")
    return FusionParams.loads(path.read_text("utf-8")) if path.is_file() else None


def iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat().replace("+00:00", "Z")


def payload(
    a: Assessment, *, assessment_id: UUID, quote: str, evidence_ids: Sequence[str]
) -> dict[str, Any]:
    """Ładunek `assessment.updated` v2 (`packages/contracts/events/`)."""
    q = a.quantiles
    d = a.disagreement
    return {
        "assessment_id": str(assessment_id),
        "asset": a.asset,
        "quote": quote,
        "horizon": a.horizon,
        "as_of": iso(a.as_of_ms),
        "p_up": a.p_up,
        "method": a.method,
        "source_agent": a.source_agent if a.method == "best_agent" else None,
        "quantiles": None if q is None else dict(zip(QUANTILE_KEYS, q, strict=True)),
        "regime": a.regime,
        "risk_level": a.risk.level,
        "risk_reasons": [r.code for r in a.risk.reasons],
        "messages": [{"id": m.id, "kind": m.kind, "text": m.text} for m in a.messages],
        "disagreement": None if d is None else {"n": d.n, "spread": d.spread, "js": d.js},
        "missing_agents": list(a.missing_agents),
        "evidence_ids": list(evidence_ids),
        "fusion_version": a.fusion_version,
        "rules_version": a.risk.rules_version,
        "templates_version": a.templates_version,
    }


def assessment_updated(
    body: Mapping[str, Any], *, correlation_id: UUID | None, now_ms: int
) -> OutboxEvent:
    return OutboxEvent(
        event_id=uuid7(now_ms),
        type=ASSESSMENT_UPDATED,
        schema_version=ASSESSMENT_UPDATED_VERSION,
        payload=dict(body),
        occurred_at=datetime.fromtimestamp(now_ms / 1000, UTC),
        correlation_id=correlation_id,
    )


class Reconnecting:
    """Połączenie odtwarzane po zerwaniu (audyt E9, D1): zadanie oceny ma własne połączenia
    z bazą; bez odtwarzania ich zerwanie (restart Postgresa, przerwa w sieci) zostawiałoby
    workera publikującego dowody, ale bez ocen (heartbeat zielony). Po błędzie połączenia
    (`OperationalError`, `InterfaceError`) operacja jest ponawiana raz na nowym połączeniu;
    zapis oceny jest idempotentny (klucz oceny), więc ponowienie po niepewnym commicie nie
    dubluje oceny ani zdarzenia."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self.reconnects = 0

    def run[R](self, op: Callable[[psycopg.Connection[Any]], R]) -> R:
        for attempt in range(1, ATTEMPTS + 1):
            if self._conn is None or self._conn.closed:
                self._conn = self._connect()
                self._conn.autocommit = True
            try:
                return op(self._conn)
            except (psycopg.OperationalError, psycopg.InterfaceError):
                if attempt == ATTEMPTS:
                    raise
                log.warning("połączenie z bazą zerwane: nowe połączenie i ponowienie")
                self.reconnects += 1
                try:
                    self._conn.close()
                finally:
                    self._conn = None
        raise AssertionError("nieosiągalne")


class PostgresAssessmentStore:
    """Zapis ocen (konto procesu worker: `goatcash_worker`); połączenie odtwarzane po
    zerwaniu, gdy podano `connect` (proces worker)."""

    def __init__(
        self,
        conn: psycopg.Connection[Any] | None = None,
        *,
        connect: Callable[[], psycopg.Connection[Any]] | None = None,
    ) -> None:
        if connect is not None:
            self.db = Reconnecting(connect)
        elif conn is not None:
            given = conn
            self.db = Reconnecting(lambda: given)
        else:
            raise ValueError("potrzebne połączenie albo funkcja łącząca")

    def save(  # noqa: PLR0913 (identyfikatory z workera jawnie)
        self,
        a: Assessment,
        *,
        quote: str,
        asset_ids: tuple[int, int],
        evidence_rows: Mapping[str, int],
        correlation_id: UUID | None,
        now_ms: int,
    ) -> bool:
        """Ocena i jej zdarzenie; False, gdy ocena z tym kluczem już jest (bez zmian)."""
        missing = [e for e in a.evidence_ids if e not in evidence_rows]
        if missing:
            raise ValueError(f"brak wierszy dowodów oceny: {missing}")
        assessment_id = uuid7(now_ms)
        body = payload(a, assessment_id=assessment_id, quote=quote, evidence_ids=a.evidence_ids)

        def write(conn: psycopg.Connection[Any]) -> bool:
            return self._write(conn, a, body, asset_ids, evidence_rows, correlation_id, now_ms)

        return self.db.run(write)

    def _write(  # noqa: PLR0913, PLR0917 (stan zapisu jawnie)
        self,
        conn: psycopg.Connection[Any],
        a: Assessment,
        body: Mapping[str, Any],
        asset_ids: tuple[int, int],
        evidence_rows: Mapping[str, int],
        correlation_id: UUID | None,
        now_ms: int,
    ) -> bool:
        with conn.transaction():
            row = conn.execute(
                "INSERT INTO assessments (public_id, asset_id, quote_asset_id, horizon, as_of, "
                "p_up, quantiles, regime, evidence_ids, fusion_version, method, source_agent, "
                "risk_level, risk_reasons, messages, disagreement, missing_agents, rules_version, "
                "templates_version) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "%s, %s, %s, %s, %s, %s) ON CONFLICT (asset_id, quote_asset_id, horizon, as_of, "
                "fusion_version) DO NOTHING RETURNING assessment_id",
                (
                    UUID(str(body["assessment_id"])),
                    asset_ids[0],
                    asset_ids[1],
                    a.horizon,
                    datetime.fromtimestamp(a.as_of_ms / 1000, UTC),
                    a.p_up,
                    None if body["quantiles"] is None else json.dumps(body["quantiles"]),
                    a.regime,
                    [evidence_rows[e] for e in a.evidence_ids],
                    a.fusion_version,
                    a.method,
                    body["source_agent"],
                    a.risk.level,
                    json.dumps(
                        [
                            {
                                "code": r.code,
                                "severity": r.severity,
                                "input": r.input,
                                "value": r.value,
                                "threshold": r.threshold,
                            }
                            for r in a.risk.reasons
                        ]
                    ),
                    json.dumps(body["messages"], ensure_ascii=False),
                    None if body["disagreement"] is None else json.dumps(body["disagreement"]),
                    list(a.missing_agents),
                    a.risk.rules_version,
                    a.templates_version,
                ),
            ).fetchone()
            if row is None:
                return False
            event = assessment_updated(body, correlation_id=correlation_id, now_ms=now_ms)
            conn.execute(
                "INSERT INTO event_outbox (event_id, type, schema_version, payload, occurred_at, "
                "correlation_id) VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    event.event_id,
                    event.type,
                    event.schema_version,
                    json.dumps(dict(event.payload), ensure_ascii=False),
                    event.occurred_at,
                    event.correlation_id,
                ),
            )
        return True


# ---------------------------------------------------------------- odczyt (api)


@dataclass(frozen=True, slots=True)
class StoredAssessment:
    """Ocena odczytana z bazy, w postaci ładunku v2 (`payload`) i czasu zapisu."""

    body: Mapping[str, Any]
    risk_reasons: Sequence[Mapping[str, Any]] = field(default_factory=list[Mapping[str, Any]])


class AssessmentReader(Protocol):
    def latest(self, asset: str, horizon: str) -> StoredAssessment | None: ...

    def latest_all(self, horizon: str) -> dict[str, StoredAssessment]: ...


class InMemoryAssessmentReader:
    """Czytnik ocen w pamięci (testy, Schemathesis bez bazy): ostatnia ocena aktywa."""

    def __init__(self, items: Sequence[StoredAssessment] = ()) -> None:
        self._items = list(items)

    def latest(self, asset: str, horizon: str) -> StoredAssessment | None:
        found = [
            s for s in self._items if s.body["asset"] == asset and s.body["horizon"] == horizon
        ]
        return max(found, key=lambda s: str(s.body["as_of"])) if found else None

    def latest_all(self, horizon: str) -> dict[str, StoredAssessment]:
        out: dict[str, StoredAssessment] = {}
        for asset in sorted({str(s.body["asset"]) for s in self._items}):
            found = self.latest(asset, horizon)
            if found is not None:
                out[asset] = found
        return out


_SELECT: LiteralString = """
SELECT DISTINCT ON (b.symbol, a.horizon)
    a.public_id, b.symbol, q.symbol, a.horizon, a.as_of, a.p_up, a.method, a.source_agent,
    a.quantiles, a.regime, a.risk_level, a.risk_reasons, a.messages, a.disagreement,
    a.missing_agents, a.fusion_version, a.rules_version, a.templates_version,
    ARRAY(SELECT e.public_id FROM unnest(a.evidence_ids) WITH ORDINALITY AS u(id, n)
          JOIN evidence e ON e.evidence_id = u.id ORDER BY u.n)
FROM assessments a
JOIN assets b ON b.asset_id = a.asset_id
JOIN assets q ON q.asset_id = a.quote_asset_id
WHERE a.horizon = %(horizon)s AND (%(asset)s::text IS NULL OR b.symbol = %(asset)s)
  -- ocena z przyszłym as_of (błąd albo przejęty worker) nie zasłania prawdziwych ocen
  -- (recenzja E9, U1); worker i tak odrzuca zdarzenia z as_of w przyszłości (5 min)
  AND a.as_of <= now() + interval '5 minutes'
ORDER BY b.symbol, a.horizon, a.as_of DESC, a.assessment_id DESC
"""


def parse_row(r: Sequence[Any]) -> StoredAssessment | None:
    """Wiersz bazy jako ocena; wiersz o złej strukturze jest pomijany z wpisem w logu
    (jeden zły wiersz nie wywraca przeglądu rynku; recenzja E9, U3)."""
    try:
        return row_to_stored(r)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        log.error("ocena %s: zła struktura wiersza (%s), pominięta", r[0], type(exc).__name__)
        return None


def row_to_stored(r: Sequence[Any]) -> StoredAssessment:
    reasons = cast(list[dict[str, Any]], r[11])
    body: dict[str, Any] = {
        "assessment_id": str(r[0]),
        "asset": str(r[1]),
        "quote": str(r[2]),
        "horizon": str(r[3]),
        "as_of": cast(datetime, r[4]).astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "p_up": None if r[5] is None else float(r[5]),
        "method": str(r[6]),
        "source_agent": None if r[7] is None else str(r[7]),
        "quantiles": None if r[8] is None else {k: float(r[8][k]) for k in QUANTILE_KEYS},
        "regime": None if r[9] is None else str(r[9]),
        "risk_level": str(r[10]),
        "risk_reasons": [str(x["code"]) for x in reasons],
        "messages": cast(list[dict[str, Any]], r[12]),
        "disagreement": cast(dict[str, Any] | None, r[13]),
        "missing_agents": [str(x) for x in cast(list[str], r[14])],
        "fusion_version": str(r[15]),
        "rules_version": int(r[16]),
        "templates_version": int(r[17]),
        "evidence_ids": [str(x) for x in cast(list[UUID], r[18])],
    }
    return StoredAssessment(body, reasons)


STATEMENT_TIMEOUT_MS = 5000  # jak czytniki rynku (E6) i analizy (E7)


class PostgresAssessmentReader:
    """Odczyt ocen dla API (konto `goatcash_api`, sesja tylko do odczytu); jedno połączenie
    współdzielone przez wątki, odtwarzane po zerwaniu (jak czytnik rynku E6).

    Limit czasu zapytania 5 s jak w czytnikach E6 i E7 (pomiar właściciela 04.12.2026: na
    początku pełnej godziny baza na staging odpowiada wolno, a bez limitu odczyt ocen wisiał
    i zatrzymywał przegląd rynku). Przekroczenie limitu (`QueryCanceled`) nie jest ponawiane:
    przegląd wychodzi bez ocen, `/assessment` daje 503."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()

    @classmethod
    def from_url(cls, url: str) -> PostgresAssessmentReader:
        dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)

        def connect() -> psycopg.Connection[Any]:
            return psycopg.connect(
                dsn,
                autocommit=True,
                options="-c default_transaction_read_only=on"
                f" -c statement_timeout={STATEMENT_TIMEOUT_MS}",
            )

        return cls(connect)

    def _rows(self, params: dict[str, object]) -> list[tuple[Any, ...]]:
        with self._lock:
            for attempt in range(1, ATTEMPTS + 1):
                try:
                    if self._conn is None or self._conn.closed:
                        self._conn = self._connect()
                    return self._conn.execute(_SELECT, params).fetchall()
                except psycopg.errors.QueryCanceled:
                    raise  # limit czasu: bez ponowienia (drugie czekanie tylko wydłuża odpowiedź)
                except psycopg.OperationalError:
                    self._conn = None
                    if attempt == 2:  # noqa: PLR2004
                        raise
        raise RuntimeError("nieosiągalne")  # pragma: no cover

    def latest(self, asset: str, horizon: str) -> StoredAssessment | None:
        rows = self._rows({"asset": asset, "horizon": horizon})
        return parse_row(rows[0]) if rows else None

    def latest_all(self, horizon: str) -> dict[str, StoredAssessment]:
        out: dict[str, StoredAssessment] = {}
        for r in self._rows({"asset": None, "horizon": horizon}):
            stored = parse_row(r)
            if stored is not None:
                out[str(r[1])] = stored
        return out

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
