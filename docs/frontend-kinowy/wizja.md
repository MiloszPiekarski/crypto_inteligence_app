# Kinowy frontend GoatCash: wizja „Mennica Prawdopodobieństwa”

Stan: **wizja zaakceptowana przez właściciela 06.12.2026** („tak”). Prace poza ścieżką pracy
inżynierskiej (ADR-0008): osobna gałąź, bez scalania do `main` przed akceptacją właściciela;
zmiana kodu objętego G12p wymaga ponownego przejścia bramki i decyzji zapisanej w roadmapie.
Pełne wymagania właściciela: prompt „ZADANIE: Kinowy frontend premium dla GoatCash”
(06.12.2026) — streszczenie w sekcji „Wymagania” niżej.

## Zasada przewodnia

**Każda cząstka to jeden możliwy scenariusz.** Gęstość = prawdopodobieństwo. Cząstki to
złoty pył w kolorach logo. Ruch zawsze tłumaczy dane z API; żadnych wymyślonych liczb.

## Świat

Ogromna, mroczna mennica: czarny kamień, szczotkowane złoto, prasy, taśmy z monetami,
kanały złotego pyłu łączące hale. Bez nieba, bez gór, bez low-poly. Zmiana zakładki = lot
kamery wzdłuż kanału do kolejnej hali; ekran rozpada się na pył, pył leci kanałem i składa
się w nowy ekran (ok. 1 s, do pominięcia kliknięciem, dane ładowane w tle).

| Zakładka              | Miejsce        | Co pokazuje ruch                                                                                         |
| --------------------- | -------------- | -------------------------------------------------------------------------------------------------------- |
| Wejście (intro)       | Brama          | pył składa się w kozę z logo, próbkowaną z `apps/web/public/logo.png` (kształt i kolory 1:1)              |
| Przegląd rynku        | Hala Główna    | aktywo = strumień: kierunek i tempo = zwrot, wzburzenie = zmienność, światło hali = reżim rynku          |
| Strona aktywa         | Komora Prognozy | stożek prognozy jako wachlarz pyłu w czasie; gęstość = prawdopodobieństwo (kwantyle z API)              |
| Laboratorium          | Probiernia     | backtest: pył przez historię rysuje krzywą kapitału; koszty widoczne jako ubytek strumienia               |
| Metody i wiarygodność | Sala Wag       | agenci ważeni względem bazy; brak przewagi = waga w równowadze, uczciwie widoczne                          |

## Podział pracy grafiki

- Higgsfield: wyłącznie sceneria (hale, kanały, tekstury, tła, pętle wideo). Każda generacja
  płatna kredytami: przed nią liczba assetów i koszt, zgoda właściciela.
- Kod (WebGL, cząstki, wykresy): wszystko, co niesie informację.
- Dane na pierwszym planie w czytelnych panelach: te same liczby, tabele, wykresy,
  formularze i zastrzeżenia (baner porady, „metody nie biją bazy”) co dotąd.

## Wymagania (streszczenie promptu właściciela)

- Poziom premium/kinowy (referencje: Emons, Axle), ciemny klimat; diametralnie lepiej niż
  obecny dashboard.
- Nie: low-poly, nocny świat z górami, kolaż pomysłów, cząstki w przypadkowe kształty
  („choinki”), efekty bez związku z danymi, temat niezwiązany z apką.
- Używalność jak dotąd; WCAG (kontrast, klawiatura, focus); 60 fps na laptopie; szybkie
  pierwsze wczytanie; mobile; `prefers-reduced-motion` = wersja spokojna premium; bez WebGL
  lżejsza wersja z pełnymi danymi.
- Narzędzia: Higgsfield, 21st.dev (komponenty shadcn), HyperFrames (nagrania), GetLayers
  i Prompts Library (do ustalenia, jakie dokładnie produkty), model Fable 5.2.
- Sposób pracy: (1) wizja — ten plik; (2) prototyp: intro z kozą + jeden ekran
  z przejściem cząstkowym do drugiego, nagranie i zrzuty, **STOP do OK właściciela**;
  (3) zakładka po zakładce, po każdej nagranie i zrzuty; (4) pełne nagranie desktop
  i mobile + potwierdzenie, że wszystkie funkcje działają.

## Ryzyka powiedziane wprost (06.12.2026)

- Poziom Emons/Axle to zwykle studio z artystami 3D; realna droga: prerenderowana sceneria
  (Higgsfield) + cząstki WebGL. Czy osiąga ten poziom, rozstrzyga prototyp.
- Długi przelot kamery przy każdej zakładce koliduje z szybką pracą: przejście ok. 1 s,
  do pominięcia.
- HyperFrames: do sprawdzenia, czy nagrywa działającą apkę; jeśli nie, nagrania Playwrightem
  (powiedziane wprost).
- Prototyp działa w sesji Claude Code na Macu właściciela (logowania OAuth Higgsfield,
  21st.dev, GetLayers wymagają przeglądarki; w sesji w chmurze niemożliwe).
