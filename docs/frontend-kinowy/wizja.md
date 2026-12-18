# Kinowy frontend GoatCash: wizja „Grań”

Stan: **wizja zaakceptowana przez właściciela 06.12.2026** („Tak, akceptuję”). Zastępuje
wcześniejszą wizję „Mennica Prawdopodobieństwa” (zaakceptowaną tego samego dnia), bo nowy
brief właściciela zmienił wymagania: fotorealistyczne sceny z Higgsfield, złoto tylko jako
akcent, świat opowiadający historię danych (giełdy → agenci → informacja zwrotna), góry
dozwolone, jeśli są piękne, realistyczne i lekkie. Poprzednia wersja pliku jest w historii gita.

**Zmiana 07.12.2026 (decyzja właściciela): „Grań z danych” zamiast fotografii gór.** Po
prototypie z fotorealistycznymi nocnymi górami (etap A Higgsfield, `zasoby.md`) właściciel
ocenił, że góry są „za dosłowne, turystyczne” i „nie fintech / nie tech”, i wybrał kierunek
„Grań z danych”: abstrakcyjny krajobraz zbudowany z danych, rzeźba ze szkła i światła,
warstwice, wykresy jako lekka grań w ciemnym studiu. Związek z kozą zostaje, ale bez
pocztówki. Silnik cząstek, intro z kozą, przejścia cząstkowe, panele i dane bez zmian;
zmieniają się tła i to, w co składają się cząstki. Fotografie gór z etapu A zostają tylko
w historii gita (do usunięcia z `public/kino` przy podmianie teł).

Prace poza ścieżką pracy inżynierskiej (ADR-0008): gałąź `claude/frontend-kinowy`, bez
scalania do `main` przed akceptacją właściciela; zmiana kodu objętego G12p wymaga ponownego
przejścia bramki i decyzji zapisanej w roadmapie. Funkcje, dane, obliczenia i API bez zmian.

## Świat

**Od 07.12.2026: Grań z danych.** Ciemne studio (jak sesja produktowa premium), w nim grań
zbudowana z danych: rzeźba z przydymionego szkła i cienkich świecących warstwic, jakby wykres
świec przekuto w bryłę. Żadnych zdjęć gór, nieba z gwiazdami, chat ani stacji; skojarzenie
z górą (koza z logo) przez kształt grani, nie przez pejzaż. Miękkie światło studyjne,
odbicia na szkle, głęboka czerń i grafit, chłodny lód; **złoto tylko jako akcent** (koza,
mediana, aktywna wartość). Typografia: duży szeryf w nagłówkach + czysty sans w danych, dużo
powietrza; dane w szklanych panelach wtopionych w scenę.

**Wybór właściciela 07.12.2026: wariant 2 z próby** (`zasoby.md`): grań z samych cienkich,
świecących lodowo-niebieskich warstwic w głębokiej czerni, bez brył, siatki i kropek; jedyny
ciepły punkt to złote światło na szczycie. Cząstki (nurty danych, stożek, przejścia) są z tego
samego „materiału” co warstwice.

Poprzednio (06.12.2026, odrzucone 07.12.2026): fotorealistyczne pasmo górskie o niebieskiej
godzinie ze stacją obserwacyjną na grani.

## Historia apki opowiadana przez świat

1. **Dane są dostarczane:** z dwóch stron studia płyną do grani dwa nurty światła, OKX i Bybit
   (`goatcash.marketdata`: adaptery OKX i Bybit, świece 1 h). Co godzinę do stacji dociera
   puls; przy nim czas ostatniej świecy z API.
2. **Agenci analizują:** w stacji kilka przyrządów, jeden na agenta, podpisanych nazwą z API.
3. **Informacja zwrotna = pogoda na rynku:** reżim z API to pogoda w scenie (trend w górę:
   przejrzyście; trend w dół: mrok; konsolidacja: mgła; wysoka zmienność: wiatr; kryzys:
   burza); ryzyko = siła wiatru; zmienność = ruch chmur; pewność prognozy = widoczność.

## Miejsca (zakładki)

| Zakładka              | Miejsce           | Co niesie ruch (tylko dane z API)                                                                                                           |
| --------------------- | ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Wejście (intro)       | Nad chmurami      | z cząstek składa się koza z `apps/web/public/logo.png` (kształt i kolory 1:1), potem rozwiewa się jak śnieg, kamera przelatuje przez chmury |
| Przegląd rynku        | Panorama grani    | pogoda = reżim BTC; pulsy danych; tabela 20 par w szklanym panelu                                                                           |
| Strona aktywa         | Obserwatorium     | stożek prognozy jako wachlarz mgły i światła; gęstość = prawdopodobieństwo (kwantyle)                                                       |
| Laboratorium          | Stół reliefowy    | teren z historii cen, trasa strategii = krzywa kapitału, koszty = ubytek trasy                                                              |
| Metody i wiarygodność | Stacja kalibracji | prognozy agentów wobec bazy; brak przewagi widać uczciwie                                                                                   |

