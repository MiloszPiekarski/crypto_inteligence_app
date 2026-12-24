# Recenzja: silnik decyzji i dziennik (E21a, BA2, część 1)

- **Zakres:** `brain/_impl/decision.py`, `journal.py`, `proven.py`, testy i wzorzec decyzji.
- **Recenzent:** niezależny agent, 24.12.2026, osobny katalog roboczy, tylko odczyt.
- **Runda 1:** „można scalać po poprawkach”, 13 uwag, żadnej krytycznej. Przy pustej liście
  dowodów żadna droga nie dała klasy A/B; niezależny przelicznik limitów na 96 000 kart: 0 naruszeń.

## Uwagi i co z nimi zrobiliśmy

| Nr  | Waga   | Uwaga                                                                                               | Poprawka                                                                                                                                                |
| --- | ------ | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| S1  | ważna  | niepewny reżim nie zmniejszał ryzyka klas A i B: połowa liczona przed przycięciem do limitu znikała | ¼ Kelly przycięte do limitu, dopiero potem połowa; test dla A i B                                                                                       |
| S2  | ważna  | dziennik zapisywał wpisy nie do odtworzenia (NaN, zły typ); złe pole jednej okazji wywracało cykl   | ścisła kontrola `Regime`, `Opportunity` i oceny przy budowie; NaN z rynku zapisuje się i odtwarza razem z odmową; `record` sprawdza zapis przed decyzją |
| S3  | ważna  | reżim bez czasu: zatrzymany detektor przepuszczałby okazje bez końca                                | `Regime.known_ms`, odmowa po 2 h i przy czasie z przyszłości                                                                                            |
| S4  | ważna  | ręcznie zbudowana karta mogła udawać klasę A (wbrew BA-5)                                           | `DecisionCard` sama odrzuca klasę bez dowodu, niezgodność ze zleceniem i trybem; druga kontrola w dzienniku zostaje                                     |
| S5  | ważna  | wzorzec nie wymuszał nowej wersji silnika przy zmianie wielu reguł                                  | 200 cykli z rzadkimi sytuacjami i te same 200 z podstawionym dowodem (klasy A i B); test sprawdza listę 31 powodów, które wzorzec ma poruszyć           |
| S6  | drobna | nie wiadomo, który model i jaki plan opisuje ocena                                                  | pole `model` = setup i wersja; dowód dla rodziny razem z horyzontem i wejściem (`breakout/1h/limit`)                                                    |
| S7  | drobna | cienie zajmowałyby miejsca prawdziwym kartom                                                        | decyzja w ADR-0014 BA-9: osobny portfel cienia, warunek przed pierwszym wpisem na liście dowodów                                                        |
| S8  | drobna | krok ceny potrafił zmienić zysk z 2 R na 2,5 R                                                      | odmowa, gdy ryzyko albo zysk w R zmienia się o ponad 5%; poprawiony opis                                                                                |
| S9  | drobna | short na rynku spot przechodził                                                                     | pola `exchange` i `market`; short i zbieranie fundingu na spot: odmowa                                                                                  |
| S10 | drobna | uszkodzony wpis rzucał różne wyjątki                                                                | `replay` zawsze `JournalError`                                                                                                                          |
| S11 | drobna | opis karty: odmowa dopiero w 4. wierszu, zależność od ustawień dziesiętnych, brak ważności          | odmowa w nagłówku, stała precyzja, ważność limitu, pewność stanu rynku i powód zmniejszenia; test słowo w słowo                                         |
| S12 | drobna | powtórzona para i rodzina kasowała cały cykl                                                        | powtórki dozwolone: jedna pozycja, reszta z odmową „coin zajęty”                                                                                        |
| S13 | drobna | okno wejścia inne niż w laboratorium o mniej niż minutę                                             | te same 60 minut co `label_r`; test porównuje minuta po minucie                                                                                         |

Suma SHA-256 wykrywa uszkodzenie wpisu, ale nie podmianę całego wpisu ani jego usunięcie. Ma przed
tym chronić zapis w bazie tylko do dopisywania (następna część BA2).

## Runda 2 (commit `75f15a38`): poprawki i detektor reżimu

Werdykt: „można scalać po poprawkach”. Poprawki S1–S13 potwierdzone własnym odtworzeniem, detektor
nie nadawał się do podłączenia. Liczby o detektorze pochodzą z symulacji recenzenta (20 coinów, 5 lat
godzin, skupiona zmienność, grube ogony), nie z prawdziwego rynku.

