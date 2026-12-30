"""Pomiar detektora na historii: bez zamrożonego okresu i bez zaglądania w przyszłość."""

from __future__ import annotations

import asyncio
import json
import math
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.brain.__main__ import main
from goatcash.brain._impl import feed, live, regime
from goatcash.brain._impl import regime_cli as cli
from goatcash.brain._impl.cli import FROZEN_FROM_MS
from goatcash.brain._impl.decision import Regime
from goatcash.brain._impl.journal import engine_id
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


def test_a_late_coin_does_not_cut_the_history(tmp_path: Path) -> None:
    rng = np.random.default_rng(3)
    start, n = FROZEN_FROM_MS - 60 * HOUR_MS, 60
    prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (n, 6)), axis=0))
    for j, s in enumerate(SYMBOLS):
        first = 40 if j == 5 else 0
        write_pair(tmp_path, s, start + first * HOUR_MS, prices[first:, j])
    history = cli.load(tmp_path, SYMBOLS, FROZEN_FROM_MS)
    assert history.start_ms == start
    assert history.obs.mask[24:].all()
    assert np.isnan(history.obs.values[24:, 2]).all()  # brak stawek to brak, a nie zero
    np.testing.assert_allclose(history.btc, np.log(prices[:, 0]), atol=1e-12)


