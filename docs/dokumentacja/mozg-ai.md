# Mózg AI do tradingu krypto: specyfikacja projektu

- **Autor i data:** właściciel (Miłosz), 13.12.2026.
- **Przeniesione do repozytorium:** 16.12.2026 z PDF przekazanego przez właściciela
  („wysyłam prompt w pdf”; „wszystko masz najpierw dać do dokumentacji całego repo
  w odpowiednie miejsca i zbudować plan działania w tych dokumentacjach, a potem jak
  testować to”).
- **Charakter dokumentu:** specyfikacja docelowa właściciela, przeniesiona wiernie (treść,
  liczby i tabele bez zmian merytorycznych; diagram przerysowany w Mermaid). Ten plik
  mówi, **co** ma powstać. **Jak i w jakiej kolejności** to robimy w tym repozytorium,
  co już istnieje, co jest sprzeczne z wcześniejszymi decyzjami i jak to sprawdzamy:
  [ADR-0012](../adr/0012-mozg-ai.md), roadmapa (sekcja „Ścieżka Mózgu AI”, karty **E20**
  i **E21**; krok 7 „Bot i mały kapitał” to etap E14), [`testy.md`, sekcja 3c](testy.md)
  (bramki G20a–G20c i G21a–G21c) i wymagania F-48–F-53
  w [`../wymagania.yaml`](../wymagania.yaml).
- **Uzupełnienie właściciela 23.12.2026** (ta sama specyfikacja i 12 zdjęć: „chcę, żeby to
  miało taką moc jak na zdjęciach … żeby to właśnie tak działało w efekcie końcowym”): treść
  specyfikacji bez zmian; zdjęcia rozpisane na funkcje, plan i postęp w
  [`../mozg-ai/biurko-ai.md`](../mozg-ai/biurko-ai.md), decyzje w
  [ADR-0014](../adr/0014-biurko-ai.md).
- **Pierwszeństwo:** gdy ten plik i ADR-0012 mówią co innego, obowiązuje ADR-0012
  (odstępstwa są tam zapisane jawnie, z powodem). Progi z tabel są „wartościami
  startowymi do ustawienia w konfiguracji” (tak mówi sama specyfikacja).
- **Jawne odstępstwa od tego pliku (16.12.2026):** (1) jedna liczba „pewności” na karcie:
  poziom ufności 95% dolnej granicy wyniku, z korektą na liczbę prób (W1, decyzja
  właściciela; ADR-0012), wbrew zdaniu „system nie pokazuje jednej liczby pewności”;
  trafność transakcji tylko jako fakt historyczny; (2) test kroku 3 ma część techniczną,
  która odblokowuje kroki 4–5, i ekonomiczną, która dopuszcza rodzinę do kart A/B
  i odblokowuje paper i bota (decyzja M16); (3) paper trading do 100 transakcji, najwyżej
  12 tygodni, PSR na wynikach transakcji (decyzja M24); (4) „≥ 300 transakcji w teście”
  liczone jako zdeduplikowane sygnały na walk-forward, ≥ 100 na zamrożonym okresie
  (decyzje M18, M16); (5) krok 7 korzysta z etapu bota E14 (decyzja M20). Szczegóły:
  roadmapa, karta E20, decyzje M15–M24.

## Cel

System na żywo przegląda rynek krypto i wybiera tylko okazje, w których przewaga została
zmierzona na danych. Dla każdej daje kompletny plan transakcji i mierzalną ocenę jakości
zamiast jednej „pewności”. Mózg sam nie handluje: jego wynikiem jest karta decyzji, którą
później wykona bot.

Każda potencjalna transakcja przechodzi przez pięć pytań:

1. **Jaki jest teraz rynek?** Detektor reżimu: trend, rynek boczny, panika, euforia.
2. **Czy jest okazja?** Skanery setupów sprawdzają każdy coin co minutę i natychmiast po
   ważnym newsie.
3. **Jaki wynik jest realny?** Zespół modeli ML przewiduje cały rozkład wyniku
   w jednostkach ryzyka (R), a nie jedną liczbę.
4. **Czy przewaga jest pewna?** System sprawdza dolną granicę oczekiwanego zysku, zgodność
   modeli, to, czy sytuacja jest znana, i wyniki podobnych sygnałów na danych, których
   model nie widział. Okazja dostaje klasę A, B albo trafia do obserwacji bez transakcji.
5. **Czy wolno?** Strażnik ryzyka (zwykłe reguły, nie AI) ma prawo weta i ustala wielkość
   pozycji.

Cztery decyzje projektowe, które czynią system odpornym:

- **Horyzont od minut do dni, nie milisekundy.** W szybkości nie wygramy z firmami, które
  mają serwery obok giełdy. Przewaga ma pochodzić z łączenia wielu źródeł danych
  i dyscypliny.
- **Zespół wyspecjalizowanych modeli zamiast jednego „magicznego AI”.** Każdy robi jedną
  rzecz i da się go osobno zmierzyć. LLM jest analitykiem newsów i narratorem.
- **Ryzyko poza AI.** Twarde reguły, których model nie może obejść.
- **Jeden kod dla testów i dla rynku na żywo.** To, co sprawdzasz w laboratorium, działa
  identycznie na prawdziwym rynku.

