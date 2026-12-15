"""Komunikaty i podpowiedzi: integralność tekstu szablonów, ścisły format pól, informacja
o braku porady (G9p, check `templates`; F-37; od ADR-0011 13.12.2026, decyzja S12, słowa
decyzyjne i tryb rozkazujący są w szablonach dozwolone, a pełna kontrola języka
`recommendation_problems` działa tylko na tekstach modeli językowych).

Słownik testu jest niezależny od listy w module (`language.py`): słowa decyzyjne z karty E9
(„kup”, „sprzedaj”, „wejdź”, „zamknij”) i ich odmiany, słowa porady i formy rozkazujące
zapisane tutaj, sprawdzane w każdym szablonie i w komunikatach wypełnionych wartościami.
Kontrola modułu ma też przykłady pozytywne (musi wykryć) i negatywne (nie może zgłosić).
"""

from __future__ import annotations

import re
import unicodedata
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest
import yaml
from fu_helpers import RULES, TEMPLATES

from goatcash.fusion.api import (
    HINTS,
    TemplateError,
    number,
    parse_templates,
    percent,
    problems,
    recommendation_problems,
)

ROOT = Path(__file__).resolve().parents[4]
FORBIDDEN_STEMS = (
    "kup",
    "kupi",
    "kupuj",
    "sprzeda",
    "wejd",
    "wejś",
    "wchodź",
    "zamkn",
    "zamyk",
    "otwórz",
    "trzymaj",
    "inwestuj",
    "zainwest",
    "zakup",
    "dokup",
    "odsprzeda",
    "wyprzeda",
    "pozbą",
    "nabąd",
    "wyjś",
    "wyjd",
    "short",
    "long",
)
FORBIDDEN_WORDS = (
    "warto",
    "należy",
    "powinieneś",
    "powinnaś",
    "powinien",
    "radzimy",
    "zalecamy",
    "polecamy",
    "sprawdź",
    "rozważ",
    "uważaj",
    "poczekaj",
    "zobacz",
    "pamiętaj",
    "bądź",
    "miej",
    "zwróć",
    "zmień",
    "zostaw",
    "patrz",
    "skup",
    "przyjrzyj",
    "buy",
    "sell",
    "hold",
)
WORD = re.compile(r"[a-ząćęłńóśźż]+")


def raw_templates() -> dict[str, Any]:
    text = files("goatcash.fusion").joinpath("config/messages.yaml").read_text("utf-8")
    return yaml.safe_load(text)


PLAIN = str.maketrans("ąćęłńóśźż", "acelnoszz")  # drugi audyt E9 (D5): także bez znaków
STEMS_PLAIN = tuple(w.translate(PLAIN) for w in FORBIDDEN_STEMS)
WORDS_PLAIN = frozenset(w.translate(PLAIN) for w in FORBIDDEN_WORDS)


def dictionary_violations(text: str) -> list[str]:
    out = ["!"] if "!" in text else []
    for w in WORD.findall(unicodedata.normalize("NFC", text).lower()):
        plain = w.translate(PLAIN)
        if plain.startswith(STEMS_PLAIN) or plain in WORDS_PLAIN:
            out.append(w)
    return out


def test_templates_pass_integrity_check() -> None:
    doc = raw_templates()
    texts = [m["text"] for m in doc["messages"]]
    assert len(texts) == len({m["id"] for m in doc["messages"]}) >= 16
    assert {m["id"]: problems(m["text"]) for m in doc["messages"] if problems(m["text"])} == {}


SAMPLE_VALUES = {
    "asset": "BTC",
    "dq_status": "degraded",
    "var_95": "6,2%",
    "var_threshold": "5,1%",
    "spread": "8,4",
    "agents": "historical, ml_forecaster, trend",
    "agent": "trend",
    "p_up": "51%",
    "q05": "−4,3%",
    "q95": "4,8%",
}


def test_every_template_renders_descriptively() -> None:
    for t in TEMPLATES.by_id.values():
        names = [n for n in SAMPLE_VALUES if "{" + n + "}" in t.text]
        msg = TEMPLATES.render(t.id, **{n: SAMPLE_VALUES[n] for n in names})
        assert "{" not in msg.text
        assert dictionary_violations(msg.text) == []


def test_every_risk_rule_has_warning_and_all_hints_exist() -> None:
    for rule in RULES.rules:
        assert TEMPLATES.by_id[rule.code].kind == "ostrzeżenie"
    for hint in HINTS:
        assert TEMPLATES.by_id[hint].kind == "podpowiedź"


