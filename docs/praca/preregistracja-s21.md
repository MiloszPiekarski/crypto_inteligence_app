# Preregistracja S21: premia za zmienność w opcjach Deribit (sprzedaż put na miesiąc)

Zapisane 17.12.2026, przed pobraniem danych historycznych opcji i przed kodem eksperymentu
(decyzja S39). Commit z tym plikiem jest dowodem chwili zapisu. Parametrów nie zmieniamy po
zobaczeniu wyników; każda zmiana to nowa wersja i nowa pozycja w rodzinie.

Prośba właściciela 17.12.2026: „dalej, rób S21”. Wcześniej: „kup / sprzedaj … MA BYĆ WYSOKA
PEWNOŚĆ”, „NIE MA, ŻE SIĘ NIE DA”.

## Skąd hipoteza

- **Kierunek ceny nie dał przewagi.** S0, S7, S15 i S19 (226 konfiguracji) nie znalazły
  przewagi kierunku z darmowych danych po kosztach.
- **Premia kontraktów kwartalnych jest dziś za niska.** S12a daje zysk w 100% wejść przy
  premii po kosztach ≥ 5% rocznie. Pomiar 17.12.2026: Binance, OKX i Deribit mają premię
  ok. 2,5–4% rocznie przed kosztami, więc „Brak sygnału”.
- **Opcje to rodzina, której jeszcze nie sprawdzaliśmy.** Literatura opisuje w opcjach na
  BTC i ETH dużą premię za zmienność (np. Alexander i Imeraj 2021, „The Bitcoin VIX and Its
  Variance Risk Premium”): zmienność implikowana jest średnio wyższa od
  zrealizowanej, więc sprzedawca opcji zarabia średnio, a traci rzadko i dużo. Przyczyna
  ekonomiczna: kupujący płacą za ochronę przed krachem (ubezpieczenie). Trafność takiej
  strategii jest z natury wysoka; pytanie brzmi, czy rzadkie duże straty nie zjadają zysku
  i czy dolna granica wyniku jest > 0 (zasada W1).
- **Dane są prawdziwe, nie modelowe.** Tardis.dev udostępnia bez klucza pełny łańcuch opcji
  Deribit (`options_chain`: bid, ask, IV, delta) za pierwszy dzień każdego miesiąca. Deribit
  podaje historyczne ceny rozliczenia (`public/get_delivery_prices`). Sprzedajemy więc po
  prawdziwej cenie bid z tamtej chwili, bez wyceny modelem Blacka-Scholesa.

## Decyzja i transakcja (wszystkie 6 hipotez)

- **Chwila decyzji:** pierwszy dzień miesiąca, 00:01:00 UTC. Dla każdej opcji liczy się
  ostatni rekord `options_chain` z czasem giełdy (`timestamp`) ≤ 00:01:00. Rekordy
  późniejsze nie są czytane.
- **Termin:** z terminów notowanych w chwili decyzji dla danego aktywa: najpóźniejszy, który
  wypada w tym samym miesiącu kalendarzowym (miesięczny termin Deribit, ostatni piątek
  miesiąca, 21–30 dni). Gdy takiego nie ma, w tym miesiącu brak obserwacji.
- **Opcja:** put tego terminu z bid > 0, `bid_amount` > 0 i znaną deltą, o delcie
  najbliższej −δ. Przy remisie niższa cena wykonania.
- **Sprzedaż:** 1 kontrakt (1 BTC albo 1 ETH) po cenie bid (w monecie), zabezpieczony
  gotówką równą cenie wykonania K w USD. Premia w USD = bid × `underlying_price` z tego
  samego rekordu.
- **Rozliczenie:** cena dostawy Deribit S_T (`btc_usd` albo `eth_usd`) z dnia terminu.
  Strata w USD = max(K − S_T, 0).
- **Koszty (wszystkie po stronie ostrożnej):**
  - opłata za transakcję: min(0,0004; 0,125 × bid) monety × `underlying_price` (najwyższa
    stawka z lat 2019–2026);
  - opłata za rozliczenie przy wykonaniu: min(0,00015; 0,125 × (K − S_T) / S_T) monety × S_T;
  - zamiana monety na USD i z powrotem: 0,1% od premii i 0,1% od straty;
  - odsetki od zabezpieczenia: 0 (ostrożnie).
- **Wynik:** wynik netto = (premia × 0,999 − opłata za transakcję − strata × 1,001 − opłata
  za rozliczenie) / K, czyli zwrot od zabezpieczenia w miesiącu. Trafienie: wynik > 0.

