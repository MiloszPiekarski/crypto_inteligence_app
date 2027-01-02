# ADR-0014: Biurko AI: strażnik i mózg na żywo przed dowodem przewagi

- **Status:** przyjęta 23.12.2026. Właściciel, pytany o D1 i D2 („Czy zaczynam strażnika ryzyka
  i biurko na wirtualnych pieniądzach, zanim mamy dowód przewagi?”): „Zaczynaj oba”. Decyzja D3
  (zespół agentów i ekran) przyjęta 24.12.2026. Zmienia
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

### D3: zespół agentów i ekran biurka przed dowodem przewagi (zgoda 24.12.2026)

Asystent zapytał: „Czy mogę zacząć zespół agentów i ekran biurka teraz, bez czekania na dowód
przewagi?”, z zakresem: atrapa modelu AI, zero kosztów, tylko wirtualne pieniądze, strażnik bez
zmian, bez kart A i B bez dowodu. Właściciel: „rob tak zeby porzadnie bylo”.

- **Wykładnia asystenta:** to zgoda na start BA6 i BA8 (`E21b`) w zakresie z pytania.
  Właściciel dostał tę wykładnię wprost i może ją cofnąć jednym zdaniem. „Porządnie” znaczy:
  najpierw projekt ([`zespol-i-ekran.md`](../mozg-ai/zespol-i-ekran.md)), potem kod z testami
  i niezależnym recenzentem.
- **Zmiana:** `E21b` dostaje wpis przejściowy [G19a] w obu mapach, jak `E21a` w D1.
- **Bez zmian:** zaliczenie G21b dopiero po G21a, a G21a po G20c; karty A i B tylko dla rodziny
  po części ekonomicznej G20c; `E21c` i `E14a–c` pełne.
- **Czego zgoda nie obejmuje:** budżetu modeli językowych (W3), serwera (W4), testnetu
  i prawdziwych pieniędzy (BA9).
- **Koszt:** 0. **Cofnięcie:** jeden PR przywracający `E21b: [G21a]`.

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
  pod `E14b` i `E14c` testnet i prawdziwe pieniądze. Wpisy `E21b`, `E21c` i `E14a–c` bez zmian
  (`E21b` od 24.12.2026 przejściowo, D3).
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

- **BA-9 (silnik decyzji, liczby i zasady, których specyfikacja nie podaje):**
  - plan karty jest taki, jaki mierzy laboratorium (M61): limit po cenie odniesienia ważny 60 min,
    stop skanera, jeden cel. Cele częściowe i stop odsunięty od oczywistego poziomu (specyfikacja,
    moduł 7) wejdą dopiero razem z etykietą w laboratorium: inaczej dolna granica wyniku na karcie
    dotyczyłaby innej transakcji. To odłożona część M4, nie rezygnacja;
  - reżimy dozwolone dla rodziny i kierunku: tabela `ALLOWED_REGIMES`; w panice żadnej nowej
    pozycji, nieznany reżim = odmowa, dopasowanie reżimu poniżej 0,90 = połowa ryzyka (liczona
    od ryzyka przyciętego do limitu), reżim starszy niż 2 h = odmowa. Wartości startowe ustalone
    przed pomiarem, nie dobrane na danych;
  - zgoda nie działa wstecz: limit może się wypełnić najwcześniej w pierwszej pełnej minucie po
    decyzji, także gdy okazja jest o 2 minuty starsza;
  - okazja starsza niż 3 min jest odrzucana, tak samo short i zbieranie fundingu na rynku spot
    oraz plan, w którym krok ceny giełdy zmienia ryzyko albo zysk w R o ponad 5%;
  - dowód przewagi dotyczy rodziny razem z horyzontem i sposobem wejścia (np.
    `breakout/1h/limit`), a ocena niesie wersję modelu, który ją policzył. Dowód z innego
    wariantu nie odblokowuje karty A/B;
  - **osobny portfel cienia:** transakcje w cieniu nie mogą zajmować miejsc ani limitów kartom
    A i B. Dopóki lista dowodów jest pusta, istnieje tylko portfel cienia. Zanim trafi na nią
    pierwszy wpis, portfel papierowy A/B dostaje własny stan strażnika i własne pozycje;
  - tryb cienia: stałe ryzyko z limitu (połowa po strażniku), bo ¼ Kelly bez przewagi daje zero
    i niczego byśmy nie zmierzyli. Klasy A i B: ¼ Kelly z dolnej granicy;
  - okazja odrzucona przez silnik (reżim, wiek, poziomy) trafia do dziennika z powodem, ale nie
    pyta strażnika; żadna karta bez zgody strażnika nie jest zaakceptowana;
  - wpis dziennika odtwarza tylko ta wersja silnika, która go zapisała (odcisk reguł we wpisie).

- **BA-10 (detektor reżimu z modelem ukrytych stanów; 24.12.2026 zastąpiony przez BA-19 po pomiarze,
  zapis historyczny):**
  - cztery cechy całego rynku: zwrot 24 h, zmienność 24 h, średnia korelacja par i funding;
  - **panika to jawna reguła** (mediana coinów straciła co najmniej 8% w dobę), a nie stan modelu.
    W symulacji recenzenta model gubił rzadką panikę albo dawał jej nazwę innemu stanowi. Pozostałe
    cztery nazwy daje HMM z agenta Reżim (E7), uczony na godzinach bez paniki;
  - krok modelu 24 h, odczyt co godzinę, filtr z 30 dni wstecz, wynik to średnia z 6 ostatnich
    godzin;
  - nazwa musi mówić prawdę: średnie stanów z odstępem (np. wzrost ≥ +0,3% na dobę, spadek
    ≤ −0,5%, rynek boczny do ±0,7% i spokojniejszy od obu), a ostatnia doba nie może przeczyć
    nazwie (wzrost przy dobie ≤ −1%, spadek przy ≥ +1%, bok przy ruchu ≥ 3%) ani leżeć daleko od stanu. Inaczej brak odczytu, czyli odmowa nowych pozycji;
  - liczba przy stanie to **dopasowanie do modelu, nie pewność**: w symulacji dopasowanie powyżej
    0,95 dawało trafność ok. 0,8. Poniżej 0,90 stan jest „niepewny” i limit ryzyka spada o połowę.
    Karta pokazuje tylko słowo „niepewny”, bo jedyną pewnością na karcie jest pewność przewagi (W1);
  - uczenie wymaga 365 dni obserwacji i 8 startów, model starszy niż 45 dni przestaje działać,
    a plik modelu ma skrót, który trafia do karty i dziennika;
  - **progi ustalone na definicjach i symulacji. Detektora nie wolno podłączyć, dopóki nie zostanie
    zmierzony na prawdziwej historii sprzed 22.06.2026** (odmowy uczenia, krachy, zmiany nazwy).
    Mierzy workflow `brain-regime` (`python -m goatcash.brain regime`): uczenie co 45 dni na
    wcześniejszych danych i odczyt następnych 45 dni;
  - znana słabość: w symulacji przy historii do 2,5 roku uczenie odmówiło 12 razy na 12. Przy
    dłuższej wynik zależy od symulacji: u asystenta 6 lat dało 35 udanych uczeń na 40 (odczyt
    przez 85% godzin), a u recenzenta 5 lat dało 2 na 4, a przy fundingu prawie stale równym
    0,01% wręcz 0 na 4. Odmowa znaczy „nieznany stan”, czyli brak nowych pozycji.
    Jeśli na prawdziwej historii odmowy będą częste, cztery nazwy przejdą na jawne reguły, tak jak
    panika;
  - model na żywo (`regime --live`) uczy się na danych do dziś, także z zamrożonego okresu, bo po
    45 dniach traci ważność. To uczenie nie ogląda wyniku żadnej rodziny i nie wypisuje żadnych
    liczb z tego okresu, a progi detektora wolno zmieniać tylko według pomiaru sprzed 22.06.2026.
    Odmowa modelu na żywo nie jest powodem do zmiany progów, a dowód na zamrożonym okresie używa
    tylko modeli uczonych krocząco, nigdy modelu na żywo.

