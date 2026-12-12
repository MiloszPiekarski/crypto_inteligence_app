# Zasoby graficzne frontendu „Grań”

Każdy obraz i film z Higgsfield ma tu wpis: plik w repo, model, identyfikator zadania, koszt
i opis kadru (prompt). Generacja tylko po zgodzie właściciela z liczbą assetów i kosztem.

## Etap A: fotografie sceny (06.12.2026, zgoda właściciela „tak etap a”; zastąpione 07.12.2026)

Zgoda dotyczyła 6 obrazów za 12 kredytów. Konto miało darmowe generacje próbne
(`unlim`, ważne do 09.12.2026), więc obrazy poszły z tej puli: **0 kredytów** (saldo przed
i po: 160). Zamówiony był Nano Banana Pro 2K; serwer wykonał je modelem **Nano Banana 2**
(zatwierdzony wariant), w 2K (2752×1536 i 1536×2752). Konwersja do webp: `sharp` 0.35.5
(z zależności Next), jakość 80; w `intro.webp` przycięte czarne pasy (góra 28 px, dół 28 px).

| Plik w `apps/web/public/kino/` | Widok                              | Proporcje | Zadanie Higgsfield                     |
| ------------------------------ | ---------------------------------- | --------- | -------------------------------------- |
| `intro.webp`                   | Intro: nad morzem chmur            | 16:9      | `5613d3d8-c7e2-47f9-a506-06980d2ad225` |
| `panorama.webp`                | Panorama grani, stacja na szczycie | 16:9      | `aa5d8338-7846-4748-b0dc-fbf13a56ca31` |
| `obserwatorium.webp`           | Taras obserwatorium                | 16:9      | `aec7f208-b2f0-47b9-8207-a98830137aa9` |
| `intro-pion.webp`              | Intro, telefon                     | 9:16      | `9f170179-08f9-4de9-9949-b78fbe92183f` |
| `panorama-pion.webp`           | Panorama, telefon                  | 9:16      | `0cd3b25a-0c42-4a87-a6d2-7683d2a081a0` |
| `obserwatorium-pion.webp`      | Obserwatorium, telefon             | 9:16      | `d5d68178-6d26-4957-a968-75116f6a5c35` |

Punkty orientacyjne odczytane z kadrów (ułamki szerokości i wysokości), używane do ustawienia
stacji i nurtów danych: `PLYTY_PANORAMY` w `apps/web/components/kino/Kino.tsx`
(poziom: stacja 0,497 × 0,329; pion: 0,498 × 0,291).

Wspólne założenia promptów: fotorealizm, noc albo niebieska godzina, paleta granat, łupek,
grafit i srebrny śnieg; jedyny ciepły akcent to małe światło (okno stacji, lampa
obserwatorium, pas zachodu); dolna część kadru ciemna i spokojna pod treść; bez tekstu,
ludzi, logo i dróg. Pełne prompty są zapisane przy zadaniach w Higgsfield.

## Próba kierunku „Grań z danych” (07.12.2026, zgoda właściciela „Yes, all 4”)

Po odrzuceniu fotografii gór (wizja, „Zmiana 07.12.2026”): 4 próbne kadry Panoramy, każdy
w innym ujęciu grani z danych, do wyboru kierunku. Model GPT Image 2.6, 2K, jakość high
(2688×1520). Darmowa pula próbna odrzuciła tę konfigurację (mimo wyceny 0), więc kadry poszły
z kredytów w granicy zgody: **8 kredytów** (saldo 160 → 152). Pliki nie są w repo (próba).

| Wariant | Ujęcie                                                                  | Zadanie Higgsfield                     |
| ------- | ----------------------------------------------------------------------- | -------------------------------------- |
| 1       | Rzeźba z przydymionego szkła z warstwicami, odbicie na czarnej posadzce | `1fb33ace-320a-4d0a-8f09-1454960a5b57` |
| 2       | Grań z samych świecących warstwic w czerni                              | `7e58b7f7-e694-4990-ba4a-28188c88d289` |
| 3       | Szklane plastry o wysokościach jak świece                               | `cec9eae2-871e-4062-9001-658d4b907a4f` |
| 4       | Matowa czarna grań, linia światła na grzbiecie, kaustyka na posadzce    | `51946bf3-7dc8-4a87-aa5b-c812a90e5996` |

## Tła „Grań z danych” (07.12.2026, wybór wariantu 2 i zgoda „Tak, generuj 5”)

