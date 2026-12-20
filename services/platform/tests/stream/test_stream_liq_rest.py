"""Pełne likwidacje OKX z REST (krok M1: kanał WebSocket jest próbkowany; pomiar 19.12.2026).

Kaseta: prawdziwa sytuacja z 19.12.2026 22:45–22:50 UTC, odtworzona w formacie odpowiedzi
OKX: dwie likwidacje ETH w 0,43 s i trzy DOGE (dwie w 16 ms); WebSocket dał trzy z pięciu.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from goatcash.stream._impl.archive import DiskUsage, RawArchive, iter_archive
from goatcash.stream._impl.liq_rest import ARCHIVE_KEY, OKX_LIQ_URL, LiqRestCollector
from goatcash.stream._impl.report import liquidation_rest

NOW = 1_797_720_700_000
ETH = [
    {"bkPx": "1563.26", "sz": "17.74", "side": "buy", "posSide": "short", "ts": "1797720328065"},
    {"bkPx": "1563.52", "sz": "3.1", "side": "buy", "posSide": "short", "ts": "1797720328493"},
]
DOGE = [
    {"bkPx": "0.05025", "sz": "17.36", "side": "buy", "posSide": "short", "ts": "1797720614480"},
    {"bkPx": "0.05025", "sz": "3.25", "side": "buy", "posSide": "short", "ts": "1797720614496"},
    {"bkPx": "0.05027", "sz": "13.51", "side": "buy", "posSide": "short", "ts": "1797720615558"},
]


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def response(inst: str, details: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "code": "0",
        "msg": "",
        "data": [{"instId": inst, "instType": "SWAP", "details": details}],
    }


def test_collector_archives_each_liquidation_once_and_survives_pair_errors(tmp_path: Path) -> None:
    calls: list[dict[str, str]] = []

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        assert url == OKX_LIQ_URL
        calls.append(params)
        if params["uly"] == "ETH-USDT":
            return response("ETH-USDT-SWAP", ETH)
        if params["uly"] == "DOGE-USDT":
            return response("DOGE-USDT-SWAP", DOGE)
        return {"code": "50011", "msg": "Too Many Requests", "data": []}

    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    collector = LiqRestCollector(archive, ("ETH-USDT", "XRP-USDT", "DOGE-USDT"))
    assert asyncio.run(collector.poll(fetch, lambda: NOW)) == 5
    assert asyncio.run(collector.poll(fetch, lambda: NOW + 60_000)) == 0  # te same: bez zapisu
    assert collector.errors == 2  # XRP w obu cyklach, pozostałe pary zapisane
    assert {c["state"] for c in calls} == {"filled"}
    rows = [
        json.loads(raw)
        for path in sorted((tmp_path / ARCHIVE_KEY).rglob("*.jsonl.gz"))
        for _url, _rx, raw in iter_archive(path)
    ]
    assert len(rows) == 5
    assert {r["instId"] for r in rows} == {"ETH-USDT-SWAP", "DOGE-USDT-SWAP"}


def test_report_counts_liquidations_missing_from_websocket(tmp_path: Path) -> None:
    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        return (
            response("ETH-USDT-SWAP", ETH)
            if params["uly"] == "ETH-USDT"
            else response("DOGE-USDT-SWAP", DOGE)
        )

    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    asyncio.run(LiqRestCollector(archive, ("ETH-USDT", "DOGE-USDT")).poll(fetch, lambda: NOW))
    # WebSocket z pomiaru: pierwsza ETH, pierwsza i trzecia DOGE (jedna na sekundę na kontrakt)
    ws = {
        ("okx", "ETH-USDT", 1797720328065, "1563.26", "17.74"),
        ("okx", "DOGE-USDT", 1797720614480, "0.05025", "17.36"),
        ("okx", "DOGE-USDT", 1797720615558, "0.05027", "13.51"),
        ("bybit", "ETH-USDT", 1797720328493, "1563.52", "3.1"),  # inna giełda się nie liczy
    }
    result = liquidation_rest(tmp_path, ws, NOW - 3_600_000, NOW + 1)
    assert result == {"rest": 5, "ws_matched": 3, "ws_share": 0.6}
    assert liquidation_rest(tmp_path / "pusto", ws, NOW - 3_600_000, NOW) == {
        "rest": 0,
        "ws_matched": None,
        "ws_share": None,
    }
