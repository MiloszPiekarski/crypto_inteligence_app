# Raport eksperymentu przewagi sygnałów (ADR-0011, krok S0)

**Stan: wyniki z 13.12.2026, sesja lokalna asystenta, dane staging do 04.12.2026.** Raport
odpowiada na pytanie z ADR-0011: czy model daje sygnały z pewnością ≥ 60% i dodatnim wynikiem
po kosztach (warunek właściciela „bez wyników typu 50% pewności”). Wyniki są raportowane
uczciwie, także gdy przewagi nie ma.

## 1. Dane i metoda

- **Świece:** artefakt `ml-candles` przebiegu `ml-report.yml` 47540276714 (`candles_ref`
  staging, 20 par z USDT, świece 1 h od 2023-01-01 do 2026-12-04, 688 319 świec).
- **Derywaty (sekcja 4):** publiczne API Bybit bez klucza (`ml/sygnaly/derywaty.py`): funding
  co 8 h, open interest i proporcja kont long/short co 4 h, od 2023-01-01.
- **Etykieta:** trzy bariery (`goatcash.signals.api.label`, ta sama funkcja co w produkcji):
  wejście na otwarciu świecy po decyzji, cel i stop w odległości k·σ·√H (σ: odchylenie
  zwrotów 1 h ze 168 h), świeca z obiema barierami = stop, koniec czasu = wyjście na
  zamknięciu świecy T + H. Koszty: 0,1% prowizji i 0,05% poślizgu na każdą stronę (0,3%
  na transakcję).
- **Cechy:** 19 cech `fs-1p` (`MarketView(as_of)`), rangi przekrojowe 20 par (zwrot 24 h
  i 168 h, z-score, zmienność, wolumen, RSI), kontekst BTC; w sekcji 4 także cechy derywatów.
- **Model i walidacja:** LightGBM osobno long i short, walk-forward co 91 dni od 2024-01-01
  (12 foldów), trening tylko na etykietach znanych 24 h przed początkiem walidacji,
  kalibracja izotoniczna na ostatnich 20% czasu treningu, kandydaci co 4 h. Wszystkie
  liczby niżej są **poza próbą**.
- **Odtworzenie:** `ml/sygnaly/eksperyment.py` (opis w nagłówku pliku). Surowe wyniki
  (JSON): `docs/praca/raport-sygnaly/` (`ceny.json`: sekcja 2; `ranking*.json`: sekcja 3,
  skrypt badawczy z tymi samymi cechami; `derywaty.json`: sekcja 4).

## 2. Wyniki: same ceny i wolumen (trzy bariery)

„Cel pierwszy” = częstość zdarzenia „cel przed stopem” (punkt odniesienia dla pewności).
Próg 0,60: sygnały z pewnością ≥ 60%; „trafność” = odsetek, w którym cel padł pierwszy;
„wynik netto” = średni zwrot logarytmiczny transakcji po kosztach.

| Wariant          | Strona | N       | Cel pierwszy | AUC   | Brier / częstość | Próg 0,60: liczba | trafność | wynik netto | miesiące > 0 |
| ---------------- | ------ | ------- | ------------ | ----- | ---------------- | ----------------- | -------- | ----------- | ------------ |
| H = 12, k = 0,5  | long   | 128 160 | 43,2%        | 0,501 | 0,2465 / 0,2454  | 428               | 43,2%    | −0,0043     | 4/19         |
| H = 12, k = 0,5  | short  | 128 160 | 47,1%        | 0,498 | 0,2499 / 0,2491  | 62                | 50,0%    | −0,0025     | 6/11         |
| H = 24, k = 0,5  | long   | 128 160 | 43,7%        | 0,490 | 0,2477 / 0,2460  | 53                | 47,2%    | −0,0035     | 3/7          |
| H = 24, k = 0,5  | short  | 128 160 | 48,5%        | 0,492 | 0,2512 / 0,2498  | 109               | 46,8%    | −0,0024     | 4/8          |
| H = 24, k = 1    | long   | 128 160 | 25,2%        | 0,537 | 0,1896 / 0,1887  | 165               | 34,5%    | +0,0018     | 4/9          |
| H = 24, k = 1    | short  | 128 160 | 29,0%        | 0,534 | 0,2063 / 0,2058  | 23                | 39,1%    | −0,0042     | 2/5          |
| H = 48, k = 1    | long   | 128 060 | 25,8%        | 0,518 | 0,1946 / 0,1914  | 693               | 27,4%    | −0,0031     | 4/9          |
| H = 48, k = 1    | short  | 128 060 | 30,1%        | 0,525 | 0,2118 / 0,2103  | 140               | 30,0%    | −0,0066     | 5/11         |
| H = 72, k = 1,25 | long   | 127 940 | 18,8%        | 0,525 | 0,1557 / 0,1524  | 190               | 15,3%    | +0,0102     | 4/7          |
| H = 72, k = 1,25 | short  | 127 940 | 23,1%        | 0,505 | 0,1807 / 0,1775  | 18                | 16,7%    | −0,0127     | 4/8          |
| H = 168, k = 1   | long   | 127 460 | 26,8%        | 0,469 | 0,2068 / 0,1961  | 172               | 33,1%    | +0,0580     | 8/13         |
| H = 168, k = 1   | short  | 127 460 | 33,8%        | 0,468 | 0,2331 / 0,2239  | 3                 | 0,0%     | −0,0298     | 0/1          |

