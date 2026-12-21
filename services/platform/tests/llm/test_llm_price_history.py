"""Narzędzie czatu `historia_ceny` (decyzja właściciela 09.12.2026): wartości referencyjne
liczone niezależnie (ręcznie) na małych seriach świec 1 h, luki w danych, tło rynku i brak
zaglądania w przyszłość (wynik zależy tylko od świec do ostatniej podanej)."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest
from strict_numbers import strict_problems

from goatcash.llm.api import HourBar, biggest_moves, btc_correlation, market_stats, price_stats

H = 3_600_000
LAST = 720  # ostatnia świeca: godzina 720 (30 dni po pierwszej)


def flat(peak_at: int = 700, gap: int | None = None) -> list[HourBar]:
    """Cena 100 przez 30 dni, ostatnia świeca 90, jedna świeca z maksimum 120."""
    out: list[HourBar] = []
    for h in range(LAST + 1):
        if h == gap:
            continue
        c = 90.0 if h == LAST else 100.0
        out.append(HourBar(h * H, c, 120.0 if h == peak_at else c, c))
    return out


def by_period(rows: list[dict[str, object]], key: str) -> dict[object, object]:
    return {r["okres"]: r[key] for r in rows}


def test_reference_values_by_hand() -> None:
    s = price_stats(flat())
    assert s is not None
    assert s["cena"] == 90.0
    # 90 / 100 − 1 = −10% dla 24 h, 7 i 30 dni (świece sprzed 24, 168 i 720 h mają 100)
    assert by_period(s["zmiany"], "zmiana_proc") == {"24 h": -10.0, "7 dni": -10.0, "30 dni": -10.0}
    z = s["zakres_30_dni"]
    assert (z["szczyt"], z["dołek"]) == (120.0, 90.0)
    assert z["od_szczytu_proc"] == -25.0  # 90 / 120 − 1
    assert z["dni_od_szczytu"] == 0.8  # (720 − 700) / 24 = 0,833…
    # Zmienność: jeden niezerowy zwrot x = ln(0,9) wśród n zwrotów okna; odchylenie z próby
    # = |x|·√((1 − 1/n)/(n − 1)), razy √24 i 100.
    x = math.log(0.9)

    def vol(n: int) -> float:
        return round(abs(x) * math.sqrt((1 - 1 / n) / (n - 1)) * math.sqrt(24) * 100, 1)

    got = by_period(s["zmienność_dzienna"], "zmienność_proc")
    assert got == {"7 dni": vol(168), "30 dni": vol(720)}


def test_missing_candle_gives_no_change_instead_of_neighbour() -> None:
    """Brak świecy sprzed 24 h: zmiana 24 h nieznana (bez podmiany na sąsiednią świecę)."""
    s = price_stats(flat(gap=LAST - 24))
    assert s is not None
    assert by_period(s["zmiany"], "zmiana_proc") == {"24 h": None, "7 dni": -10.0, "30 dni": -10.0}


def test_short_history_has_no_30_day_change_and_no_volatility() -> None:
    bars = flat()[-20:]
    s = price_stats(bars)
    assert s is not None
    assert by_period(s["zmiany"], "zmiana_proc") == {"24 h": None, "7 dni": None, "30 dni": None}
    assert by_period(s["zmienność_dzienna"], "zmienność_proc") == {"7 dni": None, "30 dni": None}


def test_only_last_30_days_count_for_peak() -> None:
    """Szczyt sprzed okna 30 dni nie wchodzi do zakresu."""
    bars = [HourBar(-5 * H, 500.0, 500.0, 500.0), *flat()]
    s = price_stats(bars)
    assert s is not None
    assert s["zakres_30_dni"]["szczyt"] == 120.0


@pytest.mark.parametrize("cut", [400, 600, 719])
def test_no_look_ahead(cut: int) -> None:
    """Ostatnia świeca wyznacza chwilę opisu: seria ucięta w chwili `cut` daje cenę i zmiany
    z tej chwili, bez wpływu późniejszych świec (spadek do 90 w godzinie 720)."""
    past = [b for b in flat() if b.ts_ms <= cut * H]
    s = price_stats(past)
    assert s is not None
    assert s["cena"] == 100.0
    assert by_period(s["zmiany"], "zmiana_proc")["24 h"] == 0.0


def test_empty_history() -> None:
    assert price_stats([]) is None


def test_market_background_by_hand() -> None:
    m = market_stats({"A": -1.0, "B": 2.0, "C": None, "D": -3.0, "E": 0.0})
    assert m == {"okres": "7 dni", "aktywa_z_danymi": 4, "aktywa_ze_spadkiem": 2,
                 "aktywa_ze_wzrostem": 1, "mediana_zmiany_proc": -0.5}  # fmt: skip
    assert market_stats({"A": 1.0}, "24 h")["okres"] == "24 h"
    assert market_stats({"A": None})["mediana_zmiany_proc"] is None


def test_strict_check_does_not_take_periods_as_values() -> None:
    """Ścisła kontrola ewaluacji (R1): „30 dni” w danych nie dopuszcza „30%” w tekście."""
    data = {"zmiany": [{"okres": "30 dni", "zmiana_proc": -14.3}], "rynek": {"okres": "7 dni"}}
    assert strict_problems("Cena spadła o 14,3% w 30 dni.", data) == []
    assert strict_problems("W 7 dni bez zmian.", data) == []
    assert strict_problems("Cena spadła o 30%.", data)
    assert strict_problems("Cena spadła w 3 dni.", data)


def test_strict_check_accepts_period_inflections_from_data() -> None:
    """Trzecie `llm-eval` (09.12.2026): „horyzoncie 1 dnia” przy „1 dzień” w danych
    i „nachylenie 24-godzinne” przy „24 h” liczyły się jako liczby spoza danych. Okres
    z danych w odmianie albo z łącznikiem przechodzi; inna liczba, inna jednostka albo
    procent dalej nie."""
    data = {"horyzont": "1 dzień", "cecha": "nachylenie EMA 50 w 24 h", "okres": "7 dni"}
    for text in (
        "Szansa w horyzoncie 1 dnia.",
        "Nachylenie 24-godzinne jest ujemne.",
        "Spadek w 24 godzinach.",
        "Zmienność 7-dniowa.",
        "W ciągu 7 dniach.",
    ):
        assert strict_problems(text, data) == [], text
    for text in ("Spadek o 24%.", "W 24 dni.", "W horyzoncie 2 dni.", "W 7 h.", "Tydzień 1%."):
        assert strict_problems(text, data), text
    # recenzja czat-narzędzie R1–R3: grupa tysięcy, zero wiodące, słowo spoza listy form,
    # procent tuż po jednostce
    data = {"okres": "24 h", "n": 1, "dni": "7 dni", "model": "GARCH(1,1)"}
    for text in (
        "Szczyt 1 024 h temu.",
        "Spadek 1 007 dni temu.",
        "W 0024 h.",
        "Mamy 7 dobrych sygnałów.",
        "Było 7 dniówek.",
        "Wzrost o 24-h%.",
        "Wzrost o 7 dni%.",
    ):
        assert strict_problems(text, data), text


# Pola do pytań „dlaczego spadł / wzrósł” (ADR-0009 „Zmiany” (40)): wartości referencyjne
# liczone niezależnie numpy na tych samych świecach (inny kod niż `statistics` w module).


def _walk_bars(seed: int, n: int = LAST + 1, gaps: tuple[int, ...] = ()) -> list[HourBar]:
    rng = np.random.default_rng(seed)
    closes = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    return [
        HourBar(h * H, float(c), float(c) * 1.002, float(c) / 1.002)
        for h, c in enumerate(closes)
        if h not in gaps
    ]


def _ref_returns(bars: list[HourBar], start: int) -> dict[int, float]:
    """Zwroty 1 h liczone niezależnie: tylko pary świec odległe dokładnie o 1 h."""
    return {
        b.ts_ms: b.close / a.close - 1
        for a, b in itertools.pairwise(bars)
        if a.ts_ms >= start and b.ts_ms - a.ts_ms == H
    }


def test_move_scale_reference_numpy() -> None:
    bars = _walk_bars(7, gaps=(300, 650))
    s = price_stats(bars)
    assert s is not None
    last = bars[-1]
    closes = {b.ts_ms: b.close for b in bars}
    rets = _ref_returns(bars, last.ts_ms - 30 * 24 * H)
    vol30 = round(float(np.std(np.log1p(list(rets.values())), ddof=1) * np.sqrt(24) * 100), 1)
    c24 = round((last.close / closes[last.ts_ms - 24 * H] - 1) * 100, 1)
    c7 = round((last.close / closes[last.ts_ms - 168 * H] - 1) * 100, 1)
    typ7 = round(vol30 * float(np.sqrt(7)), 1)
    want = [
        {"okres": "24 h", "zmiana_proc": c24, "typowa_zmiana_proc": vol30,
         "wielokrotność_typowej": round(abs(c24) / vol30, 1)},
        {"okres": "7 dni", "zmiana_proc": c7, "typowa_zmiana_proc": typ7,
         "wielokrotność_typowej": round(abs(c7) / typ7, 1)},
    ]  # fmt: skip
    assert s["skala_ruchu"] == want
    assert s["świece"] == "1 h"


def test_move_scale_by_hand() -> None:
    """Spadek 10% w 24 h przy zmienności dziennej z 30 dni v: wielokrotność 10 / v."""
    s = price_stats(flat())
    assert s is not None
    vol30 = by_period(s["zmienność_dzienna"], "zmienność_proc")["30 dni"]
    assert isinstance(vol30, float)
    row = s["skala_ruchu"][0]
    assert row == {"okres": "24 h", "zmiana_proc": -10.0, "typowa_zmiana_proc": vol30,
                   "wielokrotność_typowej": round(10.0 / vol30, 1)}  # fmt: skip
    short = price_stats(flat()[-20:])
    assert short is not None
    assert short["skala_ruchu"][0]["wielokrotność_typowej"] is None  # brak zmienności


def test_biggest_moves_reference() -> None:
    bars = _walk_bars(11, gaps=(700, 701))
    got = biggest_moves(bars)
    last = bars[-1].ts_ms
    rets = sorted(_ref_returns(bars, last - 7 * 24 * H).items(), key=lambda kv: kv[1])

    def row(t: int, r: float) -> dict[str, object]:
        return {"godzin_temu": (last - t) // H, "zmiana_proc": round(r * 100, 2)}

    falls = [row(t, r) for t, r in rets[:3] if r < 0]
    rises = [row(t, r) for t, r in rets[::-1][:3] if r > 0]
    assert got == {"okres": "7 dni", "spadki": falls, "wzrosty": rises}
    # zwrot przez lukę (świeca 699 → 702) nie jest zwrotem 1 h
    assert all(m["godzin_temu"] != LAST - 702 for m in got["spadki"] + got["wzrosty"])


def test_biggest_moves_by_hand() -> None:
    """Jedna świeca −10% (godzina 720): największy spadek 1 h, 0 godzin temu; bez wzrostów."""
    got = biggest_moves(flat())
    assert got["spadki"] == [{"godzin_temu": 0, "zmiana_proc": -10.0}]
    assert got["wzrosty"] == []
    assert biggest_moves([]) == {"okres": "7 dni", "spadki": [], "wzrosty": []}


def test_btc_correlation_reference_numpy() -> None:
    main = _walk_bars(1, gaps=(100,))
    rng = np.random.default_rng(2)
    by_ts = {b.ts_ms: b.close for b in main}
    closes = [main[0].close]
    for h in range(1, LAST + 1):  # aktywo = 0,8 · ruch BTC + szum (te same godziny)
        a, b = by_ts.get((h - 1) * H), by_ts.get(h * H)
        base = 0.0 if a is None or b is None else float(np.log(b / a))
        closes.append(closes[-1] * float(np.exp(0.8 * base + rng.normal(0, 0.004))))
    asset = [HourBar(h * H, c, c, c) for h, c in enumerate(closes) if h != 500]
    got = btc_correlation(asset, main)
    ra = {t: float(np.log1p(r)) for t, r in _ref_returns(asset, 0).items()}
    rb = {t: float(np.log1p(r)) for t, r in _ref_returns(main, 0).items()}
    common = sorted(set(ra) & set(rb))
    want = round(float(np.corrcoef([ra[t] for t in common], [rb[t] for t in common])[0, 1]), 2)
    assert got == want
    assert got is not None
    assert got > 0.5
    assert btc_correlation(asset[:30], main) is None  # za mało wspólnych zwrotów
    const = [HourBar(h * H, 100.0, 100.0, 100.0) for h in range(LAST + 1)]
    assert btc_correlation(const, main) is None  # stała seria


@pytest.mark.parametrize("cut", [400, 600, 719])
def test_new_fields_have_no_look_ahead(cut: int) -> None:
    """Największe ruchy i korelacja z serii uciętej w chwili `cut` nie zależą od świec
    po `cut` (także świec BTC)."""
    bars = _walk_bars(5)
    past = [b for b in bars if b.ts_ms <= cut * H]
    s = price_stats(past)
    assert s is not None
    assert s["największe_ruchy_1h"] == biggest_moves(past)
    assert all(m["godzin_temu"] >= 0 for m in s["największe_ruchy_1h"]["spadki"])
    main = _walk_bars(6)
    trimmed = [b for b in main if b.ts_ms <= cut * H]
    assert btc_correlation(past, main) == btc_correlation(past, trimmed)


def test_short_history_reports_actual_period() -> None:
    """#268: przy historii krótszej niż 30 dni zakres ma faktyczny okres, nie „30 dni”."""
    bars = flat()[-(10 * 24) :]  # 10 dni świec 1 h
    s = price_stats(bars)
    assert s is not None
    assert s["zakres_30_dni"]["okres"] == "10 dni"
    assert price_stats(flat())["zakres_30_dni"]["okres"] == "30 dni"  # type: ignore[index]
    one = price_stats(flat()[-3:])
    assert one is not None
    assert one["zakres_30_dni"]["okres"] == "1 dni"


