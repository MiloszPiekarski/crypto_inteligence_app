# E12 · Przebudowa interfejsu GoatCash

> [Wersja 5 · Orbita i nowe biuro](./codex-orbita.md) zawiera aktualne zrzuty i status widoków. Poniżej znajduje się inwentaryzacja i historia wcześniejszych wersji.

Pracę rozpoczęto 23.12.2026 na f3ff4c67 w gałęzi codex/E12d-redesign.
Zakres zlecony przez właściciela obejmuje cały interfejs w apps/web, testy oraz ten dokument.
W trakcie pracy dołączono main f2743893 z widokiem Alerty z PR #481.
PR #414 jest osobnym szkicem przygotowania. Zachowujemy logikę, teksty, dane i adresy.
Przy starcie #491 zmienia scenę i wzorce, #488 czat, a #438 i #446
prognozy. Nie przejmujemy tych funkcji. Wspólne wzorce trzeba odtworzyć po połączeniu zmian.

## Inwentaryzacja przed zmianą

| Widok                                                                        | Problem zauważony w kodzie i na zrzutach                                                                      |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Start, intro, FAQ i listy rynków                                             | Wielosekundowy wstęp. Ilustracje trzech funkcji są samymi tłami.                                              |
| Rynek, wyszukiwanie, filtry i sortowanie                                     | Pierwszy ekran zajmuje krajobraz. Tabela ma wiele kolumn.                                                     |
| Aktywo, wykres, scenariusze, plan, kalkulator, SHAP, agenci                  | Ponad 9000 px na komputerze. Trudny powrót do konkretnego dowodu.                                             |
| Laboratorium, przykłady, generator, wyniki                                   | Formularz jest długi, wybór strategii ma słabą hierarchię.                                                    |
| Sygnały, kontrakty, carry, dzienniki, cień, badania i typy                   | Na telefonie ponad 14000 px bez skrótów do rozdziałów.                                                        |
| Trafność modeli, źródła, agent, kalibracja                                   | Podobna waga opisów, tabel i wniosków.                                                                        |
| Mózg AI, połączenia, notowania, likwidacje i wiadomości                      | Trudno odróżnić strumienie i czytać szerokie zestawienia.                                                     |
| Zapytaj rynek, dostęp, rozmowa i źródła                                      | Pytanie, odpowiedź i stan dostępu zlewają się z formularzami.                                                 |
| Skaner Solana, ocena, portfele i posiadacze                                  | Długie adresy konkurują z wynikiem skanu.                                                                     |
| Konto gościa, rejestracja, potwierdzenie, reset, Google                      | Kalkulator kapitału wypycha wybór sposobu logowania poniżej ekranu.                                           |
| Profil, bezpieczeństwo, drugi składnik, zgody, dane, usuwanie, admin i audyt | Wszystkie sekcje zaczynają się tym samym formularzem kapitału.                                                |
| Alerty, dodane podczas drugiej wersji                                        | Skrzynka i formularze korzystają ze wspólnej listy kart. Trzeba wyróżnić nowe wiadomości i rozdzielić kanały. |
| Prywatność                                                                   | Siedem rozdziałów i długa tabela bez spisu.                                                                   |
| Stany ładowania, brak danych, błędy, 404 i offline                           | Ekran offline jest oderwany wizualnie od aplikacji. Komunikaty wymagają rozróżnienia.                         |
| Rama, język, ruch, baner, podpowiedzi, potwierdzenia i stopka                | Nagłówek z banerem do około 350 px przy 390 px, część linków poza ekranem.                                    |

## Kierunek

