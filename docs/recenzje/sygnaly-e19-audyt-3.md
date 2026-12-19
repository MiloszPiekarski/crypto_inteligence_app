# Niezależny audyt planu GoatCash (ścieżka sygnałów) wobec repozytorium i strony testowej, 19.12.2026

Data audytu: 19.12.2026, ok. 13:05–14:00 UTC. Audytor: osobny agent, tylko odczyt.
Repozytorium: worktree `dokoncz-prace-a3baca`, gałąź `claude/E19-S25-deribit-plan` (HEAD `32b2d32`),
porównane z `origin/main` (`32e2487`). Strona: https://app.goatcash.app, API: https://api.goatcash.app
(wyłącznie GET bez logowania; odpowiedzi zapisane w scratchpadzie audytora, `api/*.json`, `web/*.html`).

> **Uwaga po audycie (asystent, 19.12.2026):** PR #397 (S25, Deribit) scalił się automatycznie
> w trakcie audytu, zanim właściciel zobaczył zalecenie F1. Kroki Deribit pokazują się dopiero przy
> premii ≥ 5% rocznie po kosztach (w dniu audytu 1,5–2,3% na Binance, ok. 3,4% przed kosztami na
> Deribit), więc nikt ich jeszcze nie widział; uzupełnienia z F1 trafiają do kodu przed pierwszym
> sygnałem. Odpowiedź na ustalenia i decyzje: sekcja „Odpowiedź” na końcu i decyzja S46 w roadmapie.

Skala wag: **KRYTYCZNE** (może kosztować pieniądze albo wprost przeczy warunkowi właściciela),
**WAŻNE** (wprowadza w błąd, podważa wiarygodność albo blokuje wartość), **DROBNE**.

---

## 0. Streszczenie w jednym akapicie

Po tygodniu pracy (S0–S25, 81 commitów od 13.12, ok. 49 tys. linii kodu Pythona, 54 tys. linii testów,
32 tys. linii frontendu, 37 tys. linii dokumentów) aplikacja **nie wydała ani jednego sygnału „kup /
sprzedaj”** i nie rozliczyła żadnej transakcji, także papierowej (`GET /v1/signals/history`:
`settled: 0`). To jest uczciwe: 12 typów kierunkowych, carry na funding i wszystkie późniejsze
pomysły kierunkowe (S7, S13, S15, S19, S21, S22, S23) przegrały z kosztami albo z korektą na
wielokrotne testowanie, a strona mówi „Brak sygnału”. Jedyna rzecz z „pewnym” wynikiem to
**cash-and-carry na kontraktach z datą wygaśnięcia** (S12a, S24, S25): to nie jest przewaga
predykcyjna, tylko arbitraż mechaniczny, którego statystyka „100% z 3172 wejść” jest prawdziwa,
ale myląca w liczbie niezależnych zdarzeń, nie liczy stopy zwrotu na całym kapitale i milczy
o ryzyku giełdy. W 2026 r. sygnał carry kwartalnego wystąpił w **1 dniu na 508**, więc praktycznie
nie działa. Największe ryzyka „fałszu” na stronie są dziś gdzie indziej: prognozy „z 95%
pewnością” mają na żywo 78,8% (2 dni, skorelowane pary), stan rynku ma „pewność modelu 82%”
bez dowodu kalibracji, a Narrator pokazuje „szansę wzrostu 36,5%” agenta gorszego od rzutu monetą.
Mózg AI (E20/E21) jest na etapie zbierania danych (M1), bez żadnego modelu.

---

## A. Tabela realizacji planu

Legenda: ✅ zrobione · 🟡 częściowo · ❌ nie zrobione · 🚫 świadomie porzucone · 🔁 zastąpione.
„Na stronie” = sprawdzone w API albo w HTML strony 19.12.2026.

### 1. Cel: dla każdej waluty „kup / sprzedaj, zamknij, gdy …” + wykresy przyszłości; kryterium „czy to zarabia”

| Obietnica                             | Status                        | Dowód                                                                                                                                                                                                                |
| ------------------------------------- | ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Plan transakcji dla każdej z 20 walut | 🟡 mechanizm jest, sygnałów 0 | `services/platform/src/goatcash/signals/_impl/plan.py:52-140` (wejście, stop, TP1/TP2, `close_by_ms`); API `GET /v1/signals`: `"signals": []`, `"enabled_types": 0`; `GET /v1/assets/{BTC}/signal`: `"signal": null` |
| Kryterium „czy to zarabia”            | ❌ brak dowodu zarobku        | `GET /v1/signals/history`: `settled 0, hits 0, total_net 0.0`; żaden typ nie ma `live_settled > 0`                                                                                                                   |
| Wykresy przyszłości                   | ✅ (24 h, 7 dni)              | `GET /v1/assets/{BTC}/future`: 100 ścieżek, 5 kwantyli, `touch` dla 10 poziomów; strona aktywa: „Możliwe ścieżki ceny i kalkulator stopu”                                                                            |

### 2. Diagnoza wyjściowa

| Twierdzenie planu                     | Weryfikacja                                | Dowód                                                                                                                                                                                                                                                                          |
| ------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Kierunek 24 h = rzut monetą           | ✅ potwierdzone                            | strona BTC, karty agentów: Brier trend 0,250 vs 0,250 (n = 21 277 hist., 340 na żywo), reżim 0,250 vs 0,250, historyczny 0,257/0,267 (gorszy); `GET /v1/assets/{BTC}/assessment`: `"method": "best_agent", "source_agent": "baseline_freq"` (ocena łączna = częstość wzrostów) |
| Zakres ruchu skalibrowany (90% → 89%) | ✅ potwierdzone dla agenta Ryzyko          | strona BTC: „w przedziale 90% mieściło się 89,1% (hist., n = 21 279) … 90,0% na żywo (n = 340)”                                                                                                                                                                                |
| „Najpierw przewaga, potem sygnały”    | 🚫 złamane w kolejności prac (patrz pkt 9) | S0 zakończony „brak przewagi” 13.12 (`roadmapa.md:204`), a S1–S5 (silnik, karta, wykresy, Telegram) zbudowano 13–15.12 (`roadmapa.md:205-209`)                                                                                                                                 |

### 3. Budowa przewagi