**Wniosek (same ceny):** żaden wariant nie spełnia warunku. Brier modelu jest w każdym
wariancie gorszy od samej częstości (model nie poprawia prognozy), AUC 0,47–0,54. Sygnały
z pewnością ≥ 60% trafiają zwykle w 16–50% przypadków: kalibracja z przeszłości nie przenosi
się na kolejne kwartały, więc „60%” nie znaczy 60%. Jedyna wysoka trafność (short 24 h:
85% na 13 sygnałach z 4 miesięcy) to kilkanaście przypadków, które w pierwszym przebiegu
wyglądały zupełnie inaczej. Dodatni średni wynik w kilku wariantach (H = 24 k = 1 long,
H = 72, H = 168 long) pochodzi z wyjść na koniec czasu w okresach wzrostów, a nie z trafności
celu. Wynik zgodny z E7–E9 (brak
przewagi w kierunku 24 h).

## 3. Wyniki: ranking przekrojowy (czy para wypadnie lepiej niż średnia 20 par)

| Horyzont | AUC   | Korelacja rang (średnia, t) | Próg 0,65: „lepiej” liczba / trafność / wynik | Próg 0,70: „lepiej” liczba / trafność / wynik |
| -------- | ----- | --------------------------- | --------------------------------------------- | --------------------------------------------- |
| 24 h     | 0,522 | 0,040 (t = 11,4)            | 54 / 50,0% / −0,0051                          | 12 / 58,3% / −0,0016                          |
| 7 dni    | 0,526 | 0,060 (t = 18,2)            | 440 / 63,4% / −0,0022                         | 239 / 64,4% / −0,0004                         |

Wynik = zwrot pary względem średniej 20 par minus koszt jednej transakcji (0,3%).

**Wniosek (ranking):** to jedyna istotna statystycznie przewaga na samych cenach: przy
progu 0,65–0,70 w horyzoncie 7 dni para „lepsza od rynku” jest nią w 63–64% przypadków. Różnica
względem średniej jest jednak za mała, żeby po kosztach dawała zysk (wynik ≈ 0 albo lekko
ujemny), a transakcja względna wymaga dwóch pozycji (para i koszyk albo short). Ranking
zostaje cechą modelu sygnałów i podpowiedzią „siła względem rynku”, nie samodzielnym
sygnałem.

## 4. Wyniki z cechami derywatów (funding, open interest, proporcja long/short z Bybit)

Te same warianty, cechy z sekcji 2 i 15 cech derywatów (zmiana OI w 4 h, 24 h i 7 dni,
z-score OI, proporcja kont long, jej zmiana i z-score, ostatni funding, średni z 24 h,
suma z 7 dni, z-score z 30 dni, rangi przekrojowe), point-in-time: wartość z chwili ts użyta
od ts + 1 h, funding od chwili rozliczenia; pokrycie cech 97,6–100%. Komórka:
liczba / trafność / średni wynik netto / miesiące z wynikiem > 0.