| Nr  | Waga   | Uwaga                                                                                    | Co zrobiliśmy                                                                                                                                             |
| --- | ------ | ---------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T1  | ważna  | nazwa stanu bywała fałszywa: krach −12% nazwany „przegrzany wzrost”, „panika” bez paniki | panika jako jawna reguła, nazwy z odstępem, kontrola ostatniej doby i odległości od stanu. W tej samej symulacji krach ≤ −12% to panika w każdej godzinie |
| T2  | ważna  | pewność stanu zawyżona (≥ 0,99 przy trafności 0,84)                                      | nazwa „dopasowanie”, próg niepewności 0,90 zamiast 0,60, ograniczenie zapisane w ADR. Kalibracja na prawdziwej historii przed podłączeniem                |
| T3  | ważna  | karta pokazywała drugą „pewność”, wbrew W1                                               | liczba usunięta z karty; test dla każdej klasy                                                                                                            |
| T4  | ważna  | przy rzadkiej panice uczenie zwykle odmawiało (8 z 13)                                   | uczenie bez godzin paniki. W tej samej symulacji (panika rzadka) po poprawce 6 z 6 udanych                                                                |
| T5  | ważna  | plik modelu przyjmował uszkodzone dane                                                   | skrót modelu, kontrola kowariancji i chwili uczenia, zawsze `RegimeError`; skrót modelu w karcie i dzienniku                                              |
| T6  | drobna | wzorzec nie wymuszał nowej wersji silnika                                                | odcisk decyzji wzorca (`journal.RULES`) wchodzi do wersji silnika; w cyklach także krok ceny i złe poziomy                                                |
| T7  | drobna | zły typ jednej okazji blokował cykl                                                      | `Opportunity` sprawdza typy wszystkich pól; niepoprawny Unicode to `JournalError` przed decyzją                                                           |
| T8  | drobna | „połowa ryzyka” na karcie, choć wielkość wyznaczył inny limit                            | tekst: „limit ryzyka o połowę niższy”                                                                                                                     |
| T9  | drobna | nazwa zmieniała się ok. raz na dobę                                                      | średnia z 6 godzin; w symulacji 0,5–0,6 zmiany na dobę                                                                                                    |
| T10 | drobna | stare obserwacje dało się podać jako świeże, model bez terminu ważności                  | koniec danych razem z obserwacjami, model ważny 45 dni, opisany kontrakt fundingu                                                                         |
| T11 | drobna | luki w testach detektora                                                                 | testy przepisane: każda reguła nazwy osobno, granice, rzadka panika, uszkodzone pliki                                                                     |

Uwaga do S13 (wejście dla okazji sprzed 1–3 min) przechodzi do BA4: biurko wypełnia zlecenie od
późniejszej z dwóch chwil, początku okna i złożenia zlecenia.

## Runda 3 (commit `ca13e553`): dziennik w bazie, dane i pętla na żywo, detektor rg-2

Werdykt: „po poprawkach”, R1 blokująca. Recenzent pracował na atrapach giełdy i dziennika
w pamięci; bazy i prawdziwych odpowiedzi giełd nie sprawdzał. Wszystkie uwagi przyjęte.

