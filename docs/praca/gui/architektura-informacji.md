# Architektura informacji (E12a, ścieżka pracy)

> **Stan od 10.12.2026 (poprawki interfejsu po przeglądzie właściciela, E12d):** mapa niżej
> to projekt E12a. Teraz: Strona główna `/` (hasło, dane na żywo, „Jak to działa”, FAQ),
> Przegląd rynku `/rynek`, Aktywo `/aktywa/{id}`, Laboratorium strategii `/laboratorium`,
> Trafność modeli `/metody`, Zapytaj rynek `/zapytaj`, Moje konto `/konto`; nawigacja w tej
> kolejności, bez nazw miejsc sceny. Zrzuty: [kino/README.md](kino/README.md); zasady:
> `docs/frontend-kinowy/spojnosc.md` (zasada 12: najpierw prosty język, szczegóły zwinięte).

## Mapa widoków

```text
GoatCash (app.goatcash.app)
├── Przegląd rynku            /                    Z1, Z3
│   └── Strona aktywa         /aktywa/{id}         Z2, Z3   (wejście: wiersz tabeli)
├── Laboratorium              /laboratorium        Z4
└── Metody i wiarygodność     /metody              (zaufanie do ocen; P2)
```

Nawigacja główna w nagłówku: **Przegląd rynku · Laboratorium · Metody i wiarygodność**.
Strona aktywa nie ma pozycji w nawigacji; wchodzi się na nią z tabeli przeglądu albo
z wyszukiwarki aktywów w nagłówku (20 par, wyszukiwanie po symbolu i nazwie).

Na każdym widoku, w tej samej kolejności:

1. nagłówek (logo, nawigacja, wyszukiwarka aktywów, czas ostatniej świecy);
2. **baner „To nie jest porada inwestycyjna”** (komponent `baner-porady`; od 11.12.2026,
   decyzja P9 w roadmapie E12d, z krzyżykiem, a ten sam tekst stale w stopce widoku);
3. zdanie-odpowiedź widoku (persona P1), potem treść;
4. stopka: źródła danych, link do metod, ponownie informacja o braku porady.

## Zasady prezentacji

- **Informacyjnie, bez decyzji:** interfejs nie zawiera słów decyzyjnych ani trybu
  rozkazującego wobec inwestycji („kup”, „sprzedaj”, „wejdź”, „zamknij”); test słownika
  szablonów jest w E9 (F-37), a test widoków w E12b. Przyciski interfejsu (np. „Uruchom test
  na historii”) dotyczą obsługi aplikacji, nie inwestycji.
- **Brak danych to stan jawny:** wartość nieznana pokazuje „brak danych” z powodem, nigdy
  zera ani ostatniej znanej wartości bez oznaczenia (zasada z roadmapy E12b; API zwraca
  `null`, np. `change_24h`, `p_up`).
- **Czas i źródło przy każdej liczbie analitycznej:** `as_of` oceny i dowodu, status jakości
  danych (`dq_status`).
- **Kierunek nigdy tylko kolorem:** ▲/▼ i znak +/− (tokeny `kierunek.*`), ryzyko słowem.
- **Prawdopodobieństwo słowami i liczbą:** do 09.12.2026 „Szansa wzrostu w 24 h: 58%”
  zamiast samego `p_up = 0.58` i przy 45–55% dopisek „blisko rzutu monetą”. Od 09.12.2026
  zdaniem głównym jest werdykt kierunku z API (strona tylko przy przewadze sprawdzonej na
  historii, inaczej „brak przewagi” ze zdaniem o powodzie zamiast dopisku), a szansa zostaje
  liczbą obok, z jednym miejscem po przecinku (55,3% nie wygląda jak granica 55%; ADR-0010
  „Zmiany”).
- **Liczby:** format polski (przecinek dziesiętny, spacja tysięcy), cyfry o stałej szerokości,
  czas w UTC z oznaczeniem strefy (od 08.12.2026: w strefie przeglądarki, z datą i nazwą
  strefy; dni danych dziennych w UTC; roadmapa E12, D19).

- **Źródła danych i atrybucja:** widoki ścieżki pracy pokazują wyłącznie dane z OKX i Bybit
  (cena referencyjna z E4) i wyniki analiz policzone na nich; stopka każdego widoku podaje
  źródła („OKX, Bybit”). Dane CoinGecko nie są używane w żadnym widoku, więc atrybucji
  „Data by CoinGecko” (wymóg planu CoinGecko Demo, roadmapa E12b punkt 3) w makietach nie ma.
  Jeśli E12b albo produkt pokaże dane CoinGecko, atrybucja z linkiem wchodzi do stopki widoku,
  który z nich korzysta (test w E12b).

## Dane w widokach: element → źródło → etap

