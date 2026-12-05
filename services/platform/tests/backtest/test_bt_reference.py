"""G11p: 3 strategie referencyjne zgodne z niezależnym przeliczeniem (F-22).

Kryterium (testy.md, 3a): kup i trzymaj, przecięcie EMA, przecięcie EMA ze stałym SL i TP;
identyczne transakcje, kapitał końcowy różnica < 0,01%. Wzorzec: `bt_helpers.reference_run`
(EMA z TA-Lib, kwoty w ułamkach dokładnych) oraz przykłady policzone ręcznie (liczby wpisane
w test). Dane dobrane tak, żeby strategie dawały wiele transakcji, wyjścia przez SL i TP,
historia przed początkiem testu była dłuższa niż rozgrzewka EMA, a na końcu testu zostawała
otwarta pozycja (zamknięcie `end_of_test`).
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction

import pytest
from bt_helpers import PAIR, T0, H, RefTrade, random_bars, reference_run, source
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import BuyAndHold, Costs, Ema, EmaCross, Trade, run_backtest
from goatcash.features.api import RefBar, ema_values

TOL = 1e-4  # 0,01% kapitału końcowego (kryterium G11p)


def _same_trades(got: tuple[Trade, ...], want: list[RefTrade]) -> None:
    assert len(got) == len(want)
    for g, w in zip(got, want, strict=True):
        assert (g.entry_bar_ms, g.exit_bar_ms, g.exit_reason) == (
            w.entry_bar_ms,
            w.exit_bar_ms,
            w.reason,
        )
        assert g.entry_price == pytest.approx(float(w.entry_price), rel=1e-12)
        assert g.exit_price == pytest.approx(float(w.exit_price), rel=1e-12)
        assert g.pnl == pytest.approx(float(w.pnl), rel=1e-9, abs=1e-6)


def _check(  # noqa: PLR0913
    bars: list[RefBar],
    cfg: BuyAndHold | EmaCross,
    *,
    start: int,
    end: int,
    fee: float = 0.001,
    slip: float = 0.0005,
) -> tuple[tuple[Trade, ...], list[RefTrade]]:
    res = run_backtest(
        source(bars),
        PAIR,
        start_ms=start,
        end_ms=end,
        strategy=cfg,
        costs=Costs(taker_fee=fee, slippage=slip),
    )
    kw: dict[str, object] = {}
    if isinstance(cfg, EmaCross):
        kw = {
            "fast": cfg.fast,
            "slow": cfg.slow,
            "stop_loss": cfg.stop_loss,
            "take_profit": cfg.take_profit,
        }
    want, final = reference_run(
        bars,
        start_ms=start,
        end_ms=end,
        kind=cfg.type,
        fee=fee,
        slip=slip,
        **kw,  # pyright: ignore[reportArgumentType]
    )
    _same_trades(res.run.trades, want)
    assert abs(res.run.final_capital / float(final) - 1) < TOL
    assert res.run.times_ms[-1] == end
    assert all(t.exit_bar_ms < end for t in res.run.trades)
    return res.run.trades, want


# 130 dni danych: 30 dni historii (rozgrzewka 10·26 = 260 h < 720 h), 90 dni testu i 10 dni
# po końcu testu (silnik nie może ich użyć: koniec testu = granica widoku).
BARS = random_bars(7, 24 * 130, vol=0.012)
START = T0 + 24 * 30 * H
END = T0 + 24 * 120 * H


def test_buy_and_hold_reference() -> None:
    got, _ = _check(BARS, BuyAndHold(), start=START, end=END)
    assert len(got) == 1
    assert got[0].exit_reason == "end_of_test"
    assert got[0].entry_bar_ms == START


def test_ema_cross_reference() -> None:
    got, _ = _check(BARS, EmaCross(fast=12, slow=26), start=START, end=END)
    reasons = Counter(t.exit_reason for t in got)
    assert reasons["signal"] >= 20  # wiele przecięć: test porównuje dużo transakcji


def test_ema_cross_sl_tp_reference() -> None:
    cfg = EmaCross(fast=12, slow=26, stop_loss=0.03, take_profit=0.05)
    got, _ = _check(BARS, cfg, start=START, end=END)
    reasons = Counter(t.exit_reason for t in got)
    # dane dobrane tak, żeby wystąpiły wszystkie drogi wyjścia (mutacja jednej z nich zmienia
    # transakcje)
    assert reasons["stop_loss"] >= 10
    assert reasons["take_profit"] >= 10
    assert reasons["signal"] >= 10
    assert reasons["end_of_test"] == 1


@settings(max_examples=40, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    fast=st.integers(2, 20),
    gap=st.integers(1, 30),
    sl=st.one_of(st.none(), st.floats(0.005, 0.05)),
    tp=st.one_of(st.none(), st.floats(0.005, 0.08)),
    fee=st.sampled_from([0.0, 0.001, 0.004]),
    slip=st.sampled_from([0.0, 0.0005, 0.002]),
)
def test_ema_cross_reference_random(  # noqa: PLR0913, PLR0917 (parametry Hypothesis)
    seed: int,
    fast: int,
    gap: int,
    sl: float | None,
    tp: float | None,
    fee: float,
    slip: float,
) -> None:
    """Losowe parametry, dane i koszty: transakcje identyczne z przeliczeniem."""
    slow = fast + gap
    hist = 10 * slow + 24
    bars = random_bars(seed, hist + 24 * 22, vol=0.01)  # 2 dni po końcu testu
    cfg = EmaCross(fast=fast, slow=slow, stop_loss=sl, take_profit=tp)
    start = T0 + hist * H
    _check(bars, cfg, start=start, end=T0 + (hist + 24 * 20) * H, fee=fee, slip=slip)


def test_buy_and_hold_by_hand() -> None:
    """Ręczne przeliczenie (liczby wpisane): 10 000, otwarcie 100, zamknięcie 110, prowizja
    0,1%, poślizg 0,05%.

    wejście: cena z poślizgiem 100 · 1,0005 = 100,05; ilość = 10 000 / (100,05 · 1,001)
             = 10 000 / 100,150 05 = 99,850 174 812 693 5…
    wyjście: 110 · 0,9995 = 109,945; wpływ = ilość · 109,945 · 0,999 = 10 967,049 442 31…
    """
    bars = [
        RefBar(T0, 100.0, 101.0, 99.0, 100.5, 1.0, T0 + H),
        RefBar(T0 + H, 100.5, 112.0, 100.0, 110.0, 1.0, T0 + 2 * H),
    ]
    res = run_backtest(source(bars), PAIR, start_ms=T0, end_ms=T0 + 2 * H, strategy=BuyAndHold())
    qty = Fraction(10_000) / (Fraction("100.05") * Fraction("1.001"))
    assert float(qty) == pytest.approx(99.85017481269355, rel=1e-15)
    (t,) = res.run.trades
    assert t.quantity == pytest.approx(99.85017481269355, rel=1e-12)
    assert t.entry_fill == pytest.approx(100.05, rel=1e-15)
    assert t.exit_fill == pytest.approx(109.945, rel=1e-15)
    assert res.run.final_capital == pytest.approx(10967.04944231, rel=1e-10)
    # krzywa: początek, zamknięcie 1. świecy (100,5 · ilość), koniec (po zamknięciu pozycji)
    assert res.run.equity[1] == pytest.approx(100.5 * 99.85017481269355, rel=1e-12)
    assert res.run.equity[-1] == res.run.final_capital


def _ema_sl_tp_run(bars: list[RefBar], sl: float, tp: float) -> tuple[Trade, ...]:
    """Przecięcie EMA 2/3 z SL i TP: dane rosnące po spadkach dają wejście na otwarciu
    ostatnich świec, w których sprawdzamy kolejność SL/TP."""
    res = run_backtest(
        source(bars),
        PAIR,
        start_ms=bars[0].ts_ms + 6 * H,
        end_ms=bars[-1].ts_ms + H,
        strategy=EmaCross(fast=2, slow=3, stop_loss=sl, take_profit=tp),
        costs=Costs(taker_fee=0.0, slippage=0.0),
    )
    return res.run.trades


def _cross_then(last: tuple[float, float, float, float]) -> list[RefBar]:
    # spadki, potem wzrost: EMA2 przecina EMA3 od dołu po zamknięciu świecy 6 (indeks 5),
    # wejście na otwarciu świecy 7 (indeks 6) po cenie 100
    closes = [110.0, 108.0, 106.0, 104.0, 102.0, 109.0]
    bars = [RefBar(T0 + i * H, c, c, c, c, 1.0, T0 + (i + 1) * H) for i, c in enumerate(closes)]
    o, h, lo, c = last
    bars.append(RefBar(T0 + 6 * H, o, h, lo, c, 1.0, T0 + 7 * H))
    return bars


def test_candle_touching_sl_and_tp_settles_as_sl() -> None:
    """Świeca wejścia dotyka SL (95) i TP (105): rozliczenie po SL (kryterium G11p)."""
    (t,) = _ema_sl_tp_run(_cross_then((100.0, 106.0, 94.0, 101.0)), 0.05, 0.05)
    assert t.entry_bar_ms == T0 + 6 * H
    assert t.exit_reason == "stop_loss"
    assert t.exit_price == pytest.approx(95.0, rel=1e-15)
    # ten sam przebieg bez dotknięcia SL kończy się po TP (dane nie są „zawsze SL”)
    (t2,) = _ema_sl_tp_run(_cross_then((100.0, 106.0, 96.0, 101.0)), 0.05, 0.05)
    assert t2.exit_reason == "take_profit"
    assert t2.exit_price == pytest.approx(105.0, rel=1e-15)


@pytest.mark.parametrize(
    ("last", "reason", "price"),
    [
        ((100.0, 105.0, 95.0, 101.0), "stop_loss", 95.0),  # low = SL i high = TP: SL
        ((100.0, 105.0, 96.0, 101.0), "take_profit", 105.0),  # tylko high = TP
        ((100.0, 104.0, 95.0, 101.0), "stop_loss", 95.0),  # tylko low = SL
    ],
)
def test_candle_touching_levels_exactly(
    last: tuple[float, float, float, float], reason: str, price: float
) -> None:
    """Drugi audyt E11, U1: dotknięcie poziomu bez przebicia (low = SL, high = TP) też
    zamyka pozycję; SL = 100 · (1 − 0,05) = 95,0 i TP = 105,0 dokładnie w float."""
    assert 100.0 * (1 - 0.05) == 95.0
    assert 100.0 * (1 + 0.05) == 105.0
    (t,) = _ema_sl_tp_run(_cross_then(last), 0.05, 0.05)
    assert t.entry_bar_ms == T0 + 6 * H
    assert (t.exit_reason, t.exit_price) == (reason, price)


def test_gap_through_stop_fills_at_open() -> None:
    """Luka przez SL: wypełnienie po otwarciu (gorszym niż SL); luka przez TP: po cenie TP.

    Świeca wejścia (indeks 6) zamyka się na 112, więc EMA2 > EMA3 dalej (bez sygnału wyjścia):
    EMA2 = 2/3 · 112 + 107/3 = 110,33 > EMA3 = 112/2 + 106,5/2 = 109,25."""
    bars = _cross_then((100.0, 112.0, 99.0, 112.0))
    bars.append(RefBar(T0 + 7 * H, 90.0, 91.0, 89.0, 90.0, 1.0, T0 + 8 * H))
    (t,) = _ema_sl_tp_run(bars, 0.05, 0.5)
    assert (t.exit_reason, t.exit_bar_ms) == ("stop_loss", T0 + 7 * H)
    assert t.exit_price == pytest.approx(90.0, rel=1e-15)
    bars[-1] = RefBar(T0 + 7 * H, 160.0, 161.0, 159.0, 160.0, 1.0, T0 + 8 * H)
    (t,) = _ema_sl_tp_run(bars, 0.05, 0.5)
    assert (t.exit_reason, t.exit_bar_ms) == ("take_profit", T0 + 7 * H)
    assert t.exit_price == pytest.approx(150.0, rel=1e-15)


def test_cross_from_equal_emas_by_hand() -> None:
    """Przecięcie od dołu obejmuje stan „równe”: przy stałej cenie EMA2 = EMA3 = 100
    dokładnie, potem zamknięcie 103 daje EMA2 = 2/3 · 103 + 1/3 · 100 = 102 > EMA3 = 101,5
    → wejście na otwarciu następnej świecy (konwencja „poprzednio szybka ≤ wolna”)."""
    closes = [100.0] * 8 + [103.0, 104.0, 105.0]
    bars = [RefBar(T0 + i * H, c, c, c, c, 1.0, T0 + (i + 1) * H) for i, c in enumerate(closes)]
    res = run_backtest(
        source(bars),
        PAIR,
        start_ms=T0 + 4 * H,
        end_ms=T0 + len(closes) * H,
        strategy=EmaCross(fast=2, slow=3),
        costs=Costs(taker_fee=0.0, slippage=0.0),
    )
    (t,) = res.run.trades
    assert (t.entry_bar_ms, t.entry_price) == (T0 + 9 * H, 104.0)
    assert t.exit_reason == "end_of_test"


def test_equal_emas_in_position_do_not_exit_by_hand() -> None:
    """Drugi audyt E11, U2: wyjście dopiero, gdy szybka EMA jest poniżej wolnej; równe EMA
    w pozycji nie zamykają jej. Po wejściu (jak wyżej: EMA2 = 102, EMA3 = 101,5) zamknięcie
    x = 3 · 101,5 − 2 · 102 = 100,5 daje EMA2 = 2/3 · 100,5 + 1/3 · 102 = 101 i EMA3 =
    1/2 · 100,5 + 1/2 · 101,5 = 101 (dokładnie w float); potem 102: EMA2 > EMA3."""
    closes = [100.0] * 8 + [103.0, 100.5, 102.0]
    fast, slow = Ema(2), Ema(3)
    emas = [(fast.update(c), slow.update(c)) for c in closes]
    assert emas[8] == (102.0, 101.5)
    assert emas[9] == (101.0, 101.0)
    bars = [RefBar(T0 + i * H, c, c, c, c, 1.0, T0 + (i + 1) * H) for i, c in enumerate(closes)]
    res = run_backtest(
        source(bars),
        PAIR,
        start_ms=T0 + 4 * H,
        end_ms=T0 + len(closes) * H,
        strategy=EmaCross(fast=2, slow=3),
        costs=Costs(taker_fee=0.0, slippage=0.0),
    )
    (t,) = res.run.trades
    assert (t.entry_bar_ms, t.entry_price) == (T0 + 9 * H, 100.5)
    assert (t.exit_reason, t.exit_price) == ("end_of_test", 102.0)


def test_ema_strategy_uses_features_ema() -> None:
    """Jedna definicja EMA w projekcie (lekcja E9): EMA przyrostowa strategii = EMA cech
    `fs-1p` (`features.api.ema_values`) na tych samych danych."""
    closes = [b.close for b in random_bars(3, 500)]
    for n in (2, 12, 26, 200):
        e = Ema(n)
        mine = [e.update(x) for x in closes]
        ref = ema_values(closes, n)
        assert [m is None for m in mine] == [r is None for r in ref]
        for m, r in zip(mine, ref, strict=True):
            if m is not None and r is not None:
                assert abs(m - r) <= 1e-9 * abs(r)
