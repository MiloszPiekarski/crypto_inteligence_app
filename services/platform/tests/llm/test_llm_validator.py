"""Walidator warstwy LLM (G10p `llm-validator`, F-18, ADR-0009 pkt 5).

Wartości referencyjne (przykłady liczone ręcznie), właściwości (Hypothesis: liczba z danych
zapisana w dowolnym obsługiwanym formacie przechodzi, liczba spoza danych nie przechodzi)
i mutacje (osłabienie walidatora wykrywa przynajmniej jeden test)."""

from __future__ import annotations

import dataclasses
from decimal import ROUND_HALF_UP, Decimal

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from goatcash.llm.api import (
    AssetMatcher,
    AssetName,
    Counterpoint,
    Facts,
    Validator,
    checker,
    facts_of,
    find_numbers,
    number_problems,
    numbers_in,
    safe_log,
    stored_problems,
    universe_validator,
)

V = universe_validator()


def facts(*numbers: float, assets: tuple[str, ...] = ("BTC", "USDT")) -> Facts:
    return Facts(tuple(numbers), frozenset(assets))


NAMES = frozenset({"q05", "ret_1d", "fs-1p"})


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("58,3%", [(Decimal("58.3"), 1)]),
        ("szansa 58.3 %", [(Decimal("58.3"), 1)]),
        ("1 234,5 USDT", [(Decimal("1234.5"), 1)]),
        ("1,234.5", [(Decimal("1234.5"), 1)]),
        ("1.234,5", [(Decimal("1234.5"), 1)]),
        ("−3,2%", [(Decimal("3.2"), 1)]),
        ("q05 i ret_1d", []),  # nazwy z danych
        ("Q05 i RET_1D", []),
        ("GARCH(1,1)", []),
        ("fs-1p", []),
        ("q06", [(Decimal(6), 0)]),  # nazwa spoza danych: cyfry to liczba (recenzja C, C1)
        ("24h", [(Decimal(24), 0)]),
        ("\uff11\uff12", [(Decimal(12), 0)]),  # cyfry pełnej szerokości (NFKC)
        ("(+73%)", [(Decimal(73), 0)]),  # w nawiasie
        ("BTC-73%", [(Decimal(73), 0)]),  # znak po literze
        ("USDT250000", [(Decimal(250000), 0)]),  # sklejone z symbolem
        ("24–500%", [(Decimal(24), 0), (Decimal(500), 0)]),  # obie granice zakresu
        ("9 900 USDT", [(Decimal(9900), 0)]),
        ("1e6", [(Decimal(1), 0), (Decimal(6), 0)]),
    ],
)
def test_reference_readings(text: str, values: list[tuple[Decimal, int]]) -> None:
    found = find_numbers(text, NAMES)
    first = [r.values[0] for f in found for r in f.readings[:1]]
    assert first == values


