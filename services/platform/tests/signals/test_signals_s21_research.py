"""Poprawność eksperymentu S21 (ml/sygnaly/s21_opcje.py, preregistracja S21, decyzja S39).

- rodzina to dokładnie 6 hipotez z preregistracji, okno 2019-04 – 2026-11;
- brak zaglądania w przyszłość: rekordy łańcucha po 00:01:00 nie zmieniają wyboru opcji,
  a wyciąg z pliku Tardis kończy czytanie po czasie odbioru 00:02:00;
- wybór terminu (najpóźniejszy w tym samym miesiącu), opcji (delta najbliższa −δ, bid > 0,
  remis: niższa cena wykonania);
- wynik i koszty policzone ręcznie (limit 12,5% opłat, rozliczenie przy wykonaniu);
- brak ceny dostawy albo terminu jest wypisany, a nie pominięty po cichu.
"""

from __future__ import annotations

import io
import math
import sys
import urllib.error
from datetime import UTC, date, datetime
from email.message import Message
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[4]


def _load(name: str) -> Any:
    path = ROOT / "ml" / "sygnaly" / f"{name}.py"
    spec = spec_from_file_location(name, path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


s = _load("s21_opcje")
d = _load("dane_opcje_s21")

COLS = [
    "exchange",
    "symbol",
    "timestamp",
    "local_timestamp",
    "type",
    "strike_price",
    "expiration",
    "bid_price",
    "bid_amount",
    "delta",
    "underlying_price",
]


def _us(y: int, m: int, dd: int, h: int = 0) -> int:
    return int(datetime(y, m, dd, h, tzinfo=UTC).timestamp()) * 1_000_000


def _row(  # noqa: PLR0913 (pola rekordu Tardis jako argumenty nazwane)
    symbol: str,
    ts: int,
    exp: date,
    *,
    strike: float,
    bid: str = "0.01",
    delta: str = "-0.25",
    kind: str = "put",
    amount: str = "5",
    u: str = "20000",
) -> dict[str, str]:
    return {
        "exchange": "deribit",
        "symbol": symbol,
        "timestamp": str(ts),
        "local_timestamp": str(ts + 1000),
        "type": kind,
        "strike_price": str(strike),
        "expiration": str(_us(exp.year, exp.month, exp.day, 8)),
        "bid_price": bid,
        "bid_amount": amount,
        "delta": delta,
        "underlying_price": u,
    }


T = _us(2023, 3, 1)  # 00:00 dnia decyzji
MAR = date(2023, 3, 31)
APR = date(2023, 4, 28)
MID = date(2023, 3, 17)


def test_family_matches_preregistration() -> None:
    assert [(h.nazwa, h.base, h.delta) for h in s.HIPOTEZY] == [
        ("O1", "BTC", 0.10),
        ("O2", "BTC", 0.25),
        ("O3", "BTC", 0.40),
        ("O4", "ETH", 0.10),
        ("O5", "ETH", 0.25),
        ("O6", "ETH", 0.40),
    ]
    ms = s.months()
    assert ms[0] == (2019, 4)
    assert ms[-1] == (2026, 11)
    assert len(ms) == 92
    assert d.months() == ms
    assert (s.FEE_TRADE, s.FEE_DELIVERY, s.FEE_CAP, s.CONV) == (0.0004, 0.00015, 0.125, 0.001)
    assert (s.BLOCK, s.B, s.SEED, s.MIN_N, s.MIN_HIT, s.RECENT_YEARS) == (
        3,
        10_000,
        21,
        30,
        0.6,
        (2024, 2025, 2026),
    )


def test_choose_expiry_delta_bid_and_tie() -> None:
    rows = [
        _row("BTC-31MAR23-20000-P", T, MAR, strike=20000, delta="-0.30"),
        _row("BTC-31MAR23-19000-P", T, MAR, strike=19000, delta="-0.20"),  # remis z 21000
        _row("BTC-31MAR23-21000-P", T, MAR, strike=21000, delta="-0.30", bid="0"),  # bez bid
        _row("BTC-31MAR23-18000-P", T, MAR, strike=18000, delta="-0.24", amount="0"),  # bez ilości
        _row("BTC-28APR23-20000-P", T, APR, strike=20000, delta="-0.25"),  # następny miesiąc
        _row("BTC-17MAR23-20000-P", T, MID, strike=20000, delta="-0.25"),  # wcześniejszy termin
        _row("BTC-31MAR23-20000-C", T, MAR, strike=20000, delta="0.25", kind="call"),
        _row("ETH-31MAR23-1500-P", T, MAR, strike=1500, delta="-0.25"),
        _row("BTC-31MAR23-17000-P", T, MAR, strike=17000, delta=""),  # bez delty
    ]
    h = s.Hip("X", "BTC", 0.25)
    r = s.choose(rows, h, 2023, 3)
    assert r is not None
    # |−0,30 + 0,25| = |−0,20 + 0,25| = 0,05: remis → niższa cena wykonania
    assert r["symbol"] == "BTC-31MAR23-19000-P"
    # bez terminu w tym miesiącu: brak decyzji
    assert s.choose([rows[4]], h, 2023, 3) is None


def test_records_after_decision_do_not_change_choice() -> None:
    base = [
        _row("BTC-31MAR23-20000-P", T, MAR, strike=20000, delta="-0.30"),
        _row("BTC-31MAR23-19000-P", T + 30_000_000, MAR, strike=19000, delta="-0.27"),
    ]
    later = [
        # po 00:01:00: zmiana delty i nowa opcja, idealne dla δ 0,25, ale z przyszłości
        _row("BTC-31MAR23-19000-P", T + 61_000_000, MAR, strike=19000, delta="-0.25"),
        _row("BTC-31MAR23-18500-P", T + 90_000_000, MAR, strike=18500, delta="-0.25"),
        # nowy termin w marcu notowany dopiero później nie zmienia terminu
        _row("BTC-30MAR23-18500-P", T + 3_600_000_000, date(2023, 3, 30), strike=18500),
    ]
    h = s.Hip("X", "BTC", 0.25)
    a = s.choose(base, h, 2023, 3)
    b = s.choose(base + later, h, 2023, 3)
    assert a == b
    assert a is not None
    assert a["symbol"] == "BTC-31MAR23-19000-P"
    assert a["delta"] == "-0.27"
    # rekord dokładnie o 00:01:00 jeszcze się liczy
    edge = _row("BTC-31MAR23-19500-P", T + 60_000_000, MAR, strike=19500, delta="-0.25")
    c = s.choose([*base, edge], h, 2023, 3)
    assert c is not None
    assert c["symbol"] == "BTC-31MAR23-19500-P"


def test_net_return_by_hand() -> None:
    # OTM: bez straty; opłata 0,0004 (mniej niż 12,5% z 0,01)
    got = s.net_return(0.01, 20000.0, 18000.0, 19000.0)
    want = (0.01 * 20000 * 0.999 - 0.0004 * 20000) / 18000
    assert got == pytest.approx(want, rel=1e-12)
    # tania opcja: opłata ograniczona do 12,5% ceny opcji
    got = s.net_return(0.002, 20000.0, 15000.0, 19000.0)
    want = (0.002 * 20000 * 0.999 - 0.125 * 0.002 * 20000) / 15000
    assert got == pytest.approx(want, rel=1e-12)
    # wykonana: strata 2000 USD + 0,1% i opłata za rozliczenie 0,015% od S_T
    got = s.net_return(0.01, 20000.0, 18000.0, 16000.0)
    want = (0.01 * 20000 * 0.999 - 0.0004 * 20000 - 2000 * 1.001 - 0.00015 * 16000) / 18000
    assert got == pytest.approx(want, rel=1e-12)
    # wykonana minimalnie: opłata za rozliczenie ograniczona do 12,5% wartości opcji
    got = s.net_return(0.01, 20000.0, 18000.0, 17999.0)
    want = (0.01 * 20000 * 0.999 - 0.0004 * 20000 - 1 * 1.001 - 0.125 * 1) / 18000
    assert got == pytest.approx(want, rel=1e-12)


def test_observations_list_missing_delivery_and_months() -> None:
    rows = [_row("BTC-31MAR23-19000-P", T, MAR, strike=19000, delta="-0.25")]
    h = s.Hip("X", "BTC", 0.25)
    chains = {(2023, 3): rows}
    obs, brak = s.observations(chains, {"btc_usd": {}, "eth_usd": {}}, h)
    assert obs == []
    powody = {b["miesiac"]: b["powod"] for b in brak}
    assert powody["2023-03"] == "brak ceny dostawy 2023-03-31"
    assert powody["2023-04"] == "brak pliku łańcucha"
    assert len(brak) == len(s.months())
    obs, brak = s.observations(chains, {"btc_usd": {"2023-03-31": 18000.0}, "eth_usd": {}}, h)
    assert len(obs) == 1
    o = obs[0]
    assert (o.decyzja, o.termin, o.strike, o.s_t) == (date(2023, 3, 1), MAR, 19000.0, 18000.0)
    assert o.net == pytest.approx(s.net_return(0.01, 20000.0, 19000.0, 18000.0), rel=1e-12)
    assert len(brak) == len(s.months()) - 1


def _csv(rows: list[dict[str, str]]) -> io.StringIO:
    out = io.StringIO()
    out.write(",".join(COLS) + "\n")
    for r in rows:
        out.write(",".join(r[c] for c in COLS) + "\n")
    out.seek(0)
    return out


def test_extract_stops_reading_and_keeps_last_put_per_symbol() -> None:
    a1 = _row("BTC-31MAR23-19000-P", T, MAR, strike=19000, delta="-0.20")
    a2 = _row("BTC-31MAR23-19000-P", T + 50_000_000, MAR, strike=19000, delta="-0.22")
    late = _row("BTC-31MAR23-19000-P", T + 70_000_000, MAR, strike=19000, delta="-0.40")
    call = _row("BTC-31MAR23-19000-C", T, MAR, strike=19000, kind="call")
    sol = _row("SOL-31MAR23-20-P", T, MAR, strike=20)
    eth = _row("ETH-31MAR23-1500-P", T, MAR, strike=1500)
    after_stop = _row("ETH-31MAR23-1400-P", T + 30_000_000, MAR, strike=1400)
    after_stop["local_timestamp"] = str(T + 121_000_000)  # odebrany po 00:02:00: koniec czytania
    never = _row("BTC-31MAR23-18000-P", T, MAR, strike=18000)
    cols, rows = d.extract(_csv([a1, a2, late, call, sol, eth, after_stop, never]), T)
    assert cols == COLS
    assert [r["symbol"] for r in rows] == ["BTC-31MAR23-19000-P", "ETH-31MAR23-1500-P"]
    assert rows[0]["delta"] == "-0.22"


def test_stats_and_pass_rule() -> None:
    def obs(net: float, y: int, m: int) -> Any:
        return s.Obs(date(y, m, 1), "X", 1.0, 0.0, 1.0, date(y, m, 25), 1.0, net)

    rng = np.random.default_rng(0)
    good = [obs(0.01 if i % 5 else -0.002, 2019 + i // 12, i % 12 + 1) for i in range(92)]
    st = s.stats(good, rng)
    assert st["n"] == 92
    assert st["trafnosc"] == pytest.approx(73 / 92)
    assert st["srednia"] == pytest.approx((73 * 0.01 - 19 * 0.002) / 92)
    assert st["p5"] > 0
    assert st["najgorszy"]["net"] == -0.002
    st["p_holm"] = 0.01
    assert s.passes(st)
    # rok 2025 ujemny → nie przechodzi
    bad_year = [o if o.decyzja.year != 2025 else obs(-0.001, 2025, o.decyzja.month) for o in good]
    st2 = s.stats(bad_year, np.random.default_rng(0))
    st2["p_holm"] = 0.01
    assert not s.passes(st2)
    # trafność < 60% → nie przechodzi, nawet przy dodatniej średniej
    low_hit = [obs(0.05 if i % 2 else -0.01, 2019 + i // 12, i % 12 + 1) for i in range(92)]
    st3 = s.stats(low_hit, np.random.default_rng(0))
    st3["p_holm"] = 0.0
    assert st3["srednia"] > 0
    assert not s.passes(st3)
    assert math.isclose(st3["trafnosc"], 0.5)


def test_limit_transferu_przerywa_zamiast_spac(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """17.12.2026: Tardis odpowiedział 429 z Retry-After ≈ 30 dni; skrypt nie może zasnąć."""
    hdr = Message()
    hdr["Retry-After"] = "2586620"

    def odmowa(*_a: object, **_k: object) -> None:
        raise urllib.error.HTTPError(
            "https://datasets.tardis.dev/x", 429, "Too Many Requests", hdr, io.BytesIO(b"{}")
        )

    spanie: list[float] = []
    monkeypatch.setattr(d.urllib.request, "urlopen", odmowa)
    monkeypatch.setattr(d.time, "sleep", spanie.append)
    with pytest.raises(RuntimeError, match="limit transferu"):
        d.chain(2019, 7, tmp_path)
    assert spanie == []
    assert not (tmp_path / "chain" / "2019-07.csv").exists()