**Ruch:** zmiana zakładki = widok rozpada się w chmurę cząstek, kamera leci nad pasmem do
kolejnego miejsca, cząstki składają się w nowy widok (ok. 1 s, do pominięcia kliknięciem,
dane ładowane w tle). Po dotarciu do zakładki spokój: powolna mgła i lekka paralaksa za myszą.

## Podział pracy grafiki

- Higgsfield: sceny studyjne „Grani z danych” (szkło, światło, warstwice), warianty pogody (5 reżimów z API = 5 wariantów tej
  samej sceny), przeloty kamery (wideo), pętle. Przed każdą generacją: liczba assetów
  i koszt w kredytach, zgoda właściciela.
- Kod (WebGL, cząstki, wykresy): wszystko, co niesie informację, nad fotorealistycznym tłem.
- Dane na pierwszym planie: te same liczby, tabele, wykresy, formularze i zastrzeżenia
  (baner porady, „metody nie biją bazy”) co dotąd.

## Wymagania (streszczenie briefu właściciela, 06.12.2026)

- Poziom premium/kinowy jak strony z Higgsfield (screeny właściciela), ciemny klimat.
- Nie: prymitywne bryły, low-poly, pusta czerń z siatką, naciągane metafory, składanka
  pomysłów, cząstki w przypadkowe kształty, ozdoby bez związku z danymi, za dużo złota,
  „biedny” efekt (kilka linii i kropek), cięte przejścia.
- Używalność jak dotąd; WCAG (kontrast, klawiatura, focus); 60 fps na laptopie; szybkie
  pierwsze wczytanie; mobile; `prefers-reduced-motion` = wersja spokojna premium; bez
  WebGL lżejsza wersja z pełnymi danymi.
- Narzędzia: Higgsfield, GetLayers (MCP), Prompts Library, 21st.dev (shadcn), HyperFrames.
- Sposób pracy: (1) wizja — ten plik; (2) prototyp: intro z kozą + jeden ekran z przejściem
  cząstkowym do drugiego, nagranie i zrzuty, **STOP do OK właściciela**; (3) zakładka po
  zakładce, po każdej nagranie i zrzuty; (4) pełne nagranie desktop i mobile + potwierdzenie,
  że wszystkie funkcje działają.

## Ryzyka i ograniczenia powiedziane wprost (06.12.2026)

1. Fotorealizm z Higgsfield to obrazy i wideo przygotowane wcześniej, nie scena 3D liczona
   na żywo; wideo nie zmienia się w locie od danych. To, co niesie dane, jest warstwą kodu
   nad tłem; pogoda = gotowe warianty sceny wybierane reżimem z API.
2. 60 fps i szybkie wczytanie a ciężkie wideo: pierwsza wczytuje się scena startowa,
   przeloty w tle; na telefonie zdjęcia z przenikaniem; przy `prefers-reduced-motion` bez
   cząstek.
3. Higgsfield: konto na okresie próbnym, CLI odrzuca generację
   (`only_mcp_usage_on_trial_is_available`); podłączony konektor tylko czyta (saldo 160
   kredytów, plan ultra). Generacja wymaga pełnego konektora `https://mcp.higgsfield.ai/mcp`
   dodanego przez właściciela. Budżet (szacunek): prototyp ok. 65 kredytów, cała apka ok.
   150–170.
4. GetLayers MCP wymaga planu Full Stack (169 USD jednorazowo); regulamin zakazuje
   rozpowszechniania ich plików źródłowych, a repo jest publiczne (AGPL): wzorce i prompty
   tak, ich kod w repo nie.
5. „Prompts Library”: produkt do ustalenia z właścicielem (najbliżej: biblioteka promptów
   GetLayers).
6. 21st.dev: plan darmowy 2 komponenty dziennie, Builder 6 USD/mies. (rocznie) albo
   8 USD/mies. (kwartalnie); klucz API tylko jako zmienna środowiskowa `API_KEY_21ST`
   u właściciela; komponenty wymagają Tailwinda i shadcn; licencja każdego komponentu
   sprawdzana osobno.
7. HyperFrames renderuje własne kompozycje HTML z wstrzymanej osi czasu, nie nagrywa
   działającej aplikacji. Nagranie: aplikacja ma tryb zegara sterowanego z zewnątrz,
   Playwright zapisuje klatka po klatce prawdziwe ekrany, HyperFrames składa z nich film.

## Krok 3: zakładka po zakładce (od 07.12.2026)

Właściciel zaakceptował prototyp 07.12.2026 („Tak, krok 3”). Decyzje asystenta (zgoda
ogólna właściciela 04.12.2026; do zmiany przez właściciela):

