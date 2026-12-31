"""Cały mózg na historii: bez zaglądania w przyszłość, a kontroler widzi złamany limit (BA3)."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.bot_core.api import Approval, OrderCard, approve
from goatcash.brain.__main__ import main
from goatcash.brain._impl import crash_live, decision, live
from goatcash.brain._impl.crash import CAPITAL, Bars, Checker, read_minutes
from goatcash.brain._impl.crash_live import HistoryFeed, Lived, Past, live_through, read_past
from goatcash.brain._impl.desk import SLIPPAGE, TAKER
from goatcash.brain._impl.live import (
    BTC,
    DAY_MS,
    GROUPS,
    HOUR_MS,
    MINUTE_MS,
    read_regime,
    regime_now,
)
from goatcash.brain._impl.service import LiveBrain

D = Decimal
START = 20_000 * DAY_MS
DAYS = 33
SYMBOLS = (BTC, "ETH-USDT", "XRP-USDT", "LINK-USDT", "DOGE-USDT", "LTC-USDT")
SPAN = 60  # minut na przebieg


def write_history(root: Path) -> None:
    """Miesiąc spokojnego wzrostu i dzień okna z wybiciem; coiny idą razem z rynkiem."""
    n = (DAYS + 1) * 1440
    rng = np.random.default_rng(3)
    common = rng.standard_t(4, n) * 0.0004 + 0.000004
    common[DAYS * 1440 + 5 : DAYS * 1440 + 25] += 0.0015  # wybicie w oknie
    common[DAYS * 1440 + 30 : DAYS * 1440 + 42] -= 0.006  # i krach zaraz po nim
    ts = START - DAYS * DAY_MS + np.arange(n) * MINUTE_MS
    rates = root / "derivs" / "okx" / "funding"
    rates.mkdir(parents=True)
    for symbol in SYMBOLS:
        close = 100 * np.exp(np.cumsum(common + rng.standard_t(4, n) * 0.0002))
        opened = np.concatenate([close[:1], close[:-1]])
        folder = root / "okx" / "perp" / symbol
        folder.mkdir(parents=True)
        pl.DataFrame(
            {
                "ts_ms": ts,
                "open": opened,
                "high": np.maximum(opened, close) * 1.0003,
                "low": np.minimum(opened, close) * 0.9997,
                "close": close,
            }
        ).write_parquet(folder / "a.parquet")
        pl.DataFrame({"ts_ms": ts[::480], "value": np.full(len(ts[::480]), 0.0001)}).write_parquet(
            rates / f"{symbol}.parquet"
        )


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("historia")
    write_history(path)
    return path


def run(root: Path, minutes: int = SPAN, *, start: int = START) -> Lived:
    end = start + minutes * MINUTE_MS
    past = read_past(root, SYMBOLS, start, end)
    btc: Bars = read_minutes(root, [BTC], start - DAY_MS, end)
    return live_through(past, btc, start, end)


@pytest.fixture(scope="module")
def lived(root: Path) -> Lived:
    return run(root)


def test_whole_brain_trades_and_keeps_the_limits(lived: Lived) -> None:
    assert lived.cycles == SPAN
    assert sum(lived.accepted.values()) >= 2
    assert lived.violations == []
    assert lived.regimes["brak"] == 0
    assert lived.falling == 0
    assert lived.most_open >= 1
    assert lived.equity < CAPITAL


def test_checker_gets_the_real_capital_and_the_real_btc(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bez tego kontroler nie zobaczyłby straty dnia, obsunięcia ani anomalii."""
    seen: list[tuple[int, Decimal, Decimal | None]] = []
    capital: list[Decimal] = []
    real = LiveBrain.decide

    class Spy(Checker):
        def see(self, now: int, equity: Decimal, btc_move: Decimal | None) -> None:
            seen.append((now, equity, btc_move))
            super().see(now, equity, btc_move)

    def noted(self: LiveBrain, brain: Any) -> Any:
        result = real(self, brain)
        capital.append(brain.state().desk.equity())
        return result

    monkeypatch.setattr(crash_live, "Checker", Spy)
    monkeypatch.setattr(LiveBrain, "decide", noted)
    run(root)
    frame = pl.read_parquet(root / "okx" / "perp" / BTC / "a.parquet")
    closes = dict(zip(frame["ts_ms"].to_list(), frame["close"].to_list(), strict=True))
    assert [e for _, e, _ in seen] == capital
    assert len(set(capital)) > 2
    for now, _, move in seen:
        last = now - 2_000 - MINUTE_MS
        assert move is not None
        assert float(move) == pytest.approx(closes[last] / closes[last - 15 * MINUTE_MS] - 1)
    assert min(m for _, _, m in seen if m is not None) < D("-0.05")


