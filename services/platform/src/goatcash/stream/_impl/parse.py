"""Parsery wiadomości WebSocket OKX i Bybit (krok M1, karta E20, punkt 1).

Format wiadomości według dokumentacji giełd (OKX API v5, kanały `candle1m`, `trades-all`,
`books`, `liquidation-orders`, `tickers`; Bybit API v5, tematy `kline.1`, `publicTrade`,
`orderbook.50`, `allLiquidation`, `tickers`), sprawdzonej 16.12.2026.

Różnice między giełdami, które trzeba znać przy porównaniach:
- OKX `trades` łączy dopasowania jednego zlecenia agresywnego w jedną wiadomość (pole
  `count`), więc używamy `trades-all` (adres business: jedna transakcja na wiadomość), jak
  `publicTrade` Bybit (recenzja M1 a1, uwaga 8).
- OKX `liquidation-orders` wysyła najwyżej jedno zlecenie likwidacyjne na kontrakt na sekundę
  (próbka, nie wszystkie likwidacje), a rozmiar w kontraktach; Bybit `allLiquidation` podaje
  ilość w walucie bazowej. Sumy likwidacji z obu giełd nie są więc porównywalne wprost.

Parser jest czystą funkcją: surowy tekst wiadomości i czas odbioru → lista zdarzeń.
Wiadomości sterujące (potwierdzenie subskrypcji, pong) dają pustą listę; błąd giełdy zgłasza
`ExchangeError`, a wiadomość niezgodna z formatem `ParseError`, żeby żaden zły rekord nie
przeszedł po cichu.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, cast

from goatcash.stream._impl.types import (
    BookMessage,
    Derivative,
    Event,
    ExchangeError,
    Kline,
    Liquidation,
    Market,
    ParseError,
    Side,
    Ticker,
    Trade,
)

LOG = logging.getLogger("goatcash.stream")

# Port 443: OKX ogłasza wycofanie 8443 (komunikat `notice` kod 64010 w kasecie ze staging
# 17.12.2026: „WebSocket port 8443 will be retired soon. Please migrate to port 443.”).
OKX_PUBLIC_URL = "wss://ws.okx.com:443/ws/v5/public"
OKX_BUSINESS_URL = "wss://ws.okx.com:443/ws/v5/business"
BYBIT_SPOT_URL = "wss://stream.bybit.com/v5/public/spot"
BYBIT_LINEAR_URL = "wss://stream.bybit.com/v5/public/linear"


# --- pomocnicze ---


def _dec(value: object, field: str) -> Decimal:
    if not isinstance(value, str):
        raise ParseError(f"{field}: oczekiwano tekstu liczby, jest {type(value).__name__}")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ParseError(f"{field}: {value!r} nie jest liczbą") from exc
    if not result.is_finite():
        raise ParseError(f"{field}: {value!r} nie jest liczbą skończoną")
    return result


def _int(value: object, field: str) -> int:
    if isinstance(value, bool):
        raise ParseError(f"{field}: wartość logiczna zamiast liczby")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.lstrip("-").isdigit():
        return int(value)
    raise ParseError(f"{field}: {value!r} nie jest liczbą całkowitą")


def _obj(value: object, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ParseError(f"{field}: oczekiwano obiektu")
    return cast(dict[str, Any], value)


def _list(value: object, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise ParseError(f"{field}: oczekiwano listy")
    return cast(list[Any], value)


def _levels(value: object, field: str) -> tuple[tuple[Decimal, Decimal], ...]:
    result: list[tuple[Decimal, Decimal]] = []
    for i, raw in enumerate(_list(value, field)):
        row = _list(raw, f"{field}[{i}]")
        if len(row) < 2:  # noqa: PLR2004
            raise ParseError(f"{field}[{i}]: poziom bez ceny i ilości")
        price = _dec(row[0], f"{field}[{i}].cena")
        size = _dec(row[1], f"{field}[{i}].ilość")
        if price <= 0 or size < 0:
            raise ParseError(f"{field}[{i}]: cena ≤ 0 albo ilość < 0")
        result.append((price, size))
    return tuple(result)


def _load(raw: str) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ParseError(f"nie JSON: {raw[:80]!r}") from exc
    return _obj(data, "wiadomość")


# --- OKX ---


def okx_symbol(inst_id: str) -> tuple[str, Market]:
    """`BTC-USDT` → ("BTC-USDT", spot); `BTC-USDT-SWAP` → ("BTC-USDT", perp)."""
    parts = inst_id.split("-")
    if len(parts) == 2:  # noqa: PLR2004
        return inst_id, "spot"
    if len(parts) == 3 and parts[2] == "SWAP":  # noqa: PLR2004
        return f"{parts[0]}-{parts[1]}", "perp"
    raise ParseError(f"okx: nieobsługiwany instrument {inst_id!r}")


def okx_subscriptions(symbols: Sequence[str], stables: Sequence[str]) -> dict[str, list[str]]:
    """Wiadomości subskrypcji OKX: adres → lista tekstów JSON (po jednej na paczkę kanałów)."""
    public: list[dict[str, str]] = [{"channel": "books", "instId": s} for s in symbols]
    public.extend({"channel": "tickers", "instId": s} for s in stables)
    public.append({"channel": "liquidation-orders", "instType": "SWAP"})
    # funding (co 30–90 s) i OI kontraktów wieczystych par (G20a: funding i OI na żywo)
    for s in symbols:
        public += [
            {"channel": "funding-rate", "instId": f"{s}-SWAP"},
            {"channel": "open-interest", "instId": f"{s}-SWAP"},
        ]
    business = [{"channel": "candle1m", "instId": s} for s in [*symbols, *stables]]
    business.extend({"channel": "trades-all", "instId": s} for s in symbols)
    return {
        OKX_PUBLIC_URL: [json.dumps({"op": "subscribe", "args": public})],
        OKX_BUSINESS_URL: [json.dumps({"op": "subscribe", "args": business})],
    }


def okx_book_resubscribe(symbol: str) -> tuple[str, list[str]]:
    """Ponowna subskrypcja arkusza jednej pary (nowa migawka po utracie ciągłości)."""
    arg = [{"channel": "books", "instId": symbol}]
    return OKX_PUBLIC_URL, [
        json.dumps({"op": "unsubscribe", "args": arg}),
        json.dumps({"op": "subscribe", "args": arg}),
    ]


def bybit_book_resubscribe(symbol: str) -> tuple[str, list[str]]:
    """Jak `okx_book_resubscribe`, dla tematu `orderbook.50` Bybit."""
    topic = [f"orderbook.50.{symbol.replace('-', '')}"]
    return BYBIT_SPOT_URL, [
        json.dumps({"op": "unsubscribe", "args": topic}),
        json.dumps({"op": "subscribe", "args": topic}),
    ]


def parse_okx(  # noqa: PLR0911 (rozdział po kanałach)
    raw: str, received_at_ms: int, symbols: frozenset[str]
) -> list[Event]:
    """Wiadomość OKX → zdarzenia (tylko dla par z `symbols`; reszta jest pomijana)."""
    if raw == "pong":
        return []
    msg = _load(raw)
    if "event" in msg:
        if msg["event"] == "error":
            raise ExchangeError(f"okx: {msg.get('code')} {msg.get('msg')}")
        if msg["event"] == "notice":
            # komunikaty giełdy o zmianach i przerwach (np. wycofanie portu): do logu
            LOG.warning("okx notice %s: %s", msg.get("code"), msg.get("msg"))
        return []  # subscribe, unsubscribe, notice
    arg = _obj(msg.get("arg"), "arg")
    channel = str(arg.get("channel"))
    data = _list(msg.get("data"), "data")
    if channel == "liquidation-orders":
        return _okx_liquidations(data, received_at_ms, symbols)
    symbol, market = okx_symbol(str(arg.get("instId")))
    if symbol not in symbols:
        return []
    if channel in ("funding-rate", "open-interest"):
        return [
            _okx_derivative(channel, _obj(row, channel), symbol, received_at_ms) for row in data
        ]
    if channel == "candle1m":
        return [_okx_kline(_list(row, "candle"), symbol, market, received_at_ms) for row in data]
    if channel == "trades-all":
        return [_okx_trade(_obj(row, "trade"), symbol, market, received_at_ms) for row in data]
    if channel == "books":
        action = msg.get("action")
        if action not in ("snapshot", "update"):
            raise ParseError(f"okx books: nieznane action {action!r}")
        return [
            _okx_book(_obj(row, "book"), symbol, market, action == "snapshot", received_at_ms)
            for row in data
        ]
    if channel == "tickers":
        return [
            Ticker(
                exchange="okx",
                symbol=symbol,
                market=market,
                last=_dec(_obj(row, "ticker").get("last"), "last"),
                exchange_ts_ms=_int(_obj(row, "ticker").get("ts"), "ts"),
                received_at_ms=received_at_ms,
            )
            for row in data
        ]
    raise ParseError(f"okx: nieobsługiwany kanał {channel!r}")


def _okx_kline(row: list[Any], symbol: str, market: Market, received_at_ms: int) -> Kline:
    # [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm]; vol = waluta bazowa dla spot.
    if len(row) < 9:  # noqa: PLR2004
        raise ParseError("okx candle1m: za mało pól")
    if row[8] not in ("0", "1"):
        raise ParseError(f"okx candle1m: confirm {row[8]!r}")
    return Kline(
        exchange="okx",
        symbol=symbol,
        market=market,
        ts_ms=_int(row[0], "ts"),
        open=_dec(row[1], "o"),
        high=_dec(row[2], "h"),
        low=_dec(row[3], "l"),
        close=_dec(row[4], "c"),
        volume=_dec(row[5], "vol"),
        closed=row[8] == "1",
        exchange_ts_ms=None,  # OKX nie podaje czasu wysłania świecy
        received_at_ms=received_at_ms,
    )


def _side(value: object, field: str) -> Side:
    lowered = str(value).lower()
    if lowered == "buy":
        return "buy"
    if lowered == "sell":
        return "sell"
    raise ParseError(f"{field}: strona {value!r}")


def _okx_trade(row: dict[str, Any], symbol: str, market: Market, received_at_ms: int) -> Trade:
    return Trade(
        exchange="okx",
        symbol=symbol,
        market=market,
        trade_id=str(row.get("tradeId")),
        price=_dec(row.get("px"), "px"),
        size=_dec(row.get("sz"), "sz"),
        taker_side=_side(row.get("side"), "side"),
        exchange_ts_ms=_int(row.get("ts"), "ts"),
        received_at_ms=received_at_ms,
    )


def _okx_book(
    row: dict[str, Any], symbol: str, market: Market, snapshot: bool, received_at_ms: int
) -> BookMessage:
    return BookMessage(
        exchange="okx",
        symbol=symbol,
        market=market,
        kind="snapshot" if snapshot else "delta",
        bids=_levels(row.get("bids"), "bids"),
        asks=_levels(row.get("asks"), "asks"),
        seq=_int(row.get("seqId"), "seqId"),
        prev_seq=_int(row.get("prevSeqId"), "prevSeqId"),
        exchange_ts_ms=_int(row.get("ts"), "ts"),
        received_at_ms=received_at_ms,
    )


def _okx_liquidations(data: list[Any], received_at_ms: int, symbols: frozenset[str]) -> list[Event]:
    result: list[Event] = []
    for raw in data:
        row = _obj(raw, "liquidation")
        inst = str(row.get("instId"))
        if not inst.endswith("-SWAP"):
            continue
        symbol, _ = okx_symbol(inst)
        if symbol not in symbols:
            continue
        for detail in _list(row.get("details"), "details"):
            d = _obj(detail, "detail")
            # posSide long/short mówi wprost; w trybie net zlecenie „sell” zamyka pozycję długą.
            pos_side = str(d.get("posSide", "")).lower()
            if pos_side in ("long", "short"):
                liquidated: Literal["long", "short"] = "long" if pos_side == "long" else "short"
            else:
                liquidated = "long" if _side(d.get("side"), "side") == "sell" else "short"
            result.append(
                Liquidation(
                    exchange="okx",
                    symbol=symbol,
                    liquidated=liquidated,
                    price=_dec(d.get("bkPx"), "bkPx"),
                    size=_dec(d.get("sz"), "sz"),
                    size_unit="contracts",
                    exchange_ts_ms=_int(d.get("ts"), "ts"),
                    received_at_ms=received_at_ms,
                )
            )
    return result


# --- Bybit ---


def bybit_symbols(symbols: Sequence[str]) -> dict[str, str]:
    """Mapa `BTCUSDT` → `BTC-USDT` (Bybit pisze symbol bez separatora)."""
    return {s.replace("-", ""): s for s in symbols}


def bybit_subscriptions(symbols: Sequence[str], stables: Sequence[str]) -> dict[str, list[str]]:
    """Wiadomości subskrypcji Bybit (najwyżej 10 tematów w jednej wiadomości dla spot)."""
    spot_topics: list[str] = []
    for symbol in symbols:
        code = symbol.replace("-", "")
        spot_topics += [f"kline.1.{code}", f"publicTrade.{code}", f"orderbook.50.{code}"]
    for symbol in stables:
        code = symbol.replace("-", "")
        spot_topics += [f"kline.1.{code}", f"tickers.{code}"]
    linear_topics = [f"allLiquidation.{s.replace('-', '')}" for s in symbols]
    # funding, OI, mark i indeks kontraktów wieczystych (migawka i delta co 100 ms)
    linear_topics += [f"tickers.{s.replace('-', '')}" for s in symbols]

    def batches(topics: list[str]) -> list[str]:
        return [
            json.dumps({"op": "subscribe", "args": topics[i : i + 10]})
            for i in range(0, len(topics), 10)
        ]

    return {BYBIT_SPOT_URL: batches(spot_topics), BYBIT_LINEAR_URL: batches(linear_topics)}


def parse_bybit(  # noqa: PLR0911 (rozdział po tematach)
    raw: str, received_at_ms: int, codes: Mapping[str, str], market: Market
) -> list[Event]:
    """Wiadomość Bybit → zdarzenia; `codes` z `bybit_symbols`, `market` zależnie od adresu."""
    msg = _load(raw)
    if "op" in msg:
        if msg.get("success") is False:
            raise ExchangeError(f"bybit: {msg.get('ret_msg')}")
        return []  # subscribe, pong
    topic = str(msg.get("topic"))
    kind, _, code = topic.rpartition(".")
    symbol = codes.get(code)
    if symbol is None:
        return []
    ts = _int(msg.get("ts"), "ts")
    if kind == "kline.1":
        return [
            _bybit_kline(_obj(r, "kline"), symbol, market, ts, received_at_ms)
            for r in _list(msg.get("data"), "data")
        ]
    if kind == "publicTrade":
        return [
            _bybit_trade(_obj(r, "trade"), symbol, market, received_at_ms)
            for r in _list(msg.get("data"), "data")
        ]
    if kind == "orderbook.50":
        return [_bybit_book(msg, symbol, market, received_at_ms)]
    if kind == "allLiquidation":
        return [
            _bybit_liquidation(_obj(r, "liq"), symbol, received_at_ms)
            for r in _list(msg.get("data"), "data")
        ]
    if kind == "tickers" and market == "perp":
        return [_bybit_derivative(_obj(msg.get("data"), "data"), symbol, ts, received_at_ms)]
    if kind == "tickers":
        data = _obj(msg.get("data"), "data")
        return [
            Ticker(
                exchange="bybit",
                symbol=symbol,
                market=market,
                last=_dec(data.get("lastPrice"), "lastPrice"),
                exchange_ts_ms=ts,
                received_at_ms=received_at_ms,
            )
        ]
    raise ParseError(f"bybit: nieobsługiwany temat {topic!r}")


def _opt_dec(row: dict[str, Any], key: str) -> Decimal | None:
    value = row.get(key)
    return None if value in (None, "") else _dec(value, key)


def _opt_int(row: dict[str, Any], key: str) -> int | None:
    value = row.get(key)
    return None if value in (None, "") else _int(value, key)


def _bybit_derivative(
    data: dict[str, Any], symbol: str, ts: int, received_at_ms: int
) -> Derivative:
    return Derivative(
        exchange="bybit",
        symbol=symbol,
        funding_rate=_opt_dec(data, "fundingRate"),
        next_funding_ms=_opt_int(data, "nextFundingTime"),
        open_interest=_opt_dec(data, "openInterest"),
        mark_price=_opt_dec(data, "markPrice"),
        index_price=_opt_dec(data, "indexPrice"),
        exchange_ts_ms=ts,
        received_at_ms=received_at_ms,
    )


def _okx_derivative(
    channel: str, row: dict[str, Any], symbol: str, received_at_ms: int
) -> Derivative:
    funding = channel == "funding-rate"
    return Derivative(
        exchange="okx",
        symbol=symbol,
        funding_rate=_opt_dec(row, "fundingRate") if funding else None,
        next_funding_ms=_opt_int(row, "fundingTime") if funding else None,
        open_interest=None if funding else _opt_dec(row, "oiCcy"),
        mark_price=None,
        index_price=None,
        exchange_ts_ms=_int(row.get("ts"), "ts"),
        received_at_ms=received_at_ms,
    )


def _bybit_kline(
    row: dict[str, Any], symbol: str, market: Market, ts: int, received_at_ms: int
) -> Kline:
    confirm = row.get("confirm")
    if not isinstance(confirm, bool):
        raise ParseError("bybit kline: confirm nie jest wartością logiczną")
    return Kline(
        exchange="bybit",
        symbol=symbol,
        market=market,
        ts_ms=_int(row.get("start"), "start"),
        open=_dec(row.get("open"), "open"),
        high=_dec(row.get("high"), "high"),
        low=_dec(row.get("low"), "low"),
        close=_dec(row.get("close"), "close"),
        volume=_dec(row.get("volume"), "volume"),
        closed=confirm,
        exchange_ts_ms=ts,
        received_at_ms=received_at_ms,
    )


def _bybit_trade(row: dict[str, Any], symbol: str, market: Market, received_at_ms: int) -> Trade:
    return Trade(
        exchange="bybit",
        symbol=symbol,
        market=market,
        trade_id=str(row.get("i")),
        price=_dec(row.get("p"), "p"),
        size=_dec(row.get("v"), "v"),
        taker_side=_side(row.get("S"), "S"),
        exchange_ts_ms=_int(row.get("T"), "T"),
        received_at_ms=received_at_ms,
    )


def _bybit_book(
    msg: dict[str, Any], symbol: str, market: Market, received_at_ms: int
) -> BookMessage:
    kind = msg.get("type")
    if kind not in ("snapshot", "delta"):
        raise ParseError(f"bybit orderbook: typ {kind!r}")
    data = _obj(msg.get("data"), "data")
    return BookMessage(
        exchange="bybit",
        symbol=symbol,
        market=market,
        kind="snapshot" if kind == "snapshot" else "delta",
        bids=_levels(data.get("b"), "b"),
        asks=_levels(data.get("a"), "a"),
        seq=_int(data.get("u"), "u"),
        prev_seq=None,
        exchange_ts_ms=_int(msg.get("cts", msg.get("ts")), "cts"),
        received_at_ms=received_at_ms,
    )


def _bybit_liquidation(row: dict[str, Any], symbol: str, received_at_ms: int) -> Liquidation:
    # S = strona pozycji: „Buy” oznacza zlikwidowaną pozycję długą (dokumentacja allLiquidation).
    side = _side(row.get("S"), "S")
    return Liquidation(
        exchange="bybit",
        symbol=symbol,
        liquidated="long" if side == "buy" else "short",
        price=_dec(row.get("p"), "p"),
        size=_dec(row.get("v"), "v"),
        size_unit="base",
        exchange_ts_ms=_int(row.get("T"), "T"),
        received_at_ms=received_at_ms,
    )
