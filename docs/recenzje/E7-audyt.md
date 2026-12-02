# Niezależny audyt E7 (werdykt: DO POPRAWY)

- **Kiedy:** 1.12.2026, przed scaleniem #169. Osobny agent bez kontekstu budowy, tylko do odczytu (zgoda właściciela).
- **Źródło:** raport końcowy recenzenta przeniesiony bez zmian treści z zapisu sesji
  (ścieżki do plików roboczych zastąpione opisem; te pliki nie zostały zachowane).
- **Co z tym zrobiono:** P1–P4, D4, D5 w #170 (testy poprawności, opis Trendu, recenzja reguły `_compressed`, zgody w `docs/gates/G7p.md`); dowód G7p odświeżony po #170 (#169).

## 1. Werdykt: **DO POPRAWY**

Nie znalazłem nic krytycznego. Dowód `G7p.passed.json` z #169 jest ważny: `verify_mixed` i `verify_ci` z `scripts/gate_guard.py`, uruchomione na `origin/claude/E7-dowod-g7p`, zwróciły `[]`. Są 4 usterki poważne i kilka drobnych, głównie luki w testach (6 moich mutacji przeżyło) oraz luki w uczciwości opisu i zapisie zgód.

## 2. Ustalenia

| Ważność     | Co                                                                                                                                                                                                                                                                                                                                                                | Dowód                                                                                                                                                                                                                                                                                     | Poprawka (i test, który bez niej padnie)                                                                                                                                |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **poważne** | Kalibracja mnożników agenta Ryzyko (z = r/σ) nie ma testu na zaglądanie w przyszłość ani na horyzont. `_risk_prepass` liczy r z **pełnego** panelu, więc filtr `d + HORIZON_MS <= t_ms` jest jedyną warstwą ochrony. To powtórka lekcji E7 („każda warstwa ma test”).                                                                                             | `walkforward.py:142` i ok. 181. Mutacja M15 (`d <= t_ms`, czyli z o nieznanym wyniku) przeżyła: 102 passed. Mutacja M34 (z liczone z 23 h) też przeżyła.                                                                                                                                  | Test w `test_agent_walkforward.py`: każde z użyte w foldzie T ma d+24h ≤ T, oraz wzorzec z dla jednej pary liczony ręcznie, ln(C(d+24h)/C(d))/σ. Padnie przy M15 i M34. |
| **poważne** | Agent Trend z parametrami produkcyjnymi działa **przeciwnie do trendu**. Raport tego nie mówi: G7p.md, `metody.md`, README i `/v1/agents` (`active`) piszą tylko o „wartości opisowej”.                                                                                                                                                                           | `params.json`: trend.coef = (−0,063; −0,039; +0,003). Mój pomiar ((katalog roboczy sesji, niezachowany)): 60 idealnych trendów wzrostowych daje p_up 0,34–0,44 (0/60 > 0,5), spadkowych 0,54–0,63 (60/60 > 0,5). Decyzja 3 dopuszcza takie parametry, ale wymaga „raportowania uczciwie”. | Dopisać to jawnie w G7p.md i `metody.md` (znak współczynników i jego konsekwencja dla E9/E12b). Decyzja właściciela: status lub opis Trendu w `/v1/agents`.             |
| **poważne** | Po niezależnej recenzji (`40e412a`) w squashu `605325a` doszła gałąź dopuszczająca tabele `%_compressed` w asercjach kont, bez ponownej recenzji (decyzja 5, tryb pkt 5). W `ensure-api-role.sh` brak testu negatywnego, co powtarza lekcję E7.                                                                                                                   | `git diff 40e412a 605325a`: `ensure-api-role.sh:136-145` i `ensure-writer-role.sh:212-222`. Mutacja D05 (`AND EXISTS` → `OR EXISTS` w skrypcie api) przeżyła: `test_api_role_script.py` daje 45 passed z mutacją i bez. W skrypcie writer ta sama mutacja (D06) jest wykryta.             | Przypadki negatywne jak w `test_writer_role_script.py:463-477` dodać do `test_api_role_script.py` i zlecić krótką recenzję tej zmiany. Padnie przy D05.                 |
| **poważne** | Decyzja 9: szacunek rozmiaru (`feature_values` 2,7 GB → 0,3–0,5 GB, R2 +2–5,5 GB) i „tak” właściciela są **tylko w opisie PR #165**, nie w repo. To samo dotyczy zgód a–c z #168 i pierwszego uruchomienia `agents-report`. Szacunek jest oznaczony „NIESPRAWDZONE na Timescale”, a pomiaru po fakcie nie ma.                                                     | Grep w `docs/`: brak. Notatka commita `acb095b` jest pusta.                                                                                                                                                                                                                               | Zapis zgód i szacunku w G7p.md oraz pomiar po fakcie (komendy w sekcji 4).                                                                                              |
| drobne      | Prognoza EWMA (`ewma_next_variance`) nie ma wzorca, a G7p.md i `G7p.yaml` twierdzą „GARCH i EWMA = arch (… prognoza 24 h)”.                                                                                                                                                                                                                                       | `garch.py:224`, mutacja M27 (zamienione λ) przeżyła.                                                                                                                                                                                                                                      | Test porównujący z `arch` forecast(horizon=1) i 24·σ².                                                                                                                  |
| drobne      | Estymacja częstości wzrostów w stanie HMM (f_j) ważonej przewidywanym stanem jest bez testu. Decyzja 2 „z testem” jest pokryta tylko po stronie agenta.                                                                                                                                                                                                           | `calibrate.py` (`predicted = alpha[-1] @ transmat`), mutacja M24 przeżyła.                                                                                                                                                                                                                | Test f_j kontra pętla ręczna na małym panelu.                                                                                                                           |
| drobne      | Zmienne Trendu (`trend_design`) bez wzorca.                                                                                                                                                                                                                                                                                                                       | Mutacja M20 (ADX bez znaku nachylenia) przeżyła.                                                                                                                                                                                                                                          | Test wartości x1–x3 liczonych ręcznie.                                                                                                                                  |
| drobne      | Konto raportu to `goatcash_worker` (ma INSERT i UPDATE) z sesją `default_transaction_read_only`. To ustawienie sesji, a nie uprawnienie, więc to nie są najmniejsze uprawnienia (choć zgodne z decyzją 1: bez `goatcash_readonly`).                                                                                                                               | `__main__.py:45-46,185`, `agents-report.yml`.                                                                                                                                                                                                                                             | Osobne konto z SELECT tylko na `assets` i `candles_ref` albo jawny zapis decyzji.                                                                                       |
| drobne      | Ledger przyjmuje zapis do końca horyzontu (worker pomija dopiero `as_of+24h <= now`, baza nie ma ograniczenia). Dowód po zaległościach może więc trafić do metryk „na żywo” do ok. 23 h po `as_of`. Treść jest point-in-time, więc to nie jest wyciek, ale „przed faktem” znaczy tu „przed końcem horyzontu”.                                                     | `worker.py:98-101`, `ledger.py` (`record`).                                                                                                                                                                                                                                               | Opisać to w G7p.md albo odfiltrować w metrykach dowody z `created_at` długo po `as_of`.                                                                                 |
| drobne      | Nieaktualne teksty w #169. G7p.md: tabela „Podział”, wiersz 3 „ten PR” (powinno być ✅ #168), i zdanie „Od tego PR job…”. `stan-pracy.md` w „Otwartych sprawach” wciąż ma #155 i #141, które są zamknięte w GitHubie. README („z dowodami Evidence v1 na staging”) sugeruje dowody na żywo, które są NIESPRAWDZONE; to lekcja E3: ✅ tylko dla tego, co pokazano. | Pliki z #169, `gh api issues/155` i `issues/141`: closed.                                                                                                                                                                                                                                 | Korekta tekstu.                                                                                                                                                         |
| drobne      | Zdanie w G7p.md „34/34 mutacji” brzmi jak pełne pokrycie. W moim niezależnym zestawie przeżyło 6 z 41 mutacji.                                                                                                                                                                                                                                                    | Tabela mutacji niżej.                                                                                                                                                                                                                                                                     | Uzupełnić po poprawkach.                                                                                                                                                |

