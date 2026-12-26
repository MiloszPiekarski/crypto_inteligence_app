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
| `mozg/`                                                  | zrzuty ekranu biurka Mózgu AI (E21b, dane z atrapy), robi je `apps/web/e2e/zrzuty-biurka.spec.ts`          |
| `eksport/`                                               | eksport z Figma Free (lo-fi i hi-fi PNG, design system PDF), od PR makiet                                  |
| `narzedzia/referencje_kolorow.py`                        | generator wartości referencyjnych kolorów (colour-science, colorspacious) dla testów                       |
| `narzedzia/figma-wtyczka/`                               | wtyczka deweloperska Figmy, która zbudowała plik „GoatCash GUI” i eksport (opis niżej)                     |
| `../../../apps/web/design/tokens.json`                   | tokeny design systemu (jedno źródło dla Figmy i `apps/web`)                                                |

## Decyzje projektowe (materiał do rozdziału pracy)

Zebrane decyzje E12a z uzasadnieniem i odrzuconą alternatywą (wzór: `docs/praca/api.md`,
D1–D5). Szczegóły w plikach podanych w kolumnie „Źródło”.

| #   | Decyzja                                                                                            | Uzasadnienie                                                                                                                              | Alternatywa odrzucona                                                                     | Źródło                                                   |
| --- | -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| G1  | Makiety w Figma Free                                                                               | koszt 0, wystarcza do makiet niskiej i wysokiej wierności i eksportu                                                                      | prototyp w Lovable (ok. 25 USD/mies., klikalny prototyp i 5 sesji przechodzą do produktu) | ADR-0008, roadmapa E12                                   |
| G2  | Dwie persony: początkujący i średniozaawansowany                                                   | odpowiadają zakresowi pracy (wsparcie analizy, forma informacyjna)                                                                        | persona quant (surowe dowody, eksport, API): produkt                                      | [persony.md](persony.md)                                 |
| G3  | Cztery widoki: Przegląd rynku, Strona aktywa, Laboratorium, Metody i wiarygodność                  | każde zadanie kluczowe Z1–Z4 ma widok główny; Metody odpowiadają na „czy tym ocenom można ufać?”                                          | Pogoda rynkowa, Radar okazji, Alerty, Konto, Bot: produkt                                 | [zadania.md](zadania.md), [ekrany.md](ekrany.md)         |
| G4  | Desktop 1440 px, jeden motyw jasny, tylko polski                                                   | minimum ścieżki pracy; widoki działają od 1280 px                                                                                         | mobile, tryb ciemny, EN (`next-intl`), PWA: produkt                                       | roadmapa E12, [design-system.md](design-system.md)       |
| G5  | Wzrost `#1565C0` (niebieski), spadek `#BF360C` (pomarańczowy), zawsze ze znakiem ▲/▼ i +/−         | ΔE2000 52,4 / 57,3 / 64,9 po symulacji protanopii, deuteranopii, tritanopii (próg ≥ 20, F-39); kierunek nie tylko kolorem (WCAG SC 1.4.1) | zielony/czerwony: ΔE2000 8,7 przy protanopii (nierozróżnialne)                            | [design-system.md](design-system.md), F-39               |
| G6  | Poziom ryzyka słowem i pozycją na pasku, kolor jako dodatek                                        | poziom czytelny także bez rozróżniania kolorów; kolory ryzyka spełniają tylko kontrast                                                    | poziom samym kolorem                                                                      | [komponenty.md](komponenty.md)                           |
| G7  | Prawdopodobieństwo słowami i liczbą („Szansa wzrostu w 24 h: 58%”, „blisko rzutu monetą”)          | persona P1 nie zna `p_up`; liczba zostaje dla P2                                                                                          | surowe `p_up = 0.58`                                                                      | [architektura-informacji.md](architektura-informacji.md) |
| G8  | Brak danych to stan jawny, z osobnym projektem każdego stanu (pusty, ładowanie, brak danych, błąd) | wartość nieznana nie może wyglądać jak prawdziwa; nigdy wygasły dowód jako aktualny (G9p)                                                 | zero albo ostatnia znana wartość bez oznaczenia                                           | [ekrany.md](ekrany.md), roadmapa E12b                    |
| G9  | Stały baner „To nie jest porada inwestycyjna…” pod nagłówkiem każdego widoku, bez zamykania        | zakres pracy: system nie podejmuje decyzji inwestycyjnych; F-37, kryterium G12p (100% widoków)                                            | okno do zamknięcia albo tylko stopka                                                      | [komponenty.md](komponenty.md)                           |
| G10 | Stożek scenariuszy z pasmami q05–q95 i q25–q75 oraz medianą                                        | kontrakt `Evidence` v1 i `Assessment` (q05…q95)                                                                                           | q10/q50/q90 z roadmapy E8 (rozbieżność do decyzji w E8)                                   | [architektura-informacji.md](architektura-informacji.md) |
| G11 | Czcionka Inter, cyfry o stałej szerokości w tabelach i kaflach                                     | licencja SIL OFL 1.1, czytelne liczby i wyrównane kolumny                                                                                 | czcionki systemowe (inne na każdym systemie)                                              | [design-system.md](design-system.md)                     |
| G12 | Tokeny w formacie W3C Design Tokens w `apps/web/design/tokens.json`, jedno źródło Figmy i kodu     | reguły kontrastu i daltonizmu sprawdza automat (`gui-tokens`), E12b zrobi z nich zmienne CSS                                              | wartości tylko w Figmie (bez testu, rozjazd z kodem)                                      | [design-system.md](design-system.md)                     |
| G13 | Lo-fi jako SVG generowane kodem, hi-fi budowane w Figmie wtyczką deweloperską                      | odtwarzalne z repo, kolory tylko ze zmiennych, test aktualności SVG; decyzja właściciela 01.12.2026                                       | ręczne rysowanie i klikanie (ok. 10 h, pomyłki przy przepisywaniu kolorów)                | sekcja „Wykonanie makiet w Figmie” niżej                 |
| G14 | Dane w `apps/web` pobierane po stronie serwera Next.js (rekomendacja dla E12b)                     | CORS API wpuszcza tylko `https://app.goatcash.app`; bez zmiany konfiguracji bezpieczeństwa API                                            | dodatkowy origin w trybie deweloperskim (zmiana CORS, ponowny test G6p)                   | [architektura-informacji.md](architektura-informacji.md) |

