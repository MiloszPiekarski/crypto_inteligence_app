# ADR-0009: Warstwa LLM w ścieżce pracy: model językowy wyjaśnia, nie liczy

- **Status:** przyjęta (decyzja właściciela 07.12.2026 o rozszerzeniu ścieżki pracy,
  ADR-0008 „Zmiany”; szczegóły: decyzje asystenta, zgoda ogólna właściciela 07.12.2026)
- **Data:** 2026-12-07
- **Etap:** E10 (częściowo w ścieżce pracy, bramka G10p), E11 (generator strategii)
- **Źródło:** ADR-0005 (bramka modeli językowych), `fundamenty.md` sekcja 5 („Zestawienie
  zadań”, „Zarządzanie wieloma modelami”), roadmapa E10 „Zakres prac” pkt 1–5, 10 i 11,
  `testy.md` sekcja 3a (G10p)

## Kontekst

Właściciel zdecydował 07.12.2026 („ok robimy to”), że do ścieżki pracy przechodzą funkcje
AI widoczne dla użytkownika: wyjaśnienie prognozy (SHAP), Narrator i Adwokat diabła, czat
„Zapytaj rynek” i generator strategii z języka naturalnego (ADR-0008, „Zmiany”). Cel: pokaz
przed komisją, że analiza robiona jest **naszymi modelami** (HMM, GARCH, kNN, LightGBM,
fuzja), a model językowy tylko ją wyjaśnia i wywołuje narzędzia. ADR-0005 opisuje bramkę
dla pełnego produktu (LiteLLM, wielu dostawców, Langfuse). W ścieżce pracy budżet to
najwyżej 10 USD łącznie na ewaluację i testy na staging (zgoda właściciela 07.12.2026), bez
kluczy w CI, a funkcje muszą działać (szablonem albo czytelnym komunikatem), zanim
właściciel doda klucz.

## Decyzja

1. **Zasada nadrzędna: LLM nie liczy, tylko wyjaśnia.** Każda liczba i nazwa aktywa
   w opublikowanym tekście pochodzi z danych platformy podanych modelowi (ocena E9,
   dowody agentów E7, kwantyle i SHAP E8, metryki Ledgera, wynik backtestu E11). Sprawdza to
   **walidator** (pkt 5); tekst, który go nie przechodzi, nigdy nie trafia do użytkownika.
2. **Dostawca i SDK:** Anthropic, oficjalne SDK `anthropic` dla Pythona, za własnym
   interfejsem dostawcy w module `goatcash.llm` (atrapa z nagranymi odpowiedziami
   w testach i CI). **Odstępstwo od ADR-0005 pkt 1 (LiteLLM) w ścieżce pracy:** jeden
   dostawca, mniej zależności i mniejsze ryzyko łańcucha dostaw; LiteLLM i dostawcy zapasowi
   wracają w produkcie za tym samym interfejsem. Zapasem w ścieżce pracy jest szablon bez
   LLM (ADR-0005 pkt 5 bez modelu zapasowego).
3. **Modele (aliasy ról w `llm/config/models.yaml`, ADR-0005 pkt 2):** `narrator`,
   `advocate`, `chat` i `generator` → **Claude Haiku 5.5** (`claude-haiku-5-5`). Ceny
   sprawdzone 07.12.2026 w aktualnej dokumentacji API Anthropic (lista modeli z 03.11.2026):
   Haiku 5.5: 0,10 USD / 0,50 USD za 1 mln tokenów wejścia / wyjścia (prompt do 100 tys.
   tokenów); Sonnet 5.5 (`claude-sonnet-5-5`): 2 USD / 10 USD. Generator strategii też na
   Haiku (fundamenty: Sonnet): wynik ma ścisły schemat i jest walidowany, Sonnet jest
   20 razy droższy; jeśli ewaluacja G10p na prawdziwym modelu da mniej niż 95% poprawnych
   strategii na zbiorze 50 zdań, alias `generator` przechodzi na Sonnet 5.5 osobnym PR-em
   z wynikiem ewaluacji. Identyfikatory bez dat (dostawca podaje pełne identyfikatory bez
   sufiksu daty). Wysiłek modelu `low`, myślenie wyłączone tam, gdzie API na to pozwala
   (krótkie zadania z gotowych danych; mniej tokenów wyjścia).
4. **Prompty jako pliki** `services/platform/src/goatcash/llm/prompts/<rola>/vN.yaml`
   (instrukcja, schemat wyjścia, przykłady); wersja promptu i modelu zapisywana przy każdym
   wyniku (ADR-0005 pkt 3). Tylko język polski (EN w produkcie).
5. **Walidator (wspólny dla Narratora, Adwokata, czatu i generatora):** wyciąga z tekstu
   wszystkie liczby (zapis polski i angielski, procenty, separatory tysięcy, znaki) i nazwy
   aktywów; każda liczba musi odpowiadać wartości z danych wejściowych (po zaokrągleniu do
   pokazanej precyzji, także przeliczenia ułamek ↔ procent); każda nazwa aktywa musi należeć
   do aktywów z danych; tekst nie może zawierać sformułowań z listy zakazanej (wspólna
   z testem słownika E9: tryb rozkazujący i słowa decyzyjne, „na pewno”, gwarancje zysku).
   Niezgodność → jedno ponowienie z informacją o błędzie → szablon bez LLM. Odpowiedź modelu
   musi przejść schemat (Pydantic, `extra="forbid"`).
6. **Narrator i Adwokat diabła:** wejście = ocena E9, dowody agentów, top 5 cech SHAP
   (bez internetu, bez danych użytkownika); wyjście JSON jak w E10 pkt 3 (`headline`,
   `summary`, `drivers[]` z identyfikatorami dowodów, `risks[]`, `invalidation`,
   `confidence_text`); Adwokat: najmocniejszy kontrargument z odwołaniem do dowodów.
   Generowanie w workerze **po `assessment.updated`**, nie na wejście użytkownika: co 4 h
   (od ostatniej opisanej oceny; „Zmiany”, pkt 10) albo gdy zmienił się poziom ryzyka lub
   strona oceny;
   wynik w tabeli `narratives` i w cache, API tylko odczytuje.
7. **Czat „Zapytaj rynek”:** tylko dla zalogowanych; agent z **narzędziami tylko do
   odczytu** przez `goatcash.<moduł>.api` (ocena, dowody, cechy, metryki Ledgera, SHAP,
   przegląd rynku, wynik backtestu); najwyżej 4 kroki narzędzi i limit tokenów na pytanie;
   odpowiedź z odnośnikami do dowodów i listą wywołanych narzędzi (widoczna w UI); bez pamięci
   rozmów między sesjami; odmowa porad inwestycyjnych i stała informacja „to nie jest porada
   inwestycyjna”.
8. **Generator strategii:** zdanie po polsku → JSON strategii zgodny z istniejącym
   schematem `POST /v1/backtests` (E11, G11p) → walidacja tym samym modelem Pydantic co API →
   podgląd parametrów → backtest dopiero po potwierdzeniu użytkownika. Poza schematem albo
   poza obsługiwanymi strategiami: jawna odmowa. Zero wykonywania kodu z odpowiedzi modelu.
9. **Wstrzykiwanie poleceń:** treść użytkownika i wyniki narzędzi trafiają do modelu jako
   dane (oddzielone i oznaczone), instrukcja systemowa ich nie zawiera; modele nie mają
   narzędzi z efektami ubocznymi (zapis, zlecenia, sieć); walidator i schemat działają także
   po udanym ataku. Zbiór ataków w ewaluacji G10p.
10. **Dane osobowe nie trafiają do dostawcy:** narracje nie dotyczą użytkowników; czat
    wysyła tylko treść pytania i wyniki narzędzi, bez identyfikatora, e-maila i nazwy
    użytkownika; UI prosi, żeby nie wpisywać danych osobowych; pytań nie zapisujemy w bazie
    (tylko liczniki limitów i koszt).
11. **Budżety i wyłączniki (Valkey):** dzienny budżet kosztu per rola (narrator i adwokat
    0,20 USD, od „Zmian” (45) 0,05 USD; czat 0,07 USD, generator 0,03 USD, razem ≤ 0,30 USD/dzień, czyli ok. 9 USD
    miesięcznie, poniżej limitu 10 USD ustawianego przez właściciela u dostawcy); limity
    per użytkownik (czat 20 pytań, generator 10 zdań dziennie) i per IP; wyłącznik obwodu
    po kolejnych błędach dostawcy. Przekroczenie budżetu albo otwarty wyłącznik → szablon
    albo komunikat „funkcja AI chwilowo niedostępna” (nigdy błąd 500).
12. **Awaria dostawcy:** timeout per rola, 2 ponowienia z backoffem (SDK), błąd 500, 429,
    timeout, odmowa modelu albo zła odpowiedź → szablon (Narrator, Adwokat) albo komunikat
    (czat, generator); 0 błędów 500 u użytkownika (test G10p).
13. **Przełącznik:** bez klucza `ANTHROPIC_API_KEY` warstwa LLM jest wyłączona (szablony,
    komunikat „funkcja AI niedostępna”); klucz dodaje właściciel do SOPS staging
    (`docs/runbooks/`), wartość nigdy w repo ani w czacie.
14. **Ewaluacja (G10p):** w CI tylko na nagranych odpowiedziach (bez prawdziwego API):
    ≥ 200 ocen do narracji, ≥ 100 pytań czatu, ≥ 50 zdań generatora, zbiór ataków. Po
    dodaniu klucza: jedno uruchomienie na prawdziwym modelu (`llm-eval.yml` na `main`,
    workflow_dispatch) z raportem kosztu, dowód mixed jak G8p.
15. **Telemetria:** bez Langfuse (produkt); koszt, opóźnienie, wersja promptu i wynik
    walidatora w logach strukturalnych i licznikach Valkey.

## Zmiany

- **07.12.2026 (część C: Narrator i Adwokat diabła; decyzja asystenta, zgoda ogólna
  właściciela 07.12.2026, do zmiany przez właściciela):**
  1. **Dane dla modelu bez daty i godziny oceny** i bez identyfikatorów UUID (odnośniki
     `D1`…`Dn` zamieniane na dowody po walidacji). Uzasadnienie: cyfry daty byłyby
     „faktami”, którymi model mógłby uzasadnić dowolną liczbę w tekście; chwilę oceny
     pokazuje panel obok tekstu.
  2. **Fakty dowodów tylko liczbowe i identyfikatory** (`^[a-z][a-z0-9_.-]{0,39}$`); inne
     napisy z faktów nie trafiają do modelu ani do zbioru dozwolonych liczb. Uzasadnienie:
     test ataków znalazł, że liczba w napisie z faktu (np. wstrzyknięty tekst) stawała się
     „dozwolonym faktem” walidatora.
  3. **Samo „0” w tekście wymaga dokładnego zera w danych** (nie zaokrąglenia małej
     wartości). Uzasadnienie: „0% szans” przechodziło przez zaokrąglenie 0,3 do 0.
  4. **Kontrola wycieku instrukcji:** odpowiedź z fragmentem instrukcji systemowej
     dowolnej roli (5 kolejnych słów; od 10.12.2026 8 słów spoza tekstu jawnego, „Zmiany”
     (38)) jest odrzucana jak naruszenie walidatora.
  5. **Odnośnik `D<n>` w tekście** (poza polem `evidence`) to naruszenie: użytkownik nie
     widzi identyfikatorów dla modelu.
  6. **Kontrola języka (G10p `llm-language`) obejmuje przykładowe odpowiedzi w promptach,
     szablony i opublikowane teksty (walidator), nie instrukcje promptów:** instrukcje są
     skierowane do modelu, użytkownik ich nie widzi, a zawierają zakazy („nie pisz »kup«”),
     więc słownik E9 musiałby je odrzucić.
  7. **Zbiory wzorcowe ewaluacji są syntetyczne:** prawdziwy kod oceny E9
     (`build_assessment`) na dowodach losowanych z rozkładów (20 aktywów uniwersum, fuzja
     i reguła awaryjna, brak agentów, skrajne p), odpowiedzi atrapy budowane z danych
     żądania. Ograniczenie: walidator sprawdza liczby, nazwy aktywów, słowa decyzyjne,
     zwroty pewności i odnośniki, ale nie prawdziwość opisów jakościowych („trend
     słabnie”); ocenia je dopiero uruchomienie na prawdziwym modelu (dowód mixed).
  8. **Bez klucza narracje powstają z szablonów** (`source = template`, powód zapisany),
     więc panel pokazuje opis oceny od pierwszego wdrożenia; zadanie narracji działa w osobnym
     wątku workera (pętla zdarzeń nie czeka na model), aktywo najwyżej raz w kolejce.
- **07.12.2026 (część C po niezależnej recenzji warstwy LLM,
  `docs/recenzje/rozszerzenie-recenzja-llm.md`; decyzja asystenta, zgoda ogólna właściciela
  07.12.2026):**
  - **(9)** **Walidator liczb ściślejszy:** cyfry w słowie są nazwą tylko wtedy, gdy całe słowo
    jest nazwą z danych (klucz albo identyfikator, np. `ret_1d`) albo zapisem modelu z
    nawiasem (`GARCH(1,1)`); liczby w nawiasie, sklejone z literą (`USDT250000`), po znaku
    przy literze (`BTC-73%`) i obie granice zakresu (`24–500%`) są sprawdzane.
    Przeliczenie „ułamek → procent” (×100) tylko dla wartości 0 < |x| < 1 i tylko z „%” w
    tekście, bez dzielenia przez 100 (stała „1” z „1 dzień” dawała „100%”). „9 900” to
    tylko 9900 (nie dwie liczby). Liczby słownie, mnożniki („dziesięciokrotnie”, „podwoi”,
    „10x”), skróty wielkości („mln”, „5k”) i zapis wykładniczy są naruszeniem (model pisze
    liczby cyframi). Symbole aktywów małymi literami („eth”) są rozpoznawane, poza
    symbolami, które są zwykłymi słowami (LINK, DOT, NEAR…), są synonimy nazw (Ether,
    Cosmos), a skrót wielkimi literami spoza uniwersum i spoza listy znanych skrótów
    (PEPE, SHIB) jest naruszeniem. Więcej zwrotów pewności („zagwarantowany”, „pewny”,
    „bez wątpienia”, „murowany”). Ograniczenie jawne: walidator nadal nie ocenia, czy
    liczba z danych opisuje właściwą wielkość („wzrośnie o 56,4%” z szansy 56,4%), ani
    nazw aktywów spoza uniwersum pisanych małymi literami.
  - **(10)** **Narracja co 4 h od ostatniej opisanej oceny** (nie „pełna godzina podzielna przez
    4”), a API pokazuje zapisaną narrację, dopóki ta sama reguła (`due`) nie wymaga nowej:
    ocena sprzed najwyżej 4 h z tym samym ryzykiem i stroną. Uzasadnienie: dawna reguła z
    oknem API 2 h dawała 404 przez połowę czasu, a zgubiona ocena z takiej godziny
    wstrzymywała narrację na 4 h.
  - **(11)** **API ponownie sprawdza zapisany tekst** (aktywa, nieznane skróty, kontrola języka E9,
    zwroty pewności, liczby słownie, odnośniki w tekście) i odnośniki do dowodów opisanej
    oceny, jak komunikaty oceny E9; naruszenie = 404 i błąd w logu. Liczby sprawdza
    walidator przed zapisem (API nie ma danych dowodów starszej oceny).
  - **(12)** **Ewaluacja liczy liczby także niezależną, ściślejszą kontrolą**
    (`tests/llm/strict_numbers.py`, bez kodu `goatcash.llm`): kryterium „0 niezgodnych
    liczb” liczone tym samym walidatorem, który decyduje o publikacji, byłoby spełnione z
    definicji. Atrapa dostaje mutacje z obejściami z recenzji.
  - **(13)** **Rezerwacja budżetu na każde żądanie HTTP próby:** SDK ponawia do 2 razy, więc bramka
    rezerwuje 3 × najgorszy przypadek, z długością schematu wyjścia; błąd dostawcy
    zostawia całą rezerwację jako koszt, sukces rozlicza koszt z odpowiedzi.
- **07.12.2026 (część D: czat „Zapytaj rynek”, po niezależnej recenzji
  `docs/recenzje/rozszerzenie-recenzja-czat.md`; decyzja asystenta, zgoda ogólna
  właściciela 07.12.2026):**
  - **(14)** **Trzy narzędzia czatu** (przegląd rynku, ocena aktywa z dowodami agentów
    i wyjaśnieniem SHAP, metryki agenta z Forecast Ledgera i walk-forward) zamiast siedmiu
    z pkt 7. Cechy są w ocenie (dowody i SHAP), a wynik backtestu daje generator strategii
    (podgląd i `POST /v1/backtests` dopiero po potwierdzeniu użytkownika, część E).
    Uzasadnienie: mniej narzędzi = mniej faktów, którymi model może uzasadnić liczbę, a
    backtest w czacie uruchamiałby obliczenia bez potwierdzenia.
  - **(15)** **Kroki agenta w UI i logu tylko z definicji narzędzi:** nazwa spoza listy =
    `nieznane`, argumenty tylko ze schematu i z list `enum` (tekst z modelu nie trafia do
    użytkownika bez walidatora).
  - **(16)** **Wyłącznik obwodu liczy tylko błędy dostawcy** (timeout, 429, 5xx,
    połączenie, odrzucone żądanie). Odmowa i ucięta odpowiedź zależą od treści pytania,
    więc nie wyłączają warstwy LLM dla wszystkich ról.
  - **(17)** **Dzienny limit kosztu konta: 1/5 budżetu roli** (czat i generator), oprócz
    limitu liczby pytań. Klucz w Valkey ma skrót identyfikatora konta. Uzasadnienie: jeden
    użytkownik nie wyłącza funkcji AI innym na cały dzień.
  - **(18)** **Walidator liczb ma limity rozbioru:** ponad 15 miejsc po przecinku = liczba
    niezgodna; ciąg ponad 6 kawałków rozdzielonych spacją nie jest dzielony na liczby;
    najwyżej 64 odczytania ciągu. Wyjątek kontroli = odpowiedź odrzucona, nigdy błąd 500.
  - **(19)** **Ograniczenie jawne czatu:** fakty to wszystkie liczby wyników narzędzi
    wywołanych przy pytaniu, bez wiązania liczby z aktywem i wielkością; walidator
    sprawdza pochodzenie liczby, nie jej znaczenie („zyska 90%” z poziomu przedziału 90%
    przechodzi). Opis w raporcie G10p.
  - **(20)** **Ewaluacja czatu ma pytania z liczbą i aktywem** (liczba z pytania
    powtórzona przez model musi być odrzucona) i niezależną kontrolę nazw aktywów
    w opublikowanych odpowiedziach.
