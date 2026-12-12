# Komponenty (E12a, mini design system)

Każdy komponent ma sekcję `## Nazwa (`id`)` z identyfikatorem z `widoki.yaml`
(sprawdza `scripts/check_gui.py`). Kolory, typografia i odstępy tylko z tokenów
(`apps/web/design/tokens.json`, opis w `design-system.md`). W Figmie każdy komponent jest
komponentem z wariantami o tych samych nazwach; w E12b komponentem React (shadcn/ui,
Tailwind) o tej samej nazwie. Wymagania dostępności wspólne: kontrast z tokenów (G12p),
fokus klawiatury `color.fokus` 2 px, cel kliknięcia ≥ 24 × 24 px (WCAG 2.2 SC 2.5.8),
podpowiedzi ⓘ dostępne z klawiatury.

## Baner porady (`baner-porady`)

- **Cel:** stała informacja o braku porady inwestycyjnej na 100% widoków (G12p, F-37).
- **Anatomia:** pas na całą szerokość pod nagłówkiem, tło `ostrzezenie-tlo`, ikona ⓘ
  w `ostrzezenie-tekst`, tekst `tekst` 14 px: „To nie jest porada inwestycyjna. GoatCash
  pokazuje wyniki analizy w formie informacyjnej; decyzje inwestycyjne należą do Ciebie.”
  Link „Jak liczymy oceny” → `/metody`.
- **Zachowanie:** jest w układzie, nie w okienku. `role="note"`. Zmiana 11.12.2026 (prośba
  właściciela, roadmapa E12d, decyzja P9): baner ma krzyżyk; zamknięcie zapisuje ciasteczko
  sesyjne `porada`, a ten sam tekst stoi stale w stopce każdego widoku (F-37). Wcześniej:
  „nie da się go zamknąć”.
- **Warianty:** brak (jeden wariant celowo).

## Nagłówek (`naglowek`)

- Logo GoatCash, nawigacja (Przegląd rynku, Laboratorium, Metody i wiarygodność; aktywna
  pozycja podkreślona `akcent` + `aria-current`), wyszukiwarka aktywów, czas ostatniej
  świecy „Dane: 14:00 UTC”. **Zmiana 08.12.2026 (scena, roadmapa E12 D19):** czas z datą
  w strefie przeglądarki („Dane do 08.12.2026, 13:00 CET”), wyszukiwarka z podpowiedziami
  (symbol i nazwa, wybór prowadzi na stronę aktywa), „Moje konto” jako ikona w prawym rogu.
- Warianty: aktywna pozycja × 3.

## Zmiana procentowa (`zmiana-procentowa`)

- **Anatomia:** znak kierunku (▲/▼/■ z `kierunek.*`), prefiks (+/−/±), wartość z dwoma
  miejscami po przecinku i „%”; kolor `wzrost` / `spadek` / `neutralny`.
- **Zasada:** kierunek zawsze znakiem i prefiksem, nie tylko kolorem (WCAG SC 1.4.1);
  czytnik ekranu dostaje „wzrost o 2,14 procent”.
- **Warianty:** wzrost, spadek, bez zmiany, brak danych („brak danych” w `tekst-drugorzedny`
  - ⓘ z powodem).

## Tabela przeglądu (`tabela-przegladu`)

- 20 wierszy, nagłówki z sortowaniem (`aria-sort`), wiersz klikalny i dostępny z klawiatury
  (link w komórce „Aktywo”), liczby wyrównane do prawej, cyfry o stałej szerokości.
- Kolumny: Aktywo, Cena, Zmiana 24 h, Wolumen 24 h, Szansa wzrostu 24 h, Ryzyko, Reżim, Dane.
- Warianty wiersza: pełny, z brakiem danych w komórce, z danymi nieaktualnymi (wyszarzony).

## Wykres ceny (`wykres-ceny`)

- Świece (Lightweight Charts w E12b), oś czasu w UTC (od 08.12.2026 w strefie
  przeglądarki; świece dzienne dalej jako dni UTC), oś ceny po prawej; przełącznik
  interwału 1h/4h/1d, przełączniki wskaźników; panel RSI pod wykresem.
- Świeca wzrostowa wypełniona `wzrost`, spadkowa `spadek` z obrysem; luka w danych jako
  szary pas `obramowanie` z podpisem.
