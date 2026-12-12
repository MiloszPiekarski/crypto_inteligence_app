# Plan zamiany: kino „Grań” zastępuje dotychczasowy panel (07.12.2026)

Prośba właściciela 07.12.2026 („Tak, plan zamiany”), po kroku 4 (`wizja.md`). Ten plik to
**plan zaakceptowany** (niżej); decyzje: sekcja „Decyzje” na końcu, zapis w ADR-0010.

**Akceptacja: właściciel 07.12.2026 („Tak, akceptuję”) przyjął Z1–Z6 bez zmian.** Do
domknięcia rozszerzenia (PR #233 otwarty 07.12.2026) gałąź kina tylko wciąga `main`
i przygotowuje widoki rozszerzenia w scenie lokalnie, bez PR.

**Postęp:** PR 1 (dokumentacja i bramka, ten plik na `main`) po domknięciu rozszerzenia
(PR #234). Etap `E12d` i bramka G12p3: ADR-0010, roadmapa (wiersz 15, karta E12d),
`testy.md` 3a. PR 1 ma etykietę `E12c`, bo `gate-guard` czyta etykiety etapów i zależności
z `main` (`pull_request_target`), a `E12d` jest tam dopiero po scaleniu PR 1; PR 2 i PR 3
mają etykietę `E12d`.
PR 1 scalony 07.12.2026 (#235). PR 2 (zamiana, gałąź `claude/E12d-zamiana`): trasy na
adresach głównych, 308 z `/kino/*`, stare strony usunięte, testy E12b, E12c i logowania na
nowych trasach (zmiany wypisane w `docs/gates/G12p3.md`), cele G12p3 jako prawdziwe testy,
zrzuty w `docs/praca/gui/kino/`; scalony 07.12.2026 (#236, `b15fa2c`). PR 3: dowód G12p3
(przebieg `ci.yml` 47850540965, 9/9 PASS), odświeżone dowody G12p, G12p2 i G6p2, G12p3
w `ci-ok`, raport i dokumentacja; etap E12d zakończony.

**Uwaga właściciela 07.12.2026** (w trakcie przygotowań): funkcje z innych rozmów mają być
dopasowane do sceny ładnie i spójnie, a dokumentacja ma pilnować, żeby każda kolejna rzecz
pasowała do całości. Odpowiedź: `spojnosc.md` (zasady i lista kontrolna), warstwa spójności
w `kino.css` (wspólne klasy dostają wygląd sceny same) i test spójności (cel 8 niżej).
Do PR 1 gałąź kina wciąga `main` i ten test pokazuje każdą nową stronę bez zakładki w scenie.

## Stan wyjścia

- **Kino** (gałąź `claude/frontend-kinowy`, 17 commitów od `47c8e45`): trasy `/kino`,
  `/kino/aktywa/[id]`, `/kino/laboratorium`, `/kino/metody`, 404 w scenie. Pełna treść
  czterech widoków E12b, e2e 116/116 (77 dotychczasowych + 39 kina), Vitest 143/143,
  kontrola języka 28/28, zapas bez WebGL, ograniczony ruch, telefon 390 px.
- **`main`** poszedł dalej (rozszerzenie 07.12.2026, ADR-0008 „Zmiany”, ADR-0009): SHAP
  „Dlaczego?”, logowanie Google i Konto, karty Narratora i Adwokata, czat „Zapytaj rynek”,
  generator strategii (#224–#232). Wdrożenie i domknięcie rozszerzenia (PR 8) i bramki
  G6p2, G10p, G12p2 są jeszcze ⏳. Robi to osobna sesja na gałęzi
  `claude/eloquent-hopper-8x0tqp`.
- Próbne scalenie `main` do gałęzi kina (`git merge-tree`, 07.12.2026): **bez konfliktów
  w plikach**. Zgodności działania to nie dowodzi (np. `e2e/pomoc.ts` i atrapa API zmieniały
  się po obu stronach); sprawdzą to testy w PR 2.

## Co się zmienia

| Dziś na `main`             | Po zamianie                                                                                     |
| -------------------------- | ----------------------------------------------------------------------------------------------- |
| `/` Przegląd rynku         | Panorama grani (intro przy pierwszym wejściu, „Pomiń intro”)                                    |
| `/aktywa/[id]`             | Obserwatorium + „Dlaczego?” (SHAP) i karty Narratora i Adwokata z `main`                        |
| `/laboratorium`            | Stół reliefowy + „Opisz strategię słowami” (generator) z `main`                                 |
| `/metody`                  | Stacja kalibracji                                                                               |
| `/zapytaj`, `/konto`       | zakładki w scenie bez nowego „miejsca” w świecie (decyzja Z4): tło Panoramy przygaszone, panele |
| nagłówek, logowanie, baner | nagłówek sceny z logowaniem i Kontem; jeden baner porady z głównego układu (jak w kroku 4)      |
| `/kino/*`                  | przekierowanie 308 na nowe adresy (stare linki z nagrań i notatek działają)                     |

Wspólne komponenty (tabela, wykres ceny, formularz i wyniki testu, wykresy metod, czat,
generator, Konto) zostają te same; kino owija je sceną. Dane tylko z API, bez zmian w API,
agentach, modelach i backtestach.

## Bramki

- **G12p, G12p2 i Playwright logowania z G6p2 przechodzą ponownie na nowych trasach** (te
  same cele `make`, te same asercje danych). Wolno zmienić tylko sposób dojścia do widoku
  (np. czekanie na koniec przejścia sceny i fokus na `h1`); każda zmiana w plikach testów
  E12b, E12c i logowania (`e2e/logowanie.spec.ts`) jest wypisana w raporcie
  z uzasadnieniem i porównaniem asercji danych przed i po. Dowody: nowe przebiegi na `main`
  dopisane w `G12p.md`, `G12p2.md` i `G6p2.md` (sekcja „Po zamianie na kino”), `passed.json`
  odświeżone tak jak po #208.
- **Nowa bramka G12p3 (kino), etap `E12d`:**
  1. `web-kino-e2e`: `kino.spec.ts` (intro, przejścia, grań, fokus, wstecz, interwał bez lotu,
     przebudowa stołu i przyrządu);
  2. `web-kino-bez-webgl`: te same zadania z wyłączonym WebGL (zapas CSS, SVG i ECharts),
     bez błędów w konsoli;
  3. `web-kino-ruch`: „ogranicz ruch” i przełącznik animacji: bez lotu cząstek, przejście
     ≤ 1 s, fokus na `h1`;
  4. `web-kino-telefon`: 390×844, każdy widok i stan bez przewijania w poziomie, dotyk;
  5. `web-kino-dane`: liczby sceny = liczby API (grań = zmiany 24 h, stożek = kwantyle, stół
     = krzywe kapitału, przyrząd = Brier), wartości referencyjne liczone ręcznie i testy
     właściwości (Vitest, już są) oraz porównanie tekst w tekst z tabelą w e2e;
  6. `web-kino-zasoby`: obrazy `public/kino` ≤ 1 MB łącznie (dziś 552 kB), JS pierwszego
     wczytania w budżecie ustalonym w PR 2 z pomiaru, brak zasobów spoza własnej domeny
     (CSP bez zmian);
  7. `web-kino-tokeny`: kolory sceny (złoto, tekst na szkle, warstwice) w źródle tokenów,
     kontrast WCAG AA jak w `gui-tokens-check`.
  8. `web-kino-spojnosc`: zasady `docs/frontend-kinowy/spojnosc.md` (prośba właściciela
     07.12.2026): każda strona panelu jest zakładką sceny, zgłasza się scenie, ma tytuł
     i panele sceny, jest w nawigacji i w `trasaKina` (`apps/web/test/spojnosc-kina.test.ts`).
- **Poza bramką (jawnie):** pomiar 60 fps (CI nie ma GPU; pomiar lokalny w Chrome w raporcie,
  bez ✅ w bramce), Safari, Firefox, WebKit, Lighthouse, sesje z użytkownikami: ⏸ produkt, tak
  jak w G12p i G12p2.

Zmiana `gates/requirements.yaml` (nowy wpis `E12d: [G6p2, G12p, G12p2]`) to zmiana kontroli bramek:
według `CLAUDE.md` (tryb, pkt 5) asystent uruchamia niezależnego recenzenta i zapisuje
recenzję w `docs/recenzje/`.

## Odstępstwa do zapisania (jawnie, w ADR i roadmapie)

- **Makiety:** `gui-mockups-check` wymaga hi-fi PNG z Figmy. Kino wygląda inaczej niż hi-fi
  z E12a. Propozycja (Z3): hi-fi z Figmy zostają jako zapis projektu E12a, a do
  `docs/praca/gui/kino/` dochodzą zrzuty każdego widoku i stanu kina (z e2e, komputer
  i telefon) i arkusze z nagrania. Bez nowego pliku w Figmie.
- **Etykieta i bramka:** nowy wiersz roadmapy `E12d` (frontend kinowy) z bramką G12p3;
  G12p i G12p2 nie są zmieniane, tylko przechodzą ponownie.

## PR-y (tryb ścieżki pracy: 1–3 na etap)

1. **Dokumentacja i bramka** (etykieta `E12c`, decyzja K2 w roadmapie): zasady spójności frontendu
   (`docs/frontend-kinowy/spojnosc.md`) z odnośnikiem w `CLAUDE.md`, żeby każda rozmowa
   dodająca funkcję w `apps/web` je widziała; ADR-0010 „Frontend kinowy zastępuje panel”,
   wiersz 15 w tabeli „Kolejność prac”, karta E12d w roadmapie, wiersz G12p3 w `testy.md`
   (sekcja 3a), `gates/G12p3.yaml` z celami czerwonymi („NIE ZROBIONE”) w `gate-next`,
   `requirements.yaml`; niezależna recenzja zmian bramek.
2. **Zamiana** (etykieta `E12d`): scalenie `main` do kina, przeniesienie tras kina na adresy
   główne, przekierowania `/kino/*`, widoki z rozszerzenia w scenie (SHAP, narracje,
   generator, czat, Konto, logowanie), usunięcie starych stron (zostają w historii git),
   testy E12b i E12c na nowych trasach, cele G12p3 zamienione z „NIE ZROBIONE” na
   prawdziwe testy, zrzuty do `docs/praca/gui/kino/`.
3. **Dowód** (mały, poza limitem): `G12p3.passed.json` po zielonym CI na `main`, odświeżone
   G12p i G12p2, raport `docs/gates/G12p3.md`, `stan-pracy.md`, README, `docs/praca`
   (rozdział o GUI: nowe zrzuty), `lekcje.md`.

Po scaleniu PR 2 `deploy-staging` wdraża panel sam (jak każdy `main`); test dymny z internetu
sprawdza `/`. Sprawdzenie w przeglądarce na `app.goatcash.app` po wdrożeniu: asystent
(Chrome, komputer i telefon), właściciel ogląda.

## Kolejność i warunek startu

- **Start po domknięciu rozszerzenia** (PR 8 rozszerzenia scalony, G12p2 ✅): dwie sesje
  zmieniające `apps/web` naraz to pewne konflikty i ryzyko, że zamiana przykryje niedokończone
  widoki AI. Do tego czasu gałąź kina może tylko wciągać `main` (bez PR).
- Szacunek: PR 1 ok. pół dnia, PR 2 1–2 dni (najwięcej: widoki rozszerzenia w scenie i testy
  na nowych trasach), PR 3 po CI na `main`.

## Wycofanie

PR odwracający zamianę (revert commita squash PR 2), `deploy-staging` wdraża poprzedni
panel. Dane i API nie są zmieniane, więc wycofanie nie dotyka bazy. Bramki G12p i G12p2
wracają do dowodów sprzed zamiany.

## Koszt

0 zł: bez generowania grafik i filmów (Higgsfield niepotrzebny, 6 teł już jest), bez
nowych usług. Minuty CI jak w każdym PR.

## Ryzyka

- **Wydajność na słabych telefonach:** silnik ma zapas i tryb spokojny, ale bez pomiaru na
  prawdziwym słabym telefonie. Łagodzenie: przełącznik animacji w nagłówku, zapas bez WebGL,
  pomiar lokalny w raporcie G12p3.
- **Testy E12b/E12c zmieniane pod kino:** ryzyko „dopasowania testów do kodu”. Łagodzenie:
  asercje danych bez zmian, każda zmiana wypisana w raporcie.
- **Praca inżynierska:** zrzuty panelu w `docs/praca` i makiety E12a opisują stary wygląd;
  PR 3 aktualizuje zrzuty, a rozdział o projektowaniu GUI zostaje uczciwy: makiety E12a →
  panel E12b → warstwa kinowa E12d.

## Decyzje (rekomendacje asystenta, do akceptacji właściciela)

- **Z1. Zamiana całkowita:** kino zastępuje stare widoki pod tymi samymi adresami, stare
  strony usunięte, `/kino/*` → 308. (Alternatywa: oba panele równolegle; podwójne
  utrzymanie i dwa zestawy testów, odradzam.)
- **Z2. Nowy etap `E12d` z bramką G12p3**, a G12p i G12p2 przechodzą ponownie na nowych
  trasach.
- **Z3. Makiety:** zrzuty kina w `docs/praca/gui/kino/` zamiast nowej Figmy; hi-fi E12a
  zostają jako zapis projektu (odstępstwo w ADR-0010).
- **Z4. „Zapytaj rynek” i Konto** jako zakładki w scenie bez nowego miejsca w świecie (bez
  wymuszonych metafor), tło Panoramy przygaszone.
- **Z5. Start po domknięciu rozszerzenia** (PR 8 i G12p2 ✅).
- **Z6. 60 fps poza bramką** (pomiar lokalny w raporcie), Safari i Firefox ⏸ produkt.