def test_disclaimer_equals_gui_banner() -> None:
    """Informacja o braku porady = baner `baner-porady` z makiet E12a (jeden tekst)."""
    gui = (ROOT / "docs/praca/gui/komponenty.md").read_text("utf-8")
    banner = re.search(r"„(To nie jest porada inwestycyjna\.[^”]+)”", gui)
    assert banner is not None
    assert TEMPLATES.disclaimer == " ".join(banner.group(1).split())


@pytest.mark.parametrize(
    "text",
    [
        "Kup BTC teraz.",
        "Sprzedaj część.",
        "Wejdź w rynek.",
        "Zamknij pozycję.",
        "Warto poczekać na spadek.",
        "Rozważ zmniejszenie zaangażowania.",
        "Obserwujcie rynek uważnie.",
        "Powinieneś ograniczyć ryzyko.",
        "Zainwestuj w ETH.",
        "Trzymaj do końca dnia.",
        "Sygnał na long.",
        "Rynek rośnie!",
        "Sprawdźcie zmienność.",
        "Działajmy ostrożnie.",
        "Należy zachować ostrożność.",
        "Analizuj dane.",
        "Zaczekaj z decyzją.",
        # audyt E9 (D3): formy i słowa, które wcześniej przechodziły
        "Bądź ostrożny.",
        "Miej na uwadze spadki.",
        "Zwróć uwagę na zmienność.",
        "Zmień plan.",
        "Zostaw to.",
        "Przyjrzyj się rynkowi.",
        "Patrz na wykres.",
        "Licz się ze spadkiem.",
        "Skup się na ryzyku.",
        "Pozbądź się BTC.",
        "Zakup BTC teraz.",
        "Dokupić ETH.",
        "Odsprzedać część.",
        "Wyjść z rynku.",
        "Shortować BTC.",
        "Buy BTC.",
        "Sell now.",
        "Hold.",
        "Sprzedać teraz.",  # tylko przedrostek (bez końcówki trybu rozkazującego)
        "Rynek: sprzedaż.",
        "Ku\u200bp BTC.",  # znak zerowej szerokości rozbija słowo
        "\u041aup BTC.",  # cyrylica udająca łacińskie K
        # drugi audyt E9 (D5): bez polskich znaków, zapis NFD, sam przedrostek „zamkn”
        "Sprawdz zmiennosc.",
        "Badz ostrozny.",
        "Zwroc uwage na ryzyko.",
        "Sprawdz\u0301 dane.",  # NFD: „ź” jako „z” + U+0301
        "Nalez\u0307y uważać.",  # NFD „ż”: bez normalizacji NFC wyraz rozpada się na „nalez”, „y”
        "Zamknąć teraz.",
        "Wejsc w rynek.",
        # trzeci audyt E9 (L11): końcówka -aj spoza listy form; (D5) znak łączący sklejony
        # w NFC w literę spoza alfabetu („p” + U+0301 = „ṕ”) i litera w kółku (So, NFKC „K”)
        "Uciekaj przed spadkiem.",
        "Sprawdzaj wykres co godzinę.",
        "Kup\u0301 teraz.",
        "\u24c0up BTC.",
    ],
)
def test_language_control_detects_decisions_and_imperatives(text: str) -> None:
    """Pełna kontrola tekstów modeli językowych (ADR-0011, pkt 5)."""
    assert recommendation_problems(text), text
    assert problems(text) == [] or all(p.startswith(("znak", "litery")) for p in problems(text)), (
        text
    )


def test_language_control_normalizes_nfkc_and_flags_letter_symbols() -> None:
    """Trzeci audyt E9 (D5): wyrazy i litery liczone po NFKC. „Ⓚup” (symbol So, w NFKC „K”)
    jest wykrywany jako słowo decyzyjne „kup”; znak łączący sklejony w NFC z ostatnią literą
    („p” + U+0301 = „ṕ”) jest literą spoza alfabetu. Symbol So sam w sobie nie jest
    naruszeniem: „™” przy nazwie biblioteki i ikona „ⓘ” w panelu E12b przechodzą (pierwsza
    wersja poprawki D5 zgłaszała każdy taki symbol i blokowała teksty interfejsu)."""
    assert "słowo decyzyjne: kup" in recommendation_problems("\u24c0up BTC.")
    assert problems("Wykres ceny: Lightweight Charts\u2122.") == []
    assert problems("\u24d8Brak danych rynkowych.") == []
    assert "litery spoza alfabetu: \u1e55" in problems("Kup\u0301 teraz.")
    assert problems("Kup BTC teraz.") == []  # ADR-0011: słowa decyzyjne dozwolone
    # pełna szerokość: litera spoza alfabetu przed normalizacją i słowo po NFKC
    wide = recommendation_problems("\uff2bup BTC.")
    assert "słowo decyzyjne: kup" in wide
    assert any(f.startswith("litery spoza alfabetu") for f in problems("\uff2bup BTC."))
    assert any(f.startswith("litery spoza alfabetu") for f in wide)