Sprawdzone i **w porządku**:

- **#169:** bazuje na aktualnym `main` (behind 0). CI zielone, w tym `ci-ok` i `gate-guard`; G12p jest czerwona, ale to oczekiwane, bo jest poza `ci-ok`. Zero wątków przeglądu (`ccr/review_threads` = []).
- **Przebiegi dowodu:** job „8 bramka G7p (ubuntu-latest)” w przebiegu 46722721673 zielony (push, `main`, `274eb2e`, 8 PASS; macOS 7 PASS i 1 SKIP). `agents-report` 46726507020 zielony (`workflow_dispatch`, `main`, ten sam commit). G7p jest w `ci-ok` (`ci.yml:277`), a `gate-next` ma tylko G12p.
- **Kalibracja odtworzona na staging:** `params.json` i `walkforward.json` z logów obu przebiegów (46665816860 i 46726507020) są równe plikom w repo (porównanie po sparsowaniu JSON). Wszystkie liczby w G7p.md zgadzają się z logiem i z `walkforward.json`, łącznie z zakresami per reżim.
- **Commity:** squashe `0c4fa2f`, `acb095b`, `274eb2e` i commity w PR #161, #165, #168 mają podpis `valid`. #169 jest niepodpisany, co jest zgodne z procedurą (czeka na właściciela).
- **Pliki kontroli bramek:** brak zmian w `gate_guard.py`, `gate_pass.py`, `gate-guard.yml` i `requirements.yaml` w #161, #165, #168 i #169.
- **Akcje, sekrety, zależności:** akcje przypięte do SHA. Brak sekretów w diffie i w logach. Zależności mają co najmniej 14 dni (narwhals 2.29.0 z 17.11, czyli dokładnie 14 dni kalendarzowych).
- **Inne:** #155 jest zrobione (log wdrożenia: ingest i worker „bez ról grupowych”). Blokada pary o tym samym aktywie bazowym, obiecana w odpowiedzi na Graphify, istnieje (`require_unique_bases`).

