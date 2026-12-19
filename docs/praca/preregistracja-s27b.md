# Preregistracja S27b: „jutro spokojniej czy burzliwiej” (Q1, decyzja S47)

Data: 19.12.2026. Zapisana przed kodem pobierania i oceny, według
`docs/praca/preregistracja-zasady.md` (commit tego pliku, wypchnięcie, zgłoszenie GitHub
z SHA-256, dopiero potem kod). Definicja zaliczenia: `docs/praca/plan-75.md`, pkt 1 (decyzja S47).

## Ujawnienie: czego już oglądano

Okres testu nie jest nietknięty. Przed tą preregistracją:

- research (`docs/praca/badanie-75.md`) policzył na BTC, ETH, SOL i XRP pokrewny cel (zmienność
  z zamknięć, Log-HAR) z siatką progów 0,1–0,4 na latach 2023–2026;
- niezależny audyt planu (`docs/recenzje/sygnaly-e19-audyt-planu-75.md`, pkt 3.1) policzył
  wariant bardzo bliski temu (zakres high–low, 20 par, próg z 2021–2023, test 2024–2026):
  81,0% przy pokryciu 55% par-dni; reguła „średnia 30 dni + dzień tygodnia” 80,1%.

Dlatego wynik testu historycznego **nie jest dowodem**. Decyduje zapis na żywo (niżej); historia
służy tylko do odrzucenia (jeśli nie przejdzie, nie pokazujemy nic) i do ustalenia progu.

## Dane

- 20 par z `services/platform/src/goatcash/marketdata/config/universe.toml` (BTC, ETH, SOL, XRP,
  DOGE, ADA, LTC, LINK, DOT, AVAX, TRX, BCH, ATOM, XLM, UNI, ETC, FIL, NEAR, AAVE, APT), rynek spot
  Binance `<BASE>USDT`, świece 1 h z publicznego API (`/api/v3/klines`), od 2020-01-01 00:00 UTC
  (albo od notowania) do 2026-12-18 23:00 UTC.
- Dzień = dzień kalendarzowy UTC, 24 świece 00:00–23:00.

## Cel i twierdzenie

- Zakres dnia: `r_d = ln(max high / min low)` z 24 świec dnia d; `x_d = ln(r_d)`. Dzień bez
  kompletu 24 świec albo z `r_d ≤ 0`: brak zakresu.
- Decyzja w dniu t (po zamknięciu dnia t) dotyczy dnia t+1. Prognoza `x̂_{t+1}`.
- Różnica `δ = x̂_{t+1} − x_t`. Twierdzenie:
  - „spokojniej” (zakres jutro mniejszy niż dziś), gdy `δ ≤ −m`;
  - „burzliwiej” (zakres jutro większy niż dziś), gdy `δ ≥ m`;
  - abstencja („dziś bez prognozy wahań”), gdy `|δ| < m`.
- Trafienie: „spokojniej” i `r_{t+1} < r_t`; „burzliwiej” i `r_{t+1} > r_t`. Brak zakresu dnia t+1
  (dziura w danych) przy wypowiedzianym twierdzeniu = pudło.

## Model (jeden dla 20 par)

HAR na logarytmie zakresu z dniem tygodnia jutra, MNK na danych wszystkich par:
`x̂_{t+1} = a + b1·x_t + b5·mean(x_{t−4..t}) + b22·mean(x_{t−21..t}) + Σ c_k·1[dzień tygodnia(t+1) = k]`
(6 zmiennych zerojedynkowych, poniedziałek bazowy). Wymagane pełne okno 22 dni zakresu.
Dopasowanie rozszerzającym się oknem na parach (wiersz = para × dzień t z `x_{t+1}` znanym przed
chwilą dopasowania), ponowne dopasowanie co 30 dni kalendarzowych, pierwsza prognoza 2021-01-01
(model z danych 2020). Brak FOMC/CPI (kalendarz w repo od 2023; wiedza ex post).

## Reguła porównawcza (przypisanie, nie zaliczenie)

`x̃_{t+1} = mean(x_{t−29..t}) + d_k`, gdzie `d_k` to średnie odchylenie dnia tygodnia k od średniej
z 30 dni w danych treningowych (ten sam harmonogram dopasowania). Własny próg `m_R` z tej samej
siatki i tej samej procedury co `m`.

