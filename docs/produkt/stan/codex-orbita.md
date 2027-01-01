# GoatCash Studio · wygląd i ruch

> Aktualizacja E12h. Opis pokoi i sposobu renderowania zastępuje [Biuro 3D i prezentacja wyników](codex-biuro-3d.md). Poniżej pozostaje dokumentacja wcześniejszej wersji.

Gałąź `codex/E12f-studio` łączy nową oprawę z wcześniejszą przebudową wyników. Zastępuje wersje z #492 i #494. [Inwentaryzacja i problemy widoków przed zmianami](./codex-redesign.md).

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
- Na planie biura każda zakładka ma osobne miejsce. W widoku działu jeden agent spaceruje, a dwóch pozostałych porusza rękami i głową po bokach obracającej się projekcji. Projekcja, postacie i ekrany w tle to ilustracja. Rzeczywisty stan modeli oraz dane rynkowe są w treści poniżej.
- Każda z 11 zakładek roboczych ma własną panoramę WebP pod nagłówkiem, na całą szerokość. Obrazy powstały przy użyciu generatora obrazów. To nieruchome wnętrza, a agenci, cienie i projekcja mają osobny rzut przestrzenny w WebGL2. Przy braku WebGL pozostaje panorama i dostęp do planu. Na telefonie widać środek sali. Przycisk „Do treści” przenosi do tytułu i wyników.
- W `components/kino/Swiatlo.tsx` gwiazdy na trzech głębokościach przesuwają się pod wpływem kursora i przewijania. Ekrany dotykowe otrzymują ten sam efekt przy mniejszej liczbie punktów.
- Wspólny wygląd opisuje `app/studio.css`, a `app/kino.css` definiuje wejścia, reakcje na kliknięcie, najechanie, rozwinięcie szczegółów i pojawienie się paneli podczas przewijania.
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

W `apps/web` kolory i układ określają `app/orbita.css`, `app/pietro.css`, `app/wyniki.css` i `app/studio.css` oraz style poszczególnych komponentów. `components/kino/Scena.tsx` łączy nawigację z kamerą. `lib/kino/galaktyka.ts` odpowiada za cząstki, a `parkiet.ts`, `wnetrza.ts`, `kamera.ts` i `teatr.ts` w tym samym katalogu za scenę biura. Przy zmianie oprawy offline trzeba zaktualizować też `public/offline.html` i wersję pamięci podręcznej w `public/sw.js`. Bez nowych bibliotek i zmian kontraktu API.

Zasoby `public/kino` zajmują 958 744 B przy limicie 1 MiB. Powiązania zakładek z plikami są w `components/kino/Pokoj.tsx`. Wcześniejszy generator `scripts/tla.mjs` zapisuje odtąd do `e2e/.out/tla`, aby nie zastąpić panoram. Ekran offline ma ten sam zestaw kolorów i nową wersję pamięci.

Wspólne rysunki SVG i paski w `components/kino/Wskazniki.tsx` korzystają z danych użytych do tekstu. Przy braku mianownika nie rysujemy pierścienia ani udziału. W Laboratorium zero jest pośrodku, gdy choć jedna wartość jest ujemna. Gdy obie wartości są nieujemne, skala zaczyna się od lewej. Wykresy są pomocnicze i ukryte przed czytnikiem ekranu. Wartości pozostają dostępne tekstowo.

## Sprawdzenie

- W katalogu `apps/web` uruchomiono `pnpm build`, `pnpm typecheck`, Biome dla zmienionych źródeł oraz `pnpm test`. Vitest zaliczył 764 testy i pominął dwa.
- Wykonano 28 zrzutów dla 12 tras, planu i przewiniętego widoku Sygnałów. Dwa rozmiary Chromium to 1440 × 900 i 390 × 844. Nagranie z lokalnej aplikacji powstało z użyciem kontrolowanego zegara i atrapy danych, nie służy do pomiaru FPS.
- Testy w `e2e/kino-telefon.spec.ts` mierzą teraz faktycznie widoczne panoramy i odległość tytułu od sali, także po zmianie wysokości nawigacji. Wcześniejsza wersja mierzyła jasność i położenie niewidocznego już pasma tła.