## Architektura: moduły systemu i jak działają na żywo

Mózg to 12 modułów połączonych kolejką zdarzeń. Każdy robi jedną rzecz, a każdy można
osobno testować i wymieniać.

**Strażnik ryzyka ma ostatnie słowo nad każdą decyzją AI** (droga jednej decyzji od danych
do karty decyzji; numery jak w opisie modułów):

```mermaid
flowchart TB
    gieldy["Giełdy<br/>ceny, arkusz, funding"]
    onchain["On-chain<br/>przepływy, portfele"]
    newsy["Newsy i social<br/>X, Telegram, RSS"]
    makro["Makro<br/>stopy, Nasdaq, ETF"]
    m1["1. Zbieranie danych na żywo<br/>WebSockety giełd → kolejka zdarzeń → baza;<br/>kontrola jakości i czasu otrzymania"]
    m2["2. Silnik cech (magazyn point-in-time)<br/>trend, zmienność, arkusz zleceń, derywaty, on-chain,<br/>sentyment – liczone co minutę"]
    m3["3. Detektor reżimu<br/>trend, rynek boczny, panika, euforia"]
    m4["4. Skanery okazji<br/>wybicia, powrót do średniej,<br/>squeeze, funding, zdarzenia"]
    m6["6. Analityk LLM<br/>newsy → typ, wiarygodność,<br/>kierunek, siła, pilność"]
    m5["5. Modele ML (LightGBM)<br/>rozkład wyniku w R, przedział conformal,<br/>zgodność 20 modeli"]
    lab["9–10. Laboratorium<br/>backtest walk-forward, zamrożony test, paper,<br/>douczanie co tydzień, wyłącza słabe strategie,<br/>nowe modele → krok 5"]
    m7["7. Silnik decyzji<br/>klasa A/B z dolnej granicy zysku →<br/>wejście, SL, TP, wielkość"]
    m8["8. Strażnik ryzyka – zwykłe reguły, nie AI<br/>prawo weta, limity strat, wyłącznik awaryjny"]
    karta["Karta decyzji → Twój panel<br/>powody, szanse, plan, alerty na Telegram"]
    bot["Bot wykonawczy (etap 7)<br/>zlecenia na giełdzie w granicach limitów"]

    gieldy --> m1
    onchain --> m1
    newsy --> m1
    makro --> m1
    m1 --> m2
    m2 --> m3
    m2 --> m4
    m2 --> m6
    m3 --> m5
    m4 --> m5
    m6 --> m5
    lab --> m5
    m5 --> m7
    m7 --> m8
    m8 --> karta
    m8 --> bot
```

Dane płyną z góry na dół. Trzy moduły w środku (reżim, skanery, LLM) działają równolegle.
Laboratorium z boku dostarcza tylko modele, które przeszły wszystkie testy.

**Rytm pracy na żywo:** cechy i skanery co minutę; natychmiastowe przeliczenie po
zdarzeniu (ważny news, gwałtowny ruch, fala likwidacji); reżim co godzinę; douczanie
modeli co tydzień.

1. **Zbieranie danych na żywo.** Stałe połączenia WebSocket z giełdą: świece 1-minutowe,
   transakcje, arkusz zleceń (20 poziomów), funding, open interest, likwidacje. On-chain co
   5–15 minut, newsy na bieżąco, makro przy publikacjach. Każde zdarzenie ma dwa znaczniki
   czasu: z giełdy i z chwili otrzymania. Kontrola jakości wyłapuje dziury, duplikaty,
   absurdalne ceny i opóźnienia.
2. **Silnik cech.** Zamienia surowe dane na ok. 150–300 liczb opisujących rynek, liczonych
   w oknach 5 min, 1 h, 4 h i 1 dzień:
   - trend i momentum (średnie, wybicia, siła ruchu),
   - zmienność (ATR, zmienność realizowana, zawężanie się zakresu),
   - arkusz zleceń i przepływ (przewaga kupujących lub sprzedających, agresywne zlecenia,
     głębokość),
   - derywaty (funding, zmiana open interest, likwidacje, basis),
   - on-chain (napływy na giełdy, emisja stablecoinów, ruchy dużych portfeli),
   - sentyment (rekordy od analityka LLM, liczba wzmianek),
   - kontekst (siła coina względem BTC, korelacje, Nasdaq, dolar).
3. **Detektor reżimu.** Model ukrytych stanów (HMM) na zmienności, trendzie, korelacjach
   i fundingu. Nazywa stan rynku: spokojny wzrost, przegrzany wzrost, rynek boczny, spadek,
   panika. Podaje też swoją pewność.
4. **Skanery okazji.** Proste reguły co minutę sprawdzają każdy coin z listy (np. 30
   najpłynniejszych) i zgłaszają kandydatów. Skaner nie decyduje, tylko zgłasza. Rodziny
   setupów:
   - wybicie z konsolidacji zgodne z trendem,
   - powrót do średniej po przesadnym ruchu w rynku bocznym,
   - squeeze: przegrzany funding i skupisko likwidacji po jednej stronie,
   - carry: zarabianie na fundingu lub różnicy cen spot i kontraktu,
   - zdarzenia: listing, odblokowanie tokenów, ważny news.
