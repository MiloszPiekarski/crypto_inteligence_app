"""Odporność na awarie sieci (E4-12): prawdziwy klient ccxt OKX przez proxy TCP z awariami.

Karta E4 („Odporność”: zerwanie połączenia, odpowiedź 429, przerwa sieci 10 min; wynik
poprawny: wznowienie bez utraty danych, luki uzupełnione) wskazuje Toxiproxy. Obrazu Toxiproxy
nie da się pobrać w sesji asystenta (sieć sesji blokuje serwer obrazów GHCR), więc ten sam
scenariusz robi proxy TCP w teście (decyzja asystenta, zapis w `docs/produkt/stan/03.md`):
między klientem ccxt (prawdziwy HTTP, gniazda, limity czasu) a lokalną atrapą API OKX
(instrumenty z kasety, świece z serii testowej). Tryby proxy:

- `reset`: połączenie zamykane od razu (zerwanie, `ECONNRESET`);
- `blackhole`: połączenie przyjęte, brak odpowiedzi (limit czasu klienta);
- przerwa 10 min na zegarze testu: przez 600 s każde połączenie zerwane, ponowienia wyczerpane,
  para wraca w kolejnym cyklu od punktu kontrolnego.

Wynik: stan magazynu po awariach = stan bez awarii (świece, ceny referencyjne, oznaczenia).
"""

from __future__ import annotations

import contextlib
import json
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar, cast
from urllib.parse import parse_qs, urlparse

import ccxt  # pyright: ignore[reportMissingTypeStubs]
import pytest
from md_helpers import FIXTURES, FakeSource, gbm_series, mirror

from goatcash.marketdata._impl.sources import OkxSource, RetryPolicy
from goatcash.marketdata._impl.store import BACKFILL_JOB
from goatcash.marketdata.api import HOUR_MS, InMemoryStore, SourceUnavailableError

H = HOUR_MS
START = 1_672_531_200_000  # 2023-01-01
HOURS = 600
NOW = START + HOURS * H + 10 * 60_000


def okx_rows() -> list[list[str]]:
    return [
        [str(c.ts_ms), str(c.open), str(c.high), str(c.low), str(c.close), str(c.volume),
         "0", "0", "1"]
        for c in gbm_series(HOURS, seed=21, t0=START, exchange="okx")
    ]  # fmt: skip


class FakeOkx(BaseHTTPRequestHandler):
    """Atrapa API OKX: instrumenty z kasety, `history-candles` z serii (okno `after`)."""

    rows: ClassVar[list[list[str]]] = []
    instruments: ClassVar[str] = ""

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path.endswith("/public/instruments"):
            body = self.instruments
        elif url.path.endswith("/market/history-candles"):
            q = parse_qs(url.query)
            after, limit = int(q["after"][0]), int(q["limit"][0])
            older = [r for r in self.rows if int(r[0]) < after][-limit:]
            body = json.dumps({"code": "0", "msg": "", "data": older[::-1]})
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@dataclass
class FaultProxy:
    """Proxy TCP: przekazuje bajty do atrapy albo psuje połączenie według trybu."""

    target: int
    mode: str = "pass"  # pass | reset | blackhole
    faulty_left: int = 0  # ile kolejnych połączeń zepsuć (potem `pass`)
    down_until: float = 0.0  # przerwa sieci: do tej chwili zegara testu każde zerwane
    clock: list[float] = field(default_factory=lambda: [0.0])
    connections: int = 0
    sock: socket.socket = field(default_factory=socket.socket)

    def start(self) -> int:
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(64)
        threading.Thread(target=self._accept, daemon=True).start()
        return int(self.sock.getsockname()[1])

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self.sock.accept()
            except OSError:
                return
            self.connections += 1
            mode = self.mode if self.faulty_left > 0 else "pass"
            if self.clock[0] < self.down_until:
                mode = "reset"
            elif self.faulty_left > 0:
                self.faulty_left -= 1
            threading.Thread(target=self._handle, args=(client, mode), daemon=True).start()

    def _handle(self, client: socket.socket, mode: str) -> None:
        if mode == "reset":
            client.setsockopt(
                socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00"
            )
            client.close()  # RST zamiast odpowiedzi
            return
        if mode == "blackhole":
            time.sleep(3)  # dłużej niż limit czasu klienta
            client.close()
            return
        upstream = socket.create_connection(("127.0.0.1", self.target))

        def pump(src: socket.socket, dst: socket.socket) -> None:
            try:
                while data := src.recv(65536):
                    dst.sendall(data)
            except OSError:
                pass
            finally:
                for s in (src, dst):
                    with contextlib.suppress(OSError):
                        s.shutdown(socket.SHUT_RDWR)

        threading.Thread(target=pump, args=(upstream, client), daemon=True).start()
        pump(client, upstream)


