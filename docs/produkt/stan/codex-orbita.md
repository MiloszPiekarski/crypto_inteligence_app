# GoatCash · Orbita i biuro nad wynikami

Wariant do oceny na gałęzi `codex/E12e-orbita`. Zawiera wcześniejsze zmiany z #492 i zastępuje jego projekt wizualny. Do scalenia należy wybrać jedną wersję. [Inwentaryzacja przed zmianami i wcześniejsze testy](./codex-redesign.md).

![Start z danymi testowymi](../../praca/gui/codex-orbita/start-1440.jpg)

## Jak zobaczyć ruch

1. Wejdź na `/?intro=0`, aby pominąć wprowadzenie. Sprawdź ustawienie animacji w nagłówku. Porusz kursorem po orbicie lub dotknij tła.
2. Wybierz „Plan biura” przy notowaniach, potem „Rynek”. Przejście nie otwiera pełnoekranowej mapy. Po zmianie zakładki od razu widać biuro nad treścią. Plan można nadal otworzyć na żądanie.
3. Przewiń stronę w dół albo wybierz „Do treści”, aby przenieść fokus do tytułu. Wybierz kafelek aktywa, aby przejść do jego analizy. W sekcji agentów można przejść do dowodów poszczególnych modeli.
4. Otwórz plan ponownie. Klawisz Escape zamyka okno i zwraca fokus do kontrolki. Po przejściu do innej sali fokus otrzymuje nagłówek.

![Plan biura](../../praca/gui/codex-orbita/plan-1440.jpg)

## Co jest animowane

- WebGL2 rysuje jasny pierścień, dysk akrecyjny, warstwy gazu i gwiazdy. Niezależne prędkości orbit, nachylenie kamery, ruch kursora, dotyk i przewijanie zmieniają obraz. To ilustracja. WebP pozostaje obrazem zastępczym. Poza ekranem program wstrzymuje rysowanie.
- Każda z 12 głównych tras ma stałe miejsce na wspólnym planie. Postacie są stylizowane. Jeden agent przechodzi przez pokój, pozostali poruszają rękami przy stanowiskach. Światła i ekrany są animowane. To wizualizacja, a stan modeli i dane pochodzą z opisanych sekcji aplikacji.
- Animacja wejścia sali działa tylko w nagłówku. Na szerokim ekranie widać też sąsiednie pokoje. Przejście ma 70 ms wygaszenia i 160 ms wejścia plus czas odpowiedzi serwera. Kolejne karty pojawiają się raz przy przewijaniu. Przy ograniczeniu ruchu biuro i dysk są nieruchome. Gdy WebGL2 jest niedostępny, zostają statyczne obrazy i przyciski.
- W panelach dominuje grafit, tekst w kolorze złamanej bieli i miedziane oznaczenie aktywnej pozycji. Na komputerze zakładki robocze tworzą poziomy pasek z opisami. Telefon ma dolną nawigację i menu. Zmiana koloru i długość paska uzupełniają dane liczbowe.

## Stan widoków

Każdy wiersz oznacza wdrożony w gałęzi widok i sprawdzenie układu w Chromium na danych testowych. Linki prowadzą do pierwszych ekranów przy ograniczonym ruchu. Telefon to emulacja dotyku w przeglądarce.

