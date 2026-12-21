"""G11a „Brak wycieku w etykietach” (karta E11a, tabela „Testy”): dane syntetyczne ze znanym
wynikiem, cecha-pułapka z przyszłości; etykieta trzech barier tylko z danych po wejściu."""

from __future__ import annotations

import math
import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import BuyAndHold, Candle, Costs, EmaCross, Exits, Rsi, run_backtest
from goatcash.features.api import InMemoryRefSource, LookAheadError, Pair, RefBar
from goatcash.learning.api import (
    FeatureValue,
    check_features,
    outcomes_from_backtest,
    triple_barrier,
)

H = 3_600_000
T0 = 1_672_531_200_000


def _c(i: int, o: float, h: float, lo: float, c: float) -> Candle:
    return Candle(T0 + i * H, o, h, lo, c, 1.0)


def test_known_outcome_take_profit_stop_and_time() -> None:
    """Ręcznie (bez kosztów): wejście 100, TP 5%, SL 3%, limit 3 h."""
    up = [_c(0, 100, 101, 99, 100), _c(1, 100, 106, 99, 105), _c(2, 105, 110, 104, 108)]
    b = triple_barrier(up, side="long", take_profit=0.05, stop_loss=0.03, max_hours=3,
                       fee=0, slippage=0)  # fmt: skip
    assert (b.label, b.exit_ms, b.exit_price) == (1, T0 + 2 * H, 105.0)  # zamknięcie świecy 1
    assert b.net_return == pytest.approx(0.05)
    down = [_c(0, 100, 101, 96, 97), _c(1, 97, 98, 90, 91)]
    b = triple_barrier(down, side="long", take_profit=0.05, stop_loss=0.03, max_hours=3,
                       fee=0, slippage=0)  # fmt: skip
    assert (b.label, b.exit_ms, b.exit_price) == (-1, T0 + H, 97.0)  # SL już w świecy wejścia
    flat = [_c(i, 100, 101, 99, 100.5) for i in range(5)]
    b = triple_barrier(flat, side="long", take_profit=0.05, stop_loss=0.03, max_hours=3,
                       fee=0, slippage=0)  # fmt: skip
    assert (b.label, b.exit_ms, b.exit_price) == (0, T0 + 3 * H, 100.5)  # zamknięcie 3. świecy
    both = [_c(0, 100, 106, 96, 100)]  # świeca dotyka TP i SL: najpierw strata
    b = triple_barrier(both, side="long", take_profit=0.05, stop_loss=0.03, max_hours=3,
                       fee=0, slippage=0)  # fmt: skip
    assert b.label == -1
    short = [_c(0, 100, 101, 94, 95)]
    b = triple_barrier(short, side="short", take_profit=0.05, stop_loss=0.03, max_hours=3,
                       fee=0, slippage=0)  # fmt: skip
    assert (b.label, b.exit_price) == (1, 95.0)
    assert b.net_return == pytest.approx(0.05)


def test_costs_lower_net_return() -> None:
    path = [_c(0, 100, 106, 99, 105)]
    free = triple_barrier(path, side="long", take_profit=0.05, stop_loss=0.03, max_hours=2,
                          fee=0, slippage=0)  # fmt: skip
    paid = triple_barrier(path, side="long", take_profit=0.05, stop_loss=0.03, max_hours=2)
    assert paid.label == free.label == 1
    assert paid.net_return < free.net_return
    assert paid.net_return == pytest.approx(105 * 0.9995 * 0.999 / (100 * 1.0005 * 1.001) - 1)


@settings(max_examples=200, deadline=None)
@given(seed=st.integers(0, 10_000), cut=st.integers(1, 40))
def test_label_ignores_data_before_entry_and_after_exit(seed: int, cut: int) -> None:
    """Zmiana świec przed wejściem nie wpływa na etykietę (nie ma ich w ścieżce), a zmiana
    świec po wyjściu też nie (bariera kończy odczyt)."""
    rnd = random.Random(seed)
    price = 100.0
    path: list[Candle] = []
    for i in range(60):
        o = price
        c = o * math.exp(rnd.gauss(0, 0.01))
        path.append(_c(i, o, max(o, c) * 1.003, min(o, c) * 0.997, c))
        price = c
    b = triple_barrier(path, side="long", take_profit=0.03, stop_loss=0.02, max_hours=cut)
    k = (b.exit_ms - T0) // H - 1  # indeks świecy wyjścia
    tampered = path[: k + 1] + [_c(i, 1.0, 1e9, 1e-9, 1.0) for i in range(k + 1, 60)]
    assert triple_barrier(tampered, side="long", take_profit=0.03, stop_loss=0.02,
                          max_hours=cut) == b  # fmt: skip


def test_future_feature_trap_rejected() -> None:
    decision = T0 + 10 * H
    ok = {"rsi": FeatureValue(30.0, decision), "vol": FeatureValue(0.5, decision - H)}
    assert check_features(ok, decision) == {"rsi": 30.0, "vol": 0.5}
    trap = {**ok, "future_close": FeatureValue(123.0, decision + 1)}
    with pytest.raises(LookAheadError, match="future_close"):
        check_features(trap, decision)


