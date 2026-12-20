"""Wykresy przyszłości i kalkulator stopu (E19b, pkt 6 i 7; S3): EWMA z niezależnego
przeliczenia, właściwości kwantyli i szans dotknięcia, powtarzalność, luki w świecach, API."""

from __future__ import annotations

import itertools
import math
import random
from typing import Any

import numpy as np
import pytest

from goatcash.marketdata.api import HOUR_MS
from goatcash.signals.api import PATH_LEVELS, TOUCH_GRID, simulate

T0 = 1_760_000_000_000 // HOUR_MS * HOUR_MS


# 2025-10-09 08:00 UTC: w kolejnych 7 dniach żadnej publikacji makro (CPI 24.10, FOMC 29.10)
QUIET_MS = 1_759_996_800_000


def _closes(n: int, seed: int, vol: float = 0.01) -> list[float]:
    rng = random.Random(seed)
    price, out = 100.0, list[float]()
    for _ in range(n):
        price *= math.exp(rng.gauss(0, vol))
        out.append(price)
    return out


def _ewma_reference(closes: list[float]) -> float:
    """Niezależnie: wariancja z próby 24 pierwszych zwrotów, potem rekurencja RiskMetrics."""
    r = [math.log(b / a) for a, b in itertools.pairwise(closes)]
    m = sum(r[:24]) / 24
    v = sum((x - m) ** 2 for x in r[:24]) / 23
    for x in r[24:]:
        v = 0.94 * v + 0.06 * x * x
    return math.sqrt(v)


def test_paths_reference_and_properties() -> None:
    closes = _closes(1500, 1)
    f = simulate(closes, 24, seed=7)
    assert f.price == closes[-1]
    assert f.sigma_h == pytest.approx(_ewma_reference(closes), rel=1e-12)
    assert f.steps == tuple(range(25))
    assert len(f.paths) == 100
    assert all(len(p) == 25 and p[0] == pytest.approx(f.price) for p in f.paths)
    q = np.asarray(f.quantiles)
    assert q.shape == (len(PATH_LEVELS), 25)
    assert np.allclose(q[:, 0], f.price)
    assert np.all(np.diff(q, axis=0) >= 0)  # kwantyle niemalejące w poziomie
    assert q[-1, -1] - q[0, -1] > q[-1, 1] - q[0, 1]  # rozrzut rośnie z czasem
    # szansa dotknięcia maleje z odległością i leży w [0, 1]
    for touch in (f.touch_down, f.touch_up):
        assert all(0 <= x <= 1 for x in touch)
        assert all(a >= b for a, b in itertools.pairwise(touch))
    assert simulate(closes, 24, seed=7) == f  # powtarzalne przy tym samym ziarnie


def test_touch_chance_close_to_brownian_reference() -> None:
    """Przy stałej zmienności szansa dotknięcia −x w H godzinach ≈ 2·Φ(−x/(σ√H)) (zasada
    odbicia; dyskretne kroki dają trochę mniej). Sprawdzenie rzędu wielkości, nie dokładności."""
    closes = _closes(3000, 2, vol=0.01)
    f = simulate(closes, 168, seed=3)
    sigma = f.sigma_h * math.sqrt(168)
    for x, p in zip(TOUCH_GRID, f.touch_down, strict=True):
        ref = 2 * 0.5 * math.erfc(-math.log(1 - x) / sigma / math.sqrt(2))
        ref = min(ref, 1.0)
        assert p <= ref + 0.05
        assert p >= ref * 0.6 - 0.03


def test_gaps_and_errors() -> None:
    closes = _closes(800, 4)
    ts = [T0 + i * HOUR_MS for i in range(800)]
    short, ts_short = closes[:721], ts[:721]  # 720 zwrotów: dokładnie 30 dni
    assert simulate(short, 24, seed=1, ts_ms=ts_short).price == short[-1]
    gap = ts_short[:300] + [t + HOUR_MS for t in ts_short[300:]]
    with pytest.raises(ValueError, match="30 dni"):  # zwrot przez lukę pominięty: 719
        simulate(short, 24, seed=1, ts_ms=gap)
    with pytest.raises(ValueError, match="30 dni"):
        simulate(closes[:700], 24, seed=1)
    with pytest.raises(ValueError, match="horyzont"):
        simulate(closes, 48, seed=1)
    with pytest.raises(ValueError, match="≤ 0"):
        simulate([*closes[:-1], 0.0], 24, seed=1)
    assert simulate(closes, 24, seed=1, ts_ms=ts).sigma_h == simulate(closes, 24, seed=1).sigma_h


