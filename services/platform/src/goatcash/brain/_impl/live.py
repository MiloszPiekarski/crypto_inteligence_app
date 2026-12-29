"""Mózg na żywo: z danych jednej minuty składa stan rynku i okazje do cyklu decyzji (BA2).

Czyste funkcje: dane wchodzą jako `Snapshot`, więc ten sam kod działa na żywo, w odtworzeniu
i w testach. Skanery są te same co w laboratorium (`scanners.scan`), a tu dochodzi tylko:
- wybór kandydatów z ostatniej zamkniętej świecy (1 min i 1 h),
- dane instrumentu, obrót, wiarygodność obrotu i beta do BTC,
- stan rynku dla strażnika. Czego nie wiadomo, jest `None`, a strażnik wtedy odmawia.

Okazje nie mają jeszcze oceny modelu: żadna rodzina nie ma dowodu przewagi, więc silnik daje
im co najwyżej klasę cienia.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.bot_core.api import CoinQuality, Limits, MarketState
from goatcash.brain._impl.decision import Opportunity, Regime
from goatcash.brain._impl.desk import Desk, Minute, Rate
from goatcash.brain._impl.labels import Candidate, Costs
from goatcash.brain._impl.proven import Horizon
from goatcash.brain._impl.regime import MEASURED, VERSION, current_regime, observations
from goatcash.brain._impl.scanners import HOURLY, ScanParams, scan

MINUTE_MS = 60_000
HOUR_MS = 3_600_000
DAY_MS = 86_400_000
BTC = "BTC-USDT"
LAB_COSTS = Costs()  # te same koszty co w etykietach laboratorium

# Skaner potrzebuje lookback + trend + 1 świec; reszta to zapas.
MINUTE_ROWS = 1_700
HOUR_ROWS = 300
REGIME_HOURS = 30 * 24 + 25  # 30 dni i okno 24 h przed pierwszą godziną
FUNDING_PERIOD_MS = 8 * HOUR_MS
BETA_HOURS = 240
MIN_BETA_HOURS = 120
FUNDING_MAX_AGE_MS = 9 * HOUR_MS  # OKX rozlicza co 8 h albo częściej
STABLE_MAX_AGE_MS = 2 * MINUTE_MS
OUTAGE_MAX_AGE_MS = 15 * MINUTE_MS
WINDOW_MS = 15 * MINUTE_MS
ALARM = Limits().btc_move_15m
MIN_FRESH_SHARE = 0.8  # tyle par musi mieć ostatnią minutę, żeby uznać giełdę za sprawną
MIN_VOLUME_RATIO = Decimal("0.05")  # obrót mniejszej giełdy do większej

# Grupy skorelowanych coinów do limitu grupy. Nieznany coin nie ma grupy, a strażnik liczy go
# wtedy do każdej.
GROUPS: Mapping[str, str] = {
    "BTC": "btc",
    **dict.fromkeys(("ETH", "SOL", "ADA", "AVAX", "DOT", "ATOM", "NEAR", "APT", "TRX"), "l1"),
    **dict.fromkeys(("LTC", "BCH", "XRP", "XLM", "ETC"), "payments"),
    **dict.fromkeys(("LINK", "UNI", "AAVE", "FIL"), "defi_infra"),
    "DOGE": "meme",
}


@dataclass(frozen=True, slots=True)
class LiveInstrument:
    exchange: str
    market: Literal["spot", "perp"]
    symbol: str
    price_step: Decimal
    lot_step: Decimal  # w walucie bazowej
    min_lot: Decimal  # najmniejsze zlecenie w walucie bazowej
    listed_ms: int | None


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Wszystko, co wiadomo w `now_ms`. Świece: ts_ms (początek), open, high, low, close,
    known_at_ms (chwila odbioru), tylko zamknięte."""

    now_ms: int
    instruments: tuple[LiveInstrument, ...]
    minutes: Mapping[str, pl.DataFrame]
    hours: Mapping[str, pl.DataFrame]
    funding: Mapping[str, pl.DataFrame]  # ts_ms, value
    turnover: Mapping[str, tuple[Decimal | None, Decimal | None]]  # 24 h w USD: OKX, Bybit
    stable: tuple[Decimal, int] | None  # USDC-USDT i chwila odbioru
    outage: tuple[bool, int] | None  # czy giełda ogłasza przerwę w handlu i chwila odbioru
    asked_ms: int = 0  # początek ostatniego pobrania