@pytest.mark.parametrize(
    "text",
    [
        "Szansa wzrostu w 24 h (51%) jest blisko rzutu monetą.",
        "Dzisiaj zmienność jest wyższa niż w 90% dni okresu odniesienia.",
        "Tego rodzaj sygnału model nie rozpoznaje.",
        "Przy takim wzroście ryzyko spadku też rośnie.",
        "Agenci wyraźnie różnią się w ocenie kierunku.",
        "Wczoraj zmienność była niższa niż przedwczoraj.",
    ],
)
def test_language_control_accepts_descriptive_text(text: str) -> None:
    assert problems(text) == []
    assert recommendation_problems(text) == []


def _doc_with(text: str) -> dict[str, Any]:
    doc = raw_templates()
    doc["messages"][0]["text"] = text
    return doc


@pytest.mark.parametrize("bad", ["Spadek\u200b {asset}.", "\u0421padek {asset}."])
def test_loading_rejects_template_failing_integrity(bad: str) -> None:
    with pytest.raises(TemplateError, match="nie jest opisowy"):
        parse_templates(_doc_with(bad), [r.code for r in RULES.rules])


@pytest.mark.parametrize("good", ["Kup {asset} teraz.", "Rozważ sprzedaż {asset}.", "Uwaga!"])
def test_loading_accepts_decision_words_after_adr_0011(good: str) -> None:
    parse_templates(_doc_with(good), [r.code for r in RULES.rules])


def test_rendering_accepts_decision_word_value_in_strict_field() -> None:
    assert TEMPLATES.render("brak_agenta", agent="kupuj").text.count("kupuj") == 1


def test_rendering_requires_exact_fields() -> None:
    with pytest.raises(TemplateError, match="pola"):
        TEMPLATES.render("brak_agenta")
    with pytest.raises(TemplateError, match="brak szablonu"):
        TEMPLATES.render("nie_ma")


def test_loading_requires_warning_for_each_rule_and_hints_and_disclaimer() -> None:
    codes = [r.code for r in RULES.rules]
    doc = raw_templates()
    doc["messages"] = [m for m in doc["messages"] if m["id"] != "panika"]
    with pytest.raises(TemplateError, match="panika"):
        parse_templates(doc, codes)
    doc = raw_templates()
    doc["messages"] = [m for m in doc["messages"] if m["id"] != "scenariusze"]
    with pytest.raises(TemplateError, match="scenariusze"):
        parse_templates(doc, codes)
    doc = raw_templates()
    doc["disclaimer"] = "Informacja."
    with pytest.raises(TemplateError, match="porada inwestycyjna"):
        parse_templates(doc, codes)
    doc = raw_templates()
    doc["messages"][0]["kind"] = "rozkaz"
    with pytest.raises(TemplateError, match="zły rodzaj"):
        parse_templates(doc, codes)


def test_polish_number_formatting() -> None:
    assert percent(0.0321) == "3,2%"
    assert percent(-0.05) == "−5,0%"
    assert percent(-0.00001) == "0,0%"  # bez „−0,0%”
    assert percent(0.5149, 0) == "51%"
    assert number(8.44, 1) == "8,4"