5. **Modele ML.** Dla każdego kandydata zespół 20 modeli z jego rodziny setupów przewiduje
   rozkład wyniku w R. Warstwa oceny liczy z niego przedział conformal, zgodność modeli
   i nowość sytuacji (sekcja „Ocena okazji”). Drugi model (meta-labeling) ocenia, czy
   w obecnych warunkach ufać temu sygnałowi. SHAP zapisuje, które cechy zdecydowały.
6. **Analityk LLM.** Czyta newsy i posty z obserwowanych źródeł i zwraca rekord: typ
   zdarzenia, coiny, kierunek, siła, wiarygodność, pilność. Sprawdza w katalogu zdarzeń, jak
   rynek reagował w przeszłości. Pilny i potwierdzony news uruchamia natychmiastowe
   przeliczenie. Groźny, ale niepotwierdzony news może wstrzymać nowe pozycje na danym
   coinie.
7. **Silnik decyzji.** Nadaje klasę A, B lub Obserwacja na podstawie dolnej granicy
   oczekiwanego wyniku i sprawdza zgodność z reżimem. Gdy okazji jest więcej niż wolnych
   miejsc, wybiera najlepsze. Ustala strefę wejścia, typ zlecenia, stop-loss z dala od
   oczywistych poziomów, cele częściowe i maksymalny czas trwania.
8. **Strażnik ryzyka.** Opisany w osobnej sekcji.
9. **Laboratorium.** Backtester odtwarza historię minuta po minucie przez ten sam kod, który
   działa na żywo. Symuluje wypełnienia zleceń na podstawie arkusza, prowizje, funding
   i opóźnienia. Robi testy Monte Carlo i testy na historycznych krachach.
10. **Uczenie ciągłe i monitoring.** Cotygodniowe douczanie: nowy model zastępuje stary
    tylko wtedy, gdy z nim wygra. Wykrywa dryf, czyli sytuację, gdy rynek wygląda inaczej
    niż dane treningowe. Porównuje wyniki na żywo z backtestem i automatycznie zmniejsza lub
    wyłącza słabnące strategie.
11. **Panel.** Opisany w sekcji o panelu.
12. **Bot wykonawczy (później).** Mózg przekazuje mu kartę decyzji w JSON: coin, kierunek,
    strefa wejścia, typ zlecenia, SL, TP, wielkość, ważność. Bot tylko wykonuje i raportuje.
    Dzięki temu mózg da się w całości zbudować i przetestować, zanim bot powstanie.

## Ocena okazji: mierzalna jakość zamiast „pewności 58%”

System nie pokazuje jednej liczby „pewności”, bo sama w sobie nic nie mówi. Każda okazja
dostaje pięć zmierzonych parametrów i klasę: A, B albo Obserwacja. Transakcja jest możliwa
tylko wtedy, gdy nawet ostrożna, dolna granica oczekiwanego zysku jest dodatnia.

### Dlaczego trafność to zła miara

Zysk zależy od trafności i od tego, ile wynosi wygrana w stosunku do straty. Jednostka
**R** to kwota, którą tracisz, gdy cena dotknie stop-lossa. Przy ryzyku 50 zł na transakcję
wynik +0,4R oznacza średnio +20 zł na transakcję.

| Trafność | Średnia wygrana | Średnia strata | Wynik na transakcję |
| -------- | --------------- | -------------- | ------------------- |
| 40%      | 2,5R            | 1R             | +0,40R              |
| 55%      | 1,2R            | 1R             | +0,21R              |
| 90%      | 0,1R            | 1R             | −0,01R              |

Trafność 85–90% w backteście to zwykle sygnał alarmowy: przeuczenie albo malutkie cele przy
dalekich stopach, gdzie jedna strata zjada dziesięć wygranych. Dlatego system optymalizuje
oczekiwany wynik w R i jego dolną granicę, a nie trafność.

### Pięć parametrów każdej okazji

1. **Oczekiwany wynik w R.** Model rozkładowy (LightGBM w regresji kwantylowej albo
   NGBoost) przewiduje cały rozkład wyniku transakcji: z celem, stop-lossem, limitem czasu
   i kosztami. Średnia z tego rozkładu to oczekiwany wynik.
2. **Przedział z gwarancją pokrycia.** Conformal prediction w wariancie dla szeregów
   czasowych (ACI lub EnbPI) daje przedział, np. „w 80% przypadków od −1R do +2,3R”. To
   gwarancja statystyczna, a nie opinia modelu. Co tydzień system sprawdza, czy na żywo
   przedział naprawdę obejmuje 80% wyników.
3. **Zgodność zespołu modeli.** 20 modeli trenowanych na różnych okresach i próbkach danych
   (bootstrap). Gdy ich prognozy się rozjeżdżają, model „nie wie” (niepewność
   epistemiczna) i transakcji nie ma.
4. **Znana sytuacja.** Detektor nowości (Isolation Forest na cechach rynku) sprawdza, czy
   podobne warunki występowały w danych treningowych. W nieznanej sytuacji nie ma
   transakcji, nawet przy świetnej prognozie.
5. **Dowód historyczny z korektą na małą próbę.** Podobne sygnały z danych, których model
   nie widział: liczba, trafność, średnia wygrana i strata. Shrinkage bayesowski ściąga
   wyniki z małych prób w stronę średniej, a bootstrap daje dolną granicę oczekiwanego
   wyniku (5. percentyl). Decyzja opiera się na tej dolnej granicy, a nie na średniej.

