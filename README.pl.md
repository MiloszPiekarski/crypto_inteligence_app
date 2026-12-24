# GoatCash

<p align="center">
  <img src="assets/goatcash-logo.png" alt="Logo GoatCash" width="280" />
</p>

[English version: README.md](README.md)

Otwarta platforma analityczna rynku kryptowalut: agenci analityczni, prognozy rozliczane
w Forecast Ledger, kalibracja i samouczenie z twardymi granicami, a w dalszych etapach
bot handlowy w trybach o rosnącej autonomii.

> **Status:** etapy **E0–E12** zakończone w ścieżce pracy; w ścieżce produktu (ADR-0013) zaliczone pełne bramki G6 (18.12.2026), G19a, G19b, G19c, G20a i G20b (24.12.2026), z pozostałych G4–G18 jeszcze żadna (ścieżka pracy: bramki G0–G3 i bramki pracy G4p, G5p, G6p, G7p, G8p, G9p, G11p i G12p zaliczone, bramki rozszerzenia G6p2, G8p2, G12p2 i G12p3 zaliczone, G10p zaliczona na `0ce6e41` i ⚠️ na obecnym `main` (niżej);
> E10 (poza częścią z rozszerzenia 07.12.2026), E10a i E11a odłożone do ścieżki produktu:
> konta i narzędzia; repozytorium, CI i sekrety; architektura, model danych i kontrakty;
> infrastruktura staging odtwarzalna od zera, z kopiami i alertami; dane rynkowe: świece 1 h
> z OKX i Bybit dla 20 par od 2023-01-01, kontrola jakości, detektor luk i cena
> referencyjna, pobierane co godzinę na staging; point-in-time feature store: 19 cech
> `fs-1p` w Polars za `MarketView(as_of)`, sprawdzonych z TA-Lib i niezależną
> implementacją, bez zaglądania w przyszłość na 1000 losowych chwil i z przeliczeniem
> identycznym bit w bit; API v1 tylko do odczytu: aktywa, świece ceny referencyjnej 1 h,
> 4 h i 1 d, przegląd rynku, błędy RFC 9457, nagłówki bezpieczeństwa i CORS, cache w Valkey
> unieważniany po `candle.closed`, zgodne z OpenAPI w Schemathesis; agenci analityczni:
> Trend (regresja logistyczna), Ryzyko i zmienność (własne GARCH(1,1) i EWMA), Reżim (własny
> HMM z 5 stanami), Historyczny (k najbliższych sąsiadów) i dwa punkty odniesienia, z dowodami
> `Evidence` v1 na staging, Forecast Ledger z zapisem prognozy przed faktem i metrykami
> (Brier, log-loss, pinball, pokrycie, ECE), kalibracja walk-forward na danych staging
> 2024–2026 z uczciwym raportem: żaden agent nie bije punktów odniesienia w kierunku 24 h; model LightGBM (kalibrowany kierunek
> 24 h i siedem kwantyli zwrotu z korektą conformal) trenowany walk-forward z purgingiem
> i przerwą embargo, ze strażnikiem wycieku i artefaktem bez pickle przypinanym SHA-256,
> oceniony na zamkniętych 6 miesiącach danych staging: brak przewagi w kierunku (Brier 0,2497 =
> punkt odniesienia), pokrycie q10–q90 82,8%; moduł fuzji łączący agentów (regresja
> logistyczna na ich prognozach z kalibracją izotoniczną, walk-forward, z regułą awaryjną:
> żaden agent nie bije częstości wzrostów, więc ocena łączna jest równa tej częstości),
> niezgoda agentów, kwantyle oceny z korektą conformal (pokrycie q05–q95 89,9%), ocena ryzyka
> z reguł YAML (jakość danych, reżim paniki, progi VaR i niezgody) oraz komunikaty
> ostrzegawcze i podpowiedzi z szablonów bez LLM, wyłącznie opisowe i zawsze z informacją, że
> to nie jest porada inwestycyjna; oceny zapisywane co godzinę na staging ze zdarzeniem
> `assessment.updated` i udostępniane przez `/v1/assets/{id}/assessment` i przegląd rynku;
> silnik backtestu zdarzeniowy na `MarketView(as_of)` (decyzja na zamknięciu świecy, wykonanie
> na otwarciu następnej, SL przed TP) z 3 strategiami (kup i trzymaj, przecięcie EMA ze stałym
> SL/TP, próg oceny łącznej), kosztami (prowizja i poślizg) i metrykami (CAGR, Sharpe, Sortino,
> maks. obsunięcie, trafność, profit factor, ekspozycja), zgodny z niezależnym przeliczeniem,
> bez dostępu do przyszłych danych, udostępniany przez `POST /v1/backtests` z limitami). Etapy od E4 są realizowane w **ścieżce pracy inżynierskiej**
> (zakres okrojony, bramki pracy `G<nr>p`), a pełny produkt (roadmapa E0–E18) po obronie
> pracy (ADR-0008). Projekt interfejsu (E12a): persony, 4 zadania kluczowe, mini design
> system z tokenami dostępnymi przy daltonizmie, makiety z Figma Free każdego widoku
> i stanu w `docs/praca/gui/`. Panel wyników (E12b) pod `https://app.goatcash.app` (staging):
> przegląd rynku, strona aktywa (wykres ceny ze wskaźnikami z API, karty agentów, ryzyko
> z powodami, stożek scenariuszy 24 h), laboratorium (backtest) i strona metod (kalibracja,
> Brier w czasie, porównanie z punktami odniesienia), po polsku, z informacją „to nie jest
> porada inwestycyjna” na każdym widoku; sprawdzony testami Vitest, Playwright (4 zadania
> kluczowe i backtest), axe oraz kontrolą banera i języka. Test z 3 osobami przeniesiony do
> ścieżki produktu (decyzja właściciela 05.12.2026). Etapy 1–9 z tabeli „Kolejność prac”
> są zakończone; 07.12–10.12.2026 trwało **rozszerzenie ścieżki pracy** o AI na pokaz i logowanie
> (ADR-0008 „Zmiany”, ADR-0009): SHAP „Dlaczego?”, logowanie Google, Narrator i Adwokat
> diabła, czat „Zapytaj rynek”, generator strategii (bramki G8p2, G6p2, G10p, G12p2). SHAP
> „Dlaczego?”, logowanie Google z kontem i nowe widoki panelu są gotowe (G8p2, G6p2 i G12p2
> zaliczone 07.12.2026); od 08.12.2026 wdrożenie na staging ma włączone logowanie Google
> i funkcje AI na modelu (`docs/runbooks/logowanie-i-ai-staging.md`). Od 07.12.2026
> panel jest kinową sceną „Grań” (ADR-0010, etap E12d, bramka G12p3 zaliczona): te same
> adresy, dane tylko z API, zapas bez WebGL, ograniczony ruch i układ na telefon; G12p,
> G12p2 i G6p2 przechodzą ponownie na nowych trasach. G10p
> (Narrator, Adwokat diabła, czat i generator strategii) zaliczona 08.12.2026 dowodem
> mieszanym: nagrane odpowiedzi w CI i jedna ewaluacja na prawdziwym modelu (koszt 0,55 USD,
> `docs/gates/G10p.md`), ponownie 11.12.2026 na `0ce6e41`; po generatorze v4 (`5d3b425`,
> `llm-eval` 48814822908) ⚠️: czat 90,4% < 95% na zbiorze 60 pytań i jedno naruszenie
> w szkicu generatora (poprawka ADR-0009 (44)); kolejny przebieg po decyzji właściciela. Kolejność prac: **ścieżka pracy zakończona** (wszystkie wiersze ✅, wiersze 12–13 z ⚠️ jak wyżej);
> reszta roadmapy w ścieżce produktu. Od 16.12.2026 obowiązuje **ścieżka produktu** (ADR-0013):
> pełne bramki G4–G18, rozmowy 02–11 według `docs/produkt/koordynacja.md`, co zostało do zrobienia:
> `docs/produkt/inwentaryzacja.md`; wersja opisana w pracy inżynierskiej: `4564d2e`. Każdy etap kończy się
> bramką jakości sprawdzaną automatycznie. Bieżący stan: `docs/stan-pracy.md`.