| Nr  | Waga      | Uwaga                                                                                                                                    | Co zrobiliśmy                                                                                                                                                                         |
| --- | --------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | blokująca | po starcie procesu albo przerwie okazje powstawały ze starych świec (412 z 419 zgód w próbie), bo cała strona miała jedną chwilę odbioru | chwila decyzji = koniec świecy; test `LiveFeed` → `opportunities` po 40 startach i po przerwie 4 min                                                                                  |
| R2  | wysoka    | cykl podpisany „inną wersją silnika” kasował zatrzymanie i stratę, a `replay` mówił ZGODNY                                               | jawna lista dawnych wersji, suma wewnętrzna i niezmienniki cyklu i cen; 20 fałszerstw w testach                                                                                       |
| R3  | wysoka    | data wsteczna omijała 24 h czekania na poluzowanie limitu                                                                                | czas w dzienniku tylko naprzód, chwilę polecenia stawia `Brain`, `replay` porównuje z zegarem bazy                                                                                    |
| R4  | średnia   | ta sama okazja dostawała zgodę w trzech cyklach, a minuta mogła być policzona dwa razy                                                   | zlecenia i pozycje biurka zajmują limity, okazja sprzed końca poprzedniej transakcji przepada, jeden cykl na minutę                                                                   |
| R5  | średnia   | obrót, funding i opisy instrumentów sprzed awarii uchodziły za aktualne                                                                  | terminy ważności; nieudany funding jest ponawiany od razu                                                                                                                             |
| R6  | średnia   | możliwa trwała, cicha dziura w świecach                                                                                                  | zapas w zapytaniu, kontrola ciągłości, pobranie okna od nowa                                                                                                                          |
| R7  | średnia   | „spokojny wzrost” przy rynku spadającym o 3% na dobę                                                                                     | wzrost nie przy dobie ≤ −1%, spadek nie przy ≥ +1%, bok nie przy ruchu ≥ 3%; ustalone z definicji przed pomiarem na prawdziwej historii                                               |
| R8  | średnia   | ADR zbyt optymistyczny co do odmów uczenia                                                                                               | zdanie poprawione, oba pomiary podane; rozstrzygnie `brain-regime`                                                                                                                    |
| R9  | niska     | `regime --live` wypisywał udział stanu z zamrożonego okresu                                                                              | przy odmowie sam komunikat bez liczb                                                                                                                                                  |
| R10 | niska     | zatrzymanie przed startem i z niezapisywalnym powodem ginęło; brak limitu czasu zapisu; pusty dziennik = sukces                          | zatrzymanie zakłada portfel i czyści tekst; `statement_timeout` 10 s; pusty dziennik to kod 1. Wersja reguł przy innych poleceniach niż ceny: ich zmiana wymaga nowego schematu wpisu |

Przy R1 asystent znalazł pokrewny błąd: zlecenie z zatwierdzonej później okazji mogło wypełnić się
w minutach sprzed zgody. Teraz działa od pierwszej pełnej minuty po decyzji.

Do potwierdzenia jednym prawdziwym przebiegiem przed wdrożeniem: limity i świeżość
`history-candles` oraz limity zapytań o funding na OKX.

## Runda 4 (commit `753a0457`): poprawki rundy 3, biurko, koszty ×2 i krachy

Werdykt: „po poprawkach”. Zgody na stare dane ani zaglądania w przyszłość recenzent nie znalazł.
Dziennik sprawdził w pamięci i na lokalnym Postgresie 16, giełda była atrapą. Wszystkie uwagi przyjęte.

| Nr  | Waga            | Uwaga                                                                                       | Co zrobiliśmy                                                                                                                                               |
| --- | --------------- | ------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| U1  | wysoka          | funding ginął, gdy transakcja zamknęła się przed poznaniem stawki albo wypełniła w przerwie | stawki także dla czekających zleceń, pytanie co minutę w godzinie rozliczenia, korekta wyniku po zamknięciu (do 12 h), zawsze po cenie godziny rozliczenia  |
| U2  | wysoka, uśpiona | wpis dawnej wersji mógł zgubić stratę, dopisać zysk albo zmienić ilość                      | `former.py`: transakcje, wyniki i zlecenia przeliczone z cen i kart (usunięte w rundzie 5)                                                                  |
| U3  | wysoka          | jedno polecenie z zegarem o dobę do przodu zatrzymywało mózg na dobę                        | chwilę polecenia podaje baza, cykl i ceny z obcym zegarem nie wchodzą. Kontrola jest w kodzie zapisu, nie w wyzwalaczu; skoku zegara samej bazy nie wykryje |
| U4  | średnia         | pozycja na coinie bez świec blokowała biurko na stałe                                       | minuty i funding także dla par z transakcjami spoza listy; po 24 h bez świec koniec z powodem `gap`                                                         |
| U5  | średnia         | wznowienie przed następną świecą kasowało „zamknij wszystko”                                | rozkaz zapisany w transakcji, niezależnie od zatrzymania                                                                                                    |
| U6  | średnia         | `crash` nie wykrywał braku większości limitów                                               | trzy scenariusze, ryzyko liczone z ceny i ilości, warunek pięciu otwartych pozycji, test zdjęcia każdego limitu, który da się złamać                        |
| U7  | średnia         | raport chował otwartą stratę i kruchą średnią                                               | otwarte pozycje w sumie, osobny wynik zakończeń strażnika, dopisek przy średniej, ostrzeżenie poniżej 100 transakcji                                        |
| U8  | średnia         | czekające zlecenie wypełniało się w wyciszeniu po anomalii i w minucie zatrzymania          | kasowane w obu przypadkach                                                                                                                                  |
| U9  | niska           | pięć zdań w dokumentach niezgodnych z kodem                                                 | poprawione                                                                                                                                                  |
| U10 | niska           | znak NUL w poleceniu właściciela psuł `replay` na zawsze                                    | czyszczenie tekstu wszystkich poleceń; test na prawdziwej bazie                                                                                             |