def _stale_chat(now_offset_h: int | None):
    from llm_chat_data import AGENTS, END_MS, SYMBOLS, chat_cases, world  # noqa: PLC0415
    from llm_chat_fake import responder  # noqa: PLC0415

    from goatcash.llm.api import (  # noqa: PLC0415
        Chat,
        Gateway,
        MemoryGuard,
        QueueProvider,
        load_config,
        universe_validator,
    )

    case = next(c for c in chat_cases() if any(p.tool == "historia_ceny" for p in c.plan))
    clock = None if now_offset_h is None else (lambda: END_MS + now_offset_h * H)
    gw = Gateway(QueueProvider(responder(case, 0)), load_config(), MemoryGuard())
    chat = Chat(gw, universe_validator(), SYMBOLS, AGENTS, now_ms=clock)
    return chat.ask(case.question, world(case)), case


@pytest.mark.parametrize(
    ("offset", "stale"), [(None, False), (1, False), (3, False), (4, True), (50, True)]
)
def test_stale_price_history_adds_code_note(offset: int | None, stale: bool) -> None:
    """#267: nieaktualna ostatnia świeca (ponad 3 h) = uwaga dopisana przez kod do odpowiedzi;
    bez zegara (testy, ewaluacja) i przy świeżych danych odpowiedź bez zmian."""
    answer, case = _stale_chat(offset)
    assert answer.status == "answered"
    symbol = next(p.args["symbol"] for p in case.plan if p.tool == "historia_ceny")
    has_note = f"dane cenowe {symbol} są nieaktualne" in answer.text
    assert has_note is stale
    if stale:
        assert f"sprzed {offset} h" in answer.text
