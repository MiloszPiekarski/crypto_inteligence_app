"""Pomiar detektora na historii: bez zamrożonego okresu i bez zaglądania w przyszłość."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.brain.__main__ import main
from goatcash.brain._impl import regime_cli as cli
from goatcash.brain._impl.cli import FROZEN_FROM_MS
from goatcash.brain._impl.decision import Regime
from goatcash.brain._impl.live import HOUR_MS, MINUTE_MS
from goatcash.brain._impl.regime import PANIC_TREND, VERSION, Observations
from goatcash.stream.api import Feed

SYMBOLS = ("BTC-USDT", "ETH-USDT", "SOL-USDT", "XRP-USDT", "ADA-USDT", "DOT-USDT")
D = Decimal


def write_pair(root: Path, symbol: str, start: int, closes: Any, *, first: int = 0) -> None:
    """Tylko ostatnie dwie minuty każdej godziny: pomiar i tak czyta ostatnią."""
    directory = root / "okx" / "perp" / symbol
    directory.mkdir(parents=True, exist_ok=True)
    hours = start + np.arange(len(closes)) * HOUR_MS
    ts = np.concatenate([hours + 58 * MINUTE_MS, hours + 59 * MINUTE_MS])
    prices = np.concatenate([np.full(len(closes), 1.0), closes])
    frame = pl.DataFrame({"ts_ms": ts, "close": prices}).filter(pl.col("ts_ms") >= first)
    frame.write_parquet(directory / "2026-06.parquet")


def write_funding(root: Path, symbol: str, times: list[int], value: float = 0.0001) -> None:
    directory = root / "derivs" / "okx" / "funding"
    directory.mkdir(parents=True, exist_ok=True)
    frame = pl.DataFrame({"ts_ms": times, "value": [value] * len(times), "value_usd": None})
    frame.write_parquet(directory / f"{symbol}.parquet")


def test_frozen_period_never_leaves_the_files(tmp_path: Path) -> None:
    start = FROZEN_FROM_MS - 5 * HOUR_MS
    write_pair(tmp_path, "BTC-USDT", start, np.arange(10.0, 20.0))
    write_funding(tmp_path, "BTC-USDT", [FROZEN_FROM_MS - 8, FROZEN_FROM_MS, FROZEN_FROM_MS + 1])
    hours, funding = cli.read_hours(tmp_path, ("BTC-USDT", "ETH-USDT"), FROZEN_FROM_MS)
    assert set(hours) == set(funding) == {"BTC-USDT"}
    # cena godziny = zamknięcie jej ostatniej minuty, ze znacznikiem początku godziny
    assert hours["BTC-USDT"].rows() == [(start + i * HOUR_MS, 10.0 + i) for i in range(5)]
    assert funding["BTC-USDT"]["ts_ms"].to_list() == [FROZEN_FROM_MS - 8, FROZEN_FROM_MS]


def test_history_matrix_and_market_path(tmp_path: Path) -> None:
    rng = np.random.default_rng(3)
    start, n = FROZEN_FROM_MS - 60 * HOUR_MS, 60
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (n, 6)), axis=0))
    for j, s in enumerate(SYMBOLS):
        write_pair(tmp_path, s, start, prices[:, j])
        write_funding(tmp_path, s, [start + h * HOUR_MS for h in range(0, n, 8)])
    history = cli.load(tmp_path, SYMBOLS, FROZEN_FROM_MS)
    assert history.start_ms == start
    assert history.obs.end_ms == FROZEN_FROM_MS
    assert history.obs.mask.tolist() == [False] * 24 + [True] * 36
    steps = np.median(np.diff(np.log(prices), axis=0), axis=1)
    np.testing.assert_allclose(np.diff(history.market), steps, atol=1e-12)
    part = history.until(30)
    assert (len(part.mask), part.end_ms) == (30, start + 30 * HOUR_MS)
    with pytest.raises(FileNotFoundError):
        cli.load(tmp_path / "pusty", SYMBOLS, FROZEN_FROM_MS)


def fake_history(days: int) -> cli.History:
    n = days * 24
    mask = np.ones(n, dtype=bool)
    mask[:24] = False
    values = np.tile([0.0, -3.0, 0.0001], (n, 1))
    return cli.History(Observations(values, mask, n * HOUR_MS), 0, np.zeros(n))


def test_every_hour_is_read_once_without_the_future(monkeypatch: pytest.MonkeyPatch) -> None:
    history = fake_history(40)
    reads: list[tuple[int, int]] = []

    def read(obs: Observations) -> Regime:
        reads.append((obs.end_ms // HOUR_MS, len(obs.mask)))
        return Regime("range", D(1), obs.end_ms, "m")

    monkeypatch.setattr(cli, "current_regime", read)
    readings = cli.read_all(history)
    first = 21 * 24 - 1  # 20 dni obserwacji po pierwszej dobie
    assert [t for t, _ in readings] == list(range(first, 40 * 24))
    assert [end for end, _ in reads] == list(range(first + 1, 40 * 24 + 1))
    assert max(size for _, size in reads) == cli.WINDOW_HOURS == 721
    assert cli.read_all(fake_history(20)) == []


def test_measure_counts_by_hand() -> None:
    n = 96
    values = np.zeros((n, 3))
    values[50:52, 0] = PANIC_TREND
    history = cli.History(
        Observations(values, np.ones(n, dtype=bool), n * HOUR_MS),
        0,
        np.linspace(0, 0.001 * (n - 1), n, dtype=np.float64),  # rynek rośnie o 0,1% na godzinę
    )

    def reading(t: int) -> Regime | None:
        if t < 12:
            return None
        if t in {50, 51}:
            return Regime("panic", D(1), t, "m") if t == 50 else None
        return Regime("range" if t < 60 else "calm_up", D("0.95" if t < 60 else "0.5"), t, "m")

    got = cli.measure(history, [(t, reading(t)) for t in range(n)])
    assert (got["detector"], got["hours"]) == (VERSION, 96)
    assert got["coverage"] == 83 / 96
    assert got["names"] == {"calm_up": 36 / 83, "panic": 1 / 83, "range": 46 / 83}
    assert got["sure_share"] == 47 / 83
    # range → panic i range → calm_up; brak odczytu nie jest zmianą nazwy
    assert got["changes_per_day"] == 2 / 4
    assert got["panic_hours"] == {"brak": 1, "panic": 1}
    # doby od godzin 24, 48 (range) i 72 (bez pełnej następnej doby)
    assert set(got["next_day"]) == {"range"}
    row = got["next_day"]["range"]
    assert row["days"] == 2
    assert row["median_return"] == pytest.approx(0.024)
    assert row["median_volatility"] == pytest.approx(0.001 * 24**0.5)
    json.dumps(got)


GOOD: dict[str, Any] = {
    "coverage": 0.8,
    "sure_share": 0.5,
    "changes_per_day": 2.0,
    "names": {"calm_up": 0.05, "down": 0.05, "hot_up": 0.01, "panic": 0.09, "range": 0.8},
    "panic_hours": {"panic": 7},
}


@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"coverage": 0.799}, "80% godzin"),
        ({"sure_share": 0.499}, "50% odczytów"),
        ({"sure_share": None}, "50% odczytów"),
        ({"changes_per_day": 2.01}, "2 zmiany nazwy"),
        ({"names": GOOD["names"] | {"down": 0.049}}, "każda nazwa się zdarza"),
        ({"names": GOOD["names"] | {"hot_up": 0.009}}, "każda nazwa się zdarza"),
        ({"names": GOOD["names"] | {"range": 0.801}}, "ponad 80%"),
        ({"panic_hours": {"panic": 7, "brak": 1}}, "krachu"),
        ({"panic_hours": {}}, "krachu"),
    ],
)
def test_conditions_set_before_the_measurement(change: dict[str, Any], text: str) -> None:
    assert cli.problems(GOOD) == []
    (found,) = cli.problems(GOOD | change)
    assert text in found


def test_command_writes_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ends: list[int] = []
    history = fake_history(400)

    def load(_root: Path, symbols: Any, end_ms: int) -> cli.History:
        assert tuple(symbols) == Feed.from_universe().symbols
        ends.append(end_ms)
        return history

    monkeypatch.setattr(cli, "load", load)
    out = tmp_path / "plik.json"
    args = ["regime", "--history-root", str(tmp_path), "--out", str(out)]
    assert main(args) == 0
    assert ends == [FROZEN_FROM_MS]
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["names"] == {"range": 1.0}
    assert report["years"] == {"1970": {"range": 1.0}, "1971": {"range": 1.0}}
    assert len(report["problems"]) == 3
    assert "żadna nazwa ponad 80% odczytów" in capsys.readouterr().out
    history = fake_history(5)
    assert main(args) == 1
    monkeypatch.undo()
    assert main(args) == 1  # brak historii
