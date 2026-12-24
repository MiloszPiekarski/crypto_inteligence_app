# ADR-0014: Biurko AI: strażnik i mózg na żywo przed dowodem przewagi

- **Status:** przyjęta 23.12.2026. Właściciel, pytany o D1 i D2 („Czy zaczynam strażnika ryzyka
  i biurko na wirtualnych pieniądzach, zanim mamy dowód przewagi?”): „Zaczynaj oba”. Zmienia
  ADR-0012 tylko w kolejności startu M4 i w trybie cienia; reszta ADR-0012 bez zmian.
- **Data:** 2026-12-23
- **Etap:** E21 (M4–M6), pośrednio E20b, E20c i E14
- **Źródło:** prośba właściciela z 23.12.2026 ze zdjęciami; opis, mapa i plan BA0–BA9:
  [`docs/mozg-ai/biurko-ai.md`](../mozg-ai/biurko-ai.md)

## Kontekst

Właściciel chce, żeby aplikacja działała jak systemy ze zdjęć: agenci na żywo, jeden mózg,
kontrola ryzyka w kodzie, automatyczne wejścia i wyjścia, krytyk uczący się na stratach.
Większość części jest w specyfikacji Mózgu AI, ale dwa zapisy zatrzymują ich budowę:

1. **M4 stoi w pętli.** Etykieta `E21a` wymaga dowodu G20c. Dowód G20c wymaga przebiegu
   `brain-frozen.yml` (`gates/G20c.yaml`, blok `evidence`). Decyzja M56 zabrania tego
   przebiegu, dopóki walk-forward nie ma kandydata z przewagą, a badania z 22 i 23.12.2026 go
   nie mają. Strażnik ryzyka czeka więc na znalezienie przewagi, choć decyzja M16 mówiła
   wprost, że ma powstać także bez niej. Dodatkowo próba `--frozen` ma dziś za krótkie okno
   dowodu (M63), więc i tak nie mogłaby się udać.
2. **Tryb Paper (M6) startuje dopiero z rodziną po części ekonomicznej G20c.** Pełna pętla
   (decyzja, strażnik, wykonanie, dziennik, krytyk) nie ruszy na żywo, dopóki przewagi nie ma,
   więc jej błędy techniczne wyszłyby dopiero wtedy, gdy będzie najbardziej potrzebna.

Polecenie właściciela z 20.12.2026 („nie czekamy aż jakieś bramki się zrobią”) zapisano jako
wyjątek tylko dla M2 i M3 (M51), a M4 świadomie zostawiono za G20c. Rozszerzenie wyjątku jest
osłabieniem kontroli bramek, więc asystent nie wprowadził go sam, tylko zapytał właściciela.

## Decyzje właściciela (zgoda 23.12.2026)

| Nr  | Decyzja                                                                                                                                                   | Rekomendacja asystenta                                                                         | Co się nie zmienia                                                                                                           |
| --- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| D1  | M4 (strażnik, mózg na żywo, dziennik) rusza bez czekania na G20c: `E21a` dostaje wpis przejściowy [G19a] jak E20b i E20c (M51), z niezależnym recenzentem | **tak**: strażnik chroni przed stratą także bez przewagi, a zamrożony okres zostaje nietknięty | zaliczenie G21a nadal po G20c; karty A i B tylko dla rodziny po części ekonomicznej G20c                                     |
| D2  | Biurko papierowe w trybie cienia (BA4) rusza po M4, przed dowodem przewagi                                                                                | **tak**: to jedyny sposób, żeby cała maszyna ze zdjęć działała na żywo i była mierzona         | bez „kup / sprzedaj”, bez klas A i B; wynik nie liczy się do G21c; prawdziwe pieniądze dopiero po G21c i decyzji właściciela |

Koszt obu decyzji: 0 (obecny serwer i darmowe dane; obciążenie procesora mierzone przed
włączeniem). Cofnięcie: jeden PR przywracający wpis `E21a: [G20c]` i wyłączenie usługi.

## Decyzje asystenta (zgoda ogólna właściciela 16.12.2026)

- **BA-1:** kroki BA0–BA9 porządkują pracę i nie tworzą nowych bramek: liczą się dalej
  G20a–G21c i G14b–G14c. Testy kroków nowych wobec specyfikacji (BA3 koszty ×2, BA4, BA5,
  BA7) są w `testy.md`, sekcja 3c.
- **BA-2:** krytyk jest kodem, nie modelem językowym: grupuje straty po cechach znanych
  w chwili decyzji i zmienia jeden parametr. Model językowy może to opisać. Powód:
  powtarzalność i rejestr prób.