def _wicks(closes: list[float], seed: int, vol: float) -> tuple[list[float], list[float]]:
    rng = random.Random(seed)
    prev = [closes[0], *closes[:-1]]
    highs = [
        max(p, c) * math.exp(abs(rng.gauss(0, vol))) for p, c in zip(prev, closes, strict=True)
    ]
    lows = [
        min(p, c) * math.exp(-abs(rng.gauss(0, vol))) for p, c in zip(prev, closes, strict=True)
    ]
    return highs, lows


def test_wicks_never_lower_touch_chance_and_flat_wicks_equal_closes() -> None:
    """Audyt W2: knoty świec tylko podnoszą szansę dotknięcia (te same losowania); knot równy
    zamknięciu daje dokładnie wynik z samych zamknięć. Kwantyle ceny bez zmian."""
    closes = _closes(1500, 3, 0.008)
    highs, lows = _wicks(closes, 4, 0.006)
    base = simulate(closes, 24, seed=11)
    wick = simulate(closes, 24, seed=11, highs=highs, lows=lows)
    assert wick.quantiles == base.quantiles
    assert all(w >= b for w, b in zip(wick.touch_down, base.touch_down, strict=True))
    assert all(w >= b for w, b in zip(wick.touch_up, base.touch_up, strict=True))
    assert wick.touch_down[2] > base.touch_down[2] + 0.02  # stop 2%: realnie wyraźnie więcej
    flat = simulate(closes, 24, seed=11, highs=closes, lows=closes)
    assert flat.touch_down == base.touch_down
    assert flat.touch_up == base.touch_up


def test_wick_touch_close_to_continuous_brownian_reference() -> None:
    """Ruch Browna z 60 krokami na godzinę: knoty z tych samych kroków; szansa dotknięcia 2%
    w 24 h blisko wzoru odbicia 2·Φ(−x/(σ√H)) (bez zaniżenia o 4–7 pkt proc. z zamknięć)."""
    rng = np.random.default_rng(5)
    sigma_h, sub = 0.008, 60
    steps = rng.normal(0, sigma_h / math.sqrt(sub), size=(1500, sub))
    path = np.log(100.0) + np.cumsum(steps.ravel())
    hourly = path.reshape(1500, sub)
    closes = np.exp(hourly[:, -1]).tolist()
    highs = np.exp(hourly.max(axis=1)).tolist()
    lows = np.exp(hourly.min(axis=1)).tolist()
    f = simulate(closes, 24, seed=1, highs=highs, lows=lows)
    x = TOUCH_GRID.index(0.02)
    z = math.log(1 / 0.98) / (f.sigma_h * math.sqrt(24))
    ref = 2 * 0.5 * math.erfc(z / math.sqrt(2))
    assert f.touch_down[x] == pytest.approx(ref, abs=0.05)


def _kinds() -> tuple[tuple[str, str, str], ...]:
    # (pole widoku, klucz pomiaru, kolumna kwantyli)
    return (
        ("bands", "dwustronne", "z"), ("floors", "nie_ponizej", "z"),
        ("ceilings", "nie_powyzej", "z"), ("touch_floors", "nie_dotknie_ponizej", "zmin"),
        ("touch_ceilings", "nie_dotknie_powyzej", "zmax"),
    )  # fmt: skip


