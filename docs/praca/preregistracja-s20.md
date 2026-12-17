# Preregistracja H3: podaż stablecoinów, long BTC i ETH na 7 dni (krok S20, decyzja S38)

Zapisane 17.12.2026, przed pierwszą decyzją na żywo i przed kodem workera. Commit z tym
plikiem i z wpisem H3 w `services/platform/src/goatcash/signals/config/cien.json` jest
dowodem chwili zapisu. Parametrów nie zmieniamy po zobaczeniu wyników; każda zmiana to
nowa wersja (nowa hipoteza), a rodzina rośnie o 1. Zasady trybu cienia (SPRT, `void` jak
pudło, brak sygnałów do potwierdzenia) są takie jak w `docs/praca/preregistracja-s16.md`.

Prośba właściciela 17.12.2026: „Tak, zaczynaj S20”.

## Skąd hipoteza

Fabryka S19 (`docs/praca/raport-sygnaly-s19.md`, decyzja S37) nie znalazła kandydata,
który przechodzi warunki. Najbliżej była rodzina F11, czyli nagły wzrost podaży
stablecoinów. Jej zwycięzca z okna wyboru: wzrost z 30 dni w górnym kwintylu roku, long
BTC i ETH, 7 dni.

| Okno            | Decyzje | Trafione | Średnio po kosztach                      |
| --------------- | ------- | -------- | ---------------------------------------- |
| Wybór 2019–2023 | 43      | 65,1%    | +3,22%                                   |
| Test 2024–2026  | 38      | 57,9%    | +1,82% (każdy rok > 0, 5. percentyl > 0) |

Po korekcie Holma na 13 kandydatów p = 0,68, więc **historia przewagi nie dowodzi**. Przyczyna
ekonomiczna: nowe dolary na giełdach szukają kupna (Chi, Chu, Hao 2024). Tryb cienia jest
nowym, niezależnym testem na danych z przyszłości, których nikt jeszcze nie widział.

## H3 `stablecoin_7d_s19`, wersja `cien-2026-12-17a`

- **Dane:** podaż stablecoinów DefiLlama w USD (`totalCirculatingUSD.peggedUSD`), seria
  `defillama/stable_usd` z ingestu S17. Na żywo liczy się wartość dnia zobaczona przed
  chwilą decyzji (`ext_daily_values`, ostatnia z `seen_at` < decyzja).
- **Decyzja:** codziennie o 00:00 UTC (dzień D). Zapis do 00:50, bo przed wejściem decyzja
  korzysta tylko z danych dziennych.
- **Wzrost:** d0 = D − 2, g(d) = S(d) / S(d − 30) − 1. Potrzebne są obie wartości
  i S(d − 30) > 0.
- **Próg:** 80. percentyl (kwantyl 0,8 z interpolacją liniową, jak `numpy.quantile`)
  wartości g(d0 − k) dla k = 1…365, które istnieją. Gdy jest ich mniej niż 300, nie ma
  decyzji.
- **Sygnał:** g(d0) ≥ próg → kup (long) BTC i ETH (pary USDT na Binance). Wynik nogi =
  g(d0).
- **Bez nakładania (jak S19):** brak decyzji, gdy poprzednia decyzja H3 zapadła mniej niż
  168 h wcześniej, bez względu na jej wynik.
- **Wejście i wyjście:** wejście po otwarciu świecy 1 h Binance o 01:00 (godzina po
  decyzji). Wyjście po zamknięciu świecy, która otwiera się 168 h po decyzji (nowy dzień
  D + 7, 00:00–01:00). Ceny ze świec `ext_klines` (te same co S17).
- **Wynik:** średni zwrot nóg − 0,003 (koszt całej pozycji, wejście i wyjście, jak S19).
  Trafienie: wynik > 0. Brak pełnych świec którejkolwiek nogi dobę po terminie (`void`)
  liczy się jak pudło.
- **Test sekwencyjny:** ten sam co rodzina S16 (p0 0,5, p1 0,6, α 0,025, β 0,05).
  Obserwacja to decyzja z sygnałem.
- **Rodzina S16 rośnie do 3 hipotez** (H1, H2, H3).

## Różnice wobec S19 (uczciwie)

- S19 liczyło na wartościach DefiLlama pobranych 16.12.2026 (z późniejszymi poprawkami
  źródła). Na żywo liczy się pierwsza zobaczona wartość dnia D − 2. Przy decyzji o 00:00
  dzień D − 2 jest zamknięty od ponad doby, więc różnica powinna być mała, ale nie zerowa.
- S19 liczyło średnią z nóg, które miały świece. Na żywo brak świec którejkolwiek nogi
  daje `void` (pudło), czyli wariant surowszy.

## Czego się spodziewać

Decyzji będzie ok. 13 w roku. Przy trafności 60% test sekwencyjny potrzebuje zwykle ok.
140 obserwacji (symulacja H1: mediana 141). Przy trafności 50% do odrzucenia potrzeba
mediany 112. **Rozstrzygnięcie zajmie więc wiele lat**, chyba że przewaga jest wyraźnie
większa niż 60%. Strona do tego czasu pokazuje tylko wynik obserwacji („w trybie cienia od …:
X z Y”). Sygnał „kup / sprzedaj” wymaga potwierdzenia w teście, wyniku po kosztach > 0,
decyzji właściciela i niezależnej recenzji.
