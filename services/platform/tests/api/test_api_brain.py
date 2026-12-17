"""Mózg AI w API: dane zbierane na żywo (krok M1, decyzja M39).

`GET /v1/brain/data-status` czyta pliki stanu procesów `stream` i `stream-history`
(wolumen tylko do odczytu). Pliki pochodzą z naszych procesów, ale tytuły i adresy newsów
z RSS są z zewnątrz, więc odpowiedź ma być bezpieczna dla zepsutych i wrogich danych:
adres newsa tylko `https`, długie teksty przycięte, zły plik to „brak danych”, nie 500.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from api_data import reader
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.http_api.app import create_app
from goatcash.http_api.brain import MAX_BYTES

NOW = datetime(2026, 12, 17, 15, 0, tzinfo=UTC)
NOW_MS = int(NOW.timestamp() * 1000)
OKX_BIZ = "wss://ws.okx.com:443/ws/v5/business"
BYBIT_SPOT = "wss://stream.bybit.com/v5/public/spot"


def write_sample(directory: Path, now_ms: int = NOW_MS) -> Path:
    """Pliki stanu jak z procesów `stream` i `stream-history` (też dla testu Schemathesis)."""
    directory.mkdir(parents=True, exist_ok=True)
    stream = {
        "version": 1,
        "ts_ms": now_ms - 30_000,
        "started_ms": now_ms - 3_600_000,
        "pairs": ["BTC-USDT", "ETH-USDT"],
        "stables": ["USDC-USDT"],
        "connections": [
            {
                "url": OKX_BIZ,
                "exchange": "okx",
                "messages_last_minute": 1400,
                "messages_total": 90_000,
                "last_message_ms": now_ms - 31_000,
            },
            {
                "url": BYBIT_SPOT,
                "exchange": "bybit",
                "messages_last_minute": 18_000,
                "messages_total": 1_000_000,
                "last_message_ms": now_ms - 30_500,
            },
            {"url": "wss://inny", "exchange": "okx", "messages_last_minute": 5},
        ],
        "latency_p50_ms": 120,
        "latency_p99_ms": 170,
        "process_cpu_pct": 16.5,
        "host_cpu_pct": 35.0,
        "markets": [
            {
                "exchange": "okx",
                "symbol": "BTC-USDT",
                "close": 45_000.5,
                "candle_ts_ms": now_ms - 120_000,
                "open": 44_990.0,
                "mid": 45_001.0,
                "spread_bps": 0.02,
                "funding_rate": 0.0001,
                "open_interest": 12_345.0,
            },
            {"exchange": "kraken", "symbol": "BTC-USDT", "close": 1.0},
        ],
        "liquidations_total": {"okx": 3, "bybit": 7},
        "liquidations_recent": [
            {
                "exchange": "bybit",
                "symbol": "ETH-USDT",
                "liquidated": "long",
                "price": 1440.5,
                "size": 2.5,
                "size_unit": "base",
                "ts_ms": now_ms - 50_000,
            },
            {"exchange": "bybit", "symbol": "X", "liquidated": "obie", "price": 1, "size": 1},
        ],
    }
    news = {
        "version": 1,
        "ts_ms": now_ms - 100_000,
        "new_items": {"coindesk": 10, "okx-announcements": 4},
        "errors": {"coindesk": 1, "archive": 2},
        "last_ok_ms": {"coindesk": now_ms - 100_000, "okx-announcements": now_ms - 100_000},
        "recent": [
            {
                "source": "coindesk",
                "title": "Bitcoin rośnie",
                "url": "https://www.coindesk.com/a",
                "published_ms": now_ms - 600_000,
                "received_at_ms": now_ms - 100_000,
            },
            {
                "source": "zly",
                "title": "<script>alert(1)</script>" + "x" * 1000,
                "url": "javascript:alert(1)",
                "published_ms": None,
                "received_at_ms": now_ms - 100_000,
            },
            {"source": "pusty", "title": "", "received_at_ms": now_ms},
        ],
    }
    (directory / "stream.json").write_text(json.dumps(stream))
    (directory / "news.json").write_text(json.dumps(news))
    return directory


def _client(directory: Path | None) -> TestClient:
    return TestClient(create_app(reader(), clock=lambda: NOW, brain_status_dir=directory))


def _get(client: TestClient) -> Response:
    return cast(Response, client.get("/v1/brain/data-status"))  # pyright: ignore[reportUnknownMemberType]


def test_status_from_files_is_validated_and_safe(tmp_path: Path) -> None:
    r = _get(_client(write_sample(tmp_path)))
    assert r.status_code == 200
    body = cast(dict[str, Any], r.json())
    assert body["available"] is True
    assert body["fresh"] is True
    assert body["pairs"] == ["BTC-USDT", "ETH-USDT"]
    # nieznane połączenie i giełda odrzucone, opis kanału z listy API (nie z pliku)
    assert [(c["exchange"], c["messages_last_minute"]) for c in body["connections"]] == [
        ("okx", 1400),
        ("bybit", 18_000),
    ]
    assert body["connections"][0]["channel"] == "świece 1 min, transakcje"
    assert [m["exchange"] for m in body["markets"]] == ["okx"]
    assert body["markets"][0]["close"] == 45_000.5
    assert body["liquidations_total"] == {"okx": 3, "bybit": 7}
    assert len(body["liquidations_recent"]) == 1  # zła strona likwidacji odrzucona
    news = body["news_recent"]
    assert [n["source"] for n in news] == ["coindesk", "zly"]  # pusty tytuł odrzucony
    assert news[0]["url"] == "https://www.coindesk.com/a"
    assert news[1]["url"] is None  # tylko https
    assert len(news[1]["title"]) == 300
    assert {s["source"] for s in body["news_sources"]} == {"coindesk", "okx-announcements"}
    assert body["news_fresh"] is True
    assert "porad" in body["disclaimer"]


def test_stale_status_is_marked_not_fresh(tmp_path: Path) -> None:
    write_sample(tmp_path, now_ms=NOW_MS - 10 * 60_000)
    body = cast(dict[str, Any], _get(_client(tmp_path)).json())
    assert body["available"] is True
    assert body["fresh"] is False


def test_missing_broken_or_huge_files_mean_no_data_not_500(tmp_path: Path) -> None:
    body = cast(dict[str, Any], _get(_client(tmp_path)).json())
    assert body["available"] is False
    assert body["news_available"] is False
    assert body["connections"] == []
    (tmp_path / "stream.json").write_text("{zepsuty")
    (tmp_path / "news.json").write_bytes(b"[" + b"1," * MAX_BYTES + b"1]")
    r = _get(_client(tmp_path))
    assert r.status_code == 200
    assert cast(dict[str, Any], r.json())["available"] is False
    (tmp_path / "stream.json").write_text(json.dumps({"ts_ms": "wczoraj", "connections": "x"}))
    assert cast(dict[str, Any], _get(_client(tmp_path)).json())["available"] is False


def test_without_configured_directory_is_503() -> None:
    r = _get(_client(None))
    assert r.status_code == 503


def test_fifo_symlink_and_deep_json_do_not_hang_or_500(tmp_path: Path) -> None:
    """Recenzja M39, uwagi 1 i 3: FIFO podstawione przez przejęty proces nie zawiesza api,
    dowiązanie do innego pliku nie jest czytane, bardzo głęboki JSON to „brak danych”."""
    secret = tmp_path / "inny.json"
    secret.write_text(json.dumps({"ts_ms": NOW_MS, "pairs": ["TAJNE"]}))
    os.mkfifo(tmp_path / "stream.json")
    (tmp_path / "news.json").symlink_to(secret)
    body = cast(dict[str, Any], _get(_client(tmp_path)).json())
    assert body["available"] is False
    assert body["news_available"] is False
    (tmp_path / "stream.json").unlink()
    (tmp_path / "stream.json").write_text("[" * 200_000)
    r = _get(_client(tmp_path))
    assert r.status_code == 200
    assert cast(dict[str, Any], r.json())["available"] is False


def test_long_news_url_is_dropped_not_truncated(tmp_path: Path) -> None:
    write_sample(tmp_path)
    news = json.loads((tmp_path / "news.json").read_text())
    news["recent"][0]["url"] = "https://a/" + "x" * 400
    (tmp_path / "news.json").write_text(json.dumps(news))
    body = cast(dict[str, Any], _get(_client(tmp_path)).json())
    assert body["news_recent"][0]["url"] is None


def test_file_names_and_channels_match_stream_module() -> None:
    from goatcash.http_api import brain  # noqa: PLC0415
    from goatcash.stream.api import NEWS_FILE, STREAM_FILE, Feed  # noqa: PLC0415

    assert (brain.STREAM_FILE, brain.NEWS_FILE) == (STREAM_FILE, NEWS_FILE)
    urls = {c.url for c in Feed(symbols=("BTC-USDT",)).connections()}
    assert set(brain.CHANNELS) == urls
