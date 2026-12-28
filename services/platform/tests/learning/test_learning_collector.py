"""Proces uczenia E11a, krok 1: wyniki rozliczonych sygnałów E19 jako zbiór uczący (bez bazy;
konto i zapytania na Postgresie: `test_learning_collector_db.py`)."""

from __future__ import annotations

import re
import signal
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import Candle, regime_labels
from goatcash.learning._impl import collector
from goatcash.learning.api import SettledSignal, outcome_from_signal, regime_at, signal_features
from goatcash.marketdata.api import HOUR_MS

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def sig(**kw: object) -> SettledSignal:
    base = SettledSignal(
        signal_type="H24_k1.5",
        side="long",
        as_of=T0,
        exit_at=T0 + timedelta(hours=10),
        status="closed_tp",
        net=0.021,
        price=100.0,
        entry_low=99.0,
        entry_high=100.5,
        stop=97.0,
        target1=103.0,
        close_by=T0 + timedelta(hours=24),
        confidence=0.66,
        expected_net=0.004,
        pair="BTC/USDT",
    )
    return replace(base, **kw)  # type: ignore[arg-type]


def candles(n: int, end_ms: int, step: float = 1.0) -> list[Candle]:
    """`n` świec 1 h zamkniętych dokładnie w `end_ms`, cena rośnie o `step` na godzinę."""
    start = end_ms - n * HOUR_MS
    return [
        Candle(start + i * HOUR_MS, 100 + i * step, 101 + i * step, 99 + i * step,
               100 + i * step, 1.0)
        for i in range(n)
    ]  # fmt: skip


def test_label_and_net_come_from_ledger_settlement() -> None:
    for status, label in (("closed_tp", 1), ("closed_sl", -1), ("closed_time", 0)):
        o = outcome_from_signal(sig(status=status, net=-0.013), [])
        assert o.label == label
        assert o.net_return == -0.013  # wynik po kosztach z rozliczenia, bez przeliczania
        assert o.source == "signal_ledger"
        assert o.strategy_id == "e19.h24_k1.5"
        assert o.decision_ms == int(T0.timestamp() * 1000)
        assert o.exit_ms == int((T0 + timedelta(hours=10)).timestamp() * 1000)


@pytest.mark.parametrize("status", ["active", "open", "invalidated", "x"])
def test_signal_without_trade_is_not_an_outcome(status: str) -> None:
    with pytest.raises(ValueError, match="bez rozliczenia"):
        outcome_from_signal(sig(status=status), [])


def test_strategy_id_fits_trade_outcomes_check() -> None:
    pattern = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")  # CHECK z migracji 0030
    for t in ("H1_k1", "H24_k1.5", "H168_k0.25"):
        assert pattern.match(outcome_from_signal(sig(signal_type=t), []).strategy_id)


def test_features_are_plan_values_known_at_decision() -> None:
    f = signal_features(sig())
    assert {k: v.known_at_ms for k, v in f.items()} == dict.fromkeys(f, int(T0.timestamp() * 1000))
    assert f["confidence"].value == 0.66
    assert f["expected_net"].value == 0.004
    assert f["entry_mid_dist"].value == pytest.approx(99.75 / 100 - 1)
    assert f["stop_dist"].value == pytest.approx(0.03)
    assert f["target1_dist"].value == pytest.approx(0.03)
    assert f["horizon_h"].value == 24.0
    o = outcome_from_signal(sig(), [])
    assert set(o.features) == set(f)  # same liczby, bez wyniku i chwili wyjścia


def test_regime_needs_full_history() -> None:
    d = int(T0.timestamp() * 1000)
    assert regime_at(candles(collector.REGIME_BARS - 1, d), d) == "brak_historii"
    assert regime_at(candles(collector.REGIME_BARS, d), d) == "wzrostowy"
    assert regime_at(candles(collector.REGIME_BARS, d, step=-0.1), d) == "spadkowy"


