# Mini design system (E12a, ścieżka pracy)

Źródło prawdy: `apps/web/design/tokens.json` (format W3C Design Tokens). Te same wartości
trafiają do Figmy jako zmienne (instrukcja w PR makiet) i do `apps/web` jako zmienne CSS
(E12b). Reguły sprawdza `scripts/design_tokens.py` w bramce G12p
(`make gui-tokens-check`). Jeden motyw jasny; tryb ciemny przechodzi do produktu.

## Kolory

### Kierunek: wzrost i spadek

| Token    | Wartość   | Znak | Prefiks | Kontrast na `tlo` / `powierzchnia` |
| -------- | --------- | ---- | ------- | ---------------------------------- |
| `wzrost` | `#1565C0` | ▲    | +       | 5,75:1 / 5,31:1                    |
| `spadek` | `#BF360C` | ▼    | −       | 5,60:1 / 5,18:1                    |

Para niebieski–pomarańczowy zamiast zielony–czerwony: odcienie leżą po dwóch stronach osi
widzenia niebiesko-żółtego, która działa przy protanopii i deuteranopii (najczęstsze typy
daltonizmu). Rozróżnialność po symulacji (Machado, Oliveira, Fernandes 2009, nasilenie 1,0),
odległość CIEDE2000, próg ≥ 20 (wymaganie F-39, decyzja właściciela 30.11.2026):

| Symulacja    | ΔE2000 wzrost/spadek | Zielony/czerwony `#0B6E4F`/`#C0392B` (dla porównania) |
| ------------ | -------------------- | ----------------------------------------------------- |
| protanopia   | 52,4                 | 8,7 (nie spełnia)                                     |
| deuteranopia | 57,3                 | 19,1 (nie spełnia)                                    |
| tritanopia   | 64,9                 | 58,8                                                  |

Wartości policzyła implementacja w `scripts/design_tokens.py`. Wartości referencyjne
z bibliotek colour-science 0.4.7 i colorspacious 1.1.2 są w
`scripts/tests/fixtures/design_tokens_reference.json`; różnica ≤ 1e-6. Kierunek nigdy nie
jest przekazywany samym kolorem: zawsze znak ▲/▼ i prefiks +/− (grupa `kierunek`).

### Pozostałe kolory

| Token                     | Wartość   | Użycie                                                           | Kontrast (min. na tłach)    |
| ------------------------- | --------- | ---------------------------------------------------------------- | --------------------------- |
| `tlo`                     | `#FFFFFF` | tło strony                                                       | –                           |
| `powierzchnia`            | `#F5F6F8` | karty, panele, szkielety ładowania                               | –                           |
| `tekst`                   | `#1B1F24` | tekst podstawowy                                                 | 15,31:1                     |
| `tekst-drugorzedny`       | `#4D5562` | etykiety, daty, „brak danych”                                    | 6,96:1                      |
| `akcent`                  | `#1D4ED8` | linki, przycisk główny, aktywna nawigacja                        | 6,20:1                      |
| `fokus`                   | `#1D4ED8` | obwódka fokusu 2 px                                              | 6,20:1 (grafika)            |
| `neutralny`               | `#4D5562` | brak zmiany                                                      | 6,96:1                      |
| `ryzyko-niskie`           | `#2F6B4F` | poziom ryzyka (zawsze ze słowem i pozycją)                       | 5,82:1                      |
| `ryzyko-podwyzszone`      | `#8A5A00` | poziom ryzyka                                                    | 5,48:1                      |
| `ryzyko-wysokie`          | `#9B1C31` | poziom ryzyka                                                    | 7,46:1                      |
| `ostrzezenie-tlo`         | `#FFF4D6` | baner porady, komunikaty ostrzegawcze                            | –                           |
| `ostrzezenie-tekst`       | `#6B4500` | ikona i nagłówek ostrzeżenia                                     | 7,74:1 na `ostrzezenie-tlo` |
| `blad`                    | `#B42318` | błąd API, walidacja                                              | 6,08:1                      |
| `obramowanie`             | `#D9DDE3` | dekoracyjne obramowania, siatka wykresów                         | bez wymogu                  |
| `obramowanie-kontrolki`   | `#6B7280` | pola formularza, przyciski drugorzędne                           | 4,47:1 (grafika)            |
| `wykres-os`               | `#6B7280` | osie i znaczniki wykresów                                        | 4,47:1 (grafika)            |
| `stozek-pasmo`            | `#DCE8F6` | pasmo zewnętrzne stożka q05–q95 (granice linią `stozek-mediana`) | bez wymogu (wypełnienie)    |
| `stozek-pasmo-wewnetrzne` | `#B6D0EE` | pasmo wewnętrzne stożka q25–q75                                  | bez wymogu (wypełnienie)    |
| `stozek-mediana`          | `#1565C0` | mediana i granice pasm                                           | 5,31:1 (grafika)            |
| `kalibracja-idealna`      | `#6B7280` | przekątna wykresu kalibracji                                     | 4,47:1 (grafika)            |

