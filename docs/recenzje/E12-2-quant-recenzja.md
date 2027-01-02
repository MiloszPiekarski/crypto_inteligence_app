# Recenzja niezależna: E12-2, persona quant, tryb zaawansowany „Surowe liczby” (PR #621)

- **Data:** 02.01.2027
- **Recenzent:** niezależny agent (osobna sesja, tylko odczyt kodu)
- **Gałąź:** `origin/claude/E12-2-quant`, diff `git diff origin/main...origin/claude/E12-2-quant`
- **Zakres:** `apps/web/app/tryb/route.ts`, `apps/web/lib/tryb.ts`, `apps/web/lib/quant.ts`,
  `apps/web/components/SuroweLiczby.tsx`, zmiana `apps/web/app/aktywa/[id]/page.tsx`, testy
  (`lib/quant.test.ts`, `components/SuroweLiczby.test.tsx`, `e2e/tryb.spec.ts`), teksty PL/EN
  i polityka prywatności, `Makefile` (`web-quant-test`), `gates/G12.yaml` (`web-quant`).
  Dla porównania: `app/motyw/route.ts`, `lib/motyw.ts` (`adresPowrotu`), `lib/fakty.ts`,
  `lib/csp.ts`, `services/platform/src/goatcash/agents/_impl/agents.py` (fakty, które agenci
  naprawdę zapisują), `agents/config/agents.yaml`, `http_api/analysis.py` (`listEvidence`),
  `llm/_impl/narrator.py` (`_plain_facts`).
- **Kryteria:** CLAUDE.md, ADR-0011 pkt 2 (żadna szansa w okolicy 50% pokazana jako liczba;
  sygnał tylko przy ≥ 60%), ADR-0012 W1, zastrzeżenie „To nie jest porada inwestycyjna”.

## Podsumowanie

Trasa `/tryb`, eksport CSV/JSON i renderowanie są zrobione porządnie i są wiernym
odpowiednikiem sprawdzonego wzoru `/motyw`. Problemem jest reguła ukrywania faktów agentów
w `faktUkryty` (`lib/quant.ts`): to **lista zakazanych kluczy** zbudowana na podstawie
danych testowych, w których jest tylko 7 z 13 zarejestrowanych agentów. Cztery agenty
działające w produkcji (`baseline_persistence`, `derivatives`, `levels`, `mean_reversion`)
zapisują fakty, które są wprost szansą albo licznikiem równoważnym `n_up / k`, i te liczby
trafiają bez ukrycia do tabeli „Fakty agentów”, do CSV i do JSON. Jedna z nich
(`p_same_direction`) to dosłownie prawdopodobieństwo w okolicy 50%, z którego wprost wynika
ukryte `p_up` agenta. To łamie deklarację PR („ukryte także tutaj i w plikach”) i regułę
ADR-0011 pkt 2.

## Ustalenia

### B1 (blokujące): `p_same_direction` i liczniki równoważne szansie przechodzą przez listę zakazanych kluczy

**Dowód.**

- `apps/web/lib/quant.ts`, `faktUkryty`: ukrywa tylko `n_up`, klucze `prob_*`, klucze
  zawierające `p_up` oraz `logit` / `*_logit`; każdy inny klucz liczbowy zwraca `null`
  (widoczny).
- `/v1/assets/{id}/evidence` zwraca ostatni dowód **każdego** agenta
  (`http_api/analysis.py:100–117`); strona aktywa podaje je wszystkie do `surowe()`
  (`app/aktywa/[id]/page.tsx`, `dowody.data.items`). Rejestr
  (`agents/config/agents.yaml`) ma 13 agentów, w tym `baseline_persistence`, `levels`,
  `derivatives`, `mean_reversion`.
- Fakty z `agents/_impl/agents.py` (gałąź PR), które przechodzą jako liczby:
  - `baseline_persistence` (l. 609–628): `p_same_direction = (same + 1) / (n + 2)` to
    **prawdopodobieństwo powtórzenia kierunku** (w praktyce ok. 0,5), a
    `p_up = p_same` albo `1 − p_same` zależnie od znaku `last_24h_log_return`, który też jest
    widoczny. Czyli ukryte `p_up` (`hidden:no_edge`) da się odczytać wprost z sąsiedniego
    wiersza CSV. Do tego `n_same_direction` / `n_windows` (ta sama częstość).
  - `derivatives` (l. 978–1005): `bucket_up` / `bucket_n`, a `p_up = (bucket_up + 1) /
    (bucket_n + 2)` dokładnie.
  - `levels` (l. 865–905): `support_bounces` / `support_touches` oraz
    `resistance_rejections` / `resistance_touches`; w trybie `support` / `resistance`
    `p_up` to dokładnie ta częstość z poprawką Laplace'a.