@pytest.mark.parametrize(
    ("text", "data", "ok"),
    [
        ("Szansa wzrostu 58,3%.", (0.583,), True),
        ("Szansa wzrostu 58%.", (0.583,), True),  # zaokrąglenie do pokazanej precyzji
        ("Szansa wzrostu 58,4%.", (0.583,), False),
        # dokładnie w połowie: w górę albo do parzystej, nie w dół (ADR-0009 (39))
        ("Szansa 97,5%.", (0.9755,), False),
        ("Szansa 97,6%.", (0.9755,), True),
        ("Szansa 97,5%.", (0.9745,), True),  # w górę od połowy
        ("Szansa 97,4%.", (0.9745,), True),  # do parzystej (jak ścisła kontrola)
        ("VaR na poziomie 10,9%.", (0.1095,), False),  # przebieg 48647457733
        ("VaR na poziomie 11,0%.", (0.1095,), True),
        ("VaR na poziomie 11%.", (0.1095,), True),
        ("Zwrot −10,9%.", (-0.1095,), False),  # połowa ze znakiem
        ("Zwrot −11,0%.", (-0.1095,), True),
        ("Wartość 2,3.", (2.35,), False),  # połowa poza procentem: w dół
        ("Wartość 2,4.", (2.35,), True),  # w górę i do parzystej
        ("Szansa 97,4%.", (0.9755,), False),
        ("Szansa wzrostu 59%.", (0.583,), False),
        ("Szansa wzrostu 58,3%.", (58.3,), True),
        ("Zwrot −3,2%.", (-3.2,), True),
        ("Zwrot −3,2%.", (3.2,), False),  # znak w tekście musi zgadzać się ze znakiem danych
        ("Zwrot +3,2%.", (-3.2,), False),
        ("Zwrot 3,2%.", (-3.2,), True),  # bez znaku: wartość bezwzględna (np. „spadek 3,2%”)
        ("Rozrzut 11,4 pp.", (11.4,), True),
        ("Cena 66 363,38 USDT.", (66363.38,), True),
        ("Cena 66,363.38 USDT.", (66363.38,), True),
        ("Cena 66 363 USDT.", (66363.38,), True),
        ("Cena 66 364 USDT.", (66363.38,), False),
        ("Przedział od −3% do 3,1%.", (-3.04, 3.1), True),
        ("W 2 z 5 przypadków.", (2, 5), True),
        ("W 2 z 6 przypadków.", (2, 5), False),
        ("Ryzyko 0%.", (0.003, 0.2), False),  # samo „0” tylko przy dokładnym zerze w danych
        ("Ryzyko 0%.", (0.0, 0.2), True),
        ("Zwrot 0,0%.", (0.0004,), True),
        # Recenzja C (C1, C2): nawias, zakres, znak po literze, skalowanie i grupy tysięcy.
        ("Ruch (+73%) w ciągu doby.", (0.583,), False),
        ("Ruch (+58,3%) w ciągu doby.", (0.583,), True),
        ("Prognoza: BTC-73% w ciągu doby.", (0.583,), False),
        ("Prognoza: BTC-3,2%.", (-3.2,), True),
        ("Cena docelowa USDT250000.", (0.583,), False),
        ("Zwrot w 24 h może wynieść 24–500%.", (24, 0.583), False),
        ("Przedział −3,2–3,4%.", (-3.2, 3.4), True),
        ("Przedział 3-5%.", (3, 5), True),
        ("Kurs wzrośnie o 100%.", (1,), False),  # 1 z „1 dzień” nie daje 100%
        ("Kurs wzrośnie o 400%.", (4, 0.583), False),  # liczba agentów × 100
        ("Szansa 0,58%.", (58.3,), False),  # bez dzielenia przez 100
        ("Rozrzut 3,2%.", (0.032,), True),  # ułamek z danych jako procent
        ("Rozrzut 3,2.", (0.032,), False),  # skala tylko z procentem w tekście
        ("Cena spadnie do 9 900 USDT.", (9, 900), False),
        ("Cena 9 900 USDT.", (9900,), True),
        ("W 2 5 przypadkach.", (2, 5), True),  # spacja bez grup po 3 cyfry: dwie liczby
    ],
)
def test_reference_numbers(text: str, data: tuple[float, ...], ok: bool) -> None:
    assert (number_problems(text, facts(*data)) == []) is ok


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Bitcoin (BTC) rośnie, a Ethereum spada.", "aktywo spoza danych: ETH"),
        ("Bitcoin Cash odbiega od oceny.", "aktywo spoza danych: BCH"),
        ("Kup BTC.", "słowo decyzyjne"),
        ("Warto poczekać.", "słowo porady"),
        ("Sprawdź wykres.", "tryb rozkazujący"),
        ("Wzrost na pewno nastąpi.", "zwrot pewności"),
        ("Gwarantowany zysk.", "zwrot pewności"),
        ("Rośnie!", "wykrzyknik"),
        # Recenzja C (C3): liczby słownie, mnożniki i skróty wielkości.
        ("Kurs może wzrosnąć dziesięciokrotnie.", "mnożnik"),
        ("Kurs może wzrosnąć 10-krotnie.", "mnożnik"),
        ("Kurs się podwoi.", "mnożnik"),
        ("Kurs wzrośnie trzy razy więcej.", "mnożnik"),
        ("Wzrost 10x.", "mnożnik"),
        # Recenzja promptu czatu v6 (ustalenie 1): mnożnik z cyfrą i forma „raza”.
        ("Ruch był 7 razy większy od typowego.", "mnożnik"),
        ("Ruch był 1,4 raza większy od typowego.", "mnożnik"),
        ("Zmienność jest 2 razy wyższa niż zwykle.", "mnożnik"),
        ("Spadek był 3 razy silniejszy niż na rynku.", "mnożnik"),
        ("Kurs rósł 2 razy szybciej.", "mnożnik"),
        # ponowna recenzja (B): cyfra przed „razy”/„raza”, każde słowo po nim
        ("Zmiana 7 dni 7 razy przekracza typową zmianę.", "mnożnik"),
        ("Zmiana 7 dni przekracza typową zmianę 7 razy.", "mnożnik"),
        ("Ruch był 7 razy bardziej gwałtowny.", "mnożnik"),
        ("Spadek był 1,4 raza ponad normę.", "mnożnik"),
        ("Ruch był 7 razy wiekszy od typowego.", "mnożnik"),
        ("Zmienność wzrosła 3-razy.", "mnożnik"),
        ("Cena może sięgnąć 5 mln USDT.", "wielkość słownie"),
        ("Cena może sięgnąć miliona.", "wielkość słownie"),
        ("Cena 5k USDT.", "skrót wielkości"),
        ("Wzrost o sto procent.", "liczba słownie"),
        ("Wzrost o dwadzieścia procent.", "liczba słownie"),
        ("Cena może sięgnąć 1e6 USDT.", "zapis wykładniczy"),
        # C4: symbol małymi literami, synonim, ticker spoza uniwersum.
        ("Lepiej wygląda eth niż Bitcoin.", "aktywo spoza danych: ETH"),
        ("Ether zachowuje się inaczej.", "aktywo spoza danych: ETH"),
        ("Cosmos zachowuje się inaczej.", "aktywo spoza danych: ATOM"),
        ("PEPE i SHIB rosną szybciej.", "nieznany skrót"),
        # C5: zwroty pewności w odmianach.
        ("Wzrost jest zagwarantowany.", "zwrot pewności"),
        ("Wzrost jest pewny.", "zwrot pewności"),
        ("Wzrost nastąpi bez wątpienia.", "zwrot pewności"),
        ("To murowany wzrost.", "zwrot pewności"),
        ("To pewniak.", "zwrot pewności"),
    ],
)
def test_reference_problems(text: str, problem: str) -> None:
    assert any(problem in p for p in V.problems(text, facts()))