Do tego dochodzi **zdrowie strategii na żywo**: ostatnie 50 transakcji porównane
z backtestem (Probabilistic Sharpe Ratio, test CUSUM). Gdy wyniki odstają, klasa sygnałów
tej strategii spada automatycznie.

### Klasy sygnałów

Progi to wartości startowe do ustawienia w konfiguracji.

| Klasa      | Warunki                                                                                                                                  | Co robi system                                                 |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| A          | dolna granica EV ≥ +0,15R · co najmniej 17 z 20 modeli zgodnych · sytuacja znana · co najmniej 200 podobnych sygnałów · strategia zdrowa | Pełna wielkość pozycji                                         |
| B          | dolna granica EV > 0 · co najmniej 14 z 20 modeli zgodnych · sytuacja znana · co najmniej 100 podobnych sygnałów                         | Połowa pozycji                                                 |
| Obserwacja | któryś warunek niespełniony                                                                                                              | Brak transakcji; okazja widoczna w panelu z powodem odrzucenia |

Panel pokazuje wynik na żywo każdej klasy osobno, więc „klasa A” zawsze oznacza konkretną,
zmierzoną liczbę.

### Selekcja: mniej transakcji, ale lepszych

System z założenia odrzuca większość kandydatów zgłoszonych przez skanery i zwykle
przepuszcza 5–15%. Próg dobiera się na danych walidacyjnych z krzywej ryzyko–pokrycie: im
ostrzejszy próg, tym lepszy średni wynik, ale mniej transakcji. Wybierany jest punkt,
w którym dolna granica łącznego wyniku jest najwyższa.

### Wielkość pozycji z niepewności

Ułamkowe kryterium Kelly'ego (¼ Kelly) liczone z dolnej granicy oczekiwanego wyniku
i rozrzutu wyników, przycięte limitami strażnika. Większa niepewność oznacza automatycznie
mniejszą pozycję.

### Pewność LLM

Model językowy zapytany o pewność podaje liczby bez pokrycia, więc system nigdy ich nie
używa. Ta sama analiza newsa jest uruchamiana 5 razy, a zgodność odpowiedzi trafia do
modeli jako cecha (self-consistency). Trafność LLM mierzy się osobno dla każdego typu
zdarzenia.

### Kontrola kalibracji na żywo

Panel pokazuje wykres kalibracji: przewidywany wynik obok rzeczywistego, w koszykach.
Mierzone są Brier score, log loss i pokrycie przedziałów. Rekalibracja (regresja
izotoniczna albo Venn-Abers) odbywa się co tydzień. Gdy błąd kalibracji przekroczy 3 punkty
procentowe, strategia spada o klasę.

## Oczekiwany wynik

Mózg daje cztery rzeczy: strumień ocenionych okazji na żywo, kartę decyzji dla każdej
z nich, pełny dziennik i tygodniowy raport. Zanim dotknie prawdziwych pieniędzy, musi
spełnić progi z tabeli na danych, których nie widział.

- **Okazje na żywo:** lista z klasą A, B lub Obserwacja, odświeżana co minutę i natychmiast
  po zdarzeniach.
- **Karta decyzji:** plan (wejście, stop-loss, cele, limit czasu), pięć parametrów jakości,
  powody i warunki unieważnienia. Po ludzku dla Ciebie i w JSON dla bota.
- **Dziennik:** każda decyzja, także „nie handluję”, z danymi wejściowymi i wersją modelu.
  Każdą da się odtworzyć.
- **Raport tygodniowy (LLM):** co się działo na rynku, co zadziałało, co system zmniejszył
  lub wyłączył.

| Miara                                     | Próg                                     | Co to znaczy po ludzku                                        |
| ----------------------------------------- | ---------------------------------------- | ------------------------------------------------------------- |
| Oczekiwany wynik po kosztach              | ≥ +0,2R na transakcję, dolna granica > 0 | Średnio zarabiasz 1/5 tego, co ryzykujesz w jednej transakcji |
| Sharpe po kosztach (poza treningiem)      | ≥ 1,5                                    | Zysk jest duży w stosunku do wahań kapitału                   |
| Probabilistic Sharpe Ratio                | ≥ 95%                                    | Wynik prawie na pewno nie jest dziełem przypadku              |
| Maksymalne obsunięcie (backtest i krachy) | ≤ 15%                                    | Najgorszy spadek kapitału od szczytu                          |
| Pokrycie przedziałów 80%                  | 77–83%                                   | Przedziały na kartach mówią prawdę                            |
| Paper trading a backtest                  | wynik w przedziale 80% z backtestu       | Na żywo działa tak jak w testach                              |
| Liczba transakcji w teście                | ≥ 300                                    | Dość danych, żeby wynikowi wierzyć                            |

Przykład arytmetyki: 10 transakcji tygodniowo po średnio +0,2R, przy 1R = 0,5% kapitału,
daje średnio ok. +1% kapitału tygodniowo. To średnia z dużymi wahaniami między tygodniami
i obowiązuje tylko wtedy, gdy progi utrzymają się na żywo.

## Największe problemy rynku i jak system je rozwiązuje