@pytest.mark.parametrize(
    "regime", ["bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie"]
)
def test_confident_set_reference_rule_and_nesting(regime: str) -> None:
    """S8 i S10 (decyzje S25, S27; recenzja S10a): granica = cena · e^(q · σ_EWMA · √H)
    z kwantyli koszyka zmienności w `config/conformal.json`; pokazane dokładnie te prognozy,
    które spełniają `reliable` w tym koszyku, z pokryciem, najgorszym rokiem i liczbą miesięcy
    z konfiguracji; pozostałe policzone w `omitted`; pasma zagnieżdżone, dna pod ceną,
    granice dotknięcia dalej od ceny niż granice zamknięcia."""
    import json  # noqa: PLC0415
    from importlib.resources import files  # noqa: PLC0415

    from goatcash.signals.api import confident_set, reliable  # noqa: PLC0415

    doc = json.loads(files("goatcash.signals").joinpath("config/conformal.json").read_text("utf-8"))
    price, sigma = 50_000.0, 0.006
    for hours in (24, 168, 720):
        per = doc["horizons"][str(hours)]["by_bucket"][regime]
        v = confident_set(doc, hours, price, sigma, regime)
        scale = sigma * math.sqrt(hours)
        shown = 0
        for kind, key, col in _kinds():
            q = per[f"quantiles_{col}"]
            got = {b.level: b for b in getattr(v, kind)}
            levels = (0.8, 0.9, 0.95) if kind == "bands" else (0.9, 0.95)
            for lvl in levels:
                e = per["walk_forward"][f"{key}_{lvl}"]
                assert (lvl in got) == reliable(lvl, e), (hours, kind, lvl)
                if lvl not in got:
                    continue
                shown += 1
                b = got[lvl]
                assert b.measured == e["coverage"]
                assert b.worst_year == min(e["by_year"].values())
                assert b.months == e["months"]
                lo_q = {"bands": (1 - lvl) / 2, "floors": 1 - lvl, "touch_floors": 1 - lvl}
                hi_q = {"bands": 1 - (1 - lvl) / 2, "ceilings": lvl, "touch_ceilings": lvl}
                if kind in lo_q:
                    want = price * math.exp(q[str(round(lo_q[kind], 4))] * scale)
                    assert b.low == pytest.approx(want, rel=1e-12)
                    assert b.low is not None
                    assert b.low < price
                if kind in hi_q:
                    want = price * math.exp(q[str(round(hi_q[kind], 4))] * scale)
                    assert b.high == pytest.approx(want, rel=1e-12)
                    assert b.high is not None
                    assert b.high > price
        assert v.omitted == 11 - shown
        lows = [b.low for b in v.bands]
        assert lows == sorted(lows, reverse=True)  # type: ignore[type-var]
        for lvl in (0.9, 0.95):
            t = next((b for b in v.touch_floors if b.level == lvl), None)
            f = next((b for b in v.floors if b.level == lvl), None)
            if t is not None and f is not None:
                assert t.low is not None
                assert f.low is not None
                assert t.low < f.low


def test_confident_view_picks_bucket_from_volatility_now() -> None:
    """Recenzja S10a, B2: koszyk z r = σ_EWMA / mediana σ dobowej z 30 dni w chwili prognozy;
    bez mediany (r nieznane) żadna prognoza."""
    import json  # noqa: PLC0415
    from dataclasses import replace  # noqa: PLC0415
    from importlib.resources import files  # noqa: PLC0415

    from goatcash.signals._impl.paths import bucket_of  # noqa: PLC0415
    from goatcash.signals.api import confident  # noqa: PLC0415

    doc = json.loads(files("goatcash.signals").joinpath("config/conformal.json").read_text("utf-8"))
    edges = doc["bucket_edges"]
    assert edges == [0.75, 0.9, 1.15, 1.5]
    assert bucket_of(0.74, 1.0, edges) == "bardzo_niskie"
    assert bucket_of(0.75, 1.0, edges) == "niskie"
    assert bucket_of(0.89, 1.0, edges) == "niskie"
    assert bucket_of(0.9, 1.0, edges) == "zwykle"
    assert bucket_of(1.15, 1.0, edges) == "wysokie"
    assert bucket_of(1.5, 1.0, edges) == "bardzo_wysokie"
    assert bucket_of(1.0, math.nan, edges) is None
    f = simulate(_closes(1500, 9, 0.01), 24, seed=4)
    v = confident(f, QUIET_MS)
    assert v.regime == bucket_of(f.sigma_h, f.vol_daily_median_30d, edges)
    assert v.macro_event is None
    assert not v.macro_unknown
    assert v.macro_omitted == 0
    none = confident(replace(f, vol_daily_median_30d=math.nan), QUIET_MS)
    assert none.regime is None
    assert none.bands == none.floors == none.touch_floors == ()
    assert none.omitted == 11
    assert v.month is not None
    assert v.month.hours == 720
    assert (v.vol_higher is None) is False
    assert v.vol_accuracy is not None
    assert v.vol_accuracy > 0.6  # prognoza wahań pokazywana tylko z trafnością > 60%


