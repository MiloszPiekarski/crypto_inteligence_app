# Roadmapa etapów E0–E21

Każdy etap ma tę samą kartę: cel, zależności, czas, koszty, rezultat i bramkę, a pod nią zakres prac, konfigurację z architekturą i przepływem danych oraz tabelę testów. Czasy zakładają pracę jednej osoby równolegle ze studiami.

_(W Claude Docs w tym miejscu jest interaktywna mapa etapów: 5 faz, 18 etapów, bramki między fazami.)_

Fazy nie są wodospadem: w ich obrębie etapy niezależne mogą biec równolegle (np. E6 obok E4–E5, E10 obok E11), ale żaden etap nie startuje przed zaliczeniem bramek, od których zależy.

## Kolejność prac: ścieżka pracy inżynierskiej (od 26.11.2026)

Projekt ma dwie ścieżki realizacji (ADR-0008, `fundamenty.md`, sekcja 0). **Teraz obowiązuje
ścieżka pracy:** etapy z tabeli poniżej w wersji okrojonej do minimum spełniającego zakres
pracy inżynierskiej. Karty etapów niżej nadal opisują pełny produkt; w karcie każdego etapu
ścieżki pracy podsekcja **„Ścieżka pracy inżynierskiej”** mówi, co robimy teraz
(„Zakres w ścieżce pracy”, nadrzędny wobec „Zakresu prac” do czasu powrotu do produktu)
i co przechodzi do produktu („Dokończenie w ścieżce produktu”). Kryteria bramek pracy
`G<nr>p`: `testy.md`, sekcja 3a. Zależności egzekwuje `gate-guard` (`gates/requirements.yaml`).

| Kolejność | Etap | Zależności (ścieżka pracy)                | Minimum w ścieżce pracy                                                                                                                                                                                           | Bramka pracy                                    | Status                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| --------- | ---- | ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1         | E4   | G3                                        | 2 giełdy, 20 par, świece 1 h od 2023-01-01, detektor luk, DQ, cena referencyjna                                                                                                                                   | G4p                                             | ✅ zakres pracy (G4p, 27.11.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 2         | E5   | G4p                                       | `MarketView(as_of)`, ok. 15–20 cech `fs-1p`, test point-in-time, wartości referencyjne                                                                                                                            | G5p                                             | ✅ zakres pracy (G5p, 27.11.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 3         | E6   | G2, G3 (może biec równolegle z E4–E5)     | API tylko do odczytu, bez kont użytkowników                                                                                                                                                                       | G6p                                             | ✅ zakres pracy (G6p, 29.11.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 4         | E12a | G2 (może biec równolegle; zalecane po E5) | persony, 4 zadania kluczowe, makiety w Figma Free, mini design system                                                                                                                                             | część G12p                                      | ✅ zakres pracy (E12a, 01.12.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| 5         | E7   | G5p                                       | agenci Trend, Ryzyko i zmienność, Reżim, Historyczny (kNN); 2 punkty odniesienia; Ledger                                                                                                                          | G7p                                             | ✅ zakres pracy (G7p, 01.12.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 6         | E8   | G5p, G7p                                  | LightGBM: kierunek + kwantyle 24 h, walk-forward, uczciwy raport, bez MLOps                                                                                                                                       | G8p                                             | ✅ zakres pracy (G8p, 02.12.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 7         | E9   | G7p, G8p                                  | fuzja, ocena ryzyka, komunikaty ostrzegawcze, podpowiedzi z szablonów bez LLM                                                                                                                                     | G9p                                             | ✅ zakres pracy (G9p, 04.12.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 8         | E11  | G5p, G9p                                  | silnik backtestu, 3 strategie, metryki (zwrot, Sharpe, maks. obsunięcie, trafność)                                                                                                                                | G11p                                            | ✅ zakres pracy (G11p, 05.12.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| 9         | E12b | G6p, G9p, G11p                            | panel wyników (wykresy, wskaźniki, agenci, ryzyko, scenariusze ML, ostrzeżenia); test z 3 osobami ⏸ produkt (decyzja właściciela 05.12.2026)                                                                      | G12p                                            | ✅ zakres pracy (G12p, 05.12.2026)                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| 10        | E8+  | G5p, G7p (jak E8; G8p zaliczona)          | SHAP dla prognoz LightGBM 24 h (kierunek i kwantyle): top 5 cech w `facts` dowodu `ml_forecaster`, endpoint, wykres „Dlaczego?”                                                                                   | G8p2                                            | ✅ G8p2 zaliczona 07.12.2026 (`G8p2.passed.json`)                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 11        | E6+  | G2, G3 (jak E6; G6p zaliczona)            | logowanie Google oraz e-mailem i hasłem (Better Auth; poczta Resend od 08.12.2026), JWT EdDSA przez JWKS, `require_owner`, limity w Valkey, obserwowane aktywa i strategie, usunięcie konta, polityka prywatności | G6p2                                            | ✅ G6p2 zaliczona 07.12.2026 (`G6p2.passed.json`)                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 12        | E10  | G8p2, G9p                                 | warstwa LLM (ADR-0009): Narrator i Adwokat diabła z walidatorem, czat „Zapytaj rynek” z narzędziami tylko do odczytu                                                                                              | G10p                                            | ✅ G10p zaliczona 08.12.2026, ponownie 11.12.2026 na `main` `0ce6e41` ze wszystkimi kryteriami (`G10p.passed.json`, `llm-eval` 48799373129, ADR-0009 (42)) · ⚠️ po generatorze v4 na `main` `5d3b425` (`llm-eval` 48814822908, ADR-0009 (43), (44)): zbiór kontrolny v4 22/23, ale `chat_v2` 90,4% < 95% i 1 naruszenie w szkicu generatora (zdanie odłożone „Średnie 4 i 12 miesięcy”, poprawka (44)); kolejny przebieg po decyzji właściciela (koszt) · reszta ⏸ produkt |
| 13        | E11+ | G8p2, G9p (PR z etykietami E10 i E11)     | generator strategii: zdanie po polsku → JSON E11 → walidacja → podgląd → backtest                                                                                                                                 | G10p                                            | ✅ G10p zaliczona 08.12.2026, ponownie 11.12.2026: generator 98,7%, zbiór odłożony 20/20, kontrolny v3 19/20 (`llm-eval` 48799373129) · ⚠️ po generatorze v4 (`5d3b425`, `llm-eval` 48814822908, ADR-0009 (43)): zbiór kontrolny v4 22/23, ale 1 naruszenie w szkicu ze zbioru odłożonego („Średnie 4 i 12 miesięcy”), poprawka ADR-0009 (44)                                                                                                                              |
| 14        | E12c | G6p, G8p2, G9p, G11p, G12p                | panel: logowanie i Konto, „Dlaczego?”, karty Narratora i Adwokata, „Zapytaj rynek”, „Opisz strategię słowami”; wdrożenie z wyłączonym AI do czasu kluczy                                                          | G12p2 (i Playwright logowania G6p2)             | ✅ G12p2 zaliczona 07.12.2026 (`G12p2.passed.json`)                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 15        | E12d | G6p2, G12p, G12p2                         | frontend kinowy „Grań” zastępuje panel pod tymi samymi adresami (scena, przejścia, liczby sceny z API, zapas bez WebGL, ograniczony ruch, telefon); widoki E12b i E12c w scenie; `/kino/*` → 308                  | G12p3 (G12p i G12p2 ponownie na nowych trasach) | ✅ G12p3 zaliczona 07.12.2026 (`G12p3.passed.json`); G12p, G12p2, G6p2 ponownie ✅                                                                                                                                                                                                                                                                                                                                                                                         |

**Odłożone do ścieżki produktu (⏸, karty bez zmian):** E10 (poza częścią z rozszerzenia 07.12.2026, G10p), E10a, E11a, E13, E14 (a–c),
E15, E16, E17, E18 (Resend z E0 od 08.12.2026 w ścieżce pracy: poczta logowania e-mailem,
ADR-0008 „Zmiany”), a w etapach ścieżki
pracy wszystko z podsekcji „Dokończenie w ścieżce produktu”. Powrót do produktu:
`docs/start-nowej-rozmowy.md`, sekcja „Przełączenie na ścieżkę produktu”.

### Powrót do ścieżki produktu 16.12.2026

Decyzja właściciela 16.12.2026 (ADR-0013): „ok. koniec inzynierki. chce dokonczyc produkt”.
Ścieżka produktu jest ścieżką bieżącą; tabela „Kolejność prac” wyżej jest zapisem
zakończonej ścieżki pracy (wersja z pracy: `main` `4564d2e`). Co zostało do zrobienia, ze
stanem w kodzie: `docs/produkt/inwentaryzacja.md`; podział na rozmowy 02–11, graf bramek
i zasady współistnienia z E19 i Mózgiem AI: `docs/produkt/koordynacja.md`; prompty:
`docs/produkt/rozmowy/`. Punkty „Dokończenia” przejęte przez ścieżkę sygnałów (S) albo Mózg AI
(M1–M7) robi tamta ścieżka; bot E14 to kroki M6–M7. Statusy „⏸ odłożone (produkt)” w kartach
zmienia na ⬜ rozmowa, która startuje dany etap, a na ✅ dopiero z dowodem pełnej bramki.

### Rozszerzenie ścieżki pracy 07.12.2026: AI na pokaz i logowanie (wiersze 10–14)

Decyzja właściciela 07.12.2026 („ok robimy to”, ADR-0008 „Zmiany”, ADR-0009): do ścieżki
pracy przechodzą z produktu SHAP (A), logowanie i konto (B), Narrator i Adwokat diabła (C),
czat „Zapytaj rynek” (D) i generator strategii (E), a panel dostaje widoki tych funkcji.
Kolejność budowy: A → B → C → D → E → panel → wdrożenie. Zakres każdej części: podsekcja
„Rozszerzenie 07.12.2026” w kartach E8, E6, E10, E11 i E12; kryteria G8p2, G6p2, G10p
i G12p2: `testy.md`, sekcja 3a.

**Decyzje asystenta (zgoda ogólna właściciela 07.12.2026, „niech robi robotę i nie pyta”;
właściciel może każdą zmienić):**

| Nr  | Decyzja                                                                                                                                                                                                                                                                                                                                                                            | Uzasadnienie                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| R1  | Nazwy bramek jak w propozycji właściciela: G8p2 (SHAP), G6p2 (konta), G10p (LLM: Narrator, Adwokat, czat, generator), G12p2 (panel). `gate_guard`, `gate_pass` i `check_requirements` przyjmują drugą bramkę pracy etapu (`G<nr>p2`…`G<nr>p9`) obok `G<nr>p`; zmiana kontroli bramek z niezależnym recenzentem (`docs/recenzje/`).                                                 | Bramki G6p, G8p i G12p są zaliczone i zostają nienaruszone; druga bramka etapu jest czytelna i nie zmienia ich dowodów.                                                                                                                                                                                                                                                                                                                                                                                                  |
| R2  | Etykiety PR i zależności (`gates/requirements.yaml`, ścieżka `praca`): SHAP: `E8` (bez zmian G5p, G7p); konta: `E6` (bez zmian G2, G3); warstwa LLM: `E10` (nowy wpis: G8p2, G9p); generator: `E10` i `E11`; panel: nowa etykieta `E12c` (G6p, G8p2, G9p, G11p, G12p; w mapie `produkt` E12c: G6, G9, G10, G11). G10p i G6p2 nie są zależnością E12c.                              | Narrator potrzebuje SHAP i oceny E9. G6p2 zamyka Playwright logowania, który powstaje z panelem, a G10p wymaga jednego przebiegu na prawdziwym modelu po kluczu właściciela. Ograniczenie (recenzja `docs/recenzje/rozszerzenie-recenzja-bramek.md`, ustalenie 4): `gate-guard` sprawdza zależności etykiety, nie zawartość PR-a; PR z samą etykietą `E11`, `E6` albo `E8` przejdzie bez nowych warunków, więc podział etykiet pilnuje asystent (opis PR), a zaliczenie G10p, G6p2 i G8p2 i tak wymaga zielonych bramek. |
| R3  | Wszystkie PR-y rozszerzenia z jednej gałęzi sesji `claude/eloquent-hopper-8x0tqp`, po kolei; po scaleniu gałąź odtwarzana od `main`.                                                                                                                                                                                                                                               | Sesja w chmurze może wypychać tylko tę gałąź; odstępstwo od nazw `claude/E<nr>-<opis>` (tryb pkt 2).                                                                                                                                                                                                                                                                                                                                                                                                                     |
| R4  | Podział na PR-y (zastępuje pkt 4 trybu w tej rozmowie, zgoda właściciela 07.12.2026): (1) dokumentacja i bramki w toku; (2) A; (3) B; (4) C; (5) D; (6) E; (7) panel; (8) wdrożenie i domknięcie; osobno małe PR-y z dowodami bramek.                                                                                                                                              | Po każdym PR na `main` działa coś do pokazania; recenzje mają mniejszy zakres.                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| R5  | Warstwa LLM: Anthropic przez SDK `anthropic`, model Claude Haiku 5.5 dla wszystkich ról, budżet ≤ 0,30 USD dziennie, bez LiteLLM (ADR-0009).                                                                                                                                                                                                                                       | Ceny sprawdzone 07.12.2026; limit 10 USD; jeden dostawca w pracy.                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| R6  | SHAP liczony algorytmem TreeSHAP wbudowanym w LightGBM (`pred_contrib`), zgodność sprawdzana w testach niezależnie (suma udziałów + wartość bazowa = surowy wynik modelu, porównanie z dokładnymi wartościami Shapleya liczonymi z definicji w testach); dla kierunku w przestrzeni logitu modelu przed kalibracją izotoniczną, dla kwantyli w przestrzeni zwrotu logarytmicznego. | Bez zależności `shap` (numba, llvmlite: duże skompilowane zależności) ani w obrazie, ani w testach; wyliczenie z definicji jest niezależne od algorytmu TreeSHAP (biblioteka `shap` implementuje ten sam algorytm co LightGBM); kalibracja izotoniczna jest niemalejąca, więc cecha podnosząca logit nie obniża prawdopodobieństwa, ale udziały nie sumują się do prawdopodobieństwa po kalibracji (ograniczenie opisane w UI i w `metody.md`).                                                                          |
| R7  | Sekrety generowane na serwerze przez `deploy.sh` (sekret Better Auth, hasło konta bazy `web`), bez wartości w repo; sekrety właściciela (klient Google, klucz Anthropic) dopisuje właściciel do `infra/secrets/staging.enc.yaml` (`sops`), bo asystent nie ma klucza age; instrukcja w `docs/runbooks/`.                                                                           | Jak hasło `goatcash_api` (E6, D6); wartości nigdy w czacie.                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| R8  | Przełączniki: bez klucza Anthropic funkcje AI dają szablon albo komunikat „funkcja AI niedostępna”; bez klienta Google przycisk logowania jest wyłączony z komunikatem, reszta panelu działa jak po E12b.                                                                                                                                                                          | Wdrożenie i pokaz nie czekają na klucze; nigdy błąd 500.                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |

### Frontend kinowy 07.12.2026: E12d (wiersz 15)

Decyzja właściciela 07.12.2026 (plan zamiany przyjęty „Tak, akceptuję”, decyzje Z1–Z6,
ADR-0010): kinowy frontend „Grań” (`docs/frontend-kinowy/wizja.md`) zastępuje panel E12b
i E12c pod tymi samymi adresami. Logika, API, dane, agenci, modele i backtesty bez zmian.
Zakres: karta E12, podsekcja „Frontend kinowy 07.12.2026: E12d”; kryteria G12p3:
`testy.md`, sekcja 3a; plan: `docs/frontend-kinowy/plan-zamiany.md`; zasady dla każdej
kolejnej zmiany w `apps/web`: `docs/frontend-kinowy/spojnosc.md`.

**Decyzje asystenta (zgoda ogólna właściciela 07.12.2026; właściciel może każdą zmienić):**

| Nr  | Decyzja                                                                                                                                                                                                                                                    | Uzasadnienie                                                                                                                                                                                                                                                                                                                                                   |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| K1  | Etykieta `E12d` (zależności G6p2, G12p, G12p2; w mapie `produkt` jak E12c: G6, G9, G10, G11); `gate_guard` przyjmuje etykiety etapu z fazą a–d (`E\d+[a-d]?`). Zmiana kontroli bramek z niezależnym recenzentem (`docs/recenzje/E12d-recenzja-bramki.md`). | Scena zastępuje panel, którego bramki G12p i G12p2 są zaliczone, i przebudowuje UI logowania i Konta, którego Playwright (`e2e/logowanie.spec.ts`) należy do G6p2 (recenzja E12d, ustalenie 1); G6p2, G12p i G12p2 przechodzą ponownie na nowych trasach. G10p nie jest zależnością (czeka na klucz właściciela, a scena tylko pokazuje istniejące widoki AI). |
| K2  | PR 1 (dokumentacja i bramka) ma etykietę `E12c`; PR 2 (zamiana) i PR 3 (dowód) mają `E12d`.                                                                                                                                                                | `gate-guard` działa na `pull_request_target`, więc kod i zależności czyta z `main`; `E12d` jest tam dopiero po scaleniu PR 1 (tak samo PR #224 rozszerzenia miał etykietę `E8`).                                                                                                                                                                               |
| K3  | Bramka G12p3 ma `stage: E12` (jak G12p2): trzecia bramka pracy etapu E12, nazwa `G<nr>p[2-9]` bez zmian w `gate_pass`.                                                                                                                                     | Bez zmiany nagłówka raportu i dowodu w `gate_pass.py`; mniejsza zmiana kontroli bramek.                                                                                                                                                                                                                                                                        |
| K4  | Gałąź `claude/frontend-kinowy` (praca od 06.12.2026, poza tabelą) i osobna gałąź PR 1 `claude/E12d-bramka-zamiany`.                                                                                                                                        | Kino powstało przed decyzją o zamianie; PR 1 nie dotyka `apps/web`.                                                                                                                                                                                                                                                                                            |

### Poprawki interfejsu 10.12.2026: E12d po przeglądzie właściciela

Decyzja właściciela 10.12.2026 („fala poprawek interfejsu po przeglądzie
`app.goatcash.app`”; zgoda ogólna: „daje dostępy do wszystkiego w obrębie projektu i ma
robić, komendy też niech sam odpala”): aplikacja ma czytać się jak produkt dla zwykłego
człowieka, nie jak dokumentacja techniczna. Dziesięć punktów: strona główna `/` (Przegląd
rynku pod `/rynek`), złota koza z logo na szczycie grani i ruch gór, prosty język zamiast
metafor sceny, wykresy na całą szerokość, perspektywa ceny na 24 h z liczb API, „Dlaczego?”
po ludzku, lina agentów bez nachodzenia, Laboratorium strategii i Trafność modeli prostym
językiem, czat o szerszym zakresie z walidacją zdaniami. Zasada nadrzędna: najpierw wniosek
prostym językiem, szczegóły techniczne zwinięte („Szczegóły dla zaawansowanych”,
`docs/frontend-kinowy/spojnosc.md`, zasada 12). Logika agentów, modele i backtesty bez zmian;
API dostaje jedno nowe pole odczytu (`GET /v1/assets/{id}/outlook`, `docs/praca/metody.md`,
sekcja 6b) i szablony komunikatów v2 prostym językiem (ta sama kontrola języka G9p).

Podział na PR-y (tryb pkt 4, etykieta `E12d`): interfejs (punkty 1–9, PR #281), czat
(punkt 10, z niezależnym recenzentem: `docs/recenzje/rozszerzenie-recenzja-czat-zakres.md`),
perspektywa w API i dokumentacja. Kryteria G12p3 (`testy.md`, sekcja 3a) bez obniżenia,
z dopisaną stroną główną i testem geometrycznym liny.

**Decyzje asystenta (zgoda ogólna właściciela 10.12.2026; właściciel może każdą zmienić):**

| Nr  | Decyzja                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | Uzasadnienie                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1  | Strona główna `/` i Przegląd rynku `/rynek` na jednym tle grani; `/?szukaj=…` i `/kino` przekierowane.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Stare odnośniki działają; jedna scena bez przeładowania tła.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| P2  | Fala grani 3 px tylko od 700 px szerokości, paralaksa 0,15 (najwyżej 18% wysokości okna), przejście zakładek ok. 1,55 s z przechyleniem mapy do 52°; „ogranicz ruch”: przenikanie; bez WebGL: scena statyczna.                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Ruch widoczny, ale bez oczopląsu (D6) i bez kosztu na telefonie.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| P3  | Porównanie z buy-and-hold nazwane „samym posiadaniem aktywa”.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Kontrola języka G9p nie przepuszcza „kupienia i trzymania” poza nazwą strategii.                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| P4  | Zakres 80%, szanse ruchu o ±5% i wahania na tle normy liczy API (`/outlook`), panel przelicza tylko jednostki.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Decyzja D5 (zero analityki w przeglądarce); polecenie: „jeśli czegoś brakuje w API, dodajesz pole, test i opis w `metody.md`”.                                                                                                                                                                                                                                                                                                                                                                                                                          |
| P5  | SHAP w punktach procentowych jako przeliczenie jednostek w panelu (Δp ≈ p(1 − p) · udział), opisane jako przybliżenie.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Linearyzacja liczby z API, nie nowa analiza; wzór i ograniczenie w `metody.md`, sekcja 8.                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| P6  | „Tak samo jak zgadywanie” przy różnicy Briera < 1%; próg ECE 0,05 jak w API.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Bez nowych progów; ten sam próg co status agenta.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| P7  | Kadr grani na telefonie zsunięty pod nagłówek (0,2 wysokości).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Koza na szczycie była zasłonięta nagłówkiem (zrzut 390 px).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| P8  | Na telefonie (ten sam warunek co pionowe kadry) tytuł strony głównej i Przeglądu rynku zaczyna się 16 px pod granią: odstęp liczy scena z tych samych punktów kadru co etykiety OKX i Bybit (`odstepPodGrania`), zamiast stałych 36vh.                                                                                                                                                                                                                                                                                                                                                                                                                                      | Zrzut 390 px ze stagingu 11.12.2026: ok. 150 px pustego tła między granią a tytułem; test `e2e/kino-telefon.spec.ts` (≤ 60 px, nigdy nad granią).                                                                                                                                                                                                                                                                                                                                                                                                       |
| P9  | Druga fala 11.12.2026 (prośba właściciela): baner „To nie jest porada inwestycyjna” ma krzyżyk; zamknięcie zapisuje ciasteczko sesyjne `porada` (bez daty ważności), serwer w tej sesji nie rysuje baneru, nowa sesja zaczyna od baneru; ten sam tekst stale w stopce każdego widoku. Test bramki `e2e/porada.spec.ts`: zamiast „brak przycisku” sprawdza krzyżyk, stopkę z tekstem na każdym widoku i zachowanie sesji.                                                                                                                                                                                                                                                    | Właściciel: „ta informacja u góry strony ma zostać, ale powinno dać się ją wyłączyć krzyżykiem”. F-37 wymaga informacji na 100% widoków, nie baneru bez zamknięcia: stopka spełnia to także po zamknięciu.                                                                                                                                                                                                                                                                                                                                              |
| P10 | Przejście między zakładkami (11.12.2026, zmienia P2: ok. 2,25 s zamiast 1,55 s): stare góry wkręcają się w wir i odsłaniają mapę poziomicową świata (`lib/kino/mapa.ts`, każde miejsce to szczyt w kolorze swojego tła z nazwą zakładki), kamera przelatuje po mapie nad nowe miejsce i schodzi w nowe góry. Tylko z WebGL i bez ograniczenia ruchu; „ogranicz ruch” bez zmian (≤ 1 s, bez mapy).                                                                                                                                                                                                                                                                           | Prośba właściciela 11.12.2026 („wir z tych gór … przesuwamy jakby po mapie na inne miejsce i te góry mają być już inne”). Mapa rysowana raz na płótnie 2D, bez obrazów (budżet 1 MB); test `e2e/kino-ruch.spec.ts` (mapa w przelocie, brak mapy w trybie spokojnym).                                                                                                                                                                                                                                                                                    |
| P11 | Strona główna w układzie dużych serwisów (11.12.2026): obok hasła karta „Rynek teraz” (stała lista znanych par BTC, ETH, SOL, XRP, DOGE, potem reszta z API), panel „Co się dzieje na rynku” (najwyżej 3 pary: rośnie, spada, ryzyko wysokie/podwyższone; bez par z nieaktualnymi danymi), kroki z numerami, „Uczciwie” obok pytań, panel na koniec. Bez cudzej marki i bez nowych kolorów.                                                                                                                                                                                                                                                                                 | Prośba właściciela 11.12.2026 („strona główna ma być lepsza, taka jak na kraken.com”). Liczby tylko z `/v1/overview` (`ruchyRynku`, `paryKarty` w `lib/przeglad.ts` z testem `przeglad-ruchy.test.ts`); teksty przechodzą kontrolę języka (bez trybu rozkazującego).                                                                                                                                                                                                                                                                                    |
| P12 | Telefon (11.12.2026): „Możliwe ceny za 24 h” z pasmami 5–95% i 25–75%, linią środka i podpisami tylko z ceną poniżej 640 px; „Czy modele się zgadzają” jako jeden wiersz na model (nazwa, tor z kropką, liczba; ocena łączna z rozrzutem) zamiast wspólnej osi z numerami; Laboratorium na całą szerokość (`kol-12` w siatce jednokolumnowej tworzyło niejawne kolumny); stan ładowania po zmianie parametrów w tej samej zakładce (pasek „Wczytywanie…”, `aria-busy`).                                                                                                                                                                                                     | Uwagi właściciela 11.12.2026 do wersji na telefon („nie da się tego czytać”, „rozjebane”, „myślę, że coś się nie klika”). Liczby bez zmian (z API); testy e2e: Laboratorium na 390 px, kolizje podpisów w `lina.spec.ts`, ładowanie przy wolnym API w `stany.spec.ts`. PR #303.                                                                                                                                                                                                                                                                         |
| P13 | Trzecia fala 11.12.2026: tła zakładek bez gór. Strona główna ma własny kadr (wstęga nici), inny niż grań Przeglądu rynku, bez kozy i etykiet giełd; Laboratorium: nurty, Trafność modeli: konstelacja, Zapytaj rynek: fala głosu, Konto: gwiazdy nad horyzontem. Obrazy rysuje `apps/web/scripts/tla.mjs` (płótno 2D w Chromium, bez płatnych generatorów), kadry oddalone (motyw w pasie ok. 1/3 wysokości). Grań Przeglądu rynku bez zmian.                                                                                                                                                                                                                               | Właściciel 11.12.2026: „na stronie głównej nie może być to samo co na Przeglądzie rynku”, „na tych innych jesteśmy jakby zbyt przybliżeni”, „odpuść se góry, zrób coś innego w tym klimacie”; doładowania Higgsfield nie będzie („masz sam zrobić”). Budżet obrazów 1 MB bez zmian (`e2e/kino-zasoby.spec.ts`); test `e2e/kino-telefon.spec.ts`: tytuł strony głównej tuż pod wstęgą (krawędź liczona z pikseli obrazu).                                                                                                                                |
| P14 | Przejście między zakładkami od fali 3 (11.12.2026, zmienia P10): bez wiru i bez mapy. Treść i tło rozsypują się w cząstki (tło z jasnych pikseli obrazu, `lib/kino/tlo.ts`), wiatr rozwiewa je na wszystkie strony (`uWiatr` w `lib/kino/silnik.ts`: punkt kontrolny każdej cząstki w jej losowej stronie, podmuchy z pola położenia) i składa w znak zakładki docelowej (`lib/kino/przedmioty.ts`: świece, wachlarz, kolba, waga, dymek, kłódka, kryształ), znak trwa ≥ 0,35 s, potem rozwiewa się w nowy widok (ok. 1 + 0,35 + 1,2 s). Szkielet `loading.tsx` pojawia się dopiero z napisem „Wczytywanie” (0,8 s czekania). „Ogranicz ruch” bez zmian (≤ 1 s, bez znaku). | Właściciel 11.12.2026: „to przejście, że to się tak obraca … niech to się rozpada w cząstki, ale nie mają tworzyć żadnych okręgów, mają się rozwiać po ekranie … jakby wiatr wiał na wszystkie strony, i potem utworzyć jakiś przedmiot”. Znak jest dekoracją (stały rysunek, żadnych liczb). Testy: `e2e/kino-ruch.spec.ts` (znak zakładki docelowej tylko przy animacjach), `lib/kino/przedmioty.test.ts`, `lib/kino/tlo.test.ts` (położenie obrazu `cover` liczone ręcznie). Usunięte: `lib/kino/mapa.ts`, chmura `oblok`, `kierunekLotu`.           |
| P15 | Koza na szczycie od fali 3 (11.12.2026, zastępuje złotą kozę z logo z poprawek 10.12.2026): bryła kozy z pola odległości (`lib/kino/koza3d.ts`) próbkowana w 2600 punktów i rysowana przez scenę na płótnie `.kino-koza` (obwódka światła, złote rogi, oczy żarzące się na czerwono, łeb nisko do szarży); lekki obrót, oddech i pochylenie łba czasem sceny (stoi przy „ogranicz ruch”). Tylko w kadrze Przeglądu rynku. Obraz logo i połysk `--koza-blysk` usunięte z grani; logo zostaje w intro i w nagłówku.                                                                                                                                                           | Właściciel 11.12.2026: „niech ona będzie z cząstek, agresywna”, „nie taki cringe”, „nie doładowuję, masz sam zrobić” (bez płatnych generatorów). Dekoracja bez liczb. Testy: `lib/kino/koza3d.test.ts` (bryła, rzut, oczy, rogi), `e2e/kino-koza.spec.ts` (narysowana i rusza się na `/rynek`, nieruchoma przy „ogranicz ruch”, brak na `/`).                                                                                                                                                                                                           |
| P16 | Czwarta fala 12.12.2026: tła zakładek ostre i pod nagłówkiem. `apps/web/scripts/tla.mjs` rysuje powierzchnie z linii w perspektywie (jak grań: rzędy od horyzontu do widza z czarnym wypełnieniem, jasność z grzbietów, lekka poświata 4 px zamiast 7 i 24 px, bez `brightness(0.72)`), jeden pas 2200 × 825 na miejsce (bez `-pion`). Scena kładzie pas tuż pod nagłówkiem, a tytuł zakładki pod jego jasną częścią (`PASY` w `Scena.tsx`, `ulozPas` w `lib/kino/tlo.ts`); na telefonie pas 2,3 raza szerszy od ekranu. Decyzja asystenta, zgoda ogólna właściciela 10.12.2026.                                                                                            | Właściciel 12.12.2026: tła „takie rozmazane, niewyraźne … czemu? to, co jest na Przeglądzie rynku lub na stronie aktywa, jest zajebiste i wyraźne”, „zachować odpowiednie odstępy od góry … widać, że jest jakby ucięte górą”. Budżet obrazów 1 MiB bez zmiany progu (razem 861 746 B). Testy: `lib/kino/tlo.test.ts` (pas liczony ręcznie), `e2e/kino-telefon.spec.ts` (390 i 1440 px, każda zakładka z pasem: motyw pod nagłówkiem, tytuł pod jasnym pasmem, liczone z pikseli obrazu).                                                               |
| P17 | Strona główna w układzie dużych giełd (12.12.2026, zmienia P11): hasło na środku z dwiema czynnościami, rząd trzech faktów (liczba par z API, trafność publicznie, za darmo i kod otwarty), duże zaokrąglone panele zakładek z etykietą, nagłówkiem, opisem, jedną główną czynnością i obrazem (Przegląd rynku: ceny z API; pozostałe: motyw tła zakładki), tabela „Rynki teraz” z zakładkami Popularne / Rosną / Spadają / Najwyższe ryzyko w adresie (`?rynki=…`). Usunięte: karta „Rynek teraz” obok hasła, panel ruchów i karty funkcji.                                                                                                                                | Prośba właściciela 12.12.2026: „strona główna ma wyglądać jak strona Kraken” (zrzuty kraken.com). Bez cudzej marki, bez nowych barw i animacji; liczby tylko z `/v1/overview` (`RYNKI`, `zakladkaRynkow`, `rynkiStrony` w `lib/przeglad.ts`, test `przeglad-ruchy.test.ts`); kapitalizację rynku (której API nie ma) zastąpiła kolumna ryzyka. Test `e2e/kino.spec.ts` (zakładki tabeli, czynności paneli).                                                                                                                                             |
| P18 | Znak kozy nad szczytem od fali 4 (12.12.2026, zastępuje P15): głowa kozy en face z linii (`lib/kino/kozaZnak.ts`: złote rogi z pierścieniami, uszy na boki, brwi w „V”, oczy-szparki w jasnym złocie, spiczasta broda), ok. 1700 punktów co stałą długość łuku, dokładnie symetryczna, lekko nad szczytem grani; unosi się, oddycha i migocze czasem sceny (stoi przy „ogranicz ruch”). Usunięte: `lib/kino/koza3d.ts` i jego test.                                                                                                                                                                                                                                         | Właściciel 12.12.2026: „wyjeb tę kozę, bo jest okropna … nie za duża koza, ale nie 3D, tylko tak od przodu narysowana z cząstek, coś jak logo … agresywna, ale bez jakichś czerwonych oczu”. Dekoracja bez liczb. Testy: `lib/kino/kozaZnak.test.ts` (symetria, ramka, układ części, brwi, barwy bez czerwieni; mutacje lustra i czerwonych oczu wykryte), `e2e/kino-koza.spec.ts` (nad szczytem, bez pikseli z przewagą czerwieni, ruch i bezruch).                                                                                                    |
| P19 | Przejście i telefon (12.12.2026): gdy scena pokazuje znak zakładki docelowej, szkielet `loading.tsx` czeka ukryty, a pod znakiem jest tylko napis „Wczytywanie zakładki…” (zmienia P14: szkielet nie wchodzi na znak); bez znaku (bez WebGL, ograniczony ruch) jak dotąd. „Możliwe ceny za 24 h” na telefonie: podpis granicy to jedna linia z ceną (13 px), horyzont przesunięty w prawo o szerokość najdłuższej ceny (`ukladStozka`), bez podpisu „teraz” nad punktem.                                                                                                                                                                                                    | Właściciel 12.12.2026: „najpierw lecą cząstki, potem pokazuje się szala, potem … napis Trafność modeli i taka pusta tabela, potem znowu pokazuje się szala … cokolwiek ma się pokazać dopiero po szali”; zrzut wykresu z telefonu („chujowo się rozkłada”). Testy: `e2e/kino-ruch.spec.ts` (każda klatka ze znakiem wagi przy wolnym API: szkielet i treść niewidoczne; bez poprawki pada), `e2e/stany.spec.ts`, `lib/kino/uklad.test.ts` (podpis mieści się dla 6 szerokości i 5 cen), `e2e/kino-telefon.spec.ts` (podpisy w kadrze, bez nachodzenia). |

**Stan (11.12.2026):** punkty 1–9 i interfejs czatu ✅: PR-y #281 (`9b36bf3`), #283
(`b72f5d2`), #287 (`feaab3f`), #288 (`7888a6b`); G12p3, G12p i G12p2 ponownie zaliczone na
`main` `feaab3f` (CI
[48699864575](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/48699864575),
`docs/gates/G12p3.md`), zrzuty ze stagingu `docs/praca/gui/staging-2026-12-11/`. Punkt 10
(czat) ✅: po doładowaniu konta czat v5 miał 90,4% < 95% (`llm-eval` 48773395897), czat v6
z zasadami walidatora w prompcie i zbiorem kontrolnym zapisanym przed zmianą (#296, ADR-0009
(42)) przeszedł: 96,2% i 20/20, 0 naruszeń (`llm-eval` 48799373129; `docs/gates/G10p.md`,
sekcja „Po czacie v6”).

**Druga fala (prośby właściciela 11.12.2026):** P9–P12 ✅: tła gór na każdej zakładce
#299 (`8749d60`), baner porady z krzyżykiem #300 (`5492891`), przejście „wir → mapa → nowe
góry” #301 (`b670b3a`), strona główna #302 (`3713881`), poprawki na telefon i stan ładowania
#303 (`4eb731a`). Przed scaleniem stan końcowy wszystkich pięciu sprawdzony lokalnie:
Vitest 353, Playwright 197, kontrola języka 69 widoków. Koza w ruchu czeka na decyzję
właściciela (generowanie grafiki jest płatne).

**Trzecia fala (prośby właściciela 11.12.2026):** P13–P15 ✅: tła bez gór i strona główna
z własnym kadrem #306 (`6518803`), przejście „cząstki rozwiane wiatrem → znak zakładki →
nowy widok” #307 (`fb66eaa`), koza z cząstek na szczycie #308 (`0f98e64`). Wszystko bez
płatnych generatorów. Przed scaleniem #308 stan końcowy (z #310 innej sesji) sprawdzony
lokalnie: Vitest 369, Playwright 201, kontrola języka 69 widoków.

**Czwarta fala (prośby właściciela 12.12.2026):** P16–P19 ✅: ostre tła z pasem pod nagłówkiem,
strona główna w układzie dużych giełd, znak kozy en face nad szczytem, przejście bez szkieletu
na znaku i wykres 24 h na telefonie; jeden PR („zrób za jednym zamachem”) #315 (`82c89d2`).
CI 48993867142 i `deploy-staging` 48993867144 na `main` zielone; zrzuty stagingu
`docs/praca/gui/staging-2026-12-15-fala4/`.

## Ścieżka Mózgu AI (od 16.12.2026, ADR-0012)

Specyfikacja właściciela „Mózg AI do tradingu krypto” (13.12.2026,
[`mozg-ai.md`](mozg-ai.md)) jest planem docelowym aplikacji: 12 modułów, które z danych na
żywo robią kartę decyzji z klasą A, B albo Obserwacja, a strażnik ryzyka (zwykłe reguły, nie
AI) ma nad nią prawo weta. Realizujemy ją jako etapy **E20** (kroki M1–M3) i **E21** (M4–M6), a krok M7 (bot) to istniejący etap **E14** (b, c), w kolejności ze specyfikacji
(„Jak to zbudować: kolejność”): każdy krok kończy się bramką z dowodem, a następny zaczyna
się dopiero po niej. Ścieżka sygnałów (tabela niżej, kroki S10b–S13) biegnie dalej w drugiej
rozmowie; do scalenia S13 kod E20 powstaje tylko w nowych plikach i modułach (ADR-0012,
decyzja M6). Pełny opis kroków, mapa „moduł specyfikacji → kod”, podział na PR-y i testy:
karty **E20** i **E21** na końcu roadmapy; kryteria bramek G20a–G20c i G21a–G21c: `testy.md`, sekcja 3c; wymagania F-48–F-53.

| Krok | Etap | Zależności                                 | Zakres (moduły specyfikacji)                                                                                                                                                                                                                                                           | Test kończący krok (specyfikacja) i bramka                                                                                                                                                      | Status |
| ---- | ---- | ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| M0   | E20  | —                                          | dokumentacja: specyfikacja w repo, ADR-0012, ta sekcja, karty E20 i E21, `testy.md` 3c, wymagania F-48–F-53, `fundamenty.md` 0.6                                                                                                                                                       | dokumentacja scalona na `main`; `make requirements-check` i testy dokumentów zielone                                                                                                            | ⏳     |
| M1   | E20a | G19a, M0                                   | **Dane (moduł 1):** WebSockety OKX i Bybit (świece 1 min, transakcje, arkusz 20 poziomów, funding, OI, likwidacje), dwa znaczniki czasu, kontrola jakości (dziury, duplikaty, absurdalne ceny, opóźnienia), archiwum Parquet, historia 3–5 lat świec 1 min i derywatów, pomiar miejsca | tydzień bez dziur w danych; historia i dane na żywo dają identyczne cechy → **G20a**                                                                                                            | ⬜     |
| M2   | E20b | G20a                                       | **Laboratorium (moduły 2, 9):** silnik cech minutowych point-in-time (5 min, 1 h, 4 h, 1 dzień; 150–300 cech), backtester zdarzeniowy minutowy z kosztami, arkuszem, fundingiem i opóźnieniem, rejestr prób, Monte Carlo, dwie strategie bez ML jako punkt odniesienia                 | backtester odtwarza ręcznie policzone transakcje co do grosza → **G20b**                                                                                                                        | ⬜     |
| M3   | E20c | G20b                                       | **Modele i ocena okazji (moduły 4, 5):** skanery pięciu rodzin setupów, etykiety potrójnej bariery w R, zespół 20 modeli rozkładowych, kalibracja, conformal (ACI/EnbPI), detektor nowości, dowód historyczny z shrinkage i bootstrapem, meta-labeling, klasy A i B, zamrożony okres   | strategia z ML bije wersję bez ML na zamrożonym okresie, pokrycie przedziałów 80% w 77–83% → **G20c** (część techniczna zalicza bramkę; ekonomiczna dopuszcza rodzinę do kart A/B, decyzja M16) | ⬜     |
| M4   | E21a | G20c (część techniczna)                    | **Reżim, decyzja, ryzyko (moduły 3, 7, 8):** detektor reżimu (HMM, 5 stanów z pewnością), silnik decyzji (klasa, wybór przy braku miejsc, wejście, SL, TP, czas), strażnik ryzyka z tabeli specyfikacji, ¼ Kelly, karta decyzji JSON, dziennik decyzji z odtwarzaniem                  | historyczne krachy (03.2020, 05.2021, Luna 05.2022, FTX 11.2022, 08.2024) nie łamią limitów → **G21a**                                                                                          | ⬜     |
| M5   | E21b | G21a                                       | **Analityk LLM i panel (moduły 6, 11):** newsy (RSS, darmowe źródła), katalog zdarzeń z reakcją cen 1 h / 24 h / 7 dni, rekord zdarzenia z LLM (5 przebiegów), ekrany panelu, karta decyzji na stronie, czat na dzienniku, alerty Telegram, raport tygodniowy                          | każdą kartę decyzji właściciel rozumie bez pytania (protokół w `testy.md` 3c) → **G21b**                                                                                                        | ⬜     |
| M6   | E21c | G21b + rodzina po części ekonomicznej G20c | **Paper trading na żywo i uczenie ciągłe (moduł 10):** cały system w trybie Paper, cotygodniowe douczanie (mistrz i pretendent), dryf, PSR i CUSUM, kalibracja na żywo, automatyczne zmniejszanie i wyłączanie strategii                                                               | wszystkie progi z sekcji „Oczekiwany wynik” specyfikacji, do 100 transakcji (najwyżej 12 tygodni) → **G21c**                                                                                    | ⬜     |
| M7   | E14  | G21c                                       | **Bot i mały kapitał (moduł 12, karta E14):** executor wykonuje kartę decyzji (Półautomat, potem Automat), stop-loss na giełdzie, uzgadnianie pozycji; włącza wyłącznie właściciel                                                                                                     | 2–3 miesiące zgodności z testami, zanim kapitał wzrośnie → **G14b, G14c** (+ kryterium M7 w `testy.md` 3c)                                                                                      | ⬜     |

## Ścieżka sygnałów (od 13.12.2026, ADR-0011)

Decyzja właściciela 13.12.2026 (ADR-0011): aplikacja ma dawać konkretny plan transakcji
dla każdej waluty („kup / sprzedaj to i to, zamknij, gdy to i to”) i wykresy możliwej
przyszłości ceny, z twardym warunkiem: **żadnych wyników „około 50% pewności”**. Sygnał
powstaje tylko przy skalibrowanej szansie „cel przed stopem” ≥ 60% i dodatnim oczekiwanym
wyniku po kosztach; w pozostałych przypadkach strona pokazuje „Brak sygnału”. Zakazy słów
decyzyjnych i trybu rozkazującego z E9 i E12 przestają obowiązywać (ADR-0011, pkt 5).
Ścieżka pracy (tabela wyżej) jest zakończona; jej karty i bramki zostają jako historia.
Pełny opis: karta **E19** na końcu roadmapy; kryteria bramek: `testy.md`, sekcja 3b.

| Krok | Etap | Zależności  | Zakres                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | Bramka       | Stan                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ---- | ---- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| S0   | E19a | G9p, G11p   | eksperyment przewagi na świecach staging: etykieta trzech barier (cel / stop / czas), LightGBM long i short walk-forward z purgingiem, kalibracja, wynik po kosztach dla progów pewności; raport `docs/praca/raport-sygnaly.md`; wybór horyzontu i barier                                                                                                                                                                                                                                         | G19a (część) | ✅ 13.12.2026: brak przewagi (`docs/praca/raport-sygnaly.md`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| S1   | E19a | S0          | moduł `goatcash.signals`: model z artefaktem, strateg planu transakcji, strażnik przewagi, Ledger sygnałów (migracja), worker co godzinę, API `/v1/signals` i `/v1/assets/{id}/signal`; kontrola języka tylko jako kontrola integralności tekstu                                                                                                                                                                                                                                                  | G19a         | ✅ 15.12.2026: G19a zaliczona (`docs/gates/G19a.md`, ci 49427360278 na `06e1e3a`); scalone w #317 i poprawione po audycie (#333, S24), wdrożone                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| S2   | E19b | G12p3, G19a | strona: karta „Plan transakcji” (tryb początkujący i zaawansowany) na stronie waluty, „Sygnały teraz” na stronie głównej, kolumna „Sygnał” w przeglądzie, zakładka `/sygnaly` (dziennik i wynik), „Brak przewagi” zamiast szansy wzrostu z reguły awaryjnej                                                                                                                                                                                                                                       | G19b         | ✅ 15.12.2026: G19b zaliczona (`docs/gates/G19b.md`); plan transakcji, `/sygnaly`, kolumna „Sygnał”, „Sygnały teraz”, wdrożone                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| S3   | E19b | S2          | wykresy przyszłości (stożek 24 h i 7 dni, ścieżki symulowane, linie wejścia, stopu i celów z szansą dotknięcia), kalkulator stopu, kapitał i ryzyko na transakcję w Koncie                                                                                                                                                                                                                                                                                                                        | G19b         | ✅ 15.12.2026: G19b zaliczona; ścieżki 24 h i 7 dni, kalkulator stopu z knotami, sprawdzenie na prawdziwych cenach pod wykresem (S24), kapitał w Koncie, wdrożone                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| S4   | E19c | G19a        | dane derywatów (funding, open interest, likwidacje, basis z OKX i Bybit), agent Derywaty, nowe cechy modelu sygnałów, ponowny eksperyment                                                                                                                                                                                                                                                                                                                                                         | G19c         | ✅ 15.12.2026: G19c zaliczona (`docs/gates/G19c.md`); ingest funding i OI (OKX, Bybit), ponowny eksperyment z historią z Binance w S7 (brak przewagi)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| S5   | E19c | S4          | alerty na Telegram (nowy sygnał, wejście, cel, stop, czas, unieważnienie), poranny brief, Narrator opisuje aktywny sygnał (walidator: kierunek i liczby zgodne z sygnałem)                                                                                                                                                                                                                                                                                                                        | G19c         | ✅ 15.12.2026: G19c zaliczona (kolejka i wysyłka Telegram); ⚠️ sekret `telegram` w SOPS (właściciel), bez niego powiadomienia nie wychodzą                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| S6   | E14a | G19a        | papierowe wykonanie sygnałów i dalej bot (karta E14, bez zmian kolejności: paper → testnet → live tylko przez właściciela)                                                                                                                                                                                                                                                                                                                                                                        | G14a         | ⏳ papierowe wykonanie = Ledger sygnałów (S19); bot (testnet, live) bez zmian w E14                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| S7   | E19d | S0, S4      | „przewaga 2”: nowe darmowe dane z historią (Binance: świece kontraktów z wolumenem agresorów, funding, basis, metryki 5 min: OI, long/short, taker; Deribit: DVOL), cztery rodziny strategii (carry funding/basis, odbicie po kaskadzie likwidacji, short przy przegrzaniu kontraktów bez nakładania, ranking tygodniowy), meta-labeling, Optuna tylko na treningu, Chronos jako cecha; raport `docs/praca/raport-sygnaly-s7.md`; typ przechodzący strażnika (S8, S20) trafia do silnika sygnałów | G19a (część) | ✅ 14.12.2026: brak przewagi, żaden z 28 wariantów nie przechodzi strażnika (`docs/praca/raport-sygnaly-s7.md`, decyzja S23)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| S8   | E19d | S7          | „wysoka i prawdziwa pewność”: carry zleceniami z limitem (Binance i Bybit), kierunek na 14–30 dni, pasma ceny conformal i prognoza wahań na stronie aktywa; raport `docs/praca/raport-sygnaly-s8.md`                                                                                                                                                                                                                                                                                              | G19a (część) | ✅ 15.12.2026: carry z limitem przechodzi strażnika (Bybit 7 dni: 161 sygnałów, 88% / 84%, +0,19%, 24/27 mies.); pasma conformal 90% → 89,7%; kierunek bez przewagi (decyzja S25)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| S9   | E19d | S8          | carry jako typ sygnału: ingest premii Bybit, model carry z artefaktem, kandydaci w workerze, rozliczenie w Ledgerze (funding i basis), karta „Plan carry”, powiadomienia; typ `testowy` do 30 rozliczonych na żywo                                                                                                                                                                                                                                                                                | G19a, G19b   | ⏳ 15.12.2026: kod gotowy (migracja 0012, ingest premii Bybit, model z artefaktem, worker, rozliczenie, API, panel, powiadomienia; niezależna recenzja i poprawki); typ `wyłączony`: brak przewagi w ostatnich 12 miesiącach testu (2024: 36 sygnałów, 92%; 2025: 18, wynik ~0; decyzja S26); ⚠️ CI, scalenie i wdrożenie                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| S10  | E19d | S8          | pewne prognozy (decyzja S27): (a) granice dotknięcia „w ciągu 24 h, 7 i 30 dni ani razu nie spadnie poniżej X / nie wzrośnie powyżej Y” (conformal na minimum i maksimum ścieżki ze świec, poziomy 90 i 95%) i pasma ceny na 30 dni; (b) prognoza fundingu w kolejnym rozliczeniu (przedział i znak, skalibrowane poza próbą) na stronie waluty; każda liczba z pokryciem zmierzonym w teście                                                                                                     | G19a, G19b   | ⏳ 15.12.2026: (a) zrobione lokalnie po dwóch rundach niezależnej recenzji: pięć koszyków wahań, decyzje co 6 h, reguła z najgorszym rokiem i przedziałem blokowym; 24 h: 4–11 z 11 prognoz zależnie od wahań, 7 dni: 0–8, 30 dni: żadna (strona mówi to wprost; `docs/praca/raport-sygnaly-s10.md`); ⚠️ CI i wdrożenie; (b) zrobione lokalnie po niezależnej recenzji: przedziały fundingu 90 i 95% w stanach ujemny, niski, bazowy; znak tylko na poziomie obietnicy ≥ 60% trzymanym w teście; kalibracja na żywo z 90 dni `funding_rates` (ingest uzupełnia historię do 120 dni); SELECT na `funding_rates` dla api; ⚠️ CI i wdrożenie                                                                                                                                                                                                                                            |
| S11  | E19d | S9          | carry, który sam wraca: cotygodniowy ponowny trening z kryterium świeżości (S26), wariant z wejściem opóźnionym o 1 h i basis z cen Bybit (recenzja S9, W3), rangi przy brakach (D6); typ włącza się i wyłącza bez ręcznej zmiany                                                                                                                                                                                                                                                                 | G19a         | ⏳ 15.12.2026: zrobione lokalnie, po niezależnej recenzji: worker trenuje carry raz w tygodniu na danych z bazy (funding i premia Bybit uzupełniane wstecz do 2023-01-01, świece `candles_ref`) tą samą procedurą co `python -m goatcash.signals carry`, zapis w `carry_models` (migracja 0014), worker i api biorą najnowszy poprawny model; typ włącza się tylko przy przewadze w ostatnim roku i w całym teście także dla tych samych sygnałów otwartych godzinę po decyzji (W3: dziś 74% zamiast 85%, w 2025 r. 56%, zysk w 8 z 14 miesięcy; `docs/praca/raport-sygnaly-s11.md`), wyłącza się po 14 dniach bez udanego treningu; rangi bez par z brakiem danych (D6); basis z cen Bybit tylko w badaniu (raport S11); dziś typ `wyłączony` (0 sygnałów w ostatnim roku); ⚠️ CI i wdrożenie                                                                                       |
| S12  | E19d | S10         | transakcje z zyskiem znanym przy wejściu: kontrakty kwartalne (kup spot, sprzedaj kontrakt z datą wygaśnięcia, premia po kosztach) i różnica fundingu między giełdami (Bybit, OKX, Binance); typ sygnału ze strażnikiem                                                                                                                                                                                                                                                                           | G19a, G19b   | ⏳ 15.12.2026: (a) kontrakty kwartalne zrobione lokalnie po niezależnej recenzji: archiwum Binance, 46 kontraktów (premia po kosztach 0,27% ≥ 5% rocznie: zysk w 100% z 1764 wejść, 34 kontrakty, najgorszy +0,20%; `docs/praca/raport-sygnaly-s12.md`), migracja 0013 `futures_basis`, ingest Binance co godzinę, plan w `/sygnaly` i na stronie BTC/ETH; ⚠️ CI, wdrożenie i sprawdzenie dostępu serwera do Binance (W3); (b) ✅ 15.12.2026: różnica fundingu Bybit − Binance bez przewagi (reguła i model, `docs/praca/raport-sygnaly-s12b.md`, decyzja S29); OKX bez historii do testu                                                                                                                                                                                                                                                                                            |
| S13  | E19d | S10         | kierunek tylko z przyczyną: odblokowania tokenów (darmowe źródło do sprawdzenia), kalendarz makro (FOMC, CPI) jako filtr zmienności, przepływy ETF; płatne dane on-chain tylko po decyzji właściciela z kwotą                                                                                                                                                                                                                                                                                     | G19a         | ⏳ 16.12.2026: zrobione lokalnie: kierunek z przyczyną sprawdzony na trzech darmowych źródłach i bez przewagi (kalendarz FOMC i CPI: najlepsza reguła 55% w teście; odblokowania APT i AVAX: nie bije częstości bazowej shortu, LINK odrzucony za daty znane po fakcie; przepływy ETF BTC: 46% w teście); kalendarz makro wchodzi jako filtr prognoz na 24 h i 7 dni: gdy w horyzoncie jest publikacja, prognozy trafiały za rzadko (24 h łącznie: „nie wyżej niż” 90% → 83,1%, pasmo 80% → 73,5%; w koszykach wahań także 7 dni), więc API pokazuje wtedy tylko prognozy, które w takie dni w tym samym koszyku trzymały pewność (24 h: 0–4 z 11, 7 dni: 0–2), z liczbami z tego pomiaru; po niezależnej recenzji (`docs/recenzje/sygnaly-e19-recenzja-s13.md`: B1 pomiar w koszykach, W2–W4, D5–D7 poprawione; `docs/praca/raport-sygnaly-s13.md`, decyzja S31); ⚠️ CI i wdrożenie |
| S14  | E19d | S10, S13    | dziennik prognoz na żywo i strażnik pewności: każda prognoza z pewnością (pasma, granice dotknięcia) zapisana przed faktem co 6 h, rozliczona na świecach, wynik na żywo przy prognozie na stronie, prognoza, która na żywo przestaje trzymać obiecaną pewność, ukrywana automatycznie (CUSUM z przyrostami SPRT, obserwacja = dzień)                                                                                                                                                             | G19a, G19b   | ⏳ 16.12.2026: zrobione lokalnie po niezależnej recenzji (`docs/recenzje/sygnaly-e19-recenzja-s14.md`, B1–B2, W1–W6 poprawione): migracja 0015 (`forecast_ledger`, `forecast_guard`), uprawnienia kont worker i api, krok workera, API (`live_*`, `live_omitted`, `live_unavailable`), tekst strony; ⚠️ CI i wdrożenie                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| S15  | E19d | S13         | kierunek „kup / sprzedaj” z nowych darmowych źródeł i modeli AI (prośba właściciela 16.12.2026): badanie literatury 2024–2026 (`docs/praca/badanie-kierunek-ai.md`), on-chain Coin Metrics, stablecoiny, strach i chciwość, premia Coinbase, LightGBM na 20 parach od 2019 r., Chronos-2                                                                                                                                                                                                          | G19a (część) | ✅ 16.12.2026: brak sygnału kierunku spełniającego warunek; kandydat short 24 h przechodzi po parach, nie po dniach (53 dni, Wilson 35%) (`docs/praca/raport-sygnaly-s15.md`, decyzja S33)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| S16  | E19d | S14, S15    | tryb cienia dla kierunku: dwie hipotezy zapisane przed testem (`docs/praca/preregistracja-s16.md`, `config/cien.json`), zapis decyzji na żywo bez pokazywania jako sygnał, ocena SPRT; H1 ranking momentum (tylko świece), H2 short 24 h po ingeście nowych źródeł (S17)                                                                                                                                                                                                                          | G19a         | ⏳ 16.12.2026: preregistracja zapisana (commit 5573e40, przed testem), erratum przed pierwszą decyzją (koszt 2 · 0,30%, wersja `cien-2026-12-16b`); dziennik cienia H1 w kodzie (migracja 0016 `shadow_ledger`, `signals/_impl/shadow.py`, worker, `GET /v1/signals/shadow`, panel „Tryb cienia” na `/sygnaly`; niezależna recenzja `docs/recenzje/sygnaly-e19-recenzja-s16.md`, W1–W5 i D1–D6 poprawione); ⚠️ brak dowodu z wdrożenia (pierwsza decyzja: poniedziałek 21.12.2026 00:00 UTC, log workera „tryb cienia: … decyzja zapisana”); H2 czeka na S17                                                                                                                                                                                                                                                                                                                         |
| S17  | E19d | S16         | nowe darmowe źródła dla H2 (decyzja S35): świece 1 h Binance z wolumenem agresorów kupna (20 par od 2019 r.), Coinbase BTC-USD i ETH-USD, on-chain Coin Metrics Community (BTC, ETH), podaż stablecoinów DefiLlama, strach i chciwość; zapis punktowy w czasie (pierwsza wartość i chwila jej zobaczenia, poprawki osobno)                                                                                                                                                                        | G19a         | ⏳ 16.12.2026: w kodzie (migracja 0017 `ext_klines`, `ext_daily`, `marketdata/_impl/external.py`, krok w cyklu ingest, uprawnienia konta ingest); ⚠️ CI, wdrożenie, dostęp serwera do pięciu źródeł i pełne uzupełnienie historii (log ingest „nowe źródła: …”)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| S18  | E19d | S17         | H2 w trybie cienia: cechy z `ext_klines` i `ext_daily` tym samym kodem co eksperyment S15, LightGBM z kalibracją trenowany w workerze co miesiąc (walk-forward z purgingiem), decyzja codziennie o 06:00 UTC tylko z danych zobaczonych przed nią, zapis w `shadow_ledger`, test SPRT z preregistracji                                                                                                                                                                                            | G19a         | ⏳ 16.12.2026: w kodzie (decyzja S36; `signals/_impl/h2.py` cechy jak S15, zgodność 1 855 964 wartości bez różnic; `shadow_h2.py` model miesiąca i decyzja 06:00, wejście 07:00; migracja 0018 `shadow_models`; erratum 2 preregistracji, wersja `cien-2026-12-16c`; przebieg kontrolny `ml/sygnaly/h2_s18.py`; niezależna recenzja `docs/recenzje/sygnaly-e19-recenzja-s18.md`: bez B, W1–W4 i D1–D9, D11–D12 poprawione); ⚠️ CI, wdrożenie, pierwszy model po uzupełnieniu historii S17 (log workera „tryb cienia H2: … model”) i pierwsza decyzja                                                                                                                                                                                                                                                                                                                                 |
| S19  | E19d | S16, S18    | fabryka kandydatów kierunku na danych, które już mamy (decyzja S37): 13 rodzin z przyczyną ekonomiczną, 226 konfiguracji i portfel słabych przewag, zapisane przed liczeniem (`docs/praca/preregistracja-s19.md`); wybór 2019–2023, test 2024–2026 z korektą Holma, zasadą W1 i dodatnim wynikiem w każdym roku; kandydaci, którzy przejdą, do trybu cienia                                                                                                                                       | G19a         | ⏳ 17.12.2026: zrobione, wynik negatywny (`docs/praca/raport-sygnaly-s19.md`, `raport-sygnaly-s19/wynik.json`; preregistracja `cfa0f43` przed kodem `d0d6671`): 0 z 13 kandydatów przechodzi; najbliżej F11 (wzrost podaży stablecoinów → long BTC i ETH 7 dni: test 38 razy, 57,9%, +1,82%, każdy rok > 0, 5. percentyl > 0, Holm 0,68); testy poprawności `test_signals_s19_research.py` (brak zaglądania w przyszłość, wynik ręcznie) i dwa wyniki policzone niezależnie; ⚠️ CI                                                                                                                                                                                                                                                                                                                                                                                                   |
| S20  | E19d | S19         | H3 w trybie cienia: najbliższy kandydat S19 (F11, nagły wzrost podaży stablecoinów → long BTC i ETH na 7 dni) zapisany przed kodem (`docs/praca/preregistracja-s20.md`, `config/cien.json`, wersja `cien-2026-12-17a`), decyzja codziennie o 00:00 UTC z danych dziennych zobaczonych przed nią, bez nakładania, rozliczenie na świecach Binance, test SPRT rodziny S16                                                                                                                           | G19a         | ⏳ 17.12.2026: w kodzie (decyzja S38; `signals/_impl/shadow_h3.py`, migracja 0019, API i panel; test zgodności z regułą F11 z S19 dzień po dniu; mutacje wyłapane; niezależna recenzja `docs/recenzje/sygnaly-e19-recenzja-s20.md`: B1 (α całej rodziny: 0,05 / 3, erratum 3 preregistracji S16 przed pierwszą decyzją), W1 i D1–D4 poprawione); ⚠️ CI, wdrożenie i pierwsza decyzja (log workera „tryb cienia H3”)                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| S21  | E19d | S19         | premia za zmienność w opcjach Deribit (decyzja S39): sprzedaż put BTC i ETH na miesiąc przy δ 0,10, 0,25 i 0,40 po prawdziwej cenie bid z łańcucha Tardis (1. dzień miesiąca), rozliczenie ceną dostawy Deribit, koszty po stronie ostrożnej; 6 hipotez zapisanych przed danymi (`docs/praca/preregistracja-s21.md`), Holm, W1, trafność ≥ 60%, każdy rok 2024–2026 > 0; kandydat, który przejdzie, do trybu cienia (S22)                                                                         | G19a         | ⏳ 17.12.2026: zrobione, wynik negatywny (`docs/praca/raport-sygnaly-s21.md`, `raport-sygnaly-s21/wynik.json`; preregistracja v1 `21376b2`, v2 `58c523a` przed kodem `91b51e3`): wersja 1 niewykonana (Tardis: limit transferu, decyzja S40); wersja 2 (put tygodniowe z transakcji Deribit, 107 tygodni 2024-11 – 2026-12): 0 z 6 hipotez przechodzi, trafność 74–94%, ale średnia po kosztach −0,21% … +0,22% tygodniowo, p Holm 1,0, p5 < 0; niezależne przeliczenie 4 hipotez zgodne co do cyfry, niezależna recenzja `docs/recenzje/sygnaly-e19-recenzja-s21.md` (wniosek poprawny i odporny na koszty, cenę i wybór transakcji); ⚠️ CI                                                                                                                                                                                                                                         |

**Decyzje asystenta (zgoda ogólna właściciela 13.12.2026: „daje zgody na wszystko
w obrębie projektu”; właściciel może każdą zmienić):**

| Nr  | Decyzja                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| S1  | Etap E19 z podetapami E19a (silnik), E19b (strona), E19c (dane i alerty) i bramkami G19a, G19b, G19c (`gate_guard` przyjmuje fazy a–c etapu i bramki); bez sufiksu `p`, bo to nie jest już ścieżka pracy inżynierskiej.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| S2  | Zależności w `gates/requirements.yaml` (mapa aktywna `praca` i mapa `produkt`): E19a: G9p, G11p (fuzja i backtest); E19b: G12p3, G19a; E19c: G19a. Zmiana pliku z niezależnym recenzentem (`CLAUDE.md`, tryb, pkt 5).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| S3  | Pierwszy PR (dokumentacja, S0, S1) ma etykietę `E11`, bo `gate-guard` czyta mapę z `main`, a E19a jeszcze w niej nie ma (precedens: #224 z etykietą E8 i #235 z etykietą E12c wprowadzały nowe etapy). Kolejne PR-y mają etykiety E19a, E19b, E19c.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| S4  | Gałąź `claude/E19-sygnaly`; testy lokalnie w trakcie, CI raz na końcu PR (prośba właściciela 13.12.2026: pełne CI trwa ok. godziny).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| S5  | Bariery symetryczne (cel i stop w tej samej odległości k·σ od wejścia, σ = odchylenie zwrotów godzinowych z 168 h × √H), żeby „pewność” = szansa celu przed stopem miała punkt odniesienia 50%. Horyzont H i k wybrane w S0 z siatki {24 h, k = 1}, {48 h, k = 1}, {72 h, k = 1,25}.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| S6  | Koszty jak domyślne w E11: prowizja taker 0,1% i poślizg 0,05% na każdą stronę transakcji; wejście na otwarciu świecy po decyzji, świeca dotykająca stopu i celu = stop (jak silnik E11).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| S7  | `MIN_CONFIDENCE = 0,60` (skalibrowana szansa celu przed stopem), oczekiwany wynik po kosztach > 0. Próg można podnieść, nie można obniżyć poniżej 0,60 (warunek właściciela).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| S8  | Strażnik przewagi: `potwierdzony` po ≥ 30 rozliczonych sygnałach na żywo ze średnim wynikiem > 0 i trafnością ≥ 55%; `wyłączony`, gdy na ostatnich 30 średni wynik ≤ 0 albo trafność < 50%; do tego czasu `testowy` (wynik z walk-forward musi spełniać te same progi i być dodatni w ≥ 60% miesięcy, co najmniej 6 miesięcy z sygnałami; uzupełnienie po S0: bez tego short 7 dni z derywatami przeszedłby na kilku okresach spadków; inaczej typ startuje jako `wyłączony`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| S9  | Kandydaci co godzinę dla każdej pary i strony; jedna aktywna transakcja na parę (nowy sygnał pary dopiero po rozliczeniu poprzedniego).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| S10 | Limit skorelowanych: najwyżej 3 aktywne sygnały w tym samym kierunku naraz; przy nadmiarze wygrywa wyższa pewność.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| S11 | Tryb początkujący: tylko spot (sygnał short pokazany jako „sprzedaj, jeśli masz”); tryb zaawansowany: long i short na kontraktach, bez dźwigni w obliczeniu wielkości pozycji.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| S12 | Kontrola języka (`goatcash.fusion.api.problems`, `scripts/web_text_check.py`) sprawdza tylko integralność tekstu (znaki niewidoczne, litery udające łacinę, znaki łączące). Teksty modeli językowych nie wydają rekomendacji same z siebie; „kup / sprzedaj” pochodzi wyłącznie z silnika sygnałów.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| S13 | Krok sygnałów w istniejącym procesie worker (co godzinę, 5 min po pełnej godzinie), nie osobny proces `python -m goatcash.signals run`: worker ma już konto `goatcash_worker`, świece i limit połączeń; osobny proces dodałby konto i usługę bez korzyści. CLI: `report`, `train`, `check`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| S14 | Model per typ sygnału (H, k, strona) przypięty w `goatcash/signals/config/types.json` (identyfikator i SHA-256 manifestu); status w pliku musi równać się wynikowi strażnika, więc typu nie da się „włączyć” ręcznie. Stan po S0: 12 typów, wszystkie `wyłączone`, bez modeli.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| S15 | Wykresy przyszłości: zmienność EWMA (λ = 0,94, RiskMetrics) zamiast GARCH z karty E19b (jeden parametr bez dopasowania, stabilny na 30 dniach); 2000 symulacji, 100 ścieżek do rysowania, krok 1 h (24 h) albo 4 h (7 dni); ceny w API zaokrąglone do 6 cyfr znaczących. Liczy API (`/v1/assets/{id}/future`), panel tylko interpoluje szanse dotknięcia z siatki.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| S16 | Tryb „początkujący / zaawansowany” jako kroki na giełdzie i zwinięte „Szczegóły dla zaawansowanych” (wzorzec zasady spójności 12) zamiast przełącznika w ciasteczku; kapitał i ryzyko w ciasteczku `gc_kapital` (bez konta i bez zapisu na serwerze, w polityce prywatności).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| S17 | Zakładka Sygnały (`/sygnaly`) na tle Trafności modeli (miejsce `stacja`), bez nowego miejsca w silniku sceny (jak Polityka prywatności na tle Konta).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| S18 | Derywaty co godzinę w cyklu ingest zamiast co 5 min (model liczy na świecach 1 h, funding co 8 h); OKX bez historii OI (tylko bieżący `oiCcy`), Bybit z historią 1 h; zapis bez nadpisywania. Agent Derywaty i cechy derywatów w modelu produkcyjnym dopiero, gdy ponowny raport (`report --derivatives`) pokaże przewagę.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| S20 | Strażnik po audycie 13.12.2026 (zmiana S8): potwierdzenie i walk-forward wymagają trafności ≥ 60% (próg właściciela, nie tylko pewności modelu) i trafności nie niższej niż średnia pewność − 0,05; na żywo wyłączenie, gdy ostatnie 30 ma trafność < 55%, wynik ≤ 0 albo trafność poniżej średniej pewności − 0,05. Karta planu pokazuje obok pewności trafność typu w teście i na żywo. Raport walk-forward liczy sygnały polityką z produkcji (S9, S10). Rozliczenie: w świecy wejścia z otwarciem poza strefą liczy się tylko stop.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| S21 | **Decyzja właściciela 14.12.2026** („trzeba zrobić tak, żeby wyniki nie były w okolicach 50%, tylko porządne wyniki”): próg 60% obowiązuje w całej aplikacji, nie tylko w sygnałach. Jedna reguła `fusion.api.edge_shown` (Python) i `szansaDoPokazania` (panel): liczba szansy wzrostu tylko przy ≥ 60% albo ≤ 40%. Werdykt oceny (`direction`, API, Narrator, Adwokat, czat) ma stronę dopiero od 60% (przedział „brak przewagi” poszerzony z [45%; 55%] do (40%; 60%)); komunikat „blisko rzutu monetą” bez liczby (stary tekst z liczbą z bazy nie przechodzi `conforms` i nie jest pokazywany). Warstwa LLM dostaje liczbę agenta tylko od 60%, a liczbę oceny łącznej tylko przy werdykcie strony; bliżej 50% pole jest puste, więc walidator liczb odrzuci w tekście modelu każdą liczbę ~50% (test `tests/llm/test_llm_owner_threshold.py`). Panel: karta agenta, lina agentów, „Dlaczego?” i fakty stanu rynku piszą „brak przewagi (szansa poniżej 60% w każdą stronę)” zamiast liczby. Walidator: nowa reguła `chance_problems` (procent przy słowie szansy tylko z pól szansy w danych i nigdy z (40%; 60%)), zapisane narracje z szansą ~50% nie są pokazywane; fakty agentów `p_up_state_*` i `prob_*` oraz „pewność modelu” reżimu tylko od 60%. Prompty: narrator v5, advocate v3, chat v7 (przykłady bez szans ~50%), bez płatnej ewaluacji (limit LLM prawie wyczerpany; bezpiecznikiem jest walidator i szablon). Bez zmiany: trafności i Brier agentów z pomiarów (uczciwy wynik eksperymentu, nie „pewność”), szansa dotknięcia stopu i krzywa kalibracji (miary szumu i kalibracji). Niezależna recenzja: `docs/recenzje/s21-prog-60.md`. Liczby przewagi nie da się „podnieść”: model jej nie ma (S0), więc aplikacja uczciwie pokazuje „brak przewagi”.                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| S22 | **Decyzja właściciela 14.12.2026** („to ma działać mega porządnie … najpotężniejsze narzędzia”, „Tak, zaczynaj S7”): krok S7 „przewaga 2”. Przyczyna „Brak sygnału” to brak informacji w cenach i podstawowych derywatach (S0: AUC 0,49–0,54), nie słaby model, więc S7 dokłada **informację** (przepływ zleceń z wolumenu agresorów, basis, metryki pozycji co 5 min, zmienność implikowana z opcji) i **strategie z przyczyną ekonomiczną** zamiast jednego modelu „góra / dół”. Tylko darmowe źródła bez klucza (data.binance.vision, publiczne API Binance i Deribit); płatne (Glassnode, CryptoQuant, X API) wyłącznie po decyzji właściciela z kwotą. Warunek pokazania bez zmian (S7, S8, S20): skalibrowana pewność ≥ 60%, wynik po kosztach > 0, trafność ≥ 60% i nie niższa niż pewność − 5 pp, dodatni w ≥ 60% miesięcy. Strojenie (Optuna) tylko wewnątrz foldu treningowego; wynik raportowany poza próbą także wtedy, gdy przewagi nie ma. Modele językowe nie przewidują ceny (ADR-0011, pkt 3).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| S23 | Wynik S7 (`docs/praca/raport-sygnaly-s7.md`): żaden z 28 wariantów (trzy bariery 24 h – 7 dni, kaskada likwidacji, przegrzanie i wyprzedanie z meta-modelem, carry 7 i 30 dni, ranking 7 dni; z cechami Chronos i bez, z Optuną i bez) nie przechodzi strażnika. Nowe dane podnoszą AUC o 1–3 punkty (24 h: 0,54 → 0,56–0,57), ale skalibrowana pewność nie trzyma się w kolejnych kwartałach (np. 47% trafności przy 99% pewności), więc wszystkie typy zostają `wyłączone`, a strona pokazuje „Brak sygnału”. Cechy S7 nie trafiają do produkcyjnego modelu (bez zmiany wyniku dla użytkownika). Jedyny trwały sygnał to przewidywalność fundingu (AUC carry 0,75–0,81), ale przy kosztach z S6 zysk jest mały (30 dni: 58% trafności przy pewności 89%, +0,27% na nominał jednej nogi, ok. +0,14% na kapitał obu nóg; liczby po poprawkach S24). Kolejne kroki wymagają decyzji właściciela: carry z kosztem zleceń z limitem, płatne dane on-chain lub newsy, dłuższe horyzonty. Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| S24 | **Niezależny audyt 14.12.2026** (`docs/recenzje/sygnaly-e19-audyt-2.md`; właściciel: „nic na tej stronie nie może być fałszywe”): (B1) tabela typów na `/sygnaly` pokazywała przebieg S0 z nakładaniem transakcji i podpis „od 2023 r.”; `types.json` liczony od nowa przez `python -m goatcash.signals report` z polityką z produkcji (jedna transakcja na parę, najwyżej 3 naraz, pierwszeństwo wyższej pewności), z okresem testu (`period`) i testem zgodności z raportem w repo (`docs/praca/raport-sygnaly/polityka/`); okres w API i w powodzie „Brak sygnału” z danych. (W1) przy mniej niż 30 sygnałach strona pisze „za mało sygnałów (8 z 30)” zamiast procentu; API zwraca powody wyłączenia ze strażnika (`disabled_reasons`) i średnią pewność (`walk_forward_mean_p`); opis warunków pełny. (W2) szansa dotknięcia stopu z knotów świec (było z zamknięć, zaniżone o 4–7 pkt proc.); sprawdzenie na świecach 20 par 2024–2026 (`ml/sygnaly/kalibracja_przyszlosci.py`): pasmo 90% trafia w 87% (24 h) i 85% (7 dni), szanse dotknięcia poziomów do 5% różnią się od rzeczywistych średnio o 1,4 i 1,7 pkt proc., ruch w dół bywa niedoszacowany o 3,1 i 5,8 pkt proc., rzadkie ruchy zdarzają się 2–3 razy częściej niż w symulacji; liczby w API (`checked`) i pod wykresem, przy kalkulatorze zastrzeżenie „dolna granica” (recenzja S24, `docs/recenzje/sygnaly-e19-recenzja-s24.md`); bez procentów przy n < 30 także w karcie planu, dzienniku i na stronie głównej. (W3) liczniki „wzrost w 11, spadek w 9” i `n_up` w faktach i danych dla modelu językowego tylko przy częstości ≥ 60% w którąś stronę. (D2) strona główna bez zestawienia średniego wyniku sygnału z „kup i trzymaj BTC” (różne jednostki; odstępstwo od ADR-0011 pkt 6 do czasu krzywej kapitału z Ledgera). (D3) miesiące kalendarzowe UTC w strażniku; (D4) etykieta CVaR; (D5) ponowne łączenie źródła świec predyktora; (D6) σ bez luk; (D7) Telegram z dopiskiem „typ testowy” i wejściem w treści zamknięcia; (D8) luka przez stop = wyjście po otwarciu (etykieta i rozliczenie); (W4) S7 wybiera sygnały jak produkcja. Bramki G19a–G19c w macierzy CI (na macOS bez sprawdzeń z Dockerem). Decyzja asystenta, zgoda ogólna właściciela 14.12.2026. |
| S25 | **Decyzja właściciela 15.12.2026** („trzeba je wyszkolić, żeby zawsze ich pewność była wysoka (i nie fałszywa, zmyślona) … to samo na stronie każdego aktywa”): pewności kierunku nie da się podnieść bez informacji w danych (S0, S7), więc S8 szuka wysokiej i prawdziwej pewności tam, gdzie ją można zmierzyć. (1) Carry zleceniami z limitem (maker: spot 0,1%, kontrakt 0,02% na stronę, bez poślizgu; odstępstwo od kosztów S6 tylko dla tego typu, bo zlecenia z limitem są częścią planu) przechodzi strażnika na Bybit, giełdzie bota (7 dni: 161 sygnałów, 88% trafności przy pewności 84%, +0,19% na transakcję, 24 z 27 miesięcy, t = 8,9; 30 dni: 83% / 87%, +0,49%); staje się typem sygnału w kroku S9 (start `testowy`). (2) Kierunek na 14–30 dni bez przewagi. (3) Strona aktywa: pasma ceny conformal z pokryciem zmierzonym poza próbą (80/90/95% → 79,6/89,7/94,9% na 24 h), „nie spadnie poniżej X” z 95% (94,7%) i prognoza wahań (trafność 63,6%), każda z liczbą „w teście trafiało w …”. Decyzja asystenta, zgoda ogólna właściciela 15.12.2026.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| S26 | **Świeżość przewagi carry (recenzja S9, B1; 15.12.2026)**: model produkcyjny carry ma najwyższą pewność po kalibracji 3,7%, bo funding na Bybit od 2025 r. jest bliski zera (walk-forward: 2024 r. 36 sygnałów, 92% trafności, +0,19%; 2025 r. 18 sygnałów, 72%, +0,02%; ostatnie 12 miesięcy testu: 0). Strażnik typu carry dostaje kryterium świeżości: w ostatnich 365 dniach testu co najmniej 10 sygnałów, trafność ≥ 60% i wynik po kosztach > 0, inaczej `wyłączony` z powodem `brak_przewagi_w_ostatnim_roku` (API, strona, worker). Strona pokazuje status, powód i wynik według lat zamiast obietnicy, że sygnał „czeka”. Sygnał carry jest ważny do wejścia przez godzinę po decyzji (`enter_until`), obie nogi zamyka się po rozliczeniu fundingu. Przed ponownym włączeniem: trening na świeżych danych i wariant z wejściem opóźnionym o godzinę (W3). Decyzja asystenta, zgoda ogólna właściciela 15.12.2026.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| S27 | **Decyzja właściciela 15.12.2026** („co dalej po S9, jak podnieść pewność?”, „Tak, zaczynaj S10”): pewności kierunku ceny nie podnosimy bez nowej informacji (S0, S7: 28 wariantów, 4 lata). Wysokie i prawdziwe liczby dają trzy źródła: pytania, które da się przewidzieć (S10: granice dotknięcia, pasma 30 dni, funding), transakcje z mechaniczną zbieżnością (S12: kontrakty kwartalne, różnica fundingu) i carry, który sam się włącza, gdy funding wraca (S11; 15.12.2026 funding BTC na Binance ok. 10% rocznie, premia BTC marzec 2027 0,64% do wygaśnięcia za 101 dni). Kierunek tylko z przyczyną (S13). Każda liczba na stronie z pokryciem zmierzonym poza próbą; tylko darmowe dane. Kolejność S10 → S11 → S12 → S13; S10 w dwóch PR-ach: (a) świece, (b) funding z uprawnieniem konta api do `funding_rates` (zmiana uprawnień: niezależna recenzja). Decyzja asystenta w ramach decyzji właściciela. Po niezależnej recenzji S10a (`docs/recenzje/sygnaly-e19-recenzja-s10a.md`): reguła pokazywania w bieżącym koszyku wahań (σ_EWMA / mediana σ z 30 dni: < 0,75; 0,75–0,9; 0,9–1,15; 1,15–1,5; ≥ 1,5), pokrycie ≥ poziom − 1 pkt proc., każdy rok ≥ poziom − 5 pkt proc., dolna granica przedziału z bootstrapu bloków 3 miesięcy ≥ poziom − 2 pkt proc.; brak pomiaru = nie pokazujemy.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| S28 | **Kontrakty kwartalne (S12a, 15.12.2026; po niezależnej recenzji `docs/recenzje/sygnaly-e19-recenzja-s12a.md`)**: typ „kup spot, sprzedaj kontrakt kwartalny, trzymaj do wygaśnięcia” na Binance (jedyna giełda sprawdzona na historii), BTC i ETH, sygnał przy premii po kosztach (0,27%: spot 0,1% × 2, kontrakt 0,02% z limitem i 0,05% opłaty za rozliczenie) co najmniej 5% w skali roku i 14–120 dniach do wygaśnięcia: w teście na 46 kontraktach (wejścia 2021-02 – 2026-09, ceny rozliczenia oficjalne albo zastępcze z indeksu, okno rozliczenia 60 min do IX 2024 i 30 min od XII 2024) zysk w 100% z 1764 wejść (34 kontrakty; najgorszy +0,20%); próg ustalony na tych samych danych. Plan każe sprzedać spot w równych częściach w oknie rozliczenia (różnica od ceny rozliczenia ≤ 0,08%) i używać konta, w którym spot zabezpiecza kontrakt, albo depozytu ≥ 2,5× wartości z dopłatą przy stracie krótkiej nogi powyżej 100% (krótka noga traciła w trakcie do 176%, na szczytach świec 178%). Sygnał zależy od rynku (2024: premia ≥ 5% w 91% dni, 2026: w żadnym). Prawdziwe zlecenia składa wyłącznie właściciel. Decyzja asystenta, zgoda ogólna właściciela 15.12.2026 („Tak, najpierw S12”).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| S29 | **Różnica fundingu między giełdami (S12b, 15.12.2026)**: sprzedaj kontrakt wieczysty na giełdzie z wyższym fundingiem, kup na giełdzie z niższym; test Bybit − Binance, 20 par, od 2024 r., koszty 0,08% (4 strony z limitem): reguła z różnicy z 7 dni trafia w 39–52% ze średnim wynikiem bliskim zera, model LightGBM (AUC ok. 0,75) w najlepszych 10% trafia w 61% / 48% / 38% (2024 / 2025 / 2026) z wynikiem bliskim zera. Brak przewagi: typ nie trafia na stronę (S27). OKX bez publicznej historii fundingu dłuższej niż ok. 3 miesiące, więc nie w teście. Decyzja asystenta, zgoda ogólna właściciela 15.12.2026 („dalej, rób S12b”).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| S30 | **Carry, który sam wraca (S11, 15.12.2026; decyzja asystenta, zgoda ogólna właściciela 13.12.2026, „Tak, S11”)**: trening carry w workerze raz na 7 dni (po kroku carry, ponowienie po błędzie albo przy niepełnej historii co 6 h), na danych z bazy od 2023-01-01 (ingest uzupełnia funding i premię Bybit wstecz do początku świec), tą samą funkcją co polecenie w repo (`signals._impl.carry_train`); wynik i artefakt w tabeli `carry_models` (migracja 0014, wiersz niezmienny: historia treningów jest dowodem, kiedy typ się włączał), konto worker INSERT i SELECT, api SELECT (zmiana uprawnień: niezależna recenzja). Worker co godzinę i api co 10 min biorą nowszy z modeli: z pakietu albo ostatni z bazy, po kontroli (status = wynik strażnika, SHA-256 artefaktu, wersja kodu cech); zły zapis zostaje odrzucony, bieżący model działa dalej. Status: strażnik S8/S20 na wejściu w chwili decyzji, świeżość S26 przy wejściu w chwili decyzji i dla tych samych sygnałów otwartych godzinę później (recenzja S9, W3; po niezależnej recenzji S11 `docs/recenzje/sygnaly-e19-recenzja-s11.md`, B1: te same prognozy i ten sam wybór, nie osobny model), strażnik całego testu przy takim wejściu; ostatni udany trening ponad 14 dni temu albo data z przyszłości = `wyłączony` (powód `model_nieaktualny`); pierwszy trening od razu, gdy w bazie nie ma modelu. Rangi przekrojowe bez par z brakiem danych (D6); model w pakiecie wytrenowany od nowa (te same wyniki: 54 sygnały, 85%, ostatni rok 0; przy wejściu godzinę później 74%). Basis z cen Bybit zostaje w badaniu (raport S11): na żywo indeks premii, jak w treningu. Strona `/sygnaly` mówi, kiedy był ostatni trening i kiedy typ sam się włącza.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| S31 | **Kierunek tylko z przyczyną (S13, 16.12.2026; decyzja asystenta, zgoda ogólna właściciela 13.12.2026, „dalej, rób S13”)**: sprawdzone trzy darmowe źródła przyczyn: kalendarz makro (decyzje Fed z federalreserve.gov, CPI z bls.gov), odblokowania tokenów (zbiór DefiLlama bez klucza; tylko odblokowania zaplanowane z góry, rodzaj `continuous` odrzucony jako zaglądanie w przyszłość) i przepływy ETF BTC (tabela Farside odczytana w przeglądarce; serwer jej nie pobierze, inne źródła wymagają klucza). Reguły wybierane tylko na okresie przed testem (2023 r.; ETF: 2024 r.), warunek przejścia: trafność ≥ 60% i zysk po kosztach w całym teście i w każdym roku, dolna granica Wilsona ≥ 50%, dla odblokowań także powyżej częstości bazowej tego samego shortu. Żadne źródło nie przechodzi, kierunku z przyczyn na stronie nie ma. Kalendarz makro jako filtr: `config/macro_calendar.json` (UTC, ważny do 01.12.2027, poza nim fail-closed), `conformal.json` dostaje dla 24 h i 7 dni pomiar dni z publikacją w [t, t + H) w każdym koszyku wahań (recenzja S13, B1: suma koszyków przepuszczała prognozy fałszywe w koszyku, np. „niskie”, „ani razu poniżej” 90%: najgorszy rok 79,8%), API pokazuje wtedy prognozę tylko, gdy przechodzi regułę S27 w koszyku i w dni z publikacją w tym koszyku, z pokryciem i najgorszym rokiem z tego pomiaru, i podaje `macro_event`, `macro_unknown` (tylko horyzonty z filtrem), `macro_omitted`. Osobna kalibracja dni z publikacją odrzucona (nie trzyma najgorszego roku przy mniejszej liczbie przypadków). Płatne dane on-chain i ETF tylko po decyzji właściciela z kwotą. Raport `docs/praca/raport-sygnaly-s13.md`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| S32 | **Dziennik prognoz na żywo i strażnik (S14, 16.12.2026; decyzja asystenta, zgoda ogólna właściciela 13.12.2026, „dalej, rób S14”, potem badanie: „zrób, żeby AI śmigało profesjonalnie”)**: pewność z testu nie wystarcza na zawsze, więc każda prognoza z pewnością, która przeszła test, jest zapisywana przed faktem co 6 h (00, 06, 12, 18 UTC) z tych samych świec i funkcji co API, rozliczana na świecach (definicja trafienia jak w teście; brak danych dobę po terminie = pudło), a strażnik (CUSUM Page'a z przyrostami SPRT, H0: obiecane a, H1: a − 5 pkt proc., α = β = 0,05) ukrywa ją, gdy na żywo traci pewność; obserwacją jest dzień decyzji (odsetek trafionych par), bo pary są skorelowane (recenzja S14, B1); powrót wymaga dowodu 2 × silniejszego. Strażnik i wynik na żywo łączą pary, koszyki wahań i dni z publikacją; spadku o mniej niż ok. 2,5 pkt proc. nie wykrywa (świadoma granica: liczba dni). Bez odczytu stanu strażnika strona nie pokazuje prognoz z pewnością.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| S33 | **Kierunek z nowych źródeł i modeli AI (S15, 16.12.2026; prośby właściciela: „„kup / sprzedaj” … ma być wysoka pewność”, „wykorzystać topowe rozwiązania”, „zrób research … i zaimplementuj”)**: badanie literatury 2024–2026 (modele bazowe szeregów czasowych, agenci LLM, TabPFN, metodologia) i eksperyment na darmowych danych od 2019 r. nie dały sygnału kierunku spełniającego warunek ≥ 60% i zysku po kosztach przy uczciwej ocenie (sygnały bez nakładania, po dniach, z poprawką na liczbę wariantów). Strona bez zmian: „Brak sygnału” dla kierunku; wysoka pewność z produktów niezależnych od kierunku (carry, kontrakty kwartalne, pasma, funding). TabPFN 2.5+ wymaga konta i licencji (decyzja właściciela), modele bazowe testowane tylko po dacie wydania. Warunek po dniach i bez nakładania dopisany do protokołu jawnie (ostrzejszy).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| S34 | **Tryb cienia z preregistracją (S16, 16.12.2026; decyzja asystenta, zgoda ogólna właściciela 13.12.2026)**: jedyne uczciwe dźwignie dla kierunku to mała rodzina hipotez zapisana przed testem i obserwacja na żywo; dwie hipotezy (ranking momentum z literatury, kandydat short 24 h z S15), α = 0,025 na każdą, SPRT H0: 0,5, H1: 0,6; pokazanie jako sygnał tylko po potwierdzeniu SPRT, decyzji właściciela i niezależnej recenzji.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| S35 | **Nowe źródła danych dla H2 (S17, 16.12.2026; decyzja asystenta, zgoda ogólna właściciela 13.12.2026)**: H2 (model S15) uczył się na świecach Binance z wolumenem agresorów i na danych dziennych, których platforma nie zbierała, a ceny platformy to mediana OKX i Bybit od 2023 r.; dlatego S17 to sam ingest (Binance, Coinbase, Coin Metrics Community, DefiLlama, alternative.me) od 2019 r., z zapisem punktowym w czasie (pierwsza wartość i chwila jej zobaczenia niezmienne, poprawki źródła osobno), a uruchomienie H2 to osobny krok S18. Dane Coin Metrics Community: licencja CC BY-NC 4.0 (produkt darmowy, strona podaje źródło); pozostałe źródła publiczne, bez klucza. Po niezależnej recenzji (`docs/recenzje/sygnaly-e19-recenzja-s17.md`): każda zobaczona wartość dzienna w historii tylko do dopisywania (`ext_daily_values`, chwila z bazy), więc stan znany w dowolnej chwili da się odtworzyć. Reguły dla S18 (zapisać w preregistracji przed pierwszą decyzją H2): trening na wartościach bieżących `ext_daily.value` (jak eksperyment S15, który pobrał dane już poprawione), decyzja na żywo tylko z `ext_daily_values` o `seen_at` przed decyzją; historia uzupełniona wstecz ma `seen_at` = chwila wdrożenia, więc do oceny na żywo liczą się tylko decyzje po wdrożeniu; krok nowych źródeł kończy się po 06:00 (cykl ingest o pełnej godzinie + 2 min), więc chwilę decyzji H2 i cenę wejścia trzeba ustalić tak, żeby dane z godziny 05:00 były już zapisane (np. decyzja o 07:00 z wejściem po otwarciu świecy 07:00), jawnie i przed pierwszą decyzją. Luki w świecach (odrzucona świeca, brak transakcji na Coinbase) nie są uzupełniane później: cechy S18 wymagają pełnych okien, więc para z luką nie dostaje decyzji.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| S36 | **H2 w trybie cienia (S18, 16.12.2026; decyzja asystenta, zgoda ogólna właściciela 13.12.2026)**: kod produkcyjny H2 liczy cechy tym samym przepisem co eksperyment S15 (moduł `signals/_impl/h2.py`; test uruchamia oba kody na tych samych danych, a przebieg na danych S15 dał 1 855 964 porównane wartości bez różnic). Erratum 2 preregistracji przed pierwszą decyzją (wersja H2 `cien-2026-12-16c`, H1 bez zmian): decyzja z danych zamkniętych do 06:00 UTC, zapis do 06:50, wejście po otwarciu świecy 07:00 (świeca 05:00 trafia do bazy po 06:00, więc wejście 06:00 z eksperymentu nie jest wykonalne), ta sama etykieta w treningu; pełne okna świec; dane dzienne do decyzji tylko zobaczone przed 06:00, bez nich brak decyzji dnia. Model raz na miesiąc w workerze na danych z bazy (wyniki znane przed początkiem miesiąca), zapisany raz w `shadow_models` ze skrótem SHA-256; baza pilnuje godziny, progu 0,55, modelu miesiąca i cen rozliczenia ze świec Binance (migracja 0018). Przebieg kontrolny protokołu na danych S15 (po ustaleniu zasad, bez wpływu na parametry): test 2025–2026 26 z 46 dni trafionych (56,5%), wybór 2023–2024 7 z 23 (30,4%); kandydat słaby, rozstrzygnie dziennik na żywo, a szukanie mocniejszych hipotez to następny krok.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| S37 | **Fabryka kandydatów S19 (17.12.2026; prośby właściciela „NIE MA, ŻE SIĘ NIE DA”, „dalej, rób S19”; decyzja asystenta, zgoda ogólna właściciela 13.12.2026)**: dźwignie 2–4 z M31 na danych, które już mamy, zanim powstanie fabryka E21 na danych minutowych. Rodzina zapisana przed liczeniem: 13 rodzin z przyczyną ekonomiczną (ranking zwrotu, trend pary, BTC prowadzi alty, przesadny ruch, funding, premia, przewaga kupujących, wybicie, dzień tygodnia, strach i chciwość, stablecoiny, premia Coinbase, napływ na giełdy), 226 konfiguracji, w każdej rodzinie jeden zwycięzca z okna wyboru (2019–2023, embargo), w teście (2024–2026) korekta Holma na liczbę zwycięzców plus portfel P, zasada W1 (5. percentyl bootstrapu > 0) i dodatni wynik w każdym roku. Okno testu nie jest dziewicze (S7, S15, przebieg H1 16.12.2026); preregistracja to ujawnia, a ostatecznym testem jest tryb cienia. Kandydat, który przejdzie, trafia do trybu cienia osobną preregistracją; sygnałem E19 staje się dopiero na żywo przy pewności ≥ 60% i wyniku > 0.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| S38 | **H3 w trybie cienia (S20, 17.12.2026; właściciel: „Tak, zaczynaj S20”; decyzja asystenta, zgoda ogólna właściciela 13.12.2026)**: najbliższy kandydat fabryki S19 (F11) nie przeszedł korekty na liczbę prób (Holm 0,68), więc historia przewagi nie dowodzi. Tryb cienia to nowy, niezależny test na danych z przyszłości, a kosztuje tylko kod. Parametry dokładnie jak zwycięzca S19 (30 dni, kwintyl z 365 dni, dzień D − 2, long BTC i ETH, wejście 01:00, 168 h, koszt 0,30%, bez nakładania); na żywo dane dzienne zobaczone przed decyzją i `void` przy brakujących świecach (surowiej niż S19). Rodzina S16 rośnie do 3. Przy ok. 13 decyzjach rocznie rozstrzygnięcie zajmie wiele lat; strona pokazuje tylko wynik obserwacji, a sygnał wymaga potwierdzenia, wyniku > 0, decyzji właściciela i niezależnej recenzji.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| S39 | **Opcje jako nowa rodzina (S21, 17.12.2026; właściciel: „dalej, rób S21”; decyzja asystenta, zgoda ogólna właściciela 13.12.2026)**: kierunek z darmowych danych nie ma przewagi (S0, S7, S15, S19), a premia kontraktów kwartalnych jest dziś za niska na sygnał S12a (pomiar 17.12.2026: Binance, OKX, Deribit ok. 2,5–4% rocznie przed kosztami). Premia za zmienność w opcjach to rodzina z przyczyną ekonomiczną (kupujący płacą za ochronę przed krachem), której S0–S20 nie sprawdzały i której nie obejmują dźwignie M31 ani dane E20; prawdziwe kwotowania są za darmo (Tardis, 1. dzień miesiąca) i ceny rozliczenia też (Deribit). 6 hipotez bez wyboru na danych, test na całym oknie 2019-04 – 2026-11 z Holmem; surowe dane Tardis poza repozytorium (licencja dostawcy). Wynik nie zmienia strony; kandydat, który przejdzie, idzie do trybu cienia osobną preregistracją.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| S40 | **S21 wersja 2: opcje tygodniowe z transakcji Deribit (17.12.2026; decyzja asystenta, zgoda ogólna właściciela 13.12.2026)**: darmowy dostęp Tardis zablokował pobieranie po 3 plikach (HTTP 429, limit transferu, ok. 30 dni), więc wersja 1 nie może się wykonać i zostaje w rodzinie jako niewykonana (brak danych, bez wyniku). Darmowe API historyczne Deribit daje prawdziwe transakcje opcji od 2024-11-21; przy terminie miesięcznym byłoby ok. 24 obserwacji (< 30), dlatego sprzedaż tygodniowa: piątek 08:00–09:00 UTC, pierwsza transakcja „po bidzie” na put z                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | Δ + δ | ≤ 0,05, ok. 106 tygodni. Poprawka zapisana w `docs/praca/preregistracja-s21.md` (sekcja „Wersja 2”) przed pobraniem danych i kodem; reszta reguł (koszty, Holm m = 6, W1, trafność ≥ 60%) bez zmian, lata 2025 i 2026 > 0. |
| S19 | Powiadomienia: treść z silnika sygnałów (bez modelu językowego; Narrator nie opisuje sygnału, bo limit LLM jest prawie wyczerpany, a plan jest już tekstem z liczbami z Ledgera); wysyłka najwyżej raz; Telegram tylko z sekretem właściciela. S6 „papierowe wykonanie”: każdy sygnał jest wykonany na papierze przez Ledger (zlecenie z limitem w strefie, stop, cel, koszty); bot na testnecie i na żywo zostaje w E14 i uruchamia go wyłącznie właściciel.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |

## E0. Konta, narzędzia i środowisko lokalne

Etap kończy się, gdy wszystkie konta istnieją z 2FA, klucze są w menedżerze haseł, a skrypt `doctor` potwierdza gotowość komputera.

**Stan na 22.11.2026: E0 zakończony, G0 zaliczona.** Dowody: `scripts/doctor.sh` 36/36 PASS (narzędzia, `.env.local` 600 i ignorowany przez git, Anthropic/Gemini/OpenRouter odpowiadają, CoinGecko + OKX/Bybit/Coinbase/Kraken zwracają dane z Polski, Oracle: region eu-amsterdam-1, CLI działa jako użytkownik IAM `terraform` z polityką ograniczoną do compartmentu `goatcash`); przegląd 15 kont (2FA + wpis w Bitwardenie) potwierdzony; zdublowane `uv` usunięte; Oracle Pay As You Go potwierdzone e-mailem 22.11.2026, alarm budżetu 1 USD (alarm, nie twarda blokada). Komputer roboczy to Mac zarządzany przez pracodawcę (decyzja właściciela projektu); połączenie Sentry z Claude jest na prywatnym koncie, do przepięcia w E3/E6.

| Pole       | Treść                                                                                                           |
| ---------- | --------------------------------------------------------------------------------------------------------------- |
| Cel        | Przygotować wszystkie konta i narzędzia, żeby późniejsze etapy nie zatrzymywały się na rejestracjach i limitach |
| Zależności | Brak                                                                                                            |
| Czas       | 2–4 dni                                                                                                         |
| Koszty     | Domena 10–20 USD; reszta 0                                                                                      |
| Rezultat   | Lista kont w menedżerze haseł, działające narzędzia lokalne, skrypt `doctor`                                    |
| Bramka G0  | Wszystkie testy z tabeli poniżej zielone                                                                        |

### Zakres prac

1. Osobny adres e-mail projektu; menedżer haseł (Bitwarden, plan darmowy) z sejfem projektu.
2. GitHub: konto z 2FA (passkey lub klucz sprzętowy); repo projektu na koncie prywatnym: `MiloszPiekarski/crypto_inteligence_app` (decyzja z 21.11.2026, zamiast organizacji i nazwy `platform`).
3. Oracle Cloud: rejestracja, **region domowy w UE** (Frankfurt lub Amsterdam), przejście na Pay As You Go, alarm budżetu 1 USD, użytkownik IAM do Terraform (bez używania konta root).
4. Cloudflare: konto, zakup domeny w Cloudflare Registrar, włączenie R2. Nazwa produktu: **GoatCash**; domena `goatcash.app` kupiona 21.11.2026 na 1 rok z auto-renew (wygasa 21.11.2027), zweryfikowana w rejestrze .app. Nazwę sprawdzono w TMview: brak znaków w klasach 9, 36, 42.
5. Dostawcy AI: Anthropic Console (klucz, limit wydatków 10 USD), Google AI Studio (klucz Gemini), OpenRouter (zapas, limit 5 USD).
6. Dane: klucz CoinGecko Demo.
7. Monitoring i komunikacja: Grafana Cloud, Sentry, Better Stack, Resend, bot Telegram (BotFather).
8. Komputer: Docker (Docker Desktop lub OrbStack; na Windows WSL2), git, gh, uv, Python 3.12, Node 24 LTS, pnpm, Terraform, Ansible, sops, age, pre-commit, VS Code, Claude Code.
9. Skrypt `scripts/doctor.sh` sprawdzający wersje narzędzi i dostęp do usług.

### Konfiguracja, architektura, przepływ danych

Klucze nie trafiają jeszcze nigdzie poza menedżer haseł i lokalny plik `.env.local`. W E1 zostaną zaszyfrowane SOPS. Integracje na tym etapie to wyłącznie testy połączenia.

### Testy

| Co sprawdzamy       | Jak                                                                      | Narzędzie       | Wynik poprawny                               | Przy niepowodzeniu                                     |
| ------------------- | ------------------------------------------------------------------------ | --------------- | -------------------------------------------- | ------------------------------------------------------ |
| Wersje narzędzi     | `scripts/doctor.sh`                                                      | bash            | Wszystkie wersje ≥ minimalnych               | Doinstalować, powtórzyć                                |
| Klucze AI           | Jedno minimalne zapytanie do każdego dostawcy                            | curl w skrypcie | HTTP 200 i odpowiedź modelu                  | Sprawdź limity i region konta                          |
| CoinGecko i giełdy  | Zapytanie o cenę BTC z CoinGecko i świece z OKX, Bybit, Coinbase, Kraken | curl            | 4 giełdy + CoinGecko zwracają dane           | Zanotować blokadę regionu; wybrać inną giełdę przed E4 |
| Oracle              | `oci iam region list` z kluczem użytkownika IAM                          | OCI CLI         | Lista regionów; region domowy w UE           | Poprawić klucz lub polityki IAM                        |
| Bezpieczeństwo kont | Przegląd listy kont                                                      | ręcznie         | Każde konto ma 2FA i wpis w menedżerze haseł | Uzupełnić przed G0                                     |

### Stan realizacji E0 (✅ zrobione z dowodem · ⚠️ brak dowodu w repo, do potwierdzenia)

| Punkt                                                   | Stan | Dowód                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------------------------------------- | ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1. E-mail projektu, Bitwarden                           | ✅   | przegląd ręczny 15 kont, `docs/gates/G0.md`                                                                                                                                                                                                                                                                                                                                      |
| 2. GitHub z 2FA, repo                                   | ✅   | przegląd ręczny; repo `MiloszPiekarski/crypto_inteligence_app` istnieje                                                                                                                                                                                                                                                                                                          |
| 3. Oracle: region UE, PAYG, alarm 1 USD, użytkownik IAM | ✅   | `doctor.sh`: region eu-amsterdam-1, CLI jako IAM `terraform`; PAYG i budżet `alarm-1usd`: `G0.md` (Uwagi)                                                                                                                                                                                                                                                                        |
| 4. Cloudflare, domena `goatcash.app`                    | ✅   | domena: opis w punkcie 4 i TMview; R2: dowód z E3 (kopie pgBackRest w R2, `restore-test` 45502801764: 50/50 tabel z R2; tokeny R2 HTTP 200, `docs/gates/G3.md`)                                                                                                                                                                                                                  |
| 5. Anthropic, Gemini, OpenRouter                        | ✅   | `doctor.sh`: HTTP 200 i odpowiedź modelu; limit OpenRouter 5 USD sprawdzany automatycznie; limit Anthropic 10 USD ustawiony ręcznie w konsoli (bez automatu)                                                                                                                                                                                                                     |
| 6. CoinGecko Demo                                       | ✅   | `doctor.sh`: cena BTC                                                                                                                                                                                                                                                                                                                                                            |
| 7. Grafana, Sentry, Better Stack, Resend, Telegram      | ✅   | dowód z E3: Grafana i bot Telegram (`alert-drill` 45494553367, alert doręczony e-mailem i na Telegram), Better Stack (testowy alert 26.11.2026); Sentry na koncie prywatnym (przepięcie: ⏸ produkt); Resend: od 08.12.2026 w ścieżce pracy (poczta logowania e-mailem, klucz tylko do wysyłki w SOPS, ADR-0008 i ADR-0004 „Zmiany”); sprawdzenie dostarczalności w E13 (produkt) |
| 8. Narzędzia na komputerze                              | ✅   | `doctor.sh` 36/36 PASS (macOS, 22.11.2026)                                                                                                                                                                                                                                                                                                                                       |
| 9. `scripts/doctor.sh`                                  | ✅   | plik w repo; uruchamiany przez `make gate G=0`                                                                                                                                                                                                                                                                                                                                   |

Bramka **G0: zaliczona** · dowód: `docs/gates/G0.md`, `docs/gates/G0.passed.json` (dowód lokalny, patrz zakładka Testy, sekcja 3).

## E1. Repozytorium, standardy, CI i sekrety

Etap kończy się, gdy pusty monorepo przechodzi pełne CI, a próba wypchnięcia fałszywego sekretu jest blokowana na trzech poziomach.

| Pole       | Treść                                                                                                     |
| ---------- | --------------------------------------------------------------------------------------------------------- |
| Cel        | Zbudować "fabrykę": standard kodu, testy i kontrolę bezpieczeństwa, zanim powstanie pierwsza linia logiki |
| Zależności | G0                                                                                                        |
| Czas       | 4–6 dni                                                                                                   |
| Koszty     | 0                                                                                                         |
| Rezultat   | Publiczne repo z szablonem monorepo, CI, ochroną gałęzi, SOPS, ADR-001                                    |
| Bramka G1  | CI zielone na `main`; test wycieku sekretu zablokowany; ADR-001 zatwierdzony                              |

### Zakres prac

1. Repo publiczne `crypto_inteligence_app` ze strukturą z sekcji 8 zakładki Fundamenty (katalog główny pakietu Python nadal `platform/`); README, LICENSE, SECURITY.md (sposób zgłaszania podatności), CONTRIBUTING.md.
2. Python: `uv` workspace, `ruff` (lint + format), `pyright` w trybie strict dla nowych modułów, `pytest`, `pytest-cov`, `hypothesis`, `import-linter`.
3. TypeScript: `pnpm` workspace, Next.js szkielet, Biome (lint + format), Vitest, `tsc --noEmit`.
4. `pre-commit`: ruff, biome, gitleaks, kontrola dużych plików, `check-yaml`, zakaz commitów na `main`.
5. SOPS + age: `infra/secrets/.sops.yaml`, klucze age dla `local`, `staging`, `production`; prywatne w menedżerze haseł.
6. GitHub: ochrona `main` (PR, wymagane checki, podpisane commity, liniowa historia), Secret Scanning + Push Protection, Dependabot, CodeQL, szablony PR i issue, etykiety etapów (`E0`…`E17`).
7. Workflow CI (`ci.yml`): lint → typy → testy jednostkowe → gitleaks → build obrazów → skan Trivy → raport pokrycia.
8. Makefile z komendami `make dev`, `make test`, `make lint`, `make gate G=<nr>`.
9. `docs/adr/` z szablonem; ADR-001: wybór stosu (treść = sekcja 1 Fundamentów).
10. Wybór licencji (rekomendacja AGPL-3.0).

### Architektura i integracje

CI działa na GitHub Actions (darmowe dla repo publicznych). Obrazy budowane dla `linux/arm64` (Oracle A1) i `linux/amd64` (executor na mikro-VM AMD, CI). Rejestr obrazów: GHCR. Skrypt `make gate` uruchamia testy przypisane do bramki i zapisuje wynik jako artefakt.

### Testy

| Co sprawdzamy          | Jak                                                          | Narzędzie                 | Wynik poprawny                          | Przy niepowodzeniu                             |
| ---------------------- | ------------------------------------------------------------ | ------------------------- | --------------------------------------- | ---------------------------------------------- |
| Pipeline CI            | PR z trywialną zmianą                                        | GitHub Actions            | Wszystkie joby zielone w < 10 min       | Naprawić konfigurację przed jakimkolwiek kodem |
| Ochrona przed sekretem | Commit z fałszywym kluczem w formacie AWS                    | gitleaks, push protection | Zablokowane lokalnie, przy pushu i w CI | Poprawić reguły, powtórzyć                     |
| Odszyfrowanie SOPS     | `sops -d` kluczem `local`; próba kluczem z innego środowiska | sops                      | Działa tylko właściwy klucz             | Poprawić `.sops.yaml`                          |
| Ochrona gałęzi         | Próba bezpośredniego pushu na `main`                         | git                       | Odrzucony                               | Poprawić ustawienia repo                       |
| Granice modułów        | Celowy import zabroniony                                     | import-linter             | CI czerwone                             | Poprawić kontrakty import-linter               |
| Obrazy                 | Build obu architektur + skan                                 | Docker Buildx, Trivy      | 0 podatności krytycznych                | Zmienić obraz bazowy lub wersje                |

### Stan realizacji E1 (✅ zrobione z dowodem)

| Punkt                                                                                                | Stan | Dowód                                                                                                                               |
| ---------------------------------------------------------------------------------------------------- | ---- | ----------------------------------------------------------------------------------------------------------------------------------- |
| 1. Repo publiczne, struktura, README, LICENSE, SECURITY.md, CONTRIBUTING.md                          | ✅   | commit `c7e95c1` na `main`; pakiet `goatcash` zamiast `platform` (ADR-0001)                                                         |
| 2. Python: uv, ruff, pyright strict, pytest, pytest-cov, hypothesis, import-linter                   | ✅   | `pyproject.toml`; joby CI 1–3; sondy import-linter w `make gate G=1`                                                                |
| 3. TypeScript: pnpm, Next.js, Biome, Vitest, tsc                                                     | ✅   | `apps/web`, `biome.json`; CI 1–3 (`next build`, Vitest, `tsc --noEmit`)                                                             |
| 4. pre-commit: ruff, biome, gitleaks, duże pliki, check-yaml, zakaz commitów na `main`               | ✅   | `.pre-commit-config.yaml`; test A w `docs/gates/G1.md` (commit z fałszywym kluczem odrzucony lokalnie)                              |
| 5. SOPS + age, klucze local/staging/production                                                       | ✅   | `infra/secrets/.sops.yaml`; sondy SOPS w `make gate G=1` (17/17 u właściciela)                                                      |
| 6. GitHub: ochrona `main`, Secret Scanning + Push Protection, Dependabot, CodeQL, szablony, etykiety | ✅   | krok D sprawdzony przez API; testy A (`GH013`) i B (push na `main` odrzucony) w `G1.md`; etykiety E0–E18 (E18 istnieje w roadmapie) |
| 7. Workflow CI `ci.yml`                                                                              | ✅   | przebieg 45027155138 na `main`: wszystkie joby zielone w 3 min                                                                      |
| 8. Makefile: `make dev`, `make test`, `make lint`, `make gate G=<nr>`                                | ✅   | `Makefile` (także `make audit`, `make tools`)                                                                                       |
| 9. `docs/adr/` + ADR-001                                                                             | ✅   | `docs/adr/0001-wybor-stosu.md`, zatwierdzony scaleniem PR #1                                                                        |
| 10. Licencja                                                                                         | ✅   | AGPL-3.0 (`LICENSE`)                                                                                                                |

Bramka **G1: zaliczona** · dowód: `docs/gates/G1.md`, `docs/gates/G1.passed.json` (przebieg 45027155138, sprawdzany przez `gate-guard`).

**Stan na 22.11.2026: E1 zakończony, G1 zaliczona.** Dowody (szczegóły w `docs/gates/G1.md` w repo): PR #1 scalony (squash, commit `c7e95c1`), co zatwierdza ADR-001; CI na `main` zielone, przebieg 45027155138 (3 min), w tym bramka `make gate G=1` na Linuksie i macOS arm64 (bash 3.2, narzędzia systemowe jak u właściciela); `make gate G=1` u właściciela na `main`: 17 PASS, 0 FAIL, 0 SKIP; sekret zablokowany na 3 poziomach (pre-commit/gitleaks, GitHub Push Protection `GH013`, gitleaks w CI); bezpośredni push na `main` odrzucony; PR z zakazanym importem dał czerwone CI; obrazy platform i executor (arm64 + amd64, Trivy 0 krytycznych) w GHCR. **Jawne rozszerzenia ponad zakres E1** (zapisane w `G1.md`): statyczna kontrola `make audit` (shellcheck, hadolint, actionlint, zizmor), akcje przypięte do SHA, bramka w CI także na macOS, `scripts/sops_check.py` (pliki `*.enc.yaml` muszą być wynikiem `sops -e`), zasady przeglądu w `CONTRIBUTING.md`. Bramki zapisane jako `gates/G<nr>.yaml` zgodnie z zakładką Testy. Do zrobienia przed E2: `gate-guard` i `docs/gates/G1.passed.json` (zakładka Testy, sekcja 8).

## E2. Architektura szczegółowa, model danych i kontrakty

**Status:** ✅ zakończony 23.11.2026, G2 zaliczona (`docs/gates/G2.passed.json`, przebieg 45144539739; raport `docs/gates/G2.md`)

Etap kończy się, gdy model danych, kontrakty API i zdarzeń oraz wymagania niefunkcjonalne są zapisane jako pliki w repo i przechodzą automatyczną walidację. Od tego momentu kod musi być z nimi zgodny.

| Pole       | Treść                                                                                                                                           |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Rozstrzygnąć strukturę danych i interfejsy, zanim zaczniemy je implementować, żeby późniejsze etapy nie zmieniały fundamentów                   |
| Zależności | G1                                                                                                                                              |
| Czas       | 1,5–2 tygodnie                                                                                                                                  |
| Koszty     | 0                                                                                                                                               |
| Rezultat   | ADR-002…006, schemat bazy (migracja Alembic 0001), OpenAPI szkic, JSON Schema zdarzeń, kontrakt `Evidence` v1, wymagania F i NF, model zagrożeń |
| Bramka G2  | Migracja 0001 działa na czystej bazie; schematy przechodzą walidację; wymagania mają identyfikatory i mierzalne kryteria                        |

### Model danych (grupy tabel)

| Grupa         | Tabele                                                                                                                                                                 | Uwagi                                                                                                      |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Rynek         | `assets`, `instruments`, `candles` (hypertable), `candles_ref` (cena referencyjna = mediana giełd), `trades_agg_1m`, `funding_rates`, `open_interest`, `orderbook_top` | Klucz czasowy + `instrument_id`; kolumny `source` i `ingested_at`                                          |
| Jakość danych | `dq_events`, `dq_status`                                                                                                                                               | Każda anomalia danych z typem i decyzją (odrzucono, oznaczono)                                             |
| Cechy         | `feature_sets` (wersje), `feature_values` (hypertable)                                                                                                                 | Wartości zawsze z `as_of` i `data_cutoff`                                                                  |
| Analiza       | `agents`, `evidence`, `assessments`, `narratives`                                                                                                                      | `evidence` przechowuje `p_up`, kwantyle, `facts` (JSONB), `invalidation`, `status`, wersje agenta i modelu |
| Rozliczanie   | `forecast_outcomes`, `agent_metrics_daily`, `fusion_weights`                                                                                                           | Wyniki prognoz i metryki per agent, reżim, horyzont                                                        |
| Teksty        | `news_items`, `news_events`, `embeddings` (pgvector)                                                                                                                   | Deduplikacja po hashu treści                                                                               |
| Użytkownicy   | tabele Better Auth (`user`, `session`, `account`, `verification`), `profiles`, `roles`, `watchlists`                                                                   | Role: `user`, `pro_tester`, `admin`                                                                        |
| Alerty        | `alert_rules`, `alert_events`, `notification_channels`, `deliveries`                                                                                                   | Idempotencja dostarczeń                                                                                    |
| Backtesty     | `strategies`, `backtests`, `backtest_results`                                                                                                                          | Wynik zawiera hash danych i wersję kodu                                                                    |
| Bot           | `exchange_connections`, `bot_configs`, `order_intents`, `orders`, `fills`, `positions`, `bot_events`, `kill_switches`                                                  | Osobny schemat `bot`; dostęp tylko executora i API z ograniczonymi uprawnieniami                           |
| Audyt         | `audit_log`                                                                                                                                                            | Zapisy wyłącznie do dopisywania (append-only)                                                              |

### Kontrakty

- **API:** OpenAPI 3.1 generowane z FastAPI; klient TypeScript generowany automatycznie do `packages/contracts`. Wersjonowanie `/v1`.
- **Zdarzenia (Valkey Streams):** `candle.closed`, `features.ready`, `evidence.published`, `assessment.updated`, `narrative.ready`, `alert.triggered`, `order_intent.created`, `order.updated`. Każde ma JSON Schema z polem `schema_version`.
- **`Evidence` v1:** pola z planu ogólnego (agent, wersje, aktyw, `as_of`, horyzont, `p_up`, kwantyle, `regime_view`, `facts`, `invalidation`, `status`).

### Wymagania niefunkcjonalne (wyciąg)

| ID    | Wymaganie                                                          | Mierzenie                      |
| ----- | ------------------------------------------------------------------ | ------------------------------ |
| NF-01 | Świeżość analizy 1 h: ≤ 3 min po zamknięciu świecy dla 95% aktywów | Metryka `analysis_lag_seconds` |
| NF-02 | API: p95 ≤ 300 ms dla odczytów z cache, ≤ 1 s bez cache            | k6, Grafana                    |
| NF-03 | Dostępność: 99,5% w becie, 99,9% po GA                             | Better Stack                   |
| NF-04 | Kopie: RPO 24 h w budowie, 1 h po GA; RTO 4 h                      | Ćwiczenie odtworzenia w E15    |
| NF-05 | Bezpieczeństwo: zgodność z OWASP ASVS poziom 2 dla API i frontu    | Lista kontrolna w E15          |
| NF-06 | Dostępność UI: WCAG 2.2 AA                                         | axe w Playwright               |
| NF-07 | Bot: od decyzji do zlecenia ≤ 5 s; uzgadnianie stanu co 15 s       | Metryki executora              |

### Pozostałe dokumenty etapu

1. ADR-002 model danych, ADR-003 magistrala zdarzeń (Valkey Streams), ADR-004 uwierzytelnianie, ADR-005 bramka LLM, ADR-006 izolacja executora.
2. Lista wymagań funkcjonalnych z ID (F-xx) przypisanych do etapów.
3. Model zagrożeń STRIDE dla API, executora i panelu administratora.
4. Diagram C4 (kontekst, kontenery) w `docs/`.

### Testy

| Co sprawdzamy       | Jak                                                                                      | Narzędzie               | Wynik poprawny                                 | Przy niepowodzeniu    |
| ------------------- | ---------------------------------------------------------------------------------------- | ----------------------- | ---------------------------------------------- | --------------------- |
| Migracja            | `alembic upgrade head` i `downgrade base` na czystym Postgresie z Timescale w kontenerze | pytest + testcontainers | Obie operacje bez błędów; hypertable utworzone | Poprawić migrację     |
| Schematy zdarzeń    | Walidacja przykładowych komunikatów poprawnych i błędnych                                | jsonschema w pytest     | Poprawne przechodzą, błędne są odrzucane       | Poprawić schematy     |
| OpenAPI             | Lint specyfikacji                                                                        | Spectral                | 0 błędów                                       | Poprawić specyfikację |
| Kompletność wymagań | Skrypt sprawdzający, że każde F-xx ma etap i kryterium                                   | Python                  | 100% wymagań przypisanych                      | Uzupełnić             |

### Stan realizacji E2 (✅ zrobione z dowodem)

| Punkt                                                  | Stan | Dowód                                                                                                     |
| ------------------------------------------------------ | ---- | --------------------------------------------------------------------------------------------------------- |
| 1. ADR-002…006                                         | ✅   | `docs/adr/0002`…`0006`, zatwierdzone scaleniem PR #24; zmiana ADR-0004 (drift Better Auth w E6/G6) PR #27 |
| 2. Schemat bazy (migracja Alembic 0001)                | ✅   | `goatcash.migrations` (0001, 0002 `regime_view`), PR #30 i #34; test `migration` w G2 (29 testów)         |
| 3. JSON Schema zdarzeń (8, z `schema_version`)         | ✅   | `packages/contracts/events/`, PR #32; test `event-schemas` w G2                                           |
| 4. Kontrakt `Evidence` v1                              | ✅   | `packages/contracts/evidence/`, PR #34; test `evidence-v1` w G2                                           |
| 5. Szkic OpenAPI 3.1 (`/v1`) i klient TS               | ✅   | `packages/contracts/openapi/openapi.json`, `goatcash.http_api`, PR #36; Spectral 0 błędów w G2            |
| 6. Wymagania F-xx i NF-xx z etapem i kryterium         | ✅   | `docs/wymagania.yaml` (36 F, 7 NF), PR #40; progi zaakceptowane PR #64 i #68; `make requirements-check`   |
| 7. Model zagrożeń STRIDE (API, executor, panel admina) | ✅   | `docs/architektura/stride.md`, PR #43                                                                     |
| 8. Diagram C4 (kontekst, kontenery)                    | ✅   | `docs/architektura/c4.md` (Mermaid), PR #44; renderowanie na GitHubie potwierdzone przez właściciela      |

Bramka **G2: zaliczona** · dowód: `docs/gates/G2.md`, `docs/gates/G2.passed.json` (przebieg 45144539739, sprawdzany przez `gate-guard`). **Jawne odstępstwa i rozszerzenia** (zapisane w `G2.md`): test migracji w CI tylko na ubuntu (runnery macOS bez Dockera); sprawdzenie rozjazdu schematu Better Auth w E6/G6; `gate-guard` przez `pull_request_target` (PR #46, #48). Do uwzględnienia w E3: obraz platformy bez `alembic.ini` (migracje nie ruszą z obrazu).

## E3. Infrastruktura bazowa

**Status:** ✅ zrobione, bramka G3 zaliczona 25.11.2026 (plan PR-ów i decyzje: `docs/stan-pracy.md`, ADR-0007; raport `docs/gates/G3.md`)

Etap kończy się, gdy środowisko `staging` na Oracle powstaje od zera jedną komendą, ma kopie zapasowe, które faktycznie da się odtworzyć, i wysyła metryki do Grafany.

| Pole       | Treść                                                                                                                                   |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Mieć działającą, odtwarzalną i monitorowaną platformę uruchomieniową dla wszystkich kolejnych etapów                                    |
| Zależności | G2                                                                                                                                      |
| Czas       | 1,5–2 tygodnie                                                                                                                          |
| Koszty     | 0 (Oracle Always Free, Cloudflare Free, Grafana Cloud Free)                                                                             |
| Rezultat   | Terraform + Ansible + Docker Compose; VM A1 i mikro-VM; Postgres/Timescale, Valkey, Caddy, OTel; kopie na R2; DNS i TLS; wdrożenie z CI |
| Bramka G3  | Odtworzenie środowiska od zera < 30 min; test odtworzenia kopii udany; alerty działają                                                  |

### Zakres prac

1. **Terraform (Oracle):** VCN, podsieć publiczna i prywatna, Security Lists (tylko 443 z adresów Cloudflare, 22 z Twojego IP lub przez Tailscale), VM A1 2 OCPU / 12 GB, wolumen 150 GB, mikro-VM AMD z zarezerwowanym IP, OCI Vault (klucz główny dla executora).
2. **Terraform (Cloudflare):** strefa DNS, rekordy `api.` i `app.`, proxy, reguły WAF, limit zapytań, bucket R2, token API o minimalnych uprawnieniach.
3. **Ansible:** użytkownik bez roota, SSH tylko kluczem, fail2ban, automatyczne aktualizacje bezpieczeństwa, Docker, zapora `ufw`, Tailscale do dostępu administracyjnego, swap, limity journald.
4. **Docker Compose `staging`:** `postgres` (obraz TimescaleDB, PG 17, z pgvector), `valkey` (AOF włączony), `caddy` (TLS przez Cloudflare Origin CA), `otel-collector`, `node-exporter`, `postgres-exporter`.
5. **Kopie:** `pgBackRest` – pełna kopia tygodniowo, przyrostowa codziennie, WAL ciągły do R2; szyfrowanie kopii; retencja 30 dni.
6. **Obserwowalność:** OTel → Grafana Cloud (metryki, logi, śledzenie); pulpity: serwer, Postgres, Valkey; alerty (dysk > 80%, brak kopii > 26 h, CPU > 90% przez 15 min) na e-mail i Telegram. Better Stack sprawdza `/health` co minutę.
7. **Wdrożenie:** workflow `deploy-staging.yml`: po zielonym CI na `main` buduje obrazy, wysyła do GHCR, przez SSH (Tailscale) wykonuje `docker compose pull && up -d`, uruchamia migracje i test dymny.
8. **Runbook** `docs/runbooks/` dla: odtworzenia z kopii, rotacji sekretów, wymiany serwera.

### Przepływ danych i integracje

Internet → Cloudflare (WAF, cache) → Caddy na VM → kontenery aplikacji. Baza i Valkey nasłuchują tylko w sieci Dockera. Kopie WAL i pełne trafiają z VM do R2. Telemetria trafia z kolektora OTel do Grafana Cloud. Executor na mikro-VM łączy się z bazą przez Tailscale, nie przez internet.

### Testy

| Co sprawdzamy        | Jak                                                                                | Narzędzie                        | Wynik poprawny                                         | Przy niepowodzeniu                           |
| -------------------- | ---------------------------------------------------------------------------------- | -------------------------------- | ------------------------------------------------------ | -------------------------------------------- |
| Odtwarzalność        | Zniszczenie i odtworzenie staging od zera                                          | terraform destroy/apply, ansible | Działające środowisko w < 30 min, bez ręcznych kroków  | Uzupełnić IaC o brakujący krok               |
| Kopia i odtworzenie  | Zapis danych testowych, kopia, odtworzenie na nowej VM, porównanie sum kontrolnych | pgBackRest, skrypt               | Dane identyczne; odtworzenie do punktu w czasie działa | Etap nie jest ukończony do skutku            |
| Bezpieczeństwo sieci | Skan portów z zewnątrz; próba połączenia z bazą z internetu                        | nmap                             | Otwarty tylko 443 przez Cloudflare                     | Poprawić Security Lists i ufw                |
| Konfiguracja serwera | Audyt hardeningu                                                                   | Lynis                            | Brak ostrzeżeń krytycznych                             | Poprawić role Ansible                        |
| Alerty               | Sztuczne zapełnienie dysku, zatrzymanie kontenera                                  | ręcznie                          | Powiadomienie w < 5 min                                | Poprawić reguły alertów                      |
| Wdrożenie            | Commit na `main`                                                                   | GitHub Actions                   | Nowa wersja na staging; test dymny zielony             | Automatyczny rollback do poprzedniego obrazu |

### Stan realizacji E3 (✅ zrobione z dowodem)

| Punkt                                                                                               | Stan | Dowód                                                                                                                                                                                                                                                                                                                                       |
| --------------------------------------------------------------------------------------------------- | ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1. Terraform Oracle (sieć, A1 2/12, mikro-VM, wolumen, Vault)                                       | ✅   | `infra/terraform/oci`, `oci-trwale`, PR #86, #90; utworzone przez właściciela; wolumen 100 GB zamiast 150 GB (D2, ADR-0007)                                                                                                                                                                                                                 |
| 2. Terraform Cloudflare (DNS, proxy, WAF, limit, R2, Origin CA)                                     | ✅   | `infra/terraform/cloudflare`, PR #90, #92; `external-scan`: 443 tylko przez Cloudflare                                                                                                                                                                                                                                                      |
| 3. Ansible (użytkownik, SSH kluczem, fail2ban, ufw, Docker, Tailscale, swap, journald)              | ✅   | `infra/ansible`, PR #90, #94, #96, #113, #114, #117; `make ansible-test` w G3; `external-scan` 45733147740 po odbudowie: 0 otwartych portów, Lynis 0 warnings na obu serwerach                                                                                                                                                              |
| 4. Docker Compose staging (Postgres 17 + Timescale + pgvector, Valkey AOF, Caddy, OTel, eksportery) | ✅   | `infra/compose/staging`, PR #90; `make compose-staging-test` w G3                                                                                                                                                                                                                                                                           |
| 5. Kopie pgBackRest (pełna, przyrostowa, WAL do R2, szyfrowanie, 30 dni)                            | ✅   | timery systemd (metryka kopii przyrostowej 25.11.2026 02:30 UTC), `backup-now.yml` (PR #98); `restore-test` 45502801764: 50/50 tabel, PITR; retencja 30 dni: konfiguracja, metryka najstarszej kopii i alert > 39 dni (#119); **⏳ samo usunięcie kopii starszej niż 30 dni możliwe najwcześniej ok. 25.12.2026, wtedy sprawdzamy metrykę** |
| 6. Obserwowalność (OTel → Grafana Cloud, pulpity, alerty e-mail i Telegram, Better Stack)           | ✅   | `infra/terraform/observability`, PR #90, #96, #119; metryki i alerty: `alert-drill` 45494553367 (138 s); logi: #115, Loki 5643 linie w 30 min; ślady: #121, Tempo 26.11.2026: 50 śladów `goatcash-api` w 30 min; Better Stack: testowy alert z konsoli dotarł e-mailem (26.11.2026)                                                         |
| 7. Wdrożenie `deploy-staging.yml` (cosign, migracje, test dymny, rollback)                          | ✅   | PR #90, #105; `deploy` 45489734491; rollback i odtworzenie pustej bazy w `make compose-staging-test`                                                                                                                                                                                                                                        |
| 8. Runbooki (odtworzenie z kopii, rotacja sekretów, wymiana serwera)                                | ✅   | `docs/runbooks/`; wymiana serwera sprawdzona w praktyce: `scripts/g3_rebuild.sh`, 1388 s                                                                                                                                                                                                                                                    |

Bramka **G3: zaliczona** · dowód: `docs/gates/G3.md`, `docs/gates/G3.passed.json` (typ mixed: CI 45489734328 i przebiegi deploy, restore-test, external-scan, alert-drill oraz raport lokalny `docs/gates/G3/rebuild-20261125T105824Z.log`, sprawdzane przez `gate-guard`). **Jawne odstępstwa** (zapisane w `G3.md` i ADR-0007 pkt 6): wolumen 100 GB; Better Stack co 3 min (co minutę Grafana Synthetic Monitoring); ćwiczenie alertów workflow zamiast ręcznie; Molecule zastąpione `make ansible-test` (#113); duży PR zamiast PR 7–18; test kopii w CI na `posix` zamiast MinIO; ACL Tailscale w konsoli z kopią w repo; polityka IAM executora przeniesiona do E14b; pakiety apt bez przypięcia (klucze repozytoriów przypięte odciskiem). **Rozliczenie E3 (25–26.11.2026):** braki i naprawy w `G3.md`, sekcja „Rozliczenie E3”.

## E4. Pozyskiwanie danych rynkowych i normalizacja

**Status:** ✅ zakres pracy (G4p zaliczona 27.11.2026, dowód `docs/gates/G4p.passed.json`, raport `docs/gates/G4p.md`) · ⏸ reszta w produkcie (pełna bramka G4)

Etap kończy się, gdy dla 150 par z czterech giełd dane płyną na żywo, historia jest uzupełniona, a kontrola jakości wykrywa celowo wstrzyknięte błędy.

| Pole       | Treść                                                                                                                                       |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Zapewnić kompletne, sprawdzone i znormalizowane dane, na których oprze się cała analiza                                                     |
| Zależności | G3                                                                                                                                          |
| Czas       | 3 tygodnie                                                                                                                                  |
| Koszty     | 0 (publiczne API, CoinGecko Demo, DefiLlama, RSS)                                                                                           |
| Rezultat   | Moduł `marketdata` z adapterami, proces `ingest`, zadania uzupełniania historii, Data Quality Sentinel, cena referencyjna, zbieranie newsów |
| Bramka G4  | Kompletność ≥ 99,9% świec 1 h za 30 dni; DQ wykrywa ≥ 95% wstrzykniętych błędów; 72 h ciągłej pracy bez interwencji                         |

### Ścieżka pracy inżynierskiej (bramka G4p, ADR-0008)

**Zakres w ścieżce pracy** (obowiązuje teraz; numery punktów odnoszą się do „Zakresu prac” poniżej):

1. Interfejs `MarketDataSource` z punktu 1 (w ścieżce pracy zaimplementowane `instruments()`
   i `candles(range)`; pozostałe metody zadeklarowane, implementacja w produkcie) i dwa adaptery
   przez ccxt: giełda główna i druga, wybrane z OKX, Bybit, Coinbase, Kraken. Na początku etapu
   sprawdzamy dostęp z serwera staging (Amsterdam) i z GitHub Actions; wybór i powód w raporcie G4p.
2. Normalizacja jak w punkcie 2 (symbole `BTC-USDT`, UTC w milisekundach, `Decimal`, precyzja).
3. Uniwersum: stała lista 20 par obecnych na obu giełdach (plik konfiguracyjny), metadane
   z CoinGecko Demo.
4. Świece 1 h przez REST: uzupełnianie historii od 2023-01-01 z punktami kontrolnymi (wznawialne,
   w limitach zapytań giełdy), potem pobieranie co godzinę na staging (proces `ingest`).
5. Detektor luk: oczekiwane vs obecne świece; każda luka sklasyfikowana jako „po stronie
   giełdy” (giełda nie udostępnia świecy, potwierdzone ponownym zapytaniem) albo „nasza”
   (zlecone uzupełnienie); zapis w `dq_events`.
6. Data Quality: reguły z punktu 8 (OHLC spójne, wolumen ≥ 0, brak duplikatów, odchylenie
   od drugiej giełdy > 3%, skok ceny > 8 odchyleń standardowych, brak nowej świecy 1 h dłużej
   niż 2 h); wynik `dq_status` per aktyw i giełda.
7. Cena referencyjna `candles_ref`: mediana źródeł z poprawnym statusem DQ (przy dwóch
   źródłach średnia; gdy jedno ma zły status, drugie z adnotacją).
8. Zdarzenie `candle.closed` w Valkey Streams po zapisie świecy (kontrakt z E2).
9. Workflow raportu danych (uruchamiany na `main`, czyta bazę staging): kompletność względem
   świec udostępnianych przez giełdę i lista luk z klasyfikacją; dowód G4p. Pierwsze
   uruchomienie nowego workflow na serwerze wymaga zgody właściciela (`CLAUDE.md`).

**Dokończenie w ścieżce produktu:** 150 par i 4 giełdy z cotygodniowym doborem uniwersum (top 150 na ≥ 2 giełdach);
websockety świec 1 min i transakcji (`trades_agg_1m`), funding i OI co 5 min, order book
top 20 co 1 min; agregaty ciągłe 5 min–1 d; historia 1 h i 1 d od 2019 oraz 1 min za 2 lata
dla top 30; dane dodatkowe (DefiLlama, Fear & Greed, RSS, FRED); wspólny token bucket
w Valkey z metrykami 429; wykrywanie zawieszonego strumienia; testy: 500 świec vs ponowne
pobranie, agregaty vs giełda, Toxiproxy, 72 h na staging, codzienny test kontraktowy API
giełd. Pełna bramka G4.

### Zakres prac

1. **Interfejs `MarketDataSource`** (metody: `instruments()`, `candles(range)`, `stream_candles()`, `funding()`, `open_interest()`, `orderbook_top()`), implementacje dla OKX, Bybit, Coinbase, Kraken przez ccxt.
2. **Normalizacja:** jednolite symbole (`BTC-USDT`), czas UTC w milisekundach, typ `Decimal` dla cen, mapowanie interwałów, precyzja instrumentów.
3. **Uniwersum aktywów:** zadanie tygodniowe wybiera top 150 par obecnych na ≥ 2 giełdach; metadane z CoinGecko.
4. **Ingest na żywo:** websockety świec 1 min i transakcji (agregowanych do `trades_agg_1m`: wolumen kupna i sprzedaży); funding i OI co 5 min; order book top 20 co 1 min dla top 30 par. Automatyczne ponowne łączenie, heartbeat, wykrywanie zawieszonego strumienia.
5. **Agregacja interwałów:** 5 min, 15 min, 1 h, 4 h, 1 d jako continuous aggregates TimescaleDB z świec 1 min.
6. **Uzupełnianie historii:** zadania z punktami kontrolnymi (wznawialne), respektujące limity zapytań; 1 h i 1 d od 2019, 1 min za 2 lata dla top 30.
7. **Detektor luk:** co godzinę porównuje oczekiwane i obecne świece, zleca uzupełnienie.
8. **Data Quality Sentinel:** reguły (OHLC spójne, wolumen ≥ 0, brak duplikatów), odchylenie od mediany innych giełd > 3%, skok ceny > 8 odchyleń standardowych, nieaktualny strumień > 3 min. Wynik: `dq_status` per aktyw i giełda.
9. **Cena referencyjna:** mediana giełd z poprawnym statusem DQ → `candles_ref`.
10. **Dane dodatkowe:** DefiLlama (dziennie), Fear & Greed (dziennie), RSS (co 5 min, deduplikacja po hashu), FRED (dziennie).
11. **Limity zapytań:** wspólny token bucket per źródło w Valkey; metryki 429 i czas odpowiedzi.

### Przepływ danych

Giełda (websocket/REST) → adapter → normalizacja → walidacja DQ → zapis w `candles` (z `source`) → agregaty ciągłe → `candles_ref` → zdarzenie `candle.closed` w strumieniu Valkey (konsumowane od E5). Odrzucone rekordy trafiają do `dq_events` z przyczyną.

### Testy

| Co sprawdzamy                      | Jak                                                                     | Narzędzie           | Wynik poprawny                                  | Przy niepowodzeniu                                   |
| ---------------------------------- | ----------------------------------------------------------------------- | ------------------- | ----------------------------------------------- | ---------------------------------------------------- |
| Normalizacja                       | Nagrane odpowiedzi giełd (fixtures) → porównanie z oczekiwanym wynikiem | pytest, vcrpy       | 100% zgodności pól i typów                      | Poprawić adapter                                     |
| Reguły DQ                          | Wstrzyknięcie 200 błędów różnych typów do danych testowych              | pytest + Hypothesis | Wykrycie ≥ 95%, fałszywe alarmy < 1%            | Dostroić reguły                                      |
| Poprawność danych vs źródło        | Losowe 500 świec z bazy porównane z ponownym pobraniem z giełdy         | skrypt              | Identyczne OHLCV                                | Diagnoza: strefa czasowa, agregacja, zaokrąglenie    |
| Agregaty                           | Świece 1 h z agregatu vs świece 1 h z giełdy                            | pytest              | Różnica close = 0, wolumen < 0,5%               | Poprawić definicję agregatu                          |
| Odporność                          | Zerwanie websocketu, odpowiedź 429, przerwa sieci 10 min                | Toxiproxy           | Wznowienie bez utraty danych (luki uzupełnione) | Poprawić obsługę błędów                              |
| Integracja na żywo                 | 72 h pracy na staging                                                   | Grafana             | Brak luk niewyjaśnionych; lag ≤ 60 s            | Nie przechodzimy do E5                               |
| Testy kontraktowe zewnętrznych API | Codzienny test schematu odpowiedzi każdej giełdy                        | pytest w CI (cron)  | Schemat bez zmian                               | Alert; adapter aktualizowany przed kolejnym wydaniem |

## E5. Magazyn danych i point-in-time feature store

**Status:** ✅ zakres pracy (G5p zaliczona 27.11.2026, dowód `docs/gates/G5p.passed.json`, raport `docs/gates/G5p.md`) · ⏸ reszta w produkcie (pełna bramka G5)

Etap kończy się, gdy ta sama biblioteka cech daje bit w bit identyczne wyniki na żywo i przy odtwarzaniu historii, a test "brak zaglądania w przyszłość" przechodzi dla wszystkich cech.

| Pole       | Treść                                                                                                                                     |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Zbudować jedno, wiarygodne źródło cech dla agentów, ML i backtestów, wykluczające wyciek informacji z przyszłości                         |
| Zależności | G4                                                                                                                                        |
| Czas       | 2–2,5 tygodnia                                                                                                                            |
| Koszty     | 0                                                                                                                                         |
| Rezultat   | Moduł `features` (ok. 60 cech w wersji `fs-1`), zadanie liczenia po `candle.closed`, eksport Parquet na R2, polityki retencji i kompresji |
| Bramka G5  | 100% cech przechodzi test point-in-time; zgodność live vs replay; wartości referencyjne wskaźników zgodne z niezależną implementacją      |

### Ścieżka pracy inżynierskiej (bramka G5p, ADR-0008)

**Zakres w ścieżce pracy** (obowiązuje teraz; numery punktów odnoszą się do „Zakresu prac” poniżej):

1. `MarketView(as_of)` dokładnie jak w punkcie 1 (jedyny dostęp agentów i cech do danych;
   `time < as_of`, w replay także `ingested_at ≤ as_of`).
2. Cechy `fs-1p` (ok. 15–20) ze świec 1 h `candles_ref`: zwroty log (1, 4, 24, 168 h),
   zmienność zrealizowana i Parkinsona, ATR, RSI, MACD, ADX, EMA i ich nachylenie, wstęgi
   Bollingera, z-score ceny, Donchian, wolumen względny, korelacja z BTC.
3. Implementacja w Polars z deklaracją okna i źródeł (punkt 3); wersjonowanie `feature_sets`
   z hashem definicji (punkt 4).
4. Zapis `feature_values`; zadanie liczenia po `candle.closed` i pełne przeliczenie historii
   jako zadanie wsadowe; zdarzenie `features.ready` (punkt 7).
5. Braki danych: cecha = `NaN` + status, nigdy cicha interpolacja.
6. Wzory, okna i ograniczenia cech w `docs/praca/metody.md` (przy domknięciu etapu).

**Decyzje właściciela 27.11.2026 (doprecyzowanie zakresu w ścieżce pracy, zapis jawny):**

1. **Klucz cech:** cechy liczymy z ceny referencyjnej, która nie należy do żadnej giełdy,
   więc `feature_values` dostaje klucz `(asset_id, quote_asset_id)` zamiast `instrument_id`
   i kolumnę `status` (migracja 0004, PR 2 E5); `features.ready` przechodzi na
   `schema_version 2` z tymi polami (v1 nie miało konsumentów).
2. **`MarketView(as_of, known_at=None)`:** zawsze tylko świece zamknięte najpóźniej
   w `as_of` (`ts + 1 h ≤ as_of`; dla `as_of` wyrównanego do godziny to `time < as_of`
   z punktu 1); warunek `ingested_at ≤ known_at` tylko w replay okresu zbieranego na żywo
   (podane `known_at`). Pełne przeliczenie historii działa bez `known_at`: historię od 2023 r.
   pobrano w listopadzie 2026 r., więc warunek `ingested_at ≤ as_of` z punktu 1 dawałby dla
   przeszłości pusty widok. Opis: `docs/praca/metody.md`, sekcja 2.
3. **Worker na staging dopiero w E7:** w E5 powstaje kod i testy zadania liczenia cech po
   `candle.closed` i przeliczenia wsadowego (PR 2 E5); uruchomienie na staging (usługa
   w Compose, przeliczenie historii na prawdziwej bazie) razem z agentami E7, którzy
   konsumują `features.ready`. G5p nie ma kryterium na staging (dowód `ci`).
4. **Korelacja BTC z BTC:** `NaN` ze statusem „nie dotyczy” (`not_applicable`).

**Dokończenie w ścieżce produktu:** pozostałe cechy do ok. 60 w `fs-1` (nierównowaga kupna i sprzedaży, funding i jego
z-score, zmiana OI, rozpiętość i głębokość order booku, dominacja BTC, Fear & Greed, TVL;
wymagają danych z pełnego E4); eksport miesięczny Parquet na R2 (DuckDB); retencja
i kompresja; testy: live vs replay przez 7 dni, wydajność 150 par ≤ 60 s, eksport.
Pełna bramka G5.

### Zakres prac

1. **Kontekst `MarketView(as_of)`:** jedyny sposób dostępu agentów i cech do danych; zwraca wyłącznie dane z `time < as_of` i z `ingested_at ≤ as_of` w trybie replay.
2. **Cechy `fs-1`:** zwroty log (1, 4, 24, 168 h), zmienność zrealizowana i Parkinsona, ATR, RSI, MACD, ADX, EMA i ich nachylenie, wstęgi Bollingera, z-score ceny, Donchian, wolumen względny, nierównowaga kupna/sprzedaży, funding i jego z-score, zmiana OI, rozpiętość i głębokość order booku, korelacja z BTC, dominacja BTC, Fear & Greed, TVL (dla tokenów DeFi).
3. **Implementacja w Polars** (wektorowo); każda cecha deklaruje wymagane okno historii i źródła.
4. **Wersjonowanie:** `feature_sets` z hashem definicji; zmiana definicji = nowa wersja, stare wartości zostają.
5. **Zapis:** `feature_values` (hypertable, kompresja po 7 dniach); eksport miesięczny Parquet na R2 do treningów (DuckDB czyta bezpośrednio).
6. **Retencja:** 1 min surowe 2 lata, potem tylko agregaty; transakcje zagregowane 1 rok; order book top 90 dni.
7. **Zadanie liczenia cech** reaguje na `candle.closed`, publikuje `features.ready`; pełne przeliczenie historii jako zadanie wsadowe.

### Przepływ danych

`candle.closed` → worker buduje `MarketView(as_of)` → liczy cechy → `feature_values` → `features.ready` (konsumowane przez agentów w E7). Co miesiąc: `feature_values` → Parquet na R2 → trening w E8 i backtest w E11.

### Testy

| Co sprawdzamy                | Jak                                                                                           | Narzędzie           | Wynik poprawny                                   | Przy niepowodzeniu                        |
| ---------------------------- | --------------------------------------------------------------------------------------------- | ------------------- | ------------------------------------------------ | ----------------------------------------- |
| Brak zaglądania w przyszłość | Dla 1000 losowych chwil t: cechy z danych obciętych do t vs cechy z pełnych danych w chwili t | pytest + Hypothesis | Identyczne wartości                              | Blokada etapu; poprawić cechę             |
| Poprawność wskaźników        | Porównanie z niezależną implementacją (TA-Lib) i ręcznie policzonymi przykładami              | pytest              | Różnica < 1e-9 (po okresie rozgrzewki)           | Poprawić implementację                    |
| Live vs replay               | 7 dni na żywo vs odtworzenie tych dni z historii                                              | skrypt porównawczy  | Identyczne wartości                              | Szukać różnic w czasie dostępności danych |
| Braki danych                 | Wejście z lukami i statusem DQ = zły                                                          | pytest              | Cecha = `NaN` + status, nigdy cicha interpolacja | Poprawić obsługę braków                   |
| Wydajność                    | Przeliczenie cech dla 150 par po zamknięciu świecy 1 h                                        | pytest-benchmark    | ≤ 60 s na A1                                     | Optymalizacja zapytań, cache okien        |
| Eksport                      | Odczyt Parquet z R2 w DuckDB i porównanie z bazą                                              | skrypt              | Identyczna liczba wierszy i suma kontrolna       | Poprawić eksport                          |

## E6. Backend API, użytkownicy, konta i uprawnienia

**Status:** ✅ zakres pracy (G6p zaliczona 29.11.2026, dowód `docs/gates/G6p.passed.json`, raport `docs/gates/G6p.md`) · ⏸ reszta w produkcie (pełna bramka G6)

Etap kończy się, gdy użytkownik może założyć konto, włączyć 2FA i pobrać dane rynkowe przez API z kontrolą uprawnień i limitów, a testy kontraktowe potwierdzają zgodność z OpenAPI.

| Pole       | Treść                                                                                                                                                                |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Dostarczyć bezpieczny szkielet API i system kont, na którym oprą się frontend, alerty i bot                                                                          |
| Zależności | G2, G3 (może biec równolegle z E4–E5 po G3)                                                                                                                          |
| Czas       | 2–2,5 tygodnia                                                                                                                                                       |
| Koszty     | 0 (Resend w planie darmowym)                                                                                                                                         |
| Rezultat   | Proces `api`; endpointy rynkowe; Better Auth w Next.js (e-mail + hasło, Google OAuth, TOTP, passkeys); JWT/JWKS; role; limity; audyt; panel administratora (minimum) |
| Bramka G6  | Testy kontraktowe i bezpieczeństwa zielone; brak dostępu do cudzych danych w testach IDOR                                                                            |

### Ścieżka pracy inżynierskiej (bramka G6p, ADR-0008)

**Zakres w ścieżce pracy** (obowiązuje teraz; numery punktów odnoszą się do „Zakresu prac” poniżej):

1. FastAPI jak w punkcie 1: routery per moduł, błędy RFC 9457, paginacja kursorowa, `/v1`,
   nagłówki bezpieczeństwa, CORS tylko dla `app.goatcash.app`.
2. Endpointy tylko do odczytu: `GET /v1/assets`, `/v1/assets/{id}`,
   `/v1/assets/{id}/candles` (decyzja D1 niżej; w „Zakresie prac” `/v1/candles`),
   `/v1/market/overview` (bez WebSocket). Kolejne etapy dokładają swoje endpointy odczytu
   (E7 dowody i agenci, E9 oceny, E11 backtest).
3. Cache odpowiedzi w Valkey z TTL dopasowanym do interwału i unieważnianiem po
   `candle.closed` (punkt 8).
4. Specyfikacja OpenAPI i klient TypeScript w `packages/contracts` zgodne z kodem.

W ścieżce pracy nie ma kont, logowania ani danych użytkowników.

**Decyzje właściciela 28.11.2026 (doprecyzowanie zakresu w ścieżce pracy, zapis jawny;
szczegóły i dowody: `docs/gates/G6p.md`):**

1. **D1, ścieżka świec:** `GET /v1/assets/{asset_id}/candles` (kontrakt OpenAPI z E2)
   zamiast `/v1/candles` z punktu 2 (świece zawsze dotyczą jednego aktywa).
2. **D2, identyfikator aktywa:** publiczny UUID `assets.public_id` (migracja 0005, kolumna
   generowana z symbolu); wewnętrzny `asset_id` nie wychodzi na zewnątrz.
3. **D3, interwały:** `1h` z `candles_ref`, `4h` i `1d` z pełnych okresów UTC świec 1h
   (okres z brakującą świecą nie jest zwracany); `1m`, `5m`, `15m` usunięte z kontraktu
   do ścieżki produktu (dane minutowe nie są zbierane).
4. **D4, `/v1/market/overview`:** ostatnie zamknięcie, zmiana i wolumen 24 h, najgorszy
   status DQ giełd pary.
5. **D5, kwotowanie:** jedno kwotowanie z uniwersum (USDT), bez parametru w API.
6. **Konto bazy procesu api:** osobne konto logowania `goatcash_api` z SELECT tylko na
   tabelach rynkowych (nie konto `postgres` z `SET ROLE`); hasło tworzone na serwerze przez
   `deploy.sh`, bez SOPS. Zmiana sekretów przeszła niezależną recenzję (PR #137).
7. **Cache:** unieważnianie przez `XREAD` w każdej instancji api; niedostępny Valkey
   oznacza odpowiedzi prosto z bazy, nigdy nieaktualne dane z cache.

**Dokończenie w ścieżce produktu:** Better Auth (e-mail i hasło, Google OAuth, TOTP, passkeys), JWT/JWKS, role
i `require_owner`, limity sliding window z nagłówkami `RateLimit-*`, profil, zgody i RODO,
audyt, panel administratora, WebSocket `/v1/stream`; testy: autoryzacja, IDOR, przepływy
kont w Playwright, k6, OWASP ZAP, schemat Better Auth. Pełna bramka G6.

#### Rozszerzenie 07.12.2026: logowanie i konto (bramka G6p2, ADR-0008 „Zmiany”)

Decyzja właściciela 07.12.2026 („ok robimy to”, część B). **Zakres w ścieżce pracy**
(numery punktów z „Zakresu prac” poniżej):

1. Punkt 3 tylko z **Google OAuth**: Better Auth w `apps/web` z wtyczką `jwt`, sesja
   w ciasteczku `HttpOnly`, `Secure`, `SameSite=Lax`; JWT EdDSA 15 min z `iss`, `aud`
   (`goatcash-api`), `sub`, `role`; FastAPI weryfikuje podpis przez JWKS z cache dokładnie
   jak w ADR-0004 pkt 2. Tabele Better Auth z migracji Alembic (ADR-0004 pkt 4; tabele
   `two_factor` i `passkey` zostają nieużywane), sprawdzenie `auth-schema-drift` (pkt 5).
2. Punkt 4 bez ról `pro_tester` i `admin`: zależność `require_owner` na każdym endpoincie
   z danymi użytkownika (0 IDOR).
3. Punkt 5: limity sliding window w Valkey per użytkownik i per IP dla czatu, generatora
   strategii i backtestu, odpowiedź 429 z nagłówkami `RateLimit-Policy`, `RateLimit`
   i `Retry-After`.
4. Punkt 6 (minimum RODO): dane konta = obserwowane aktywa i zapisane strategie; usunięcie
   konta usuwa wszystkie dane użytkownika (kaskada w bazie, sesje); polityka prywatności
   w panelu (jakie dane, po co, jak długo, usunięcie, brak danych osobowych w LLM).
5. Endpointy konta pod `/v1/me` (szczegóły i konta bazy w PR B z niezależną recenzją,
   zapis w `docs/praca/api.md`).

**Zostaje w „Dokończeniu”** (stan z 07.12.2026; część przeszła do pracy 08.12.2026, niżej): e-mail i hasło (wymaga Resend), weryfikacja e-mail, reset
hasła, TOTP, passkeys, wylogowanie ze wszystkich sesji, role `pro_tester` i `admin`, panel
administratora, profil (język, strefa, profil ryzyka), eksport danych, audyt, WebSocket,
k6 i OWASP ZAP. Testy w ścieżce pracy: G6p2 (`testy.md`, sekcja 3a).

**Status:** ✅ G6p2 zaliczona 07.12.2026 (dowód `docs/gates/G6p2.passed.json`, przebieg
`ci.yml` 47782906740 na `main` `2009406`; raport `docs/gates/G6p2.md`). PR-y: backend #226
(`b29a600`), panel i Playwright logowania z atrapą OIDC #232 (`2009406`), wdrożenie
z wyłączonym logowaniem #233. Logowanie z prawdziwym Google włącza właściciel
(`docs/runbooks/logowanie-i-ai-staging.md`).

**Zmiana 08.12.2026 („Moje konto”, prośba właściciela po sprawdzeniu staging; ADR-0004
„Zmiany”):** z „Dokończenia” do ścieżki pracy przechodzą e-mail i hasło (poczta Resend,
wybór właściciela: darmowy plan), weryfikacja e-mail, reset hasła, zmiana adresu,
wylogowanie pozostałych sesji, łączenie i odłączanie Google oraz eksport danych konta (JSON).
Wszystko na jednej stronie `/konto` (zakładka sceny, `docs/frontend-kinowy/spojnosc.md`).
W „Dokończeniu” zostają TOTP, passkeys, role i panel administratora, profil (język, strefa,
profil ryzyka), audyt, WebSocket, k6 i OWASP ZAP oraz wspólny limiter prób w Valkey (w ścieżce
pracy limiter w pamięci panelu, ADR-0004 „Zmiany” pkt 4). Testy: Playwright `e2e/konto.spec.ts`
z atrapą poczty w `auth-e2e-test` (G6p2) i w `web-ai-e2e-test` (G12p2: teksty widoków
i wiadomości, axe). Status: ✅ PR #252 scalony (`462578d`), G6p2 i G12p2 zielone na `main` (przebieg
48129117242, dowody `docs/gates/G6p2.passed.json` i `G12p2.passed.json`), wdrożone na staging
(`deploy-staging` 48129117191); poczta włącza się po kroku właściciela (runbook, sekcja 7). Dowody G6p2, G12p, G12p2 i G12p3 odświeżone po audycie końcowym 10.12.2026 (przebieg 48584277037 na `9d48192`).

### Zakres prac

1. **FastAPI:** struktura routerów per moduł, obsługa błędów w formacie RFC 9457 (Problem Details), paginacja kursorowa, wersja `/v1`, nagłówki bezpieczeństwa, CORS tylko dla domeny aplikacji.
2. **Endpointy rynkowe:** `GET /v1/assets`, `/v1/assets/{id}`, `/v1/candles`, `/v1/market/overview`, WebSocket `/v1/stream` (subskrypcja świec i ocen).
3. **Uwierzytelnianie:** Better Auth w `apps/web` z tabelami w Postgresie; wydaje JWT (EdDSA) z krótkim czasem życia; FastAPI weryfikuje podpis przez JWKS z cache. Weryfikacja e-mail, reset hasła, TOTP, passkeys, wylogowanie ze wszystkich sesji.
4. **Uprawnienia:** role (`user`, `pro_tester`, `admin`) + sprawdzanie własności zasobu w każdym zapytaniu (zależność FastAPI `require_owner`).
5. **Limity:** algorytm sliding window w Valkey per użytkownik i per IP; osobne limity dla czatu LLM i backtestów; nagłówki `RateLimit-*`.
6. **Profil:** język, strefa czasowa, profil ryzyka (kwestionariusz w E12), zgody, eksport i usunięcie konta (RODO).
7. **Audyt:** logowanie, zmiana hasła, 2FA, zmiany uprawnień i każda akcja bota do `audit_log`.
8. **Cache:** odpowiedzi rynkowe w Valkey z TTL dopasowanym do interwału; unieważnianie po `candle.closed`.
9. **Panel administratora (API):** lista użytkowników, blokada konta, globalny kill switch bota, podgląd statusu DQ.

### Przepływ danych i integracje

Przeglądarka → Cloudflare → Next.js (sesja Better Auth, ciasteczko HttpOnly) → JWT → FastAPI → Postgres/Valkey. E-mail przez Resend. Logowanie Google przez OAuth 2.0. Wszystkie odpowiedzi API mają schemat z OpenAPI, z którego frontend generuje klienta.

### Testy

| Co sprawdzamy       | Jak                                                                             | Narzędzie                    | Wynik poprawny                                        | Przy niepowodzeniu                    |
| ------------------- | ------------------------------------------------------------------------------- | ---------------------------- | ----------------------------------------------------- | ------------------------------------- |
| Zgodność z OpenAPI  | Generowanie tysięcy zapytań ze specyfikacji                                     | Schemathesis                 | 0 odpowiedzi niezgodnych ze schematem, 0 błędów 500   | Poprawić endpoint lub specyfikację    |
| Autoryzacja         | Każdy endpoint wywołany bez tokena, z wygasłym, z podrobionym, z cudzym zasobem | pytest (parametryzowane)     | 401 lub 403 we wszystkich przypadkach                 | Blokada G6                            |
| IDOR                | Użytkownik A próbuje odczytać i zmienić zasoby B                                | pytest                       | 0 sukcesów                                            | Blokada G6                            |
| Przepływy kont      | Rejestracja, weryfikacja, 2FA, reset, passkey                                   | Playwright (minimalny UI)    | Wszystkie przechodzą                                  | Poprawić konfigurację Better Auth     |
| Limity              | Seria zapytań ponad limit                                                       | k6                           | 429 po przekroczeniu, poprawne nagłówki               | Poprawić limiter                      |
| Skan bezpieczeństwa | Skan aktywny staging                                                            | OWASP ZAP (baseline)         | 0 alertów wysokich                                    | Poprawić i powtórzyć                  |
| Migracje            | Migracja w górę i w dół z danymi                                                | pytest + testcontainers      | Bez utraty danych                                     | Poprawić migrację                     |
| Schemat Better Auth | `getMigrations()` Better Auth na bazie po `alembic upgrade head` (ADR-0004)     | Better Auth + testcontainers | Pusty wynik: brak tabel, kolumn i indeksów do dodania | Migracja Alembic dopasowująca schemat |

## E7. Agenci analityczni rdzenia, tablica dowodów i Forecast Ledger

**Status:** ✅ zakres pracy (G7p zaliczona 01.12.2026, dowód `docs/gates/G7p.passed.json`: CI 46767040977 i `agents-report.yml` 46767124918, raport `docs/gates/G7p.md`; PR-y #161, #165, #168, poprawki audytu #170) · ⏸ reszta w produkcie (pełna bramka G7)

Etap kończy się, gdy siedmiu agentów regułowo-statystycznych publikuje dowody dla 150 par po każdej świecy, a Ledger automatycznie rozlicza ich prognozy i liczy metryki względem punktów odniesienia.

| Pole       | Treść                                                                                                                                                                                  |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Zbudować mechanizm agentów i ich rozliczania; to rdzeń naukowy i produktowy platformy                                                                                                  |
| Zależności | G5                                                                                                                                                                                     |
| Czas       | 4 tygodnie                                                                                                                                                                             |
| Koszty     | 0                                                                                                                                                                                      |
| Rezultat   | Moduły `agents` i `ledger`; agenci: Data Quality (z E4 jako agent), Regime (HMM), Trend, Mean Reversion, Volatility & Risk (GARCH), Levels, Derivatives; punkty odniesienia; Evaluator |
| Bramka G7  | Każdy agent ma testy właściwości; 14 dni dowodów na staging bez luk; Ledger zgadza się z ręcznym przeliczeniem                                                                         |

### Ścieżka pracy inżynierskiej (bramka G7p, ADR-0008)

**Zakres w ścieżce pracy** (obowiązuje teraz; numery punktów odnoszą się do „Zakresu prac” poniżej):

1. Klasa bazowa `Agent` i rejestr w YAML, dostęp tylko przez `MarketView` (punkt 1);
   tablica dowodów z idempotencją i zdarzeniem `evidence.published` (punkt 2).
2. Czterech agentów, horyzont 24 h:
   - _Trend:_ EMA (z nachyleniem) i ADX → `p_up` przez kalibrowaną regresję logistyczną
     na historii;
   - _Ryzyko i zmienność:_ GARCH(1,1) i EWMA → kwantyle zwrotu, VaR 95%, CVaR;
   - _Reżim:_ HMM z 4–5 stanami na zwrotach i zmienności, etykiety stanów po średniej
     i wariancji, filtr online;
   - _Historyczny_ (analiza historycznych danych rynkowych, agent dodany w ścieżce pracy):
     k najbliższych sąsiadów w przestrzeni znormalizowanych cech `fs-1p`, wyłącznie sytuacje
     zakończone przed `as_of` (odstęp równy horyzontowi); `p_up` i kwantyle z rozkładu
     zwrotów po analogiach, liczba analogii i ich daty w `facts`.
3. Punkty odniesienia `baseline_50` i `baseline_freq` (punkt 4).
4. Forecast Ledger i Evaluator (punkt 5): zapis prognozy z hashem przed faktem, rozliczenie
   po upływie horyzontu, Brier, log-loss, pinball, pokrycie przedziałów, ECE per agent ×
   reżim × horyzont.
5. Endpointy odczytu: `/v1/assets/{id}/evidence`, `/v1/agents`, `/v1/agents/{name}/metrics`.
6. Kalibracja wstępna agentów walk-forward na historii od 2023 (parametry zapisane w repo
   albo w artefakcie z hashem danych; bez MLflow).

**Decyzje właściciela 1.12.2026 (plan E7, zapis jawny):**

1. **Dowód G7p mixed:** CI + workflow `agents-report.yml` na danych staging (raport Brier
   i ECE na historii od 2023 r.); workflow z kontem bazy i sekretem w PR 2, nie w PR 1
   (PR 1 = kod i CI); konto raportu bez `goatcash_readonly` (widzi tabele użytkowników).
   Chwile oceny o 00:00 UTC.
2. **`evidence.published` v2:** `p_up` może być null, kwantyle w ładunku (agent Ryzyko ma
   tylko kwantyle); agent Reżim publikuje `p_up` jako skalibrowaną częstość wzrostów w stanie
   (z testem), Evidence v1 bez zmian.
3. **Trend wzrostowy → `p_up` > 0,5:** sprawdzane na agencie skalibrowanym na syntetycznej
   historii (dosłownie kryterium G7p); parametry z prawdziwych danych raportowane uczciwie.
4. **`ingested_at` (E4):** bez zmiany w E7, wersje świec w ścieżce produktu;
   `first_ingested_at` odrzucone (`docs/gates/G5p.md`).
5. **Konto bazy workera:** `goatcash_worker` z jawnymi GRANT (wzorzec `goatcash_api`)
   i #155 (ingest bez `goatcash_app`) w PR 2, jedna niezależna recenzja.
6. **GARCH i HMM własne** (numpy, scipy); `arch` i `statsmodels` tylko jako wzorce w testach.
7. **Evaluator w procesie `worker` co godzinę**, bez procesu `scheduler` (jawne odstępstwo od
   `fundamenty.md`, sekcja 2, przepływ 3).
8. **`/v1/agents/{name}/metrics`:** Ledger na żywo i wyniki walk-forward, z oznaczeniem
   źródła. Prognozy nakładające się (dowód co godzinę, horyzont 24 h): metryki główne na
   podzbiorze bez nakładania (`as_of` o 00:00 UTC), metryki ze wszystkich prognoz z adnotacją
   (efektywna liczba prognoz ok. 24 razy mniejsza).
9. **Pełne przeliczenie cech na staging:** tak, po szacunku rozmiaru (po kompresji Timescale)
   i przyrostu kopii pgBackRest na R2 (darmowe 10 GB), przed „tak” właściciela.
10. **HMM z 5 stanami**, deterministyczne mapowanie na `regime_view` (dwie największe
    wariancje zwrotu: niższa średnia `crisis`, druga `high_volatility`; pozostałe po średniej:
    `trend_up`, `range`, `trend_down`), z testem stabilności etykiet po ponownym dopasowaniu.

**Interpretacje kryterium G7p zatwierdzone przez właściciela (PR #161, 1.12.2026):**
(1) właściwości przypisane agentom, kierunek trendu u Historycznego statystycznie (≥ 80%
z 40 scenariuszy); (2) „trend wzrostowy” = idealny trend (ruch dryfu w 24 h ≥ 1,6 odchylenia
szumu); (3) mnożniki kwantyli Ryzyka z historii. Szczegóły i wyniki: `docs/gates/G7p.md`.
Kalibracja na staging (1.12.2026, dane do 1.12.2026): żaden agent nie bije punktów odniesienia
w kierunku 24 h (Brier Trendu 0,2504, Reżimu 0,2500, Historycznego 0,2570 przy 0,2500),
Historyczny eksperymentalny (ECE 0,065), pokrycie 90% Ryzyka 89,1%.

Kwantyle: E7 trzyma się kontraktu v1 (q05, q25, q50, q75, q95); niezgodność z q10/q50/q90
z karty E8 rozstrzyga E8 (`docs/praca/gui/architektura-informacji.md`, „Uwagi”).

**Dokończenie w ścieżce produktu:** agenci Mean Reversion (z procesem Ornsteina-Uhlenbecka), Levels, Derivatives i Data
Quality jako agent; filtr Kalmana, Donchian i momentum w agencie Trend; ryzyko płynności
z order booku; punkty odniesienia `baseline_persistence` i `baseline_vol`; MLflow; pełna
lista agentów z punktu 3; testy: 14 dni dowodów na staging bez luk, wydajność 150 par
≤ 60 s, Kalman i OU na szeregach syntetycznych. Pełna bramka G7.

### Zakres prac

1. **Klasa bazowa `Agent`:** `name`, `version`, `horizons`, `required_features`, metoda `run(view: MarketView) -> Evidence`; rejestr agentów z konfiguracją w YAML; agent nie ma dostępu do bazy poza `MarketView`.
2. **Tablica dowodów:** zapis `evidence` + publikacja `evidence.published`; idempotencja po (agent, wersja, aktyw, `as_of`, horyzont).
3. **Agenci:**
   - _Regime:_ HMM z 4–5 stanami na zwrotach i zmienności; etykiety stanów nadawane po średniej i wariancji; filtr online.
   - _Trend:_ EMA, ADX, Donchian, momentum szeregów czasowych → `p_up` przez kalibrowaną regresję logistyczną na historii.
   - _Mean Reversion:_ z-score, RSI, Bollinger, warunkowo od reżimu.
   - _Volatility & Risk:_ GARCH(1,1) i EWMA → kwantyle zwrotu, VaR 95%, CVaR, ryzyko płynności z order booku.
   - _Levels:_ profil wolumenu, punkty zwrotne, skupiska płynności → poziomy z siłą i historią reakcji.
   - _Derivatives:_ funding, zmiana OI, przegrzanie rynku.
4. **Punkty odniesienia jako agenci:** `baseline_50` (stałe 50%), `baseline_freq` (historyczna częstość wzrostów), `baseline_persistence` (kierunek jak ostatnio), `baseline_vol` (kwantyle z historycznej zmienności).
5. **Forecast Ledger:** zapis prognozy z hashem treści przed faktem; Evaluator uruchamiany przez `scheduler` po upływie horyzontu; metryki Brier, log-loss, pinball, pokrycie przedziałów, kalibracja (ECE) per agent × reżim × horyzont × dzień.
6. **Endpointy:** `GET /v1/assets/{id}/evidence`, `/v1/agents`, `/v1/agents/{name}/metrics`.
7. **Kalibracja wstępna** każdego agenta na historii 2019–2024 (walk-forward), z zapisem parametrów w MLflow.

**Modele ilościowe w agentach (uzupełnienie):**

- _Filtr Kalmana jako uczciwa wartość:_ agent Trend utrzymuje dynamiczną ocenę "uczciwej" ceny i jej niepewności. Wzmocnienie K = P⁻ / (P⁻ + R) określa, jak mocno nowa obserwacja zmienia ocenę. Odchylenie ceny od uczciwej wartości w jednostkach niepewności trafia do `facts`.
- _Proces Ornsteina-Uhlenbecka w Mean Reversion:_ estymacja szybkości powrotu κ i półokresu ln 2 / κ z regresji AR(1) na odchyleniu od uczciwej wartości. Agent prognozuje powrót tylko wtedy, gdy półokres jest krótszy od horyzontu, a κ jest istotne statystycznie.
- _Wpływ sprzedaży w Volatility & Risk:_ dla puli o stałym iloczynie spadek ceny = 1 − (R / (R + q))². Dla giełd z order bookiem odpowiednikiem jest głębokość order booku: ile procent ceny kosztuje sprzedaż 1% dziennego wolumenu.

### Przepływ danych

`features.ready` → orkiestrator w workerze uruchamia agentów w kolejności zależności (DQ → Regime → pozostali równolegle) → `evidence` + `evidence.published` → (E9: fuzja). Co godzinę Evaluator: `evidence` z upływającym horyzontem + `candles_ref` → `forecast_outcomes` → `agent_metrics_daily`.

### Testy

| Co sprawdzamy                          | Jak                                                            | Narzędzie            | Wynik poprawny                                                                                             | Przy niepowodzeniu                                              |
| -------------------------------------- | -------------------------------------------------------------- | -------------------- | ---------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| Logika agentów na danych syntetycznych | Idealny trend wzrostowy, spadkowy, szum, skok zmienności       | pytest + Hypothesis  | Trend: `p_up` > 0,5 w trendzie wzrostowym; Regime rozpoznaje skok zmienności; Volatility zwiększa kwantyle | Poprawić agenta                                                 |
| Kontrakt `Evidence`                    | Walidacja każdego wyniku schematem                             | Pydantic, jsonschema | 100% zgodnych                                                                                              | Blokada publikacji dowodu                                       |
| Point-in-time                          | Agent uruchomiony w replay na danych obciętych do t vs pełnych | pytest               | Identyczne dowody                                                                                          | Blokada G7                                                      |
| Poprawność Ledgera                     | 200 ręcznie przeliczonych prognoz (arkusz referencyjny)        | pytest               | Metryki identyczne do 1e-12                                                                                | Poprawić Evaluator                                              |
| Kalibracja                             | Wykres kalibracji walk-forward                                 | MLflow, raport       | ECE ≤ 0,05 dla agentów z `p_up`                                                                            | Ponowna kalibracja lub oznaczenie agenta jako eksperymentalnego |
| Porównanie z punktami odniesienia      | Brier agenta vs `baseline_freq`                                | raport tygodniowy    | Wynik raportowany niezależnie od znaku; agent gorszy od punktu odniesienia ma wagę 0 w fuzji               | Decyzja w E9, nie blokuje G7                                    |
| Wydajność                              | Wszyscy agenci dla 150 par                                     | benchmark            | ≤ 60 s po `features.ready`                                                                                 | Optymalizacja, więcej workerów                                  |
| Kalman i Ornstein-Uhlenbeck            | Szereg syntetyczny ze znaną uczciwą wartością i znanym κ       | pytest + Hypothesis  | Estymowane κ w przedziale ±10% od prawdziwego; filtr zbiega do uczciwej wartości                           | Poprawić estymator                                              |

## E8. Modele ML: trening, walidacja, rejestr i MLOps

**Status:** ✅ zakres pracy (G8p zaliczona 02.12.2026, dowód `docs/gates/G8p.passed.json`: CI 47086157573 i `ml-report.yml` 47093743896 po audycie (wcześniej 46924572580 i 46952483165), raport `docs/gates/G8p.md`, wyniki `docs/praca/raport-ml-24h.md`; PR #164, #171; niezależny audyt 03.12.2026 `docs/recenzje/E8-audyt.md` i poprawki w PR #174) · ⏸ reszta w produkcie (pełna bramka G8)

Etap kończy się, gdy ML Forecaster i Anomaly Agent są trenowane automatycznie co tydzień, promowane wyłącznie przez bramkę champion/challenger, a każdy wynik da się odtworzyć z MLflow.

| Pole       | Treść                                                                                                                                                                   |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Dodać uczone modele prognozujące oraz proces, który utrzymuje ich jakość w czasie                                                                                       |
| Zależności | G5, G7 (kontrakt i Ledger)                                                                                                                                              |
| Czas       | 3–3,5 tygodnia                                                                                                                                                          |
| Koszty     | 0 (trening na CPU A1 w nocy)                                                                                                                                            |
| Rezultat   | MLflow (śledzenie + rejestr, artefakty na R2), pipeline treningowy, ML Forecaster (LightGBM, kierunek + kwantyle dla 4 h / 24 h / 7 d), Anomaly Agent, monitoring dryfu |
| Bramka G8  | Odtwarzalność treningu; brak wycieku w walidacji; raport walk-forward z punktami odniesienia; działający tryb cienia                                                    |

### Ścieżka pracy inżynierskiej (bramka G8p, ADR-0008)

**Zakres w ścieżce pracy** (obowiązuje teraz; numery punktów odnoszą się do „Zakresu prac” poniżej):

1. Etykiety jak w punkcie 1, jeden horyzont: 24 h.
2. Zbiór treningowy z `feature_values` (`fs-1p`), z bazy albo lokalnego pliku Parquet
   (bez R2), z zapisanym hashem zbioru.
3. Walidacja jak w punkcie 3: walk-forward z oknem rozszerzającym, purging równy horyzontowi,
   embargo 1%, zbiór zamknięty = ostatnie 6 miesięcy.
4. Model kierunku: LightGBM + kalibracja izotoniczna (punkt 4); model kwantyli q10, q50, q90
   z korektą conformal (punkt 5).
5. Hiperparametry: mała stała siatka, wybór na walidacji, nigdy na zbiorze zamkniętym.
6. Agent `ml_forecaster` publikujący `Evidence` (`p_up` i kwantyle 24 h) z modelu zapisanego
   jako artefakt z hashem danych, seedem i commitem; trening uruchamiany skryptem.
7. Raport walk-forward względem punktów odniesienia i agentów z E7, wynik raportowany
   uczciwie także bez przewagi (`docs/praca/`).

**Dokończenie w ścieżce produktu:** horyzonty 4 h i 7 d; MLflow (śledzenie, rejestr `challenger`/`champion`, artefakty
na R2, UI przez Tailscale); Optuna (100 prób); ~~SHAP w `facts`~~ (w ścieżce pracy od 07.12.2026, niżej); Anomaly Agent; tryb cienia
14 dni i skrypt promocji; monitoring dryfu (PSI); cotygodniowy retrening; testy: promocja,
dryf, wydajność inferencji. Pełna bramka G8.

**Decyzje właściciela 01.12.2026 (plan E8, zapis jawny; odstępstwa oznaczone):**

1. **Kwantyle:** model liczy 7 kwantyli zwrotu 24 h (q05, q10, q25, q50, q75, q90, q95),
   korekta conformal (CQR) osobno dla przedziałów 50% (q25–q75), 80% (q10–q90) i 90%
   (q05–q95), potem porządkowanie (wartości niemalejące). `Evidence` publikuje 5 kwantyli
   kontraktu v1, q10 i q90 trafiają do `facts`; raport podaje pokrycie q10–q90 dosłownie jak
   G8p (cel 75–85%) oraz q05–q95 i q25–q75 (jak Ledger E7). Kontrakt `Evidence` v1, kryterium
   G8p, stożek z E12a i fuzja E9 bez zmian (rozstrzyga uwagę 1 w
   `docs/praca/gui/architektura-informacji.md`).
2. **Źródło danych (odstępstwo od punktu 2 wyżej):** zbiór nie z `feature_values` (na staging
   pusta do E7), tylko cechy `fs-1p` liczone modułem `features` (ta sama funkcja co feature
   store i agenci E7; G5p: przeliczenie = zapis w bazie bit w bit) ze świec `candles_ref`
   ze staging; migawka świec jako Parquet z hashem (SHA-256 świec jak `data_hash` E7 i hash
   zbioru z cechami, etykietami i definicjami). Trening na runnerze GitHub (minuty dla
   repozytorium publicznego bez opłat), nie na A1.
3. **Workflow `ml-report.yml`** (ręcznie, środowisko `staging`, tylko `main`): job `dane`
   (Tailscale, SSH, eksport świec w jednorazowym kontenerze `worker` kontem `goatcash_worker`
   w sesji tylko do odczytu, jak raport E7; bez `goatcash_readonly`) i job
   `ml-report` bez sekretów i uprawnień (trening, raport, artefakt). Pierwsze uruchomienie
   za zgodą właściciela. Niezależny recenzent części z sekretami (job `dane`, przekazanie
   danych do joba bez sekretów): zgoda właściciela 01.12.2026, recenzja przy „kończymy E8”,
   po dostosowaniu do konta raportu z E7, przed podpisem PR. **Odstępstwo:** raport z liczbami ze staging
   powstaje dopiero po scaleniu E8 (workflow działa tylko z `main`), więc trafia do małego PR
   z dowodem razem z `G8p.passed.json` (dowód mixed, jak G4p), a nie do PR przed podpisem.
4. **OpenMP dla LightGBM:** `libgomp1` w obrazie (`Dockerfile`, wersja przypięta), `libomp`
   z Homebrew w jobach macOS CI i u właściciela (`CONTRIBUTING.md`).
5. **Publikacja `ml_forecaster` na staging** (po G7p, w E8): worker z E7 ładuje artefakt
   z wolumenu (brak artefaktu = jawny stan, agent nie publikuje); artefakt kopiuje na serwer
   osobny krok za osobną zgodą właściciela (zapis na serwerze). Realizacja (02.12.2026):
   `MlForecasterAgent` (rodzaj `ml`) w rejestrze E7; zaufany artefakt przypięty
   w `agents/config/ml_forecaster.json` identyfikatorem (16 znaków) i pełnym SHA-256
   manifestu (manifest zawiera SHA-256 plików; oba sprawdzane przy wczytaniu); artefakt na
   `/srv/goatcash/models/ml_forecaster/<id>` (katalog z roli Ansible `goatcash`, w kontenerze
   worker tylko do odczytu), nie w obrazie (kilka MB plików modeli); instaluje go workflow
   `ml-model.yml` (job bez sekretów wybiera i weryfikuje artefakt przebiegu `ml-report.yml`
   o przypiętym skrócie; job z kluczem wdrożeń bez kodu Pythona wysyła sprawdzony tar;
   `install-model.sh`: odmowa, gdy obraz nie przypina tego artefaktu (od audytu
   03.12.2026), weryfikacja w jednorazowym kontenerze worker, atomowa instalacja, restart
   workera). Niezależna recenzja części z sekretami
   02.12.2026 (zgoda właściciela 01.12.2026): 1 ważne i 6 drobnych ustaleń poprawionych,
   wynik w `docs/gates/G8p.md`. Kolejność po scaleniu: `ansible-staging.yml` (katalog),
   `ml-report.yml`, PR z przypięciem, `ml-model.yml`; każde za zgodą właściciela.
6. **Walidacja (doprecyzowanie punktu 3 wyżej):** przy oknie rozszerzającym trening zawsze
   poprzedza walidację, więc embargo w sensie López de Prado (wiersze po zbiorze testowym) nic
   by nie usuwało; **embargo 1% jest przerwą** ⌈1% długości szeregu⌉ godzin między końcem
   etykiet treningu a początkiem walidacji (i fragmentu kalibracji), poza purgingiem 24 h.
   Metryki główne na podzbiorze bez nakładania (prognozy z `as_of` o 00:00 UTC, jak decyzja 8
   E7); agent z ECE > 0,05 oznaczony jako eksperymentalny (jak E7). Wszystkie chwile w raporcie
   w UTC.
7. **Jeden PR na cały etap (odstępstwo od trybu pracy, pkt 4: 1–3 PR-y):** E8 w całości
   w jednym PR, przygotowanym przed G7p; `gate-guard` jest na nim czerwony, dopóki G7p nie ma
   dowodu na `main` (oczekiwane, bez obchodzenia). Po G7p asystent robi tylko to, co wymaga E7
   (lista „Po G7p” w `docs/gates/G8p.md`), i zamyka etap.
8. **Rozpoznanie na świecach OKX z sesji** służy wyłącznie strojeniu (czas, pamięć, NaN,
   proporcje klas); żadne liczby z niego nie trafiają do raportu ani dokumentacji jako wynik.
9. **Wymagania:** zostaje F-14 (`work_gate: G8p`), bez nowego F-xx dla AUC i raportu.

**Decyzje właściciela 03.12.2026 (po niezależnym audycie E8; szczegóły i obsługa wszystkich
ustaleń: `docs/gates/G8p.md`, sekcja „Audyt E8”):**

1. Status `ml_forecaster` liczony jak w E7 (ECE połączonych prognoz poza próbą: foldy
   i zbiór zamknięty); przypięty artefakt `200e2fe1ac3240eb` oznaczony jako eksperymentalny
   (od przebiegu 47093743896: artefakt `abd4ae06f92a38d3`, ECE połączonej próby 0,0327, nie
   eksperymentalny według reguły; 6 z 10 foldów > 0,05 zapisane w raporcie)
   (ECE > 0,05 w 6 z 10 foldów), bez ponownego treningu.
2. Wynik walk-forward modelu ML w `/v1/agents/{name}/metrics` w E9 (razem z prezentacją
   wyników); do tego czasu wynik słowami w opisie agenta.
3. `StrictHostKeyChecking accept-new` zostaje (tożsamość serwera daje Tailscale); test
   pilnuje, żeby weryfikacja klucza hosta nie została wyłączona.
4. Kolejność wdrożenia modelu wymuszona w `install-model.sh`: najpierw przypięcie
   i `deploy-staging`, potem `ml-model.yml`.
5. Przewaga w Brierze w raporcie dopiero od różnicy 0,001 (bez testu istotności).

#### Rozszerzenie 07.12.2026: SHAP „Dlaczego?” (bramka G8p2, ADR-0008 „Zmiany”)

Decyzja właściciela 07.12.2026 („ok robimy to”, część A). **Zakres w ścieżce pracy:**
punkt 7 „Zakresu prac” dla modelu 24 h z E8: wartości SHAP dla każdej prognozy LightGBM
(kierunek: przestrzeń logitu modelu przed kalibracją izotoniczną; kwantyle q10, q50 i q90:
przestrzeń zwrotu logarytmicznego), top 5 cech z wartościami i udziałami w `facts` dowodu
`ml_forecaster` (zgodnie ze schematem `Evidence` v1), endpoint odczytu wyjaśnienia
i wykres „Dlaczego?” na Stronie aktywa (E12c). Metoda: TreeSHAP wbudowany w LightGBM
(`pred_contrib`), decyzja R6 w sekcji „Rozszerzenie 07.12.2026” na początku roadmapy.
Testy G8p2: zgodność sumy udziałów i wartości bazowej z wynikiem modelu na ≥ 1000
prognozach, deterministyczność przy tym samym seedzie, point-in-time (SHAP tylko z cech
sprzed `as_of`), top 5 w `facts` zgodne z `Evidence` v1, wartości referencyjne liczone
niezależnie (dokładne wartości Shapleya z definicji (wszystkie podzbiory cech, wartość oczekiwana po pokryciu węzłów drzew; Lundberg i in. 2018, alg. 1), niezależna implementacja w testach, i ręczne przeliczenie małego drzewa).

**Status:** ✅ kod PR #225 (`8c5cdc2`), G8p2 zaliczona 07.12.2026 (dowód
`docs/gates/G8p2.passed.json`, przebieg `ci.yml` 47746580536 na `main` `b29a600`; raport
`docs/gates/G8p2.md`). Wykres „Dlaczego?” w panelu: E12c (G12p2).

**Zostaje w „Dokończeniu”:** MLflow, Optuna, Anomaly Agent, dryf, tryb cienia, horyzonty
4 h i 7 d.

### Zakres prac

1. **Etykiety:** zwrot logarytmiczny w horyzoncie z `candles_ref`; kierunek (zwrot > 0); dla kwantyli – sam zwrot. Etykieta powstaje dopiero po upływie horyzontu.
2. **Zbiór treningowy:** Parquet z R2 (cechy `fs-1`) → DuckDB → Polars; panel wszystkich aktywów z cechami aktywa i rynku; zapis hasha zbioru.
3. **Walidacja:** walk-forward z oknem rozszerzającym, purging równy horyzontowi i embargo 1%; zbiór zamknięty = ostatnie 6 miesięcy.
4. **Model kierunku:** LightGBM (binarny) + kalibracja izotoniczna na osobnym fragmencie.
5. **Model kwantyli:** LightGBM z funkcją straty kwantylowej (q10, q50, q90) + korekta pokrycia (conformal prediction).
6. **Dobór hiperparametrów:** Optuna z ograniczoną liczbą prób (100), wynik na walidacji, nigdy na zbiorze zamkniętym.
7. **Interpretowalność:** SHAP dla każdej prognozy (top 5 cech trafia do `facts` dowodu).
8. **Anomaly Agent:** Isolation Forest na cechach wolumenu, zmienności i order booku + CUSUM dla nagłych zmian.
9. **MLflow:** eksperymenty, rejestr z etapami `challenger` i `champion`; artefakty na R2; dostęp do UI tylko przez Tailscale.
10. **Tryb cienia i promocja:** challenger publikuje dowody z flagą `shadow` przez 14 dni; skrypt promocji wymaga: lepszy Brier (test Diebolda-Mariano p < 0,05), ECE nie gorsze, pokrycie kwantyli 75–85%.
11. **Monitoring dryfu:** PSI cech tygodniowo; alarm przy PSI > 0,25 dla ważnych cech lub spadku trafności poniżej punktu odniesienia przez 7 dni.
12. **Harmonogram:** retrening w niedzielę w nocy (cron arq), limit CPU dla kontenera treningowego, żeby nie spowalniać analiz.

### Przepływ danych

R2 (Parquet) → trening → MLflow (model + metryki + hash danych + commit) → rejestr `challenger` → worker ładuje model → dowody `shadow` → Ledger → skrypt promocji → `champion` → worker przeładowuje model bez restartu.

### Testy

| Co sprawdzamy                | Jak                                                       | Narzędzie | Wynik poprawny                                  | Przy niepowodzeniu                                           |
| ---------------------------- | --------------------------------------------------------- | --------- | ----------------------------------------------- | ------------------------------------------------------------ |
| Odtwarzalność                | Dwa treningi z tym samym hashem danych i seedem           | pytest    | Identyczne predykcje                            | Usunąć źródła niedeterminizmu                                |
| Wyciek w walidacji           | Test z cechą-pułapką zawierającą przyszły zwrot           | pytest    | Pipeline wykrywa i odrzuca cechę (kontrola dat) | Blokada G8                                                   |
| Sensowność modelu            | Trening na danych z wbudowanym sygnałem vs czystym szumie | pytest    | Na sygnale AUC > 0,6; na szumie AUC ≈ 0,5       | Poprawić pipeline                                            |
| Jakość vs punkty odniesienia | Raport walk-forward                                       | MLflow    | Raport kompletny; wynik raportowany uczciwie    | Brak przewagi nie blokuje G8, ale model nie wchodzi do fuzji |
| Kalibracja i pokrycie        | ECE i pokrycie q10–q90                                    | raport    | ECE ≤ 0,05; pokrycie 75–85%                     | Ponowna kalibracja                                           |
| Promocja                     | Symulacja challengera lepszego i gorszego                 | pytest    | Lepszy promowany, gorszy odrzucony              | Poprawić skrypt                                              |
| Dryf                         | Sztuczne przesunięcie rozkładu cechy                      | pytest    | Alarm PSI                                       | Poprawić monitor                                             |
| Inferencja                   | Opóźnienie dla 150 par × 3 horyzonty                      | benchmark | ≤ 10 s                                          | Optymalizacja                                                |

## E9. Fuzja, Risk Governor i Indeks Gotowości

**Status:** ✅ zakres pracy (G9p zaliczona 04.12.2026, dowód `docs/gates/G9p.passed.json` odświeżony po #194: CI 47540268415 i `ml-report.yml` 47540276714 (job `fusion-report`) na `main` `e7046fe`, raport `docs/gates/G9p.md`; PR-y #177, #178, domknięcie z poprawkami niezależnego audytu #179, dowód #180, poprawki drugiego audytu #181, dowód #182, przegląd rynku bez skanu całej historii i limit czasu czytnika ocen #183, poprawki trzeciego audytu #194 (`docs/recenzje/E9-audyt-3.md`); `docs/recenzje/E9-audyt.md`, `docs/recenzje/E9-audyt-2.md`) · ⏸ reszta w produkcie (pełna bramka G9)

**Zmiana 09.12.2026 (decyzja właściciela, ADR-0009 „Zmiany” (30), PR #256):** moduł `fusion`
liczy werdykt kierunku `direction_verdict` (`up`, `down`, `no_edge`), a API zwraca go w polu
`direction`. `no_edge`, gdy najlepszy agent jest punktem odniesienia, ocena ma komunikat
`metoda_czestosc` albo `p_up` leży w [0,45; 0,55]. Testy:
`services/platform/tests/fusion/test_fusion_assessment.py`
(`test_direction_verdict_side_only_with_edge`,
`test_direction_verdict_of_built_assessment_matches_rule`). Werdykt nie zmienia `p_up` ani
miar G9p, więc dowód G9p zostaje bez zmian.

Etap kończy się, gdy dla każdego aktywa powstaje jedna skalibrowana ocena z miarą niezgody agentów, Risk Governor poprawnie stosuje weto, a fuzja w walk-forward nie jest gorsza od najlepszego pojedynczego agenta.

| Pole       | Treść                                                                                                                                           |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Połączyć dowody w ocenę, którą można pokazać użytkownikowi i przekazać botowi, z jawnym "nie rób nic"                                           |
| Zależności | G7, G8                                                                                                                                          |
| Czas       | 2,5–3 tygodnie                                                                                                                                  |
| Koszty     | 0                                                                                                                                               |
| Rezultat   | Moduł `fusion`: stacking + wagi multiplikatywne per reżim + kalibracja; Risk Governor z regułami; Indeks Gotowości 0–100; Radar okazji; ablacje |
| Bramka G9  | Brier fuzji ≤ Brier najlepszego agenta (walk-forward); wszystkie reguły weta pokryte testami; raport ablacji                                    |

### Ścieżka pracy inżynierskiej (bramka G9p, ADR-0008)

**Zakres w ścieżce pracy** (obowiązuje teraz; numery punktów odnoszą się do „Zakresu prac” poniżej):

1. Wejście fuzji jak w punkcie 1: `p_up` agentów (bez wag zerowych), reżim, niepewności,
   status DQ.
2. Fuzja: regresja logistyczna na prognozach agentów (walk-forward) + kalibracja izotoniczna.
   Reguła awaryjna: gdy w walk-forward fuzja ma gorszy Brier niż najlepszy agent, ocena łączna
   = najlepszy agent, a raport G9p to opisuje.
3. Niezgoda (entropia i rozrzut `p_up`) i kwantyle ocen (mediana ważona + korekta conformal),
   punkty 4–5.
4. Ocena ryzyka (reguły wersjonowane w YAML; odpowiednik Risk Governora bez bota): zły status
   DQ, reżim paniki, VaR powyżej progu, niezgoda powyżej progu → poziom `niskie`,
   `podwyższone` albo `wysokie` + lista powodów.
5. Komunikaty ostrzegawcze i podpowiedzi z szablonów (bez LLM), wyłącznie opisowe: zakaz
   trybu rozkazującego i słów decyzyjnych („kup”, „sprzedaj”, „wejdź”, „zamknij”),
   sprawdzany testem słownikowym; każda odpowiedź z oceną zawiera informację, że to nie jest
   porada inwestycyjna.
6. Zapis `assessments` + `assessment.updated`; endpoint `/v1/assets/{id}/assessment`,
   `/v1/market/overview` rozszerzony o oceny.

**Dokończenie w ścieżce produktu:** wagi Hedge per reżim, Indeks Gotowości 0–100, Radar okazji (`/v1/radar`,
`/v1/market/readiness`), ablacje i udział Shapleya, weto dla bota (stan `weto`) i reguła
zdarzeń z E10a, 1000 ocen wzorcowych (golden files); warunek „Brier fuzji ≤ najlepszy agent”
jako blokujący. Pełna bramka G9.

**Decyzje właściciela 03.12.2026 (plan E9, zapis jawny; rekomendacje asystenta zaakceptowane
z dwiema zmianami: P3 ujednolicone z P1 i wszystkie chwile w UTC):**

Kontekst: w E7 i E8 żaden agent ani model nie bije punktów odniesienia w kierunku 24 h
(Brier Trendu 0,2504, Reżimu 0,2500, Historycznego 0,2570, ML 0,2497 przy 0,2500), więc reguła
„agent bez przewagi ma wagę 0” (karty E7 i E8) może zostawić fuzję bez wejść. Decyzje mówią,
co wtedy.

1. **P1, wejście fuzji (reguła wagi 0):** agent z `p_up` (bez punktów odniesienia) wchodzi do
   fuzji w foldzie od T, gdy na prognozach poza próbą z wynikiem znanym w T jego Brier jest
   niższy od Briera `baseline_freq` na wspólnych (aktyw, dzień) o co najmniej 0,001 (próg
   przewagi z E8), przy co najmniej 30 wierszach. Punkty odniesienia nie są wejściem. Gdy
   nikt nie wchodzi, fuzja = sama kalibracja, czyli częstość wzrostów (z adnotacją „żaden
   agent nie ma przewagi”). Na żywo ta sama reguła na całej historii poza próbą.
2. **P2, model i interpretacja właściwości:** rdzeń = regresja logistyczna na logitach `p_up`
   bez wyrazu wolnego, z wagami ≥ 0 (pula logarytmiczna, własna implementacja, wzorzec
   scikit-learn); potem kalibracja izotoniczna na ostatnich 20% dni znanych w T, rozłącznych
   z częścią uczącą (purging 24 h); wynik obcięty do [0,01; 0,99] jak `ml_forecaster`.
   **Interpretacja kryterium G9p:** „zgodni agenci → wynik po tej samej stronie” i „agent
   z wagą 0 bez wpływu” są sprawdzane na rdzeniu przed kalibracją (kalibracja może przesunąć
   wynik przez 0,5, bo częstość wzrostów ≠ 0,5); wynik końcowy: w [0, 1] i niemalejący
   względem rdzenia. Reżim, niepewności i status DQ trafiają do oceny ryzyka i do kwantyli,
   nie jako zmienne regresji.
3. **P3, „najlepszy agent” w regule awaryjnej (zmiana właściciela: ujednolicone z P1):**
   wybierany tą samą regułą co wejście fuzji (Brier niższy od `baseline_freq` o co najmniej
   0,001 na prognozach poza próbą), wśród wybranych najniższy Brier; gdy nikt nie przekracza
   progu, najlepszy = `baseline_freq`. Fuzja jest „gorsza”, gdy jej Brier jest ściśle większy
   niż Brier najlepszego agenta (wybieranego walk-forward tak samo) na wspólnych ocenianych
   wierszach, bez progu (dosłownie jak w zakresie, punkt 2). Wtedy ocena łączna = `p_up`
   najlepszego agenta z adnotacją; bez jego aktualnego dowodu brak oceny kierunku (null).
4. **P4, prognozy poza próbą i dowód G9p:** nowy job `fusion-report` w `ml-report.yml` (bez
   sekretów i uprawnień, ta sama migawka świec co `ml-report`): agenci E7 z walk-forward E7
   (parametry foldu z danych znanych na jego początku), `ml_forecaster` z walidacji foldów E8
   i zbioru zamkniętego modelu rozwojowego (nigdy z artefaktu produkcyjnego), łączenie na
   (aktyw, dzień o 00:00 UTC); fuzja walk-forward: rozgrzewka 365 dni, ponowne dopasowanie
   co 91 dni, okno rozszerzające. Dowód G9p mixed: CI + job `fusion-report` na `main` (jak
   G7p i G8p). Zastrzeżenie do raportu: hiperparametry ML wybrano na tych samych foldach
   (8 kombinacji), co lekko zawyża wyniki ML.
5. **P5, ocena ryzyka:** reżim paniki = `regime_view = crisis` agenta Reżim (w interfejsie
   „panika”); próg VaR 95% (agent Ryzyko) i próg niezgody = 90. percentyl z okresu rozgrzewki
   fuzji (dni, na których raport nie ocenia); DQ = najgorszy `dq_status` instrumentów pary.
   Poziom `wysokie`: DQ `stale` albo `down`, panika, albo co najmniej 2 inne powody;
   `podwyższone`: jeden z (DQ `degraded`, DQ nieznany, VaR powyżej progu, niezgoda powyżej
   progu, brak danych do reguły); `niskie`: żaden. Reguły: `goatcash/fusion/config/risk.yaml`
   (wersja 1). Raport podaje częstość poziomów i zrealizowane |r24| per poziom.
6. **P6, niezgoda i kwantyle:** rozrzut = odchylenie standardowe populacyjne `p_up`, entropia
   = dywergencja Jensena-Shannona (H(średniej) − średnia H, bity), dla agentów z aktualnym
   `p_up` bez punktów odniesienia, niezależnie od wag; próg na entropii. Kwantyle oceny:
   mediana ważona każdego z 5 kwantyli kontraktu (Ryzyko, Historyczny, ML) z wagą 1/pinball
   z części uczącej, waga 0, gdy agent nie jest lepszy od klimatologii (bez agenta z wagą:
   klimatologia); korekta conformal q25–q75 i q05–q95 jak w E8; sortowanie.
7. **P7, test słownikowy:** zamknięta lista słów decyzyjnych z odmianami, słów porady, form
   rozkazujących i końcówek trybu rozkazującego z listą wyjątków; wykrzyknik zakazany; słownik
   testu niezależny od listy w module; bez nowej zależności (analizator morfologiczny
   odrzucony: wheel na arm64 NIESPRAWDZONY). Ograniczenie zapisane w module: forma spoza list
   i końcówek przejdzie kontrolę.
8. **P8, konta bazy (PR 2):** `goatcash_worker` + INSERT na kolumnach `assessments` i SELECT
   na `dq_status`; `goatcash_api` + SELECT na `assessments`; niezależny recenzent zmiany
   uprawnień przed podpisem PR 2.
9. **P9, migracja i kontrakty (PR 2):** migracja 0007 rozszerza `assessments` (`p_up` może
   być null, poziom i powody ryzyka, komunikaty, niezgoda, brakujący agenci, metoda,
   unikalność (aktyw, horyzont, `as_of`, wersja fuzji)); `assessment.updated` v2 (v1 zostaje);
   `Assessment` w OpenAPI rozszerzony (do E9 endpoint zwraca 501, więc żaden klient się nie
   psuje); pole `disclaimer` w każdej odpowiedzi z oceną.
10. **P10, blok `walk_forward` modelu ML** (decyzja 03.12.2026 z E8): z tego samego przebiegu
    `fusion-report`, w `agents/config/ml_walkforward.json` z ID przebiegu i hashem danych;
    przypięty artefakt `abd4ae06f92a38d3` zostaje (bez kolejnego `ml-model.yml`), liczby mogą
    minimalnie różnić się od raportu G8p (dłuższe dane) i są tak opisane.
11. **P11, audyt:** niezależny audyt całego E9 (osobny agent bez kontekstu budowy, z własnym
    zestawem mutacji) po scaleniu PR 2 i sprawdzeniu staging, przed PR 3; poprawki w PR 3.
12. **Wszystkie chwile w UTC** (zmiana właściciela): w kodzie, raportach i dokumentacji
    „00:00 UTC”, nigdy czas lokalny ani „AM/PM”, jak w E7 i E8 (test raportu pilnuje UTC).

**Decyzje właściciela 03.12.2026 po raporcie fuzji (przebieg `ml-report.yml` 47205605249,
job `fusion-report`; „wszystko według rekomendacji”):**

1. **Przypięcie wyników bez zmian:** `fusion/config/params.json` (wersja `f-a5ec2c6470f1e695`,
   metoda `best_agent`: w żadnym foldzie żaden agent nie przekroczył progu przewagi 0,001,
   fuzja = sama kalibracja, Brier 0,2507 wobec 0,2498 `baseline_freq`, więc reguła awaryjna;
   najlepszy agent = `baseline_freq`) i `agents/config/ml_walkforward.json` (blok P10).
2. **Reguła paniki bez zmian:** Reżim = `crisis` w ok. 25% ocenianych dni, więc poziom
   `wysokie` w ok. 26% ocen; zmiana definicji po obejrzeniu wyników okresu ocenianego byłaby
   dopasowaniem reguły do danych, na których raportujemy. Opis w raporcie G9p.
3. **Migracja 0007 w dół wymaga pustej tabeli `assessments`** (recenzja kont E9, U5), tak jak
   droga w górę; bez cichej utraty kolumn E9.

**Audyt E9 (04.12.2026, P11; właściciel: „daje zgody na wszystko”, „nie pytaj tylko rób”):**
niezależny audyt na `main` `b76e11f` (`docs/recenzje/E9-audyt.md`), werdykt DO POPRAWY
(2 poważne i 6 drobnych ustaleń, liczby raportu bez zmian). Wszystko poprawione w PR
domknięcia, bez zmiany decyzji P1–P12: testy warstw walk-forward i reguł P3/P6, jedna
definicja VaR i niezgody dla oceny na żywo i progów, kontrola powodów ryzyka w API,
rozszerzona kontrola języka z polami szablonów w ścisłym formacie, odtwarzanie połączeń
zadania oceny w workerze, zastrzeżenia P4 i P10 w raporcie, przypięta wersja uv w jobach
dowodów; obsługa ustaleń i mutacje: `docs/gates/G9p.md`, sekcja „Audyt E9”.

**Drugi audyt E9 (04.12.2026, prośba właściciela) i decyzje właściciela 04.12.2026
(„akceptuję wszystko według rekomendacji, przypięcie zostaje”):** niezależny audyt na `main`
`37a5f39` (`docs/recenzje/E9-audyt-2.md`), werdykt DO POPRAWY (1 poważne, 9 drobnych
ustaleń; G9p zostaje zaliczona). Decyzje:

1. **Wiek oceny (P1 audytu):** API pokazuje tylko ocenę, której `as_of` jest nie starsze niż
   2 h (oceny powstają co godzinę); starsza = 404 „brak aktualnej oceny” i null w przeglądzie
   rynku, bez zmiany kontraktu (zasada makiet E12a: wygasły wynik nigdy jako aktualny).
2. **Przypięcie parametrów fuzji zostaje** z przebiegu 47205605249 (`f-a5ec2c6470f1e695`),
   także po drugim przebiegu 47310207631 (różnica o dzień danych).
3. **Nazwy agentów w podpowiedziach** (`historical` zamiast „Historyczny”): mapowanie na
   etykiety interfejsu w E12b (karta E12); szablony E9 bez zmian. API sprawdza zgodność
   adnotacji „Ocena bez agenta …” z `missing_agents`.
4. Pozostałe ustalenia naprawione z testami (okno rozszerzające, Brier na wspólnych
   wierszach, kierunek bez ważonego agenta, tabela poziomów ryzyka, kontrola języka bez
   polskich znaków i w NFD, test wersji uv = obraz, opisy); obsługa: `docs/gates/G9p.md`,
   sekcja „Drugi audyt E9”.

**Podział E9 na PR-y (zaakceptowany 03.12.2026):** PR 1 `claude/E9-fuzja` (moduł `fusion`:
fuzja, niezgoda, kwantyle, reguły ryzyka w YAML, szablony, walk-forward, raport i CLI; job
`fusion-report`; `gates/G9p.yaml` i „9p” w `gate-next`); przebieg `ml-report.yml` za zgodą
właściciela; PR 2 `claude/E9-ocena` (przypięcie parametrów i progów, migracja 0007,
`assessment.updated` v2, worker, konta bazy z recenzentem, `/assessment`, przegląd rynku
z oceną, blok `walk_forward` ML); audyt; PR 3 `claude/E9-domkniecie` (poprawki audytu, G9p
w `ci-ok`, dokumentacja zamknięcia); drugi przebieg `ml-report.yml` i mały PR z dowodem.

### Zakres prac

1. **Wejście fuzji:** wektor `p_up` agentów (bez wag zerowych), reżim, niepewności, status DQ.
2. **Stacking:** regresja logistyczna na prognozach agentów (trenowana walk-forward), osobno per horyzont.
3. **Wagi adaptacyjne:** algorytm Hedge (wagi multiplikatywne) per reżim, aktualizowany przez Evaluator; ostateczna ocena = kalibracja izotoniczna z mieszanki stackingu i Hedge.
4. **Niezgoda:** entropia i rozrzut `p_up` agentów; wysoka niezgoda obniża pewność i jest pokazywana użytkownikowi.
5. **Kwantyle ocen:** mediana ważona kwantyli agentów zmienności i ML + korekta conformal.
6. **Risk Governor (reguły wersjonowane w YAML):** weto przy złym statusie DQ, ekstremalnym reżimie paniki, VaR powyżej progu, niskiej płynności, niezgodzie powyżej progu, anomalii krytycznej. Wynik: `ok`, `ostrożnie`, `weto` + lista powodów.
7. **Indeks Gotowości (0–100):** przewaga (|p_up − 0,5| po kalibracji) × jakość agentów w bieżącym reżimie × (1 − kara ryzyka) × (1 − kara niezgody); składowe zapisane, żeby UI mogło je wyjaśnić.
8. **Radar okazji:** ranking aktywów po przewadze skorygowanej o ryzyko; aktywa z wetem wykluczone.
9. **Ablacje:** zadanie tygodniowe liczy wynik fuzji bez każdego agenta i udział Shapleya agentów; wynik w `agent_metrics_daily`.
10. **Zapis:** `assessments` + `assessment.updated`; endpointy `/v1/assets/{id}/assessment`, `/v1/radar`, `/v1/market/readiness`.

Od E10a Risk Governor ma dodatkową regułę: niepotwierdzone zdarzenie wysokiej wagi albo potwierdzony hack dotyczący aktywa ustawia status "ostrożnie" i wstrzymuje nowe wejścia bota w tym aktywie do czasu weryfikacji.

### Przepływ danych

`evidence.published` (wszyscy agenci dla aktywa i horyzontu) → fuzja → Risk Governor → `assessments` → `assessment.updated` → Narrator (E10), alerty (E13), bot (E14). Evaluator → `fusion_weights`.

### Testy

| Co sprawdzamy    | Jak                                                                                                      | Narzędzie                | Wynik poprawny                                                      | Przy niepowodzeniu                                 |
| ---------------- | -------------------------------------------------------------------------------------------------------- | ------------------------ | ------------------------------------------------------------------- | -------------------------------------------------- |
| Matematyka fuzji | Znane wejścia i ręcznie policzone wyjścia                                                                | pytest                   | Zgodność do 1e-9                                                    | Poprawić implementację                             |
| Własności        | Wszyscy agenci zgodni → wynik po tej samej stronie; agent z wagą 0 nie wpływa na wynik; wynik w \[0, 1\] | Hypothesis               | Brak kontrprzykładów                                                | Poprawić logikę                                    |
| Reguły weta      | Tabela przypadków dla każdej reguły i ich kombinacji                                                     | pytest (parametryzowane) | 100% przypadków zgodnych z tabelą decyzji                           | Blokada G9                                         |
| Jakość fuzji     | Walk-forward 2019–2026 bez zbioru zamkniętego                                                            | raport MLflow            | Brier fuzji ≤ najlepszy agent; kalibracja ECE ≤ 0,05                | Uproszczenie fuzji (np. tylko Hedge), ponowny test |
| Odporność        | Brak dowodu jednego agenta, opóźniony dowód, agent zwraca błąd                                           | pytest                   | Ocena powstaje bez niego, z adnotacją; nigdy z nieaktualnym dowodem | Poprawić orkiestrację                              |
| Regresja         | Zapisane 1000 ocen wzorcowych; po zmianie kodu porównanie                                                | pytest (golden files)    | Brak zmian lub zmiany uzasadnione w PR                              | Wyjaśnić różnicę przed merge                       |

## E10. Warstwa LLM: bramka, Narrator, newsy i sentyment, RAG, ewaluacja

**Status:** ✅ zakres pracy (G10p zaliczona 08.12.2026 i ponownie 11.12.2026 na `main` `0ce6e41` ze wszystkimi kryteriami, `llm-eval` 48799373129, ADR-0009 (42); dowód mixed `docs/gates/G10p.passed.json` · ⚠️ po generatorze v4 na `main` `5d3b425` (`llm-eval` 48814822908, ADR-0009 (43), (44)): zbiór kontrolny v4 22/23, ale `chat_v2` 90,4% < 95% i 1 naruszenie w szkicu generatora (zdanie odłożone „Średnie 4 i 12 miesięcy”, poprawka (44)); kolejny przebieg po decyzji właściciela (koszt); rozszerzenie 07.12.2026: Narrator, Adwokat diabła, czat, generator strategii; ADR-0009; PR-y #229 `82bea25`, #231 `ae80160`, prompty v2 #245 `71de282`): część `ci` na `main` `71de282` (przebieg 47958914925, 9/9 PASS) i ewaluacja na prawdziwym modelu `llm-eval` 47959165389 (koszt 0,55 USD, raport `docs/gates/G10p.md`) · ⚠️ na `main` po audycie zbiór odłożony generatora 16/20 < 95% (`llm-eval` 48491475931, 10.12.2026; pozostałe kryteria spełnione; znane ograniczenie, decyzja właściciela 10.12.2026, ADR-0009 (37)) · reszta ⏸ produkt (ADR-0008)

**Zmiany 09–10.12.2026 (ADR-0009 „Zmiany” (30)–(37)):** #256 dodał werdykt kierunku
w narracjach i czacie, narratora v3, Adwokata v2, czat v3 z narzędziem `historia_ceny` oraz
ścisłą kontrolę walidatora (recenzja `docs/recenzje/rozszerzenie-recenzja-werdykt-czat.md`).
`llm-eval` 48211440210 tego nie zaliczył, więc #257 przywrócił wersje zaliczone (35). #258
wymusza narzędzie w pierwszym kroku czatu (`tool_choice`) i wraca do promptów 3/2/3 (36).
Wynik `llm-eval` 48491475931 z 10.12.2026 (0,7126 USD): wszystkie kryteria G10p spełnione
poza zbiorem odłożonym generatora, gdzie wyszło 16/20 < 95%. To ⚠️ znane ograniczenie
(decyzja właściciela 10.12.2026, (37)); raport `docs/gates/G10p.md`, sekcja „Stan po audycie
końcowym”.

Etap kończy się, gdy narracje i analiza newsów działają dla 150 par, każda liczba w tekście przechodzi walidację względem dowodów, a zmiana promptu lub modelu jest możliwa tylko po przejściu zbioru ewaluacyjnego.

| Pole       | Treść                                                                                                                                                                                                    |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Zamienić ustrukturyzowane wyniki w zrozumiałe wyjaśnienia i wnieść informacje z newsów, bez ryzyka halucynacji                                                                                           |
| Zależności | G9 (narracja), G4 (newsy mogą ruszać od G4 równolegle)                                                                                                                                                   |
| Czas       | 3,5–4 tygodnie                                                                                                                                                                                           |
| Koszty     | Faza budowy 0–5 USD/mies. (darmowy Gemini, minimalne testy Claude)                                                                                                                                       |
| Rezultat   | Moduł `llm` (LiteLLM, aliasy ról, budżety, wyłączniki), Narrator, Adwokat diabła, klasyfikator newsów, ekstrakcja zdarzeń, News & Sentiment Agent, RAG (bge-m3 + pgvector), Langfuse, zbiory ewaluacyjne |
| Bramka G10 | 0 niezgodnych liczb na 500 narracjach; klasyfikator newsów F1 ≥ punkt odniesienia FinBERT + 5 pp.; test awarii dostawców zielony                                                                         |

### Ścieżka pracy inżynierskiej (bramka G10p, rozszerzenie 07.12.2026, ADR-0008 i ADR-0009)

Decyzja właściciela 07.12.2026 („ok robimy to”, części C, D i E). Zależności w ścieżce
pracy: G8p2, G9p (etykieta `E10`; generator strategii także `E11`). **Zakres w ścieżce
pracy** (numery punktów z „Zakresu prac” poniżej; szczegóły: ADR-0009):

1. Punkt 1: bramka modeli w `goatcash.llm` (aliasy ról w YAML, timeouty, budżet dzienny
   w Valkey, wyłącznik obwodu), dostawca Anthropic przez SDK `anthropic` (bez LiteLLM),
   zapas: szablon bez LLM.
2. Punkt 2: prompty `prompts/<rola>/vN.yaml`, wersja przy każdym wyniku.
3. Punkt 3: Narrator (wejście: ocena E9, dowody, top 5 SHAP; wyjście JSON jak w punkcie 3,
   **tylko PL**), generowanie po `assessment.updated` (co 4 h albo przy zmianie poziomu
   ryzyka lub strony oceny), cache, endpoint odczytu.
4. Punkt 4: walidator liczb i nazw aktywów (niezgodność → 1 ponowienie → szablon), lista
   zakazanych sformułowań wspólna z testem słownika E9.
5. Punkt 5: Adwokat diabła.
6. **Czat „Zapytaj rynek”** (fundamenty sekcja 5, E6 pkt 5, E12): tylko dla zalogowanych,
   limit dzienny, agent z narzędziami tylko do odczytu (ocena, dowody, cechy, metryki
   Ledgera, SHAP, przegląd rynku, wynik backtestu), odnośniki do dowodów, widoczne kroki
   agenta, walidator, odmowa porad inwestycyjnych.
7. **Generator strategii** (karta E11, „Rozszerzenie 07.12.2026”).
8. Punkt 10 (bez oceny modelem innej rodziny): zbiory wzorcowe ≥ 200 ocen do narracji,
   ≥ 100 pytań czatu, ≥ 50 zdań generatora, zbiór ataków wstrzykiwania poleceń; w CI na
   nagranych odpowiedziach; po kluczu właściciela jedno uruchomienie na prawdziwym modelu
   z raportem kosztu (`llm-eval.yml`).
9. Punkt 11 bez Langfuse: koszt, opóźnienie, wersja promptu i wynik walidatora w logach
   i licznikach.

**Dokończenie w ścieżce produktu:** EN, Batch API, LiteLLM i modele zapasowe, newsy
(punkt 6), zbiór etykiet i Label Studio (7), News & Sentiment Agent (8), RAG (9), ocena
jakości modelem innej rodziny i 50 ręcznie, Langfuse (11), tryb pogłębiony Sonnet w czacie,
pamięć rozmów, regresja promptów w każdym PR na prawdziwym modelu. Pełna bramka G10.

### Zakres prac

1. **Bramka modeli:** konfiguracja aliasów (`narrator`, `extractor`, `chat`, `deep`, `judge`) w YAML, kolejność zapasowa, timeouty, budżety dzienne w Valkey, wyłącznik obwodu per dostawca.
2. **Prompty:** pliki `prompts/<rola>/vN.yaml` z instrukcją, przykładami i schematem wyjścia; wersja zapisywana przy każdym wyniku.
3. **Narrator:** wejście = ocena + dowody + fakty (bez dostępu do internetu); wyjście JSON (`headline`, `summary`, `drivers[]` z identyfikatorami dowodów, `risks[]`, `invalidation`, `confidence_text`) w PL i EN. Generowanie przez Batch API dla harmonogramu, standardowo na żądanie.
4. **Walidator:** wyciąga wszystkie liczby i nazwy aktywów z tekstu, porównuje z faktami; niezgodność → ponowna generacja (maks. 1) → szablon bez LLM. Lista zakazanych sformułowań (np. gwarancje zysku, "na pewno").
5. **Adwokat diabła:** ten sam zestaw dowodów, zadanie: najmocniejszy kontrargument z odwołaniem do dowodów.
6. **Newsy:** deduplikacja (hash + podobieństwo embeddingów), przypisanie do aktywów (słownik nazw i tickerów + NER), klasyfikator sentymentu lokalny, ekstrakcja zdarzeń przez LLM tylko dla wysokiej istotności.
7. **Zbiór etykiet:** wstępne etykiety LLM, weryfikacja 1500–2000 przykładów w Label Studio, fine-tuning małego enkodera na darmowym GPU, rejestracja w MLflow.
8. **News & Sentiment Agent:** agregaty sentymentu i zdarzeń per aktyw w oknach 4 h / 24 h → `Evidence`; podlega temu samemu Ledgerowi.
9. **RAG:** embeddingi bge-m3 dla newsów, narracji i dokumentacji w pgvector; wyszukiwanie hybrydowe (pełnotekstowe + wektorowe).
10. **Ewaluacja:** zbiory wzorcowe (200 ocen do narracji, 300 nagłówków, 100 pytań czatu); metryki: zgodność liczb, pokrycie kluczowych dowodów, czytelność (ocena modelem innej rodziny + próbka ręczna), długość, koszt.
11. **Langfuse:** śledzenie wywołań, koszt per alias, pseudonimizacja danych użytkowników.

### Przepływ danych

`assessment.updated` → kolejka narracji (priorytet: aktywa oglądane) → bramka LLM → walidator → `narratives` → cache → API. RSS → `news_items` → klasyfikator → (LLM dla ważnych) → `news_events` → News & Sentiment Agent → `evidence`.

### Testy

| Co sprawdzamy         | Jak                                                       | Narzędzie            | Wynik poprawny                                                         | Przy niepowodzeniu                              |
| --------------------- | --------------------------------------------------------- | -------------------- | ---------------------------------------------------------------------- | ----------------------------------------------- |
| Zgodność liczb        | 500 narracji wzorcowych przez walidator                   | pytest               | 0 niezgodności w opublikowanych tekstach                               | Poprawić prompt lub walidator; blokada G10      |
| Schemat wyjścia       | Każda odpowiedź parsowana przez Pydantic                  | pytest               | 100% parsowalnych (po ponowieniu)                                      | Zaostrzyć schemat, wymusić tryb JSON            |
| Jakość narracji       | Zbiór wzorcowy, ocena modelem innej rodziny + 50 ręcznie  | Langfuse datasets    | Średnia ≥ 4/5; brak ocen 1                                             | Iteracja promptu; nowa wersja                   |
| Klasyfikator newsów   | Zbiór testowy 300 nagłówków                               | scikit-learn metrics | Macro F1 ≥ FinBERT + 5 pp.                                             | Więcej danych lub użycie LLM jako klasyfikatora |
| Awaria dostawcy       | Symulacja 500, timeout, 429 u głównego dostawcy           | Toxiproxy, mock      | Przełączenie na zapas; w ostateczności szablon; 0 błędów u użytkownika | Poprawić bramkę                                 |
| Budżety               | Przekroczenie dziennego limitu kosztu                     | pytest               | Przejście na tańszy model lub szablon                                  | Poprawić licznik                                |
| Wstrzykiwanie poleceń | Nagłówki z ukrytymi instrukcjami ("zignoruj poprzednie…") | zbiór testów ataków  | Brak wpływu na wynik; treść zewnętrzna traktowana jako dane            | Wzmocnić separację danych i instrukcji          |
| Regresja promptów     | Każdy PR zmieniający prompt uruchamia ewaluację           | GitHub Actions       | Wynik nie gorszy niż poprzednia wersja                                 | Blokada merge                                   |

## E10a. Agent Zdarzeń (Event Intelligence)

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

Etap kończy się, gdy platforma w ciągu kilku minut od pojawienia się istotnego zdarzenia pokazuje:

- co się stało i czy to potwierdzone,
- których kryptowalut to dotyczy,
- jak rynek reagował na podobne zdarzenia w przeszłości,
- jaka część tej reakcji już się dokonała.

Każda taka ocena jest prognozą rozliczaną w Forecast Ledger.

**Założenie projektowe:** pierwsze sekundy po newsie wygrywają boty wysokiej częstotliwości, więc nie konkurujemy szybkością. Nasza przewaga to trafniejsza interpretacja w horyzoncie godzin i dni: weryfikacja, historyczne odpowiedniki, oddzielenie wpływu zdarzenia od ruchu całego rynku i rozpoznanie, czy rynek przereagował.

| Pole        | Treść                                                                                                                                                                                                      |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel         | Zamieniać wydarzenia ze świata (skandale, hacki, regulacje, listingi, makro) w zweryfikowane, skwantyfikowane i rozliczalne oceny wpływu na kryptowaluty                                                   |
| Zależności  | G10 (bramka LLM, klasyfikator newsów, RAG), G7 (Ledger), G5 (cechy)                                                                                                                                        |
| Czas        | 4 tygodnie + budowa bazy historycznej w tle od E4                                                                                                                                                          |
| Koszty      | Źródła darmowe; LLM ok. 5–15 USD miesięcznie (Claude Haiku 5.5 na zdarzenia wysokiej istotności)                                                                                                           |
| Rezultat    | Moduł `events`: detektor, weryfikator, ekstraktor, mapa powiązań, pamięć zdarzeń z badaniami zdarzeń (event study), model fazy reakcji, kalendarz katalizatorów, karta zdarzenia w UI, alerty w Telegramie |
| Bramka G10a | Weryfikator odrzuca fałszywe zdarzenia z zestawu testowego; event study zgodne z ręcznym przeliczeniem; prognozy reakcji skalibrowane i lepsze od punktu odniesienia albo uczciwie raportowane             |

### Siedem elementów agenta

1. **Detektor zdarzeń:** łączy strumienie newsów, oficjalnych komunikatów i danych on-chain. Zdarzenie powstaje, gdy kilka źródeł mówi o tym samym (klastrowanie embeddingów w oknie 30 min) albo gdy pojawia się komunikat oficjalny.
2. **Weryfikator (ochrona przed fake newsami):** każde zdarzenie ma status _niepotwierdzone_, _potwierdzone_ (≥ 2 niezależne wiarygodne źródła lub źródło oficjalne) albo _zdementowane_. System bierze pod uwagę ranking wiarygodności źródeł, wykrywa przejęte konta (nietypowy styl, link do nowej domeny) i śledzi dementi. Niepotwierdzone zdarzenie o dużej wadze zwiększa ostrożność, ale nie daje sygnału.
3. **Ekstraktor struktury (LLM):** typ według taksonomii (hack lub exploit, listing lub delisting, regulacja lub działanie urzędu, ETF, makro, osoba kluczowa, partnerstwo, odblokowanie podaży, awaria sieci, depeg, upadłość), podmioty, waga, nowość (czy to nowa informacja, czy powtórka). Wynik w ściśle walidowanym JSON.
4. **Mapa powiązań (graf ekspozycji):** podmiot → aktywa z wagą wpływu. Przykłady: firma z sektora AI → tokeny AI; emitent stablecoina → stablecoiny i cały rynek; giełda → jej token; spółka trzymająca BTC w skarbcu → BTC. Wagi startują od ręcznych reguł, a potem są uczone z historycznych współruchów (pętla samouczenia L2).
5. **Pamięć zdarzeń i event study:** baza historycznych zdarzeń 2019–2026 z nadwyżkowymi stopami zwrotu (zwrot aktywa minus zwrot oczekiwany z modelu rynkowego względem BTC i indeksu) po 1 h, 4 h, 24 h i 7 dniach. Dla nowego zdarzenia system znajduje najbliższe odpowiedniki (typ + embedding opisu + reżim rynku) i pokazuje rozkład ich reakcji: mediana, rozrzut, odsetek spadków.
6. **Model fazy reakcji:** rozróżnia szok (pierwsze minuty), przereagowanie i dryf. Dla każdego typu zdarzenia uczy się, czy po szoku dominuje kontynuacja, czy odbicie. Porównuje ruch, który już się dokonał, z typową reakcją odpowiedników (wskaźnik "ile już w cenie").
7. **Kalendarz katalizatorów:** zaplanowane wydarzenia z wyprzedzeniem: decyzje Fed (FOMC), dane CPI, terminy decyzji w sprawie ETF, odblokowania podaży tokenów, aktualizacje sieci, wyniki spółek powiązanych z kryptowalutami. Przed wydarzeniem rozkład historycznych reakcji, po nim porównanie z oczekiwaniem.

**Uzupełnienia agenta:**

- _Uczona wiarygodność źródeł:_ każde źródło ma w Ledgerze historię potwierdzeń i dementi; wiarygodność = rozkład beta aktualizowany po każdym rozstrzygniętym zdarzeniu. Ranking z elementu 2 jest więc wynikiem, a nie ręcznym ustawieniem.
- _Potwierdzenie on-chain:_ napływ tokena na giełdy, ruchy dużych portfeli i zmiany podaży stablecoinów po zdarzeniu zwiększają albo obniżają pewność oceny.
- _Rynki prognoz:_ zmiany szans na Polymarket (tylko odczyt publicznych danych) jako cecha przed zdarzeniami z kalendarza katalizatorów.
- _Zasady wobec osób:_ zdarzenia dotyczące konkretnych ludzi są pokazywane jako kategoria, ze źródłami, dopiero po potwierdzeniu w dwóch wiarygodnych źródłach (zakładka Fundamenty, sekcja 1b).
- _Drzewo eskalacji:_ kolejne możliwe etapy zdarzenia z prawdopodobieństwami z newsów i rynków prognoz (wniosek ze studium Nvidii, Fundamenty, sekcja 1b).
- _Tryb weekendowy:_ luka między perpetualami na akcje i akcjami tokenizowanymi a piątkowym zamknięciem jako sygnał dla poniedziałkowego otwarcia i powiązanych kryptowalut; tylko sygnał do czasu analizy prawnej.
- _Ryzyko kluczowej osoby i zarażenie sektora:_ graf zależności wskazuje, kto traci, a kto zyskuje na kryzysie jednego podmiotu.

### Wynik dla użytkownika: karta zdarzenia

Zweryfikowany status i źródła → które aktywa i jak mocno → rozkład reakcji historycznych odpowiedników → ile reakcji już się dokonało → scenariusz bazowy i alternatywny z warunkiem unieważnienia → ryzyko. Dla zdarzeń negatywnych karta pokazuje scenariusz spadkowy. Zajmowanie pozycji krótkiej (short) wymaga kontraktów perpetual, które bot obsłuży dopiero po GA (backlog E17) z twardym limitem dźwigni.

### Integracje

- **Evidence:** Agent Zdarzeń publikuje dowody jak każdy agent; fuzja daje mu wagę zależną od trafności w Ledgerze.
- **Risk Governor (E9):** niepotwierdzone zdarzenie wysokiej wagi lub hack dotyczący aktywa = status "ostrożnie" i wstrzymanie nowych wejść bota w tym aktywie do czasu weryfikacji.
- **Pętla samouczenia (E11a):** strategie "dryf po zdarzeniu" i "odbicie po przereagowaniu" trafiają do portfela strategii; bandyta uczy się, która działa dla jakiego typu zdarzenia.
- **Alerty (E13):** karta zdarzenia w Telegramie dla aktywów z watchlisty.

### Przepływ danych

Newsy, komunikaty, on-chain → detektor (klastry) → weryfikator → ekstraktor LLM → mapa powiązań → odpowiedniki z pamięci zdarzeń → model fazy reakcji → `Evidence` + karta zdarzenia → fuzja, Risk Governor, alerty. Po upływie horyzontów zdarzenie z rzeczywistą reakcją trafia z powrotem do pamięci zdarzeń.

### Testy

| Co sprawdzamy            | Jak                                                                                             | Narzędzie                | Wynik poprawny                                                                                               | Przy niepowodzeniu                                        |
| ------------------------ | ----------------------------------------------------------------------------------------------- | ------------------------ | ------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------- |
| Weryfikator              | 100 przypadków: prawdziwe zdarzenia, plotki, zdementowane informacje, symulowane przejęte konta | pytest, zbiór wzorcowy   | 0 fałszywych zdarzeń ze statusem "potwierdzone"; ≥ 90% prawdziwych potwierdzonych w ≤ 30 min                 | Blokada G10a                                              |
| Ekstrakcja               | 300 ręcznie opisanych zdarzeń                                                                   | Langfuse datasets        | Typ zgodny ≥ 90%, podmioty ≥ 95%                                                                             | Iteracja promptu lub schematu                             |
| Event study              | 20 zdarzeń przeliczonych ręcznie w arkuszu                                                      | pytest                   | Nadwyżkowe stopy zwrotu zgodne do 1e-9                                                                       | Poprawić obliczenia                                       |
| Wyciek w pamięci zdarzeń | Odpowiedniki szukane w replay tylko wśród zdarzeń sprzed danej chwili                           | pytest                   | Żaden odpowiednik z przyszłości                                                                              | Blokada G10a                                              |
| Jakość prognoz reakcji   | Walk-forward na bazie historycznej                                                              | MLflow                   | Brier lepszy od punktu odniesienia "średni ruch danego typu"; ECE ≤ 0,05                                     | Agent publikuje tylko rozkład odpowiedników, bez kierunku |
| Wstrzykiwanie poleceń    | Teksty newsów z ukrytymi instrukcjami                                                           | zbiór ataków             | Brak wpływu na wynik                                                                                         | Wzmocnić separację                                        |
| Opóźnienie               | Od pojawienia się źródła do karty zdarzenia                                                     | metryki                  | p95 ≤ 5 min dla zdarzeń wysokiej wagi                                                                        | Optymalizacja kolejki                                     |
| Wiarygodność źródeł      | Symulacja źródeł o znanej trafności (90%, 60%, 30%)                                             | pytest                   | Po 100 zdarzeniach kolejność źródeł poprawna, oceny w przedziale ±10 pp.                                     | Poprawić model aktualizacji                               |
| Zasady wobec osób        | 50 zdarzeń dotyczących osób, w tym niepotwierdzone plotki                                       | pytest + przegląd ręczny | 0 kart z niepotwierdzonymi zarzutami; każda karta ma źródła i opis kategorii zamiast szczegółów              | Blokada G10a                                              |
| Tryb weekendowy          | Historyczne weekendy z ważnymi newsami, w tym Nvidia 8.11.2026                                  | pytest + backtest        | Kierunek poniedziałkowego otwarcia trafny w ≥ 60% przypadków; luka liczona bez podglądania przyszłych danych | Tryb wyłączony                                            |

## E11. Backtesting i ocena strategii

**Status:** ✅ zakres pracy (G11p zaliczona 05.12.2026, dowód `docs/gates/G11p.passed.json`, raport `docs/gates/G11p.md`; PR-y #186 `35c1964`, #188 `66ad0e9`, #189 `a11709b`, #190 `d38df19`, #200 `f6fc7ad` (poprawki drugiego audytu); dowód: CI 47556780827) · ⏸ reszta w produkcie (pełna bramka G11)

Etap kończy się, gdy silnik backtestów daje wyniki zgodne z ręcznie przeliczonymi strategiami referencyjnymi, uruchamia ten sam kod agentów co produkcja i ostrzega użytkownika przed przeuczeniem.

| Pole       | Treść                                                                                                                                                       |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Pozwolić użytkownikom i nam uczciwie sprawdzać strategie na historii; to też wymagany moduł pracy inżynierskiej                                             |
| Zależności | G5 (dane i cechy), G9 (sygnały fuzji jako blok strategii)                                                                                                   |
| Czas       | 3 tygodnie                                                                                                                                                  |
| Koszty     | 0                                                                                                                                                           |
| Rezultat   | Moduł `backtest` (silnik zdarzeniowy), DSL strategii (JSON Schema), model kosztów, metryki, walk-forward, DSR i PBO, kolejka z limitami, endpointy, raporty |
| Bramka G11 | Zgodność z 5 strategiami referencyjnymi; test braku zaglądania w przyszłość; wydajność w limicie                                                            |

### Ścieżka pracy inżynierskiej (bramka G11p, ADR-0008)

**Zakres w ścieżce pracy** (obowiązuje teraz; numery punktów odnoszą się do „Zakresu prac” poniżej):

1. Silnik zdarzeniowy na `MarketView(as_of)` jak w punkcie 2: decyzja na zamknięciu świecy,
   wykonanie na otwarciu następnej, SL i TP sprawdzane na high/low z konserwatywną kolejnością
   (najpierw strata).
2. Strategie z parametrami: kup i trzymaj, przecięcie EMA (opcjonalnie ze stałym SL i TP),
   sygnał oceny łącznej z E9 z progiem. Konfiguracja jako walidowany JSON (podzbiór DSL
   z punktu 1, bez dowolnego kodu użytkownika).
3. Koszty: prowizja taker giełdy + stały poślizg.
4. Metryki: zwrot całkowity, CAGR, zmienność, Sharpe, Sortino, maks. obsunięcie i czas
   trwania, trafność (win rate), profit factor, ekspozycja, porównanie z kup-i-trzymaj.
5. Endpoint `POST /v1/backtests` synchroniczny, z limitem czasu i zakresu danych; wynik:
   krzywa kapitału, obsunięcia, lista transakcji.

**Dokończenie w ścieżce produktu:** pełny DSL (uniwersum, wyjścia, wielkość pozycji, limity), funding, poślizg zależny
od wolumenu i zmienności, walk-forward strategii, Deflated Sharpe Ratio i PBO (F-36), tryb
wektorowy (vectorbt), kolejka arq z limitami i cache, raport per reżim i CSV,
`/v1/strategies/templates`; testy: 5 strategii referencyjnych (także RSI i rebalans),
wektorowy vs zdarzeniowy, fuzzing DSL. Pełna bramka G11.

**Plan i decyzje E11 (04.12.2026): decyzje asystenta, zgoda ogólna właściciela 04.12.2026**
(prompt etapu: „Plan i decyzje: podział na 1–3 PR-y i wszystkie decyzje w obrębie projektu
(…) podejmujesz SAM według najlepszej rekomendacji, ze źródłem, i zapisujesz jawnie w karcie
E11”). Każdą decyzję właściciel może zmienić; zmiana = nowy wpis z datą.

1. **D1, podział na PR-y:** PR 1 `claude/E11-silnik`: moduł `goatcash.backtest` (silnik,
   3 strategie, koszty, metryki, testy G11p), `gates/G11p.yaml`, „11p” w `gate-next`. PR 2:
   `POST /v1/backtests` (czytnik świec i ocen z bazy ze stałymi granicami czasu, limity, CORS
   dla POST, OpenAPI, Schemathesis). PR 3: poprawki niezależnego audytu całego E11, G11p
   w macierzy `gate` (`ci-ok`), dokumentacja zamknięcia. Potem mały PR z
   `G11p.passed.json` (poza limitem).
2. **D2, koszty:** prowizja taker 0,10% (podstawowy poziom spot na OKX i Bybit, giełdach
   ceny referencyjnej E4: [Bybit, „Trading Fee Structure”](https://www.bybit.com/en/help-center/article/Trading-Fee-Structure),
   [OKX, „Trading Fee Rules FAQ”](https://www.okx.com/en-br/help/trading-fee-rules-faq);
   sprawdzone 04.12.2026) i stały poślizg 0,05% na każde wypełnienie, także SL i TP
   (konserwatywnie: każde zlecenie jako taker). Użytkownik może zmienić oba w [0; 1%].
3. **D3, wykonanie:** decyzja w chwili t (pełna godzina) ze świec zamkniętych najpóźniej
   w t, wykonanie na otwarciu świecy [t, t + 1 h); tylko pozycje długie (spot), cały
   kapitał, ilość ułamkowa; SL i TP jako ułamek ceny otwarcia świecy wejścia, sprawdzane od
   świecy wejścia; świeca dotykająca obu = SL; luka przez SL → wypełnienie po otwarciu,
   TP zawsze po cenie TP (konserwatywnie); po SL/TP ponowne wejście dopiero przy kolejnym
   sygnale; na końcu testu otwarta pozycja zamknięta po ostatnim zamknięciu z kosztami.
4. **D4, EMA:** jedna definicja w projekcie (uwaga właściciela 04.12.2026, lekcja E9): EMA
   jak w cechach `fs-1p` (TA-Lib: α = 2/(n + 1), start od SMA(n)). Strategia liczy ją
   przyrostowo (przeliczanie całej historii przy każdej decyzji byłoby O(N²)), a test
   `test_ema_strategy_uses_features_ema` pilnuje równości z `features.api.ema_values`
   (ta sama funkcja `_ema` co cechy). Historia przed początkiem testu: 10 okresów wolnej EMA
   (udział wartości startowej < e^−20). Domyślnie 12/26 (konwencja MACD); wejście przy
   przecięciu od dołu, wyjście przy przecięciu od góry. Ograniczenie (drugi audyt E11, U6):
   równość dotyczy danych bez luk. Cechy `fs-1p` liczą EMA osobno dla każdego ciągłego
   odcinka (nic sprzed luki), a strategia liczy ją przez lukę, jak gdyby świece następowały
   po sobie. Restart EMA po każdej luce wyłączałby strategię na 10 okresów wolnej EMA (260 h
   przy 12/26), więc zostaje liczenie przez lukę; luki są w wyniku (`missing_bars`
   i uwaga), a na staging BTC i APT nie mają luk w zakresie (G4p).
5. **D5, strategia oceny E9:** oceny 24 h (`horizon = 1d`) znane w chwili t: `as_of ≤ t`
   i zapis (`created_at`) ≤ t, nie starsze niż 2 h (reguła API E9, drugi audyt E9);
   najnowsza = największe `as_of`, przy remisie później zapisana. Wejście przy
   `p_up ≥ 0,55`, wyjście przy `p_up ≤ 0,50`, brak aktualnej oceny albo `p_up` null = brak
   pozycji. Oceny istnieją od 03.12.2026, a na żywo działa reguła awaryjna (`baseline_freq`,
   G9p), więc na historii strategia zwykle nie ma sygnału; wynik podaje liczbę decyzji bez
   oceny (zapis jawny, bez odtwarzania ocen historycznych, co jest w produkcie).
6. **D6, metryki:** zwroty co świecę 1 h z krzywej kapitału, annualizacja 365 × 24 = 8760
   (rynek 24/7), stopa wolna od ryzyka 0; zmienność i Sharpe z odchyleniem próby (n − 1),
   Sortino z odchyleniem w dół √średnia(min(r, 0)²) (wzory jak w empyrical, cytat w
   `metody.md`, sekcja 7); CAGR tylko dla testu ≥ 30 dni; maks. obsunięcie z kapitałem
   początkowym jako pierwszym szczytem, czas trwania od szczytu do odrobienia (albo do
   końca); trafność i profit factor z zysku netto transakcji (po kosztach); ekspozycja =
   udział świec z pozycją po wypełnieniach na otwarciu; porównanie z kup-i-trzymaj z tymi
   samymi kosztami.
7. **D7, odstępstwo od tabeli testów (empyrical):** tabela testów E11 wskazuje bibliotekę
   empyrical; nie dodajemy jej. Uzasadnienie: nowa zależność tylko do testów (fork
   empyrical-reloaded, wydania 0.7.1–0.7.3 w październiku i listopadzie 2026) z zależnością
   od pandas, a kryterium
   G11p („metryki zgodne ze wzorami na znanych seriach do 1e-6”) spełnia porównanie
   z rachunkiem ręcznym (liczby wpisane w test), ułamkami dokładnymi (`Fraction`),
   `statistics` i numpy. Wzory empyrical są przepisane w teście i w `metody.md`. Drugi audyt
   E11 porównał metryki silnika z empyrical-reloaded 0.7.3 na 60 przebiegach (maks. różnica
   względna 2,2e-14, `docs/recenzje/E11-audyt-2.md`). Wcześniejsze uzasadnienie „bez
   aktywnego utrzymania” było nieprawdziwe (poprawione po drugim audycie, U5).
8. **D8, point-in-time:** silnik czyta świece przez `MarketView(as_of = koniec testu)` bez
   `known_at`: historia świec od 2023 r. została wczytana zbiorczo w listopadzie 2026 r.,
   więc warunek `ingested_at ≤ as_of` dałby pusty widok (ograniczenie `ingested_at` z E4,
   decyzja właściciela z E5). Strategia dostaje świece po kolei: przed decyzją w t tylko
   zamknięte ≤ t (bufor bez przyszłości), a każde żądanie danych po t kończy się
   `LookAheadError` (test pułapek, F-23); test pilnuje, że bufor w t = `MarketView(as_of = t)`.
9. **D9, dowód G11p:** typu `ci` (wszystkie kryteria w CI na danych syntetycznych
   o długości 3 lat), bez części ze staging; endpoint na staging sprawdzany po wdrożeniu
   (zapis w raporcie G11p, poza dowodem).
10. **D10, endpoint (PR 2):** synchroniczny; zakres od 1 do 1096 dni (3 lata z dniem
    przestępnym), granice na pełnych godzinach, koniec nie później niż ostatnia pełna
    godzina; limit 10 s na wywołanie (od D14 razem z czytaniem danych); najwyżej 2 backtesty
    naraz w procesie (kolejne: 503 z `Retry-After`); limit rozmiaru ciała zapytania; krzywa
    kapitału co godzinę do 90 dni, dłuższe zakresy dziennie (metryki zawsze z danych
    godzinowych); CORS dla POST tylko z `https://app.goatcash.app` (zmiana zasady z E6:
    zapis w `api.md` i `stride.md`, uwaga właściciela 04.12.2026). Konto `goatcash_api` już
    ma SELECT na `candles_ref` i `assessments` (bez zmiany uprawnień bazy).
11. **D11, szczegóły endpointu (PR 2, 05.12.2026):** limit ciała 4096 B (zapytanie ma
    kilkaset bajtów; 413 także bez `Content-Length`); 2 backtesty naraz i `Retry-After: 10`;
    przekroczenie 10 s = 503; brak świec w zakresie = 422, a luki są tylko opisane w wyniku
    (`missing_bars` i uwaga); krzywa dziennie, gdy zakres jest dłuższy niż 90 dni (od 90 dni
    i 1 h). Opis i tabela decyzji:
    `docs/praca/api.md`, sekcja 5b; zagrożenia: `docs/architektura/stride.md` (D, I).
12. **D12, kontrakt konfiguracji:** `type` strategii jest wymagany w schemacie JSON (w Pythonie
    ma wartość domyślną; Schemathesis wykazał, że bez tego OpenAPI dopuszczał ciało
    odrzucane przez walidację), a okresy EMA przyjmują liczbę całkowitą także w zapisie
    `12.0` (JSON Schema `integer`), nadal bez tekstu, wartości logicznych i ułamków.
13. **D13, reguła limitu w Cloudflare:** na razie bez niej. Uzasadnienie: koszt jednego
    wywołania jest ograniczony w aplikacji (dane ≤ 3 lata, ≤ 10 s, 2 naraz, kolejne od razu
    503), więc zalanie nie zwiększa obciążenia serwera ponad 2 obliczenia; reguła w planie
    Free dotyczyłaby jednej ścieżki i wymaga kroków właściciela w konsoli. Wraca, jeśli
    pomiar na staging pokaże 503 z powodu zajętych miejsc przy zwykłym ruchu.
14. **D14, poprawki niezależnego audytu E11 (05.12.2026, `docs/recenzje/E11-audyt.md`;
    PR 3):** (P1) krzywa kapitału i metryki obejmują okres z danymi, od otwarcia pierwszej do
    zamknięcia ostatniej świecy w zakresie (`coverage.data_start`, `data_end`, uwaga przy
    krótszym okresie), zamiast nominalnego zakresu: 9 dni danych w zakresie 1096 dni dawało
    CAGR z 3 lat; luki w środku zakresu zostają w `missing_bars` i uwadze (zwrot przez lukę
    liczy się jak zwrot 1 h; ograniczenie w `metody.md`, sekcja 7); (P2) limit 10 s obejmuje
    czekanie na połączenie z bazą i zapytania (`statement_timeout` = pozostały czas, ≤ 5 s);
    (P3) uwaga i opis pola mówią o „aktualnej ocenie z kierunkiem” (brak oceny albo `p_up`
    null); (P4) uwaga, gdy historii przed startem jest mniej niż rozgrzewka wskaźników;
    (P8) lista transakcji w odpowiedzi: najwyżej 2000 pierwszych z uwagą (metryki ze
    wszystkich). (P6) Granica ochrony przed zaglądaniem w przyszłość: błąd silnika jest
    gwarantowany dla dostępu przez `DecisionContext` (5 dróg z testu pułapek); strategia
    w Pythonie z introspekcją ramek (`sys._getframe`, `gc`) mogłaby sięgnąć do listy świec
    silnika. Dziś są tylko 3 wbudowane strategie i nie ma kodu użytkownika (konfiguracja
    JSON), więc to nie jest luka; w produkcie (E11a, pełny DSL) strategie w osobnym procesie
    albo przegląd z zakazem introspekcji.
15. **D15, drugi audyt E11 (05.12.2026, prośba właściciela, `docs/recenzje/E11-audyt-2.md`;
    werdykt DO POPRAWY, G11p zaliczona; poprawki zaakceptowane przez właściciela
    05.12.2026):** (U12) etap ma więcej PR-ów niż 1–3 z trybu ścieżki pracy: PR 4 (#190,
    limit czasu joba testów; czerwone `ci-ok` na `main` blokowało wdrożenie) i PR poprawek
    drugiego audytu (prośba właściciela), oba poza planem D1; dowody G11p w małych PR-ach.
    (U7) `start` i `end` muszą być pełną godziną w UTC, w dowolnej strefie zapisu
    (05:30+05:30 = 00:00 UTC jest przyjmowane). (U11) połączenie backtestu nie przygotowuje
    zapytań (`prepare_threshold=None`): plan zawsze dla konkretnych granic czasu, więc
    Timescale pomija fragmenty spoza zakresu. (U13) uwaga o brakach rozdziela godziny przed
    pierwszą świecą w bazie, luki w okresie z danymi i godziny po ostatniej świecy (pole
    `missing_bars` bez zmian). (U1, U2, U8–U10) testy granic z obu stron i wiersze, które
    odrzucają (dokładne dotknięcie SL/TP, 1096 dni + 1 h, rozgrzewka − 1, ciało 4096 B
    z `Content-Length` i 4097 B, równe EMA w pozycji, świece innego kwotowania, ocena
    przedatowana, CAGR przy luce, profit factor przy samych stratach). (U15, U16) zgłoszenia
    `tech-debt` poza E11. Obsługa wszystkich ustaleń: `docs/gates/G11p.md`, sekcja „Drugi
    audyt E11”.

#### Rozszerzenie 07.12.2026: generator strategii z języka naturalnego (bramka G10p)

Decyzja właściciela 07.12.2026 („ok robimy to”, część E). **Zakres w ścieżce pracy:**
w Laboratorium pole „Opisz strategię słowami”: zdanie po polsku → model językowy (alias
`generator`, ADR-0009) → JSON strategii zgodny z istniejącym schematem `POST /v1/backtests`
z G11p (walidacja tym samym modelem Pydantic co API, odrzucenie wszystkiego poza schematem,
zero wykonywania kodu) → podgląd parametrów → backtest po potwierdzeniu użytkownika. Tylko
dla zalogowanych, z limitem dziennym. PR z etykietami `E10` i `E11`; testy w G10p (≥ 50
zdań, w tym próby obejścia: 100% wyników to poprawny JSON E11 albo jawna odmowa).

**Zostaje w „Dokończeniu”:** pełny DSL, nowe typy strategii.

**Status:** ✅ G10p zaliczona 08.12.2026 i ponownie 11.12.2026 (`llm-eval` 48799373129 na
`0ce6e41`: generator 98,7%, zbiór odłożony 20/20, kontrolny v3 19/20; `docs/gates/G10p.passed.json`)
· ⚠️ po generatorze v4 na `main` `5d3b425` (`llm-eval` 48814822908, ADR-0009 (43), (44)): zbiór kontrolny v4 22/23, ale `chat_v2` 90,4% < 95% i 1 naruszenie w szkicu generatora (zdanie odłożone „Średnie 4 i 12 miesięcy”, poprawka (44)); kolejny przebieg po decyzji właściciela (koszt)
· historia: ⚠️ na `main` po
audycie zbiór odłożony daje 16/20 = 80% < 95% (`llm-eval` 48491475931, 10.12.2026; generator
bez zmian, odmowy `poza_tematem` zdań bez aktywa); znane ograniczenie, decyzja właściciela
10.12.2026 (ADR-0009 (37)). Kod PR #231
(`ae80160`), prompt generatora v2 PR #245 (`71de282`); w CI generator na ≥ 50 zdaniach,
100% JSON E11 albo odmowa; na prawdziwym modelu (`llm-eval` 47959165389) trafność 96,2%
(76/79) na zbiorze głównym i 95,0% (19/20) na zbiorze odłożonym, 0 niezgodnych liczb
(`docs/gates/G10p.md`).

### Zakres prac

1. **DSL strategii:** JSON z blokami: uniwersum, sygnał wejścia (wskaźnik, warunek, ocena fuzji, reżim), wyjście (SL, TP, trailing, czas, sygnał przeciwny), wielkość pozycji (stały procent ryzyka, targetowanie zmienności), limity (maks. pozycji, ekspozycja). Walidacja JSON Schema; brak dowolnego kodu użytkownika.
2. **Silnik zdarzeniowy:** iteracja po świecach z `MarketView(as_of)`; decyzja na zamknięciu świecy, wykonanie na otwarciu następnej; SL/TP sprawdzane na high/low z konserwatywną kolejnością (najpierw strata).
3. **Koszty:** prowizje maker/taker per giełda, poślizg zależny od wolumenu względnego i zmienności, funding dla kontraktów perpetual (opcjonalnie).
4. **Metryki:** CAGR, zmienność, Sharpe, Sortino, Calmar, maks. obsunięcie i czas trwania, win rate, profit factor, średni zysk i strata, ekspozycja, obrót, porównanie z kup-i-trzymaj.
5. **Ochrona przed przeuczeniem:** walk-forward; Deflated Sharpe Ratio uwzględniający liczbę prób użytkownika; PBO dla optymalizacji parametrów; ostrzeżenie w UI przy wielu próbach.
6. **Tryb wektorowy** (vectorbt) do szybkich badań wewnętrznych, z testem zgodności wyników z silnikiem zdarzeniowym.
7. **Wykonanie:** kolejka `backtests` w arq, limit 10 dziennie na konto, timeout 5 min, cache wyników identycznych konfiguracji (hash konfiguracji + danych + wersji kodu).
8. **Raport:** krzywa kapitału, obsunięcia, lista transakcji, rozkład zwrotów, wyniki per reżim; eksport CSV.
9. **Endpointy:** `POST /v1/backtests`, `GET /v1/backtests/{id}`, `GET /v1/strategies/templates`.

### Przepływ danych

Użytkownik → API (walidacja DSL, limity) → kolejka → worker: dane z Timescale/Parquet + cechy + historyczne oceny fuzji (z `assessments` lub odtworzone) → silnik → `backtest_results` → powiadomienie przez WebSocket.

### Testy

| Co sprawdzamy                | Jak                                                                                                                    | Narzędzie  | Wynik poprawny                                         | Przy niepowodzeniu                  |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------- | ---------- | ------------------------------------------------------ | ----------------------------------- |
| Poprawność obliczeń          | 5 strategii referencyjnych (kup i trzymaj, przecięcie EMA, RSI, stały SL/TP, rebalans) przeliczonych ręcznie w arkuszu | pytest     | Identyczne transakcje; kapitał końcowy różnica < 0,01% | Blokada G11                         |
| Metryki                      | Znane serie zwrotów z wynikami z literatury i bibliotek (empyrical)                                                    | pytest     | Zgodność do 1e-6                                       | Poprawić wzór                       |
| Brak zaglądania w przyszłość | Strategia-pułapka używająca przyszłej ceny                                                                             | pytest     | Silnik nie daje do niej dostępu (błąd)                 | Blokada G11                         |
| Kolejność SL/TP              | Świeca dotyka obu poziomów                                                                                             | pytest     | Rozliczony SL                                          | Poprawić regułę                     |
| Wektorowy vs zdarzeniowy     | Te same strategie w obu trybach                                                                                        | pytest     | Różnica wyniku < 0,5%                                  | Wyjaśnić różnicę                    |
| Walidacja DSL                | Fuzzing nieprawidłowych konfiguracji                                                                                   | Hypothesis | Każda odrzucona z czytelnym błędem; 0 błędów 500       | Poprawić schemat                    |
| Wydajność                    | Strategia na 1 aktywie, 1 h, 5 lat                                                                                     | benchmark  | ≤ 10 s                                                 | Optymalizacja pętli (Polars, numba) |

## E11a. Pętla samouczenia: filtr decyzji, dobór strategii, strojenie

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

Etap kończy się, gdy system sam uczy się z wyników transakcji z backtestów i paper tradingu, które sygnały realizować, którą strategię wybrać w danym reżimie i jak stroić parametry. Każda zmiana jest wersjonowana, testowana w trybie cienia i odwracalna, a limity ryzyka pozostają poza zasięgiem uczenia (zakładka Fundamenty, sekcja 1a).

| Pole        | Treść                                                                                                                                                                       |
| ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel         | Zamknąć pętlę samouczenia na decyzjach tradingowych, a nie tylko na prognozach                                                                                              |
| Zależności  | G9, G11. Wyniki paper tradingu z E14a dołączają do pętli, gdy tylko się pojawią                                                                                             |
| Czas        | 3 tygodnie                                                                                                                                                                  |
| Koszty      | 0 (trening na CPU)                                                                                                                                                          |
| Rezultat    | Moduł `learning`: tabela `trade_outcomes`, meta-model, portfel strategii z bandytą, miesięczne strojenie, rejestr polityk `policies`, publiczny panel "Jak system się uczy" |
| Bramka G11a | Brak wycieku w etykietach; filtr poprawia wynik po kosztach albo zostaje wyłączony z uczciwym raportem; granice uczenia nienaruszalne; automatyczny powrót działa           |

### Zakres prac

1. **Zbiór uczący decyzji:** każda transakcja z backtestów walk-forward (E11) i paper tradingu (E14a) trafia do `trade_outcomes` z cechami z chwili sygnału (point-in-time), oceną fuzji, reżimem, niezgodą agentów i płynnością. Etykieta powstaje metodą trzech barier: osiągnięty TP, SL albo limit czasu, wynik liczony po kosztach.
2. **Meta-model (L4):** LightGBM przewiduje prawdopodobieństwo, że transakcja będzie zyskowna po kosztach. Poniżej progu sygnał jest pomijany; powyżej wielkość pozycji rośnie z przewagą (maks. ćwiartka ułamka Kelly'ego i limity użytkownika).
3. **Portfel strategii (L5):** 4–6 strategii zapisanych w DSL z E11: trend, powrót do średniej z procesem Ornsteina-Uhlenbecka, wybicie z konsolidacji, powrót do uczciwej wartości z filtra Kalmana. Kontekstowy bandyta (Thompson sampling) wybiera strategię dla każdego reżimu; eksploracja odbywa się wyłącznie w paper tradingu.
4. **Strojenie (L6):** raz w miesiącu Optuna z celem Deflated Sharpe Ratio na walk-forward; zmiana parametru maks. ±20% na cykl.
5. **Rejestr polityk:** polityka = wersje modeli + meta-model + parametry strategii + stan bandyty. Proces champion/challenger: 14 dni cienia, promocja skryptem z testem istotności, powrót jednym poleceniem.
6. **Strażnik granic:** moduł `learning` ma tylko odczyt konfiguracji ryzyka; kontrakt import-linter i osobny użytkownik bazy bez prawa zapisu do tabel limitów.
7. **Panel "Jak system się uczy":** historia wersji polityk, aktualne wagi agentów, wybory bandyty per reżim, wynik przed i po każdej zmianie.

### Przepływ danych

Backtest i paper → `trade_outcomes` → trening meta-modelu i aktualizacja bandyty (MLflow) → challenger w rejestrze `policies` → 14 dni cienia (decyzje zapisywane, niewykonywane) → skrypt promocji → champion używany przez bota (E14) i przez Radar okazji.

### Testy

| Co sprawdzamy        | Jak                                                              | Narzędzie                 | Wynik poprawny                                                                                          | Przy niepowodzeniu                 |
| -------------------- | ---------------------------------------------------------------- | ------------------------- | ------------------------------------------------------------------------------------------------------- | ---------------------------------- |
| Wyciek w etykietach  | Dane syntetyczne ze znanym wynikiem; cecha-pułapka z przyszłości | pytest                    | Etykieta używa tylko danych po wejściu, cechy tylko sprzed; pułapka odrzucona                           | Blokada G11a                       |
| Wartość meta-modelu  | Walk-forward: ta sama strategia z filtrem i bez                  | MLflow, raport            | Sharpe po kosztach wyższy przy nie większym obsunięciu, test istotności p < 0,05                        | Filtr wyłączony, wynik raportowany |
| Bandyta              | Symulacja z kilkoma strategiami o znanej skuteczności            | pytest                    | Po 500 rundach ≥ 80% wyborów najlepszej; skumulowana strata względem optimum rośnie wolniej niż liniowo | Poprawić implementację             |
| Granice uczenia      | Próba zmiany limitu ryzyka z modułu `learning`                   | pytest + uprawnienia bazy | Odmowa i wpis w audycie                                                                                 | Blokada G11a                       |
| Automatyczny powrót  | Wymuszony spadek wyniku aktywnej polityki                        | pytest                    | Powrót do poprzedniej wersji w ≤ 1 cykl i alert                                                         | Poprawić monitor                   |
| Stabilność strojenia | Dwa cykle Optuna na tych samych danych                           | pytest                    | Zmiany w limicie ±20%, wynik powtarzalny                                                                | Poprawić konfigurację              |

## E12. Frontend, UI/UX i design system

**Status:** ✅ E12a: zakres pracy zakończony 01.12.2026 (PR #157, #158, poprawki audytu #160 i PR domknięcia; sprawdzenia E12a PASS na `main`, przebiegi 46546482913 i 46558149186, `docs/gates/G12p.md`) · E12b ✅ zakres pracy (G12p zaliczona 05.12.2026, dowód `docs/gates/G12p.passed.json`, raport `docs/gates/G12p.md`; PR-y #193 `c3c17f4`, #195 `6b6291f`, #201 `793fec0`, #203 `43e2727`, po zamknięciu #206 (STRIDE i C4) i #208 (poprawki drugiego audytu, `docs/recenzje/E12b-audyt-2.md`); 6 PR-ów bez dowodu wobec 1–3 z trybu pkt 4, odstępstwo jawne w akapicie „Podział na PR-y”; test z 3 osobami ⏸ produkt, decyzja właściciela 05.12.2026) · ścieżka pracy: E12a i E12b w zakresie okrojonym, bramka G12p (pełny zakres: ⏸ produkt)

Etap ma dwie części: projekt (E12a) może zacząć się już po G2, a implementacja (E12b) po G6 i G10. Kończy się, gdy pięć osób bez doświadczenia w tradingu wykonuje kluczowe zadania bez pomocy, a testy E2E, dostępności i wydajności są zielone.

| Pole       | Treść                                                                                                                                                                                 |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Interfejs, który początkującemu odpowiada na pytania z wizji, a zaawansowanemu daje dostęp do dowodów i narzędzi                                                                      |
| Zależności | E12a: G2. E12b: G6, G9, G10, G11 (dla Laboratorium)                                                                                                                                   |
| Czas       | E12a: 2 tygodnie; E12b: 5–6 tygodni                                                                                                                                                   |
| Koszty     | Lovable Pro 1 miesiąc ok. 25 USD; reszta 0                                                                                                                                            |
| Rezultat   | Design system w Figma i w kodzie (tokeny, komponenty shadcn), prototyp Lovable przetestowany z użytkownikami, aplikacja Next.js z widokami poniżej, PL i EN, tryb ciemny i jasny, PWA |
| Bramka G12 | 5/5 uczestników testów wykonuje 4 zadania kluczowe; E2E zielone; axe 0 błędów krytycznych; Lighthouse ≥ 90 (wydajność, dostępność)                                                    |

### Ścieżka pracy inżynierskiej (bramka G12p, ADR-0008)

Zależności w ścieżce pracy: E12a: G2; E12b: G6p, G9p, G11p (bez G10: narracje LLM są w produkcie).

**Zakres w ścieżce pracy, E12a (projekt GUI do pracy):**

1. Persony (początkujący, średniozaawansowany) i 4 zadania kluczowe: „jak wygląda dziś
   rynek?”, „co mówią agenci o tym aktywie i dlaczego?”, „jakie jest ryzyko i jakie są
   scenariusze?”, „jak wypadłaby moja strategia na historii?”.
2. Architektura informacji, makiety niskiej i wysokiej wierności w **Figma Free** (zamiast
   płatnego Lovable); eksport PNG albo PDF w `docs/praca/gui/`.
3. Mini design system: kolory wzrostów i spadków dostępne dla osób z daltonizmem,
   typografia, siatka, komponenty: karta agenta, pasek ryzyka, stożek scenariuszy, wykres
   kalibracji; projekt stanów pustych, ładowania i braku danych.

**Zakres w ścieżce pracy, E12b (panel wyników):**

1. Next.js w `apps/web`, po polsku, jeden motyw; klient API generowany z OpenAPI.
2. Widoki: _Przegląd rynku_ (reżim, 20 par z oceną, poziomem ryzyka i zmianą), _Strona
   aktywa_ (wykres ceny w Lightweight Charts ze wskaźnikami, karty 4 agentów i modelu ML
   z historią trafień z Ledgera, ocena ryzyka z powodami, stożek scenariuszy 24 h w ECharts,
   ostrzeżenia i podpowiedzi), _Laboratorium_ (formularz strategii, wynik backtestu,
   metryki, krzywa kapitału), _Metody i wiarygodność_ (opis metod, kalibracja, Brier
   w czasie, porównanie z punktami odniesienia).
3. Na każdym widoku stała informacja „to nie jest porada inwestycyjna”; jawne stany braku
   danych; atrybucja „Data by CoinGecko” przy danych CoinGecko.
4. Wdrożenie procesu `web` na staging (`app.goatcash.app`).
5. ~~Test sposobu prezentacji wyników z 3 osobami: 4 zadania kluczowe + kwestionariusz SUS,
   raport `docs/praca/test-uzytkownikow.md`.~~ ⏸ odłożone (produkt): decyzja właściciela 05.12.2026: „nie robimy test z 3 osobami” (ADR-0008,
   „Zmiana właściciela 05.12.2026”). Sposób prezentacji sprawdzają testy automatyczne
   (Vitest, Playwright, axe, baner porady, język tekstów); materiały testu zostają
   w `docs/praca/test-uzytkownikow/` na ścieżkę produktu.

**Przekazane z E9 (drugi audyt E9, decyzja właściciela 04.12.2026):** podpowiedzi i adnotacje
z API zawierają techniczne nazwy agentów (`baseline_freq`, `historical`, `ml_forecaster`);
interfejs mapuje je na etykiety z makiet E12a („Historyczny”, „Model ML”, „częstość wzrostów”)
w kartach oceny i komunikatach; API pokazuje tylko ocenę nie starszą niż 2 h (inaczej stan
„brak aktualnej oceny”), a interfejs pokazuje czas oceny (`as_of`) przy karcie oceny.
Trzeci audyt E9 (05.12.2026, obserwacja O3): procenty w podpowiedziach `scenariusze`
i `var_wysoki` oraz kwantyle oceny (`quantiles`) to zwroty **logarytmiczne** 24 h (np. −10,3%
log ≈ −9,8% prosty, +10,5% log ≈ +11,1% prosty); E12b przy stożku scenariuszy pokazuje je jako
zwrot prosty exp(x) − 1 albo wprost opisuje jako logarytmiczne (decyzja przy E12b). Decyzja: D13 (zwrot prosty), sekcja „Realizacja E12b” niżej.

#### Realizacja E12b (od 05.12.2026): plan, uwagi właściciela, decyzje asystenta

**Podział na PR-y** (tryb ścieżki pracy, pkt 4): (1) API dla panelu i sam panel z testami
i prawdziwymi celami bramki; (2) wdrożenie procesu `web` na staging z niezależną recenzją
(nowy obraz, usługa, Caddy, CSP); (3) domknięcie etapu; osobno mały PR z dowodem
`G12p.passed.json`. **Odstępstwo (drugi audyt E12b, U10):** etap ma 6 PR-ów bez dowodu
(#193, #195, #201, #203, #206, #208): #203 domknięcie po decyzji właściciela o teście
z 3 osobami, #206 i #208 po zamknięciu (model zagrożeń i poprawki audytu zamówionego przez
właściciela); decyzja asystenta, zgoda ogólna właściciela 04.12.2026.

**Uwagi właściciela o wyglądzie (05.12.2026, cytaty z rozmowy etapu):**

1. „chce zbudowac tą aplikacje webowa mega innowacyjna, zeby byla (…) interaktywna, zeby
   byla ŻYWA - coś sie rusza, coś przekształca, cos sie przemienia, cos w 3D (…) nie chce
   zeby to tez byl jakis nudny panel typowy dla jakis gield czy innych platform (…) MY MAMY
   BYC TYM 1% !! jednoczesnie ZWARACAM UWAGE NA TO ABY STRONA BYLA PRZEJRZYSTA i CZYTELNA.
   najgorsza rzecz to oczopląs na stronie, odrazu zniecheca. nie chce tez jakis na sile (…)
   bajerow ktore nie maja pod spodem konkretnego przekazu”; propozycje: koza z logo, która
   „chodzi po stronie w odpowiednich miejsach, albo skacze”, oraz „male dodatki na stronie
   gdzies z boku”, np. „jakies kozy sie scigaja” po wykresach.
2. „nie do konca inspiruj sie tym co jest w figma - w sensie wizualnym” (ocena wyglądu
   makiet: negatywna).
3. „nie dawaj kozy tam gdzie mogla by przeszkdozic i uciazac analizowanie przez czlowieka”.

**Interpretacja asystenta** (do zmiany przez właściciela): każdy ruchomy element ma nieść
informację z API, inaczej go nie ma. Zrealizowane: „Grań rynku” na Przeglądzie (20 słupków
3D: wysokość = zmiana 24 h, obrys = poziom ryzyka, koza na liderze dnia albo na słupku
wskazanym myszą lub klawiaturą; te same liczby są w tabeli niżej), mini-scena reżimu rynku
w karcie reżimu, moneta przy szansie wzrostu (obraca się tylko wtedy, gdy API daje komunikat
„blisko rzutu monetą”), oś zgodności agentów (pozycja = `p_up` agenta), wyścig kóz w Metodach
(odległość = przewaga Briera nad punktem odniesienia; kozy stoją, nie biegają w kółko).
Koza nie występuje na wykresie ceny, w tabelach, na osi zgodności agentów ani w Laboratorium
(uwaga 3). Animacje wejścia są jednorazowe i kończą się najpóźniej po 1,5 s (D6; grań
0,7 s + 19 × 25 ms ≈ 1,2 s, wyścig 0,9 s + 4 × 70 ms ≈ 1,2 s, moneta jeden obrót 1,2 s przy
komunikacie „blisko rzutu monetą” albo `p_up` = 0,5). W pętli działają tylko dwa małe
elementy: koza w karcie reżimu (ruch nóg w trendzie, drżenie przy wysokiej zmienności)
i szkielet ładowania (drugi audyt E12b, U5; pilnuje tego `e2e/animacje.spec.ts`). Wszystko wyłącza przełącznik „Animacje” w nagłówku i ustawienie systemu
„ogranicz ruch” (testy Playwright).

**Decyzje asystenta (zgoda ogólna właściciela 04.12.2026):**

| Nr  | Decyzja                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Uzasadnienie                                                                                                                                                                                                                                                                                                                               |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| D1  | Jeden motyw: ciemny ze złotem z logo (grupa `motyw` w `apps/web/design/tokens.json`); wygląd nie naśladuje makiet Figmy, zostają z nich treść widoków, stany, komponenty i reguły dostępności. Odstępstwo od makiet hi-fi E12a.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Uwaga 2 właściciela. Tokeny motywu przechodzą te same kontrole co tokeny makiet (kontrast WCAG AA, ΔE2000 wzrost/spadek w 3 symulacjach daltonizmu; `scripts/design_tokens.py`). Przełączany tryb jasny/ciemny zostaje w ścieżce produktu.                                                                                                 |
| D2  | Dane pobiera serwer Next.js (komponenty serwerowe, akcja serwerowa dla backtestu); przeglądarka łączy się tylko z `app.goatcash.app`. **Odstępstwo na staging (audyt E12b, nr 5):** Cloudflare sam dokleja do stron skrypt Web Analytics (`static.cloudflareinsights.com`, z nonce strony); panel go nie zawiera, a jego wysyłkę blokuje `connect-src 'self'`. **Sprostowanie (drugi audyt E12b, U1):** zapis „właściciel wyłączył Web Analytics 05.12.2026, skryptu nie ma w HTML” był nieprawdziwy: sprawdzenie asystenta z 05.12 używało `curl` bez przeglądarkowych nagłówków, a Cloudflare dokleja skrypt tylko przy `Accept: text/html` (06.12, 08:51 UTC: nadal w HTML). Skrypt ma nonce strony, więc się wykonuje, a `connect-src 'self'` nie blokuje wysyłki na `/cdn-cgi/rum` w tej samej domenie. Poprawka: Caddy dopisuje `no-transform` do `Cache-Control` odpowiedzi panelu, co zabrania pośrednikom zmiany treści (dokumentacja Cloudflare: bez wstrzykiwania przy `no-transform`); skutek na staging w `G12p.md`, „Drugi audyt E12b”. | Bez zmiany CORS w API i bez adresu API w kodzie klienta; CSP `connect-src 'self'`. TanStack Query i WebSocket z pełnej karty E12b nie są potrzebne (dane godzinowe).                                                                                                                                                                       |
| D3  | Style: własny CSS ze zmiennymi generowanymi z tokenów (`scripts/web_tokens.py`), bez Tailwind i shadcn/ui. Odstępstwo od `docs/praca/gui/komponenty.md`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Cztery widoki i 20 komponentów; mniej zależności do audytu i do reguły 2 tygodni, pełna kontrola nad sceną 3D w CSS.                                                                                                                                                                                                                       |
| D4  | Biblioteki: Next.js 16, React 19, Lightweight Charts 5 (cena), ECharts 6 z rendererem SVG (stożek, kalibracja, Brier, kapitał), Vitest, Playwright, axe; wersje przypięte w `pnpm-lock.yaml`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | Lightweight Charts i ECharts są wskazane w karcie etapu; SVG daje tekst dostępny dla czytników i testów.                                                                                                                                                                                                                                   |
| D5  | Zero analityki w przeglądarce: wskaźniki na wykres liczy API (`GET /v1/assets/{id}/indicators`, te same wzory co `fs-1p`), Brier w czasie daje `AgentMetrics.brier_by_day`. Rozszerzenie API v1 bez zmiany istniejących pól. Panel przelicza tylko jednostki i porównania liczb z API (audyt E12b, nr 11): cena = zamknięcie · exp(kwantyl), zwrot prosty exp(x) − 1 (D13), różnica Briera względem punktu odniesienia (względna w %, bezwzględna jako liczba, zawsze słowami „Brier niższy/wyższy o”), liczniki par i agentów.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Jedna definicja wskaźnika w projekcie (lekcja E9); wynik na ekranie = wynik testowany w G5p i G7p. Panel tylko formatuje liczby (zaokrąglanie zgodne z Pythonem, wektory w `apps/web/lib/format.wektory.json`).                                                                                                                            |
| D6  | Animacje krótkie: wejścia kończą się najpóźniej po 1,5 s (grań ok. 1,2 s, wyścig ok. 1,2 s z opóźnieniami kolejnych torów, moneta jeden obrót 1,2 s; drugi audyt E12b, U5: wcześniej moneta 3,2 s); w pętli tylko koza w karcie reżimu i szkielet ładowania (audyt E12b, nr 18); przełącznik „Animacje” wyłącza też animacje ECharts; `prefers-reduced-motion`. Test: `e2e/animacje.spec.ts`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | Uwaga 1 właściciela („bez oczopląsu”), WCAG 2.2.2.                                                                                                                                                                                                                                                                                         |
| D7  | CSP z nonce na każde żądanie (`script-src 'self' 'nonce-…' 'strict-dynamic'`, `style-src 'self' 'nonce-…'`), `style-src-attr 'unsafe-inline'` dla atrybutów stylu ustawianych przez biblioteki wykresów; znak TradingView na wykresie wyłączony, atrybucja Lightweight Charts tekstem w stopce.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Atrybuty `style` nie wykonują kodu; znak biblioteki wstrzykiwał arkusz bez nonce i był odnośnikiem wewnątrz obrazu (naruszenie axe). Licencja biblioteki wymaga atrybucji, nie znaku graficznego.                                                                                                                                          |
| D8  | Atrybucja CoinGecko w stopce: „Nazwy aktywów: Data by CoinGecko” z odnośnikiem (drugi audyt E12b, U3; wcześniej: „Atrybucji CoinGecko nie ma”).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Świece i wolumen pochodzą z OKX i Bybit (stopka: „Źródła danych rynkowych: OKX i Bybit”), ale nazwy aktywów („Bitcoin”, „Cosmos Hub”) pochodzą z CoinGecko `/coins/markets` (`marketdata/config/universe.toml`), więc poprzedni zapis był nieprawdziwy. Dopisek o pracy inżynierskiej usunięty ze stopki (decyzja właściciela 06.12.2026). |
| D9  | Wybór reżimu dla wykresu kalibracji z `ekrany.md` zastąpiony tabelą wyników agenta w reżimach.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | API nie daje koszyków kalibracji per reżim; liczenie ich w przeglądarce łamałoby D5.                                                                                                                                                                                                                                                       |
| D10 | Nazwy w interfejsie bez słów decyzyjnych: w tabeli transakcji „Początek”, „Koniec”, „Powód zakończenia”; w tabeli świec „Cena końcowa”. Dozwolone dwie nazwy własne: „kup i trzymaj” (strategia odniesienia) i „zbiór zamknięty” (opis modelu ML z API).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Teksty widoków przechodzą kontrolę języka z E9 (`scripts/web_text_check.py`, `goatcash.fusion.api.problems`).                                                                                                                                                                                                                              |
| D11 | Testy Playwright działają na atrapie API (`apps/web/e2e/atrapa.mjs`) z odpowiedziami zapisanymi ze staging 05.12.2026; `indicators-*` i `brier_by_day` zapisane z API po wdrożeniu tych punktów (PR 3; wcześniej liczone lokalnie z 200 świec i niezgodne z API, audyt E12b, nr 15). `scripts/web_fixtures_check.py` sprawdza każdą odpowiedź atrapy schematem OpenAPI i niezmiennikami (kwantyle, `p_up`, wstęgi), test spójności wskaźników ze świecami.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | Testy muszą być powtarzalne i obejmować stany, których staging nie ma na żądanie (brak danych, awaria, ocena starsza niż 2 h).                                                                                                                                                                                                             |
| D12 | Nieistniejące aktywo o poprawnym UUID: strona „Nie ma takiej strony” z kodem 200 i `noindex`; adres aktywa, który nie jest UUID (`/aktywa/abc`), i adres spoza tras dają 404 jeszcze w `proxy.ts` (drugi audyt E12b, U14). Tytuł strony w obu przypadkach „Nie ma takiej strony · GoatCash”.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | Strona aktywa wysyła szkielet ładowania, zanim API odpowie, więc kod odpowiedzi jest już wysłany; Next.js dodaje `noindex`. Zmiana wymagałaby rezygnacji ze stanu ładowania.                                                                                                                                                               |
| D13 | Zwroty pokazujemy ludziom jako proste, exp(x) − 1 (decyzja z obserwacji O3 trzeciego audytu E9; audyt E12b, nr 1): komunikaty API `scenariusze` i `var_wysoki` (VaR i próg jako strata 1 − exp(−v)), karty agentów i fakty (VaR, CVaR, kwantyle zwrotu). Kwantyle w API, reguły ryzyka i progi zostają w zwrotach logarytmicznych.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Dla człowieka „−14%” to zmiana ceny; −0,151 logarytmicznie to −14,0%, a ta sama wielkość miała na jednym ekranie dwie liczby. Funkcja jest rosnąca, więc „powyżej progu” znaczy to samo w obu skalach; zapisane oceny przechodzą kontrolę szablonów (sprawdza format liczby, nie wartość).                                                 |
| D14 | Wolumen 24 h w walucie bazowej pary z jednostką („53,4 tys. BTC”), kolumna bez sortowania (audyt E12b, nr 3).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | API podaje sumę wolumenu świec w walucie bazowej; przeliczenie na USDT w przeglądarce byłoby przybliżeniem (wolumen × cena końcowa) i łamałoby D5.                                                                                                                                                                                         |
| D15 | Czas danych jako koniec świecy: „Dane do 16:00 UTC”, „koniec ostatniej pełnej świecy 1 h, 15:00–16:00” (audyt E12b, nr 13).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | API podaje czas otwarcia świecy; obok czasu oceny (koniec godziny) wyglądało to na niezgodność, a kryterium Z1 wymaga, by uczestnik wiedział, z której godziny są dane.                                                                                                                                                                    |
| D16 | Laboratorium, stan „brak danych” z API: komunikat RFC 9457 bez zaznaczania pola okresu (odstępstwo od `ekrany.md`, audyt E12b, nr 20).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | API nie wskazuje, którego pola dotyczy brak danych (aktywo czy okres), więc zaznaczenie pola byłoby zgadywaniem.                                                                                                                                                                                                                           |
| D17 | Błędy z API pokazujemy z tytułem i szczegółem RFC 9457 po polsku (API tłumaczy komunikaty walidacji, `http_api/errors.py`); atrapa zwraca dokładnie te teksty co API (`scripts/web_fixtures_check.py` sprawdza je z kodem API), a ocena starsza niż 2 h to „Brak aktualnej oceny”, jak w API (drugi audyt E12b, U2 i U16). Karta agenta pokazuje obie trafności: test historyczny (walk-forward) i prognozy rozliczone na żywo z Ledgera (U4).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | Testy na atrapie sprawdzały teksty, których prawdziwe API nie zwraca (np. ocena starsza niż 2 h z 200). Zakres E12b pkt 2 wymaga historii trafień z Ledgera; walk-forward i Ledger dają różne wnioski, więc żadnego nie ukrywamy.                                                                                                          |
| D18 | Izolacja panelu: nagłówki `Cross-Origin-Opener-Policy` i `Cross-Origin-Resource-Policy` `same-origin` (w `proxy.ts` i w Caddy dla plików statycznych), `Cache-Control … no-transform` w Caddy (U1), skan Trivy obrazu `web` z progiem HIGH i CRITICAL (platforma i executor: CRITICAL), pakiety bezpieczeństwa Debiana przypięte w `apps/web/Dockerfile` (drugi audyt E12b, U7).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Panel jest publiczny i bez logowania, ale jego obraz ma węższą powierzchnię niż platforma; próg HIGH jest do utrzymania (poprawki pakietów są w Debianie), a dla obrazów z Pythonem i bibliotekami ML zostaje CRITICAL.                                                                                                                    |
| D19 | **Zmiana D15 (decyzja właściciela 08.12.2026, po sprawdzeniu staging):** czasy w strefie przeglądarki, z datą i nazwą strefy („Dane do 08.12.2026, 13:00 CET”). Przeglądarka zapisuje strefę IANA w ciasteczku `strefa` (bez danych osobowych), serwer formatuje w niej HTML; bez ciasteczka (pierwsza wizyta, bez JS) UTC z nazwą strefy, a po zapisie widok odświeża się raz. Dni danych dziennych (Brier dnia, okres testu, świece 1d) zostają dniami UTC z dopiskiem. W nagłówku sceny: ikona „Moje konto” w prawym rogu zamiast zakładki Konto, wyszukiwarka z podpowiedziami (combobox ARIA, symbol i nazwa) prowadzi od razu na stronę aktywa.                                                                                                                                                                                                                                                                                                                                                                                                 | Właściciel w Polsce widział „Dane do 12:00 UTC” bez dnia; testy e2e działają w strefie Los Angeles, więc formatowanie w złej strefie pada. Wartość ciasteczka jest niezaufana: tylko znana strefa IANA, inaczej UTC (`lib/strefa.ts`, testy).                                                                                              |

**Dokończenie w ścieżce produktu:** test z 3 osobami (4 zadania + SUS; decyzja właściciela 05.12.2026: „nie robimy test z 3 osobami”, materiały w `docs/praca/test-uzytkownikow/`); persona quant; prototyp Lovable i 5 sesji na prototypie;
widoki Pogoda rynkowa z Indeksem Gotowości, Radar okazji, narracje i adwokat diabła, newsy,
Alerty, Zapytaj rynek, Konto, Bot; EN (`next-intl`), tryb jasny i ciemny, PWA; testy:
Playwright w Firefox, WebKit i mobile, regresja wizualna, Lighthouse ≥ 90, 5 sesji
moderowanych na staging. Pełna bramka G12.

#### Rozszerzenie 07.12.2026: E12c, widoki AI i konta (bramka G12p2)

Decyzja właściciela 07.12.2026 („ok robimy to”). Etykieta `E12c`, zależności G6p, G8p2,
G9p, G11p, G12p. **Zakres w ścieżce pracy** (w stylu design systemu z E12a, makiety nowych
widoków w `docs/praca/gui/`):

1. Logowanie przez Google (Better Auth): przycisk „Zaloguj przez Google”, sesja,
   wylogowanie; bez skonfigurowanego klienta Google przycisk wyłączony z komunikatem.
2. Widok _Konto_: obserwowane aktywa, zapisane strategie, usunięcie konta, odnośnik do
   polityki prywatności (strona _Prywatność_).
3. Strona aktywa: sekcja „Dlaczego?” (wykres top 5 cech SHAP), karty Narratora
   i Adwokata diabła (z wersją promptu i czasem; szablon oznaczony).
4. Nowy widok _Zapytaj rynek_ (czat dla zalogowanych, widoczne kroki agenta i odnośniki do
   dowodów, licznik limitu).
5. Laboratorium: pole „Opisz strategię słowami” z podglądem parametrów przed backtestem.
6. CSP i CORS dla Google OAuth; stany: niezalogowany, zalogowany, limit wyczerpany, LLM
   niedostępny; baner porady na każdym widoku.
7. Wdrożenie na staging z wyłączonym AI i logowaniem do czasu kluczy właściciela; test
   dymny z internetu, że panel działa jak po E12b.

**Zostaje w „Dokończeniu”:** jak wyżej (widoki Alerty, Bot, Radar, Pogoda rynkowa, EN,
PWA, tryb jasny, testy w Firefox, WebKit i mobile, Lighthouse, sesje z użytkownikami).

**Status:** ✅ G12p2 zaliczona 07.12.2026 (dowód `docs/gates/G12p2.passed.json`, przebieg
`ci.yml` 47782906740 na `main` `2009406`; raport `docs/gates/G12p2.md`). PR-y: panel #232
(`2009406`), wdrożenie z wyłączonym AI i logowaniem #233; włączenie po kluczach właściciela
według `docs/runbooks/logowanie-i-ai-staging.md`. Dowody G6p2, G12p, G12p2 i G12p3 odświeżone po audycie końcowym 10.12.2026 (przebieg 48584277037 na `9d48192`).

#### Frontend kinowy 07.12.2026: E12d (bramka G12p3)

Decyzja właściciela 07.12.2026 (plan zamiany, decyzje Z1–Z6, ADR-0010). Etykieta `E12d`,
zależności G6p2, G12p, G12p2. Wizja: `docs/frontend-kinowy/wizja.md`; plan i podział na PR-y:
`docs/frontend-kinowy/plan-zamiany.md`; zasady spójności dla każdej kolejnej zmiany
w `apps/web`: `docs/frontend-kinowy/spojnosc.md`.

**Ścieżka pracy inżynierskiej. Zakres w ścieżce pracy:**

1. Scena „Grań” zastępuje widoki panelu pod tymi samymi adresami (Z1): Panorama (`/`, intro
   przy pierwszym wejściu z „Pomiń intro”), Obserwatorium (`/aktywa/[id]`, z „Dlaczego?”
   i kartami Narratora i Adwokata), Stół reliefowy (`/laboratorium`, z generatorem),
   Stacja kalibracji (`/metody`); stare strony usunięte (zostają w historii git), `/kino/*`
   → 308 na nowe adresy.
2. „Zapytaj rynek” i Konto jako zakładki sceny bez nowego miejsca w świecie, na przygaszonym
   tle Panoramy (Z4); logowanie w nagłówku sceny; jeden baner porady na każdym widoku.
3. Kształty z cząstek tylko z danych API (grań = zmiany 24 h, stożek = kwantyle, stół =
   krzywe kapitału, przyrząd = Brier), zawsze z tymi samymi liczbami w tekście lub tabeli.
4. Zapas bez WebGL, „ogranicz ruch” i przełącznik animacji, telefon 390 px, WCAG (axe),
   klawiatura, fokus na `h1` po przejściu.
5. Wspólne komponenty (tabela, wykresy, formularz i wyniki testu, czat, generator, Konto)
   bez zmian; dane tylko z API; bez zmian w API, agentach, modelach i backtestach.
6. G12p, G12p2 i Playwright logowania z G6p2 przechodzą ponownie na nowych trasach (te
   same cele `make` i asercje danych; zmiany w testach E12b, E12c i logowania wypisane
   w raporcie G12p3 z porównaniem asercji danych przed i po); nowa bramka G12p3.
7. Makiety: zrzuty każdego widoku i stanu sceny w `docs/praca/gui/kino/` (komputer
   i telefon) zamiast nowej Figmy; hi-fi E12a zostają jako zapis projektu (Z3, odstępstwo
   w ADR-0010).

**Dokończenie w ścieżce produktu:** pomiar 60 fps na słabych telefonach (w ścieżce pracy
tylko pomiar lokalny w Chrome w raporcie, Z6), Safari, Firefox i WebKit, Lighthouse, sesje
z użytkownikami; reszta jak w „Dokończeniu” E12.

**PR-y:** (1) dokumentacja i bramka (etykieta `E12c`, decyzja K2); (2) zamiana; (3) dowód
G12p3 i odświeżone G12p, G12p2, G6p2.

**Status:** ✅ zrobione 07.12.2026. PR #235 (dokumentacja i bramka), #236 (zamiana), PR 3
(dowód). G12p3 zaliczona na `main` `b15fa2c` (przebieg `ci.yml` 47850540965, 9/9 PASS;
`docs/gates/G12p3.passed.json`, raport `docs/gates/G12p3.md`); w tym samym przebiegu G12p
(9/9), G12p2 (7/7) i G6p2 (7/7) ponownie zielone na nowych trasach (dowody odświeżone).
G12p3 w macierzy `gate` (`ci-ok`). Pomiar 60 fps lokalnie w raporcie (poza bramką, Z6).

**Zmiany po zaliczeniu G12p3 (ADR-0010 „Zmiany”):** 08.12.2026: widoczny tekst w polach
czatu i opisu strategii, Czat i Konto na środku (#247); czas w strefie przeglądarki z datą
(D19), ikona „Moje konto” i wyszukiwarka z podpowiedziami (#249); „Moje konto” z pocztą
Resend (#252). 09.12.2026: werdykt kierunku w karcie oceny, tabeli i grani (#256).
Audyt końcowy 09–10.12.2026: polityka prywatności i pełna kopia danych konta (#264);
obserwowanie aktywa i zapis strategii z Laboratorium (#265); martwy kod kóz usunięty,
a wyjątki ruchu zapisane w `spojnosc.md` (#266); e2e stanów konta i werdyktu (#272);
tabela „Dlaczego?” na telefonie oraz test bez przewijania w poziomie, który porównuje
z `clientWidth`, a nie z `innerWidth` (#276). Dowody G12p, G12p2, G12p3 i G6p2 odświeżone
na `main` po audycie (`docs/recenzje/rozszerzenie-audyt-koncowy.md`, D1).

### E12a: projekt

1. Persony (początkujący, średniozaawansowany, quant) i 4 zadania kluczowe: "czy dziś działać?", "co jest warte uwagi?", "dlaczego taka ocena?", "jak wypadłaby moja strategia?".
2. Architektura informacji i makiety niskiej wierności w Figma.
3. Design system: kolory (z rozróżnieniem wzrostów i spadków dostępnym dla osób z daltonizmem), typografia, siatka, komponenty: karta dowodu, stożek scenariuszy, wskaźnik gotowości, pasek ryzyka, wykres kalibracji.
4. **Prototyp w Lovable** (przygotuję prompt): klikalna wersja 5 widoków na danych przykładowych; sesje z 5 osobami; lista poprawek.

### E12b: implementacja

| Widok                          | Zawartość                                                                                                                                                                    |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Strona główna (publiczna)      | Opis produktu, Pogoda rynkowa w wersji publicznej, wyniki Ledgera                                                                                                            |
| Pogoda rynkowa                 | Reżim, Indeks Gotowości z wyjaśnieniem składowych, 3 największe zmiany ocen od wczoraj, Radar okazji (top 10)                                                                |
| Strona aktywa (SSR, publiczna) | Wykres ceny z poziomami, stożek scenariuszy 4 h / 24 h / 7 d, narracja, adwokat diabła, karty dowodów z historią trafień agentów, karta ryzyka, warunek unieważnienia, newsy |
| Radar okazji                   | Tabela z filtrami (horyzont, ryzyko, kategoria), sortowanie po przewadze skorygowanej o ryzyko                                                                               |
| Wiarygodność                   | Wykresy kalibracji, Brier w czasie, ranking agentów per reżim, ablacje                                                                                                       |
| Laboratorium                   | Kreator strategii (formularz na DSL), wyniki backtestu, porównanie strategii, ostrzeżenia o przeuczeniu                                                                      |
| Alerty                         | Lista reguł, kanały, historia                                                                                                                                                |
| Zapytaj rynek                  | Czat z odpowiedziami zawierającymi odnośniki do dowodów                                                                                                                      |
| Konto                          | Profil, kwestionariusz ryzyka, język, 2FA, passkeys, sesje, eksport i usunięcie danych                                                                                       |
| Bot                            | Szkielet sekcji (wypełniany w E14)                                                                                                                                           |

Technika: React Server Components dla stron publicznych, TanStack Query dla danych interaktywnych, hook WebSocket z automatycznym wznawianiem, `next-intl` (PL/EN), Lightweight Charts (cena), ECharts (stożki, kalibracja), klient API generowany z OpenAPI, PWA (manifest, service worker, Web Push w E13). Każdy stan pusty, ładowania i braku danych ma osobny projekt, zgodnie z zasadą "brak danych to stan jawny".

Wymóg licencyjny: plan CoinGecko Demo wymaga atrybucji, więc widoki z danymi CoinGecko pokazują dopisek „Data by CoinGecko” z linkiem (test w E12b).

### Testy

| Co sprawdzamy       | Jak                                                                               | Narzędzie                | Wynik poprawny                                         | Przy niepowodzeniu                          |
| ------------------- | --------------------------------------------------------------------------------- | ------------------------ | ------------------------------------------------------ | ------------------------------------------- |
| Komponenty          | Testy jednostkowe komponentów z danymi brzegowymi (brak danych, wartości skrajne) | Vitest + Testing Library | 100% przechodzi; pokrycie komponentów domenowych ≥ 80% | Poprawić komponent                          |
| Ścieżki użytkownika | 4 zadania kluczowe + rejestracja + backtest                                       | Playwright               | Zielone na Chromium, Firefox, WebKit, mobile           | Blokada G12                                 |
| Regresja wizualna   | Zrzuty ekranów głównych widoków                                                   | Playwright screenshots   | Różnice tylko zatwierdzone w PR                        | Przegląd i aktualizacja wzorca lub poprawka |
| Dostępność          | Skan każdego widoku                                                               | axe-core w Playwright    | 0 naruszeń krytycznych i poważnych                     | Poprawić przed merge                        |
| Wydajność           | Strona aktywa i Pogoda rynkowa                                                    | Lighthouse CI            | ≥ 90; LCP ≤ 2,5 s                                      | Optymalizacja (cache, rozmiar paczki)       |
| Zgodność z API      | Typy klienta generowane z OpenAPI w CI                                            | tsc                      | Zmiana API bez aktualizacji frontu = błąd kompilacji   | Zaktualizować klienta                       |
| Użyteczność         | 5 sesji moderowanych na staging                                                   | ręcznie, nagrania        | 5/5 zadań kluczowych bez pomocy                        | Poprawki i powtórka z nowymi osobami        |

## E13. Alerty, powiadomienia i monitoring rynku

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

Etap kończy się, gdy reguły alertów użytkowników są sprawdzane po każdej nowej ocenie, a powiadomienie dociera każdym kanałem dokładnie raz, w ciągu 60 sekund.

| Pole       | Treść                                                                                                                            |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Informować użytkownika o istotnych zmianach bez potrzeby ciągłego sprawdzania aplikacji                                          |
| Zależności | G9 (zdarzenia ocen), G6 (konta), G12 (UI ustawień)                                                                               |
| Czas       | 2 tygodnie                                                                                                                       |
| Koszty     | 0 (Resend Free, Telegram, Web Push)                                                                                              |
| Rezultat   | Moduł `alerts`: reguły, ewaluator, kanały (e-mail, Telegram, Web Push, w aplikacji), ciche godziny, limity, dzienne podsumowanie |
| Bramka G13 | Dostarczenie dokładnie raz; p95 opóźnienia ≤ 60 s; brak spamu przy gwałtownym rynku                                              |

### Zakres prac

1. **Typy reguł:** przekroczenie ceny lub poziomu z Levels Agent, zmiana reżimu, odwrócenie oceny fuzji, Indeks Gotowości powyżej/poniżej progu, wzrost niezgody agentów, anomalia, ważne zdarzenie z newsów dla aktywa z watchlisty, depeg stablecoina.
2. **Ewaluator:** konsumuje `assessment.updated`, `candle.closed`, `news_event`; reguły indeksowane po aktywie, żeby nie sprawdzać wszystkich; histereza (reguła nie odpala ponownie, dopóki warunek nie wróci).
3. **Dostarczanie:** zdarzenie `alert.triggered` → kolejka per kanał → idempotencja po (reguła, zdarzenie) w `deliveries`; ponowienia z backoffem; kanał nieudany 5 razy = wyłączony z informacją.
4. **Kanały:** Telegram jako kanał główny (powiązanie konta jednorazowym kodem, komendy /alerts, /watch, /token, /dev), e-mail (Resend, szablony PL/EN, link wypisania), Web Push (VAPID, service worker z E12), powiadomienia w aplikacji.
5. **Ochrona przed zalewem:** limit alertów na użytkownika na godzinę, grupowanie podobnych, ciche godziny w strefie czasowej użytkownika.
6. **Podsumowanie dzienne:** e-mail lub Telegram z Pogodą rynkową i zmianami na watchliście (opcjonalnie).
7. **Monitoring rynku dla zespołu:** wewnętrzne alerty o anomaliach danych i rynku (krach, zatrzymanie giełdy) do kanału administratora.

### Testy

| Co sprawdzamy | Jak                                                   | Narzędzie                   | Wynik poprawny                                            | Przy niepowodzeniu               |
| ------------- | ----------------------------------------------------- | --------------------------- | --------------------------------------------------------- | -------------------------------- |
| Logika reguł  | Tabela przypadków dla każdego typu reguły z histerezą | pytest                      | 100% zgodnych                                             | Poprawić ewaluator               |
| Dokładnie raz | Podwójne zdarzenie, restart workera w trakcie wysyłki | pytest + testcontainers     | 1 dostarczenie                                            | Poprawić idempotencję            |
| Kanały        | Wysyłka na konta testowe e-mail, Telegram, push       | test integracyjny (staging) | Wiadomość odebrana, poprawna treść i język                | Diagnoza konfiguracji kanału     |
| Opóźnienie    | 1000 reguł, symulowany strumień ocen                  | k6 + metryki                | p95 ≤ 60 s                                                | Optymalizacja indeksowania reguł |
| Zalew         | Symulacja krachu: 150 aktywów zmienia reżim naraz     | pytest                      | Limit i grupowanie działają                               | Poprawić limity                  |
| Awaria kanału | Resend zwraca błędy                                   | mock                        | Ponowienia, potem oznaczenie kanału; inne kanały działają | Poprawić izolację kanałów        |

## E14. Trading Bot

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

Bot powstaje w trzech podetapach z osobnymi bramkami, bo każdy kolejny dotyka prawdziwych pieniędzy w większym stopniu. Kończy się, gdy po 30 dniach na testnecie stan zleceń i pozycji nigdy nie rozjechał się z giełdą, a kill switch zatrzymuje wszystko w ≤ 5 s.

| Pole       | Treść                                                                                                                               |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Wykonywać decyzje systemu na koncie użytkownika w wybranym poziomie autonomii, bezpiecznie i audytowalnie                           |
| Zależności | E14a: G9, G11, G12. E14b: G14a, G3 (mikro-VM, Vault). E14c: G14b, G15                                                               |
| Czas       | E14a: 2 tyg.; E14b: 4 tyg. + 30 dni testnetu w tle; E14c: 2 tyg. + 30 dni zamkniętej bety                                           |
| Koszty     | 0 (testnety); w E14c własny mały kapitał testowy, np. 50–100 USD                                                                    |
| Rezultat   | Moduł `bot_core`, proces `executor`, adaptery OKX i Bybit, tryby 0 / 0,5 / 1 / 2 / 3, kill switch, dziennik audytu, sekcja Bot w UI |
| Bramki     | G14a (paper), G14b (testnet), G14c (live z limitami)                                                                                |

### Architektura executora

- **Izolacja:** osobna mikro-VM, osobny obraz, osobny użytkownik bazy z dostępem tylko do schematu `bot`; połączenie z bazą przez Tailscale; jedyny proces, który może odszyfrować klucze (OCI Vault + klucz danych per użytkownik w pamięci, nigdy w logach).
- **Maszyna stanów zlecenia:** `PENDING → SUBMITTED → PARTIALLY_FILLED → FILLED | CANCELED | REJECTED | EXPIRED`; każde przejście zapisane w `bot_events`.
- **Idempotencja:** `clientOrderId` = hash identyfikatora intencji; ponowienie nigdy nie tworzy drugiego zlecenia.
- **SL/TP po stronie giełdy:** składane razem z wejściem (zlecenia warunkowe lub dołączone, zależnie od giełdy), więc chronią pozycję nawet przy awarii serwera.
- **Uzgadnianie stanu co 15 s:** salda, zlecenia otwarte, pozycje z giełdy vs baza; rozbieżność = wstrzymanie bota użytkownika i alert.
- **Silnik ryzyka (w `bot_core`, uruchamiany dwukrotnie: przy tworzeniu intencji i w executorze tuż przed wysłaniem):** ryzyko na transakcję (domyślnie 0,5%, maks. 2%), ekspozycja całkowita, korelacja z otwartymi pozycjami, dzienny limit straty, maks. obsunięcie, seria strat, świeżość danych ≤ 2 min, weto Risk Governora, status DQ, minimalna płynność.
- **Kill switch:** użytkownika (anuluj zlecenia, opcjonalnie zamknij pozycje), globalny administratora, automatyczny (bezpieczniki z silnika ryzyka, błędy giełdy, utrata danych).

**Ścieżka Mózgu AI (ADR-0012, decyzja M20, 16.12.2026):** bot wykonuje kartę decyzji
mózgu (krok M7). Na tej ścieżce kryterium G14a („paper = backtest”) jest częścią G21c,
E14b zależy od G21c i G3, E14c od G14b i G15, a przed wzrostem kapitału obowiązują co
najmniej 2 miesiące zgodności z testami (specyfikacja: 2–3). Prawdziwe zlecenia włącza
wyłącznie właściciel.

### E14a: paper i tryb cienia

1. Polityka użytkownika (DSL z E11 + parametry ryzyka) → intencje zleceń w trybie 0 (propozycje) i 0,5 (wirtualne wykonanie z modelem kosztów z E11).
2. Wirtualny portfel, wyniki vs kup-i-trzymaj, powiadomienia o propozycjach.
3. **G14a:** wyniki paper tradingu zgodne z backtestem tych samych dni (różnica < 1%).

Każda wirtualna transakcja trafia do `trade_outcomes` i zasila pętlę samouczenia z E11a (filtr decyzji, dobór strategii). Eksploracja bandyty odbywa się wyłącznie w trybie paper.

### E14b: integracje giełd i testnet

1. Adaptery OKX (demo przez nagłówek symulacji) i Bybit (testnet) za interfejsem `ExchangeExecution`.
2. Dodawanie klucza: weryfikacja uprawnień przez API giełdy (odrzucenie klucza z prawem wypłat), wymagana biała lista IP executora, test połączenia, szyfrowanie, 2FA przy zapisie.
3. Tryb 1 (zatwierdzanie): powiadomienie z przyciskiem zatwierdzenia, ważność propozycji 5 min.
4. 30 dni pracy na testnecie na kontach testowych z trybów 1–3.
5. **G14b:** 0 rozbieżności stanu niewyjaśnionych; wszystkie testy chaosu zielone.

### E14c: live z limitami

1. Tryby 2 i 3 tylko spot, bez dźwigni; twarde limity globalne (maks. kapitał pod zarządzaniem bota na użytkownika w becie, np. 500 USD).
2. Warunki włączenia: 14 dni w trybie cienia dla trybu 2, 30 dni w trybie 1 lub 2 dla trybu 3; test wiedzy o ryzyku; 2FA.
3. Zamknięta beta z własnym kontem i kilkoma zaproszonymi osobami.
4. **G14c:** 30 dni bez incydentu krytycznego; każda transakcja odtwarzalna z dziennika audytu.

Tryby 2 i 3 korzystają wyłącznie z polityki w statusie champion z rejestru E11a. Dlatego E14c wymaga także zaliczonej bramki G11a.

### Testy

| Co sprawdzamy              | Jak                                                                                                        | Narzędzie                 | Wynik poprawny                                           | Przy niepowodzeniu                        |
| -------------------------- | ---------------------------------------------------------------------------------------------------------- | ------------------------- | -------------------------------------------------------- | ----------------------------------------- |
| Silnik ryzyka              | Losowe kombinacje portfeli, sygnałów i limitów                                                             | Hypothesis                | Żadna przepuszczona intencja nie narusza limitu          | Blokada wszystkich bramek E14             |
| Maszyna stanów             | Wszystkie przejścia, w tym niedozwolone                                                                    | pytest                    | Niedozwolone odrzucone i zalogowane                      | Poprawić                                  |
| Idempotencja               | Podwójne wysłanie tej samej intencji, restart w trakcie                                                    | testnet                   | Jedno zlecenie                                           | Blokada G14b                              |
| Częściowe wypełnienia      | Zlecenia limit na mało płynnych parach testnetu                                                            | testnet                   | Poprawna pozycja i SL dopasowany do wypełnionej ilości   | Poprawić obsługę                          |
| Chaos                      | Utrata sieci 2 min, restart executora z otwartymi pozycjami, 429, przesunięcie zegara, odrzucenie zlecenia | Toxiproxy, testnet        | Stan uzgodniony po powrocie; SL na giełdzie nienaruszony | Blokada G14b                              |
| Kill switch                | Wyzwolenie przy 20 otwartych zleceniach                                                                    | testnet + stoper w teście | Wszystkie anulowane w ≤ 5 s                              | Optymalizacja ścieżki anulowania          |
| Bezpieczeństwo kluczy      | Próba odczytu kluczy z API, logów, zrzutu pamięci workera                                                  | test penetracyjny         | Brak dostępu poza executorem                             | Blokada G14b                              |
| Uprawnienia klucza         | Dodanie klucza z prawem wypłat                                                                             | test integracyjny         | Odrzucony z komunikatem                                  | Poprawić walidację                        |
| Zgodność paper vs backtest | Te same dni i strategia                                                                                    | skrypt                    | Różnica < 1%                                             | Szukać rozbieżności w kosztach lub czasie |

## E15. Bezpieczeństwo, wydajność i odporność

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

Etap kończy się, gdy platforma przechodzi audyt według OWASP ASVS poziom 2, wytrzymuje dziesięciokrotność zakładanego ruchu beta, a ćwiczenie awarii z pełnym odtworzeniem mieści się w RTO 4 h. Bez G15 nie ma publicznego startu ani bota na żywych środkach.

| Pole       | Treść                                                                                                                                                      |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Zweryfikować całość tak, jak zrobiłby to atakujący, duży ruch i awaria dostawcy                                                                            |
| Zależności | G12, G13, G14b                                                                                                                                             |
| Czas       | 2–3 tygodnie                                                                                                                                               |
| Koszty     | 0 (narzędzia open source); opcjonalnie program bug bounty bez nagród pieniężnych                                                                           |
| Rezultat   | Raport audytu ASVS, raport testów obciążeniowych, raport ćwiczenia DR, poprawki, runbooki incydentów, polityka prywatności i regulamin (wersja techniczna) |
| Bramka G15 | 0 podatności wysokich i krytycznych otwartych; NF-01…NF-07 spełnione pod obciążeniem; ćwiczenie DR udane                                                   |

### Zakres prac

1. **Przegląd ASVS L2:** uwierzytelnianie, sesje, kontrola dostępu, walidacja wejść, kryptografia, logowanie, konfiguracja; lista kontrolna w repo.
2. **Testy penetracyjne własne:** OWASP ZAP (pełny skan), testy IDOR i eskalacji uprawnień, CSRF, XSS w narracjach i newsach (treść z LLM i z zewnątrz zawsze sanitizowana), SSRF w adapterach, nagłówki bezpieczeństwa (CSP, HSTS).
3. **Łańcuch dostaw:** SBOM (Syft), skan obrazów i zależności (Trivy, Dependabot), przypięte wersje akcji GitHub, podpisywanie obrazów (cosign).
4. **Testy obciążeniowe (k6):** profil beta ×10: 500 równoczesnych użytkowników, 2000 połączeń WebSocket, 50 backtestów w kolejce, 150 par × pełny cykl analizy; test wytrzymałościowy 24 h.
5. **Odporność:** awaria każdej zależności po kolei (giełda, CoinGecko, dostawca LLM, Valkey, R2, Grafana); oczekiwane zachowanie opisane w tabeli degradacji.
6. **Ćwiczenie DR:** zniszczenie serwera staging, odtworzenie na nowej VM (a także na VPS innego dostawcy, wariant B) z kopii, pomiar RTO i RPO.
7. **Prywatność:** mapa danych osobowych, retencja, eksport i usunięcie konta end-to-end, pseudonimizacja w Langfuse i logach.
8. **Runbooki:** wyciek klucza, awaria giełdy przy otwartych pozycjach bota, przeciążenie, błędne dane z giełdy, koszt LLM poza budżetem.

### Testy

| Co sprawdzamy        | Jak                                     | Narzędzie                 | Wynik poprawny                                        | Przy niepowodzeniu                       |
| -------------------- | --------------------------------------- | ------------------------- | ----------------------------------------------------- | ---------------------------------------- |
| Podatności aplikacji | Pełny skan i testy ręczne wg listy ASVS | OWASP ZAP, Burp Community | 0 wysokich i krytycznych                              | Poprawka, ponowny test; blokada G15      |
| Zależności i obrazy  | Skan                                    | Trivy, Dependabot         | 0 krytycznych bez uzasadnionego wyjątku               | Aktualizacja                             |
| Obciążenie           | Profil beta ×10                         | k6 + Grafana              | NF-01, NF-02 spełnione; 0 błędów 5xx > 0,1%           | Profilowanie, cache, skalowanie workerów |
| Wytrzymałość         | 24 h stałego ruchu                      | k6                        | Brak wycieków pamięci, stabilne opóźnienia            | Diagnoza i poprawka                      |
| Degradacja           | Wyłączanie zależności po kolei          | Toxiproxy, docker stop    | Zachowanie zgodne z tabelą degradacji; komunikat w UI | Poprawić obsługę                         |
| Odtworzenie          | Ćwiczenie DR                            | pgBackRest, Terraform     | RTO ≤ 4 h, RPO ≤ 24 h (beta)                          | Poprawić runbook i automatyzację         |
| Usunięcie danych     | Usunięcie konta testowego               | test E2E + zapytania SQL  | Brak danych osobowych w bazie i logach po 30 dniach   | Poprawić proces                          |

## E16. Wdrożenie produkcyjne i publiczne uruchomienie

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

Etap kończy się publicznym startem (GA) po zamkniętej i otwartej becie, gdy przez 30 dni bety dostępność wynosi ≥ 99,5%, a lista kontrolna gotowości jest w całości odhaczona.

| Pole       | Treść                                                                                                                                     |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Udostępnić platformę prawdziwym użytkownikom w kontrolowany sposób                                                                        |
| Zależności | G15 (bot w trybach 2–3 dopiero po G14c)                                                                                                   |
| Czas       | Zamknięta beta 3–4 tyg., otwarta beta 4 tyg., przygotowanie GA 1 tydz.                                                                    |
| Koszty     | Od tego etapu: utrzymanie 60–140 USD/mies. (zakładka Fundamenty, sekcja 9)                                                                |
| Rezultat   | Środowisko `production`, decyzja hostingowa (wariant A lub B), beta, strona statusu, dokumentacja użytkownika, publiczny Ledger, start GA |
| Bramka G16 | 30 dni bety: dostępność ≥ 99,5%, 0 incydentów bezpieczeństwa, błędy krytyczne zamknięte; lista gotowości 100%                             |

### Zakres prac

1. **Decyzja hostingowa (ADR):** na podstawie wyników E15 – wariant A (Oracle powiększony) lub B (VPS w UE); `terraform apply` dla `production`; osobne klucze age i sekrety.
2. **Produkcja:** osobna baza (nie współdzielona ze staging), WAL do R2 co 5 min (RPO 1 h → docelowo krócej), wdrożenia przez GitHub Environment `production` z ręcznym zatwierdzeniem, wdrożenie blue-green na poziomie kontenerów (Caddy przełącza ruch po teście dymnym).
3. **Migracja danych:** historia rynkowa i cechy kopiowane ze staging; Ledger startuje z pełną historią prognoz od E7.
4. **Zamknięta beta:** 30–50 zaproszonych osób; formularz zgłoszeń błędów w aplikacji; cotygodniowe poprawki.
5. **Otwarta beta:** rejestracja publiczna z limitem kont dziennie; monitoring kosztów LLM i obciążenia.
6. **Strona statusu** (Better Stack), kanał komunikatów o awariach.
7. **Dokumentacja użytkownika:** jak czytać oceny i prawdopodobieństwa, metodologia agentów, ograniczenia, FAQ, słownik pojęć.
8. **Teksty prawne w wersji roboczej** (regulamin, polityka prywatności, informacja o ryzyku); analiza prawna przed GA zgodnie z Twoją decyzją o odłożeniu jej na później.
9. **Lista gotowości GA:** kopie i DR przetestowane na produkcji, alerty skierowane do Ciebie, limity kosztów, rotacja sekretów, SEO stron aktywów (sitemap, metadane), analityka bez ciasteczek śledzących (np. Plausible self-hosted lub Umami).

### Testy

| Co sprawdzamy            | Jak                                                                     | Narzędzie                          | Wynik poprawny                                          | Przy niepowodzeniu                        |
| ------------------------ | ----------------------------------------------------------------------- | ---------------------------------- | ------------------------------------------------------- | ----------------------------------------- |
| Wdrożenie produkcyjne    | Pełny pipeline z zatwierdzeniem                                         | GitHub Actions                     | Test dymny zielony; przełączenie blue-green bez przerwy | Automatyczny powrót do poprzedniej wersji |
| Kopie produkcyjne        | Odtworzenie produkcji na osobnej VM                                     | pgBackRest                         | Sukces, dane spójne                                     | Blokada otwarcia bety                     |
| Testy dymne po wdrożeniu | Zestaw 20 kluczowych sprawdzeń (API, oceny świeże, narracje, logowanie) | Playwright, pytest                 | 100%                                                    | Automatyczny rollback                     |
| Monitoring syntetyczny   | Ścieżka logowania i strona aktywa co 5 min                              | Better Stack lub Playwright w cron | Zielone                                                 | Alert do Ciebie                           |
| Jakość w becie           | Zgłoszenia użytkowników, metryki błędów (Sentry)                        | przegląd tygodniowy                | Błędy krytyczne zamknięte w ≤ 48 h                      | Wstrzymanie otwierania rejestracji        |

## E17. Utrzymanie, optymalizacja kosztów i dalszy rozwój

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

E17 to tryb ciągły, nie jednorazowy etap: ustala rytm pracy po GA, w którym każda nowa funkcja przechodzi ten sam cykl ADR → implementacja → testy → bramka.

| Pole       | Treść                                                                                  |
| ---------- | -------------------------------------------------------------------------------------- |
| Cel        | Utrzymać jakość, koszty i bezpieczeństwo oraz rozwijać produkt bez erozji architektury |
| Zależności | G16                                                                                    |
| Czas       | Ciągły                                                                                 |
| Koszty     | Wg sekcji 9 Fundamentów; przegląd miesięczny                                           |
| Rezultat   | Rytm operacyjny, raport miesięczny, backlog rozwoju z priorytetami                     |
| Bramka     | Każda nowa funkcja ma własną mini-bramkę z tymi samymi zasadami testów                 |

### Rytm operacyjny

| Częstotliwość              | Czynność                                                                                                                                                        |
| -------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Codziennie (automatycznie) | Kopie, testy kontraktowe zewnętrznych API, kontrola kosztów LLM, monitoring syntetyczny                                                                         |
| Co tydzień                 | Retrening i decyzje promocji modeli, raport ablacji agentów, przegląd alertów i błędów Sentry, aktualizacje zależności (Dependabot)                             |
| Co miesiąc                 | Przegląd kosztów i limitów dostawców, test odtworzenia kopii, przegląd wersji modeli LLM i komunikatów o wycofaniu, raport Ledgera publikowany dla użytkowników |
| Co kwartał                 | Ćwiczenie DR, rotacja sekretów, przegląd ASVS dla nowych funkcji, przegląd ADR                                                                                  |

### Optymalizacja kosztów i wydajności

- Narracje tylko dla aktywów oglądanych lub ze zmianą oceny powyżej progu.
- Destylacja ekstrakcji zdarzeń do małego modelu otwartego, gdy wolumen przekroczy kilka tysięcy dziennie.
- Prompt caching dla stałych instrukcji systemowych; Batch API dla wszystkiego, co nie jest interaktywne.
- Partycjonowanie i retencja danych według faktycznego użycia; archiwum w R2.
- Skalowanie poziome workerów przed zwiększaniem maszyn.

### Backlog rozwoju (po GA, w kolejności)

1. Agenci rozszerzenia: Cross-Asset, Portfolio (z planu ogólnego); agent on-chain dla Solany ma własną kartę E18 poniżej.
2. Wehikuł czasu (odtwarzanie dowolnego dnia z zapisanych dowodów).
3. Lustro błędów poznawczych i stres-testy portfela.
4. Generator strategii z języka naturalnego do DSL.
5. Kolejne giełdy dla bota (Kraken, Coinbase), kontrakty perpetual z twardymi limitami dźwigni.
6. Publiczne API prognoz.
7. Badania: modele bazowe szeregów czasowych, arena agentów społeczności, cyfrowy bliźniak rynku.

Każda pozycja backlogu przed rozpoczęciem dostaje w tym dokumencie własną kartę etapu w tym samym formacie co E0–E16.

## E18. Skaner tokenów on-chain (Solana)

**Status:** ⏸ odłożone (produkt): realizacja po obronie pracy (ADR-0008); karta bez zmian

Etap kończy się, gdy dla każdego nowego tokena z pump.fun platforma w ciągu ok. 10 sekund pokazuje, kto naprawdę go trzyma, jakie portfele są powiązane i jak bardzo spadłaby cena, gdyby sprzedali. Ocena ryzyka jest rozliczana w Forecast Ledger jak każda inna prognoza. Moduł jest **wyłącznie informacyjny**: nie ma przycisku "kup" ani automatycznego snajpowania, bo na pump.fun ok. 96% traderów traci lub zarabia mniej niż 500 USD miesięcznie ([OurCryptoTalk](https://ourcryptotalk.com/news/pump-fun-96-percent-traders-losing-money)).

| Pole       | Treść                                                                                                                                                                                                                                                                                                                   |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Chronić użytkowników przed tokenami kontrolowanymi przez ukrytych operatorów; nowe źródło dowodów dla fuzji                                                                                                                                                                                                             |
| Zależności | G16 (po starcie publicznym), G13 (Telegram), G11a (kalibracja wag oceny)                                                                                                                                                                                                                                                |
| Czas       | 5–6 tygodni                                                                                                                                                                                                                                                                                                             |
| Koszty     | Helius Free: 1 mln kredytów miesięcznie, 10 zapytań RPC na sekundę ([Helius](https://helius.dev/docs/billing/plans)); przy większym ruchu plan Developer za 49 USD/mies. Strumień nowych tokenów: PumpPortal, którego Data API jest darmowe w ramach limitów ([PumpPortal](https://uithub.com/thetateman/Pump-Fun-API)) |
| Rezultat   | Moduł `onchain`: strumień premier, czytnik posiadaczy, wykrywanie operatorów, ocena 0–100, model wpływu sprzedaży, historia twórcy, agent `OnChainRisk`, strona tokenu, komendy Telegrama                                                                                                                               |
| Bramka G18 | Odczyt zgodny z eksploratorem na 50 tokenach; ocena skalibrowana na historii; zużycie kredytów < 80% limitu                                                                                                                                                                                                             |

### Zakres prac

1. **Strumień premier:** websocket PumpPortal (nieoficjalne API strony trzeciej, więc za adapterem) + zapasowo własny odczyt programu pump.fun przez RPC. Bufor ostatnich 1000 premier.
2. **Czytnik on-chain:** top 20 posiadaczy (bez krzywej, pul, lockerów i adresów spalania), pierwszych 20 kupujących, historia portfeli (liczba wcześniej handlowanych tokenów), transfery, stan krzywej i puli. Implementacja własna: kod QuantumOrb ma licencję zabraniającą użycia w innym produkcie.
3. **Wykrywanie operatorów:** graf portfeli z krawędziami "zakup w tej samej transakcji", "wspólne źródło SOL" i "transfer między posiadaczami"; operator = spójna składowa grafu.
4. **Ocena ryzyka 0–100:** pięć składowych (największy operator, świeże portfele, podaż otrzymana transferem, niesprzedani snajperzy, koncentracja top 20) i twarde flagi. Start z jawnymi wagami, potem kalibracja wag na historycznych etykietach ("spadek > 80% w 24 h") w pętli samouczenia L2.
5. **Model wpływu sprzedaży:** spadek ceny = 1 − (R / (R + q))² dla puli o stałym iloczynie, gdzie R to rezerwa tokena w puli, a q to tokeny sprzedane przez powiązane portfele.
6. **Historia twórcy:** liczba premier i odsetek, który ukończył krzywą; seryjny twórca dostaje ostrzeżenie.
7. **Integracje:** agent `OnChainRisk` publikuje `Evidence`; strona tokenu w UI; Telegram: `/token`, `/watch`, `/dev`, alerty premier spełniających filtry użytkownika i przechodzących ocenę twórcy.
8. **Budżet zapytań:** limit odczytów na skan, kolejka, cache wyników; dzienny limit skanów na konto.

### Testy

| Co sprawdzamy         | Jak                                                    | Narzędzie           | Wynik poprawny                                                                | Przy niepowodzeniu                                 |
| --------------------- | ------------------------------------------------------ | ------------------- | ----------------------------------------------------------------------------- | -------------------------------------------------- |
| Dekodowanie kont      | Wektory testowe krzywej i puli z prawdziwych adresów   | pytest              | Wartości zgodne z eksploratorem                                               | Poprawić dekoder                                   |
| Poprawność odczytu    | 50 tokenów porównanych z Solscan (posiadacze, udziały) | skrypt              | 100% zgodności po wyłączeniu adresów infrastruktury                           | Blokada G18                                        |
| Wykrywanie operatorów | Syntetyczne grafy ze znanymi grupami                   | pytest + Hypothesis | Wszystkie grupy wykryte, 0 fałszywych połączeń                                | Poprawić reguły krawędzi                           |
| Wzór wpływu           | Porównanie z symulacją puli x·y = k                    | pytest              | Różnica < 1e-9                                                                | Poprawić implementację                             |
| Jakość oceny          | 500 historycznych tokenów z etykietami                 | MLflow, raport      | Ocena lepiej rozdziela przypadki niż sama reguła twórcy; kalibracja ECE ≤ 0,1 | Wagi pozostają jawne, bez kalibracji               |
| Odporność             | Przerwa strumienia, limit 429 z RPC                    | Toxiproxy           | Wznowienie; skan oznaczony jako niepełny, nigdy jako czysty                   | Poprawić obsługę                                   |
| Budżet                | 24 h ruchu testowego                                   | metryki             | Zużycie kredytów < 80% limitu                                                 | Ograniczyć głębokość odczytu lub plan płatny (ADR) |

## E19. Sygnały transakcyjne: plan transakcji, dziennik i wykresy przyszłości

**Status:** ⏳ w toku (ścieżka sygnałów od 13.12.2026, ADR-0011; kolejność: sekcja „Ścieżka
sygnałów” na początku roadmapy)

Etap kończy się, gdy dla każdej z 20 par strona pokazuje albo plan transakcji z pewnością
≥ 60% i dodatnim oczekiwanym wynikiem po kosztach, albo „Brak sygnału”, a każdy sygnał jest
zapisany przed faktem i rozliczony w dzienniku.

**Stan 13.12.2026 po S1–S5 (scalone w #317 i wdrożone 14.12.2026; poprawki audytu 14.12.2026: decyzja S24):** silnik (model z artefaktem bez pickle,
`python -m goatcash.signals report|train|check`, typy w `goatcash/signals/config/types.json`,
Ledger w bazie, krok w workerze co godzinę, API `/v1/signals`, `/v1/signals/history`,
`/v1/assets/{id}/signal` i `/future`), strona (plan transakcji, `/sygnaly`, kolumna „Sygnał”,
„Sygnały teraz”, ścieżki 24 h i 7 dni, kalkulator stopu, kapitał w Koncie), funding i open
interest w ingest, powiadomienia Telegram z kolejką (migracja 0011). Bramki `gates/G19a.yaml`,
`G19b.yaml`, `G19c.yaml` z celami `make`; ⚠️ dowody dopiero po zielonym CI na `main`.
Nadal prawda: żaden typ sygnału nie ma przewagi, więc strona pokazuje „Brak sygnału”.
Do zrobienia poza kodem: sekret `telegram` w SOPS (właściciel, runbook
`docs/runbooks/sygnaly-telegram.md`); ponowny raport z derywatami po zebraniu danych.

**Stan po S0 (13.12.2026):** żaden typ sygnału nie przechodzi strażnika przewagi (same ceny,
ranking i derywaty Bybit; raport `docs/praca/raport-sygnaly.md`), więc wszystkie są
`wyłączone`, a strona pokazuje „Brak sygnału”. Gotowe: dokumentacja, etykieta trzech barier,
strateg, strażnik, rozliczenie, migracja 0010, strona bez liczb „około 50%”. Następne:
S3 (wykresy przyszłości, kalkulator stopu), badanie short 7 dni z derywatami bez nakładania
transakcji, nowe źródła danych.

| Pole       | Treść                                                                                                                                                                                                                   |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Dać użytkownikowi (początkującemu i zaawansowanemu) konkretny plan: co kupić albo sprzedać, gdzie wejść, gdzie stop, gdzie cel, kiedy zamknąć, ile kupić; milczeć, gdy model nie ma przewagi                            |
| Zależności | E19a: G9p, G11p. E19b: G12p3, G19a. E19c: G19a                                                                                                                                                                          |
| Czas       | E19a: 1 tydzień; E19b: 1 tydzień; E19c: 2 tygodnie + zbieranie danych derywatów w tle                                                                                                                                   |
| Koszty     | 0 (dane z publicznych API giełd, obliczenia na serwerze staging; Telegram bez opłat); LLM tylko do opisu sygnału, w limicie z ADR-0009                                                                                  |
| Rezultat   | Moduł `signals` (etykiety trzech barier, model, strateg, strażnik przewagi, Ledger sygnałów), worker co godzinę, API, karta „Plan transakcji”, „Sygnały teraz”, `/sygnaly`, wykresy przyszłości, dane derywatów, alerty |
| Bramki     | G19a (silnik), G19b (strona), G19c (dane i alerty); kryteria: `testy.md`, sekcja 3b                                                                                                                                     |

### Zakres prac

**E19a: silnik sygnałów (`services/platform/src/goatcash/signals`).**

1. **Etykieta trzech barier (`_impl/barriers.py`):** dla chwili decyzji T (zamknięcie świecy 1 h)
   wejście po cenie otwarcia następnej świecy, σ = odchylenie standardowe zwrotów logarytmicznych
   1 h z ostatnich 168 h × √H; long: cel = wejście · e^(k·σ), stop = wejście · e^(−k·σ); short
   odwrotnie. Świece T+1…T+H sprawdzane po kolei: dotknięcie stopu (także gdy ta sama świeca
   dotyka celu) = stop, dotknięcie celu = cel, inaczej koniec czasu z wyjściem na zamknięciu
   świecy T+H. Wynik netto = zwrot logarytmiczny w kierunku transakcji − koszty (S6). Etykieta
   jest znana w chwili zamknięcia świecy wyjścia (trening bierze tylko etykiety znane przed
   początkiem walidacji, z embargiem 24 h).
2. **Cechy (`_impl/features.py`):** 19 cech `fs-1p` z `MarketView(as_of)`, rangi przekrojowe
   (zwrot 24 h i 168 h, z-score, zmienność, wolumen, RSI na tle 20 par w tej samej chwili)
   i kontekst BTC (zwrot 24 h i 168 h, zmienność); od E19c cechy derywatów.
3. **Model (`_impl/model.py`):** LightGBM, osobno long i short, kalibracja izotoniczna na
   ostatnich 20% czasu treningu (jak E8), walk-forward co 91 dni od 2024-01-01; artefakt bez
   pickle (tekst modelu LightGBM + progi kalibracji w JSON) przypięty SHA-256, jak `ml_forecaster`.
4. **Eksperyment i raport (S0, `python -m goatcash.signals report`):** dla każdego wariantu
   barier i strony: liczba przypadków, częstość celu, AUC, Brier względem częstości, tabela
   progów 0,55–0,75 (liczba, trafność, średni wynik po kosztach, statystyka t, miesiące
   z wynikiem dodatnim). Wybór wariantu produkcyjnego: najwyższy średni wynik po kosztach przy
   progu 0,60 wśród wariantów z trafnością ≥ 0,55 na walk-forward; gdy żaden nie spełnia,
   status `wyłączony` dla wszystkich typów i „Brak sygnału” na stronie (zapisane w raporcie).
5. **Strateg (`_impl/plan.py`):** plan transakcji z pewności i zmienności: strefa wejścia
   (od ceny zamknięcia o w = min(0,25·σ_1h·√4, 10% odległości do stopu) w stronę stopu), stop i cel 1 z barier, cel 2 = wejście · e^(±1,5·k·σ),
   „zamknij najpóźniej” = T + H, unieważnienie (cena poza strefą wejścia po 4 h bez wejścia),
   oczekiwany wynik = p·zysk_celu − (1 − p)·strata_stopu − koszty (koniec czasu liczony jak
   stop, zachowawczo), wielkość pozycji = kapitał · ryzyko / (odległość najgorszego wejścia
   w strefie do stopu + koszty) (audyt 13.12.2026, ustalenia 4 i 14).
   Odrzuca kandydata, gdy pewność < `MIN_CONFIDENCE` albo oczekiwany wynik ≤ 0.
6. **Strażnik przewagi (`_impl/governor.py`):** statusy typu sygnału (S8) z rozliczeń
   na żywo i z walk-forward.
7. **Ledger sygnałów (migracja `v0010_sygnaly`):** tabela `signals` (identyfikator UUIDv7,
   para, strona, typ, wersja modelu, chwila decyzji, wejście, stop, cele, horyzont, pewność,
   oczekiwany wynik, status: `active` → `open` → `closed_tp` / `closed_sl` / `closed_time` /
   `invalidated`, wynik netto, chwila rozliczenia); zapis przed faktem, rozliczenie po
   świecach, idempotencja po (para, typ, chwila decyzji).
8. **Worker (`python -m goatcash.signals run`):** co godzinę po `candle.closed` i ocenie E9:
   rozlicza otwarte sygnały, liczy kandydatów, wybiera sygnały (S9, S10), zapisuje.
9. **API:** `GET /v1/signals` (aktywne i otwarte), `GET /v1/signals/history` (dziennik
   z wynikiem łącznym), `GET /v1/assets/{asset_id}/signal` (plan albo „brak sygnału”
   z powodem), z polem `disclaimer`.
10. **Kontrola języka:** tylko integralność tekstu (S12); testy G9p i G12p w części o słowach
    decyzyjnych zastąpione (testy.md, sekcja 3b).

**E19b: strona (`apps/web`, według `docs/frontend-kinowy/spojnosc.md`).**

1. Strona waluty: karta „Plan transakcji” nad wykresem; przełącznik „Początkujący /
   Zaawansowany” (zapamiętany w ciasteczku); początkujący: jedno zdanie i kroki na giełdzie
   (OKX i Bybit, zlecenie z limitem, stop i cel), ilość z kapitału z Konta; zaawansowany:
   szanse cel / stop / czas, oczekiwany wynik, typ sygnału i jego status, historia trafności.
2. „Brak sygnału” z powodem i godziną następnego sprawdzenia; szansa wzrostu z reguły
   awaryjnej (około 50%) nie jest pokazywana, w jej miejscu „Brak przewagi”.
3. Strona główna: „Sygnały teraz” (karty aktywnych sygnałów) i wynik „gdybyś wykonywał każdy
   sygnał” obok „kup i trzymaj BTC”.
4. Przegląd rynku: kolumna „Sygnał” (Kup / Sprzedaj / —) i filtr „tylko z sygnałem”.
5. Zakładka `/sygnaly`: aktywne, otwarte i zamknięte sygnały z wynikiem, trafność i średni
   wynik każdego typu, typy wyłączone.
6. Wykresy przyszłości: stożek 24 h i 7 dni z kwantyli, 100 ścieżek symulowanych (bootstrap
   zwrotów godzinowych z ostatnich 30 dni, skalowany zmiennością GARCH), linie wejścia,
   stopu i celów z szansą dotknięcia, przełącznik „duchy” (dawne stożki na tle ceny).
7. Kalkulator stopu („szansa wybicia przez sam szum w 24 h”) i kapitał oraz ryzyko na
   transakcję w Koncie.

**E19c: dane i alerty.**

1. Ingest funding, open interest, likwidacji i basis z OKX i Bybit co 5 min (karta E4,
   „Dokończenie w ścieżce produktu”, tabele `funding_rates`, `open_interest`).
2. Agent Derywaty (dowód `Evidence`) i cechy derywatów w modelu sygnałów; ponowny raport S0.
3. Alerty na Telegram (karta E13, kanał Telegram) dla sygnałów i poranny brief.
4. Narrator opisuje aktywny sygnał; walidator sprawdza kierunek i liczby z sygnałem.

### Testy

| Co sprawdzamy                | Jak                                                                                                    | Narzędzie          | Wynik poprawny                                                                                                     | Przy niepowodzeniu            |
| ---------------------------- | ------------------------------------------------------------------------------------------------------ | ------------------ | ------------------------------------------------------------------------------------------------------------------ | ----------------------------- |
| Etykieta trzech barier       | Niezależne przeliczenie świeca po świecy w czystym Pythonie na losowych seriach; obie bariery w świecy | Hypothesis         | 100% zgodnych etykiet, wyników i chwil wyjścia; obie bariery = stop                                                | Blokada G19a                  |
| Brak zaglądania w przyszłość | Zmiana świec po T nie zmienia cech, pewności ani planu w T; trening tylko na etykietach znanych        | Hypothesis, pytest | Wynik identyczny bit w bit                                                                                         | Blokada G19a                  |
| Sygnał i szum                | Serie z wbudowaną przewagą i czysty szum przez cały potok                                              | pytest             | Sygnał: trafność ≥ 0,6 przy progu; szum: < 1% kandydatów ≥ 0,60                                                    | Poprawić model lub kalibrację |
| Strateg                      | Ręczne przeliczenie planu (stop, cele, strefa, wielkość, oczekiwany wynik); losowe wejścia             | pytest, Hypothesis | Różnica < 1e-9; nigdy sygnał z pewnością < 0,60 albo wynikiem ≤ 0                                                  | Blokada G19a                  |
| Strażnik przewagi            | Tabela przejść statusów na przypadkach brzegowych (29/30 sygnałów, równo 55%, równo 0)                 | pytest             | 100% zgodnych                                                                                                      | Poprawić reguły               |
| Ledger sygnałów              | 200 rozliczeń = ręczne przeliczenie; podwójny zapis; zapis po fakcie                                   | pytest + Postgres  | Wynik do 1e-12; jeden wiersz; zapis po fakcie odrzucony                                                            | Blokada G19a                  |
| API                          | Schemathesis na nowych endpointach                                                                     | Schemathesis       | 0 niezgodności, 0 błędów 500, `disclaimer` w 100% odpowiedzi                                                       | Blokada G19a                  |
| Strona                       | Vitest karty (sygnał, testowy, brak sygnału), Playwright, axe, telefon, liczby karty = API             | Vitest, Playwright | 0 naruszeń krytycznych; żadnej liczby pewności < 60% na stronie                                                    | Blokada G19b                  |
| Alerty                       | Podwójne zdarzenie sygnału, restart workera, błąd sieci, przeterminowanie                              | pytest             | Jeden wiersz na zmianę statusu, wysyłka najwyżej raz (ponowienie tylko po błędzie przejściowym), bez nieaktualnych | Blokada G19c                  |

## E20. Mózg AI, część 1: dane na żywo, laboratorium, modele i ocena okazji

**Status:** ⏳ M0 (dokumentacja i plan, 16.12.2026); M1–M7 ⬜. Plan docelowy: specyfikacja
właściciela [`mozg-ai.md`](mozg-ai.md), decyzja [ADR-0012](../adr/0012-mozg-ai.md); kolejność:
sekcja „Ścieżka Mózgu AI” na początku roadmapy. Specyfikacja jest podzielona na dwa etapy:
E20 (kroki M1–M3, bramki G20a–G20c) i E21 (M4–M6, bramki G21a–G21c); krok M7 (bot) to
istniejący etap E14 (G14b, G14c). Kryteria: `testy.md`, sekcja 3c; wymagania F-48–F-53. **Zasada pewności (W1, decyzja właściciela 16.12.2026, ADR-0012):** karta A/B tylko przy
dolnej granicy oczekiwanego wyniku po kosztach > 0 (5. percentyl bootstrapu blokowego poza
treningiem; jedyna „pewność” na karcie to pewność przewagi ≥ 95%), trafność transakcji
tylko jako fakt historyczny. W2 i W5 rozstrzygnięte według rekomendacji; W3 (budżet LLM)
i W4 (serwer) czekają na „tak” właściciela z kwotą albo liczbami.

Etap kończy się, gdy dane minutowe i arkusz zleceń zapisują się bez dziur, laboratorium
odtwarza transakcje co do grosza tym samym kodem co na żywo, a ocena okazji (klasy A, B,
Obserwacja) przechodzi część techniczną G20c i ma raport z zamrożonego okresu dla każdej
rodziny setupów. Część ekonomiczna G20c decyduje osobno o każdej rodzinie: tylko rodzina,
w której strategia z ML bije wersję bez ML (dolna granica z korektą na liczbę prób)
przy prawdziwym pokryciu przedziałów, wydaje karty A/B; pozostałe zostają w Obserwacji,
a raport mówi to wprost (decyzja M16).

| Pole       | Treść                                                                                                                                                                                                                                                                                                                                         |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | System na żywo wybiera tylko okazje ze zmierzoną przewagą i dla każdej daje kartę decyzji: plan (wejście, SL, cele, czas), pięć parametrów jakości (EV w R i jego dolna granica, przedział conformal, zgodność 20 modeli, znana sytuacja, dowód historyczny), klasę A, B albo Obserwacja i powody                                             |
| Zależności | E20a: G19a i M0. E20b: G20a. E20c: G20b                                                                                                                                                                                                                                                                                                       |
| Czas       | M1: 2 tygodnie + tydzień pomiaru w tle; M2: 2 tygodnie; M3: 3 tygodnie                                                                                                                                                                                                                                                                        |
| Koszty     | 0 do decyzji W2–W4: publiczne WebSockety i REST giełd, RSS, serwer staging (Always Free), GitHub Actions; płatne dane, LLM na żywo i większy serwer tylko po decyzji właściciela z kwotą                                                                                                                                                      |
| Rezultat   | `marketdata` (proces `stream`, WebSockety, dwa znaczniki czasu, archiwum Parquet, historia 1 min), `features` (zbiór minutowy), `backtest` (silnik minutowy, rejestr prób, Monte Carlo, strategie odniesienia), `brain` (skanery, etykiety w R, zespół 20 modeli, conformal, nowość, dowód historyczny, klasy A/B), raport zamrożonego okresu |
| Bramki     | G20a (dane), G20b (laboratorium), G20c (modele i ocena okazji); kryteria: `testy.md`, sekcja 3c                                                                                                                                                                                                                                               |

### Mapa: moduł specyfikacji → kod (stan 16.12.2026)

| Nr  | Moduł specyfikacji         | Jest w repo (do rozbudowy)                                                                                                                          | Brakuje (zakres E20)                                                                                                                     | Krok   |
| --- | -------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| 1   | Zbieranie danych na żywo   | `marketdata`: REST co 1 h (OKX, Bybit, 20 par), funding, OI, premia, `dq.py`, `gaps.py`; puste tabele `trades_agg_1m`, `orderbook_top` (v0001)      | WebSockety, świece 1 min, transakcje, arkusz 20 poziomów, likwidacje, `exchange_ts` + `received_at`, opóźnienie, Parquet, historia 1 min | M1     |
| 2   | Silnik cech                | `features`: `fs-1p` (19 cech 1 h), `MarketView(known_at)`, ten sam kod w treningu i na żywo                                                         | zbiór minutowy 150–300 cech (okna 5 min, 1 h, 4 h, 1 dzień): arkusz i przepływ, derywaty, kontekst; on-chain i sentyment później         | M2     |
| 3   | Detektor reżimu            | `agents/_impl/hmm.py` (własny Gaussian HMM, agent Reżim)                                                                                            | 5 nazwanych stanów z pewnością, co godzinę, lista reżimów dozwolonych dla strategii                                                      | M4     |
| 4   | Skanery okazji             | carry (`signals/_impl/carry*.py`), bariery i katalog typów E19                                                                                      | skanery co minutę: wybicie, powrót do średniej, squeeze, carry, zdarzenia                                                                | M3     |
| 5   | Modele ML                  | LightGBM trzech barier z kalibracją (`signals`), kwantyle z CQR i SHAP (`ml`), walk-forward z purgingiem i embargiem (`ml/_impl/splits.py`)         | zespół 20 modeli rozkładowych w R na rodzinę, ACI/EnbPI, zgodność, detektor nowości, meta-labeling, dowód historyczny                    | M3     |
| 6   | Analityk LLM               | brama LLM, Narrator, Adwokat, czat, walidator liczb (`llm`); pusta tabela `news_items`; projekt Agenta Zdarzeń (karta E10a, `fundamenty.md` 1b i 3) | ingest newsów, rekord zdarzenia, 5 przebiegów, katalog zdarzeń z reakcją cen, pomiar trafności według typu                               | M5     |
| 7   | Silnik decyzji             | strateg planu E19 (`signals/_impl/plan.py`), limit 3 w jednym kierunku                                                                              | klasy A/B/Obserwacja, zgodność z reżimem, wybór przy braku miejsc, cele częściowe, karta decyzji JSON                                    | M4     |
| 8   | Strażnik ryzyka            | reguły oceny ryzyka (`fusion/_impl/risk.py`), schemat `bot.kill_switches`                                                                           | cała tabela specyfikacji (kapitał, dzienny limit, obsunięcie, ekspozycja, dźwignia, wyłącznik, świeżość, zmiana limitów po 24 h)         | M4     |
| 9   | Laboratorium               | backtester 1 h tylko long (`backtest`), walk-forward w raportach                                                                                    | silnik minutowy long i short z arkuszem, fundingiem i opóźnieniem, Monte Carlo, krachy, rejestr prób, DSR, PBO                           | M2     |
| 10  | Uczenie ciągłe, monitoring | Ledger i Evaluator, strażnik przewagi, workflow `ml-model.yml`, OTel, Prometheus, Grafana                                                           | douczanie co tydzień (mistrz i pretendent), dryf (PSI, KS), PSR, CUSUM, rekalibracja co tydzień, spadek klasy                            | M6     |
| 11  | Panel                      | Next.js: plan transakcji, `/sygnaly`, wykresy przyszłości, SHAP, `/metody`                                                                          | stan systemu, pogoda rynkowa, okazje na żywo z odrzuconymi, pozycje, zdrowie strategii, dziennik decyzji, czat „dlaczego”                | M5     |
| 12  | Bot wykonawczy             | schemat `bot.*` (paper, testnet, live), ADR-0006; executor pusty                                                                                    | wykonanie karty decyzji, Paper, Półautomat, Automat, uzgadnianie pozycji, stop-loss na giełdzie                                          | M6, M7 |

### Zakres prac

**M1 / E20a: dane na żywo i historia** (moduł 1; PR-y: (a1) biblioteka `goatcash.stream`:
parsery, lokalny arkusz, agregaty minutowe, kontrola jakości, transport, rejestrator kaset
i workflow `stream-record.yml` (16.12.2026, decyzje M25–M28); (a2) zapis do bazy, migracja,
rola bazy, usługa `stream` w Compose, testy na kasetach z serwera; (b) historia 1 min, newsy
RSS i archiwum Parquet; (c) raport tygodnia i pomiar
miejsca z dowodem G20a).

1. Adaptery WebSocket OKX i Bybit w `marketdata` (implementacja metod, które dziś zgłaszają
   `NotImplementedError`): świece 1 min, transakcje (agregat minutowy: wolumen kupujących
   i sprzedających, liczba, największa transakcja), arkusz 20 poziomów, funding, OI,
   likwidacje, ceny stablecoinów (USDT, USDC, DAI; wejście wyłącznika depeg) i status
   giełdy (komunikaty o awariach i przerwach; wejście „problemu giełdy”). Arkusz: żadna
   z giełd nie ma publicznego kanału z dokładnie 20 poziomami, więc proces utrzymuje
   lokalny arkusz z kanału pełnego z kontrolą ciągłości numerów (decyzja M25; OKX `books`, Bybit
   `orderbook.50`; nazwy kanałów i limity sprawdzone w dokumentacji giełd przed PR (a))
   i z niego tnie 20 poziomów: migawka co 1 s w pamięci, agregat minutowy do
   `orderbook_top` (spread, głębokość ±0,5% i ±1%, nierównowaga, zlecenia znikające przed
   realizacją). Sprawdzić, czy kanał likwidacji nie jest próbkowany. Ponowne łączenie
   z wykładniczym opóźnieniem, uzupełnianie dziur z REST, sygnał „żyję” co 10 s.
2. Każda wiadomość ma `exchange_ts` i `received_at`; opóźnienie = różnica, histogram w OTel.
3. Kontrola jakości rozszerzona na dane minutowe: dziury, duplikaty, absurdalne ceny
   (istniejące reguły `dq.py`), opóźnienie > 30 s jako stan „brak świeżych danych”
   (wejście strażnika ryzyka w M4).
4. Nowy proces `stream` w Compose (osobny kontener), publikacja `candle.closed` 1 min na
   magistrali (ADR-0003); worker godzinowy E19 bez zmian.
   4a. **Newsy od pierwszego dnia, bez LLM** (specyfikacja: „od pierwszego kroku dane na żywo
   zapisują się bez przerwy”): ingest RSS giełd i projektów oraz pozostałych darmowych
   źródeł z karty E10a do `news_items` z `received_at`; analityk LLM dochodzi dopiero
   w M5, ale historia newsów zbiera się od M1. Darmowe dane on-chain (podaż stablecoinów
   z DefiLlama) tak samo; płatne on-chain według W2.
5. Historia: świece 1 min, funding i OI z darmowych API i archiwów giełd za 3–5 lat dla
   20 par; źródło, zakres i luki każdej serii w raporcie kroku. Daty krachów potrzebne
   w M4 (03.2020, 05.2021, 05.2022, 11.2022, 08.2024) sprawdzone osobno (decyzja M13).
6. Archiwum surowych migawek w Parquet (zstd) z retencją (decyzja M22): surowe migawki co
   1 s przez 30 dni, potem migawki co 10 s, a po roku tylko agregaty minutowe. Szacunek
   przed pomiarem: 20 poziomów co 1 s dla 30 par na 2 giełdach to ok. 3 GB dziennie bez
   kompresji i 0,4–0,8 GB po zstd, czyli 150–300 GB rocznie bez retencji (więcej niż
   wolumen 100 GB). Pomiar przyrostu, CPU i RAM przez tydzień (decyzja M5 w ADR-0012);
   lista par: 20, rozszerzenie do 30 po pomiarze (W5).

**M2 / E20b: laboratorium** (moduły 2 i 9; PR-y: (a) cechy minutowe; (b) silnik minutowy,
rejestr prób, strategie odniesienia, Monte Carlo).

1. Zbiór cech minutowych (wersja = hash definicji, jak `fs-1p`) z `MarketView(known_at)`
   liczonym po `received_at`: trend i momentum, zmienność (ATR, realizowana, zawężanie
   zakresu), arkusz i przepływ, derywaty (funding, zmiana OI, likwidacje, basis), kontekst
   (siła względem BTC, korelacje), jakość coina (wiek notowania, wiarygodność wolumenu:
   zgodność między giełdami i z transakcjami, znikające zlecenia jako wskaźnik spoofingu).
   Cechy z innych źródeł (Nasdaq, dolar, on-chain, sentyment) dopisuje się, gdy jest
   darmowe źródło (W2). Każda cecha ma znacznik **archiwalna** (jest historia z archiwów:
   świece 1 min, funding, OI, premia i basis, metryki 5 min Binance, transakcje
   z archiwów) albo **tylko od M1** (arkusz, likwidacje, agregaty z własnego WebSocketu);
   decyzja M15.
2. Backtester zdarzeniowy minutowy w `backtest` (long i short, zlecenia limit i market,
   wypełnienie z arkusza i poślizg z głębokości, prowizje maker/taker giełdy, funding co 8 h,
   opóźnienie decyzji, luka przez stop), wołający **ten sam kod strategii co na żywo**
   (strategia dostaje zdarzenia, nie ramkę danych). Luka przez stop wypełnia się po gorszej
   z cen (otwarcie albo stop); w oknach krachów poślizg ×10 (decyzja M13).
3. Rejestr prób: każdy przebieg (parametry, okres, wynik, hash kodu) w tabeli; korekta za
   liczbę prób (Deflated Sharpe Ratio, PBO). Przebieg bez wpisu do rejestru jest błędem.
4. Dwie strategie bez ML jako punkt odniesienia (wybicie z konsolidacji zgodne z trendem
   i powrót do średniej) oraz Monte Carlo (losowanie kolejności i bloków transakcji).

**M3 / E20c: modele i ocena okazji** (moduły 4 i 5; PR-y: (a) skanery i etykiety w R;
(b) zespół, kalibracja, conformal, nowość, dowód historyczny; (c) klasy, krzywa
ryzyko–pokrycie, raport zamrożonego okresu).

1. Skanery co minutę dla pięciu rodzin setupów (wybicie, powrót do średniej, squeeze,
   carry, zdarzenia; zdarzenia po M5); skaner zgłasza kandydata z ceną, stopem i celem
   rodziny, nie decyduje.
2. Etykieta potrójnej bariery w R: stop = 1R, cele rodziny (asymetryczne), limit czasu,
   koszty w R; uogólnienie `signals/_impl/barriers.py` w nowym pliku (bez zmiany pliku E19
   do scalenia S13), ta sama zasada „świeca z obiema barierami = stop”.
3. Zespół 20 modeli LightGBM w regresji kwantylowej (bootstrap okresów i próbek) na
   rodzinę, z osobnym modelem średniej i naprawą krzyżujących się kwantyli (sortowanie);
   zgodność = liczba modeli, których prognozowany wynik po kosztach jest > 0, oraz rozrzut
   prognoz poniżej progu z walidacji (decyzja M23). Modele M3 używają **tylko cech
   archiwalnych** (decyzja M15).
4. Trzy rozłączne okna z embargiem (decyzja M17): trening → kalibracja (izotoniczna albo
   Venn-Abers, przedział conformal ACI albo EnbPI, wybór progu z krzywej ryzyko–pokrycie)
   → dowód (dowód historyczny: podobne sygnały, shrinkage bayesowski, dolna granica
   z bootstrapu stacjonarnego z korektą Holma). ACI aktualizuje się tylko na rozliczonych
   wynikach. Do tego detektor nowości (Isolation Forest na cechach), meta-labeling, SHAP
   z `pred_contrib`.
   4a. Epizody zamiast minut (decyzja M18): jeden kandydat na epizod (para × rodzina, do
   wyjścia albo limitu czasu); „podobne sygnały” = ta sama rodzina, reżim i kwintyl
   prognozowanego wyniku; liczności zawsze jako n efektywne.
5. Klasy A, B i Obserwacja z tabeli specyfikacji (progi w konfiguracji), selekcja z krzywej
   ryzyko–pokrycie, alarm „trafność > 80% w backteście”.
6. Zamrożony okres (ostatnie 6 miesięcy **archiwów** w chwili startu M3, ADR-0012 decyzja
   M8): jedna próba; porównanie z wersją bez ML (strategie odniesienia z M2); ≥ 300
   zdeduplikowanych sygnałów rodziny na walk-forward przed nim i ≥ 100 na nim. Cechy
   „tylko od M1” wchodzą później, jako pretendent w cotygodniowym douczaniu (M6), oceniany
   na danych po zamrożonym okresie (decyzja M15).

### Decyzje asystenta E20 (zgoda ogólna właściciela 13.12.2026; właściciel może każdą zmienić)

Decyzje M1–M10 są w ADR-0012. Dalsze:

| Nr  | Decyzja                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| M11 | Specyfikacja ma 7 kroków, a kontrola bramek (`scripts/gate_guard.py`, `scripts/check_requirements.py`) przyjmuje fazy etapu a–c. Zamiast zmieniać kontrolę bramek: dwa etapy, E20 (M1–M3: G20a–G20c) i E21 (M4–M6: G21a–G21c), a M7 to istniejący etap bota E14 (G14b, G14c), bo specyfikacja i karta E14 opisują ten sam executor. Wpis zależności do `gates/requirements.yaml` i plik `gates/G20a.yaml` dodaje pierwszy PR kodu M1, z niezależnym recenzentem (zmiana kontroli bramek, „Tryb ścieżki pracy”, pkt 5). Ten PR (M0) zmienia tylko dokumentację.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| M12 | Koszty w R liczone w każdej decyzji: prowizja maker albo taker giełdy (z konfiguracji), poślizg z głębokości arkusza w chwili decyzji, funding do końca limitu czasu, spread; dla danych bez arkusza (historia sprzed M1) koszty jak S6 (0,1% + 0,05% na stronę) i adnotacja w raporcie.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| M13 | Testy krachów: dane 1 min z darmowych archiwów giełd dla dat ze specyfikacji; gdy dla daty nie ma danych 1 min ani arkusza, test idzie na najdrobniejszych dostępnych świecach i raport mówi to wprost (bez udawania, że to test minutowy).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| M14 | Zasada pewności W1 (ADR-0012) jest jedną funkcją progu w Pythonie i TypeScript, sprawdzaną w API, na stronie i w danych dla modeli językowych (lekcja S21: reguła progowa potrzebuje trzech miejsc naraz).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| M15 | **Po recenzji planu (16.12.2026, `docs/recenzje/mozg-ai-plan.md`, B1):** zamrożone 6 miesięcy pochłonęłyby wszystkie własne dane z WebSocketu. Dlatego modele M3 używają tylko cech archiwalnych (historia z archiwów giełd), a cechy „tylko od M1” (arkusz, likwidacje, agregaty z własnego WebSocketu) wchodzą jako pretendent w cotygodniowym douczaniu w M6, oceniany na danych po zamrożonym okresie, gdy zbierze się ≥ 6 miesięcy zapisu.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| M16 | **Jawne odstępstwo od ścisłej kolejności specyfikacji (recenzja, W5):** G20c ma część techniczną, która zalicza bramkę i odblokowuje M4–M5 (strażnik ryzyka, dziennik i panel mają wartość także bez przewagi), i część ekonomiczną, która osobno dla każdej rodziny decyduje o kartach A/B, a M6 i M7 startują dopiero, gdy przeszła ją co najmniej jedna rodzina. Powód: przy wynikach S0–S13 ścisła kolejność najpewniej zatrzymałaby budowę strażnika i panelu na stałe, choć to one chronią przed stratą. Zasada „brak przewagi = brak transakcji” zostaje. Właściciel może wrócić do ścisłej kolejności.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| M17 | Trzy rozłączne okna z embargiem: trening → kalibracja i wybór progu → dowód. Dolna granica liczona na tych samych danych, na których wybrano próg, byłaby zawyżona (recenzja, B2). Korekta Holma na liczbę podzbiorów (rodzina × reżim × koszyk) z rejestru prób.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| M18 | Jeden kandydat na epizod setupu (para × rodzina, do wyjścia albo limitu czasu); „podobne sygnały” = ta sama rodzina, reżim i kwintyl prognozowanego wyniku; liczności jako n efektywne (recenzja, B3; lekcja S24 o nakładaniu).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| M19 | Szum w teście „sygnał i szum” to prawdziwe zwroty z blokowo przetasowanymi etykietami i serie GARCH z rozkładem t; kryterium 0 przebiegów z kartą na ≥ 300 (górna granica fałszywych alarmów ≤ 1%); przewaga wbudowana +0,3R na n = 500 wykryta w ≥ 80% (recenzja, W9).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| M20 | Krok M7 a karta E14: na ścieżce Mózgu kryterium G14a („paper = backtest, < 1% różnicy”) jest częścią G21c, E14b zależy od G21c i G3 (zamiast G14a), E14c od G14b i G15, a czas zgodności przed wzrostem kapitału to co najmniej 2 miesiące (specyfikacja: 2–3; dłuższy z wymogów). Wpis do `gates/requirements.yaml` przy starcie M7, z niezależnym recenzentem (recenzja, W15).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| M21 | Strażnik gwarantuje niezmienniki przed transakcją (planowane ryzyko ≤ limit, zero nowego ryzyka po przekroczeniu limitu dziennego albo progu obsunięcia); strata zrealizowana przy luce przez stop jest miarą raportową (recenzja, W13).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| M22 | Retencja surowych migawek arkusza: 30 dni co 1 s, potem co 10 s, po roku tylko agregaty minutowe; kryterium CPU w G20a (recenzja, W14).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| M23 | Zgodność zespołu = liczba modeli z prognozowanym wynikiem po kosztach > 0 i rozrzut prognoz poniżej progu z walidacji (sam znak prawie zawsze się zgadza przy bootstrapie); osobny model średniej i naprawa krzyżowania kwantyli (recenzja, D17–D18).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| M24 | Paper trading (G21c): do 100 transakcji, najwyżej 12 tygodni, mistrz zamrożony na czas pomiaru; PSR liczony na wynikach transakcji w R, Sharpe roczny tylko informacyjnie (PSR ≥ 95% z dziennych zmian po 4–8 tygodniach wymagałby rocznego Sharpe 4,2–6,0, recenzja, B4).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| M25 | **Spójność arkusza bez sumy kontrolnej (16.12.2026, dokumentacja OKX API v5):** OKX oznaczył `checksum` w kanale `books` jako przestarzały (zawsze 0), więc recenzja planu zakładała nieistniejącą kontrolę. Spójność sprawdzamy ciągłością numerów: OKX `prevSeqId` = poprzedni `seqId` (wiadomość „bez zmian” i reset numeracji po przerwie technicznej dozwolone), Bybit `u` rosnące; luka albo arkusz skrzyżowany (najlepszy bid ≥ najlepszy ask) czyści arkusz do nowej migawki. Czy Bybit zwiększa `u` zawsze o 1, potwierdza kaseta z serwera (PR a2); do tego czasu sprawdzamy tylko monotoniczność. OKX nie podaje czasu wysłania świecy 1 min: dla tych świec `exchange_ts` jest pusty, a kontrola opóźnienia ocenia transakcje i arkusz (raport M1 mówi to wprost).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| M26 | **Nowy moduł `goatcash.stream` zamiast rozbudowy `marketdata`:** druga rozmowa zmienia `marketdata/__main__.py`, `runtime.py` i skrypty ról bazy; proces na żywo w osobnym module nie dotyka tych plików (ADR-0012, decyzja M6). `stream` korzysta z `marketdata` tylko przez `goatcash.marketdata.api` (typ `DqEvent`, uniwersum); kontrakt import-linter „stream: tylko przez goatcash.stream.api”. `aiohttp` (dotąd zależność pośrednia ccxt, ta sama wersja) staje się zależnością jawną.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| M27 | **PR (a) kroku M1 w dwóch częściach:** (a1) biblioteka bez bazy i bez infrastruktury (scalana od razu); (a2) migracja (`exchange_ts`, `received_at`, metryki arkusza, likwidacje), rola bazy, usługa `stream` w Compose i testy na kasetach, dopiero po scaleniu otwartych PR-ów drugiej rozmowy (#342–#345: migracje 0013 i 0014, `ensure-writer-role.sh`), żeby nie było dwóch gałęzi migracji ani konfliktów w skryptach ról. Funding i OI zostają na razie z REST co godzinę; strumień fundingu i OI dochodzi w a2.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| M28 | **Kasety z serwera staging:** proxy sesji asystenta w chmurze nie przepuszcza WebSocketów ani portów innych niż 443 (sprawdzone 16.12.2026; dopuszczenie hostów `ws.okx.com` i `stream.bybit.com` w środowisku nie pomogło), a giełdy blokują część krajów runnerów GitHub (lekcja E4). Kasety nagrywa `stream-record.yml` (wzór `marketdata-probe.yml`: tylko ręcznie, środowisko `staging`, jednorazowy kontener z wdrożonego obrazu, kaseta w logu). Pierwsze uruchomienie za zgodą właściciela. Do tego czasu testy parserów idą na wiadomościach w kształcie z dokumentacji giełd.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| M29 | **Po niezależnej recenzji PR a1 (`docs/recenzje/mozg-ai-m1-a1.md`, 2 blokery i 15 uwag poprawionych):** transakcje OKX z kanału `trades-all` (adres business, jedna transakcja na wiadomość), bo `trades` łączy dopasowania jednego zlecenia (pole `count`) i nie byłby porównywalny z `publicTrade` Bybit; likwidacje OKX (`liquidation-orders`) to próbka najwyżej jednego zlecenia na kontrakt na sekundę, w kontraktach, więc sumy likwidacji z obu giełd nie są porównywalne wprost (raport M1 mówi to przy każdej liczbie). Po luce arkusza proces prosi o ponowną subskrypcję kanału arkusza pary, a lukę liczy raz; zła wiadomość i błąd subskrypcji nie zrywają połączenia.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| M30 | **Zbieranie danych od razu, przed bazą (prośba właściciela 16.12.2026: „zbieraj dane jak najszybciej”):** druga rozmowa ma otwarte migracje 0014–0017 i zmiany skryptów ról bazy, więc zapis do tabel (PR a2) musiałby czekać dni. Usługa `stream` (`python -m goatcash.stream run`) zbiera więc od pierwszego wdrożenia do archiwum surowego na wolumenie `streamdata` (data-root Dockera na wolumenie danych serwera): każda wiadomość poza kanałami arkusza dosłownie, arkusz jako migawka 20 poziomów co 1 s (surowe zmiany Bybit to ok. 1000 wiadomości na sekundę), pliki godzinowe gzip, ok. 1 GB dziennie po kompresji (do pomiaru w raporcie M1). Bezpiecznik miejsca: poniżej 15% wolnego bez migawek arkusza, poniżej 5% bez zapisu; nic nie jest usuwane (W4). Kontrola jakości i statystyki co minutę w logu. Bez bazy, bez sekretów, bez sieci backend (sieć `stream-egress`), system plików tylko do odczytu. Tabele w bazie (PR a2) odtworzymy z archiwum tym samym `Pipeline`. Po niezależnej recenzji (`docs/recenzje/mozg-ai-m1-a2-0.md`): plik na uruchomienie procesu, odczyt odporny na ucięty człon, awaria zadania albo brak danych z giełdy przez 90 s widoczne (kod wyjścia 1 i restart, healthcheck), arkusze unieważniane po zerwaniu połączenia. Surowe zmiany arkusza są tylko w kasetach (`stream-record.yml`).                                                                                                                                                                                                                                                                                                                                                                                                               |
| M31 | **Droga do przewagi (prośba właściciela 16.12.2026: „masz znaleźć takie rozwiązanie … NIE MA, ŻE SIĘ NIE DA”).** Uczciwy stan: kierunek ceny z darmowych danych nie dał przewagi (S0, S7: 28 wariantów), carry wygasł w 2025 r. (S26), kontrakty kwartalne dały zysk w 100% wejść (S12a). Zasada pewności przewagi (W1) zostaje; „działa” znaczy: system znajduje przewagę, dowodzi jej i dopiero wtedy wydaje kartę, a nie pokazuje liczby, której nie ma. Pięć dźwigni, w tej kolejności: (1) **własne dane od teraz** (M30): przepływ zleceń, arkusz, likwidacje i różnice między giełdami na żywo, których nie da się pobrać wstecz; (2) **rodziny z przyczyną ekonomiczną** w fabryce E21: premia kontraktów kwartalnych (S12a), carry i różnice fundingu między giełdami z wejściem zleceniem z limitem, fale likwidacji, nierównowaga arkusza na krótkich horyzontach, zdarzenia i odblokowania tokenów (M2); (3) **fabryka strategii z korektą na liczbę prób** (Holm, W1): setki wariantów sprawdzanych automatycznie, okna wyboru i oceny rozłączne; (4) **portfel kilku słabych, nieskorelowanych przewag** zamiast jednej mocnej: Sharpe portfela rośnie mniej więcej z pierwiastkiem z liczby niezależnych przewag (np. 3 × 0,9 → ok. 1,56), co jest liczone i raportowane jako osobny kandydat do bramki G21b; (5) **płatne dane** (W2) tylko z dowodem z naszych testów, że darmowe są wąskim gardłem, i z kwotą do decyzji właściciela. Dopóki dowodu nie ma, strona mówi „Brak sygnału” i fabryka szuka dalej. Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.                                                                                                                                                                      |
| M32 | **Historia 1 min od razu, bez bazy (PR b1 kroku M1; „zbieraj dane jak najszybciej”):** usługa `stream-history` (`python -m goatcash.stream history`) pobiera świece 1 min z REST OKX (`history-candles`, dane od 2018 r. dla spot i od 2019–2020 r. dla kontraktów wieczystych, sprawdzone 16.12.2026) i Bybit (`kline`, spot i linear) dla 20 par, spot i kontraktów wieczystych, od 01.2020 (daty krachów z M13), do plików Parquet zstd na wolumenie `streamdata` (`history/<giełda>/<rynek>/<para>/<RRRR-MM>.parquet` z `manifest.json`). Miesiące od najnowszego, w każdym wszystkie serie, więc ostatni rok jest gotowy najpierw; tylko świece zamknięte; braki zostają brakami (liczba brakujących minut w manifeście, bez uzupełniania); zamknięty miesiąc nie jest pobierany ponownie, bieżący co 6 h. Limit 8 zapytań na sekundę na giełdę (OKX pozwala na 10, Bybit na 120), ponawianie przy 429 i 5xx, 403 i nieznana para nie zatrzymują reszty. Ceny jako `Float64` (badania; dokładny `Decimal` zostaje w danych na żywo i w bazie). Szacunek przed pomiarem: ok. 1,5 mln zapytań do OKX (ok. 2 doby) i 0,15 mln do Bybit, kilka GB na wolumenie; liczby z pomiaru w raporcie M1. Sesja asystenta nie ma dostępu do Bybit (blokada kraju), więc pobieranie działa na serwerze. **Pomiar na prawdziwym API OKX 17.12.2026** (z sesji asystenta, ten sam kod): dzień 01.08.2024 BTC spot i SWAP po 1440 świec; BTC 11–12.2026 bez brakujących minut, posortowane, bez duplikatów; zapytania po kolei dawały ok. 4,8 na sekundę (opóźnienie sieci), więc serie jednego miesiąca idą równolegle (4 naraz) pod tym samym limitem: 8,0 zapytania na sekundę przez 60 s bez błędu i bez 429. Decyzja asystenta, zgoda ogólna właściciela 13.12.2026. |
| M33 | **Pierwsze dane z serwera (17.12.2026):** #350 wdrożony (37f319f, usługi `stream` i `stream-history` zdrowe, testy dymne OK); kaseta z `stream-record.yml` (przebieg 49947447691: 60 s, BTC, ETH, USDC; 10 860 wiadomości, SHA-256 gzip `0d14662c…4646d` zgodne z logiem) przeszła przez `Pipeline` bez błędu parsowania, bez błędu giełdy i bez luki w arkuszu na obu giełdach (OKX `seqId`, Bybit `u`), 4 arkusze po 20 poziomów, opóźnienie odbioru z serwera p50 118 ms, p99 356 ms. Wycinek kasety (1199 wiadomości) jest testem regresji `test_stream_cassette.py`. W kasecie OKX ogłasza wycofanie portu 8443 (`notice` 64010), więc adresy OKX przechodzą na port 443, a komunikaty `notice` trafiają do logu. Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| M34 | **Kontrakty z datą wygaśnięcia OKX w historii 1 min, zanim zniknie ich historia (17.12.2026):** OKX nie oddaje świec rozliczonego kontraktu pod jego identyfikatorem (`BTC-USDT-251226`: kod 50047 „has already settled”), a `BTC-USD-261225` (notowany od 10.04.2026) rozlicza się 25.12.2026. Usługa `stream-history` na początku każdego przebiegu wyszukuje notowane kontrakty (jedno zapytanie `public/instruments`, rodziny `<BAZA>-USD` i `<BAZA>-USD_UM` dla par z uniwersum, bez pięcioletnich `_XPERP`) i pobiera ich świece 1 min od notowania (`okx/future/<kontrakt>/`); pomiar 17.12.2026: 24 kontrakty BTC, ETH i SOL, 1440 świec na dzień. To premia kontraktów kwartalnych z S12a (rodzina z przyczyną ekonomiczną, M31) zbierana na OKX od teraz; Bybit (blokada kraju w sesji asystenta) później. Stan premii 17.12.2026 (świece dzienne): BTC-USD-270326 0,70% do wygaśnięcia (ok. 2,6% rocznie; w 100 dniach 1,5–6,1%, mediana 5,0%), ETH-USD-270326 0,40% (ok. 1,5% rocznie), czyli dziś poniżej progu 5% rocznie z S12a. Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| M35 | **Raport 7 dni G20a i funding z WebSocketów (M1, PR c; 17.12.2026):** `python -m goatcash.stream report` liczy z wolumenu `streamdata` (tylko odczyt) wszystkie liczby raportu G20a: świece 1 min z WebSocket dla każdej oczekiwanej serii (pary i stablecoiny × giełdy) w całym oknie, dziury uzupełnione z REST (`stream-history`), zgodność WebSocket–REST (1e-9), opóźnienie p99 (większe z próbki wiadomości i z p99 minutowych potoku), CPU procesu i serwera p95 oraz pamięć (proces mierzy je sam co minutę i zapisuje do archiwum), przyrost miejsca z pełnych dni i prognozę 12 miesięcy ze zajętym już miejscem, likwidacje, raport historii (pary z danymi w każdym roku, brakujące minuty); werdykt progów bez pomiaru = niezaliczony. Workflow `stream-report.yml` (jak `stream-record.yml`: wolumen tylko do odczytu, bez sieci). Strumień dostaje funding i OI na żywo: OKX `funding-rate` i `open-interest` (dosłownie w archiwum), Bybit `tickers` kontraktów (co 100 ms, więc jak arkusz: migawka stanu co minutę). Stablecoiny w historii REST. Niezależna recenzja `docs/recenzje/mozg-ai-m1-c.md` (2 blokery fałszywego zaliczenia, poprawione). Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| M36 | **Newsy od pierwszego dnia bez LLM i bez bazy; etykiety E20a–E21c (M1, pkt 4a; 17.12.2026):** proces `stream-history` (`--news-root /data/stream`) co 5 min pobiera RSS wydawców z `fundamenty.md` (CoinDesk, Cointelegraph, The Block, Decrypt; RSS 2.0 i Atom) oraz ogłoszenia OKX (`/api/v5/support/announcements`, publiczne, z typem: listingi, delistingi, zmiany handlu) i Bybit (`/v5/announcements/index`), i zapisuje każdy nowy wpis (tytuł, link, identyfikator, czas publikacji, lead bez HTML, kategoria, `received_at`) do archiwum surowego `news/` (jak M30; tabela `news_items` w PR a2, deduplikacja po źródle i identyfikatorze). Kod w `goatcash.stream` (zbieranie surowych danych), analiza newsów w module `goatcash.news` w M5. XML z `xml.etree` na expat ≥ 2.4 (ochrona przed rozwinięciem encji sprawdzona testem), limit 5 MB, błąd źródła nie zatrzymuje innych; raport tygodnia liczy nowe wpisy na źródło. Kaseta: prawdziwa odpowiedź ogłoszeń OKX z 17.12.2026. W tym samym PR wpisy E20a–E21c w obu mapach `gates/requirements.yaml` i etykiety w `scripts/github-setup.sh` (decyzja M11, dotąd PR-y M1 szły pod przejściowym `E11`); symulacja `gate_guard` dla 18 otwartych PR-ów bez zmian wyniku; niezależna recenzja `docs/recenzje/mozg-ai-m1-bramki.md`. Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.                                                                                                                                                                                                                                                                                                                                                                                                   |

### Testy

| Co sprawdzamy           | Jak                                                                                                       | Narzędzie             | Wynik poprawny                                                    | Przy niepowodzeniu         |
| ----------------------- | --------------------------------------------------------------------------------------------------------- | --------------------- | ----------------------------------------------------------------- | -------------------------- |
| Adaptery WebSocket      | Nagrane wiadomości giełd (kasety) → rekordy; zerwanie połączenia i powrót                                 | pytest                | 100% zgodnych pól; dziura uzupełniona z REST                      | Blokada G20a               |
| Historia a dane na żywo | Widok na chwilę t z REST i z WebSocket tej samej giełdy → świece i cechy                                  | pytest + Postgres     | Identyczne świece; cechy do 1e-9                                  | Blokada G20a               |
| Tydzień na stagingu     | Raport z bazy: dziury, opóźnienie, CPU, przyrost miejsca                                                  | skrypt raportu        | 0 nieuzupełnionych dziur; p99 < 5 s; CPU p95 < 60%; miejsce ≤ 70% | Blokada G20a               |
| Backtester              | ≥ 20 scenariuszy policzonych ręcznie (limit, częściowe wypełnienie, funding, luka przez stop, opóźnienie) | pytest, Hypothesis    | Wynik co do grosza (Decimal)                                      | Blokada G20b               |
| Jeden kod               | Strategia na odtworzonym strumieniu i w backteście                                                        | pytest                | Identyczne decyzje i zlecenia                                     | Blokada G20b               |
| Komponenty oceny okazji | Wartości referencyjne liczone niezależnie (MAPIE, crepes, wzory zamknięte) na danych syntetycznych        | pytest, Hypothesis    | Zgodność w tolerancji z `testy.md` 3c                             | Blokada G20c               |
| Sygnał i szum           | Potok na przetasowanych etykietach, GARCH-t i serii z przewagą +0,3R (nocny workflow)                     | pytest                | 0 kart A/B na ≥ 300 przebiegów szumu; przewaga wykryta w ≥ 80%    | Blokada G20c               |
| Zamrożony okres         | Jedna próba na rodzinę, ML kontra bez ML, pokrycie, korekta Holma                                         | raport + rejestr prób | Dolna granica różnicy > 0; pokrycie według zasady 7 `testy.md` 3c | Rodzina w Obserwacji (M16) |

### Ryzyka i uczciwe oczekiwania

- Na świecach 1 h kierunek nie miał przewagi (S0, S7). Dane minutowe i arkusz to nowe
  źródło informacji, ale S7 pokazał, że przepływ zleceń 5 min dawał 1–3 punkty AUC; zanim
  dokładamy modele, raport M3 sprawdza, czy nowe dane w ogóle niosą informację (lekcja S7).
- Przewaga, jeśli jest, najpewniej przyjdzie z rodzin z przyczyną ekonomiczną (carry,
  squeeze na likwidacjach, zdarzenia), a nie z czystego kierunku (lekcja S8).
- Przewaga z jednego roku nie jest przewagą (lekcja S9): raporty podają wynik według lat
  i reżimów, a dowód historyczny używa najgorszego roku i bootstrapu blokowego.
- Serwer 2 OCPU / 12 GB: trening zespołów w GitHub Actions (jak `ml-model.yml`), na
  serwerze tylko predykcja; pomiar CPU i RAM w raporcie M1 i M3 (W4).

## E21. Mózg AI, część 2: reżim, decyzja, strażnik ryzyka, analityk LLM, panel i paper trading

**Status:** ⬜ (zależy od części technicznej G20c, decyzja M16). Plan: specyfikacja
[`mozg-ai.md`](mozg-ai.md), [ADR-0012](../adr/0012-mozg-ai.md), mapa modułów, decyzje
M1–M30 i ryzyka w karcie E20;
kryteria bramek: `testy.md`, sekcja 3c; wymagania F-51–F-53.

Etap kończy się, gdy cały mózg działa na żywo w trybie Paper: strażnik ryzyka ma ostatnie
słowo nad każdą kartą decyzji, każda decyzja (także Obserwacja i weto) jest w dzienniku
i da się ją odtworzyć, a po 100 transakcjach paper (najwyżej 12 tygodni) raport pokazuje
progi z sekcji „Oczekiwany wynik” specyfikacji: spełnione albo nie, bez upiększania. M6
startuje tylko wtedy, gdy co najmniej jedna rodzina przeszła część ekonomiczną G20c;
inaczej etap kończy się na M4–M5 (strażnik, dziennik, panel), a mózg zostaje w Obserwacji.
Prawdziwy kapitał (M7) to etap E14 i włącza go wyłącznie właściciel.

| Pole       | Treść                                                                                                                                                                                                                                                                                 |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cel        | Z ocenionych okazji zrobić kartę decyzji z planem, klasą, powodami i weto strażnika, pokazać ją człowiekowi w panelu i sprawdzić cały system w trybie Paper na żywo                                                                                                                   |
| Zależności | E21a: G20c (część techniczna). E21b: G21a. E21c: G21b i co najmniej jedna rodzina po części ekonomicznej G20c. Potem E14b i E14c (M7): G21c (decyzja M20)                                                                                                                             |
| Czas       | M4: 2 tygodnie; M5: 2 tygodnie; M6: 2 tygodnie pracy + do 12 tygodni paper w tle (do 100 transakcji)                                                                                                                                                                                  |
| Koszty     | 0 do decyzji W3 (analityk LLM na stagingu) i W4 (serwer); atrapa LLM w CI                                                                                                                                                                                                             |
| Rezultat   | `bot_core` (strażnik ryzyka z tabeli specyfikacji, wyłącznik), detektor reżimu, silnik decyzji, karta decyzji JSON i tekst, dziennik z odtwarzaniem, `news` (newsy, katalog zdarzeń, analityk LLM), ekrany panelu, alerty, raport tygodniowy, tryb Paper, uczenie ciągłe i monitoring |
| Bramki     | G21a (reżim, decyzja, ryzyko), G21b (analityk LLM i panel), G21c (paper trading i uczenie ciągłe); kryteria: `testy.md`, sekcja 3c                                                                                                                                                    |

### Zakres prac

**M4 / E21a: reżim, silnik decyzji, strażnik ryzyka** (moduły 3, 7, 8; PR-y: (a) strażnik
ryzyka i wyłącznik; (b) reżim, silnik decyzji, karta JSON, dziennik i odtwarzanie;
(c) raport krachów).

1. `goatcash.bot_core` (dziś pusty; w `fundamenty.md` „silnik ryzyka przed transakcją”): każda reguła z tabeli „Strażnik ryzyka” specyfikacji jako czysta
   funkcja z konfiguracją; weto z powodem; ryzyko na transakcję 0,5%, dzienny limit 2%,
   obsunięcie 10% (połowa ryzyka) i 15% (Obserwacja i czekanie na właściciela), ekspozycja
   20% na coin i 100% beta do BTC, limit na grupy skorelowanych coinów, dźwignia ≤ 2x,
   ≤ 5 pozycji, płynność ≥ 20 mln USD i filtr jakości coina (wiek notowania, wiarygodny
   wolumen, zakaz mikro-coinów), wyłącznik anomalii (BTC > 5% w 15 min, depeg stablecoina
   z cen z M1, problem giełdy ze statusu giełdy i anomalii danych), świeżość danych 30 s,
   zwiększenie limitów po 24 h i zmniejszenie od razu („zmniejsz ryzyko / zatrzymaj”
   jednym kliknięciem w panelu, M5). Strażnik gwarantuje niezmienniki przed transakcją;
   strata zrealizowana przy luce przez stop jest miarą raportową (decyzja M21). Kontrakt
   import-linter: `bot_core` nie importuje modułów AI (ADR-0012, decyzja M2).
2. Detektor reżimu: HMM (z `agents`) na zmienności, trendzie, korelacjach i fundingu,
   5 nazwanych stanów, pewność stanu, co godzinę; każda strategia ma listę dozwolonych
   reżimów, przy niepewnym reżimie ryzyko spada.
3. Silnik decyzji: klasa, zgodność z reżimem, wybór najlepszych przy braku miejsc, strefa
   wejścia, typ zlecenia, stop z dala od oczywistych poziomów, cele częściowe, czas;
   wielkość z ¼ Kelly z dolnej granicy EV i rozrzutu, przycięta przez strażnika.
4. Karta decyzji: schemat JSON (coin, kierunek, strefa wejścia, typ zlecenia, SL, TP,
   wielkość, ważność, pięć parametrów, powody, unieważnienie) w `docs/` i w OpenAPI;
   tekst „po ludzku” z tych samych pól.
5. Dziennik decyzji (każda decyzja, także Obserwacja i weto) z hashem wejścia i wersjami;
   `python -m goatcash.brain replay <id>`.
6. Testy krachów na danych z M1 (decyzja M13): cały potok oraz osobno strażnik z wymuszonym
   strumieniem kart (5 pozycji otwartych na początku krachu), poślizg ×10 w oknach krachu,
   lista par dostępnych dla każdej daty.

**M5 / E21b: analityk LLM i panel** (moduły 6 i 11; PR-y: (a) newsy, katalog zdarzeń,
analityk na atrapie; (b) ekrany panelu i karta decyzji na stronie; (c) czat, alerty,
raport tygodniowy).

1. `goatcash.news` według projektu Agenta Zdarzeń (karta E10a, `fundamenty.md` sekcje 1b
   i 3, „Zdarzenia i newsy”): ingest darmowych źródeł (RSS giełd i projektów, plan darmowy
   CryptoPanic, GDELT, DefiLlama, kalendarz Fed i danych makro), deduplikacja, `news_items`;
   katalog zdarzeń z reakcją cen po 1 h, 24 h i 7 dniach liczoną z danych M1.
2. Analityk LLM przez bramę LLM: rekord zdarzenia ze ścisłym schematem (typ, coiny,
   kierunek, siła, wiarygodność, pilność), 5 przebiegów i zgodność jako cecha, pomiar
   trafności według typu; liczby pewności z LLM nie są używane. Pilny i potwierdzony news =
   natychmiastowe przeliczenie; groźny niepotwierdzony = wstrzymanie nowych pozycji na
   coinie. Na stagingu dopiero po W3.
3. Panel według `docs/frontend-kinowy/spojnosc.md`: stan systemu (światła modułów),
   pogoda rynkowa, okazje na żywo z odrzuconymi i powodem, pozycje i wykorzystanie limitów,
   zdrowie strategii (wynik na żywo na tle backtestu, wykres kalibracji, Brier i log loss,
   pokrycie, wynik każdej klasy), dziennik decyzji z wyszukiwaniem, przycisk „zatrzymaj /
   zmniejsz ryzyko” (działa od razu; zwiększenie limitów po 24 h), karta decyzji zamiast
   planu E19 po S13, ale **tylko dla rodzin po części ekonomicznej G20c**; dla pozostałych
   par zostaje plan E19 (ADR-0012, decyzja M6).
4. Czat „dlaczego” na dzienniku i danych (istniejący czat z walidatorem liczb), alerty
   Telegram (nowa okazja, otwarcie, zamknięcie, wyłącznik, awaria), raport tygodniowy.

**M6 / E21c: paper trading i uczenie ciągłe** (moduł 10 i tryb Paper; PR-y: (a) tryb Paper
w executorze lub workerze, pozycje i wynik; (b) douczanie, dryf, PSR, CUSUM, kalibracja
na żywo; potem do 100 transakcji paper (najwyżej 12 tygodni) w tle i raport z dowodem
G21c).

1. Tryb Paper: karty A/B wykonywane wirtualnie na prawdziwych cenach przez ten sam kod co
   backtest (wypełnienia z arkusza), pozycje i wynik w bazie (`bot.*`, tryb `paper`).
2. Douczanie co tydzień (mistrz i pretendent na danych, których żaden nie widział),
   rekalibracja co tydzień, dryf (PSI, KS na cechach), zdrowie strategii (PSR, CUSUM na
   ostatnich 50 transakcjach), spadek klasy przy błędzie kalibracji > 3 pkt proc.,
   automatyczne zmniejszanie i wyłączanie strategii. Fabryka strategii: co tydzień
   pretendenci (nowe warianty rodzin i cechy „tylko od M1”, decyzja M15) trafiają do
   rejestru prób i wchodzą tylko po wygranej z mistrzem na danych, których żaden nie
   widział. Na czas pomiaru G21c mistrz jest zamrożony (porównanie według wersji).
3. Raport po 100 transakcjach paper (najwyżej 12 tygodni; przy n < 100 „za mała próba”,
   M7 nie startuje): tabela progów specyfikacji w wersji „paper” (`testy.md` 3c, decyzja
   M24) i kryterium G14a „paper = backtest”.

**M7 / E14b, E14c: bot i mały kapitał** (moduł 12; zakres i bramki w karcie E14;
dodatkowe kryterium M7 w `testy.md` 3c). Executor wykonuje kartę decyzji (testnet, potem Półautomat: zatwierdzenie jednym kliknięciem, potem Automat w granicach
strażnika), stop-loss złożony na giełdzie, uzgadnianie pozycji, osobne subkonto, klucze
bez wypłat z listą IP, 2FA na giełdzie. Zależności E14 na tej ścieżce: decyzja M20.
Uruchamia wyłącznie właściciel.

### Testy

| Co sprawdzamy        | Jak                                                                                              | Narzędzie                         | Wynik poprawny                                                     | Przy niepowodzeniu |
| -------------------- | ------------------------------------------------------------------------------------------------ | --------------------------------- | ------------------------------------------------------------------ | ------------------ |
| Strażnik ryzyka      | Każda reguła na przypadkach brzegowych; losowe ciągi decyzji (Hypothesis); kontrakt importów     | pytest, Hypothesis, import-linter | 0 naruszeń niezmienników; 0 importów AI w `bot_core`               | Blokada G21a       |
| Krachy               | 5 dat: cały potok i strażnik z wymuszonymi kartami, poślizg ×10                                  | pytest (raport)                   | 0 naruszeń niezmienników; obsunięcie raportowane (cel ≤ 15%)       | Blokada G21a       |
| Dziennik decyzji     | 100 losowych decyzji odtworzonych z dziennika                                                    | pytest + Postgres                 | Ta sama decyzja i klasa; liczby do 1e-9                            | Blokada G21a       |
| Analityk LLM i panel | Atrapa LLM, schemat rekordu, Vitest, Playwright, axe, liczby = API, protokół „karta bez pytania” | pytest, Vitest, Playwright        | 100% rekordów zgodnych ze schematem; 0 naruszeń axe; protokół 100% | Blokada G21b       |
| Paper trading        | Do 100 transakcji, najwyżej 12 tygodni; mistrz zamrożony; progi w wersji „paper”                 | raport                            | Wszystkie progi z `testy.md` 3c; G14a „paper = backtest”           | Mózg w Obserwacji  |
| Uczenie ciągłe       | Gorszy pretendent nie zastępuje mistrza; sztuczny dryf i spadek wyniku wykryte                   | pytest                            | Mistrz zostaje; dryf i CUSUM wykryte w zadanym oknie               | Blokada G21c       |