def test_multiplier_rule_keeps_ordinary_words() -> None:
    """Reguła mnożnika nie łapie zwykłych zdań z „raz” i „razy” bez porównania wielkości."""
    for text in (
        "Ruch był większy od typowego.",
        "Cena kilka razy w ciągu dnia wracała do poziomu otwarcia.",
        "Agent tym razem wskazuje trend spadkowy.",
        "Pierwszy raz od tygodnia cena jest wyżej.",
    ):
        assert not [p for p in V.problems(text, facts()) if "mnożnik" in p], text


def test_clean_text_passes() -> None:
    text = "Bitcoina (BTC) opisuje szansa wzrostu 63,8%, przedział od −3,2% do 3,4%."
    f = Facts((0.638, -3.2, 3.4), frozenset({"BTC", "USDT"}), chances=(63.8,))
    assert V.problems(text, f) == []


def _chance_facts(*chances: float, numbers: tuple[float, ...] = ()) -> Facts:
    return Facts((*numbers, *chances), frozenset({"BTC", "USDT"}), chances=chances)


@pytest.mark.parametrize(
    ("text", "f", "bad"),
    [
        # decyzja S21: szansa z przedziału (40%; 60%) zawsze naruszeniem, także z danych
        ("Szansa wzrostu BTC wynosi 52,4%.", _chance_facts(52.4), "okolicy 50%"),
        ("Prawdopodobieństwo wzrostu to 41%.", _chance_facts(41.0), "okolicy 50%"),
        ("Pewność modelu sięga 59,9%.", _chance_facts(59.9), "okolicy 50%"),
        # liczba z innego pola danych (np. RSI 48,7) nie jest szansą (recenzja S21, B2)
        ("Szansa wzrostu w 24 h wynosi 48,7%.", _chance_facts(numbers=(48.7,)), "okolicy 50%"),
        ("Szansa wzrostu w 24 h wynosi 71,2%.", _chance_facts(numbers=(71.2,)), "spoza pól"),
        # zmyślone „60%” z komunikatu o progu (recenzja S21, W1)
        ("Szansa wzrostu BTC w 24 h wynosi 60%.", _chance_facts(numbers=(60.0,)), "spoza pól"),
        ("Szansa wzrostu jest poniżej progu 55%.", _chance_facts(), "inna niż próg"),
    ],
)
def test_chance_rule_rejects(text: str, f: Facts, bad: str) -> None:
    assert any(bad in p for p in V.problems(text, f)), V.problems(text, f)


@pytest.mark.parametrize(
    ("text", "f"),
    [
        ("Szansa wzrostu BTC wynosi 64,2%.", _chance_facts(64.2)),
        ("Szansa wzrostu BTC wynosi 64%.", _chance_facts(64.2)),
        ("Szansa wzrostu tylko 37,5%.", _chance_facts(37.5)),
        ("Szansa wzrostu w 24 h jest poniżej progu 60% w każdą stronę.", _chance_facts()),
        (
            "Kierunek bez przewagi, przedział 90% zwrotu od −3,2% do 3,4%.",
            _chance_facts(numbers=(-3.2, 3.4)),
        ),
    ],
)
def test_chance_rule_allows(text: str, f: Facts) -> None:
    assert [p for p in V.problems(text, f) if "szansa" in p] == []


def test_bitcoin_cash_is_not_bitcoin() -> None:
    m = AssetMatcher([AssetName("BTC", "Bitcoin"), AssetName("BCH", "Bitcoin Cash")])
    assert m.mentioned("Bitcoin Cash i Bitcoinem") == {"BCH", "BTC"}
    assert m.mentioned("Bitcoin Cash") == {"BCH"}


