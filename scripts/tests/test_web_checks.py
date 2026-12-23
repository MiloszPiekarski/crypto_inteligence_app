"""Testy kontroli panelu (E12b, bramka G12p): język tekstów, zgodność atrapy z OpenAPI,
źródło typów klienta i raport testu z 3 osobami. Każda kontrola ma mutacje: zepsute dane
muszą dać błąd, inaczej kontrola niczego nie pilnuje."""

from __future__ import annotations

import json
import re
import shutil
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import user_test_report as utr
import web_ai_mockups_check as wam
import web_fixtures_check as wfc
import web_text_check as wtc
import web_types_check as wty

from goatcash.users.api import CONSENTS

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
        ("Spadek\u200b ceny.", "znak niewidoczny"),
        ("\u0421padek ceny.", "litery spoza alfabetu"),
        ("Kup\u0301 teraz.", "litery spoza alfabetu"),
    ],
)
def test_mutation_text_failing_integrity_fails(tmp_path: Path, line: str, expected: str) -> None:
    errors = wtc.check(_texts(tmp_path, metody=f"Opis metod\n{line}\nKoniec opisu.\n"))
    assert any(expected in e for e in errors), errors


@pytest.mark.parametrize(
    "line",
    [
        "Kup teraz, zanim cena wzrośnie.",
        "Sprzedaj ETH, ustaw stop 2980.",
        "Cena rośnie!",
        "Zamknij pozycję najpóźniej jutro o 14:00.",
    ],
)
def test_decision_words_allowed_after_adr_0011(tmp_path: Path, line: str) -> None:
    """ADR-0011 (decyzja S12): plan transakcji na stronie używa słów decyzyjnych."""
    assert wtc.check(_texts(tmp_path, metody=f"Opis metod\n{line}\nKoniec opisu.\n")) == []


def test_control_text_checked_for_integrity() -> None:
    mark = wtc.CONTROL_MARK
    assert wtc.line_problems(mark + "Kup BTC") == []
    assert wtc.line_problems(mark + "Szukaj") == []
    assert wtc.line_problems(mark + "Ku\u200bp") != []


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


def test_real_fixtures_satisfy_invariants() -> None:
    for name in ("assessment-BTC", "evidence-BTC", "overview", "indicators-BTC-1h"):
        assert wfc.invariant_errors(name, _fixture(name)) == [], name


def test_mutation_fixture_invariants_fail() -> None:
    """Audyt E12b, F5: q05 > q50 przechodziło kontrolę samego schematu."""
    assessment = _fixture("assessment-BTC")
    assessment["quantiles"]["q05"] = assessment["quantiles"]["q50"] + 0.01
    assert any("kwantyle nie rosną" in e for e in wfc.invariant_errors("a", assessment))
    evidence = _fixture("evidence-BTC")
    evidence["items"][0]["p_up"] = 1.2
    assert any("p_up poza" in e for e in wfc.invariant_errors("e", evidence))
    ind = _fixture("indicators-BTC-1h")
    p = ind["items"][0]
    p["bb_lower"], p["bb_upper"] = p["bb_upper"], p["bb_lower"]
    assert any("wstęgi Bollingera" in e for e in wfc.invariant_errors("i", ind))


def _problem(status: int, title: str, detail: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"type": "about:blank", "title": title, "status": status}
    return body if detail is None else {**body, "detail": detail}


def test_api_problems_are_accepted() -> None:
    src = wfc._api_source()  # pyright: ignore[reportPrivateUsage]
    for status, detail in (
        (404, None),
        (404, "Brak aktualnej oceny tego aktywa dla horyzontu."),
        (404, "Nie ma aktywa o tym identyfikatorze."),
        (503, "Dane rynkowe są chwilowo niedostępne."),
        (422, "end: najpóźniej ostatnia pełna godzina (2026-12-06T10:00:00+00:00)."),
        (422, "timeframe: dozwolone wartości: '1h', '4h' albo '1d'"),
        (422, "limit: wartość co najmniej 1; cursor: tekst najwyżej 200 znaków"),
        (503, "Trwają już 2 backtesty; ponowna próba możliwa za 10 s."),
    ):
        problem = _problem(status, wfc.TITLES[status], detail)
        assert wfc.problem_errors(status, problem, src) == [], detail