def test_regime_with_gap_in_window_is_unknown() -> None:
    d = int(T0.timestamp() * 1000)
    hist = candles(collector.REGIME_BARS + 30, d)
    gap = [c for i, c in enumerate(hist) if not 100 <= i < 110]  # 10 h luki w oknie
    assert len(gap) >= collector.REGIME_BARS
    assert regime_at(gap, d) == "brak_historii"
    stale = candles(collector.REGIME_BARS, d - 5 * HOUR_MS)  # ostatnia świeca 5 h przed decyzją
    assert regime_at(stale, d) == "brak_historii"
    # decyzja w połowie godziny: ostatnia zamknięta świeca to ta zamknięta o pełnej godzinie
    assert regime_at(candles(collector.REGIME_BARS, d), d + HOUR_MS // 2) == "wzrostowy"
    # jedna brakująca świeca w oknie też daje brak historii (bez tolerancji luk)
    one = candles(collector.REGIME_BARS + 1, d)
    assert regime_at(one[:50] + one[51:], d) == "brak_historii"


def test_regime_ignores_candles_not_closed_at_decision() -> None:
    d = int(T0.timestamp() * 1000)
    hist = candles(collector.REGIME_BARS, d)
    # świeca otwarta przed decyzją, zamknięta po niej, ze skrajnym spadkiem: bez wpływu
    crash = Candle(d - HOUR_MS // 2, 1.0, 1.0, 1.0, 1.0, 1.0)
    future = [Candle(d + i * HOUR_MS, 1.0, 1.0, 1.0, 1.0, 1.0) for i in range(300)]
    assert regime_at([*hist, crash, *future], d) == regime_at(hist, d)


@settings(max_examples=60, deadline=None)
@given(steps=st.lists(st.floats(-2, 2), min_size=230, max_size=260))
def test_regime_matches_backtest_report_rule(steps: list[float]) -> None:
    """Reżim w chwili decyzji = etykieta raportu E11 dla świecy otwartej w tej chwili."""
    d = int(T0.timestamp() * 1000)
    price = 1000.0
    hist: list[Candle] = []
    start = d - len(steps) * HOUR_MS
    for i, s in enumerate(steps):
        price = max(1.0, price + s)
        hist.append(Candle(start + i * HOUR_MS, price, price, price, price, 1.0))
    nxt = Candle(d, price, price, price, price, 1.0)
    assert regime_at(hist, d) == regime_labels(hist, [nxt])[0]


class FakeConn:
    def __enter__(self) -> FakeConn:
        return self

    def __exit__(self, *a: object) -> None:
        return None


def test_loop_survives_db_errors_and_touches_heartbeat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    beat = tmp_path / "hb"
    results: list[int | Exception] = [psycopg.OperationalError("x"), 3, collector.BATCH, 0]
    calls: list[int] = []

    def fake_collect(conn: object, *, limit: int = collector.BATCH) -> int:
        del conn, limit
        r = results.pop(0)
        calls.append(1)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(collector, "collect_once", fake_collect)

    def stop() -> bool:
        return not results  # koniec po ostatnim zaplanowanym wyniku

    collector.run(
        FakeConn,  # type: ignore[arg-type]
        interval_s=0,
        heartbeat=beat,
        sleep=lambda _s: None,
        stop=stop,
    )
    # obieg 1: błąd bazy (zalogowany), obieg 2: 3 wiersze, obieg 3: pełna partia i od razu
    # następna (zaległości)
    assert len(calls) == 4
    assert beat.exists()


class FakeCursor:
    def __init__(self, rows: list[tuple[object, ...]], rowcount: int = 0) -> None:
        self.rows, self.rowcount = rows, rowcount

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.rows


class FakeDb:
    """Połączenie z odpowiedziami na zapytania `collect_once` (SQL na prawdziwej bazie:
    test_learning_collector_db.py)."""

    def __init__(self, pending: list[tuple[object, ...]], history: list[tuple[object, ...]]):
        self.pending, self.history = pending, history
        self.inserted: list[dict[str, object]] = []
        self.candle_params: list[dict[str, object]] = []

    def transaction(self) -> FakeConn:
        return FakeConn()

    def execute(self, sql: str, params: dict[str, object]) -> FakeCursor:
        if sql is collector.PENDING_SQL:
            return FakeCursor(self.pending[: int(str(params["limit"]))])
        if sql is collector.CANDLES_SQL:
            self.candle_params.append(params)
            return FakeCursor(self.history)
        assert sql is collector.INSERT_SQL
        self.inserted.append(params)
        return FakeCursor([], rowcount=1)


def test_collect_once_maps_rows_to_insert_parameters() -> None:
    s = sig(side="short", status="closed_sl", net=-0.02, entry_low=99.5, entry_high=101.0,
            stop=103.0, target1=97.0)  # fmt: skip
    row = (
        s.signal_type, s.side, s.as_of, s.exit_at, s.status, s.net, s.price, s.entry_low,
        s.entry_high, s.stop, s.target1, s.close_by, s.confidence, s.expected_net, 7, 8, s.pair,
    )  # fmt: skip
    d = int(T0.timestamp() * 1000)
    hist: list[tuple[object, ...]] = [
        (datetime.fromtimestamp(c.ts_ms / 1000, UTC), c.open, c.high, c.low, c.close, c.volume)
        for c in candles(collector.REGIME_BARS, d)
    ]
    db = FakeDb([row], hist)
    assert collector.collect_once(db, limit=5) == 1  # type: ignore[arg-type]
    assert db.candle_params == [
        {"asset": 7, "quote": 8, "as_of": T0, "bars": collector.REGIME_BARS}
    ]
    (p,) = db.inserted
    assert {k: v for k, v in p.items() if k != "features"} == {
        "source": "signal_ledger",
        "strategy_id": "e19.h24_k1.5",
        "pair": "BTC/USDT",
        "side": "short",
        "decision_at": T0,
        "exit_at": s.exit_at,
        "regime": "wzrostowy",
        "net_return": -0.02,
        "label": -1,
    }
    assert set(p["features"].obj) == set(signal_features(s))  # type: ignore[attr-defined]


def test_persistent_failure_exits_without_heartbeat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Trwały błąd (np. brak uprawnienia, zatruty wiersz): bez świeżego heartbeatu i wyjście
    kodem 1 po MAX_FAILURES obiegach z rzędu (recenzja W1, W2)."""
    calls: list[int] = []

    def broken(conn: object, *, limit: int = collector.BATCH) -> int:
        del conn, limit
        calls.append(1)
        raise RuntimeError("zatruty wiersz")

    monkeypatch.setattr(collector, "collect_once", broken)
    beat = tmp_path / "hb"
    with pytest.raises(SystemExit) as exc:
        collector.run(
            FakeConn,  # type: ignore[arg-type]
            interval_s=0,
            heartbeat=beat,
            sleep=lambda _s: None,
            stop=lambda: False,
        )
    assert exc.value.code == 1
    assert len(calls) == collector.MAX_FAILURES
    assert not beat.exists()


def test_main_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOATCASH_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="GOATCASH_DATABASE_URL"):
        collector.main()
    seen: list[object] = []
    monkeypatch.setenv("GOATCASH_DATABASE_URL", "postgresql://x@db/postgres")
    monkeypatch.setattr(collector, "run", seen.append)
    collector.main()
    assert len(seen) == 1


def test_sigterm_stops_loop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handlers: dict[int, object] = {}
    monkeypatch.setattr(signal, "signal", handlers.__setitem__)
    slept: list[float] = []

    def fake_collect(conn: object, *, limit: int = collector.BATCH) -> int:
        del conn, limit
        handlers[signal.SIGTERM](signal.SIGTERM, None)  # type: ignore[operator]
        return 0

    monkeypatch.setattr(collector, "collect_once", fake_collect)
    collector.run(FakeConn, interval_s=60, heartbeat=tmp_path / "hb", sleep=slept.append)  # type: ignore[arg-type]
    assert slept == []  # zatrzymanie przed czekaniem na następny obieg
    assert (tmp_path / "hb").exists()


def test_loop_waits_interval_in_short_sleeps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_rows(conn: object, *, limit: int = collector.BATCH) -> int:
        del conn, limit
        return 0

    monkeypatch.setattr(collector, "collect_once", no_rows)
    slept: list[float] = []
    collector.run(
        FakeConn,  # type: ignore[arg-type]
        interval_s=12,
        heartbeat=tmp_path / "hb",
        sleep=slept.append,
        stop=lambda: len(slept) >= 3,
    )
    assert slept == [5.0, 5.0, 2.0]
