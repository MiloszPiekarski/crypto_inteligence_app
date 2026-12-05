# Makiety w Figma Free: instrukcja krok po kroku (E12a, PR 2)

> **Wykonanie 01.12.2026:** makiety wykonał asystent w aplikacji Figma przez computer use,
> wtyczką deweloperską z `narzedzia/figma-wtyczka/`; odstępstwa od kroków poniżej opisuje
> [README.md](README.md), sekcja „Wykonanie makiet w Figmie”. Instrukcja zostaje jako opis
> ręcznej drogi (np. przy zmianach w produkcie).

Instrukcja dla właściciela. Asystent przygotował treści (`ekrany.md`,
`komponenty.md`, `design-system.md`), tokeny (`apps/web/design/tokens.json`) i makiety
niskiej wierności (`lofi/*.svg`). Wynik: jeden plik w Figmie, 18 plików eksportu
w `docs/praca/gui/eksport/` (lista w [README.md](README.md)), link do pliku. Sprawdza to
`make gui-mockups-check` (bramka G12p).

Szacowany czas: design system 2–3 h, lo-fi 30 min, hi-fi 6–8 h, eksport i wgranie 30 min.
Każdy etap kończy się punktem **STOP**: wklej w rozmowie zrzut ekranu (albo napisz, co
widzisz), asystent sprawdza, zanim pójdziesz dalej.

## Co pozwala plan Starter (Figma Free), sprawdzone 30.11.2026