def test_mutation_problem_unlike_api_fails() -> None:
    """Drugi audyt E12b, U2: atrapa miała własne tytuły i treści błędów („Brak oceny”)."""
    src = wfc._api_source()  # pyright: ignore[reportPrivateUsage]
    own_title = _problem(404, "Brak oceny", "Brak aktualnej oceny tego aktywa dla horyzontu.")
    assert "tytuł" in wfc.problem_errors(404, own_title, src)[0]
    own_detail = _problem(404, "Nie znaleziono", "Dla tego aktywa nie ma jeszcze oceny łącznej.")
    assert "nie ma w API" in wfc.problem_errors(404, own_detail, src)[0]
    english = _problem(422, "Niepoprawne parametry zapytania", "limit: Input should be >= 1")
    assert wfc.problem_errors(422, english, src) != []
    own_503 = _problem(503, "Usługa chwilowo niedostępna", "Baza danych nie odpowiada.")
    assert wfc.problem_errors(503, own_503, src) != []


def test_mutation_stale_assessment_with_200_fails() -> None:
    """Drugi audyt E12b, U2: API nie zwraca oceny starszej niż 2 h, atrapa ją zwracała."""
    assessment = _fixture("assessment-BTC")
    as_of = datetime.fromisoformat(assessment["as_of"])
    assert wfc.freshness_errors("getAssessment", assessment, as_of + timedelta(hours=2)) == []
    late = as_of + timedelta(hours=2, seconds=1)
    assert "starsza niż 2 h" in wfc.freshness_errors("getAssessment", assessment, late)[0]
    overview = _fixture("overview")
    stamps = [i["assessment"]["as_of"] for i in overview["items"] if i["assessment"]]
    newest = max(datetime.fromisoformat(t) for t in stamps)
    oldest = min(datetime.fromisoformat(t) for t in stamps)
    assert wfc.freshness_errors("getMarketOverview", overview, oldest + timedelta(hours=2)) == []
    assert wfc.freshness_errors("getMarketOverview", overview, newest + timedelta(hours=3))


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


# Operacje API, których panel nie wywołuje: obserwowane aktywa i zapisane strategie mają API
# (G6p2), ale widoki są w ścieżce produktu (ADR-0008 „Zmiany” 07.12.2026, zakres E12c).
NOT_YET_IN_PANEL = {
    "putWatchlist",
    "createStrategy",
    "getStrategy",
    "putStrategy",
    "deleteStrategy",
    # pełny DSL E11 (rozmowa 06): eksport CSV i szablony; ekrany w Laboratorium robi rozmowa 07
    "exportBacktestCsv",
    "listStrategyTemplates",
    # E13 (rozmowa 08): API alertów przed widokiem Alerty w panelu (PR 3 rozmowy 08,
    # `claude/E13-widok-alerty`); wypisanie z e-maili woła klient poczty (RFC 8058)
    "listAlertRules",
    "createAlertRule",
    "patchAlertRule",
    "deleteAlertRule",
    "listAlertChannels",
    "createAlertChannel",
    "enableAlertChannel",
    "deleteAlertChannel",
    "createTelegramLinkCode",
    "getAlertSettings",
    "putAlertSettings",
    "getAlertInbox",
    "markAlertsRead",
    "checkUnsubscribe",
    "unsubscribe",
    # E18 (rozmowa 11): strona tokenu Solana w osobnym PR (docs/produkt/stan/11.md)
    "getOnchainToken",
}


