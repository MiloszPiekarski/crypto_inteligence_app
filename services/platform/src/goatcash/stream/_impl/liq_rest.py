"""Pełne likwidacje OKX z REST (krok M1: „sprawdzić, czy kanał likwidacji nie jest próbkowany”).

Pomiar 19.12.2026 (22:40–23:04 UTC, 5 par): REST `/api/v5/public/liquidation-orders` pokazał
5 likwidacji, kanał WebSocket `liquidation-orders` 3. Zabrakło dokładnie tych, które przyszły
w ciągu sekundy po poprzedniej na tym samym kontrakcie (+0,43 s i +16 ms): kanał jest
próbkowany do jednej likwidacji na sekundę na kontrakt (decyzja M29), więc w kaskadach, które
są dla Mózgu AI najważniejsze, ginie część zdarzeń. Ten moduł co minutę pyta REST o ostatnie
100 likwidacji kontraktu wieczystego każdej pary (stan `filled`) i każdą nową zapisuje do
archiwum surowego (`liqrest/<dzień>/…`, `url` = adres REST, `raw` = jeden wiersz `details`
z `instId`), z czasem otrzymania. Bybit ma od 02.2025 kanał wszystkich likwidacji, więc nie
wymaga uzupełniania.

Powtórki po restarcie procesu (pamięć widzianych kluczy znika) są możliwe; klucz zdarzenia
(`instId`, `ts`, `bkPx`, `sz`, `side`) pozwala je usunąć przy odczycie.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections import OrderedDict
from collections.abc import Callable, Coroutine, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from goatcash.stream._impl.archive import RawArchive

LOG = logging.getLogger("goatcash.stream.history")

OKX_LIQ_URL = "https://www.okx.com/api/v5/public/liquidation-orders"
ARCHIVE_KEY = "liqrest"
SEEN_LIMIT = 20_000

FetchJson = Callable[[str, dict[str, str]], Coroutine[Any, Any, dict[str, Any]]]
LiqKey = tuple[str, str, str, str, str]


def liq_key(inst_id: str, detail: dict[str, Any]) -> LiqKey:
    return (
        inst_id,
        str(detail.get("ts")),
        str(detail.get("bkPx")),
        str(detail.get("sz")),
        str(detail.get("side")),
    )


@dataclass(slots=True)
class LiqRestCollector:
    archive: RawArchive
    symbols: Sequence[str]  # pary, np. BTC-USDT (kontrakt wieczysty liniowy)
    seen: OrderedDict[LiqKey, None] = field(default_factory=OrderedDict[LiqKey, None])
    new_items: int = 0
    errors: int = 0

    async def poll(self, fetch: FetchJson, now_ms: Callable[[], int]) -> int:
        """Jeden cykl: nowe likwidacje par do archiwum; błąd jednej pary nie zatrzymuje innych."""
        added = 0
        for symbol in self.symbols:
            params = {"instType": "SWAP", "uly": symbol, "state": "filled", "limit": "100"}
            try:
                body = await fetch(OKX_LIQ_URL, params)
                if str(body.get("code")) != "0":
                    raise ValueError(f"kod {body.get('code')} {body.get('msg')}")
                received = now_ms()
                for block in cast(list[dict[str, Any]], body.get("data") or []):
                    inst = str(block.get("instId") or "")
                    for detail in cast(list[dict[str, Any]], block.get("details") or []):
                        key = liq_key(inst, detail)
                        if key in self.seen:
                            continue
                        self.seen[key] = None
                        raw = json.dumps({"instId": inst, **detail}, sort_keys=True)
                        self.archive.add(ARCHIVE_KEY, OKX_LIQ_URL, received, raw)
                        added += 1
            except Exception as exc:
                self.errors += 1
                LOG.warning("likwidacje REST: %s: %r", symbol, exc)
        while len(self.seen) > SEEN_LIMIT:
            self.seen.popitem(last=False)
        self.archive.flush(now_ms(), force=True)
        self.new_items += added
        return added


async def keep_liq_rest(
    collector: LiqRestCollector,
    fetch: FetchJson,
    *,
    stop: asyncio.Event,
    now_ms: Callable[[], int],
    interval_s: float = 60.0,
) -> None:
    """Cykle co `interval_s` do `stop`; podsumowanie co cykl w logu."""
    while not stop.is_set():
        added = await collector.poll(fetch, now_ms)
        LOG.info(
            json.dumps(
                {
                    "event": "liq_rest_poll",
                    "ts_ms": now_ms(),
                    "new": added,
                    "total": collector.new_items,
                    "errors": collector.errors,
                }
            )
        )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
