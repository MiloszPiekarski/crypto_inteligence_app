"""Parsery WebSocket OKX i Bybit (krok M1, bramka G20a).

Wiadomości w tym pliku mają kształt z dokumentacji giełd (OKX API v5, Bybit API v5,
sprawdzonej 16.12.2026), z wartościami dobranymi tak, żeby każde pole było rozróżnialne.
Testy na prawdziwych nagranych kasetach dochodzą w PR a2 (kasety nagrywane na serwerze
staging); te testy pilnują mapowania pól, typów i odrzucania błędnych wiadomości.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from goatcash.stream._impl.parse import (
    BYBIT_LINEAR_URL,
    BYBIT_SPOT_URL,
    OKX_BUSINESS_URL,
    OKX_PUBLIC_URL,
    bybit_book_resubscribe,
    bybit_subscriptions,
    bybit_symbols,
    okx_book_resubscribe,
    okx_subscriptions,
    okx_symbol,
    parse_bybit,
    parse_okx,
)
from goatcash.stream.api import (
    BookMessage,
    ExchangeError,
    Kline,
    Liquidation,
    ParseError,
    Ticker,
    Trade,
)

SYMBOLS = frozenset({"BTC-USDT", "ETH-USDT", "USDC-USDT"})
CODES = bybit_symbols(sorted(SYMBOLS))
RX = 1_700_000_000_500


def okx(channel: str, data: list[object], inst: str = "BTC-USDT", **extra: object) -> str:
    return json.dumps({"arg": {"channel": channel, "instId": inst}, "data": data, **extra})


# --- OKX ---


def test_okx_candle_closed_and_open() -> None:
    raw = okx(
        "candle1m",
        [
            ["1700000000000", "100.5", "101", "99.5", "100.75", "12.5", "1256", "1256", "1"],
            ["1700000060000", "100.75", "100.8", "100.7", "100.8", "0.1", "10", "10", "0"],
        ],
    )
    first, second = parse_okx(raw, RX, SYMBOLS)
    assert first == Kline(
        exchange="okx",
        symbol="BTC-USDT",
        market="spot",
        ts_ms=1_700_000_000_000,
        open=Decimal("100.5"),
        high=Decimal("101"),
        low=Decimal("99.5"),
        close=Decimal("100.75"),
        volume=Decimal("12.5"),
        closed=True,
        exchange_ts_ms=None,
        received_at_ms=RX,
    )
    assert isinstance(second, Kline)
    assert not second.closed


def test_okx_trade() -> None:
    raw = okx(
        "trades-all",
        [
            {
                "instId": "BTC-USDT",
                "tradeId": "130639474",
                "px": "42219.9",
                "sz": "0.12",
                "side": "buy",
                "ts": "1630048897897",
                "count": "3",
            }
        ],
    )
    (trade,) = parse_okx(raw, RX, SYMBOLS)
    assert trade == Trade(
        exchange="okx",
        symbol="BTC-USDT",
        market="spot",
        trade_id="130639474",
        price=Decimal("42219.9"),
        size=Decimal("0.12"),
        taker_side="buy",
        exchange_ts_ms=1_630_048_897_897,
        received_at_ms=RX,
    )


def test_okx_book_snapshot_and_update() -> None:
    snap = okx(
        "books",
        [
            {
                "asks": [["8476.98", "415", "0", "13"]],
                "bids": [["8476.97", "256", "0", "12"]],
                "ts": "1597026383085",
                "checksum": 0,
                "prevSeqId": -1,
                "seqId": 123456,
            }
        ],
        action="snapshot",
    )
    upd = okx(
        "books",
        [
            {
                "asks": [["8476.98", "0", "0", "0"]],
                "bids": [],
                "ts": "1597026383185",
                "checksum": 0,
                "prevSeqId": 123456,
                "seqId": 123457,
            }
        ],
        action="update",
    )
    (s,) = parse_okx(snap, RX, SYMBOLS)
    (u,) = parse_okx(upd, RX + 100, SYMBOLS)
    assert isinstance(s, BookMessage)
    assert isinstance(u, BookMessage)
    assert (s.kind, s.seq, s.prev_seq, s.exchange_ts_ms) == ("snapshot", 123456, -1, 1597026383085)
    assert s.bids == ((Decimal("8476.97"), Decimal("256")),)
    assert (u.kind, u.prev_seq, u.asks) == ("delta", 123456, ((Decimal("8476.98"), Decimal(0)),))


def test_okx_liquidation_uses_pos_side_and_filters_pairs() -> None:
    raw = json.dumps(
        {
            "arg": {"channel": "liquidation-orders", "instType": "SWAP"},
            "data": [
                {
                    "instId": "BTC-USDT-SWAP",
                    "instType": "SWAP",
                    "details": [
                        {
                            "side": "sell",
                            "posSide": "long",
                            "bkPx": "41000.1",
                            "sz": "7",
                            "ts": "1640000000000",
                        },
                        {
                            "side": "sell",
                            "posSide": "net",
                            "bkPx": "41000.2",
                            "sz": "1",
                            "ts": "1640000000001",
                        },
                        {
                            "side": "buy",
                            "posSide": "net",
                            "bkPx": "41000.3",
                            "sz": "2",
                            "ts": "1640000000002",
                        },
                    ],
                },
                {
                    "instId": "DOGE-USDT-SWAP",
                    "instType": "SWAP",
                    "details": [
                        {
                            "side": "sell",
                            "posSide": "long",
                            "bkPx": "0.1",
                            "sz": "9",
                            "ts": "1640000000003",
                        }
                    ],
                },
            ],
        }
    )
    events = parse_okx(raw, RX, SYMBOLS)
    assert [e.liquidated for e in events if isinstance(e, Liquidation)] == ["long", "long", "short"]
    assert all(isinstance(e, Liquidation) and e.size_unit == "contracts" for e in events)


def test_okx_ticker_control_and_unknown() -> None:
    (t,) = parse_okx(
        okx("tickers", [{"instId": "USDC-USDT", "last": "0.9998", "ts": "1"}], "USDC-USDT"),
        RX,
        SYMBOLS,
    )
    assert t == Ticker("okx", "USDC-USDT", "spot", Decimal("0.9998"), 1, RX)
    assert parse_okx("pong", RX, SYMBOLS) == []
    assert (
        parse_okx(json.dumps({"event": "subscribe", "arg": {}, "connId": "x"}), RX, SYMBOLS) == []
    )
    assert parse_okx(okx("trades-all", [], "DOGE-USDT"), RX, SYMBOLS) == []  # para spoza listy
    with pytest.raises(ExchangeError):
        parse_okx(json.dumps({"event": "error", "code": "60012", "msg": "zły"}), RX, SYMBOLS)
    with pytest.raises(ParseError):
        parse_okx(okx("mark-price", []), RX, SYMBOLS)


@pytest.mark.parametrize(
    "raw",
    [
        "nie json",
        okx("trades-all", [{"tradeId": "1", "px": "NaN", "sz": "1", "side": "buy", "ts": "1"}]),
        okx("trades-all", [{"tradeId": "1", "px": 1.5, "sz": "1", "side": "buy", "ts": "1"}]),
        okx("trades-all", [{"tradeId": "1", "px": "1", "sz": "1", "side": "hold", "ts": "1"}]),
        okx("candle1m", [["1", "1", "1", "1", "1", "1", "1", "1", "2"]]),
        okx(
            "books",
            [{"asks": [["-1", "1"]], "bids": [], "ts": "1", "seqId": 1, "prevSeqId": -1}],
            action="snapshot",
        ),
        okx(
            "books",
            [{"asks": [], "bids": [], "ts": "1", "seqId": 1, "prevSeqId": -1}],
            action="partial",
        ),
    ],
)
def test_okx_rejects_malformed(raw: str) -> None:
    with pytest.raises(ParseError):
        parse_okx(raw, RX, SYMBOLS)


def test_okx_symbol() -> None:
    assert okx_symbol("BTC-USDT") == ("BTC-USDT", "spot")
    assert okx_symbol("BTC-USDT-SWAP") == ("BTC-USDT", "perp")
    with pytest.raises(ParseError):
        okx_symbol("BTC-USD-251227")


def test_okx_subscriptions_cover_all_channels() -> None:
    subs = okx_subscriptions(["BTC-USDT"], ["USDC-USDT"])
    public = json.loads(subs[OKX_PUBLIC_URL][0])["args"]
    business = json.loads(subs[OKX_BUSINESS_URL][0])["args"]
    assert {(a["channel"], a.get("instId")) for a in public} == {
        ("books", "BTC-USDT"),
        ("tickers", "USDC-USDT"),
        ("liquidation-orders", None),
        ("funding-rate", "BTC-USDT-SWAP"),
        ("open-interest", "BTC-USDT-SWAP"),
    }
    # trades-all (jedna transakcja na wiadomość) i świece są na adresie business
    assert {(a["channel"], a["instId"]) for a in business} == {
        ("candle1m", "BTC-USDT"),
        ("candle1m", "USDC-USDT"),
        ("trades-all", "BTC-USDT"),
    }


def test_book_resubscribe_messages() -> None:
    url, texts = okx_book_resubscribe("BTC-USDT")
    assert url == OKX_PUBLIC_URL
    assert [json.loads(t)["op"] for t in texts] == ["unsubscribe", "subscribe"]
    assert json.loads(texts[1])["args"] == [{"channel": "books", "instId": "BTC-USDT"}]
    url, texts = bybit_book_resubscribe("BTC-USDT")
    assert url == BYBIT_SPOT_URL
    assert json.loads(texts[1]) == {"op": "subscribe", "args": ["orderbook.50.BTCUSDT"]}


# --- Bybit ---


def bybit(topic: str, data: object, **extra: object) -> str:
    return json.dumps(
        {"topic": topic, "type": "snapshot", "ts": 1672304486868, "data": data, **extra}
    )


def test_bybit_kline() -> None:
    raw = bybit(
        "kline.1.BTCUSDT",
        [
            {
                "start": 1672324800000,
                "end": 1672324859999,
                "interval": "1",
                "open": "16649.5",
                "close": "16677",
                "high": "16677",
                "low": "16608",
                "volume": "2.081",
                "turnover": "34666",
                "confirm": True,
                "timestamp": 1672324860000,
            }
        ],
    )
    (k,) = parse_bybit(raw, RX, CODES, "spot")
    assert isinstance(k, Kline)
    assert (k.symbol, k.ts_ms, k.close, k.volume, k.closed, k.exchange_ts_ms) == (
        "BTC-USDT",
        1672324800000,
        Decimal("16677"),
        Decimal("2.081"),
        True,
        1672304486868,
    )


def test_bybit_trade_and_book() -> None:
    (t,) = parse_bybit(
        bybit(
            "publicTrade.BTCUSDT",
            [
                {
                    "T": 1672304486865,
                    "s": "BTCUSDT",
                    "S": "Sell",
                    "v": "0.001",
                    "p": "16578.50",
                    "i": "20f4",
                    "BT": False,
                    "seq": 1,
                }
            ],
        ),
        RX,
        CODES,
        "spot",
    )
    assert isinstance(t, Trade)
    assert t.taker_side == "sell"
    assert t.price == Decimal("16578.50")
    (b,) = parse_bybit(
        json.dumps(
            {
                "topic": "orderbook.50.BTCUSDT",
                "type": "delta",
                "ts": 1,
                "cts": 2,
                "data": {
                    "s": "BTCUSDT",
                    "b": [["16493.50", "0.006"]],
                    "a": [],
                    "u": 18521288,
                    "seq": 7,
                },
            }
        ),
        RX,
        CODES,
        "spot",
    )
    assert isinstance(b, BookMessage)
    assert (b.kind, b.seq, b.prev_seq, b.exchange_ts_ms) == ("delta", 18521288, None, 2)


def test_bybit_liquidation_ticker_control() -> None:
    (liq,) = parse_bybit(
        bybit(
            "allLiquidation.BTCUSDT",
            [{"T": 1739502302929, "s": "BTCUSDT", "S": "Buy", "v": "0.003", "p": "95000"}],
        ),
        RX,
        CODES,
        "perp",
    )
    assert isinstance(liq, Liquidation)
    assert (liq.liquidated, liq.size, liq.size_unit) == ("long", Decimal("0.003"), "base")
    (tick,) = parse_bybit(
        bybit("tickers.USDCUSDT", {"symbol": "USDCUSDT", "lastPrice": "1.0001"}), RX, CODES, "spot"
    )
    assert isinstance(tick, Ticker)
    assert tick.last == Decimal("1.0001")
    assert (
        parse_bybit(
            json.dumps({"success": True, "ret_msg": "pong", "op": "ping"}), RX, CODES, "spot"
        )
        == []
    )
    assert parse_bybit(bybit("publicTrade.DOGEUSDT", []), RX, CODES, "spot") == []
    with pytest.raises(ExchangeError):
        parse_bybit(
            json.dumps({"success": False, "ret_msg": "error:topic", "op": "subscribe"}),
            RX,
            CODES,
            "spot",
        )
    with pytest.raises(ParseError):
        parse_bybit(
            bybit(
                "kline.1.BTCUSDT",
                [
                    {
                        "start": 1,
                        "open": "1",
                        "close": "1",
                        "high": "1",
                        "low": "1",
                        "volume": "1",
                        "confirm": "true",
                    }
                ],
            ),
            RX,
            CODES,
            "spot",
        )


def test_bybit_subscriptions_are_batched_by_ten() -> None:
    symbols = [f"C{i}-USDT" for i in range(5)]
    subs = bybit_subscriptions(symbols, ["USDC-USDT"])
    spot = [json.loads(m)["args"] for m in subs[BYBIT_SPOT_URL]]
    assert all(len(batch) <= 10 for batch in spot)
    assert sum(len(b) for b in spot) == 5 * 3 + 2
    linear = [t for m in subs[BYBIT_LINEAR_URL] for t in json.loads(m)["args"]]
    assert linear == [f"allLiquidation.C{i}USDT" for i in range(5)] + [
        f"tickers.C{i}USDT" for i in range(5)
    ]


def test_okx_funding_and_open_interest_from_docs_examples() -> None:
    """Przykłady z dokumentacji OKX v5 (kanały `funding-rate` i `open-interest`)."""
    from goatcash.stream._impl.types import Derivative  # noqa: PLC0415

    funding = {
        "arg": {"channel": "funding-rate", "instId": "BTC-USDT-SWAP"},
        "data": [
            {
                "fundingRate": "0.0001875391284828",
                "fundingTime": "1700726400000",
                "instId": "BTC-USDT-SWAP",
                "instType": "SWAP",
                "nextFundingTime": "1700755200000",
                "ts": "1700724675402",
            }
        ],
    }
    oi = {
        "arg": {"channel": "open-interest", "instId": "BTC-USDT-SWAP"},
        "data": [
            {
                "instId": "BTC-USDT-SWAP",
                "instType": "SWAP",
                "oi": "2216113.01000000309",
                "oiCcy": "22161.1301000000309",
                "oiUsd": "1939251795.54769270396321",
                "ts": "1743041250440",
            }
        ],
    }
    symbols = frozenset({"BTC-USDT"})
    (f,) = parse_okx(json.dumps(funding), 1_700_724_675_500, symbols)
    (o,) = parse_okx(json.dumps(oi), 1_743_041_250_500, symbols)
    assert isinstance(f, Derivative)
    assert isinstance(o, Derivative)
    assert (f.symbol, f.market, f.funding_rate, f.next_funding_ms) == (
        "BTC-USDT",
        "perp",
        Decimal("0.0001875391284828"),
        1_700_726_400_000,
    )
    assert f.open_interest is None
    assert f.exchange_ts_ms == 1_700_724_675_402
    assert o.open_interest == Decimal("22161.1301000000309")  # waluta bazowa, nie kontrakty
    assert o.funding_rate is None


def test_bybit_linear_ticker_snapshot_and_delta() -> None:
    """Bybit `tickers` kontraktu: migawka z wszystkimi polami, delta tylko ze zmienionymi."""
    from goatcash.stream._impl.types import Derivative  # noqa: PLC0415

    snapshot = {
        "topic": "tickers.BTCUSDT",
        "type": "snapshot",
        "ts": 1_700_000_000_000,
        "data": {
            "symbol": "BTCUSDT",
            "markPrice": "44000.5",
            "indexPrice": "43990.1",
            "openInterest": "51234.5",
            "fundingRate": "0.0001",
            "nextFundingTime": "1700006400000",
            "lastPrice": "44001",
        },
    }
    delta = {
        "topic": "tickers.BTCUSDT",
        "type": "delta",
        "ts": 1_700_000_000_100,
        "data": {"symbol": "BTCUSDT", "markPrice": "44001.0"},
    }
    codes = {"BTCUSDT": "BTC-USDT"}
    (a,) = parse_bybit(json.dumps(snapshot), 1_700_000_000_050, codes, "perp")
    (b,) = parse_bybit(json.dumps(delta), 1_700_000_000_150, codes, "perp")
    assert isinstance(a, Derivative)
    assert isinstance(b, Derivative)
    assert (a.funding_rate, a.open_interest, a.next_funding_ms) == (
        Decimal("0.0001"),
        Decimal("51234.5"),
        1_700_006_400_000,
    )
    assert (b.mark_price, b.funding_rate, b.open_interest) == (Decimal("44001.0"), None, None)
    # tickers spot (stablecoiny) bez zmian: cena ostatnia, nie stan kontraktu
    spot = dict(snapshot, data={"symbol": "BTCUSDT", "lastPrice": "1.0001"})
    (t,) = parse_bybit(json.dumps(spot), 1, codes, "spot")
    assert not isinstance(t, Derivative)


def test_derivative_data_time_is_not_counted_as_latency() -> None:
    """OKX `funding-rate`: `ts` to czas obliczenia stawki (kanał co 30–90 s), nie wysłania;
    w kasecie ze staging 17.12.2026 dawał pozorne 50,8 s „opóźnienia”."""
    from goatcash.stream.api import Feed, Pipeline  # noqa: PLC0415

    pipeline = Pipeline(Feed(symbols=("BTC-USDT",)), start_ms=0)
    funding = {
        "arg": {"channel": "funding-rate", "instId": "BTC-USDT-SWAP"},
        "data": [{"fundingRate": "0.0001", "fundingTime": "1", "ts": "1000"}],
    }
    pipeline.handle("wss://ws.okx.com:443/ws/v5/public", json.dumps(funding), 51_808)
    assert pipeline.out.latencies_ms == []
    assert pipeline.derivative_snapshots()[0][2]["funding_rate"] == Decimal("0.0001")