def test_calls_cover_every_operation_used_by_panel() -> None:
    used = {c[0] for c in (*wfc.calls(), *wfc.account_calls())}
    assert used == set(wfc.operations(SPEC)) - {"getHealth"} - NOT_YET_IN_PANEL
    assert not used & NOT_YET_IN_PANEL  # operacja w panelu: usuń ją z NOT_YET_IN_PANEL


def test_mock_consent_versions_match_api() -> None:
    """Wersje tekstów zgód w atrapie i w kontroli atrapy jak w API (`CONSENTS`): inaczej
    testy panelu sprawdzałyby 409 na innej wersji niż ta, którą zna API."""
    mock = wfc.MOCK.read_text("utf-8")
    found = re.search(r"const WERSJE_ZGOD = (\{[^}]*\});", mock)
    assert found is not None
    versions = json.loads(re.sub(r"(\w+):", r'"\1":', found.group(1)))
    assert versions == CONSENTS
    assert set(CONSENTS.values()) == {wfc.CONSENT_VERSION}


# --- typy klienta ---------------------------------------------------------------------------


def _web_copy(tmp_path: Path) -> Path:
    web = tmp_path / "web"
    for name in (*wty.SOURCE_DIRS, "e2e", "test"):
        shutil.copytree(wty.WEB / name, web / name, ignore=shutil.ignore_patterns(".out"))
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


def test_mutation_intersection_with_schema_fails(tmp_path: Path) -> None:
    """Audyt E12b, T1b: typ ręczny „doklejony” do typu z OpenAPI nie jest aliasem."""
    web = _web_copy(tmp_path)
    types = web / "lib" / "typy.ts"
    types.write_text(
        types.read_text("utf-8") + 'export type Reczny = { p_up: number } & Partial<S["Asset"]>;\n',
        "utf-8",
    )
    assert any("Reczny nie pochodzi z OpenAPI" in e for e in wty.check(web))


def test_mutation_handwritten_api_type_in_component_fails(tmp_path: Path) -> None:
    """Audyt E12b, T2: typ odpowiedzi API napisany ręcznie poza `typy.ts`."""
    web = _web_copy(tmp_path)
    (web / "components" / "Reczna.tsx").write_text(
        "type Assessment = { p_up: number; as_of: string };\nexport const x = 1;\n", "utf-8"
    )
    errors = wty.check(web)
    assert any("Reczna.tsx: własny typ o nazwie schematu OpenAPI: Assessment" in e for e in errors)
    assert any(
        "Reczna.tsx: ręcznie napisane pole odpowiedzi API: p_up: number" in e for e in errors
    )
    (web / "components" / "Reczna.tsx").write_text(
        "type Ocena = {\n  p_up: number;\n};\nexport const x = 1;\n", "utf-8"
    )
    assert any("ręcznie napisane pole" in e for e in wty.check(web))


@pytest.mark.parametrize(
    "code",
    [
        "export const f = (o: unknown) => (o as any).p_up;",
        "export function g(x: any) { return x; }",
        "export const l: any[] = [];",
    ],
)
def test_mutation_any_anywhere_fails(tmp_path: Path, code: str) -> None:
    """Audyt E12b, T3b: `as any` przechodził tsc i biome."""
    web = _web_copy(tmp_path)
    (web / "lib" / "obejscie.ts").write_text(code + "\n", "utf-8")
    assert any("obejscie.ts: typ `any`" in e for e in wty.check(web))


def test_expressions_with_snake_case_are_not_handwritten_types(tmp_path: Path) -> None:
    web = _web_copy(tmp_path)
    (web / "lib" / "wyrazenia.ts").write_text(
        'import type { Assessment } from "@/lib/typy";\n'
        "export const f = (a: Assessment | null) =>\n"
        "  a ? a.as_of\n    : null;\n",
        "utf-8",
    )
    assert not any("wyrazenia.ts: ręcznie" in e for e in wty.check(web))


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


_DZIS = date(2026, 12, 31)