- Scenariusz (wartości przykładowe; w danych testowych tego agenta nie ma): quant włącza tryb zaawansowany na BTC, pobiera CSV; wiersz
  `baseline_persistence,…,p_up,,hidden:no_edge` stoi obok
  `baseline_persistence,…,fact:p_same_direction,0.5123…,` i
  `fact:last_24h_log_return,0.0131…,`. Reguła „szansa bez przewagi ukryta” jest pozorna;
  to samo `n_up / k`, które PR ukrywa u `historical` i `baseline_freq`, jest jawne pod
  nazwą `bucket_up / bucket_n` czy `support_bounces / support_touches`.
- Testy tego nie łapią, bo `e2e/fixtures/evidence-BTC.json` (źródło `DOWODY`
  w `test/dane.ts`) zawiera tylko `baseline_50`, `baseline_freq`, `historical`,
  `ml_forecaster`, `regime`, `risk`, `trend`. Test „nic, co tryb zwykły ukrywa, nie jest
  widoczne w trybie zaawansowanym” (`lib/quant.test.ts:112`) porównuje z `opisaneFakty`,
  które ma tę samą lukę (B1 dotyczy też trybu zwykłego, zob. W1), więc zgodność dwóch
  dziurawych reguł nic nie dowodzi.

**Ryzyko listy zakazanych kluczy.** Każdy nowy agent albo nowa wersja agenta z kluczem
typu `p_win`, `hit_rate`, `share_up`, `n_down`, `bucket_up` trafi do tabeli i plików bez
ukrycia i bez żadnego czerwonego testu. Zasada pewności to twardy warunek właściciela,
więc domyślne zachowanie musi być bezpieczne (ukryć), a nie otwarte.

**Proponowana poprawka.**

1. Odwrócić regułę na **listę dozwolonych**: jawny zbiór kluczy liczbowych, które nie są
   szansą ani licznikiem częstości (np. `ema_20_dist`, `adx_14`, `sigma_24h`, `var_95`,
   `k`, `n_windows`, `library_size`, `coef_*` itd.), wszystkie pozostałe liczby ukryte
   z jawnym powodem (np. nowy `ukryte: "unreviewed"` z napisem „ukryte: klucz bez
   przeglądu reguł prezentacji”), żeby nic nie znikało po cichu.
2. Jawnie ukryć (powód `no_edge`, warunki jak dla `n_up`: tylko agent z
   `AGENCI_Z_PRZEWAGA` i częstość ≥ 60% w którąś stronę): `p_same_direction`,
   `n_same_direction`, `bucket_up`, `support_bounces`, `resistance_rejections`.
3. Test, który padnie przy nowym kluczu: dla każdego agenta z `agents.yaml` (albo z
   rozszerzonego pliku danych testowych z prawdziwymi dowodami wszystkich 13 agentów) każdy
   klucz liczbowy ma być albo na liście dozwolonych, albo ukryty. Plus przypadki
   `baseline_persistence`, `derivatives`, `levels` z ukrytym `p_up` i sprawdzeniem, że
   w CSV/JSON nie ma żadnej liczby, z której `p_up` wynika wprost.

### W1 (ważne, poza PR, ale ujawnione przez niego): ta sama luka w trybie zwykłym i w danych dla LLM

**Dowód.** `lib/fakty.ts`, `opisaneFakty`: klucze spoza `OPISY` idą do „szczegółów
technicznych” (`components/KartaAgenta.tsx:339–343`) jako liczba z 4 miejscami; ukrywane są
tylko `p_up_state_*`. `p_same_direction`, `bucket_up`, `support_bounces` są więc już dziś
widoczne na stronie aktywa w trybie zwykłym. `llm/_impl/narrator.py:236–264`
(`_plain_facts`) też przepuszcza te klucze do modelu (filtr `n_up`, `shap_`, `probe`,
`CHANCE_FACT_PREFIXES`).

**Poprawka.** Wspólna reguła (jedna lista dozwolonych dla panelu, trybu zaawansowanego
i `_plain_facts`, albo co najmniej ten sam zbiór kluczy w TS i w Pythonie z testem zgodności).
Jeśli nie w tym PR, to osobne zgłoszenie z etykietą etapu i wpisem w `docs/stan-pracy.md`;
nie wolno zaliczyć `web-quant` bez B1.