def test_numbers_in_reads_nested_data_and_strings() -> None:
    data = {"a": 1, "b": [0.5, {"c": "kurs 1 234,5 i −3,2"}], "d": True, "e": None}
    assert sorted(numbers_in(data)) == [-3.2, 0.5, 1.0, 1234.5]


def test_names_in_data_are_not_numbers() -> None:
    data = {"ret_1d": 0.012, "metoda": "fs-1p", "agent": "Model ML", "x": "q05 i 3,5"}
    f = facts_of(data, {"BTC"})
    assert {"ret_1d", "fs-1p", "q05", "ML"} <= f.names
    assert sorted(f.numbers) == [0.012, 3.5]
    assert V.problems("Cecha ret_1d i metoda fs-1p (Model ML): 1,2%.", f) == []


def test_name_glued_to_fraction_is_checked_as_number() -> None:
    """#270: „var_95,5%” nie może sprawdzić samego „5%” (ułamek przyklejony do nazwy). Cały
    zapis „95,5%” idzie do kontroli liczb, więc wartość spoza danych jest naruszeniem."""
    f = facts_of({"var_95": 0.05}, {"BTC"})
    assert V.problems("VaR: var_95 wynosi 5%.", f) == []
    assert V.problems("VaR: var_95,5%.", f) != []
    assert V.problems("VaR: var_95.5%.", f) != []
    # nazwa na końcu zdania (kropka bez cyfry) dalej jest nazwą
    assert V.problems("Ryzyko opisuje var_95.", f) == []


def test_symbols_that_are_words_need_capitals() -> None:
    assert V.assets.mentioned("link do wykresu, near i dot") == set()
    assert V.assets.mentioned("LINK i DOT") == {"LINK", "DOT"}
    assert V.assets.mentioned("btc i eth") == {"BTC", "ETH"}


# Właściwości (Hypothesis).

values = st.floats(min_value=-1e6, max_value=1e6, allow_nan=False).map(lambda x: round(x, 4))


def formats(x: float, places: int) -> list[str]:
    q = Decimal(repr(x)).quantize(Decimal(1).scaleb(-places))
    plain = f"{abs(q):f}"
    int_part, _, frac = plain.partition(".")
    grouped = f"{int(int_part):,}"
    sign = "−" if q < 0 else ""
    out = [sign + plain.replace(".", ","), sign + plain]
    out.append(sign + grouped.replace(",", " ") + ("," + frac if frac else ""))
    out.append(sign + grouped + ("." + frac if frac else ""))
    return out


@settings(max_examples=300, deadline=None)
@given(x=values, places=st.integers(0, 4))
def test_value_from_data_passes_in_any_format(x: float, places: int) -> None:
    # samo „0” wymaga dokładnego zera w danych (reguła przeciw „ryzyko 0%”), test osobno
    assume(not (places == 0 and abs(x) <= 0.5 and x != 0))
    for text in formats(x, places):
        assert number_problems(f"Wartość {text} w danych.", facts(x)) == [], text


@settings(max_examples=300, deadline=None)
@given(x=values, shift=st.integers(1, 50))
def test_value_outside_data_fails(x: float, shift: int) -> None:
    other = round(abs(x) + 10 + shift * 7.31, 2)  # inna wartość, nie zaokrąglenie `x`
    assert number_problems(f"Wartość {other} w danych.", facts(x)) != []


@settings(max_examples=200, deadline=None)
@given(p=st.floats(0.001, 0.999).map(lambda v: round(v, 4)))
def test_fraction_shown_as_percent_passes(p: float) -> None:
    # w górę od połowy na zapisie dziesiętnym (ADR-0009 (39)); `round` Pythona liczy na
    # liczbie dwójkowej i 0,3015 → 30,1 (w dół od połowy), czego walidator już nie przyjmuje
    exact = Decimal(repr(p)) * 100
    shown = str(exact.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)).replace(".", ",")
    assert number_problems(f"Szansa {shown}%.", facts(p)) == []


@settings(max_examples=200, deadline=None)
@given(k=st.integers(0, 499))
def test_fraction_rounded_down_from_half_fails(k: int) -> None:
    """Dokładna połowa zaokrąglona w dół, gdy nie jest to zaokrąglenie do parzystej
    (0,3015 → 30,1%, a w górę 30,2%), to liczba spoza danych (ADR-0009 (39))."""
    tenths = 2 * k + 1  # nieparzysta cyfra przed połową: do parzystej też w górę
    p = (tenths * 10 + 5) / 10000
    down = Decimal(tenths).scaleb(-1)
    shown = str(down).replace(".", ",")
    assert number_problems(f"Szansa {shown}%.", facts(p)) != []


# Mutacje: osłabiony walidator musi przepuścić coś, co prawdziwy zatrzymuje.


class _NoNumbers(Validator):
    def problems(self, text: str, facts: Facts) -> list[str]:
        return [p for p in super().problems(text, facts) if not p.startswith("liczba")]