| Obietnica                                        | Status                                                                                                    | Dowód                                                                                                                                |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Ranking 20 par względem reszty, 7–30 dni         | 🟡 tylko w trybie cienia (H1), bez wyniku                                                                 | `GET /v1/signals/shadow`: `momentum_ranking_7d`, `settled 0`, pierwsza decyzja 21.12; test SPRT „zwykle ok. 3 lata” (tekst API)      |
| „Co pierwsze: +X% czy −X%” (TP/SL, trzy bariery) | ✅ zbadane, brak przewagi                                                                                 | `docs/praca/raport-sygnaly.md` (S0); 12 typów `wyłączony` w API (np. H24_k1 long: 48 sygnałów, trafność 31% przy obiecanych 84%)     |
| Funding, OI, likwidacje, basis OKX/Bybit         | ✅ ingest; ❌ przewaga                                                                                    | S4 `roadmapa.md:208`, S7 „żaden z 28 wariantów” `roadmapa.md:211`; `/v1/brain/data-status` pokazuje strumień likwidacji, funding, OI |
| Przewaga kupujących/sprzedających                | ✅ dane (`ext_klines` z wolumenem agresorów, S17); ❌ przewaga (S19: 0 z 13)                              | `docs/praca/raport-sygnaly-s19.md`                                                                                                   |
| Order book                                       | 🟡 zbierany w Mózgu AI (M1), nieużywany w sygnałach                                                       | `/v1/brain/data-status`: kanał „arkusz zleceń”                                                                                       |
| Kalendarz (odblokowania, FOMC, CPI, ETF)         | ✅ zbadane, brak przewagi kierunku; FOMC/CPI jako filtr prognoz                                           | `roadmapa.md:217` (S13); `future.confident.macro_event` w API                                                                        |
| On-chain (stablecoiny, przepływy)                | ✅ zbadane (S15, S19); F11 → tryb cienia H3                                                               | `raport-sygnaly-s19.md`: F11 Holm p = 0,68; API shadow H3 `settled 0`                                                                |
| Newsy                                            | ❌ tylko nagłówki RSS na `/mozg`, bez użycia                                                              | strona `/mozg`: „Mózg AI zapisze je i oceni reakcję cen dopiero w kroku M5”                                                          |
| Strefa „bez zmian”, ruch względem BTC            | 🟡 nie znalazłem osobnego wyniku dla strefy „bez zmian” (nie sprawdzone dogłębnie); ranking względny w H1 | —                                                                                                                                    |
| Wynik po kosztach + test istotności              | ✅ od S19 z korektą Holma, preregistracja                                                                 | `docs/praca/preregistracja-s19.md` … `-s24.md`                                                                                       |
| „AUC 0,54–0,56 stabilne”                         | ❌ nieosiągnięte w sposób, który daje zysk po kosztach                                                    | `roadmapa.md` decyzja S23: „24 h: 0,54 → 0,56”, ale żaden wariant nie przechodzi strażnika                                           |
| Prognoza tylko przy wysokiej pewności            | ✅ w kodzie                                                                                               | `signals/_impl/governor.py:23-28` (`CONFIRM_HIT 0,60`, `WINDOW 30`, `CALIBRATION_TOL 0,05`)                                          |

### 4. Karta „Plan transakcji”

| Obietnica                                                       | Status                                                                                | Dowód                                                                                                                                                                                                            |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Działanie, strefa wejścia, stop, TP1/TP2, „zamknij najpóźniej”  | ✅ w kodzie, nigdy nie pokazane na żywo                                               | `apps/web/components/PlanTransakcji.tsx:49-58`                                                                                                                                                                   |
| Stop z kwantyli ryzyka                                          | 🔁 stop = k·σ (bariery symetryczne)                                                   | decyzja S5 `roadmapa.md:240`                                                                                                                                                                                     |
| TP z modelu „co pierwsze”                                       | 🔁 TP = k·σ i `TARGET2_MULT`                                                          | `plan.py:124`                                                                                                                                                                                                    |
| Warunek unieważnienia                                           | 🟡 jest stan `unieważniony` w powiadomieniach; w karcie nie znalazłem osobnego zdania | `alerts/_impl/notify.py:1-5`                                                                                                                                                                                     |
| Wielkość pozycji z kalkulatora                                  | ✅                                                                                    | `lib/sygnaly.ts:61-62`, kapitał i ryzyko w ciasteczku (`/konto`)                                                                                                                                                 |
| Pewność + historia typu z Ledgera                               | 🟡 historia = walk-forward, nie Ledger (Ledger pusty)                                 | `PlanTransakcji.tsx:60-70`                                                                                                                                                                                       |
| „Brak sygnału” domyślnie                                        | ✅                                                                                    | API i strona BTC: „Brak sygnału dla BTC”                                                                                                                                                                         |
| Tryb początkujący (krok po kroku, tylko spot) / zaawansowany    | 🔁 kroki + zwinięte „Szczegóły dla zaawansowanych”, bez przełącznika                  | decyzja S11, S16 `roadmapa.md:246, 251`; `PlanTransakcji.tsx:74-94`                                                                                                                                              |
| SHAP, funding/OI w trybie zaawansowanym                         | 🟡 SHAP jest dla oceny 24 h, nie dla sygnału                                          | `GET /v1/assets/{BTC}/explanation`                                                                                                                                                                               |
| Najpierw papier: każdy sygnał w Ledgerze                        | 🟡 kierunek i carry tak; **kontrakty kwartalne nie**                                  | `grep` po `signals/_impl` i migracjach: „quarterly” tylko w `quarterly.py` i `v0013_kwartalne.py` (brak dziennika); `raport-sygnaly-s12.md`: „Poza zakresem S12a: dziennik sygnałów kwartalnych i powiadomienia” |
| Krzywa „gdybym słuchał GoatCash” vs „kup i trzymaj”             | 🚫 porzucone (decyzja S24, audyt D2)                                                  | `apps/web/app/page.tsx:178-180`                                                                                                                                                                                  |
| Typ „do działania” po kilku tygodniach na żywo; auto-wyłączanie | ✅ (status `testowy → potwierdzony`, wyłączanie na ostatnich 30)                      | `governor.py:1-18`                                                                                                                                                                                               |

### 5. Wykresy przyszłości

| Obietnica                                  | Status                                                             | Dowód                                                                                              |
| ------------------------------------------ | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| Stożek 24 h / 7 dni (pasma 50% i 90%)      | ✅                                                                 | strona BTC: „w 9 na 10 symulacji … a w połowie …”                                                  |
| Stożek 30 dni                              | 🟡 pokazany komunikat „nie pokazujemy”                             | API `confident.month.omitted = 11`; strona: „Na 30 dni nie pokazujemy żadnej prognozy z pewnością” |
| 50–200 ścieżek z medianą                   | ✅ 100 ścieżek                                                     | `future.paths` długość 100                                                                         |
| Plan na wykresie z szansą dotknięcia TP/SL | 🟡 kod jest, sygnału nie było; szansa dotknięcia w kalkulatorze ✅ | strona BTC: „stopu 3,0% … z szansą około 32%”                                                      |
| Mapa ciepła ceny w czasie                  | ❌                                                                 | `grep -ri "heatmap\|mapa ciepła"` w `apps/web` — brak                                              |
| „Duchy” przeszłych prognoz                 | 🟡 jedna: „3 dni temu ocena za 24 h”                               | strona BTC, panel „Możliwe ceny za 24 h”                                                           |
| Krzywa sygnałów                            | 🚫 (jak wyżej, S24)                                                | —                                                                                                  |

