"""Strumień premier: parsowanie kasety PumpPortal, bufor 1000 bez duplikatów, ponowne łączenie
po zerwaniu (G18: „Odporność”), zapasowe źródło z logów programu pump.fun."""

from __future__ import annotations

import asyncio
import json
import random
from contextlib import asynccontextmanager
from typing import Any

import pytest
from onchain_fake import wallet

from goatcash.onchain._impl.accounts import PUMP_PROGRAM, bonding_curve_address
from goatcash.onchain._impl.creator import LaunchLog
from goatcash.onchain._impl.stream import (
    PUMPPORTAL_SUBSCRIBE,
    LaunchBuffer,
    NewToken,
    ParseError,
    logs_subscribe_message,
    parse_logs_notification,
    parse_pumpportal,
    run_pumpportal,
)


def lines() -> list[str]:
    """Wiadomości w formacie Data API PumpPortal (`subscribeNewToken`; pola jak w dokumentacji).

    Wartości są syntetyczne (adresy wyznaczone z nazw), bo sieć sesji w chmurze nie dopuszcza
    hostów Solany i PumpPortal; kaseta z prawdziwego strumienia powstaje po starcie procesu
    na serwerze (docs/produkt/stan/11.md). Kaseta jest budowana w teście, a nie trzymana
    w pliku: gitleaks (reguła generic-api-key) bierze publiczny adres w polu
    `bondingCurveKey` za klucz API, a wyjątków w skanerze nie dodajemy bez potrzeby.
    """
    rows: list[dict[str, Any]] = [{"message": "Successfully subscribed to token creation events."}]
    for i in range(5):
        mint = wallet(f"kaseta-mint{i}")
        rows.append(
            {
                "signature": "5" * 87 + str(i),
                "mint": mint,
                "traderPublicKey": wallet(f"kaseta-dev{i % 2}"),
                "txType": "create",
                "initialBuy": 1000000.5 + i,
                "solAmount": 0.5,
                "bondingCurveKey": bonding_curve_address(mint),
                "vTokensInBondingCurve": 1072000000.0,
                "vSolInBondingCurve": 30.03,
                "marketCapSol": 28.0,
                "name": f"Token {i}",
                "symbol": f"T{i}",
                "uri": "https://example.invalid/x.json",
                "pool": "pump",
            }
        )
    rows.append(
        {
            "signature": "x",
            "mint": wallet("kaseta-mint0"),
            "traderPublicKey": wallet("k"),
            "txType": "buy",
            "tokenAmount": 5,
        }
    )
    return [json.dumps(r, ensure_ascii=False) for r in rows]


def test_cassette_parses_all_creates() -> None:
    tokens = [t for raw in lines() if (t := parse_pumpportal(raw, 7)) is not None]
    assert len(tokens) == 5
    for t in tokens:
        assert t.source == "pumpportal"
        assert t.received_ms == 7
        assert t.bonding_curve == bonding_curve_address(t.mint)
        assert t.initial_buy is not None
        assert t.symbol.startswith("T")


def test_parse_rejects_bad_messages() -> None:
    with pytest.raises(ParseError):
        parse_pumpportal("{nie json", 0)
    with pytest.raises(ParseError):
        parse_pumpportal(json.dumps({"txType": "create", "mint": "zly", "traderPublicKey": "x"}), 0)
    assert parse_pumpportal(json.dumps({"message": "ok"}), 0) is None
    assert parse_pumpportal("[1,2]", 0) is None


def tok(i: int) -> NewToken:
    return NewToken(f"m{i}", "c", "s", "n", "S", None, i, "pumpportal")


def test_buffer_keeps_last_1000_without_duplicates() -> None:
    buf = LaunchBuffer()
    for i in range(1500):
        assert buf.add(tok(i))
    assert not buf.add(tok(1499))
    assert len(buf.items) == 1000
    assert buf.items[0].mint == "m500"
    assert buf.add(tok(10))  # wypadł z bufora, więc znów jest nowy
    assert buf.latest(2)[0].mint == "m10"


class FakeWs:
    def __init__(self, script: list[Any]) -> None:
        self.script = script
        self.sent: list[str] = []

    async def send(self, text: str) -> None:
        self.sent.append(text)

    async def recv(self, timeout_s: float) -> str | None:
        if not self.script:
            return None
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return str(item)


def test_reconnects_after_drop_and_deduplicates() -> None:
    msgs = lines()
    sessions = [
        FakeWs([*msgs[:3], ConnectionResetError()]),  # zerwanie w połowie
        FakeWs([*msgs[1:], "{zepsuta"]),  # powtórka po połączeniu + śmieć
    ]
    sockets: list[FakeWs] = []
    stop = asyncio.Event()
    delays: list[float] = []

    @asynccontextmanager
    async def connector(url: str):  # type: ignore[no-untyped-def]
        if not sessions:
            stop.set()
            raise OSError("koniec atrapy")
        ws = sessions.pop(0)
        sockets.append(ws)
        yield ws

    async def sleep(d: float) -> None:
        delays.append(d)

    buf, log = LaunchBuffer(), LaunchLog()
    stats = asyncio.run(
        run_pumpportal(
            connector,
            buf,
            stop,
            launch_log=log,
            clock_ms=lambda: 5,
            sleep=sleep,
            rng=random.Random(1),
        )
    )
    assert stats.launches == 5
    assert stats.duplicates == 2
    assert stats.parse_errors == 1
    assert stats.connects == 2
    assert len(delays) >= 2
    assert all(ws.sent == [PUMPPORTAL_SUBSCRIBE] for ws in sockets)
    assert sum(len(v) for v in log.by_creator.values()) == 5


def test_logs_fallback() -> None:
    sub = json.loads(logs_subscribe_message())
    assert sub["params"][0] == {"mentions": [PUMP_PROGRAM]}

    def note(logs: list[str], err: Any = None) -> str:
        return json.dumps(
            {
                "method": "logsNotification",
                "params": {"result": {"value": {"signature": "SIG", "err": err, "logs": logs}}},
            }
        )

    assert parse_logs_notification(note(["Program log: Instruction: Create"])) == "SIG"
    assert parse_logs_notification(note(["Program log: Instruction: Buy"])) is None
    assert parse_logs_notification(note(["Program log: Instruction: Create"], {"x": 1})) is None
    assert parse_logs_notification(json.dumps({"result": 5, "id": 1})) is None