- Alternatywa tekstowa: tabela ostatnich 24 świec dostępna przyciskiem „Pokaż dane”.

## Karta oceny (`karta-oceny`)

- Zdanie główne: „Szansa wzrostu w 24 h: 58%” (`p_up` × 100, bez miejsc po przecinku),
  pod nim „blisko rzutu monetą” dla 45–55%, reżim, czas oceny `as_of`, liczba agentów
  w ocenie (np. „4 z 5 agentów”). Pasek 0–100% z zaznaczeniem 50% (wartość też liczbą).
  **Zmiana 09.12.2026 (ADR-0010 „Zmiany”):** zdanie główne to werdykt kierunku z API
  („Kierunek na 24 h: ■ brak przewagi”, „▲ przewaga wzrostu”, „▼ przewaga spadku”); przy
  „brak przewagi” powód i wiersz „Reżim · ryzyko · zakres zwrotu w 24 h (90%)”, szansa
  wzrostu w faktach karty, bez paska; przy stronie szansa wzrostu i pasek jak wyżej.
- Warianty: pełna, z adnotacją o brakującym agencie, brak oceny.

## Karta agenta (`karta-agenta`)

- **Dane:** `Evidence` v1: `agent.name`, `agent.version`, `p_up` albo `quantiles`,
  `regime_view`, `facts`, `invalidation`, `as_of`, `data_cutoff`, `status`; metryki
  z `/v1/agents/{name}/metrics`.
- **Anatomia (zwinięta):** nazwa agenta i jednozdaniowy opis metody (np. „Trend: średnie
  EMA i siła trendu ADX”), wniosek w jednym zdaniu z szablonu E9, wartość (`p_up` jak
  w karcie oceny albo przedział kwantyli), „Trafność w historii: Brier 0,231 (punkt
  odniesienia 0,250, lepiej o 8%)”, przycisk „Dlaczego?”.
- **Rozwinięta:** lista 3–6 faktów (`facts`) z opisem słownym i wartością, warunek
  unieważnienia, `as_of`, `data_cutoff`, wersja agenta i modelu.
- **Warianty:** aktualny, eksperymentalny (etykieta „eksperymentalny”, gdy ECE > 0,05),
  brak aktualnego dowodu (`stan-brak-danych`), zwinięta / rozwinięta.

## Pasek ryzyka (`pasek-ryzyka`)

- **Anatomia:** trzy segmenty (niskie, podwyższone, wysokie) w kolorach `ryzyko-*`,
  znacznik nad aktywnym segmentem, etykieta słowem obok („Ryzyko: podwyższone”), pod spodem
  lista powodów z reguł E9 (np. „VaR 95% powyżej 6%”, „niezgoda agentów wysoka”).
- **Zasada:** poziom przekazany słowem i pozycją znacznika; kolor jest dodatkiem (kolory
  ryzyka nie muszą być rozróżnialne w symulacjach daltonizmu, tylko czytelne kontrastem).
- **Warianty:** niskie, podwyższone, wysokie, brak oceny.

## Stożek scenariuszy (`stozek-scenariuszy`)

- **Dane:** kwantyle 24 h zwrotu z oceny (`q05`, `q25`, `q50`, `q75`, `q95`, kontrakt
  `Evidence` v1 / `Assessment`) przeliczone na cenę od ostatniego zamknięcia.
- **Anatomia (ECharts w E12b):** linia ceny z ostatnich 72 h, od chwili oceny stożek:
  pasmo zewnętrzne q05–q95 (`stozek-pasmo`, granice linią `stozek-mediana` przerywaną),
  pasmo wewnętrzne q25–q75 (`stozek-pasmo-wewnetrzne`), mediana q50 linią ciągłą.
  Na końcu stożka podpisy cen: „q95: 3 412”, „mediana: 3 280”, „q05: 3 104”.
- **Opis słowny pod wykresem:** „Za 24 h cena w 9 na 10 przypadków mieściłaby się między
  3 104 a 3 412 USDT (model, nie pewność).”
- **Warianty:** pełny, brak kwantyli (komunikat zamiast wykresu).

## Komunikat ostrzegawczy (`komunikat-ostrzegawczy`)