### 6. Codzienne użycie

| Obietnica                                                | Status                                                              | Dowód                                                                                                                                                                                                                           |
| -------------------------------------------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Alerty Telegram (nowy sygnał, SL/TP)                     | 🟡 kod jest, **nic nie wychodzi**                                   | `alerts/_impl/notify.py:12-14` (bez zmiennych „kolejka się zapełnia, ale nic nie wychodzi”); `infra/secrets/staging.enc.yaml` ma klucze najwyższego poziomu `api, google, llm, otel, postgres, sops, tls` — **brak `telegram`** |
| Alerty: ruch poza zakres, skrajny funding, zmiana reżimu | ❌                                                                  | `notify.py`: funkcje tylko `signal_message`, `carry_message`, `brief_message`                                                                                                                                                   |
| Alerty kontraktów kwartalnych                            | ❌                                                                  | jw.                                                                                                                                                                                                                             |
| Telegram per użytkownik                                  | ❌ jeden `CHAT_ID` (właściciel)                                     | `notify.py:34-35`                                                                                                                                                                                                               |
| Kalkulator stop-lossa                                    | ✅                                                                  | strona BTC: „Przez 24 h sam zwykły ruch ceny dotknie stopu 3,0% … z szansą około 32%”                                                                                                                                           |
| Ryzyko portfela                                          | ❌                                                                  | brak w `/konto` i API                                                                                                                                                                                                           |
| „Sprawdź sygnał” (backtest wklejonej strategii)          | 🔁 Laboratorium: 3 gotowe strategie + opis słowami (po zalogowaniu) | strona `/laboratorium`; `POST /v1/backtests`, `POST /v1/strategy-drafts`                                                                                                                                                        |
| Poranny brief Narratora                                  | 🟡 brief deterministyczny tylko na Telegram (który nie działa)      | `notify.py:105` (`brief_message`), `BRIEF_HOUR_UTC = 6`                                                                                                                                                                         |
| Szybkość na telefonie                                    | nie sprawdzone                                                      | —                                                                                                                                                                                                                               |

### 7. Strony

| Obietnica                                                                  | Status                            | Dowód                                                                           |
| -------------------------------------------------------------------------- | --------------------------------- | ------------------------------------------------------------------------------- |
| `/` „Sygnały teraz” + wynik GoatCash                                       | ✅ (pusto)                        | HTML `/`: „Brak sygnału: żaden typ sygnału nie ma teraz potwierdzonej przewagi” |
| `/rynek` kolumna Sygnał + filtr                                            | ✅                                | `components/TabelaPrzegladu.tsx:77-78, 140, 173`                                |
| `/rynek` kolumna „Siła względem rynku”                                     | ❌                                | brak w `TabelaPrzegladu.tsx` i w HTML `/rynek`                                  |
| `/aktywa/[id]` karta Planu, wykresy, kalkulator                            | ✅                                | HTML strony BTC                                                                 |
| `/sygnaly` dziennik (aktywne/otwarte/zamknięte, trafność typów, wyłączone) | ✅ (pusty dziennik, tabela typów) | HTML `/sygnaly`                                                                 |
| `/konto`: kapitał, ryzyko 1%                                               | ✅ (ciasteczko)                   | HTML `/konto`; `lib/sygnaly.ts:23`                                              |
| `/konto`: giełda, tryb, portfel, Telegram                                  | ❌                                | HTML `/konto`: tylko „Kapitał (USDT)”, „Ryzyko na transakcję (%)”, logowanie    |
| Życie sygnału nowy → czeka → otwarty → zamknięty                           | ✅ w kodzie                       | `notify.py:58-59` (`active`, `open`)                                            |
| Każda zmiana na Telegram                                                   | ❌ w praktyce (brak sekretu)      | jw.                                                                             |

### 8. Sygnały bez potwierdzonej przewagi „testowe”, wyszarzone

**❌ / niezgodne z ADR-0011 pkt 4** (WAŻNE, dziś utajone, bo sygnałów nie ma). ADR-0011 wymaga
etykiety „testowy: jeszcze bez potwierdzenia na żywo” (`docs/adr/0011-sygnaly-transakcyjne.md:56`).
W karcie planu status typu jest tylko w zwiniętych „Szczegółach dla zaawansowanych”
(`PlanTransakcji.tsx:86-94`), a nagłówek „▲ KUP BTC w strefie …” jest pełnokolorowy
(`PlanTransakcji.tsx:51-57`). Etykieta „Typ testowy” jest w powiadomieniu Telegram
(`notify.py`, `if s.type_status != "potwierdzony"`) i przy carry (`PlanTransakcji.tsx:159-160`), ale
nie w głównej karcie kierunku.

### 9. Kolejność S0–S5 z zastrzeżeniem „kroki 2–5 tylko przy przewadze”

**🚫 zastrzeżenie zignorowane** (WAŻNE, strategicznie). S0 dało „brak przewagi” 13.12
(`roadmapa.md:204`), S4 (dane derywatów, ponowny eksperyment) też (`roadmapa.md:208, 211`), a mimo to
S1–S3 i S5 (silnik, karta, wykresy, Telegram) zostały zbudowane i zaliczone bramkami G19a–G19c
(`docs/gates/G19a.md`, `G19b.md`, `G19c.md`). Infrastruktura może się przydać, ale plan sam mówił,
że ma sens tylko przy przewadze. Efekt: dopracowany „sklep” bez towaru, a G19c zaliczona przy
Telegramie, który nie wysyła (`roadmapa.md:209`: „⚠️ sekret `telegram` … bez niego powiadomienia nie
wychodzą”).

### 10. Ambicja „apka AI: agenci AI, modele; wysoka pewność i nie fałszywa”

Patrz sekcja E. Krótko: agenci to modele statystyczne (logistyczna, GARCH, HMM, kNN, LightGBM),
ocena łączna kierunku = częstość wzrostów; teksty LLM obecnie z szablonu („model językowy
wyłączony albo niedostępny”, HTML strony BTC); Mózg AI w M1 (zbieranie danych).

### 11. Carry (funding) bez przewagi po 2025 r., automatycznie wyłączony

**✅ potwierdzone.** `GET /v1/signals`, `carry_type`: `"status": "wyłączony"`,
`"disabled_reasons": ["brak_przewagi_w_ostatnim_roku"]`, `by_year`: 2024 n = 36, 91,7%, +0,19%;
2025 n = 18, 72,2%, +0,02%; `recent_n: 0`; trening co 7 dni (`trained_at 2026-12-17`).
Wyłączenie działa bez ręcznej zmiany.