- **Kolejność zakładek:** (1) Strona aktywa = Obserwatorium, dla każdego aktywa; (2)
  Laboratorium = Stół reliefowy (formularz testu strategii, akcja serwera, wyniki); (3) Metody
  i wiarygodność = Stacja kalibracji; (4) dokończenie Przeglądu rynku (Panorama). Po każdej
  zakładce nagranie i zrzuty, **STOP do OK właściciela**. Uzasadnienie: Strona aktywa ma
  najwięcej treści i funkcji (wykres z interwałami i wskaźnikami, ocena, ryzyko, komunikaty,
  stożek, agenci z dowodami), więc najwcześniej sprawdza, czy scena udźwignie całą apkę.
- **Budowa: scena jako wspólny układ, zakładki jako osobne trasy.** `app/kino/layout.tsx`
  trzyma płótno cząstek, tła, nagłówek, baner porady i stopkę (`components/kino/Scena.tsx`);
  każda zakładka to zwykła strona serwerowa z danymi z API i komponentem `MiejsceSceny`,
  który mówi scenie, czym jest i jakie dane niesie ruch. Przejście: odlot (widok rozpada się
  w chmurę) → czekanie (chmura dryfuje, dopóki router nie dostanie strony z serwera; po
  0,8 s napis „Wczytywanie zakładki…”) → przylot (cząstki składają nowy widok). Do pominięcia
  kliknięciem albo Escape; przy ograniczonym ruchu samo przenikanie 0,2 s; bez WebGL samo
  przenikanie. W obrębie zakładki spokój: zmiana interwału wykresu czy wyszukiwanie
  przebudowuje scenę bez lotu. Po przylocie fokus na nagłówku `h1` nowej zakładki.
- **Kinowy frontend obok dotychczasowego, pod `/kino`.** Wspólne komponenty (tabela przeglądu,
  baner porady, karty agentów, wykres) zostają bez zmian, więc kod objęty G12p i testy e2e
  dotychczasowego panelu się nie zmieniają. Linki tych komponentów prowadzą do starych
  adresów (`/`, `/aktywa/<id>`); scena przechwytuje kliknięcie i prowadzi do odpowiednika
  w `/kino` (`lib/kino/trasy.ts`, testy). Kliknięcie z klawiszem Cmd/Ctrl otwiera stary adres.
  Podmiana tras (kinowy frontend pod `/`, `/aktywa/<id>` itd.) to osobna, jawna decyzja po
  kroku 4; wtedy obowiązuje ponowne przejście G12p i zapis w roadmapie.
- **Znane różnice do czasu podmiany tras:** `/kino/aktywa/abc` (identyfikator nie-UUID) daje
  stronę 404 w scenie z kodem 200; dotychczasowa trasa `/aktywa/abc` daje kod 404, bo
  pilnuje tego `proxy.ts` (drugi audyt E12b, U14), którego tu nie zmieniamy. Po podmianie
  tras kinowa strona aktywa będzie pod `/aktywa/<id>` i dostanie tę kontrolę bez zmian
  w `proxy.ts`. Dotychczasowy panel jest tylko na komputer (minimalna szerokość); w scenie
  jego komponenty dostają układ na telefon w `kino.css` (karty agentów zawijane, oś
  zgodności agentów przewijana w poziomie), bez zmian w samych komponentach.

### Zakładka 1: Strona aktywa = Obserwatorium (07.12.2026)

- Trasa `/kino/aktywa/[id]`: te same zapytania do API i te same stany błędu, braku danych
  i braku oceny co `app/aktywa/[id]/page.tsx`. Na górze stożek scenariuszy z cząstek
  (gęstość = kwantyle oceny) i kolumna: ocena łączna, ryzyko, komunikaty; niżej wykres ceny
  z interwałami 1h/4h/1d i wskaźnikami; na dole „Co mówią agenci” (oś zgodności i karty
  agentów z trafnością). Wiatr sceny = ryzyko z oceny tego aktywa.
- Panorama (`/kino`): kliknięcie pary w tabeli = lot do Obserwatorium tej pary; wyszukiwarka
  w nagłówku (`?szukaj=`) jak w dotychczasowym panelu; przełącznik „Animacje” w nagłówku
  przełącza scenę w ograniczony ruch w locie.
- Sprawdzone (dev, atrapa API z e2e): typy, Biome, testy jednostkowe (129), przejście myszą
  i klawiaturą (Enter na parze → fokus na `h1` nowej zakładki), cofnięcie w historii, cicha
  zmiana interwału, bez WebGL (zapasowy wykres stożka), ograniczony ruch (przejście z
  wczytaniem ok. 0,5 s), 404 w scenie, telefon 390 px bez przewijania w poziomie; nagranie
  klatka po klatce, komputer 1440×900 i telefon 390×844.
- Niesprawdzone: Safari i Firefox, pomiar 60 fps na żywo, prawdziwe API (tylko atrapa e2e).

### Zakładka 2: Laboratorium = Stół reliefowy (07.12.2026)

- Trasa `/kino/laboratorium`: lista aktywów i formularz testu jak w `app/laboratorium/page.tsx`
  (ten sam `FormularzStrategii`, ta sama akcja serwera `uruchomTest`, te same `WynikiTestu`,
  stany błędu i braku danych). Link „Laboratorium” z dotychczasowych komponentów prowadzi tu
  (`lib/kino/trasy.ts`).
