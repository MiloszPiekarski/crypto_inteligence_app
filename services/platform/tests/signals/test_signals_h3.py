"""H3 w trybie cienia (S20, preregistracja S20): kod workera = reguła F11 z fabryki S19.

- zgodność: worker prowadzony dzień po dniu (zapis w godzinie decyzji, rozliczenie po
  terminie) daje te same chwile decyzji i te same wyniki co `ml/sygnaly/s19_fabryka.py`
  (zwycięzca F11: 30 dni, tylko long, 7 dni) na tych samych danych;
- brak zaglądania w przyszłość: wartości dzienne zobaczone po decyzji (dzień D − 1, poprawki)
  nie zmieniają decyzji;
- bez nakładania, brak danych, wynik poniżej progu, rozliczenie ręcznie, `void`, koniec
  obserwacji po odrzuceniu, ponowienie po błędzie.
"""

from __future__ import annotations

import math
import sys
from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from goatcash.signals._impl import h2
from goatcash.signals._impl.settle import Bar
from goatcash.signals._impl.shadow import (
    InMemoryShadowStore,
    Pick,
    ShadowDecision,
    StoredDecision,
    load_shadow,
)
from goatcash.signals._impl.shadow_h3 import H3Job, decision_ms, h3_signal, settle_h3

ROOT = Path(__file__).resolve().parents[4]
HOUR = 3_600_000
DAY = 24 * HOUR
CFG = load_shadow()
assert CFG.stable is not None
H3 = CFG.stable
T0 = int(datetime(2021, 1, 1, tzinfo=UTC).timestamp() * 1000)
DAYS = 1000


