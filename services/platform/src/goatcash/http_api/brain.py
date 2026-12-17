"""Mózg AI: dane zbierane na żywo (krok M1, decyzja M39).

`GET /v1/brain/data-status`: stan zbierania danych z giełd dla panelu „Mózg AI: dane na żywo”
(połączenia WebSocket, opóźnienie, ostatnie ceny i stan kontraktów, likwidacje, nagłówki
newsów). Źródło: małe pliki JSON, które procesy `stream` i `stream-history` zapisują co minutę
(newsy co 5 min) na wolumenie `streamstatus`; proces `api` ma go tylko do odczytu
(`GOATCASH_STREAM_STATUS_DIR`). Bez bazy i bez danych użytkowników.

Pliki pochodzą z procesów, którym ufamy, ale ich treść (tytuły i adresy newsów z RSS) jest
z zewnątrz: każde pole jest sprawdzane i przycinane, adres newsa przechodzi tylko jako `https`,
plik większy niż `MAX_BYTES` albo zepsuty daje „brak danych”, a nie błąd 500. Stan starszy niż
`FRESH_MS` jest oznaczony (`fresh: false`), żeby panel nie pokazywał zamrożonych liczb jako
bieżących.
"""

from __future__ import annotations

import json
import math
import os
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.errors import responses
from goatcash.http_api.schemas import Model, Timestamp

router = APIRouter(tags=["brain"])

ENV_DIR = "GOATCASH_STREAM_STATUS_DIR"
# Nazwy plików i adresy połączeń jak w `goatcash.stream` (zgodność pilnuje test
# `test_api_brain.py`); bez importu modułu zbierania, żeby publiczne api nie ładowało jego
# zależności (aiohttp, transport; recenzja M39, uwaga 7).
STREAM_FILE = "stream.json"
NEWS_FILE = "news.json"
MAX_BYTES = 1_000_000
FRESH_MS = 3 * 60_000  # stan co minutę: trzy minuty bez zapisu = zbieranie stoi
NEWS_FRESH_MS = 20 * 60_000  # newsy co 5 min
MAX_ITEMS = 40
MAX_TEXT = 300
MAX_MS = 4_102_444_800_000  # 2100 r.: dalsza data to zepsuty plik
EXCHANGES = ("okx", "bybit")
CHANNELS = {
    "wss://ws.okx.com:443/ws/v5/public": (
        "arkusz zleceń, likwidacje, finansowanie i otwarte pozycje kontraktów"
    ),
    "wss://ws.okx.com:443/ws/v5/business": "świece 1 min, transakcje",
    "wss://stream.bybit.com/v5/public/spot": "świece 1 min, transakcje, arkusz zleceń, stablecoiny",
    "wss://stream.bybit.com/v5/public/linear": (
        "likwidacje, finansowanie i otwarte pozycje kontraktów"
    ),
}
NOTE = (
    "Dane zbierane na żywo przez Mózg AI (krok M1): to podgląd zbierania, a nie sygnały. "
    "Sygnały i decyzje powstaną dopiero po krokach M2–M3, jeśli przewaga przejdzie zasadę "
    "pewności (≥ 95%)."
)

Exchange = Literal["okx", "bybit"]


class BrainConnection(Model):
    exchange: Exchange
    channel: str = Field(description="co płynie tym połączeniem WebSocket")
    messages_last_minute: int = Field(ge=0)
    messages_total: int = Field(ge=0, description="od uruchomienia procesu")
    last_message_at: Timestamp | None = Field(description="ostatnia wiadomość z tej giełdy")


class BrainMarket(Model):
    exchange: Exchange
    symbol: str
    close: float | None = Field(description="zamknięcie ostatniej świecy 1 min (spot)")
    candle_at: Timestamp | None = Field(description="początek tej świecy")
    mid: float | None = Field(description="środek arkusza (najlepszy bid i ask)")
    spread_bps: float | None = Field(description="rozpiętość arkusza w punktach bazowych")
    funding_rate: float | None = Field(description="stawka fundingu kontraktu wieczystego")
    open_interest: float | None = Field(description="otwarte pozycje w walucie bazowej")


class BrainLiquidation(Model):
    exchange: Exchange
    symbol: str
    liquidated: Literal["long", "short"]
    price: float
    size: float
    size_unit: Literal["contracts", "base"]
    at: Timestamp


