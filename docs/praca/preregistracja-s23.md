# Preregistracja S23: plan zakresu z granic dotknięcia (zlecenia z limitem), decyzja S42

Zapisane 18.12.2026, **przed** kodem i przed jakimkolwiek wynikiem transakcji. Granice
dotknięcia „w ciągu 24 h ani razu poniżej X / powyżej Y” znamy z S10a (pokrycie ok. 90%
i 95%, `docs/praca/raport-sygnaly-s10.md`). Nikt w projekcie nie liczył, co daje
**transakcja** przy tych granicach, i tego nie sprawdzałem przed zapisem.

Dowodem chwili zapisu jest commit z tym plikiem. Poprzedza on commit z kodem
`ml/sygnaly/s23_zakres.py` i commit z raportem. Po zobaczeniu wyników nie zmieniamy
poziomów, okna, kosztów ani kryteriów. Każda zmiana to nowa rodzina z nową datą, a ta
rodzina zostaje w rejestrze prób.

## Skąd ten krok

Prośba właściciela 18.12.2026: „dalej, nie przerywaj”. Decyzja asystenta, zgoda ogólna
właściciela 13.12.2026.

Badanie literatury (`docs/praca/badanie-kierunek-ai.md`, lista eksperymentów) ustawiło
„pasma conformal jako plan zakresu” na 3. miejscu, z oceną „wysoka szansa dla pokrycia,
nieznana dla zysku”. Pozycje 1, 2, 4, 5, 7 i 8 z tej listy są już sprawdzone (S9, S11, S12,
S16, S19, S20). Ta jedna została.

**Przyczyna ekonomiczna:** dostarczanie płynności. Kto stoi ze zleceniem kupna daleko pod
ceną, kupuje od zmuszonych do sprzedaży (zamknięcia pozycji z dźwignią, kaskady likwidacji)
i dostaje za to premię, gdy cena wraca. Granica dotknięcia mówi, jak daleko jest „daleko”
przy bieżących wahaniach. Ryzyko: cena przebija granicę, bo zaczyna się trend, i nie wraca.
Wynik po kosztach rozstrzyga, która siła przeważa.

Ceny 20 par z lat 2021–2026 były już używane w S10, S15 i S19 (inne reguły). Korekta Holma
działa w obrębie tej rodziny, a rejestr wszystkich prób programu jest w raportach S15, S19,
S21 i S22.

## Dane

- **Świece:** `bn_<PARA>USDT.json` z katalogu S15 (Binance spot, 1 h, 20 par, od 2019 r.
  do 16.12.2026 11:00 UTC), te same pliki co w S19 i S22.
- **Granice dotknięcia:** dokładnie procedura produkcyjna z S10a, funkcje
  `ml/sygnaly/pasma_conformal.py` bez zmian:
  - `cases(świece, hours=24, step_h=6)`: σ_EWMA (λ = 0,94), koszyk wahań r, z_min i z_max;
  - kwantyl dla chwili t tylko z przypadków **tego samego koszyka**, których wynik był
    znany najpóźniej w t, z ostatnich 730 dni, wszystkich par (`calibration_mask`);
    co najmniej 500 przypadków (`MIN_CAL`), inaczej brak decyzji;
  - **dolna granica** poziomu a: L = C_t · exp(q · σ · √24), q = kwantyl (1 − a) z z_min;
  - **górna granica** poziomu a: U = C_t · exp(q · σ · √24), q = kwantyl a z z_max;
  - C_t to zamknięcie świecy otwartej o t − 1 h (ostatniej zamkniętej przed decyzją);
  - kwantyl: `numpy.quantile`, interpolacja liniowa (jak w S10a).

## Plan transakcji

- **Decyzja** codziennie o 00:00 UTC dnia D, dla każdej pary z ważnym przypadkiem.
- **Okno** zlecenia i transakcji: świece otwarte od D 00:00 do D 23:00 (24 świece).
- **Long przy dolnej granicy:**
  - zlecenie kupna z limitem po L;
  - wypełnienie w pierwszej świecy j okna, której dołek jest **ściśle** niższy niż L
    (samo dotknięcie nie wystarcza); cena wejścia = min(L, otwarcie świecy j);
  - zlecenie sprzedaży z limitem po C_t, aktywne od świecy j + 1 (w świecy wejścia nie
    zakładamy powrotu, bo nie znamy kolejności w świecy); wyjście w pierwszej świecy k > j,
    której szczyt jest ściśle wyższy niż C_t, po cenie max(C_t, otwarcie świecy k);
  - bez powrotu: wyjście po zamknięciu ostatniej świecy okna (D 23:00, czyli o D + 1 00:00);
  - zwrot = cena wyjścia / cena wejścia − 1;
  - stopu ceny nie ma: rolę stopu pełni koniec okna (najwyżej 24 h w pozycji). Lista
    w badaniu mówiła o „celu i stopie z pasm”; jeden cel (C_t) i jedno wyjście czasowe dają
    rodzinę 4 hipotez zamiast kilkunastu kombinacji celu i stopu.