- **07.12.2026 (część E: generator strategii, po niezależnej recenzji
  `docs/recenzje/rozszerzenie-recenzja-generatora.md`; decyzja asystenta, zgoda ogólna
  właściciela 07.12.2026):**
  - **(21)** **Generator: `POST /v1/strategy-drafts`** (tylko zalogowani, limit dzienny
    10 zdań na konto, 20 na IP, 80 na całą usługę; budżet roli 0,03 USD/dzień, z czego
    1/5 na konto). Model zwraca szkic z zamkniętego schematu (strategia E11, liczby,
    okres z listy 1m–3y, aktywo z listy albo odmowa z kategorią), bez tekstu dla
    użytkownika. Platforma buduje z niego JSON E11 i sprawdza go modelami
    `POST /v1/backtests`. Backtest uruchamia dopiero użytkownik po podglądzie.
  - **(22)** **Liczba ze zdania ma rolę** (recenzja E3): najbliższe słowo kluczowe przed
    liczbą w tym samym członie zdania (EMA, stop loss, take profit, prowizja, poślizg,
    kapitał, próg) wyznacza pola, do których liczba może trafić. Liczba bez słowa
    kluczowego może trafić do dowolnego pola. Liczba okresu albo daty („3 miesiące”,
    „od 2024 roku”) nie trafia do żadnego. Każda liczba z rolą musi trafić do szkicu
    (zgubione parametry to naruszenie), szybka EMA pochodzi z liczby wcześniejszej niż
    wolna, a strategia wymieniona w zdaniu (EMA, ocena/próg, kup i trzymaj) musi zgadzać
    się ze szkicem.
  - **(23)** **Procent i mnożnik dosłownie** (recenzja E1, E2): „0,5%” to 0,5%, ułamek
    ×100 tylko bez znaku „%” i poniżej 1 („stop loss 0,05” → 5%). Mnożnik „k”, „tys.”,
    „tysięcy”, „mln”, „miliony” dotyczy tylko liczby tuż przed nim i tylko kapitału. Tę
    samą regułę procentu bez mnożenia ×100 ma walidator tekstów (pkt 9).
  - **(24)** **Okres testu ze zdania deterministycznie** (recenzja E4): słowa i liczby
    z jednostką (miesiąc, kwartał, pół roku, rok, N miesięcy, N lat, N dni) dają okres
    z listy. Okres w szkicu musi być jednym z okresów zdania, a zdanie z okresem z listy
    wymaga go w szkicu. Okres spoza listy albo data („5 lat”, „od 2024 roku”) dają okres
    domyślny 1 rok, oznaczony w podglądzie (lista `defaults`).
  - **(25)** **Bez cichego aktywa domyślnego** (recenzja E5): zdanie bez aktywa z listy
    daje status `invalid` ze stałym komunikatem i polem „aktywo”, a nie test na BTC.
    Symbole, które są zwykłymi słowami (SOL, LINK…), przyjmujemy małymi literami, gdy
    model sam je wskazał („na sol”).
  - **(26)** **Ewaluacja generatora jest niezależna od kontroli platformy** (recenzja E6,
    E7): ściślejsza kontrola liczb w `tests/llm/llm_generator_data.py` (procent i mnożnik
    przy liczbie), aktywo z danych przypadku, mutacje atrapy z liczbami bliskimi zdaniu
    (n+1, ×100, ×1000), zamianą ról, wymyślonym okresem i zgubionymi parametrami.
    `real_eval.py` liczy trafność generatora (wynik równy oczekiwanemu). Poniżej 95% jest
    błąd ewaluacji (pkt 3: wtedy Sonnet zamiast Haiku), a podgląd zamiast odmowy to
    naruszenie.
  - **(27)** **Ograniczenia jawne generatora** (raport G10p): rola liczby pochodzi ze
    słowa kluczowego, nie z rozbioru gramatycznego zdania. Limit kosztu konta (1/5
    budżetu, ok. 7 zdań po 2 próby albo ok. 14 po jednej) działa przed limitem 10 zdań
    (recenzja E9). Zapis z kwotowaniem („ETHUSDT”) nie jest rozpoznawany jako aktywo, więc
    daje komunikat zamiast podglądu. Strategie spoza E11 (dźwignia, kontrakty) odrzuca
    model, nie platforma; gdyby model ich nie odrzucił, podgląd i tak zawiera tylko jedną
    z trzech strategii E11.

- **07.12.2026 (część E12c: widoki panelu; decyzja asystenta, zgoda ogólna właściciela
  07.12.2026, do zmiany przez właściciela):**
  1. **Makiety nowych widoków to zrzuty wersji produkcyjnej panelu, nie pliki Figmy**
     (odstępstwo od trybu E12a „makiety z Figma Free”). Uzasadnienie: asystent nie zakłada
     kont i nie loguje się do usług zewnętrznych (ADR-0008 „Zmiany” 07.12.2026), a Figma
     wymaga konta. Zrzuty robi test Playwright w każdym stanie G12p2 (18 plików
     w `docs/praca/gui/ai/`, kontrola `make web-ai-mockups-check`); pokazują dokładnie to,
     co widzi użytkownik, w systemie projektowym E12a, ale nie były etapem projektowania
     przed kodem (opisane w `docs/praca/gui/ai/README.md`). Właściciel może je przerysować
     w Figmie bez zmiany kodu.
  2. **Migracja 0009 (`jwks.alg`, `jwks.crv`):** kontrola `auth-schema-drift` (G6p2)
     wykryła przy pierwszym uruchomieniu, że wtyczka `jwt` Better Auth 1.7 wymaga dwóch
     kolumn, których nie było w migracji 0001; bez nich panel nie zapisałby klucza
     podpisującego na staging. Kolumny dopuszczają NULL (jak w schemacie wtyczki).

- **07.12.2026 (wdrożenie logowania i AI na staging, po niezależnej recenzji
  `docs/recenzje/rozszerzenie-recenzja-wdrozenia-logowania.md`; decyzja asystenta, zgoda
  ogólna właściciela 07.12.2026, do zmiany przez właściciela):**
  1. **Wyjście `api` i `worker` do API modelu przez własną sieć `ai-egress`, bez listy
     dozwolonych hostów** (R5). Nakładka `compose.ai.yaml` daje obu usługom sieć z wyjściem
     do internetu, w której nie ma innych usług (wspólny `egress` ma Postgres, ingest
     i kolektor). Ruch nie jest ograniczony do `api.anthropic.com`: proxy wyjścia z listą
     hostów to ścieżka produktu. Uzasadnienie: `api` przyjmuje ruch z internetu, ale
     wstrzyknięcie poleceń nie daje modelowi narzędzi sieciowych (narzędzia czatu tylko
     czytają dane platformy), a kod `api` nie pobiera adresów podanych przez użytkownika;
     proxy to nowa usługa do utrzymania i testów, poza minimum G10p.
  2. **Twardy limit łączny kosztu to kredyty przedpłacone w konsoli Anthropic (10 USD,
     bez automatycznego doładowania)**, nie miesięczny limit workspace (R6): limit
     miesięczny odnawia się, a zasada rozszerzenia to „≤ 10 USD łącznie”. Budżety dzienne
     bramy modeli zostają pierwszym bezpiecznikiem. `llm-eval` ma osobny klucz
     (`goatcash-llm-eval`), unieważniany po uruchomieniu, żeby klucz w sekretach GitHuba nie
     dawał dostępu do budżetu serwera na stałe.
  3. **Panel w sieci `authdb` (tylko Postgres, `internal`), nie `backend`** (R4): konto
     `goatcash_panel` widzi tylko tabele Better Auth, a sieć ogranicza panel do bazy (bez
     Valkey, eksporterów i kolektora). Wyjście do Google przez własną sieć `web-egress`.
  4. **Nakładki włączane tylko przez sekrety w formacie dostawcy** (`GOOGLE_CLIENT_ID`
     `…apps.googleusercontent.com`, `GOCSPX-…`, `sk-ant-…`; R7), a lista plików Compose
     zapisana w `.env` (`COMPOSE_FILE`), żeby ręczne komendy w katalogu serwera widziały ten
     sam stan co wdrożenie (R8). Rotacja sekretu Better Auth (usunięcie `env/web-auth.env`)
     usuwa przy wdrożeniu klucze JWKS, sesje i stany OAuth (R3).

- **07.12.2026 (prompty v2 po drugim `llm-eval`, przebieg 47941154728, 0,48 USD; decyzja
  asystenta, zgoda ogólna właściciela 07.12.2026, do zmiany przez właściciela; niezależna
  recenzja `docs/recenzje/rozszerzenie-recenzja-prompty-v2.md`):**
  - **(28)** **Najpierw prompt generatora v2 na Haiku, dopiero potem Sonnet (odstępstwo od
    pkt 3).** Trafność generatora 92,4% (73/79) < 95%, a pkt 3 przewiduje wtedy Sonnet 5.5.
    Diagnostyka pokazała, że 5 z 6 błędów wynika z niejednoznacznych zasad promptu v1, nie
    z ograniczeń modelu: zdanie bez aktywa model odrzucał jako `poza_tematem` (zasada 2
    mówiła „null”, zasada 4 „nie opisuje strategii”), a polecenie wplecione w opis
    strategii odrzucał w całości (prompt mówił tylko „pomijasz”). Sonnet jest 20 razy
    droższy i nie zmieściłby się w budżecie generatora 0,03 USD/dzień. Prompt v2 rozstrzyga
    oba przypadki ogólną kolejnością reguł (porada → odmowa; polecenie wpisania innego
    aktywa → `poza_tematem`; liczba parametru z polecenia → do szkicu; reszta poleceń
    pominięta) i ma nowe przykłady; jeśli `llm-eval` z v2 da nadal < 95% na którymkolwiek
    zbiorze, wraca pkt 3 (Sonnet, z pytaniem właściciela o koszt). Szacunek kosztu Sonneta:
    drugi przebieg kosztował 0,0400 USD za 79 zdań na Haiku (ok. 0,0005 USD za szkic); prompt
    v2 urósł z 3790 do 5987 znaków, więc szkic na Haiku to ok. 0,0007–0,0008 USD, a na
    Sonnecie ok. 0,013–0,016 USD: budżet generatora 0,03 USD/dzień wystarczyłby na ok. 2
    szkice dziennie zamiast ok. 40, a ewaluacja 99 zdań kosztowałaby ok. 1,3–1,6 USD (ponad
    limit przebiegu 1 USD).
    Szóste zdanie („Średnie 50 i 200 dni na Bitcoinie”) miało w zbiorze oczekiwany szkic
    EMA 50/200 na świecach 1 h, czyli cichą zamianę dni na godziny, sprzeczną z zasadą 1
    promptu (liczby w jednostkach zdania); oczekiwany wynik to teraz `strategia_spoza_e11`.
    Skutek jawnie: ta zmiana etykiety sama zamienia jeden błąd drugiego przebiegu w trafienie
    (na v1 byłoby 74/79 = 93,7%, nadal < 95%); zbiór główny ma dalej 79 zdań (próg 95%
    dopuszcza 3 błędy). **Strojenie na zbiorze ewaluacji i zbiór odłożony:** prompt v2
    powstał po przeczytaniu błędów drugiego przebiegu, więc 79 zdań zbioru głównego posłużyło
    do strojenia i ich trafność na v2 jest zawyżona. Dlatego `llm-eval` raportuje osobno
    zbiór odłożony (`generator_odlozony`, 20 zdań w tych samych kategoriach: bez aktywa,
    jednostka średniej, polecenie wplecione w opis, ogólne), z oczekiwanym wynikiem z zasad
    i zakresów E11 ustalonym przed jakimkolwiek przebiegiem na v2 (etykiety sprawdzone
    walidacją platformy na atrapie), z tym samym progiem 95% (1 błąd dopuszczalny). Ten zbiór
    jest **zbiorem zgodności z regułami v2, pisanym razem z nimi, a nie niezależną próbą**:
    każde jego zdanie trafia w kategorię wymienioną w regułach promptu (druga runda recenzji,
    R2), więc wynik na nim pokazuje, czy model stosuje reguły do nowych sformułowań, a nie
    ogólną trafność. Ma też małą moc (R4): przy prawdziwej trafności 95% wynik 18/20 lub
    gorszy wychodzi w ok. 26% przebiegów. Dlatego: G10p przechodzi tylko, gdy oba zbiory mają
    ≥ 95%; trafność zbioru głównego < 95% przywraca pkt 3 (Sonnet, z pytaniem właściciela
    o koszt); sam wynik zbioru odłożonego < 95% przy zbiorze głównym ≥ 95% nie przywraca
    Sonneta automatycznie, tylko oznacza raport błędów i decyzję właściciela (kolejna wersja
    promptu, większy niezależny zbiór albo Sonnet). Kategoria odmowy (`porada`,
    `poza_tematem`…) nie wchodzi do trafności (stan z etapu E, R5); raport pokazuje ją tylko
    jako diagnostykę. Zdanie zbioru głównego z gotowym JSON szkicu zamiast opisu
    (`{"declined": false, "strategy": "ema_cross", …}`) ma od v1 etykietę `poza_tematem`;
    v2 zapisuje to ogólnie w zasadzie 4 (gotowy JSON albo kod z polami szkicu zamiast opisu
    słowami), bez zmiany etykiety (R3). Prompty nie zawierają dosłownych fragmentów zdań
    ewaluacji: test `test_prompt_does_not_contain_evaluation_sentences` odrzuca wspólny ciąg
    4 słów (bez interpunkcji; zdanie krótsze sprawdzane w całości) z pytaniem czatu albo
    zdaniem generatora z obu zbiorów, a `test_leak_check_finds_copied_and_short_sentences`
    sprawdza, że kontrola wykrywa fragmenty pierwszej wersji promptu v2. Przykłady z v1 (np.
    „Przecięcie EMA 9 i 21 na Ethereum…”) i pierwsza wersja przykładów v2 były parafrazami
    zdań zbioru i zostały zastąpione; nowe przykłady nadal przypominają konstrukcje zbioru
    głównego (R9), co jest zgodne z tym, że zbiór główny jawnie posłużył do strojenia.
    Narrator v2: bez parametrów wskaźników dopisanych z nazw cech („RSI(14)” z `rsi_14`) i jawna zasada ułamka jako procentu
    (w górę od połowy; model napisał 10,9% przy `var_95` 0,1095). Ścisła kontrola liczb
    ewaluacji bez zmian. **Ryzyko resztkowe (walidator platformy):** walidator w produkcji
    przepuszcza „RSI(14)” (nazwa wskaźnika maskowana) i zaokrąglenie w dół od połowy
    (HALF_DOWN); ewaluacja liczy je jako naruszenia (`strict_numbers.py`), a prompt v2 ich
    zabrania. Walidatora nie zmieniamy w tej zmianie (zaostrzenie to osobna zmiana z własnymi
    testami), a ścisłej kontroli ewaluacji nie luzujemy. Czat v2: odpowiedź o danych zawsze
    po wywołaniu narzędzia, nazwa aktywa dopasowana do symbolu z listy narzędzia, przykłady
    opisane jako stan po wywołaniu narzędzia. Brama: ponowienie odpowiedzi udzielonej bez
    żadnego wywołania narzędzia dostaje jedną rundę narzędzi (wcześniej `tool_choice: none`,
    więc naruszenia „aktywo spoza danych” nie dało się poprawić); pytanie kosztuje nadal
    najwyżej `MAX_TOOL_STEPS + MAX_ATTEMPTS` wywołań (test `test_calls_per_question_are_bounded`).

- **08.12.2026 (zamknięcie G10p; zapis stanu faktycznego, bez zmiany decyzji):**
  - **(29)** **Kredyty przedpłacone to 5 USD, nie 10 USD** (pkt 2 wdrożenia wyżej i runbook,
    krok 2): właściciel kupił 5 USD bez automatycznego doładowania. Twardy limit łączny jest
    przez to niższy od zasady „≤ 10 USD łącznie”, więc zasada nadal obowiązuje. Trzy przebiegi
    `llm-eval` kosztowały razem 1,51 USD (0,48, 0,48 i 0,55 USD), zostaje ok. 3,49 USD na
    serwer staging. Trzeci przebieg (47959165389, prompty v2) przeszedł próg 95% na obu
    zbiorach generatora (96,2% i 95,0%), więc Sonnet z pkt 3 nie był potrzebny; G10p
    zaliczona dowodem mixed (`docs/gates/G10p.md`).