@pytest.fixture(scope="module")
def okx_server() -> Iterator[int]:
    FakeOkx.rows = okx_rows()
    cassette = json.loads((FIXTURES / "okx" / "instruments.json").read_text(encoding="utf-8"))
    FakeOkx.instruments = str(cassette["interactions"][0]["body"])
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOkx)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield int(server.server_address[1])
    server.shutdown()


def okx_via(proxy_port: int, clock: list[float]) -> OkxSource:
    client = ccxt.okx({"enableRateLimit": False, "timeout": 1000,
                       "options": {"fetchMarkets": {"types": ["spot"]}}})  # fmt: skip
    urls = cast(dict[str, Any], client.urls)  # pyright: ignore[reportUnknownMemberType]
    api = cast(dict[str, Any], urls["api"])
    api["rest"] = f"http://127.0.0.1:{proxy_port}"

    def sleep(seconds: float) -> None:  # ponowienia na zegarze testu (bez czekania naprawdę)
        clock[0] += seconds

    return OkxSource(client, retry=RetryPolicy(sleep=sleep), now_ms=lambda: NOW)


def run_backfill(store: InMemoryStore, okx: OkxSource) -> None:
    from test_resilience import ingest  # noqa: PLC0415

    bybit = mirror(gbm_series(HOURS, seed=21, t0=START, exchange="okx"), exchange="bybit", seed=22)
    ing = ingest(store, okx, FakeSource("bybit", bybit), 100)
    ing.universe = replace(ing.universe, start_ms=START)
    ing.now_ms = lambda: NOW
    ing.backfill_pair("BTC-USDT")


def snapshot(store: InMemoryStore) -> tuple[Any, ...]:
    return (set(store.candles), store.refs, store.flagged)


@pytest.fixture(scope="module")
def reference(okx_server: int) -> tuple[Any, ...]:
    clock = [0.0]
    proxy = FaultProxy(okx_server, clock=clock)
    store = InMemoryStore()
    run_backfill(store, okx_via(proxy.start(), clock))
    assert len([k for k in store.candles if k[0] == "okx"]) == HOURS
    return snapshot(store)


@pytest.mark.parametrize("mode", ["reset", "blackhole"])
def test_connection_faults_are_retried_without_data_loss(
    okx_server: int, reference: tuple[Any, ...], mode: str
) -> None:
    """Zerwane i zawieszone połączenia (3 z rzędu): ponowienia, stan jak bez awarii."""
    clock = [0.0]
    proxy = FaultProxy(okx_server, mode=mode, faulty_left=3, clock=clock)
    store = InMemoryStore()
    run_backfill(store, okx_via(proxy.start(), clock))
    assert proxy.faulty_left == 0
    assert clock[0] > 0  # były ponowienia z odstępem
    assert snapshot(store) == reference


def test_ten_minute_outage_then_resume_from_checkpoint(
    okx_server: int, reference: tuple[Any, ...]
) -> None:
    """Przerwa sieci 10 min: ponowienia wyczerpane w trakcie przerwy (OKX niedostępny, para
    idzie dalej z Bybit), po przerwie kolejny cykl uzupełnia luki OKX; stan jak bez awarii."""
    from test_resilience import ingest  # noqa: PLC0415

    clock = [0.0]
    proxy = FaultProxy(okx_server, clock=clock)
    port = proxy.start()
    okx = okx_via(port, clock)
    okx.instruments(["BTC-USDT"])  # rynki wczytane przed przerwą
    proxy.down_until = clock[0] + 600.0
    bybit = mirror(gbm_series(HOURS, seed=21, t0=START, exchange="okx"), exchange="bybit", seed=22)
    store = InMemoryStore()
    ing = ingest(store, okx, FakeSource("bybit", bybit), 100)
    ing.universe = replace(ing.universe, start_ms=START)
    ing.now_ms = lambda: NOW
    ing.backfill_pair("BTC-USDT")  # w trakcie przerwy: OKX po ponowieniach niedostępny
    assert "BTC-USDT@okx" in ing.source_failures
    # okna z przerwy bez OKX (ponowienia przesuwają zegar: późniejsze okna już po przerwie)
    assert len([k for k in store.candles if k[0] == "okx"]) < HOURS
    cp = store.checkpoint(BACKFILL_JOB, "BTC-USDT")
    assert cp is not None
    clock[0] = proxy.down_until + 1  # sieć wraca
    for _ in range(3):  # kolejne cykle: luki OKX uzupełnione (detektor luk)
        ing.repair_gaps("BTC-USDT", "okx")
    assert snapshot(store) == reference


def test_outage_longer_than_retries_raises_source_unavailable(okx_server: int) -> None:
    clock = [0.0]
    proxy = FaultProxy(okx_server, clock=clock, down_until=10_000.0)
    with pytest.raises(SourceUnavailableError):
        okx_via(proxy.start(), clock).instruments(["BTC-USDT"])
