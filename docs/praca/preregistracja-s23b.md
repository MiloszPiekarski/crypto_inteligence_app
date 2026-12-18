# Preregistracja S23b: potwierdzenie planu zakresu R2 na danych z przyszłości, decyzja S43

Zapisane 18.12.2026, po wyniku S23 (`docs/praca/raport-sygnaly-s23.md`), **przed**
powstaniem danych, na których ten test się odbędzie: świece od 17.12.2026 00:00 UTC jeszcze
nie istnieją albo (17–18.12) nikt ich nie liczył tą metodą. Dowodem chwili zapisu jest commit
z tym plikiem.

## Skąd ten krok

S23 dał wynik niejednoznaczny:

- R1 i R2 (kupno z limitem na dolnej granicy dotknięcia 90% i 95%) formalnie spełniają warunek
  z preregistracji S23;
- niezależna kontrola pokazała, że miara z preregistracji (dzień = średnia par z wypełnieniem)
  waży transakcje przez 1/n, a n jest znane dopiero po końcu dnia, więc takiego portfela nie
  da się prowadzić;
- w mierze, którą da się prowadzić (kapitał 1/N na parę), 2026 r. jest ujemny, a przy
  ostrożniejszym wypełnieniu (zapas 0,5%) 5. percentyl jest poniżej zera.

Dlatego S23 kończy się „Brakiem sygnału”, a jedynym uczciwym sprawdzeniem jest test na
danych, których nikt jeszcze nie widział. Dla świec giełdowych nie potrzeba do tego workera:
świece Binance się nie zmieniają, a decyzja zależy tylko od świec sprzed niej, więc wynik
policzony później tym samym kodem jest taki sam jak zapis na żywo.

Wybieramy jedną hipotezę, R2: ma większy zapas niż R1 przy ostrożnym wypełnieniu
(+0,60% na transakcję zamiast +0,13%) i przetrwała dołożenie 18 monet upadłych
i wycofanych. Shorty (R3, R4) tracą na transakcję, więc odpadają.

Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.

## Test

- **Kod bez zmian:** `ml/sygnaly/s23_zakres.py` (granice, plan R2, koszt 0,20%)
  i `ml/sygnaly/s23_dodatkowe.py` (miary na transakcję i 1/N), w wersji z commitu raportu S23.
  Zmienia się tylko okres: stała `START` = 2026-12-17 00:00 UTC, `EXIT_MAX` = 2027-08-01
  00:00 UTC.
- **Dane:** świece 1 h Binance tych samych 20 par co w S15, pobrane po 01.08.2027 funkcją
  `binance` z `ml/sygnaly/dane_s15.py`. Kalibracja granic korzysta, jak zawsze, z 730 dni
  przed każdą decyzją (także sprzed 17.12.2026).
- **Miara rozstrzygająca:** kapitał 1/N (N = liczba par z decyzją danego dnia, znana
  o 00:00), dzień z co najmniej jednym wypełnieniem jest obserwacją.
- **Warunek potwierdzenia (wszystkie naraz):**
  - co najmniej 30 dni z wypełnieniem (gdy mniej, test przedłużamy o kolejne pełne miesiące
    do osiągnięcia 30, bez zaglądania w wynik przed tym progiem);
  - 5. percentyl średniej dnia z bootstrapu stacjonarnego (blok 5, B = 10 000, ziarno 23) > 0;
  - trafność dni > 0 co najmniej 60%;
  - średni wynik na transakcję > 0 także przy zapasie 0,5% (ostrożne wypełnienie).
- **Jedna hipoteza, bez korekty** (m = 1); rejestr prób programu jest w raportach S15–S23.

## Co się stanie z wynikiem

- **Potwierdzone:** R2 przechodzi do trybu cienia na żywo z zapisem decyzji (jak S20)
  i dopiero potem, po decyzji właściciela i niezależnej recenzji, może stać się sygnałem
  „kup z limitem po X, sprzedaj po Y albo po 24 h”.
- **Niepotwierdzone:** R2 trafia do rejestru prób jako przewaga, która zniknęła; kierunek
  „plan zakresu” zamykamy.
