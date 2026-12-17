"""Pliki stanu zbierania danych dla panelu „Mózg AI: dane na żywo” (krok M1, decyzja M39).

Procesy `stream` i `stream-history` co minutę (newsy: po każdym cyklu) zapisują mały plik JSON
w `<archiwum>/status/` (`stream.json`, `news.json`). API czyta je z wolumenu zamontowanego tylko
do odczytu i oddaje panelowi; nie ma w nich sekretów ani danych użytkowników, tylko liczby
zbierania, ostatnie ceny, likwidacje i nagłówki newsów. Zapis przez plik tymczasowy
i `os.replace`, więc czytelnik nigdy nie widzi połowy pliku. Błąd zapisu nie zatrzymuje
zbierania (plik stanu to tylko podgląd), tylko trafia do logu.
"""

from __future__ import annotations

import json
import logging
import os
from collections import Counter, deque
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from goatcash.stream._impl.replay import Output

LOG = logging.getLogger("goatcash.stream")
STATUS_DIR = "status"
STREAM_FILE = "stream.json"
NEWS_FILE = "news.json"
VERSION = 1
RECENT_LIQUIDATIONS = 30
BookTop = tuple[str, str, int, list[tuple[Decimal, Decimal]], list[tuple[Decimal, Decimal]]]


def write_json_atomic(path: Path, payload: dict[str, Any]) -> bool:
    """Zapisz JSON atomowo; `False` (i log) przy każdym błędzie: plik stanu to tylko podgląd,
    więc nigdy nie zatrzymuje zbierania (recenzja M39, uwaga 2). JSON w ASCII: samotny surogat
    w tekście z zewnątrz nie psuje zapisu."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=True, default=str), encoding="ascii")
        os.replace(tmp, path)
    except Exception as exc:
        LOG.warning("stan: zapis %s nieudany: %s", path, exc)
        return False
    return True


def _f(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal | int | float | str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


@dataclass(slots=True)
class LiveStatus:
    """Stan do panelu z minutowych wyników potoku (ostatnie świece, likwidacje, sumy)."""

    candles: dict[tuple[str, str, str], dict[str, Any]] = field(
        default_factory=dict[tuple[str, str, str], dict[str, Any]]
    )
    liquidations: deque[dict[str, Any]] = field(
        default_factory=lambda: deque[dict[str, Any]](maxlen=RECENT_LIQUIDATIONS)
    )
    liquidations_total: Counter[str] = field(default_factory=Counter[str])
    messages_total: Counter[str] = field(default_factory=Counter[str])

    def update(self, out: Output, messages: Counter[str]) -> None:
        self.messages_total.update(messages)
        for c in out.candles:
            key = (c.exchange, c.symbol, c.market)
            known = self.candles.get(key)
            if known is None or c.ts_ms >= known["ts_ms"]:
                self.candles[key] = {
                    "ts_ms": c.ts_ms,
                    "open": float(c.open),
                    "close": float(c.close),
                    "volume": float(c.volume),
                }
        for liq in sorted(out.liquidations, key=lambda x: x.exchange_ts_ms):
            self.liquidations_total[liq.exchange] += 1
            self.liquidations.appendleft(
                {
                    "exchange": liq.exchange,
                    "symbol": liq.symbol,
                    "liquidated": liq.liquidated,
                    "price": float(liq.price),
                    "size": float(liq.size),
                    "size_unit": liq.size_unit,
                    "ts_ms": liq.exchange_ts_ms,
                }
            )

    def markets(
        self,
        tops: list[BookTop],
        derivatives: list[tuple[str, str, dict[str, object]]],
    ) -> list[dict[str, Any]]:
        """Wiersz na (giełda, para): ostatnia świeca spot, środek i spread arkusza, kontrakt."""
        rows: dict[tuple[str, str], dict[str, Any]] = {}

        def row(exchange: str, symbol: str) -> dict[str, Any]:
            return rows.setdefault(
                (exchange, symbol),
                {"exchange": exchange, "symbol": symbol},
            )

        for (exchange, symbol, market), candle in self.candles.items():
            if market == "spot":
                r = row(exchange, symbol)
                r["close"] = candle["close"]
                r["candle_ts_ms"] = candle["ts_ms"]
                r["open"] = candle["open"]
        for exchange, symbol, ts, bids, asks in tops:
            if bids and asks:
                mid = (bids[0][0] + asks[0][0]) / 2
                r = row(exchange, symbol)
                r["mid"] = float(mid)
                r["spread_bps"] = float((asks[0][0] - bids[0][0]) / mid * 10_000)
                r["book_ts_ms"] = ts
        for exchange, symbol, state in derivatives:
            r = row(exchange, symbol)
            r["funding_rate"] = _f(state.get("funding_rate"))
            r["open_interest"] = _f(state.get("open_interest"))
            r["mark_price"] = _f(state.get("mark_price"))
        return [rows[k] for k in sorted(rows)]