## 3. Zakres i decyzje (skrót)

| Punkt                                                                                                        | Stan                                                               | Dowód                                                                                                                          |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------ |
| Zakres 1: klasa `Agent`, rejestr YAML, tylko `MarketView`; idempotencja dowodów i `evidence.published`       | ✅                                                                 | `agents.py`, `agents.yaml`, `test_agent_contract`; mutacja M29 (import psycopg) wykryta; `pgstore.py:171`; mutacja D04 wykryta |
| Zakres 2: 4 agentów, horyzont 24 h                                                                           | ✅, z ustaleniem P2 (Trend kontrariański)                          | `agents.yaml`, `agents.py`                                                                                                     |
| Zakres 3: `baseline_50`, `baseline_freq`                                                                     | ✅                                                                 | mutacja M28 wykryta                                                                                                            |
| Zakres 4: Ledger z hashem przed faktem, Brier, log-loss, pinball, pokrycie, ECE per agent × reżim × horyzont | ✅ (uwaga: „przed końcem horyzontu”)                               | `ledger.py`, `metrics.py`; mutacje M06, M07, M10–M13, M16–M18, M32, D03 wykryte                                                |
| Zakres 5: 3 endpointy                                                                                        | ✅                                                                 | `http_api/analysis.py`; `/assessment` jest z E6                                                                                |
| Zakres 6: walk-forward od 2023, parametry w repo z `data_hash`                                               | ✅, z ustaleniem P1                                                | `params.json` (`data_hash` 7c52bf…), log przebiegu                                                                             |
| Decyzja 1: dowód mixed, konto bez `readonly`                                                                 | ✅ (uwaga D4)                                                      | `G7p.yaml`, `agents-report.yml`                                                                                                |
| Decyzja 2: `evidence.published` v2, Evidence v1 bez zmian                                                    | ✅ (uwaga D2)                                                      | diff `packages/contracts/evidence` pusty                                                                                       |
| Decyzja 3: Trend na historii syntetycznej                                                                    | ✅ dosłownie, ale prawdziwe parametry nie są opisane uczciwie (P2) | `test_agent_properties.py:149`                                                                                                 |
| Decyzja 4: `ingested_at` bez zmian                                                                           | ✅                                                                 |                                                                                                                                |
| Decyzja 5: `goatcash_worker`, #155, recenzja                                                                 | ✅, ale zmiana po recenzji bez ponownej recenzji (P3)              |                                                                                                                                |
| Decyzja 6: GARCH i HMM własne                                                                                | ✅                                                                 | importy `_impl`: tylko numpy, scipy (sklearn tylko dla regresji logistycznej); `arch` i `statsmodels` tylko w testach          |
| Decyzja 7: Evaluator w workerze co godzinę                                                                   | ✅                                                                 | `__main__.py:34,128`                                                                                                           |
| Decyzja 8: metryki bez nakładania i adnotacja                                                                | ✅                                                                 | `metrics.py`, `schemas.py:197`; mutacje M13, M33 wykryte                                                                       |
| Decyzja 9: szacunek i „tak” właściciela                                                                      | ⚠️ tylko w opisie PR (P4)                                          |                                                                                                                                |
| Decyzja 10: HMM 5 stanów, mapowanie, stabilność etykiet                                                      | ✅                                                                 | mutacje M08, M09 wykryte                                                                                                       |

