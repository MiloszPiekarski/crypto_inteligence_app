# ADR-0010: Frontend kinowy „Grań” zastępuje panel

- **Status:** przyjęta (decyzja właściciela 07.12.2026: wizja „Tak, akceptuję” 06.12.2026,
  plan zamiany „Tak, akceptuję” 07.12.2026, decyzje Z1–Z6; szczegóły wykonania: decyzje
  asystenta K1–K4 w roadmapie, zgoda ogólna właściciela 07.12.2026)
- **Data:** 2026-12-07
- **Etap:** E12d (bramka pracy G12p3)
- **Źródło:** `docs/frontend-kinowy/wizja.md`, `docs/frontend-kinowy/plan-zamiany.md`,
  `docs/frontend-kinowy/spojnosc.md`, roadmapa (wiersz 15 tabeli „Kolejność prac”, karta
  E12, podsekcja „Frontend kinowy 07.12.2026: E12d”), `testy.md` sekcja 3a (G12p3)

## Kontekst

Panel E12b i E12c (makiety hi-fi E12a w Figmie, bramki G12p i G12p2 zaliczone) jest
poprawny, ale wizualnie zwykły. Właściciel zlecił 06.12.2026 kinowy frontend premium:
scena „Grań z danych” (ciemne studio, grań ze szkła i warstwic, przejścia z cząstek), złoto
tylko jako akcent, bez maskotek i metafor na siłę. Warunki: tylko frontend (logika, API,
dane, agenci, modele i backtesty bez zmian), nic nie może przestać działać, WCAG,
klawiatura, ograniczony ruch, zapas bez WebGL, telefon, każda liczba z API.

Kino powstało na gałęzi `claude/frontend-kinowy` pod `/kino/*` (kroki 1–4 w `wizja.md`):
cztery widoki E12b i widoki rozszerzenia (SHAP, narracje, czat, generator, Konto), e2e,
nagrania przelotu na komputerze i telefonie. Dwa panele naraz to podwójne utrzymanie
i dwa zestawy testów.

## Decyzja

1. **Zamiana całkowita (Z1):** scena zastępuje widoki panelu pod tymi samymi adresami
   (`/`, `/aktywa/[id]`, `/laboratorium`, `/metody`, `/zapytaj`, `/konto`); stare strony
   usunięte (zostają w historii git); `/kino/*` → 308 na nowe adresy.
2. **Etap E12d z bramką G12p3 (Z2):** osiem sprawdzeń (`gates/G12p3.yaml`): e2e sceny, bez
   WebGL, ograniczony ruch, telefon, liczby sceny = liczby API, budżet zasobów, tokeny
   sceny, spójność stron ze sceną. G12p, G12p2 i Playwright logowania z G6p2
   (`e2e/logowanie.spec.ts`) przechodzą ponownie na nowych trasach (te same cele `make`
   i asercje danych; zmienić wolno tylko sposób dojścia do widoku, każda zmiana wypisana
   w raporcie G12p3 z porównaniem asercji danych przed i po). Etap E12d wymaga G6p2, G12p
   i G12p2 (`gates/requirements.yaml`).
3. **Makiety (Z3), odstępstwo od roadmapy E12a/G12p („makiety w Figmie”):** do
   `docs/praca/gui/kino/` trafiają zrzuty każdego widoku i stanu sceny (komputer
   i telefon) i arkusze z nagrania; nowego pliku w Figmie nie ma. Hi-fi E12a zostają jako
   zapis projektu; rozdział pracy o GUI opisuje drogę: makiety E12a → panel E12b → warstwa
   kinowa E12d.
4. **„Zapytaj rynek” i Konto (Z4):** zakładki sceny bez nowego miejsca w świecie, na
   przygaszonym tle Panoramy.