def last_closed(now_ms: int, width_ms: int) -> int:
    """Początek ostatniej zamkniętej świecy."""
    return now_ms // width_ms * width_ms - width_ms


def _is_fresh(frame: pl.DataFrame | None, now_ms: int, width_ms: int) -> bool:
    return (
        frame is not None
        and frame.height > 0
        and int(frame["ts_ms"][-1]) == last_closed(now_ms, width_ms)
    )


# --- stan rynku ---------------------------------------------------------------------------


def _btc_move(frame: pl.DataFrame | None, now_ms: int, since_ms: int) -> Decimal | None:
    """Ruch BTC z 15 min, od zamknięcia do zamknięcia: największy spośród okien z ostatniej
    godziny, których końca poprzedni cykl (`since_ms`) jeszcze nie znał. W zwykłej minucie to jedno
    okno. Po awarii giełdy to wszystkie okna z awarii: krach z tego czasu ma być widoczny, choć
    cena zdążyła się uspokoić (recenzja X2)."""
    if frame is None:
        return None
    last = last_closed(now_ms, MINUTE_MS)
    recent = frame.filter(pl.col("ts_ms").is_between(last - HOUR_MS - WINDOW_MS, last))
    closes = {int(ts): float(c) for ts, c in recent.select("ts_ms", "close").iter_rows()}
    new = recent.filter(pl.col("ts_ms") > last - HOUR_MS, pl.col("known_at_ms") > since_ms)
    moves = {
        ts: _dec(closes[ts]) / _dec(closes[ts - WINDOW_MS]) - 1
        for ts in (*map(int, new["ts_ms"]), last)
        if ts in closes and ts - WINDOW_MS in closes
    }
    biggest = max(moves.values(), key=abs, default=None)
    if last not in moves and (biggest is None or abs(biggest) <= ALARM):
        return None  # bieżącego ruchu nie znamy, a spokojna przeszłość go nie zastąpi
    return biggest


def market_state(snap: Snapshot, since_ms: int) -> MarketState:
    """Stan rynku dla strażnika; wiek danych to wiek ostatniej minuty BTC, bo okazje powstają
    tylko z tej samej minuty. `since_ms` = chwila poprzedniego cyklu decyzji."""
    now = snap.now_ms
    btc = snap.minutes.get(BTC)
    age = None
    if btc is not None and btc.height:
        age = max(0, now - (int(btc["ts_ms"][-1]) + MINUTE_MS))
    stable = None
    if snap.stable is not None and 0 <= now - snap.stable[1] <= STABLE_MAX_AGE_MS:
        stable = snap.stable[0]
    fresh = [_is_fresh(snap.minutes.get(i.symbol), now, MINUTE_MS) for i in snap.instruments]
    working = sum(fresh) >= MIN_FRESH_SHARE * len(fresh) if fresh else None
    answered = snap.stable is not None and snap.stable[1] >= snap.asked_ms
    if not working and not answered:
        # nic nie przyszło: może to nasza sieć. Odmowa, ale nie anomalia, która kasuje zlecenia
        working = None
    if snap.outage is None or not 0 <= now - snap.outage[1] <= OUTAGE_MAX_AGE_MS:
        working = working and None  # stan nieznany to odmowa, a widoczna awaria zostaje awarią
    elif snap.outage[0]:
        working = False
    return MarketState(age, _btc_move(btc, now, since_ms), stable, working)


# --- okazje -------------------------------------------------------------------------------


