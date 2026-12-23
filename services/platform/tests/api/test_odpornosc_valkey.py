"""Degradacja przy awarii Valkey (E15-6, bramka G15; `docs/bezpieczenstwo/degradacja.md`).

Prawdziwy Valkey (albo `redis-server`) za Toxiproxy, aplikacja API zbudowana jak w procesie
api: klienci Valkey z `valkey_from_env` (cache, limit 0,25 s) i `ratelimit_from_env`
(limity, 0,5 s), budżet LLM z klientem jak w `gateway_from_env` (0,5 s). Dla każdej awarii
sieci (odmowa połączenia, opóźnienie 3 s, połączenie wiszące bez odpowiedzi, zerwanie)
sprawdzamy wiersz „Valkey” tabeli degradacji:

- odczyt danych rynkowych: 200 bez nagłówków limitu (fail-open), szybciej niż opóźnienie
  awarii (żądanie nie wisi);
- backtest: 200 (fail-open); czat: 503 z komunikatem `LIMITS_DOWN` (fail-closed: bez
  limitu nie wołamy płatnego modelu);
- budżet LLM (`ValkeyGuard`): rezerwacja odrzucona, wyłącznik zamknięty dla wywołań;
- po usunięciu awarii: limity wracają bez restartu procesu.

Czasy z każdego scenariusza trafiają do `reports/odpornosc/valkey.json` (kolumna „Pomiar”
tabeli degradacji). Uruchomienie: `make degradation-test`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator
from typing import Any, cast

import auth_data as ad
import pytest
import redis
from api_data import analysis, assessments, backtest_data, clock, reader, signals
from fastapi.testclient import TestClient
from toxiproxy_ctl import ROOT, Proxy, ToxiproxyServer, free_port

from goatcash.http_api import auth
from goatcash.http_api.app import create_app, ratelimit_from_env, valkey_from_env
from goatcash.llm.api import ValkeyGuard

pytestmark = pytest.mark.db

VALKEY_IMAGE = (
    "valkey/valkey:9.0.8-alpine"
    "@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
)
KEYS = ad.Keys("k1")
INJECTED_S = 3.0  # opóźnienie i czas wiszenia w awarii; żądanie musi skończyć się szybciej
BUDGET_S = 2.0  # górna granica czasu odpowiedzi API przy awarii Valkey (limity 0,25 s i 0,5 s)
REPORT = ROOT / "reports" / "odpornosc" / "valkey.json"
BODY: dict[str, Any] = {
    "asset_id": str(ad.ASSETS[0]),
    "start": "2026-01-05T00:00:00Z",
    "end": "2026-01-06T00:00:00Z",
    "strategy": {"type": "buy_and_hold"},
}
MEASURED: dict[str, dict[str, Any]] = {}
# Adres klienta od Caddy (`X-GoatCash-Client-IP`): bez niego odczyt nie jest limitowany
# (zapytanie z sieci wewnętrznej, `http_api/readlimit.py`), więc test wysyła go jak produkcja.
CLIENT = {auth.CLIENT_IP_HEADER: "203.0.113.70"}


@pytest.fixture(scope="module")
def upstream() -> Iterator[str]:
    """Adres prawdziwego Valkey: zmienna, lokalna binarka albo kontener (CI)."""
    if url := os.environ.get("GOATCASH_TEST_VALKEY_ADDR"):
        yield url
        return
    exe = shutil.which("valkey-server") or shutil.which("redis-server")
    if exe:
        port = free_port()
        proc = subprocess.Popen(  # noqa: S603 (binarka z PATH, stałe argumenty)
            [exe, "--port", str(port), "--save", "", "--appendonly", "no"],
            stdout=subprocess.DEVNULL,
        )
        client = redis.Redis(port=port)
        for _ in range(100):
            try:
                client.ping()  # pyright: ignore[reportUnknownMemberType]
                break
            except redis.RedisError:
                time.sleep(0.05)
        yield f"127.0.0.1:{port}"
        proc.terminate()
        proc.wait(timeout=5)
        return
    from testcontainers.community.redis import RedisContainer  # noqa: PLC0415

    with RedisContainer(VALKEY_IMAGE) as c:
        yield f"{c.get_container_host_ip()}:{c.get_exposed_port(6379)}"


@pytest.fixture(scope="module")
def proxy(upstream: str) -> Iterator[Proxy]:
    server = ToxiproxyServer()
    try:
        yield server.proxy("valkey", upstream)
    finally:
        server.close()


@pytest.fixture
def api(proxy: Proxy, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    proxy.clear()
    url = f"redis://127.0.0.1:{proxy.port}/0"
    redis.Redis.from_url(url).flushdb()  # pyright: ignore[reportUnknownMemberType]
    monkeypatch.setenv("GOATCASH_VALKEY_URL", url)
    app = create_app(
        reader(),
        analysis_reader=analysis(),
        assessment_reader=assessments(),
        backtest_data=backtest_data(),
        signal_reader=signals(),
        clock=clock,
        valkey=valkey_from_env(),
        verifier=ad.verifier(ad.JwksSource([KEYS])),
        accounts=ad.store(),
        ratelimit=ratelimit_from_env(),
    )
    with TestClient(app) as client:
        yield client
    proxy.clear()


def guard(proxy: Proxy) -> ValkeyGuard:
    """Budżet LLM z klientem dokładnie jak w procesie api (`http_api/chat.py`,
    `gateway_from_env`): `Redis.from_url` z limitami 0,5 s. Uwaga (21.12.2026): w redis-py 8
    konstruktor `Redis(...)` ma domyślne ponowienia (do 10, odstęp do 1 s), a `from_url` nie;
    pierwsza wersja tego testu używała `Redis(...)` i mierzyła 4–10 s, czego kod nie robi."""
    client = redis.Redis.from_url(  # pyright: ignore[reportUnknownMemberType]
        f"redis://127.0.0.1:{proxy.port}/0",
        decode_responses=True,
        socket_timeout=0.5,
        socket_connect_timeout=0.5,
    )
    return ValkeyGuard(client)  # pyright: ignore[reportArgumentType]


def timed(fn: Callable[[], Any]) -> tuple[Any, float]:
    start = time.monotonic()
    out = fn()
    return out, time.monotonic() - start


def chat(client: TestClient) -> Any:
    headers = ad.bearer(ad.token(KEYS, ad.ALICE)) | CLIENT
    return client.post("/v1/chat", json={"question": "Jak wygląda BTC?"}, headers=headers)


def test_healthy_baseline(api: TestClient, proxy: Proxy) -> None:
    r, t = timed(lambda: api.get("/v1/assets", headers=CLIENT))
    assert r.status_code == 200
    assert "ratelimit" in r.headers  # limit odczytu działa
    # limit czatu przechodzi; dalej brak skonfigurowanego czatu (bez modelu w teście)
    assert chat(api).json()["detail"] == "Czat nie jest skonfigurowany."
    assert guard(proxy).reserve("narrator", "2026-12-21", 10, 1_000) is True
    MEASURED["zdrowy"] = {"odczyt_s": round(t, 3)}


FAULTS: dict[str, Callable[[Proxy], None]] = {
    "odmowa_polaczenia": lambda p: p.enable(False),
    "opoznienie_3s": lambda p: p.toxic("latency", latency=int(INJECTED_S * 1000)),
    "polaczenie_wisi": lambda p: p.toxic("timeout", timeout=0),
    "zerwanie_polaczenia": lambda p: p.toxic("reset_peer", timeout=0),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_valkey_fault_matches_degradation_table(api: TestClient, proxy: Proxy, fault: str) -> None:
    FAULTS[fault](proxy)
    read, t_read = timed(lambda: api.get("/v1/assets", headers=CLIENT))
    bt, t_bt = timed(lambda: api.post("/v1/backtests", json=BODY, headers=CLIENT))
    c, t_chat = timed(lambda: chat(api))
    g = guard(proxy)
    ok, t_guard = timed(lambda: g.reserve("narrator", "2026-12-21", 10, 1_000))
    # pomiar przed asercjami: raport ma liczby także wtedy, gdy scenariusz nie przechodzi
    MEASURED[fault] = {
        "odczyt_s": round(t_read, 3),
        "backtest_s": round(t_bt, 3),
        "czat_s": round(t_chat, 3),
        "budzet_llm_s": round(t_guard, 3),
    }
    assert read.status_code == 200, read.text
    assert "ratelimit" not in read.headers  # fail-open: bez limitu, bez nagłówków
    assert bt.status_code == 200, bt.text
    assert c.status_code == 503
    assert c.json()["detail"] == auth.LIMITS_DOWN  # fail-closed: płatny model niewołany
    assert ok is False  # budżet LLM fail-closed
    assert g.allow() is False  # wyłącznik: brak wywołań modelu
    for name, t in MEASURED[fault].items():
        assert t < BUDGET_S < INJECTED_S, f"{name} {t:.2f} s"


def test_recovery_without_restart(api: TestClient, proxy: Proxy) -> None:
    proxy.enable(False)
    assert "ratelimit" not in api.get("/v1/assets", headers=CLIENT).headers
    proxy.clear()
    start = time.monotonic()
    while "ratelimit" not in api.get("/v1/assets", headers=CLIENT).headers:
        assert time.monotonic() - start < 10, "limity nie wróciły w 10 s"
        time.sleep(0.2)
    MEASURED["powrot"] = {"limity_po_s": round(time.monotonic() - start, 3)}
    assert chat(api).json()["detail"] == "Czat nie jest skonfigurowany."


def test_zz_write_report() -> None:
    """Pomiary do kolumny „Pomiar” tabeli degradacji (ostatni test modułu)."""
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(MEASURED, indent=2, ensure_ascii=False), encoding="utf-8")
    assert set(MEASURED) == {"zdrowy", "powrot", *FAULTS}, cast(object, sorted(MEASURED))