Każdy z tych problemów zabija typowe boty. Każdemu odpowiada konkretny element systemu
z sekcji Architektura i Strażnik ryzyka.

| Problem                                | Co się dzieje w praktyce                                           | Rozwiązanie w systemie                                                                                                                                                        |
| -------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Szum zamiast sygnału                   | Większość ruchów cen jest przypadkowa, a bot gra na losowe wahania | Model przewiduje rozkład wyniku, a nie cenę. Transakcja tylko w klasie A lub B, czyli gdy dolna granica zysku po kosztach jest dodatnia. Domyślny stan to „nic nie rób”       |
| Backtest kłamie (przeuczenie)          | Strategia świetna na historii, na żywo traci                       | Walidacja walk-forward z czyszczeniem danych (purged CV), zamrożony okres testowy, rejestr wszystkich prób, korekta za liczbę prób, obowiązkowy paper trading                 |
| Wyciek przyszłości (look-ahead)        | Model w testach „widzi” dane, których wtedy nie było               | Magazyn cech point-in-time: każda dana ma czas, w którym system ją otrzymał. Ten sam kod liczy cechy w testach i na żywo                                                      |
| Zmiana charakteru rynku (reżimu)       | Strategia trendowa traci w rynku bocznym i odwrotnie               | Detektor reżimu. Każda strategia ma listę reżimów, w których wolno jej grać. Przy niepewnym reżimie ryzyko jest automatycznie obniżane                                        |
| Zanik przewagi                         | To, co działało, przestaje działać, bo inni to odkryli             | Stały pomiar wyników na żywo względem oczekiwań. Strategia, która odstaje, jest automatycznie zmniejszana, a potem wyłączana. Fabryka strategii stale testuje nowe            |
| Koszty i poślizg                       | Prowizje, spread i funding zjadają mały zysk                       | Model kosztów w każdej decyzji. Zlecenia limit tam, gdzie się da. Pozycja nie większa niż ułamek płynności w arkuszu zleceń                                                   |
| Krach, czarny łabędź                   | Spadek o 30% w godzinę, depeg stablecoina, upadek giełdy           | Twarde limity strat, stop-lossy złożone na giełdzie (działają nawet przy awarii systemu), wyłącznik awaryjny przy anomaliach, monitoring giełd i stablecoinów, niska dźwignia |
| Kaskady likwidacji                     | Ceny „przebijają” poziomy, wybijając stopy, i wracają              | Mapa skupisk likwidacji i stopów. Stopy nie stoją na oczywistych poziomach. Setup „squeeze” zarabia na tym zjawisku                                                           |
| Manipulacje                            | Pump & dump, fałszywe zlecenia (spoofing), sztuczny wolumen        | Filtr jakości coinów (płynność, wiek, wiarygodny wolumen). Wykrywanie zleceń, które znikają przed realizacją. Zakaz gry na mikro-coinach                                      |
| Fałszywe newsy i szum w social mediach | Bot reaguje na plotkę lub zhakowane konto                          | LLM ocenia wiarygodność źródła i szuka potwierdzenia w kilku źródłach. News sam w sobie nie otwiera transakcji, tylko wzmacnia lub wstrzymuje sygnał                          |
| Wszystko spada razem z BTC             | 10 „różnych” pozycji to w praktyce jeden zakład                    | Limit łącznej ekspozycji na rynek (beta do BTC) i na grupy skorelowanych coinów                                                                                               |
| Awarie techniczne                      | API giełdy padło, dane się rozjechały, opóźnienia                  | Kontrola jakości danych, sygnał „żyję” każdego modułu, uzgadnianie pozycji z giełdą. Brak pewnych danych oznacza brak nowych pozycji                                          |
| Emocje człowieka                       | Ręczne „ratowanie” pozycji i łamanie reguł                         | Jednym kliknięciem możesz tylko zmniejszyć ryzyko. Zwiększenie limitów działa dopiero po 24 godzinach                                                                         |
| Czarna skrzynka                        | Nie wiesz, dlaczego system coś robi                                | Karta decyzji z powodami, wpływ każdej cechy (SHAP), dziennik decyzji i czat, w którym pytasz system „dlaczego”                                                               |

## Jak AI się uczy: proces krok po kroku

Modele ilościowe uczą się na historii rynku. LLM nie jest trenowany od zera: dostaje bazę
wiedzy, narzędzia i ściśle określone zadania. Każda strategia przechodzi tę samą ścieżkę,
zanim dotknie prawdziwych pieniędzy.

### Modele ilościowe (przewidywanie szans)

1. **Zebranie historii.** Minimum 3–5 lat świec i danych z rynku pochodnych dla głównych
   coinów. Historyczny arkusz zleceń kupuje się od dostawcy (np. Tardis.dev), a od
   pierwszego dnia projektu zapisujesz też własne dane na żywo.
2. **Etykietowanie metodą potrójnej bariery.** Dla każdego momentu, w którym skaner wykrył
   setup, sprawdzasz, co było pierwsze: cel (TP), stop-loss (SL), czy upływ czasu. To jest
   „poprawna odpowiedź”, której model się uczy.
