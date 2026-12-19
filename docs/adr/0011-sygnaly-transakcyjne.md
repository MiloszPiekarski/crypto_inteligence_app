# ADR-0011: Sygnały transakcyjne i plan transakcji

- **Status:** przyjęta (decyzja właściciela 13.12.2026: „robimy … daje zgody na wszystko
  w obrębie projektu”, „nie akceptuję wyników typu 50% pewności”; szczegóły wykonania:
  decyzje asystenta S1–S12 w roadmapie, sekcja „Ścieżka sygnałów”, zgoda ogólna właściciela
  13.12.2026)
- **Data:** 2026-12-13
- **Etap:** E19 (podetapy E19a, E19b, E19c; bramki G19a, G19b, G19c)
- **Źródło:** roadmapa (sekcja „Ścieżka sygnałów (od 13.12.2026)” i karta E19), `testy.md`
  sekcja 3b, `fundamenty.md` sekcja 0.5

## Kontekst

Ścieżka pracy (E4–E12d) jest zakończona. Raporty walk-forward pokazują uczciwie, że żaden
agent, model LightGBM ani fuzja nie przewiduje kierunku ceny w 24 h lepiej niż częstość
wzrostów (G7p, G8p, G9p: Brier 0,2497–0,2570 przy 0,2500). Dobrze skalibrowane są za to
przedziały zmienności (Ryzyko: pokrycie 89,1% przy celu 90%; fuzja q05–q95: 89,9%).

Właściciel zdefiniował 13.12.2026 cel aplikacji: osoba bez wiedzy o krypto (i zaawansowana)
wchodzi na stronę, dostaje dla każdej waluty konkretny plan („kup / sprzedaj to i to,
zamknij, gdy to i to”) i wykresy możliwej przyszłości ceny. Aplikacja jest na razie
wyłącznie na użytek właściciela; `app.goatcash.app` jest środowiskiem testowym, nie
produkcją. Dotychczasowe zakazy (tekst bez słów decyzyjnych, bez trybu rozkazującego,
„system nie podejmuje decyzji za użytkownika”) przestają obowiązywać.

Twardy warunek właściciela: **żadnych wyników „około 50% pewności”**. Sygnał, który nie
jest wyraźnie lepszy od rzutu monetą, nie jest pokazywany.

## Decyzja

1. **Silnik sygnałów (nowy moduł `goatcash.signals`, etap E19a).** Pytanie modelu zmienia
   się z „czy cena za 24 h wzrośnie” na „jeśli wejdę teraz, ze stopem i celem wyznaczonymi
   ze zmienności, co padnie pierwsze: cel, stop czy koniec czasu” (metoda trzech barier).
   Model: LightGBM osobno dla strony long i short, kalibracja izotoniczna, walk-forward
   z purgingiem i embargiem jak w E8. Cechy: 19 cech `fs-1p`, rangi przekrojowe par
   i kontekst BTC (później derywaty, E19c).
2. **Próg pewności i oczekiwanego wyniku (warunek właściciela).** Sygnał powstaje tylko,
   gdy jednocześnie: skalibrowana szansa „cel przed stopem” **≥ 60%** (próg `MIN_CONFIDENCE`
   w konfiguracji, nie niżej niż 60%), oczekiwany wynik po kosztach (prowizja i poślizg
   na wejściu i wyjściu) **> 0**, a typ sygnału ma status „potwierdzony” albo „testowy”
   (punkt 4). Poniżej progu strona pokazuje **„Brak sygnału”**, nigdy liczby w okolicy 50%.
   Ta sama zasada obejmuje ocenę łączną kierunku: wartość z reguły awaryjnej (częstość
   wzrostów) nie jest pokazywana jako „szansa wzrostu”, tylko jako „brak przewagi”.
3. **Plan transakcji (strateg, reguły).** Dla sygnału: kierunek (spot: kup; kontrakty:
   long albo short), strefa wejścia, stop (z kwantyli agenta Ryzyko / zmienności),
   cel 1 i cel 2, „zamknij najpóźniej” (horyzont modelu), warunek unieważnienia, wielkość
   pozycji z kapitału i ryzyka na transakcję użytkownika, oczekiwany wynik po kosztach,
   pewność, historia trafności typu sygnału. Limit pozycji skorelowanych (kilka sygnałów
   „kup” na altcoiny = jeden zakład na rynek).
4. **Strażnik przewagi (Forecast Ledger sygnałów).** Każdy sygnał, także niewykonany, jest
   zapisywany przed faktem i rozliczany (cel, stop, czas, unieważnienie; wynik po kosztach).
   Typ sygnału (strona, horyzont, bariery, wersja modelu) ma status: `testowy` (wyniki
   tylko z walk-forward) → `potwierdzony` (przewaga po kosztach także na żywo: co najmniej
   30 rozliczonych sygnałów, średni wynik > 0 i trafność ≥ 55%) → `wyłączony` (na żywo
   średni wynik ≤ 0 na ostatnich 30 albo trafność < 50%). Wyłączony typ nie wydaje sygnałów.
   Sygnały `testowe` są pokazywane z etykietą „testowy: jeszcze bez potwierdzenia na żywo”.
