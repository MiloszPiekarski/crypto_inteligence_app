"""Testy kontroli panelu (E12b, bramka G12p): język tekstów, zgodność atrapy z OpenAPI,
źródło typów klienta i raport testu z 3 osobami. Każda kontrola ma mutacje: zepsute dane
muszą dać błąd, inaczej kontrola niczego nie pilnuje."""

from __future__ import annotations

import json
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import user_test_report as utr
import web_fixtures_check as wfc
import web_text_check as wtc
import web_types_check as wty

ROOT = Path(__file__).resolve().parents[2]
SPEC: dict[str, Any] = json.loads(wfc.SPEC.read_text("utf-8"))
FIXTURES = ROOT / "apps" / "web" / "e2e" / "fixtures"


# --- język tekstów ---------------------------------------------------------------------


def _texts(tmp_path: Path, **override: str) -> Path:
    for name in wtc.REQUIRED:
        (tmp_path / f"{name}.txt").write_text(
            "Przegląd rynku\nRośnie 6 z 20 par.\nStan na 05.12.2026, 11:00 UTC\n", "utf-8"
        )
    for name, text in override.items():
        (tmp_path / f"{name.replace('_', '-')}.txt").write_text(text, "utf-8")
    return tmp_path


def test_text_check_passes_on_descriptive_text(tmp_path: Path) -> None:
    assert wtc.check(_texts(tmp_path)) == []


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Kup teraz, zanim cena wzrośnie.", "słowo decyzyjne: kup"),
        ("Warto sprzedać część pozycji.", "słowo"),
        ("Cena rośnie!", "wykrzyknik"),
        ("Trzymaj pozycję do jutra.", "słowo decyzyjne: trzymaj"),
        ("Rynek zamknięty na dziś.", "słowo decyzyjne: zamknięty"),
    ],
)
def test_mutation_text_with_advice_fails(tmp_path: Path, line: str, expected: str) -> None:
    errors = wtc.check(_texts(tmp_path, metody=f"Opis metod\n{line}\nKoniec opisu.\n"))
    assert any(expected in e for e in errors), errors


def test_allowed_phrases_are_exact() -> None:
    assert wtc.line_problems("Zwrot całkowity (kup i trzymaj: −54,0%)") == []
    assert wtc.line_problems("Model oceniany na zbiorze zamkniętym z 6 miesięcy.") == []
    assert wtc.line_problems("kup i sprzedaj") != []
    assert wtc.line_problems("kup albo trzymaj") != []


def test_mutation_missing_or_empty_view_text_fails(tmp_path: Path) -> None:
    texts = _texts(tmp_path)
    (texts / "z2-aktywo.txt").unlink()
    (texts / "stan-404.txt").write_text("Nie ma takiej strony\n", "utf-8")
    errors = wtc.check(texts)
    assert any(e.startswith("z2-aktywo: brak tekstu") for e in errors)
    assert any(e.startswith("stan-404: za mało tekstu") for e in errors)


# --- atrapa API względem OpenAPI ----------------------------------------------------------


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))


def test_real_fixtures_match_openapi() -> None:
    assert wfc.response_errors(SPEC, "getMarketOverview", 200, _fixture("overview")) == []
    assert wfc.response_errors(SPEC, "getAssessment", 200, _fixture("assessment-BTC")) == []
    assert wfc.response_errors(SPEC, "runBacktest", 200, _fixture("backtest-ema")) == []
    assert wfc.response_errors(SPEC, "listIndicators", 200, _fixture("indicators-BTC-1h")) == []
    problem = {"type": "about:blank", "title": "Brak oceny", "status": 404, "detail": "x"}
    assert wfc.response_errors(SPEC, "getAssessment", 404, problem) == []


def test_mutation_fixture_with_wrong_field_fails() -> None:
    assessment = _fixture("assessment-BTC")
    assessment["p_up"] = "0.52"
    assert wfc.response_errors(SPEC, "getAssessment", 200, assessment) != []
    overview = _fixture("overview")
    del overview["items"][0]["dq_status"]
    assert wfc.response_errors(SPEC, "getMarketOverview", 200, overview) != []
    metrics = _fixture("metrics-trend")
    metrics["brier_by_day"][0]["day"] = "wczoraj"
    assert wfc.response_errors(SPEC, "getAgentMetrics", 200, metrics) != []


