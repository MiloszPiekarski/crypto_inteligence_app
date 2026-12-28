"""Proces uczenia, krok 1: wyniki rozliczonych sygnałów E19 jako zbiór uczący (E11a-1).

Źródło `signal_ledger`: Ledger sygnałów (`signals`, migracja 0010) po rozliczeniu (`closed_tp`,
`closed_sl`, `closed_time`; sygnał bez wejścia, `invalidated`, nie jest transakcją). Każdy
rozliczony sygnał daje jeden wiersz `trade_outcomes` (tylko do dopisywania, migracja 0030):

- **chwila decyzji** = `as_of` sygnału (plan zapisany przed faktem, CHECK w bazie);
- **cechy** tylko z planu (pewność, oczekiwany wynik, odległości strefy wejścia, stopu i celu
  od ceny, horyzont). Że plan był znany w chwili decyzji, gwarantuje baza, nie ten kod: konto
  worker nie ma UPDATE kolumn planu, a CHECK `signals_written_before` dopuszcza zapis najwyżej
  godzinę po `as_of`; `check_features` jest tu tylko wspólnym kształtem cech (recenzja, drobne 3);
- **reżim** ze świec 1 h zamkniętych najpóźniej w chwili decyzji (ta sama reguła co raport
  backtestu E11, `regime_labels`), tylko z pełnego okna 224 h przed decyzją: choćby jedna
  brakująca świeca albo za mało historii = `brak_historii`. Ceny w bieżącej wersji
  `candles_ref` (świeca poprawiona po decyzji zmienia reżim; wersje „jak wiedzieliśmy
  wtedy” z `candles_ref_versions` to osobny krok, ograniczenie jawne);
- **etykieta** z rozliczenia Ledgera (trzy bariery sygnału: cel 1 = 1, stop = −1, „zamknij
  najpóźniej” = 0), **wynik** = zwrot netto po kosztach z rozliczenia (`net`).

Konto bazy `goatcash_learning` (rola z migracji 0030 z logowaniem z `ensure-writer-role.sh
learning`): SELECT kolumn sygnałów, symboli aktywów i cen referencyjnych, INSERT kolumn
`trade_outcomes`; bez UPDATE i DELETE, bez tabel ryzyka i zleceń (G11a, F-24). Zbieranie jest
idempotentne: wiersz już zebrany pomija zapytanie (klucz `trade_outcomes`), a wyścig dwóch
procesów kończy `ON CONFLICT DO NOTHING`.
"""

from __future__ import annotations

import logging
import math
import os
import signal
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import FrameType
from typing import Any, Literal, LiteralString

import psycopg
from psycopg.types.json import Jsonb

from goatcash.backtest.api import Candle, regime_labels
from goatcash.learning._impl.outcomes import FeatureValue, Label, TradeOutcome, check_features
from goatcash.marketdata.api import HOUR_MS

log = logging.getLogger(__name__)

SOURCE = "signal_ledger"
STRATEGY_PREFIX = "e19."
# Ta sama reguła reżimu co raport backtestu: 224 świece (SMA 200 i nachylenie z 24 h).
REGIME_BARS = 224
BATCH = 200
INTERVAL_S = 600
MAX_FAILURES = 3  # tyle nieudanych obiegów z rzędu = wyjście z kodem 1 (widoczny restart)
HEARTBEAT = Path("/tmp/goatcash-learning.heartbeat")  # noqa: S108 (plik kontenera, healthcheck)
LABELS: Mapping[str, Label] = {"closed_tp": 1, "closed_sl": -1, "closed_time": 0}

# Rozliczone sygnały bez zebranego wyniku. Warunki wierszy, które ograniczenia `trade_outcomes`
# by odrzuciły (para spoza formatu, wynik poza (−10, 100), wyjście przed decyzją), są w zapytaniu:
# taki wiersz nie wraca w każdym obiegu i nie blokuje kolejnych.
PENDING_SQL: LiteralString = """
SELECT s.signal_type, s.side, s.as_of, s.exit_at, s.status, s.net, s.price, s.entry_low,
       s.entry_high, s.stop, s.target1, s.close_by, s.confidence, s.expected_net,
       s.asset_id, s.quote_asset_id, a.symbol || '/' || q.symbol AS pair
FROM signals s
JOIN assets a ON a.asset_id = s.asset_id
JOIN assets q ON q.asset_id = s.quote_asset_id
WHERE s.status IN ('closed_tp', 'closed_sl', 'closed_time')
  AND s.exit_at >= s.as_of
  AND s.net > -10 AND s.net < 100
  AND a.symbol ~ '^[A-Z0-9]{2,15}$' AND q.symbol ~ '^[A-Z0-9]{2,15}$'
  AND s.signal_type ~ '^H[0-9]+_k[0-9.]+$' AND length(s.signal_type) <= 76
  AND NOT EXISTS (
      SELECT FROM trade_outcomes o
      WHERE o.source = 'signal_ledger'
        AND o.strategy_id = 'e19.' || lower(s.signal_type)
        AND o.pair = a.symbol || '/' || q.symbol
        AND o.side = s.side
        AND o.decision_at = s.as_of)
ORDER BY s.exit_at, s.signal_id
LIMIT %(limit)s
"""