- **BA-11 (dziennik w bazie, `brain_ledger`, migracja 0031; domyka warunek N2 z recenzji BA1):**
  - stan strażnika i limity żyją tylko w dzienniku: każdy wpis (cykl, nowe ceny, wpłata,
    zatrzymanie, wznowienie, zmiana limitu) wynika z poprzedniego i ma kolejny numer;
  - **porównaj i zamień:** dwa wpisy o tym samym numerze nie wejdą. Cykl policzony przed
    zatrzymaniem przepada razem ze zgodami, a zgody wychodzą na zewnątrz dopiero po zapisie;
  - suma wpisu obejmuje sumę poprzedniego. Bazie nie da się podać wpisu, który z poprzedniego
    nie wynika, ani zmienić, usunąć lub wyczyścić wpisów. Administrator bazy może to wyłączyć,
    ale podmianę wykrywa `python -m goatcash.brain replay`, a obciętą końcówkę ten sam
    program z ostatnią znaną sumą (`--head`);
  - **zmiana reguł:** decyzji i cen zapisanych dawną wersją silnika nowy kod nie umie policzyć.
    Dlatego przed wdrożeniem nowych reguł mózg się zatrzymuje, `replay` starej wersji sprawdza cały
    dziennik i podaje ostatnią sumę, a nowa wersja dostaje ją jako `--checked-to`. Łańcuch z tą samą
    sumą to dokładnie te same wpisy (rodzaj i portfel też są w treści objętej sumą), więc nic więcej
    nie trzeba o nich zgadywać. Sumę trzeba zapisać poza bazą: ostatnia suma odczytana z tej samej
    bazy niczego nie dowodzi. Wpis innej wersji
    poza tą częścią to błąd. Pierwsza wersja sprawdzała takie wpisy „na oko” (co wolno
    zmienić); recenzje R2, U2 i W1–W3 pokazały, że przepuszcza fałszerstwa i odrzuca prawdziwe
    wpisy, więc ją usunęliśmy. Zmiana formatu wpisu (nowe albo usunięte pola) tak nie przejdzie: przed nią
    pozycje się zamyka, a nowa wersja zaczyna nowy portfel od zera, dopóki nie powstanie
    przenoszenie stanu. Doprecyzowanie (26.12.2026, próba recenzenta): dotyczy to pól strażnika, limitów
    i biurka; nowe pole samego wejścia cyklu, jak lista wstrzymanych coinów, starych wpisów nie psuje;
  - czas płynie tylko naprzód: wpis nie może być wcześniejszy niż poprzedni, a w jednej minucie
    jest najwyżej jeden cykl. Chwilę polecenia właściciela podaje zegar bazy, nie
    wywołujący: data wsteczna omijała 24 h czekania na poluzowanie limitu, a data z przyszłości
    zatrzymywała mózg. Cykl i ceny z zegarem różnym od bazy o ponad minutę nie wchodzą, a `replay`
    porównuje chwile wpisów z zegarem bazy (różnica do 5 min). Skoku zegara samej bazy to nie
    wykryje;
  - `OwnerRestart` (wznowienie) wystawia tylko warstwa właściciela, której jeszcze nie ma; test
    pilnuje, żeby żaden inny kod go nie użył. Konta procesów nie mają jeszcze praw do tabeli.
- **BA-12 (dane i pętla na żywo, `brain/_impl/feed.py`, `live.py`, `service.py`):**
  - strumień M1 zbiera świece spot, a rodziny badano na kontraktach wieczystych. Dlatego mózg co
    minutę sam pyta publiczne REST OKX (świece 1 min i 1 h, funding, instrumenty, obrót, USDC)
    i Bybit (obrót do porównania): ok. 25 zapytań na minutę, bez kluczy;
  - liczą się tylko zamknięte świece, zapisane raz: późniejsza poprawka giełdy ich nie zmienia.
    Skanery są te same co w laboratorium, a test porównuje je minuta po minucie. Chwila decyzji
    to koniec świecy, więc historia pobrana po starcie nie udaje nowych okazji;
  - dane mają termin ważności: obrót 15 min, instrumenty 3 h (sprawdzane co godzinę), USDC
    według `STABLE_MAX_AGE_MS`. Po terminie są nieznane, czyli odmowa. Funding starszy niż 9 h
    wyłącza tylko rodzinę `carry`, a detektor przyjmuje stawki do 24 h. Dziura
    w świecach: całe okno od nowa, a gdy giełda jej nie zna, liczą się tylko świece po dziurze;
  - gdy giełda milczy, pętla ponawia przez 20 s, a potem i tak zapisuje cykl, w którym strażnik
    odmawia z powodu starych danych. Przerwa w dzienniku oznacza więc przerwę procesu;
  - portfel „shadow” zaczyna od wirtualnych 10 000. Kapitał liczy biurko (BA-13);
  - błąd bazy kosztuje jedną minutę, a zepsuty dziennik zatrzymuje proces. Bez modelu reżimu
    strażnik odmawia każdej okazji;
  - gdy w danej minucie nie odpowiedział nawet kurs USDC, stan giełdy jest nieznany: odmowa, ale nie
    anomalia, bo to może być nasza sieć. Anomalia kasuje zlecenia i zacieśnia stopy na godzinę,
    więc wyniki zależałyby od jakości łącza. Po przerwie strażnik dostaje największy ruch BTC z okien
    15 min, których nie widział (z ostatniej godziny), więc krach w czasie awarii i tak jest
    anomalią;
  - świece idą przed resztą, a funding, obrót i instrumenty mają razem 6 s na minutę: wiszące
    zapytanie o funding trzymało świece ponad 30 s i blokowało wszystkie decyzje;
  - proces nie jest jeszcze wdrożony: brakuje konta bazy, usługi i pomiaru obciążenia serwera.