- **Stół reliefowy** (panel nad formularzem; `lib/kino/uklad.ts`: `ukladReliefu`, `relief`,
  `trasaKapitalu`, testy): przed testem teren = zamknięcia dzienne domyślnego aktywa (BTC,
  ostatnie 200 świec z `GET /v1/assets/{id}/candles`, limit API). Po teście teren = kapitał
  „kup i trzymaj” z wyniku (podąża za ceną), a po nim złota trasa = krzywa kapitału strategii
  po kosztach, **w tej samej skali**: trasa pod terenem = wynik gorszy niż „kup i trzymaj”
  (słaby wynik widać wprost, nic nie upiększamy). Przednia grań leży dokładnie na danych;
  warstwy w głębi to ta sama historia coraz mocniej wygładzona (średnia krocząca), opisane
  w tekście panelu. Podpisy: kapitał startowy, końcowy strategii i „kup i trzymaj”, daty
  okresu. Nowy wynik: stary teren przelewa się w nowy (etap „przebudowa”, 1,4 s, treść
  i tło zostają na miejscu); przy ograniczonym ruchu bez przelotu.
- **Odstępstwo od tabeli „Miejsca”:** „koszty = ubytek trasy” nie jest narysowane osobno.
  API zwraca krzywą kapitału już po kosztach i nie podaje kapitału bez kosztów, więc ubytku
  nie da się pokazać bez liczenia go we frontendzie (to byłaby logika, której tu nie
  zmieniamy). Koszty są w formularzu (prowizja, poślizg) i w trasie (po kosztach).
- **Jedna zmiana we wspólnym komponencie:** `FormularzStrategii` dostał opcjonalny parametr
  `naStan` (powiadomienie o stanie testu, żeby scena narysowała wynik). Bez niego formularz
  działa jak dotąd; walidacja, akcja serwera i wyniki bez zmian. Decyzja asystenta (zgoda
  ogólna właściciela 04.12.2026): to lepsze niż kopia formularza w scenie, która z czasem
  rozjechałaby się z oryginałem objętym G12p.
- Telefon: dotychczasowe Laboratorium jest tylko na komputer (siatka 4 + 8 kolumn); w scenie
  poniżej 1100 px formularz nad wynikiem, kafle metryk zawijane (`kino.css`).
- Bez WebGL: teren i trasa jako linie SVG (te same wzory co cząstki). Tło zakładki to gradient
  (bez fotografii); ewentualna płyta z Higgsfield tylko po „tak” z kosztem.
- Sprawdzone (dev, atrapa API z e2e): typy, Biome, testy jednostkowe (134), `next build`,
  przejście z nawigacji (fokus na `h1`), test EMA (wynik gorszy niż „kup i trzymaj” widoczny
  jako trasa pod terenem), błąd 503 (stół wraca do terenu z historii), ograniczony ruch
  (przejście ok. 0,5 s), bez WebGL (linie SVG, bez błędów), telefon 375–390 px bez
  przewijania w poziomie; nagranie klatka po klatce, komputer 1440×900 i telefon 390×844.
- Niesprawdzone: Safari i Firefox, pomiar 60 fps na żywo, prawdziwe API (tylko atrapa e2e),
  długie okresy (3 lata, ok. 1100 punktów krzywej) na słabym telefonie.

### Zakładka 3: Metody i wiarygodność = Stacja kalibracji (07.12.2026)

- Trasa `/kino/metody`: te same zapytania do API (`agenci`, metryki każdego agenta, czas
  danych z przeglądu), ten sam przełącznik źródła metryk (test historyczny walk-forward albo
  prognozy rozliczone na żywo, `?zrodlo=zywo`), ta sama tabela porównania agentów, te same
  wykresy (kalibracja z wyborem agenta i tabelą reżimów, Brier w czasie) i to samo „Jak
  liczymy oceny”, z tymi samymi stanami błędu i braku danych co `app/metody/page.tsx`. Link
  „Metody” i „Jak liczymy oceny” z dotychczasowych komponentów prowadzi tu
  (`lib/kino/trasy.ts`); kotwice (`#metoda-…`) działają bez lotu.
- **Przyrząd stacji** (`components/kino/PrzyrzadStacji.tsx`, cząstki: `odczyty` w
  `lib/kino/uklad.ts`, testy): każdy agent ma tor ze skalą, w środku pionowa linia = punkt
  odniesienia (częstość wzrostów z historii). Igła na prawo od linii = agent przewiduje
  kierunek lepiej (niższy Brier), na lewo = gorzej; odległość = wielkość różnicy w tej samej
  skali dla wszystkich torów (`zakresToru` z dotychczasowego `WyscigKoz`). Złota igła tylko
  przy przewadze; agent bez oceny kierunku albo z za małą liczbą prognoz nie ma igły, tylko
  napis „brak odczytu” i powód. Obok każdego toru liczba słownie (`opisPrzewagi`). Brak
  przewagi widać wprost: w teście historycznym atrapy 0 z 4 agentów ma igłę na prawo.
