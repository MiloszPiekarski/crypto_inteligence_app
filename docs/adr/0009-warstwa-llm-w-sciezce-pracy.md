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
   (pełne godziny podzielne przez 4 UTC) albo gdy zmienił się poziom ryzyka lub strona oceny;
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
    0,20 USD, czat 0,07 USD, generator 0,03 USD, razem ≤ 0,30 USD/dzień, czyli ok. 9 USD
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