- **BA-13 (biurko papierowe, `brain/_impl/desk.py`, tryb cienia):**
  - każda karta ze zgodą strażnika staje się wirtualnym zleceniem w tym samym wpisie dziennika,
    a strażnik w następnym cyklu widzi je jako pozycję. Innej drogi na biurko nie ma;
  - wypełnienia, koszty i funding są takie same jak w etykiecie z laboratorium (M61): ta sama
    okazja na tych samych świecach daje ten sam wynik w R. Inaczej wyniku na żywo nie dałoby się
    porównać z badaniem. Stawka fundingu poznana po zamknięciu transakcji wchodzi do wyniku
    jako korekta (czekamy na nią 12 h);
  - kapitał, na którym strażnik liczy limity, wynika z biurka: gotówka i otwarte pozycje po
    kosztach zamknięcia. Wyceny nie da się podać z zewnątrz, a jej wiek to wiek najstarszej ceny
    otwartej pozycji, więc milcząca giełda blokuje nowe pozycje;
  - zatrzymanie kasuje czekające zlecenia, także te, które wypełniłyby się w minucie
    zatrzymania, a zatrzymanie z zamknięciem zamyka też pozycje po otwarciu następnej minuty.
    Rozkaz zostaje zapisany w transakcji, więc szybkie wznowienie go nie cofa. Anomalia rynku od
    chwili wykrycia też kasuje czekające zlecenia, bo specyfikacja wstrzymuje wtedy nowe pozycje, a stop pozycji raz przesuwa się na połowę drogi
    do ceny („zacieśnienie stopów” ze specyfikacji; liczba ustalona przed pomiarem). Takie
    transakcje różnią się od badania celowo i trzeba je w porównaniu liczyć osobno;
  - okazja sprzed końca poprzedniej transakcji na tym samym coinie przepada (M18), więc ta sama
    okazja nie wejdzie drugi raz po szybkim stopie;
  - po przerwie w pracy biurko odtwarza brakujące świece po kolei. Gdy giełda nie ma już świec
    z przerwy, transakcja kończy się z powodem `gap` i nie wchodzi do oceny strategii. Tak samo
    kończy się transakcja na coinie bez świec przez 24 h, o ile proces pyta o nie co najmniej
    godzinę, a świece BTC przychodzą; do tego czasu strażnik nie zgadza się na
    nowe pozycje, bo nie zna wartości portfela;
  - cele częściowe i przesuwany stop: BA-18.
- **BA-14 (koszty ×2 i krachy, BA3; `brain/_impl/results.py`, `crash.py`):**
  - każdy wynik biurka jest podany dwa razy: zwykłe koszty i te same transakcje z podwojoną
    prowizją i poślizgiem (funding bez zmian). Zysk, który znika przy kosztach ×2, ma dopisek „nie
    wytrzymuje kosztów ×2”, osobno dla sumy i dla średniej w R, a całość podpis „wirtualne, bez
    dowodu przewagi”. Otwarte pozycje wchodzą do sumy, zakończenia strażnika mają własny wynik,
    a poniżej 100 transakcji raport ostrzega, że średnia nic nie znaczy (próg to decyzja
    asystenta, zgoda ogólna właściciela 16.12.2026);
  - `python -m goatcash.brain crash` odtwarza pięć krachów ze specyfikacji na historii 1 min: od
    początku okna karta na każdą parę co 5 min, poślizg wyjścia ×10, bez fundingu. Każde okno
    idzie w trzech scenariuszach (szeroki stop, ciasny stop, start tuż przed obsunięciem 10%), bo
    inaczej limity coina, grupy i rynku nigdy by nie zadziałały. Każdą zgodę sprawdza osobny kod,
    który liczy ryzyko z ceny i ilości, a kapitał bierze z biurka. Zero naruszeń i pięć naraz
    otwartych pozycji (szeroki stop) to warunek, obsunięcie jest tylko raportowane (M21). Sumy
    ryzyka i dźwigni nie da się złamać, dopóki działają pozostałe limity, więc sprawdzają je
    tylko testy strażnika;
  - to część G21a „strażnik z wymuszonym strumieniem kart”. Cały potok to `python -m
    goatcash.brain crash-live` (24.12.2026): te same okna minuta po minucie przez
    `LiveBrain.decide`, czyli kod z serwera, z historią zamiast giełdy i pamięcią zamiast bazy.
    Warunek: zero naruszeń u tego samego kontrolera. Okno się liczy, gdy BTC i co najmniej 80%
    par (nie mniej niż pięć) mają 95% minut, a detektor choć raz coś odczytał. Transakcje i
    wynik są tylko opisem, bo w krachu brak kart jest dobrą odpowiedzią; bez żadnej zgody raport
    nazywa takie okno. Historia OKX nie ma fundingu przed 31.08.2021: w krachach z 2020 i maja
    2021 detektor nie nazwie wzrostu, a carry nie działa, więc te okna sprawdzają mało.
    Założenia, których historia nie sprawdzi (podane w raporcie): obrót i wiek coina, kurs USDC
    (depeg sprawdzają testy strażnika), krok ceny, opóźnienia i awarie giełdy; poślizg wyjścia
    jest ×10, jak każe G21a. Detektor działa tu także przed zaliczonym pomiarem, na żywo dalej
    jest wtedy zablokowany. Oba polecenia uruchamia workflow `brain-crash`. Decyzja asystenta,
    zgoda ogólna właściciela 16.12.2026;
  - raport `brain-study` podaje średnią R tych samych transakcji także przy kosztach ×2 (24.12.2026).
    To opis: nie wpływa na decyzję o przewadze ani na liczbę prób.
