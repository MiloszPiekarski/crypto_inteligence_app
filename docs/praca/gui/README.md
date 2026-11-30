# Projekt graficznego interfejsu użytkownika (E12a, część bramki G12p)

Materiał do rozdziału 12 pracy („Projekt graficznego interfejsu użytkownika”). Zakres:
roadmapa E12, podsekcja „Ścieżka pracy inżynierskiej”, E12a; wymaganie F-38
(`docs/wymagania.yaml`): 4 zadania kluczowe z makietami w Figma Free i 100% widoków ścieżki
pracy z makietą i projektem stanów braku danych.

## Pliki

| Plik                                                     | Zawartość                                                                                                  |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| [persony.md](persony.md)                                 | persony P1 (początkujący) i P2 (średniozaawansowany)                                                       |
| [zadania.md](zadania.md)                                 | 4 zadania kluczowe Z1–Z4: scenariusz, ścieżka, dane, kryterium sukcesu                                     |
| [architektura-informacji.md](architektura-informacji.md) | mapa widoków, nawigacja, zasady prezentacji, element → endpoint → etap, uwagi dla E8 i E12b                |
| [ekrany.md](ekrany.md)                                   | specyfikacja 4 widoków i ich stanów (dane, ładowanie, brak danych, pusty)                                  |
| [komponenty.md](komponenty.md)                           | 19 komponentów: anatomia, dane, warianty, dostępność                                                       |
| [design-system.md](design-system.md)                     | kolory (kontrast, daltonizm), typografia, siatka, odstępy, format liczb                                    |
| [figma.md](figma.md)                                     | instrukcja dla właściciela: Figma Free krok po kroku (limity planu, zmienne, komponenty, eksport, wgranie) |
| [widoki.yaml](widoki.yaml)                               | manifest: persony, zadania, widoki ze stanami, komponenty (czyta `scripts/check_gui.py`)                   |
| `lofi/<widok>.svg`                                       | makiety niskiej wierności, generowane przez `scripts/gui_wireframes.py`, import do Figmy                   |
| `eksport/`                                               | eksport z Figma Free (lo-fi i hi-fi PNG, design system PDF), od PR makiet                                  |
| `narzedzia/referencje_kolorow.py`                        | generator wartości referencyjnych kolorów (colour-science, colorspacious) dla testów                       |
| `../../../apps/web/design/tokens.json`                   | tokeny design systemu (jedno źródło dla Figmy i `apps/web`)                                                |

## Jak powstaje projekt

1. Treści w repo (ten katalog, PR `claude/E12a-projekt-gui`): persony, zadania, architektura
   informacji, specyfikacja ekranów i komponentów, tokeny z testem kontrastu i daltonizmu,
   makiety niskiej wierności jako SVG.
2. Figma Free (właściciel, według instrukcji krok po kroku): import SVG, zmienne z tokenów,
   komponenty, makiety wysokiej wierności ze stanami, eksport.
3. Eksport wgrany do repo (PR `claude/E12a-makiety`), sprawdzenie `make gui-mockups-check`.

## Eksport z Figmy: dokładne ścieżki

Katalog: `docs/praca/gui/eksport/`. PNG w skali 1x (ramka 1440 px; 2x też przechodzi),
nazwy małymi literami, bez polskich znaków:

```text
docs/praca/gui/eksport/design-system.pdf
docs/praca/gui/eksport/lofi/przeglad.png
docs/praca/gui/eksport/lofi/aktywo.png
docs/praca/gui/eksport/lofi/laboratorium.png
docs/praca/gui/eksport/lofi/metody.png
docs/praca/gui/eksport/hifi/przeglad-dane.png
docs/praca/gui/eksport/hifi/przeglad-ladowanie.png
docs/praca/gui/eksport/hifi/przeglad-brak-danych.png
docs/praca/gui/eksport/hifi/aktywo-dane.png
docs/praca/gui/eksport/hifi/aktywo-ladowanie.png
docs/praca/gui/eksport/hifi/aktywo-brak-danych.png
docs/praca/gui/eksport/hifi/laboratorium-pusty.png
docs/praca/gui/eksport/hifi/laboratorium-dane.png
docs/praca/gui/eksport/hifi/laboratorium-ladowanie.png
docs/praca/gui/eksport/hifi/laboratorium-brak-danych.png
docs/praca/gui/eksport/hifi/metody-dane.png
docs/praca/gui/eksport/hifi/metody-ladowanie.png
docs/praca/gui/eksport/hifi/metody-brak-danych.png
```

Lista wynika z `widoki.yaml` (stany każdego widoku); `scripts/check_gui.py --eksport` sprawdza
każdy plik (prawdziwy PNG o szerokości ≥ 1440 px, PDF) i link do pliku w Figmie poniżej.

## Plik w Figmie

Link (tylko do podglądu) dopisujemy w PR makiet.