def _hour_as_minutes(frame: pl.DataFrame) -> pl.DataFrame:
    """Świece 1 h w postaci, którą skaner złoży z powrotem w te same godziny: znacznik ostatniej
    minuty godziny, więc chwila poznania zostaje prawdziwa."""
    return frame.with_columns(pl.col("ts_ms") + (HOUR_MS - MINUTE_MS))


def after_hole(candles: pl.DataFrame, width_ms: int = HOUR_MS) -> pl.DataFrame:
    """Świece od ostatniej dziury: skaner liczy okna po wierszach."""
    breaks = candles.with_row_index().filter(pl.col("ts_ms").diff() != width_ms)
    return candles[int(breaks["index"][-1]) :] if breaks.height else candles


def _candidates(snap: Snapshot, inst: LiveInstrument) -> Iterable[tuple[Horizon, Candidate]]:
    """Kandydaci tylko z ostatniej zamkniętej świecy i poznani do teraz.

    Chwila decyzji to koniec świecy, jak w laboratorium. Chwila odbioru się nie nadaje: cała
    historia pobrana przy starcie przychodzi naraz i wyglądałaby na nową (recenzja, R1)."""
    minutes, hours = snap.minutes.get(inst.symbol), snap.hours.get(inst.symbol)
    sources: list[tuple[Horizon, pl.DataFrame, ScanParams]] = []
    if minutes is not None and _is_fresh(minutes, snap.now_ms, MINUTE_MS):
        sources.append(("1m", minutes.tail(MINUTE_ROWS), ScanParams()))
    if hours is not None and _is_fresh(hours, snap.now_ms, HOUR_MS):
        sources.append(("1h", _hour_as_minutes(after_hole(hours).tail(HOUR_ROWS)), HOURLY))
    for horizon, frame, params in sources:
        if int(frame["known_at_ms"][-1]) > snap.now_ms:
            continue
        closed = frame.with_columns((pl.col("ts_ms") + MINUTE_MS).alias("known_at_ms"))
        end = int(closed["known_at_ms"][-1])
        found = scan(
            closed,
            perp=inst.market == "perp",
            funding=_known_funding(snap, inst.symbol),
            params=params,
            last_only=True,
        )
        for c in found:
            if c.decided_ms == end:
                yield horizon, c


def _known_funding(snap: Snapshot, symbol: str) -> pl.DataFrame | None:
    """Stawki, o ile ostatnia nie jest starsza niż jedno rozliczenie z zapasem."""
    rates = snap.funding.get(symbol)
    if rates is None or not rates.height:
        return None
    return rates if snap.now_ms - int(rates["ts_ms"][-1]) <= FUNDING_MAX_AGE_MS else None


def beta_to_btc(coin: pl.DataFrame | None, btc: pl.DataFrame | None) -> Decimal | None:
    """Beta z godzinowych log-zwrotów ostatnich 10 dni; `None`, gdy wspólnych godzin za mało."""
    if coin is None or btc is None:
        return None
    joined = (
        coin.select("ts_ms", "close")
        .join(btc.select("ts_ms", pl.col("close").alias("btc")), on="ts_ms")
        .sort("ts_ms")
        .tail(BETA_HOURS + 1)
    )
    times: npt.NDArray[np.int64] = joined["ts_ms"].to_numpy()
    step: npt.NDArray[np.bool_] = np.diff(times) == HOUR_MS
    if int(np.sum(step)) < MIN_BETA_HOURS:
        return None
    x, y = _returns(joined["btc"])[step], _returns(joined["close"])[step]
    spread = float(np.var(x))
    if spread <= 0:
        return None
    return round(_dec(float(np.cov(x, y, bias=True)[0, 1]) / spread), 4)


def _returns(closes: pl.Series) -> npt.NDArray[np.float64]:
    prices: npt.NDArray[np.float64] = closes.to_numpy()
    return np.asarray(np.diff(np.log(prices)), dtype=np.float64)