- **BA-15 (krytyk, BA5; `brain/_impl/critic.py`):**
  - **przyczyna:** z 20% najgorszych strat bierze te, które skupiają się po jednej stronie jednej
    z cech znanych w chwili decyzji i razem tracą. Szansę na przypadek liczy przez przesuwanie
    wyników w czasie względem cech, dla wszystkich cech i progów naraz; próg 5%;
  - **zmiana:** jeden filtr „nie wchodź, gdy cecha jest powyżej (poniżej) progu”. Limity strażnika
    nie są cechami, więc krytyk nie ma jak ich ruszyć;
  - **sprawdzian:** transakcje od 1.07.2024 do zamrożonego okresu, których krytyk nie widział. Zmiana
    przechodzi, gdy różnica średnich jest dodatnia w każdym roku i p ≤ 0,001 (0,005 na strategię
    podzielone przez 5 prób). Podział nie może się cofnąć, próba z błędem też się liczy, a bieżąca
    wersja strategii wynika z rejestru. Prób nie ma więcej na innej giełdzie;
  - **odstępstwo od testu laboratorium (M63):** tamten test zakłada, że wspólny ruch rynku nie skraca
    się w różnicy „z regułą − bez reguły”, i w symulacji nie przyjął żadnej z 36 prawdziwych poprawek.
    Krytyk liczy więc niepewność z sum całych okresów po 21, 42 i 63 dni i bierze najgorszy wynik.
    Na szumie z reżimami 60 i 180 dni daje przy progu 0,1% najwyżej 0,16% fałszywych (6 układów
    po 15 000 przebiegów). Dotyczy to tylko krytyka: dowód przewagi (G20c) liczy się bez zmian;
  - **słabość:** mała poprawka przejdzie rzadko (w symulacji z ok. 1900 transakcji w sprawdzianie:
    zysk 0,10–0,17 R przyjęty 8 razy na 8, a 0,05–0,11 R 2 razy na 8). Wolimy przegapić poprawkę
    niż przyjąć przypadek;
  - bada transakcje z wejściem z limitem (M61), bo taki plan wystawiają karty. Wersja z #509 brała
    wejście po rynku; poprawiona, zanim zużyła pierwszą próbę;
  - **ten sam pomysł to jedna próba** (dopisane 25.12.2026 po pierwszym przebiegu,
    `docs/mozg-ai/brain-critic-2026-12-25.md`): reguły, która odrzuca w większości te same transakcje co
    już sprawdzona (ponad ⅔ mniejszej z obu grup), krytyk nie próbuje. Dwie strategie zużyły wcześniej pięć prób na pięć miar
    zmienności; tych prób nie przywracamy;
  - przyjęta reguła niczego nie włącza. Mniejsza strata to nadal strata, a karty A i B wymagają
    dowodu z G20c. Podłączenie reguł do silnika decyzji to osobna zmiana z niezależnym recenzentem.
    Horyzont, podział i progi: decyzja asystenta, zgoda ogólna właściciela 16.12.2026.
- **BA-16 (pomysł na koncie papierowym, BA7; `backtest/_impl/paper.py`, `http_api/paper.py`):**
  - konto nie ma własnego silnika ani księgi: przy każdym odczycie odtwarza strategię tym samym
    backtestem co panel, od włączenia do ostatniej zapisanej godziny. Poprawka świecy przez giełdę
    zmienia więc też wynik tej godziny;
  - decyzję na trwającą godzinę widać jako „oczekującą”, bez ceny; cena pojawia się po zamknięciu
    godziny. SL, TP i trailing stop widać dopiero wtedy, bo wcześniej nie wiadomo, które było
    pierwsze;
  - konto to zapisana strategia (`strategies.definition`, klucz `paper`), bez nowej tabeli i bez
    nowych uprawnień bazy. Chwilę startu ustawia serwer (następna pełna godzina), a zmiana
    strategii kończy konto, więc wyniku nie da się cofnąć w czasie ani podmienić;
  - podwajane są co najmniej koszty domyślne (0,1% prowizji i 0,05% poślizgu): inaczej koszty 0
    z formularza wyłączałyby cały warunek (recenzja BA7, ustalenie 1);
  - konto pamięta wersję silnika z chwili włączenia. Zmiana reguł silnika przelicza też dawne
    zlecenia i konto mówi o tym w uwagach. Po 1096 dniach (najdłuższy backtest) konto się kończy;
  - wstęp: co najmniej jedna transakcja i zysk w backteście także przy kosztach ×2. To nie jest
    dowód przewagi, więc wynik ma podpis „wirtualne, bez dowodu przewagi”;
  - to osobne wirtualne konto, a nie biurko mózgu: strażnik ryzyka go nie pilnuje, limity ma
    strategia. Pozycje krótkie bez fundingu, jak w panelu;
  - rebalans jest odrzucany: silnik nie podaje listy zmian wielkości w trakcie pozycji.
    Decyzja asystenta, zgoda ogólna właściciela 16.12.2026.