def test_reliable_rule_overall_each_year_and_interval() -> None:
    """S10 (decyzja S27; recenzja S10a, D1 i W2): pokrycie ≥ poziom − 1 pkt proc., każdy rok
    ≥ poziom − 5 pkt proc., dolna granica przedziału ≥ poziom − 2 pkt proc.; brak pomiaru: nie."""
    from goatcash.signals.api import reliable  # noqa: PLC0415

    ok = {"coverage": 0.891, "by_year": {"2024": 0.86, "2025": 0.92}, "ci_low": 0.881}
    assert reliable(0.9, ok)
    assert reliable(0.9, {**ok, "coverage": 0.89, "by_year": {"2024": 0.85}, "ci_low": 0.88})
    assert not reliable(0.9, {**ok, "coverage": 0.889})
    assert not reliable(0.9, {**ok, "by_year": {"2024": 0.849, "2025": 0.99}})
    assert not reliable(0.9, {**ok, "ci_low": 0.879})
    assert not reliable(0.95, {"coverage": 0.96})  # bez lat i przedziału: nie pokazujemy
    assert not reliable(0.95, {"coverage": 0.96, "by_year": {"2024": 0.96}})
    assert not reliable(0.95, {**ok, "coverage": 0.9399, "ci_low": 0.94, "by_year": {"x": 1.0}})


# --- krok S13 (decyzja S31): kalendarz makro jako filtr prognoz -------------------------------


def _ms(iso: str) -> int:
    from datetime import datetime  # noqa: PLC0415

    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def test_macro_calendar_is_complete_and_in_new_york_hours() -> None:
    """Kalendarz z pakietu: FOMC o 14:00 i CPI o 8:30 czasu Nowego Jorku (czas letni i zimowy
    przeliczone niezależnie), co najmniej 8 decyzji Fed i 11 publikacji CPI w każdym roku
    2023–2027, bez przerwy CPI dłuższej niż 60 dni (październik 2025 nie opublikowany)."""
    from datetime import UTC, datetime  # noqa: PLC0415
    from zoneinfo import ZoneInfo  # noqa: PLC0415

    from goatcash.signals.api import macro_calendar  # noqa: PLC0415

    events, valid_until = macro_calendar()
    ny = ZoneInfo("America/New_York")
    assert [e.at_ms for e in events] == sorted(e.at_ms for e in events)
    for e in events:
        local = datetime.fromtimestamp(e.at_ms / 1000, UTC).astimezone(ny)
        want = (14, 0) if e.kind == "FOMC" else (8, 30)
        assert (local.hour, local.minute) == want, e
        assert local.weekday() < 5
    for year in range(2023, 2028):
        n = {k: sum(1 for e in events if e.kind == k and datetime.fromtimestamp(
            e.at_ms / 1000, UTC).year == year) for k in ("FOMC", "CPI")}  # fmt: skip
        assert n["FOMC"] >= 8, (year, n)
        assert n["CPI"] >= 11, (year, n)
    cpi = [e.at_ms for e in events if e.kind == "CPI"]
    assert max(b - a for a, b in itertools.pairwise(cpi)) <= 60 * 24 * HOUR_MS
    assert valid_until == _ms("2027-12-01T00:00:00+00:00")
    assert _ms("2024-12-18T19:00:00+00:00") in {e.at_ms for e in events}  # FOMC, zima
    assert _ms("2025-06-11T12:30:00+00:00") in {e.at_ms for e in events}  # CPI, lato


def test_macro_event_in_matches_brute_force() -> None:
    """Publikacja w [teraz, teraz + H): na granicach i losowo = przeliczenie wprost po liście;
    horyzont za końcem kalendarza = nieznany (fail-closed)."""
    from goatcash.signals.api import macro_calendar, macro_event_in  # noqa: PLC0415

    events, valid_until = macro_calendar()
    fomc = _ms("2025-10-29T18:00:00+00:00")
    for hours in (24, 168):
        assert macro_event_in(fomc, hours)[0] is not None  # publikacja w chwili prognozy: w H
        e, _ = macro_event_in(fomc - hours * HOUR_MS, hours)  # dokładnie H przed: poza
        assert e is None or e.at_ms != fomc
        e, _ = macro_event_in(fomc - hours * HOUR_MS + HOUR_MS, hours)
        assert e is not None
        assert e.at_ms <= fomc  # pierwsza w horyzoncie (w 7 dniach wcześniej CPI 24.10)
        assert (e.at_ms == fomc) == (hours == 24)
    rng = random.Random(13)
    lo, hi = _ms("2023-01-01T00:00:00+00:00"), valid_until + 30 * 24 * HOUR_MS
    for _ in range(3000):
        now = rng.randrange(lo, hi) // HOUR_MS * HOUR_MS
        hours = rng.choice((24, 168))
        got, unknown = macro_event_in(now, hours)
        inside = [x for x in events if now <= x.at_ms < now + hours * HOUR_MS]
        assert got == (inside[0] if inside else None)
        assert unknown == (now + hours * HOUR_MS > valid_until)