> **Ścieżka sygnałów (od 13.12.2026, ADR-0011):** aplikacja ma dawać konkretny plan
> transakcji dla każdej waluty (kup / sprzedaj, wejście, stop, cele, kiedy zamknąć, ile)
> i wykresy przyszłości ceny, ale tylko przy skalibrowanej pewności ≥ 60% i dodatnim wyniku
> po kosztach; inaczej „Brak sygnału”. Etap E19 (bramki G19a–G19c), kolejność w roadmapie
> (sekcja „Ścieżka sygnałów”), wyniki eksperymentu przewagi: `docs/praca/raport-sygnaly.md`.

## Struktura

```
apps/web/              Next.js (frontend)
services/platform/     pakiet Python `goatcash` (api, worker, ingest, scheduler)
services/executor/     executor bota (osobny obraz, osobne sekrety)
packages/contracts/    OpenAPI, JSON Schema zdarzeń, kontrakt Evidence, klient TS
ml/                    trening i notatniki (bez danych)
prompts/               prompty LLM z wersjami
infra/terraform/       Oracle, Cloudflare (od E3)
infra/ansible/         konfiguracja serwerów (od E3)
infra/compose/         Docker Compose dla dev, staging, prod (od E3)
infra/secrets/         pliki *.enc.yaml zaszyfrowane SOPS + age
docs/adr/              decyzje architektoniczne (ADR-0001…0006)
docs/architektura/     model zagrożeń (STRIDE) i diagramy C4
docs/wymagania.yaml    wymagania funkcjonalne i niefunkcjonalne
docs/gates/            raporty bramek jakości
tests/e2e/             Playwright (od E12)
.github/workflows/     CI/CD
```

