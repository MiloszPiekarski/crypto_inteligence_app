"""`GET /v1/assets/{id}/volatility` (S27b, decyzja S47): stan prognozy wahań z dziennika.

- twierdzenie tylko dla pary i strony z zaliczeniem w teście, z jej wynikiem i wielkością efektu;
- abstencja, para bez zaliczenia, brak decyzji na dziś, model nieaktualny, strażnik wyłączył;
- dziennik niedostępny: 503; nieznane aktywo: 404.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from api_data import reader
from fastapi.testclient import TestClient

from goatcash.http_api.app import create_app
from goatcash.http_api.volatility import forecast
from goatcash.marketdata.api import asset_public_id
from goatcash.signals.api import LedgerRow, load_volatility

CFG = load_volatility()
DAY = CFG.fitted_until_day + 3
MADE = DAY * 86_400_000 + 5 * 60_000


class Ledger:
    def __init__(self, rows: list[LedgerRow] | None, broken: bool = False) -> None:
        self.data, self.broken = rows or [], broken

    def volatility_rows(self, since_day: int) -> list[LedgerRow]:
        if self.broken:
            raise RuntimeError("baza niedostępna")
        return [r for r in self.data if r.target_day >= since_day]


def row(asset: str, side: int | None, day: int = DAY, status: str = "open") -> LedgerRow:
    st = "abstain" if side is None else status
    return LedgerRow(1, asset, day, MADE, 0.05, -3.4, side, st)


def get(rows: list[LedgerRow] | None, asset: str = "BTC", day: int = DAY, **kw: Any) -> Any:
    now = datetime.fromtimestamp(day * 86_400 + 3_600, UTC)
    app = create_app(reader(), signal_reader=Ledger(rows, **kw), clock=lambda: now)  # type: ignore[arg-type]
    return TestClient(app).get(f"/v1/assets/{asset_public_id(asset)}/volatility")


def test_forecast_for_qualified_pair() -> None:
    r = get([row("BTC", -1)])
    assert r.status_code == 200
    b = r.json()
    assert (b["state"], b["side"]) == ("prognoza", "spokojniej")
    t = CFG.pairs["BTC"]["spokojniej"]
    assert b["test"]["n"] == t.n
    assert b["test"]["accuracy"] == t.accuracy
    assert b["effect_median_ratio"] == CFG.aggregate["spokojniej"]["effect_median_ratio"]
    assert b["range_yesterday"] == 0.05
    assert b["live"]["status"] == "testowy"
    assert "porada" in b["disclaimer"]


def test_states_without_statement() -> None:
    assert get([row("BTC", None)]).json()["state"] == "abstencja"
    # XRP nie ma zaliczenia żadnej strony w teście
    assert not any(t.shown for t in CFG.pairs["XRP"].values())
    f = forecast(CFG, "XRP", [row("XRP", 1)], DAY)  # XRP nie ma w danych testowych API
    assert (f.state, f.side, f.test) == ("para_bez_zaliczenia", None, None)
    assert get([row("BTC", -1, day=DAY - 1)]).json()["state"] == "brak_decyzji"
    stale_day = CFG.fitted_until_day + CFG.max_model_age_days + 1
    assert (
        get([row("BTC", -1, day=stale_day)], day=stale_day).json()["state"] == "model_nieaktualny"
    )


def test_guard_disables() -> None:
    rows = [row("BTC", -1)]
    for d in range(60):  # 60 dni po 6 z 10 trafień: trafność na żywo 60%
        for i in range(10):
            rows.append(LedgerRow(2, f"P{i}", CFG.test_to_day + 1 + d, MADE, 0.05, -3.0, -1,
                                  "hit" if i < 6 else "miss", 0.04))  # fmt: skip
    b = get(rows).json()
    assert b["state"] == "wylaczona"
    assert b["side"] is None
    assert b["live"]["status"] == "wyłączony"


def test_errors() -> None:
    assert get(None, broken=True).status_code == 503
    now = datetime.fromtimestamp(DAY * 86_400, UTC)
    app = create_app(reader(), signal_reader=Ledger([]), clock=lambda: now)  # type: ignore[arg-type]
    r = TestClient(app).get("/v1/assets/00000000-0000-0000-0000-000000000000/volatility")
    assert r.status_code == 404