### Status S25 (Deribit) na stronie

Kod S25 jest tylko na gałęzi (PR #397 otwarty, `gh pr list`); `GET /v1/signals.quarterly` zwraca
wyłącznie kontrakty Binance (`BTCUSDT_261225`, `BTCUSDT_270326`, `ETHUSDT_…`). Plan Deribit **nie
jest widoczny** na stronie. Testy S24/S25 przechodzą lokalnie: `uv run pytest tests/signals/test_signals_quarterly.py
tests/signals/test_signals_s24_research.py tests/marketdata/test_quarterly.py` → 23 passed.

---

## B. Prawda o przewadze

### B1. Zestawienie typów sygnałów

| Typ                                                                        | Przewaga po kosztach poza próbą?                                                                         | Preregistracja          | Stan na stronie                                            | Zgodność strony z dowodami                                   |
| -------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- | ----------------------- | ---------------------------------------------------------- | ------------------------------------------------------------ |
| 12 typów kierunkowych (H12–H168, long/short)                               | **Nie** (najlepszy H168_k1 long: 65 sygn., trafność 38% wobec obiecanych 68%)                            | nie (walk-forward z S0) | wyłączone, „Brak sygnału”                                  | ✅ zgodna                                                    |
| Carry funding Bybit (S8/S9/S11)                                            | **Była w 2024, zniknęła** (2025 ~0, 2026 brak sygnałów)                                                  | nie (próg z S8)         | wyłączony                                                  | ✅ zgodna                                                    |
| Różnica fundingu między giełdami (S12b)                                    | **Nie** (7 dni: 39–47% dodatnich, średnio −0,014%…+0,007%)                                               | nie                     | brak typu                                                  | ✅                                                           |
| Kontrakty kwartalne Binance (S12a)                                         | **Mechaniczny arbitraż**, nie predykcja; próg 5% dobrany na tych samych danych (raport sam to przyznaje) | nie                     | typ aktywny, dziś „brak sygnału” (premia 1,5–2,3% rocznie) | ✅ co do sygnału; ⚠️ co do opisu (B3)                        |
| Kontrakty Deribit (S24/S25)                                                | Ta sama reguła „poza próbą”, ale ten sam okres i rynek spięty arbitrażem                                 | tak (`d051cf1`)         | niewdrożone                                                | —                                                            |
| Kierunek z nowych źródeł (S15), fabryka (S19), opcje put (S21), DVOL (S22) | **Nie** (0 z 13, 0 z 6, 0 z 4)                                                                           | S19, S21, S22 tak       | karty „Co sprawdziliśmy”                                   | ✅ uczciwie opisane                                          |
| Zakres z granic dotknięcia (S23)                                           | **Formalnie tak, faktycznie nie** (miara z preregistracji niewykonalna; 2026 ujemny)                     | tak                     | „Brak sygnału”                                             | ✅ odrzucenie wyniku na niekorzyść projektu — dobra praktyka |
| Tryb cienia H1, H2, H3                                                     | **Nieznane**, 0 rozliczeń; rozstrzygnięcie za lata                                                       | tak, z erratami         | panel „Tryb cienia” bez procentów                          | ✅                                                           |
| Pasma i granice dotknięcia (S10, S14)                                      | To nie przewaga, tylko pokrycie; w teście trzyma (np. 95% → 95,0%)                                       | nie                     | „Z 95% pewnością …”                                        | ⚠️ na żywo słabiej (B4)                                      |

**Wniosek:** na dziś **żaden typ sygnału nie ma udowodnionej przewagi predykcyjnej po kosztach**.
Jedynym „zarabiającym” mechanizmem jest arbitraż kasowo-terminowy, który obecnie nie daje sygnału.
Strona w części „sygnały” mówi to zgodnie z dowodami.

### B2. Jakość metodologii (ogólnie)

Mocne strony (z dowodem):

- Walk-forward z purgingiem, koszty w każdym teście, rozbicie na lata, strażnik z kontrolą kalibracji
  (`governor.py:1-18`).
- Od S19 preregistracja, korekta Holma, wymóg zysku w każdym roku; w trybie cienia α rodziny
  podzielona na 3 (`/v1/signals/shadow`: `"alpha": 0.0167`).
- Raporty publikują wyniki negatywne i odrzucają formalne „zaliczenia” (S23) — to rzadka uczciwość.
- Niezależne recenzje znajdują prawdziwe błędy (S25: B1 ujemne saldo BTC, B2 niewykonalne wyjście;
  `docs/recenzje/sygnaly-e19-recenzja-s25.md:41-95`).

Słabości:

- **WAŻNE — preregistracja nieweryfikowalna zewnętrznie.** Kolejność commitów nie dowodzi kolejności
  pracy: S19 preregistracja `cfa0f43` 02:08:56, kod 226 konfiguracji `d0d6671` 02:13:52 (5 min);
  S21 v2 `58c523a` 11:51:59 → kod `91b51e3` 11:54:48 (3 min); S24 `d051cf1` 21:32:36 → wynik
  z 1032 kontraktami `0d90e54` 21:47:04 (15 min, łącznie z pobraniem danych, testami i raportem).
  Kod i prawdopodobnie dane istniały przed commitem preregistracji. Przy wynikach negatywnych to
  mało groźne; przy pierwszym „pozytywnym” (S24) — nie ma dowodu „przed danymi”.
  Ten sam agent pisze preregistrację, kod, errata i raport.
- **WAŻNE — wielokrotne testowanie w strażniku typów.** 12 typów ocenianych na tym samym oknie
  2024-01-01 – 2026-12-03 bez korekty; typ, który przypadkiem przejdzie progi (n ≥ 30, trafność ≥ 60%),
  od razu wyda sygnał „testowy” z „szansą” (ADR-0011 pkt 4). Dziś utajone (wszystkie wyłączone),
  ale przy ponownym treningu realne. Kumulatywnie projekt sprawdził setki wariantów (28 w S7,
  226 w S19, 78 w S15 …); korekta jest tylko wewnątrz kroków, nie między nimi.
- **DROBNE — errata przed pierwszą decyzją** (H1/H2: wersje `cien-2026-12-16b`, `-16c`, `-17a`, trzy
  errata) są zgodne z regułą, ale każda zmienia warunki po obejrzeniu przebiegów kontrolnych na
  historii (`stan-pracy.md:56-63`). Test na żywo dalej jest czysty, bo dane przyszłe są nieznane.
- **DROBNE — obserwacje skorelowane** liczone jako niezależne w liczbach na stronie (np. „trafność
  na żywo n = 340” to 20 par × ok. 17 dni). Strażnik prognoz (S14) robi to poprawnie (dzień jako
  obserwacja, `forecast_ledger.py:17-29`), reszta strony nie.

### B3. Carry na kontraktach z datą wygaśnięcia (S12a, S24, S25) — czy „zysk w 100% wejść” jest uczciwy?

Co jest prawdą:

- Mechanika poprawna: kup spot, sprzedaj kontrakt, trzymaj do rozliczenia → zysk ≈ premia − koszty.
  Recenzja S25 sprawdziła wzór kontraktu odwrotnego (`recenzja-s25.md:23-35`).
- Wynik S24: 3172 wejścia, 96 kontraktów, 100% dodatnich, najgorsze +0,13%, średnio +1,89%
  (`docs/praca/raport-sygnaly-s24.md:20-27`; `raport-sygnaly-s24/wynik.json` `D1.razem`).

Co jest mylące albo pominięte:

1. **WAŻNE — liczba niezależnych zdarzeń to kilkadziesiąt, nie 3172.** Wejścia w ten sam kontrakt
   mają to samo rozliczenie; BTC i ETH rozliczają się w tych samych dniach. Raport S12 to mówi
   („niezależnych przypadków jest kilkadziesiąt”, `raport-sygnaly-s12.md:44-46`), frontend też
   („wejścia w jednym kontrakcie są od siebie zależne”, `lib/sygnaly.ts:676-678`), ale **raport S24,
   tytuł commitu `0d90e54`, tytuł PR #395 i `stan-pracy.md:114-118` eksponują „100% z 3172 wejść”**.
   Uczciwiej: „~50 rozliczeń (dat wygaśnięcia), w każdym zysk zgodny z premią przy wejściu”.
2. **WAŻNE — „100%” nie jest miarą przewagi, tylko kontrolą wykonania.** Raport przyznaje:
   „Zysk jest prawie mechaniczny … Test … nie [sprawdza] »przewidywania«” (`raport-sygnaly-s24.md:96-98`).
   Próg 5% nie wpływa na trafność (przy progu 0%: 99,3%, `raport-sygnaly-s12.md:36`). Pytanie
   nie brzmi „czy trafia”, tylko „czy stopa zwrotu na kapitale bije alternatywę i czy ryzyko
   operacyjne jest akceptowalne”. Tego raporty nie liczą.
3. **WAŻNE — brak rocznej stopy zwrotu na całym kapitale.** `wynik.json` nie ma pola zwrotu
   rocznego; raport S12: „Zysk w skali roku jest liczony od wartości jednej nogi”
   (`raport-sygnaly-s12.md:65`). Na Binance plan wymaga depozytu ≥ 2,5× wartości kontraktu
   (`lib/sygnaly.ts:594-597`), więc kapitał ≈ 3,5× nogi: próg 5% rocznie na nodze ≈ **ok. 1,4%
   rocznie na kapitale** (szacunek audytora: 5% / 3,5), poniżej typowego oprocentowania
   stablecoinów i bonów skarbowych (wartości na 12.2026 nie sprawdzone). Strona pisze „od wartości
   jednej nogi, nie od całego zaangażowanego kapitału” (`lib/sygnaly.ts:670`), ale nie podaje liczby.
   Na Deribit (depozyt = kupiona waluta) procent jest od kapitału — tu wariant ma sens.
   Do tego kapitał leży bezczynnie poza dniami sygnału: w 2026 r. sygnał w 0,2% dni na Deribit
   i 0,0% na Binance (`raport-sygnaly-s24.md:58-66`, D2). Zwrot „strategii” liczony w czasie
   kalendarzowym nie został policzony (nie sprawdzone; szacunek audytora: kilka % rocznie
   w latach 2021 i 2024, ok. 0% w 2022 i 2026).
4. **WAŻNE — ryzyko kontrahenta (giełdy), jurysdykcji i podatków pominięte.** `grep -iE
   "kontrahent|FTX|niewypłacal|KYC|MiCA|podat|jurysdyk"` w `raport-sygnaly-s12.md`, `-s24.md`,
   `preregistracja-s24.md`, obu recenzjach i `lib/sygnaly.ts`: **0 trafień**. Strategia trzyma 100%
   kapitału na jednej giełdzie do 120 dni; jedna awaria typu FTX (11.2022) zjada dekady premii
   po 5% rocznie. Dostępność Deribit dla klienta detalicznego z PL/UE: nie sprawdzona.
5. **WAŻNE — realizm wykonania S24.** Wejście po cenie ostatniej transakcji świecy 1 h, nie po
   ofercie; recenzja S25 W1 pokazała kontrakt ETH-26FEB27 z obrotem tylko w 18 z 49 świec
   (`recenzja-s25.md:99-115`). Produkcja S25 bierze „mniejszą z zamknięcia i oferty kupna”, ale
   **wynik testu S24 nie był przeliczony tą ceną**. Wyjście przez sprzedaż na Deribit nie było
   zmierzone (test używa spotu Binance, `lib/sygnaly.ts:655-659`), a wariant 95/5 wybrano po
   obejrzeniu, że „całość po rozliczeniu” daje −2,69% (`raport-sygnaly-s24.md:116-126`) —
   wybór na tych samych danych (mechanicznie uzasadniony, ale nie preregistrowany).
6. **DROBNE — „pierwszy test poza danymi”** (S24) to ten sam okres 2021–2026 i rynek spięty
   arbitrażem z Binance (mediana różnicy premii −0,14 pkt proc., `raport-sygnaly-s24.md:68-71`).
   Niezależność od S12a jest słaba; przy mechanice nie ma to jednak dużego znaczenia.
7. **Brak dziennika** dla sygnałów kwartalnych (patrz A4) — pierwszy typ, który realnie może się
   włączyć, nie będzie „zapisany przed faktem i rozliczony publicznie”, wbrew FAQ na stronie
   głównej („każdy jest zapisany przed faktem i rozliczony publicznie”, HTML `/`).

### B4. Czy to, co dziś pokazuje strona, jest zgodne z dowodami?

- Sygnały: **tak** (Brak sygnału; tabela typów z „model obiecywał X%” i „trafność Y%” wprost).
- Prognozy „z pewnością” (S10/S14): **na granicy**. Strona BTC: „Z 95% pewnością za 24 godziny nie
  będzie wyżej niż 49 718,49 USDT … na żywo … trafiło 63 z 80 (78,8%; … 2 dni decyzji)”, a granica
  dotknięcia 95% w górę: 67 z 80 (83,8%); w API pasmo 80%: 40 z 74 (54%), sufit 90%: 40 z 74
  (`/v1/assets/{BTC}/future`, `confident.*.live_*`). Przyczyna: wzrost całego rynku 18–19.12
  (20 z 20 par w górę, BTC +6,5%). Efektywna próba to **2 dni**, więc to nie dowód błędu, ale
  strażnik z założenia reaguje dopiero po ok. 7–19 takich dniach (przyrost CUSUM ≈ 0,16–0,4 na dzień
  wobec progu 2,944, `forecast_ledger.py:62-66`), a nagłówek dalej brzmi „Z 95% pewnością”.
  Uczciwość ratuje liczba „na żywo” obok — **WAŻNE**.
- „Rzadkie ruchy (szansa < 10%) zdarzały się w 2,6% przypadków, a symulacja podawała 1,3%”
  (strona BTC, `future.checked`): ścieżki symulowane **dwukrotnie zaniżają ogony**; strona to
  mówi, ale kalkulator stopu i „szansa dotknięcia” opierają się na tych ścieżkach — DROBNE.

---

## C. Rozjazdy plan ↔ rzeczywistość, które użytkownik może źle zrozumieć

1. **WAŻNE — „dla każdej waluty plan transakcji”** → w praktyce dla 0 walut. Strona to mówi
   („Brak sygnału”), ale strona główna obiecuje „Sygnały teraz” i FAQ „Tylko wtedy, gdy ma
   przewagę” — użytkownik nie dowie się z pierwszego ekranu, że od startu **nie było ani jednego
   sygnału**. (HTML `/`; `GET /v1/signals/history`: `first_settled_at: null`.)
2. **WAŻNE — „pewność modelu 82%” przy stanie rynku.** Strona BTC: „Stan rynku Trend spadkowy
   pewność modelu 82%” (`components/PerspektywaCeny.tsx:108-113`), w dniu +6,5% BTC i 20/20 par
   w górę. To posterior filtru HMM; nie znalazłem żadnego dowodu kalibracji tej liczby
   (`grep -i "posterior|pewność stanu|szansa stanu"` w `docs/praca`, `docs/adr`, `agents/` — tylko
   wzmianka w specyfikacji Mózgu AI, `roadmapa.md:2608`). Próg 60% ze S21 jest spełniony formalnie,
   ale liczba nie jest „nie fałszywa” w sensie właściciela. Podobnie etykieta „kryzys” dla par
   rosnących o 7–11% (HTML `/rynek`: UNI +11,65% „stan rynku: kryzys”) — model nazywa tak stan
   o wysokiej wariancji, użytkownik czyta „krach”.
3. **WAŻNE — Narrator pokazuje „szansę wzrostu 36,5%” agenta gorszego od rzutu monetą.**
   `GET /v1/assets/{BTC}/narrative` (12:00): „Historyczny (analogie): szansa wzrostu 36,5%”.
   Ten agent ma status `experimental`, Brier 0,257 hist. i 0,267 na żywo wobec 0,250
   (strona BTC, karta agenta). Reguła `edge_shown` sprawdza tylko odległość od 50%, nie jakość
   agenta (`llm/_impl/narrator.py:403-407`, `244-252`). Czytelnik widzi „63,5% na spadek” od
   modelu bez przewagi.
4. **WAŻNE — „W prognozach sprawdzonych na żywo ten agent [Model ML] zgadywał kierunek lepiej niż
   zwykła częstość wzrostów”** (strona BTC) przy Brier 0,248 vs 0,250, n = 320 (≈ 16 dni × 20
   skorelowanych par). Próg to 1% różnicy względnej bez testu istotności
   (`components/KartaAgenta.tsx:51-66`, `PROG_TAK_SAMO = 0.01`). To sugeruje przewagę, której
   nie ma dowodu.
5. **WAŻNE — ryzyko „niskie” dla BTC** przy zmienności 1,7× normy i w 91. percentylu z 200 dni
   (`/v1/assets/{BTC}/outlook`: `ratio 1.69`, `percentile 0.912`; assessment `risk.level: "niskie"`,
   `reasons: []`). Reguły ryzyka porównują VaR z progiem z okresu rozgrzewki fuzji
   (`fusion/config/risk.yaml:12-15`), więc BTC rzadko przekroczy próg ustawiony przez altcoiny.
   Etykieta jest technicznie zgodna z regułą, ale sprzeczna z tym, co pokazuje ten sam ekran.
6. **WAŻNE — „Z 95% pewnością”** przy wyniku na żywo 78,8% (B4).
7. **DROBNE — sprzeczne zdania na stronie głównej:** „Krok 4: Ty decydujesz … Nie podpowiadamy, co
   zrobić z pieniędzmi” vs FAQ i `/sygnaly` „Kup albo sprzedaj tylko z przewagą” (HTML `/`).
8. **DROBNE — źródła danych w stopce:** „OKX i Bybit”, a sygnały i tryb cienia używają Binance,
   Deribit, Coinbase, Coin Metrics, DefiLlama, Alternative.me (`stan-pracy.md:41-45`). Coin Metrics
   Community wymaga atrybucji (licencja nie sprawdzona w repo) — do weryfikacji.
9. **DROBNE — liczby ≥ 60% spełniają warunek właściciela formalnie** (S21: `szansaDoPokazania`,
   `edge_shown`), ale warunek ADR-0011 mówi o _skalibrowanej_ pewności; pkt 2–4 powyżej to liczby
   ≥ 60% bez kalibracji albo bez przewagi.

---

## D. Ryzyka

### Pieniądze

- **KRYTYCZNE (warunkowo, gdy S25 zostanie wdrożone i premia wróci ≥ 5%) — instrukcja na prawdziwe
  pieniądze bez ostrzeżenia o ryzyku giełdy, bez wykonania na testnecie i z pierwszą wersją, która
  była błędna.** Recenzja S25 znalazła, że pierwsza wersja kroków dawała ujemne saldo BTC
  „w typowym przypadku” i niewykonalne wyjście (`recenzja-s25.md:41-95`); poprawiono, ale „całej
  kolejności nikt jeszcze nie wykonał na żywo” (`lib/sygnaly.ts:658-659`). Kroki są publiczne
  i pisane trybem rozkazującym („Na Deribit kup …”, „Nie wypłacaj tego depozytu”). Zalecenie:
  nie scalać #397 przed przejściem sekwencji na testnecie Deribit i dopisaniem ryzyka kontrahenta.
- **WAŻNE — wariant Binance:** „Depozyt … co najmniej 2,5× … i dopłata, gdy strata krótkiej nogi
  przekroczy 100%” (`lib/sygnaly.ts:594-598`) wymaga od początkującego czynnego zarządzania
  depozytem przez do 120 dni; pominięcie dopłaty = likwidacja krótkiej nogi i otwarta pozycja spot.
  Przy ~1,4% rocznie na kapitale (B3.3) to złe ryzyko do zysku.
- **DROBNE — Kalkulator stopu** „traktuj jako dolną granicę” jest uczciwy; ogony zaniżone 2× (B4).
- Bot (E14): nie sprawdzałem; `CLAUDE.md` deklaruje tylko papier/testnet.

### Bezpieczeństwo

- **WAŻNE — „aplikacja wyłącznie na użytek właściciela” (ADR-0011:21-22) vs publiczny, indeksowalny
  serwis.** `GET /v1/signals`, `/v1/signals/shadow`, strony `/sygnaly` i aktywów działają bez
  logowania; `robots.txt` zawiera tylko komentarze Cloudflare (bez `Disallow`), brak
  `<meta name="robots" content="noindex">` w HTML `/`. Gdy sygnał się pojawi, będzie to publiczna
  rekomendacja „kup/sprzedaj” z krokami na giełdzie — ryzyko regulacyjne (doradztwo inwestycyjne)
  mimo stopki „To nie jest porada inwestycyjna”.
- ✅ Kontrola dostępu: `GET /v1/admin/users`, `/v1/admin/audit`, `/v1/me`, `/v1/me/strategies` → 401
  bez tokenu. `require_owner` dotyczy własności strategii (IDOR), nie dostępu do aplikacji
  (`http_api/auth.py:9, 207`). Nagłówki: CSP z nonce i `strict-dynamic`, `frame-ancestors 'none'`,
  HSTS 1 rok (curl -I `/`).
- Nie sprawdzone: logowanie Google/passkey, czat (`POST /v1/chat`), ZAP (raport w `a42d3c1`
  deklaruje 0 alertów wysokich).

### Dane

- **WAŻNE — pojedyncze źródła:** kontrakty kwartalne tylko z Binance (dziś), funding carry tylko
  z Bybit, tryb cienia z Binance i darmowych API (DefiLlama, Coin Metrics, Alternative.me) bez
  zapasu. Darmowy Tardis zablokował pobieranie po 3 plikach (S21, `stan-pracy.md:85-88`).
- **DROBNE — przerwa w strumieniu Mózgu AI:** `/v1/brain/data-status`: `started_at
  2026-12-19T11:15:44Z` („proces zbierania działa od 1 h 50 min”, `/mozg`) w środku tygodnia
  pomiaru G20a („tydzień bez dziur”, do 24.12, `docs/produkt/koordynacja.md:185`). Czy restart
  zrobił dziurę — nie sprawdzone.
- Dane do strony świeże (`as_of 13:00Z`, 20/20 par „aktualne”).

### Utrzymanie

- **WAŻNE — koszt dokumentacji i złożoności:** 37 tys. linii dokumentów, `stan-pracy.md` 1504 linie
  z nagłówkiem „Ostatnia aktualizacja: 2026-12-17” mimo wpisów z 19.12 (`stan-pracy.md:6, 114-133`);
  roadmapa ma nieaktualne statusy (np. S12 „⚠️ CI, wdrożenie i sprawdzenie dostępu”,
  `roadmapa.md:216`, a API pokazuje działający ingest Binance). 22 migracje, 3 hipotezy cienia
  z testami na lata, 12 typów, carry z treningiem co 7 dni — dużo ruchomych części dla 0 sygnałów.
- **DROBNE — 9 PR-ów Dependabota z 13.12 otwartych** (#319–#331, `gh pr list`).
- **WAŻNE — Telegram:** bez sekretu cały S5 jest martwym kodem (A6).

---

## E. Ambicja „apka AI”

| Element                                         | Co faktycznie robi                                                                                                                                                             | Wartość                                                                                                                                                                                                                                                             |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Agenci Trend, Reżim, Historyczny, ML (LightGBM) | Szansa wzrostu 24 h; wszystkie ≈ częstość (Brier 0,248–0,267 vs 0,250)                                                                                                         | **Dekoracja w kierunku**; fuzja wybiera `baseline_freq` (`/assessment`)                                                                                                                                                                                             |
| Agent Ryzyko (GARCH/EWMA)                       | Kwantyle 24 h, VaR; pokrycie 89–90% hist. i na żywo                                                                                                                            | **Działa i jest użyteczny**                                                                                                                                                                                                                                         |
| Pasma conformal, granice dotknięcia (S10)       | Pokrycie w teście trzyma; na żywo 2 dni, słabo                                                                                                                                 | Potencjalnie użyteczne, wymaga czasu                                                                                                                                                                                                                                |
| Kalkulator stopu                                | Szansa wybicia szumem                                                                                                                                                          | Użyteczny (z zaniżonymi ogonami)                                                                                                                                                                                                                                    |
| SHAP „Dlaczego?”                                | Wyjaśnia model bez przewagi                                                                                                                                                    | Edukacyjne, nie decyzyjne                                                                                                                                                                                                                                           |
| Narrator / Adwokat diabła (LLM)                 | Teraz szablon: „model językowy wyłączony albo niedostępny” (HTML strony BTC, `narrative.source: "template"`)                                                                   | Dekoracja; dodatkowo pkt C3                                                                                                                                                                                                                                         |
| Czat „Zapytaj rynek”, generator strategii       | Za logowaniem; budżet LLM (W3) czeka na decyzję                                                                                                                                | Nie sprawdzone na żywo                                                                                                                                                                                                                                              |
| Chronos-2, LightGBM na on-chain (S15)           | Przegrały (Chronos 35,7% w teście)                                                                                                                                             | Uczciwie odrzucone                                                                                                                                                                                                                                                  |
| Mózg AI (E20/E21)                               | M0 ⏳, M1–M7 ⬜ (`roadmapa.md` tabela „Ścieżka Mózgu AI”); działa strumień WebSocket 20 par OKX/Bybit (~21 tys. wiad./min, p99 149 ms, `/v1/brain/data-status`) i nagłówki RSS | **Zbieranie danych, zero modeli.** Zasada pewności ≥ 95% (W1) jest bardzo surowa; po ~25 negatywnych eksperymentach na danych godzinowych/dziennych szansa, że dane minutowe przy kosztach detalicznych dadzą przewagę ≥ 95% pewności, jest niska (ocena audytora). |

Podsumowanie E: „AI” w produkcie dziś to statystyka ryzyka (która działa) plus warstwa narracyjna
(wyłączona). Nic z „agentów AI” nie podejmuje trafniejszych decyzji niż częstość historyczna.
To jest zgodne z literaturą, którą projekt sam zebrał (`docs/praca/badanie-kierunek-ai.md`, S15:
„Modele bazowe i agenci LLM nie biją prostych baz”, `stan-pracy.md:24-25`).

---

## F. Rekomendacje (budżet ~0), uszeregowane

### Szybkie (godziny, bez kosztów)

1. **Nie scalać #397 (Deribit) przed testnetem i opisem ryzyka** — przejść sekwencję na
   test.deribit.com (zalecenie recenzji B2), dopisać ryzyko giełdy/kontrahenta, dostępność dla
   klienta z PL/UE i podatki; podać **stopę zwrotu na całym kapitale** i porównanie ze
   stablecoinem/bonami. Wariant Binance: albo podać ~1,4% rocznie na kapitale wprost, albo wyłączyć.
   _Uzasadnienie:_ to jedyny typ, który może się realnie włączyć, i jedyny z prawdziwymi pieniędzmi.
2. **Dziennik + alerty dla kontraktów kwartalnych** (zapis przed faktem, rozliczenie po
   wygaśnięciu). _Uzasadnienie:_ FAQ obiecuje „każdy zapisany i rozliczony publicznie”.
3. **Sekret `telegram` w SOPS** (właściciel, darmowe, ~5 min). Bez tego S5 to martwy kod.
4. **`noindex` + `Disallow: /` na stagingu** albo logowanie właściciela przed `/sygnaly`
   i `/v1/signals*`. _Uzasadnienie:_ ADR-0011 „wyłącznie na użytek właściciela”.
5. **Usunąć liczby bez dowodu:** „pewność modelu X%” stanu rynku (albo skalibrować i pokazać
   trafność), „szansa wzrostu” w Narratorze dla agentów z Brier ≥ punkt odniesienia, zdanie
   „zgadywał lepiej” bez testu istotności (np. test Diebolda-Mariano z obserwacją = dzień).
6. **Prognozy „z X% pewnością”:** do czasu ≥ 30 dni na żywo pisać „w teście trafiało w X%” zamiast
   „z X% pewnością”, a wynik na żywo pokazywać w dniach, nie w parach. Rozważyć szybszy strażnik
   dla nowych prognoz (np. próg niższy w pierwszych tygodniach).
7. **Etykieta „testowy” w nagłówku karty kierunku** (ADR-0011 pkt 4) i wyszarzenie.
8. **Uporządkować dokumenty:** nagłówek `stan-pracy.md`, statusy S9–S25 w roadmapie, komunikaty
   „100% z 3172 wejść” → „~50 rozliczeń bez straty”.

### Duże (dni–tygodnie)

9. **Zatrzymać fabrykę nowych hipotez kierunkowych.** 25 kroków, setki wariantów, zero przewagi;
   każdy kolejny test zwiększa ryzyko fałszywego „zaliczenia”. Zostawić H1–H3 w trybie cienia
   i nie dokładać nowych bez zewnętrznie datowanej preregistracji (np. publiczne zgłoszenie
   GitHub z hashem pliku **przed** pobraniem danych i pisaniem kodu).
10. **Postawić produkt na tym, co działa: narzędzia ryzyka**, a nie „kup/sprzedaj”: zakres 24 h
    i 7 dni, kalkulator stopu (z poprawką ogonów), wielkość pozycji, monitor premii
    kasowo-terminowej i fundingu na kilku giełdach z alertem progu. To da właścicielowi
    codzienną wartość bez udawania przewagi.
11. **Mózg AI: kryteria przerwania przed M2–M3.** Zapisać z góry, po jakim wyniku G20b/G20c
    projekt kończy szukanie przewagi minutowej (np. strategia bez ML nie bije kosztów na 6
    miesiącach zamrożonych → stop), żeby nie powtórzyć ścieżki sygnałów na większą skalę.
12. **Korekta wielokrotnego testowania w strażniku typów** (np. Holm na 12 typach albo wymóg
    n ≥ 100) przed kolejnym treningiem modeli kierunku.

---

## Czego nie sprawdziłem

Działanie czatu i generatora strategii (wymaga POST i logowania), wysyłka Telegram, logowanie
Google/passkey, wydajność na telefonie, bot E14 i executor, kopie zapasowe, faktyczna dziura
w strumieniu G20a, poprawność danych historycznych w plikach ML (nie pobierałem ich), stawki
oprocentowania alternatyw na 12.2026, dostępność Deribit dla klienta z Polski, licencja
Coin Metrics, pełna treść raportów S7–S23 (czytałem wybiórczo: S12, S12b, S24, S25 i streszczenia).

---

## Odpowiedź (asystent, 19.12.2026; decyzja S46)

Właściciel przyjął ustalenia („Tak, zaczynaj”). PR S26 (gałąź `claude/E19-audyt-uczciwe-liczby`,
niezależna recenzja `docs/recenzje/sygnaly-e19-recenzja-s26.md`):

| Ustalenie                              | Stan                                                                                                                                  |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| C1 pusty dziennik                      | strona główna mówi wprost, że dziennik nie ma rozliczonych sygnałów                                                                   |
| C2 „pewność modelu 82%”, „kryzys”      | stan rynku bez liczby, „skrajne wahania”; komunikat ryzyka bez „silnych spadków”                                                      |
| C3 szansa agenta bez przewagi          | lista `DIRECTION_PROVEN` (pusta) dla Narratora, czatu, werdyktu i panelu                                                              |
| C4 „zgadywał lepiej”                   | „lepiej” bez zastrzeżenia dopiero od 5% różnicy Briera, z dopiskiem „bez testu istotności”                                            |
| C5 ryzyko „niskie” przy 91. percentylu | zastrzeżenie przy poziomie ryzyka od 80. percentyla                                                                                   |
| C6, B4 „z 95% pewnością”               | dopiero po 30 dniach decyzji na żywo i przy trafności ≥ obietnica − 2 pkt                                                             |
| C7 sprzeczne zdania                    | „Ty decydujesz” bez „nie podpowiadamy”                                                                                                |
| C8 źródła danych                       | stopka wymienia źródła sygnałów i trybu cienia                                                                                        |
| A8 etykieta „testowy”                  | nad wnioskiem planu, na listach, w tabeli, przy carry                                                                                 |
| B3 carry „100% z 3172”                 | zwrot na całym kapitale, „to arbitraż”, 54 niezależne daty rozliczenia (raport S24), akapit ryzyk (giełda, kraj, podatek, porównanie) |
| B2 preregistracja                      | `docs/praca/preregistracja-zasady.md`: zgłoszenie GitHub z SHA-256 przed danymi                                                       |
| D publiczny staging                    | `noindex` (metadane) i `X-Robots-Tag` (Caddy)                                                                                         |
| F1 #397 przed testnetem                | #397 scalił się przed zaleceniem; kroki widać dopiero przy premii ≥ 5%, plan każe przejść testnet                                     |
| F2 dziennik i alerty kwartalnych       | osobny PR (następny krok S26)                                                                                                         |
| F3 sekret `telegram`                   | czeka na właściciela                                                                                                                  |
| F9–F12 (duże)                          | czekają na decyzję właściciela                                                                                                        |