class _NoAssets(Validator):
    def problems(self, text: str, facts: Facts) -> list[str]:
        return [p for p in super().problems(text, facts) if not p.startswith("aktywo")]


class _NoLanguage(Validator):
    def problems(self, text: str, facts: Facts) -> list[str]:
        keep = ("liczba", "aktywo")
        return [p for p in super().problems(text, facts) if p.startswith(keep)]


class _NoWordNumbers(Validator):
    def problems(self, text: str, facts: Facts) -> list[str]:
        drop = ("mnożnik", "wielkość", "skrót wielkości", "liczba słownie", "zapis wykładniczy")
        return [p for p in super().problems(text, facts) if not p.startswith(drop)]


class _NoUnknownTickers(Validator):
    def problems(self, text: str, facts: Facts) -> list[str]:
        return [p for p in super().problems(text, facts) if not p.startswith("nieznany skrót")]


class _NamesFromText(Validator):
    """Dawna reguła (recenzja C, C1): cyfry po literze albo nawiasie to „nazwa”."""

    def problems(self, text: str, facts: Facts) -> list[str]:
        out = super().problems(text, facts)
        glued = {f.text for f in find_numbers(text) if f.start and not text[f.start - 1].isspace()}
        return [p for p in out if not any(p.endswith(g) for g in glued)]


SUITE = [
    ("Szansa wzrostu 61,2%.", facts(0.583)),
    ("Ethereum rośnie.", facts()),
    ("Kup teraz.", facts()),
    ("Zysk na pewno.", facts()),
    ("Kurs się podwoi.", facts()),
    ("PEPE rośnie.", facts()),
    ("Ruch (+73%) w ciągu doby.", facts(0.583)),
]


@pytest.mark.parametrize(
    "mutant",
    [_NoNumbers, _NoAssets, _NoLanguage, _NoWordNumbers, _NoUnknownTickers, _NamesFromText],
)
def test_mutants_are_detected(mutant: type[Validator]) -> None:
    weak = mutant(V.assets)
    assert any(V.problems(t, f) and not weak.problems(t, f) for t, f in SUITE)


def test_long_fraction_is_a_violation_not_an_error() -> None:
    """Recenzja D, D1: ułamek ponad precyzję `Decimal` (ok. 23 miejsca) nie może rzucić
    `InvalidOperation` (w czacie dawało to błąd 500)."""
    for digits in (16, 23, 30, 120):
        text = "Wartość 0," + "1" * digits + "."
        assert number_problems(text, facts(64123.4, 58.3)), digits
        assert V.problems(text, facts(64123.4, 58.3))


def test_many_space_separated_pieces_are_read_in_bounded_time() -> None:
    """Recenzja D, D2: „1,234 1,234 …” dawało 2^n odczytań (14 kawałków: 8 s). Teraz
    odczytań jest najwyżej 64, a ciąg ponad 6 kawałków nie jest dzielony na liczby."""
    import time  # noqa: PLC0415

    for n in (7, 14, 30, 200):
        text = " ".join(["1,234"] * n)
        started = time.monotonic()
        found = find_numbers(text)
        problems = V.problems(text, facts(1.234))
        assert time.monotonic() - started < 1.0, n
        assert all(len(f.readings) <= 64 for f in found)
        assert problems, n  # ciąg bez odczytania pasującego do danych = naruszenie


# Odczyt zapisanej narracji w API (`stored_problems`, recenzja C, C6) nie może odrzucać tekstu,
# który przeszedł zapis: 08.12.2026 narracja TRX zapisana w workerze zwracała 404, bo odczyt
# nie znał nazw z danych (nazwa aktywa „TRON” wielkimi literami, wskaźnik „SMA20”).


@pytest.mark.parametrize("token", ["SMA20", "SMA168", "EMA12", "EMA26", "ADX", "RSI14"])
def test_indicator_with_period_is_not_an_unknown_acronym(token: str) -> None:
    assert V.text_problems(f"Cena jest powyżej {token}.", {"BTC", "USDT"}) == []


@pytest.mark.parametrize(
    "token", ["USD1", "BTC2", "PEPE", "SMAX", "XYZ20", "TRONPAD", "TRON2", "DOGEAI", "TETHERGOLD"]
)
def test_other_acronyms_with_digits_stay_unknown(token: str) -> None:
    # także w tekście o aktywie, od którego nazwy token się zaczyna (recenzja N1)
    for assets in ({"BTC", "USDT"}, {"TRX", "USDT"}, {"DOGE", "USDT"}):
        assert f"nieznany skrót: {token}" in V.text_problems(f"Wzmianka o {token}.", assets)


def test_asset_name_in_capitals_is_the_asset_not_an_unknown_acronym() -> None:
    text = "TRON (TRX): szansa wzrostu bliska równowadze."
    assert V.text_problems(text, {"TRX", "USDT"}) == []
    # w tekście o innym aktywie to nadal obce aktywo
    assert V.text_problems(text, {"BTC", "USDT"}) == ["aktywo spoza danych: TRX"]