## Rodzina (m = 6)

| Hipoteza | Aktywo | δ    |
| -------- | ------ | ---- |
| O1       | BTC    | 0,10 |
| O2       | BTC    | 0,25 |
| O3       | BTC    | 0,40 |
| O4       | ETH    | 0,10 |
| O5       | ETH    | 0,25 |
| O6       | ETH    | 0,40 |

Bez wyboru na części danych: wszystkie 6 hipotez są ustalone z góry (delty z literatury
i praktyki sprzedaży opcji), więc każda jest testowana na całym oknie, a korekta Holma
obejmuje wszystkie 6.

## Okno i kryteria

- **Okno:** decyzje od 2019-04-01 do 2026-11-01 włącznie (do 92 miesięcy na hipotezę).
  Decyzja 2026-12-01 ma termin 25.12.2026, jeszcze nierozliczony, więc nie wchodzi.
- **Statystyka:**
  - średnia wyniku netto;
  - p jednostronne z bootstrapu stacjonarnego (średni blok 3 miesiące, 10 000 losowań,
    ziarno 21), tak jak w S19;
  - Holm na m = 6;
  - 5. percentyl średniej z bootstrapu;
  - trafność z przedziałem Wilsona;
  - średnia wygrana, średnia strata, najgorszy miesiąc;
  - wynik w każdym roku.
- **Hipoteza przechodzi, gdy spełnia wszystko:**
  - n ≥ 30;
  - p po Holmie < 0,05;
  - 5. percentyl > 0 (W1);
  - trafność ≥ 60%;
  - średnia > 0 w każdym z lat 2024, 2025 i 2026 (stabilność w ostatnich latach, jak S19).
- **Co dalej przy wyniku:**
  - Przechodzi → osobna preregistracja trybu cienia (H4, krok S22) z danymi Deribit na
    żywo (publiczne API) i dopiero potem możliwy plan „sprzedaj opcję put” na stronie,
    z ryzykiem pokazanym wprost (średnia strata, najgorszy miesiąc).
  - Nie przechodzi → raport z liczbami i „Brak sygnału”.

## Kontrole poprawności (przed raportem)

- Brak zaglądania w przyszłość: wybór opcji z łańcucha obciętego do 00:01:00 jest taki sam
  jak z rekordów zapisanych później w tym samym pliku (rekordy po 00:01 nie wpływają na
  decyzję).
- Wynik obserwacji, opłaty i limity 12,5% policzone ręcznie w teście na syntetycznym
  łańcuchu.
- Co najmniej dwie hipotezy policzone drugim, niezależnym kodem prosto z surowych plików
  i zgodne co do cyfry.
- Kontrola danych: liczba miesięcy z obserwacją na hipotezę, miesiące bez terminu albo bez
  ceny dostawy wypisane w raporcie, sumy SHA-256 wyciągów z łańcucha w `wynik.json`. Surowe
  dane Tardis nie trafiają do repozytorium (licencja dostawcy); każdy może je pobrać
  skryptem.

## Uczciwe zastrzeżenia (z góry)

- Sprzedaż put to zakład, że cena nie spadnie mocno w ciągu miesiąca. Przy krachu (03.2020,
  05.2021, 06.2022, 11.2022) strata może zjeść zysk z wielu miesięcy, dlatego kryterium to
  dolna granica średniej, a nie trafność.
- Bid z pierwszej minuty doby to cena dla małego zlecenia; większe zlecenie dostałoby
  gorszą cenę.
- Zabezpieczenie gotówką bez dźwigni: wynik to zwrot od pełnej ceny wykonania, więc
  miesięczne liczby będą małe (ułamki procenta przy δ 0,10).

## Wersja 2 (poprawka 17.12.2026, przed pobraniem danych wersji 2 i przed kodem; decyzja S40)

**Dlaczego poprawka.** Wersja 1 nie może się wykonać.