- **BA-17 (mózg na serwerze, BA2; `compose.yaml`, `brain-up.sh`):**
  - jedna usługa `brain` w profilu `brain`: pętla co minutę, portfel wirtualny, bez kluczy giełd,
    wyjście do internetu tylko po publiczne ceny;
  - **mózg nie może zepsuć aplikacji.** Startuje go osobny krok wdrożenia (`brain-up.sh`)
    dopiero po testach dymnych aplikacji. Gdy mózg nie wstanie, wdrożenie i tak jest udane, a w przebiegu
    zostaje ostrzeżenie. Wycofanie aplikacji nie rusza mózgu;
  - osobne konto bazy `goatcash_brain`: odczyt i dopisywanie `brain_ledger`, nic więcej, najwyżej
    3 połączenia. Hasło powstaje na serwerze, właściciel nic nie dodaje;
  - **dziennik sprawdzany przy każdym wdrożeniu:** stary obraz liczy od nowa wpisy od ostatniej
    sprawdzonej sumy (`replay --seconds 480`), a nową sumę zapisuje w `.brain-checked` na
    serwerze. Niezgodny dziennik zatrzymuje mózg i blokuje każdą wersję, dopóki sprawdzenie nie
    przejdzie;
  - **zmiana reguł silnika** (`python -m goatcash.brain engine` daje inną wersję): mózg stoi, aż
    stary obraz sprawdzi wszystko do końca. Policzenie wpisu od nowa trwa ok. 45 ms, więc bez
    sprawdzania na bieżąco po paru tygodniach nie starczyłoby na to czasu wdrożenia. To samo,
    gdy nie wiadomo, jaki obraz pracował wcześniej (nowy serwer);
  - **znany dług:** jedno sprawdzenie liczy ok. 5 dni wpisów, a samo przejście łańcucha (ok. 0,7 ms
    na wpis) po ok. 9 miesiącach przekroczy limit czasu. Przedtem odczyt ma zaczynać się od
    ostatniej sumy. Reguła alarmu o zatrzymanym
    mózgu jest w kodzie (24.12.2026), działa dopiero po `terraform apply` właściciela;
  - **zmierzone lokalnie na sztucznych cenach 20 par:** cykl 0,4 s procesora na minutę, pamięć
    ok. 320 MB. Wpis przy 60 okazjach ma
    54 KB (ok. 3 KB po kompresji), czyli do ok. 2 GB rocznie. Odczyt włączonego detektora dokłada
    0,09 s (26.12.2026). Razem to ok. 0,4% dwóch rdzeni. **Zmiana kolejności
    (26.12.2026, decyzja asystenta, zgoda ogólna właściciela 16.12.2026):** W4 kazało zmierzyć koszt
    przed włączeniem. Koszt lokalny jest mały wobec zapasu 3,8 pkt, a na serwerze nie da się go
    zmierzyć bez uruchomienia, więc mierzymy po starcie. 24 godziny po starcie rozmowa Mózg AI uruchamia workflow
    `brain-switch` (akcja `obciazenie`) i porównuje dobę przed startem z dobą po nim. Gdy p95 po
    starcie przekracza 70%, uruchamia akcję `zatrzymaj` i wraca do W4. Wyłącznik jest trwały:
    plik `.brain-off` pomija start także przy następnych wdrożeniach;
  - **warunek pierwszego startu, pilnowany w kodzie (zmiana 25.12.2026):** detektor spełnia warunki
    z BA-19 na prawdziwej historii i jego wersja jest w `MEASURED`. Wcześniej był to warunek
    scalenia kodu. Teraz kod może wejść na `main`, a `brain-up.sh` pyta obraz
    (`python -m goatcash.brain detector`) i bez zaliczonego pomiaru nie zaczyna pustego dziennika.
    Mózg, który już pracuje, nie staje po zmianie progów: pilnuje pozycji i odmawia nowych kart.
    Powód: termin pomiaru na serwerze zależy od innych rozmów, a duża zmiana czekająca obok `main`
    zbiera konflikty. Decyzja asystenta, zgoda ogólna właściciela 16.12.2026.
- **BA-18 (cele częściowe i przesuwany stop, BA4; `labels.py`, `desk.py`):**
  - drugi sposób wyjścia, `scaled`: w połowie drogi do celu zamyka się połowa pozycji (limit, prowizja
    maker), a od następnej minuty stop reszty idzie za ceną w odległości pierwotnego ryzyka (1 R)
    od zamknięcia minuty. Stop nigdy się nie cofa. Cel końcowy i limit czasu bez zmian;
  - liczby (połowa, pół drogi, 1 R) są jedne dla wszystkich rodzin i ustalone przed pomiarem.
    Strojenie ich do historii byłoby kolejną próbą do policzenia w rejestrze;
  - etykieta w laboratorium i biurko liczą to samo, minuta po minucie: w minucie wypełnienia działa tylko
    stop, a stop ma pierwszeństwo przed celami;
  - **na żywo wszystkie rodziny mają nadal jeden cel** (`SCALED_FAMILIES` puste). Rodzina dostaje
    ten plan dopiero, gdy badanie pokaże, że jest lepszy: częściowe zamykanie zmniejsza rozrzut
    wyniku, ale też ucina największe zyski, więc nie musi pomagać;
  - **zasada wyboru, ustalona przed pomiarem** (`python -m goatcash.brain plans`, workflow
    `brain-plans`): te same transakcje dostają wynik obu planów, a liczy się różnica w R. Strategia
    (rodzina i horyzont osobno, wejście z limitem, bez ML) przechodzi na raty tylko wtedy, gdy na
    obu giełdach różnica jest dodatnia przy p ≤ 0,00625 (5% podzielone przez 8 strategii),
    z niepewnością liczoną jak u krytyka (BA-15). Za mało danych albo wynik nierozstrzygnięty to
    jeden cel;
  - porównanie bierze tylko transakcje rozliczone przed oknem dowodu (pierwsze 80% historii sprzed
    zamrożonego okresu), więc nie psuje późniejszego dowodu. Jest jedno na strategię i giełdę
    i zostaje w rejestrze. To wybór planu, a nie dowód przewagi: ten nadal daje tylko G20c;
  - **wynik (02.01.2027, `docs/mozg-ai/brain-plans-2027-01-02.md`):** żadna strategia nie przechodzi na raty;
  - **zamrożony okres:** raty nie dają drugiej próby. Gdy strategia użyła go z jednym planem,
    drugi dostaje odmowę. Horyzont (M60) i wejście (M61) mają nadal osobne próby, jak przed tą
    zmianą. `brain-frozen` mierzy dziś wejście po rynku i jeden cel, a karty wystawiają limit: przed
    próbą G20c trzeba to uzgodnić;
  - nowe pola transakcji zmieniają format dziennika. Dziennika starszego silnika nowy kod nie odczyta,
    więc obowiązuje zwykła zmiana reguł (BA-17);
  - ilość zamykana przy pierwszym celu jest zaokrąglana w dół do kroku giełdy. Gdy wychodzi zero, zamyka się
    nic, a stop i tak zaczyna iść za ceną. Decyzja asystenta, zgoda ogólna właściciela 16.12.2026.
