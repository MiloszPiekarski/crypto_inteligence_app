"""Pobieranie świec: uzupełnianie historii z punktami kontrolnymi, luki i raport danych.

Roadmapa E4, punkty 4, 5 i 9 ścieżki pracy. Jedna ścieżka kodu dla historii i pracy
bieżącej: `backfill_pair` przetwarza okna od punktu kontrolnego do ostatniej zamkniętej
świecy, więc uruchomione co godzinę po prostu dopisuje nowe świece.

Okno = świece obu giełd z przedziału → kontrola jakości → cena referencyjna → jeden
zapis atomowy razem z punktem kontrolnym. Przerwanie (wyjątek, restart procesu) w środku
okna nie zostawia połowy zapisu, a kolejne uruchomienie zaczyna od tego samego okna.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from goatcash.marketdata._impl.dq import (
    GAP_EXCHANGE,
    GAP_OURS,
    DqConfig,
    DqEvent,
    PairDq,
    is_stale,
)
from goatcash.marketdata._impl.events import OutboxEvent, candle_closed
from goatcash.marketdata._impl.gaps import ClassifiedGap, classify_gap, completeness, find_gaps
from goatcash.marketdata._impl.refprice import reference_candles
from goatcash.marketdata._impl.sources import MarketDataSource, SourceUnavailableError
from goatcash.marketdata._impl.store import (
    BACKFILL_JOB,
    HISTORY_JOB,
    Checkpoint,
    CommitBatch,
    MarketStore,
    exchange_gap_ts,
)
from goatcash.marketdata._impl.types import HOUR_MS, Candle, TimeRange, ms_to_datetime
from goatcash.marketdata._impl.universe import Universe

# Okno przetwarzania: 1000 świec 1 h (OKX: 10 zapytań po 100, Bybit: 1 zapytanie).
WINDOW_MS = 1000 * HOUR_MS
# candle.closed tylko dla świec z ostatniej doby: zdarzenie oznacza nową świecę dla
# konsumentów bieżących (E5+); historię czytają oni z bazy (ADR-0003: historia w Postgresie).
LIVE_WINDOW_MS = 24 * HOUR_MS
# Luka „po stronie giełdy” młodsza niż 7 dni jest sprawdzana ponownie co cykl: giełda potrafi
# udostępnić świecę z opóźnieniem, a jedno zapytanie tuż po pobraniu nie przesądza, że jej nie
# będzie (audyt E4, ustalenie 2, 19.12.2026). Starsze luki są ostateczne.
GAP_RECHECK_MS = 7 * 24 * HOUR_MS
# Historia wstecz (E4-6): okna na jeden cykl godzinowy na parę (OKX: 10 zapytań na okno 1000 h)
HISTORY_WINDOWS = 3
# Świece odrzucone przez DQ (błąd pojedynczej świecy giełdy): nie są odpytywane ponownie co
# cykl (audyt E4, ustalenie 3); raport liczy je osobno (`rejected`).
REJECT_KINDS = ("nonpositive_price", "ohlc_inconsistent", "negative_volume")


def _gap_count(event: DqEvent) -> int:
    return int(event.details.get("count", "1"))


def last_closed_end(now_ms: int) -> int:
    """Koniec (wyłączny) przedziału świec 1 h zamkniętych w chwili `now_ms`."""
    return (now_ms // HOUR_MS) * HOUR_MS


@dataclass(slots=True)
class Ingest:
    store: MarketStore
    sources: Mapping[str, MarketDataSource]
    universe: Universe
    producer: str
    now_ms: Callable[[], int] = field(default=lambda: int(time.time() * 1000))
    dq_config: DqConfig = field(default_factory=DqConfig)
    window_ms: int = WINDOW_MS
    # Giełdy, które w ostatnim `backfill_pair` nie odpowiedziały: „PARA@giełda” → błąd (do logu
    # i wyniku cyklu; para idzie dalej z pozostałymi giełdami).
    source_failures: dict[str, str] = field(default_factory=dict[str, str])
    instrument_ids: dict[tuple[str, str], int] = field(default_factory=dict[tuple[str, str], int])

    @property
    def exchanges(self) -> tuple[str, ...]:
        return self.universe.exchanges

    def setup_instruments(self) -> dict[tuple[str, str], int]:
        """Instrumenty z giełd (precyzja) zapisane w bazie; para musi być na obu giełdach."""
        infos = [
            i for ex in self.exchanges for i in self.sources[ex].instruments(self.universe.symbols)
        ]
        for symbol in self.universe.symbols:
            missing = [
                ex
                for ex in self.exchanges
                if (ex, symbol) not in {(i.exchange, i.symbol) for i in infos}
            ]
            if missing:
                raise RuntimeError(f"para {symbol} niedostępna na: {', '.join(missing)}")
        self.instrument_ids = self.store.ensure_instruments(self.universe, infos)
        return self.instrument_ids

    def _outbox(self, candles: Sequence[Candle], now: int) -> list[OutboxEvent]:
        return [
            candle_closed(
                c,
                self.instrument_ids[(c.exchange, c.symbol)],
                source=f"{c.exchange}-rest",
                now_ms=now,
            )
            for c in candles
            if c.ts_ms >= now - LIVE_WINDOW_MS
        ]

    def _dq(self, symbol: str, before_ms: int) -> PairDq:
        dq = PairDq(self.exchanges, self.dq_config)
        for ex in self.exchanges:
            # dobre świece okna stóp zwrotu i oznaczone pomiędzy nimi (zapas na serię oznaczeń)
            history, flagged = self.store.recent(ex, symbol, before_ms, 3 * self.dq_config.window)
            dq.warm_up(ex, history, flagged)
        return dq

    def backfill_pair(self, symbol: str) -> int:
        """Od punktu kontrolnego do ostatniej zamkniętej świecy; zwraca liczbę zapisanych."""
        now = self.now_ms()
        end = last_closed_end(now)
        for key in [k for k in self.source_failures if k.startswith(f"{symbol}@")]:
            del self.source_failures[key]
        cp = self.store.checkpoint(BACKFILL_JOB, symbol)
        cursor = cp.cursor_ms if cp else self.universe.start_ms
        dq = self._dq(symbol, cursor)
        written = 0
        while cursor < end:
            window = TimeRange(cursor, min(cursor + self.window_ms, end))
            fetched = self._fetch_available(symbol, window)
            result = dq.process(fetched)
            self.store.commit(
                CommitBatch(
                    candles=result.accepted,
                    flagged=result.flagged,
                    events=result.events,
                    refs=reference_candles(result.good()),
                    outbox=self._outbox(result.accepted, now),
                    checkpoint=Checkpoint(BACKFILL_JOB, symbol, window.end_ms),
                )
            )
            written += len(result.accepted)
            cursor = window.end_ms
        return written

    def backfill_history(self, symbol: str, max_windows: int = HISTORY_WINDOWS) -> int:
        """Historia wstecz od najstarszej zapisanej świecy do `universe.history_from_ms` (E4-6).

        Najwyżej `max_windows` okien na wywołanie (praca rozłożona na cykle), kursor w punkcie
        kontrolnym `HISTORY_JOB` (wznawialne). Okno, w którym żadna giełda nie ma świec, kończy
        historię pary (para notowana później); wtedy kursor = `history_from_ms`. Te same reguły
        DQ i cena referencyjna co przy pobieraniu w przód; bez `candle.closed` (to przeszłość).
        Zwraca liczbę zapisanych świec.
        """
        target = self.universe.history_from_ms
        if target is None:
            return 0
        cp = self.store.checkpoint(HISTORY_JOB, symbol)
        if cp is not None:
            cursor = cp.cursor_ms
        else:
            firsts = [
                f for ex in self.exchanges if (f := self.store.first_ts(ex, symbol)) is not None
            ]
            if not firsts:
                return 0  # najpierw pobieranie w przód
            cursor = min(firsts)
        written = 0
        for _ in range(max_windows):
            if cursor <= target:
                break
            window = TimeRange(max(target, cursor - self.window_ms), cursor)
            fetched = self._fetch_available(symbol, window)
            dq = self._dq(symbol, window.start_ms)
            result = dq.process(fetched)
            next_cursor = window.start_ms if fetched else target
            self.store.commit(
                CommitBatch(
                    candles=result.accepted,
                    flagged=result.flagged,
                    events=result.events,
                    refs=reference_candles(result.good()),
                    checkpoint=Checkpoint(HISTORY_JOB, symbol, next_cursor),
                )
            )
            written += len(result.accepted)
            cursor = next_cursor
        return written

    def _fetch_available(self, symbol: str, window: TimeRange) -> list[Candle]:
        """Świece okna ze wszystkich giełd, które odpowiadają (audyt E4, ustalenie 4).

        Awaria jednej giełdy nie zatrzymuje pary: okno idzie dalej z pozostałymi (cena
        referencyjna z jednego źródła z adnotacją), a brakujące świece niedostępnej giełdy
        uzupełnia potem `repair_gaps` jako lukę naszą (wtedy cena referencyjna dostaje nową
        wersję z obu źródeł, E4-16). Gdy nie odpowiada żadna giełda, okno wraca w kolejnym cyklu.
        """
        fetched: list[Candle] = []
        failures: list[SourceUnavailableError] = []
        for ex in self.exchanges:
            try:
                fetched.extend(self.sources[ex].candles(symbol, self.universe.timeframe, window))
            except SourceUnavailableError as exc:
                failures.append(exc)
                self.source_failures[f"{symbol}@{ex}"] = f"{type(exc).__name__}: {exc}"
        if len(failures) == len(self.exchanges):
            raise failures[-1]
        return fetched

    def repair_gaps(self, symbol: str, exchange: str) -> list[ClassifiedGap]:
        """Wykrywa luki od pierwszej świecy do punktu kontrolnego, klasyfikuje i uzupełnia.

        Luki po stronie giełdy starsze niż `GAP_RECHECK_MS` i świece odrzucone przez DQ nie są
        odpytywane ponownie; młodsze luki giełdy są sprawdzane co cykl, a zdarzenie luki giełdy
        jest zapisywane raz (bez powtórzeń w kolejnych cyklach). Zwraca nowe fragmenty.
        """
        cp = self.store.checkpoint(BACKFILL_JOB, symbol)
        # Od pierwszej świecy pary na którejkolwiek giełdzie: giełda niedostępna przy pierwszym
        # pobieraniu (para szła dalej z drugą) nie ma jeszcze żadnej świecy, a jej brakujące
        # godziny też trzeba sprawdzić (niezależna recenzja E4-16, ustalenie 2).
        firsts = [f for ex in self.exchanges if (f := self.store.first_ts(ex, symbol)) is not None]
        if cp is None or not firsts:
            return []
        span = TimeRange(min(firsts), cp.cursor_ms)
        gap_events = self.store.events(exchange, symbol, [GAP_EXCHANGE])
        recorded = exchange_gap_ts(gap_events)
        recheck_from = self.now_ms() - GAP_RECHECK_MS
        final = exchange_gap_ts(
            e for e in gap_events if e.ts_ms + _gap_count(e) * HOUR_MS <= recheck_from
        )
        rejected = {e.ts_ms for e in self.store.events(exchange, symbol, REJECT_KINDS)}
        present = self.store.present_ts(exchange, symbol, span) | final | rejected
        source = self.sources[exchange]
        parts: list[ClassifiedGap] = []
        for gap in find_gaps(present, span, HOUR_MS):
            for part in classify_gap(
                gap, lambda r: source.candles(symbol, self.universe.timeframe, r), HOUR_MS
            ):
                pieces = [part]
                if part.kind == "exchange":  # zdarzenie tylko dla godzin jeszcze niezapisanych
                    window = TimeRange(part.start_ms, part.end_ms)
                    pieces = [
                        ClassifiedGap(g.start_ms, g.end_ms, "exchange", ())
                        for g in find_gaps(recorded, window, HOUR_MS)
                    ]
                for piece in pieces:
                    self._commit_gap_part(symbol, exchange, piece)
                    parts.append(piece)
        return parts

    def _commit_gap_part(self, symbol: str, exchange: str, part: ClassifiedGap) -> None:
        count = (part.end_ms - part.start_ms) // HOUR_MS
        details = {
            "end": ms_to_datetime(part.end_ms).isoformat(),
            "count": str(count),
        }
        if part.kind == "exchange":
            event = DqEvent(exchange, symbol, part.start_ms, GAP_EXCHANGE, "flagged", details)
            self.store.commit(CommitBatch(events=[event]))
            return
        ts_list = [c.ts_ms for c in part.candles]
        context = self.store.good_at(symbol, ts_list)
        dq = self._dq(symbol, part.start_ms)
        result = dq.process(part.candles, context)
        good = result.good() + [c for by_ex in context.values() for c in by_ex.values()]
        repaired = DqEvent(
            exchange,
            symbol,
            part.start_ms,
            GAP_OURS,
            "repaired",
            {**details, "stored": str(len(result.accepted))},
        )
        self.store.commit(
            CommitBatch(
                candles=result.accepted,
                flagged=result.flagged,
                events=[*result.events, repaired],
                refs=reference_candles(good),
                outbox=self._outbox(result.accepted, self.now_ms()),
            )
        )


@dataclass(frozen=True, slots=True)
class InstrumentReport:
    """Kompletność i luki jednego instrumentu (giełda, para) do raportu danych G4p."""

    exchange: str
    symbol: str
    first_ts_ms: int | None
    end_ms: int
    expected: int
    stored: int
    exchange_missing: int
    unexplained: tuple[int, ...]  # brakujące świece bez klasyfikacji (kryterium: 0)
    rejected: int  # brakujące, bo giełda dała błędną świecę (odrzucona przez DQ)
    completeness: float
    stale: bool
    last_ts_ms: int | None = None  # ostatnia zapisana świeca


def instrument_report(
    store: MarketStore, exchange: str, symbol: str, now_ms: int, since_ms: int | None = None
) -> InstrumentReport:
    """Raport: oczekiwane od pierwszej świecy udostępnionej przez giełdę do punktu kontrolnego.

    Każda brakująca świeca musi być opisana: luka po stronie giełdy (potwierdzona ponownym
    zapytaniem) albo świeca odrzucona przez DQ; reszta to `unexplained`. `since_ms`: tylko
    świece od tej chwili (kryterium G4: kompletność za ostatnie 30 dni).
    """
    cp = store.checkpoint(BACKFILL_JOB, symbol)
    first = store.first_ts(exchange, symbol)
    end = cp.cursor_ms if cp else 0
    if first is None or cp is None:
        return InstrumentReport(exchange, symbol, None, end, 0, 0, 0, (), 0, 0.0, True)
    # początek okna wyrównany w górę do pełnej godziny (oczekiwane chwile = chwile świec)
    aligned = None if since_ms is None else -(-since_ms // HOUR_MS) * HOUR_MS
    start = first if aligned is None else max(first, aligned)
    span = TimeRange(start, max(start, end))
    expected = range(start, end, HOUR_MS)
    present = store.present_ts(exchange, symbol, span)
    # Świeca z luki giełdy, która później się pojawiła, liczy się jako zapisana, nie brakująca.
    gap_ts = (
        exchange_gap_ts(store.events(exchange, symbol, [GAP_EXCHANGE])) & set(expected)
    ) - present
    rejected_ts = {
        e.ts_ms for e in store.events(exchange, symbol, REJECT_KINDS) if e.ts_ms not in present
    }
    missing = set(expected) - present
    unexplained = tuple(sorted(missing - gap_ts - rejected_ts))
    stored = len(present)
    return InstrumentReport(
        exchange=exchange,
        symbol=symbol,
        first_ts_ms=first,
        end_ms=end,
        expected=len(expected),
        stored=stored,
        exchange_missing=len(gap_ts),
        unexplained=unexplained,
        rejected=len(rejected_ts & missing),
        completeness=completeness(len(expected), stored, len(gap_ts)),
        stale=is_stale(max(present) if present else None, now_ms),
        last_ts_ms=max(present) if present else None,
    )
