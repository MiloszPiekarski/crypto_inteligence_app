# Biuro 3D i prezentacja wyników

Zmiana E12h rozwija [Studio](codex-orbita.md). Testy i zrzuty poniżej korzystają z lokalnej atrapy API. Liczby na ekranach biura i ruch robotów ilustrują pracę. Rzeczywiste dane aplikacja pokazuje w podsumowaniach i wykresach pod sceną.

![Rynek na komputerze](../../praca/gui/codex-biuro-3d/rynek-1440.jpg)

## Jak obejrzeć

W zakładce Rynek włącz animacje i przesuwaj wskaźnik nad pokojem. Zmieniają się obrót kamery, wysokość obserwacji i położenie światła. Na telefonie przeciągnij palcem w poziomie. Pionowe przewijanie pozostaje dostępne. Kliknięcie otwiera plan z dwunastoma miejscami. Escape przywraca fokus, a „Do treści” przenosi do nagłówka. Widok działu zajmuje górny pas strony. Po zmianie działu kamera zbliża się do pojedynczego stanowiska.

[Plan biura](../../praca/gui/codex-biuro-3d/plan-1440.jpg) · [Plan na telefonie](../../praca/gui/codex-biuro-3d/plan-390.jpg) · [Rynek na telefonie](../../praca/gui/codex-biuro-3d/rynek-390.jpg)

## Zakres sprawdzenia

Każdy wiersz obejmuje otwarcie ekranu z testową odpowiedzią API, szerokość dokumentu, obecność płótna i zrzut w Chromium. Dodatkowy test przechodzi cały plan przy 390, 768 i 1440 px. Kolumna zmian obejmuje także zachowane rozwiązania ze Studio. Te pomiary nie obejmują wszystkich kombinacji stanów konta ani fizycznych urządzeń.

| Widok         | Co widać                                                            | 1440 × 900 | 390 × 844 |
| ------------- | ------------------------------------------------------------------- | ---------- | --------- |
| Start         | Orbita, centrala w planie i osobny pasek pewności carry             | OK         | OK        |
| Rynek         | Liczby wzrostów i spadków, ryzyko, zmiana BTC dla aktualnych danych | OK         | OK        |
| Sygnały       | Parametry kontraktu, ryzyko, objaśnienia i wynik testów             | OK         | OK        |
| Aktywo BTC    | Ceny, termin, udział procentowy, kroki, narracje i trafność agentów | OK         | OK        |
| Laboratorium  | Pokój, formularz i rozdzielone wnioski w wynikach                   | OK         | OK        |
| Trafność      | Pokój, miara, objaśnienia i opis wyniku Briera                      | OK         | OK        |
| Mózg AI       | Pokój, stan systemu, oddzielone wnioski i opis                      | OK         | OK        |
| Zapytaj rynek | Pokój i podział odpowiedzi na zdania                                | OK         | OK        |
| Skaner        | Pokój, grupy portfeli, fakty i flagi                                | OK         | OK        |
| Alerty        | Pokój i istniejące reguły alertów                                   | OK         | OK        |
| Konto         | Pokój i dotychczasowe formularze                                    | OK         | OK        |
| Prywatność    | Pokój, lista danych, podstawy przetwarzania i opis AI               | OK         | OK        |

[Zestawienie na komputerze](../../praca/gui/codex-biuro-3d/widoki-1440.jpg) · [Zestawienie na telefonie](../../praca/gui/codex-biuro-3d/widoki-390.jpg)

## Czytanie wyników

Plan aktywa wyróżnia strefę wejścia, stop, cel i czas. Pierścień używa tej samej wartości co procent obok. Wynik modelu i trafność po rozliczeniu pozostają rozdzielone. Karta kontraktu pokazuje ryzyko od razu. Szczegóły obliczeń są w natywnym rozwinięciu. Komponent Zdania rozdziela tekst wizualnie, wyróżnia procenty i zachowuje tekst źródłowy. Test sprawdza też znaki, spacje, nowe linie i tekst przypominający HTML.

[Plan aktywa](../../praca/gui/codex-biuro-3d/wynaktywa-1440.jpg) · [Plan na telefonie](../../praca/gui/codex-biuro-3d/wynaktywa-390.jpg) · [Kontrakt](../../praca/gui/codex-biuro-3d/wynsygnaly-1440.jpg) · [Kontrakt na telefonie](../../praca/gui/codex-biuro-3d/wynsygnaly-390.jpg)

## Renderowanie i testy

W apps/web/lib/kino plik siatka.ts definiuje geometrię, parkiet.ts zawiera shadery, wnetrza.ts zarządza buforami WebGL2, kamera.ts przenosi jedno płótno między pokojem i planem. Komponenty Pokoj i Plan nie ustawiają już fotografii wnętrz. Ekrany, światło, hologram oraz części ciała agentów animuje GPU. Bez WebGL lub przy wykryciu renderera programowego moduł rzut.ts rysuje uproszczony rzut siatki na Canvas 2D, bez cząsteczek i pełnego oświetlenia. Przy renderowaniu programowym ruch po interakcji jest ograniczony do 10 klatek na sekundę przez 3,2 s. Na małym ekranie i w planie limit zwykłego renderowania wynosi około 30 klatek na sekundę. Po trzech wolnych klatkach scena ogranicza odświeżanie, a po 120 płynnych klatkach zegara wraca do pełnego ruchu. W trakcie odlotu i oczekiwania na odpowiedź API biuro nie konkuruje z przejściem. Rysowanie ustaje poza widokiem. Ograniczenie ruchu zatrzymuje kamerę i animacje.

Lokalnie przeszło 857 testów jednostkowych, dwa pominięto. Test budżetu zmierzył 597 582 B przy limicie 597 855 B. Przy kolejnych zmianach należy ponowić pomiar. Testy wizualne na Linuksie używają wariantu bez WebGL i ograniczonego ruchu. Różowe prostokąty maskują zmienne dane. Powyższe zrzuty powstały z WebGL2 na Apple M1 Pro. Po integracji jasnego motywu z #616 generator scripts/motyw-jasny.mjs przelicza też kolory nowych kart. Pas biura pozostaje ciemny w obu motywach.

Polecenia z katalogu apps/web po instalacji zależności repozytorium

```sh
pnpm test --maxWorkers=3
pnpm build
pnpm exec playwright test biuro.spec.ts kino-telefon.spec.ts kino-zasoby.spec.ts
pnpm exec playwright test wizualne.spec.ts jezyk.spec.ts kino-bez-webgl.spec.ts
```
