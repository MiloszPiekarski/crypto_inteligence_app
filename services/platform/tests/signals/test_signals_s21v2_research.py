"""Poprawność S21 wersja 2 (ml/sygnaly/s21_opcje_v2.py, preregistracja S21 „Wersja 2”, decyzja S40).

- okno piątków 2024-11-22 – 2026-12-04, termin F + 7 dni;
- delta put Blacka-Scholesa zgodna z niezależnym wzorem (`statistics.NormalDist`);
- wejście: tylko okno [08:00, 09:00), tylko `sell`, tylko put właściwego terminu,
  |Δ + δ| ≤ 0,05, najwcześniejsza, remis: niższa cena wykonania;
- brak zaglądania w przyszłość: transakcje po wejściu i po oknie nie zmieniają wyboru;
- braki wypisane; reguła zaliczenia wymaga lat 2025 i 2026, nie 2024.
"""

from __future__ import annotations

import itertools
import math
import sys
from datetime import UTC, date, datetime, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from statistics import NormalDist
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[4]


def _load(name: str) -> Any:
    path = ROOT / "ml" / "sygnaly" / f"{name}.py"
    spec = spec_from_file_location(name + "_t", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


v2 = _load("s21_opcje_v2")
F = date(2025, 6, 6)
T8 = int(datetime(2025, 6, 6, 8, tzinfo=UTC).timestamp()) * 1000


def _iv_for_delta(s: float, k: float, tau: float, target: float) -> float:
    """IV (%) dające deltę put = target, metodą bisekcji (niezależnie od kodu)."""
    lo, hi = 1.0, 500.0
    for _ in range(200):
        mid = (lo + hi) / 2
        sig = mid / 100
        d1 = (math.log(s / k) + 0.5 * sig * sig * tau) / (sig * math.sqrt(tau))
        dl = NormalDist().cdf(d1) - 1
        # dla K < S delta put rośnie co do modułu z IV
        if abs(dl) < abs(target):
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _t(  # noqa: PLR0913 (pola transakcji Deribit jako argumenty nazwane)
    k: float,
    dt_ms: int,
    *,
    delta: float = 0.25,
    side: str = "sell",
    name: str | None = None,
    price: float = 0.005,
    s: float = 100_000.0,
) -> dict[str, Any]:
    ts = T8 + dt_ms
    tau = (T8 + 7 * 86_400_000 - ts) / 1000 / (365 * 86400)
    return {
        "timestamp": ts,
        "instrument_name": name or f"BTC-13JUN25-{int(k)}-P",
        "direction": side,
        "price": price,
        "index_price": s,
        "iv": _iv_for_delta(s, k, tau, delta),
    }


def test_okno_i_parsowanie() -> None:
    fr = v2.fridays()
    assert fr[0] == date(2024, 11, 22)
    assert fr[-1] == date(2026, 12, 4)
    assert all(b - a == timedelta(days=7) for a, b in itertools.pairwise(fr))
    assert all(f.weekday() == 4 for f in fr)
    assert v2.parse("BTC-6DEC24-95000-P") == ("BTC", date(2024, 12, 6), 95000.0, "P")
    assert v2.parse("ETH-13JUN25-2500-C") == ("ETH", date(2025, 6, 13), 2500.0, "C")
    assert v2.parse("BTC-PERPETUAL") is None
    assert v2.parse("BTC-13XYZ25-1-P") is None


def test_delta_niezaleznie() -> None:
    for s, k, iv, tau in [(100_000, 95_000, 45.0, 7 / 365), (2500, 2600, 80.0, 3 / 365)]:
        sig = iv / 100
        d1 = (math.log(s / k) + 0.5 * sig * sig * tau) / (sig * math.sqrt(tau))
        assert v2.put_delta(s, k, iv, tau) == pytest.approx(NormalDist().cdf(d1) - 1, abs=1e-12)
    assert math.isnan(v2.put_delta(1, 1, 0, 1))


def test_wybor_wejscia() -> None:
    good = _t(95_000, 120_000)
    trades = [
        _t(94_000, -1),  # przed oknem
        _t(94_500, 3_600_000),  # dokładnie 09:00: poza oknem
        _t(93_000, 1_000, side="buy"),  # strona kupująca
        _t(93_500, 2_000, name="BTC-20JUN25-93500-P"),  # zły termin
        _t(96_000, 3_000, name="BTC-13JUN25-96000-C"),  # opcja call
        _t(97_000, 4_000, name="ETH-13JUN25-97000-P"),  # inne aktywo
        _t(92_000, 5_000, delta=0.10),  # delta poza tolerancją dla δ 0,25
        _t(92_500, 6_000, price=0.0),  # cena 0
        good,
        _t(94_000, 120_000),  # ten sam czas co good: niższa cena wykonania wygrywa
    ]
    ch = v2.choose(trades, "BTC", 0.25, F)
    assert ch is not None
    assert ch["instrument_name"] == "BTC-13JUN25-94000-P"  # remis czasu → niższa K
    # brak zaglądania w przyszłość: późniejsze transakcje nie zmieniają wyboru
    later = [*trades, _t(90_000, 130_000), _t(91_000, 3_599_999)]
    assert v2.choose(later, "BTC", 0.25, F) == ch
    # granica tolerancji: |Δ+δ| = 0,049 wchodzi, 0,051 nie
    assert v2.choose([_t(95_000, 10, delta=0.299)], "BTC", 0.25, F) is not None
    assert v2.choose([_t(95_000, 10, delta=0.301)], "BTC", 0.25, F) is None
    # ta sama ms i ta sama K: wcześniejszy trade_seq, niezależnie od kolejności w pliku
    a1 = {**_t(95_000, 50, price=0.002), "trade_seq": 7}
    a2 = {**_t(95_000, 50, price=0.001), "trade_seq": 6}
    assert v2.choose([a1, a2], "BTC", 0.25, F)["price"] == 0.001
    # 08:00:00.000 wchodzi
    assert v2.choose([_t(95_000, 0)], "BTC", 0.25, F) is not None
    # 09:00:00.000 i 07:59:59.999 same w sobie nie wchodzą
    assert v2.choose([_t(95_000, 3_600_000)], "BTC", 0.25, F) is None
    assert v2.choose([_t(95_000, -1)], "BTC", 0.25, F) is None


def test_obserwacje_braki_i_wynik() -> None:
    t = _t(95_000, 60_000, price=0.01)
    trades = {("BTC", F): [t], ("BTC", F + timedelta(days=7)): [t]}
    delivery = {"btc_usd": {"2025-06-13": 90_000.0}, "eth_usd": {}}
    h = v2.HIPOTEZY[1]
    obs, brak = v2.observations(trades, delivery, h)
    assert len(obs) == 1
    o = obs[0]
    assert (o.decyzja, o.termin, o.strike, o.s_t) == (F, date(2025, 6, 13), 95_000.0, 90_000.0)
    premium = 0.01 * 100_000
    fee_t = min(0.0004, 0.125 * 0.01) * 100_000
    loss = 5_000.0
    fee_d = min(0.00015, 0.125 * loss / 90_000) * 90_000
    exp = (premium * 0.999 - fee_t - loss * 1.001 - fee_d) / 95_000
    assert o.net == pytest.approx(exp, rel=1e-12)
    powody = {b["piatek"]: b["powod"] for b in brak}
    assert powody["2025-06-13"].startswith("brak transakcji")  # plik z transakcją innego terminu
    assert powody["2025-06-20"] == "brak pliku transakcji"
    assert len(obs) + len(brak) == len(v2.fridays())
    obs2, brak2 = v2.observations(trades, {"btc_usd": {}, "eth_usd": {}}, h)
    assert obs2 == []
    assert any(b["powod"] == "brak ceny dostawy 2025-06-13" for b in brak2)


def test_regula_zaliczenia() -> None:
    ok = {
        "n": 100,
        "p_holm": 0.01,
        "p5": 0.001,
        "trafnosc": 0.8,
        "lata": {"2024": {"srednia": -0.5}, "2025": {"srednia": 0.01}, "2026": {"srednia": 0.01}},
    }
    assert v2.passes(ok)  # 2024 nie jest wymagany
    for key, bad in [("n", 29), ("p_holm", 0.05), ("p5", 0.0), ("trafnosc", 0.59)]:
        assert not v2.passes({**ok, key: bad})
    assert not v2.passes({**ok, "lata": {"2025": {"srednia": 0.01}}})
    assert not v2.passes({**ok, "lata": {"2025": {"srednia": 0.01}, "2026": {"srednia": -1e-9}}})


def test_run_na_syntetycznych_danych() -> None:
    trades: dict[tuple[str, date], list[dict[str, Any]]] = {("BTC", f): [] for f in v2.fridays()}
    trades[("BTC", F)] = [_t(95_000, 60_000)]
    res = v2.run(trades, {"btc_usd": {"2025-06-13": 99_000.0}, "eth_usd": {}})
    assert res["m"] == 6
    assert list(res["hipotezy"]) == ["O1v2", "O2v2", "O3v2", "O4v2", "O5v2", "O6v2"]
    assert res["hipotezy"]["O2v2"]["n"] == 1
    assert res["przeszli"] == []


def test_stronicowanie_nie_gubi_transakcji_z_tej_samej_ms(monkeypatch: pytest.MonkeyPatch) -> None:
    """Recenzja S21, pkt 4: strona kończy się w środku milisekundy z kilkoma transakcjami."""
    dn = _load("dane_opcje_s21v2")
    all_t: list[dict[str, Any]] = [
        {"trade_id": str(i), "trade_seq": i, "timestamp": 1000 + i // 3} for i in range(9)
    ]

    def page(_cur: str, st: int, en: int) -> dict[str, Any]:
        rest = [t for t in all_t if st <= int(t["timestamp"]) <= en]
        return {"trades": rest[:4], "has_more": len(rest) > 4}  # strona: 4 transakcje

    monkeypatch.setattr(dn, "page", page)
    got = dn.trades("BTC", 1000, 1010)
    assert [t["trade_id"] for t in got] == [str(i) for i in range(9)]


def test_stronicowanie_pelna_strona_w_jednej_ms_to_blad(monkeypatch: pytest.MonkeyPatch) -> None:
    dn = _load("dane_opcje_s21v2")
    same: list[dict[str, Any]] = [
        {"trade_id": str(i), "trade_seq": i, "timestamp": 1000} for i in range(3)
    ]

    def page(*_a: object) -> dict[str, Any]:
        return {"trades": same[:2], "has_more": True}

    monkeypatch.setattr(dn, "page", page)
    with pytest.raises(RuntimeError, match="milisekund"):
        dn.trades("BTC", 1000, 1010)