- **Decyzja właściciela 07.12.2026 („jebac te kozy, przerob na cos lepszego”):** w scenie nie
  ma wyścigu kóz z dotychczasowego panelu; zastąpił go przyrząd z igłami. `WyscigKoz`
  w dotychczasowym panelu bez zmian (pod G12p).
- **Ruch:** przejście z nawigacji = lot do stacji, cząstki układają się w południki i igły
  torów. Zmiana źródła metryk = przebudowa (stare odczyty przelewają się w nowe, 1,4 s,
  treść zostaje na miejscu). Zmiana agenta w wykresie kalibracji nie zmienia odczytów, więc
  scena stoi (dane tej samej zakładki równe co do treści = bez lotu). Igły CSS chowają się,
  gdy rysuje je WebGL; bez WebGL igły CSS (ten sam układ, przejście 1,2 s).
- Telefon: przyrząd poniżej 860 px ma nazwę i wynik nad torem; tabela agentów i tabele pod
  wykresami (reżimy, „Pokaż dane”) przewijają się w swoim panelu, strona nie przewija się
  w poziomie (390 px sprawdzone na czterech trasach kina).
- Sprawdzone (dev, atrapa API z e2e): typy, Biome, testy jednostkowe (136), `next build`,
  przejście z nawigacji (fokus na `h1`), przełączenie źródła myszą i klawiaturą (Enter; na
  żywo 2 z 4 agentów z przewagą, złote igły), zmiana agenta bez lotu, kotwica
  `#metoda-regime`, ograniczony ruch (przejście ok. 0,5 s), bez WebGL (4 igły CSS, bez
  błędów), telefon 390 px bez przewijania w poziomie; nagranie klatka po klatce, komputer
  1440×900 i telefon 390×844.
- Niesprawdzone: Safari i Firefox, pomiar 60 fps na żywo, prawdziwe API (tylko atrapa e2e).

### Zakładka 4: dokończenie Przeglądu rynku = Panorama grani (07.12.2026)

- **Pełna treść dotychczasowego przeglądu w `/kino`:** podsumowanie ma te same liczby co
  `KartyPodsumowania` (reżim BTC z rozróżnieniem „agent Reżim nie podał stanu” i „brak
  aktualnej oceny BTC”, ryzyko w rozbiciu niskie / podwyższone / wysokie z liczbą par bez
  oceny, rosnące / spadające / bez zmiany z liczbą par bez danych o zmianie, jakość danych,
  te same podpowiedzi ⓘ), „Stan na” z godzinami ostatniej świecy, grań rynku zamiast
  dotychczasowej „Grani rynku” i ta sama tabela par. Bez kozy w karcie reżimu i na grani
  (decyzja właściciela z zakładki 3 przeniesiona na Panoramę; decyzja asystenta, zgoda ogólna
  właściciela 04.12.2026).
- **Grań rynku** (`components/kino/GranZmian.tsx`, cząstki: `kolejnoscGrani`,
  `pozycjeGrani`, `slupyGrani` w `lib/kino/uklad.ts`, testy z wartościami liczonymi ręcznie
  i testem właściwości): każda para z danymi o zmianie 24 h to słup z poziomych warstwic (ten
  sam „materiał” co grań w tle). Długość słupa = |zmiana| w jednej skali dla wszystkich par
  i obu kierunków; linia zera dzieli oś w stosunku największego wzrostu do największego
  spadku; wzrost w górę, spadek w dół (na telefonie słupy poziome: wzrost w prawo).
  Kolejność jak dotąd: od największego wzrostu do największego spadku, pary bez danych poza
  wykresem z liczbą pod spodem. Ryzyko: podkreślenie symbolu (przerywane = podwyższone,
  podwójne = wysokie; styl linii, nie sam kolor). Wybrana para (mysz albo fokus klawiatury):
  złoty znak na końcu słupa, złoty symbol i szczegóły (cena, zmiana, szansa wzrostu, ryzyko,
  reżim); kliknięcie albo Enter = lot do Obserwatorium tej pary. Bez WebGL te same słupy
  rysuje CSS (te same ułamki z `pozycjeGrani`).
- **Pogoda = reżim BTC** (tabela „Miejsca”): tylko światło i mgła fotografii tła
  (`data-kino-pogoda`, `kino.css`): trend wzrostowy = przejrzyście, trend spadkowy =
  przygaszone światło, ruch boczny = mgła, wysoka zmienność = mgła w ruchu (stoi przy
  ograniczonym ruchu), kryzys = mrok; bez oceny BTC brak pogody. Opis w panelu „Jak czytać
  scenę”, obok wiatru (ryzyko BTC) i nurtów (dostawa danych).