- **Short przy górnej granicy:** lustrzanie: sprzedaż z limitem po U (szczyt ściśle wyżej
  niż U, cena max(U, otwarcie)), odkup z limitem po C_t od świecy j + 1 (dołek ściśle
  niżej niż C_t, cena min(C_t, otwarcie)), inaczej po zamknięciu okna; zwrot = cena
  wejścia / cena wyjścia − 1.
- **Koszt:** 0,20% za całą transakcję. To więcej niż prowizje zleceń z limitem (0,02% za
  stronę) i rynkowych (0,05–0,10%), z zapasem na poślizg i na funding kontraktu przy
  krótkiej pozycji (najwyżej 3 rozliczenia w oknie). Raport poda też wynik przy 0,30%
  (tylko informacyjnie, bez wpływu na zaliczenie).
- **Obserwacja = dzień D:** średni wynik po kosztach wszystkich par, w których zlecenie
  wypełniło się tego dnia (równe wagi). Dzień bez wypełnienia nie jest obserwacją. Okna
  kolejnych dni się nie nakładają.
- **Okres:** decyzje od 2021-01-01 (kalibracja ma wtedy blisko 2 lata przypadków) do
  ostatniego okna zamkniętego najpóźniej 16.12.2026 11:00 UTC. Nie ma okresu wyboru, bo
  żaden parametr nie jest dobierany na danych.

## Hipotezy (rodzina m = 4)

| Nr  | Strona | Poziom granicy (pewność „ani razu poza” z S10a) |
| --- | ------ | ----------------------------------------------- |
| R1  | long   | dolna granica 90%                               |
| R2  | long   | dolna granica 95%                               |
| R3  | short  | górna granica 90%                               |
| R4  | short  | górna granica 95%                               |

## Statystyka i warunek zaliczenia

Tak samo jak w S22:

- bootstrap stacjonarny (średni blok 5 obserwacji, B = 10 000, ziarno 23), funkcja
  `bootstrap_means` z S19;
- p jednostronne (H0: średni wynik ≤ 0); p5 = 5. percentyl średnich z bootstrapu (W1);
- Holm na m = 4;
- **hipoteza przechodzi tylko, gdy jednocześnie:** n ≥ 30, p Holma < 0,05, p5 > 0,
  trafność (wynik dnia > 0) ≥ 60%, średni wynik > 0 w każdym roku kalendarzowym
  z co najmniej 5 obserwacjami.

Raport poda też: liczbę wypełnionych zleceń, odsetek wyjść z limitem (powrót do C_t),
średnią wygraną i stratę oraz najgorszy dzień.

## Co się stanie z wynikiem

- **Hipoteza przechodzi:** trafia do trybu cienia (osobna preregistracja, jak S20) i nie
  staje się od razu sygnałem. Sygnałem zostanie po potwierdzeniu na żywo, decyzji
  właściciela i niezależnej recenzji (ADR-0011, zasady S16).
- **Żadna nie przechodzi:** „Brak sygnału”. Wynik raportujemy uczciwie w
  `docs/praca/raport-sygnaly-s23.md` i w sekcji „Co sprawdziliśmy” na `/sygnaly`.

## Kontrole poprawności (przed raportem)

- Test braku zaglądania w przyszłość: zmiana świec od chwili D w górę nie zmienia granic
  z dnia D; zmiana świec po oknie nie zmienia wyniku dnia D.
- Wypełnienie, powrót i wyjście policzone ręcznie na małym przykładzie (z luką na otwarciu).
- Niezależne przeliczenie wszystkich czterech hipotez osobnym skryptem, zgodne co do
  obserwacji.
- Mutacje warunków brzegowych: `<` zamiast `≤` przy wypełnieniu, powrót w świecy wejścia,
  kwantyl z koszyka innego niż bieżący, kalibracja z przypadkami o wyniku nieznanym w t.