# Świece zamknięte najpóźniej w chwili decyzji (`ts + 1 h <= as_of`), najnowsze 224.
CANDLES_SQL: LiteralString = """
SELECT ts, open, high, low, close, volume FROM (
    SELECT ts, open, high, low, close, volume
    FROM candles_ref
    WHERE asset_id = %(asset)s AND quote_asset_id = %(quote)s AND timeframe = '1h'
      AND ts <= %(as_of)s - interval '1 hour'
      AND ts > %(as_of)s - interval '225 hours'
    ORDER BY ts DESC
    LIMIT %(bars)s
) c ORDER BY ts
"""

INSERT_SQL: LiteralString = """
INSERT INTO trade_outcomes (source, strategy_id, pair, side, decision_at, exit_at, regime,
                            features, net_return, label)
VALUES (%(source)s, %(strategy_id)s, %(pair)s, %(side)s, %(decision_at)s, %(exit_at)s,
        %(regime)s, %(features)s, %(net_return)s, %(label)s)
ON CONFLICT DO NOTHING
"""


@dataclass(frozen=True, slots=True)
class SettledSignal:
    """Rozliczony sygnał Ledgera (kolumny planu i rozliczenia)."""

    signal_type: str
    side: Literal["long", "short"]
    as_of: datetime
    exit_at: datetime
    status: str
    net: float
    price: float
    entry_low: float
    entry_high: float
    stop: float
    target1: float
    close_by: datetime
    confidence: float
    expected_net: float
    pair: str


def _ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def signal_features(s: SettledSignal) -> dict[str, FeatureValue]:
    """Cechy z planu sygnału: wszystkie znane w chwili decyzji (`as_of`)."""
    known = _ms(s.as_of)
    values = {
        "confidence": s.confidence,
        "expected_net": s.expected_net,
        "entry_mid_dist": (s.entry_low + s.entry_high) / 2 / s.price - 1,
        "stop_dist": abs(s.stop / s.price - 1),
        "target1_dist": abs(s.target1 / s.price - 1),
        "horizon_h": (s.close_by - s.as_of).total_seconds() / 3600,
    }
    return {k: FeatureValue(v, known) for k, v in values.items() if math.isfinite(v)}


def regime_at(history: Sequence[Candle], decision_ms: int) -> str:
    """Reżim w chwili decyzji ze świec zamkniętych najpóźniej wtedy (reguła raportu E11)."""
    closed = [c for c in history if c.ts_ms + HOUR_MS <= decision_ms]
    # ciągłe okno bez tolerancji luk: 224 świece kończące się ostatnią godziną zamkniętą
    # w chwili decyzji (świece mają różne `ts` co godzinę, więc 224 świece od `anchor - 223 h`
    # do `anchor` to dokładnie pełne okno; recenzja, U2)
    anchor = decision_ms // HOUR_MS * HOUR_MS - HOUR_MS
    first = anchor - (REGIME_BARS - 1) * HOUR_MS
    if len(closed) < REGIME_BARS or closed[-REGIME_BARS].ts_ms < first:
        return "brak_historii"
    # `regime_labels` etykietuje świece `candles` zamknięciami sprzed nich; świeca decyzji jest
    # tu tylko miejscem na etykietę (jej ceny nie wchodzą do reguły).
    last = closed[-1]
    probe = Candle(decision_ms, last.close, last.close, last.close, last.close, 0.0)
    return regime_labels(closed, [probe])[0]


