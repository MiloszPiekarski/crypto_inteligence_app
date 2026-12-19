# Raport S19: fabryka kandydatów kierunku. Żaden nie przechodzi, jeden jest blisko

17.12.2026, decyzja S37, preregistracja `docs/praca/preregistracja-s19.md`. Commity:
preregistracja `cfa0f43`, kod `d0d6671`, wynik w tym commicie. Kod
`ml/sygnaly/s19_fabryka.py`, testy poprawności
`services/platform/tests/signals/test_signals_s19_research.py`, wszystkie liczby
w `docs/praca/raport-sygnaly-s19/wynik.json` (rejestr 226 prób, zwycięzcy, test).

## Wynik w jednym zdaniu

Z 13 rodzin i 226 konfiguracji na darmowych danych godzinowych (2019–2026, 20 par) żaden
kandydat nie spełnia warunków z preregistracji. Strona dalej mówi „Brak sygnału” dla
kierunku. Najbliżej jest jedna rodzina z przyczyną ekonomiczną (F11, nagły wzrost podaży
stablecoinów → kup BTC i ETH na 7 dni). Jest dodatnia w każdym roku obu okien, ale ma za
mało obserwacji, żeby przejść korektę na liczbę prób.

## Okno wyboru (2019-07 – 2023): tyle, ile daje przypadek

- Wynik ma 220 z 226 konfiguracji (n ≥ 30). Średnią po kosztach powyżej zera ma 59 z nich.
- Statystykę t > 2 mają tylko 2 konfiguracje, a t > 3 żadna. Bez żadnej przewagi przy
  220 próbach spodziewalibyśmy się kilku wyników t > 2 z samego przypadku.
- **F5 (ranking fundingu)** nie ma kandydata: najlepsza konfiguracja ma t = −0,06.

| Rodzina                | Zwycięzca wyboru                               | t wyboru | n   | Średnio po kosztach | Trafność |
| ---------------------- | ---------------------------------------------- | -------- | --- | ------------------- | -------- |
| F1 ranking zwrotu      | 28 dni, trzymaj 3 dni, podąża                  | 1,37     | 548 | +0,19%              | 50,0%    |
| F2 trend jednej pary   | 28 dni, 7 dni, tylko long                      | 1,91     | 222 | +1,73%              | 54,1%    |
| F3 BTC prowadzi alty   | ruch 4 h, z 1,5, 24 h, przeciw                 | 0,02     | 603 | +0,00%              | 50,2%    |
| F4 przesadny ruch      | spadek z 2, wolumen ×1,5, 72 h, long           | 0,11     | 145 | +0,08%              | 50,3%    |
| F6 ranking premii      | 3 dni, 7 dni, podąża                           | 0,13     | 103 | +0,04%              | 42,7%    |
| F7 przewaga kupujących | 3 dni, 7 dni, podąża                           | 1,62     | 231 | +0,60%              | 47,6%    |
| F8 wybicie z zakresu   | 20 dni, tylko long, 3 dni                      | 2,01     | 218 | +1,43%              | 49,5%    |
| F9 dzień tygodnia      | środa, long                                    | 0,90     | 235 | +0,26%              | 52,8%    |
| F10 strach i chciwość  | ≥ 75, podąża (long), 7 dni                     | 1,42     | 40  | +2,92%              | 57,5%    |
| F11 podaż stablecoinów | wzrost z 30 dni w górnym kwintylu, long, 7 dni | 2,45     | 43  | +3,22%              | 65,1%    |
| F12 premia Coinbase    | 1 h, z 1,5, podąża, 72 h                       | 1,20     | 296 | +0,43%              | 49,0%    |
| F13 napływ na giełdy   | z 2,5, przeciw napływowi, 1 dzień              | 1,43     | 132 | +0,59%              | 49,2%    |

## Okno testu (2024-01 – 2026-12-16): m = 13 (12 rodzin + portfel P)

| Kandydat | n   | Trafność (Wilson 95%) | Średnio po kosztach | p     | p Holma | 5. percentyl | 2024   | 2025   | 2026   |
| -------- | --- | --------------------- | ------------------- | ----- | ------- | ------------ | ------ | ------ | ------ |
| F1       | 359 | 40,9%                 | −0,43%              | 0,999 | 1       | −0,62%       | −0,33% | −0,48% | −0,47% |
| F2       | 143 | 42,7%                 | −0,51%              | 0,71  | 1       | −1,98%       | +1,95% | −1,53% | −2,38% |
| F3       | 587 | 47,2%                 | −0,31%              | 0,98  | 1       | −0,56%       | −0,63% | −0,08% | −0,20% |
| F4       | 150 | 40,7%                 | −0,38%              | 0,73  | 1       | −1,34%       | +0,32% | +0,81% | −1,97% |
| F6       | 154 | 43,5%                 | −0,55%              | 0,97  | 1       | −1,04%       | −0,53% | −0,89% | −0,21% |
| F7       | 154 | 50,0%                 | −0,15%              | 0,76  | 1       | −0,52%       | −0,19% | +0,30% | −0,58% |
| F8       | 169 | 45,6%                 | +0,15%              | 0,38  | 1       | −0,77%       | +0,87% | −0,83% | +0,13% |
| F9       | 154 | 48,7%                 | +0,26%              | 0,14  | 1       | −0,13%       | +0,30% | +0,60% | −0,13% |
| F10      | 30  | 53,3%                 | +0,50%              | 0,35  | 1       | −1,62%       | +1,99% | −2,90% | −3,62% |
| **F11**  | 38  | **57,9%** (42–72%)    | **+1,82%**          | 0,052 | 0,68    | **+0,07%**   | +1,89% | +1,67% | +1,40% |
| F12      | 250 | 50,4%                 | +0,47%              | 0,075 | 0,90    | −0,06%       | +0,42% | +0,21% | +0,77% |
| F13      | 68  | 50,0%                 | −0,28%              | 0,79  | 1       | −0,81%       | −0,15% | −0,60% | −0,15% |
| P        | 983 | 44,3%                 | −0,21%              | 0,96  | 1       | −0,41%       | +0,06% | −0,31% | −0,38% |