Zastępują fotografie gór z etapu A (te są tylko w historii gita). Panorama na komputerze to
sam wariant 2 z próby; pozostałe 5 kadrów wygenerowane z wariantem 2 jako obrazem wzorcowym
(spójne linie, kolor i światło). GPT Image 2.6, 2K, jakość high (2688×1520 i 1520×2688), za
kredyty: **10 kredytów** (saldo 152 → 142). Konwersja: `sharp` 0.35.5, webp jakość 82.

| Plik w `apps/web/public/kino/` | Widok                                     | Proporcje | Zadanie Higgsfield                                 |
| ------------------------------ | ----------------------------------------- | --------- | -------------------------------------------------- |
| `intro.webp`                   | Intro: czerń, nisko przygaszona grań      | 16:9      | `fddab018-7bee-4190-96bd-b1ba4432f4c9`             |
| `panorama.webp`                | Panorama: grań z warstwic, złoty szczyt   | 16:9      | `7e58b7f7-e694-4990-ba4a-28188c88d289` (wariant 2) |
| `obserwatorium.webp`           | Obserwatorium: zbocze z warstwic z prawej | 16:9      | `037cf743-eee5-46cc-b7d1-d9d267fde37b`             |
| `intro-pion.webp`              | Intro, telefon                            | 9:16      | `240141d2-1f8e-4f4e-9b2f-d3ff3c160a52`             |
| `panorama-pion.webp`           | Panorama, telefon                         | 9:16      | `06dc7931-d539-4922-826c-6e7a0ee23773`             |
| `obserwatorium-pion.webp`      | Obserwatorium, telefon                    | 9:16      | `98dec4fd-7f8c-48b8-b1af-3824b945223a`             |

Punkty z kadrów (`PLYTY_PANORAMY` w `Kino.tsx`): szczyt 0,497 × 0,135 (poziom) i
0,499 × 0,333 (pion); kadr Panoramy zsunięty w dół o 0,2 (poziom) i 0,08 (pion) wysokości
warstwy, żeby szczyt był pod nagłówkiem (góra kadru jest czarna, bez szwu).

Łączny koszt Higgsfield do 07.12.2026: 18 kredytów (saldo 160 → 142).

## Tła zakładek bez gór (11.12.2026, trzecia fala; decyzja P13 w `roadmapa.md`)

Właściciel odrzucił pasma gór na pozostałych zakładkach („podłużne pasma gór … odpuść se
góry, zrób coś innego w tym klimacie”) i chciał, żeby strona główna nie powtarzała kadru
Przeglądu rynku. Higgsfield nie jest doładowywany („masz sam zrobić”), więc obrazy rysuje
skrypt w repo: `apps/web/scripts/tla.mjs` (płótno 2D w Chromium przez Playwright, ziarno
na miejsce, ten sam obraz przy każdym uruchomieniu, poświata z dwóch rozmytych kopii, webp
jakość 0,55), bez kosztu. Uruchomienie z katalogu `apps/web`:
`CHROMIUM=<ścieżka do Chromium> node scripts/tla.mjs` (bez zmiennej: przeglądarka Playwright).

| Plik w `apps/web/public/kino/` (poziom i `-pion`) | Zakładka        | Motyw                                   |
| ------------------------------------------------- | --------------- | --------------------------------------- |
| `start.webp`                                      | Strona główna   | Wstęga z 64 równoległych nici, skręcona |
| `laboratorium.webp`                               | Laboratorium    | Nurty: linie prądu w polu szumu         |
| `stacja.webp`                                     | Trafność modeli | Konstelacja: punkty połączone w zasięgu |
| `rozmowa.webp`                                    | Zapytaj rynek   | Fala głosu: sinusoidy pod obwiednią     |
| `konto.webp`                                      | Konto           | Gwiazdy nad miękkim horyzontem          |

Panorama (grań Przeglądu rynku), intro i obserwatorium bez zmian (tabela wyżej). Motyw leży
w pasie ok. 1/3 wysokości kadru (widok „z oddali”); na stronie głównej dolna krawędź wstęgi
(`PLYTY_STARTU` w `Scena.tsx`: 0,417 poziom, 0,376 pion) wyznacza odstęp tytułu na telefonie.
Wszystkie obrazy w `public/kino` razem ok. 0,72 MB (budżet 1 MB, `e2e/kino-zasoby.spec.ts`).