def _conformal() -> dict[str, Any]:
    import json  # noqa: PLC0415
    from importlib.resources import files  # noqa: PLC0415

    return json.loads(
        files("goatcash.signals").joinpath("config/conformal.json").read_text("utf-8")
    )


@pytest.mark.parametrize(
    "regime", ["bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie"]
)
def test_confident_set_with_macro_shows_only_forecasts_reliable_on_event_days(regime: str) -> None:
    """Z publikacją w horyzoncie prognoza jest pokazana dokładnie wtedy, gdy przechodzi regułę
    w swoim koszyku i w pomiarze dni z publikacją **w tym samym koszyku**, z liczbami z tego
    pomiaru (recenzja S13, B1 i W2); reszta w `omitted`; brak pomiaru = nie pokazujemy."""
    from goatcash.signals.api import confident_set, reliable  # noqa: PLC0415

    doc = _conformal()
    for hours in (24, 168):
        h = doc["horizons"][str(hours)]
        per = h["by_bucket"][regime]
        macro = h["macro"]["by_bucket"][regime]["walk_forward"]
        v = confident_set(doc, hours, 50_000.0, 0.006, regime, macro=macro)
        got = {f"{k}_{b.level}": b for kind, k, _ in _kinds() for b in getattr(v, kind)}
        for key, e in per["walk_forward"].items():
            level = float(key.rsplit("_", 1)[1])
            me: dict[str, Any] | None = macro.get(key)
            want = reliable(level, e) and me is not None and reliable(level, me)
            assert (key in got) == want, (hours, regime, key)
            if want:
                assert me is not None
                b = got[key]
                assert b.measured == me["coverage"]
                assert b.worst_year == min(me["by_year"].values())
                assert b.cases == me["cases"]
                assert b.months == me["months"]
        assert v.omitted == 11 - len(got)
        empty = confident_set(doc, hours, 50_000.0, 0.006, regime, macro={})
        assert empty.omitted == 11


def test_macro_filter_matches_review_cases() -> None:
    """Wynik S13 w konfiguracji, w koszykach wahań: przypadki z niezależnej recenzji (B1, W3)
    są ukryte w dni z publikacją, a prognozy wzrostu na 24 h nie przechodzą w żadnym koszyku
    (łącznie „nie wyżej niż” 90% trafiało w 83%)."""
    from goatcash.signals.api import reliable  # noqa: PLC0415

    doc = _conformal()

    def ok(hours: int, regime: str, key: str) -> bool:
        wf = doc["horizons"][str(hours)]["macro"]["by_bucket"][regime]["walk_forward"]
        return key in wf and reliable(float(key.rsplit("_", 1)[1]), wf[key])

    assert not ok(24, "niskie", "nie_dotknie_ponizej_0.9")  # najgorszy rok 79,8%
    assert not ok(24, "bardzo_niskie", "nie_dotknie_ponizej_0.9")
    assert not ok(168, "wysokie", "nie_powyzej_0.9")  # 89,3 / 82,4 / 81,7
    assert not ok(168, "niskie", "dwustronne_0.8")
    for regime in ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie"):
        for key in ("nie_powyzej_0.9", "nie_dotknie_powyzej_0.9", "dwustronne_0.8"):
            assert not ok(24, regime, key), (regime, key)
    assert "macro" not in doc["horizons"]["720"]