Warunki z preregistracji (Holm < 0,05, 5. percentyl > 0, każdy rok > 0, n ≥ 30) spełnia
**0 z 13** kandydatów.

## Co to znaczy

1. **Kierunek z darmowych danych godzinowych nie ma przewagi po kosztach.** To już
   czwarte, najszersze potwierdzenie wyniku S0, S7 i S15, tym razem na rodzinach z przyczyną
   ekonomiczną i z regułami, a nie modelem. Koszt 0,30% na nogę zjada wszystkie efekty
   rankingów i reguł dziennych. Momentum przekrojowe z literatury (F1) jest w 2024–2026
   ujemne w każdym roku, zgodnie z przebiegiem H1 z 16.12.2026.
2. **Portfel słabych przewag (P, dźwignia 4 z M31) nie pomaga, gdy składniki nie mają
   przewagi.** Średnia 12 zwycięzców jest ujemna (−0,21% na dzień zamknięcia).
3. **F11 to jedyny trwały ślad.** Po nagłym wzroście podaży stablecoinów (30 dni, górny
   kwintyl z roku) BTC i ETH przez 7 dni rosły:
   - w wyborze: 43 razy, 65% trafionych, średnio +3,2%;
   - w teście: 38 razy, 58% trafionych, średnio +1,8%;
   - dodatnio w każdym roku 2024–2026.

   Przyczyna ekonomiczna jest prosta: nowe dolary na giełdach szukają kupna. Przy 13
   obserwacjach rocznie korekta na 13 kandydatów wymagałaby jednak p < 0,004, a jest 0,052.
   Historia nie dowodzi więc przewagi ani nie pozwala jej wykluczyć. Trafność 58% jest
   poniżej progu właściciela (60%), a przedział 42–72% jest szeroki.
4. **F12** (premia Coinbase, podążaj 72 h) ma dodatni wynik w każdym roku, ale trafność 50%
   i 5. percentyl poniżej zera. To przewaga typu „mało trafień, duże wygrane”: nie spełnia
   warunku E19 i nie przechodzi W1.

## Sprawdzenie, że liczby są prawdziwe

- **Rodzina zgodna z preregistracją:** test sprawdza, że jest 13 rodzin i 226 konfiguracji
  (liczności rodzin jak w tabeli preregistracji).
- **Brak zaglądania w przyszłość:**
  - Nogi każdej z 226 konfiguracji, policzone z danych obciętych w chwili decyzji, są
    identyczne jak z pełnych danych (5 chwil, w tym środek dnia i przejście doby). Dane
    dzienne obcięte według reguł D − 1 i D − 2.
  - Wstrzyknięcie przecieku (zwrot bez opóźnienia, strach i chciwość z dnia decyzji)
    wywraca test.
- **Wynik i koszt** policzone ręcznie w teście. Na prawdziwych danych dwa wyniki policzyłem
  osobnym, niezależnym kodem prosto z surowych plików i zgadzają się co do cyfry:
  - F9: 154 obserwacje, +0,2647%, 48,7%;
  - F11: 38 obserwacji, +1,8216%, 57,9%, lata +1,89%, +1,67%, +1,40%.
- **Statystyka:** Holm, Wilson i bootstrap stacjonarny sprawdzone na przypadkach znanych
  z góry. Brak nakładania i embargo okna wyboru też są w testach.

## Następny krok (rekomendacja)

Uczciwa droga do sygnału kierunku idzie teraz przez dane na żywo, nie przez kolejne
przeszukiwanie historii:

1. **F11 do trybu cienia jako H3** (nowa preregistracja, osobny krok S20). Dane są już
   w bazie: ingest S17 zbiera podaż stablecoinów, a świece BTC i ETH mamy. Trzy uczciwe
   zastrzeżenia:
   - na stronie pojawi się dopiero wtedy, gdy na żywo potwierdzi trafność ≥ 60%
     i wynik > 0;
   - przy ok. 13 decyzjach rocznie potrwa to latami;
   - historia go nie dowodzi.
2. **Rodziny na danych minutowych i arkuszu z własnego zapisu (M1, działa od 16.12.2026)**:
   przepływ zleceń, likwidacje i różnice między giełdami na żywo. Tych danych nie da się
   pobrać wstecz, więc to jedyne źródło informacji, którego S0–S19 jeszcze nie sprawdziły
   (fabryka E21 według M31).
3. **„Kup / sprzedaj” z wysoką i prawdziwą pewnością już działa** tam, gdzie zysk wynika
   ze struktury rynku, a nie z prognozy: kontrakty kwartalne (S12a: kup spot, sprzedaj
   kontrakt, zysk w 100% z 1764 wejść w teście).