class BrainNewsItem(Model):
    source: str
    title: str
    url: str | None = Field(description="tylko adres https")
    published_at: Timestamp | None
    received_at: Timestamp


class BrainNewsSource(Model):
    source: str
    items: int = Field(ge=0, description="nowe wpisy od uruchomienia procesu")
    errors: int = Field(ge=0)
    last_ok_at: Timestamp | None


class BrainDataStatus(Model):
    available: bool = Field(description="czy proces zbierania zapisał stan")
    fresh: bool = Field(description="stan nie starszy niż 3 minuty")
    updated_at: Timestamp | None
    started_at: Timestamp | None
    pairs: list[str]
    connections: list[BrainConnection]
    latency_p50_ms: float | None
    latency_p99_ms: float | None
    process_cpu_pct: float | None = Field(description="procesor procesu zbierania, % rdzenia")
    markets: list[BrainMarket]
    liquidations_total: dict[str, int]
    liquidations_recent: list[BrainLiquidation]
    news_available: bool
    news_fresh: bool
    news_updated_at: Timestamp | None
    news_sources: list[BrainNewsSource]
    news_recent: list[BrainNewsItem]
    note: str
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


def status_dir(request: Request) -> Path:
    found: Path | None = getattr(request.app.state, "brain_status_dir", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Stan zbierania danych nie jest dostępny.")
    return found


def status_dir_from_env() -> Path | None:
    value = os.environ.get(ENV_DIR, "").strip()
    return Path(value) if value else None


def _read(path: Path) -> dict[str, Any] | None:
    """Plik stanu albo `None`. Tylko zwykły plik, bez dowiązań i bez blokowania (FIFO
    podstawione przez przejęty proces zbierania nie zawiesi wątków api; recenzja M39, uwaga 1)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(MAX_BYTES + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(data) > MAX_BYTES:
        return None
    try:
        loaded = json.loads(data)
    except (ValueError, RecursionError):
        return None
    return cast(dict[str, Any], loaded) if isinstance(loaded, dict) else None


def _dt(ms: object) -> datetime | None:
    if isinstance(ms, bool) or not isinstance(ms, int | float):
        return None
    if not 0 < ms < MAX_MS:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def _num(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _int(value: object) -> int:
    number = _num(value)
    return max(0, int(number)) if number is not None else 0


def _text(value: object) -> str:
    return str(value)[:MAX_TEXT] if isinstance(value, str) else ""


def _https(value: object) -> str | None:
    """Adres newsa tylko `https` i w całości: obcięty adres byłby zepsutym linkiem."""
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        return None
    return value if value.startswith("https://") else None


def _list(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [cast(dict[str, Any], v) for v in cast(list[object], value) if isinstance(v, dict)]


def _exchange(value: object) -> Exchange | None:
    if value == "okx":
        return "okx"
    if value == "bybit":
        return "bybit"
    return None


def _connections(raw: dict[str, Any]) -> list[BrainConnection]:
    result: list[BrainConnection] = []
    for c in _list(raw.get("connections")):
        exchange = _exchange(c.get("exchange"))
        url = _text(c.get("url"))
        if exchange is None or url not in CHANNELS:
            continue
        result.append(
            BrainConnection(
                exchange=exchange,
                channel=CHANNELS[url],
                messages_last_minute=_int(c.get("messages_last_minute")),
                messages_total=_int(c.get("messages_total")),
                last_message_at=_dt(c.get("last_message_ms")),
            )
        )
    return result


def _markets(raw: dict[str, Any]) -> list[BrainMarket]:
    result: list[BrainMarket] = []
    for m in _list(raw.get("markets"))[: MAX_ITEMS * 2]:
        exchange = _exchange(m.get("exchange"))
        if exchange is None:
            continue
        result.append(
            BrainMarket(
                exchange=exchange,
                symbol=_text(m.get("symbol")),
                close=_num(m.get("close")),
                candle_at=_dt(m.get("candle_ts_ms")),
                mid=_num(m.get("mid")),
                spread_bps=_num(m.get("spread_bps")),
                funding_rate=_num(m.get("funding_rate")),
                open_interest=_num(m.get("open_interest")),
            )
        )
    return result


def _liquidations(raw: dict[str, Any]) -> list[BrainLiquidation]:
    result: list[BrainLiquidation] = []
    for liq in _list(raw.get("liquidations_recent"))[:MAX_ITEMS]:
        exchange = _exchange(liq.get("exchange"))
        at = _dt(liq.get("ts_ms"))
        price, size = _num(liq.get("price")), _num(liq.get("size"))
        side, unit = liq.get("liquidated"), liq.get("size_unit")
        if exchange is None or at is None or price is None or size is None:
            continue
        if side not in ("long", "short") or unit not in ("contracts", "base"):
            continue
        result.append(
            BrainLiquidation(
                exchange=exchange,
                symbol=_text(liq.get("symbol")),
                liquidated=side,
                price=price,
                size=size,
                size_unit=unit,
                at=at,
            )
        )
    return result


def _news(raw: dict[str, Any] | None) -> tuple[list[BrainNewsSource], list[BrainNewsItem]]:
    if raw is None:
        return [], []
    counts = raw.get("new_items")
    errors = raw.get("errors")
    last_ok = raw.get("last_ok_ms")
    counts_d = cast(dict[str, object], counts) if isinstance(counts, dict) else {}
    errors_d = cast(dict[str, object], errors) if isinstance(errors, dict) else {}
    last_d = cast(dict[str, object], last_ok) if isinstance(last_ok, dict) else {}
    names = sorted({*counts_d, *last_d} - {"archive"})[:20]
    sources = [
        BrainNewsSource(
            source=_text(name),
            items=_int(counts_d.get(name)),
            errors=_int(errors_d.get(name)),
            last_ok_at=_dt(last_d.get(name)),
        )
        for name in names
    ]
    items: list[BrainNewsItem] = []
    for item in _list(raw.get("recent"))[:MAX_ITEMS]:
        received = _dt(item.get("received_at_ms"))
        title = _text(item.get("title")).strip()
        if received is None or not title:
            continue
        items.append(
            BrainNewsItem(
                source=_text(item.get("source")),
                title=title,
                url=_https(item.get("url")),
                published_at=_dt(item.get("published_ms")),
                received_at=received,
            )
        )
    return sources, items


def data_status(directory: Path, now_ms: int) -> BrainDataStatus:
    raw = _read(directory / STREAM_FILE)
    news = _read(directory / NEWS_FILE)
    stream = raw or {}
    updated = _num(stream.get("ts_ms"))
    news_updated = _num(news.get("ts_ms")) if news is not None else None
    totals = stream.get("liquidations_total")
    totals_d = cast(dict[str, object], totals) if isinstance(totals, dict) else {}
    pairs = stream.get("pairs")
    news_sources, news_recent = _news(news)
    return BrainDataStatus(
        available=raw is not None and updated is not None,
        fresh=updated is not None and 0 <= now_ms - updated <= FRESH_MS,
        updated_at=_dt(updated),
        started_at=_dt(stream.get("started_ms")),
        pairs=[_text(p) for p in cast(list[object], pairs)][:MAX_ITEMS]
        if isinstance(pairs, list)
        else [],
        connections=_connections(stream),
        latency_p50_ms=_num(stream.get("latency_p50_ms")),
        latency_p99_ms=_num(stream.get("latency_p99_ms")),
        process_cpu_pct=_num(stream.get("process_cpu_pct")),
        markets=_markets(stream),
        liquidations_total={e: _int(totals_d.get(e)) for e in EXCHANGES},
        liquidations_recent=_liquidations(stream),
        news_available=news_updated is not None,
        news_fresh=news_updated is not None and 0 <= now_ms - news_updated <= NEWS_FRESH_MS,
        news_updated_at=_dt(news_updated),
        news_sources=news_sources,
        news_recent=news_recent,
        note=NOTE,
        disclaimer=DISCLAIMER,
    )


@router.get(
    "/brain/data-status",
    summary="Mózg AI: dane zbierane na żywo",
    operation_id="getBrainDataStatus",
    responses=responses(503),
)
def get_data_status(request: Request) -> BrainDataStatus:
    """Stan zbierania danych z OKX i Bybit (krok M1 Mózgu AI): połączenia, opóźnienie, ostatnie
    ceny i stan kontraktów, likwidacje i nagłówki newsów. Podgląd zbierania, nie sygnały.

    To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    directory = status_dir(request)
    now_ms = int(request.app.state.clock().timestamp() * 1000)
    return data_status(directory, now_ms)