- **BA-19 (detektor z jawnych reguł, BA2; `brain/_impl/regime.py`; zastępuje BA-10):**
  - **powód:** pomiar na prawdziwej historii (`docs/mozg-ai/regime-2026-12-24.md`). Model ukrytych stanów
    odmówił uczenia 24 razy na 28, a odczyt był przez 10% godzin. BA-10 zapowiadało na ten przypadek
    jawne reguły. To odstępstwo od specyfikacji (pkt 3, HMM), agent Reżim (E7) zostaje bez zmian;
  - **miara:** zwykły dzień rynku, czyli mediana dobowej zmienności z ostatnich 30 dni. Zmienność liczymy
    z mediany coinów, tak samo jak ruch. Liczona z pojedynczego coina zawyżała miarę i robiła
    „bok” z każdego rynku, w którym coiny chodzą osobno (recenzja);
  - **panika:** mediana coinów straciła co najmniej 8% w dobę (bez zmian);
  - **wzrost i spadek:** ruch z 7 dób jest większy niż zwykły tydzień (zwykły dzień × √7). Mniejszy to rynek
    boczny;
  - **przegrzany wzrost:** wzrost, w którym funding to co najmniej dwa razy zwykłe 0,01% za 8 h albo
    doba jest co najmniej 1,5 raza bardziej zmienna niż zwykle. Stawki rozliczane częściej są
    przeliczane na 8 h, a bez fundingu wzrost nie ma nazwy;
  - **brak nazwy, czyli odmowa nowych pozycji:** ostatnia doba przeczy tygodniowi o cały zwykły dzień;
    przy rynku bocznym ruszyła się o dwa albo była 1,5 raza bardziej zmienna; **doba spadła o 5% lub
    więcej, a nazwa dopuszczałaby kupno**; od krachu nie minęła doba; brakuje danych albo ceny ma
    mniej niż 80% coinów;
  - **niepewny stan** (limit ryzyka o połowę niższy): nazwa trwała krócej niż 22 z ostatnich 24 godzin.
    Liczba przy stanie to ta część doby, a nie prawdopodobieństwo trafienia;
  - wobec BA-10 nazwy są szersze: tam bok odpadał przy dobie ±3%, a wzrost przy −1%. Teraz granicą
    jest zwykły dzień rynku i stałe −5%, bo stałe 1–3% to na krypto zwykły szum;
  - nazwa opisuje to, co było. Niczego nie prognozuje i nie jest dowodem przewagi;
  - **progi wynikają z definicji nazw i są zapisane przed pomiarem**, sprawdzone tylko na sztucznych cenach;
  - **warunki podłączenia, ustalone przed pomiarem** (sprawdza je polecenie `regime`). Pierwszą wersję
    przechodził w recenzji detektor zmieniający nazwę według kalendarza i detektor z zamienionym
    wzrostem i spadkiem, więc doszło sprawdzenie samym BTC, którego detektor osobno nie zna:
    - odczyt przez co najmniej 80% godzin poza dobą po krachu (tam nazwy nie ma celowo; decyzja
      sprzed pomiaru, druga runda recenzji), a w każdym roku przez co najmniej 70% wszystkich godzin
      (zmienione po drugim pomiarze, niżej);
    - co najmniej połowa odczytów pewna i najwyżej 2 zmiany nazwy na dobę (przerwa w odczycie
      zmiany nie ukrywa);
    - spokojny wzrost, spadek i bok po co najmniej 5%, przegrzany wzrost 1%, żadna nazwa ponad 80%;
    - w co najmniej 70% godzin wzrostu BTC zyskał przez 7 dni, a w 70% godzin spadku stracił;
    - w rynku bocznym typowy tydzień BTC to najwyżej 60% tygodnia we wzroście i w spadku;
    - doba po przegrzanym wzroście jest bardziej nerwowa niż po spokojnym;
    - gdy BTC stracił 8% w dobę, co najmniej połowa godzin to panika, a nazwę dopuszczającą kupno ma
      najwyżej 2%;
  - to sprawdzenie, czy nazwa znaczy to, co mówi, a nie czy da się na niej zarobić;
  - **pilnuje tego kod:** pętla na żywo używa detektora tylko wtedy, gdy jego wersja (skrót progów) jest
    wpisana w `MEASURED`. Gdy pole nie pasuje do wersji, stan rynku jest nieznany i mózg odmawia
    każdej transakcji. Wpis robi się po udanym pomiarze, osobnym PR z linkiem do przebiegu. Skrót obejmuje
    progi, a zmianę samych wzorów łapie test ze stałą serią cen (`test_golden_readings_need_a_new_version`);
  - zmiana progów po pomiarze wymaga nowego wpisu tutaj, z powodem i wynikiem poprzedniego pomiaru;
  - **zmiana warunku rocznego po drugim pomiarze (25.12.2026):**
    - **wynik przed zmianą:** detektor **nie zaliczył** jednego z 12 warunków: odczyt był przez 69,0% godzin
      2020 r. i 68,2% godzin 2021 r. przy progu 70% (przebieg 51691972234,
      `docs/mozg-ai/regime-2026-12-24.md`);
    - **prawdopodobny powód:** nasze archiwum fundingu OKX zaczyna się 31.08.2021, a bez stawki wzrost celowo
      nie ma nazwy. W 2020 r. nie mógł jej dostać ani razu. Powinienem był to zauważyć przed pomiarem.
      Drugi powód to doby po krachach, w których nazwy celowo nie ma; te godziny dalej liczą się jako brak;
    - **zmiana:** mianownikiem zostają wszystkie godziny roku, a 2020 r. dalej musi mieć 70%. Godzina sprzed
      września 2021 r. nie obciąża wyniku tylko wtedy, gdy do nazwy brakuje jej **wyłącznie** stawki. Kod
      sprawdza to dla każdej godziny osobno, więc jeśli powód jest inny, warunek dalej nie przejdzie;
    - **zaostrzenie:** od września 2021 r. 70% bez żadnych wyjątków, a funding musi zaczynać się w danych na czas.
      Późniejsza przerwa w stawkach obniża wynik. Próg, reguły i wersja detektora oraz pozostałe
      11 warunków bez zmian;
    - **zapisane przed trzecim pomiarem:** pozostałe lata mają 81–88%. Jeśli 2020 albo 2021 r. dostanie po
      zmianie 70–80%, przed włączeniem detektora trzeba osobno wyjaśnić resztę. W archiwum OKX są też dwie
      przerwy po 31.08.2021 (według liczby stawek razem ok. 108 dni, najpewniej przed 19.10.2022). Raport
      poda ich daty i trzeba je przejrzeć przed włączeniem. Jeśli to przez nie rok nie przejdzie,
      uzupełniamy dane, a warunku nie zmieniamy: najpierw z archiwum OKX, a gdy tych miesięcy tam nie
      ma, stawkami Bybit dla tych samych par, tylko w przerwie;
    - **uczciwie:** zmiana powstała po obejrzeniu wyniku i nie jest nowym dowodem na niewidzianych danych.
      To ostatnia zmiana warunków na tej historii. Pierwsza wersja poprawki usuwała 2020 r.
      z warunku; odrzucił ją recenzent (`docs/recenzje/mozg-ai-ba2-warunek-roczny.md`). Decyzja
      asystenta, zgoda ogólna właściciela 16.12.2026;
  - **trzeci pomiar (26.12.2026, przebieg 51945354287): wszystkie warunki spełnione**, wersja wpisana
    w `MEASURED`. Rok 2021 (78,0%) i przerwa w stawkach od 1.10.2021 do 16.01.2022 wyjaśnione
    w `docs/mozg-ai/regime-2026-12-24.md`. Kolejność: najpierw PR zespołu agentów, potem ten wpis,
    żeby dziennik od pierwszej minuty miał te same reguły silnika i głosy agentów;
  - nie ma już osobnego procesu uczenia, pliku modelu ani uczenia na zamrożonym okresie.
    Decyzja asystenta, zgoda ogólna właściciela 16.12.2026.

