# Bramka pracy G7p (E7, ścieżka pracy inżynierskiej): raport

- **Status:** ZALICZONA 1.12.2026 (dowód `mixed`: [`G7p.passed.json`](G7p.passed.json),
  sprawdzany przez `gate-guard`). Zamyka zakres pracy E7; reszta E7 (pełna bramka G7):
  ⏸ ścieżka produktu.
- **Kryteria (`testy.md`, sekcja 3a, wiersz G7p; ADR-0008):** każdy z 4 agentów ma testy
  właściwości na danych syntetycznych (trend wzrostowy → `p_up` > 0,5, skok zmienności →
  szersze kwantyle i zmiana reżimu, analogie tylko sprzed `as_of`); 100% dowodów zgodnych
  z `Evidence` v1; agent w replay na danych obciętych do t = dowód z pełnych danych; Ledger
  zgodny z 200 ręcznie przeliczonymi prognozami do 1e-12; raport Brier i ECE względem punktów
  odniesienia (agent z ECE > 0,05 oznaczony jako eksperymentalny). Wymagania F-12, F-13
  (`work_target` w `docs/wymagania.yaml`).
- **Definicja automatu:** [`gates/G7p.yaml`](../../gates/G7p.yaml) (7 sprawdzeń, raport, blok
  `evidence` z `agents-report.yml`), uruchomienie `make gate G=7p`. Od PR #168 job „8 bramka
  G7p” jest w macierzy joba `gate` i w `ci-ok` (ochrona przed regresją), jak G1–G6p.

## Dowód (G7p.passed.json)

Typ `mixed` (decyzja właściciela 1.12.2026, decyzja 1 w karcie E7), zapisany
`scripts/gate_pass.py 7p --run 46767040977 --workflow agents-report=46767124918` (dowód
odświeżony po #170, bo zmieniły się testy bramki; pierwszy dowód: CI 46722721673
i `agents-report.yml` 46726507020 na `274eb2e`, ten sam wynik):

