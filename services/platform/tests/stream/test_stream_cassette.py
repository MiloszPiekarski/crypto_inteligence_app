"""Prawdziwa kaseta z serwera staging (krok M1, PR a2: testy na kasetach; bramka G20a).

`fixtures/kaseta-staging-20261217.jsonl.gz`: wycinek kasety z `stream-record.yml`
(przebieg 49947447691, 17.12.2026 01:06 UTC, 60 s, BTC-USDT, ETH-USDT i USDC-USDT; pełna
kaseta 10 860 wiadomości, SHA-256 gzip 0d14662c…4646d). Wycinek: pierwsze 300 wiadomości
każdego połączenia (ciągłość arkusza od migawki) oraz wszystkie świece, likwidacje
i komunikaty giełd. Kaseta nagrana przed przejściem OKX na port 443, więc adresy OKX z :8443
mapujemy na bieżące stałe (treść wiadomości bez zmian).
"""

from __future__ import annotations

import gzip
import logging
from pathlib import Path

import pytest

from goatcash.stream.api import Cassette, Feed, Pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "kaseta-staging-20261217.jsonl.gz"


def replay() -> tuple[Cassette, Pipeline]:
    cassette = Cassette.loads(gzip.decompress(FIXTURE.read_bytes()).decode("utf-8"))
    pairs = tuple(p for p in cassette.pairs if p != "USDC-USDT")
    pipeline = Pipeline(Feed(symbols=pairs), start_ms=cassette.messages[0].received_at_ms)
    for message in cassette.messages:
        url = message.url.replace("ws.okx.com:8443", "ws.okx.com:443")
        pipeline.handle(url, message.raw, message.received_at_ms)
    pipeline.flush(cassette.messages[-1].received_at_ms + 120_000)
    return cassette, pipeline


def test_real_cassette_parses_without_errors_and_books_stay_continuous(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger="goatcash.stream"):
        cassette, pipeline = replay()
    out = pipeline.out
    assert len(cassette.messages) > 1000
    assert dict(out.parse_errors) == {}
    assert out.exchange_errors == []
    assert dict(out.book_gaps) == {}  # ciągłość seqId/prevSeqId (OKX) i `u` (Bybit)
    assert dict(out.book_dropped) == {}
    books = {(e, s): (b, a) for e, s, _, b, a in pipeline.top_books()}
    assert set(books) == {(e, s) for e in ("okx", "bybit") for s in ("BTC-USDT", "ETH-USDT")}
    for bids, asks in books.values():
        assert len(bids) == len(asks) == 20
        assert bids[0][0] < asks[0][0]  # arkusz nie jest skrzyżowany
        assert [p for p, _ in bids] == sorted((p for p, _ in bids), reverse=True)
        assert [p for p, _ in asks] == sorted(p for p, _ in asks)
    # ta sama para na dwóch giełdach: najlepsze ceny różnią się o mniej niż 0,1%
    for symbol in ("BTC-USDT", "ETH-USDT"):
        okx_bid = books[("okx", symbol)][0][0][0]
        bybit_bid = books[("bybit", symbol)][0][0][0]
        assert abs(okx_bid - bybit_bid) / okx_bid < 0.001
    assert {(k.exchange, k.symbol) for k in out.candles} >= {
        (e, s) for e in ("okx", "bybit") for s in ("BTC-USDT", "ETH-USDT")
    }
    assert out.liquidations
    assert out.trade_minutes
    assert min(out.latencies_ms) > 0  # odbiór po czasie giełdy
    # komunikat OKX o wycofaniu portu 8443 trafia do logu
    assert any("64010" in r.getMessage() for r in caplog.records)