## Runda 5 (commit `4503df1a`): sprawdzenie poprawek rundy 4

Werdykt: „po poprawkach”. Niezależny rachunek fundingu zgodził się w ponad 1200 transakcjach na 34
losowych portfelach, zegar, zatrzymanie i `replay` działały na lokalnym Postgresie, a kontroler krachów
jest niezależny tak, jak opisano. Wszystkie uwagi przyjęte.

| Nr  | Waga             | Uwaga                                                                          | Co zrobiliśmy                                                                                                                        |
| --- | ---------------- | ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| W1  | wysoka, uśpiona  | kontrola wpisów dawnej wersji odrzucała prawdziwe wpisy (60 z ok. 16 tys.)     | cała kontrola usunięta: stare wpisy sprawdza stara wersja i podaje sumę, nowa przyjmuje tylko łańcuch z tą sumą (`--trusted`)        |
| W2  | średnia          | minuta przerwy w naszej sieci kasowała zlecenia i zacieśniała stopy na godzinę | brak odpowiedzi także o USDC = stan nieznany (odmowa), nie anomalia; anomalia kasuje zlecenia od chwili wykrycia, nie wstecz         |
| W3  | średnia, uśpiona | pięć fałszerstw dawnej wersji nadal przechodziło                               | jak W1; test: żadna zmiana starej części nie przechodzi                                                                              |
| W4  | średnia          | po restarcie para spoza listy od razu traciła pozycję                          | koniec bez świec zgłasza pętla, dopiero po godzinie pytania o parę                                                                   |
| W5  | średnia          | wiszące zapytanie o funding blokowało decyzje                                  | świece najpierw, reszta ma 6 s, funding najwyżej raz na minutę                                                                       |
| W6  | niska            | stawki w złej kolejności kasowały wcześniejsze rozliczenie                     | każda godzina rozliczana osobno. Rozliczenie wewnątrz luki (`gap`) nie jest liczone; takie transakcje nie wchodzą do oceny strategii |
| W7  | niska            | raport bez drugiego argumentu ukrywał otwartą stratę                           | biurko jest wymaganym argumentem, raport podaje też liczbę nierozliczonych transakcji                                                |

## Runda 6 (commit `312f6dba`): sprawdzenie poprawek rundy 5

Werdykt: **można scalić, bez wdrożenia na serwer.** Rachunek fundingu zgodził się w kolejnych 1036
transakcjach, a zmiana reguł w losowym miejscu 28 portfeli odtwarzała ten sam stan. Wszystkie uwagi
przyjęte.

| Nr  | Waga             | Uwaga                                                                            | Co zrobiliśmy                                                                                    |
| --- | ---------------- | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| X1  | średnia, uśpiona | suma nie obejmowała rodzaju wpisu, więc jego podmiana ukrywała stratę w raporcie | rodzaj i portfel są w treści; test zmienia każde pole wiersza                                    |
| X2  | średnia          | krach w czasie pełnej awarii giełdy nie był anomalią                             | strażnik dostaje największy ruch BTC z okien, których poprzedni cykl nie znał (ostatnia godzina) |
| X3  | niska            | wiszące świece wyglądały jak awaria naszej sieci                                 | odpowiedź o USDC porównywana z początkiem pobrania, nie minuty                                   |
| X4  | niska            | pięć wiszących par blokowało funding pozostałych                                 | kolejność od najdawniej pytanej pary                                                             |
| X5  | niska            | dobowa przerwa sieci zamykała pozycje jako `gap`                                 | tylko gdy świece BTC przychodzą                                                                  |
| X6  | niska, uśpiona   | procedura nie obejmowała zmiany formatu wpisu                                    | opisana w ADR-0014, BA-11; przenoszenia stanu jeszcze nie ma                                     |

Poprawki rundy 6 sprawdzają testy z tych samych scenariuszy, recenzent ich nie oglądał. Nikt nie
sprawdził krachów, detektora ani API giełd na prawdziwych danych; to warunek wdrożenia.