def test_history_and_live_feed_give_the_same_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ta sama seria z dziurą całej giełdy: plik z historią i prawdziwy `LiveFeed`."""
    n, hole = 760, 200
    rng = np.random.default_rng(8)
    steps = rng.normal(0.0009, 0.004, (n, 1)) + rng.normal(0, 0.002, (n, 6))
    prices = 100 * np.exp(np.cumsum(steps, axis=0))
    start = FROZEN_FROM_MS - n * HOUR_MS
    kept = np.arange(n) != n - hole
    now = FROZEN_FROM_MS + 2_000
    settled = [start + h * HOUR_MS for h in range(0, n + 1, 4)]
    for j, s in enumerate(SYMBOLS):
        write_pair(tmp_path, s, start, prices[:, j])
        path = tmp_path / "okx" / "perp" / s / "2026-06.parquet"
        lost = start + (n - hole) * HOUR_MS
        frame = pl.read_parquet(path)
        frame.filter(~pl.col("ts_ms").is_between(lost, lost + HOUR_MS - 1)).write_parquet(path)
        write_funding(tmp_path, s, settled, 0.00008)

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        if url == feed.OKX_FUNDING:
            rows = [{"fundingTime": str(t), "fundingRate": "0.00008"} for t in settled[::-1][:100]]
            return {"code": "0", "data": rows}
        if params.get("bar") != "1H":
            raise TimeoutError
        j = SYMBOLS.index(params["instId"].removesuffix("-SWAP"))
        end = int(params.get("after", now))
        data = [
            [str(start + h * HOUR_MS), *[str(prices[h, j])] * 4, "1", "1", "1", "1"]
            for h in range(n - 1, -1, -1)
            if kept[h] and start + h * HOUR_MS < end
        ]
        return {"code": "0", "data": data[: int(params["limit"])]}

    source = feed.LiveFeed(fetch, SYMBOLS, lambda: now)
    asyncio.run(source.refresh())
    asyncio.run(source.refresh())  # dziura znana giełdzie nie kasuje okna
    perps = tuple(
        live.LiveInstrument("okx", "perp", s, D("0.1"), D("0.1"), D("0.1"), 0) for s in SYMBOLS
    )
    snap = replace(source.snapshot(), instruments=perps)
    assert snap.hours["BTC-USDT"].height == feed.KEEP["1H"]
    monkeypatch.setattr(live, "MEASURED", VERSION)
    history = cli.load(tmp_path, SYMBOLS, FROZEN_FROM_MS)
    assert not history.obs.mask[n - hole]
    got = cli.read_all(history)[-1][1]
    assert got is not None
    assert got == live.regime_now(snap)


def fake_history(days: int) -> cli.History:
    n = days * 24
    mask = np.ones(n, dtype=bool)
    mask[:24] = False
    values = np.tile([0.0, -3.0, 0.0001], (n, 1))
    return cli.History(Observations(values, mask, n * HOUR_MS), 0, np.zeros(n), np.zeros(n))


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
    history = cli.History(
        Observations(values, np.ones(n, dtype=bool), n * HOUR_MS),
        0,
        np.linspace(0, 0.001 * (n - 1), n, dtype=np.float64),  # rynek rośnie o 0,1% na godzinę
        np.zeros(n),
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
    # range → panic → (brak) → range → calm_up: przerwa nie ukrywa zmiany
    assert got["changes_per_day"] == 3 / 4
    # doby od godzin 24, 48 (range) i 72 (bez pełnej następnej doby)
    assert set(got["next_day"]) == {"range"}
    row = got["next_day"]["range"]
    assert row["days"] == 2
    assert row["median_return"] == pytest.approx(0.024)
    assert row["median_volatility"] == pytest.approx(0.001 * 24**0.5)
    json.dumps(got)


def test_the_day_after_a_crash_is_not_a_missing_reading() -> None:
    history = fake_history(10)
    history.obs.values[100, 0] = PANIC_TREND
    names = {t: Regime("range", D(1), t, "m") for t in range(80, 200) if not 101 <= t < 130}
    got = cli.measure(history, [(t, names.get(t)) for t in range(80, 200)])
    assert got["hours_after_crash"] == 23  # godziny 101–123, a 124–129 to zwykły brak
    assert got["coverage"] == 91 / 97
    assert got["years"]["1970"]["brak"] == 29 / 120


def rising(days_before: int, days: int) -> cli.History:
    """Rynek rosnący godzina w godzinę; historia zaczyna się `days_before` dni przed 09.2021."""
    history = fake_history(days)
    history.obs.values[:, 0] = np.exp(-3.0) * 1.5 / 7**0.5  # tydzień: półtora zwykłego ruchu
    return replace(history, start_ms=cli.FUNDING_FROM_MS - days_before * 24 * HOUR_MS)


def test_only_early_hours_without_funding_are_excused() -> None:
    """Godziny policzone ręcznie: 60 dni przed 09.2021 bez fundingu, w nich krach w godzinie 1000,
    potem 40 dni z fundingiem i pięciodniową przerwą."""
    history = rising(60, 100)
    values = history.obs.values
    values[24 : 60 * 24, 2] = np.nan  # pierwsza doba ma zera poza maską: to nie jest funding
    values[80 * 24 : 85 * 24, 2] = np.nan
    values[1000, 0] = PANIC_TREND
    readings = cli.read_all(history)
    assert (readings[0][0], len(readings)) == (503, 1897)
    year = cli.yearly(history, readings)["2021"]
    # krach (1) i sześć godzin, w których krach sprzed 1–6 dni zamienia tydzień w rynek boczny
    named_early, after = 7, 23
    early = 1440 - 503 - named_early - after
    assert year["hours"] == 1897
    assert year["after_crash"] == after / 1897
    assert year["no_funding_before"] == early / 1897
    assert year["no_funding_later"] == 120 / 1897
    assert year["read_or_no_funding"] == pytest.approx((7 + 840 + early) / 1897)
    assert year["funding_hours"] == 960
    assert year["funding_coverage"] == 840 / 960
    assert year["brak"] == (early + after + 120) / 1897
    assert cli.funding_gaps(history) == [["2021-09-21T00:00:00+00:00", "2021-09-26T00:00:00+00:00"]]


def test_funding_must_start_on_time() -> None:
    history = rising(60, 100)
    values = history.obs.values
    assert cli.funding_in_time(history)
    values[24 : 60 * 24, 2] = np.nan
    assert cli.funding_in_time(history)  # pierwsza stawka dokładnie w dniu, od którego jej wymagamy
    assert cli.funding_gaps(history) == []
    values[60 * 24, 2] = np.nan
    assert not cli.funding_in_time(history)  # godzinę później; zera z pierwszej doby się nie liczą
    values[24:, 2] = np.nan
    assert not cli.funding_in_time(history)


def test_btc_judges_the_names() -> None:
    n = 24 * 20
    btc = np.zeros(n)
    btc[200:] = 0.1  # wzrost o 10% w jednej godzinie
    btc[400:] = 0.1 + PANIC_TREND  # i krach
    history = cli.History(
        Observations(np.zeros((n, 3)), np.ones(n, dtype=bool), n * HOUR_MS), 0, np.zeros(n), btc
    )

    def named(t: int) -> str | None:
        if t < 200:
            return "range"
        if t < 300:
            return "calm_up"
        if t < 320:
            return "hot_up"  # tydzień BTC: do 367 plus, od 368 zero
        if t < 400:
            return "down"
        return {400: None, 401: "range"}.get(t, "panic")

    got = cli.against_btc(history, [(t, named(t)) for t in range(n)])
    assert got["up_agrees"] == 1.0
    assert got["down_agrees"] == 0.0
    assert got["crash_hours"] == {"brak": 1, "panic": 22, "range": 1}
    # bok: 32 godziny bez ruchu i jedna w krachu; wzrost i spadek po 0,1
    assert got["side_size"] == 0.0
    swapped = {"calm_up": "down", "hot_up": "down", "range": "calm_up", "down": "range"}
    names = [(t, swapped.get(named(t) or "", named(t))) for t in range(n)]
    got = cli.against_btc(history, names)
    assert got["up_agrees"] == 0.0
    assert got["side_size"] == math.inf  # „wzrost” bez ruchu niczego nie dowodzi
    assert cli.against_btc(history, [(0, None)])["side_size"] == math.inf


BTC: dict[str, Any] = {
    "up_agrees": 0.7,
    "down_agrees": 0.7,
    "side_size": 0.6,
    "crash_hours": {"brak": 48, "panic": 50, "range": 2},
}
DAY_AFTER: dict[str, Any] = {
    "calm_up": {"median_volatility": 0.03},
    "hot_up": {"median_volatility": 0.031},
}
NONE: dict[str, Any] = {}
FULL = {
    "hours": 2160,
    "read_or_no_funding": 0.7,
    "funding_hours": 2160,
    "funding_coverage": 0.7,
}
GOOD: dict[str, Any] = {
    "coverage": 0.8,
    "sure_share": 0.5,
    "changes_per_day": 2.0,
    "names": {"calm_up": 0.05, "down": 0.05, "hot_up": 0.01, "panic": 0.09, "range": 0.8},
    "btc": BTC,
    "next_day": DAY_AFTER,
    "years": {
        "2020": FULL | {"funding_hours": 0, "funding_coverage": 0.0},
        "2021": FULL | {"hours": 8760},
        "2022": FULL,
        "2023": dict.fromkeys(FULL, 0.1) | {"hours": 2159, "funding_hours": 2159},
    },
    "funding_in_time": True,
}


def year(name: str, **change: float) -> dict[str, Any]:
    years = GOOD["years"]
    return {"years": years | {name: years[name] | change}}


@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"coverage": 0.799}, "80% godzin"),
        # jeden zły rok wystarczy, także 2020 bez ani jednej godziny z fundingiem
        (year("2020", read_or_no_funding=0.699), "tylko fundingu"),
        (year("2022", read_or_no_funding=0.699), "tylko fundingu"),
        (year("2022", funding_coverage=0.699), "bez wyjątków"),
        ({"funding_in_time": False}, "funding jest w danych"),
        ({"years": {"2021": FULL}}, "rok 2020 jest w danych"),
        ({"years": {"2020": FULL | {"hours": 2159}, "2021": FULL}}, "rok 2020 jest w danych"),
        ({"sure_share": 0.499}, "50% odczytów"),
        ({"changes_per_day": 2.01}, "2 zmiany nazwy"),
        ({"names": GOOD["names"] | {"down": 0.049}}, "każda nazwa się zdarza"),
        ({"names": GOOD["names"] | {"hot_up": 0.009}}, "każda nazwa się zdarza"),
        ({"names": GOOD["names"] | {"range": 0.801}}, "ponad 80%"),
        ({"btc": BTC | {"up_agrees": 0.699}}, "we wzroście"),
        ({"btc": BTC | {"down_agrees": 0.699}}, "w spadku"),
        ({"btc": BTC | {"side_size": 0.601}}, "bocznym"),
        ({"next_day": DAY_AFTER | {"hot_up": {"median_volatility": 0.03}}}, "nerwowa"),
        ({"next_day": NONE}, "nerwowa"),
        ({"btc": BTC | {"crash_hours": {"brak": 51, "panic": 49}}}, "krach BTC"),
        ({"btc": BTC | {"crash_hours": NONE}}, "krach BTC"),
        ({"btc": BTC | {"crash_hours": {"panic": 97, "calm_up": 3}}}, "dopuszczających"),
        ({"btc": BTC | {"crash_hours": {"panic": 97, "range": 3}}}, "dopuszczających"),
        ({"btc": BTC | {"crash_hours": {"panic": 97, "hot_up": 3}}}, "dopuszczających"),
    ],
)
def test_conditions_set_before_the_measurement(change: dict[str, Any], text: str) -> None:
    assert cli.problems(GOOD) == []
    (found,) = cli.problems(GOOD | change)
    assert text in found


def test_no_years_is_no_proof() -> None:
    assert len(cli.problems(GOOD | {"years": NONE})) == 3


def test_late_funding_and_weak_years_reach_the_report() -> None:
    history = rising(60, 100)
    history.obs.values[24 : 60 * 24 + 1, 2] = np.nan
    report = cli.measure(history, cli.read_all(history))
    assert "funding jest w danych od 09.2021" in cli.problems(report)
    assert cli.notes(report) == [
        "przerwa w fundingu: 2021-09-01T00:00:00+00:00 – 2021-09-01T01:00:00+00:00"
    ]
    weak = GOOD["years"] | {"2020": FULL | {"read_or_no_funding": 0.799}}
    weak |= {"2021": FULL | {"read_or_no_funding": 0.8}, "2022": FULL}
    (note,) = cli.notes({"years": weak, "funding_gaps": []})
    assert note.startswith("2020: 79.9% poniżej 80%")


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
    assert main(args) == 1  # raport jest, ale zielony kod znaczyłby spełnione warunki
    assert ends == [FROZEN_FROM_MS]
    report = json.loads(out.read_text(encoding="utf-8"))
    whole = {
        "range": 1.0,
        "read_or_no_funding": 1.0,
        "no_funding_before": 0.0,
        "no_funding_later": 0.0,
        "after_crash": 0.0,
        "funding_hours": 0,
        "funding_coverage": 0.0,
    }
    assert report["names"] == {"range": 1.0}
    assert report["years"] == {
        "1970": {**whole, "hours": 8760 - 503},
        "1971": {**whole, "hours": 840},
    }
    assert len(report["problems"]) == 9
    assert "żadna nazwa ponad 80% odczytów" in capsys.readouterr().out
    monkeypatch.setattr(cli, "problems", lambda _report: [])  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    assert main(args) == 0
    assert "detektor: warunki spełnione" in capsys.readouterr().out
    history = fake_history(5)
    assert main(args) == 1
    monkeypatch.undo()
    assert main(args) == 1  # brak historii


def test_engine_command_prints_the_version_of_the_rules(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["engine"]) == 0
    assert capsys.readouterr().out == engine_id() + "\n"


def test_detector_command_says_whether_the_brain_may_start(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(regime, "MEASURED", "rg-3-inna")
    assert main(["detector"]) == 5
    assert capsys.readouterr().out == f"bez zaliczonego pomiaru {regime.VERSION}\n"
    monkeypatch.setattr(regime, "MEASURED", regime.VERSION)
    assert main(["detector"]) == 0
    assert capsys.readouterr().out == f"zmierzony {regime.VERSION}\n"