## Start (macOS)

Wymagane narzędzia sprawdza `make doctor` (bramka G0). Potem:

```bash
make install     # uv sync + pnpm install + hooki pre-commit
make lint        # ruff + Biome
make typecheck   # pyright (strict) + tsc
make imports     # granice modułów (import-linter)
make test        # pytest z pokryciem + vitest
make gate G=1    # testy automatyczne bramki (G=1, G=2, ...), raport w reports/gates/
```

Kontrakty i baza (bramka G2; migracje wymagają włączonego Docker Desktop):

```bash
make db-migration-test   # Alembic upgrade/downgrade na Postgresie 17 + TimescaleDB
make event-schemas-test  # JSON Schema zdarzeń: poprawne przykłady przechodzą, błędne nie
make evidence-test       # kontrakt Evidence v1
make openapi-lint        # OpenAPI zgodne z aplikacją, Spectral, klient TS aktualny
make openapi             # regeneracja OpenAPI i klienta TS po zmianie API
make requirements-check  # każde wymaganie ma ID, etap, bramkę i mierzalny próg
```

Infrastruktura staging (bramka G3; testy z Dockerem wymagają Docker Desktop):

```bash
make tools                 # Terraform, tflint, trivy, sops (przypięte wersje, sumy SHA-256)
make iac-lint              # Terraform, trivy, polityka sieci OCI, ansible-lint
make compose-staging-test  # stos staging: wdrożenie, test dymny, rollback, odtworzenie bazy
make backup-restore-test   # pgBackRest: kopia, odtworzenie, PITR, sumy wszystkich tabel
./scripts/g3_rebuild.sh    # odtworzenie staging od zera (klucze chmury, raport < 30 min)
```

Na prawdziwej infrastrukturze działają workflow GitHub Actions: `deploy-staging` (każdy
commit na `main`), `ansible-staging`, `backup-now`, `restore-test` i `external-scan`
(co tydzień), `alert-drill`. Runbooki: `docs/runbooks/`.

## Bezpieczeństwo

W repozytorium jest tylko to, co mogłoby trafić na pierwszą stronę gazety. Sekrety są
zaszyfrowane SOPS albo trzymane poza repo; pięć warstw ochrony opisuje `SECURITY.md`.
Podatności zgłaszaj prywatnie (patrz `SECURITY.md`).

## Licencja

[GNU AGPL-3.0](LICENSE): kto udostępnia zmodyfikowaną wersję jako usługę sieciową,
musi udostępnić jej kod źródłowy.