5. **Kolejność (Z5):** zamiana po domknięciu rozszerzenia 07.12.2026 (PR #234), żeby dwie
   sesje nie zmieniały `apps/web` naraz.
6. **Poza bramką (Z6):** pomiar 60 fps (CI bez GPU; pomiar lokalny w Chrome w raporcie,
   bez ✅), Safari, Firefox i WebKit: ⏸ produkt.
7. **Spójność kolejnych zmian (prośba właściciela 07.12.2026):** każda nowa albo zmieniona
   funkcja w `apps/web` według `docs/frontend-kinowy/spojnosc.md` (odnośnik w `CLAUDE.md`);
   od PR zamiany pilnuje tego test `apps/web/test/spojnosc-kina.test.ts` (sprawdzenie
   `web-kino-spojnosc` w G12p3, do tego czasu czerwone).

## Zmiany

- **08.12.2026 (decyzje właściciela po sprawdzeniu staging, pytania z jedną rekomendacją):**
  czasy w strefie przeglądarki z datą i nazwą strefy zamiast zawsze UTC (roadmapa E12, D19);
  „Moje konto” jako ikona w prawym rogu nagłówka sceny zamiast zakładki w pasku; wyszukiwarka
  w nagłówku z podpowiedziami, wybór prowadzi na stronę aktywa; panele Czatu i Konta na
  środku strony (`kino-tresc--czytanie`). Pełne „Moje konto” z rejestracją e-mailem to
  osobny PR (Better Auth, Resend na darmowym planie, niezależny recenzent).

- **09.12.2026 (decyzja właściciela, ADR-0009 „Zmiany” (30)):** karta oceny, tabela
  przeglądu i grań pokazują werdykt kierunku z API („▲ przewaga wzrostu”, „▼ przewaga
  spadku”, „■ brak przewagi”) zamiast samej szansy wzrostu. Przy „brak przewagi” karta
  podaje powód i to, co oceniamy dobrze: reżim, ryzyko i zakres zwrotu w 24 h (90%);
  szansa wzrostu zostaje jako liczba w faktach karty i w nawiasie w tabeli, z jednym miejscem
  po przecinku (bez tego 0,553 z werdyktem „wzrost” wyglądało jak „55%”). Pasek szansy
  tylko przy wskazanej stronie. Moneta obraca się przy werdykcie „brak przewagi” (wcześniej
  przy komunikacie „blisko rzutu monetą” albo `p_up` = 0,5) i obie jej strony pokazują ■
  (wcześniej obrót kończył się stroną ▲), a strona monety wynika z werdyktu API, nie z `p_up`
  w panelu. Werdykt ma znak, słowo i kolor ze wspólnych klas `kierunek-*`.

- **10.12.2026 (przegląd właściciela `app.goatcash.app`, poprawki interfejsu, etykieta
  E12d):** najpierw prosty język, potem szczegóły (`spojnosc.md`, zasada 12): wniosek
  zwykłymi słowami na górze, liczby z podpisem, nazwy techniczne w nawiasie albo
  w „Szczegółach dla zaawansowanych”; bez metafor sceny w tekstach; zakładki Strona główna,
  Przegląd rynku (pod `/rynek`, dawne adresy przekierowane), Aktywo, Laboratorium strategii,
  Trafność modeli, Zapytaj rynek, Moje konto. Nowa strona główna `/` (miejsce sceny `start`
  na tle Panoramy). **Decyzja właściciela 10.12.2026:** jedna złota koza z `logo.png` na
  szczycie grani (z cząstek i ostry obraz 1:1), bez innych maskotek; zastępuje „bez kóz”
  z 07.12.2026. Ruch sceny (decyzja asystenta, zgoda ogólna właściciela 10.12.2026):
  falowanie grani o 3 px, paralaksa, przejście zakładek przez widok mapy z wirem cząstek
  (ok. 1,55 s); „ogranicz ruch” = przenikanie, bez WebGL scena statyczna. Wykresy na całą
  szerokość kolumny, wysokość `clamp(320px, 55vh, 720px)`. Komunikaty oceny z API (szablony
  v2, `fusion/config/messages.yaml`) prostym językiem, z tą samą kontrolą języka G9p.
- **11.12.2026 (druga i trzecia fala poprawek interfejsu, prośby właściciela; roadmapa E12d,
  decyzje P9–P13; zapis dopisany w audycie końcowym rozszerzenia 12.12.2026):**
  - baner porady z krzyżykiem i ciasteczkiem sesyjnym `porada`, a ten sam tekst stale
    w stopce każdego widoku (P9, F-37). Ograniczenie: przeglądarka z przywracaniem
    poprzedniej sesji zachowuje ciasteczka sesyjne, więc baner może długo nie wracać;
    informację i tak niesie stopka;
  - przejście między zakładkami przez mapę poziomicową świata, ok. 2,25 s (P10, zmienia
    1,55 s z wpisu 10.12.2026); „ogranicz ruch” i scena bez WebGL bez zmian;
  - strona główna z kartą „Rynek teraz” i panelem „Co się dzieje na rynku” (P11);
  - układ telefonu dla „Możliwych cen”, zgodności modeli i Laboratorium (P12);
  - tła zakładek bez gór, własne dla każdej zakładki bez danych (P13, `scripts/tla.mjs`;
    `spojnosc.md`, zasada 2). Tytuł pierwszego ekranu na telefonie liczy odstęp od grani
    przy każdej zmianie układu (audyt końcowy, PR #310);
  - audyt 12.12.2026 (decyzja asystenta, zgoda ogólna właściciela 09.12.2026): zapasowe
    gradienty pod obrazami tła i kolory szczytów mapy przejścia są częścią silnika sceny,
    nie tokenami (`spojnosc.md`, zasada 4); zrzuty drugiej fali w
    `docs/praca/gui/staging-2026-12-12-audyt/`, bo opis PR otwierany przez API nie przyjmuje
    obrazów (lista kontrolna w `spojnosc.md`).
- **12.12.2026 (inna rozmowa, E12d; zapis z audytu końcowego):** PR #307 (przejście:
  cząstki rozwiane wiatrem składają się w znak zakładki) i PR #308 (koza z cząstek na
  szczycie grani zamiast obrazu logo, `lib/kino/koza3d.ts`; logo zostaje w intro
  i w nagłówku). Opis obowiązujący: `spojnosc.md`, zasada 2.