def quality(snap: Snapshot, inst: LiveInstrument) -> CoinQuality:
    """Obrót to mniejsza z dwóch giełd, wiarygodny tylko wtedy, gdy obie są podobnego rzędu."""
    okx, bybit = snap.turnover.get(inst.symbol, (None, None))
    volume = credible = None
    if okx is not None and bybit is not None and max(okx, bybit) > 0:
        volume = min(okx, bybit)
        credible = volume / max(okx, bybit) >= MIN_VOLUME_RATIO
    days = None if inst.listed_ms is None else (snap.now_ms - inst.listed_ms) // DAY_MS
    return CoinQuality(True, volume, days, credible)


@dataclass(frozen=True, slots=True)
class Skipped:
    """Kandydat, z którego nie da się złożyć okazji (np. brak bety); trafia do logu."""

    symbol: str
    family: str
    horizon: Horizon
    why: str


def opportunities(
    snap: Snapshot, costs: Costs = LAB_COSTS
) -> tuple[tuple[Opportunity, ...], tuple[Skipped, ...]]:
    """Okazje wszystkich par i horyzontów z ostatnich zamkniętych świec."""
    out: list[Opportunity] = []
    skipped: list[Skipped] = []
    # wejście z limitu (maker), wyjście w najgorszym razie po cenie rynkowej
    cost = _dec(costs.maker) + _dec(costs.taker) + _dec(costs.slippage)
    for inst in snap.instruments:
        found = list(_candidates(snap, inst))
        if not found:
            continue
        beta = beta_to_btc(snap.hours.get(inst.symbol), snap.hours.get(BTC))
        for horizon, c in found:
            if beta is None:
                skipped.append(Skipped(inst.symbol, c.family, horizon, "brak bety do BTC"))
                continue
            try:
                out.append(_opportunity(snap, inst, horizon, c, cost, beta))
            except ValueError as exc:
                skipped.append(Skipped(inst.symbol, c.family, horizon, str(exc)))
    return tuple(out), tuple(skipped)


def _opportunity(  # noqa: PLR0913, PLR0917
    snap: Snapshot,
    inst: LiveInstrument,
    horizon: Horizon,
    c: Candidate,
    cost: Decimal,
    beta: Decimal,
) -> Opportunity:
    reference = _dec(c.reference)
    return Opportunity(
        exchange=inst.exchange,
        market=inst.market,
        symbol=inst.symbol,
        family=c.family,
        horizon=horizon,
        direction=c.side,
        decided_ms=c.decided_ms,
        reference=reference,
        stop=_dec(c.stop),
        target_r=_dec(c.target_r),
        max_minutes=c.max_minutes,
        assessment=None,
        model=None,
        std_r=None,
        cost_fraction=cost,
        beta_btc=beta,
        group=GROUPS.get(inst.symbol.split("-")[0]),
        price_step=inst.price_step,
        lot_step=inst.lot_step,
        min_notional=inst.min_lot * reference,
        quality=quality(snap, inst),
    )


def _dec(value: float) -> Decimal:
    return Decimal(repr(float(value)))