def _bars(n: int, seed: int = 3) -> list[RefBar]:
    rnd = random.Random(seed)
    price = 100.0
    out: list[RefBar] = []
    for i in range(n):
        o = price * math.exp(rnd.gauss(0, 0.002))
        c = o * math.exp(rnd.gauss(0, 0.01))
        ts = T0 + i * H
        out.append(RefBar(ts, o, max(o, c) * 1.004, min(o, c) * 0.996, c, 1.0, ts + H))
        price = c
    return out


def test_outcomes_from_backtest_use_engine_net_returns_and_pit_features() -> None:
    pair = Pair("BTC", "USDT")
    src = InMemoryRefSource({pair: _bars(1500)})
    res = run_backtest(src, pair, start_ms=T0 + 400 * H, end_ms=T0 + 1500 * H,
                       strategy=EmaCross(fast=5, slow=20), exits=Exits(stop_loss=0.03),
                       costs=Costs())  # fmt: skip
    feats = {t.entry_bar_ms: {"x": FeatureValue(1.0, t.entry_bar_ms)} for t in res.run.trades}
    out = outcomes_from_backtest(res, "ema-5-20", feats)
    assert len(out) == len(res.run.trades) > 10
    for o, t in zip(out, res.run.trades, strict=True):
        assert o.net_return == t.ret
        assert o.label == (1 if t.ret > 0 else -1 if t.ret < 0 else 0)
        assert o.decision_ms == t.entry_bar_ms
        assert o.regime in {"wzrostowy", "spadkowy", "boczny", "brak_historii"}
        assert o.features == {"x": 1.0}
    t0 = res.run.trades[0]
    feats[t0.entry_bar_ms] = {"x": FeatureValue(1.0, t0.entry_bar_ms + H)}  # z przyszłości
    with pytest.raises(LookAheadError):
        outcomes_from_backtest(res, "ema-5-20", feats)
    hold = run_backtest(src, pair, start_ms=T0 + 400 * H, end_ms=T0 + 500 * H,
                        strategy=BuyAndHold())  # fmt: skip
    (o,) = outcomes_from_backtest(hold, "bh")
    assert (o.source, o.pair, o.side) == ("backtest", "BTC/USDT", "long")


def test_invalid_and_truncated_paths_rejected() -> None:
    with pytest.raises(ValueError, match="pusta"):
        triple_barrier([], side="long", take_profit=0.1, stop_loss=0.1, max_hours=1)
    flat = [_c(i, 100, 101, 99, 100) for i in range(3)]
    for kw in ({"max_hours": 0}, {"take_profit": 0.0}, {"stop_loss": 1.0}):
        args = {"take_profit": 0.1, "stop_loss": 0.1, "max_hours": 2} | kw
        with pytest.raises(ValueError, match="limit czasu"):
            triple_barrier(flat, side="long", **args)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="krótkiej"):
        triple_barrier(flat, side="short", take_profit=1.5, stop_loss=0.1, max_hours=2)
    with pytest.raises(ValueError, match="rosnąć"):
        triple_barrier(flat[::-1], side="long", take_profit=0.1, stop_loss=0.1, max_hours=2)
    # 3 świece, limit 5 h, bez bariery: wynik jeszcze nieznany (nie etykieta 0)
    with pytest.raises(ValueError, match="nieznany"):
        triple_barrier(flat, side="long", take_profit=0.1, stop_loss=0.1, max_hours=5)
    # ta sama ucięta ścieżka z barierą: etykieta znana
    hit = [*flat[:2], _c(2, 100, 120, 99, 115)]
    assert triple_barrier(hit, side="long", take_profit=0.1, stop_loss=0.1, max_hours=5,
                          fee=0, slippage=0).label == 1  # fmt: skip


def test_short_net_return_matches_engine_trade_ret() -> None:
    """Zwrot netto krótkiej = `Trade.ret` silnika E11 (zysk / gotówka ze sprzedaży)."""
    hist = [RefBar(T0 + i * H, 100 + i, 100 + i, 100 + i, 100 + i, 1, T0 + (i + 1) * H)
            for i in range(6)]  # fmt: skip
    t1 = T0 + 6 * H
    test = [RefBar(t1, 100, 100, 94, 95, 1, t1 + H), RefBar(t1 + H, 95, 96, 95, 95, 1, t1 + 2 * H)]
    pair = Pair("BTC", "USDT")
    res = run_backtest(
        InMemoryRefSource({pair: hist + test}), pair, start_ms=t1, end_ms=t1 + 2 * H,
        strategy=Rsi(period=2, oversold=1, overbought=2, direction="short"),
        exits=Exits(take_profit=0.05), costs=Costs(),
    )  # fmt: skip
    (tr,) = res.run.trades
    assert tr.exit_reason == "take_profit"
    path = [Candle(b.ts_ms, b.open, b.high, b.low, b.close, b.volume) for b in test]
    b = triple_barrier(path, side="short", take_profit=0.05, stop_loss=0.5, max_hours=2)
    assert b.label == 1
    assert b.net_return == pytest.approx(tr.ret, rel=1e-12)