Kolumna „Etap” mówi, kiedy dane będą dostępne w API. Makiety pokazują wszystkie elementy
(dane przykładowe); do czasu etapu E12b wyświetla je tylko, gdy endpoint istnieje.

| Widok                 | Element                                               | Źródło (API v1)                                                                    | Etap |
| --------------------- | ----------------------------------------------------- | ---------------------------------------------------------------------------------- | ---- |
| Przegląd rynku        | zamknięcie, zmiana 24 h, wolumen 24 h, status DQ      | `GET /v1/market/overview` (`close`, `change_24h`, `volume_24h`, `dq_status`, `ts`) | E6   |
| Przegląd rynku        | reżim rynku (karta podsumowania, kolumna)             | rozszerzenie `overview` / dowód agenta Reżim (`regime_view`)                       | E7   |
| Przegląd rynku        | ocena łączna 24 h, poziom ryzyka                      | rozszerzenie `overview` o oceny                                                    | E9   |
| Strona aktywa         | nazwa, symbol                                         | `GET /v1/assets/{id}`                                                              | E6   |
| Strona aktywa         | wykres ceny 1h/4h/1d                                  | `GET /v1/assets/{id}/candles?interval=`                                            | E6   |
| Strona aktywa         | wskaźniki na wykresie (EMA, Bollinger, RSI)           | cechy `fs-1p` (E5), endpoint odczytu cech do ustalenia w E7/E12b                   | E5*  |
| Strona aktywa         | karty agentów (wniosek, `p_up`, kwantyle, fakty)      | `GET /v1/assets/{id}/evidence`                                                     | E7   |
| Strona aktywa         | karta modelu ML                                       | `GET /v1/assets/{id}/evidence` (agent `ml_forecaster`)                             | E8   |
| Strona aktywa         | historia trafień agenta (Brier vs punkt odniesienia)  | `GET /v1/agents/{name}/metrics`                                                    | E7   |
| Strona aktywa         | ocena łączna, ryzyko z powodami, ostrzeżenia, stożek  | `GET /v1/assets/{id}/assessment`                                                   | E9   |
| Laboratorium          | wynik testu strategii                                 | `POST /v1/backtests`                                                               | E11  |
| Metody i wiarygodność | lista agentów i metod                                 | `GET /v1/agents` + `docs/praca/metody.md`                                          | E7   |
| Metody i wiarygodność | kalibracja, Brier w czasie, porównanie z odniesieniem | `GET /v1/agents/{name}/metrics`                                                    | E7   |

\* Cechy liczy E5, ale API v1 nie ma jeszcze endpointu cech; decyzja w E12b, czy wskaźniki
liczy frontend ze świec, czy API je udostępnia (rekomendacja: API, jedno źródło wartości
sprawdzonych w G5p).

## Uwagi dla kolejnych etapów (wykryte przy projekcie)

1. **Kwantyle:** kontrakt `Evidence` v1 i schemat `Assessment` mają kwantyle
   `q05, q25, q50, q75, q95`, a roadmapa E8 i G8p mówią o modelu kwantyli `q10, q50, q90`
   (pokrycie q10–q90). Stożek scenariuszy jest zaprojektowany według kontraktu (pasmo
   zewnętrzne q05–q95, wewnętrzne q25–q75, mediana q50). Do decyzji w E8: model liczy pięć
   kwantyli kontraktu albo kontrakt i stożek przechodzą na q10/q50/q90 (zmiana kontraktu).
   **Rozstrzygnięte 01.12.2026 (decyzja właściciela, karta E8 w roadmapie):** model liczy
   7 kwantyli (q05, q10, q25, q50, q75, q90, q95); `Evidence` agenta `ml_forecaster` ma
   5 kwantyli kontraktu, q10 i q90 są w `facts`. Kontrakt i stożek bez zmian.
2. **Reżimy:** `regime_view` ma wartości `trend_up`, `trend_down`, `range`,
   `high_volatility`, `crisis`. Etykiety w interfejsie: „trend wzrostowy”, „trend
   spadkowy”, „konsolidacja”, „wysoka zmienność”, „panika”.
3. **CORS (do decyzji w E12b):** API wpuszcza tylko `https://app.goatcash.app`. Rekomendacja
   projektu: dane pobierają komponenty serwerowe Next.js (React Server Components) po
   stronie serwera, więc przeglądarka nie woła API bezpośrednio, a rozwój na `localhost`
   nie wymaga zmiany CORS. Wyjątkiem jest Laboratorium (`POST /v1/backtests` z formularza):
   akcja serwerowa Next.js przekazuje zapytanie do API. Alternatywa (dodatkowy origin
   w trybie deweloperskim) zmienia konfigurację bezpieczeństwa API i wymaga testu G6p.