def desk_prices(snap: Snapshot, desk: Desk) -> tuple[tuple[Minute, ...], tuple[Rate, ...]]:
    """Minuty i stawki fundingu, których transakcje biurka jeszcze nie widziały."""
    since: dict[str, int] = {}
    paid: dict[str, int] = {}
    for t in desk.trades:
        since[t.symbol] = min(t.next_ms, since.get(t.symbol, t.next_ms))
        if t.market == "perp":  # zlecenie może się wypełnić w pierwszej z nowych minut
            first = t.hours[0].ts_ms if t.hours else t.next_ms
            paid[t.symbol] = min(first, paid.get(t.symbol, first))
    for o in desk.owed:
        first = o.hours[0].ts_ms
        paid[o.symbol] = min(first, paid.get(o.symbol, first))
    minutes: list[Minute] = []
    rates: list[Rate] = []
    for symbol, first in since.items():
        frame = snap.minutes.get(symbol)
        if frame is not None:
            rows = frame.filter(pl.col("ts_ms") >= first).select(
                "ts_ms", "open", "high", "low", "close"
            )
            minutes += [Minute(symbol, int(r[0]), *(_dec(p) for p in r[1:])) for r in rows.rows()]
    for symbol, first in paid.items():
        funding = snap.funding.get(symbol)
        if funding is not None:
            known = funding.filter((pl.col("ts_ms") >= first) & (pl.col("ts_ms") <= snap.now_ms))
            rates += [
                Rate(symbol, int(ts) // MINUTE_MS * MINUTE_MS, _dec(v))
                for ts, v in known.select("ts_ms", "value").rows()
            ]
    return tuple(minutes), tuple(rates)


# --- reżim --------------------------------------------------------------------------------


def hourly_matrix(
    symbols: Sequence[str],
    hours: Mapping[str, pl.DataFrame],
    funding: Mapping[str, pl.DataFrame],
    grid: npt.NDArray[np.int64],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Ceny zamknięcia i stawki fundingu (godziny, pary) na siatce początków godzin.

    Ta sama funkcja przygotowuje dane do pomiaru na historii i do odczytu na żywo."""
    closes = np.full((len(grid), len(symbols)), np.nan)
    rates = np.full_like(closes, np.nan)
    for j, symbol in enumerate(symbols):
        frame = hours.get(symbol)
        if frame is not None and frame.height:
            ts: npt.NDArray[np.int64] = frame["ts_ms"].to_numpy()
            inside = (ts >= grid[0]) & (ts <= grid[-1]) & (ts % HOUR_MS == 0)
            closes[(ts[inside] - grid[0]) // HOUR_MS, j] = frame["close"].to_numpy()[inside]
        paid = funding.get(symbol)
        if paid is not None and paid.height:
            # to samo rozliczenie zapisane dwa razy (inne milisekundy) nie jest osobnym okresem
            f = paid.sort("ts_ms").filter(pl.col("ts_ms").diff().fill_null(HOUR_MS) >= HOUR_MS // 2)
            # stawka znana na końcu godziny; starsza niż doba już nic nie mówi
            at: npt.NDArray[np.int64] = f["ts_ms"].to_numpy()
            pos = np.searchsorted(at, grid + HOUR_MS, side="right") - 1
            ok = (pos >= 0) & (grid + HOUR_MS - at[np.maximum(pos, 0)] <= DAY_MS)
            rates[ok, j] = per_eight_hours(at, f["value"].to_numpy())[pos[ok]]
    return closes, rates


def per_eight_hours(
    at: npt.NDArray[np.int64], rates: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Stawki przeliczone na 8 h: część kontraktów rozlicza się co 4 h albo co godzinę. Okres to
    czas od poprzedniego rozliczenia; dłuższy niż 8 h to luka w danych, a nie okres."""
    if at.size < 2:  # noqa: PLR2004
        return rates
    gaps = np.diff(at)
    period = np.clip(np.concatenate([gaps[:1], gaps]), HOUR_MS, FUNDING_PERIOD_MS)
    return rates * (FUNDING_PERIOD_MS / period)


def regime_now(snap: Snapshot) -> Regime | None:
    """Reżim na żywo; `None` = nieznany, czyli odmowa. Detektor bez zaliczonego pomiaru
    (`MEASURED`) nie mówi nic."""
    return read_regime(snap) if VERSION == MEASURED else None


def read_regime(snap: Snapshot) -> Regime | None:
    """Odczyt z ostatniej zamkniętej godziny wszystkich par, bez pytania o zaliczony pomiar:
    dla `regime_now` i dla symulacji na historii."""
    if not snap.instruments:
        return None
    last = last_closed(snap.now_ms, HOUR_MS)
    grid = np.arange(last - (REGIME_HOURS - 1) * HOUR_MS, last + 1, HOUR_MS)
    symbols = [i.symbol for i in snap.instruments]
    closes, rates = hourly_matrix(symbols, snap.hours, snap.funding, grid)
    if np.mean(np.isfinite(closes[-1])) < MIN_FRESH_SHARE:
        return None  # świeża godzina tylko części rynku
    return current_regime(observations(closes, rates, last + HOUR_MS))