### W2 (ważne): testy oparte na niepełnym zbiorze agentów

**Dowód.** Jak w B1: dane testowe mają 7 z 13 agentów; test
`lib/quant.test.ts:112` ma próg `sprawdzone >= 10`, który przechodzi bez żadnego z czterech
brakujących agentów. E2E (`e2e/tryb.spec.ts:142–169`) sprawdza tylko `p_up` oceny
(`hidden:no_edge`) i `j.assessment.p_up === null`, nie fakty.

**Poprawka.** Uzupełnić `evidence-BTC.json` (albo osobny plik) o prawdziwe dowody
`baseline_persistence`, `baseline_vol`, `mean_reversion`, `levels`, `derivatives`,
`ml_forecaster_4h`, `ml_forecaster_7d` ze staging (kontrola `scripts/web_fixtures_check.py`
zostaje) i test z pkt 3 w B1.

### D1 (drobne): `p_up` da się odtworzyć rachunkiem z innych jawnych liczb

**Dowód.** `trend`: `logit` ukryty, ale `coef_ema_20_dist`, `coef_ema_50_slope`,
`coef_adx_directional` i wartości cech są jawne; w danych testowych suma iloczynów daje
ok. 0,14 przy ukrytym `logit` 0,1358 (szansa ok. 53%). `mean_reversion`:
`p_up = Φ(expected_log_return_24h / sd_log_24h)` (`agents.py:725–729`). To wymaga obliczeń
i dotyczy danych, które quant ma prawo widzieć (parametry modelu, rozkład zwrotu, tak jak
kwantyle), więc nie jest to „pokazanie liczby jako pewności”.

**Poprawka.** Bez zmiany kodu; jedno zdanie w `docs/produkt/stan/07.md` (decyzja pkt 19),
że tryb zaawansowany nie ukrywa parametrów i rozkładów, z których szansę da się policzyć,
i dlaczego to zgodne z ADR-0011 pkt 2. Ewentualnie `expected_log_return_24h` / `sd_log_24h`
na tych samych warunkach co `logit`, jeśli właściciel woli ostrzej.

### D2 (drobne): ochrona formuł CSV nie obejmuje tekstu z wiodącą spacją

**Dowód.** `lib/quant.ts`, `komorkaCsv`: apostrof tylko dla `^[=+\-@\t\r]`; tekst
`" =1+1"` dostaje cudzysłowy, ale nie apostrof. Excel nie liczy takiej komórki, niektóre
importery (np. LibreOffice z opcją przycinania spacji) mogą. Wartości tekstowe pochodzą
z kodu agentów (`reason`, `invalidation`, `model`, `analog_NN`), nie od użytkowników, więc
ryzyko jest teoretyczne. Liczby ujemne zostają liczbami (poprawnie), cytowanie RFC 4180
poprawne i sprawdzone niezależnym parserem w teście (`lib/quant.test.ts:21–48, 191–208`).

**Poprawka.** `/^\s*[=+\-@\t\r]/` w warunku apostrofu i przypadek w teście.

### D3 (drobne): pliki w `data:` podwójnie w odpowiedzi strony

**Dowód.** `SuroweLiczby.tsx`: `href={adresDanych(...)}` dla CSV i JSON jest w HTML i w
danych RSC tej samej odpowiedzi, po base64 (+33%). Przy 13 dowodach z faktami to rząd
kilkudziesięciu KB tylko w trybie zaawansowanym (tryb zwykły nie renderuje linków), więc
budżet G12p3 dla zwykłego widoku nie ucierpi.

**Poprawka.** Bez zmiany teraz; przy wzroście liczby agentów rozważyć osobną trasę GET
z `Content-Disposition: attachment`.

### D4 (drobne): brak testu, że tekst z API z HTML zostaje tekstem

**Dowód.** Renderowanie jest bezpieczne (brak `dangerouslySetInnerHTML` i `"use client"`
w diffie; wartości jako dzieci JSX w `wartoscSurowa`), ale żaden test nie sprawdza faktu
tekstowego typu `<img src=x onerror=alert(1)>`.

**Poprawka.** Jeden przypadek w `SuroweLiczby.test.tsx` (brak elementu `img`, tekst widoczny).

## Sprawdzone bez uwag

