"""Uczenie detektora na historii: bez zamrożonego okresu i bez zaglądania w przyszłość."""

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
from goatcash.brain._impl.regime import (
    MIN_FIT_DAYS,
    PANIC_TREND,
    Observations,
    RegimeError,
)
from goatcash.stream.api import Feed

SYMBOLS = ("BTC-USDT", "ETH-USDT", "SOL-USDT", "XRP-USDT", "ADA-USDT", "DOT-USDT")
D = Decimal


def write_pair(root: Path, symbol: str, start: int, closes: Any, *, first: int = 0) -> None:
    """Tylko ostatnie dwie minuty każdej godziny: uczenie i tak czyta ostatnią."""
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
    values = np.zeros((n, 4))
    mask = np.ones(n, dtype=bool)
    mask[:24] = False
    return cli.History(Observations(values, mask, n * HOUR_MS), 0, np.zeros(n))


def test_walk_forward_reads_only_hours_after_training(monkeypatch: pytest.MonkeyPatch) -> None:
    history = fake_history(MIN_FIT_DAYS + 31 + 100)
    trained: list[int] = []
    reads: list[tuple[int, int]] = []

    def fit(obs: Observations) -> Any:
        assert len(obs.mask) * HOUR_MS == obs.end_ms
        trained.append(obs.end_ms)
        if len(trained) == 2:
            raise RegimeError("stany nie pasują")
        return type("M", (), {"model_id": "m", "trained": obs.end_ms})()

    def read(model: Any, obs: Observations) -> Regime:
        assert len(obs.mask) <= cli.WINDOW_HOURS
        reads.append((model.trained, obs.end_ms))
        return Regime("range", D("0.95"), obs.end_ms, "m")

    monkeypatch.setattr(cli, "current_regime", read)
    said: list[str] = []
    tally = cli.walk_forward(history, fit=fit, log=said.append)
    first = (MIN_FIT_DAYS + 31) * 24 * HOUR_MS
    step = 45 * 24 * HOUR_MS
    assert trained == [first, first + step, first + 2 * step]
    assert tally.fits == 3
    assert tally.refused == [f"{cli._day(first + step)}: stany nie pasują"]  # pyright: ignore[reportPrivateUsage]
    assert all(t < e <= t + step for t, e in reads)
    # każda godzina po pierwszym uczeniu dokładnie raz, także w okresie odmowy
    hours = [t for t, _ in tally.readings]
    assert hours == list(range(first // HOUR_MS, len(history.obs.mask)))
    assert sum(r is None for _, r in tally.readings) == 45 * 24
    assert len(said) == 3


def test_walk_forward_needs_history() -> None:
    with pytest.raises(RegimeError, match="za mało historii"):
        cli.walk_forward(fake_history(MIN_FIT_DAYS))


def test_measure_counts_by_hand() -> None:
    n = 96
    values = np.zeros((n, 4))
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

    got = cli.measure(history, cli.Tally(2, ["x"], [(t, reading(t)) for t in range(n)]))
    assert (got["fits"], got["refused"], got["hours"]) == (2, ["x"], 96)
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


def test_command_line_saves_report_or_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ends: list[int] = []
    history = fake_history(3)
    history.obs.mask[-5:] = False

    def load(_root: Path, symbols: Any, end_ms: int) -> cli.History:
        assert tuple(symbols) == Feed.from_universe().symbols
        ends.append(end_ms)
        return history

    class Model:
        def to_json(self) -> str:
            return "MODEL"

    def fit(obs: Observations) -> Any:
        assert obs.end_ms == (3 * 24 - 5) * HOUR_MS  # koniec prawdziwych danych, nie „teraz”
        return Model()

    monkeypatch.setattr(cli, "load", load)
    monkeypatch.setattr(cli, "fit_regimes", fit)
    monkeypatch.setattr(cli, "walk_forward", lambda *_a, **_k: "przebieg")  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    monkeypatch.setattr(cli, "measure", lambda _h, t: {"wynik": t})  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    out = tmp_path / "plik.json"
    args = ["regime", "--history-root", str(tmp_path), "--out", str(out)]
    assert main(args) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == {"wynik": "przebieg"}
    assert ends == [FROZEN_FROM_MS]
    assert main([*args, "--live"]) == 0
    assert out.read_text(encoding="utf-8") == "MODEL\n"
    assert ends[1] > FROZEN_FROM_MS
    history.obs.mask[:] = False
    assert main([*args, "--live"]) == 1
    assert out.read_text(encoding="utf-8") == "MODEL\n"  # stary model zostaje
    # powód odmowy z `--live` nie zdradza liczb z zamrożonego okresu (recenzja R9)
    assert capsys.readouterr().err == "bez wyniku: model odmówił albo brak danych\n"