def _report(sus_u1: str = "75", mean: str = "75,0", outcome: str = "wykonane") -> str:
    tasks = "\n".join(
        f"| {u} | {z} | {outcome if (u, z) == ('U1', 'Z1') else 'wykonane'} | 90 | bez uwag |"
        for u in utr.PARTICIPANTS
        for z in utr.TASKS
    )
    answers = " | ".join(str(a) for a in _SUS_75)
    return f"""# Raport

Status: przeprowadzono

## Przebieg

- Wersja panelu (commit na `main` wdrożony na staging w dniu testu): 6b6291f
- Adres: https://app.goatcash.app
- Oświadczenie: dane w tabelach pochodzą z sesji, które przeprowadził Jan Przykładowy
  (imię i nazwisko moderatora) w dniach podanych w tabeli „Uczestnicy”.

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
    assert utr.check(_report(), today=_DZIS) == []


def test_template_text_outside_fields_has_no_placeholder() -> None:
    """Audyt E12b, R0: „DO UZUPEŁNIENIA” w opisie zasad blokowało poprawnie wypełniony raport."""
    text = utr.REPORT.read_text("utf-8")
    intro = text.split("## Przebieg", 1)[0]
    assert utr.PLACEHOLDER.lower() not in intro.lower()


def test_template_in_repo_fails_until_filled() -> None:
    text = utr.REPORT.read_text("utf-8")
    if "Status: przeprowadzono" in text:
        pytest.skip("raport wypełniony danymi z sesji")
    errors = utr.check(text, today=_DZIS)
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
        # audyt E12b, nr 8
        ("## Przebieg", "## Notatki", "oświadczenia"),
        ("przeprowadził Jan Przykładowy", "przeprowadził ktoś", "moderatora"),
        (": 6b6291f", ": później", "wersji panelu"),
        ("bez uwag", "do uzupełnienia", utr.PLACEHOLDER),
        ("| U1 | 10.12.2026 |", "| U1 | 31.02.2026 |", "nieistniejąca data"),
        ("| U1 | 10.12.2026 |", "| U1 | 01.01.2020 |", "spoza okresu"),
        ("| U1 | 10.12.2026 |", "| U1 | 01.01.2027 |", "spoza okresu"),
        ("| U1 | Z1 | wykonane | 90 |", "| U1 | Z1 | wykonane | 1 |", "od 5 do 600"),
    ],
)
def test_mutation_incomplete_report_fails(old: str, new: str, expected: str) -> None:
    report = _report()
    assert old in report
    errors = utr.check(report.replace(old, new, 1), today=_DZIS)
    assert any(expected in e for e in errors), errors


def test_mutation_wrong_sus_arithmetic_fails() -> None:
    def errors(report: str) -> list[str]:
        return utr.check(report, today=_DZIS)

    assert any("SUS U1: wynik 80" in e for e in errors(_report(sus_u1="80")))
    assert any("średni wynik SUS" in e for e in errors(_report(mean="80,0")))
    assert any("wynik spoza listy" in e for e in errors(_report(outcome="prawie")))


# --- makiety widoków AI (G12p2) ----------------------------------------------------------


def test_ai_mockups_table_lists_every_state_in_committed_readme() -> None:
    files = wam.listed((wam.AI / "README.md").read_text("utf-8"))
    assert len(files) >= wam.MIN_STATES
    assert wam.main() == 0


@pytest.mark.parametrize(
    "row",
    [
        "| Czat | zalogowany | `czat-zalogowany.png` |",
        "| Czat          | zalogowany      | `czat-zalogowany.png`           |",
    ],
)
def test_ai_mockups_table_accepts_prettier_padding(row: str) -> None:
    assert wam.listed(row) == ["czat-zalogowany.png"]


def test_ai_mockups_table_ignores_png_outside_table_cell() -> None:
    assert wam.listed("Plik `czat-zalogowany.png` w tekście.") == []