1. **Trasa `/tryb`** (`app/tryb/route.ts`) jest identyczna z `/motyw` poza nazwą ciasteczka
   i kotwicą:
   - CSRF: 403 przy `Sec-Fetch-Site` innym niż `same-origin` / `none` (także `same-site`)
     i przy `Origin` z innym hostem; brak obu nagłówków przepuszcza (stare przeglądarki,
     `curl`), tak samo jak w `/motyw`. Skutek to tylko zmiana widoku publicznych danych
     w ciasteczku, bez uprawnień, więc akceptowalne. `form-action 'self'` w CSP
     (`lib/csp.ts`) obejmuje formularz.
   - Otwarte przekierowanie: `adresPowrotu` (`lib/motyw.ts:22–32`) bierze tylko
     `pathname + search` z Referer tego samego hosta i odrzuca `//…`; `https://host/\evil`
     po parsowaniu WHATWG daje `//evil` i jest odrzucone; kotwica jest stałą
     (`KOTWICA_TRYBU`), nie z żądania; hash z Referer jest pomijany. E2E sprawdza obcy
     Referer → `/#tryb-zaawansowany`.
   - Wstrzyknięcie nagłówków: `URL` koduje CR/LF w ścieżce procentowo, a `Headers` i tak
     odrzuca znaki sterujące; wartość ciasteczka to tylko `zwykly` albo `zaawansowany`
     (`trybZCiasteczka`).
   - Ciasteczko: `Path=/`, `HttpOnly`, `SameSite=Lax`, rok, `Secure` przy `https:` albo
     `X-Forwarded-Proto: https` (za Caddy). Sfałszowany `X-Forwarded-Proto` może co najwyżej
     dodać `Secure`, a jego brak tylko go zdjąć; bez znaczenia dla tego ciasteczka.
     `Host` za Caddy jest przekazywany bez zmian (jak dla `/motyw`, działającego
     na staging).
2. **`data:` i CSP:** typy tylko `text/csv` i `application/json` (typ w sygnaturze
   `adresDanych`), atrybut `download` z nazwą oczyszczoną do `[A-Za-z0-9]` i cyfr
   (`nazwaPliku`); przeglądarki blokują nawigację najwyższego poziomu do `data:`, a nawet
   otwarty plik nie jest HTML, więc brak ścieżki XSS. CSP nie reguluje pobrań; E2E
   (`e2e/tryb.spec.ts:142`) potwierdza pobranie obu plików i brak błędów CSP (l. 93).
3. **Zastrzeżenie:** pierwszy wiersz CSV `meta,…,disclaimer,<tekst>` i klucz `disclaimer`
   na górze JSON (`wierszeCsv`, `doJson`), sprawdzone w teście jednostkowym i E2E
   („To nie jest porada inwestycyjna”).
4. **Szansa oceny i agentów:** `p_up` oceny przez `szansaDoPokazania` (≥ 60% w którąś
   stronę), `p_up` agentów przez `szansaAgentaDoPokazania` (dziś `AGENCI_Z_PRZEWAGA` pusty,
   więc zawsze ukryte); `prob_*`, `p_up_state_*`, `n_up`, `logit` ukryte z powodem;
   ukrycie jawne (`note` / `hidden`), wartość pusta / `null`. Kwantyle to zwroty, nie
   szanse; `disagreement.js` / `spread` to miary rozbieżności, nie szanse.
5. **Brak nowego JS klienta:** komponent serwerowy, formularz POST, zwykłe `<a download>`.
6. **Czy testy padną bez zabezpieczeń:** tak dla usunięcia sprawdzenia Origin /
   Sec-Fetch-Site (403 w E2E), apostrofu formuł (`komorkaCsv` w teście), ukrycia `logit`,
   `prob_*`, `p_up_state_*`, `n_up` i `p_up` oceny/agentów. Nie dla B1 (W2).
7. Polityka prywatności opisuje `tryb` (i zaległe `motyw`) w PL i EN, z testem
   (`lib/jezyk.test.ts`); cel `web-quant-test` w `Makefile` i `gates/G12.yaml` spójny.

## Werdykt

