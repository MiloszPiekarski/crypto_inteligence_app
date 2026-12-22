"""Degradacja przy awarii Postgresa (E15-6, bramka G15; `docs/bezpieczenstwo/degradacja.md`).

Prawdziwy Postgres za Toxiproxy i czytnik API `PostgresReader.from_url` (ten sam co w procesie
api: jedno połączenie, `connect_timeout` 5 s, `statement_timeout` 5 s). Wiersz „Postgres”
tabeli degradacji: przy awarii endpointy danych odpowiadają 503 RFC 9457 z `Retry-After: 30`
w czasie ograniczonym (żądanie nie wisi), `/v1/health` działa, a po usunięciu awarii dane
wracają bez restartu procesu.

Schemat minimalny (`assets`, `instruments`): test dotyczy zachowania sieci i połączenia,
nie zapytań (te sprawdza `make api-db-test` na pełnym schemacie). Baza: `GOATCASH_TEST_PG_DSN`
(np. lokalny Postgres bez Dockera) albo kontener Timescale (CI). Pomiary trafiają do
`reports/odpornosc/postgres.json`.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from toxiproxy_ctl import ROOT, Proxy, ToxiproxyServer

from goatcash.http_api.app import create_app
from goatcash.marketdata.api import PostgresReader

pytestmark = pytest.mark.db

PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
QUOTE = "USDT"
INJECTED_S = 3.0
# Górna granica odpowiedzi przy awarii: connect_timeout i statement_timeout czytnika to 5 s,
# więc żądanie ma się skończyć (200 albo 503) najpóźniej po nich, z zapasem na obsługę.
BUDGET_S = 7.0
HUNG_S = 30.0  # tyle czekamy na żądanie przy wiszącym połączeniu, zanim uznamy, że wisi
REPORT = ROOT / "reports" / "odpornosc" / "postgres.json"
MEASURED: dict[str, dict[str, Any]] = {}
SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    asset_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id uuid NOT NULL DEFAULT gen_random_uuid(),
    symbol text NOT NULL UNIQUE,
    name text NOT NULL
);
CREATE TABLE IF NOT EXISTS instruments (
    instrument_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    base_asset_id bigint NOT NULL REFERENCES assets,
    quote_asset_id bigint NOT NULL REFERENCES assets
);
"""


@pytest.fixture(scope="module")
def dsn() -> Iterator[str]:
    if found := os.environ.get("GOATCASH_TEST_PG_DSN"):
        yield found
        return
    from testcontainers.community.postgres import PostgresContainer  # noqa: PLC0415

    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="module")
def proxy(dsn: str) -> Iterator[tuple[Proxy, str]]:
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA)  # pyright: ignore[reportArgumentType]
        conn.execute("TRUNCATE instruments, assets RESTART IDENTITY CASCADE")
        conn.execute(
            "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether')"
        )
        conn.execute("INSERT INTO instruments (base_asset_id, quote_asset_id) VALUES (1, 2)")
    parts = conninfo_to_dict(dsn)
    server = ToxiproxyServer()
    try:
        p = server.proxy("postgres", f"{parts.get('host', '127.0.0.1')}:{parts.get('port', 5432)}")
        through = make_conninfo(dsn, host="127.0.0.1", port=str(p.port))
        yield p, through
    finally:
        server.close()


@pytest.fixture
def api(proxy: tuple[Proxy, str], monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Aplikacja z czytnikiem przez Toxiproxy. Bez `with TestClient` (bez `lifespan`):
    zamknięcie czytnika czeka na jego blokadę, a przy wiszącym połączeniu trzyma ją zapytanie,
    więc koniec testu też by wisiał (to właśnie ustalenie wiersza „połączenie wisi”)."""
    p, through = proxy
    p.clear()
    monkeypatch.delenv("GOATCASH_VALKEY_URL", raising=False)
    client = TestClient(create_app(PostgresReader.from_url(through, QUOTE)))
    assert client.get("/v1/assets").status_code == 200  # połączenie nawiązane przed awarią
    yield client
    p.clear()


def timed(fn: Callable[[], Any], limit_s: float = HUNG_S) -> tuple[Any, float]:
    """Wywołanie w wątku z limitem: wiszące żądanie nie zatrzymuje całego testu."""
    out: list[Any] = []
    start = time.monotonic()
    t = threading.Thread(target=lambda: out.append(fn()), daemon=True)
    t.start()
    t.join(limit_s)
    return (out[0] if out else None), time.monotonic() - start


FAULTS: dict[str, Callable[[Proxy], None]] = {
    "odmowa_polaczenia": lambda p: p.enable(False),
    "opoznienie_3s": lambda p: p.toxic("latency", latency=int(INJECTED_S * 1000)),
    "polaczenie_wisi": lambda p: p.toxic("timeout", timeout=0),
    "zerwanie_polaczenia": lambda p: p.toxic("reset_peer", timeout=0),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_postgres_fault_matches_degradation_table(
    api: TestClient, proxy: tuple[Proxy, str], fault: str
) -> None:
    p, _ = proxy
    FAULTS[fault](p)
    r, t_data = timed(lambda: api.get("/v1/assets"))
    health, t_health = timed(lambda: api.get("/v1/health"), 5)
    # drugie zapytanie o dane w trakcie awarii: czy jedno wiszące blokuje wszystkie
    second, t_second = timed(lambda: api.get("/v1/assets"), 3 if r is None else HUNG_S)
    MEASURED[fault] = {
        "dane_s": round(t_data, 3),
        "dane_kod": None if r is None else r.status_code,
        "zdrowie_s": round(t_health, 3),
        "drugie_dane_s": round(t_second, 3),
        "drugie_dane_kod": None if second is None else second.status_code,
    }
    assert health is not None
    assert health.status_code == 200
    assert t_health < 1.0, f"/v1/health {t_health:.2f} s"
    assert r is not None, f"żądanie danych wisi > {HUNG_S:.0f} s"
    assert t_data < BUDGET_S, f"dane {t_data:.2f} s"
    if fault == "opoznienie_3s":
        assert r.status_code in (200, 503)
    else:
        assert r.status_code == 503, r.text
        assert r.headers["retry-after"] == "30"
        assert r.headers["content-type"].startswith("application/problem+json")


def test_recovery_without_restart(api: TestClient, proxy: tuple[Proxy, str]) -> None:
    p, _ = proxy
    p.enable(False)
    assert api.get("/v1/assets").status_code == 503
    p.clear()
    start = time.monotonic()
    while api.get("/v1/assets").status_code != 200:
        assert time.monotonic() - start < 15, "dane nie wróciły w 15 s"
        time.sleep(0.2)
    MEASURED["powrot"] = {"dane_po_s": round(time.monotonic() - start, 3)}


def test_zz_write_report() -> None:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(MEASURED, indent=2, ensure_ascii=False), encoding="utf-8")
    assert {"powrot", *FAULTS} <= set(MEASURED), sorted(MEASURED)