- **Zejście do danych:** przy przewijaniu w dół fotografia grani, nurty OKX/Bybit, wiatr
  i podpisy kadru przygasają (`--kino-zjazd`, `uTlo` w silniku), żeby panele z danymi nie
  walczyły z kadrem; u góry strony kadr jak dotąd.
- Sprawdzone (dev, atrapa API z e2e): typy, Biome, testy jednostkowe (143), `next build`,
  scenariusze atrapy „dane”, „braki” (para bez zmiany poza wykresem, dopiski w kartach),
  „pusto”, „błąd”, „ocena-stara” (bez pogody); klik w słup BTC przy ograniczonym ruchu
  (przejście ok. 0,6 s, fokus na `h1` aktywa), klawiatura (fokus na słupie ETH zmienia
  szczegóły, Enter = lot do ETH), cofnięcie w historii (grań wraca), bez WebGL (20 słupów
  CSS, bez błędów), wzrosty i spadki naraz (układ CSS z podstawionymi wartościami; wzory
  cząstek w testach), telefon 390 px bez przewijania w poziomie na czterech trasach;
  nagranie klatka po klatce, komputer 1440×900 i telefon 390×844.
- Atrapa e2e ma szczegóły tylko BTC i ETH: klik w inną parę daje „Nie ma takiej strony” tak
  samo jak w dotychczasowym panelu (to cecha atrapy, nie sceny).
- Niesprawdzone: Safari i Firefox, pomiar 60 fps na żywo, prawdziwe API (tylko atrapa e2e),
  wygląd pogody w reżimach innych niż „wysoka zmienność” i „brak oceny” na prawdziwych
  danych (atrapa ma tylko te dwa dla BTC).

## Krok 4: pełny przelot i potwierdzenie funkcji (07.12.2026)

- **Testy e2e kina** (`apps/web/e2e/kino.spec.ts`, 5 testów na wersji produkcyjnej
  `next start` z CSP i atrapą API): intro i „Pomiń intro”; Panorama z tymi samymi liczbami
  co dotychczasowy przegląd (zdanie-odpowiedź i karty porównane tekst w tekst z `/`); grań
  (20 słupów, lider na start, mysz i fokus zmieniają szczegóły, klik = lot do aktywa);
  tabela (sortowanie, filtr, wiersz do ETH); strona aktywa (cena, zakładka w nawigacji,
  interwał 4h bez lotu, okruszki, wstecz w historii); wyszukiwarka w nagłówku; przełącznik
  animacji; baner porady prowadzi do Metod w scenie; Laboratorium (walidacja zatrzymuje
  błędne dane przed API, wynik z tymi samymi liczbami i tym samym zapytaniem do API, stół
  z wynikiem, błąd API w miejscu wyniku); Metody (zdanie 0 z 4, przyrząd z 5 torami, tabela,
  wykresy, wybór agenta, źródło „na żywo” = 2 z 4); 404 w scenie; braki danych i błąd usługi.
  Po każdym przejściu przez nawigację, słup albo tabelę: adres, `h1` i fokus na `h1`.
- **Widoki kina w dotychczasowych kontrolach:** `e2e/pomoc.ts` (axe bez naruszeń krytycznych
  i poważnych, CSP bez naruszeń w każdym scenariuszu atrapy) i kontrola języka tekstów
  (`scripts/web_text_check.py`: 9 tekstów kina, razem 28 widoków i stanów).
- **Jeden baner porady:** kino używa banera z głównego układu (nad sceną, `z-index` nad
  płótnem); jego „Jak liczymy oceny” prowadzi do Metod w scenie. Wcześniej kino miało
  własną kopię banera (dwa banery na stronie, test porady to wyłapał).
- **Poprawki znalezione przez testy:** fraza z wyszukiwarki w nagłówku nie filtrowała tabeli,
  gdy wyszukiwanie zostawało na Panoramie (komponent tabeli trwał ze starą frazą; teraz
  `key={fraza}`); opis stołu reliefowego używał słowa „zamknięcia”, które kontrola języka
  traktuje jako decyzyjne (teraz „ceny na koniec dnia”; bez nowego wyjątku w kontroli).
- **Wstecz w historii przeglądarki:** scena wraca do Panoramy z lotem, ale fokus nie
  przechodzi na `h1` (zostaje tam, gdzie zostawia go przeglądarka); przejścia z nawigacji,
  słupa, tabeli i okruszków przenoszą fokus na `h1`. Decyzja asystenta (zgoda ogólna
  właściciela 04.12.2026): tak zostaje, bo cofnięcie nie jest wyborem nowego miejsca.
- **Wynik:** cały zestaw e2e 116/116 (77 dotychczasowych + 39 kina), Vitest 143/143,
  `tsc`, Biome, `next build`, kontrola języka 28/28.