**Nie akceptuję** w obecnym stanie z powodu B1: tryb zaawansowany, CSV i JSON pokazują
szansę w okolicy 50% (`p_same_direction`) i liczniki równoważne ukrytemu `p_up`
(`bucket_up`/`bucket_n`, `support_bounces`/`support_touches`,
`resistance_rejections`/`resistance_touches`, `n_same_direction`/`n_windows`), wbrew
ADR-0011 pkt 2 i deklaracji samego PR. Po przejściu na listę dozwolonych kluczy (albo co
najmniej jawnym ukryciu tych kluczy z regułą domyślnie ukrywającą nieznane liczby) i teście
na pełnym zbiorze agentów (W2) werdykt zmieni się na „akceptuję z uwagami” (W1 jako osobne
zgłoszenie, D1–D4 do decyzji asystenta). Bezpieczeństwo trasy `/tryb` i eksportu nie
budzi zastrzeżeń.

## Odpowiedź (02.01.2027, asystent; decyzje: `docs/produkt/stan/07.md`, pkt 19 (g)–(j))

Decyzje asystenta, zgoda ogólna właściciela 16.12.2026.

**Poprawione w PR #621:**

- **B1:** `faktUkryty` (`apps/web/lib/quant.ts`) to lista dozwolonych. Bez warunku pokazane są
  tylko klucze z `FAKTY_DOZWOLONE` (jedno miejsce, przy każdym kluczu powód, dlaczego nie jest
  szansą ani licznikiem wyników; przejrzany kod wszystkich agentów: `agents/_impl/agents.py`,
  `ml/_impl/forecaster.py`, `ml/_impl/explain.py`) i udziały / wartości cech SHAP z numerem
  miejsca. Każda inna liczba faktu: nowy powód `unreviewed` („ukryte: klucz bez przeglądu reguł
  prezentacji”, w CSV `hidden:unreviewed`, w JSON `null` i wpis w `hidden`). Pary częstości
  `PARY_CZESTOSCI` (licznik i próba: `historical` `n_up` / `k`, `baseline_freq` `n_up` /
  `n_windows`, `baseline_persistence` `n_same_direction` / `n_windows`, `derivatives`
  `bucket_up` / `bucket_n`, `levels` `support_bounces` / `support_touches` i
  `resistance_rejections` / `resistance_touches`) i szanse w faktach (`p_same_direction`,
  `logit` Trend, `shap_dir_base` ML, czyli logit średniej szansy z danych uczących) pokazane
  tylko na warunkach szansy agenta (potwierdzona przewaga i udział ≥ 60% w którąś stronę;
  dziś żaden agent). Ostrzej niż proponowała recenzja: próba pary jest ukryta razem
  z licznikiem (także `k` i `n_windows` agentów `historical` i `baseline_freq`).
- **W2:** `apps/web/test/dowody-wszystkich-agentow.json`: dowody wszystkich 13 agentów rejestru
  (14 wpisów: `ml_forecaster`, `_4h`, `_7d`) wygenerowane prawdziwym kodem agentów
  (`Evidence.to_contract()`) na danych syntetycznych z helperów testów Pythona (źródło w polu
  `_zrodlo`); dane ze staging nie są dostępne z sesji, a plik `e2e/fixtures/evidence-BTC.json`
  (atrapa E2E i inne testy) został bez zmian. Testy w `lib/quant.test.ts`: rejestr
  `agents.yaml` = agenci w danych; każdy klucz liczbowy ma decyzję (lista dozwolonych albo
  jawne ukrycie; usunięcie jednego klucza z listy daje czerwony test z jego nazwą); klucze B1
  bez liczby w danych, w CSV i w JSON (z powodem); nowy klucz `hit_rate` → `unreviewed`; pary
  widoczne dopiero u agenta z przewagą i przy ≥ 60% (np. `bucket_up` 95 / 865 = 11,1%), a
  `n_same_direction` 598 / 1152 = 51,9% ukryte nawet wtedy. W `SuroweLiczby.test.tsx`: tabela
  dla wszystkich agentów nie zawiera liczb B1 (napis z powodem). **Na starej wersji
  `faktUkryty` pada 8 testów** (6 nowych i 2 zmienione: `k` w tabeli i w CSV).
- **D1:** decyzja zapisana (pkt 19 (h)): parametry i rozkłady, z których szansę da się policzyć
  dopiero rachunkiem (`coef_*` Trend, `expected_log_return_24h` / `sd_log_24h`, udziały SHAP,
  kwantyle) zostają widoczne; ukryte jest to, co samo jest szansą albo licznikiem wyników.
  Wartość bazowa SHAP kierunku (`shap_dir_base`) ukryta, więc logitu ML nie da się złożyć
  z samych udziałów.