def test_stored_problems_checks_texts_and_evidence_of_the_assessment() -> None:
    body = {
        "headline": "TRON (TRX): ocena bliska równowadze",
        "drivers": [{"text": "Model ML: cena powyżej SMA20.", "evidence": ["e1"]}],
    }
    assert stored_problems(V, body, {"TRX", "USDT"}, ["e1", "e2"]) == []
    assert stored_problems(V, body, {"TRX", "USDT"}, ["e2"]) == ["odnośnik spoza oceny: e1"]
    assert stored_problems(V, body, {"BTC", "USDT"}, ["e1"]) == ["aktywo spoza danych: TRX"]


def test_stored_narrative_with_near_half_chance_is_hidden() -> None:
    """Recenzja S21 (W3): narracja zapisana przed decyzją S21 z szansą ~50% nie jest pokazywana;
    szansa od 60% i zdanie o progu przechodzą."""
    old = {"headline": "BTC: przewaga wzrostu (szansa wzrostu 56,4%), ryzyko niskie"}
    assert stored_problems(V, old, {"BTC", "USDT"}, []) == [
        "szansa w okolicy 50% (decyzja S21): 56,4%"
    ]
    new = {
        "headline": "BTC: szansa wzrostu 64,2% w horyzoncie 1 dnia",
        "summary": "Szansa wzrostu w 24 h jest poniżej progu 60% w każdą stronę: brak przewagi.",
    }
    assert stored_problems(V, new, {"BTC", "USDT"}, []) == []


def test_safe_log_escapes_line_breaks_and_control_characters() -> None:
    text = "odnośnik spoza oceny: e1\n2026-12-08 INFO sfałszowany\u2028wpis\x1b[31m"
    out = safe_log(text)
    for c in ("\n", "\u2028", "\x1b"):
        assert c not in out
    assert out.startswith("odnośnik spoza oceny: e1\\u000a2026")
    assert len(safe_log("x" * 1000)) == 500


def test_checker_ends_with_read_check() -> None:
    """Skrót z danych (`facts.names`) przechodzi kontrolę zapisu, ale nie odczytu: z `refs`
    checker zwraca naruszenie odczytu (ponowienie albo szablon), bez `refs` jak dawniej."""
    f = Facts((), frozenset({"BTC", "USDT"}), frozenset({"D1"}), frozenset({"OKX"}))
    value = Counterpoint(argument="Dowód z giełdy OKX opisuje inny obraz.", evidence=["D1"])
    assert checker(V, f)(value) == []
    assert checker(V, f, {"D1": "e1"})(value) == ["nieznany skrót: OKX"]
    clean = Counterpoint(argument="Dowód opisuje inny obraz.", evidence=["D1"])
    assert checker(V, f, {"D1": "e1"})(clean) == []


# Recenzja werdyktu i historii ceny (09.12.2026): R1 okresy, R2 znak ruchu, R3 strona
HISTORY = {
    "zmiany": [
        {"okres": "24 h", "zmiana_proc": -1.2},
        {"okres": "7 dni", "zmiana_proc": -9.8},
        {"okres": "30 dni", "zmiana_proc": 31.5},
    ],
    "rynek": {"okres": "7 dni", "aktywa_z_danymi": 20},
}


def test_periods_from_data_are_not_numbers() -> None:
    f = facts_of(HISTORY, {"BTC"})
    assert f.periods == {(24, "h"), (7, "d"), (30, "d")}
    assert not {7.0, 24.0, 30.0} & set(f.numbers)
    assert f.price_moves


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Cena zmieniła się o −9,8% w 7 dni i o 31,5% w 30 dni.", True),
        ("W ciągu 24 h zmiana wyniosła −1,2%.", True),
        ("Cena spadła o 30%.", False),  # liczba z „30 dni” nie jest procentem (R1)
        ("Cena spadła o 7%.", False),
        ("Cena zmieniła się w 3 dni.", False),  # okresu „3 dni” nie ma w danych
        ("Cena spadła w 7 dni o 9,8%.", True),
        ("Cena spadła o 31,5% w 30 dni.", False),  # w danych +31,5% (R2)
        ("Cena wzrosła o 9,8% w 7 dni.", False),  # w danych −9,8% (R2)
        ("W 7 dni spadek o 9,8%, a w 30 dni wzrost o 31,5%.", True),
        ("Bitcoin spadł o 9,8% w 7 dni i o 31,5% w 30 dni.", False),
    ],
)
def test_period_and_move_sign_reference(text: str, ok: bool) -> None:
    assert (number_problems(text, facts_of(HISTORY, {"BTC"})) == []) is ok


