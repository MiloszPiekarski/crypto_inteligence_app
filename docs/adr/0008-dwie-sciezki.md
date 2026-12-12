# ADR-0008: Dwie ścieżki realizacji: najpierw praca inżynierska, potem pełny produkt

- **Status:** przyjęta (decyzja właściciela 26.11.2026, propozycja asystenta zaakceptowana
  ze zmianami opisanymi niżej)
- **Data:** 2026-11-26
- **Etap:** po E3 (dotyczy E4–E18)
- **Źródło:** zakres pracy inżynierskiej (`docs/dokumentacja/fundamenty.md`, sekcja 0),
  roadmapa E4–E18, `docs/dokumentacja/testy.md` (sekcje 3 i 3a), `gates/requirements.yaml`

## Kontekst

GoatCash jest jednocześnie pracą inżynierską (Politechnika Krakowska) i darmowym produktem
publicznym. Pełna roadmapa E4–E18 to kilka miesięcy pracy jednej osoby (np. E4: 150 par
z czterech giełd i 72 h pracy na staging, E7: siedmiu agentów i 14 dni dowodów, E12:
pięć sesji z użytkownikami). Zakres pracy inżynierskiej jest węższy: aplikacja webowa,
kilku agentów (trend, ryzyko, analiza historyczna, podpowiedzi), wybrane metody AI/ML
na danych historycznych, prezentacja informacyjna (bez decyzji inwestycyjnych), opcjonalny
backtest, model danych, architektura, wymagania F/NF, opis metod, projekt GUI oraz
przetestowany prototyp. Proces z E3 (kilkanaście PR-ów na etap, każda zmiana dwa razy
przez CI, przeklejanie komend) był za wolny jak na termin obrony.

Wymagania właściciela: nowa rozmowa przy każdym etapie musi z samego repo wiedzieć, co
robić, jakie są testy i bramka; po obronie produkt ma dać się dokończyć bez utraty
czegokolwiek, a wszystko odłożone ma być w jednym miejscu opisane jako „do zrobienia
w ścieżce produktu”.

## Decyzja

1. **Ścieżka pracy** (bieżąca): E0–E3 (zaliczone, pełny zakres), potem E4, E5, E6, E7, E8,
   E9, E11, E12a, E12b w wersji okrojonej do minimum spełniającego zakres pracy. Kolejność
   i minimum każdego etapu: tabela „Kolejność prac” na początku `roadmapa.md`
   i podsekcja „Ścieżka pracy inżynierskiej” w karcie każdego etapu.
2. **Ścieżka produktu** (po obronie): wszystko ponad minimum w etapach ścieżki pracy
   (podsekcje „Dokończenie w ścieżce produktu”) oraz etapy odłożone w całości: E10, E10a,
   E11a, E13, E14 (a–c), E15, E16, E17, E18, a także Resend z E0 (od 08.12.2026 Resend
   jest w ścieżce pracy: poczta logowania e-mailem, sekcja „Zmiany” niżej). Karty tych etapów
   zostają bez zmian, ze statusem „⏸ odłożone (produkt)”.
3. **Bramki pracy** `G<nr>p` (G4p, G5p, G6p, G7p, G8p, G9p, G11p, G12p): kryteria okrojone
   w `testy.md`, sekcja 3a, z kolumną „przechodzi do produktu”. Pełne bramki G4–G18
   zostają nienaruszone i obowiązują w ścieżce produktu. Etap ścieżki pracy jest
   zaliczony, gdy jego bramka pracy ma `docs/gates/G<nr>p.passed.json` sprawdzany przez
   `gate-guard`; zamyka to zakres pracy, a nie pełny etap (status w roadmapie:
   „✅ zakres pracy (G<nr>p) · ⏸ reszta w produkcie”).
