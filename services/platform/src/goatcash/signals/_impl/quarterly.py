"""Plan „kup spot, sprzedaj kontrakt kwartalny, trzymaj do wygaśnięcia” (krok S12a, decyzja S28).

Zysk jest znany przy wejściu: premia kontraktu F / S − 1 minus koszty (0,27%: spot 0,1% × 2,
kontrakt 0,02% zleceniem z limitem i 0,05% opłaty za rozliczenie), bo w dniu wygaśnięcia
kontrakt rozlicza się po średniej indeksu (kilka giełd) z 07:30–08:00 UTC, a w tym oknie
sprzedajesz spot (w teście różnica od ceny rozliczenia najwyżej 0,08%). Sygnał tylko przy
premii po kosztach co najmniej 5% w skali roku i 14–120 dniach do wygaśnięcia: w teście na
archiwum Binance (`ml/sygnaly/kwartalne_eksperyment.py`, wynik w `config/kwartalne.json`) taki
plan dał zysk w 100% wejść (próg ustalony na tych samych danych). Bez świeżych cen (starszych
niż 2 h od zamknięcia świecy) planu nie ma.

Od S25 (decyzja S45) ta sama reguła działa też na Deribit (`config/kwartalne-deribit.json`,
wynik testu S24): kontrakty miesięczne i kwartalne rozliczane w BTC/ETH („odwrotne”). Kupujesz
B = N / F BTC i sprzedajesz kontrakt o wartości N USD; zysk zamknięty przy wejściu jest ten sam
(F / S − 1 − koszty), a depozyt w BTC na Deribit nie wymaga dopłat (stan konta N / F_t BTC).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Any, Literal, LiteralString, Protocol, cast

import psycopg

from goatcash.signals._impl.carry import DAY_MS, HOUR_MS
from goatcash.signals._impl.store import ReconnectingConnection, make_connector

STALE_MS = 2 * HOUR_MS
NoSignal = Literal["ponizej_progu", "za_krotko", "za_dlugo"]
ContractType = Literal["linear", "inverse"]
CONFIGS = ("kwartalne.json", "kwartalne-deribit.json")  # Binance (S12a), Deribit (S24, S25)


@dataclass(frozen=True, slots=True)
class QuarterlyConfig:
    exchange: str
    contract_type: ContractType  # linear: USDT-M (Binance); inverse: rozliczany w BTC/ETH
    cost: float
    threshold_annual: float
    min_days: int
    max_days: int
    test_entries: int
    test_contracts: int
    test_positive: float
    test_mean: float
    test_min: float
    test_worst_short: float  # najgorszy ruch przeciw krótkiej nodze w teście (dolne oszacowanie)
    test_exit_gap: float  # najwięcej: sprzedaż spotu w oknie rozliczenia vs cena rozliczenia
    period_from: date
    period_to: date
    # Deribit (S25, recenzja B1/B2): część wartości kontraktu sprzedawana w oknie rozliczenia;
    # reszta zostaje jako depozyt i idzie do sprzedaży po rozliczeniu (Binance: całość w oknie)
    exit_in_window: float | None = None


def load_quarterly(name: str = CONFIGS[0]) -> QuarterlyConfig:
    text = files("goatcash.signals").joinpath(f"config/{name}").read_text("utf-8")
    doc = cast(dict[str, Any], json.loads(text))
    t = cast(dict[str, Any], doc["test"])
    per = cast(dict[str, str], doc["period"])
    kind = str(doc.get("contract_type", "linear"))
    if kind not in ("linear", "inverse"):
        raise ValueError(f"{name}: nieznany contract_type {kind!r}")
    return QuarterlyConfig(
        exchange=str(doc["exchange"]),
        contract_type=kind,
        cost=float(doc["cost"]),
        threshold_annual=float(doc["threshold_annual"]),
        min_days=int(doc["min_days"]),
        max_days=int(doc["max_days"]),
        test_entries=int(t["entries"]),
        test_contracts=int(t["contracts"]),
        test_positive=float(t["realized_positive"]),
        test_mean=float(t["realized_mean"]),
        test_min=float(t["realized_min"]),
        test_worst_short=float(t["worst_short_max"]),
        test_exit_gap=float(t["exit_gap_max"]),
        period_from=date.fromisoformat(per["from"]),
        period_to=date.fromisoformat(per["to"]),
        exit_in_window=float(doc["exit_in_window"]) if "exit_in_window" in doc else None,
    )


def load_quarterlies() -> tuple[QuarterlyConfig, ...]:
    """Konfiguracje wszystkich giełd z typem „kontrakt z datą wygaśnięcia” (S12a, S25)."""
    return tuple(load_quarterly(n) for n in CONFIGS)


@dataclass(frozen=True, slots=True)
class QuarterlyRow:
    base: str
    contract: str
    expiry_ms: int
    ts_ms: int  # początek świecy 1 h
    spot: float
    future: float


@dataclass(frozen=True, slots=True)
class QuarterlyView:
    base: str
    contract: str
    expiry_ms: int
    as_of_ms: int  # zamknięcie świecy, z której są ceny
    spot: float
    future: float
    days: float  # do wygaśnięcia od `as_of_ms`
    premium: float  # F / S − 1
    locked: float  # premia − koszty: zysk do wygaśnięcia na nominał jednej nogi
    annual: float  # `locked` w skali roku
    signal: bool
    no_signal: NoSignal | None


def quarterly_views(
    cfg: QuarterlyConfig, rows: Sequence[QuarterlyRow], now_ms: int
) -> list[QuarterlyView]:
    """Najnowsza świeża obserwacja każdego kontraktu jako plan albo „brak sygnału” z powodem."""
    latest: dict[str, QuarterlyRow] = {}
    for r in rows:
        if r.ts_ms + HOUR_MS <= now_ms and (
            r.contract not in latest or r.ts_ms > latest[r.contract].ts_ms
        ):
            latest[r.contract] = r
    out: list[QuarterlyView] = []
    for r in sorted(latest.values(), key=lambda x: (x.base, x.expiry_ms)):
        as_of = r.ts_ms + HOUR_MS
        if now_ms - as_of > STALE_MS or r.spot <= 0 or r.future <= 0 or r.expiry_ms <= as_of:
            continue
        days = (r.expiry_ms - as_of) / DAY_MS
        premium = r.future / r.spot - 1
        locked = premium - cfg.cost
        annual = locked * 365 / days
        reason: NoSignal | None = None
        if days < cfg.min_days:
            reason = "za_krotko"
        elif days > cfg.max_days:
            reason = "za_dlugo"
        elif annual < cfg.threshold_annual:
            reason = "ponizej_progu"
        out.append(
            QuarterlyView(
                r.base, r.contract, r.expiry_ms, as_of, r.spot, r.future, days, premium,
                locked, annual, reason is None, reason,
            )
        )  # fmt: skip
    return out


class QuarterlyReader(Protocol):
    def latest(self, quote: str, exchange: str, since_ms: int) -> list[QuarterlyRow]:
        """Obserwacje kontraktów od `since_ms` (wystarczy najnowsza każdego kontraktu)."""
        ...


class InMemoryQuarterlyReader:
    """Wiersze jednej giełdy (domyślnie Binance); dla innej giełdy pusto (S25)."""

    def __init__(self, rows: Sequence[QuarterlyRow], exchange: str = "binance") -> None:
        self._rows = list(rows)
        self._exchange = exchange

    def latest(self, quote: str, exchange: str, since_ms: int) -> list[QuarterlyRow]:
        if exchange != self._exchange:
            return []
        return [r for r in self._rows if r.ts_ms >= since_ms]


_LATEST: LiteralString = (
    "SELECT DISTINCT ON (f.contract) a.symbol, f.contract, "
    "(extract(epoch FROM f.expiry) * 1000)::bigint, (extract(epoch FROM f.ts) * 1000)::bigint, "
    "f.spot, f.future FROM futures_basis f JOIN assets a ON a.asset_id = f.asset_id "
    "JOIN assets q ON q.asset_id = f.quote_asset_id "
    "WHERE f.exchange = %(ex)s AND q.symbol = %(quote)s AND f.ts >= %(since)s "
    "ORDER BY f.contract, f.ts DESC"
)


class PostgresQuarterlyReader:
    """Odczyt kontem api (SELECT na `futures_basis`), tylko do odczytu."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._db = ReconnectingConnection(connect)

    @classmethod
    def from_url(cls, url: str) -> PostgresQuarterlyReader:
        return cls(make_connector(url, read_only=True))

    @classmethod
    def on(cls, db: ReconnectingConnection) -> PostgresQuarterlyReader:
        """Odczyt na istniejącym połączeniu (worker: dziennik kwartalny S26b, konto worker)."""
        reader = cls.__new__(cls)
        reader._db = db
        return reader

    def close(self) -> None:
        self._db.close()

    def latest(self, quote: str, exchange: str, since_ms: int) -> list[QuarterlyRow]:
        from datetime import UTC, datetime  # noqa: PLC0415

        params = {
            "ex": exchange,
            "quote": quote,
            "since": datetime.fromtimestamp(since_ms / 1000, UTC),
        }

        def op(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
            return conn.execute(_LATEST, params).fetchall()

        return [
            QuarterlyRow(str(b), str(c), int(e), int(t), float(s), float(f))
            for b, c, e, t, s, f in self._db.run(op)
        ]