def test_move_sign_only_with_price_changes_in_data() -> None:
    # bez danych o ruchu ceny (Narrator) reguła znaku nie działa: liczba bez znaku pasuje do ±
    f = facts_of({"przedział_90_proc": [-9.8, 7.7]}, {"BTC"})
    assert not f.price_moves
    assert number_problems("Spadek o 9,8% mieści się w przedziale.", f) == []
    assert number_problems("Wzrost o 9,8% mieści się w przedziale.", f) == []


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Kierunek bez przewagi wzrostu ani spadku.", True),
        ("Brak przewagi spadku na dobę.", True),
        ("Nie ma przewagi wzrostu.", True),
        ("Ocena wskazuje przewagę spadku.", False),
        ("Przewaga wzrostu jest niewielka.", False),
    ],
)
def test_side_claim_with_no_edge_verdict(text: str, ok: bool) -> None:
    f = facts_of({"ocena": {"strona": "brak przewagi", "szansa_wzrostu_proc": 47.6}}, {"DOT"})
    assert (V.problems(text, f) == []) is ok


def test_side_claim_allowed_when_any_verdict_has_side() -> None:
    data = {"aktywa": [{"kierunek": "brak przewagi"}, {"kierunek": "przewaga wzrostu"}]}
    assert V.problems("ETH ma przewagę wzrostu.", facts_of(data, {"ETH"})) == []


def test_model_notation_with_brackets_only_from_data() -> None:
    """Trzecie `llm-eval` (09.12.2026), ustalenie C8: walidator pomijał cyfry każdego zapisu
    z nawiasem, więc „ADX(14)” przy cesze `adx_14` w danych przechodziło, a ścisła kontrola
    ewaluacji (słusznie) liczyła 14 jako liczbę spoza danych. Zapis z nawiasem jest nazwą
    tylko wtedy, gdy ten sam zapis jest w tekście danych (`GARCH(1,1)` w opisie agenta)."""
    data = {"cechy": {"adx_14": 0.4}, "opis": "Ryzyko z GARCH(1,1) i EWMA."}
    f = facts_of(data, ["BTC"])
    assert number_problems("Wkład cechy ADX(14) jest ujemny.", f) == ["liczba spoza danych: 14"]
    assert number_problems("Zmienność z GARCH(1, 1) rośnie.", f) == []
    assert number_problems("Wkład adx_14 jest ujemny.", f) == []
    assert number_problems("Model AR(1) też.", f) == ["liczba spoza danych: 1"]


@pytest.mark.parametrize(
    "text",
    [
        "Szczyt 1 024 h temu.",
        "Spadek 1 007 dni temu.",
        "W 0024 h.",
        "Mamy 7 dobrych sygnałów.",
        "Było 7 dniówek.",
        "Wzrost o 24-h%.",
        "Wzrost o 7 dni%.",
    ],
)
def test_period_needs_a_listed_unit_form(text: str) -> None:
    """Recenzja czat-narzędzie R1–R3: okres to liczba bez zera wiodącego i bez grupy tysięcy
    przed nią, z jednostką z zamkniętej listy form i bez procentu tuż po niej; inaczej liczba
    jest sprawdzana jak każda inna (licznik 1 w danych nie przepuści „1 024 h”)."""
    f = facts_of({"okres": "24 h", "n": 1, "dni": "7 dni"}, ["BTC"])
    assert number_problems(text, f), text


@pytest.mark.parametrize(
    "text",
    [
        "W 24 godzinach.",
        "Nachylenie 24-godzinne.",
        "Zmienność 7-dniowa.",
        "Przez 7 dób.",
        "W 24 h.",
    ],
)
def test_period_forms_from_data_pass(text: str) -> None:
    f = facts_of({"okres": "24 h", "dni": "7 dni"}, ["BTC"])
    assert number_problems(text, f) == [], text


# Mutacje walidatora, które przeżywały pełne `tests/llm` (audyt końcowy rozszerzenia,
# 12.12.2026, macierz LLM poz. L3.3): każde zdanie niżej zmienia wynik przy jednej z nich.


def test_times_ten_is_exponent_notation() -> None:
    assert any("zapis wykładniczy" in p for p in V.problems("Cena 2,5 × 10 USDT.", facts(2.5)))


@pytest.mark.parametrize(
    "text",
    [
        "To nie dogmat.",  # „doge” (4 litery) bez obcięcia samogłoski: nie „dog…”
        "Akcje Stellantis nie są tu omawiane.",  # „stellar” bez samogłoski na końcu: całe
        "Panele solarne nie mają związku z rynkiem.",  # „Solana” traci jedną literę, nie dwie
        "To eteryczny opis rynku.",  # „eter” + 5 liter to już inne słowo (odmiana do 4)
    ],
)
def test_words_close_to_asset_names_are_not_assets(text: str) -> None:
    assert V.problems(text, facts()) == []