- **Pełny przelot nagrany** klatka po klatce (`?nagranie=1`, wersja produkcyjna z CSP,
  atrapa API), komputer 1440×900 i telefon 390×844, po 40 s (1214 klatek): intro → Panorama
  → zejście do grani, wybór SOL i BTC → klik w słup BTC = lot do Obserwatorium → interwał
  4h bez lotu → Laboratorium z nawigacji, test EMA 20/50, przebudowa stołu → Metody
  z nawigacji, źródło „na żywo”, przebudowa przyrządu → powrót do Przeglądu rynku. Dziennik
  adresów z nagrania zgadza się z kolejnymi przystankami; bez czekania na serwer.
- **Znane drobiazgi (nie blokują):** na telefonie pasek zakładek w nagłówku przewija się
  w poziomie bez widocznego paska przewijania (ostatnia zakładka ucięta na krawędzi); intro
  nadal składa się w logo GoatCash (to znak marki, nie koza-metafora z wyścigu, którą
  właściciel odrzucił).
- **Niesprawdzone:** Safari i Firefox (tylko Chrome), pomiar 60 fps na żywo (nagranie liczy
  klatki skryptem, nie mierzy płynności), prawdziwe API i staging (tylko atrapa e2e),
  czytnik ekranu na żywo (tylko axe i role w testach), słabe telefony.

## Po akceptacji planu zamiany (07.12.2026)

- `main` wciągnięty do gałęzi kina (rozszerzenie 07.12.2026: SHAP, logowanie i Konto,
  Narrator i Adwokat, czat, generator; bez konfliktów w plikach).
- Widoki rozszerzenia w scenie: „Ocena słowami” i „Dlaczego?” w Obserwatorium, generator
  „Strategia opisana słowami” pod stołem reliefowym (jego wynik nie przebudowuje stołu; stół
  pokazuje test formularza), zakładki `/kino/zapytaj` i `/kino/konto` na przygaszonym tle
  Panoramy (decyzja Z4); stany niezalogowany, zalogowany i logowanie wyłączone w e2e.
- Spójność (uwaga właściciela): zasady w `spojnosc.md`, warstwa spójności w `kino.css`
  (karty wewnętrzne, nagłówki paneli, etykiety, przyciski, szerokość do czytania, stopka na
  dole krótkich zakładek, pasek zakładek na telefonie przewija się do bieżącej i ma wygaszone
  krawędzie), test `apps/web/test/spojnosc-kina.test.ts` (sprawdzony na stronie bez zakładki
  i na zakładce bez nawigacji: oba przypadki czerwone).
- Logowanie z `/kino/konto` wraca na `/konto` (akcje serwera z `main` mają stały adres
  powrotu); po zamianie adresy są te same, do tego czasu to znana różnica.

## Poprawki interfejsu po przeglądzie właściciela (10.12.2026)

- **Koza z logo na szczycie (decyzja właściciela 10.12.2026; zastępuje „bez kóz”
  z 07.12.2026 w `spojnosc.md`, zasada 2):** jedna złota koza z `public/logo.png` stoi na
  szczycie grani na stronie głównej i w Przeglądzie rynku. Składa się z cząstek silnika
  (`koza` z `lib/kino/uklad.ts`, ten sam kształt co intro) i nad nimi ma ostry obraz logo
  1:1 (ostry na ekranach 2x) z jasnym obrysem i przesuwanym połyskiem. Nigdzie indziej kóz
  ani maskotek.
  **Od fali 3 (11.12.2026, prośba właściciela: „niech ona będzie z cząstek, agresywna … nie
  taki cringe”):** zamiast obrazu logo bryła kozy opisana polem odległości
  (`lib/kino/koza3d.ts`: tułów z garbem, gruby kark, łeb nisko do szarży, rogi zakręcone
  do tyłu z prążkami, broda, nogi zaparte), próbkowana raz w 2600 punktów powierzchni
  i rzutowana w każdej klatce; światło na obrysie (cząstki brzegu jaśniejsze), rogi złote,
  oczy żarzą się na czerwono. Ruch: lekki obrót w obie strony, oddech i co kilka sekund
  pochylenie łba (czas sceny: przy „ogranicz ruch” stoi). Tylko w kadrze Przeglądu rynku
  (strona główna ma od fali 3 własny kadr bez kozy). Bez płatnych generatorów obrazów.
  **Od fali 4 (12.12.2026, prośba właściciela: „wyjeb tę kozę, bo jest okropna … nie za duża
  koza, ale nie 3D, tylko tak od przodu narysowana z cząstek, coś jak logo … agresywna, ale
  bez jakichś czerwonych oczu”):** bryła 3D zastąpiona znakiem en face z linii
  (`lib/kino/kozaZnak.ts`: szerokie złote rogi z pierścieniami, uszy rozłożone na boki, brwi
  ścięte w „V” ku środkowi, oczy-szparki w jasnym złocie, grzbiet nosa, spiczasta broda),
  próbkowanym w ok. 1700 punktów co stałą długość łuku, dokładnie symetrycznym. Unosi się
  lekko nad szczytem (płótno `.kino-koza` nad punktem szczytu), oddycha i migocze czasem
  sceny (przy „ogranicz ruch” stoi).
  **17.12.2026 (prośba właściciela: „na górze tej jakby góry jest koza - usuń ją”):** znak
  kozy nad szczytem usunięty razem z płótnem `.kino-koza` i `lib/kino/kozaZnak.ts`; grań
  Przeglądu rynku jest bez kozy (decyzja P20 w karcie E12d), koza zostaje w intro i w nagłówku.