4. **Egzekwowanie:** `gates/requirements.yaml` ma przełącznik `sciezka` (`praca`
   albo `produkt`) i dwie mapy zależności; `gate-guard` czyta je z `main`. W ścieżce pracy
   PR z etykietą etapu odłożonego jest odrzucany. Powrót do produktu = jeden PR właściciela
   zmieniający przełącznik (zmiana w `gate_guard` w osobnym PR z niezależnym recenzentem,
   zgoda właściciela 26.11.2026).
5. **Wymagania:** każde F-xx i NF-xx w `docs/wymagania.yaml` ma `track` (`praca` albo
   `produkt`); wymaganie ścieżki pracy z etapu E4+ ma też `work_gate` (bramka pracy)
   i `work_target` (próg w ścieżce pracy). Pole `target` (pełny próg) zostaje bez zmian
   na ścieżkę produktu.
6. **Tryb ścieżki pracy** (sposób współpracy z asystentem, `CLAUDE.md` i `CONTRIBUTING.md`):
   1–3 PR-y na etap, asystent w sesji w chmurze sam pisze kod, testuje i otwiera właściwy
   PR z gałęzi `claude/…` z etykietą etapu i poprawia go do zielonego CI; właściciel
   przegląda i scala przez Squash and merge w GitHubie. Bez szkiców testowych, łatek,
   niezależnego recenzenta (poza zmianą `gate_guard` w punkcie 4) i triażu Graphify.
   Dokumentacja i statusy aktualizowane przy domknięciu etapu. Zasady pełnej ścieżki
   zostają w dokumentacji, oznaczone jako obowiązujące po powrocie do produktu.
7. **CI szybsze:** obrazy (build + Trivy amd64 i arm64) w PR tylko przy zmianie
   `Dockerfile`, `.dockerignore`, `pyproject.toml`, `uv.lock` albo `ci.yml`, a zawsze na
   `main`; bramki na macOS tylko przy zmianach skryptów powłoki, `Makefile`, `scripts/`,
   `gates/`, `infra/` albo `ci.yml`, a zawsze na `main`.

Zmiany właściciela do propozycji (26.11.2026): agent Trend tylko na EMA i ADX (filtr
Kalmana do produktu); ML jeden horyzont 24 h (7 d i 4 h do produktu); w G4p zamiast
„kompletność ≥ 99,9% za cały okres” 100% luk wykrytych i opisanych przez detektor oraz
kompletność liczona względem danych, które giełda faktycznie udostępnia (luki po stronie
giełdy jawnie w raporcie); R2 i Telegram z E0 zamknięte dowodem z E3, do produktu
przechodzi tylko Resend (zmienione 08.12.2026, niżej). Zaakceptowane bez zmian: makiety w Figma Free (zamiast płatnego
Lovable), test prezentacji z 3 osobami i kwestionariuszem SUS, agent Historyczny jako kNN
(analogie z historii), historia od 01.2023, obrazy w PR przy zmianie zależności.

Zmiana właściciela 04.12.2026 (autonomia asystenta i podpisy): w ścieżce pracy asystent
pracuje bez przerw na odpowiedzi właściciela, sam scala swoje PR-y przez API po zielonym CI
i sam podejmuje decyzje w obrębie projektu (zapisane jawnie). Wymóg podpisanych commitów
(`required_signatures` w ruleset `main-protection`) jest wyłączony, bo sesja asystenta nie
ma klucza właściciela, a podpis każdego PR blokował pracę. Właściciel zatwierdza tylko
koszty, operacje nieodwracalne na prawdziwych zasobach i kroki wymagające jego kluczy lub
konsol. Cytat: „daje zgody na wszystko … niech sam scala i wszystko w obrębie PROJEKTU
niech robi sam”; wybór „Scala i bez podpisów” (z rekomendowanego „Scala po podpisie”).

