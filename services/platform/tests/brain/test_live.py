"""Mózg na żywo: te same okazje co w laboratorium, nic z przyszłości, brak danych = odmowa."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal

import numpy as np
import polars as pl
import pytest

from goatcash.bot_core.api import GuardState, LimitBook
from goatcash.brain._impl import live
from goatcash.brain._impl.labels import Candidate
from goatcash.brain._impl.live import (
    BTC,
    GROUPS,
    HOUR_MS,
    MINUTE_MS,
    LiveInstrument,
    Snapshot,
    beta_to_btc,
    market_state,
    opportunities,
    quality,
    regime_now,
)
from goatcash.brain._impl.regime import (
    NAMES,
    VERSION,
    Observations,
    current_regime,
    observations,
)
from goatcash.brain._impl.scanners import HOURLY, ScanParams, scan
from goatcash.brain.api import CycleInput, Opportunity, Regime, decide_cycle
from goatcash.marketdata.api import load_universe

D = Decimal
DAY = 20_800 * 86_400_000  # północ UTC
LAG = 2_000  # świeca odebrana 2 s po zamknięciu; decyzja liczy się od zamknięcia
SYMBOLS = (BTC, "ETH-USDT", "DOGE-USDT")


def walk(seed: int, n: int, *, start: int, width: int, vol: float = 0.002) -> pl.DataFrame:
    """Świece `width` ms od `start`; ciąg cen o skupionej zmienności."""
    rng = np.random.default_rng(seed)
    level = np.exp(0.5 * np.sin(np.arange(n) / 97))
    close = 100 * np.exp(np.cumsum(rng.standard_t(4, n) * vol * level))
    opened = np.concatenate([[100.0], close[:-1]])
    noise = np.abs(rng.normal(0, vol / 2, (2, n)))
    ts = start + np.arange(n, dtype=np.int64) * width
    return pl.DataFrame(
        {
            "ts_ms": ts,
            "open": opened,
            "high": np.maximum(opened, close) * (1 + noise[0]),
            "low": np.minimum(opened, close) * (1 - noise[1]),
            "close": close,
            "known_at_ms": ts + width + LAG,
        }
    )


def instrument(symbol: str) -> LiveInstrument:
    return LiveInstrument("okx", "perp", symbol, D("0.0001"), D("0.001"), D("0.01"), DAY - 10**12)


def snapshot(
    now: int, minutes: Mapping[str, pl.DataFrame], hours: Mapping[str, pl.DataFrame]
) -> Snapshot:
    """Dane tak, jak widać je w `now`: nic, co przyszło później."""

    def seen(frames: Mapping[str, pl.DataFrame]) -> dict[str, pl.DataFrame]:
        return {s: f.filter(pl.col("known_at_ms") <= now) for s, f in frames.items()}

    return Snapshot(
        now_ms=now,
        instruments=tuple(instrument(s) for s in SYMBOLS),
        minutes=seen(minutes),
        hours=seen(hours),
        funding={},
        turnover={s: (D(900_000_000), D(500_000_000)) for s in SYMBOLS},
        stable=(D("1.0001"), now - 1_000),
        outage=(False, now - 1_000),
    )


@pytest.fixture(scope="module")
def market() -> tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]]:
    """2300 minut i 800 godzin kończących się w tej samej chwili."""
    end = DAY + 40 * HOUR_MS
    n, h = 2_300, 800
    minutes = {
        s: walk(i, n, start=end - n * MINUTE_MS, width=MINUTE_MS) for i, s in enumerate(SYMBOLS)
    }
    hours = {
        s: walk(50 + i, h, start=end - h * HOUR_MS, width=HOUR_MS, vol=0.01)
        for i, s in enumerate(SYMBOLS)
    }
    return minutes, hours


END = DAY + 40 * HOUR_MS
SEEN = END - 1  # poprzedni cykl znał wszystko oprócz ostatniej minuty


Key = tuple[str, str, str, int]


def closed(frame: pl.DataFrame, width: int) -> pl.DataFrame:
    """Historia laboratorium zna świecę od jej końca, a nie od chwili odbioru."""
    return frame.with_columns((pl.col("ts_ms") + width).alias("known_at_ms"))


def key(symbol: str, c: Candidate | Opportunity) -> Key:
    side = c.side if isinstance(c, Candidate) else c.direction
    return (symbol, c.family, side, c.decided_ms)


def test_minute_by_minute_equals_the_laboratory(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    """Skaner puszczony raz na całej historii i skaner minuta po minucie zgłaszają to samo."""
    minutes, hours = market
    first = END - 500 * MINUTE_MS
    lab = {
        key(s, c): c
        for s in SYMBOLS
        for c in scan(closed(minutes[s], MINUTE_MS), perp=True)
        if c.decided_ms >= first + MINUTE_MS
    }
    found: dict[Key, Opportunity] = {}
    for now in range(first + MINUTE_MS + 5_000, END + 5_001, MINUTE_MS):
        got, skipped = opportunities(snapshot(now, minutes, hours))
        assert not skipped
        found |= {key(o.symbol, o): o for o in got if o.horizon == "1m"}
    assert found.keys() == lab.keys()
    assert len({k[1] for k in lab}) == 3  # trzy rodziny bez fundingu
    for k, o in found.items():
        assert float(o.reference) == lab[k].reference
        assert float(o.stop) == pytest.approx(lab[k].stop, rel=1e-9)
        assert float(o.target_r) == pytest.approx(lab[k].target_r, rel=1e-6)
        assert o.max_minutes == lab[k].max_minutes


def test_hourly_scan_equals_the_laboratory(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    """Godzina złożona z minut w laboratorium i godzina z giełdy dają te same okazje."""
    _, hours = market
    lab: set[Key] = set()
    found: dict[Key, Opportunity] = {}
    for s in SYMBOLS:
        h = hours[s]
        parts = [h.with_columns(pl.col("ts_ms") + i * MINUTE_MS) for i in range(60)]
        known = pl.col("ts_ms") + MINUTE_MS
        built = pl.concat(parts).with_columns(known.alias("known_at_ms")).sort("ts_ms")
        lab |= {key(s, c) for c in scan(built, perp=True, params=HOURLY)}
    first = END - 400 * HOUR_MS
    lab = {k for k in lab if k[3] > first}
    for now in range(first + HOUR_MS + 5_000, END + 5_001, HOUR_MS):
        got, _ = opportunities(snapshot(now, {}, hours))
        found |= {key(o.symbol, o): o for o in got}
    assert found.keys() == lab
    assert len(lab) > 20
    assert {o.max_minutes for o in found.values()} <= {72 * 60, 48 * 60}


def test_only_the_newest_closed_candle_counts(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    minutes, hours = market
    for back in range(300):
        now = END - back * MINUTE_MS + 5_000
        snap = snapshot(now, minutes, {**hours})
        got = [o for o in opportunities(snap)[0] if o.horizon == "1m"]
        if got:
            break
    else:
        raise AssertionError("brak okazji w danych testowych")
    assert all(now - o.decided_ms < MINUTE_MS for o in got)
    # ta sama minuta, zanim przyszła świeca, i minutę później bez nowej świecy: nic
    before = snapshot(now - 4_000, minutes, hours)
    assert not [o for o in opportunities(before)[0] if o.decided_ms >= got[0].decided_ms]
    late = replace(snap, now_ms=now + MINUTE_MS)
    assert not [o for o in opportunities(late)[0] if o.horizon == "1m"]
    # świeca oznaczona chwilą z przyszłości nie wchodzi
    future = {
        s: f.with_columns(pl.col("known_at_ms") + 60 * MINUTE_MS) for s, f in snap.minutes.items()
    }
    assert not [o for o in opportunities(replace(snap, minutes=future))[0] if o.horizon == "1m"]


def test_opportunity_goes_through_the_whole_engine(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    minutes, hours = market
    accepted = 0
    for back in range(500):
        now = END - back * MINUTE_MS + 5_000
        snap = snapshot(now, minutes, hours)
        got, _ = opportunities(snap)
        if not got:
            continue
        state = replace(market_state(snap, SEEN), btc_move_15m=D(0))
        cycle = CycleInput(
            now, Regime("range", D("0.9"), now, "rg"), state, GuardState.start(D(10_000), now),
            LimitBook(), (), got,
        )  # fmt: skip
        out = decide_cycle(cycle)
        assert len(out.cards) == len(got)
        # maker 0,02% + taker 0,05% + poślizg 0,03%; najmniejsze zlecenie 0,01 sztuki
        assert {o.cost_fraction for o in got} == {D("0.0010")}
        assert all(o.min_notional == D("0.01") * o.reference for o in got)
        assert all(c.klass not in {"A", "B"} for c in out.cards)
        accepted += sum(c.accepted for c in out.cards)
    assert accepted > 0


# --- stan rynku ---------------------------------------------------------------------------


def test_market_state_from_the_last_minutes(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    snap = snapshot(END + 5_000, *market)
    state = market_state(snap, SEEN)
    closes = market[0][BTC]["close"]
    assert state.data_age_ms == 5_000
    assert state.btc_move_15m is not None
    assert float(state.btc_move_15m) == pytest.approx(closes[-1] / closes[-16] - 1)
    assert (state.stablecoin_price, state.exchange_ok) == (D("1.0001"), True)


def test_unknown_market_is_none_not_a_default(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    snap = snapshot(END + 5_000, *market)
    empty = market_state(replace(snap, minutes={}, stable=None), SEEN)
    assert (empty.data_age_ms, empty.btc_move_15m, empty.stablecoin_price) == (None, None, None)
    assert empty.exchange_ok is None  # nic nie przyszło: może to nasza sieć (recenzja W2)
    assert market_state(replace(snap, minutes={}), SEEN).exchange_ok is False
    # kurs USDC jest, ale sprzed ostatniego pobrania
    unanswered = replace(snap, minutes={}, asked_ms=snap.now_ms - 999)
    assert market_state(unanswered, SEEN).exchange_ok is None
    assert market_state(replace(snap, instruments=()), SEEN).exchange_ok is None
    # stan giełdy: ogłoszona przerwa to awaria, a cisza dłuższa niż 15 minut to „nie wiadomo”
    for outage, expected in [
        ((True, snap.now_ms), False),
        ((False, snap.now_ms - 15 * MINUTE_MS), True),
        ((False, snap.now_ms - 15 * MINUTE_MS - 1), None),
        ((True, snap.now_ms - 15 * MINUTE_MS - 1), None),
        ((False, snap.now_ms + 1), None),
        (None, None),
    ]:
        assert market_state(replace(snap, outage=outage), SEEN).exchange_ok is expected
    assert market_state(replace(snap, minutes={}, outage=None), SEEN).exchange_ok is False
    old = replace(snap, stable=(D(1), snap.now_ms - 2 * MINUTE_MS - 1))
    assert market_state(old, SEEN).stablecoin_price is None
    assert (
        market_state(replace(snap, stable=(D(1), snap.now_ms + 1)), SEEN).stablecoin_price is None
    )
    # dziura 15 minut wcześniej: ruchu BTC nie znamy
    last = int(snap.minutes[BTC]["ts_ms"][-1])
    holed = snap.minutes[BTC].filter(pl.col("ts_ms") != last - 15 * MINUTE_MS)
    assert (
        market_state(replace(snap, minutes={**snap.minutes, BTC: holed}), SEEN).btc_move_15m is None
    )
    # jedna z trzech par stoi: poniżej 80%, giełda niesprawna, a wiek danych BTC rośnie
    stuck = {**snap.minutes, "ETH-USDT": snap.minutes["ETH-USDT"][:-1]}
    assert market_state(replace(snap, minutes=stuck), SEEN).exchange_ok is False
    assert market_state(replace(snap, now_ms=snap.now_ms + MINUTE_MS), SEEN).data_age_ms == 65_000


def test_crash_hidden_by_an_outage_is_still_an_anomaly() -> None:
    """Recenzja X2: BTC spadł o 9% i stanął, gdy giełda milczała; po powrocie musi to być widać."""
    n, back = 180, 60 * MINUTE_MS
    end = DAY + n * MINUTE_MS
    ts = DAY + np.arange(n) * MINUTE_MS
    close = np.where(np.arange(n) < n - 40, 100.0, 91.0)  # krach 40 minut temu
    known = np.where(ts < end - back, ts + MINUTE_MS + 500, end + 1_000)  # reszta przyszła teraz
    frame = pl.DataFrame({"ts_ms": ts, "close": close, "known_at_ms": known})
    snap = Snapshot(end + 2_000, (), {BTC: frame}, {}, {}, {}, None, None)
    assert market_state(snap, end - MINUTE_MS + 2_000).btc_move_15m == D("-0.09")
    # poprzedni cykl już to widział: liczy się tylko ostatnie okno
    assert market_state(snap, end + 1_500).btc_move_15m == 0
    # ruch starszy niż godzina nie wraca
    old = np.where(np.arange(n) < n - 80, 100.0, 91.0)
    calm = {BTC: frame.with_columns(close=pl.Series(old))}
    assert market_state(replace(snap, minutes=calm), 0).btc_move_15m == 0
    # bieżącego okna brak: krach i tak widać, a spokoju nie zgadujemy
    holed = {BTC: frame.filter(pl.col("ts_ms") != ts[-16])}
    assert market_state(replace(snap, minutes=holed), 0).btc_move_15m == D("-0.09")
    holed = {BTC: calm[BTC].filter(pl.col("ts_ms") != ts[-16])}
    assert market_state(replace(snap, minutes=holed), 0).btc_move_15m is None


# --- dane instrumentu ---------------------------------------------------------------------


def test_volume_is_the_smaller_exchange_and_must_agree() -> None:
    inst = instrument("ETH-USDT")
    snap = Snapshot(DAY, (inst,), {}, {}, {}, {}, None, None)
    table = {
        (D(900), D(400)): (D(400), True),
        (D(1000), D(50)): (D(50), True),
        (D(1000), D(49)): (D(49), False),
        (None, D(400)): (None, None),
        (D(900), None): (None, None),
        (D(0), D(0)): (None, None),
    }
    for pair, expected in table.items():
        q = quality(replace(snap, turnover={"ETH-USDT": pair}), inst)
        assert (q.volume_24h_usd, q.volume_credible) == expected
    assert quality(snap, inst).volume_24h_usd is None
    assert quality(snap, inst).listed_days == 10**12 // 86_400_000
    assert quality(snap, replace(inst, listed_ms=None)).listed_days is None


def test_beta_against_an_independent_formula() -> None:
    btc = walk(1, 400, start=DAY, width=HOUR_MS, vol=0.01)
    noise = walk(2, 400, start=DAY, width=HOUR_MS, vol=0.002)["close"] / 100
    coin = btc.with_columns((pl.col("close") ** 1.7 * noise).alias("close"))
    x = np.diff(np.log(btc["close"].to_numpy()[-241:]))
    y = np.diff(np.log(coin["close"].to_numpy()[-241:]))
    expected = np.polyfit(x, y, 1)[0]
    beta = beta_to_btc(coin, btc)
    assert beta is not None
    assert float(beta) == pytest.approx(expected, abs=1e-4)
    assert float(beta) == pytest.approx(1.7, abs=0.1)
    assert beta_to_btc(btc, btc) == 1
    assert beta_to_btc(coin[:121], btc) is not None
    assert beta_to_btc(coin[:120], btc) is None
    assert beta_to_btc(None, btc) is None
    assert beta_to_btc(btc.with_columns(pl.lit(1.0).alias("close")), btc) == 0
    assert beta_to_btc(coin, btc.with_columns(pl.lit(1.0).alias("close"))) is None


def test_candidate_without_beta_is_reported_not_guessed(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    minutes, _ = market
    for back in range(300):
        got, skipped = opportunities(snapshot(END - back * MINUTE_MS + 5_000, minutes, {}))
        assert not got
        if skipped:
            assert {s.why for s in skipped} == {"brak bety do BTC"}
            return
    raise AssertionError("brak kandydatów w danych testowych")


def test_every_pair_of_the_universe_has_a_group() -> None:
    assert {s.split("-")[0] for s in load_universe().symbols} == GROUPS.keys()


def test_carry_needs_funding(
    market: tuple[dict[str, pl.DataFrame], dict[str, pl.DataFrame]],
) -> None:
    minutes, hours = market
    snap = snapshot(END + 5_000, minutes, hours)
    paid = {s: pl.DataFrame({"ts_ms": [END - 8 * HOUR_MS], "value": [0.001]}) for s in SYMBOLS}
    carry = [o for o in opportunities(replace(snap, funding=paid))[0] if o.family == "carry"]
    assert {o.direction for o in carry} == {"short"}
    assert {o.horizon for o in carry} >= {"1h"}
    spot = tuple(replace(i, market="spot") for i in snap.instruments)
    assert not [
        o
        for o in opportunities(replace(snap, funding=paid, instruments=spot))[0]
        if o.family == "carry" or o.direction == "short"
    ]


# --- reżim --------------------------------------------------------------------------------


def test_regime_reads_the_same_hours_as_the_measurement(monkeypatch: pytest.MonkeyPatch) -> None:
    """Macierz cen i stawek trafia do detektora we właściwych wierszach."""
    symbols = [f"C{i}-USDT" for i in range(6)]
    n = live.REGIME_HOURS + 40
    end = DAY + 10 * HOUR_MS
    hours = {s: walk(i, n, start=end - n * HOUR_MS, width=HOUR_MS) for i, s in enumerate(symbols)}
    funding = {
        s: pl.DataFrame({"ts_ms": [end - 12 * HOUR_MS, end - 4 * HOUR_MS], "value": [0.1, 0.2]})
        for s in symbols
    }
    seen: dict[str, np.ndarray] = {}

    def fake_obs(closes: np.ndarray, rates: np.ndarray, end_ms: int) -> int:
        seen["closes"], seen["rates"] = closes, rates
        return end_ms

    def fake_regime(as_of_ms: int) -> Regime:
        return Regime("range", D("0.7"), as_of_ms, "rg")

    monkeypatch.setattr(live, "observations", fake_obs)
    monkeypatch.setattr(live, "current_regime", fake_regime)
    monkeypatch.setattr(live, "MEASURED", VERSION)
    snap = Snapshot(
        end + 5_000, tuple(instrument(s) for s in symbols), {}, hours, funding, {}, None, None
    )
    assert regime_now(snap) == Regime("range", D("0.7"), end, "rg")
    assert regime_now(replace(snap, instruments=())) is None
    for j, s in enumerate(symbols):
        assert seen["closes"][:, j].tolist() == hours[s]["close"][-live.REGIME_HOURS :].to_list()
    rates = seen["rates"][:, 0]
    assert np.isnan(rates[:-13]).all()
    # stawka z godziny end-12h znana w wierszu kończącym się o tej godzinie
    assert rates[-13:-5].tolist() == [0.1] * 8  # rozliczenie co 8 h
    assert rates[-5:].tolist() == [0.2] * 5
    # rozliczenie co 4 h jest liczone na 8 h, a podwójny wpis to nadal jedno rozliczenie
    often = [end - 8 * HOUR_MS, end - 4 * HOUR_MS, end - 4 * HOUR_MS + 5]
    paid = pl.DataFrame({"ts_ms": often, "value": [0.1, 0.1, 0.1]})
    regime_now(replace(snap, funding=dict.fromkeys(symbols, paid)))
    assert seen["rates"][-1].tolist() == [0.2] * 6
    # stawka starsza niż doba nic nie mówi
    old = pl.DataFrame({"ts_ms": [end - 40 * HOUR_MS], "value": [0.3]})
    regime_now(replace(snap, funding=dict.fromkeys(symbols, old)))
    known = np.flatnonzero(np.isfinite(seen["rates"][:, 0])) - live.REGIME_HOURS
    assert known.tolist() == list(range(-41, -16))
    # brak jednej godziny to dziura, a nie przesunięcie
    gap = {**hours, symbols[0]: hours[symbols[0]].filter(pl.col("ts_ms") != end - 5 * HOUR_MS)}
    regime_now(replace(snap, hours=gap))
    assert np.isnan(seen["closes"][-5, 0])
    assert seen["closes"][-4, 0] == hours[symbols[0]]["close"][-4]
    # ostatnia godzina: 5 z 6 par wystarcza, 4 z 6 to za mało
    late = {s: hours[s].filter(pl.col("ts_ms") != end - HOUR_MS) for s in symbols[:2]}
    assert regime_now(replace(snap, hours={**hours, symbols[0]: late[symbols[0]]})) is not None
    assert regime_now(replace(snap, hours={**hours, **late})) is None
    monkeypatch.setattr(live, "MEASURED", "rg-inna")  # progi zmienione po pomiarze
    assert regime_now(snap) is None


def test_funding_is_compared_per_eight_hours() -> None:
    at = np.array([0, 8, 12, 16, 17, 40]) * HOUR_MS
    got = live.per_eight_hours(at, np.full(6, 0.0001))
    np.testing.assert_allclose(got, [0.0001, 0.0001, 0.0002, 0.0002, 0.0008, 0.0001])
    assert live.per_eight_hours(at[:1], np.array([0.3])).tolist() == [0.3]


GOLDEN = {"rg-3-c0805f883589": "b00f0f913553"}  # wersja progów → skrót odczytów na stałej serii


def test_golden_readings_need_a_new_version() -> None:
    """Zmiana wzoru zmienia odczyty. Wtedy: podnieś numer w `VERSION`, wyczyść `MEASURED`, zmierz
    detektor od nowa (ADR-0014, BA-19) i dopiero wtedy wpisz tu nowy skrót."""
    n, coins = 24 * 80, 8
    rng = np.random.default_rng(11)
    size = np.repeat([0.004, 0.009, 0.005, 0.012], n // 4)[:, None]
    drift = np.repeat(rng.normal(0, 0.0011, 16), n // 16)[:, None]
    steps = drift + size * (rng.normal(0, 0.8, (n, 1)) + rng.normal(0, 0.6, (n, coins)))
    prices = 100 * np.exp(np.cumsum(steps, axis=0))
    grid = np.arange(n) * HOUR_MS
    symbols = [f"C{i}" for i in range(coins)]
    hours = {s: pl.DataFrame({"ts_ms": grid, "close": prices[:, j]}) for j, s in enumerate(symbols)}
    paid = grid[::4]
    rates = {
        s: pl.DataFrame({"ts_ms": paid, "value": 0.00008 + 0.00004 * np.sin(paid / 4e8 + j)})
        for j, s in enumerate(symbols)
    }
    closes, funding = live.hourly_matrix(symbols, hours, rates, grid)
    obs = observations(closes, funding, n * HOUR_MS)
    lines: list[str] = []
    for t in range(500, n):
        part = Observations(obs.values[: t + 1], obs.mask[: t + 1], int(grid[t]) + HOUR_MS)
        got = current_regime(part)
        lines.append("brak" if got is None else f"{got.name} {got.match}")
    assert {x.split(" ")[0] for x in lines} == {"brak", "panic", *NAMES}
    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()[:12]
    assert {VERSION: digest} == GOLDEN


def test_scanner_gets_hours_only_after_the_last_hole() -> None:
    frame = walk(1, 10, start=0, width=HOUR_MS)
    assert live.after_hole(frame).equals(frame)
    cut = frame.filter(~pl.col("ts_ms").is_in([2 * HOUR_MS, 6 * HOUR_MS]))
    assert live.after_hole(cut)["ts_ms"].to_list() == [h * HOUR_MS for h in (7, 8, 9)]
    assert live.after_hole(frame.clear()).height == 0


def test_opportunities_scan_hours_after_the_hole(monkeypatch: pytest.MonkeyPatch) -> None:
    hours = {s: walk(1, 30, start=END - 30 * HOUR_MS, width=HOUR_MS) for s in SYMBOLS}
    cut = {s: f.filter(pl.col("ts_ms") != END - 10 * HOUR_MS) for s, f in hours.items()}
    sizes: list[int] = []

    def fake_scan(frame: pl.DataFrame, **_: object) -> list[object]:
        sizes.append(frame.height)
        return []

    monkeypatch.setattr(live, "scan", fake_scan)
    opportunities(snapshot(END + 5_000, {}, cut))
    assert set(sizes) == {9}


def test_scan_window_is_long_enough() -> None:
    p = ScanParams()
    assert p.lookback + p.trend + 1 <= live.MINUTE_ROWS
    assert HOURLY.lookback + HOURLY.trend + 1 <= live.HOUR_ROWS <= live.REGIME_HOURS
