"""Narzędzie czatu `historia_ceny` (decyzja właściciela 09.12.2026): wartości referencyjne
liczone niezależnie (ręcznie) na małych seriach świec 1 h, luki w danych, tło rynku i brak
zaglądania w przyszłość (wynik zależy tylko od świec do ostatniej podanej)."""

from __future__ import annotations

import math

import pytest
from strict_numbers import strict_problems

from goatcash.llm.api import HourBar, market_stats, price_stats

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
    m = market_stats({"A": -1.0, "B": 2.0, "C": None, "D": -3.0})
    assert m == {"okres": "7 dni", "aktywa_z_danymi": 3, "aktywa_ze_spadkiem": 2,
                 "mediana_zmiany_proc": -1.0}  # fmt: skip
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