Zmiana właściciela 05.12.2026 (test z 3 osobami): „nie robimy test z 3 osobami”. Test
sposobu prezentacji wyników z 3 osobami i kwestionariuszem SUS (zaakceptowany 26.11.2026)
przechodzi do ścieżki produktu (tam i tak są sesje moderowane z 5 osobami, G12). W ścieżce
pracy sposób prezentacji wyników sprawdzają testy automatyczne E12b: Vitest komponentów,
Playwright dla 4 zadań kluczowych i backtestu (na atrapie API zgodnej z OpenAPI), axe,
kontrola banera porady i kontrola języka tekstów; panel na staging sprawdzany ręcznie
w przeglądarce przy wdrożeniu. Skutek dla pracy: brak danych o tym, jak
prawdziwe osoby wykonują zadania (SUS, czasy, obserwacje); rozdział o testach prezentacji
opisuje to jako ograniczenie. Materiały testu zostają w `docs/praca/test-uzytkownikow/`.

Zmiana właściciela 07.12.2026 (rozszerzenie ścieżki pracy o AI na pokaz i logowanie).
Cytat: „ok robimy to”. Powód: pokaz przed komisją, że AI do analizy krypto działa na żywo,
a analizę robią **nasze własne modele** (HMM, GARCH, kNN, LightGBM, fuzja); model językowy
tylko je wyjaśnia i wywołuje narzędzia, a każdą liczbę w tekście sprawdza walidator
(ADR-0009). Do ścieżki pracy przechodzi z produktu pięć rzeczy:

| Nr  | Funkcja                                  | Z którego etapu                                   | Co bierzemy do pracy                                                                                                                                                                                                                                                                                                                        | Co zostaje w produkcie                                                       | Bramka pracy |
| --- | ---------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ------------ |
| A   | SHAP: „Dlaczego?”                        | E8, „Zakres prac” pkt 7                           | SHAP dla prognoz LightGBM 24 h (kierunek i kwantyle), top 5 cech w `facts` dowodu `ml_forecaster`, endpoint i wykres na Stronie aktywa; zgodność sumy SHAP + wartość bazowa z wynikiem modelu w przestrzeni logitu                                                                                                                          | MLflow, Optuna, Anomaly Agent, dryf                                          | G8p2         |
| B   | Logowanie i konto                        | E6, „Zakres prac” pkt 3–5; ADR-0004; E12 „Konto”  | Better Auth z Google OAuth oraz e-mailem i hasłem (poczta Resend; od 08.12.2026, niżej), JWT EdDSA przez JWKS (ADR-0004 pkt 2), tabele z migracji Alembic, `auth-schema-drift`, `require_owner`, limity sliding window w Valkey (czat, generator, backtest), obserwowane aktywa, zapisane strategie, usunięcie konta i polityka prywatności | TOTP, passkeys, role `pro_tester` i `admin`, panel administratora, WebSocket | G6p2         |
| C   | Narrator i Adwokat diabła z walidatorem  | E10, „Zakres prac” pkt 1–5, 10, 11 (bez Langfuse) | moduł `goatcash.llm`: bramka modeli, prompty w plikach, walidator liczb i nazw aktywów, lista zakazanych sformułowań, generowanie po `assessment.updated` z cache                                                                                                                                                                           | EN, Batch API, newsy, sentyment, klasyfikator, Label Studio, RAG, Langfuse   | G10p         |
| D   | Czat „Zapytaj rynek”                     | E6 pkt 5, E10 pkt 10, E12 „Zapytaj rynek”         | tylko dla zalogowanych, limit dzienny, agent z narzędziami tylko do odczytu, odnośniki do dowodów, walidator, ochrona przed wstrzykiwaniem poleceń, widoczne kroki agenta                                                                                                                                                                   | tryb pogłębiony Sonnet, RAG, pamięć rozmów                                   | G10p         |
| E   | Generator strategii z języka naturalnego | E11 „Zakres prac” pkt 1; fundamenty sekcja 5      | zdanie po polsku → JSON zgodny ze schematem E11 → walidacja → podgląd → `POST /v1/backtests`; tylko dla zalogowanych, z limitem                                                                                                                                                                                                             | pełny DSL, nowe typy strategii                                               | G10p         |