| Widok                  | Zakres                                                                                                                             | Komputer                                                         | Telefon                                                        |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- | -------------------------------------------------------------- |
| Start                  | Miedziana orbita, wprowadzenie, dwa główne działania i pasek notowań z wejściem do biura.                                          | [1440 × 900](../../praca/gui/codex-orbita/start-1440.jpg)        | [390 × 844](../../praca/gui/codex-orbita/start-390.jpg)        |
| Rynek                  | Mapa zmian cen obok kierunku, zmienności, aktualności i ryzyka. Liczby pozostają przy paskach.                                     | [1440 × 900](../../praca/gui/codex-orbita/rynek-1440.jpg)        | [390 × 844](../../praca/gui/codex-orbita/rynek-390.jpg)        |
| Sygnały                | Trzy liczniki z odsyłaczami. Osobne pola cen, stopu, celu, terminu i pewności. Ostrzeżenie o typie testowym pozostaje na wierzchu. | [1440 × 900](../../praca/gui/codex-orbita/sygnaly-1440.jpg)      | [390 × 844](../../praca/gui/codex-orbita/sygnaly-390.jpg)      |
| Analiza aktywa         | Cena i zmiana przy nazwie. Skróty do scenariuszy, wykresu, planu i stanowisk modeli.                                               | [1440 × 900](../../praca/gui/codex-orbita/aktywa-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/aktywa-390.jpg)       |
| Laboratorium strategii | Oddzielne miejsce na wykres, parametry i wynik. Na telefonie układ w jednej kolumnie.                                              | [1440 × 900](../../praca/gui/codex-orbita/laboratorium-1440.jpg) | [390 × 844](../../praca/gui/codex-orbita/laboratorium-390.jpg) |
| Trafność modeli        | Liczba modeli z przewagą na tle wszystkich ocenianych. Nawigacja po teście i objaśnieniach metod.                                  | [1440 × 900](../../praca/gui/codex-orbita/metody-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/metody-390.jpg)       |
| Mózg AI                | Obok siebie wiadomości z OKX i Bybit oraz opóźnienie p99. Oddzielne sekcje notowań i zdarzeń.                                      | [1440 × 900](../../praca/gui/codex-orbita/mozg-1440.jpg)         | [390 × 844](../../praca/gui/codex-orbita/mozg-390.jpg)         |
| Zapytaj rynek          | Sekcja dostępu do rozmowy, pole pytania i źródła odpowiedzi.                                                                       | [1440 × 900](../../praca/gui/codex-orbita/zapytaj-1440.jpg)      | [390 × 844](../../praca/gui/codex-orbita/zapytaj-390.jpg)      |
| Skaner Solana          | Własny formularz, czytelne adresy i wydzielona ocena tokena.                                                                       | [1440 × 900](../../praca/gui/codex-orbita/skaner-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/skaner-390.jpg)       |
| Alerty                 | Rozdzielone komunikaty o dostępie, skrzynka i ustawienia kanałów.                                                                  | [1440 × 900](../../praca/gui/codex-orbita/alerty-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/alerty-390.jpg)       |
| Konto                  | Na początku logowanie lub profil, osobne sekcje bezpieczeństwa i ustawień.                                                         | [1440 × 900](../../praca/gui/codex-orbita/konto-1440.jpg)        | [390 × 844](../../praca/gui/codex-orbita/konto-390.jpg)        |
| Prywatność             | Spis rozdziałów nad pełnym tekstem polityki i węższa kolumna tekstu.                                                               | [1440 × 900](../../praca/gui/codex-orbita/prywatnosc-1440.jpg)   | [390 × 844](../../praca/gui/codex-orbita/prywatnosc-390.jpg)   |
| Plan biura (okno)      | Dwanaście celów, wskazanie bieżącej sali i obsługa klawiatury.                                                                     | [1440 × 900](../../praca/gui/codex-orbita/plan-1440.jpg)         | [390 × 844](../../praca/gui/codex-orbita/plan-390.jpg)         |

## Widok po przewinięciu

W Sygnałach licznik „Kierunek” prowadzi do aktywnych i otwartych sygnałów. „Kontrakty” liczy wyłącznie pozycje z sygnałem. „Carry” wskazuje liczbę pozycji z listy carry. Dane z przykładów pochodzą z testowej odpowiedzi API.

[Przykładowa karta na komputerze](../../praca/gui/codex-orbita/dane-1440.jpg) · [Karta na telefonie](../../praca/gui/codex-orbita/dane-390.jpg)

## Utrzymanie

W `apps/web` kolory i układ określają `app/orbita.css`, `app/pietro.css` oraz style poszczególnych komponentów. `components/kino/Scena.tsx` łączy nawigację z kamerą. `lib/kino/galaktyka.ts` odpowiada za cząstki, a `parkiet.ts`, `wnetrza.ts`, `kamera.ts` i `teatr.ts` w tym samym katalogu za scenę biura. Przy zmianie oprawy offline trzeba zaktualizować też `public/offline.html` i wersję pamięci podręcznej w `public/sw.js`. Bez nowych bibliotek i zmian kontraktu API.

## Sprawdzenie

- W katalogu `apps/web` uruchomiono `pnpm build`, `pnpm typecheck`, Biome dla zmienionych źródeł oraz `pnpm test`. Vitest zaliczył 749 testów i pominął dwa.
- Sprawdzenie ręczne i automatyczne obejmowało zrzuty ekranów, nagranie przejść, nawigację po planie oraz pomiary układu. Start, Rynek, aktywo, Sygnały i Konto sprawdzono dodatkowo bez WebGL przy dziesięciu szerokościach od 320 do 1660 px. W 50 pomiarach szerokość dokumentu mieściła się w oknie.
- Po zmianie układu porównano słowa w statycznych tekstach i literałach 12 stron z rewizją `c803f3a1`. Ubyły wyłącznie wystąpienia nazw klas CSS `liczby` i `drugorzedny`. Porównanie nie obejmuje wszystkich kombinacji danych z API, treści generowanych po zalogowaniu ani wszystkich wariantów modali. Testy nie korzystały z kont klientów ani z produkcyjnych usług.
- W Playwright na macOS przeszło 45 wybranych testów oraz osobny test mobilnej karty sygnału. W kontenerze z Linuksem przeszło 29 testów. Końcowy przebieg sprawdził ponownie wszystkie 12 wzorców oraz kartę sygnału.
- Pierwsze wczytanie Rynku wymagało 568 096 bajtów JavaScript. Obrazy w `public/kino` zajęły 849 308 bajtów.
- Do odtworzenia testów służą pliki `e2e/biuro.spec.ts`, `e2e/kino-telefon.spec.ts` i `e2e/wizualne.spec.ts`. Wzorce Chromium są przeznaczone dla Linuksa. Przy łączeniu z #491 trzeba ponownie sprawdzić wspólne wzorce po integracji kodu.