## Jak powstaje projekt

1. Treści w repo (ten katalog, PR `claude/E12a-projekt-gui`): persony, zadania, architektura
   informacji, specyfikacja ekranów i komponentów, tokeny z testem kontrastu i daltonizmu,
   makiety niskiej wierności jako SVG.
2. Figma Free (według [figma.md](figma.md), wykonanie opisane niżej): import SVG, zmienne
   z tokenów, komponenty, makiety wysokiej wierności ze stanami, eksport.
3. Eksport w repo (PR `claude/E12a-makiety`), sprawdzenie `make gui-mockups-check`.

## Wykonanie makiet w Figmie (01.12.2026) i odstępstwa od figma.md

Makiety wykonał asystent w aplikacji Figma (desktop) przez computer use, na prośbę
właściciela (zamiast kroków ręcznych właściciela z [figma.md](figma.md)). Wynik jest
taki, jak opisuje instrukcja: plik „GoatCash GUI” w zespole Starter, strony `Design
system`, `Lo-fi`, `Hi-fi`; kolekcja zmiennych „GoatCash” (jeden tryb, 22 zmienne zgodne
z tabelą w `figma.md`); 7 stylów tekstu Inter 150%; ramka `design-system` z paletą,
typografią, siatką i 19 komponentami z wariantami (nazwy z `komponenty.md`); 4 ramki
`lofi/…` i 13 ramek `hifi/…` po 1440 px z siatką 12 kolumn. Odstępstwa 1, 2, 4 i 5
(w audycie a–d) zatwierdził właściciel 01.12.2026 jako decyzje:

1. **Budowa przez wtyczkę deweloperską zamiast klikania.** Zmienne, style, import SVG,
   komponenty i ramki hi-fi tworzy wtyczka [`narzedzia/figma-wtyczka/`](narzedzia/figma-wtyczka/)
   (API wtyczek Figmy, polecenia odpowiadające krokom 1–6). Powód: setki elementów
   z dokładnymi wartościami (kolory wyłącznie przez zmienne, teksty wyłącznie stylami)
   są pewniejsze w kodzie niż w klikaniu; kod jest w repo, więc plik da się odtworzyć.
   Wtyczkę zaimportował właściciel (Plugins → Development → Import plugin from manifest),
   bo systemowe okno wyboru pliku nie jest widoczne dla computer use.
2. **Import lo-fi przez `figma.createNodeFromSvg` zamiast przeciągania z Findera.** Wynik:
   ramka 1440 px z treścią SVG; teksty SVG zostają edytowalnym tekstem (punkt 4 kroku 3,
   wcześniej NIESPRAWDZONE: sprawdzone, 41–78 tekstów na makietę).
3. **Cyfry o stałej szerokości** (krok 2.4) włączone ręcznie w panelu Type details stylów
   `Tabela`, `Etykieta`, `Nagłówek` i `Podtytuł` (tabele i kafle, `design-system.md`); API
   wtyczek nie pozwala ich ustawić. Sprawdzone wtyczką (`openTypeFeatures.TNUM`).
4. **Eksport przez `exportAsync` zamiast okna `Shift ⌘ E`.** Ten sam eksporter Figmy (PNG
   skala 1x, PDF), pliki zapisał lokalny serwer `server.py`, bo okno wyboru katalogu nie
   jest widoczne dla computer use. Serwer (po audycie): tylko `127.0.0.1`, tylko 18 ścieżek
   z `widoki.yaml`, tylko `Origin: null` (iframe wtyczki), limit 20 MB; testy
   `scripts/tests/test_figma_eksport_server.py`. Ustawienia eksportu ramek (krok 6.1) są
   w pliku.
5. **PDF design systemu skompresowany bezstratnie** (pikepdf: kompresja strumieni
   i strumienie obiektów), 4,8 → 3,6 MB. Figma zapisuje tekst w PDF jako krzywe (ramka
   1440 × 11 939 px), więc mniej się nie da. Wyjątek w `check-added-large-files`
   (`.pre-commit-config.yaml`) tylko dla tego pliku: decyzja właściciela 01.12.2026.
6. **Krok 8 (wgranie przez GitHub w przeglądarce)** zastąpiony commitem asystenta na gałęzi
   `claude/E12a-makiety`.

**Decyzje właściciela (01.12.2026, po audycie E12a):** (a) budowa wtyczką przez computer
use zamiast klikania, (b) eksport przez `exportAsync` i lokalny serwer zamiast okna
`Shift ⌘ E`, (c) bezstratna kompresja PDF (pikepdf), (d) wyjątek w
`check-added-large-files` tylko dla `design-system.pdf`. Poprawki z audytu (lo-fi
z twardymi spacjami, kolory w kaflach, liczniki w przeglądzie, etykieta luki, serwer):
`docs/gates/G12p.md`, sekcja „Audyt zamknięcia E12a”.

Sprawdzenie w pliku (polecenie „Sprawdź” wtyczki, 01.12.2026): 3 strony; 22/22 zmienne
zgodne z tokenami; 19 komponentów; 18 ramek po 1440 px z ustawieniem eksportu; 0 kolorów
bez zmiennej i 0 tekstów bez stylu na stronach `Design system` i `Hi-fi`; baner porady na
17/17 ramkach lo-fi i hi-fi; 0 słów decyzyjnych („kup i trzymaj” to nazwa strategii
z `ekrany.md`). Eksport: 18 plików, `sips`: `17 pixelWidth: 1440`.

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

Link (tylko do podglądu): <https://www.figma.com/design/lorLyyNtvnq9MW2aEi3Hcd/GoatCash-GUI>