- **D2:** `komorkaCsv`: apostrof także po wiodących białych znakach (`/^\s*[=+\-@\t\r]/`),
  przypadki w teście (spacja, tabulator, nowa linia, `  -2`; zwykły tekst `a = b` bez zmian).
- **D4:** test w `SuroweLiczby.test.tsx`: fakt i `invalidation` równe
  `<img src=x onerror=alert(1)>` zostają tekstem (brak elementu `img` i atrybutu `onerror`).

**Przeniesione:**

- **W1:** osobny PR (stan 07, pkt 19 (j)): wspólna reguła dla `lib/fakty.ts`,
  `components/KartaAgenta.tsx` i `llm/_impl/narrator.py` (`_plain_facts`), z niezależną
  recenzją warstwy LLM; inny zakres (tryb zwykły i warstwa LLM) niż ten PR.
- **D3:** bez zmian, zgodnie z propozycją recenzji: pliki `data:` są tylko w trybie
  zaawansowanym włączanym jawnie, a tryb zwykły nie renderuje odnośników (budżet G12p3 bez
  wpływu); wzmianka w `docs/gates/G12.md`.

## Ponowna recenzja (02.01.2027)

- **Zakres:** commit `ca5d4707` na `origin/claude/E12-2-quant`, diff `36bc0d30..ca5d4707`
  (`lib/quant.ts`, `lib/quant.test.ts`, `components/SuroweLiczby.test.tsx`,
  `test/dowody-wszystkich-agentow.json`, `test/dane.ts`, teksty PL/EN, `docs/produkt/stan/07.md`
  pkt 19 (g)–(j), `docs/gates/G12.md`). Porównanie z kodem agentów na tym samym commicie
  (`agents/_impl/agents.py`, `ml/_impl/forecaster.py`, `ml/_impl/explain.py`,
  `agents/config/agents.yaml`). Tylko odczyt kodu; testów nie uruchamiałem, generatora danych
  testowych nie odtwarzałem.

### Ocena poprawek

**B1: usunięte.** `faktUkryty` sprawdza teraz w takiej kolejności: (1) pary częstości agenta
(`PARY_CZESTOSCI`), (2) fakty, które same są szansą (`SZANSE_W_FAKTACH`: `p_same_direction`,
`logit`, `shap_dir_base`), (3) `prob_*` i `*p_up*`, (4) lista dozwolonych
(`FAKTY_DOZWOLONE` + wzory SHAP `_contrib` / `_value`), (5) każda inna liczba dostaje
`unreviewed`. Sprawdziłem:

- **Lista dozwolonych a kod agentów.** Przejrzałem każdy z ok. 75 kluczy z kodem, który go
  zapisuje. Żaden nie jest szansą ani licznikiem wyników:
  - `donchian_pos_168h` i `bb_pctb_20` to położenie ceny w kanale 0–1, `rsi_14` to wskaźnik
    0–100, `kalman_gain` to parametr filtru;
  - `support_strength` / `resistance_strength` to `level.touches`, czyli liczba pivotów
    w poziomie, a nie wynik dotknięć z `touch_reactions`;
  - `t_stat`, `fit_samples`, `n_pairs`, `n_returns`, `steps_observed`, `library_size` to
    liczebności i statystyki bez kierunku.

  Wszystko, co jest szansą albo licznikiem wyników, jest w krokach (1)–(3):
  - `n_up` / `k`, `n_up` / `n_windows`, `n_same_direction` / `n_windows`;
  - `bucket_up` / `bucket_n`;
  - `support_bounces` / `support_touches`, `resistance_rejections` / `resistance_touches`;
  - `p_same_direction`, `logit`, `shap_dir_base`;
  - `prob_*`, `p_up_state_*`.
- **Kolejność jest odporna na pomyłkę na liście.** Dopisanie klucza z pary albo
  `p_same_direction` do `FAKTY_DOZWOLONE` nic nie zmienia, bo pary i szanse mają
  pierwszeństwo. `n_windows` jest dozwolone tylko poza parą (`baseline_vol`), co pokazuje test.
  `Object.hasOwn` na liście dozwolonych chroni przed kluczami typu `constructor`.
- **Bezpieczne domyślnie także przy nowych nazwach agentów.** `PARY_CZESTOSCI` jest kluczowane
  nazwą agenta, a nie rodzajem (`kind`). Nowy wariant, np. `historical_4h` albo
  `derivatives_4h` (jak `ml_forecaster_4h`), nie trafi do par, ale jego `n_up`, `k`,
  `bucket_up`, `bucket_n`, `support_*` nie są na liście dozwolonych, więc dostaną
  `unreviewed`. Jedyny wyjątek to `n_windows`, które samo nic nie zdradza.