| Część   | Przebieg                                                        | Commit    | Wynik                                                                                                                                                                                             |
| ------- | --------------------------------------------------------------- | --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CI      | `ci.yml` 46767040977 (push na `main`, po scaleniu #170)         | `dcf373b` | job „8 bramka G7p (ubuntu-latest)” zielony: 8 PASS, 0 FAIL (macOS: 7 PASS, 1 SKIP bazy); G7p w `ci-ok`                                                                                            |
| staging | `agents-report.yml` 46767124918 (`workflow_dispatch` na `main`) | `dcf373b` | zielony: 127 668 dowodów, wszystkie zwalidowane schematem Evidence v1, 6/6 agentów, 0 nieudanych dopasowań; `params.json` i `walkforward.json` z przebiegu **identyczne** z plikami w repo (#168) |

Kalibracja, z której pochodzą parametry w repo: `agents-report.yml` 46665816860 na `7a639b1`
(1.12.2026, przed #168); przebieg dowodu na scalonym kodzie, z tą samą granicą danych
(1.12.2026 00:00 UTC), dał tę samą treść parametrów i raportu (skrót raportu
`0210f86158fcc195…`), czyli kalibracja jest odtwarzalna na danych staging.

## Wyniki sprawdzeń (CI)

| Sprawdzenie (`G7p.yaml`) | Co pokazuje                                                                                                                                                                                                                                                                                                                         |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `properties`             | Trend: `p_up` > 0,5 w idealnym trendzie wzrostowym, < 0,5 w spadkowym (Hypothesis); Ryzyko: skok zmienności → szersze kwantyle; Reżim: skok → zmiana reżimu, etykiety stabilne po ponownym dopasowaniu; Historyczny: analogie sprzed `as_of` (także na pełnym panelu), kierunek trendu ≥ 80% scenariuszy, szersze kwantyle          |
| `contract`               | każdy dowód zgodny z modelem i schematem `Evidence` v1, `evidence.published` v2 zgodne ze schematem, rejestr YAML ze skrótami hiperparametrów, moduły agentów bez dostępu do danych poza `MarketView`, kopia schematu w pakiecie = plik kontraktu                                                                                   |
| `point-in-time`          | 6 agentów, 200 chwil (połowa na pełnej godzinie): dowód z danych obciętych do t = dowód z pełnych danych; dane z przyszłości nie zmieniają dowodu; mutacje (panel nieobcięty, analogia z nieznanym wynikiem) wykryte                                                                                                                |
| `reference`              | GARCH(1,1) i EWMA = `arch` (rekurencja, estymacja, prognoza 24 h); filtr HMM = ręczny forward i filtr Hamiltona (`statsmodels`); regresja = Logit (`statsmodels`) i ręczny Newton; kNN = `sklearn` KDTree i pętla; liczby w dowodach = wzór przeliczony niezależnie                                                                 |
| `ledger`                 | 200 prognoz referencyjnych (z przypadkami brzegowymi) = ręczne przeliczenie do 1e-12 (Brier, log-loss, pinball, pokrycie, ECE), sumy = `sklearn`; zapis po końcu horyzontu odrzucony; ta sama treść idempotentna, inna = błąd (F-13)                                                                                                |
| `walk-forward`           | kalibracja i raport na cenie z kaset E4; parametry foldu tylko z danych znanych na jego początku (mutacja „dopasowanie na pełnej historii” wykryta); odtwarzalność; spójność plików kalibracji z `agents/config/`                                                                                                                   |
| `database`               | Postgres z Timescale, konto `goatcash_worker` z jawnymi uprawnieniami (#155): dowód z bazy = dowód w pamięci bit w bit, outbox w tej samej transakcji, idempotencja, Evaluator = Ledger w pamięci, odrzucenie zdarzeń zaległych i z przyszłości, pierwsze przeliczenie cech; skrypt konta bez eskalacji (macOS: SKIP, brak Dockera) |

**Testy mutacyjne** (weryfikacja przed domknięciem, 1.12.2026): 34 mutacje kontroli
(kontrakt dowodu, zapis przed faktem, wzory metryk, agenci, GARCH, HMM, kNN, panel, kalibracja,
worker) — 33 wykryte na kodzie z `main`; mutacja „analogia kończąca się po `as_of`” przeżyła,
bo warunek czasu był drugą warstwą ochrony (panel obcięty do `as_of` i tak dawał `NaN`).
Dodany test `find_analogs` na pełnym panelu: 34/34 w tym zestawie, co nie znaczy pełnego
pokrycia. Niezależny audyt E7 (osobny agent bez kontekstu budowy, 1.12.2026) zrobił własne
41 mutacji: 35 wykrytych, 6 przeżyło (mnożniki Ryzyka: z o wyniku nieznanym w T i zwrot
z 23 h; prognoza EWMA; częstość wzrostów w stanie HMM; zmienne Trendu; reguła `_compressed`
w skrypcie konta api). PR poprawek audytu #170 dodał testy, które je
wykrywają (6/6, sprawdzone mutacją). Mutacje skryptów kont bazy: PR #165 i #170.

Krótka niezależna recenzja reguły `_compressed` (osobny agent, 1.12.2026, zgoda właściciela):
W1 w skrypcie konta workera/ingest reguła danych kompresji pomijała ograniczenie do kolumn
(UPDATE na całej `X_compressed` przechodził, choć lista daje UPDATE tylko na kolumnie);
W2 stara reguła `_compressed_hypertable_%` dopuszczała SELECT/INSERT/UPDATE bez wiązania
z tabelą z listy i nie miała testu; D1 komentarz przeceniał ochronę; D2 brak przypadków
testowych (rodzic o nazwie z listy spoza `public`, chunk w innym schemacie niż
`X_compressed`, ograniczenie kolumn, chunk tabeli spoza listy, stara nazwa) i dwie mutacje
przeżywały. Poprawione w tym samym PR: reguła sprawdza prawo i kolumnę funkcją listy
(`writer_allowed`), stara reguła usunięta z obu skryptów (obraz CI nazywa dane kompresji
`X_compressed`; test `test_hypertable_chunks_and_compression_do_not_abort` na Timescale),
komentarze złagodzone, przypadki (a)–(e) dodane w testach obu kont. Mutacje recenzji
(bez `public`, bez wiązania schematu, stary JOIN bez kolumn, przywrócona stara reguła, lista
pominięta) w obu skryptach: 8/8 wykrytych.

## Raport kalibracji walk-forward na danych staging (przebieg 46665816860)

Dane do 2026-12-01T00:00:00Z, 20 par (cena referencyjna E4), skrót danych
`7c52bf09733fd2ce…`; chwile oceny 2024-01-02 … 2026-11-30 (1064 dni, o 00:00 UTC, prognozy
24 h bez nakładania), rozgrzewka 365 dni, 12 foldów co 91 dni. Pełny raport:
[`agents/config/walkforward.json`](../../services/platform/src/goatcash/agents/config/walkforward.json)
(skrót raportu `0210f86158fcc195…`), parametry produkcyjne:
[`agents/config/params.json`](../../services/platform/src/goatcash/agents/config/params.json).

| Agent         | N      | Brier  | log-loss | ECE    | pinball | pokrycie 90% | pokrycie 50% | Status                           |
| ------------- | ------ | ------ | -------- | ------ | ------- | ------------ | ------------ | -------------------------------- |
| trend         | 21 277 | 0,2504 | 0,6940   | 0,0206 | –       | –            | –            | skalibrowany                     |
| regime        | 21 279 | 0,2500 | 0,6931   | 0,0171 | –       | –            | –            | skalibrowany                     |
| historical    | 21 273 | 0,2570 | 0,7083   | 0,0654 | 0,01011 | 0,840        | 0,453        | **eksperymentalny** (ECE > 0,05) |
| risk          | 21 279 | –      | –        | –      | 0,00983 | 0,891        | 0,482        | – (tylko kwantyle)               |
| baseline_50   | 21 280 | 0,2500 | 0,6931   | 0,0175 | –       | –            | –            | punkt odniesienia                |
| baseline_freq | 21 280 | 0,2500 | 0,6931   | 0,0202 | –       | –            | –            | punkt odniesienia                |

Brier punktów odniesienia na tych samych chwilach: 0,2500 dla każdego agenta z `p_up`.

**Ocena (uczciwie, decyzja 3):** żaden agent nie przewiduje kierunku ceny w 24 h lepiej od
rzutu monetą: Trend nieznacznie gorzej (0,2504), Reżim na remis (0,2500), Historyczny wyraźnie
gorzej (0,2570) i za pewnie (ECE 0,065; za wąskie przedziały: 84% i 45% pokrycia zamiast 90%
i 50%). Zgodnie z kryterium wynik jest raportowany niezależnie od znaku, Historyczny jest
oznaczony jako eksperymentalny (`/v1/agents`: `experimental`), a o wadze agentów gorszych od
punktu odniesienia decyduje fuzja (E9, wiersz „Porównanie z punktami odniesienia” w karcie
E7). Agent Ryzyko ma skalibrowane przedziały: pokrycie 89,1% (cel 90%) i 48,2% (cel 50%),
w reżimach 87,3–90,5% (interpretacja 3: mnożniki z historii zamiast rozkładu normalnego).
Per reżim (raport): Brier Trendu 0,2490–0,2514, Historycznego 0,2562–0,2579; najsłabiej
`trend_down` (ECE Trendu 0,045).

**Trend na prawdziwych danych działa przeciwnie do trendu** (ustalenie audytu E7, sprawdzone
osobnym pomiarem). Regresja dopasowana na danych staging ma ujemne współczynniki przy odległości
od EMA 20 i nachyleniu EMA 50 (−0,063 i −0,039 na zmiennych standaryzowanych, ADX z kierunkiem
+0,003; `params.json`, sekcja `trend`): po wzrostach 24 h częściej przychodził spadek (powrót
do średniej), więc model obniża `p_up` w trendzie wzrostowym. Pomiar na 60 idealnych trendach
syntetycznych (generator testu właściwości): wzrostowe `p_up` 0,351–0,442 (0 z 30 powyżej 0,5),
spadkowe 0,552–0,634 (30 z 30). Kryterium G7p (decyzja 3) jest spełnione dosłownie, bo
właściwość jest sprawdzana na agencie skalibrowanym na historii syntetycznej; agent
produkcyjny tej właściwości nie ma. Status zostaje `active` (decyzja właściciela po audycie
1.12.2026: reguła „eksperymentalny” to ECE > 0,05, a Trend ma 0,021); nazwa „Trend” opisuje
wejścia, nie kierunek prognozy. Wniosek dla E9 i E12b: fuzja i interfejs nie mogą traktować
`p_up` Trendu jako „potwierdzenia trendu”; o wadze decyduje Brier względem punktów odniesienia
(0,2504 przy 0,2500, czyli bez przewagi).

## Decyzje i interpretacje właściciela

Decyzje 1–10 z 1.12.2026: karta E7 w `roadmapa.md`. Interpretacje kryterium zatwierdzone
przez właściciela przy PR #161 („Zatwierdzam 1–3”, 1.12.2026):

1. **Przypisanie właściwości do agentów:** Trend (trend → `p_up`), Ryzyko (szersze kwantyle),
   Reżim (zmiana reżimu, stabilne etykiety), Historyczny (analogie sprzed `as_of`, szersze
   kwantyle) jako właściwości uniwersalne; kierunek trendu u Historycznego statystycznie:
   ≥ 80% z 40 scenariuszy (pomiar 93–97%), bo kNN nie ma tej własności „zawsze”.
2. **„Trend wzrostowy” = idealny trend** z tabeli testów E7: ruch dryfu w 24 h ≥ 1,6
   odchylenia szumu z 24 h (przy słabszym dryfie ścieżka losowa potrafi się odwrócić, a wtedy
   wskaźniki słusznie pokazują inny kierunek).
3. **Mnożniki kwantyli agenta Ryzyko z historii** (kwantyle z = r24 / σ24, przy < 200
   prognozach rozkład normalny); wynik pokrycia w raporcie wyżej.

## Zgody właściciela i szacunki (zapis w repo, audyt E7: P4)

- **Pełne przeliczenie cech na staging (decyzja 9):** szacunek przed „tak” (opis PR #165,
  1.12.2026, NIESPRAWDZONE na Timescale): 20 par × ok. 34 tys. godzin × 19 cech ≈ 12,9 mln
  wierszy, ok. 2,7 GB przed kompresją (pomiar lokalny 211 B na wiersz z indeksami, Postgres 16
  bez Timescale), ok. 0,3–0,5 GB po kompresji Timescale (chunki starsze niż 90 dni); przyrost
  kopii pgBackRest w R2 typowo +2–3 GB, najgorzej +4–5,5 GB przy retencji 30 dni (darmowe
  10 GB); czas ok. 20–30 min. Stan R2 przed zgodą (zrzut panelu Cloudflare od właściciela,
  1.12.2026): 467,55 MB. Zgoda właściciela: „tak” 1.12.2026 przed scaleniem #165. Pomiar po
  fakcie: NIESPRAWDZONE w chwili zamknięcia. **R2 sprawdzone 2.12.2026** (zrzut panelu
  Cloudflare od właściciela, bucket `goatcash-staging-backups`, okres 30.11–2.12): 1,88 GB, czyli
  +ok. 1,41 GB względem 467,55 MB (szacunek +2–3 GB; 19% darmowych 10 GB; przyrost obejmuje
  też zwykłe WAL i kopie z tych dni, a panel może pokazywać stan z opóźnieniem). **Rozmiar
  `feature_values` sprawdzony 3.12.2026** (sekcja „Rozmiar danych” w raporcie
  `agents-report.yml`, #172, przebieg 47002897528 na `main` `9f831df`, wynik wklejony przez
  właściciela): ok. 13,06 mln wierszy, razem 400,9 MB; przed kompresją 2 789,7 MB, po kompresji
  208,0 MB (192 z 206 chunków skompresowanych), czyli zgodnie z szacunkiem (ok. 2,7 GB przed,
  0,3–0,5 GB po kompresji). `candles_ref`: 52,5 MB, `evidence`: 4,1 MB, `forecast_outcomes`:
  0,2 MB; cała baza staging: 607,7 MB.
- **Domknięcie E7 (po weryfikacji 1.12.2026):** zgody a) pierwsze uruchomienie
  `agents-report.yml` na serwerze (przebieg 46665816860), b) włączenie Trendu, Ryzyka i Reżimu
  na staging przez `params.json` (#168, wdrożenie 46722721936), c) drugi przebieg
  `agents-report.yml` jako dowód (46726507020; po poprawkach audytu odświeżony przebiegiem
  46767124918 w ramach tej samej zgody). Koszt: bez opłat w chmurze (Actions w repo
  publicznym, jednorazowy kontener na serwerze).
- **Poprawki po audycie E7 (1.12.2026):** właściciel zaakceptował wszystkie ustalenia
  i rekomendacje („akceptuję co trzeba”): Trend `active` z uczciwym opisem, krótka niezależna
  recenzja reguły `_compressed`, konto raportu bez zmian (niżej).

## Odstępstwa (jawne)

- Evaluator w procesie `worker` co godzinę, bez procesu `scheduler` (decyzja 7; odstępstwo od
  `fundamenty.md`, sekcja 2, przepływ 3).
- Metryki per agent × reżim × horyzont, bez wymiaru „dzień” i tabeli `agent_metrics_daily`
  z „Zakresu prac” (punkt 5): zakres ścieżki pracy (punkt 4 podsekcji) ich nie wymaga; metryki
  liczone na żądanie z `forecast_outcomes` (`/v1/agents/{name}/metrics`).
- Parametry kalibracji w repo z `data_hash` (zakres 6: „w repo albo w artefakcie z hashem
  danych; bez MLflow”); MLflow: produkt.
- Konta bazy `goatcash_ingest` i `goatcash_worker` z jawnymi uprawnieniami do tabel i kolumn
  (#155, decyzja 5, ADR-0002); wdrożenie #165 bez działającego rollbacku do starszego obrazu
  (opis w `deploy.sh`).
- Konto raportu `agents-report.yml` to `goatcash_worker` (ma INSERT i UPDATE na tabelach
  workera) w sesji `default_transaction_read_only`, a nie osobne konto tylko z SELECT; sesja
  tylko do odczytu to ustawienie, nie uprawnienie (audyt E7: D4). Decyzja właściciela po
  audycie 1.12.2026: bez zmiany (osobne konto = kolejna zmiana uprawnień z recenzją);
  warunek decyzji 1 („bez `goatcash_readonly`”) spełniony.
- „Zapis przed faktem” w Ledgerze znaczy „przed końcem horyzontu”: worker odrzuca zdarzenie,
  gdy `as_of + 24 h ≤ teraz`, ale dowód policzony z opóźnieniem (np. po zaległościach
  w strumieniu) może trafić do Ledgera i metryk na żywo do ok. 24 h po `as_of` (audyt E7: D5).
  Treść dowodu jest point-in-time (`MarketView(as_of)`), więc to nie jest zaglądanie
  w przyszłość, ale czas zapisu nie jest gwarantowany bliski `as_of`.

## Czego nie sprawdzono (ścieżka produktu albo dalsza praca)

- 14 dni dowodów na staging bez luk, wydajność 150 par ≤ 60 s, pozostali agenci (Mean
  Reversion, Levels, Derivatives, Data Quality), Kalman i Ornstein-Uhlenbeck, MLflow: ⏸ produkt.
- Ledger na żywo na staging: w chwili zamknięcia NIESPRAWDZONE; **sprawdzone po zamknięciu
  (2.12.2026, wyniki publicznego API wklejone przez właściciela):** `/v1/agents` = Trend, Ryzyko
  i Reżim `active` z `model_version` z danych `7c52bf09733f`, Historyczny `experimental`;
  `/v1/assets/{BTC}/evidence` = 6 dowodów z bieżącej godziny (`baseline_50` 0,5, Ryzyko bez
  `p_up` z kwantylami, Reżim `range`); `/v1/agents/baseline_50/metrics` = 180 rozliczonych
  prognoz ze wszystkich godzin, 0 nierozliczalnych; Historyczny `p_up` = 24/52 (wygładzanie
  Laplace'a przy k = 50). Blok `live` (prognozy o 00:00 UTC) rośnie od 3.12.2026.
- Pełne teksty niezależnych recenzji (#165, audyt E7, P3): [`docs/recenzje/`](../recenzje/).
- Reguła gałęzi środowiska `staging` (sekrety wdrożeń i `agents-report.yml`): sprawdzona
  2.12.2026 przez API (wynik wklejony przez właściciela): `custom_branch_policies: true`,
  jedna reguła `main` typu `branch`, więc tylko `main` może użyć środowiska.
- Statystyczna istotność różnic Briera względem punktów odniesienia (test Diebolda-Mariano):
  nie liczona; różnice są małe, raport podaje wartości bez wniosku o przewadze.

## Podział E7 na PR-y (zaakceptowany przez właściciela 1.12.2026)

| PR  | Gałąź                     | Zakres                                                                                                                                                                                       | Stan    |
| --- | ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- |
| 1   | `claude/E7-agenci-ledger` | moduły `agents` i `ledger`: klasa `Agent`, rejestr YAML, 4 agentów i 2 punkty odniesienia, Ledger i metryki, kalibracja walk-forward, `evidence.published` v2, `gates/G7p.yaml`, `gate-next` | ✅ #161 |
| 2   | `claude/E7-worker-api`    | migracja 0006, zapis w Postgresie, worker na staging, endpointy, konta bazy z jawnymi uprawnieniami (#155, niezależna recenzja), `agents-report.yml`, check `database`                       | ✅ #165 |
| 3   | `claude/E7-domkniecie`    | parametry i raport z kalibracji na staging, test analogii na pełnym panelu, G7p w `ci-ok`, ten raport, dokumentacja etapu                                                                    | ✅ #168 |