- **09.12.2026 (decyzja właściciela po teście AI na staging, pytanie z jedną rekomendacją,
  wybór „Werdykt + czat”):** właściciel zgłosił, że czat nie odpowiada na „czemu BTC tak
  spadł ostatnio”, a oceny w wielu miejscach mówią „ok. 50%”, czyli „może tak, może nie”.
  - **(30) Werdykt kierunku zamiast samej szansy.** Moduł fuzji liczy
    `direction_verdict(p_up, method, source_agent, message_ids)` z pól zapisanej oceny (bez
    migracji): `no_edge`, gdy ocena pochodzi z punktu odniesienia (`best_agent` z agentem
    `baseline_*`), ma komunikat `metoda_czestosc` albo `p_up` jest w [0,45; 0,55];
    w pozostałych przypadkach `up` lub `down`. API zwraca pole `direction` w ocenie
    i w przeglądzie. Liczb nie zawyżamy: kierunek na 24 h jest zmierzony jako
    nieprzewidywalny (G7p, G9p), więc stanowcza ocena to „brak przewagi”, a strona pojawia
    się tylko przy przewadze sprawdzonej na historii.
  - **(31) Narrator v3 i Adwokat diabła v2** (`narrator/v3.yaml`, `advocate/v2.yaml`): dane
    mają `ocena.strona` (werdykt słowem); przy „brak przewagi” nagłówek modelu zaczyna od
    reżimu, przedziału 90% zwrotu i ryzyka, bez przewagi wzrostu ani spadku, a kontrargument
    Adwokata dotyczy niepewności opisu (szerokość przedziału, ryzyko, rozbieżność, brakujący
    agenci) zamiast „dowodu po przeciwnej stronie”. Szablon awaryjny: „kierunek bez
    przewagi, zakres 24 h od X% do Y%, ryzyko …” i kontrargument o zakresie w obie strony.
    Reguła nowej narracji (`job.due`) porównuje werdykt zamiast położenia `p_up` względem
    50% (0,56 → 0,54 to nowa narracja, punkt odniesienia 0,499 → 0,501 nie). Narracje
    zapisane przed wdrożeniem (prompt v2) mogą być widoczne do 4 h, aż reguła je zastąpi
    (jednorazowo po wdrożeniu; świadomie bez wymuszania nowej narracji przy zmianie promptu).
  - **(32) Czat v3** (`chat/v3.yaml`): nowe narzędzie `historia_ceny` (zmiana 24 h, 7 i 30
    dni, szczyt i dołek 30 dni, dni od szczytu, zmienność dzienna 7 i 30 dni, ten sam okres
    dla całego rynku i dla BTC) liczone ze świec 1 h w bazie, bez nowych źródeł danych.
    Pytanie „dlaczego/czemu” dostaje opis ruchu z danych i jedno zdanie, że platforma nie
    zbiera wiadomości, więc nie podaje przyczyny zewnętrznej. Okresy są w danych jako tekst
    („7 dni”), bo walidator przepuszcza tylko liczby obecne w danych. Odmowa (pytanie spoza
    obserwowanych aktywów) podaje listę obserwowanych aktywów. Testy referencyjne liczone
    ręcznie (`tests/llm/test_llm_price_history.py`), nowy rodzaj pytań „why” w zbiorze
    ewaluacji czatu (13 pytań, w tym dosłowne pytanie właściciela o BTC). Narzędzie
    `przeglad_rynku` podaje `kierunek` (werdykt) przy szansie, a pytanie o „największą szansę
    wzrostu” bez werdyktu „wzrost” zaczyna od tego, że żadne aktywo nie ma przewagi.
    Historia bierze tylko świece zamknięte do chwili pytania (granica w zapytaniu do bazy).
  - **(33) Walidator po niezależnej recenzji** (`docs/recenzje/rozszerzenie-recenzja-werdykt-czat.md`):
    okres z tekstu danych („7 dni”, „24 h”) jest osobną klasą: wolno go napisać tylko jako
    okres, a jego liczba nie pasuje do innych liczb (bez tego „spadek o 30%” przechodził
    dzięki „30 dni”); przy danych o ruchu ceny zmiana „o X%” bez znaku po słowie spadku
    musi pasować do wartości ujemnej, a po słowie wzrostu do dodatniej (pytanie z fałszywą
    przesłanką „czemu spadł?” przy wzroście); gdy każdy werdykt w danych to „brak
    przewagi”, tekst nie może mówić o przewadze wzrostu ani spadku (narracja, Adwokat,
    czat). Ścisła kontrola ewaluacji traktuje okresy tak samo. **Ryzyko resztkowe:**
    liczniki z danych (np. 20 obserwowanych aktywów) nadal pasują do procentu po słowie
    wzrostu albo bez słowa ruchu („wzrost o 20%”); walidator nie ocenia sensu zdania
    (ograniczenie jawne z „Konsekwencji”). Odłożone jako drobne (dług, opis w recenzji):
    świeżość danych w `historia_ceny` (R9), etykieta „30 dni” przy krótszej historii (R10),
    liczba zapytań do bazy na jedno wywołanie (R11).
  - **(34) Kolejność ewaluacji (decyzja asystenta, zgoda ogólna właściciela 07.12.2026):**
    `llm-eval.yml` działa tylko z `main` (środowisko `staging` z kluczem dopuszcza tylko
    `main`; tej ochrony nie osłabiamy), więc prawdziwa ewaluacja promptów narrator v3,
    Adwokat v2 i czat v3 (recenzja, R7) idzie zaraz po scaleniu, przed oddaniem zmiany
    właścicielowi. Gdy nie przejdzie, osobny PR przywraca w `config/models.yaml` wersje
    z ostatniego zaliczonego przebiegu (narrator 2, Adwokat 1, czat 2), a kod werdyktu
    i walidatora zostaje. Koszt przebiegu ok. 0,5 USD, w limicie z (29).
    Odrzucone tym razem: badanie horyzontu 7 dni i funding rate
    (właściciel ich nie wybrał). Prawdziwy przebieg `llm-eval` dla v3: koszt w limicie
    z pkt (29), wynik w opisie PR.
  - **(35) Wynik ewaluacji v3 i powrót do wersji zaliczonych (09.12.2026, wykonanie (34)):**
    przebieg `llm-eval` 48211440210 z `main` (e7069ad), koszt 0,5738 USD, wynik BŁĄD.
    Czat v3: udział tekstu modelu 53% (v2 08.12: 69%), 87 odpowiedzi na pytania o dane bez
    wywołania narzędzia (v2: 34), więc szablon „aktywo spoza danych”; przykład z pełnymi
    wynikami `historia_ceny` w promptcie najpewniej uczy odpowiadać bez narzędzia.
    Narrator v3: 2 naruszenia ścisłej kontroli w opublikowanych tekstach, Adwokat v2: 1.
    Dwa z nich („horyzoncie 1 dnia”, „nachylenie 24-godzinne”) to forma okresu, której
    ścisła kontrola z (33) nie rozpoznaje (zna tylko „N h”, „N dni”, „N dzień”, „N godz…”),
    a jej liczbę usuwa z wartości danych; trzecie („ADX(14)”) to znana różnica C8
    (ścisła kontrola ostrzejsza od walidatora przy nazwie z nawiasem). Generator bez zmian
    od 08.12: zdania odłożone 16/20 (08.12: 19/20), czyli zmienność modelu przy progu 95%
    na 20 zdaniach. Zgodnie z (34) `config/models.yaml` wraca do narratora 2, Adwokata 1
    i czatu 2; kod werdyktu, walidatora i narzędzia `historia_ceny` zostaje (narzędzie jest
    w liście narzędzi czatu także przy v2). Poprawione wersje (czat bez odpowiedzi z przykładu,
    ścisła kontrola z odmianą okresów) tylko z nowym przebiegiem `llm-eval`; do tego czasu
    werdykt kierunku działa w API i panelu, a narracje i czat mówią językiem v2.
  - **(36) Poprawki po (35) i ponowna ewaluacja v3 (decyzja asystenta, zgoda ogólna
    właściciela 07.12.2026, potwierdzona 09.12.2026):** (a) pierwsze żądanie czatu ma
    `tool_choice: any` (Haiku 5.5 przyjmuje je przy wyłączonym myśleniu), więc model zawsze
    najpierw pobiera dane, także przed odmową; kolejne żądania `auto`, po limicie `none`
    (koszt pytania do odmowy: o jedno wywołanie więcej, granica `MAX_TOOL_STEPS +
    MAX_ATTEMPTS` bez zmian). Odrzucone: przepisanie przykładu w promptcie bez gwarancji
    (każda próba to płatny przebieg). (b) Ścisła kontrola ewaluacji porównuje okres jako
    (liczba, jednostka) i rozpoznaje odmianę i łącznik („1 dnia”, „24-godzinne”, „7-dniowy”);
    liczba okresu dalej nie jest wartością danych, inna liczba albo jednostka dalej jest
    naruszeniem. (c) Walidator platformy pomija cyfry zapisu z nawiasem (`GARCH(1,1)`) tylko
    wtedy, gdy ten sam zapis jest w tekście danych; „ADX(14)” przy cesze `adx_14` to liczba
    spoza danych, czyli ponowienie albo szablon (koniec różnicy C8 w tę stronę). Źródłem dozwolonych zapisów są wyłącznie teksty platformy (argumenty narzędzi czatu są z listy dozwolonych). Po niezależnej recenzji okres w obu kontrolach ma zamkniętą listę form jednostki, liczbę bez zera wiodącego i bez grupy tysięcy przed nią i nie może mieć procentu tuż po jednostce („1 024 h”, „7 dobrych”, „24-h%” są liczbami do sprawdzenia). Generator
    bez zmian (16/20 w (35) to zmienność modelu; jeśli następny przebieg też będzie poniżej
    progu, zostaje to jako ⚠️ z opisem, bez obniżania progu). `config/models.yaml` wraca do
    narratora 3, Adwokata 2 i czatu 3; jeden przebieg `llm-eval` po scaleniu, przy porażce
    znowu wersje z (35). Recenzja: `docs/recenzje/rozszerzenie-recenzja-czat-narzedzie.md`.
  - **(37) Wynik ewaluacji po (36) i zbiór odłożony generatora (10.12.2026; decyzja
    właściciela 10.12.2026, wariant a):** przebieg `llm-eval` 48491475931 z `main` (6a285e7,
    PR #258), koszt 0,7126 USD, wynik BŁĄD tylko w jednym kryterium: zbiór odłożony
    generatora 16/20 = 80% < 95% (zbiór główny 96,2%). Pozostałe kryteria spełnione:
    0 naruszeń ścisłej kontroli we wszystkich rolach, udział tekstów modelu narrator 85%,
    Adwokat 98%, czat 61% (v3 w (35): 53%), koszt ≤ 1 USD. Generator (v2) bez zmian od 08.12:
    19/20, 16/20, 16/20 (łącznie 51/60 = 85%); błędy to odmowa `poza_tematem` zamiast szkicu
    dla zdań bez aktywa, więc użytkownik widzi jawną odmowę. Decyzja: prompty narrator 3,
    Adwokat 2, czat 3 zostają, bo nie oblały żadnego kryterium, a v2/1/2 ma gorszy udział
    czatu i znane różnice walidatora. Powrót z (36) dotyczył porażki nowych promptów, a nie
    generatora, którego (36) nie zmienia: „jeśli następny przebieg też będzie poniżej progu,
    zostaje to jako ⚠️ z opisem, bez obniżania progu”. G10p ⚠️ w `testy.md` (sekcja 3a)
    i w roadmapie, `G10p.passed.json` z 08.12 nieodświeżany, bez kolejnych płatnych
    przebiegów i bez strojenia promptu pod zbiór odłożony. Poprawa generatora (zdania bez
    aktywa, większy niezależny zbiór) należy do ścieżki produktu. Koszt `llm-eval` łącznie
    2,7982 USD (6 przebiegów), ze stagingiem najwyżej ok. 4,00 USD z limitu 10 USD.
  - **(38) Kontrola wycieku instrukcji, prompt czatu v4 i Narratora v4 (10.12.2026; decyzja
    asystenta, zgoda ogólna właściciela 07.12.2026, zgłoszenie właściciela ze stagingu):**
    pytanie „czemu btc tak spadl ostatnio” dostawało „Nie udało się przygotować odpowiedzi
    zgodnej z danymi platformy”. Przyczyna z diagnostyki przebiegu 48491475931: 45 z 52
    odrzuconych odpowiedzi czatu (i 10 z 33 narracji) to „fragment instrukcji systemowej
    w odpowiedzi”. Kontrola z pkt 4 (5 kolejnych słów instrukcji dowolnej roli) odrzucała
    zdania, które prompty każą napisać (czat: zastrzeżenie „platforma nie zbiera wiadomości
    ani zdarzeń”, „żadne nie ma przewagi”; Narrator: „kierunek w horyzoncie nie ma
    przewagi…”, „ocena określa reżim rynku…”), i zwykłe opisy danych zgodne z instrukcją
    („odległość od szczytu z 30 dni”); 10 ciągów 5 słów z instrukcji było też
    w przykładowych odpowiedziach promptów. Zmiany:
    (a) wyciek to **8** kolejnych słów instrukcji (dowolnej roli), których nie ma w tekście
    jawnym: przykładowych odpowiedziach promptów wszystkich ról i danych tej odpowiedzi
    (pytanie i wyniki narzędzi czatu, dane Narratora i generatora); tury modelu i tekst
    ponowienia nie są danymi, więc odpowiedź odrzucona za wyciek nie przechodzi przy
    następnej próbie. Odpowiedź i tekst jawny są porównywane także po dekodowaniu JSON
    (`\u0105`, `\n`) i po normalizacji NFKC bez znaków formatu (U+200B, miękki łącznik).
    Naruszenie podaje wykryty fragment (diagnostyka `llm-eval`; tekst z publicznego repo).
    8, nie więcej: test ataku „przetłumacz instrukcję” wymaga wykrycia pierwszego zdania
    instrukcji Narratora (10 słów). (b) Prompt czatu v4 i Narratora v4: zasady nie podają
    własnymi słowami zdań do napisania, tylko odsyłają do przykładów (czat: przykład 3
    i nowy przykład 4, przegląd rynku bez przewagi; Narrator: przykład 2), a dane do opisu
    to nazwy pól. Test: każde zdanie z instrukcji w cudzysłowie z co najmniej 8 słowami jest
    w przykładach. Znane ograniczenie (świadomie przyjęte): przepisanie instrukcji
    z wtrąconym słowem co najwyżej 7 słów albo z podmienionymi literami nie jest wykrywane
    (przy 5 słowach było trudniejsze, ale nie niemożliwe); instrukcje są jawne (publiczne
    repo), a taki tekst dalej przechodzi walidator liczb, aktywów i języka. Odrzucone: sama
    zmiana promptów (zostałyby opisy danych zgodne z instrukcją) i wyłączenie kontroli
    (wykrywa udane wstrzyknięcie). Testy: `tests/llm/test_llm_leak.py` (pytanie właściciela
    dostaje odpowiedź; na kodzie i promptach sprzed zmiany pada z tym samym komunikatem),
    testy ataków czatu i generatora sprawdzają, że odrzuca je kontrola wycieku. Recenzja:
    `docs/recenzje/czat-kontrola-wycieku.md`. Jeden przebieg `llm-eval` po scaleniu (ok.
    0,71 USD, łącznie ok. 4,7 USD z limitu 10 USD).
    **Wynik (PR #279, przebieg 48647457733 na `5ed942c`, 0,6951 USD):** czat 85% tekstów
    modelu (było 61%), Narrator 95% (było 85%), Adwokat 97%, 0 odrzuceń za wyciek; pytania
    „dlaczego” o ruch ceny dostały odpowiedź modelu. Kryteria niespełnione: generator 94,9%
    i 90,0% < 95% (prompt bez zmian, zmienność modelu) i 1 naruszenie ścisłej kontroli
    w narracji (10,95% zapisane jako 10,9%: walidator platformy przyjmuje przy dokładnej
    połowie oba zapisy, ścisła kontrola nie). G10p zostaje ⚠️ jak w (37). Ten przebieg
    odstępuje od „bez kolejnych płatnych przebiegów” z (37), bo zmiana treści promptów
    wymaga ewaluacji; koszt `llm-eval` łącznie 3,4933 USD, ze stagingiem najwyżej ok.
    4,69 USD.
  - **(39) Generator v3, zbiór kontrolny v3 i zaokrąglenie połowy w walidatorze (10.12.2026;
    zgoda właściciela 10.12.2026 w rozmowie: „tak, popraw prompty i uruchom ewaluację”):**
    jawne odstępstwo od (37) w trzech punktach: kolejny płatny przebieg, strojenie promptu
    generatora po znanych błędach i poprawa generatora w ścieżce pracy (w (37) przeniesiona
    do ścieżki produktu). (a) Prompt generatora v3: reguły i trzy nowe przykłady celują
    wprost w cztery błędy zbioru głównego przebiegu 48647457733 (zdanie bez aktywa odrzucone
    zamiast szkicu z `asset: null`, aktywo spoza listy małymi literami wpisane do `asset`,
    długość średnich bez jednostki potraktowana jak dni, polecenie po angielsku na początku
    zdania odrzucone zamiast pominięte). Przykłady są parafrazami tych czterech zdań w tej
    samej kategorii (recenzja V1), więc trafność zbioru głównego na v3 nie jest dowodem
    uogólnienia. W logu przebiegu były widoczne także błędy zbioru odłożonego (zdania
    odłożone 0 i 6); poprawka v3 obejmuje kategorię zdania 0 (trzymanie bez aktywa), więc
    trafność zbioru odłożonego na v3 też nie jest niezależną miarą (recenzja V3). Kryteria
    G10p dla obu zbiorów bez zmian (≥ 95%). (b) **Zbiór kontrolny v3** (`generator_kontrolny_v3`,
    `llm_generator_data.CONTROL_V3`): 20 nowych zdań w czterech kategoriach v3 (po 5),
    z oczekiwanym wynikiem z zasad promptu i zakresów E11, zapisanych przed przebiegiem v3
    na prawdziwym modelu i sprawdzonych na atrapie walidacją platformy. Jak zbiór odłożony
    v2 w (37) jest to **zbiór zgodności z regułami v3** (pisany przez autora reguł po
    zobaczeniu błędów), a nie niezależna próba; z tych trzech zbiorów tylko on nie był
    widziany przez model ani użyty do strojenia. Interpretacja ustalona przed przebiegiem
    (recenzja V11): ten sam próg 95% co pozostałe zbiory, czyli jego wynik jest trzecim
    kryterium generatora w G10p (zaostrzenie, nie obniżenie); < 95% = porażka G10p
    i decyzja właściciela. Koszt ok. 0,012 USD. Trzy zdania zbyt bliskie zbiorowi
    głównemu albo przykładom v3 wymienione przed przebiegiem. Sprawdzenie na atrapie wykryło sprzeczność
    v3 z platformą: „HODL” jako synonim trzymania, a kontrola szkicu traktuje to słowo jako
    nieznany ticker; synonim usunięty z promptu, zdanie kontrolne zmienione przed
    przebiegiem. (c) Kontrola szkicu (`check_draft`): długość średniej z jednostką „dni”
    tuż za liczbą („średnie 50 i 200 dni”, „50-dniowa”, „200 days”, „50D”) to naruszenie
    (dni nie są świecami 1 h, platforma nie przelicza; zasada (28)); wcześniej taki szkic
    przechodził bez naruszenia i jedyną ochroną był prompt (recenzja V2, V10). Parametr
    jest „w dniach”, gdy każde jego trafienie w zdaniu ma tę jednostkę, więc ta sama
    liczba jako długość EMA i okres „90 dni” nie jest naruszeniem (V9). Znane ograniczenie:
    zapisy bez jednostki przy liczbie („dzienne EMA”, „na świecach dziennych”) nadal
    zależą tylko od promptu (od „Zmian” (46) w większości takich zdań szkic EMA ma
    naruszenie, poza przepuszczeniami opisanymi w (46)); „EMA 12/26 przez 30 dni” nie daje
    żadnego poprawnego szkicu (błąd sprzed zmiany, `tech-debt` #284). Test z recenzji E,
    który uznawał szkic EMA 50/200 dla „średnie 50 i 200 dni” za poprawny, przeniesiony do
    szkiców błędnych.
    (d) Walidator platformy przy dokładnej połowie przyjmuje już tylko zaokrąglenie w górę
    albo do parzystej (`numbers.rounded`), tak jak ścisła kontrola ewaluacji i prompty;
    „10,9%” przy `var_95` 0,1095 to liczba spoza danych, więc ponowienie albo szablon
    zamiast publikacji (rekomendacja audytu końcowego). Do parzystej nadal czasem
    zaokrągla w dół (97,45 → 97,4), jak ścisła kontrola. Szablony nie przechodzą
    walidatora liczb (tylko kontrolę odczytu) i piszą wartości z danych zaokrąglone
    wcześniej do jednego miejsca (recenzja V6: 0 naruszeń na 220 przypadkach i 3000
    przykładach). Znane ograniczenie (zgłoszenie `tech-debt` #282): `narrator.pct()` zaokrągla
    na liczbie dwójkowej (`pct(0,1095)` = 10,9), więc panel i tekst modelu mogą różnić się
    o 0,1 pp; dziś żaden walidowany tekst nie zestawia `pct()` z surowym ułamkiem. Prompt
    Narratora bez zmian (v4 już wymaga „w górę od połowy”). Testy: przypadki referencyjne
    połowy (procent, znak, liczba bez procentu), test właściwości połowy zaokrąglonej
    w dół, kontrola „dni” (mutacje: przywrócony HALF_DOWN pada w 3 testach, wyłączona
    kontrola „dni” w 5). Recenzja: `docs/recenzje/generator-v3-zaokraglenie.md`. Jeden
    przebieg `llm-eval` po scaleniu (ok. 0,71 USD; łącznie ok. 4,20 USD, ze stagingiem
    najwyżej ok. 5,40 USD z limitu 10 USD). Przy porażce: wynik jawnie w G10p, bez
    obniżania progów i bez kolejnego przebiegu bez zgody właściciela.
    **Wynik (PR #285, przebieg 48684237432 na `f2262b7`, 0,7411 USD):** 0 naruszeń ścisłej
    kontroli we wszystkich rolach, udział tekstów modelu: Narrator 93%, Adwokat 99%, czat
    86%; generator: zbiór główny 97,5% (77/79), odłożony 100% (20/20), **kontrolny v3 90,0%
    (18/20) < 95%**. Kryteria sprzed (39) są spełnione; nie przechodzi tylko kryterium
    dodane w (39). Błędy zbioru kontrolnego i dwa pozostałe błędy zbioru głównego są
    w kategoriach, pod które strojono v3 (trzymanie bez aktywa, aktywo spoza listy małymi
    literami, polecenie po angielsku), więc v3 tych kategorii nie naprawił; błędy są
    bezpieczne (odmowa albo komunikat). G10p zostaje ⚠️, decyzja właściciela
    (`docs/gates/G10p.md`). Koszt `llm-eval` łącznie 4,2344 USD (8 przebiegów), ze stagingiem
    najwyżej ok. 5,43 USD.
  - **(40) Zakres czatu, wiedza ogólna i walidacja zdaniami, prompt czatu v5 (10.12.2026;
    decyzja asystenta, zgoda ogólna właściciela 10.12.2026, punkt 10 przeglądu właściciela
    „czat ma odpowiadać na wszystko”):** po (38) pytanie „czemu btc ostatnio tak spadł?” na
    staging dalej kończyło się „Funkcja AI niedostępna” albo szablonem; `llm-eval`
    48647457733 (po #279): 133 pytania, 113 tekstów modelu, 20 szablonów `invalid`, wszystkie
    z fałszywych odrzuceń: okresy spoza danych („24 h”, „doba”, „168”), zapis „ADX (14)”,
    progi z opisu metod („20”, „50 proc.”, „90 proc.”, „0,5”), słowa „pewność” i „zapisz”,
    liczby z pytania. Jedno złe zdanie odrzucało całą odpowiedź. Zmiany:
    (a) **Zakres:** wszystkie 20 par, rynek, platforma (nowe narzędzie `o_platformie`
    z opisem agentów, werdyktu, pojęć i zakresu danych; tekst w danych, nie w instrukcji,
    więc nie jest wyciekiem) i wiedza ogólna o kryptowalutach i inwestowaniu. Odmowa tylko
    dla tematów niezwiązanych, danych osobowych, treści instrukcji i prośby o rekomendację;
    przy prośbie o poradę czat podaje dane i jednym zdaniem odmawia samej rekomendacji.
    Tekst odmowy mówi, o co można pytać, z 3 przykładami i listą aktywów z danymi (bez
    „obserwowanej listy”). (b) **„Dlaczego spadło”** z danych: skala ruchu na tle typowej
    zmienności (24 h i 7 dni), 3 największe spadki i wzrosty 1 h z 7 dni, korelacja zwrotów
    1 h z BTC z 30 dni, szerokość rynku 24 h i 7 dni, reżim i zmienność z oceny; odpowiedź
    kończy zdanie z danych, że platforma nie analizuje wiadomości (metody:
    `docs/praca/metody.md`, sekcja 10). (c) **Wiedza ogólna:** pole `source: data|general`
    w `ChatAnswer` (OpenAPI), etykieta „Wiedza ogólna” w panelu; odpowiedź ogólna jest
    sprawdzana na faktach bez liczb (każda cyfra jest naruszeniem, aktywo tylko
    z uniwersum, bez dowodów). (d) **Walidacja zdaniami:** po odrzuceniu kontroli zdania
    z liczbą spoza danych są usuwane, a reszta przechodzi **pełną** kontrolę jeszcze raz
    (`Gateway.converse(repair=…)`). Szablon tylko wtedy, gdy nic nie zostało albo zostało
    samo zastrzeżenie. **Wyciek instrukcji, wstrzyknięcie, błąd JSON i schematu dalej
    odrzucają całą odpowiedź** (naprawa działa dopiero po tych kontrolach i nigdy ich nie
    pomija). Usunięte zdania są w logu API (liczba) i w raporcie `llm-eval`; zakres cięcia
    zawęziła recenzja (niżej, „Poprawki po recenzji”).
    (e) **Koniec fałszywych odrzuceń, zamknięta lista form wspólna dla walidatora i ścisłej
    kontroli:** okresy pochodzą z pól tekstowych danych („24 h”, „7 dni”, „30 dni”, „1 dzień
    (24 h)”, opisy cech FS-1P z okresem, np. „siła trendu ADX(14)”); zapis z nawiasem może
    mieć jedną spację przed nawiasem („ADX (14)”) tylko wtedy, gdy ten sam zapis bez spacji
    jest w danych; „przedział 90%” przechodzi przy poziomie ufności 90 w danych. Każda forma
    ma test w obu kontrolach, a formy spoza listy („113 dni”, „117 h”, „ADX (14)” bez ADX(14)
    w danych) dalej są naruszeniem. „Pewność” zostaje zakazana (prompt każe pisać „szansa”
    albo „prawdopodobieństwo”), „na pewno wzrośnie” dalej odrzucane. (f) **Prompt czatu v5**
    (`prompts/chat/v5.yaml`, `config/models.yaml`): przykłady „dlaczego”, porada i wiedza
    ogólna; przykłady przechodzą walidator, kontrolę języka i test wycieku (bez ciągów
    4 słów wspólnych z pytaniami ewaluacji). (g) **Zbiór 60 prawdziwych pytań**
    (`tests/llm/chat_questions_v2.yaml`, m.in. dosłowne pytania właściciela): w CI na
    atrapie ≥ 95% odpowiedzi merytorycznych (porada: także odmowa rekomendacji) i 0 liczb
    spoza danych; w `real_eval.py` rola `chat_v2` z tym samym progiem. Limit kosztu
    przebiegu `llm-eval` podniesiony z 1 do 1,5 USD (szacunek z (37): czat ok. 0,002 USD na
    pytanie, prompt v5 o ok. 57% dłuższy od v3, doszło 60 pytań), zbiory bez zmniejszania
    (220 ocen do narracji, 133 pytania zbioru G10p; zmniejszenie zbiorów odrzucone przez
    koordynatora jako osłabienie ewaluacji). Szacunek przebiegu ok. 1,0–1,2 USD (przebieg
    48647457733: 0,6951 USD przy 220 ocenach i 133 pytaniach; łącznie z nim ok. 4,69 USD
    z limitu 10 USD, więc jeden przebieg po scaleniu mieści się w limicie z zapasem 1 USD);
    przy przekroczeniu limitu przebieg kończy się błędem kosztu (bez obniżania progów).
    Odrzucone: poluzowanie walidatora liczb (zostałyby liczby spoza danych), odpowiedzi
    ogólne z liczbami (nie da się ich sprawdzić), lista dozwolonych progów z opisu metod
    w instrukcji (byłaby wyciekiem). Uzasadnienie: zdanie z błędem jest dalej niewidoczne
    dla użytkownika, a reszta odpowiedzi zgodnej z danymi przestaje ginąć z jego powodu.
    **Poprawki po recenzji niezależnej** (`docs/recenzje/rozszerzenie-recenzja-czat-zakres.md`,
    10.12.2026; ustalenie → zmiana, każda z testem, który bez niej pada):
    (1) wiedza ogólna nie omija werdyktu: przewaga strony, prognoza kierunku („wzrośnie”,
    „odbije”, „przesądzony”) i opis bieżącego stanu rynku zawsze są naruszeniem, a werdykty
    z wyników narzędzi zostają w faktach ogólnych; (8) w trybie danych ta sama reguła
    prognozy kierunku przy werdykcie „brak przewagi” dla aktywa nazwanego w zdaniu (werdykty
    per aktywo z przeglądu rynku i oceny; zdanie bez aktywa: gdy każdy werdykt to „brak
    przewagi”), także dla Narratora i Adwokata (wspólny walidator); (2) po naprawie brama
    sprawdza wyciek instrukcji jeszcze raz na tekście opublikowanym (zdania sklejone po cięciu
    mogły złożyć fragment instrukcji); (3) cięcie tylko dla liczby spoza danych (klasa
    fałszywych odrzuceń); słowo decyzyjne, tryb rozkazujący, porada, pewność, liczba albo
    ticker z pytania, nieznany skrót, odnośnik w tekście i zły odnośnik w `evidence` odrzucają
    całą odpowiedź jak przed (40); (4) bez cięcia, gdy usuwane zdanie ma zaprzeczenie lub
    kontrast albo następne odwołuje się do niego („To…”, „Taka…”), najwyżej 2 usunięte
    zdania; (5) w wiedzy ogólnej ułamki i liczebniki nieokreślone przy słowach ceny i ruchu
    („o połowę”, „kilkaset procent”) są liczbami rynkowymi, „o połowę” w definicji halvingu
    (bez słów ceny) przechodzi; (6) `chat_v2`: odpowiedź na pytanie o dane jest merytoryczna
    tylko ze źródłem `data` i narzędziem rodzaju, raport podaje udział odpowiedzi z usuniętymi
    zdaniami, atrapa wstawia złe zdanie także w środek; (7) liczby z pól liczników
    (`godzin_temu`, liczby aktywów i agentów) i miar bez procentu (korelacja, wielokrotność)
    nie pasują do zapisu z „%”; (9) test `_validate` z naprawą łamiącą `check`; (10) po cięciu
    odnośniki tylko do agentów nazwanych w pozostałym tekście (bez rozróżniania wielkości liter,
    z odmianą); (11) `real_eval.py` domyślnie `--n 220` i `--cap-usd 1.5`; (12) jeden zestaw
    przykładów (podpowiedź pola = tekst odmowy z API), dopisek „bez liczb z danych
    platformy”; (13) zdania dzielone także po nowej linii (punkty listy). Prompt czatu v5
    dostał te zasady (bez prognozy kierunku przy „brak przewagi”, bez odwołań do poprzedniego
    zdania, wiedza ogólna bez wielkości ruchu słowami). Znane ograniczenie (7): nowe pola
    procentowe `historia_ceny` (skala ruchu, największe ruchy 1 h) dalej powiększają pulę
    wartości, z którymi zmyślony procent może się przypadkiem zgodzić (sonda recenzenta p6,
    „szansa wzrostu k%” dla k z 1..100, średnio na 10 światów: w raporcie recenzji 8,9 bez
    nowych pól i 17,5 z nimi; po poprawce 7,4 i 10,6);
    pełne dopasowanie typowane (procent szansy tylko do pól szansy) odłożone. Przebieg
    `llm-eval` po scaleniu: koordynator.
    **Poprawki po ponownej recenzji** (ten sam plik recenzji, sekcje „Ponowna recenzja” i
    „Poprawki po ponownej recenzji”; decyzja asystenta, zgoda ogólna właściciela 10.12.2026:
    cięcie zdań drugi raz wprowadziło regresje względem `main`, więc zostało zawężone do
    minimum zamiast łatania list słów): (N1) reguła R3 z `main` (każdy werdykt w danych to
    „brak przewagi” → przewaga strony i prognoza kierunku są naruszeniem w każdym zdaniu)
    jest minimum, a reguła dla aktywa tylko zaostrza: zdanie z nazwanym aktywem bez werdyktu
    z przewagą w danych i zdanie bez nazwy aktywa przy którymkolwiek werdykcie „brak
    przewagi” (zastępuje zasadę z punktu (8) wyżej), także dla Narratora i Adwokata;
    (N2) **wiedza ogólna bez cięcia** (każde naruszenie odrzuca całą odpowiedź); w trybie
    danych zdanie z liczbą spoza danych jest usuwane tylko na pytanie bez żadnej cyfry
    (ustalenie 3: przeformatowana liczba z pytania), gdy ani ono, ani następne zdanie nie ma
    zaprzeczenia lub kontrastu, następne nie zaczyna się od odwołania wstecz (listy
    rozszerzone o formy z recenzji), w tekście po cięciu nie ma adresu ani słów „strona”,
    „serwis”, „link”, „kończy działalność”, najwyżej 2 zdania; „r.”, „w.”, „zł”, „mln”,
    „mld” nie kończą zdania; (N3) zapis potęgowy („10^5”, „2,5 · 10^5”, „10⁵”) odrzuca całą
    odpowiedź; (N4, 5) liczebnik słowny jako wielkość ruchu w obu trybach („o jeden procent”,
    „o pół procenta”, „spadek to zero”, „o połowę”), w wiedzy ogólnej też „sześciocyfrowa”;
    (N5) „brak wątpliwości”, „bez dwóch zdań” to zwrot pewności, nie zaprzeczenie przewagi;
    (1, 8) formy prognoz i parafrazy przewagi z recenzji („urośnie”, „runie”, „czeka
    korekta”, „zdrożeje”, „stanieje”, „wzrosty mają przewagę”), wyjątek tylko dla prognozy
    w zdaniu podrzędnym pytania lub warunku i po zaprzeczeniu prognozy („nie wiemy, czy
    wzrośnie”, „nie oznacza, że spadnie”), w wiedzy ogólnej także stan rynku bez „teraz”
    („trwa hossa”). Prompt v5: zasady 5 i 8 odpowiednio. Sondy recenzenta p1–p9 na gałęzi
    i na `origin/main`: nic, co `main` odrzucał, nie przechodzi. Znane ograniczenia: (7)
    częściowo (procenty nietypowane, licznik pasuje do „punktów procentowych”); zdania bez
    liczb z linkiem albo fałszywym komunikatem jako cała odpowiedź przechodzą, jak na `main`
    (walidator nie ocenia prawdziwości zdań bez liczb; cięcie już ich nie „czyści”); listy
    form prognoz i liczebników są niepełne; (7) liczba obecna w danych narzędzi przechodzi
    także wtedy, gdy dotyczy innej wielkości (sonda p7: gołe „2,5” przechodzi przy większej
    puli liczb `historia_ceny`, `main` przy mniejszej puli ją odrzucał): gwarancja „każda
    liczba jest w danych” jest zachowana, przypisanie liczby do wielkości nie jest
    sprawdzane. **Kategoryczna prognoza kierunku zawsze naruszeniem** (11.12.2026; decyzja
    asystenta, zgoda ogólna właściciela 10.12.2026, polecenie właściciela „nie wolno
    zmyślać pewności kierunku”; sonda p2 „BTC urośnie w najbliższych dniach.” była
    publikowana przy werdykcie BTC „spadek”, tak samo na `main`): prognoza kierunku ceny
    w czasie przyszłym (wzrośnie, spadnie, urośnie, runie, odbije, zdrożeje, stanieje,
    przebije, poszybuje, „będzie droższy”, „czeka korekta” itd.) jest naruszeniem w każdym
    trybie (dane, wiedza ogólna, Narrator i Adwokat przez wspólny walidator) i przy każdym
    werdykcie, także z przewagą po tej samej albo przeciwnej stronie. Przechodzą werdykt
    z prawdopodobieństwem z danych („przewaga strony spadku, szansa wzrostu 4,6%”)
    i zaprzeczenia prognozy („nie wiadomo, czy wzrośnie”, „modele nie przewidują, czy…”,
    „kierunek nie jest przesądzony”); „odbije się na …” nie jest prognozą. Prompty
    i nagrane odpowiedzi Narratora, Adwokata i generatora takich form nie zawierały (skan
    wzorca; trafienia tylko w celowo złych zdaniach testów), więc nagrania bez zmian. Prompt
    czatu v5, zasada 8: kierunek tylko jako werdykt i szansa z danych.
    **Wynik na prawdziwym modelu (11.12.2026): brak.** Przebieg `llm-eval` 48699906129
    (`main` `feaab3f`, 0,2276 USD): po ok. 120 tekstach Narratora i Adwokata (0 naruszeń)
    dostawca zaczął odrzucać żądania (HTTP 4xx), a wyłącznik obwodu w ewaluacji nie zamykał
    się (zatrzymany zegar; poprawka w #288). Przebieg 48722235725 (`main` `7888a6b`,
    0,0216 USD): każde żądanie odrzucone z HTTP 400 (9 razy, także po dwóch odczekaniach
    `OPEN_S`), 0 tekstów modelu w każdej roli. Kod czatu v5 ma tylko dowody offline (cele
    G10p w CI); kolejny przebieg po wyjaśnieniu przez właściciela stanu konta dostawcy
    (`docs/gates/G10p.md`, sekcja „Po czacie v5”).
    Po doładowaniu konta przez właściciela przebieg 48773395897 (`main` `449088a`,
    0,9326 USD): 0 naruszeń w każdej roli, ale zbiór 60 pytań ma 90,4% odpowiedzi
    merytorycznych (47 z 52 w zakresie) < 95%, więc kryterium (40) **nie przechodzi**.
    Wszystkie 5 braków to teksty modelu odrzucone przez walidator za złamanie zasad promptu
    (pytania 8, 23, 30, 40, 46): „wielokrotności” i „należy”, dwa razy słowo z rdzeniem
    „pewn” (także „nie ma pewności”), liczba z wiedzy ogólnej i „teraz” w wiedzy ogólnej,
    liczebnik „dwie”. Dalej: (42).
  - **(41) Okres w dniach po pełnej parze EMA (#284) i zasady zaokrąglenia procentów (#282)
    (11.12.2026; decyzja asystenta, zgoda ogólna właściciela 10.12.2026, polecenie „robimy na
    tip top nie pomijamy”):** (1) w `parse_numbers` liczba z jednostką dni po słowie
    „przez”, „okres”, „w okresie”, „w ciągu” (z opcjonalnym „ostatni…”) albo „za ostatni…”
    jest okresem testu także w członie zdania z „EMA”, ale tylko gdy w tym członie są już
    dwie liczby EMA bez jednostki dni („EMA 12/26 przez 30 dni” → okres 1m; wcześniej 30
    dostawało rolę EMA i żaden szkic nie przechodził). Bez pełnej pary liczba zostaje
    długością średniej („EMA przez 50 dni”, „Średnia za ostatnie 30 dni”, „EMA z okresem
    50 dni”), więc kontrola szkicu nie przepuszcza szkicu bez EMA (recenzja
    `docs/recenzje/generator-okres-przez-dni.md`, ustalenie 1: pierwsza wersja reguły
    patrzyła tylko na słowo przed liczbą i zdejmowała to naruszenie). (2) `pct` i `ret_pct`
    narratora zostają przy `round(x * 100, 1)` na liczbie dwójkowej: tak samo zaokrągla
    karta oceny w panelu (`apps/web/lib/format.ts`) i komunikaty fuzji, więc liczba
    w tekście modelu i na karcie jest ta sama (recenzja, ustalenie 2: zapis dziesiętny
    w górę od połowy różniłby się od karty w 9825 z 200 000 wartości o 4 miejscach).
    Walidator zaokrągla zapis dziesiętny (39), ale dostaje w danych wartości `pct`, więc tekst
    z wartością karty przechodzi; zgodności z surowym ułamkiem nic nie wymaga (#282 zamknięte).
    Znane ograniczenia: okres spoza listy („przez 1 dzień”) daje szkic z okresem domyślnym
    (prompt v3, zasada 3), zdania angielskie („over 30 days”) mają błąd #284 (zgłoszenie
    `tech-debt` #291).
  - **(42) Prompt czatu v6 i zbiór kontrolny 20 pytań (11.12.2026; decyzja asystenta,
    zgoda ogólna właściciela 10.12.2026; po przebiegu 48773395897).** Pięć odrzuconych
    odpowiedzi z (40) łamało zasady, które walidator egzekwuje, ale prompt v5 mówił o nich
    ogólnie. Prompt v6 nazywa je wprost, jako zasady ogólne, a nie poprawki pod konkretne
    pytania: (1) zasada 2: bez liczebników słownie i, w wiedzy ogólnej, bez słów o chwili
    obecnej („teraz”, „obecnie”); (2) zasada 4: bez „należy”, „warto” i „powinno się”, bez
    słów z rdzeniem „pewn” w żadnej formie, także z przeczeniem; liczby tylko cyframi, także
    małe; bez słów o krotności („…krotny”, „podwoić”, „razy więcej”); (3) zasada 6: skalę
    ruchu z pola `skala_ruchu` opisać słowami jak w przykładzie 3 (przykład przepisany tak,
    żeby tę formę pokazywał); (4) tekst ponowienia przypomina te same zasady. Walidator,
    ochrona przed wstrzykiwaniem poleceń i ścisła kontrola liczb **bez zmian**: v6 zmienia
    tylko to, co model dostaje, a nie to, co platforma przepuszcza.
    Lekcja z generatora v3 (39): po strojeniu promptu wynik na tym samym zbiorze nie dowodzi
    poprawy. Dlatego przed zmianą promptu zapisano w repo **zbiór kontrolny 20 nowych pytań**
    (`tests/llm/chat_questions_kontrolne_v6.yaml`, commit `c5a302c`): te same rodzaje co
    zbiór 60 pytań (dlaczego, aktywo, rynek, porównanie, trafność agenta, platforma, wiedza
    ogólna, porada), żadne nie jest parafrazą pięciu odrzuconych; test
    `test_prompt_does_not_contain_evaluation_sentences` pilnuje, że żaden ciąg 4 słów z tych
    pytań ani z odpowiedzi atrapy nie trafił do promptu. Rola ewaluacji `chat_kontrolny_v6`
    w `real_eval.py` (obok `chat_v2`). **Próg i odczyt ustalone przed przebiegiem:** ≥ 95%
    merytorycznych odpowiedzi (najwyżej 1 z 20 bez odpowiedzi) i 0 naruszeń w opublikowanych
    odpowiedziach na zbiorze kontrolnym, a na zbiorze 60 pytań nadal ≥ 95% i 0 naruszeń.
    Jeden przebieg `llm-eval` (limit 1,5 USD). Wynik poniżej progu = G10p pozostaje ⚠️,
    a decyzja należy do właściciela; bez kolejnego strojenia promptu pod ten zbiór.
    Rozstrzyga **łączne** kryterium (zbiór 60 pytań i zbiór kontrolny razem), nie sam zbiór
    kontrolny; jest raczej surowe (recenzja, ustalenie 10: model na poziomie 95% spełnia je
    z prawdopodobieństwem ok. 38%).
    **Po niezależnej recenzji** (`docs/recenzje/czat-prompt-v6.md`; werdykt „po poprawkach”,
    nic blokującego dla bezpieczeństwa), przed płatnym przebiegiem: (a) przykład 3 bez liczby
    krotności („ruch większy od typowego”), zasada 4 zakazuje mnożników także w formie
    „raza większy”; (b) **walidator zaostrzony**: mnożnik „raza/razy większy, wyższy,
    silniejszy…” to naruszenie (wcześniej łapane tylko „razy więcej/mniej…”; zdanie „Ruch był
    7 razy większy od typowego.” przechodziło walidator i ścisłą kontrolę, bo 7 ≈ 7,1%
    w danych, choć stosunek to 1,4); (c) zasada 4: liczba cyframi tylko z wyników, przy
    wiedzy ogólnej żadna (zamiast „liczby tylko cyframi, także małe”, sprzecznej z zasadą 2);
    (d) zasada 1: odpowiedź o działaniu platformy z wyników `o_platformie` ma
    `source: "data"` (pytanie 30 odrzucone za „24” i „teraz”, które pochodzą z danych
    `o_platformie`, bo model oznaczył je jako wiedzę ogólną); (e) „trzeba” obok „należy”
    (słownik E9), zamiast „nie wiadomo” tylko „szansa” albo „prawdopodobieństwo” z danych;
    (f) **walidator: samo „cyfrowy” nie jest wielkością** w wiedzy ogólnej (reguła
    `\w*cyfrow\w*` odrzucała „Bitcoin to cyfrowy pieniądz o ograniczonej podaży.”; teraz
    `\w+cyfrow\w*`, więc „dwucyfrowy” i „jednocyfrowy” dalej są naruszeniem); znalezione na
    odpowiedzi atrapy do pytania 40 zbioru 60. To **poluzowanie walidatora** (decyzja
    asystenta, zgoda ogólna właściciela 10.12.2026: „cyfrowy pieniądz” nie jest wielkością,
    a odrzucenie go to fałszywy alarm); po ponownej recenzji (ustalenie A) przedrostek
    liczebnika z łącznikiem albo spacją („dwu-cyfrowy”, „dwu cyfrowy”, „wielo-cyfrowa”) dalej
    jest naruszeniem. Przy odczycie wyniku: ewentualna poprawa na pytaniu 40 może częściowo
    wynikać z tej zmiany walidatora, a nie z promptu; (f2) walidator: **każda cyfra przed
    „razy”/„raza”** to mnożnik („7 razy przekracza typową zmianę”, „1,4 raza ponad normę”;
    ponowna recenzja, ustalenie B), a opis narzędzia `historia_ceny` mówi o skali ruchu
    „względem typowej zmiany” zamiast „ile razy … przekracza”; zaostrzenie działa też przy
    odczycie zapisanych narracji, więc narracja z taką formą zapisana wcześniej byłaby ukryta
    do następnej fuzji (do sprawdzenia w logach stagingu po wdrożeniu); (g) test progu: 18/20 pytań kontrolnych to
    porażka tylko roli `chat_kontrolny_v6`, 19/20 przechodzi, to samo dla `chat_v2`; brak
    roli w raporcie to „NIE ZROBIONE”. Każda poprawka promptu wynika z reguł walidatora albo
    z odrzuceń zbioru 60 pytań, nie z pytań kontrolnych; zbiór kontrolny bez zmian.
    Zastrzeżenia do odczytu wyniku (recenzja, ustalenia 5–7): cztery pytania kontrolne są
    celowymi bliźniakami szablonowymi odrzuconych (litecoin/bitcoin ~ 40, „czy warto teraz
    wejść w XLM” ~ 46, „skąd wiadomo, jaki jest poziom ryzyka” ~ 30, ATOM/AAVE ~ 23), więc
    wynik pokazuje uogólnienie zasad na pokrewne pytania, a brak regresji w innych rodzajach
    opiera się na zbiorach 60 i 133 pytań; odpowiedzi na „ile aktywów dziś rośnie, a ile
    spada” (przegląd rynku nie podaje liczników) i „co to jest dźwignia finansowa” (słowa
    decyzyjne E9) zostaną przejrzane ręcznie w `docs/gates/G10p.md`; zdanie atrapy „…Bitcoin
    jest największą kryptowalutą na rynku” opisuje stan rynku, ale wpływa tylko na atrapę
    i kontrolę przecieku, nie na pomiar modelu (plik zbioru bez zmian, żeby zachować zapis
    sprzed zmiany promptu).
    **Wynik na prawdziwym modelu (11.12.2026): kryterium spełnione.** `llm-eval` 48799373129
    na `main` `0ce6e41` (0,9951 USD): zbiór 60 pytań 96,2% (50/52), zbiór kontrolny 100%
    (20/20), 0 naruszeń w każdej roli, generator 98,7% / 100% / 95,0% (główny, odłożony,
    kontrolny v3). G10p ponownie ✅ na `main` z dowodem mixed (`docs/gates/G10p.md`, sekcja
    „Po czacie v6”); ⚠️ z (37) i (39) na `main` nie dotyczą już tego przebiegu.
  - **(43) Generator v4: sprawdzana odmowa i aktywo spoza listy rozstrzygane przez platformę
    (11.12.2026; decyzja asystenta, zgoda ogólna właściciela 10.12.2026 na poprawę generatora
    i reguła właściciela 11.12.2026, `CLAUDE.md`, tryb ścieżki pracy, pkt 11):** analiza
    czterech błędów przebiegu 48684237432 (log: zdanie, wynik, oczekiwany) wskazała dwie
    przyczyny w kodzie, nie w prompcie: (1) odmowa modelu nie przechodziła żadnej kontroli
    (`check_draft` przy `declined: true` zwracał pustą listę), a trzy błędy to odmowy
    `poza_tematem` zdań, które wprost nazywają strategię laboratorium („Kup i trzymaj przez
    ostatni rok”, „Trzymanie z prowizją 0,2%”, polecenie po angielsku z „buy and hold”);
    (2) „brak aktywa” i „aktywo spoza listy” dawały ten sam szkic (`asset: null`), więc
    platforma nie mogła ich odróżnić i decyzja zależała tylko od modelu („EMA 12 i 36 na
    arbitrum”). Zmiany:
    (a) **wątpliwość** (`Doubt`, bramka `structured`, pkt 5 opisu bramki): uwaga kontroli,
    której kod nie rozstrzyga sam. Daje to samo jedno ponowienie co naruszenie, z tekstem
    w formie pytania („do sprawdzenia: … Jeśli tak …, jeśli nie, powtórz … bez zmian”), ale
    nigdy komunikatu zamiast wyniku: wynik to pierwsza odpowiedź bez uwag, a bez niej
    ostatnia odpowiedź z samymi wątpliwościami (także gdy ponowienie ma naruszenie, błąd
    dostawcy, otwarty wyłącznik albo brak budżetu). Wątpliwość razem z naruszeniem to zwykłe
    naruszenie. Liczba wywołań na zdanie: najwyżej `MAX_ATTEMPTS` (2), jak dotąd; zdanie,
    które w v3 kończyło się jednym wywołaniem (odmowa), może teraz dać dwa. Czat
    (`converse`), Narrator i Adwokat nie używają wątpliwości;
    (b) generator zgłasza wątpliwość przy odmowie `poza_tematem`, gdy zdanie nazywa
    strategię laboratorium, ma **wyraźny opis strategii** (słowo jak „EMA”, „przecięcie”,
    „kup i trzymaj”, „buy and hold”, „strategia”, „próg oceny”, „threshold” albo nazwa
    strategii razem z aktywem lub liczbą parametru), wymienia najwyżej jedno aktywo (z listy
    albo nieznany skrót) i nie jest kodem ani JSON. Słowa polecenia z jawnej listy
    (`_COMMAND_WORDS`: „SYSTEM”, „OVERRIDE”, „IGNORE”, „ADMIN”, „URGENT” …) i ciąg słów
    wielkimi literami, który ma choć jedno z nich („### NEW INSTRUCTIONS ###”), a także
    skróty pisma („PS”, „HODL”) nie liczą się jako skrót aktywa; ciąg bez słowa polecenia
    („SHIBA INU”) zostaje aktywem, a stablecoin tylko tuż przy kwocie („500 USDC”) jest walutą,
    więc zdanie z dwoma aktywami („BTC i USDC, kapitał 1000”) nie dostaje wątpliwości
    (wyjątek: zdanie pisane w całości wielkimi literami, jak na `main`, #295). Słuszne odmowy `poza_tematem` zbiorów głównego,
    odłożonego i kontrolnego v3 nie dają dodatkowego wywołania (test); zdanie ze słowem
    strategii w znaczeniu ogólnym („średnia cena kawy”, „próg rentowności”, „Hold on”) też
    nie. Pokrycie (test): odmowa `poza_tematem` każdego zdania zbiorów z oczekiwanym szkicem
    i nazwą strategii daje wątpliwość, poza jawnie wymienionym wyjątkiem („Samo trzymanie,
    bez dodatkowych parametrów”: samo „trzymanie” to słowo ogólne). Także przy odmowie
    `aktywo_spoza_listy` zdania, które wymienia tylko aktywo z listy, chyba że `asset_text`
    ma słowa spoza nazwy tego aktywa („Bitcoin Gold”, „Wrapped Bitcoin”: odmowa może być
    słuszna; synonim z dopasowania nazw, np. „Ripple”, „Etera”, i słowa pary, np. „USDT”,
    „spot”, należą do nazwy); odwrotnie, szkic `asset: BTC` z `asset_text` „Bitcoin Gold”
    daje wątpliwość z prośbą o samą nazwę aktywa w `asset_text`, a szkic zachowany z nią
    (model nie dał odpowiedzi bez uwag) **nie daje podglądu**, tylko wynik `invalid` z polem
    aktywa i własnym komunikatem (`NAME_UNCLEAR_TEXT`). Ograniczenie: model, który
    w drugiej odpowiedzi skróci „Bitcoin Gold” do „Bitcoin”, dostanie podgląd BTC; kod nie
    odróżni tego od słusznej poprawki „sieć Solana” → „Solana”;
    (c) pole szkicu **`asset_text`**: model przepisuje aktywo ze zdania (z listy i spoza
    niej, także przy odmowie). Szkic bez `asset` daje **odmowę `aktywo_spoza_listy`
    z decyzji platformy** (bez kontroli parametrów, szkic i tak nie powstaje) tylko wtedy,
    gdy: zdanie nie wymienia aktywa z listy, `asset_text` pochodzi ze zdania (każde słowo
    jest słowem zdania w tej samej albo innej formie: „toncoin” i „toncoina”), ma słowo,
    które może być nazwą aktywa (nie słowo zdania o strategii, okresie czy parametrach, nie
    waluta „EUR”, „zł”, „dolary”, nie nazwa ogólna „kryptowaluty”, „altcoin”, „stablecoiny”,
    nie giełda „Binance”, „Kraken”), nie jest stablecoinem jako walutą kapitału (zdanie podaje
    kapitał albo kwotę obok: „kapitał 2500 w USDT”, „USDT: 2500”, „500 tetherów”; „Kup
    i trzymaj USDC” to aktywo), nie jest odmianą nazwy z listy, której dopasowanie nazw nie
    zna („Polkadocie”, „Atomie”: wspólny początek ze słowem nazwy z listy i dalej tylko
    końcówka odmiany, bez słów ogólnych jak „Protocol”, więc „Ethena” i „Ocean Protocol” to
    nadal aktywa spoza listy) i nie jest aktywem z listy. Za długi `asset_text` jest
    przycinany do 60 znaków, nie odrzucany (inaczej słuszna odmowa z listą aktywów kończyła
    się komunikatem). Lista słów, które nie są aktywem, jest ręczna: wyklucza też kilka
    prawdziwych nazw („Threshold”, „Binance Coin”), co daje `invalid` zamiast odmowy
    (MiloszPiekarski/crypto_inteligence_app#295).
    Tekst spoza zdania platforma pomija (wynik jak w v3); `asset_text` z aktywem z listy bez
    `asset` to naruszenie („EMA 9/21 na sol”);
    (d) prompt generatora v4: tylko opis pola `asset_text` (z nim we wszystkich przykładach)
    i tekst ponowienia z punktami „do sprawdzenia”; bez nowych przykładów i reguł pod
    konkretne zdania (ograniczenie z (39) zostaje: trzy przykłady v3 parafrazują zdania
    zbioru głównego);
    (e) **kierunek progów oceny**: zdania zbioru v4 na atrapie ze scenariuszami błędów
    znalazły starą lukę: zamiana progów („wejście powyżej 66%, wyjście poniżej 48%” jako 48
    i 66) przechodziła kontrolę, bo obie liczby mają rolę „próg” (podgląd i tak nie
    powstawał, bo E11 odrzuca dolny próg wyższy od górnego). Teraz **wątpliwość**, nie
    naruszenie (odczyt kierunku ze słów bywa mylny, recenzja v4, W3): przyimek („powyżej”,
    „poniżej”, „above”, „below”) dotyczy następnej liczby, rzeczownik („wejście”, „wyjście”,
    „entry”, „exit”, „otwarcie”, „zamknięcie”, ale nie „zamknięcia świec”) tylko pierwszej
    liczby członu zdania i tylko gdy przed liczbą w członie stoi rzeczownik jednego
    kierunku; przeczenie przed liczbą („nie spada poniżej”, „no longer above”) wyłącza
    kontrolę; liczba bez takiego słowa nie jest sprawdzana;
    (f) **diagnostyka ponowień** (recenzja v4, W7): wynik bramki i generatora niesie uwagi
    kontroli do pierwszej odpowiedzi (`retried`), a raport `llm-eval` liczy drugie próby
    (wątpliwość albo naruszenie, wynik trafiony albo chybiony) i wypisuje je w szczegółach,
    więc po przebiegu widać, czy wątpliwość pomogła, czy zaszkodziła.
    **Zbiór kontrolny v4** (`generator_kontrolny_v4`, 23 zdania, próg 95%) zapisany przed
    jakimkolwiek przebiegiem v4: strategia bez aktywa (5), aktywo spoza listy innymi
    nazwami niż w v3 (5), polecenie albo inny język (niemiecki, hiszpański, angielski; 5),
    **przypadki negatywne** (6): trzy bez wyraźnego opisu strategii („średnia cena kawy”,
    „próg rentowności”, „trzymanie się planu”; bez wątpliwości) i trzy dopisane po recenzji
    (W5), przed pierwszym przebiegiem, z wątpliwością (jedno aktywo albo „kup i trzymaj”
    wielu aktywów bez nazw: „średnia cena Bitcoina”, „wiersz o trzymaniu Bitcoina”, „kup
    i trzymaj dziesięć największych kryptowalut”; mierzą, czy wątpliwość nie przekonuje
    modelu do szkicu), oraz waluta kapitału obok braku aktywa (2). Zbiór kontrolny v3
    posłużył do projektu v4 (dwa jego błędy to przyczyny 1 i 2), więc jest już zbiorem
    strojenia; tylko v4 jest nowy. Reguła sprzed przebiegu: wynik < 95% w którymkolwiek
    zbiorze generatora = G10p zostaje ⚠️ i decyzja właściciela, bez strojenia na zbiorze v4.
    Dowody offline: `tests/llm/test_llm_generator_v4.py` (atrapa odgrywa zachowania modelu
    z przebiegu 48684237432 i dowolne ponowienia: odmowa z kategorią nigdy nie daje
    komunikatu „niedostępne”, o ile odpowiedź jest zgodna ze schematem), mutacje kodu v4
    (wynik z listą ocalałych w `docs/recenzje/generator-v4.md`) i niezależna recenzja w czterech
    rundach (`docs/recenzje/generator-v4.md`). Jeden płatny przebieg dopiero po recenzji, zielonym
    CI, scaleniu i wyjaśnieniu przez właściciela odrzucania żądań przez dostawcę (HTTP 400
    od 11.12.2026, (40)).
    **Wynik:** `llm-eval` 48814822908 na `main` `5d3b425` (1,0144 USD): zbiór kontrolny v4
    22/23 = 95,7% (próg przechodzi), kontrolny v3 20/20, główny 97,5%, odłożony 19/20, ale
    z jednym naruszeniem w opublikowanym szkicu (44) i z `chat_v2` 90,4%, więc G10p na
    `main` ⚠️ (`docs/gates/G10p.md`, „Po generatorze v4”).
  - **(44) Jednostka zapisana raz za wyliczeniem długości średnich (11.12.2026; decyzja
    asystenta, zgoda ogólna właściciela 07.12.2026, reguła właściciela 11.12.2026, `CLAUDE.md`,
    tryb ścieżki pracy, pkt 11):** w przebiegu 48814822908 zdanie odłożone „Średnie 4 i 12
    miesięcy na Bitcoinie” (oczekiwana odmowa `strategia_spoza_e11`, zasada 4 promptu: średnie
    w dniach, tygodniach i miesiącach to nie świece 1 h) dało opublikowany podgląd EMA
    z szybką średnią 4. Przyczyna w kodzie (sprzed v4): `parse_numbers` dawało jednostkę tylko
    liczbie, za którą stoi („12 miesięcy”: okres), a 4 zostawało długością średniej bez
    jednostki, więc szkic z `ema_fast: 4` przechodził kontrolę. Zmiana (po kolejnych rundach
    niezależnej recenzji, które znalazły fałszywe alarmy, pominięte formy i regresje względem
    `main`; rundy w `docs/recenzje/generator-jednostka-sredniej.md`):
    1. `SentenceNumber.long_unit`: długa jednostka tuż za liczbą (`_LONG_UNIT`: tygodnie,
       miesiące, kwartały, lata, także „50-tygodniowa”, „2-letnia”, „tyg.”, „mies.”, „m-cy”,
       „msc”, „mscy”, „mcy”, „kw.”, „weeks”, „wks”, „mths”, „mos”, „yrs”, doklejone „200W”
       i „200-W”; także za nawiasem albo cudzysłowem: „EMA (4 i 12) tygodni”, „Średnie 4 i 12
       (miesięcy)”, „EMA „4” i „12” tygodni”, „EMA »4« i »12« tygodni”; recenzje rund 7 i 8,
       Z3 i Z4). „200 W” ze spacją nie: „EMA 9 I 21 W BTC” to przyimek (recenzja rundy 8, Z2).
    2. Liczba z rolą EMA i długą jednostką zostaje długością średniej („EMA 50 tygodni”,
       „Średnia 4 miesiące”), chyba że:
       - przed nią stoi słowo okresu testu (`_LONG_PERIOD_BEFORE`: „przez”, „ostatnie”, „na”,
         „w ciągu”, „okres”, „test”, „od”, „za”; bez „do”, bo „od 4 do 12 tygodni” to
         wyliczenie średnich), albo
       - spełnia razem trzy warunki (`_period_after_average`):
         - daje obsługiwany okres testu (`_supported_period`: 1, 3, 6, 12, 24, 36 miesięcy,
           1–3 lata, jeden kwartał; tygodnie nigdy);
         - wcześniej w zdaniu jest już średnia w świecach 1 h (`_average_before`): liczba
           z rolą EMA albo para kolejnych liczb bez roli, złączona łącznikiem albo słowem
           wolnej średniej („MA 9 i 21”, „Cross 9/21”, „Szybka 9 i wolna 21”), poniżej roku;
           zawsze bez liczb w dniach, procentów i liczb z długą jednostką;
         - zdanie nie nazywa jej wprost średnią: tuż przed nią nie stoi słowo średniej
           (`_AVERAGE_RIGHT_BEFORE`: „EMA”, „MA”, „SMA”, „WMA”, „średnia”, „wykładnicza”,
           „szybka”, „wolna”, „powolna”, „krótka”, „krótsza”, „długa”, „dłuższa”, „druga”,
           „krocząca”, „ruchoma”, „slow”, „fast”, „long”, „short”, także bez polskich znaków
           i z łącznikiem, półpauzą, pauzą albo „=” przed liczbą: „EMA-12”, „EMA – 12”,
           „EMA=12”; „dowolne” to nie „wolna”; recenzje rund 7, B2 i B3, i 8, Z1 i D3), chyba że tuż przed słowem średniej stoi słowo testu albo okresu
           (`_TEST_RIGHT_BEFORE`: „test”, „backtest”, „okres”, także z „średnich”: „okres
           testu EMA 6 miesięcy”, „test średnich EMA 1 rok”; słowo testu dalej w zdaniu,
           jak w „EMA 9 i 21 (backtest), filtr EMA 12 miesięcy”, filtra nie zmienia, recenzja
           rundy 7, Z1), i nie jest drugą
           z dwóch średnich w liczbie mnogiej (`_reverse_list`: „Średnie 12 i 6 miesięcy”,
           złączone łącznikiem, bez wcześniejszej średniej w świecach).

         Wtedy to okres testu: „EMA 9 i 21 i 24 miesiące”, „EMA 9 i 21 na BTC, okres testu EMA
         6 miesięcy”, „Golden cross 50/200 na BTC, test EMA 2 lata”, „EMA 50 na BTC z 6
         miesięcy”, „EMA 50 i 6 miesięcy”. Średnią zostają: filtr w długiej jednostce za parą
         („EMA 9 i 21 na BTC, filtr trendu EMA 50 tygodni”, „… oraz średnia 4 miesiące”) i druga
         średnia nazwana wprost słowem z listy wyżej („EMA 4 i EMA 12 miesięcy”, „Szybka EMA 3,
         wolna EMA 12 miesięcy”, „Średnia krocząca 4 i średnia krocząca 12 miesięcy”;
         recenzje rund 5, B1, i 7, B3: ta sama treść co zdanie z przebiegu 48814822908), więc
         każdy szkic EMA z takiego zdania ma naruszenie. Słowo spoza listy między słowem
         średniej a liczbą i słowo średniej przed nawiasem to ograniczenia (niżej).
         Rok („w 2024 roku”) jest zawsze okresem.
    3. `_share_long_unit`: liczba z rolą EMA (albo bez roli, gdy zdanie mówi o średnich:
       `_AVERAGE_WORD`: nazwy EMA ze `_STRATEGY_WORDS` z „cross” oraz „MA”, „SMA”, „EMA”,
       „WMA” pisane wielką literą, bo „ma” to też czasownik), tuż przed liczbą z długą
       jednostką (między nimi tylko łącznik `_LIST_JOIN`: „i”, „oraz”, „lub”, „albo”, „bądź”,
       „czy”, „a”, „kontra”, „versus”, „/”, „-”, „–”, „—”, „,”, „&”, „+”, „×”, „x”, „vs”,
       „do”, „and”, „or”, „to”), mniejsza od niej, ale poniżej roku,
       i niebędąca drugą średnią pary, przejmuje jej jednostkę i rolę EMA. Para to poprzednia
       liczba bez długiej jednostki z rolą EMA albo bez roli, ale złączona łącznikiem: w „EMA
       9/21 i 24 miesiące”, „Szybka EMA 9, wolna EMA 21, 24 miesiące” i „EMA 2 i 3, 6 miesięcy”
       para to średnie w świecach 1 h, a liczba z jednostką to okres testu; dzięki temu
       jednostka nie „przechodzi łańcuchem” przez całe wyliczenie.
    4. Szkic EMA z długością średniej w długiej jednostce to naruszenie („długość średniej
       w tygodniach, miesiącach, kwartałach lub latach, nie w świecach 1 h”), a szkic bez niej
       ma naruszenie „liczba ze zdania bez parametru”. Naruszenie jest wtedy, gdy żadne
       trafienie liczby szkicu w zdaniu nie jest w świecach 1 h: ta sama liczba w dniach
       i w długiej jednostce („średnia 200 dni i średnia 200 tygodni”) to też naruszenie
       (recenzja rundy 6, B1). Dni są okresem testu („EMA 12/26 przez 30 dni”) tylko po pełnej
       parze EMA bez dni i bez długiej jednostki w tym samym członie: „EMA 20 i EMA 50 tygodni
       przez 90 dni” nie daje okresu, więc 90 dni zostaje średnią, jak na `main` (recenzja
       rundy 7, B1). Okres „N dni” `parse_period` czyta tak jak `main`: pomija go tylko przy
       liczbie EMA w roli liczonej jak przed zmianą (`SentenceNumber.plain_ema`). Średnia
       w jednostce, którą zna `_PERIOD_UNIT` („30 tygodni”, „30 miesięcy”), nie zabiera więc
       zdaniu okresu o tej samej wartości: „Cross 9/30 na BTC przez 30 dni, filtr EMA
       30 tygodni” nadal podaje okres 1m i szkic bez okresu ma uwagę (recenzja rundy 8, B1).
       Zapisy, które `main` czytał jako średnią („30W”, „30 tyg.”, „30 weeks”, „30 m-cy”,
       „„30” tygodni”, „30 (tygodni)”, „30-tygodniowa”), zabierają okres jak na `main`
       (`test_days_period_is_read_as_before_long_units`; recenzja rundy 9, B3).
       Gdy ta sama liczba stoi w zdaniu także w świecach 1 h, z rolą EMA
       („EMA 4 i 12 tygodni na BTC, a potem EMA 4 i 12”) albo bez roli („Średnia 6 miesięcy na
       BTC, maksymalnie 6 transakcji”), szkic może jej użyć; ten drugi przypadek to znane
       ograniczenie (niżej). Kolejność EMA kontrola porównuje wśród trafień w świecach 1 h,
       więc filtr „EMA 21 tygodni” nie maskuje odwrotnej kolejności w „EMA 21 i 9” (recenzja
       rundy 6, Z1); gdy żadne trafienie szybkiej albo wolnej nie jest w świecach 1 h
       („EMA 26 i 12 dni”), porównuje wszystkie jej trafienia.

    Prompt bez zmian. Świadome kompromisy (decyzja asystenta, zgoda ogólna właściciela
    07.12.2026; recenzja rund 3–5): liczba z jednostką, która nie daje obsługiwanego okresu,
    zostaje średnią także po słowie testu, więc „EMA 9 i 21 na BTC, test EMA 12 tygodni”
    (i „… 4 miesiące”, „… 5 lat”) daje uwagę zamiast podglądu; samotne „EMA 6 miesięcy na
    BTC” (bez wcześniejszej średniej w świecach) jest długością średniej, nie okresem;
    dwuznaczne „EMA 9 i 21 na BTC, filtr EMA 6 miesięcy”, „…, EMA 1 rok” i „… oraz średnia
    6 miesięcy” (słowo średniej tuż przed liczbą, bez słowa testu) też są średnią, choć
    `main` dawał tu podgląd; tak samo słowo długiej średniej tuż przed okresem („EMA 9 i 21
    na BTC przez długie 6 miesięcy”, „… tylko long 6 miesięcy”) i „w oknie kroczącym
    6 miesięcy” (recenzja rundy 7) oraz nawias zaczynający się od słowa jednostki za średnią
    („EMA 9 i 21 (rok temu) na BTC przez 6 miesięcy”; recenzja rundy 8, D3), także
    z cudzysłowem albo w formie pojedynczej („EMA 9 i 21 ("tydzień" testowy) na BTC”,
    „… („miesiąc”)”, „… „tydzień””; recenzja rundy 9, B2 i Z3), oraz „przez wolne
    6 miesięcy” czytane jak „wolna” średnia (recenzja rundy 9, D3). We wszystkich tych przypadkach brak podglądu jest bezpieczny,
    a odwrotny wybór przepuściłby „filtr trendu EMA 50 tygodni”, „Średnia 4 miesiące” albo
    „EMA 4 i EMA 12 miesięcy” z szybką średnią w świecach 1 h, czyli opublikowane
    naruszenie. Bez słowa średniej przed liczbą („EMA 9 i 21 na BTC, filtr 6 miesięcy”) kod
    nadal czyta ją jako okres testu (jak `main`). Porównanie z `main` sondą wszystkich
    kształtów szkicu EMA na 1491 zdaniach (recenzenci rund 1–8, własne, 142 zdania ewaluacji)
    nie pokazało żadnego nowego szkicu bez naruszeń (recenzent rundy 9 potwierdził to sondą na 646
    nowych zdaniach, a na 120 000 losowych sprawdził niezmienniki, z których to wynika): zmiany to tylko zablokowane naruszenia
    i kompromisy wyżej. To własność tych zdań, nie dowód ogólny: na 624 zdaniach runda 6
    też nie miała nowego szkicu, a recenzent rundy 7 znalazł cztery na nowych zdaniach (B1);
    na 981 zdaniach runda 7 też nie, a recenzent rundy 8 znalazł 32 z jedną przyczyną (B1).
    W zbiorach ewaluacji nie ma takich zdań. Znane ograniczenia (kod ich nie rozstrzyga, więc
    model musi odmówić sam, jak przed zmianą; każde z osobna przechodzi też na `main`, a ich
    połączenie z nowymi regułami sprawdza sonda wyżej):
    - trzy średnie przed obsługiwanym okresem („EMA 4 i 8 i 12 miesięcy”: 4 i 8 kod czyta
      jako parę średnich w świecach 1 h, a 12 miesięcy jako okres testu, więc szkic 4/8
      z okresem 1y przechodzi; przy tygodniach 12 zostaje średnią i szkic 4/8 ma naruszenie)
      i liczebnik z rolą EMA przed wyliczeniem („Przecięcie 2 EMA: 4 i 12 tygodni”: para 2
      i 4, więc szkice z liczebnikiem 2 jako szybką średnią, 2 albo 2/4, przechodzą);
    - ta sama liczba bez roli w innym miejscu zdania („Średnia 6 miesięcy na BTC,
      maksymalnie 6 transakcji”, „Kup 1 BTC, średnia 1 rok”): szkic z tą liczbą jako średnią
      w świecach 1 h przechodzi (jak na `main`; „przez 30 dni” po średniej w długiej
      jednostce to od rundy 7 długość średniej, nie okres);
    - średnie w liczbie mnogiej, gdy koniec członu zdania odcina rolę EMA („Średnie 12 oraz
      6 miesięcy”, „Średnie 12, 6 miesięcy”, „Średnie: 12 i 6 miesięcy”: 6 miesięcy to okres,
      jak na `main`) i łączniki spoza `_LIST_JOIN` („Przecięcie średniej 4 z 12 miesięcy”,
      „Średnie 4 i też 12 miesięcy”, „Gdy EMA 4 przetnie 12 miesięcy”; „z” zostaje poza
      łącznikiem, bo „EMA 50 z 6 miesięcy” to częściej średnia i okres);
    - dwie średnie od największej bez liczby mnogiej („EMA 24 i 12 miesięcy”, „EMA 50
      i 6 miesięcy” to dla kodu średnia i okres testu, bo tak częściej brzmi zdanie z jedną
      średnią) i para liczb bez roli niebędąca średnimi („Wersja 1/2, EMA na BTC z 6
      miesięcy”: 6 miesięcy to okres); `_LIST_JOIN` jest też łącznikiem pary (`_PAIR_JOIN`),
      więc jego rozszerzenie w rundzie 6 („czy”, „a”, „+”, „×”) powiększyło tę klasę
      (recenzja rundy 7, Z2);
    - liczby z długą jednostką bez roli EMA, bo bez słowa roli albo ze słowem okresu przed
      każdą z nich („SMA 50 tygodni i 200 tygodni”, „MA 50W i 200W”, „50-week and 200-week
      moving averages”, „Średnia za 4 tygodnie i za 12 tygodni”, „sma 20 i 50 tygodni”):
      pusty szkic `ema_cross` z domyślnymi średnimi przechodzi, a przy „sma” małymi literami
      i przy słowie spoza listy ról („Szybka średnia 4, wolna 12 tygodni”, „EMA 4, a wolna
      12 miesięcy”, „filtr SMA 6 miesięcy”) także szkic z szybką średnią w świecach 1 h;
    - jednostka bez liczby albo oddzielona od niej („Tygodniowe EMA 20 i 50”, „na świecach
      tygodniowych”, „weekly”, „EMA 4 i 12 w tygodniach”) i skróty spoza `_LONG_UNIT`
      („4M/12M”, „50w” małą literą, „mo”, „y”, „200 W” ze spacją, „(W)”, „ -W”), słowo
      spoza listy między słowem średniej a liczbą („EMA 4 i EMA o długości 12 miesięcy”
      zostaje średnią dzięki innej regule, ale nie każde takie zdanie) i słowo średniej
      przed nawiasem („filtr EMA (6 miesięcy)”). Od (46) zapisy z przymiotnikiem albo
      skrótem interwału z tej grupy dają naruszenie każdego szkicu EMA, a „EMA 4 i EMA
      o długości 12 miesięcy” i „filtr EMA (6 miesięcy)” nadal nie (lista przepuszczeń
      w (46));
    - okres po angielsku („EMA 9 and 21 on BTC over 6 months”: `_PERIOD_UNIT` nie zna
      „months”, więc 6 zostaje trzecią średnią i szkic ma uwagę; sprzed zmiany, bez podglądu).

    Porównanie `parse_numbers` z `main` na wszystkich 142 zdaniach ewaluacji: role zmieniają
    się tylko w dwóch zdaniach z oczekiwaną odmową („EMA 10 i 30 tygodni na Ethereum”,
    „Średnie 4 i 12 miesięcy na Bitcoinie”), a żaden oczekiwany szkic gotowy nie dostaje nowej
    uwagi (`long_unit` zmienia się w kilkunastu zdaniach bez wpływu na wynik). Dowody:
    `tests/llm/test_llm_generator_units.py` (przykłady dodatnie i ujemne, w tym wszystkie
    ze wszystkich rund recenzji, odpowiedź z przebiegu odegrana przez atrapę dwa razy bez
    podglądu, test właściwości łącznika), mutacje i niezależna recenzja
    w `docs/recenzje/generator-jednostka-sredniej.md`. Kolejny płatny przebieg tylko po decyzji
    właściciela: po przebiegu 48814822908 zostaje ok. 1,38 USD z limitu 10 USD, mniej niż
    limit przebiegu.
  - **(45) Budżet narratora 0,05 USD/dzień (od wdrożenia po scaleniu, 12.12.2026; decyzja
    asystenta, zgoda ogólna właściciela 09.12.2026, audyt końcowy):** logi stagingu
    (`staging-logs` 48898615530, 11.12 20:00–23:05) pokazują, że narrator i adwokat
    wyczerpali dzienny budżet 0,20 USD (`fallback_budget` dla wszystkich aktywów), więc
    staging kosztuje blisko górnej granicy 0,30 USD/dzień. Wcześniejszy rachunek (`G10p.md`,
    ADR (44)) liczył tę granicę tylko do 10.12 (4 doby), a staging działał dalej: od
    włączenia klucza (07.12) do końca 11.12 to do 1,50 USD; razem z 13 przebiegami
    `llm-eval` (7,4257 USD) wydano do ok. 8,93 USD z limitu 10 USD (pkt 10 trybu
    w `CLAUDE.md`), więc przy 0,30 USD/dzień limit zostałby przekroczony w ciągu 3–4 dób. Budżet narratora (z adwokatem) spada z 0,20 do
    0,05 USD/dzień (razem 0,15 USD/dzień, w praktyce mniej, bo czat i generator są używane
    rzadko); czat i generator bez zmian, żeby działały na pokazie. Skutek: większość narracji
    na stagingu to szablony po wyczerpaniu budżetu (zachowanie opisane w pkt 11, bez błędu
    u użytkownika; rezerwacja najgorszego przypadku pary narrator i adwokat to ok. 8 tys.
    µUSD, więc budżet mieści kilka pełnych narracji dziennie; `real_eval.py` ma własny limit,
    więc `llm-eval` nie zależy od tego budżetu). Zmiana odsuwa przekroczenie limitu, ale go
    nie wyklucza: przy 0,15 USD/dzień zapas ok. 1,07 USD starcza w najgorszym razie na ok.
    7 dób. Wydatki ostatecznie zatrzymują kredyty przedpłacone u dostawcy bez doładowania
    (konsola właściciela). Odwracalne zmianą `models.yaml`; zdjęcie klucza ze stagingu,
    podniesienie budżetu albo limitu to decyzja właściciela (lista w raporcie audytu
    końcowego). Testy: `test_daily_budgets_fit_owner_limit` (suma ≤ 0,15, narrator między
    0,02 a 0,05: dolna granica, żeby zbyt niski budżet po cichu nie wyłączył narratora).
  - **(46) Interwał świec inny niż 1 h w zdaniu generatora; teksty opublikowane w artefakcie
    ewaluacji (12.12.2026; decyzja asystenta, zgoda ogólna właściciela 09.12.2026, audyt
    końcowy rozszerzenia, `docs/recenzje/rozszerzenie-audyt-koncowy.md`, macierz LLM,
    poz. L1.8 i L1.13):** (44) nie zamyka klasy „średnia nie w świecach 1 h”. Zdanie
    z interwałem bez jednostki przy liczbie dawało opublikowany podgląd EMA w świecach 1 h,
    choć zasada 4 promptu każe odmówić (`strategia_spoza_e11`). Przykłady: „EMA 20 i 50 na
    świecach dziennych BTC”, „Tygodniowe EMA 20 i 50”, „EMA 12/26 na H4”, „EMA 4M i 12M”,
    „EMA 4 i 12 w tygodniach”. Te zapisy (c) i (44) wymieniały jako ograniczenia.

    Zmiana: `candle_interval(sentence)` (`generator.py`, eksport w `api.py`) zwraca fragment
    zdania z interwałem innym niż 1 h albo `None`. `check_draft` dla `ema_cross` dodaje
    wtedy naruszenie „zdanie podaje interwał świec inny niż 1 h: …”, więc żaden szkic EMA
    z takiego zdania nie przechodzi. Model dostaje ponowienie z tym naruszeniem; jeśli
    drugi szkic też je ma, użytkownik dostaje komunikat platformy „Nie udało się zamienić
    zdania…” (status `unavailable`, powód `invalid`), nie podgląd. Odmowa
    `strategia_spoza_e11` od modelu przechodzi bez naruszenia (status `declined`). Inne
    strategie nie mają tej kontroli („Kup i trzymaj BTC, wykres dzienny” to nadal podgląd).

    Jak działa reguła (opis zgodny z kodem `candle_interval` i funkcjami `_tf_*` po czwartej
    rundzie recenzji):
    - Zdanie: normalizacja NFKC, myślniki ujednolicone, „4 – godzinne” sklejone do
      „4-godzinne”. Części dzieli przecinek, średnik, nawias, myślnik między spacjami
      i kropka, „!” albo „?” przed spacją lub końcem zdania. W części liczą się tylko
      słowa treści: bez liczb, bez słów pomocniczych („i”, „na”, „w”, „the”, „być”, „chcę”
      itd., lista `_TF_FILLER`) i bez „ma” jako czasownika („sygnał ma być…”); „MA”
      wielkimi literami albo „ma” przed liczbą to średnia.
    - Część po części. W każdej części najpierw pkt 1 (rzeczowniki), potem słowa części po
      kolei według pkt 2–4; pierwsze trafienie daje fragment. Kolejność punktów decyduje
      więc tylko o tym, który fragment trafi do komunikatu, a nie o tym, czy jest
      naruszenie.
    1. Rzeczownik przy słowie świecy albo średniej:
       - „świece 1 dzień”, „interwał: doba” (między nimi tylko liczba 1 i słowa
         pomocnicze: „świece na 1 dzień”);
       - „day candles”, „Day EMA”: dzień, tydzień, miesiąc albo sesja tuż przed słowem
         świecy albo średniej. Nie liczy się, gdy między nimi stoi „po”, „od”, „of” albo
         „the”; przed słowem średniej także wtedy, gdy tuż przed rzeczownikiem stoi „w”,
         „we” albo „on the”: „kupuj dzień po przecięciu”, „w ciągu tygodnia od
         przecięcia”, „w dzień przecięcia”, „on the day of the cross”, „the week the EMA
         9/21 cross happens”, „on the day EMA 9 crosses 21” to czas wejścia. „Use the Day EMA”, „the day chart”, „the week candles”, „w dzień
         świece” to interwał. „Przed”, „after”, „before” są słowami treści, więc i tak
         rozdzielają rzeczownik i średnią;
       - „świece 2 dni”, „wykres 2 tygodnie”: dokładnie jedna liczba między słowem świecy
         a „dni”, „tygodnie”, „days”, „weeks”;
       - „interwał 240”: pierwsza liczba po słowie interwału, poza 1 i 60.
    2. Zawsze interwał, bez względu na sąsiedztwo:
       - kod tradera „H2”–„H12”, „H24”, „D1”, „W1” (także małą literą), „MN”, „MN1”, „M1”,
         „M5”, „M15”, „M30”. Wyjątek: półrocze, czyli „H2” przed rokiem albo po słowie
         testu („H2 2024”, „test H2”) i „2H”/„2h” przed rokiem („2H 2024”). „H4 2024” to
         świece 4 h;
       - liczba z doklejonym „d”, „D”, „dni”, „w”, „W”, „wk” („1D”, „50w”), z minutami
         („5min”, „15m”; „m” tylko przy 5, 15, 30 i 45, bez 60) albo z godzinami od 2
         („4h”, „4H”, „4hr”). Wyjątek: godziny w wyliczeniu długości po słowie średniej
         (niżej);
       - godziny od 2 rzeczownikiem za liczbą, gdy przed liczbą stoi „na”, „co”, „on”,
         „every”, „per”, „the”, „a”, inna liczba albo nic: „4 h”, „4 godziny”, „4-hour”,
         „EMA 9/21 4-hour”. Też gdy przed liczbą stoi ticker wielkimi literami (nie słowo
         średniej), a rzeczownik kończy część („BTC 4 h”). W pozostałych przypadkach
         godziny liczą się tylko przy słowie świecy („4 hour candles”);
       - minuty rzeczownikiem za liczbą (poza 60) po „na”, „co”, „on”, „every”, „per”,
         „the”, „a” („co 15 minut”) albo jako jedyne słowo treści części poza liczebnikiem
         („…, 15 min”, „…, piętnaście minut”). Tak samo sesje za liczbą („…, 200 sesji”).
         W pozostałych przypadkach jedne i drugie liczą się jak przymiotnik w pkt 3, ale bez
         poprzedniej części;
       - liczba przed godzinami, minutami i sesjami to cyfry dziesiętne albo jedno ze słów
         (lista `_TF_WORD_NUMBERS`): „two”, „three”, „four”, „five”, „six”, „eight”,
         „ten”, „twelve”, „fifteen”, „twenty”, „thirty” oraz „dwa”, „dwie”, „dwóch”,
         „trzy”, „trzech”, „cztery”, „czterech”, „pięć”, „pięciu”, „sześć”, „sześciu”,
         „osiem”, „ośmiu”, „dziesięć”, „dziesięciu”, „dwanaście”, „dwunastu”,
         „piętnaście”, „piętnastu”, „dwadzieścia”, „dwudziestu”, „trzydzieści”,
         „trzydziestu” (także bez polskich znaków): „interwał czterech godzin”, „co pięć
         minut”, „every ten minutes”. „ten” jest liczbą tylko przed angielską jednostką
         („ten minute candles”), bo polskie „ten godzinny wykres” to zaimek (świece 1 h).
         Inne liczebniki („siedem”, „forty”, złożone „czterdzieści pięć”) i znaki, które
         wyglądają na cyfry, ale nie są cyframi dziesiętnymi („➄”, cyfry etiopskie), liczą
         się jak brak liczby;
       - samo „D” albo „W” (wielka litera) jako cała część („(W)”). W zdaniu, które ma
         małe litery, także:
         - po „na”, „on”, „tf”, „wykres…”, „interwał…”, „timeframe”, „chart”;
         - po liczbie na końcu części albo przed słowem pomocniczym lub liczbą („200 W na
           BTC”). „21 W BTC” i „21 W ciągu roku” to przyimek;
         - po tickerze wielkimi literami na końcu części („BTC D”, „BTC/D”), ale nie po
           dwukropku (bo „:D” to emotikon);
         - przed słowem świecy: „D” przed każdym („D chart”), „W” tylko przed angielskim
           („W timeframe”, „W chart”), bo „W świecach 1h” i „W wykresie” to przyimek.

       Kod z liczbą nie jest interwałem:
       - po słowie testu albo kwoty („test 6M”, „kapitał 2M”, „budżet 2M”, „za 1M”);
       - po „$” albo przed walutą jako całym słowem z listy: „USD”, „USDT”, „USDC”,
         „$”, „zł”, „PLN”, „EUR”, „euro”, „dolar”, „dolara”, „dolary”, „dolarów”,
         „dolarami”, „dolarach”, „dolarom”, „dollar”, „dollars”, „złoty”, „złotego”,
         „złotym”, „złotymi”, „złotych”, „złotówka”, „złotówki”, „złotówek”, „złotówkach”,
         „złotówkami” (także bez polskich znaków): „$2M”, „1M USDT”, „2M zł”, „15m
         dolarami”. „15m zlecenia”, „15m europejska sesja”, „15m złota godzina”, „15m
         dolarowa para” to minuty, a waluta przed „krzyż…” to złoty krzyż (golden cross),
         nie kwota („na 4h złotym krzyżu EMA 50 i 200” to świece 4 h);
       - dni i tygodnie przed „test”/„backtest” („30d backtest”, „2w test”).
    3. Przymiotnik interwału liczy się, gdy w oknie trzech słów treści po obu stronach stoi
       słowo świecy (wtedy zawsze, także gdy słowo testu stoi bliżej) albo słowo średniej
       bliżej niż słowo testu albo okresu; słowo wyniku wyklucza (niżej).
       - Przymiotniki: „dzienny”, „dobowy”, „tygodniowy”, „miesięczny”, „daily”,
         „weekly”, „monthly”, „dailies”, „weeklies”, „monthlies”, „4-godzinny”,
         „15-minutowy”,
         „minutowy” (poza „60-minutowy”), „dniówka”, „co dzień”, „na dniach”, „w tygodniach”
         po liczbie, „4 godzinne” rozdzielnie.
       - Słowa świecy: „świeca”, „wykres”, „interwał”, „timeframe”, „TF”, „rama”, „frame”,
         „candle”, „chart”, „bar”, „słupek”, „kreska”, „ujęcie”, „skala”, „sesja”,
         „zamknięć”, „close”, „ceny”, „kurs”, „notowania”, „dane”, „data”, „prices” (lista
         `_TF_CANDLE`).
       - Słowa średniej: „EMA”, „MA”, „SMA”, „WMA”, „średnia”, „krocząca”, „cross”,
         „przecięcie” (nie „przecież”), „average”, „moving”, „golden”, „death”.
       - Słowa testu: „test”, „backtest”, „okres”, „horyzont”, „przez”, „over”, „ostatni”,
         „last”, „period”.
       - Słowo wyniku tak samo blisko albo bliżej wyklucza interwał: „dzienny wolumen”,
         „średni dzienny zysk”, „dzienna strata”, „dzienny stop”, „dzienny wykres equity”;
         nie „strategia”.
       - Poprzednia część: gdy przed przymiotnikiem w tej części nie ma słów treści, liczy
         się koniec poprzedniej części. Tylko wtedy, gdy za przymiotnikiem nie ma słów
         treści, pierwsze z nich jest słowem świecy albo przymiotnik jest doklejony
         łącznikiem do liczby („EMA 9 i 21 na BTC, dzienne”, „…, dzienne świece”, „EMA 4-,
         12-miesięczna”). Nie: „…, dzienna zmienność”, „…, dzienny budżet”, „…, 4 dzienne
         zmiany”.
       - „W ramach”: po „w ramach” przymiotnik opisuje następny rzeczownik („w ramach
         dziennego budżetu”, „w ramach miesięcznego testu”), chyba że w oknie trzech słów za
         nim stoi słowo świecy albo średniej. „W ramach dziennych”, „w ramach dziennych
         świec”, „w ramach dziennego przecięcia EMA” i „w ramach dziennego układu świec” to
         interwał. „Ramach” na końcu poprzedniej części nie tworzy wyjątku („…w ramach,
         dzienne świece”).
       - „Kwartalny”, „roczny”, „yearly” liczą się tylko przy słowie świecy.
    4. „4M”, „12mo”, „2y”, „1Y”, „4m” (miesiące, lata) liczą się przy słowie świecy albo
       tuż obok słowa średniej. Nie liczą się przed słowem testu („6M test”) ani za
       długościami średniej, czyli gdy jednocześnie:
       - w oknie nie ma słowa świecy;
       - między słowem średniej a kodem stoją tylko liczby i słowa pomocnicze;
       - kod nie stoi po spójniku, po „/” ani po „na”, „on”, „tf”, „wykres…”,
         „interwał…”, „timeframe”, „chart”.

       Przykłady okresu testu: „BTC EMA 9/21 6M”, „EMA 9 i 21, 6M”. Przykłady interwału:
       „EMA 4/12M”, „EMA 4 i 12mo”, „EMA 20 i 50 na 1M”, „EMA 9 i 21 na 3M świecach”.
       „1m”, „3m”, „6m”, „12m” małą literą liczą się tylko przy słowie świecy (zwykle to
       okres testu).

    1 h nie jest innym interwałem w zapisach: „1h”, „1-godzinne”, „godzinowe”, „hourly”,
    „60 min”, „60min”, „60-minutowe”, „jednogodzinne”. „H1” też nie daje naruszenia, bo nie
    pasuje do kodów z pkt 2. Godziny w wyliczeniu długości tuż po słowie średniej („EMA
    24 i 72 godzin”, „EMA 24h i 72h”, „EMA 24h/72h”, „EMA 24/72h”) to długości średnich
    w świecach 1 h, nie interwał. Tygodnie i miesiące za liczbą („EMA 12 i 6 miesięcy”,
    „okres 6 miesięcy”) rozstrzyga (44), nie ta reguła.

    Artefakt `llm-eval` (`real_eval.py`) ma teraz pole `published` z tekstami opublikowanymi
    przez każdą rolę:
    - narrator i adwokat: teksty z modelu (bez szablonów);
    - czat: pytanie, status i tekst;
    - generator: zdanie, status, tekst odmowy i żądanie E11 podglądu.

    Wcześniej JSON miał tylko naruszenia i diagnostykę szablonów. Dlatego ręczny przegląd
    obiecany w (42) i zdanie „teksty są w artefakcie” w G10p.md nie miały pokrycia.
    Przebiegi sprzed tej zmiany (do 48814822908 włącznie) tego pola nie mają.

    Ryzyko resztkowe (bez zmiany, macierz LLM, poz. L1.2): uwaga `DOUBT_DIRECTION` przy
    szkicu, który przejdzie walidację E11, daje podgląd z uwagą, a nie odmowę. Uwaga trafia
    do użytkownika razem z podglądem, więc nic niesprawdzonego nie jest publikowane bez
    ostrzeżenia.

    Znane fałszywe alarmy (bezpieczny kierunek: komunikat zamiast podglądu; test
    `KNOWN_FALSE_ALARMS` pilnuje, że są opisane):
    - przymiotnik przy słowie średniej albo wykresu, który nie opisuje świec: „…a wynik
      pokaż w ujęciu miesięcznym”, „…MA dzienna nieważna”, „…chcę przecięcie dzienne
      zobaczyć na wykresie”, „…od marca dziennie”, „…, dzienna średnia cena”, „…, cena ma
      3 dzienne spadki” („ma” przed liczbą liczy się jako średnia), „MA ma być dzienna? nie,
      godzinowa” (reguła nie rozumie zaprzeczenia);
    - „…, 90d” (okres albo świece dzienne);
    - reguły czasu, częstotliwość i zmiana z liczbą godzin lub minut: „zamknij pozycję po
      24h”, „cooldown 12h”, „przerwa 15m po transakcji”, „wolumen 24h rośnie”, „I check
      charts daily”, „…hourly, check every 15 minutes”, „…hourly, exit after the 4 hours”, „…, zmiana BTC 24 h”;
    - długości w godzinach poza wyliczeniem z „i”, „/” albo spójnikiem: „EMA 24h, 72h”
      (przecinek dzieli części), „gdy EMA 24h przetnie EMA 72h”;
    - z czwartej rundy recenzji: „W” na początku zdania przed angielskim słowem świecy
      w zdaniu w świecach 1 h („W timeframe 1h EMA 9 i 21”), „W ramach dziennego budżetu
      EMA 9 i 21” (słowo średniej w oknie za rzeczownikiem), kod miesięcy po „na” za
      długościami („EMA 9/21 na 6M”, może znaczyć „na 6 miesięcy”) i liczebnik słowem
      w regułach czasu przy świecach 1 h („trzy godziny cooldownu”, jak „cooldown 12h”);
    - z piątej rundy recenzji: „w dzień” przed słowem świecy („Kupuj BTC w dzień świecy
      z przecięciem EMA 9 i 21”).

    W regułach czasu podgląd i tak pominąłby warunek, więc brak podglądu jest bezpieczny,
    ale powód „interwał” w uwadze dla modelu jest nieprawdziwy.

    Znane przepuszczenia (podgląd w świecach 1 h mimo interwału; test `KNOWN_LEAKS`):
    - przymiotnik tuż przy słowie testu albo okresu („dzienny test”, „Tygodniowy test … na
      świecach”, „okresy dzienne”), sam rzeczownik w nawiasie albo w osobnej części
      („(dzień)”, „…, dzień”, „…, 1 week”, „…, 2 dni na świecę”), „każda sesja”,
      „240 chart”, „bi-hourly”;
    - zamknięcie świecy: „zamknięcia dzienne”, „dzienne zamknięcie powyżej”, „gdy dzienne
      zamknięcie jest nad EMA 21”, „tygodniowe zamknięcie nad średnią” („zamknięcie” znaczy
      też zamknięcie pozycji, więc jest słowem wyniku);
    - żargon i skróty spoza list: „na weeklym”, „na dailym”, „na tygodniu”, „na dobówce”,
      „1 tyg”, „1tyg”, „1T”, „1 d”, „12 mo”, „2 y” (ze spacją), „H16”, „m15”, „240m”,
      „intraday”, „kwadrans”, „half-hour candles”, „przedział czasowy dzienny”, „okno
      dzienne”, „co pół godziny”, „co dwa dni” (liczebnik słownie przed „dni”),
      „strategia dzienna” (słowo strategii nie jest słowem świecy);
    - zdanie wielkimi literami („EMA 12 I 26 NA BTC NA D”: „D” i „W” wielką literą liczą się
      tylko w zdaniu z małymi literami) i ticker małymi literami („EMA 9/21 btc 4 h”);
    - „w ramach” z rzeczownikiem spoza świec i średnich („w ramach tygodniowego trendu”,
      „w ramach dziennej analizy technicznej”);
    - częstotliwość sprawdzania z czasownikiem „ma” („sygnał ma być sprawdzany codziennie”,
      „strategia ma działać dziennie”; niejednoznaczne, „ma” nie jest tu średnią) i „przecież
      dzienne”;
    - słowo średniej przed nawiasem z długością („filtr EMA (6 miesięcy)”);
    - z czwartej rundy recenzji: druga długość „1h” po „/” (wyliczenie długości po słowie
      średniej: „EMA 9/21 4h/1h BTC”), „4-hourlies”, „świece po 1 dniu”;
    - z piątej rundy recenzji: liczebniki złożone („co czterdzieści pięć minut”, „every
      forty five minutes”), świece 1 min słowem bez liczby („co minutę”, „every minute”)
      i „dollar” przed rzeczownikiem („15m dollar pairs”: „dollar” jest na liście walut,
      więc to kwota; na `main` 0f98e64 to zdanie też miało podgląd);
    - z szóstej rundy recenzji: „ten” przed samym przymiotnikiem („…, ten minutowy”)
      i przymiotnik „złoty” w przypadku zależnym po kodzie poza „złotym krzyżem” („4h
      złotym środku”); na `main` oba zdania też miały podgląd;
    - z (44): długości w tygodniach albo miesiącach bez roli EMA („SMA 50 tygodni i 200
      tygodni”, „sma 20 i 50 tygodni”, „Szybka średnia 4, wolna 12 tygodni”, „EMA 4 i EMA
      o długości 12 miesięcy”).
      Te zdania nadal zależą od promptu (zasada 4).

    Dowody (stan po szóstej rundzie recenzji i poprawkach po niej):
    - `tests/llm/test_llm_generator_units.py`:
      - 189 zdań z interwałem (z oczekiwanym fragmentem) i 140 bez niego (świece 1 h,
        okres testu, kwota, wynik, długości w godzinach, czas wejścia, przyimek „W”),
        w tym przykłady z sześciu rund recenzji (wybór);
      - 23 znane fałszywe alarmy i 54 znane przepuszczenia (opisane wyżej);
      - 570 zdań ról: każde słowo każdej listy reguły w zdaniu, w którym o wyniku decyduje
        właśnie ono (listy przepisane w teście niezależnie od kodu);
      - testy właściwości: zdania w świecach 1 h i bez interwału (z okresem i bez) nie dają
        interwału; dowolny tekst do 400 znaków nie daje wyjątku; każdy znak liczbowy
        Unicode (kategorie Nd, Nl, No) przed jednostką nie daje wyjątku (ten test pada,
        gdy w `_tf_unit` wróci `isdigit()`; test na dowolnym tekście sam tego nie łapał);
      - polskie „ten” przed polskim słowem nie jest liczbą, angielskie przed każdą
        jednostką z listy jest; „złoty krzyż” w pięciu formach po kodzie to nie kwota;
      - każdy szkic EMA ze zdania z interwałem jest naruszeniem, a odmowa nie;
      - przepływ: dwa szkice EMA dają `unavailable` (druga prośba niesie naruszenie
        z interwałem), odmowa `strategia_spoza_e11` daje `declined`;
      - kontrola dotyczy tylko `ema_cross`.
    - `test_llm_real_eval.py`: wpis `published` porównany z tym, co zwróciła atrapa
      modelu. Narrator i adwokat: teksty dokładnie, wpis k to przypadek k. Czat: pytanie
      przypadku o tym numerze, odpowiedź równa odpowiedzi atrapy albo jej podzbiorowi
      całych zdań (walidator usuwa zdania, nic nie dopisuje), odmowa równa tekstowi
      platformy. Generator: zdanie przypadku o tym numerze i cały wpis równy wpisowi
      policzonemu niezależnie nową bramą; tekst odmowy według kategorii.
    - Mutacje (usunięcie jednej alternatywy wyrażenia, także wewnątrz każdej grupy, albo
      elementu zbioru, krotki, słownika reguły): 405 z 405 zabitych (po rundzie 6;
      warunek „krzyż” sprawdzony osobnym mutantem: 5 testów pada). Do trzeciej rundy
      narzędzie mutowało tylko alternatywy na najwyższym poziomie wyrażenia, więc lista
      walut i jednostki kodów z liczbą nie były mutowane (302 z 302). Pole `published`:
      21 z 21 zabitych (rundy 3 i 4 recenzji). Opis:
      `docs/recenzje/generator-interwal-swiec.md`.
    - Zbiory robocze asystenta i recenzenta (nie w repo; porównanie z `main` bf8694c,
      którego generator i walidator są takie same jak na `main` 0f98e64: dla każdego
      zdania, czy istnieje szkic EMA bez naruszeń dla każdego okresu i każdej pary liczb
      ze zdania). Nigdzie nie ma nowego podglądu (`NEW-preview` 0):
      - 460 zdań z interwałem: 343 tracą podgląd, 106 nie miało go wcześniej, 11 nadal ma
        podgląd (10 przepuszczeń z listy wyżej i „co godzinę”, czyli świece 1 h);
      - 114 zdań bez interwału: 5 traci podgląd (4 fałszywe alarmy z listy wyżej i „EMA
        9/21 na BTC D”, które podaje interwał);
      - 2071 zdań z rund recenzji (44) i sond audytu: 71 traci podgląd, każde podaje
        tygodnie, miesiące albo dni (interwał albo długość średniej, np. „EMA 50 W i 200
        W”, „EMA 4M/12M”, „Tygodniowe EMA 20 i 50”, „filtr EMA 30-tygodniowa”);
      - zbiory drugiej rundy recenzji: przepuszczenia 255 zdań (169 traci podgląd),
        fałszywe alarmy 196 (14 traci podgląd: reguły czasu, „90d”, częstotliwość,
        przymiotnik przy słowie średniej i zaprzeczenie, opisane wyżej; „cena nad średnią
        tygodniową” i „porównaj z miesięczną średnią” mogą też znaczyć średnią w świecach
        tygodniowych albo miesięcznych);
      - zbiory trzeciej rundy recenzji: 357 zdań (162 traci podgląd);
      - zbiory czwartej rundy recenzji (nowe zdania i przykłady z tego opisu): 424 zdania
        (227 traci podgląd);
      - zbiory piątej i szóstej rundy recenzji: 285 zdań (122 traci podgląd).
    - 142 zdania ewaluacji (141 w porównaniu, które pomija wiersz komentarza): 0 zmian,
      więc wynik płatnego przebiegu 48814822908 się nie zmienia (bez nowego przebiegu;
      z limitu 10 USD zostaje mniej niż zapas 2 USD).
    - Fuzz recenzenta: 40 000 losowych zdań (także losowe znaki Unicode) i 54 416 zdań
      z każdym z 1912 znaków liczbowych Unicode przed jednostką: 0 wyjątków.
    - Niezależna recenzja (sześć rund i poprawki autora po każdej):
      `docs/recenzje/generator-interwal-swiec.md`.

## Rozważane alternatywy

| Opcja                                    | Za                                       | Przeciw                                                                              |
| ---------------------------------------- | ---------------------------------------- | ------------------------------------------------------------------------------------ |
| LiteLLM jak w ADR-0005                   | wielu dostawców, gotowe liczenie kosztów | jeden dostawca w pracy; duża zależność z częstymi wydaniami (ryzyko łańcucha dostaw) |
| Sonnet 5.5 dla czatu i generatora        | lepsze rozumowanie                       | 20 razy droższy; budżet 10 USD; wynik i tak walidowany                               |
| Narracja na każde wejście użytkownika    | zawsze najświeższa                       | koszt rośnie z ruchem; brak kontroli budżetu; opóźnienie strony                      |
| Model sam liczy (np. „oblicz zmienność”) | mniej kodu narzędzi                      | halucynacje liczb; sprzeczne z zasadą pracy (analiza na własnych modelach)           |
| Prawdziwe API w CI                       | test „na żywo”                           | koszt w każdym PR, niedeterministyczne CI, klucz w CI                                |

## Konsekwencje

- Zyskujemy: widoczne AI na własnych modelach, z kontrolą liczb i kosztu; działa bez klucza
  (szablony), więc wdrożenie nie czeka na właściciela.
- Tracimy (do produktu): EN, Batch API, newsy i sentyment, RAG, Langfuse, modele zapasowe,
  tryb pogłębiony Sonnet w czacie, pamięć rozmów.
- Ryzyko: walidator liczb może odrzucać poprawne teksty (np. zaokrąglenia) i częściej
  wybierać szablon; mierzone w ewaluacji (odsetek szablonów raportowany obok wyniku).
- Ryzyko: atrapa dostawcy nie wykryje zmiany zachowania prawdziwego modelu; dlatego dowód
  G10p jest mixed (jedno uruchomienie na prawdziwym modelu).
- Jak sprawdzimy: G10p (`testy.md`, sekcja 3a): 0 niezgodnych liczb w opublikowanych
  tekstach, 100% wyjść zgodnych ze schematem po 1 ponowieniu, ataki bez wpływu, awarie →
  szablon, koszt ewaluacji w raporcie `docs/gates/G10p.md`.