**W2: usunięte.**

- `test/dowody-wszystkich-agentow.json` ma 14 wpisów: wszystkie nazwy z `agents.yaml`,
  w tym trzy horyzonty ML.
- Test porównuje zbiór agentów z rejestrem (wyrażenie regularne na `agents.yaml`), więc nowy
  agent bez dowodu w danych zatrzyma CI.
- Pokrycie kluczy sprawdziłem skryptem: zebrałem wszystkie dosłowne klucze faktów z
  `agents.py` (`facts["…"]` i słowniki `facts = {…}` / `facts |= {…}`) i porównałem z danymi.
  - Jedyny klucz z kodu, którego nie ma w danych, to `no_direction` z gałęzi
    `baseline_persistence` bez kierunku. To tekst, nie liczba.
  - Pozostałe gałęzie warunkowe dają tylko podzbiory kluczy, które dane już mają: GARCH
    w `risk`, brak wsparcia lub oporu w `levels`, brak OI w `derivatives`, brak `kappa_*`
    i prognozy w `mean_reversion`, brak `_value` w SHAP.
  - Klucze z f-stringów (`coef_{name}` z 6 stałych nazw, `prob_{label}`,
    `p_up_state_{label}`, `analog_{n:02d}`) są pokryte: wszystkie `coef_*` są w danych
    i na liście, dwa prefiksy szans są ukryte regułą (3), `analog_*` to tekst.
  - Fakty ML (`forecaster.facts` + `explain.shap_facts`) są w danych w całości.
- **Szczelność testu decyzji.** Test „każdy klucz liczbowy ma decyzję” dubluje listy z kodu
  w `jawnieUkryty`, zamiast wołać `faktUkryty`. Mimo to usunięcie pary albo szansy z kodu
  wywraca test `KLUCZE_B1` (oczekuje `no_edge` w tabeli, CSV i JSON). Nowa, nieprzejrzana
  liczba jest ukryta niezależnie od testu (krok 5). Czego żaden test nie złapie: świadomego
  dopisania szansy o nowej nazwie do `FAKTY_DOZWOLONE`. To cecha każdej listy dozwolonych;
  chroni przed tym wymagany powód przy kluczu i przegląd PR.

**D1, D2, D4: załatwione.**

- D1: decyzja (h) w `07.md` pkt 19.
- D2: `komorkaCsv` używa teraz `/^\s*[=+\-@\t\r]/` (`lib/quant.ts:402`).
- D4: test z `<img src=x onerror=alert(1)>` sprawdza brak `img` i `[onerror]`.

**D3:** bez zmian, uzasadnione w (i). **W1:** odłożone jawnie do osobnego PR w (j).

### Nowe ustalenia

**N1 (drobne): uzasadnienie ukrycia `shap_dir_base` jest nieprawdziwe.**

- Komentarz przy `shap_dir_rest` (`lib/quant.ts`, „bez ukrytego `shap_dir_base` szansy
  z nich nie da się złożyć”) i zdanie o tym w (h) nie zgadzają się z danymi. Wartość bazowa
  to średni logit z danych uczących, czyli praktycznie 0.
- W danych testowych: `shap_dir_base` wynosi 0,0005 (4 h), 0,0016 (7 d) i −0,06 (24 h).
  σ(Σ `_contrib` + `shap_dir_rest`) daje szansę przed kalibracją 0,4543 przy pełnej 0,4544
  (4 h) i 0,4440 przy 0,4444 (7 d). Ukrycie bazy niczego więc realnie nie chroni.
- Nie zmienia to werdyktu. Po kalibracji izotonicznej `p_up` różni się od tej liczby
  (0,462 / 0,565 / 0,546), a obliczenie z udziałów to ta sama klasa co D1, przyjęta w (h).
  Udziały SHAP są też od G8p2 w panelu „Dlaczego?” w trybie zwykłym.
- Poprawka: uczciwie przeredagować komentarz i zdanie w (h), np. „udziały SHAP kierunku
  z bazą ≈ 0 dają logit przed kalibracją rachunkiem (suma i σ); przyjęte jak w (h),
  bo to nie jest skalibrowane `p_up` i wymaga obliczenia”. Ewentualnie ukryć `shap_dir_rest`
  na warunkach `logit`, jeśli właściciel woli ostrzej.