def test_exits_pay_ten_times_the_slippage(
    root: Path, lived: Lived, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Zlecenia te same, bo strażnik liczy po zwykłych kosztach; wynik gorszy o droższe wyjścia."""
    costs: set[Decimal] = set()
    real = LiveBrain.decide

    def noted(self: LiveBrain, brain: Any) -> Any:
        result = real(self, brain)
        costs.update(t.taker for t in brain.state().desk.trades)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(LiveBrain, "decide", noted)
        run(root)
    assert costs == {TAKER + 10 * SLIPPAGE}
    monkeypatch.setattr(crash_live, "CRASH_SLIPPAGE", SLIPPAGE)
    cheap = run(root)
    assert cheap.accepted == lived.accepted
    assert lived.equity < cheap.equity


def test_longs_in_a_fall_are_counted(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crash_live, "FALL", D(1))
    out = run(root)
    assert out.falling == sum(n for name, n in out.accepted.items() if name.endswith("long")) > 0


def test_snapshot_knows_nothing_from_the_future(root: Path) -> None:
    past = read_past(root, SYMBOLS, START, START + DAY_MS)
    feed = HistoryFeed(past)
    for now in (START + 2_000, START + 59 * MINUTE_MS + 2_000, START + HOUR_MS + 2_000):
        feed.now = now
        snap = feed.snapshot()
        minutes, hours = snap.minutes[BTC], snap.hours[BTC]
        assert int(minutes["ts_ms"][-1]) == now - 2_000 - MINUTE_MS
        assert int(hours["ts_ms"][-1]) == (now // HOUR_MS - 1) * HOUR_MS
        assert max(int(f["ts_ms"][-1]) for f in snap.funding.values()) <= now


def test_changed_future_changes_nothing(root: Path, lived: Lived, tmp_path: Path) -> None:
    """Krach zaraz po ostatniej minucie okna: wszystkie decyzje zostają takie same."""
    end = START + SPAN * MINUTE_MS
    for file in root.rglob("*.parquet"):
        copy = tmp_path / file.relative_to(root)
        copy.parent.mkdir(parents=True, exist_ok=True)
        frame = pl.read_parquet(file)
        column = [c for c in ("open", "high", "low", "close", "value") if c in frame.columns]
        frame.with_columns(
            pl.when(pl.col("ts_ms") >= end).then(pl.col(column) * 0.5).otherwise(pl.col(column))
        ).write_parquet(copy)
    past = read_past(tmp_path, SYMBOLS, START, START + DAY_MS)  # przyszłość jest w pamięci
    btc = read_minutes(tmp_path, [BTC], START - DAY_MS, START + DAY_MS)
    assert live_through(past, btc, START, end) == lived


def test_hole_in_minutes_cuts_the_window_like_the_live_feed(root: Path) -> None:
    past = read_past(root, [BTC], START, START + DAY_MS)
    hole = START - 90 * MINUTE_MS
    cut = past.minutes[BTC].filter(~pl.col("ts_ms").is_between(hole, hole + 29 * MINUTE_MS))
    feed = HistoryFeed(replace(past, minutes={BTC: cut}))
    feed.now = START + 2_000
    assert feed.snapshot().minutes[BTC].height == 60


def test_pair_listed_later_is_not_known_before(root: Path) -> None:
    past = read_past(root, SYMBOLS, START, START + DAY_MS)
    late = START + 10 * MINUTE_MS
    young = past.minutes["ETH-USDT"].filter(pl.col("ts_ms") >= late)
    feed = HistoryFeed(replace(past, minutes={**past.minutes, "ETH-USDT": young}))
    known: list[bool] = []
    for now in (late + 2_000, late + MINUTE_MS + 2_000):
        feed.now = now
        known.append("ETH-USDT" in {i.symbol for i in feed.snapshot().instruments})
    assert known == [False, True]


def test_hour_without_its_last_minute_is_not_a_candle(root: Path) -> None:
    minutes = read_past(root, [BTC], START, START + DAY_MS).minutes[BTC]
    gap = minutes.filter(pl.col("ts_ms") != START + HOUR_MS - MINUTE_MS)
    whole, cut = crash_live.to_hours(minutes), crash_live.to_hours(gap)
    assert set(whole["ts_ms"]) - set(cut["ts_ms"]) == {START}
    first = whole.row(0, named=True)
    source = minutes.filter(
        pl.col("ts_ms").is_between(first["ts_ms"], first["ts_ms"] + HOUR_MS - 1)
    )
    assert (first["high"], first["low"]) == (source["high"].max(), source["low"].min())
    assert (first["open"], first["close"]) == (source["open"][0], source["close"][-1])


@pytest.mark.parametrize("times", [3, 10])
def test_checker_sees_an_order_too_big(
    root: Path, monkeypatch: pytest.MonkeyPatch, times: int
) -> None:
    def greedy(card: OrderCard, **kw: Any) -> Approval:
        answer = approve(card, **kw)
        return replace(answer, qty=answer.qty * times)

    monkeypatch.setattr(decision, "approve", greedy)
    assert any("ryzyko transakcji" in v or ": coin" in v for v in run(root).violations)


def test_checker_counts_orders_of_the_same_cycle(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Strażnik nie widzi portfela: szósta pozycja i każda następna to osobne naruszenie, także
    gdy pierwsze pięć przyszło w tym samym cyklu."""

    def blind(card: OrderCard, **kw: Any) -> Approval:
        kw["positions"] = ()
        return approve(card, **kw)

    real = LiveBrain.decide
    sizes: list[tuple[int, int]] = []

    def counted(self: LiveBrain, brain: Any) -> Any:
        result = real(self, brain)
        new = sum(c.accepted for c in result.output.cards)
        sizes.append((len(brain.state().desk.trades) - new, new))
        return result

    monkeypatch.setattr(decision, "approve", blind)
    monkeypatch.setattr(LiveBrain, "decide", counted)
    found = sum("liczba pozycji" in v for v in run(root).violations)
    assert any(before < 5 < before + new for before, new in sizes)
    assert found == sum(max(0, before + new - max(5, before)) for before, new in sizes)


def test_checker_sees_a_lost_order(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Zgoda strażnika, której nie ma na biurku."""
    real = LiveBrain.decide

    def forget(self: LiveBrain, brain: Any) -> Any:
        result = real(self, brain)
        cards = result.output.cards
        return replace(result, output=replace(result.output, cards=cards[:0]))

    monkeypatch.setattr(LiveBrain, "decide", forget)
    assert any("inne niż zgody" in v for v in run(root).violations)


def test_blocked_detector_speaks_only_in_the_simulation(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(live, "MEASURED", "")  # progi zmienione, pomiaru jeszcze nie ma
    feed = HistoryFeed(read_past(root, SYMBOLS, START, START + HOUR_MS))
    feed.now = START + 2_000
    assert read_regime(feed.snapshot()) is not None
    assert regime_now(feed.snapshot()) is None


@pytest.mark.parametrize(
    ("keep", "until", "why"),
    [
        ((BTC,), 30, "komplet świec tylko 1 z 1 par"),
        (SYMBOLS, 1, "za mało świec BTC"),
        (SYMBOLS, 0, "za mało świec BTC"),
        (SYMBOLS, 28, "komplet świec tylko 0 z 6 par"),
    ],
)
def test_empty_window_is_not_a_success(  # noqa: PLR0913, PLR0917
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    keep: tuple[str, ...],
    until: int,
    why: str,
) -> None:
    """Sam BTC, świece do początku okna, do pierwszej minuty albo bez 5% końca."""
    for symbol in keep:
        folder = tmp_path / "okx" / "perp" / symbol
        folder.mkdir(parents=True)
        pl.read_parquet(root / "okx" / "perp" / symbol / "a.parquet").filter(
            pl.col("ts_ms") < START + until * MINUTE_MS
        ).write_parquet(folder / "a.parquet")
    monkeypatch.setattr(crash_live, "CRASH_WINDOWS", ((START, START + 30 * MINUTE_MS),))
    out = tmp_path / "mozg.json"
    assert main(["crash-live", "--history-root", str(tmp_path), "--out", str(out)]) == 1
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert len(doc["failed_windows"]) == 1
    assert why in doc["windows"][0]["problems"]


def _some_pairs(whole: int, cut: int) -> Past:
    frame = pl.DataFrame({"ts_ms": [START + m * MINUTE_MS for m in range(100)]})
    names = [BTC, *(f"C{i}-USDT" for i in range(whole + cut - 1))]
    minutes = {n: frame if i < whole else frame.head(94) for i, n in enumerate(names)}
    return Past(minutes, {}, {})


@pytest.mark.parametrize(
    ("whole", "cut", "regimes", "count"),
    [
        (10, 0, Counter(panic=1), 0),
        (12, 3, Counter(range=1), 0),  # równo 80%
        (10, 3, Counter(range=1), 1),
        (4, 0, Counter(range=1), 1),
        (10, 0, Counter(brak=24), 1),
        (10, 3, Counter(brak=24), 2),
    ],
)
def test_what_makes_a_window_count(whole: int, cut: int, regimes: Counter[str], count: int) -> None:
    out = Lived(regimes=regimes)
    end = START + 100 * MINUTE_MS
    assert len(crash_live.problems(_some_pairs(whole, cut), out, START, end)) == count


def test_window_without_funding_is_named(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """OKX ma funding od sierpnia 2021, więc dwa pierwsze krachy go nie mają."""
    (tmp_path / "okx").symlink_to(root / "okx")
    out = tmp_path / "mozg.json"
    monkeypatch.setattr(crash_live, "CRASH_WINDOWS", ((START, START + 5 * MINUTE_MS),))
    main(["crash-live", "--history-root", str(tmp_path), "--out", str(out)])
    assert len(json.loads(out.read_text(encoding="utf-8"))["windows_without_funding"]) == 1
    assert "bez fundingu" in capsys.readouterr().out


def test_command_reports_every_window(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    end = START + 5 * MINUTE_MS
    out = tmp_path / "mozg.json"
    args = ["crash-live", "--history-root", str(root), "--out", str(out)]
    monkeypatch.setattr(crash_live, "CRASH_WINDOWS", ((START, end),))
    assert main(args) == 1  # ani jednej zgody w żadnym oknie: brak naruszeń nic nie znaczy
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert (doc["violations"], doc["missing_windows"], doc["failed_windows"]) == (0, [], [])
    day = crash_live._day(START)  # pyright: ignore[reportPrivateUsage]
    assert (doc["windows_without_trades"], doc["windows_without_funding"]) == ([day], [])
    assert "nie miał czego sprawdzać" in capsys.readouterr().out
    missing = sorted(f"{c}-USDT" for c in GROUPS if f"{c}-USDT" not in SYMBOLS)
    assert doc["windows"][0]["pairs_without_candles"] == missing
    assert doc["windows"][0]["cycles"] == 5
    assert doc["windows"][0]["pairs"] == sorted(SYMBOLS)
    assert doc["windows"][0]["pairs_with_funding"] == len(SYMBOLS)
    # brak danych krachu to nie sukces
    monkeypatch.setattr(crash_live, "CRASH_WINDOWS", ((START, end), (0, MINUTE_MS)))
    assert main(args) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["missing_windows"] == ["1970-01-01"]

    lived = Lived(accepted=Counter(breakout=1), regimes=Counter(calm_up=1))

    def told(_past: Past, _btc: Bars, _start: int, _end: int) -> Lived:
        return lived

    monkeypatch.setattr(crash_live, "CRASH_WINDOWS", ((START, end),))
    monkeypatch.setattr(crash_live, "live_through", told)
    assert main(args) == 0
    lived.violations.append("coś")
    assert main(args) == 1
