"""Dziennik sygnałów „kontrakt z datą wygaśnięcia” (krok S26b; audyt 19.12.2026, F2: „FAQ
obiecuje: każdy zapisany i rozliczony publicznie”).

- **Zapis przed faktem:** pierwszy sygnał każdego kontraktu (`quarterly_views`, giełdy
  z `load_quarterlies`) z cen świecy zamkniętej w `as_of`; baza sprawdza, że zapis jest najpóźniej
  2 h po niej i przed wygaśnięciem (migracja 0027). Kolejne godziny tego samego kontraktu nie
  dają nowych wpisów (jeden plan na kontrakt).
- **Rozliczenie po wygaśnięciu:** zamknięcie spotu i kontraktu na świecy kończącej się w chwili
  wygaśnięcia (przybliżenie rozliczenia: giełda rozlicza po średniej indeksu z 07:30–08:00 UTC,
  a w tym oknie sprzedajesz spot; w teście S12a różnica najwyżej 0,08%). Wynik na nominał jednej
  nogi: kontrakt liniowy (Binance USDT-M) (S_wyj − S_wej + F_wej − F_wyj) / S_wej − koszty, jak
  w `ml/sygnaly/kwartalne_eksperyment.py`; odwrotny (Deribit, rozliczany w BTC/ETH)
  F_wej / S_wej · S_wyj / F_wyj − 1 − koszty, jak w `ml/sygnaly/s24_deribit.py` (cena rozliczenia
  przybliżona zamknięciem świecy wyjścia; audyt 21.12.2026, W2). Bez cen do 48 h po wygaśnięciu:
  `void`. Świecę wyjścia zapisuje ingest (`marketdata/_impl/quarterly.py`, pamięć kontraktów po
  wygaśnięciu; audyt K1).
- **Rozliczenie sprawdza baza** (audyt W1): wyzwalacz bierze ceny wyjścia z `futures_basis`
  i sam liczy wynik tym samym wzorem; `void` przyjmuje dopiero 48 h po wygaśnięciu i tylko bez
  świecy wyjścia. Błąd jednego wpisu nie zatrzymuje pozostałych (audyt D1).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, LiteralString, Protocol

from goatcash.signals._impl.carry import HOUR_MS
from goatcash.signals._impl.quarterly import (
    QuarterlyConfig,
    QuarterlyReader,
    QuarterlyRow,
    quarterly_views,
)
from goatcash.signals._impl.store import ReconnectingConnection

READ_BACK_MS = 3 * HOUR_MS  # świeże ceny: ostatnia świeca każdego kontraktu z 3 h
VOID_AFTER_MS = 48 * HOUR_MS
SETTLE_AFTER_MS = HOUR_MS  # świeca kończąca się w chwili wygaśnięcia jest już w bazie


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    exchange: str
    contract: str
    base: str
    contract_type: str
    expiry_ms: int
    as_of_ms: int
    spot: float
    future: float
    days: float
    locked: float
    annual: float
    cost: float
    status: str = "open"  # open, settled, void
    spot_exit: float | None = None
    future_exit: float | None = None
    realized: float | None = None
    settled_ms: int | None = None
    created_ms: int | None = None
    entry_id: int | None = None


def realized(e: LedgerEntry, spot_exit: float, future_exit: float) -> float:
    """Wynik na nominał jednej nogi po kosztach: liniowy jak w S12a, odwrotny jak w S24 (ten sam
    wzór liczy wyzwalacz bazy, migracja 0027)."""
    if e.contract_type == "inverse":
        return e.future / e.spot * (spot_exit / future_exit) - 1 - e.cost
    return (spot_exit - e.spot + e.future - future_exit) / e.spot - e.cost


@dataclass(frozen=True, slots=True)
class LedgerRun:
    recorded: int
    settled: int
    voided: int
    failed: tuple[str, ...] = ()  # wpisy, których zapis albo rozliczenie się nie udało


class QuarterlyLedgerStore(Protocol):
    def insert(self, e: LedgerEntry) -> bool:
        """Zapis wpisu; False, gdy kontrakt ma już wpis (idempotentnie)."""
        ...

    def open_entries(self) -> list[LedgerEntry]: ...

    def settle(self, e: LedgerEntry, status: str, spot: float | None, future: float | None) -> None:
        """Rozliczenie otwartego wpisu: `settled` z cenami wyjścia albo `void` bez cen."""
        ...

    def entries(self, limit: int) -> list[LedgerEntry]:
        """Wpisy od najnowszego."""
        ...

    def exit_row(self, e: LedgerEntry, quote: str) -> QuarterlyRow | None:
        """Świeca kontraktu kończąca się w chwili wygaśnięcia (ts = wygaśnięcie − 1 h)."""
        ...


class InMemoryQuarterlyLedger:
    def __init__(self, rows: Sequence[QuarterlyRow] = ()) -> None:
        self.items: list[LedgerEntry] = []
        self.rows = list(rows)

    def insert(self, e: LedgerEntry) -> bool:
        if any((x.exchange, x.contract) == (e.exchange, e.contract) for x in self.items):
            return False
        self.items.append(replace(e, entry_id=len(self.items) + 1))
        return True

    def open_entries(self) -> list[LedgerEntry]:
        return [x for x in self.items if x.status == "open"]

    def settle(self, e: LedgerEntry, status: str, spot: float | None, future: float | None) -> None:
        r = None if spot is None or future is None else realized(e, spot, future)
        self.items = [
            replace(x, status=status, spot_exit=spot, future_exit=future, realized=r)
            if x.entry_id == e.entry_id and x.status == "open"
            else x
            for x in self.items
        ]

    def entries(self, limit: int) -> list[LedgerEntry]:
        return sorted(self.items, key=lambda x: x.as_of_ms, reverse=True)[:limit]

    def exit_row(self, e: LedgerEntry, quote: str) -> QuarterlyRow | None:
        del quote
        return next(
            (r for r in self.rows if r.contract == e.contract and r.ts_ms + HOUR_MS == e.expiry_ms),
            None,
        )


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def _ms(d: datetime) -> int:
    return int(d.timestamp() * 1000)


_SELECT: LiteralString = (
    "SELECT entry_id, exchange, contract, base, contract_type, expiry_at, as_of, spot, future, "
    "days, locked, annual, cost, status, spot_exit, future_exit, realized, settled_at, "
    "created_at FROM quarterly_ledger"
)
_EXIT: LiteralString = (
    "SELECT a.symbol, f.contract, (extract(epoch FROM f.expiry) * 1000)::bigint, "
    "(extract(epoch FROM f.ts) * 1000)::bigint, f.spot, f.future FROM futures_basis f "
    "JOIN assets a ON a.asset_id = f.asset_id JOIN assets q ON q.asset_id = f.quote_asset_id "
    "WHERE f.exchange = %s AND f.contract = %s AND q.symbol = %s AND f.ts = %s"
)


def _entry(r: Sequence[Any]) -> LedgerEntry:
    return LedgerEntry(
        entry_id=int(r[0]),
        exchange=str(r[1]),
        contract=str(r[2]),
        base=str(r[3]),
        contract_type=str(r[4]),
        expiry_ms=_ms(r[5]),
        as_of_ms=_ms(r[6]),
        spot=float(r[7]),
        future=float(r[8]),
        days=float(r[9]),
        locked=float(r[10]),
        annual=float(r[11]),
        cost=float(r[12]),
        status=str(r[13]),
        spot_exit=None if r[14] is None else float(r[14]),
        future_exit=None if r[15] is None else float(r[15]),
        realized=None if r[16] is None else float(r[16]),
        settled_ms=None if r[17] is None else _ms(r[17]),
        created_ms=_ms(r[18]),
    )


class PostgresQuarterlyLedger:
    """Zapis kontem workera (INSERT bez chwili zapisu, UPDATE tylko rozliczenia), odczyt kontem
    api (SELECT)."""

    def __init__(self, db: ReconnectingConnection) -> None:
        self._db = db

    def insert(self, e: LedgerEntry) -> bool:
        sql: LiteralString = (
            "INSERT INTO quarterly_ledger (exchange, contract, base, contract_type, expiry_at, "
            "as_of, spot, future, days, locked, annual, cost, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'open') "
            "ON CONFLICT (exchange, contract) DO NOTHING RETURNING entry_id"
        )
        args = (
            e.exchange, e.contract, e.base, e.contract_type, _dt(e.expiry_ms), _dt(e.as_of_ms),
            e.spot, e.future, e.days, e.locked, e.annual, e.cost,
        )  # fmt: skip
        row = self._db.run(lambda c: c.execute(sql, args).fetchone())
        return row is not None

    def open_entries(self) -> list[LedgerEntry]:
        sql: LiteralString = _SELECT + " WHERE status = 'open'"
        return [_entry(r) for r in self._db.run(lambda c: c.execute(sql).fetchall())]

    def settle(self, e: LedgerEntry, status: str, spot: float | None, future: float | None) -> None:
        """Ceny wyjścia i wynik wpisuje wyzwalacz bazy z `futures_basis` (audyt W1); `spot`
        i `future` służą tylko magazynowi w pamięci."""
        del spot, future
        sql: LiteralString = (
            "UPDATE quarterly_ledger SET status = %s WHERE entry_id = %s AND status = 'open'"
        )
        self._db.run(lambda c: c.execute(sql, (status, e.entry_id)))

    def entries(self, limit: int) -> list[LedgerEntry]:
        sql: LiteralString = _SELECT + " ORDER BY as_of DESC LIMIT %s"
        return [_entry(r) for r in self._db.run(lambda c: c.execute(sql, (limit,)).fetchall())]

    def exit_row(self, e: LedgerEntry, quote: str) -> QuarterlyRow | None:
        args = (e.exchange, e.contract, quote, _dt(e.expiry_ms - HOUR_MS))
        r = self._db.run(lambda c: c.execute(_EXIT, args).fetchone())
        if r is None:
            return None
        return QuarterlyRow(str(r[0]), str(r[1]), int(r[2]), int(r[3]), float(r[4]), float(r[5]))


class QuarterlyLedgerJob:
    """Co godzinę: zapis nowych sygnałów (przed faktem) i rozliczenie wygasłych."""

    def __init__(
        self,
        cfgs: Sequence[QuarterlyConfig],
        reader: QuarterlyReader,
        store: QuarterlyLedgerStore,
        *,
        quote: str,
    ) -> None:
        self.cfgs = tuple(cfgs)
        self.reader = reader
        self.store = store
        self.quote = quote

    def run(self, now_ms: int) -> LedgerRun:
        recorded = 0
        failed: list[str] = []
        for cfg in self.cfgs:
            rows = self.reader.latest(self.quote, cfg.exchange, now_ms - READ_BACK_MS)
            for v in quarterly_views(cfg, rows, now_ms):
                if not v.signal:
                    continue
                e = LedgerEntry(
                    exchange=cfg.exchange,
                    contract=v.contract,
                    base=v.base,
                    contract_type=cfg.contract_type,
                    expiry_ms=v.expiry_ms,
                    as_of_ms=v.as_of_ms,
                    spot=v.spot,
                    future=v.future,
                    days=v.days,
                    locked=v.locked,
                    annual=v.annual,
                    cost=cfg.cost,
                )
                try:  # np. zapis tuż po granicy 2 h według zegara bazy: reszta idzie dalej
                    recorded += int(self.store.insert(e))
                except Exception as exc:
                    failed.append(f"{e.exchange}:{e.contract} zapis: {type(exc).__name__}")
        settled = voided = 0
        for e in self.store.open_entries():
            if now_ms < e.expiry_ms + SETTLE_AFTER_MS:
                continue
            try:
                row = self.store.exit_row(e, self.quote)
                if row is not None:
                    self.store.settle(e, "settled", row.spot, row.future)
                    settled += 1
                elif now_ms >= e.expiry_ms + VOID_AFTER_MS:
                    self.store.settle(e, "void", None, None)
                    voided += 1
            except Exception as exc:  # wraca w następnej godzinie
                failed.append(f"{e.exchange}:{e.contract} rozliczenie: {type(exc).__name__}")
        return LedgerRun(recorded, settled, voided, tuple(failed))