## Rozważane alternatywy

| Opcja                                       | Za                                              | Przeciw                                                                        |
| ------------------------------------------- | ----------------------------------------------- | ------------------------------------------------------------------------------ |
| Zamiana całkowita (wybrana)                 | jeden panel, jeden zestaw testów, spójny wygląd | trzeba przejść G12p i G12p2 ponownie; ryzyko dopasowania testów do kodu        |
| Oba panele równolegle (`/` i `/kino`)       | zero ryzyka dla zaliczonego panelu              | podwójne utrzymanie, dwa zestawy testów, nowa funkcja musi powstać dwa razy    |
| Tylko odświeżenie stylu panelu (bez sceny)  | mały PR, bez nowej bramki                       | nie spełnia briefu właściciela (scena, przejścia, kształty z danych)           |
| Nowe makiety hi-fi w Figmie zamiast zrzutów | zgodność z literą G12p                          | makieta sceny z cząstkami w Figmie nie oddaje ruchu; zrzuty z e2e są prawdziwe |

## Konsekwencje

- Zyskujemy: wygląd premium bez zmian w danych i obliczeniach; jeden panel; zasady
  spójności, które każda kolejna rozmowa widzi w `CLAUDE.md`.
- Tracimy: zgodność zrzutów E12a z wyglądem panelu (opisana w pracy); czas na ponowne
  przejście G12p i G12p2.
- Ryzyka i łagodzenie: wydajność na słabych telefonach (przełącznik animacji, zapas bez
  WebGL, pomiar lokalny w raporcie); dopasowanie testów E12b i E12c do kodu (asercje danych
  bez zmian, każda zmiana w raporcie).
- Wycofanie: revert commita squash PR zamiany; `deploy-staging` wdraża poprzedni panel; baza
  i API bez zmian. Bramki G12p i G12p2 wracają do dowodów sprzed zamiany.
- Sprawdzenie, że decyzja była dobra: G12p3, G12p i G12p2 zielone na `main` po zamianie;
  test dymny z internetu na `app.goatcash.app`; obejrzenie przez właściciela na komputerze
  i telefonie.