def test_macro_flag_equals_experiment() -> None:
    """Recenzja S13, D6: flaga „publikacja w horyzoncie” w API (`macro_event_in`) = flaga
    eksperymentu (`ml/sygnaly/przyczyny_s13.py`, `event_in_horizon`) na granicach ±1 h przy
    każdej publikacji i w losowych chwilach, dla 24 h i 7 dni."""
    import importlib.util  # noqa: PLC0415
    import sys  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    from goatcash.signals.api import macro_calendar, macro_event_in  # noqa: PLC0415

    folder = Path(__file__).resolve().parents[4] / "ml" / "sygnaly"
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location("przyczyny_s13", folder / "przyczyny_s13.py")
        assert spec is not None
        assert spec.loader is not None
        mod: Any = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(folder))
    events, _ = macro_calendar()
    ev = np.array([e.at_ms for e in events], dtype=np.int64)
    rng = random.Random(31)
    base = [e.at_ms - e.at_ms % HOUR_MS for e in events]
    moments = {b + d * HOUR_MS for b in base for d in range(-170, 3)}
    moments |= {rng.randrange(int(ev[0]), int(ev[-1])) // HOUR_MS * HOUR_MS for _ in range(3000)}
    t = np.array(sorted(moments), dtype=np.int64)
    for hours in (24, 168):
        flags = mod.event_in_horizon(t, hours, ev)
        api = [macro_event_in(int(x), hours)[0] is not None for x in t]
        assert flags.tolist() == api, hours


def test_confident_view_applies_macro_filter_only_with_event_or_unknown_calendar() -> None:
    """`confident`: bez publikacji prognozy jak dotąd; z publikacją (FOMC 29.10.2025) i za
    końcem kalendarza mniej albo tyle samo, różnica w `macro_omitted`, dla 24 h i 7 dni."""
    from goatcash.signals.api import confident, macro_calendar  # noqa: PLC0415

    fomc = _ms("2025-10-29T18:00:00+00:00")
    _, valid_until = macro_calendar()
    for seed in range(6):
        for hours in (24, 168):
            f = simulate(_closes(1500, 20 + seed, 0.005 + 0.002 * seed), hours, seed=seed)
            quiet = confident(f, QUIET_MS)
            assert quiet.macro_event is None
            assert quiet.macro_omitted == 0
            for now in (fomc - 6 * HOUR_MS, valid_until):
                v = confident(f, now)
                assert v.macro_unknown == (now == valid_until)
                if now != valid_until:
                    assert v.macro_event is not None
                    assert (v.macro_event.kind, v.macro_event.at_ms) == ("FOMC", fomc)
                assert v.omitted == quiet.omitted + v.macro_omitted
                for kind in ("bands", "floors", "ceilings", "touch_floors", "touch_ceilings"):
                    shown = {b.level for b in getattr(v, kind)}
                    assert shown <= {b.level for b in getattr(quiet, kind)}
                if hours == 24:
                    assert v.ceilings == v.touch_ceilings == ()


def test_recalibration_reads_band_from_bucket_map_and_maps_touch() -> None:
    """S27c (decyzja S47): pasma czytane na poziomach z mapy koszyka wahań, szanse dotknięcia
    przez mapę zmierzoną; bez `recalibrate` wynik bez zmian (dziennik prognoz, testy)."""
    from goatcash.signals._impl.paths import (  # noqa: PLC0415
        _recal_doc,  # pyright: ignore[reportPrivateUsage]
        recal_map,
    )

    closes = _closes(1500, 9, 0.01)
    raw = simulate(closes, 24, seed=4)
    cal = simulate(closes, 24, seed=4, recalibrate=True)
    assert raw.recal_bucket is None
    m = recal_map(24, raw.sigma_h, raw.vol_daily_median_30d)
    assert m is not None
    bucket, cell = m
    assert cal.recal_bucket == bucket
    assert raw.paths == cal.paths  # te same ścieżki, inne odczytanie
    levels = cell["levels"]
    assert levels != list(LEVELS_NOMINAL)
    # dolna granica pasma czytana na poziomie z mapy: szerzej albo węziej niż surowe 5%
    assert (cal.quantiles[0][-1] < raw.quantiles[0][-1]) == (levels[0] < 0.05)
    knots: list[float] = _recal_doc()["touch_knots_p"]
    mapped: list[float] = cell["touch_down"]
    want = float(np.interp(raw.touch_down[3], knots, mapped))
    assert cal.touch_down[3] == pytest.approx(want)
    assert all(0.0 <= p <= 1.0 for p in (*cal.touch_down, *cal.touch_up))
    # mapa: poziomy rosnące, szanse rosnące po węzłach (monotoniczność)
    for h in ("24", "168"):
        for c in _recal_doc()["horizons"][h].values():
            assert c["levels"] == sorted(c["levels"])
            assert c["touch_down"] == sorted(c["touch_down"])
            assert c["touch_up"] == sorted(c["touch_up"])


LEVELS_NOMINAL = (0.05, 0.25, 0.5, 0.75, 0.95)