Panel (widoki i stany nowych funkcji) sprawdza bramka **G12p2**. Nowe bramki pracy: G8p2,
G6p2, G10p (dowód mixed: CI na nagranych odpowiedziach + jedno uruchomienie ewaluacji na
prawdziwym modelu po kluczu właściciela) i G12p2 (`testy.md`, sekcja 3a). Status E10:
„częściowo w ścieżce pracy (G10p) · reszta ⏸ produkt”. Koszty: praca bez kosztów do kroków
właściciela (klucz Anthropic, klient Google OAuth); potem zgoda na wydatek LLM do 10 USD
łącznie na ewaluację i testy na staging, przy limicie wydatków u dostawcy (10 USD
miesięcznie); powyżej tej kwoty asystent pyta. Wszystko działa bez kluczy: funkcje AI za
przełącznikiem (szablon albo komunikat „funkcja AI niedostępna”), logowanie bez klienta
Google wyłączone z komunikatem. Kroki właściciela na koniec: `docs/runbooks/`.

Autonomia asystenta w tym rozszerzeniu (cytat właściciela 07.12.2026: „daje mu zgody na
wszystko, scalanie, komendy w terminalu ale w obrębie projektu, github - wszystko - niech
robi robotę i nie pyta - byle by nie wychodził poza projekt do czegokolwiek”): asystent nie
pyta do końca rozszerzenia, sam dzieli pracę na PR-y (zastępuje pkt 4 trybu dla tej
rozmowy), sam scala po zielonym CI; obowiązkowy niezależny recenzent przy logowaniu i JWT,
sekretach, kontroli bramek i warstwie LLM. Decyzje szczegółowe (nazwy bramek, etykiety,
modele, budżety, podział PR-ów) są zapisane jako „decyzja asystenta, zgoda ogólna
właściciela 07.12.2026” w roadmapie, sekcja „Rozszerzenie 07.12.2026”, i w ADR-0009.

Zmiana właściciela 08.12.2026 („Moje konto” i rejestracja e-mailem, prośba po sprawdzeniu
staging; wybór właściciela: Resend na darmowym planie): z wiersza B tabeli wyżej przechodzi
do ścieżki pracy **logowanie e-mailem i hasłem** z potwierdzeniem adresu, nowym hasłem przez
e-mail, zmianą adresu, łączeniem z Google, listą sesji i eksportem danych konta; poczta przez
**Resend** (z E0; konto i klucz właściciela, plan darmowy). TOTP, passkeys, role `pro_tester`
i `admin` oraz panel administratora zostają w produkcie. Szczegóły i uzasadnienie: ADR-0004
„Zmiany” 08.12.2026, karta E6 („Zmiana 08.12.2026”), recenzja
`docs/recenzje/rozszerzenie-recenzja-moje-konto.md`; bramka bez zmian (G6p2, scenariusze
konta w `e2e/konto.spec.ts`). Zapis w tym ADR dopisany w audycie końcowym rozszerzenia
09.12.2026 (zmiana była w ADR-0004 i roadmapie, tu brakowało jej jawnego wpisu).

Zmiany właściciela 09–11.12.2026 (zapis dopisany w audycie końcowym rozszerzenia 12.12.2026;
były w `CLAUDE.md`, roadmapie i ADR-0009, tu brakowało ich jawnego wpisu):

- **09.12.2026 (audyt końcowy rozszerzenia):** „daje mu zgodę na wszystko w obrębie
  projektu. niech nie pyta tylko robi”. Asystent sam decyduje i scala w obrębie repozytorium,
  jego CI i stagingu przez istniejące workflow; koszt modeli tylko w granicach limitu 10 USD
  z zapasem 2 USD. Niezależny recenzent jest obowiązkowy dla logowania, sesji, JWT, e-maili,
  sekretów, kontroli bramek i warstwy LLM.
