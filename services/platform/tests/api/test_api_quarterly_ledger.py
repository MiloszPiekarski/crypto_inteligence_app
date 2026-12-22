"""Dziennik kontraktów z datą wygaśnięcia (S26b; audyt 19.12.2026, F2).

- zadanie: pierwszy sygnał kontraktu zapisany raz (kolejne godziny bez nowych wpisów), bez
  sygnału bez wpisu, rozliczenie dopiero po wygaśnięciu na świecy kończącej się w chwili
  wygaśnięcia, wynik liczony niezależnie (wzór z eksperymentu S12a), `void` po 48 h bez cen;
- powiadomienia: plan tylko w 2 h od cen, wynik po rozliczeniu, idempotentnie;
- `GET /v1/signals/quarterly-ledger`: wpisy i liczniki, dziennik niedostępny = `available`
  false bez zer udających stan; atrapa e2e = wynik API.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest
from api_data import reader
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.alerts.api import InMemoryNotificationStore, enqueue_quarterly, quarterly_message
from goatcash.http_api.app import create_app
from goatcash.signals.api import (
    InMemoryQuarterlyLedger,
    InMemoryQuarterlyReader,
    InMemorySignalStore,
    LedgerEntry,
    QuarterlyLedgerJob,
    QuarterlyRow,
    load_quarterly,
    quarterly_realized,
)

H = 3_600_000
DAY = 24 * H
T0 = 1_767_225_600_000  # 2026-01-01 00:00 UTC
EXPIRY = T0 + 60 * DAY + 8 * H  # 2026-03-02 08:00 UTC, 60 dni
CFG = load_quarterly("kwartalne.json")
FIXTURES = Path(__file__).resolve().parents[4] / "apps" / "web" / "e2e" / "fixtures"


def row(ts_ms: int, spot: float, future: float, contract: str = "BTCUSDT_260302") -> QuarterlyRow:
    return QuarterlyRow("BTC", contract, EXPIRY, ts_ms, spot, future)


def job(rows: list[QuarterlyRow], store: InMemoryQuarterlyLedger) -> QuarterlyLedgerJob:
    return QuarterlyLedgerJob([CFG], InMemoryQuarterlyReader(rows), store, quote="USDT")


def test_signal_recorded_once_and_settled_after_expiry() -> None:
    # premia 3% przy 60 dniach: (0,03 − 0,0027) · 365 / 60 ≈ 16,6% rocznie > próg 5%
    entry = row(T0, 100_000.0, 103_000.0)
    exit_row = row(EXPIRY - H, 110_000.0, 110_050.0)
    store = InMemoryQuarterlyLedger([exit_row])
    j = job([entry], store)
    assert j.run(T0 + H + 10 * 60_000).recorded == 1
    assert j.run(T0 + H + 20 * 60_000).recorded == 0  # ten sam kontrakt: jeden wpis
    assert j.run(EXPIRY - 1).settled == 0  # przed wygaśnięciem bez rozliczenia
    r = j.run(EXPIRY + H)
    assert (r.settled, r.voided) == (1, 0)
    e = store.items[0]
    # (S_wyj − S_wej + F_wej − F_wyj) / S_wej − koszty = (10 000 + 103 000 − 110 050) / 100 000
    # − 0,0027 = 0,0295 − 0,0027 = 0,0268
    assert e.status == "settled"
    assert e.realized == pytest.approx(0.0268)
    assert e.realized == pytest.approx(quarterly_realized(e, 110_000.0, 110_050.0))
    assert e.locked == pytest.approx(0.03 - CFG.cost)


def test_no_signal_below_threshold_and_void_without_prices() -> None:
    store = InMemoryQuarterlyLedger()
    assert job([row(T0, 100_000.0, 100_100.0)], store).run(T0 + H + 60_000).recorded == 0
    j = job([row(T0, 100_000.0, 103_000.0)], store)
    j.run(T0 + H + 60_000)
    assert j.run(EXPIRY + 47 * H).voided == 0  # do 48 h czekamy na ceny
    assert j.run(EXPIRY + 48 * H).voided == 1
    assert store.items[0].status == "void"
    assert store.items[0].realized is None


def test_stale_prices_give_no_entry() -> None:
    store = InMemoryQuarterlyLedger()
    # świeca zamknięta 3 h temu: poza oknem świeżości (2 h), plan nie powstaje
    assert job([row(T0, 100_000.0, 103_000.0)], store).run(T0 + 4 * H).recorded == 0


def _entry(**kw: Any) -> LedgerEntry:
    base = LedgerEntry(
        exchange="binance", contract="BTCUSDT_260302", base="BTC", contract_type="linear",
        expiry_ms=EXPIRY, as_of_ms=T0 + H, spot=100_000.0, future=103_000.0, days=60.0,
        locked=0.0273, annual=0.1661, cost=CFG.cost, entry_id=1, created_ms=T0 + H + 600_000,
    )  # fmt: skip
    return replace(base, **kw)


def test_notifications_plan_only_while_fresh_and_result_once() -> None:
    store = InMemoryNotificationStore()
    open_e = _entry()
    assert enqueue_quarterly(store, [open_e], T0 + H) == 1
    assert enqueue_quarterly(store, [open_e], T0 + H) == 0  # idempotentnie
    body = quarterly_message(open_e)
    assert "KUP BTC na spot i SPRZEDAJ kontrakt BTCUSDT_260302" in body
    assert "+2,7%" in body
    assert "+16,6%" in body
    assert "To nie jest porada inwestycyjna." in body
    done = replace(open_e, status="settled", realized=0.0268, settled_ms=EXPIRY + H)
    assert enqueue_quarterly(store, [done], EXPIRY + H) == 1
    assert "wynik +2,7% po kosztach" in quarterly_message(done)
    inverse = _entry(exchange="deribit", contract="BTC-27MAR26", contract_type="inverse")
    assert "kontrakt odwrotny, rozliczany w BTC" in quarterly_message(inverse)


class Ledger(InMemorySignalStore):
    def __init__(self, entries: list[LedgerEntry] | None) -> None:
        super().__init__()
        self.quarterly = entries or []
        self.down = entries is None

    def quarterly_entries(self, limit: int) -> list[Any]:
        if self.down:
            raise RuntimeError("baza niedostępna")
        return super().quarterly_entries(limit)


def _get(entries: list[LedgerEntry] | None) -> Any:
    app = create_app(reader(), signal_reader=cast(Any, Ledger(entries)))
    r = cast(Response, TestClient(app).get("/v1/signals/quarterly-ledger"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 200
    return r.json()


ENTRIES = [
    _entry(),
    _entry(
        entry_id=2, contract="ETHUSDT_251226", base="ETH", as_of_ms=T0 - 40 * DAY,
        created_ms=T0 - 40 * DAY + 600_000, expiry_ms=T0 - 5 * DAY, spot=3000.0, future=3060.0,
        locked=0.0173, annual=0.18, status="settled", spot_exit=3100.0, future_exit=3101.0,
        realized=0.0170, settled_ms=T0 - 5 * DAY + H,
    ),
]  # fmt: skip


def test_endpoint_lists_entries_and_counts() -> None:
    body = _get(ENTRIES)
    assert body["available"] is True
    assert [e["contract"] for e in body["entries"]] == ["BTCUSDT_260302", "ETHUSDT_251226"]
    assert (body["settled"], body["positive"], body["void"]) == (1, 1, 0)
    assert body["entries"][0]["recorded_at"] == datetime.fromtimestamp(
        (T0 + H + 600_000) / 1000, UTC
    ).isoformat().replace("+00:00", "Z")
    assert body["disclaimer"]


def test_endpoint_without_ledger_is_unavailable_not_zero() -> None:
    body = _get(None)
    assert body["available"] is False
    assert body["entries"] == []


@pytest.mark.parametrize(
    ("name", "entries"), [("quarterly-ledger", ENTRIES), ("quarterly-ledger-brak", [])]
)
def test_e2e_fixture_is_api_output(name: str, entries: list[LedgerEntry]) -> None:
    want = _get(entries)
    path = FIXTURES / f"{name}.json"
    assert json.loads(path.read_text("utf-8")) == want