| Wariant          | Strona | N       | Cel pierwszy | AUC   | Brier / częstość | Próg 0,60: liczba | trafność | wynik netto | miesiące > 0 |
| ---------------- | ------ | ------- | ------------ | ----- | ---------------- | ----------------- | -------- | ----------- | ------------ |
| H = 12, k = 0,5  | long   | 128 135 | 43,2%        | 0,501 | 0,2465 / 0,2454  | 302               | 43,4%    | −0,0034     | 5/18         |
| H = 12, k = 0,5  | short  | 128 135 | 47,1%        | 0,499 | 0,2498 / 0,2491  | 110               | 50,0%    | −0,0029     | 6/12         |
| H = 24, k = 0,5  | long   | 128 132 | 43,7%        | 0,492 | 0,2476 / 0,2460  | 191               | 48,2%    | −0,0025     | 6/13         |
| H = 24, k = 0,5  | short  | 128 132 | 48,5%        | 0,492 | 0,2513 / 0,2498  | 147               | 38,1%    | −0,0054     | 6/16         |
| H = 24, k = 1    | long   | 128 132 | 25,2%        | 0,538 | 0,1897 / 0,1887  | 158               | 34,2%    | +0,0055     | 4/11         |
| H = 24, k = 1    | short  | 128 132 | 29,0%        | 0,535 | 0,2062 / 0,2059  | 13                | 84,6%    | +0,0213     | 3/4          |
| H = 48, k = 1    | long   | 128 006 | 25,8%        | 0,519 | 0,1944 / 0,1914  | 289               | 24,9%    | −0,0065     | 4/9          |
| H = 48, k = 1    | short  | 128 006 | 30,1%        | 0,525 | 0,2117 / 0,2103  | 144               | 29,2%    | −0,0106     | 5/11         |
| H = 72, k = 1,25 | long   | 127 880 | 18,8%        | 0,527 | 0,1558 / 0,1524  | 301               | 16,3%    | +0,0038     | 4/8          |
| H = 72, k = 1,25 | short  | 127 880 | 23,1%        | 0,502 | 0,1808 / 0,1775  | 6                 | 33,3%    | +0,0209     | 4/5          |
| H = 168, k = 1   | long   | 127 376 | 26,8%        | 0,468 | 0,2067 / 0,1962  | 538               | 40,1%    | +0,0501     | 10/14        |
| H = 168, k = 1   | short  | 127 376 | 33,8%        | 0,469 | 0,2331 / 0,2239  | 23                | 21,7%    | −0,0057     | 5/10         |

Liczby ze skryptu z repo (`docs/praca/raport-sygnaly/ceny.json`, seed LightGBM 20261213).
Pierwszy przebieg tymi samymi definicjami (bez stałego seedu, z jedną luką FIL nierozdzieloną;
`ceny-pierwszy-przebieg-*.json`) dał te same AUC i Brier do trzeciego miejsca, ale inne
liczebności i trafności powyżej progu 0,60 (np. short 24 h, k = 1: 23 sygnały i 39,1% zamiast
13 i 84,6%). Ogon prognoz ≥ 0,60 zależy więc od losowości treningu: to kolejny znak, że
wysoka „pewność” nie jest tu stabilna.

**Wniosek (same ceny):** żaden wariant nie spełnia warunku. Brier modelu jest w każdym
wariancie gorszy od samej częstości (model nie poprawia prognozy), AUC 0,47–0,54. Sygnały
z pewnością ≥ 60% trafiają zwykle w 16–50% przypadków: kalibracja z przeszłości nie przenosi
się na kolejne kwartały, więc „60%” nie znaczy 60%. Jedyna wysoka trafność (short 24 h:
85% na 13 sygnałach z 4 miesięcy) to kilkanaście przypadków, które w pierwszym przebiegu
wyglądały zupełnie inaczej. Dodatni średni wynik w kilku wariantach (H = 24 k = 1 long,
H = 72, H = 168 long) pochodzi z wyjść na koniec czasu w okresach wzrostów, a nie z trafności
celu. Wynik zgodny z E7–E9 (brak
przewagi w kierunku 24 h).

## 3. Wyniki: ranking przekrojowy (czy para wypadnie lepiej niż średnia 20 par)

| Horyzont | AUC   | Korelacja rang (średnia, t) | Próg 0,65: „lepiej” liczba / trafność / wynik | Próg 0,70: „lepiej” liczba / trafność / wynik |
| -------- | ----- | --------------------------- | --------------------------------------------- | --------------------------------------------- |
| 24 h     | 0,522 | 0,040 (t = 11,4)            | 54 / 50,0% / −0,0051                          | 12 / 58,3% / −0,0016                          |
| 7 dni    | 0,526 | 0,060 (t = 18,2)            | 440 / 63,4% / −0,0022                         | 239 / 64,4% / −0,0004                         |

Wynik = zwrot pary względem średniej 20 par minus koszt jednej transakcji (0,3%).

**Wniosek (ranking):** to jedyna istotna statystycznie przewaga na samych cenach: przy
progu 0,65–0,70 w horyzoncie 7 dni para „lepsza od rynku” jest nią w 63–64% przypadków. Różnica
względem średniej jest jednak za mała, żeby po kosztach dawała zysk (wynik ≈ 0 albo lekko
ujemny), a transakcja względna wymaga dwóch pozycji (para i koszyk albo short). Ranking
zostaje cechą modelu sygnałów i podpowiedzią „siła względem rynku”, nie samodzielnym
sygnałem.

## 4. Wyniki z cechami derywatów (funding, open interest, proporcja long/short z Bybit)

Te same warianty, cechy z sekcji 2 i 15 cech derywatów (zmiana OI w 4 h, 24 h i 7 dni,
z-score OI, proporcja kont long, jej zmiana i z-score, ostatni funding, średni z 24 h,
suma z 7 dni, z-score z 30 dni, rangi przekrojowe), point-in-time: wartość z chwili ts użyta
od ts + 1 h, funding od chwili rozliczenia; pokrycie cech 97,6–100%. Komórka:
liczba / trafność / średni wynik netto / miesiące z wynikiem > 0.

