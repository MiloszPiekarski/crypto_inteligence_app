"""Codzienny test kontraktowy publicznych API giełd (E4-14, E17-2).

Roadmapa E4, tabela „Testy”: „Codzienny test schematu odpowiedzi każdej giełdy … schemat bez
zmian; przy niepowodzeniu alert, adapter aktualizowany przed kolejnym wydaniem”. Kasety w testach
pilnują adapterów na nagranych odpowiedziach; ten test łapie zmianę po stronie giełdy, zanim
popsuje dane na żywo.

Sprawdza dokładnie te ścieżki, których używa platforma (bez kluczy i bez zapisu):

- OKX i Bybit: prawdziwe adaptery (`SOURCES`): lista instrumentów z precyzją i świece 1 h
  z ostatnich 48 h po normalizacji (ceny > 0, spójne OHLC, kolejne godziny);
- Binance (`klines`, 12 pól) i Coinbase (`[czas, low, high, open, close, volume]`): surowa
  odpowiedź i parser kroku S17 (`external.binance_klines`, `external.coinbase_candles`).

Wynik każdej giełdy: `ok`, `changed` (schemat albo wartości niezgodne: błąd testu i alert),
`blocked` (giełda blokuje region runnera: HTTP 403/451, np. Bybit i Binance z USA; zakres
pokrywają wtedy kasety i ingest na serwerze w Amsterdamie, wynik jest jawny w raporcie),
`unreachable` (sieć po ponowieniach: błąd testu). Kod wyjścia 1 przy `changed`, `unreachable`
albo gdy żadna giełda nie odpowiedziała.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any, Literal, cast

from goatcash.marketdata._impl.external import binance_klines, coinbase_candles
from goatcash.marketdata._impl.sources import SOURCES, RetryPolicy, SourceUnavailableError
from goatcash.marketdata._impl.types import HOUR_MS, Candle, TimeRange

Status = Literal["ok", "changed", "blocked", "unreachable"]
WINDOW_H = 48
MIN_CANDLES = 24
PAIRS = ("BTC-USDT", "ETH-USDT")
BINANCE_URL = "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=48"
COINBASE_URL = "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600"
BLOCK_CODES = frozenset({403, 451})
BINANCE_FIELDS = 12
COINBASE_FIELDS = 6


class SchemaChangedError(AssertionError):
    """Odpowiedź giełdy ma inny schemat albo wartości, niż zakłada adapter."""


@dataclass(frozen=True, slots=True)
class ContractResult:
    exchange: str
    status: Status
    detail: str
    checked: int = 0  # liczba sprawdzonych rekordów


def _require(cond: bool, message: str) -> None:
    if not cond:
        raise SchemaChangedError(message)


def check_candles(candles: list[Candle], window: TimeRange) -> int:
    """Znormalizowane świece: co najmniej 24 z 48 h, kolejne godziny, spójne OHLC, Decimal."""
    _require(len(candles) >= MIN_CANDLES, f"za mało świec: {len(candles)} < {MIN_CANDLES}")
    previous = None
    for c in candles:
        _require(window.start_ms <= c.ts_ms < window.end_ms, f"świeca poza oknem: {c.ts_ms}")
        _require(c.ts_ms % HOUR_MS == 0, f"czas niewyrównany do godziny: {c.ts_ms}")
        prices = (c.open, c.high, c.low, c.close)
        _require(all(p > 0 for p in prices), f"cena ≤ 0: {c}")
        _require(c.low <= min(c.open, c.close) <= max(c.open, c.close) <= c.high, f"OHLC: {c}")
        _require(c.volume >= 0, f"wolumen < 0: {c}")
        _require(previous is None or c.ts_ms > previous, "świece nie rosną w czasie")
        previous = c.ts_ms
    return len(candles)


def check_ccxt_exchange(exchange: str, source: Any, now_ms: int) -> int:
    """Instrumenty i świece prawdziwym adapterem (to samo co ingest)."""
    infos = source.instruments(PAIRS)
    _require(len(infos) == len(PAIRS), f"instrumenty: {len(infos)} z {len(PAIRS)} par")
    for info in infos:
        _require(info.price_tick > 0 and info.amount_step > 0, f"precyzja: {info}")
    end = (now_ms // HOUR_MS) * HOUR_MS
    window = TimeRange(end - WINDOW_H * HOUR_MS, end)
    return sum(check_candles(source.candles(pair, "1h", window), window) for pair in PAIRS)


def check_binance(raw: Any, now_ms: int) -> int:
    rows = cast(list[Any], raw if isinstance(raw, list) else [])
    _require(len(rows) >= MIN_CANDLES, f"binance: {len(rows)} wierszy")
    for k in rows:
        _require(
            isinstance(k, list) and len(cast(list[Any], k)) == BINANCE_FIELDS,
            f"binance: wiersz {k!r}",
        )
    parsed = binance_klines(rows, "BTC", now_ms)
    _require(len(parsed) >= len(rows) - 1, f"binance: parser przyjął {len(parsed)}/{len(rows)}")
    return len(parsed)


def check_coinbase(raw: Any, now_ms: int) -> int:
    rows = cast(list[Any], raw if isinstance(raw, list) else [])
    _require(len(rows) >= MIN_CANDLES, f"coinbase: {len(rows)} wierszy")
    for k in rows:
        _require(
            isinstance(k, list) and len(cast(list[Any], k)) == COINBASE_FIELDS,
            f"coinbase: wiersz {k!r}",
        )
    parsed = coinbase_candles(rows, "BTC", now_ms)
    _require(len(parsed) >= len(rows) - 1, f"coinbase: parser przyjął {len(parsed)}/{len(rows)}")
    return len(parsed)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def http_get_json(url: str, timeout: float = 20.0, attempts: int = 3) -> Any:
    """GET z ponowieniami przy błędach sieci (bez przekierowań); HTTP 4xx/5xx jako wyjątek."""
    opener = urllib.request.build_opener(_NoRedirect())
    last: Exception | None = None
    for attempt in range(attempts):
        req = urllib.request.Request(url, headers={"User-Agent": "goatcash-contract-test"})  # noqa: S310
        try:
            with opener.open(req, timeout=timeout) as resp:  # pyright: ignore[reportUnknownVariableType]
                return json.loads(resp.read(5_000_000))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            time.sleep(2**attempt)
    raise ConnectionError(f"{url}: {last}")


def _blocked(exc: BaseException) -> bool:
    code = getattr(exc, "code", None)
    if isinstance(exc, urllib.error.HTTPError) or isinstance(code, int):
        return code in BLOCK_CODES
    text = str(exc)
    return any(f" {c} " in f" {text} " or f"HTTP {c}" in text for c in BLOCK_CODES) or (
        "block access from your country" in text
    )


def run_one(exchange: str, check: Callable[[], int]) -> ContractResult:
    try:
        checked = check()
    except SchemaChangedError as exc:
        return ContractResult(exchange, "changed", str(exc)[:500])
    except (SourceUnavailableError, urllib.error.HTTPError, ConnectionError, OSError) as exc:
        if _blocked(exc) or _blocked(exc.__cause__ or exc):
            return ContractResult(exchange, "blocked", str(exc)[:300])
        return ContractResult(exchange, "unreachable", f"{type(exc).__name__}: {str(exc)[:300]}")
    except Exception as exc:  # błąd parsera przy zmienionej odpowiedzi to też zmiana schematu
        return ContractResult(exchange, "changed", f"{type(exc).__name__}: {str(exc)[:300]}")
    return ContractResult(exchange, "ok", "schemat bez zmian", checked)


def run_contract(
    *,
    now_ms: int | None = None,
    sources: Mapping[str, Any] | None = None,
    fetch: Callable[[str], Any] = http_get_json,
) -> list[ContractResult]:
    now = now_ms if now_ms is not None else int(time.time() * 1000)
    adapters = sources or {
        name: cls(retry=RetryPolicy(max_attempts=3, base_delay_s=2.0))
        for name, cls in SOURCES.items()
    }
    results = [
        run_one(name, lambda n=name, s=source: check_ccxt_exchange(n, s, now))
        for name, source in adapters.items()
    ]
    results.append(run_one("binance", lambda: check_binance(fetch(BINANCE_URL), now)))
    results.append(run_one("coinbase", lambda: check_coinbase(fetch(COINBASE_URL), now)))
    return results


def exit_code(results: list[ContractResult], *, require_all: bool = False) -> int:
    """1 przy zmianie schematu, braku dostępu albo gdy żadna giełda nie odpowiedziała.

    `require_all` (dowód G4 z serwera; niezależna recenzja G4, ustalenie 2): każda giełda musi
    mieć `ok`, także `blocked` to niepowodzenie.
    """
    failed = any(r.status in ("changed", "unreachable") for r in results)
    none_ok = not any(r.status == "ok" for r in results)
    not_all = require_all and any(r.status != "ok" for r in results)
    return 1 if failed or none_ok or not_all else 0


def contract_main(out: Callable[[str], None] = print, *, require_all: bool = False) -> int:
    results = run_contract()
    for r in results:
        out("KONTRAKT " + json.dumps(asdict(r), ensure_ascii=False))
    code = exit_code(results, require_all=require_all)
    out(f"KONTRAKT WYNIK: {'OK' if code == 0 else 'ZMIANA ALBO BRAK DOSTĘPU'}")
    return code