def test_mutation_undescribed_status_or_operation_fails() -> None:
    assert "nie jest opisany" in wfc.response_errors(SPEC, "listAgents", 503, {})[0]
    assert "brak operacji" in wfc.response_errors(SPEC, "nieMaTakiej", 200, {})[0]


_INDICATORS = ("ema_20", "ema_50", "bb_middle", "bb_upper", "bb_lower", "rsi_14")
_LONGEST_WINDOW = 50  # EMA 50


@pytest.mark.parametrize("symbol", ["BTC", "ETH"])
@pytest.mark.parametrize("timeframe", ["1h", "4h", "1d"])
def test_indicator_fixtures_are_consistent_with_candles(symbol: str, timeframe: str) -> None:
    """Wskaźniki w atrapie to zapis prawdziwej odpowiedzi API, nie wyliczenie z samych świec
    atrapy (lekcja E12b: dane doliczone lokalnie z 200 świec miały puste i nieustalone EMA,
    a deklarowały rozgrzewkę 500): punkty mają godziny świec atrapy, a przy rozgrzewce
    dłuższej niż najdłuższe okno żadna wartość nie jest pusta."""
    candles = {c["ts"] for c in _fixture(f"candles-{symbol}-{timeframe}")["items"]}
    data = _fixture(f"indicators-{symbol}-{timeframe}")
    items = data["items"]
    assert items
    assert {p["ts"] for p in items} <= candles
    assert [p["ts"] for p in items] == sorted((p["ts"] for p in items), reverse=True)
    assert data["warmup"] >= _LONGEST_WINDOW
    for point in items:
        for name in _INDICATORS:
            assert point[name] is not None, (point["ts"], name)
        assert point["bb_lower"] <= point["bb_middle"] <= point["bb_upper"]
        assert 0 <= point["rsi_14"] <= 100


def test_calls_cover_every_operation_used_by_panel() -> None:
    used = {c[0] for c in wfc.calls()}
    assert used == set(wfc.operations(SPEC)) - {"getHealth"}


# --- typy klienta ---------------------------------------------------------------------------


def _web_copy(tmp_path: Path) -> Path:
    web = tmp_path / "web"
    for name in wty.SOURCE_DIRS:
        shutil.copytree(wty.WEB / name, web / name)
    return web


def test_types_check_passes_on_repo() -> None:
    assert wty.check(wty.WEB) == []


def test_mutation_handwritten_type_fails(tmp_path: Path) -> None:
    web = _web_copy(tmp_path)
    types = web / "lib" / "typy.ts"
    types.write_text(types.read_text("utf-8") + "export type Reczny = { p_up: number };\n", "utf-8")
    assert any("Reczny nie pochodzi z OpenAPI" in e for e in wty.check(web))


def test_mutation_any_type_fails(tmp_path: Path) -> None:
    web = _web_copy(tmp_path)
    types = web / "lib" / "typy.ts"
    types.write_text(
        types.read_text("utf-8").replace('S["Assessment"];', "any;", 1),
        "utf-8",
    )
    assert any("Assessment nie pochodzi z OpenAPI" in e for e in wty.check(web))


def test_mutation_direct_fetch_fails(tmp_path: Path) -> None:
    web = _web_copy(tmp_path)
    (web / "components" / "Bokiem.tsx").write_text(
        'export const x = () => fetch("https://api.goatcash.app/v1/assets");\n', "utf-8"
    )
    assert any("Bokiem.tsx: wywołanie sieciowe" in e for e in wty.check(web))


def test_mutation_missing_expect_error_fails(tmp_path: Path) -> None:
    web = _web_copy(tmp_path)
    control = web / "lib" / "typy.kontrola.ts"
    control.write_text(control.read_text("utf-8").replace("@ts-expect-error", "uwaga", 2), "utf-8")
    assert any("asercji @ts-expect-error" in e for e in wty.check(web))


# --- raport testu z 3 osobami ---------------------------------------------------------------

# Dane do testu kontroli (nie są wynikami testu z użytkownikami): odpowiedzi SUS z przykładu
# liczonego ręcznie: nieparzyste 4,4,4,4,4 → 5·3 = 15; parzyste 2,2,2,2,2 → 5·3 = 15;
# (15 + 15)·2,5 = 75.
_SUS_75 = [4, 2, 4, 2, 4, 2, 4, 2, 4, 2]