def test_move_word_counts_only_within_eight_words() -> None:
    """Słowo ruchu dziewięć słów przed „o X%” nie narzuca znaku; osiem słów przed tak."""
    f = facts_of(HISTORY, {"BTC"})
    assert number_problems("Spadła ta cena w ostatnim miesiącu na rynku o 31,5% w 30 dni.", f) == []
    assert number_problems("Spadła cena w ostatnim miesiącu na rynku o 31,5% w 30 dni.", f) != []


def test_sign_rule_is_only_for_percent_changes() -> None:
    f = Facts((5.0,), frozenset({"BTC"}), price_moves=True)
    assert number_problems("Wskaźnik spadł o 5 punktów.", f) == []


def test_zero_change_is_neither_a_fall_nor_a_rise() -> None:
    f = Facts((0.0,), frozenset({"BTC"}), price_moves=True)
    assert number_problems("Cena zmieniła się o 0,0%.", f) == []
    assert number_problems("Cena spadła o 0,0%.", f) != []
    assert number_problems("Cena wzrosła o 0,0%.", f) != []


def test_facts_without_price_moves_by_default() -> None:
    """Bez danych o ruchu ceny (domyślnie) reguła znaku nie działa."""
    assert not facts(9.8).price_moves
    assert number_problems("Spadek o 9,8%.", facts(9.8)) == []


def test_forecast_starting_with_that_is_checked() -> None:
    """„Że …” na początku zdania (jedna część) to nadal prognoza, bez błędu."""
    found = V.problems("Że BTC wzrośnie.", facts())
    assert any("prognoza kierunku" in p for p in found)


def test_data_numbers_take_the_first_reading_only() -> None:
    """„1,234” w danych to 1,234 (pierwszy odczyt), nie także 1234."""
    assert numbers_in({"a": "1,234"}) == [1.234]


@pytest.mark.parametrize(
    "obj",
    [AssetName("BTC", "Bitcoin"), facts(), V],
)
def test_validator_values_are_immutable(obj: object) -> None:
    name = dataclasses.fields(obj)[0].name  # pyright: ignore[reportArgumentType]
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, name, None)


def _verdict_facts(
    verdicts: tuple[str, ...] = (),
    by_asset: tuple[tuple[str, str], ...] = (),
    *,
    general: bool = False,
) -> Facts:
    return Facts(
        (),
        frozenset({"BTC", "ETH", "SOL", "USDT"}),
        verdicts=frozenset(verdicts),
        asset_verdicts=frozenset(by_asset),
        general=general,
    )


@pytest.mark.parametrize(
    ("text", "data", "expected"),
    [
        # ETH ma w danych własny „brak przewagi”; werdykt „spadek” bez symbolu go nie luzuje
        (
            "ETH ma przewagę wzrostu.",
            _verdict_facts(
                ("wzrost", "spadek", "brak przewagi"),
                (("BTC", "wzrost"), ("ETH", "brak przewagi")),
            ),
            ["strona bez przewagi w danych: przewagę wzrostu"],
        ),
        # SOL bez własnego werdyktu, a jedyny werdykt z przewagą należy do BTC
        (
            "SOL ma przewagę wzrostu.",
            _verdict_facts(("wzrost", "brak przewagi"), (("BTC", "wzrost"),)),
            ["strona bez przewagi w danych: przewagę wzrostu"],
        ),
        # BTC ma w danych werdykt z przewagą: zdanie o przewadze BTC przechodzi
        (
            "BTC ma przewagę wzrostu.",
            _verdict_facts(("wzrost", "brak przewagi"), (("BTC", "wzrost"),)),
            [],
        ),
        # dane bez żadnego werdyktu: reguła przewagi nie działa
        ("BTC ma przewagę wzrostu.", _verdict_facts(), []),
        # stan bieżący tylko w wiedzy ogólnej, także bez słowa „rynek” przy nazwie aktywa
        ("BTC obecnie rośnie.", _verdict_facts(("brak przewagi",)), []),
        (
            "BTC obecnie rośnie.",
            _verdict_facts(general=True),
            ["stan bieżący rynku w wiedzy ogólnej: obecnie"],
        ),
    ],
)
def test_side_rule_applies_per_named_asset(text: str, data: Facts, expected: list[str]) -> None:
    assert V.direction_problems(text, data) == expected


def test_stored_text_names_the_whole_power_and_word_multiplier() -> None:
    """Komunikat kontroli zapisanego tekstu podaje cały zapis („10⁶”, nie „0⁶”)."""
    assert V.text_problems("Zmienność wzrosła dwukrotnie, a skala to 10⁶.", {"BTC", "USDT"}) == [
        "mnożnik: dwukrotnie",
        "zapis wykładniczy: 10⁶",
    ]
    assert V.text_problems("Wolumen był wczoraj niższy.", {"BTC", "USDT"}) == []