| Wariant         | Strona | N       | Cel pierwszy | AUC   | Próg 0,60                     | Próg 0,70                     |
| --------------- | ------ | ------- | ------------ | ----- | ----------------------------- | ----------------------------- |
| H = 24, k = 0,5 | long   | 128 132 | 43,7%        | 0,492 | 1462 / 44,8% / −0,0044 / 1/10 | 86 / 36,0% / −0,0078 / 1/7    |
| H = 24, k = 0,5 | short  | 128 132 | 48,5%        | 0,494 | 85 / 34,1% / −0,0139 / 2/7    | 54 / 37,0% / −0,0131 / 2/6    |
| H = 24, k = 1   | long   | 128 132 | 25,2%        | 0,537 | 556 / 35,6% / +0,0005 / 2/8   | 174 / 38,5% / −0,0001 / 3/8   |
| H = 24, k = 1   | short  | 128 132 | 29,0%        | 0,535 | 31 / 16,1% / −0,0116 / 3/6    | 11 / 9,1% / −0,0106 / 3/6     |
| H = 48, k = 1   | long   | 128 006 | 25,8%        | 0,519 | 1066 / 28,0% / +0,0016 / 5/13 | 537 / 27,6% / +0,0021 / 4/9   |
| H = 48, k = 1   | short  | 128 006 | 30,1%        | 0,522 | 9 / 33,3% / +0,0080 / 3/5     | 2 / 50,0% / +0,0073 / 1/2     |
| H = 168, k = 1  | long   | 127 376 | 26,8%        | 0,485 | 2295 / 37,3% / +0,0232 / 9/14 | 1361 / 40,6% / +0,0357 / 7/11 |
| H = 168, k = 1  | short  | 127 376 | 33,8%        | 0,507 | 1258 / 50,8% / +0,0508 / 8/15 | 376 / 62,0% / +0,0809 / 6/13  |

Ranking przekrojowy z derywatami: korelacja rang 24 h 0,040 (t = 12,3), 7 dni 0,036
(t = 10,8; bez derywatów 0,060); przy progu 0,70 „lepiej od rynku” 7 dni: 234 / 60,3% /
+0,0036 (po koszcie jednej transakcji).

**Wniosek (derywaty):** cechy derywatów nie poprawiły modelu w horyzontach 24–48 h (AUC
0,49–0,54, Brier nadal gorszy od częstości). Jedyny wynik spełniający progi trafności to
**short 7 dni przy pewności ≥ 0,70: 62% trafności i +8% średnio na transakcję**, ale:
(1) zysk tylko w 6 z 13 miesięcy, czyli wynik pochodzi z kilku okresów spadków;
(2) transakcje 7-dniowe otwierane co 4 h nakładają się, więc 376 sygnałów to znacznie mniej
niezależnych zdarzeń, a statystyka t (12,9) jest zawyżona; (3) „pewność” modelu (średnio
0,82) jest wyższa niż trafność (0,62), czyli kalibracja nie trzyma. To najlepszy trop do
dalszych badań (krótka sprzedaż przy przegrzaniu rynku kontraktów), nie gotowy sygnał.

## 5. Decyzja (decyzja asystenta, zgoda ogólna właściciela 13.12.2026)

1. **Żaden typ sygnału nie przechodzi strażnika przewagi**, więc wszystkie mają status
   `wyłączony`, a strona pokazuje „Brak sygnału” dla każdej pary. Nie obniżamy progu 0,60
   i nie pokazujemy sygnałów „testowych” z wynikiem, który nie powtarza się w czasie.
2. **Strażnik przewagi dostaje kryterium stabilności w czasie** (decyzja S8, uzupełnienie):
   wynik walk-forward musi być dodatni w co najmniej 60% miesięcy (minimum 6 miesięcy
   z sygnałami); bez tego short 7 dni z derywatami przeszedłby jako `testowy` na samych
   kilku okresach spadków.
3. **Kolejne kroki:** (a) wykresy przyszłości i kalkulator stopu (S3), bo opierają się na
   skalibrowanej zmienności, która działa (pokrycie przedziałów 89–90%); (b) badanie
   short 7 dni z derywatami na transakcjach bez nakładania (jedna naraz na parę) i z dłuższą
   historią; (c) nowe źródła informacji spoza cen i derywatów (przepływ zleceń 1 min,
   kalendarz odblokowań tokenów, newsy, przepływy on-chain). Silnik, Ledger sygnałów
   i rozliczenie są gotowe, żeby włączyć typ sygnału, gdy przejdzie strażnika.
