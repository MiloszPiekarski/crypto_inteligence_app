# GoatCash · Orbita i biuro nad wynikami

Zmiany w [PR #494](https://github.com/MiloszPiekarski/crypto_inteligence_app/pull/494) obejmują wcześniejszą pracę z #492. Wystarczy scalić #494. [Inwentaryzacja przed zmianami i wcześniejsze testy](./codex-redesign.md).

![Start z danymi testowymi](../../praca/gui/codex-orbita/start-1440.jpg)

## Jak zobaczyć ruch

1. Wejdź na `/?intro=0`, aby pominąć wprowadzenie. Sprawdź ustawienie animacji w nagłówku. Porusz kursorem po orbicie lub dotknij tła.
2. Wybierz „Plan biura” przy notowaniach, potem „Rynek”. Przejście nie otwiera pełnoekranowej mapy. Po zmianie zakładki od razu widać biuro nad treścią. Plan można nadal otworzyć na żądanie.
3. Przewiń stronę w dół albo wybierz „Do treści”, aby przenieść fokus do tytułu. Wybierz kafelek aktywa, aby przejść do jego analizy. W sekcji agentów można przejść do dowodów poszczególnych modeli.
4. Otwórz plan ponownie. Klawisz Escape zamyka okno i zwraca fokus do kontrolki. Po przejściu do innej sali fokus otrzymuje nagłówek.

![Plan biura](../../praca/gui/codex-orbita/plan-1440.jpg)

## Co jest animowane

- WebGL2 rysuje pierścień, gaz i gwiazdy. Środek, kąt i skala są stałe. Ruch myszy lub dotyk delikatnie skupia cząstki i rozjaśnia gaz w pobliżu wskaźnika. Kliknięcie wzbudza krótką falę. Przy braku WebGL lub utracie kontekstu Canvas 2D animuje strumienie na obrazie WebP. Ruch można włączyć i wyłączyć przyciskiem „Animacje”. Systemowe ograniczenie ruchu jest domyślne do chwili dokonania własnego wyboru. Poza ekranem rysowanie ustaje.
- Na ekranach do 860 px bez akceleracji i z włączonymi animacjami drugi kontekst WebGL uruchamia się po interakcji z pokojem lub planem. Jeśli przeglądarka renderuje biuro na procesorze, po wyświetleniu kadru ruch wraca na 3,2 s po interakcji z pokojem lub mapą, maksymalnie 10 klatek/s. Na sprzętowym GPU ruch trwa, gdy biuro jest widoczne. Przy wyłączonych animacjach kamera pokazuje kadr docelowy.
- Każda z 12 głównych tras ma stałe miejsce na wspólnym planie. Postacie są stylizowane. Jeden agent przechodzi przez pokój, pozostali poruszają rękami przy stanowiskach. Światła i ekrany są animowane. To wizualizacja, a stan modeli i dane pochodzą z opisanych sekcji aplikacji.
- Na jedenastu zakładkach roboczych pokój 3D rozciąga się od krawędzi do krawędzi okna. Kamera jest wewnątrz sali. W szerokim kadrze po bokach widać konsole, za oknami miasto. Na telefonie kamera skupia się na agentach. Na stronie startowej pierwszeństwo ma czarna dziura i skrót do planu. Przejście składa się z odjazdu, ruchu bocznego i zbliżenia w nowym nagłówku. Kamera kończy ruch po 660 ms. Nie blokuje pracy z treścią. Pełny plan pozostaje w oknie „Plan biura”. Bez WebGL biuro korzysta z nieruchomych ilustracji. Zapasowa scena Rynku (`public/kino/rynek.webp`) pochodzi z ImageGen. Ruchoma wersja wykorzystuje geometrię WebGL i shadery w `lib/kino/parkiet.ts`. Wykresy na monitorach stanowią ilustrację. Elementy interfejsu pozostają aktywne.
- `components/kino/Swiatlo.tsx` rysuje dwa pasma światła na stałym płótnie pod treścią. Przewijanie zmienia fazę fal. Mysz i dotyk uginają włókna przy wskaźniku. Przy ograniczeniu ruchu pozostaje pojedynczy kadr. Na telefonie płótno ma mniej włókien i mniejszą częstotliwość odświeżania. Bez akceleracji ruch tła wznawia się po przewinięciu i ruchu wskaźnika. W ukrytej karcie rysowanie ustaje.
- Wspólne kolory i powierzchnie są w `app/pietro.css`. W `app/kino.css` są animacje wejścia, reakcji na kliknięcie, najechanie, rozwinięcie szczegółów i pierwsze przewinięcie do sekcji. W nawigacji konta zwiększono obszar przycisków. Zmiana strony listy kont i dziennika administratora kieruje fokus na początek właściwej listy.
- Na komputerze zakładki robocze tworzą poziomy pasek z opisami. Telefon ma dolną nawigację i menu. Zmiana koloru i długość paska uzupełniają dane liczbowe.

## Stan widoków

Każdy wiersz oznacza wdrożony w gałęzi widok i sprawdzenie układu w Chromium na danych testowych. Linki prowadzą do pierwszych ekranów przy ograniczonym ruchu. Telefon to emulacja dotyku w przeglądarce.

| Widok                  | Zakres                                                                                                                             | Komputer                                                         | Telefon                                                        |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- | -------------------------------------------------------------- |
| Start                  | Nieruchomy kadr, powolne strumienie przy wskaźniku, link do biura i karty sygnałów z paskiem pewności.                             | [1440 × 900](../../praca/gui/codex-orbita/start-1440.jpg)        | [390 × 844](../../praca/gui/codex-orbita/start-390.jpg)        |
| Rynek                  | Kierunek i ryzyko na paskach udziału, rozpoznany stan BTC, mapa zmian cen oraz aktualność danych.                                  | [1440 × 900](../../praca/gui/codex-orbita/rynek-1440.jpg)        | [390 × 844](../../praca/gui/codex-orbita/rynek-390.jpg)        |
| Sygnały                | Trzy liczniki z odsyłaczami. Osobne pola cen, stopu, celu, terminu i pewności. Ostrzeżenie o typie testowym pozostaje na wierzchu. | [1440 × 900](../../praca/gui/codex-orbita/sygnaly-1440.jpg)      | [390 × 844](../../praca/gui/codex-orbita/sygnaly-390.jpg)      |
| Analiza aktywa         | Cena, zmiana dobowa, czas i jakość danych. Miniwykres zamknięć godzinowych, gdy jest dostępna historia do oceny.                   | [1440 × 900](../../praca/gui/codex-orbita/aktywa-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/aktywa-390.jpg)       |
| Laboratorium strategii | Trzy kroki od wyboru aktywa do wyniku. Porównanie zwrotów po kosztach na wspólnej skali.                                           | [1440 × 900](../../praca/gui/codex-orbita/laboratorium-1440.jpg) | [390 × 844](../../praca/gui/codex-orbita/laboratorium-390.jpg) |
| Trafność modeli        | Pierścień pokazuje udział modeli z przewagą. Metody w osobnych kartach z rozwijanymi szczegółami.                                  | [1440 × 900](../../praca/gui/codex-orbita/metody-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/metody-390.jpg)       |
| Mózg AI                | Liczniki z ostatniej minuty, porównanie strumieni wiadomości OKX i Bybit, wiadomości w kartach.                                    | [1440 × 900](../../praca/gui/codex-orbita/mozg-1440.jpg)         | [390 × 844](../../praca/gui/codex-orbita/mozg-390.jpg)         |
| Zapytaj rynek          | Zakres pytań i źródła w osobnych blokach. Pytanie oddzielone od odpowiedzi, kroki i dowody przy odpowiedzi.                        | [1440 × 900](../../praca/gui/codex-orbita/zapytaj-1440.jpg)      | [390 × 844](../../praca/gui/codex-orbita/zapytaj-390.jpg)      |
| Skaner Solana          | Powiązania i skala ryzyka, ocena z liczbą flag, paski udziałów w tabeli portfeli. Ostrzeżenia widoczne od razu.                    | [1440 × 900](../../praca/gui/codex-orbita/skaner-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/skaner-390.jpg)       |
| Alerty                 | Przykład warunku obok sposobów dostarczenia. Nawigacja do reguł, skrzynki i kanałów po zalogowaniu.                                | [1440 × 900](../../praca/gui/codex-orbita/alerty-1440.jpg)       | [390 × 844](../../praca/gui/codex-orbita/alerty-390.jpg)       |
| Konto                  | Porównanie funkcji z kontem i bez logowania. Większe cele dotykowe w nawigacji konta.                                              | [1440 × 900](../../praca/gui/codex-orbita/konto-1440.jpg)        | [390 × 844](../../praca/gui/codex-orbita/konto-390.jpg)        |
| Prywatność             | Cztery karty o dostępie, koncie, modelu i kontroli danych, spis rozdziałów i pełny tekst polityki.                                 | [1440 × 900](../../praca/gui/codex-orbita/prywatnosc-1440.jpg)   | [390 × 844](../../praca/gui/codex-orbita/prywatnosc-390.jpg)   |
| Plan biura (okno)      | Dwanaście celów, wskazanie bieżącej sali i obsługa klawiatury.                                                                     | [1440 × 900](../../praca/gui/codex-orbita/plan-1440.jpg)         | [390 × 844](../../praca/gui/codex-orbita/plan-390.jpg)         |

## Widok po przewinięciu

W Sygnałach licznik „Kierunek” prowadzi do aktywnych i otwartych sygnałów. „Kontrakty” liczy wyłącznie pozycje z sygnałem. „Carry” wskazuje liczbę pozycji z listy carry. Dane z przykładów pochodzą z testowej odpowiedzi API.

[Przykładowa karta na komputerze](../../praca/gui/codex-orbita/dane-1440.jpg) · [Karta na telefonie](../../praca/gui/codex-orbita/dane-390.jpg)

## Utrzymanie

W `apps/web` kolory i układ określają `app/orbita.css`, `app/pietro.css`, `app/wyniki.css` oraz style poszczególnych komponentów. `components/kino/Scena.tsx` łączy nawigację z kamerą. `lib/kino/galaktyka.ts` odpowiada za cząstki, a `parkiet.ts`, `wnetrza.ts`, `kamera.ts` i `teatr.ts` w tym samym katalogu za scenę biura. Przy zmianie oprawy offline trzeba zaktualizować też `public/offline.html` i wersję pamięci podręcznej w `public/sw.js`. Bez nowych bibliotek i zmian kontraktu API.

Wspólne rysunki SVG i paski w `components/kino/Wskazniki.tsx` korzystają z danych użytych do tekstu. Przy braku mianownika nie rysujemy pierścienia ani udziału. W Laboratorium zero jest pośrodku, gdy choć jedna wartość jest ujemna. Gdy obie wartości są nieujemne, skala zaczyna się od lewej. Wykresy są pomocnicze i ukryte przed czytnikiem ekranu. Wartości pozostają dostępne tekstowo.

## Sprawdzenie

- W katalogu `apps/web` uruchomiono `pnpm build`, `pnpm typecheck`, Biome dla zmienionych źródeł oraz `pnpm test`. Vitest zaliczył 764 testy i pominął dwa.
- Sprawdzenie ręczne i automatyczne obejmowało zrzuty ekranów, nagranie przejść, nawigację po planie oraz pomiary układu. Start, Rynek, aktywo, Sygnały i Konto sprawdzono dodatkowo bez WebGL przy dziesięciu szerokościach od 320 do 1660 px. W 50 pomiarach szerokość dokumentu mieściła się w oknie.
- Porównano wystąpienia słów w źródłach 12 stron i `WynikiTestu.tsx` z wersją po integracji z main (`88df8b33`). Ubyły nazwy klas i elementów HTML. Ten pomiar nie obejmuje wszystkich możliwych odpowiedzi API, danych kont ani wariantów sesji.
### Wcześniejsze przebiegi i ograniczenia

- Na macOS 113 z 115 wybranych testów Chromium przeszło w lokalnym podglądzie. Dwie ścieżki wymagające zalogowania zatrzymały się na logowaniu, które podgląd ma wyłączone. Obie przeszły w kontenerze z atrapą logowania. Obejmują test strategii, odpowiedź czatu, generator, sekcje konta i podpowiedzi wyszukiwarki.
- Na Linuksie przeszło 29 testów, w tym porównanie 12 wzorców po integracji. W osobnym przebiegu potwierdzono reakcję myszy, obsługę dotyku i układ trzech kart Rynku. Scenariusz TOTP pod obciążeniem przekroczył minutę, powtórzony po zakończeniu równoległych testów przeszedł w 47,3 s.
- W mobilnej symulacji Lighthouse dla Laboratorium pomiary wydajności przed odroczeniem inicjalizacji WebGL wyniosły 69, 74 i 76/100. W próbie z odroczonym uruchomieniem na procesorze Laboratorium osiągnęło 94, a Trafność modeli 82/100. Próg CI wynosi 90. Dostępność, dobre praktyki i SEO uzyskały po 100/100. Bieżące kontrole są przy [PR #494](https://github.com/MiloszPiekarski/crypto_inteligence_app/pull/494/checks).
- Testy `e2e/orbita.spec.ts` obejmują reakcję kursora, geometrię kadru i układ podsumowania rynku na komputerze. Wariant bez akceleracji i ręczne włączenie przy ograniczeniu ruchu sprawdza `e2e/kino-bez-webgl.spec.ts`. Test Z1 porównuje tekst każdej z trzech kart z danymi tabeli. Dotyk i ograniczenie ruchu sprawdza `e2e/kino-telefon.spec.ts`.
- Do odtworzenia testów służą pliki `e2e/biuro.spec.ts`, `e2e/kino-telefon.spec.ts` i `e2e/wizualne.spec.ts`. Wzorce Chromium są przeznaczone dla Linuksa.