def _report(sus_u1: str = "75", mean: str = "75,0", outcome: str = "wykonane") -> str:
    tasks = "\n".join(
        f"| {u} | {z} | {outcome if (u, z) == ('U1', 'Z1') else 'wykonane'} | 90 | bez uwag |"
        for u in utr.PARTICIPANTS
        for z in utr.TASKS
    )
    answers = " | ".join(str(a) for a in _SUS_75)
    return f"""# Raport

Status: przeprowadzono

## Uczestnicy

| Uczestnik | Data sesji | Doświadczenie | Urządzenie |
| --- | --- | --- | --- |
| U1 | 10.12.2026 | brak | laptop, Chrome |
| U2 | 10.12.2026 | podstawowe | laptop, Chrome |
| U3 | 11.12.2026 | zaawansowane | laptop, Edge |

## Zadania

| Uczestnik | Zadanie | Wynik | Czas (s) | Uwagi |
| --- | --- | --- | --- | --- |
{tasks}

## SUS

| Uczestnik | P1 | P2 | P3 | P4 | P5 | P6 | P7 | P8 | P9 | P10 | Wynik SUS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| U1 | {answers} | {sus_u1} |
| U2 | {answers} | 75 |
| U3 | {answers} | 75 |

Średni wynik SUS: {mean}

## Obserwacje

- Przykładowa obserwacja o długości ponad dwudziestu znaków.

## Wnioski i zmiany

- Przykładowy wniosek o długości ponad dwudziestu znaków.
"""


def test_sus_score_reference_values() -> None:
    assert utr.sus_score(_SUS_75) == Decimal("75.0")
    assert utr.sus_score([5, 1] * 5) == Decimal("100.0")
    assert utr.sus_score([1, 5] * 5) == Decimal("0.0")
    assert utr.sus_score([3] * 10) == Decimal("50.0")
    # Brooke (1996), przykład z opisu skali: 5·2,5… liczony ręcznie:
    # nieparzyste 5,4,2,4,5 → 4+3+1+3+4 = 15; parzyste 1,2,4,1,3 → 4+3+1+4+2 = 14; 29·2,5 = 72,5
    assert utr.sus_score([5, 1, 4, 2, 2, 4, 4, 1, 5, 3]) == Decimal("72.5")
    with pytest.raises(ValueError, match="1–5"):
        utr.sus_score([0] * 10)
    with pytest.raises(ValueError, match="10 odpowiedzi"):
        utr.sus_score([3] * 9)


def test_complete_report_passes() -> None:
    assert utr.check(_report()) == []


def test_template_in_repo_fails_until_filled() -> None:
    text = utr.REPORT.read_text("utf-8")
    if "Status: przeprowadzono" in text:
        pytest.skip("raport wypełniony danymi z sesji")
    errors = utr.check(text)
    assert any("status" in e for e in errors)
    assert any(utr.PLACEHOLDER in e for e in errors)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("Status: przeprowadzono", "Status: NIE PRZEPROWADZONO", "status"),
        ("Status: przeprowadzono", "Status: przeprowadzono częściowo", "status"),
        ("bez uwag", utr.PLACEHOLDER, utr.PLACEHOLDER),
        ("| U3 | 11.12.2026 | zaawansowane | laptop, Edge |\n", "", "uczestnicy"),
        ("| U2 | Z3 | wykonane | 90 | bez uwag |\n", "", "U2 Z3: brak wiersza"),
        ("| U1 | 10.12.2026 |", "| U1 | grudzień |", "data sesji"),
        ("- Przykładowa obserwacja", "Przykładowa obserwacja", "Obserwacje"),
        ("| U2 | 4 | 2 |", "| U2 | 6 | 2 |", "1–5"),
    ],
)
def test_mutation_incomplete_report_fails(old: str, new: str, expected: str) -> None:
    report = _report()
    assert old in report
    errors = utr.check(report.replace(old, new, 1))
    assert any(expected in e for e in errors), errors


def test_mutation_wrong_sus_arithmetic_fails() -> None:
    assert any("SUS U1: wynik 80" in e for e in utr.check(_report(sus_u1="80")))
    assert any("średni wynik SUS" in e for e in utr.check(_report(mean="80,0")))
    assert any("wynik spoza listy" in e for e in utr.check(_report(outcome="prawie")))