- Ramka `ostrzezenie-tlo`, ikona ⚠ `ostrzezenie-tekst`, tytuł i treść z szablonu E9
  (wyłącznie opisowe, bez trybu rozkazującego), np. „Zmienność jest wyższa niż w 90% dni
  od 2023 r.” Podpowiedzi informacyjne mają wariant z ikoną ⓘ i tłem `powierzchnia`.
- Warianty: ostrzeżenie, podpowiedź.

## Formularz strategii (`formularz-strategii`)

- Pola: aktywo (lista 20 par), okres (dwie daty, walidacja: od 01.01.2023, maks. 3 lata),
  strategia (radio: kup i trzymaj / przecięcie EMA / sygnał oceny łącznej), parametry
  zależne od strategii (EMA szybka i wolna, próg `p_up`), SL i TP (%) opcjonalnie, koszty.
- Etykiety nad polami, błędy walidacji pod polem kolorem `blad` z ikoną i tekstem,
  obramowanie pól `obramowanie-kontrolki`.
- Przycisk główny „Uruchom test na historii” (`akcent`), stany: zwykły, „Liczę…”, nieaktywny.

## Kafel metryki (`kafel-metryki`)

- Nazwa metryki z ⓘ (definicja prostym językiem, wzór w `metody.md`), wartość główna,
  pod nią wartość „kup i trzymaj” do porównania.
- Warianty: zwykły, „nie dotyczy” (np. trafność przy 0 transakcji), brak danych.

## Krzywa kapitału (`krzywa-kapitalu`)

- Dwie linie: strategia (`akcent`) i kup i trzymaj (`wykres-os`, przerywana), legenda
  słowna; pod spodem wykres obsunięć (pole pod zerem). Znaczniki transakcji na żądanie.

## Wykres kalibracji (`wykres-kalibracji`)

- Oś X: przewidywane prawdopodobieństwo (koszyki co 10%), oś Y: odsetek wzrostów;
  przekątna idealnej kalibracji `kalibracja-idealna` przerywana; punkty agenta z liczbą
  prognoz w koszyku (rozmiar albo etykieta); ECE w podpisie.
- Wybór agenta i reżimu; alternatywa tekstowa: tabela koszyków.

## Wykres Briera (`wykres-briera`)

- Brier kroczący (np. 30 dni) agenta w czasie i dwóch punktów odniesienia (`baseline_50`,
  `baseline_freq`); niżej = lepiej, napisane przy osi.

## Stan pusty (`stan-pusty`)

- Ilustracja liniowa (opcjonalnie), tytuł, jedno zdanie, co zrobić w interfejsie, przycisk
  akcji. Używany tam, gdzie jeszcze nic nie uruchomiono (Laboratorium).

## Stan ładowania (`stan-ladowania`)

- Szkielety w kształcie docelowej treści (prostokąty `powierzchnia` z delikatną animacją;
  bez animacji przy `prefers-reduced-motion`), `aria-busy="true"` na sekcji.

## Stan braku danych (`stan-brak-danych`)

- Ikona ⓘ, tytuł „Brak danych”, powód (np. „brak świecy sprzed 24 h”, „dowód wygasł”)
  i, jeśli znany, czas ostatnich danych. Nigdy zero ani ostatnia wartość bez oznaczenia.

## Stan błędu (`stan-bledu`)

- Ikona i tytuł w kolorze `blad`, `title` i `detail` z odpowiedzi RFC 9457 (bez treści
  technicznych), przycisk „Spróbuj ponownie”; sekcja, której dotyczy błąd, a nie cały widok.

## Realizacja w E12b

Komponenty są w `apps/web/components/`. Odstępstwa od tego dokumentu, zapisane jako decyzje
w karcie E12 (`docs/dokumentacja/roadmapa.md`, „Realizacja E12b”): własny CSS ze zmiennymi
z tokenów zamiast Tailwind i shadcn/ui (D3); ciemny motyw (D1); wykres kalibracji bez wyboru
reżimu, z tabelą wyników agenta w reżimach (D9); nagłówki tabel bez słów decyzyjnych (D10).
Doszły elementy spoza makiet: „Grań rynku”, scena reżimu, moneta przy szansie wzrostu, oś
zgodności agentów i wyścig kóz; każdy pokazuje wartości z API, które są też w tabeli albo
w tekście obok.