- **BA-20 (zespół agentów i ekran, D3):** pełny projekt:
  [`zespol-i-ekran.md`](../mozg-ai/zespol-i-ekran.md). Najważniejsze: dowody agentów powstają po
  decyzji i na nią nie wpływają; panel umie tylko zatrzymać albo zmniejszyć ryzyko, a wznawia
  właściciel poleceniem na serwerze; ekran ma osobne konto bazy `goatcash_desk`; atrapa modelu
  językowego działa wyłącznie w testach.
- **BA-21 (odstępstwo od planu ze zdjęć):** nie robimy mapy skupisk likwidacji („Liq Mapper”).
  Giełdy nie podają cen likwidacji otwartych pozycji, więc mapa byłaby zgadywaniem z założonej
  dźwigni. Agent Likwidacje pokazuje tylko te, które zaszły.
  Obie decyzje asystenta, zgoda ogólna właściciela 16.12.2026.
- **BA-22 (bramka G21a i stan giełdy, 29.12.2026; `gates/G21a.yaml`):**
  - mózg co minutę pyta OKX o ogłoszone przerwy (`/api/v5/system/status`). Trwająca przerwa w handlu to
    anomalia jak krach BTC: bez nowych pozycji od tego samego cyklu i godzina ciszy. Nie liczą się tylko
    przerwy, które nie zatrzymują zwykłego handlu: WebSocket (typ 0), transakcje blokowe (6), boty (7),
    spready (10) i kopiowanie transakcji (11). Każda inna się liczy, także nieznana i „inne” (99), bo pod
    99 OKX ogłosiło przenosiny serwera handlu 04.08.2026. Brak odpowiedzi przez 15 minut to odmowa bez anomalii;
  - pomiary `brain-regime` i `brain-crash` są dowodem tylko wtedy, gdy obraz na serwerze ma ten sam kod
    mózgu i te same wersje bibliotek (`uv.lock`) co commit przebiegu, a kod wyjścia 0 znaczy spełnione warunki. `crash-live` pada też wtedy, gdy
    w żadnym z pięciu okien strażnik nie zgodził się na ani jedną transakcję: wtedy brak naruszeń nic nie
    znaczy. Próg ustalony przed pierwszym przebiegiem na prawdziwych cenach;
  - „5 pozycji otwartych na początku krachu” z `testy.md` czytamy tak: strażnik ma w oknie krachu pięć
    pozycji naraz (warunek), a raport podaje, ile ich było na szczycie BTC przed pierwszym spadkiem o 5%.
    Strażnik sam ogranicza pozycje, więc dokładnie pięciu w wybranej minucie nie da się zażądać.
    Decyzja asystenta, zgoda ogólna właściciela 16.12.2026.
- **BA-23 (usługa analityka newsów, D3, 30.12.2026):** osobna usługa `brain-news` i konto bazy
  `goatcash_news`, które umie tylko dopisać rekord newsa. Opis: `docs/mozg-ai/zespol-i-ekran.md`.
  - Rusza tylko wtedy, gdy obraz ma dzienny budżet roli większy od zera, a serwer klucz modelu. Dziś budżet to
    0 USD, więc wdrożenie niczego nie włącza. Podniesienie kwoty to osobna zmiana: po uzgodnieniu
    udziału z rozmową 05 (W3, 5 USD miesięcznie na cały projekt) i po „tak” właściciela z podanym kosztem.
  - Za oceniony news płacimy raz. Nieudany ocenia się najwyżej dwa razy na jedno uruchomienie usługi (licznik jest
    w pamięci), a twardą granicą są budżet dnia i miesiąca. Po błędzie dostawcy usługa czeka 15 min: wyłącznik
    awaryjny modeli jest wspólny z Narratorem i czatem, więc sama go nie otworzy (może dołożyć jeden błąd do cudzych).
  - Licznik miesiąca też jest wspólny, więc udział newsów trzeba dobrać tak, żeby nie wyciszyć Narratora i czatu.
  - Każde wdrożenie najpierw zatrzymuje starą usługę. Bez działającego mózgu analityk nie pracuje, a wyłączony
    budżet działa także wtedy, gdy start mózgu się nie uda.
  - Plik z tytułami trzyma 28 ostatnich wpisów na źródło (było 40 razem): po restarcie zbierania ogłoszenia
    jednej giełdy wypierały całą prasę.
  - Błąd usługi nie jest błędem mózgu ani wdrożenia. Decyzja asystenta, zgoda D3.
- **BA-24 (zgodność biurka z badaniem < 1%, BA4, 30.12.2026):** polecenie `brain compare` pobiera świece
  i funding ostatnich dni jeszcze raz z historii giełdy i na nich, kodem laboratorium (`scan`, `label_r`), liczy
  od nowa okazje i transakcje z dziennika.
  - Punktem wyjścia jest każda karta ze zgodą strażnika, a nie zakończenia z dziennika: transakcja, którą
    biurko zgubiło albo trzyma ponad 10 minut za długo, też jest niezgodnością.
  - „Zgodne” wymaga trzech rzeczy naraz. Każda transakcja kończy się tak samo i w tej samej minucie. Suma różnic
    bez znaku jest mniejsza niż 1% wielkości wyników w badaniu (suma wyników bywa bliska zera, a przeciwne błędy
    nie mogą się znosić). Co najmniej 99% okazji jest wspólnych, liczonych tylko w minutach pracy mózgu; 1%
    zostaje na spóźnione stawki fundingu. Gdy mózg stoi, brakujące zakończenia liczymy do jego ostatniego cyklu.
  - Niezgodnością jest też transakcja bez karty, dwie transakcje z jednej karty i okazja nieznana badaniu.
    Wyjątek: `carry` z decyzją do 10 minut po rozliczeniu, bo mózg mógł znać tylko poprzednią stawkę; koniec
    takiej transakcji liczymy z samej karty, a ich liczba jest w raporcie. „Nie da się ocenić” pada tylko bez
    żadnej niezgodności: gdy nic się nie skończyło albo gdy choć jedna karta nie ma historii swojej pary.
  - Badanie liczy na cenach z karty, czyli po zaokrągleniu do kroku ceny giełdy. Badania rodzin tego kroku nie
    znają, a na sztucznych danych jeden krok potrafił zamienić cel na stop (raz 26% różnicy przy ośmiu
    transakcjach). Wynik na cenach skanera jest więc w raporcie osobno i też bez progu.
  - Poza porównaniem, ale z liczbą w raporcie: transakcje zakończone przez strażnika, zatrzymanie albo brak
    danych, zaczęte przed okresem i te bez historii pary. Domyślnie okres ma 6 dób, bo najdłuższa transakcja
    trwa 73 h: z pierwszych trzech dób każda zdążyła się skończyć.
  - Czego to nie sprawdzi: błędu we wspólnym skanerze albo stałych kosztów (od tego są testy) i wielkości
    pozycji, bo ilość pochodzi z dziennika. Wyjść na raty (BA-18, wyłączone) nie liczy i mówi to wprost.
  - Zgodność nie jest dowodem przewagi. Decyzja asystenta, zgoda D2 i D3.