Nic z „Dokończenia w ścieżce produktu” nie weszło. Odstępstwa (scheduler, `agent_metrics_daily`, MLflow) są zapisane jawnie w G7p.md.

**Wzorce w testach są niezależne od kodu produkcyjnego:** Ledger na `Fraction` i `Decimal` (50 cyfr) plus `sklearn`; GARCH kontra `arch`; HMM kontra `statsmodels` i rachunek ręczny; kNN kontra `KDTree`. Jedyna wspólna rzecz to stała `ECE_EDGES`.

**Uruchomione lokalnie:**

- `CI=true make gate G=7p`: 7 PASS, 1 FAIL (`database`, brak Dockera). Te same testy na lokalnym Postgresie 16 bez Timescale: `test_agent_db` i `test_writer_role_script`, 113 passed. To nie zastępuje CI na Timescale.
- Pełne testy `agents` i `ledger`: 95 passed.
- `pyright` strict: 0 błędów. `lint-imports`: 14 kept, 0 broken.
- **Mój test-pułapka** (cecha z przyszłości: wiersz i dostaje wartości z i+1) jest wykryty: 60 z 60 chwil z rozbieżnością (trend, regime, historical), a kontrola bez pułapki daje 0 rozbieżności.

**Mutacje: 41 własnych, 35 wykrytych, 6 przeżyło.**