**N2 (drobne): teksty faktów przechodzą bez warunku.**

- `faktUkryty` zwraca `null` dla każdej wartości nieliczbowej (`typeof w !== "number"`),
  więc dla tekstów reguła „domyślnie bezpiecznie” nie obowiązuje.
- Dziś nie ma przecieku. Wszystkie teksty w danych i w kodzie to identyfikatory, znaczniki
  czasu, etykiety i stałe zdania: `model`, `regime`, `method`, `mode`, `bucket`, `overheat`,
  `*_kind`, `reason`, `no_direction`, `analog_NN`, hashe.
- Przyszły agent może jednak zapisać szansę tekstem (np. `reason: "p=0,52"`), a ten
  przejdzie do tabeli, CSV i JSON.
- Poprawka (do tego PR albo do W1): teksty też przez listę dozwolonych kluczy i wzorów
  (`analog_\d{2}`, `shap_*_feature`), albo test na danych wszystkich agentów, że żaden
  tekst faktu nie zawiera liczby z przecinkiem lub kropką dziesiętną poza znanymi kluczami
  (znaczniki czasu, hashe).

**N3 (drobne): dostęp do obiektów reguł bez `Object.hasOwn`.**

- `PARY_CZESTOSCI[agent] ?? []` dla nazwy agenta w rodzaju `constructor` albo `toString`
  zwraca funkcję z prototypu, a `.find` rzuca wyjątek i wywraca render strony.
  `SZANSE_W_FAKTACH[klucz]` dla `constructor` daje wartość prawdziwą, ale skutkiem jest
  tylko ukrycie.
- Nazwy agentów i klucze faktów pochodzą z własnego kodu, więc ryzyko jest teoretyczne.
- Poprawka: `Object.hasOwn(...) ? … : []` albo obiekty `Object.freeze(Object.assign(Object.create(null), …))`,
  spójnie z `faktDozwolony`.

**N4 (drobne, dokumentacja):** opisy mówią „13 agentów”, a test i dane mają 14 wpisów
(`expect(rejestr).toHaveLength(14)`). `07.md` (g) wyjaśnia to („14 wpisów: trzy horyzonty
ML”), ale commit i `_zrodlo` mówią o 13. Warto ujednolicić.

### Nowy werdykt

**Akceptuję z uwagami.** B1 i W2 są usunięte. W trybie zaawansowanym, w CSV i w JSON żadna
liczba, która sama jest szansą albo licznikiem wyników, nie jest pokazana bez warunku ≥ 60%
i potwierdzonej przewagi agenta. Nieznane liczby są domyślnie ukryte z jawnym powodem, a
dane testowe pokrywają wszystkie liczbowe klucze faktów z kodu agentów. N1–N4 to drobne
uwagi do decyzji asystenta; N1 (uczciwy opis) warto poprawić przed scaleniem, bo to zapis
decyzji w dokumentacji. Warunek bez zmian: W1 (ta sama luka w trybie zwykłym
i w `_plain_facts`) musi mieć osobny PR z niezależną recenzją warstwy LLM, zgodnie z
pkt 19 (j), i wpis w `docs/stan-pracy.md` jako otwarta sprawa.

## Odpowiedź na ponowną recenzję (02.01.2027)

- **N1:** komentarze w `lib/quant.ts` przy `shap_dir_base` i `shap_dir_rest` przeredagowane:
  baza jest ukryta, bo sama jest szansą, ale ukrycie nie chroni przed rachunkiem z udziałów
  SHAP; to ta sama klasa co D1 (`07.md` pkt 19 (h) i (k)).
- **N2:** tekst faktu z liczbą dziesiętną (`0.53`, `0,53`) albo procentem (`53%`) jest ukryty
  jako `unreviewed` (`LICZBA_W_TEKSCIE`); test sprawdza przykłady i to, że żaden tekst faktu
  w danych wszystkich agentów nie jest dziś ukryty tą regułą.
- **N3:** `Object.hasOwn` przy `PARY_CZESTOSCI` i `SZANSE_W_FAKTACH`; test z nazwami
  `constructor`, `__proto__`, `toString`, `hasOwnProperty`.
- **N4:** opis danych testowych: 14 wpisów rejestru (13 agentów, `ml_forecaster` w trzech
  horyzontach).
- Testy N2 i N3 padają na wersji sprzed tej odpowiedzi (2 z 2), po poprawce 30/30 w plikach
  quant, vitest całość 906 passed.