Źródła: [Starter plan overview](https://help.figma.com/hc/en-us/articles/13838684089751),
[Compare Figma plans](https://help.figma.com/hc/en-us/articles/360040328273),
[Create and manage pages](https://help.figma.com/hc/en-us/articles/360038511293),
[Create and manage variables](https://help.figma.com/hc/en-us/articles/15145852043927),
[Export static designs](https://help.figma.com/hc/en-us/articles/360040028114),
[Export formats](https://help.figma.com/hc/en-us/articles/13402894554519),
[Add images](https://help.figma.com/hc/en-us/articles/360040028034),
[Share files](https://help.figma.com/hc/en-us/articles/360040531773).

| Ograniczenie Starter                                            | Co z tego wynika dla nas                                                         |
| --------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| 3 pliki Figma Design w zespole (1 folder), szkice bez limitu    | jeden plik „GoatCash GUI”                                                        |
| maks. **3 strony** na plik zespołu                              | strony: `Design system`, `Lo-fi`, `Hi-fi` (dokładnie 3)                          |
| zmienne: wszystkie plany; wiele trybów tylko w planach płatnych | jedna kolekcja „GoatCash”, jeden tryb (jeden motyw jasny, jak w tokenach)        |
| komponenty i warianty: wszystkie plany; biblioteki zespołu: nie | komponenty lokalne w tym samym pliku (wystarczą)                                 |
| historia wersji 30 dni                                          | ostateczny stan trafia do repo (eksport), więc historia nie jest potrzebna       |
| eksport PNG (skala 1x, 2x…) i PDF (tylko 1x), eksport zbiorczy  | ramki z ustawieniem eksportu, potem `Shift ⌘ E`                                  |
| nazwa warstwy z „/” tworzy podkatalogi przy eksporcie           | ramki nazwane `lofi/…`, `hifi/…` trafiają od razu do właściwych katalogów        |
| SVG po imporcie staje się edytowalną warstwą wektorową          | lo-fi importujemy z repo; czy teksty SVG zostają tekstem: NIESPRAWDZONE (krok 3) |
| udostępnianie linkiem „Anyone … can view”                       | link do podglądu w README (wymaga go `gui-mockups-check`)                        |

## Krok 0: pliki z repo na komputerze

```bash
cd ~/Documents/Millosz/crypto_app
```

```bash
git fetch origin && git switch main && git pull --ff-only
```

Oczekiwany wynik: `main` aktualny, w nim `docs/praca/gui/lofi/` z 4 plikami SVG
(`aktywo.svg`, `laboratorium.svg`, `metody.svg`, `przeglad.svg`).

```bash
ls docs/praca/gui/lofi/
```

## Krok 1: plik i strony

1. W przeglądarce `figma.com` (albo aplikacja Figma), zaloguj się, w panelu po lewej
   wybierz swój zespół Starter → **+ Create** → **Design**.
2. Nazwa pliku (kliknij nazwę „Untitled” na górze): `GoatCash GUI`.
3. Lewy panel, sekcja **Pages**: zmień nazwę „Page 1” na `Design system`; kliknij **+**
   i dodaj `Lo-fi`, potem `Hi-fi`. Więcej stron plan nie pozwoli (i nie trzeba).

**STOP 1:** zrzut lewego panelu ze stronami.

## Krok 2: zmienne kolorów (jedna kolekcja, jeden tryb)

1. Strona `Design system`. Kliknij **Variables** w pasku nawigacji po lewej.
2. **+ Create collection** (jeśli nie ma), nazwa `GoatCash`.
3. Dla każdego wiersza tabeli: **+ Create variable** → **Color** → nazwa (pierwsza
   kolumna, bez znaków \`) → wartość (wklej hex z drugiej kolumny).

| Zmienna                   | Wartość   |
| ------------------------- | --------- |
| `tlo`                     | `#FFFFFF` |
| `powierzchnia`            | `#F5F6F8` |
| `obramowanie`             | `#D9DDE3` |
| `obramowanie-kontrolki`   | `#6B7280` |
| `tekst`                   | `#1B1F24` |
| `tekst-drugorzedny`       | `#4D5562` |
| `akcent`                  | `#1D4ED8` |
| `fokus`                   | `#1D4ED8` |
| `wzrost`                  | `#1565C0` |
| `spadek`                  | `#BF360C` |
| `neutralny`               | `#4D5562` |
| `ryzyko-niskie`           | `#2F6B4F` |
| `ryzyko-podwyzszone`      | `#8A5A00` |
| `ryzyko-wysokie`          | `#9B1C31` |
| `ostrzezenie-tlo`         | `#FFF4D6` |
| `ostrzezenie-tekst`       | `#6B4500` |
| `blad`                    | `#B42318` |
| `wykres-os`               | `#6B7280` |
| `stozek-pasmo`            | `#DCE8F6` |
| `stozek-pasmo-wewnetrzne` | `#B6D0EE` |
| `stozek-mediana`          | `#1565C0` |
| `kalibracja-idealna`      | `#6B7280` |

Tokeny ciemnej sceny dodane w E12b (`scena-tlo`, `scena-tekst`, `scena-tekst-drugorzedny`,
`scena-zloto`, `scena-wzrost`, `scena-spadek`, `scena-linia`) powstały w kodzie, po makietach:
**nie ma ich w pliku Figma** i nie trzeba ich tam dodawać (decyzja asystenta, zgoda ogólna
właściciela 04.12.2026; karta E12 w roadmapie). Ich kontrasty sprawdza `make gui-tokens-check`.

Tabela jest sprawdzana testem (`scripts/check_gui.py`): każda zmienna ma tu tę samą nazwę
i wartość co w `apps/web/design/tokens.json`.

4. Style tekstu (prawy panel → **Text styles** → **+**), czcionka **Inter**:
   `Tytuł` 32/600, `Nagłówek` 24/600, `Podtytuł` 20/600, `Tekst` 16/400, `Tabela` 14/400,
   `Etykieta` 14/500, `Podpis` 12/400 (rozmiar px / waga). Interlinia 150%.
   W tabelach i liczbach: w panelu **Type details** włącz cyfry o stałej szerokości
   (tabular figures).

**STOP 2:** zrzut okna zmiennych (cała lista) i listy stylów tekstu.

## Krok 3: makiety niskiej wierności (strona `Lo-fi`)

1. Przejdź na stronę `Lo-fi`. Z Findera przeciągnij na płótno 4 pliki z
   `docs/praca/gui/lofi/`. Każdy ląduje jako osobny obiekt 1440 px szerokości.
2. Każdy obiekt zamień w ramkę: zaznacz go i naciśnij `⌥ ⌘ G` (Frame selection).
3. Nazwy ramek (dwuklik w lewym panelu): `lofi/przeglad`, `lofi/aktywo`,
   `lofi/laboratorium`, `lofi/metody`. Ukośnik jest ważny: przy eksporcie tworzy katalog
   `lofi/`.
4. Sprawdź, czy teksty są tekstem: dwuklik w napis „Przegląd rynku”. Jeśli kursor tekstu
   się pojawia, teksty są edytowalne; jeśli zaznacza się kształt wektorowy, teksty są
   wektorami (dla lo-fi to nie problem, ale napisz o tym w STOP 3).

**STOP 3:** zrzut strony `Lo-fi` z 4 ramkami i informacja z punktu 4.

## Krok 4: komponenty (strona `Design system`)

1. Utwórz ramkę 1440 px szerokości (`F`, przeciągnij), nazwa `design-system`, wypełnienie
   zmienną `tlo`. W niej ułóż w kolejności: paletę (kwadraty 64 × 64 px z nazwą zmiennej),
   style tekstu (przykładowe zdanie każdym stylem), siatkę (12 kolumn: zaznacz ramkę →
   prawy panel **Layout grid** → **+** → Columns: 12, Margin 32, Gutter 24) i komponenty.
2. Każdy komponent z `komponenty.md` buduj w ramce `design-system`, kolory tylko ze zmiennych
   (w polu koloru wybierz ikonę zmiennych, nie wpisuj hex). Zaznacz elementy → `⌥ ⌘ K`
   (Create component). Nazwa komponentu = identyfikator z `komponenty.md`
   (np. `karta-agenta`). Warianty: zaznacz komponent → prawy panel **+** przy Variants
   (nazwy wariantów jak w sekcji „Warianty” każdego komponentu).
3. Kolejność (od najczęściej używanych): `baner-porady`, `naglowek`, `zmiana-procentowa`,
   `stan-ladowania`, `stan-brak-danych`, `stan-bledu`, `stan-pusty`, `karta-oceny`,
   `pasek-ryzyka`, `karta-agenta`, `stozek-scenariuszy`, `komunikat-ostrzegawczy`,
   `tabela-przegladu`, `wykres-ceny`, `formularz-strategii`, `kafel-metryki`,
   `krzywa-kapitalu`, `wykres-kalibracji`, `wykres-briera`.
4. Zasady, które łatwo przeoczyć:
   - `zmiana-procentowa`: zawsze znak ▲/▼/■ i prefiks +/−/± obok liczby, nie tylko kolor;
   - `pasek-ryzyka`: poziom zawsze słowem i znacznikiem nad segmentem;
   - `baner-porady`: dokładny tekst „To nie jest porada inwestycyjna. GoatCash pokazuje
     wyniki analizy w formie informacyjnej; decyzje inwestycyjne należą do Ciebie.”, bez
     przycisku zamknięcia;
   - przyciski i pola: wysokość co najmniej 24 px (cel kliknięcia, WCAG 2.2).
5. Rozciągnij ramkę `design-system` w dół, żeby objęła wszystko (jedna ramka = jeden PDF).

**STOP 4:** zrzut ramki `design-system` (całość) i listy komponentów w panelu **Assets**.

## Krok 5: makiety wysokiej wierności (strona `Hi-fi`)

Dla każdego widoku: skopiuj ramkę lo-fi na stronę `Hi-fi` jako szkic układu, potem zbuduj
na niej ekran z komponentów (instancje z panelu **Assets**), dane i teksty jak na makiecie
lo-fi, układ według `ekrany.md`. Ramka 1440 px szerokości, wysokość dowolna, Layout grid
12 kolumn jak wyżej.

1. Zacznij od `hifi/przeglad-dane` (stan „dane”). **STOP 5a:** zrzut tej jednej ramki;
   asystent sprawdza styl, zanim powielisz go na resztę.
2. Stany: zduplikuj gotową ramkę (`⌘ D`) i zmień tylko to, co opisuje sekcja
   `### Stan: …` widoku w `ekrany.md` (np. szkielety zamiast danych). Nazwy ramek
   (dokładnie, 13 sztuk):

```text
hifi/przeglad-dane          hifi/przeglad-ladowanie          hifi/przeglad-brak-danych
hifi/aktywo-dane            hifi/aktywo-ladowanie            hifi/aktywo-brak-danych
hifi/laboratorium-pusty     hifi/laboratorium-dane           hifi/laboratorium-ladowanie
hifi/laboratorium-brak-danych
hifi/metody-dane            hifi/metody-ladowanie            hifi/metody-brak-danych
```

3. Na każdej ramce baner `baner-porady` pod nagłówkiem (także w stanach ładowania i braku
   danych).

**STOP 5b:** zrzut całej strony `Hi-fi` (13 ramek, widok z daleka) i listy ramek w lewym
panelu.

## Krok 6: eksport

1. Ustawienia eksportu (każda ramka osobno albo kilka zaznaczonych naraz, `Shift`+klik):
   - 4 ramki `lofi/…` i 13 ramek `hifi/…`: prawy panel **Export** → **+** → `PNG`, skala `1x`;
   - ramka `design-system`: **Export** → **+** → `PDF`.
2. Eksport zbiorczy: `Shift ⌘ E` (Main menu → File → Export). W oknie powinno być
   **18** pozycji. **Export** → wybierz pusty katalog, np. `~/Downloads/goatcash-eksport`.
   Jeśli przeglądarka pobierze jeden plik ZIP, rozpakuj go w tym katalogu.
3. Sprawdź strukturę (komenda wypisuje nazwy i szerokość PNG):

```bash
cd ~/Downloads/goatcash-eksport && find . -type f | sort && sips -g pixelWidth lofi/*.png hifi/*.png | grep pixelWidth | sort | uniq -c
```

Oczekiwany wynik: `./design-system.pdf`, 4 pliki w `./lofi/`, 13 w `./hifi/` (nazwy jak
w README, razem 18 plików), a na końcu jedna linia `17 pixelWidth: 1440` (17 plików PNG
o szerokości 1440 px). Inna szerokość albo kilka linii oznacza ramkę o złej szerokości.

**STOP 6:** wklej wynik tej komendy.

## Krok 7: link do pliku

1. W pliku: **Share** (prawy górny róg) → dostęp **Anyone** → **can view** → **Copy link**.
2. Wklej link w rozmowie. Asystent dopisze go do `README.md` (sprawdzenie
   `gui-mockups-check` wymaga linku `https://www.figma.com/design/…`).

## Krok 8: wgranie eksportu do repo (GitHub w przeglądarce)

Asystent tworzy wcześniej gałąź `claude/E12a-makiety` z pustymi katalogami
`docs/praca/gui/eksport/lofi/` i `docs/praca/gui/eksport/hifi/` (pliki `.gitkeep`).

1. Otwórz `https://github.com/MiloszPiekarski/crypto_inteligence_app/tree/claude/E12a-makiety/docs/praca/gui/eksport/lofi`
   → **Add file** → **Upload files** → przeciągnij 4 pliki z `lofi/` → na dole
   „Commit directly to the claude/E12a-makiety branch”, opis:
   `docs: makiety lo-fi z Figmy (E12a)` → **Commit changes**.
2. To samo w `…/eksport/hifi` z 13 plikami z `hifi/` (opis `docs: makiety hi-fi z Figmy (E12a)`).
3. To samo w `…/eksport` z plikiem `design-system.pdf` (opis
   `docs: design system z Figmy (E12a)`).
4. Napisz „wgrane”. Asystent sprawdza pliki (podgląd każdego PNG, `make gui-mockups-check`),
   dopisuje link i dokumentację zamknięcia E12a i doprowadza CI do zieleni.