- Darmowy dostęp Tardis zatrzymał pobieranie po 3 plikach (2019-04, 2019-05, 2019-06).
- Odpowiedź to HTTP 429 z kodem 277: „This account has reached its data transfer limit”, `retryAfterSeconds` 2 586 620, czyli około 30 dni.
- Z tych 3 plików nie policzono żadnego wyniku. Wersja 1 zostaje w rodzinie jako niewykonana: brak danych, nie wynik.
- Darmowe API historyczne Deribit (`history.deribit.com`, `public/get_last_trades_by_currency_and_time`, `include_old=true`) podaje prawdziwe transakcje opcji z ceną, IV, `index_price` i kierunkiem strony biorącej. Dane sięgają około 2 lat wstecz: pierwszy dzień z danymi to 2024-11-21, sprawdzone 17.12.2026 dla BTC i ETH.
- Przy jednym terminie miesięcznym dałoby to około 24 obserwacji, czyli mniej niż n ≥ 30. Dlatego wersja 2 sprzedaje opcje tygodniowe: około 106 tygodni.
- Przed zapisem tej wersji sprawdzono tylko dostępność i płynność: liczbę transakcji i ceny wykonania w 3 przykładowych oknach. Nie sprawdzano żadnych cen rozliczenia ani wyników.

**Decyzja i transakcja (6 hipotez O1v2–O6v2: BTC, ETH × δ 0,10, 0,25, 0,40):**

- **Tydzień:**
  - każdy piątek F o 08:00 UTC, czyli moment wygaśnięcia opcji tygodniowych Deribit;
  - okno wejścia W = [F 08:00:00, F 09:00:00) UTC;
  - termin: put wygasający w F + 7 dni o 08:00 UTC (data w nazwie instrumentu).
- **Wejście:** najwcześniejsza w W transakcja z `direction = sell`, czyli strona biorąca sprzedała po cenie bid, na put tego terminu, której delta Blacka-Scholesa spełnia |Δ + δ| ≤ 0,05. Remis czasu: niższa cena wykonania. Remis czasu i ceny wykonania (doprecyzowanie po recenzji, 17.12.2026, bez wpływu na regułę): wcześniejsza transakcja według `trade_seq`.
  - Delta: Δ = N(d1) − 1.
  - Parametry: S = `index_price` transakcji, σ = `iv`/100 transakcji, τ = (termin − czas transakcji) / 365 dni, r = 0.
  - Gdy takiej transakcji nie ma, w tym tygodniu brak obserwacji (wypisany w raporcie).
  - Używane są tylko transakcje z W. Transakcje po wejściu nie wpływają na wybór.
- **Sprzedaż i rozliczenie** jak w wersji 1:
  - cena = `price` transakcji (w monecie), U = `index_price` tej transakcji;
  - zabezpieczenie gotówką K;
  - S_T = cena dostawy Deribit z dnia F + 7.
- **Koszty i wynik:** bez zmian względem wersji 1 (te same wzory i stawki, po stronie ostrożnej).

**Okno i kryteria:**

- **Okno:** piątki F od 2024-11-22 do 2026-12-04 włącznie. Ostatni termin to 2026-12-11, który jest już rozliczony.
- **Statystyka:** jak w wersji 1, z dwiema różnicami:
  - bootstrap stacjonarny ze średnim blokiem 4 tygodnie (B 10 000, ziarno 21);
  - Holm na m = 6 (hipotezy v2).
- **Przechodzi**, gdy spełnione są wszystkie warunki:
  - n ≥ 30;
  - p po Holmie < 0,05;
  - 5. percentyl średniej > 0 (W1);
  - trafność ≥ 60%;
  - średnia > 0 w każdym z lat 2025 i 2026 (według daty wejścia). Rok 2024 ma tylko kilka tygodni, więc jest raportowany, ale nie wymagany.
- **Co dalej:** bez zmian (przechodzi → S22, tryb cienia; nie → „Brak sygnału”).

**Kontrole:** jak w wersji 1, plus:

- delta z transakcji sprawdzona ręcznie w teście;
- brak zaglądania w przyszłość: transakcje po W albo po wejściu nie zmieniają wyboru;
- dwie hipotezy przeliczone niezależnym kodem;
- surowe transakcje z SHA-256 w `wynik.json`;
- dane Deribit poza repozytorium, do odtworzenia skryptem. Okno API przesuwa się w czasie, więc sumy SHA-256 dokumentują dokładnie użyte dane.

**Zastrzeżenia wersji 2 (z góry):**

- Około 2 lat to jeden cykl rynku. Wynik nie mówi, jak strategia przeszłaby krachy z lat 2020–2022.
- Cena transakcji strony biorącej to prawdziwe wykonanie dla małego zlecenia, ale nie gwarancja, że to samo zlecenie wykonałoby się jeszcze raz.
- Delta liczona z IV transakcji i indeksu (bez kontraktu terminowego) może się różnić od delty giełdy o ułamki setnych.