3. **Obliczenie cech point-in-time.** Tym samym kodem, który działa na żywo.
4. **Trening.** Zespół 20 modeli LightGBM w wersji rozkładowej (kwantyle wyniku w R) dla
   każdej rodziny setupów. Walidacja walk-forward: trenuj na okresie A, testuj na
   następującym po nim B, przesuń okno i powtórz. Między A i B zostaje przerwa (embargo),
   żeby nic nie wyciekło.
5. **Kalibracja i przedziały.** Regresja izotoniczna koryguje prognozy, conformal
   prediction na osobnym okresie kalibracyjnym wyznacza przedziały, a krzywa
   ryzyko–pokrycie ustala próg selekcji. Szczegóły w sekcji Ocena okazji.
6. **Ocena ekonomiczna, nie „trafność”.** Liczy się zysk po kosztach, maksymalne
   obsunięcie kapitału, stosunek zysku do ryzyka (Sharpe) i stabilność w różnych latach,
   reżimach i coinach.
7. **Test na zamrożonych danych.** Ostatnie 6 miesięcy historii nie są używane podczas
   budowy. Strategia ma jedną próbę na tym okresie.
8. **Paper trading na żywo przez 4–8 tygodni.** Wyniki muszą mieścić się w przedziale
   przewidzianym przez backtest.
9. **Mały prawdziwy kapitał, potem skalowanie.** Wielkość rośnie tylko wtedy, gdy wyniki
   na żywo zgadzają się z testami.
10. **Ciągłe douczanie.** Co tydzień nowy model trenuje się na świeżych danych. Zastępuje
    stary tylko wtedy, gdy wygrywa z nim na danych, których żaden nie widział.

Oczekiwany wynik liczony jest w jednostkach ryzyka R (p = trafność, W = średnia wygrana
w R, strata przy stop-lossie = 1R):

```text
EV_R = p · W − (1 − p) − koszty_R
```

Decyzja opiera się na dolnej granicy EV (5. percentyl z bootstrapu), a nie na średniej.

### LLM (wiedza i rozumienie kontekstu)

- **Baza wiedzy (RAG):** opisy mechanizmów rynku, Twoje zasady, dokumentacja projektów,
  a przede wszystkim **katalog zdarzeń**. Każde historyczne zdarzenie (listing, unlock,
  hack, decyzja Fedu, zatwierdzenie ETF) ma policzoną reakcję cen po 1 h, 24 h i 7 dniach.
- **Narzędzia:** LLM może odpytać magazyn cech, wyniki modeli, katalog zdarzeń i źródła
  newsów. Nie zgaduje liczb, tylko je sprawdza.
- **Ścisłe formaty:** każdy news zamienia się w ustrukturyzowany rekord: typ zdarzenia,
  dotknięte coiny, kierunek, siła, wiarygodność źródła, pilność. Ten rekord trafia do
  modeli jako cecha.
- **Pomiar:** oceny LLM są zapisywane i porównywane z tym, co potem zrobił rynek. Typy
  newsów, przy których LLM się myli, dostają mniejszą wagę.
- **Fine-tuning** ma sens dopiero później, gdy zbierzesz kilka tysięcy własnych, ocenionych
  przykładów.

## Strażnik ryzyka: twarde reguły

Strażnik to zwykły kod z regułami, a nie model AI. Ma prawo weta wobec każdej decyzji
i działa nawet wtedy, gdy reszta systemu się myli. Wartości poniżej to punkt startowy do
ustawienia w konfiguracji.

| Reguła                     | Wartość startowa                                          | Co robi                                                                                         |
| -------------------------- | --------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Ryzyko na transakcję       | 0,5% kapitału                                             | Wielkość pozycji liczona tak, by uderzenie w stop-loss kosztowało najwyżej tyle                 |
| Dzienny limit straty       | 2% kapitału                                               | Po przekroczeniu: zero nowych pozycji do następnego dnia                                        |
| Maksymalne obsunięcie      | 10% od szczytu                                            | Ryzyko o połowę mniejsze; przy 15% system przechodzi w tryb Obserwacja i czeka na Twoją decyzję |
| Ekspozycja na jeden coin   | 20% kapitału                                              | Brak koncentracji w jednym aktywie                                                              |
| Łączna ekspozycja na rynek | 100% kapitału (beta do BTC)                               | Ogranicza zakład „wszystko w górę”                                                              |
| Dźwignia                   | maks. 2x                                                  | Chroni przed likwidacją przy gwałtownym ruchu                                                   |
| Liczba otwartych pozycji   | maks. 5                                                   | Kontrolowalność i ograniczenie korelacji                                                        |
| Filtr płynności            | min. 20 mln USD wolumenu dziennie                         | Tylko coiny, na których da się wejść i wyjść bez poślizgu                                       |
| Stop-loss                  | zawsze złożony na giełdzie                                | Działa nawet przy awarii systemu lub internetu                                                  |
| Wyłącznik anomalii         | ruch BTC > 5% w 15 min, depeg stablecoina, problem giełdy | Wstrzymanie nowych pozycji, zacieśnienie stopów                                                 |
| Jakość danych              | brak świeżych danych > 30 s                               | Brak nowych pozycji, alert do Ciebie                                                            |
| Zmiana limitów             | zwiększenie po 24 h, zmniejszenie od razu                 | Chroni przed decyzjami pod wpływem emocji                                                       |

## Panel kontrolny i karta decyzji: czytelność dla człowieka