5. **Język tekstów.** Komunikaty, karty sygnałów i instrukcje mogą używać słów „kup”,
   „sprzedaj”, „zamknij”, „ustaw stop” i trybu rozkazującego. Kontrola języka (E9, E12)
   zostaje tylko jako kontrola integralności tekstu (znaki niewidoczne, litery udające
   łacinę). Informacja „To nie jest porada inwestycyjna” zostaje w stopce i w API
   (decyzja właściciela 13.12.2026: „informujemy, że to nie porada”). Teksty modeli
   językowych (Narrator, Adwokat, czat) nadal nie wydają rekomendacji kupna ani sprzedaży
   **same z siebie**: „kup/sprzedaj” pochodzi wyłącznie z silnika sygnałów, a od E19c
   Narrator opisuje aktywny sygnał (walidator: kierunek i liczby zgodne z sygnałem).
6. **Strona (E19b).** Karta „Plan transakcji” na stronie waluty (tryb początkujący:
   kroki na giełdzie; tryb zaawansowany: szanse cel/stop/czas, oczekiwany wynik, dlaczego),
   „Sygnały teraz” na stronie głównej, kolumna „Sygnał” w przeglądzie rynku, zakładka
   `/sygnaly` (dziennik sygnałów i wynik „gdybyś wykonywał każdy sygnał”), wykresy
   przyszłości (stożek 24 h / 7 dni, ścieżki symulowane, linie wejścia, stopu i celów
   z szansą dotknięcia), kalkulator stopu, ustawienia kapitału i ryzyka w Koncie.
7. **Dane i alerty (E19c).** Funding, open interest, likwidacje i basis z OKX i Bybit
   (dane zbierane od uruchomienia), agent Derywaty, alerty na Telegram (nowy sygnał,
   wejście, cel, stop, czas, unieważnienie) i poranny brief.
8. **Bot (E14) bez zmian w kolejności:** najpierw papierowe wykonanie sygnałów (Ledger),
   potem testnet; prawdziwe zlecenia uruchamia wyłącznie właściciel.

## Rozważane alternatywy

| Opcja                                                          | Za                                                                           | Przeciw                                                                             |
| -------------------------------------------------------------- | ---------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| Pokazywać kierunek 24 h z obecnej fuzji jako „kup/sprzedaj”    | gotowe od razu                                                               | wynik na poziomie rzutu monetą; po kosztach strata; sprzeczne z warunkiem „bez 50%” |
| Sygnały z LLM („zapytaj model, co kupić”)                      | efektowne                                                                    | modele językowe nie mają przewagi w liczbach; brak kalibracji i rozliczenia         |
| **Trzy bariery + kalibracja + próg ≥ 60% + strażnik przewagi** | pytanie zgodne z planem transakcji; milczy, gdy nie wie; uczciwe rozliczenie | sygnałów może być mało albo wcale; wymaga nowych danych, żeby było ich więcej       |
| Ranking przekrojowy jako jedyny sygnał                         | usuwa wspólny ruch rynku                                                     | nie daje stopu ani celu; zostaje jako cecha modelu                                  |

## Konsekwencje

- **Zyskujemy:** konkretny plan transakcji tam, gdzie model ma przewagę, i „Brak sygnału”
  wszędzie indziej; każdy sygnał rozliczony publicznie w dzienniku.
- **Tracimy:** zgodność z dosłownym tematem pracy inżynierskiej (punkt „system nie
  powinien podejmować decyzji inwestycyjnych”); właściciel przyjmuje to świadomie.
  Bramki G9p i G12p w częściach o słowach decyzyjnych zostają zastąpione (testy.md,
  sekcja 3b, „Zmiany bramek po ADR-0011”).
- **Ryzyko:** walk-forward może nie dać żadnego typu sygnału powyżej 60%. Wtedy strona
  pokazuje „Brak sygnału” dla wszystkich par, a priorytetem staje się E19c (nowe dane).
  Liczby z eksperymentu S0 są zapisane w `docs/praca/raport-sygnaly.md` bez upiększania.
- **Sprawdzenie, że decyzja była dobra:** dziennik sygnałów po 30 dniach na żywo: średni
  wynik po kosztach > 0 i trafność ≥ 55% dla typów `potwierdzonych`.

## Zmiany

- **19.12.2026 (decyzja S47, prośba właściciela „poprawność wyników ma być na poziomie 75% co
  najmniej”):** każda liczba i twierdzenie na stronie spełnia definicję z
  `docs/praca/plan-75.md`, pkt 1 (twierdzenie: trafność ≥ 78%, dolna granica ≥ 0,75, każdy
  wariant i rok, nietrywialność i przypisanie; prawdopodobieństwo: kalibracja ±3 pkt w koszykach;
  rozliczenie mechaniczne osobno). Progi z pkt 2 i 4 tego ADR (60%, 55%) zostają warunkiem
  minimalnym dla planu kierunkowego, a trafność typu musi dodatkowo spełnić definicję S47; przy
  niej sygnału kierunku dziś nie ma.
- **16.12.2026 (ADR-0012, W1, decyzja właściciela):** w Mózgu AI (etapy E20–E21) warunek
  z punktu 2 („żadnych wyników w okolicy 50% pewności”) realizuje zasada pewności
  przewagi: karta A/B tylko przy 5. percentylu oczekiwanego wyniku po kosztach > 0, czyli
  pewności, że przewaga istnieje, ≥ 95%; trafność pojedynczych transakcji jest pokazywana
  tylko jako fakt historyczny, nie jako „pewność”. Sygnały E19 (moduł `signals`) zostają
  przy progu 60% z punktu 2.