[Prezentacja Astry](https://openai.com/pl-PL/index/introducing-gpt-6-3-astra/) i 21 załączników
podpowiedziały przestrzenną scenę z cząstek, mocne wejścia i rytm rozdziałów.
[Galeria 21st](https://21st.dev/inspiration) wymagała logowania, [efekty](https://21st.dev/inspiration/effects)
były niedostępne w podglądzie. Punktem odniesienia dla sterowania był załączony zrzut.
Na ekranach roboczych pierwszeństwo mają dane i czytelność. Wirtualne stanowiska
służą do odnalezienia wyników modeli przy konkretnym aktywie.

## Wersja czwarta · plan biura

Na każdej głównej zakładce pojawia się inne pomieszczenie. Wybierz **Plan biura**
w rogu ilustracji albo dotknij samego pokoju. Okno pokazuje wszystkie pomieszczenia
i zaznacza bieżące. Escape zamyka okno i przywraca fokus. Na telefonie są dwie
kolumny, na komputerze cztery. Zwykłe menu i odnośniki działają niezależnie od planu.

| Nr  | Adres           | Pomieszczenie                                                          | Kontrola 1440 / 390 px |
| --- | --------------- | ---------------------------------------------------------------------- | ---------------------- |
| 01  | `/`             | Centrala z hologramem Ziemi, interaktywna fala i dwa notowania         | OK / OK                |
| 02  | `/rynek`        | Sala notowań, podsumowanie i mapa zmian cen                            | OK / OK                |
| 03  | `/sygnaly`      | Radar sygnałów, dziennik i wyniki po kosztach                          | OK / OK                |
| 04  | `/aktywa/[id]`  | Stanowisko analizy pary, ocena, ryzyko i ostrzeżenia przed szczegółami | OK / OK                |
| 05  | `/laboratorium` | Laboratorium testów strategii                                          | OK / OK                |
| 06  | `/metody`       | Archiwum trafności, rozwijana legenda tabeli                           | OK / OK                |
| 07  | `/mozg`         | Serwerownia i stan źródeł danych                                       | OK / OK                |
| 08  | `/zapytaj`      | Pokój rozmów                                                           | OK / OK                |
| 09  | `/skaner`       | Pracownia skanowania tokenów                                           | OK / OK                |
| 10  | `/alerty`       | Dyspozytornia alertów                                                  | OK / OK                |
| 11  | `/konto`        | Sejf konta                                                             | OK / OK                |
| 12  | `/prywatnosc`   | Ochrona danych                                                         | OK / OK                |

Status dotyczy otwarcia zakładki z planu, jej pokoju, fokusu i szerokości strony w Chromium
z atrapą API. Nie jest potwierdzeniem wszystkich kombinacji uprawnień, odpowiedzi API i urządzeń.
Z planu do analizy prowadzi adres BTC albo pierwszej dostępnej pary. Przy braku aktywów
ten skrót jest wyłączony. Zwykłe linki do innych par nadal otwierają wskazane aktywo.
Zmiana filtra, zakładki konta lub interwału w tym samym pokoju nie uruchamia przelotu.
Wyszukiwanie i przejścia między głównymi zakładkami korzystają z tej samej kamery.
Ekran błędu 404, ładowanie i tryb offline zachowują swoje odrębne stany.

### Wykonanie i ograniczenia

- `lib/kino/pokoje.ts` wiąże trasę z teksturą i akcentem. `components/kino/Pokoj.tsx`
  oraz `Plan.tsx` zapewniają przycisk i okno dialogowe. Układ określa `app/biuro.css`.
- `lib/kino/kamera.ts` korzysta z zegara `Scena.tsx`. Przy pełnym ruchu
  następuje oddalenie, przelot po planie i zbliżenie. Przy wolnej odpowiedzi serwera
  kamera czeka na planie. Nie ma dodatkowego oczekiwania przed wysłaniem żądania.
- `lib/kino/wnetrza.ts` renderuje podłogę, ścianę i trzy ruchome postacie
  na pokój w WebGL2. Trzy arkusze WebP powstały w ImageGen. Wyposażenie jest
  częścią tekstur. Roboty mają geometrię 3D, ruch kończyn, obrót głowy, mruganie,
  cienie i połysk. Shadery animują ekrany i oświetlenie. Postacie i monitory są
  ilustracją. Źródłem wyników pozostaje API. Osobne pięć stanowisk przy analizie
  nadal objaśnia konkretne modele.
- Płótno przenosi się między nagłówkiem, planem i przelotem. W oddaleniu używa
  uproszczonej geometrii. Poza widocznym obszarem rysowanie pokoju ustaje.
  Tryb spokojny pozostawia nieruchomy kadr. Bez WebGL2 zostają wnętrza i sterowanie.
  Nie dodano bibliotek. Łączna wielkość `public/kino` wynosi 1 006 114 bajtów.
- W Sygnałach pełne objaśnienia kontraktów, carry i treningu są w elementach
  `details`. Widoczne są statusy i ostrzeżenia. Po osiągnięciu dotychczasowego
  minimum próby liczba rozliczeń, trafność i wynik są w trzech polach.
- Testy przejść są w `e2e/biuro.spec.ts`. Film demonstracyjny powstał przez
  renderowanie klatek zegarem nagraniowym aplikacji. Nie mierzy wydajności urządzenia.

## Jak zobaczyć pozostałe animacje

1. Otwórz stronę główną. Intro z logo można pominąć. Adres `/?intro=0` otwiera bezpośrednio falę.
2. W trybie pełnego ruchu po zakończeniu intro nagłówek, opis i przyciski wchodzą w odstępach 255 ms.
   „Powtórz wejście” odtwarza ten fragment ponownie. Poruszaj kursorem lub dotknij fali.
3. Przewiń do „Jak agenci czytają rynek?”. Dotknij pokoju albo wybierz model przyciskiem.
   Ponowne dotknięcie obrazu lub „Całe biuro” oddala kamerę. Klawiaturą wybierz te same opcje
   w grupie „Wybierz stanowisko”.
4. „Zobacz analizę” prowadzi do aktualnego aktywa przykładowego (BTC, a przy jego braku pierwsza
   dostępna para). Jeśli API nie zwróciło żadnej pary, zostają ilustracja i opisy.
   Na stronie aktywa biuro jest w sekcji „Co mówią agenci”, gdy dostępne są dowody.
5. Przy wyłączonych animacjach lub systemowym ograniczeniu ruchu pozostaje statyczny kadr,
   przyciski i opisy. W przeglądarce bez WebGL2 są ilustracje zastępcze, wybór i linki.
   Pełny ruch kamery wymaga WebGL2. Sceny nie odtwarzają dźwięku.

## Układ po przeglądzie z właścicielem

Pierwsza wersja z c62fade4 zachowała poziomy układ nawigacji i centralne hasło.
Właściciel poprosił o głębszą zmianę kompozycji. Poniżej opisano układ po dodaniu planu biura.

| Obszar                               | Układ na dużym ekranie                                                                               | Układ dotykowy                                                           |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Start                                | Hasło po lewej, centrala po prawej, interaktywna fala i notowania                                    | Niższa fala, dwa notowania, powtórka i wybór modelu dotykiem             |
| Aplikacja                            | Boczna nawigacja, wyszukiwarka i konto w górnym pasku                                                | Cztery skróty przy dolnej krawędzi, pozostałe widoki i ustawienia w Menu |
| Rynek                                | Podsumowanie obok sali notowań, pod nim mapa zmian cen                                               | Cztery kolumny pod podsumowaniem, krótszy kadr panoramy                  |
| Aktywo                               | Skróty do rozdziałów i pięć połączonych stanowisk przy wynikach modeli                               | Stanowiska w dwóch kolumnach z linkami do kart                           |
| Laboratorium                         | Od 1250 px wykres i ustawienia obok siebie do otrzymania wyniku                                      | Najpierw wykres, potem pełna szerokość dla parametrów i wyniku           |
| Sygnały, metody, Mózg AI, prywatność | Spis z prawej od 1250 px. Instrukcje carry i kontraktów mają numerowane kroki. Ryzyko ma osobny blok | Skróty przed treścią, pionowe karty z etykietami tabel                   |
| Skaner, czat, logowanie              | Od 1120 px opis z ilustracją po lewej, akcje po prawej                                               | Opis i formularz w jednej kolumnie                                       |
| Alerty                               | Osobne menu, zaakcentowane nieprzeczytane wiadomości, siatka reguł i kanałów, podsumowanie ustawień  | Cztery zakładki w dwóch rzędach, formularze pod listą                    |
| Konto po zalogowaniu                 | Od 1180 px osobna lista sekcji z boku formularza                                                     | Zawijane zakładki nad sekcją                                             |
| Błędy                                | 404 z osobną ryciną i powrotem do rynku, ekran offline z własną ilustracją, osobny panel ponowienia  | Zachowany dostęp do przycisków nad paskiem dolnym                        |

## Jak działa nowy interfejs

- `apps/web/app/atlas.css` ładuje się po dotychczasowych stylach. Zmienne w zakresie
  `.kino` sterują odstępami, obrysem, panelami, typografią i kolorami. Nawigacja i fokus
  używają lawendy, główna czynność brzoskwini. Kierunek i ryzyko zachowują
  oznaczenia tekstowe. Inter, Fraunces i wykresy pochodzą z projektu. Nie dodano pakietów.
- `Scena.tsx` i `Ikona.tsx` tworzą ramę widoku. Do 860 px Menu otwiera dwukolumnową
  listę zakładek oraz ustawienia języka i ruchu. Escape zamyka ją i przywraca fokus.
  Wyszukiwanie, czas danych i konto pozostają na wierzchu. Zawartość stopki układa się pionowo.
- `lib/kino/galaktyka.ts` wyznacza głębokość, położenia punktów i barwy w shaderach
  WebGL2. `PoleGwiazd.tsx` osadza płótno i przycisk powtórki. Dawny dysk
  z `scripts/orbita.mjs` pozostał jako tło zapasowe.
- `lib/kino/parkiet.ts` generuje jedną siatkę dla pięciu stanowisk i centralnego
  podestu. Shader porusza robotami i kamerą, rysuje na monitorach umowne wykresy.
  Są ilustracją metod analizy, bez powiązania z aktywnością serwera lub notowaniami.
  `public/kino/biuro.webp` jest statycznym renderem tej samej sceny.
- `lib/kino/teatr.ts` obsługuje WebGL2, dotyk i wskaźnik, odtwarzanie po utracie
  kontekstu oraz zatrzymanie po ukryciu karty lub wyjściu z kadru. Na telefonie
  ogranicza częstotliwość rysowania i liczbę punktów. Przy długotrwałym spadku
  płynności obniża rozdzielczość i liczbę punktów na czas życia danego widoku.
  Nie ma nowej zależności. Geometria biura jest pobierana przy zbliżaniu do sekcji.
- `Bryla.tsx` składa ryciny działów z elips SVG na serwerze. Ryciny są dekoracyjne.
  Mapa w `rynek/page.tsx` wykorzystuje tę samą posortowaną serię zmian z 24 godzin
  co istniejący wykres. Każde pole zawiera symbol, znak zmiany, procent i odnośnik.
  Na mapie pomijane są pary z nieaktualnymi danymi lub bez odczytu. Mapa nie pobiera osobnej listy z API.
- Sekwencja intro w `Scena.tsx` trwa nominalnie 1,7 s zamiast 5,5 s, a animacja
  zmiany zakładki z wiatrem około 1,37 s przy gotowych danych. Można pominąć intro.
  Po trzech wejściach widoczne są również oba odnośniki z cenami, jeśli dostępne są dane.
  `IntersectionObserver` uruchamia wejście kolejnych rozdziałów tylko raz.
  Style ruchu w `kino.css` i `atlas.css` uwzględniają ustawienie systemu
  oraz przełącznik w aplikacji. Bez ruchu pokaz i dane pozostają czytelne.
- `Pokaz.tsx` pozwala dotykiem, myszą lub klawiaturą porównywać strategie,
  prześledzić sprawdzenie prognozy oraz wybrać przykładowe pytanie i zobaczyć,
  gdzie szukać danych. Opisy strategii przeniesiono bez zmian do `components/strategie.ts`.
  Są wspólne z formularzem. Podglądy nie wywołują AI ani symulacji na koncie.
- `Spis.tsx` prowadzi do konkretnych rozdziałów. `Pracownia.tsx` na stronie aktywa
  łączy `WirtualneBiuro.tsx` i odnośniki do pięciu kart z dowodami. Wersja zastępcza zachowuje
  ikony SVG. Po przejściu między trasami `Scena.tsx` odszukuje kartę agenta
  po zakończeniu animacji, aby skok do kotwicy nie wypadł podczas ładowania danych.
- `Tabela.tsx` zachowuje elementy tabeli i sortowanie. Na telefonie wiersze zamieniają
  się w karty. Podpis bierze się z nagłówka kolumny bez strzałek i podpowiedzi.
  Po zmianie filtra lub zawartości `MutationObserver` odświeża podpisy.
  Przy powrocie na szeroki ekran wraca podstawowy układ.
- Konto najpierw pokazuje bieżącą sekcję, a potem ten sam formularz kapitału.
  Potwierdzenia są osadzone w formularzach. W badanej wersji nie było osobnej
  trasy ani własnego okna dialogowego dla nich. Okna Google i systemowe okna
  kluczy dostępu należą do dostawcy lub systemu operacyjnego.
- `public/offline.html` działa samodzielnie. Zmiana wersji w `public/sw.js`
  odświeża stronę offline. Reguły przechowywania danych rynkowych pozostają te same.

## Macierz widoków

Poniżej widoki wersji bazowej wraz z Alertami. W kolumnie telefonu chodzi o emulację w przeglądarce.
Sprawdzenie stanów z danymi testowymi nie obejmuje operacji na kontach produkcyjnych.

| Widok           | Zmiana i zakres weryfikacji                                                                         | Komputer   | Telefon    |
| --------------- | --------------------------------------------------------------------------------------------------- | ---------- | ---------- |
| Rama            | Baner, pominięcie nawigacji, wyszukiwanie i podpowiedzi, język, animacje, konto, odnośniki i stopka | sprawdzono | sprawdzono |
| `/`             | Intro, główny ekran, notowania, pokazy, listy rynków, kroki, FAQ i końcowe przyciski                | sprawdzono | sprawdzono |
| `/rynek`        | Podsumowania, zmiany, wyszukiwanie, filtr, tabela i sortowanie                                      | sprawdzono | sprawdzono |
| `/aktywa/[id]`  | Cena, plan, kalkulator, prognozy, wykresy, narracja, SHAP, dowody i stanowiska                      | sprawdzono | sprawdzono |
| `/laboratorium` | Wykres, przykłady, wybór strategii, parametry, walidacja, koszty, wynik i transakcje                | sprawdzono | sprawdzono |
| Generator       | Dostęp, opis, konfiguracja, odmowa, limit i awaria                                                  | sprawdzono | sprawdzono |
| `/sygnaly`      | Skróty do sygnałów, kontraktów, carry, dziennika, rozliczeń, trybu cienia, badań i typów            | sprawdzono | sprawdzono |
| `/metody`       | Historia, dane na żywo, wybór modelu, porównanie, kalibracja, Brier i opis metod                    | sprawdzono | sprawdzono |
| `/mozg`         | Połączenia, ceny, likwidacje, aktualność danych i wiadomości                                        | sprawdzono | sprawdzono |
| `/zapytaj`      | Gość, czat, pytanie, odpowiedź, kroki, źródła, limit i brak odpowiedzi                              | sprawdzono | sprawdzono |
| `/skaner`       | Gość, formularz, adres, wynik, grupy portfeli, posiadacze, braki i błędy                            | sprawdzono | sprawdzono |
| `/alerty`       | Gość, skrzynka, reguły, kanały, ustawienia, wypisanie, puste listy, błędy, blokada                  | sprawdzono | sprawdzono |
| `/konto`        | Logowanie, rejestracja, Google, potwierdzenia, reset hasła i kapitał                                | sprawdzono | sprawdzono |
| Profil          | Dane profilu, zmiana adresu, preferencje i strefa czasu                                             | sprawdzono | sprawdzono |
| Bezpieczeństwo  | Hasło, sesje, Google, drugi składnik, kody zapasowe i klucz dostępu                                 | sprawdzono | sprawdzono |
| Zgody           | Formularz zgód, stan nieaktualnej wersji i wycofanie                                                | sprawdzono | sprawdzono |
| Dane            | Obserwowane, strategie, kopia danych i usunięcie konta testowego                                    | sprawdzono | sprawdzono |
| Administrator   | Konta, rola, blokada, stronicowanie, dziennik i dostęp warunkowy                                    | sprawdzono | sprawdzono |
| `/prywatnosc`   | Spis siedmiu sekcji, tabela przechowywania i lista ciasteczek                                       | sprawdzono | sprawdzono |
| `loading.tsx`   | Szkielety startu, rynku, aktywa, laboratorium, metod, sygnałów, skanera, mózgu i alertów            | sprawdzono | sprawdzono |
| Stany danych    | Pusto, niepełne, nieaktualne, błąd API i ponowienie w obsługiwanych scenariuszach                   | sprawdzono | sprawdzono |
| `error.tsx`     | Awaria renderowania z przyciskiem ponowienia                                                        | sprawdzono | sprawdzono |
| `not-found.tsx` | Nieznany adres i powrót do przeglądu                                                                | sprawdzono | sprawdzono |
| `/offline.html` | Ekran bez sieci i odnośnik ponowienia                                                               | sprawdzono | sprawdzono |

## Zrzuty i kontrola jakości

Dane na zrzutach pochodzą z atrapy API w repo. Start, plan biura, rynek i alerty pokazano przy ograniczeniu ruchu. Stanowiska agentów i zbliżenie na ryzyko pochodzą z trzeciej wersji z włączonym ruchem. Liczby są testowe.

| Fragment            | Chromium 1440 × 900                                        | Chromium 390 × 844                                       |
| ------------------- | ---------------------------------------------------------- | -------------------------------------------------------- |
| Start               | [Komputer](../../praca/gui/codex-redesign/start-1440.jpg)  | [Telefon](../../praca/gui/codex-redesign/start-390.jpg)  |
| Plan biura          | [Komputer](../../praca/gui/codex-redesign/plan-1440.jpg)   | [Telefon](../../praca/gui/codex-redesign/plan-390.jpg)   |
| Rynek               | [Komputer](../../praca/gui/codex-redesign/rynek-1440.jpg)  | [Telefon](../../praca/gui/codex-redesign/rynek-390.jpg)  |
| Skrzynka alertów    | [Komputer](../../praca/gui/codex-redesign/alerty-1440.jpg) | [Telefon](../../praca/gui/codex-redesign/alerty-390.jpg) |
| Stanowiska agentów  | [Komputer](../../praca/gui/codex-redesign/agenci-1440.jpg) | [Telefon](../../praca/gui/codex-redesign/agenci-390.jpg) |
| Zbliżenie na ryzyko | [Komputer](../../praca/gui/codex-redesign/model-1440.jpg)  | [Telefon](../../praca/gui/codex-redesign/model-390.jpg)  |

### Kontrole czwartej wersji

- Kompilacja produkcyjna, TypeScript i Biome przeszły. Vitest zaliczył 749 testów i pominął dwa.
- W Chromium sprawdzono 12 adresów przy 1440 × 900 i 390 × 844. W 24 kadrach
  szerokość dokumentu mieściła się w oknie. Podczas zapisu nie wystąpiły wyjątki strony.
- Na macOS przeszły 43 wybrane testy Chromium, w tym sprawdzenia dostępności,
  nawigacji, wyłączenia animacji, działania bez WebGL oraz budżetu zasobów.
  Na Linuksie przeszło 28 testów Chromium, w tym ponowna kontrola 12 wzorców
  po ich odświeżeniu. Zestawy częściowo się pokrywają.
- W WebKit na Linuksie dotknięcie planu w Rynku, wybór Mózgu AI i przeniesienie
  fokusu na nagłówek zadziałały przy obu szerokościach. W tym teście nie było
  aktywnego płótna 3D. Przelot WebGL2 sprawdzono w Chromium.
- Porównanie słów ze statycznych tekstów JSX i literałów w 12 plikach stron z 510cb2d9
  nie wykazało ubytków. Pominięto importy i atrybuty. Test nie ocenia kolejności
  słów ani treści zależnych od odpowiedzi API.

### Kontrole trzeciej wersji

- 19 testów Playwright w Chromium przeszło po korekcie kadru i nawigacji.
  Zakres obejmował wejście, preferencje ruchu, dotyk, wybór modelu, axe dla startu i aktywa,
  budżet zasobów i odnośniki. Dodatkowo w Chromium i WebKit sprawdzono dotknięcie
  pokoju ryzyka i przejście do karty `#agent-risk` przy 390 i 1440 px.
  W WebKit sprawdzono zarówno pełny ruch, jak i ruch ograniczony.

- Na starcie, w biurze i po zbliżeniu sprawdzono szerokości 320, 390 i 1440 px w Chromium.
- W `kino-telefon.spec.ts` dodano powtórkę trzech wejść i obsługę pięciu modeli,
  w tym ich powiązanie z kartami analiz, rozmiary przycisków i ograniczenie ruchu.
- W pierwszej próbie nagrania przed dodaniem automatycznej redukcji obciążenia
  przeglądarka testowa podczas rejestracji uzyskała około 11 klatek/s. Lokalny film
  demonstracyjny jest renderem klatka po klatce, nie pomiarem wydajności.
- Weryfikacja wcześniejszych widoków i porównanie treści opisane niżej dotyczą poprzednich etapów.

### Kontrole drugiej wersji

- W pierwszym przebiegu z GitHuba pełny lot bez czasu oczekiwania na serwer
  trwał 988 ms. Suma dwóch faz wynosiła 1,01 s, blisko granicy pomiaru 1 s.
  Zwiększono ją do 1,16 s bez zmiany czasu w trybie ograniczonego ruchu.
- Po awarii renderowania React może pozostawić w DOM ukryty fragment przerwanego
  strumienia. Funkcja `gotowyWidok` uwzględnia wtedy widoczny przycisk ponowienia
  w głównym alercie. Pozostały warunek spoczynku sceny obowiązuje nadal.
- Na telefonie nowy test przechodzi z dolnego paska do mapy, następnie do BTC.
  Kontrola dostępności ujawniła rozbieżność etykiet pól z widocznym procentem.
  Nazwy odnośników zawierają teraz dokładny tekst wyświetlany w polu.

- W WebKit poprawiono zawijanie nagłówka na mniejszym laptopie. Po dodaniu Alertów
  sprawdzono szerokości 1280, 1440 i 390 px. Na telefonie testowano również Menu.
- W teście kanałów Alertów atrapa service workera obsługiwała jedynie odczyt rejestracji.
  Dodano do niej metodę `register`, wywoływaną już podczas logowania. Test Web Push
  przeszedł po poprawce na macOS i Linuksie. Kod rejestracji w aplikacji pozostał bez zmian.

### Kontrole wykonane w toku obu wersji

- Produkcyjna kompilacja Next.js, TypeScript, Biome i Vitest. W Vitest przeszło
  749 testów po dołączeniu Alertów, 2 zostały pominięte przez zestaw. Biome zgłasza ostrzeżenia dotyczące
  kolejności selektorów CSS. Kontrola błędów i hooki commitu przeszły.
- Playwright z testowymi serwerami API i OIDC. W Chromium porównano układ stron
  przy szerokości 1440, 390 i 320 px. W osobnym przebiegu WebKit sprawdzono szerokość
  dokumentu oraz nagłówek tras publicznych, zakładek konta po zalogowaniu, czatu,
  laboratorium, skanera i strony offline w profilach desktopowym i iPhone 15.
- W toku prac wykonano m.in. zestawy `stany`, `dostepnosc`, `kino-telefon`, `kino`,
  `kino-skaner`, `kino-ruch`, `kino-zasoby`, `animacje`, warianty bez GPU i WebGL,
  `zadania`, `ai`, `konto`, `stany-konta`, `jezyk`, `logowanie`, `porada` i `pwa`.
  Powtórzono 64 przypadki AI, logowania, konta i zadań w emulacji telefonu.
  Sprawdzono także wyłączenie i ponowne włączenie rysowania, zmianę preferencji
  w trakcie sesji oraz kolejność czterech wejść na ekranie startowym.
- Poprawiono wielkość nagłówka, podpisy kolumn, stopkę, spójność koloru pól AI
  i koniec animacji na potrzeby pomiaru dostępności. Po poprawkach powtórzono
  testy, które wcześniej nie przeszły. Kontrola widoczności trwającego 1,2 s
  rzutu monetą raz nie uchwyciła animacji w obciążonym środowisku. Powtórki
  na macOS i Linuksie przeszły bez zmiany limitu.
- Dwanaście wzorców w `apps/web/e2e/wizualne.spec.ts-snapshots` pochodzi z Linuksa
  i Playwright 1.65.2. Ponowna kontrola z niezmienioną tolerancją przeszła.
  Skrypty rynku zajęły 554 593 B z 580 000 B. Ilustracje w public/kino zajęły 1 044 140 B z 1 MiB.
- Tekst przeglądarki porównano dla 19 wariantów po dwie szerokości, z rozwiniętym
  menu na telefonie. Porównanie liczności słów bez liczb, interpunkcji i kolejności
  nie wykryło braków. Pozwala to zmienić układ i ignorować ruchome daty.
  Dodatkowo porównano słowa i liczby z tekstów JSX oraz literałów w 17 zmienionych
  pierwotnych plikach TSX w stosunku do `f3ff4c67`, uwzględniając przeniesione opisy
  strategii. Ta kontrola nie dowodzi identyczności wszystkich odpowiedzi serwera.
- Kontrole wykonywano etapami. Próby dodatkowych szerokości, porównania tekstu i
  zestaw mobilny konta wykonano lokalnie. Stałe testy nowych interakcji są w
  `apps/web/e2e/kino-telefon.spec.ts`. Testy ładowania i klawiatury korzystają
  z mobilnego Menu. Nie zmieniono limitów ani asercji dostępności.
- Nie używano fizycznego telefonu, rzeczywistego Google ani kont produkcyjnych.
  Wyniki z emulacji nie mierzą płynności na fizycznym urządzeniu. Wykonano testy
  frontendu, nie pełny zestaw CI monorepo.

### Jak powtórzyć

W osobnym katalogu roboczym z zależnościami z blokady, po zwolnieniu lokalnych
portów testowych, z katalogu głównego projektu można wykonać poniższe polecenia.
Zestawy Playwright uruchamiać kolejno. Wzorce wymagają Linuksa.

```sh
pnpm -C apps/web exec playwright test e2e/biuro.spec.ts
pnpm -C apps/web typecheck
pnpm -C apps/web test
pnpm -C apps/web exec playwright test e2e/kino-telefon.spec.ts e2e/dostepnosc.spec.ts
pnpm -C apps/web exec playwright test e2e/animacje.spec.ts e2e/kino-ruch.spec.ts e2e/kino-zasoby.spec.ts
pnpm -C apps/web exec playwright test e2e/kino.spec.ts e2e/kino-skaner.spec.ts e2e/stany.spec.ts
pnpm -C apps/web exec playwright test e2e/ai.spec.ts e2e/konto.spec.ts e2e/logowanie.spec.ts e2e/stany-konta.spec.ts
pnpm -C apps/web exec playwright test e2e/zadania.spec.ts e2e/pwa.spec.ts e2e/porada.spec.ts e2e/jezyk.spec.ts
pnpm -C apps/web exec playwright test e2e/alerty.spec.ts
pnpm -C apps/web exec playwright test e2e/wizualne.spec.ts
```

### Współpraca i wdrożenie

Gałąź `codex/E12d-redesign` jest niezależna od PR #414. Na czas pracy użyto
oddzielnego worktree, innych portów na Macu oraz kontenerów z kopiami frontendu.
Nie zmieniono backendu, kontraktów, migracji ani konfiguracji wdrożenia.
Próbne scalenie 1913a626 z main 8a7440cb przebiegło bez konfliktów.
Przed połączeniem z [PR #491](https://github.com/MiloszPiekarski/crypto_inteligence_app/pull/491)
trzeba uzgodnić 11 wspólnych wzorców PNG. Próba scalenia z b22f4741 po uzgodnieniu
kolejności tras testowych nie wykazała konfliktów w kodzie. Po wejściu jednej z gałęzi do main druga wymaga
odświeżenia na nowej podstawie, przeglądu sceny i ponownego wykonania
`make web-visual-update` oraz `make web-visual-test` na Linuksie. Nie należy wybierać
w ciemno jednego z dwóch zestawów obrazów. Wdrożenie następuje osobno po CI i scaleniu.