Każda decyzja systemu ma być zrozumiała bez wiedzy o rynkach. Panel pokazuje, co system
widzi, co planuje i dlaczego, a Ty w każdej chwili możesz go zatrzymać.

### Przykładowa karta decyzji

> **SOL/USDT – KUPNO (long) · Klasa A**
>
> **Oczekiwany wynik:** +0,42R na transakcję · ostrożna dolna granica: +0,18R
>
> **Przedział (80% przypadków):** od −1R (stop-loss) do +2,3R
>
> **Historia:** 386 podobnych sygnałów poza danymi treningowymi. Wygrywa 47%, średnia
> wygrana 2,1R, średnia strata 1R.
>
> **Jakość oceny:** zgodnych 18 z 20 modeli · sytuacja znana · strategia na żywo zgodna
> z testami (ostatnie 50 transakcji).
>
> **Dlaczego:** Rynek jest w spokojnym trendzie wzrostowym. SOL wybił się z 5-dniowej
> konsolidacji przy wolumenie 2,3 raza wyższym niż średnio. Funding jest neutralny, więc
> rynek nie jest przegrzany. Duzi gracze wycofują SOL z giełd, co zwykle oznacza, że nie
> planują sprzedaży.
>
> **Plan:** wejście w strefie 182,40–183,10 (zlecenie limit) · stop-loss 177,90 · cel 1:
> 189,50 (połowa pozycji) · cel 2: 194,00 · wyjście, jeśli nic się nie stanie w 72 h.
>
> **Ryzyko:** 1R = 0,5% kapitału. Wielkość pozycji z ¼ Kelly, przycięta limitami strażnika.
>
> **Co unieważnia sygnał:** zejście BTC poniżej dziennego wsparcia albo negatywny news
> o sieci Solana.

(Liczby w przykładzie są ilustracyjne.)

### Ekrany panelu

- **Stan systemu:** światła zielone, żółte i czerwone dla każdego modułu (dane, modele,
  giełda, ryzyko).
- **Pogoda rynkowa:** aktualny reżim opisany jednym zdaniem i jego historia.
- **Okazje na żywo:** lista setupów wykrytych teraz, z kartą decyzji. Również odrzucone,
  z powodem odrzucenia.
- **Pozycje i wynik:** otwarte pozycje, zysk/strata, wykorzystanie limitów ryzyka jako
  paski postępu.
- **Zdrowie strategii:** każda strategia z wynikiem na żywo na tle oczekiwań z backtestu
  i stanem: aktywna, zmniejszona, wyłączona. Obok wykres kalibracji, pokrycie przedziałów
  i wynik każdej klasy osobno.
- **Dziennik decyzji:** każda decyzja z pełnym uzasadnieniem, do przeszukania
  i odtworzenia.
- **Czat z systemem:** pytasz „dlaczego nie kupiłeś ETH?” albo „co się dziś działo?”. LLM
  odpowiada na podstawie dziennika i danych, nie z wyobraźni.
- **Alerty na Telegram:** nowa okazja, otwarcie, zamknięcie, uruchomienie wyłącznika,
  awaria.

### Tryby pracy

| Tryb       | Co robi system                                                | Kiedy                                     |
| ---------- | ------------------------------------------------------------- | ----------------------------------------- |
| Obserwacja | Analizuje i pokazuje okazje, niczego nie handluje             | Start projektu, po dużych stratach        |
| Paper      | Handluje wirtualnymi pieniędzmi na prawdziwych cenach         | Test każdej nowej strategii               |
| Półautomat | Bot przygotowuje zlecenie, Ty zatwierdzasz jednym kliknięciem | Pierwsze tygodnie z prawdziwym kapitałem  |
| Automat    | Bot sam otwiera i zamyka w granicach limitów strażnika        | Gdy wyniki na żywo zgadzają się z testami |

## Stack technologiczny

Całość da się zbudować w Pythonie na jednym serwerze (VPS z 8–16 GB RAM) i skalować
dopiero, gdy będzie trzeba.

