"""Dane rynku dla mózgu na żywo: publiczne zapytania REST do OKX i Bybit, bez kluczy (BA2).

Osobno od procesu `stream`: ten zapisuje świece spot i surowe wiadomości do badań, a mózg
potrzebuje co minutę świec kontraktów wieczystych, których strumień nie zbiera. Dwadzieścia małych
zapytań na minutę jest prostsze od drugiego WebSocketu i samo uzupełnia dziury po restarcie.

Zasady:
- świeca wchodzi tylko zamknięta (`confirm` = 1) i raz: późniejsza poprawka giełdy jej nie
  zmienia, bo decyzja zapadła na pierwszej wersji;
- `known_at_ms` to chwila odbioru odpowiedzi, nie czas świecy;
- błąd zapytania zostawia stare dane. Para bez świeżej świecy nie daje okazji, a gdy brakuje
  świec BTC albo wielu par, strażnik odmawia wszystkiego.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, cast

import polars as pl

from goatcash.brain._impl.live import (
    HOUR_MS,
    HOUR_ROWS,
    MINUTE_MS,
    MINUTE_ROWS,
    REGIME_HOURS,
    LiveInstrument,
    Snapshot,
    last_closed,
)

LOG = logging.getLogger("goatcash.brain")

OKX = "https://www.okx.com"
OKX_INSTRUMENTS = f"{OKX}/api/v5/public/instruments"
OKX_CANDLES = f"{OKX}/api/v5/market/candles"
OKX_HISTORY = f"{OKX}/api/v5/market/history-candles"
OKX_FUNDING = f"{OKX}/api/v5/public/funding-rate-history"
OKX_TICKERS = f"{OKX}/api/v5/market/tickers"
OKX_TICKER = f"{OKX}/api/v5/market/ticker"
OKX_STATUS = f"{OKX}/api/v5/system/status"
BYBIT_TICKERS = "https://api.bybit.com/v5/market/tickers"
STABLE = "USDC-USDT"

SPARE = 3  # zapas: w trakcie zapytania może się zacząć następna świeca
RECENT_LIMIT = 300  # świece z ostatniej strony `candles`
HISTORY_LIMIT = 100
PARALLEL = 5
FUNDING_EVERY_MS = 10 * MINUTE_MS
SLOW_EVERY_MS = 5 * MINUTE_MS  # obrót 24 h
TURNOVER_MAX_AGE_MS = 15 * MINUTE_MS  # starszy obrót jest nieznany, czyli odmowa
INSTRUMENTS_EVERY_MS = HOUR_MS
INSTRUMENTS_MAX_AGE_MS = 3 * HOUR_MS
SKEW_MS = 5_000  # pobranie trwa chwilę, a „co minutę” ma znaczyć: w każdym cyklu
SLOW_BUDGET_S = 6.0  # strażnik przyjmuje dane do 30 s, a świece też chwilę trwają
HOLE_RETRY_MS = HOUR_MS  # tak często próbujemy załatać dziurę całym oknem
CONFIRM_COLUMN = 8
# Przerwy, które nie zatrzymują zwykłego handlu: WebSocket (ceny bierzemy zwykłymi zapytaniami),
# transakcje blokowe, boty, spready, kopiowanie transakcji. Każda pozostała liczy się jako przerwa,
# także nieznana i „inne” (99): pod 99 OKX ogłosiło przenosiny serwera handlu (04.08.2026).
HARMLESS_SERVICES = frozenset({"0", "6", "7", "10", "11"})
OUTAGE_STATES = frozenset({"ongoing", "pre_open"})
DEMO = "2"

Fetch = Callable[[str, dict[str, str]], Awaitable[dict[str, Any]]]
Bar = Literal["1m", "1H"]
WIDTH: Mapping[Bar, int] = {"1m": MINUTE_MS, "1H": HOUR_MS}
KEEP: Mapping[Bar, int] = {"1m": MINUTE_ROWS, "1H": max(HOUR_ROWS, REGIME_HOURS)}
CANDLE_SCHEMA = {
    "ts_ms": pl.Int64,
    "open": pl.Float64,
    "high": pl.Float64,
    "low": pl.Float64,
    "close": pl.Float64,
    "known_at_ms": pl.Int64,
}
FUNDING_SCHEMA = {"ts_ms": pl.Int64, "value": pl.Float64}


class FeedError(RuntimeError):
    """Giełda odpowiedziała błędem albo czymś, czego nie rozumiemy."""


# --- parsowanie ---------------------------------------------------------------------------


def _okx_data(body: Mapping[str, Any]) -> list[Any]:
    if str(body.get("code")) != "0" or not isinstance(body.get("data"), list):
        raise FeedError(f"okx: kod {body.get('code')} {str(body.get('msg'))[:120]}")
    return cast("list[Any]", body["data"])


def parse_candles(
    body: Mapping[str, Any], width_ms: int, received_ms: int
) -> list[tuple[int, float, float, float, float, int]]:
    """Zamknięte świece od najstarszej. Zła świeca to błąd całej odpowiedzi, nie cicha dziura."""
    out: list[tuple[int, float, float, float, float, int]] = []
    for raw in _okx_data(body):
        try:
            ts, o, h, low, c = int(raw[0]), *(float(raw[i]) for i in range(1, 5))
            closed = str(raw[CONFIRM_COLUMN]) == "1"
        except (IndexError, TypeError, ValueError) as exc:
            raise FeedError(f"okx: zła świeca {str(raw)[:120]}") from exc
        if not closed:
            continue
        finite = all(math.isfinite(x) for x in (o, h, low, c))
        if ts % width_ms or not finite or not 0 < low <= min(o, c) <= max(o, c) <= h:
            raise FeedError(f"okx: niemożliwa świeca {str(raw)[:120]}")
        if ts + width_ms > received_ms:
            raise FeedError("okx: zamknięta świeca z przyszłości (zegar serwera?)")
        out.append((ts, o, h, low, c, received_ms))
    return sorted(out)


def parse_instruments(body: Mapping[str, Any], symbols: Sequence[str]) -> list[LiveInstrument]:
    """Kontrakty liniowe USDT z listy `symbols`; wielkości przeliczone z kontraktów na monety."""
    wanted = {f"{s}-SWAP": s for s in symbols}
    found: dict[str, LiveInstrument] = {}
    for raw in cast("list[dict[str, Any]]", _okx_data(body)):
        symbol = wanted.get(str(raw.get("instId")))
        if symbol is None or raw.get("state") != "live" or raw.get("ctType") != "linear":
            continue
        try:
            if raw["ctValCcy"] != symbol.split("-", maxsplit=1)[0]:
                raise FeedError(f"okx {symbol}: wartość kontraktu w innej walucie niż coin")
            contract = _positive(raw["ctVal"]) * _positive(raw.get("ctMult") or "1")
            found[symbol] = LiveInstrument(
                exchange="okx",
                market="perp",
                symbol=symbol,
                price_step=_positive(raw["tickSz"]),
                lot_step=_positive(raw["lotSz"]) * contract,
                min_lot=_positive(raw["minSz"]) * contract,
                listed_ms=int(raw["listTime"]) if raw.get("listTime") else None,
            )
        except (KeyError, ValueError) as exc:
            raise FeedError(f"okx {symbol}: zły opis instrumentu") from exc
    return [found[s] for s in symbols if s in found]


def _positive(raw: Any) -> Decimal:
    try:
        value = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError(f"nie liczba: {raw}") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError(f"wartość musi być dodatnia: {raw}")
    return value


def parse_funding(body: Mapping[str, Any]) -> list[tuple[int, float]]:
    """Stawki rozliczone, znane od `fundingTime`; ta sama definicja co w historii laboratorium."""
    try:
        return sorted(
            (int(r["fundingTime"]), float(r.get("realizedRate") or r["fundingRate"]))
            for r in _okx_data(body)
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise FeedError("okx: zła stawka fundingu") from exc


def parse_outage(body: Mapping[str, Any]) -> bool:
    """Czy OKX ogłasza, że handel właśnie stoi (przerwa techniczna, także przed wznowieniem)."""
    try:
        return any(
            r["state"] in OUTAGE_STATES
            and str(r["serviceType"]) not in HARMLESS_SERVICES
            and str(r.get("env")) != DEMO
            for r in _okx_data(body)
        )
    except (KeyError, TypeError, AttributeError) as exc:
        raise FeedError("okx: nieczytelny stan giełdy") from exc


def _amount(raw: Any) -> Decimal | None:
    """Obrót albo `None`: brak jednej pary nie psuje pozostałych."""
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return None
    return value if value.is_finite() and value >= 0 else None


def parse_okx_turnover(body: Mapping[str, Any]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for r in cast("list[dict[str, Any]]", _okx_data(body)):
        volume, last = _amount(r.get("volCcy24h")), _amount(r.get("last"))
        if volume is not None and last is not None:
            out[str(r.get("instId")).removesuffix("-SWAP")] = volume * last
    return out


def parse_bybit_turnover(body: Mapping[str, Any], symbols: Sequence[str]) -> dict[str, Decimal]:
    result: object = body.get("result")
    if body.get("retCode") != 0 or not isinstance(result, dict):
        raise FeedError(f"bybit: kod {body.get('retCode')} {str(body.get('retMsg'))[:120]}")
    codes = {s.replace("-", ""): s for s in symbols}
    out: dict[str, Decimal] = {}
    for r in cast("list[dict[str, Any]]", cast("dict[str, Any]", result).get("list") or []):
        symbol, turnover = codes.get(str(r.get("symbol"))), _amount(r.get("turnover24h"))
        if symbol is not None and turnover is not None:
            out[symbol] = turnover
    return out


# --- stan ---------------------------------------------------------------------------------


def append_new(
    frame: pl.DataFrame,
    rows: Sequence[tuple[int, float, float, float, float, int]],
    keep: int,
) -> pl.DataFrame:
    """Dołóż świece, których jeszcze nie ma; zapisana wcześniej świeca się nie zmienia."""
    if not rows:
        return frame
    new = pl.DataFrame(rows, schema=CANDLE_SCHEMA, orient="row")
    return (
        pl.concat([frame, new]).unique("ts_ms", keep="first", maintain_order=True).sort("ts_ms")
    ).tail(keep)


@dataclass(slots=True)
class _Times:
    turnover: int = -1
    instruments: int = -1
    funding: dict[str, int] = field(default_factory=dict[str, int])
    funding_try: dict[str, int] = field(default_factory=dict[str, int])
    holes: dict[tuple[str, Bar], int] = field(default_factory=dict[tuple[str, Bar], int])


class LiveFeed:
    """Trzyma ostatnie świece i dane par. `clock` w milisekundach, `fetch` z limitem zapytań."""

    def __init__(self, fetch: Fetch, symbols: Sequence[str], clock: Callable[[], int]) -> None:
        self._fetch = fetch
        self._symbols = tuple(symbols)
        self._followed: tuple[str, ...] = ()  # pary z transakcjami spoza listy
        self._gate: asyncio.Semaphore
        self._asked: dict[str, int] = {}
        self._refreshed = 0
        self._clock = clock
        self._candles: dict[Bar, dict[str, pl.DataFrame]] = {
            bar: {s: pl.DataFrame(schema=CANDLE_SCHEMA) for s in self._symbols} for bar in WIDTH
        }
        self._funding: dict[str, pl.DataFrame] = {}
        self._turnover: dict[str, tuple[Decimal | None, Decimal | None]] = {}
        self._stable: tuple[Decimal, int] | None = None
        self._outage: tuple[bool, int] | None = None
        self._instruments: tuple[LiveInstrument, ...] = ()
        self._done = _Times()
        self.errors = 0
        self._failed: list[str] = []

    def follow(self, symbols: Iterable[str]) -> None:
        """Dociągaj też minuty i funding par z otwartą transakcją, choć nie ma ich już na liście:
        bez tego pozycja nigdy by się nie zamknęła (recenzja U4)."""
        self._followed = tuple(sorted(set(symbols) - set(self._symbols)))
        for symbol in self._followed:
            self._candles["1m"].setdefault(symbol, pl.DataFrame(schema=CANDLE_SCHEMA))

    async def refresh(self) -> None:
        """Dociągnij wszystko, czego brakuje na teraz. Pierwsze wywołanie pobiera całe okna."""
        now = self._clock()
        self._gate = asyncio.Semaphore(PARALLEL)
        self._refreshed = now
        self._failed.clear()
        for symbol in (*self._symbols, *self._followed):
            self._asked.setdefault(symbol, now)
        # najpierw to, bez czego nie ma decyzji; reszta ma krótki, osobny budżet czasu
        candles = [
            self._safe(f"świece {s} {bar}", self._load_candles, s, bar)
            for bar in WIDTH
            for s in (*self._symbols, *(self._followed if bar == "1m" else ()))
            if self._missing(s, bar, now) > 0
        ]
        if self._outage is None or now - self._outage[1] >= MINUTE_MS - SKEW_MS:  # limit giełdy
            candles.append(self._safe("stan giełdy", self._load_outage))
        await asyncio.gather(self._safe("cena USDC", self._load_stable), *candles)
        try:
            await asyncio.wait_for(asyncio.gather(*self._slow_jobs(now)), SLOW_BUDGET_S)
        except TimeoutError:
            self.errors += 1
            LOG.warning("mózg: funding, obrót albo instrumenty nie zdążyły w %s s", SLOW_BUDGET_S)
        if self._failed:  # jedna linia: przy awarii giełdy pada naraz kilkadziesiąt zapytań
            LOG.warning("mózg: nieudane zapytania: %d, np. %s", len(self._failed), self._failed[0])

    def _slow_jobs(self, now: int) -> list[Awaitable[None]]:
        jobs: list[Awaitable[None]] = []
        if not self._instruments or now - self._done.instruments >= INSTRUMENTS_EVERY_MS:
            jobs.append(self._safe("instrumenty", self._load_instruments))
        if now - self._done.turnover >= SLOW_EVERY_MS:
            jobs.append(self._safe("obrót", self._load_turnover))
        # po pełnej godzinie od razu: biurko ma policzyć rozliczenie w minucie, w której zaszło
        jobs += [
            self._safe(f"funding {s}", self._load_funding, s)
            # od najdawniej pytanej: kilka wiszących par nie zajmie miejsca pozostałym
            for s in sorted(
                (*self._symbols, *self._followed),
                key=lambda s: self._done.funding_try.get(s, 0),
            )
            if self._funding_due(s, now)
        ]
        return jobs

    def asking_since(self, symbol: str) -> int:
        """Od kiedy ten proces pyta o parę (0 = jeszcze nie pytał)."""
        return self._asked.get(symbol, 0)

    def _funding_due(self, symbol: str, now: int) -> bool:
        if now - self._done.funding_try.get(symbol, -MINUTE_MS) < MINUTE_MS - SKEW_MS:
            return False  # ponowienia w tej samej minucie są dla świec
        done = self._done.funding.get(symbol, -1)
        new_hour = (now - MINUTE_MS) // HOUR_MS != (done - MINUTE_MS) // HOUR_MS
        if new_hour or now - done >= FUNDING_EVERY_MS:
            return True
        # giełda może podać stawkę z opóźnieniem: w godzinie rozliczenia pytamy co minutę
        known = self._funding.get(symbol)
        if known is None or known.height < 2:  # noqa: PLR2004
            return False
        last, before = int(known["ts_ms"][-1]), int(known["ts_ms"][-2])
        expected = last + max(last - before, HOUR_MS)
        return expected <= now < expected + HOUR_MS

    def snapshot(self) -> Snapshot:
        """Dane na teraz. Czego dawno nie udało się odświeżyć, tego nie ma: strażnik odmawia."""
        now = self._clock()
        known = now - self._done.instruments <= INSTRUMENTS_MAX_AGE_MS
        return Snapshot(
            now_ms=now,
            instruments=self._instruments if known else (),
            minutes=dict(self._candles["1m"]),
            hours=dict(self._candles["1H"]),
            funding=dict(self._funding),
            turnover=dict(self._turnover)
            if now - self._done.turnover <= TURNOVER_MAX_AGE_MS
            else {},
            stable=self._stable,
            outage=self._outage,
            asked_ms=self._refreshed,
        )

    def ready(self) -> bool:
        """Czy ostatnia zamknięta minuta jest już u wszystkich par."""
        now = self._clock()
        return all(self._missing(s, "1m", now) <= 0 for s in self._symbols)

    async def _safe(self, what: str, job: Callable[..., Awaitable[None]], *args: Any) -> None:
        async with self._gate:
            try:
                await job(*args)
            except Exception as exc:
                self.errors += 1
                self._failed.append(f"{what} ({type(exc).__name__}: {exc})")

    def _missing(self, symbol: str, bar: Bar, now: int) -> int:
        """Ile zamkniętych świec brakuje na końcu."""
        frame, width = self._candles[bar][symbol], WIDTH[bar]
        if not frame.height or now >= self._done.holes.get((symbol, bar), now + 1):
            return KEEP[bar]
        return (last_closed(now, width) - int(frame["ts_ms"][-1])) // width

    async def _load_candles(self, symbol: str, bar: Bar) -> None:
        width, keep = WIDTH[bar], KEEP[bar]
        gap = self._missing(symbol, bar, self._clock())
        params = {"instId": f"{symbol}-SWAP", "bar": bar}
        rows: list[tuple[int, float, float, float, float, int]] = []
        if gap < RECENT_LIMIT:
            body = await self._fetch(
                OKX_CANDLES, params | {"limit": str(min(gap + SPARE, RECENT_LIMIT))}
            )
            rows = parse_candles(body, width, self._clock())
        else:
            # duża dziura: strony wstecz, a zapis dopiero po komplecie (bez dziury w środku)
            after = last_closed(self._clock(), width) + width
            oldest = after - min(gap, keep) * width
            while after > oldest:
                body = await self._fetch(
                    OKX_HISTORY, params | {"after": str(after), "limit": str(HISTORY_LIMIT)}
                )
                page = parse_candles(body, width, self._clock())
                if not page:
                    break  # początek notowań
                if page[0][0] >= after:
                    raise FeedError(f"okx {symbol}: strona świec bez postępu")
                rows += page
                after = page[0][0]
        frame = append_new(self._candles[bar][symbol], sorted(rows), keep)
        self._candles[bar][symbol] = self._without_holes(
            symbol, bar, frame, full=gap >= RECENT_LIMIT
        )

    def _without_holes(
        self, symbol: str, bar: Bar, frame: pl.DataFrame, *, full: bool
    ) -> pl.DataFrame:
        """Skaner liczy okna po wierszach, więc świece muszą iść po kolei. Dziura: całe okno od
        nowa, a gdy giełda sama jej nie zna, zostają świece po dziurze i próba co godzinę.
        Godziny zostają wszystkie, bo reżim i beta patrzą na czas; skaner sam ucina je przy
        dziurze (`live.after_hole`)."""
        breaks = frame.with_row_index().filter(pl.col("ts_ms").diff() != WIDTH[bar])
        if full:
            self._done.holes.pop((symbol, bar), None)
        if not breaks.height:
            return frame
        LOG.warning("mózg: dziura w świecach %s %s", symbol, bar)
        if not full:
            return frame if bar == "1H" and (symbol, bar) in self._done.holes else frame.clear()
        self._done.holes[symbol, bar] = self._clock() + HOLE_RETRY_MS
        if bar == "1H":
            return frame
        return frame[int(breaks["index"][-1]) :]

    async def _load_instruments(self) -> None:
        body = await self._fetch(OKX_INSTRUMENTS, {"instType": "SWAP"})
        found = parse_instruments(body, self._symbols)
        missing = set(self._symbols) - {i.symbol for i in found}
        if missing:
            LOG.warning("mózg: brak kontraktów %s", ", ".join(sorted(missing)))
        self._instruments = tuple(found)
        self._done.instruments = self._clock()

    async def _load_funding(self, symbol: str) -> None:
        self._done.funding_try[symbol] = self._clock()
        body = await self._fetch(OKX_FUNDING, {"instId": f"{symbol}-SWAP", "limit": "100"})
        now = self._clock()
        rows = [r for r in parse_funding(body) if r[0] <= now]
        self._funding[symbol] = pl.DataFrame(rows, schema=FUNDING_SCHEMA, orient="row")
        self._done.funding[symbol] = now

    async def _load_turnover(self) -> None:
        okx = parse_okx_turnover(await self._fetch(OKX_TICKERS, {"instType": "SWAP"}))
        bybit = parse_bybit_turnover(
            await self._fetch(BYBIT_TICKERS, {"category": "linear"}), self._symbols
        )
        self._turnover = {s: (okx.get(s), bybit.get(s)) for s in self._symbols}
        self._done.turnover = self._clock()

    async def _load_stable(self) -> None:
        data = _okx_data(await self._fetch(OKX_TICKER, {"instId": STABLE}))
        self._stable = (_positive(data[0]["last"]), self._clock())

    async def _load_outage(self) -> None:
        self._outage = (parse_outage(await self._fetch(OKX_STATUS, {})), self._clock())
