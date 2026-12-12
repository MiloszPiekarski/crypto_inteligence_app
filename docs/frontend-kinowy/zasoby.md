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

**Fala 4 (12.12.2026, uwaga właściciela: tła „rozmazane, niewyraźne … to, co jest na Przeglądzie
rynku lub na stronie aktywa, jest zajebiste i wyraźne”):** dawne motywy miały 1600 px, mocną
poświatę (rozmycie 7 i 24 px) i przygaszenie `brightness(0.72)`, więc przy powiększeniu na
dużym ekranie wychodziły miękkie. Teraz skrypt rysuje ostre powierzchnie z linii w perspektywie
(jak grań: rzędy linii od horyzontu do widza, każdy rząd z czarnym wypełnieniem pod sobą, więc
bliższe zasłaniają dalsze; jasność z grzbietów i mgły w głębi; tylko lekka poświata 4 px), jako
jeden pas 2200 × 825 na miejsce (bez osobnego kadru `-pion`). Scena kładzie pas tuż pod
nagłówkiem i ustawia tytuł zakładki pod jego jasną częścią (`PASY` w `Scena.tsx`,
`ulozPas` w `lib/kino/tlo.ts`), więc motyw nie jest ucięty górą na telefonie ani na komputerze;
na telefonie pas jest 2,3 raza szerszy od ekranu (widać jego środek, większy).

| Plik w `apps/web/public/kino/` | Zakładka        | Motyw (pas 2200 × 825)                            |
| ------------------------------ | --------------- | ------------------------------------------------- |
| `start.webp`                   | Strona główna   | Jedwab: łagodna fala z linii, grzbiety jaśniejsze |
| `laboratorium.webp`            | Laboratorium    | Nurty: powierzchnia płynąca wzdłuż kadru          |
| `stacja.webp`                  | Trafność modeli | Pomiary: łagodna powierzchnia z siatką i punktami |
| `rozmowa.webp`                 | Zapytaj rynek   | Kręgi: fala rozchodząca się od środka kadru       |
| `konto.webp`                   | Konto           | Toń: spokojna powierzchnia pod gwiazdami          |

Panorama (grań Przeglądu rynku), intro i obserwatorium bez zmian (tabela wyżej). Wszystkie
obrazy w `public/kino` razem 861746 B (ok. 0.82 MiB; budżet 1 MiB,
`e2e/kino-zasoby.spec.ts`, bez zmiany progu). Położenie pasa i tytułu sprawdza
`e2e/kino-telefon.spec.ts` (telefon 390 px i komputer 1440 px, każda zakładka z pasem:
górny wiersz motywu pod nagłówkiem, tytuł pod jasnym pasmem, bez pustego pasa).