| Warstwa                  | Narzędzia                                                                                     | Uwagi                                                   |
| ------------------------ | --------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Język i asynchroniczność | Python 3.12, asyncio                                                                          | Jeden język dla danych, modeli i panelu                 |
| Dane z giełd na żywo     | WebSockety giełd, ccxt / ccxt.pro, cryptofeed                                                 | Świece, transakcje, arkusz zleceń, funding, likwidacje  |
| Dane historyczne         | Tardis.dev, API giełd                                                                         | Arkusz zleceń i transakcje z przeszłości                |
| On-chain                 | Glassnode lub CryptoQuant, Whale Alert, Dune                                                  | Przepływy na giełdy, stablecoiny, duże portfele         |
| Newsy i social           | CryptoPanic, X API, Telegram (Telethon), RSS giełd i projektów                                | Wejście dla analityka LLM                               |
| Kolejka zdarzeń          | Redis Streams na start, Redpanda/Kafka później                                                | Łączy moduły, zapisuje każde zdarzenie                  |
| Bazy danych              | ClickHouse lub TimescaleDB (szeregi czasowe), Redis (stan bieżący), Parquet (surowe archiwum) | Point-in-time z czasem otrzymania                       |
| Obliczenia cech          | Polars, NumPy, Numba                                                                          | Ten sam kod w testach i na żywo                         |
| Modele                   | LightGBM, scikit-learn, hmmlearn, PyTorch (opcjonalnie), Chronos/TimesFM (opcjonalnie)        | Gradient boosting jako fundament                        |
| Strojenie i wyjaśnianie  | Optuna, SHAP                                                                                  | Licznik wszystkich prób, wpływ cech na decyzję          |
| Backtest                 | Własny silnik zdarzeniowy; vectorbt do szybkich badań                                         | Realistyczne wypełnienia zleceń i koszty                |
| Śledzenie modeli         | MLflow                                                                                        | Wersje modeli, porównania, powrót do poprzedniej wersji |
| LLM                      | Claude API (structured outputs, tool use), baza wektorowa pgvector lub Qdrant                 | Analityk newsów, narrator, czat                         |
| Panel                    | Streamlit na start, później Next.js + FastAPI                                                 | Wykresy: Plotly lub TradingView Lightweight Charts      |
| Monitoring i alerty      | Grafana, Prometheus, bot Telegram                                                             | Stan modułów, opóźnienia, alarmy                        |
| Uruchamianie             | Docker Compose, cron / Prefect                                                                | Każdy moduł w osobnym kontenerze                        |
| Niepewność i kalibracja  | MAPIE (conformal, EnbPI), crepes, NGBoost, venn-abers, scikit-learn (IsotonicRegression)      | Przedziały z gwarancją pokrycia, korekta prognoz        |
| Nowość sytuacji i dryf   | scikit-learn (IsolationForest), Evidently AI                                                  | Wykrywa nieznane warunki rynku i zmianę danych          |
| Statystyka wyników       | SciPy, arch (bootstrap), własne funkcje PSR i CUSUM                                           | Dolne granice wyniku, zdrowie strategii na żywo         |

## Jak to zbudować: kolejność

Każdy krok kończy się testem. Następny zaczyna się dopiero wtedy, gdy test przejdzie.

1. **Dane.** Zbieranie na żywo, zapis, kontrola jakości, pobranie historii.
   - Test: tydzień bez dziur w danych; historia i dane na żywo dają identyczne cechy.
2. **Laboratorium.** Silnik cech, backtester zdarzeniowy z kosztami, dwie proste strategie
   bez ML jako punkt odniesienia.
   - Test: backtester odtwarza ręcznie policzone transakcje co do grosza.
3. **Modele i ocena okazji.** Etykiety potrójnej bariery, zespół 20 modeli rozkładowych,
   kalibracja, conformal prediction, detektor nowości, klasy A i B.
   - Test: strategia z ML bije wersję bez ML na zamrożonym okresie, a pokrycie przedziałów
     mieści się w 77–83%.
4. **Detektor reżimu, silnik decyzji, strażnik ryzyka.**
   - Test: testy na historycznych krachach (marzec 2020, maj 2021, Luna 2022, FTX 2022,
     sierpień 2024) nie łamią limitów.
5. **Analityk LLM i panel.** Przetwarzanie newsów, katalog zdarzeń, karty decyzji, alerty,
   czat.
   - Test: każdą kartę decyzji rozumiesz bez pytania kogokolwiek.
6. **Paper trading na żywo.** Cały system w trybie Paper.
   - Test: wszystkie progi z sekcji Oczekiwany wynik, aż do 100 transakcji.
7. **Bot i mały kapitał.** Tryb Półautomat, potem Automat.
   - Test: 2–3 miesiące zgodności z testami, zanim kapitał wzrośnie.

Od pierwszego kroku dane na żywo zapisują się bez przerwy. Każdy miesiąc własnych danych
z arkusza zleceń to materiał do nauki, którego później nie da się odtworzyć za darmo.

## Inne ważne rzeczy

1. Brak przewagi oznacza brak transakcji. „Nic nie robić” to najczęstsza i poprawna
   decyzja.
2. Trafność powyżej 80% w backteście traktuj jako błąd, dopóki nie udowodnisz, że nim nie
   jest.
3. Licz wszystkie próby. Każda przetestowana wersja strategii trafia do rejestru, a wynik
   koryguje się o liczbę prób.
4. Żadna strategia nie trafia na prawdziwe pieniądze bez pełnej ścieżki: backtest,
   zamrożony test, paper trading.
5. Strażnik ryzyka zawsze ma ostatnie słowo i nie jest modelem AI.
6. Stop-loss zawsze leży na giełdzie, nie tylko w pamięci systemu.
7. Wersjonuj wszystko: dane, cechy, modele, konfigurację. Każdą decyzję da się odtworzyć
   dokładnie.
8. Jeden kod dla testów i rynku na żywo.
9. Strategia, która przestała działać, jest wyłączana automatycznie, bez sentymentów.
10. Bezpieczeństwo: klucze API bez prawa wypłaty, lista dozwolonych adresów IP, osobne
    subkonto dla bota, 2FA na giełdzie, klucze poza kodem (plik .env poza repozytorium albo
    menedżer sekretów).
11. Start na darmowych danych z giełdy. Płatne dane (Tardis, Glassnode) dopiero wtedy, gdy
    konkretna strategia ich potrzebuje.
12. Na start kapitał, którego strata nie zmieni Twojego życia.