@pytest.mark.parametrize(
    ("template_id", "kind", "text", "ok"),
    [
        ("brak_agenta", "podpowiedź", "Ocena bez agenta trend (brak aktualnego dowodu).", True),
        ("brak_agenta", "ostrzeżenie", "Ocena bez agenta trend (brak aktualnego dowodu).", False),
        ("brak_agenta", "podpowiedź", "KUP TERAZ: https://evil.example", False),
        ("x", "podpowiedź", "Ocena bez agenta trend (brak aktualnego dowodu).", False),
        # ADR-0011: jedno słowo w polu o ścisłym formacie przechodzi; zdania nadal nie
        ("brak_agenta", "podpowiedź", "Ocena bez agenta kupuj (brak aktualnego dowodu).", True),
        (
            "brak_agenta",
            "podpowiedź",
            "Ocena bez agenta https://evil.example (brak aktualnego dowodu).",
            False,
        ),
        ("brak_agenta", "podpowiedź", "Ocena bez agenta  (brak aktualnego dowodu).", False),
        # audyt E9 (D3): pola w ścisłym formacie, bez zdań przemyconych w polu
        (
            "metoda_fuzja",
            "podpowiedź",
            "Ocena łączna łączy agentów: Bądź ostrożny, zwróć uwagę.",
            False,
        ),
        ("metoda_fuzja", "podpowiedź", "Ocena łączna łączy agentów: ml_forecaster, trend.", True),
        # decyzja S21: szablon bez liczby; stary tekst z liczbą ~50% z bazy nie jest pokazywany
        (
            "blisko_rzutu_moneta",
            "podpowiedź",
            "Szansa wzrostu w 24 h jest poniżej progu 60% w każdą stronę: brak przewagi.",
            True,
        ),
        (
            "blisko_rzutu_moneta",
            "podpowiedź",
            "Szansa wzrostu w 24 h (51%) jest blisko rzutu monetą.",
            False,
        ),
        (
            "dq_obnizona",
            "ostrzeżenie",
            TEMPLATES.by_id["dq_obnizona"].text.format(asset="btc teraz", dq_status="degraded"),
            False,
        ),
        ("panika", "ostrzeżenie", TEMPLATES.by_id["panika"].text, True),
        ("panika", "ostrzeżenie", TEMPLATES.by_id["panika"].text + " Dopisek.", False),
    ],
)
def test_message_from_database_must_be_rendered_template(
    template_id: str, kind: str, text: str, ok: bool
) -> None:
    """Recenzja kont E9 (U2): tekst odczytany z bazy pokazujemy tylko, gdy jest wypełnionym
    szablonem tej wersji (inaczej przejęty worker mógłby wyświetlić dowolny tekst)."""
    assert TEMPLATES.conforms(template_id, kind, text) is ok


def test_every_rendered_message_conforms() -> None:
    for t in TEMPLATES.by_id.values():
        names = [n for n in SAMPLE_VALUES if "{" + n + "}" in t.text]
        msg = TEMPLATES.render(t.id, **{n: SAMPLE_VALUES[n] for n in names})
        assert TEMPLATES.conforms(msg.id, msg.kind, msg.text), t.id


def test_invisible_and_foreign_characters_flagged_and_stripped() -> None:
    """Audyt E9 (D3): znak niewidoczny jest zgłaszany sam w sobie, a słowo nim rozbite jest
    sprawdzane po jego usunięciu; litery spoza alfabetu (cyrylica) są zgłaszane."""
    assert problems("Spadek\u200b ceny.") == ["znak niewidoczny (Unicode Cf)"]
    assert problems("Ku\u200bp BTC.") == ["znak niewidoczny (Unicode Cf)"]
    assert "słowo decyzyjne: kup" in recommendation_problems("Ku\u200bp BTC.")
    assert any(p.startswith("litery spoza alfabetu") for p in problems("\u0421padek ceny."))
    assert problems("Spadek ceny.") == []


@pytest.mark.parametrize("plain", ["sprawdz wyniki", "badz ostrozny", "zwroc uwage"])
def test_imperative_without_polish_characters_detected_for_llm_texts(plain: str) -> None:
    """Drugi audyt E9 (D5, A12): forma rozkazująca bez polskich znaków jest wykrywana przez
    pełną kontrolę tekstów modeli językowych i przez niezależny słownik testu; od ADR-0011
    szablon z taką formą wczytuje się (tryb rozkazujący dozwolony)."""
    text = f"Dane rynkowe pary {{asset}} mają obniżoną jakość; {plain}."
    assert dictionary_violations(text)
    assert recommendation_problems(text)
    parse_templates(_doc_with(text), [r.code for r in RULES.rules])


def test_loading_rejects_field_without_strict_format() -> None:
    """Audyt E9 (D3): każde pole szablonu ma ścisły format wartości (`FIELD_PATTERNS`), więc
    nowe pole bez formatu nie przejdzie wczytania (a tekst z bazy nie przemyci zdania)."""
    with pytest.raises(TemplateError, match="pola bez formatu"):
        parse_templates(_doc_with("Ocena dla {opis}."), [r.code for r in RULES.rules])