def _load() -> Any:
    path = ROOT / "ml" / "sygnaly" / "s19_fabryka.py"
    spec = spec_from_file_location("s19_fabryka_h3", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["s19_fabryka_h3"] = mod
    spec.loader.exec_module(mod)
    return mod


f = _load()


def _stable(seed: int = 5) -> dict[int, float]:
    """Podaż z falami napływu (żeby górny kwintyl wzrostu się zdarzał) od 400 dni przed T0."""
    rng = np.random.default_rng(seed)
    out: dict[int, float] = {}
    v = 1e11
    for k in range(-420, DAYS + 5):
        v *= 1 + 0.0005 + 0.004 * math.sin(k / 23) + rng.normal(0, 0.002)
        out[T0 + k * DAY] = v
    return out


STABLE = _stable()


def _candles(seed: int = 9) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    n = DAYS * 24
    out: dict[str, np.ndarray] = {}
    for a in ("BTC", "ETH"):
        c = 100 * np.exp(np.cumsum(rng.normal(0, 0.006, n)))
        o = np.concatenate([[100.0], c[:-1]])
        out[a] = np.stack([o, np.maximum(o, c), np.minimum(o, c), c])
    return out


CANDLES = _candles()


class FakeData:
    """Świece z tablic, wartości dzienne zobaczone dzień po dniu (o 01:00 dnia następnego),
    z opcjonalnymi poprawkami zobaczonymi później."""

    def __init__(self, revisions: dict[int, list[tuple[int, float]]] | None = None) -> None:
        self.revisions = revisions or {}
        self.calls = 0

    def klines(self, source: str, base: str, quote: str, since_ms: int, until_ms: int) -> h2.Klines:
        assert (source, quote) == ("binance", "USDT")
        a = CANDLES[base]
        i0 = max(0, (since_ms - T0) // HOUR)
        i1 = min(a.shape[1], (until_ms - T0) // HOUR)
        rows = [[T0 + i * HOUR, *a[:, i], 1.0, 0.5] for i in range(i0, i1)]
        return h2.Klines.of(rows) if rows else h2.Klines.of([])

    def daily_as_of(
        self, since_day_ms: int, as_of_ms: int
    ) -> dict[tuple[str, str, str], dict[int, float]]:
        self.calls += 1
        out: dict[int, float] = {}
        for d, v in STABLE.items():
            if d < since_day_ms:
                continue
            seen = [(d + DAY + HOUR, v), *self.revisions.get(d, [])]
            vals = [x for t, x in sorted(seen) if t < as_of_ms]
            if vals:
                out[d] = vals[-1]
        return {("defillama", "stable_usd", ""): out}


def _rynek() -> Any:
    n = DAYS * 24
    nan = np.full((2, n), np.nan)
    pairs = ["BTC", "ETH"]
    st = np.stack([CANDLES[a] for a in pairs])
    stable = {datetime.fromtimestamp(d / 1000, UTC).date(): v for d, v in STABLE.items()}
    return f.Rynek(
        T0,
        pairs,
        st[:, 0],
        st[:, 1],
        st[:, 2],
        st[:, 3],
        np.ones((2, n)),
        np.full((2, n), 0.5),
        nan.copy(),
        nan.copy(),
        {"BTC": st[0, 3], "ETH": st[1, 3]},
        {},
        stable,
        {},
    )


def _drive(job: H3Job, start: int, end: int) -> None:
    for made in range(start, end, DAY):
        job.run(made + 60_000)  # w godzinie decyzji
    job.run(end + 10 * DAY)  # rozliczenie ostatnich (termin 169 h po decyzji)


def test_worker_equals_s19_factory_rule() -> None:
    r = _rynek()
    k = next(
        k
        for k in f.konfiguracje(r)
        if k.rodzina == "F11" and k.params == {"L_dni": 30, "wariant": "tylko_long", "H_dni": 7}
    )
    start, end = T0 + 10 * DAY, T0 + (DAYS - 20) * DAY
    want = f.obserwacje(r, k, start, end)
    store = InMemoryShadowStore()
    job = H3Job(H3, CFG.sprt, store, FakeData(), quote="USDT")
    last_made = max(o.t for o in want)
    _drive(job, start, last_made + DAY)
    got = [x for x in store.decisions(H3.hypothesis) if x.decision.made_ms <= last_made]
    assert len(want) >= 20  # test coś sprawdza
    assert [x.decision.made_ms for x in got] == [o.t for o in want]
    for x, o in zip(got, want, strict=True):
        assert x.status in {"hit", "miss"}
        assert x.net == pytest.approx(o.net, abs=1e-12)
        assert x.decision.due_ms == o.exit  # wyjście: koniec świecy otwartej 168 h po decyzji


def test_later_values_do_not_change_the_decision() -> None:
    made = T0 + 500 * DAY
    plain = FakeData().daily_as_of(made - 500 * DAY, made)[("defillama", "stable_usd", "")]
    assert made - DAY not in plain  # dzień D − 1 jeszcze niewidoczny o 00:00
    assert made - 2 * DAY in plain
    # poprawka dnia D − 2 zobaczona po decyzji: ten sam wynik reguły
    rev = FakeData({made - 2 * DAY: [(made + HOUR, plain[made - 2 * DAY] * 2)]})
    later = rev.daily_as_of(made - 500 * DAY, made)[("defillama", "stable_usd", "")]
    assert h3_signal(H3, plain, made) == h3_signal(H3, later, made)
    # ta sama poprawka zobaczona przed decyzją zmienia wynik (test coś sprawdza)
    early = FakeData({made - 2 * DAY: [(made - HOUR, plain[made - 2 * DAY] * 2)]})
    before = early.daily_as_of(made - 500 * DAY, made)[("defillama", "stable_usd", "")]
    assert h3_signal(H3, before, made) != h3_signal(H3, plain, made)


def test_signal_by_hand() -> None:
    made = T0 + 600 * DAY
    s = STABLE
    d0 = made - 2 * DAY

    def g(d: int) -> float:
        return s[d] / s[d - 30 * DAY] - 1

    hist = [g(d0 - k * DAY) for k in range(1, 366)]
    got = h3_signal(H3, s, made)
    assert got is not None
    assert got[0] == pytest.approx(g(d0))
    assert got[1] == pytest.approx(float(np.quantile(hist, 0.8)))
    short = {d: v for d, v in s.items() if d >= d0 - 320 * DAY}  # mniej niż 300 dni historii
    assert h3_signal(H3, short, made) is None
    assert h3_signal(H3, {d: v for d, v in s.items() if d != d0}, made) is None


def _bars(asset: str, start: int, n: int) -> list[Bar]:
    a = CANDLES[asset]
    i0 = (start - T0) // HOUR
    return [Bar(T0 + i * HOUR, *(float(x) for x in a[:, i])) for i in range(i0, i0 + n)]


def test_settle_by_hand_and_void() -> None:
    made = T0 + 100 * DAY
    d = ShadowDecision(
        H3.hypothesis,
        H3.version,
        made,
        168,
        0.003,
        (Pick("BTC", "long", 0.1), Pick("ETH", "long", 0.1)),
        delay_h=1,
    )
    bars = {a: _bars(a, made + HOUR, 168) for a in ("BTC", "ETH")}
    st, net, legs = settle_h3(d, bars, d.due_ms)
    rets = [
        CANDLES[a][3, (made - T0) // HOUR + 168] / CANDLES[a][0, (made - T0) // HOUR + 1] - 1
        for a in ("BTC", "ETH")
    ]
    assert net is not None
    assert net == pytest.approx(sum(rets) / 2 - 0.003)
    assert st == ("hit" if net > 0 else "miss")
    assert [x.asset for x in legs] == ["BTC", "ETH"]
    holed = {**bars, "ETH": bars["ETH"][:100] + bars["ETH"][101:]}
    assert settle_h3(d, holed, d.due_ms)[0] == "open"
    assert settle_h3(d, holed, d.due_ms + DAY)[0] == "void"


def test_no_overlap_and_reasons() -> None:
    store = InMemoryShadowStore()
    job = H3Job(H3, CFG.sprt, store, FakeData(), quote="USDT")
    # pierwszy dzień z sygnałem po rozgrzaniu historii
    made = next(
        m
        for m in range(T0 + 10 * DAY, T0 + 900 * DAY, DAY)
        if (s := h3_signal(H3, STABLE, m)) is not None and s[0] >= s[1]
    )
    r = job.run(made + 60_000)
    assert r.recorded
    for k in range(1, 7):  # przez 7 dni bez nowej decyzji, choćby był sygnał
        r = job.run(made + k * DAY + 60_000)
        assert not r.recorded
        assert r.reason == "poprzednia decyzja jeszcze trwa (bez nakładania)"
    below = next(
        m
        for m in range(made + 7 * DAY, T0 + 990 * DAY, DAY)
        if (s := h3_signal(H3, STABLE, m)) is not None and s[0] < s[1]
    )
    job2 = H3Job(H3, CFG.sprt, InMemoryShadowStore(), FakeData(), quote="USDT")
    r = job2.run(below + 60_000)
    assert (r.recorded, r.reason) == (False, "wzrost poniżej progu")
    early = H3Job(H3, CFG.sprt, InMemoryShadowStore(), FakeData(), quote="USDT")
    r = early.run(T0 - 100 * DAY + 60_000)  # za krótka historia podaży
    assert (r.recorded, r.reason) == (False, "brak danych")
    assert decision_ms(H3, made + 5 * HOUR) == made


def test_outside_window_and_after_rejection() -> None:
    store = InMemoryShadowStore()
    job = H3Job(H3, CFG.sprt, store, FakeData(), quote="USDT")
    made = next(
        m
        for m in range(T0 + 10 * DAY, T0 + 900 * DAY, DAY)
        if (s := h3_signal(H3, STABLE, m)) is not None and s[0] >= s[1]
    )
    assert not job.run(made + 55 * 60_000).recorded  # po 00:50: bez zapisu
    # 17 pudeł z rzędu: test odrzucony, nowych decyzji brak
    for k in range(17):
        d = ShadowDecision(
            H3.hypothesis,
            H3.version,
            made - (k + 2) * 8 * DAY,
            168,
            0.003,
            (Pick("BTC", "long", 0.1), Pick("ETH", "long", 0.1)),
            delay_h=1,
        )
        store.rows.append(StoredDecision(d, len(store.rows) + 1, "miss", -0.01))
    r = job.run(made + 60_000)
    assert r.state is not None
    assert r.state.status == "odrzucona"
    assert not r.recorded


class Boom(FakeData):
    def daily_as_of(
        self, since_day_ms: int, as_of_ms: int
    ) -> dict[tuple[str, str, str], dict[int, float]]:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("baza chwilowo niedostępna")
        return super().daily_as_of(since_day_ms, as_of_ms)


def test_error_retries_within_window_without_spinning() -> None:
    made = next(
        m
        for m in range(T0 + 10 * DAY, T0 + 900 * DAY, DAY)
        if (s := h3_signal(H3, STABLE, m)) is not None and s[0] >= s[1]
    )
    store = InMemoryShadowStore()
    data = Boom()
    job = H3Job(H3, CFG.sprt, store, data, quote="USDT")
    with pytest.raises(RuntimeError):
        job.run(made + 60_000)
    assert not job.retry_due(made + 2 * 60_000)  # bez pętli w każdym obrocie
    assert job.retry_due(made + 7 * 60_000)
    assert job.run(made + 7 * 60_000).recorded
    assert not job.retry_due(made + 20 * 60_000)


def test_no_decision_from_unseen_day_minus_one() -> None:
    """Dzień D − 1 nie wchodzi do reguły nawet wtedy, gdy byłby widoczny (lag z preregistracji)."""
    made = T0 + 700 * DAY
    full = dict(STABLE)
    assert h3_signal(H3, full, made) == h3_signal(
        H3, {d: v for d, v in full.items() if d <= made - 2 * DAY}, made
    )