### Wyniki lokalne Studio

- Dwa przebiegi Chromium na macOS objęły 73 i 27 testów. Przeszły wszystkie, m.in. weryfikacja dotyku, szerokości strony, danych, powtórki animacji i ograniczenia ruchu. Test zasobów zmierzył 577 839 B JavaScriptu po dekompresji na Rynku przy limicie 580 000 B.
- W kontenerze Playwright z logowaniem testowym przeszło 27 testów, w tym 12 porównań wizualnych, TOTP, obsługa administratora i zadania wykonywane klawiaturą.
- Po zgłoszeniach G12p2 link do Rynku w ścieżce nawigacyjnej aktywa ma co najmniej 44 px wysokości. Etykiety pól tekstowych oraz wpisywana treść w czacie i generatorze mają wspólny kolor i rodzinę pisma. Ponownie wykonano oba zrzuty aktywa.
- Weryfikacja dotyczy danych testowych i rozmiarów okna w Chromium. Nie potwierdza wydajności na konkretnym fizycznym telefonie ani kompletności wszystkich wariantów odpowiedzi serwera.

### Wcześniejsze przebiegi i ograniczenia

- Na macOS 113 z 115 wybranych testów Chromium przeszło w lokalnym podglądzie. Dwie ścieżki wymagające zalogowania zatrzymały się na logowaniu, które podgląd ma wyłączone. Obie przeszły w kontenerze z atrapą logowania. Obejmują test strategii, odpowiedź czatu, generator, sekcje konta i podpowiedzi wyszukiwarki.
- Na Linuksie przeszło 29 testów, w tym porównanie 12 wzorców po integracji. W osobnym przebiegu potwierdzono reakcję myszy, obsługę dotyku i układ trzech kart Rynku. Scenariusz TOTP pod obciążeniem przekroczył minutę, powtórzony po zakończeniu równoległych testów przeszedł w 47,3 s.
- W mobilnej symulacji Lighthouse dla Laboratorium pomiary wydajności przed odroczeniem inicjalizacji WebGL wyniosły 69, 74 i 76/100. W próbie z odroczonym uruchomieniem na procesorze Laboratorium osiągnęło 94, a Trafność modeli 82/100. Próg CI wynosi 90. Dostępność, dobre praktyki i SEO uzyskały po 100/100. Bieżące kontrole są przy [PR #494](https://github.com/MiloszPiekarski/crypto_inteligence_app/pull/494/checks).
- Testy `e2e/orbita.spec.ts` obejmują reakcję kursora, geometrię kadru i układ podsumowania rynku na komputerze. Wariant bez akceleracji i ręczne włączenie przy ograniczeniu ruchu sprawdza `e2e/kino-bez-webgl.spec.ts`. Test Z1 porównuje tekst każdej z trzech kart z danymi tabeli. Dotyk i ograniczenie ruchu sprawdza `e2e/kino-telefon.spec.ts`.
- Do odtworzenia testów służą pliki `e2e/biuro.spec.ts`, `e2e/kino-telefon.spec.ts` i `e2e/wizualne.spec.ts`. Wzorce Chromium są przeznaczone dla Linuksa.

### Poprawka po integracji #501

- W Laboratorium przy przewijaniu do przycisku uruchamiającego test przeglądarka zostawia dodatkowe miejsce nad przyciskiem. Na Linuksie stały pasek nawigacji potrafił zakryć większość pola „EMA szybka” po pojawieniu się wyniku. Kontrola axe nadal obejmuje pole i oba stany błędów.
- W teście przejścia zastosowano warunek z #502. Gdy odpowiedź dotrze podczas odlotu, przylot zaczyna się w tej samej klatce. Scenariusz z wolnym API dodatkowo wymaga osobnej klatki oczekiwania. Limit czasu animacji pozostaje bez zmian.