def outcome_from_signal(s: SettledSignal, history: Sequence[Candle]) -> TradeOutcome:
    """Wynik transakcji z rozliczonego sygnału (etykieta i wynik z rozliczenia Ledgera)."""
    label = LABELS.get(s.status)
    if label is None:
        raise ValueError(f"sygnał bez rozliczenia transakcji: {s.status}")
    decision = _ms(s.as_of)
    return TradeOutcome(
        source=SOURCE,
        strategy_id=STRATEGY_PREFIX + s.signal_type.lower(),
        pair=s.pair,
        side=s.side,
        decision_ms=decision,
        exit_ms=_ms(s.exit_at),
        regime=regime_at(history, decision),
        features=check_features(signal_features(s), decision),
        net_return=s.net,
        label=label,
    )


def _row(o: TradeOutcome, s: SettledSignal) -> dict[str, Any]:
    return {
        "source": o.source,
        "strategy_id": o.strategy_id,
        "pair": o.pair,
        "side": o.side,
        "decision_at": s.as_of,
        "exit_at": s.exit_at,
        "regime": o.regime,
        "features": Jsonb(dict(o.features)),
        "net_return": o.net_return,
        "label": o.label,
    }


def collect_once(conn: psycopg.Connection[Any], *, limit: int = BATCH) -> int:
    """Jeden obieg: do `limit` rozliczonych sygnałów bez wyniku → `trade_outcomes`. Zwraca
    liczbę zapisanych wierszy (0 = nic nowego). Jedna transakcja na obieg."""
    written = 0
    with conn.transaction():
        rows = conn.execute(PENDING_SQL, {"limit": limit}).fetchall()
        for r in rows:
            s = SettledSignal(
                signal_type=r[0], side=r[1], as_of=r[2], exit_at=r[3], status=r[4],
                net=float(r[5]), price=float(r[6]), entry_low=float(r[7]),
                entry_high=float(r[8]), stop=float(r[9]), target1=float(r[10]),
                close_by=r[11], confidence=float(r[12]), expected_net=float(r[13]),
                pair=r[16],
            )  # fmt: skip
            history = [
                Candle(_ms(c[0]), float(c[1]), float(c[2]), float(c[3]), float(c[4]), float(c[5]))
                for c in conn.execute(
                    CANDLES_SQL,
                    {"asset": r[14], "quote": r[15], "as_of": s.as_of, "bars": REGIME_BARS},
                ).fetchall()
            ]
            o = outcome_from_signal(s, history)
            cur = conn.execute(INSERT_SQL, _row(o, s))
            written += cur.rowcount
    return written


class _Stop:
    def __init__(self) -> None:
        self.requested = False

    def __call__(self, signum: int, frame: FrameType | None) -> None:
        del signum, frame
        self.requested = True


def run(
    connect: Callable[[], psycopg.Connection[Any]],
    *,
    interval_s: float = INTERVAL_S,
    heartbeat: Path = HEARTBEAT,
    sleep: Callable[[float], None] = time.sleep,
    stop: Callable[[], bool] | None = None,
) -> None:
    """Pętla procesu: obieg co `interval_s` s z nowym połączeniem. Heartbeat tylko po udanym
    obiegu; nieudany obieg (dowolny wyjątek, log samej nazwy klasy, bez treści z danymi)
    czeka na następny, a `MAX_FAILURES` z rzędu kończy proces kodem 1, żeby trwałe utknięcie
    (złe hasło, brak uprawnienia, zatruty wiersz) było widać jako restarty i brak heartbeatu,
    a nie zdrowy kontener bez postępu (recenzja W1, W2)."""
    flag = _Stop()
    if stop is None:
        signal.signal(signal.SIGTERM, flag)
        signal.signal(signal.SIGINT, flag)
        stop = lambda: flag.requested  # noqa: E731
    failures = 0
    while not stop():
        try:
            with connect() as conn:
                n = collect_once(conn)
                while n == BATCH and not stop():  # zaległości: kolejne partie od razu
                    heartbeat.touch()
                    n = collect_once(conn)
            log.info("learning: zebrane wyniki sygnałów (ostatnia partia %d)", n)
            heartbeat.touch()
            failures = 0
        except Exception as e:  # granica obiegu; trwały błąd: MAX_FAILURES
            failures += 1
            log.warning("learning: błąd obiegu (%s), %d z rzędu", type(e).__name__, failures)
            if failures >= MAX_FAILURES:
                raise SystemExit(1) from None
        waited = 0.0
        while waited < interval_s and not stop():
            sleep(min(5.0, interval_s - waited))
            waited += 5.0


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ.get("GOATCASH_DATABASE_URL", "")
    if not url:
        raise SystemExit("brak GOATCASH_DATABASE_URL")
    run(lambda: psycopg.connect(url, application_name="goatcash-learning", connect_timeout=10))