- **Wykryte:**
  - M01: analogie bez odstępu 24 h;
  - M02: zwrot liczony z 23 h;
  - M03: `until` bierze świecę z as_of+1h;
  - M04 i M05: p ↔ 1−p (Trend, Historyczny);
  - M06: Brier liczony na 1−p;
  - M07: r=0 liczone jako wzrost;
  - M08 i M09: odwrócone mapowanie stanów HMM;
  - M10: pominięty hash przy rozliczeniu;
  - M11: inna treść pod tym samym kluczem przyjęta;
  - M12: zapis równo w końcu horyzontu przyjęty;
  - M13: metryki główne na nakładających się prognozach;
  - M14: kalibracja foldu na pełnej historii;
  - M16: ECE z progiem `>`;
  - M17: zamienione τ w pinball;
  - M18: otwarty przedział pokrycia;
  - M19: brak reguły `data_cutoff ≤ as_of`;
  - M21: kNN bez standaryzacji;
  - M22: filtr HMM bez macierzy przejść;
  - M23: `p_up` Reżimu z bieżącego stanu;
  - M25: brak blokady 24 h po luce;
  - M26: rekurencja GARCH z 0,9·α;
  - M28: `baseline_freq` bez Laplace'a;
  - M29: import psycopg w agencie;
  - M30: hash treści z `evidence_id`;
  - M31: chwile oceny o 01:00;
  - M32: log-loss dla y=0;
  - M33: API „live” na wszystkich godzinach;
  - D01: zaległe zdarzenie zapisane;
  - D02: `as_of` w przyszłości przyjęte;
  - D03: worker rozlicza bez hasha;
  - D04: konflikt treści w Postgresie bez błędu;
  - D06: `_compressed` w skrypcie writer;
  - D07: `UPDATE(p_up)` dla workera.
- **Przeżyły:** M15 i M34 (P1), D05 (P3), M27, M24, M20 (drobne).
- Wyniki: (katalog roboczy sesji recenzenta, niezachowany).

## 4. NIESPRAWDZONE (brak dostępu do serwera i do api.goatcash.app)

1. **Czy worker zapisuje dowody co godzinę.** Logi wdrożeń pokazują tylko, że worker jest `Healthy` i konta są gotowe. Komenda dla właściciela:
   `ID=$(curl -s https://api.goatcash.app/v1/assets | jq -r '.items[]|select(.symbol=="BTC")|.id'); curl -s "https://api.goatcash.app/v1/assets/$ID/evidence" | jq -c '.items[]|{agent:.agent.name,as_of,model_version}'`
   Plus w Grafanie: `{deployment_environment="staging"} |= "worker:"` (szukać błędów i „pomijam zaległe”).
2. **Czy Ledger na żywo ma rozliczone prognozy** (pierwsze ok. 26 h po pierwszych dowodach):
   `for a in trend risk regime historical baseline_50 baseline_freq; do curl -s https://api.goatcash.app/v1/agents/$a/metrics | jq -c "{agent:\"$a\",n:.live.n,all:.live_all_hours.n,unsettleable:.live_unsettleable}"; done`
3. **Status agentów na staging:**
   `curl -s https://api.goatcash.app/v1/agents | jq -c '.[]|{name,status,model_version}'`
4. **Rzeczywisty rozmiar `feature_values` i przyrost R2 (decyzja 9).** Grafana Explore: `pg_database_size_bytes`. R2: panel Cloudflare → R2 → `goatcash-staging-backups` → Metrics.
5. **Ochrona środowiska `staging` (tylko `main`).** API przez proxy sesji zwraca 403. Komenda:
   `gh api repos/MiloszPiekarski/crypto_inteligence_app/environments/staging/deployment-branch-policies --jq '.branch_policies[].name'`
6. **Testy `database` na Timescale.** Sprawdzone tylko w CI (przebieg 46722721673, 243 s, PASS); lokalnie tylko na Postgresie 16. Log CI pokazuje wynik zbiorczy, bez JUnit dla tych testów.
7. **Pełna treść niezależnej recenzji #165.** W repo i PR jest tylko streszczenie w opisie PR. Poprawki I1–I3 i M1–M6 są widoczne w kodzie.

`git status --short` w `/home/user/crypto_inteligence_app` jest puste (gałąź `claude/E7-dowod-g7p` = origin, `3478f83`). Tymczasowy worktree usunąłem. Niczego nie wypchnąłem, nie komentowałem na GitHubie i nie uruchamiałem workflowów. Lokalne Postgres (55433) i Redis (56379) uruchomiłem i zostawiłem włączone.