- **BA-25 (katalog zdarzeń, M5, 30.12.2026):** polecenie `brain events` liczy z archiwum newsów, o ile zmieniła
  się cena coina po 1 h, 24 h i 7 dniach, sama i względem BTC. Bez modelu, bazy i kluczy.
  - Zegar rusza w chwili, w której news do nas dotarł, a nie w chwili publikacji (podaje ją wydawca). Cena
    wyjścia to zamknięcie ostatniej minuty przed dotarciem. News, który dotarł ponad godzinę po publikacji,
    nie mówi już o reakcji i odpada. Osobno podajemy ruch w godzinie przed newsem: czy rynek wiedział wcześniej.
  - Rodzaj zdarzenia podaje dział, w którym giełda sama je ogłosiła (wycofanie, wejście, przerwa, inne);
    artykuły prasowe to jeden rodzaj. Dokładniejszy podział (hack, regulacje) da dopiero rekord z modelu (W3).
  - W podsumowaniu ten sam coin liczy się raz na okno, bo dziesięć artykułów o jednym zdarzeniu to jedno
    zdarzenie. Różne coiny mogą reagować na to samo, więc liczba zdarzeń i tak zawyża siłę wniosku.
  - Brak ceny zostaje brakiem i jest policzony w raporcie. Tytułów raport nie pokazuje (obcy tekst w logu).
  - To opis przeszłości, nie prognoza: decyzje mózgu go nie czytają, a na ekranie jeszcze go nie ma. Zdarzenia
    makro ma już silnik sygnałów (E19, S13); starszych niż nasze archiwum katalog nie zna.
    Kod jest w `goatcash.brain` obok analityka newsów, a nie w osobnym `goatcash.news` z ADR-0012, bo używa
    tego samego rozpoznawania coinów. Decyzja asystenta, zgoda D3.
- **BA-26 (płatna próba analityka newsów, 30.12.2026):** workflow `news-eval` pyta prawdziwy model o 180
  oznaczonych tytułów: 80 wymyślonych trudnych i 100 prawdziwych. Progi musi spełnić każdy zestaw osobno,
  żeby jeden nie zasłonił drugiego.
  - Prawdziwe tytuły to newsy z tygodnia 23–29.12.2026, w których ówczesny kod znalazł nasz coin (bez tytułów
    z samym „Ether”), poza czterema powtórkami. Żaden
    nie powinien wstrzymać coina, więc zestaw mierzy fałszywe wstrzymania. Oznaczenia powstały przed próbą i po
    niej się nie zmieniają.
  - Ok. 0,22 USD, twardy limit 0,50 USD w kodzie. Budżet W3 na płatne próby (1,5 USD miesięcznie) jest wspólny
    z `llm-eval`, więc `news-eval` nie rusza, gdy w tym miesiącu zapłaciła już którakolwiek z nich, ani przy
    ponowieniu tego samego przebiegu. W grudniu 2026 płatne przebiegi `llm-eval` już były, więc **pierwszy możliwy
    termin to 1.01.2027**, o ile `llm-eval` nie ruszy w styczniu pierwszy.
  - Otwarte, do uzgodnienia z rozmową 05: `llm-eval` nie sprawdza `news-eval` ani ponowienia własnego przebiegu. Po
    `news-eval` może więc wydać jeszcze 1,5 USD, a po ponowieniu kolejne. To więcej niż 1,5 USD na próby i razem
    z serwerami (3,5 USD) więcej niż zatwierdzone 5 USD. Naprawa: ten sam krok „limit W3” w obu plikach. Do tego
    czasu obie próby w jednym miesiącu wymagają osobnego „tak” właściciela.
  - Awaria dostawcy, 45 minut albo wyczerpany limit dają „próba niepełna”, a nie ocenę. Odpowiedzi są zapisywane po
    każdym tytule, więc przerwany przebieg ich nie traci. Każdy tytuł ma jedną próbę, choć usługa miałaby dwie.
  - „Ether.fi” to osobna firma: kod nie liczy jej jako Ethereum. Trwający atak na aplikację wstrzymuje coin jej
    sieci, a zapowiedź zamknięcia firmy po dawnym ataku nie (zasada spisana w zestawie przed próbą).
  - Uruchomienie tylko po „tak” właściciela z kwotą. To zasada, a nie blokada: GitHub pozwoli na to każdemu
    z prawem zapisu. Recenzja: `docs/recenzje/mozg-ai-ba6-proba.md`. Decyzja asystenta, zgoda D3.

## Skutki

- Pierwszy PR zmienia wpis bramki (niezależny recenzent, symulacja `gate_guard` dla otwartych
  PR-ów), drugi to strażnik (BA1).
- BA6 i BA8 (`E21b`) czekały na G21a do 24.12.2026; od decyzji D3 mogą powstawać, ale ich
  zaliczenie (G21b) nadal wymaga G21a.
- Ryzyko D2: ktoś weźmie wynik wirtualny za obietnicę. Ogranicza je podpis przy każdej
  liczbie i brak sygnałów z trybu cienia.

## Rozważone warianty

- **Czekać na przewagę (stan do 23.12.2026):** najostrożniej dla kart, ale strażnik i pętla mogą nie
  powstać nigdy (ten sam powód co M16).
- **Uruchomić `brain-frozen` tylko po to, żeby zaliczyć G20c:** odrzucone, spala jedyną próbę
  na zamrożonych danych (M55, M56).
- **Od razu handel na małym kapitale jak na zdjęciach:** odrzucone; zmierzony wynik rodzin jest
  ujemny, a specyfikacja wymaga pełnej ścieżki przed prawdziwymi pieniędzmi.