- **BA-3:** krytyk ma najwyżej 5 prób na strategię (zdjęcie: „max 3 to 5 tries”), każda
  w rejestrze i z korektą Holma. Bez korekty 5 prób po 5% daje 23% fałszywych sukcesów.
- **BA-4:** wyników ze zdjęć nie zapisujemy jako celów. Cele to tabela „Oczekiwany wynik”
  ze specyfikacji.

- **BA-5:** kolejność bramek przestaje sama chronić przed kartą A/B bez dowodu, więc robi to
  kod: `decide_class` w `goatcash.brain` daje klasę A albo B tylko rodzinie z `PROVEN_FAMILIES`.
  Lista jest pusta, a test wiąże ją z dodatnim wynikiem części **ekonomicznej** G20c
  (`docs/gates/G20c-rodziny.json`); sam `G20c.passed.json` to część techniczna i nie wystarcza.
  Każda zmiana listy wymaga niezależnego recenzenta. Silnik decyzji (BA2) ma brać klasę tylko
  stąd, a karta i dziennik mają odrzucać A/B dla rodziny spoza listy.
- **BA-6:** kod BA4 idzie pod etykietą `E21a`. Dotyczy to tylko wirtualnego portfela w trybie
  cienia, bez klas A i B. Pod `E14a` i M6 (`E21c`) zostają: tryb Paper z kartami A/B, G14a i G21c;
  pod `E14b` i `E14c` testnet i prawdziwe pieniądze. Wpisy `E21b`, `E21c` i `E14a–c` bez zmian.
- **BA-7 (wykładnia zgody):** właściciel odpowiadał na pytanie o strażnika i biurko. Asystent
  rozumie D1 jako cały krok M4 (także reżim, silnik decyzji i dziennik), bo biurko bez nich nie
  działa. Właściciel może to zawęzić.

- **BA-8 (strażnik, liczby i zasady, których specyfikacja nie podaje):**
  - wartości startowe: suma planowanego ryzyka 2,5% kapitału, grupa skorelowanych coinów 40%,
    coin notowany co najmniej 180 dni, stablecoin poza ±1%, wyciszenie po anomalii 1 h, wycena
    kapitału nie starsza niż 5 min;
  - twarde granice, których nie przekroczy żadna konfiguracja: ryzyko 2% na transakcję i 5%
    łącznie, strata dnia 5%, obsunięcie 10% i 15%, coin 50%, grupa 100%, rynek 200%, dźwignia 2x,
    10 pozycji, ruch BTC 5%, stablecoin 2%, dane 30 s, wycena 15 min, obrót co najmniej
    20 mln USD, 90 dni notowania, wyciszenie co najmniej 15 min. Ich zmiana to zmiana kodu;
  - ekspozycja 100% (beta do BTC) liczy się osobno dla long i short, bo ma ograniczać zakład
    w jedną stronę; łącznie pilnuje dźwignia 2x. Beta poniżej 1 liczy się jako 1;
  - jedna pozycja na coin, niezależnie od rynku i waluty kwotowania (seria kart nie ominie 0,5%);
  - bez klasy A połowa pozycji: klasa B i tryb cienia;
  - nieznana grupa coina liczy się do każdej grupy;
  - zdjęcie ręcznego zatrzymania nie kasuje obsunięcia; szczyt kapitału liczy się od nowa tylko
    po świadomej zgodzie właściciela w trybie Obserwacja.

## Skutki

- Pierwszy PR zmienia wpis bramki (niezależny recenzent, symulacja `gate_guard` dla otwartych
  PR-ów), drugi to strażnik (BA1).
- BA6 i BA8 (`E21b`) nadal czekają: `E21b` → G21a → G20c, a G20c na kandydata z przewagą (M56).
  Wyjątek ich nie obejmuje; jeśli będą następne w kolejce, asystent zapyta właściciela osobno.
- Ryzyko D2: ktoś weźmie wynik wirtualny za obietnicę. Ogranicza je podpis przy każdej
  liczbie i brak sygnałów z trybu cienia.

## Rozważone warianty

- **Czekać na przewagę (stan do 23.12.2026):** najostrożniej dla kart, ale strażnik i pętla mogą nie
  powstać nigdy (ten sam powód co M16).
- **Uruchomić `brain-frozen` tylko po to, żeby zaliczyć G20c:** odrzucone, spala jedyną próbę
  na zamrożonych danych (M55, M56).
- **Od razu handel na małym kapitale jak na zdjęciach:** odrzucone; zmierzony wynik rodzin jest
  ujemny, a specyfikacja wymaga pełnej ścieżki przed prawdziwymi pieniędzmi.