- **10.12.2026 (G10p):** zbiór odłożony generatora poniżej 95% to znane ograniczenie, bez
  obniżania progu (ADR-0009 (37)).
- **11.12.2026 (płatne próby):** „proby za hajs masz robic tylko wtedy gdy kod jest zelazny
  i zrobiony bardzo porzadnie - przemyslany i bardzo dobrze zrobiony. potem proby”
  (`CLAUDE.md`, tryb ścieżki pracy, pkt 11). Płatny przebieg dopiero po wszystkich
  darmowych sprawdzeniach i scaleniu.
- **11.12.2026 (interfejs):** druga i trzecia fala poprawek E12d (roadmapa, decyzje P9–P13,
  ADR-0010 „Zmiany” 11.12.2026).

## Rozważane alternatywy

| Opcja                                                            | Za                                                    | Przeciw                                                                                      |
| ---------------------------------------------------------------- | ----------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| Pełna roadmapa przed obroną                                      | jedna ścieżka, brak dwóch zestawów bramek             | kilka miesięcy więcej; ryzyko niezdążenia z pracą                                            |
| Okrojenie pełnych bramek G4–G12 (zmiana progów)                  | mniej plików i pojęć                                  | pełne kryteria produktu znikają albo są nadpisane; po obronie trzeba je odtwarzać z historii |
| Osobne bramki pracy `G<nr>p` + przełącznik w `requirements.yaml` | nic nie znika; egzekwuje automat; powrót jednym PR-em | zmiana `gate_guard` (kod bezpieczeństwa); dwa zestawy kryteriów do utrzymania w dokumentacji |
| Etykiety PR `E4p` zamiast przełącznika                           | ścieżka widoczna przy każdym PR                       | PR mógłby wybrać łagodniejszą ścieżkę etykietą; przełącznik z `main` jest poza zasięgiem PR  |

## Konsekwencje

- Zyskujemy: realny termin pracy, jednoznaczny opis dla każdej nowej rozmowy, pełny opis
  produktu zachowany obok, automat pilnujący kolejności także w ścieżce pracy.
- Tracimy (do czasu produktu): długie testy na staging (72 h, 14 dni, 30 dni), testy
  obciążeniowe, chaos i skany zewnętrzne poza E3, konta użytkowników, LLM, alerty, bota.
  Wszystko to jest opisane w podsekcjach „Dokończenie w ścieżce produktu” i w kolumnie
  „przechodzi do produktu” bramek pracy.
- Ryzyko: kod ścieżki pracy może wymagać przeróbek w produkcie (np. REST co godzinę →
  websockety w E4). Ograniczamy je, trzymając interfejsy z roadmapy (`MarketDataSource`,
  `MarketView`, `Evidence` v1, `Agent`), a okrajając tylko zakres.
- Ryzyko: szybszy proces = mniej przeglądu. Kontrolę dają CI, bramki pracy, CodeQL
  i (do 04.12.2026) przegląd właściciela przed scaleniem; obrazy i macOS i tak przechodzą
  na `main`, a wdrożenie czeka na zielone CI na `main`.
- Ryzyko (od 04.12.2026): bez podpisów i bez przeglądu przed scaleniem `main` chronią tylko
  wymagane checki (`ci-ok`, `gate-guard`), tylko PR, liniowa historia i zakaz force-push;
  ktoś z dostępem push mógłby scalić niepodpisany kod przechodzący CI. Ograniczenie:
  repozytorium ma jednego właściciela z dostępem zapisu, sekrety wdrożenia są w środowisku
  `staging` dostępnym tylko z `main`, a każda zmiana kontroli bramek lub sekretów przechodzi
  niezależną recenzję. Po obronie (ścieżka produktu) podpisy wracają.
- Jak sprawdzimy, że decyzja była dobra: każdy wymóg zakresu pracy ma etap i dowód
  w tabeli `fundamenty.md`, sekcja 0.3, a mapa `docs/praca/README.md` wskazuje dowód dla
  każdego rozdziału pracy.