Progi kontrastu: WCAG 2.2 AA, tekst ≥ 4,5:1 (SC 1.4.3), elementy graficzne potrzebne do
zrozumienia i obramowania kontrolek ≥ 3:1 (SC 1.4.11). To ten sam standard, którego
naruszenia axe zgłasza jako `serious` (NF-06, G12p w E12b).

Kolory poziomów ryzyka nie muszą spełniać progu rozróżnialności po symulacji (po symulacji
protanopii i deuteranopii ΔE2000 między poziomami wynosi 10,0–19,5), bo poziom jest zawsze podany słowem
i pozycją na pasku ryzyka; kolor jest dodatkiem.

## Typografia

- Rodzina: **Inter** (licencja SIL OFL 1.1, Google Fonts), cyfry o stałej szerokości
  (`font-variant-numeric: tabular-nums`) w tabelach i kaflach; kod i wartości techniczne:
  JetBrains Mono.
- Skala: 12 / 14 / 16 / 20 / 24 / 32 px; tekst podstawowy 16 px, tabele 14 px, podpisy
  osi 12 px (najmniejszy rozmiar; nie dla treści). Interlinia 1,5.
- Wagi: 400 (tekst), 500 (etykiety, nagłówki tabel), 600 (tytuły, wartości główne).

## Siatka i odstępy

- Ramka 1440 px, 12 kolumn, margines 32 px, odstęp kolumn 24 px; widoki działają od
  1280 px (mobile w produkcie).
- Skala odstępów 4 px: 4, 8, 12, 16, 24, 32, 48. Promienie: 4 px (pola, przyciski),
  8 px (karty).

## Liczby i jednostki

- Format polski: `3 280,15 USDT`, `+2,14%`, `58%`. Wolumen w skrócie: `1,2 mln USDT`.
- Czas: `30.11.2026, 14:00 UTC`; strefa zawsze podana. Od 08.12.2026 (D19, karta E12)
  czasy są w strefie przeglądarki, z datą i nazwą strefy („08.12.2026, 13:00 CET”); bez
  zapisanej strefy UTC.
- Prawdopodobieństwo: procent bez miejsc po przecinku i opis słowny. Od 09.12.2026
  (ADR-0010 „Zmiany”) kierunek pokazuje werdykt („▲ przewaga wzrostu”, „▼ przewaga spadku”,
  „■ brak przewagi”). Szansa wzrostu ma przy nim jedno miejsce po przecinku („51,9%”), żeby
  0,553 nie wyglądało jak „55%”.

## Motyw panelu (E12b)

Decyzja D1 z karty E12 (`docs/dokumentacja/roadmapa.md`): panel ma jeden motyw, ciemny ze
złotem z logo. Po uwadze właściciela z 05.12.2026 wygląd nie naśladuje makiet hi-fi; makiety
zostają źródłem treści widoków, stanów i reguł dostępności. W `apps/web/design/tokens.json`:

- grupa `color`: tokeny makiet E12a (zgodne z Figmą, `figma.md`) oraz tokeny `scena-*`
  elementów graficznych, których w Figmie nie ma;
- grupa `motyw`: te same nazwy tokenów z wartościami motywu panelu. Z niej
  `scripts/web_tokens.py` generuje `apps/web/app/tokens.css` (zmienne `--kolor-*`), a wykresy
  czytają ją przez `apps/web/lib/tokeny.ts`.

`scripts/design_tokens.py` sprawdza obie grupy tymi samymi regułami (kontrast tekstu 4,5:1,
grafiki 3:1, wzrost i spadek ΔE2000 ≥ 20 także w trzech symulacjach daltonizmu); grupa
`motyw` jest obowiązkowa. Kierunek nadal ma znak inny niż kolor (▲ ▼, plus i minus, tekst
dla czytnika).