## Próg abstencji

`m` z siatki 0,05, 0,10, …, 0,60: najmniejsza wartość, przy której w okresie wyboru 2021-01-01 –
2023-12-31 (wszystkie pary, oba twierdzenia razem) 5. percentyl bootstrapu blokowego trafności
(bloki po 10 dni kalendarzowych, 2000 losowań, ziarno 20261219) wynosi co najmniej 0,78. Jeśli
żadna wartość nie spełnia: wynik „nie przechodzi”. To samo `m` dla wszystkich par.

## Test

Okres testu: 2024-01-01 – 2026-12-18 (dni t). Rodzina hipotez: 20 par × 2 twierdzenia + 2 hipotezy
zbiorcze (oba twierdzenia osobno, wszystkie pary) = 42; korekta Holma.

Hipoteza H0: trafność ≤ 0,75. Wartość p: jednostronna z bootstrapu blokowego po dniach (jak wyżej;
p = udział losowań z trafnością ≤ 0,75), dla par z ≥ 30 twierdzeniami.

**Zaliczenie twierdzenia zbiorczego** (osobno „spokojniej” i „burzliwiej”), wszystkie warunki:

1. trafność ≥ 78%;
2. H0 odrzucona po Holmie (α = 0,05) i 5. percentyl bootstrapu ≥ 0,75;
3. każdy rok testu (2024, 2025, 2026) z n ≥ 100 twierdzeń: trafność ≥ 72%;
4. nietrywialność: trafność ≥ stopa bazowa + 10 pkt proc., gdzie stopa bazowa = udział wszystkich
   par-dni testu z `r_{t+1} < r_t` (dla „spokojniej”) albo `r_{t+1} > r_t` (dla „burzliwiej”);
5. pokrycie: twierdzenie (którekolwiek) w ≥ 25% dni testu.

**Para na stronie:** para pokazuje twierdzenie danego rodzaju tylko, gdy przechodzi warunki 1, 2
(swoja hipoteza po Holmie) i 5 dla tej pary i gdy przechodzi twierdzenie zbiorcze tego rodzaju.

**Przypisanie:** jeśli trafność modelu (jego dni) − trafność reguły porównawczej (jej dni) < 2 pkt
proc. dla danego twierdzenia zbiorczego, strona nazywa prognozę „regułą powrotu wahań do średniej
z 30 dni i dnia tygodnia”, nie modelem.

Raportujemy też: wielkość efektu (mediana `r_{t+1}/r_t` przy każdym twierdzeniu), liczbę
twierdzeń na parę i rok, trafność w dniach po dniu szoku (`r_t` w górnym decylu pary).

## Na żywo (decyduje o „potwierdzone”)

- Zapis decyzji do dziennika najpóźniej 00:15 UTC dnia t+1 (później: void, pudło), te same świece
  i ta sama funkcja co w teście i na stronie.
- „Potwierdzone” po ≥ 100 dniach decyzji (dzień = obserwacja, wynik dnia = trafność twierdzeń
  wszystkich par tego dnia; test sekwencyjny SPRT H0 p = trafność z testu, H1 p = 0,75, α = β = 0,05);
  do tego czasu na stronie „w teście X% (n), na żywo k/n”, bez słowa „pewność” (S46: po 30 dniach
  i trafności ≥ obietnica − 2 pkt).
- Strażnik: SPRT na żywo przyjmie H1 (p = 0,75) albo trafność na żywo z ≥ 30 dni spadnie poniżej
  0,72 → twierdzenie znika ze strony z powodem.

## Co robimy przy wyniku

- **Przechodzi:** prognoza na stronie waluty (trafność tej pary, wielkość efektu, wynik na żywo,
  dopisek „reguła powrotu wahań do średniej, nie kierunek ceny”, przy abstencji „dziś bez prognozy
  wahań”), dziennik na żywo i strażnik; powiązanie z kalkulatorem stopu jako informacja.
- **Nie przechodzi:** raport z liczbami, strona bez prognozy wahań (zostaje ukryta jak w S27a).
