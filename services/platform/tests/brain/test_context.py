"""Cechy kontekstu reżimu `fc-1` (decyzja M64): wartości z niezależnej pętli, brak zaglądania
w przyszłość, granica rozliczenia fundingu, puste źródła jako NaN, kolumny za `fm-1`, zapis
zestawu cech w rejestrze i raporcie."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.backtest.api import TrialRegistry
from goatcash.brain._impl import cli
from goatcash.brain._impl.context import (
    CONTEXT,
    FUNDING,
    MARKET,
    OWN,
    Context,
    context_at,
    funding_context,
    market_context,
)
from goatcash.brain._impl.study import ARCHIVAL, StudyConfig, family_episodes

M = 60_000
DAY = 86_400_000
T0 = 1_704_067_200_000
LAG = 2_000  # chwila poznania minuty po jej końcu


def candles(days: int, seed: int) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    n = days * 1440
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, n)))
    ts = T0 + np.arange(n, dtype=np.int64) * M
    return pl.DataFrame(
        {
            "ts_ms": ts,
            "open": close,
            "high": close * (1 + rng.uniform(0, 0.002, n)),
            "low": close * 0.999,
            "close": close,
            "volume": rng.uniform(1, 2, n),
            "known_at_ms": ts + M + LAG,
        }
    )


def reference_own(frame: pl.DataFrame, decided: int) -> list[float]:
    """Pętla: ostatnia minuta poznana ≤ decyzja, okna w wierszach jak w kodzie."""
    known = frame["known_at_ms"].to_numpy()
    close = frame["close"].to_numpy()
    high = frame["high"].to_numpy()
    j = int(np.searchsorted(known, decided, side="right")) - 1
    out: list[float] = []
    for w in (10_080, 43_200):
        out.append(math.log(close[j] / close[j - w]) if j >= w else math.nan)
    if j >= 10_080:
        r = np.log(close[j - 10_079 : j + 1] / close[j - 10_080 : j])
        out.append(float(np.sqrt(np.sum(r**2))))
    else:
        out.append(math.nan)
    out.append(close[j] / high[j - 43_199 : j + 1].max() - 1 if j >= 43_199 else math.nan)
    return out


def test_own_context_matches_loop_and_ignores_future() -> None:
    frame = candles(40, 1)
    rng = np.random.default_rng(2)
    decided = sorted(int(x) for x in rng.integers(T0 + 5 * DAY, T0 + 39 * DAY, 25))
    decided += [int(frame["known_at_ms"][43_199]), int(frame["known_at_ms"][43_199]) - 1]
    got = context_at(frame, decided, Context())
    for row, d in zip(got, decided, strict=True):
        np.testing.assert_allclose(row[: len(OWN)], reference_own(frame, d), rtol=1e-9)
    # zmiana minut poznanych po decyzji nie zmienia cech (brak zaglądania w przyszłość)
    cut = decided[len(decided) // 2]
    later = pl.col("known_at_ms") > cut
    bumped = frame.with_columns(
        pl.when(later).then(pl.col(c) * 3).otherwise(pl.col(c)).alias(c) for c in ("high", "close")
    )
    again = context_at(bumped, decided, Context())
    keep = np.array(decided) <= cut
    np.testing.assert_array_equal(got[keep, : len(OWN)], again[keep, : len(OWN)])
    assert not np.allclose(got[~keep, 0], again[~keep, 0])


def test_funding_known_at_settlement_and_mean_of_21() -> None:
    ts = T0 + np.arange(30, dtype=np.int64) * 8 * 3_600_000
    funding = pl.DataFrame({"ts_ms": ts, "value": np.arange(30, dtype=np.float64) / 1e4})
    frame = candles(12, 3)
    t = int(ts[25])
    got = context_at(frame, [t - 1, t, t + 1], Context(funding=funding_context(funding)))
    f = got[:, len(OWN) : len(OWN) + len(FUNDING)]
    assert f[0, 0] == pytest.approx(24e-4)  # przed rozliczeniem: poprzednia stawka
    assert f[1, 0] == f[2, 0] == pytest.approx(25e-4)
    assert f[1, 1] == pytest.approx(np.mean(np.arange(5, 26)) / 1e4)
    early = context_at(frame, [int(ts[3])], Context(funding=funding_context(funding)))
    assert math.isnan(early[0, len(OWN) + 1])  # mniej niż 21 rozliczeń


def test_market_context_point_in_time_and_missing_sources_are_nan() -> None:
    frame, btc = candles(10, 4), candles(10, 5)
    mkt = market_context(btc)
    j = 5 * 1440 + 17
    d = int(btc["known_at_ms"][j])
    got = context_at(frame, [d - 1, d], Context(market=mkt))
    close = btc["close"].to_numpy()
    m = got[:, len(OWN) + len(FUNDING) :]
    assert m[1, 0] == pytest.approx(math.log(close[j] / close[j - 1440]))
    assert m[0, 0] == pytest.approx(math.log(close[j - 1] / close[j - 1441]))
    assert math.isnan(m[1, 1])  # 7 dni historii jeszcze nie ma
    r = np.log(close[j - 1439 : j + 1] / close[j - 1440 : j])
    assert m[1, 2] == pytest.approx(float(np.sqrt(np.sum(r**2))))
    empty = context_at(frame, [d], Context())
    assert np.isnan(empty[0, len(OWN) :]).all()
    assert funding_context(None) is None
    assert funding_context(pl.DataFrame({"ts_ms": [], "value": []})) is None
    assert len(CONTEXT) == len(OWN) + len(FUNDING) + len(MARKET)


def test_family_episodes_append_context_after_archival_features() -> None:
    frame = candles(12, 6)
    cfg = StudyConfig("mean_reversion", T0 + 6 * DAY, T0 + 9 * DAY, embargo_ms=240 * M)
    plain = family_episodes(frame, cfg)
    with_ctx = family_episodes(frame, cfg, context=Context(market=market_context(frame)))
    assert plain.x.shape[1] == len(ARCHIVAL)
    assert with_ctx.x.shape == (plain.x.shape[0], len(ARCHIVAL) + len(CONTEXT))
    np.testing.assert_array_equal(with_ctx.x[:, : len(ARCHIVAL)], plain.x)
    np.testing.assert_array_equal(with_ctx.y, plain.y)
    assert plain.x.shape[0] > 0
    mkt = with_ctx.x[:, len(ARCHIVAL) + len(OWN) + len(FUNDING)]
    assert np.isfinite(mkt[plain.decided > T0 + 2 * DAY]).all()  # 1 doba historii BTC
    none = family_episodes(frame.head(100), cfg, context=Context())
    assert none.x.shape == (0, len(ARCHIVAL) + len(CONTEXT))


def test_cli_records_feature_set_and_missing_market(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "FROZEN_FROM_MS", T0 + 80 * DAY)
    monkeypatch.setattr(cli, "FROZEN_TO_MS", T0 + 110 * DAY)
    frame = candles(100, 7).rename({"volume": "volume_base"}).drop("known_at_ms")
    d = tmp_path / "okx" / "perp" / "AAA-USDT"
    d.mkdir(parents=True)
    frame.write_parquet(d / "all.parquet")
    base = ["--history-root", str(tmp_path), "--registry", str(tmp_path / "r.jsonl")]
    base += ["--families", "mean_reversion", "--pooled"]
    assert cli.study_from_args(base) == 0
    assert cli.study_from_args([*base, "--features", "fm-1"]) == 0
    entries = TrialRegistry(tmp_path / "r.jsonl").entries()
    assert [e["params"]["features"] for e in entries] == ["fm-1+fc-1", "fm-1"]
    assert {e["family"] for e in entries} == {"m3-mean_reversion"}  # ta sama rodzina prób
    report: dict[str, Any] = {
        "code_hash": "x" * 12,
        "frozen": False,
        "frozen_from": "a",
        "frozen_to": "b",
        "features": "fm-1+fc-1",
        "market_context": "brak historii BTC-USDT: cechy rynku puste",
        "pairs": {},
        "subsets": 0,
    }
    text = cli.render(report)
    assert "kontekst reżimu, M64" in text
    assert "brak historii BTC-USDT" in text