- **Ruch gór (decyzja asystenta, zgoda ogólna właściciela 10.12.2026):** grań faluje
  o 3 px z okresem kilku sekund (zdjęcie grani przez WebGL2 z przesunięciem pionowym, maska
  na górną część kadru; `lib/kino/fala.ts`), tylko na ekranach od 700 px; tło i cząstki tła
  mają paralaksę przy przewijaniu (współczynnik 0,15, najwyżej 18% wysokości okna) i lekkie
  przesunięcie za myszą.
- **Przejście między zakładkami od fali 3 (11.12.2026, decyzja P14 w `roadmapa.md`; zastępuje
  wir i mapę opisane niżej):** prośba właściciela „niech to się rozpada w cząstki, ale nie
  mają tworzyć żadnych okręgów, mają się rozwiać po ekranie … jakby wiatr wiał na wszystkie
  strony, i potem utworzyć jakiś przedmiot”. Odlot (1 s): treść i tło rozsypują się
  w cząstki (tło z jasnych pikseli swojego obrazu, `lib/kino/tlo.ts`, w tym samym miejscu
  ekranu co obraz CSS), wiatr rozwiewa je po całym ekranie (każda cząstka w swoją losową
  stronę, podmuchy z pola zależnego od położenia, bez obrotu wokół środka) i składa w znak
  zakładki docelowej (`lib/kino/przedmioty.ts`): świece (Przegląd rynku), wachlarz
  prognozy (aktywo), kolba (Laboratorium), waga (Trafność modeli), dymek (Zapytaj rynek),
  kłódka (Konto), kryształ (strona główna). Znak jest dekoracją: żadna jego liczba nie
  trafia do użytkownika. Czekanie: znak stoi co najmniej 0,35 s i do przyjścia strony;
  szkielet `loading.tsx` pojawia się dopiero razem z napisem „Wczytywanie” (0,8 s). Przylot
  (1,2 s): wiatr rozwiewa znak w nowy widok, nowe tło składa się z pyłu i pod nim pojawia
  się obraz CSS. „Ogranicz ruch” bez zmian (≤ 1 s, bez znaku); bez WebGL samo przenikanie.
- **Przejście między zakładkami (fala 2, do fali 3; ok. 2,25 s; do 11.12.2026 ok. 1,55 s):** odlot = stare
  góry wkręcają się w wir razem z chmurą cząstek i odsłaniają mapę poziomicową świata
  (`lib/kino/mapa.ts`: każde miejsce to szczyt w kolorze swojego tła, z podpisem zakładki),
  kamera wznosi się nad nią; czekanie = wir cząstek nad mapą; przylot = przelot kamery po
  mapie nad miejsce nowej zakładki, zejście w dół i nowe góry rozkręcające się z wiru
  (prośba właściciela 11.12.2026, decyzja P10 w `roadmapa.md`). Mapa jest rysowana raz na
  płótnie 2D (bez obrazów, poza budżetem 1 MB), w locie kamera tylko ją przesuwa. „Ogranicz ruch” i wyłączone animacje: przenikanie bez lotu; bez WebGL
  scena statyczna; treść dla czytnika ekranu od razu, fokus na `h1`, kliknięcia nie są
  blokowane.
- **Strona główna `/`:** hasło, dwa przyciski (Przegląd rynku, Zapytaj rynek), pasek danych
  na żywo z `/v1/overview`, „Jak to działa” w 4 krokach, karty funkcji, „Uczciwie”, pytania
  i odpowiedzi, stopka. Przegląd rynku przeniesiony pod `/rynek`. Od 11.12.2026 (fala 2,
  prośba właściciela „taka jak na dużych giełdach”, decyzja P11 w `roadmapa.md`): obok hasła
  karta „Rynek teraz” (BTC, ETH, SOL, XRP, DOGE z ceną i zmianą 24 h, liczba rosnących
  i spadających, stan rynku BTC), panel „Co się dzieje na rynku” (najbardziej rosną,
  spadają, najwyższe ryzyko; `ruchyRynku` w `lib/przeglad.ts`), kroki z numerami,
  „Uczciwie” obok pytań i panel na koniec. Wszystkie liczby z `/v1/overview`.
- **Teksty bez metafor sceny:** nazwy miejsc (Panorama grani, Obserwatorium, Stół reliefowy,
  Stacja kalibracji) zostają tylko jako identyfikatory w kodzie i w tym pliku; użytkownik
  widzi zakładki Strona główna, Przegląd rynku, Aktywo, Laboratorium strategii, Trafność
  modeli, Zapytaj rynek, Moje konto (`spojnosc.md`, zasada 12).
