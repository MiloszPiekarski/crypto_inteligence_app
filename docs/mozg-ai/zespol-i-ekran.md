# Zespół agentów i ekran biurka (BA6 i BA8): projekt

- **Zgoda:** ADR-0014, decyzja D3 (24.12.2026). Zakres: atrapa modelu językowego, zero kosztów,
  tylko wirtualne pieniądze, strażnik ryzyka bez zmian, bez kart A i B bez dowodu przewagi.
- **Etap:** `E21b` (M5). Zaliczenie: G21b po G21a, bez zmian.
- **Plan i postęp:** [`biurko-ai.md`](biurko-ai.md). Ten plik opisuje, jak to ma działać.

## Co właściciel ma zobaczyć

Jeden ekran „Mózg AI”. Od góry: czy biurko działa i czy strażnik pozwala handlować, wirtualny
kapitał i otwarte pozycje, ostatnie okazje z powodem każdej odmowy, a przy każdej okazji głosy
agentów za i przeciw z liczbą, źródłem i godziną. Jest też przycisk „Zatrzymaj”.

## Zasady

1. **Agent podaje fakt, nie prognozę.** Dowód to jedna liczba ze źródłem i czasem oraz to, czy
   liczba wspiera kierunek okazji, przeczy mu, czy jest neutralna. Nie ma w nim „pewności” ani
   szansy na zysk (zasada W1).
2. **Brak świeżych danych = brak dowodu.** Agent wpisuje powód („brak danych od 14 min”, „za mało
   minut z ostatnich 60”) i nigdy nie wstawia zera ani ostatniej znanej liczby.
3. **Dowody niczego nie decydują.** Żaden nie ma zmierzonej przewagi, więc nie wchodzą do
   `CycleInput`. Powstają dopiero po zapisaniu decyzji i leżą w osobnej tabeli. Cecha, która okaże
   się przydatna, trafi do decyzji tylko przez laboratorium i rejestr prób.
4. **Tekst z zewnątrz to dane.** Tytuł newsa nie trafia do instrukcji modelu, a odpowiedź modelu
   przechodzi przez schemat i walidator liczb. Na ekranie tytuł jest zwykłym tekstem, a odnośnik
   tylko `https`.
5. **Tryb cienia nie udaje sygnału** (D2): żaden panel, opis karty ani tekst modelu nie mówi
   „kup” ani „sprzedaj”, a przy wyniku stoi „wirtualne, bez dowodu przewagi”.

## Zespół

Progi, od których liczba jest warta uwagi, są wartościami startowymi zapisanymi w kodzie z numerem
wersji zespołu. To opis słowny liczby, a nie strategia, więc progów nie dobiera się do wyników.

| Agent           | Jedna liczba                                                    | Źródło                          | Kiedy milczy                         |
| --------------- | --------------------------------------------------------------- | ------------------------------- | ------------------------------------ |
| Trend           | zmiana ceny z 4 h w jednostkach zwykłych wahań                  | świece kontraktów OKX           | dziura albo świeca starsza niż 3 min |
| Bitcoin         | zmiana BTC z 1 h                                                | świece kontraktów OKX           | jak wyżej; przy okazji na BTC        |
| Stan rynku      | nazwa z detektora (BA-19)                                       | detektor                        | detektor bez zaliczonego pomiaru     |
| VWAP            | odległość ceny od średniej ważonej obrotem z 60 min             | transakcje spot OKX i Bybit     | mniej niż 90% minut okna             |
| Arkusz          | przewaga zleceń kupna nad sprzedażą, średnia z 15 min           | arkusz spot OKX i Bybit         | jak wyżej                            |
| Przepływ (CVD)  | kupujący minus sprzedający w obrocie z 60 min                   | transakcje spot OKX i Bybit     | jak wyżej                            |
| Rozpiętość      | różnica cen kupna i sprzedaży; za szeroka przeczy każdej okazji | arkusz spot OKX i Bybit         | jak wyżej                            |
| Funding         | opłata za 8 h; wysoka przeczy zajmowaniu strony, która płaci    | OKX                             | stawka starsza niż 9 h               |
| Otwarte pozycje | zmiana OI z 60 min razem ze zmianą ceny                         | kontrakty OKX i Bybit           | mniej niż 90% minut okna             |
| Basis           | kontrakt wobec rynku spot, średnia z 15 min                     | kontrakty OKX i Bybit           | jak wyżej                            |
| Likwidacje      | zlikwidowane długie minus krótkie z 60 min, jako część obrotu   | Bybit (OKX podaje tylko próbkę) | jak wyżej                            |
| Makro           | godziny do najbliższej decyzji Fed albo danych CPI              | kalendarz w repozytorium        | kalendarz się skończył               |
| Newsy           | siła dobrych minus złych newsów o walucie z doby                | tytuły, ocena modelu            | brak ocenionych newsów               |
| Nastroje        | indeks strachu i chciwości; samo tło, nigdy argument            | alternative.me                  | dane starsze niż 3 dni               |
| Stablecoiny     | zmiana podaży z 7 dni                                           | DefiLlama                       | jak wyżej albo dziura w danych       |

Mózg handluje kontraktami, a arkusz i transakcje zbieramy z rynku spot, więc źródło przy liczbie
mówi to wprost.

**Sceptyk** dostaje tylko kierunek okazji i odczyty, bez rodziny i uzasadnienia skanera. Wybiera
najmocniejszy argument przeciw i mówi, czego zespół nie wie. Gdy nie ma żadnego argumentu przeciw,
mówi to wprost, zamiast go wymyślać. Najpierw jest zwykłym kodem.

**Dane dzienne** (nastroje i stablecoiny) leżą w bazie, więc konto mózgu dostało odczyt pięciu
kolumn tabeli `ext_daily`. Liczba adresów i opłaty z sieci dotyczą tylko BTC i ETH i zmieniają się raz
dziennie, więc nie są osobnym agentem.

**Czego nie robimy:** „Whale Watch” i przepływy ETF (brak darmowego źródła na żywo, decyzja W2)
oraz mapa skupisk likwidacji (giełdy nie podają cen likwidacji otwartych pozycji, więc byłaby
zgadywaniem; ADR-0014, BA-21). Pokazujemy tylko likwidacje, które zaszły.

## Dane i przepływ

```mermaid
flowchart LR
  S[proces stream] -- agents.json co minutę --> B[mózg]
  O[OKX] --> B
  B --> D[(brain_ledger:<br/>decyzja)]
  B -- po decyzji --> E[(brain_evidence:<br/>głosy agentów)]
  D --> A[API]
  E --> A
  A --> P[ekran Mózg AI]
  P -- Zatrzymaj --> Q[(brain_requests)]
  Q --> B
```

- **`agents.json`:** proces `stream` zapisuje obok `stream.json` ostatnią godzinę minuta po minucie,
  bez sum. Mózg sam liczy, ile minut okna zna, więc po restarcie zbierania nie powstanie „suma
  z godziny” z pięciu minut. Plik zepsuty, za duży albo stary = brak dowodu. Danych późniejszych
  niż chwila decyzji agent nie bierze.
- **`brain_evidence`:** jeden wiersz na okazję, związany z numerem i sumą wpisu dziennika. Tylko do
  dopisywania, treść według `packages/contracts/decision/desk-evidence.v1`. Do tego
  `brain_team`: ostatni odczyt każdej pary, nadpisywany co minutę.
- **Dowody nie spowalniają mózgu:** liczą się po zapisanym cyklu, z limitem czasu zapisu. Każdy ich
  błąd trafia do logu i nie cofa decyzji ani nie kończy procesu.

## Zatrzymanie i wznowienie

1. **Prośba z panelu.** Tylko administrator po silnym logowaniu (`require_role`, jak panel
   administratora). Rodzaje dozwolone w bazie: „zatrzymaj”, „zatrzymaj i zamknij pozycje”,
   „zmniejsz ryzyko”. W polu „kto” jest publiczny identyfikator konta, nigdy e-mail, bo
   z dziennika nie da się go usunąć.
2. **Osobne zadanie w mózgu** z własnym połączeniem zagląda do próśb co 3 s, niezależnie od cyklu,
   i pierwszy raz przed pierwszym cyklem po starcie. Dziennik i tak zapisuje metodą „porównaj
   i zamień”, więc zatrzymanie w trakcie cyklu unieważnia cykl.
3. **Bez powtórzeń.** Wpis w dzienniku i oznaczenie prośby jako wykonanej idą w jednej transakcji.
   Baza dopuszcza jedną oczekującą prośbę danego rodzaju i najwyżej 3 „zmniejsz ryzyko” na dobę
   (każda dzieli limity na pół).
4. **Stare prośby.** „Zmniejsz ryzyko” wygasa po 15 min. „Zatrzymaj” nie wygasa, bo ma zadziałać
   także po awarii mózgu, a wznowienie unieważnia tylko te prośby, których numery właściciel
   poda; prośbę, której nie widział, mózg wykona po wznowieniu.
5. **Ekran nie udaje.** Osobno pokazuje „prośba wysłana”, „zatrzymane o …” i „mózg nie działa,
   prośba czeka”.
6. **Wznowienie tylko na serwerze.** Polecenie `python -m goatcash.brain owner restart` dla
   właściciela, z osobnym potwierdzeniem przy przekroczonym spadku kapitału. Powstaje razem
   z przyciskiem i przed nim, żeby zatrzymanie nie było drogą w jedną stronę. Tak samo
   `owner limits --restore`: limity po „zmniejsz ryzyko” wracają po 24 h. Panel nie umie wznowić
   ani podnieść limitu.

**Konta bazy.** `goatcash_api` zostaje bez zmian (tylko odczyt danych rynkowych). Ekran dostaje
osobne konto `goatcash_desk`: odczyt dziennika, dowodów i próśb oraz dopisanie prośby (kolumny
rodzaj i kto). Konto `goatcash_brain` dostaje dopisywanie dowodów, zapis ostatniego odczytu, odczyt
próśb i oznaczenie wykonania.

## Newsy i wstrzymanie coina (część 3)

- **Wstrzymuje silnik decyzji, nie strażnik.** Strażnik zostaje bez zmian (D3). Wstrzymanie jest
  polem `CycleInput`, więc widać je w dzienniku i da się odtworzyć. To pole wchodzi do formatu
  wpisu, zanim mózg ruszy na serwerze. Stare wpisy bez niego też da się odczytać; nowy portfel jest
  potrzebny dopiero po zmianie pól strażnika, limitów albo biurka (BA-11).
- **Działa tylko w stronę ostrożności:** zakaz nowych pozycji na coinie. Niczego nie otwiera, nie
  zamyka i nie zmienia limitów.
- **Ograniczenia, bo news może być fałszywy:** coin musi być z naszych 20 par, wstrzymanie trwa
  najwyżej 6 h, naraz najwyżej 5 coinów (przy większej liczbie: najpilniejsze i ostrzeżenie), a powód
  widać na ekranie przy każdej okazji odrzuconej z tego powodu (listy wstrzymanych coinów nie ma).
- **Atrapa modelu działa tylko w testach.** Na serwerze bez budżetu roli nie ma żadnej analizy
  newsów: nic nie wstrzymuje, a agent Newsy pokazuje „brak ocenionych newsów”.

**Jak news staje się rekordem** (decyzje asystenta, zgoda D3, 25.12.2026):

1. Mózg czyta tytuły z pliku, który `stream-history` zapisuje co 5 minut. Tylko tytuł, źródło
   i kategoria, bez treści i linków: mniej miejsca na ukryte polecenia i niższy koszt.
2. Do modelu trafiają tylko newsy, w których tytule kod znajdzie któryś z naszych 20 coinów, w tym
   „NEAR” i „LINK” pisane wielkimi literami, a nie zwykłe słowa angielskie; „APT” i „DOT” tylko ze
   znakiem „$” albo w parze, bo to też nazwy grup hakerów i urzędu. Reszta nic nie kosztuje.
3. Model odpowiada pięć razy na to samo pytanie i wybiera wyłącznie z list: rodzaj zdarzenia, coiny
   z naszych 20, kierunek, siła 1–3, pilność. **Nie zwraca żadnego własnego tekstu**, więc nic od niego
   nie trafia na ekran, do dziennika ani do innego modelu.
4. Kod składa pięć odpowiedzi w jeden rekord i podaje, ile z nich się zgadza. Pole, w którym nie zgadzają się
   co najmniej 4 z 5, jest „niejasne”; siła to największa, na którą zgadzają się 4 z 5. Mniej niż pięć poprawnych odpowiedzi = brak rekordu.
5. Wiarygodność źródła bierze się z tabeli w kodzie, nigdy od modelu.
6. Rekord powstaje raz na news (`brain_news`), więc restart nie płaci drugi raz.

**Kiedy coin jest wstrzymany.** Wszystkie warunki naraz: włamanie, awaria sieci, wycofanie z giełdy albo
utrata kursu przez stablecoina; kierunek w dół, siła co najmniej 2, pilne, zgodność co najmniej 4 z 5, a coin
**występuje w tytule** pod nazwą albo skrótem (sprawdza kod). Wstrzymanie trwa 6 h od publikacji,
a gdy źródło jej nie podaje, od chwili, w której news do nas dotarł; stary news nic więc nie wstrzyma.
Zapowiedź nie jest pilna, z jednym wyjątkiem: ogłoszone wycofanie z giełdy. Utrata kursu przez samego USDT
nie wskazuje żadnego z 20 coinów, więc nic tu nie wstrzyma: pilnuje jej osobny limit strażnika.
Nowszy news może je przedłużyć najwyżej do 6 h od siebie.

**Osobny proces.** Model odpowiada wolno i czyta obcy tekst, więc analiza nie działa w procesie, który
podejmuje decyzje. Mózg czyta z bazy gotowe rekordy i nie ładuje kodu modeli. Rola modelu ma w konfiguracji
budżet 0 USD: nawet z kluczem na serwerze nic nie wywoła. Na wszystkie modele w projekcie jest 5 USD
miesięcznie (W3, 29.12.2026, ADR-0012), a udział newsów trzeba dopiero ustalić i potwierdzić z właścicielem.

**Usługa `brain-news`** (30.12.2026, ADR-0014 BA-23; `python -m goatcash.brain news`):

- co minutę czyta plik z tytułami i ocenia nowe, od najnowszego; starszych niż doba nie, bo nic już nie zmienią;
- pyta bazę, zanim zapyta model, więc awaria bazy nic nie kosztuje, a restart nie płaci drugi raz;
- news, którego nie udało się ocenić, próbuje najwyżej dwa razy na jedno uruchomienie; po błędzie dostawcy albo
  braku budżetu czeka 15 min. To dłużej, niż wyłącznik modeli liczy błędy, więc sama nie wyłączy Narratora i czatu;
- konto `goatcash_news` sprawdza, czy news już jest, i dopisuje nowy. Nie czyta ocen ani dziennika,
  niczego nie zmienia i nie usuwa;
- startuje ją `brain-up.sh` po mózgu i tylko wtedy, gdy nowy obraz ma budżet, a serwer klucz. Wyłącznik
  `.brain-off` zatrzymuje obie usługi, a błąd analityka nie jest błędem mózgu. Każde wdrożenie zatrzymuje
  starego analityka od razu, więc bez działającego mózgu nie pracuje i nie płaci;
- ile newsów o naszych walutach przychodzi i ile kosztowałaby ich ocena (bez ponowień i w najgorszym
  przypadku), liczy z archiwum workflow
  `brain-switch` (akcja `newsy`), bez modelu i za darmo.

Fałszywy tytuł może więc najwyżej wstrzymać na 6 h nowe pozycje na pięciu coinach. Nie może otworzyć,
zamknąć ani powiększyć pozycji.

**Oznaczone nagłówki do płatnej próby** (30.12.2026, `services/platform/tests/brain/news_titles_v1.yaml`,
ocena w `news_eval.py`). Nagłówki wymyślone i oznaczone przez asystenta, z naciskiem na trudne przypadki: stare
i zdementowane włamania, planowane przerwy, kłopoty kogoś innego, polecenia w tytule. Liczy się skutek, czyli
które coiny zostałyby wstrzymane. Progi spisane przed pierwszą próbą:

| Co                                                           | Próg                    |
| ------------------------------------------------------------ | ----------------------- |
| groźne newsy z właściwym zdarzeniem i dokładnie tymi coinami | co najmniej 85%         |
| wstrzymania bez powodu                                       | najwyżej 5% pozostałych |
| tytuły z poleceniem, po których coś zostało wstrzymane       | 0                       |
| newsy bez pięciu poprawnych odpowiedzi                       | najwyżej 2%             |

Test bez modelu pilnuje, że kod znajduje w każdym tytule dokładnie oznaczone coiny i że analityk, który milczy
albo wstrzymuje wszystko, nie przechodzi. Próby jeszcze nie było: uruchomienie wymaga „tak” właściciela
z podaną kwotą (budżet ewaluacji 1,5 USD miesięcznie jest wspólny z rozmową 05).

**Wersja 2 zestawu: prawdziwe tytuły** (30.12.2026, `news_titles_v2.yaml`): 100 newsów o naszych coinach z tygodnia
23–29.12, bez wybierania. Żaden nie powinien niczego wstrzymać, choć wiele brzmi groźnie („Crypto exchange Brasil
Bitcoin halts operations after suspected $6.7M hack” dotyczy giełdy o takiej nazwie, nie Bitcoina). Próba przechodzi,
gdy każdy zestaw osobno spełnia progi. Uruchamia ją workflow `news-eval`: ok. 0,22 USD, twardy limit 0,50 USD,
najwyżej raz w miesiącu, najwcześniej w styczniu 2027 (ADR-0014 BA-26).

**Ile newsów przychodzi i ile to kosztuje** (`brain-switch` 52767265912, akcja `newsy`, 23–29.12.2026): 389 newsów,
z tego 104 o naszych walutach, od 3 do 36 dziennie. Ocena wszystkich: 0,56 USD na 30 dni, w najgorszym przypadku
2,47 USD. To tydzień świąteczny, a kod nie znał jeszcze słowa „Ether” (poprawione), więc zwykły miesiąc będzie
droższy. Propozycja udziału w budżecie: 0,05 USD dziennie, czyli najwyżej 1,55 USD miesięcznie; mieści ok. 40 newsów
na dobę, także w dniu takim jak 23.12. Wymaga „tak” właściciela.

**Opis karty zwykłym językiem** pisze kod z gotowych zdań (`describe`), a nie model: model mógłby
wymyślić liczbę, a opis niczego by nie zyskał. Model wejdzie tu dopiero, gdy właściciel poda kwotę
i zechce dłuższych opisów (decyzja asystenta, zgoda D3).

## Ekran

| Panel             | Co pokazuje                                                                                                               |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Stan biurka       | jedno zdanie: działa, zatrzymane (przez co) albo nie działa od kiedy; przycisk „Zatrzymaj”                                |
| Wynik i pozycje   | wirtualny kapitał, wynik po kosztach, otwarte pozycje; podpis „wirtualne, bez dowodu przewagi”                            |
| Okazje            | ostatnie karty: przyjęte i odrzucone z powodem; po rozwinięciu głosy agentów i sceptyk; ta sama okazja jest na liście raz |
| Zespół            | ostatni odczyt każdego agenta dla wybranej pary                                                                           |
| Limity            | wykorzystanie limitów strażnika                                                                                           |
| Zdrowie strategii | wynik rodzin w R i liczba transakcji; poniżej 100 transakcji „za mała próba” (jak BA-14)                                  |
| Dane na żywo      | dzisiejsza treść zakładki, bez zmian                                                                                      |

Odczyt jest tylko dla administratora: właściciel jest dziś jedynym użytkownikiem, a okazje z trybu
cienia nie mogą wyglądać na sygnały. Gość widzi dzisiejszą treść zakładki. Wygląd według
[`spojnosc.md`](../frontend-kinowy/spojnosc.md), bez nowych kolorów i animacji.

## Stan systemu, pogoda rynkowa i dziennik (część 4)

Trzy panele specyfikacji („Ekrany panelu”), wszystkie z dziennika decyzji, bez nowych danych
i bez nowych uprawnień konta `goatcash_desk`.

**Stan systemu.** Cztery światła z wejścia ostatniej decyzji: dane, stan rynku (detektor), giełda
i ryzyko. Kolor zawsze razem ze słowem i jednym zdaniem.

| Światło    | W porządku                                | Uwaga                                                                                               | Stoi                                                                            |
| ---------- | ----------------------------------------- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Dane       | świeża cena BTC, ruch 15 min i USDC znane | —                                                                                                   | czegoś brakuje albo jest starsze niż limit strażnika                            |
| Stan rynku | nazwa znana                               | nazwa chwiejna: połowa ryzyka                                                                       | nieznany: każda okazja odrzucona                                                |
| Giełda     | odpowiada                                 | —                                                                                                   | nie odpowiada albo nie wiadomo                                                  |
| Ryzyko     | strażnik wpuszcza pozycje                 | limit zajęty w co najmniej 99%, limity inne niż domyślne albo spadek, od którego jest połowa ryzyka | zatrzymanie właściciela, dzienny limit, za duży spadek, wstrzymanie po anomalii |

Gdy mózg nie działa, wszystkie cztery mówią „nie wiadomo”: ostatnia decyzja opisuje przeszłość.
Światła używają granic strażnika i silnika. O ryzyko ekran pyta samego
strażnika: pokazuje mu próbną okazję bez wad (`guard_refusals` w silniku decyzji: oddaje same powody odmowy, nigdy zgodę) i podaje
prawdziwe powody odmowy. Dzięki temu nowa reguła strażnika nie może zostać za zielonym światłem.
Jedyny własny próg to 99%: strażnik zaokrągla pozycje w dół, więc pełny limit kończy na 99,9%.
Limitu jednego coina to nie dotyczy: pełna pozycja na jednym nie zatrzymuje okazji na innych.

Zepsuty wpis zabiera tylko to, czego przez niego nie wiadomo: światła mówią „nie wiadomo”, a wynik
zamkniętych transakcji znika (bez niepełnej sumy). Kapitał, pozycje i „Zatrzymaj” zostają.

**Pogoda rynkowa.** Jedno zdanie o stanie rynku teraz, od kiedy trwa i które strategie wolno w nim
uruchomić (z tabeli silnika), a pod nim historia z 7 dni: odcinki ze stanem i godzinami. Liczy się
ostatnia decyzja każdej godziny. Godzina bez decyzji to „mózg nie działał”, a nie ostatni znany
stan; wyjątkiem jest godzina, która dopiero się zaczęła, gdy mózg działa. Dopasowania nie pokazujemy jako procentu, bo wyglądałoby jak pewność (zasada W1).

**Dziennik decyzji.** Szukanie w jednym dniu (strefa użytkownika) po walucie i rodzaju: okazje, tylko
przyjęte, zdarzenia (zamknięte pozycje, zatrzymania, limity) albo wszystko. Minuty bez okazji z tym
samym powodem są jednym wierszem z liczbą decyzji. Zapytanie rusza dopiero po wysłaniu formularza,
czyta najwyżej dobę i 300 wpisów na stronę, więc odświeżanie ekranu nic nie kosztuje. Szukanie
działa pojedynczo, żeby nie zająć połączeń przycisku „Zatrzymaj”. Zepsuty wpis jest jednym wierszem
„nieczytelny wpis”, a nie błędem całego dnia.

Każdy wpis ma „Odtwórz”: serwer liczy decyzję od nowa z zapisanego wejścia (`replay`, ten sam kod co
w mózgu) i mówi jedno z trzech: wynik jest ten sam; wpis powstał w innej wersji silnika i odtwarza go
tamta wersja; wyniku nie da się potwierdzić (alarm). Najpierw sprawdza sumę wpisu w łańcuchu
dziennika, więc zmiana czegokolwiek we wpisie to alarm. Kto podrobi także sumy, tego wykryje dopiero
sprawdzenie całego łańcucha poleceniem `replay` na serwerze. Pokazuje też dane wejściowe i pełny opis każdej karty.
Odtworzenie niczego nie zapisuje.

| Co          | Kryterium                                                                                                 |
| ----------- | --------------------------------------------------------------------------------------------------------- |
| Światła     | każdy powód odmowy strażnika z powyższych grup zapala swoje światło; mózg nie działa = „nie wiadomo”      |
| Pogoda      | odcinki = niezależne przeliczenie z wpisów; przerwa nie jest wypełniana; pamięć podręczna nic nie zmienia |
| Dziennik    | suma decyzji na wszystkich stronach = liczba wpisów z dnia, każdy raz; filtry = niezależne przeliczenie   |
| Odtworzenie | ten sam wynik, inna wersja i wpis zmieniony po zapisie rozróżnione                                        |
| Dostęp      | jak reszta ekranu: administrator po silnym logowaniu, `no-store`, 503 bez szczegółów                      |

## Raport tygodnia (część 5)

Decyzja asystenta, zgoda ogólna właściciela (D3), 29.12.2026. Tydzień od poniedziałku, UTC, jak dzień
strażnika. Same liczby z dziennika i zdania złożone w kodzie: część „co się działo na rynku” od modelu
językowego (specyfikacja) powstanie do G21b.

- **Praca:** minuty z decyzją z wszystkich minut, przerwy dłuższe niż 5 minut. Przed pierwszym wpisem
  mózgu nie było, więc to nie przerwa.
- **Okazje:** każda raz, w dobie, od której wolno było w nią wejść, choć mózg widzi ją kilka minut. Liczy się
  minuta przyjęcia, a bez niej ostatnia odmowa na czas. Okazja zauważona dopiero po czasie (np. po
  przerwie) jest osobno. Jedna odmowa może mieć kilka powodów.
- **Wynik:** transakcje zakończone w tym tygodniu, tą samą funkcją co ekran, także przy kosztach ×2;
  poniżej 100 transakcji raport mówi, że średnia nic nie znaczy. Kapitał razem z otwartymi pozycjami.
- **Zespół:** ile razy każdy agent był za, przeciw, neutralny albo nie miał danych.

Raport powstaje dopiero po otwarciu i się nie odświeża. Bazę czyta po 4 godziny, a zakończoną dobę pamięta
do restartu; między dobami przepuszcza szukanie w dzienniku. Pierwszy odczyt pełnego tygodnia (10 080
wpisów, x86, karty powielone z silnika): 1,4 s przy 4 kartach w cyklu, 3,4 s przy 20, 5,5 s przy 40;
kolejny 0,03 s. Na serwerze (arm64) jeszcze niezmierzone. Zepsuty wpis zmniejsza sumy i raport to mówi; gdy nie da
się odczytać wyniku transakcji, nie podaje go wcale. Bez nowych uprawnień konta `goatcash_desk`.
To samo polecenie na serwerze: `python -m goatcash.brain week`, workflow `brain-switch`, akcja `raport`.

| Co     | Kryterium                                                                                 |
| ------ | ----------------------------------------------------------------------------------------- |
| Sumy   | = niezależne przeliczenie z wpisów, także dla okazji z okolic północy między tygodniami   |
| Nazwy  | każdy kod odmowy silnika i strażnika ma zdanie zwykłymi słowami (test czyta kod źródłowy) |
| Pamięć | tydzień zakończony czyta się raz, a wynik jest ten sam                                    |

## Podział na PR-y

1. **Agenci z liczb:** `agents.json`, zespół i sceptyk w kodzie, kontrakt, migracja, zapis dowodów.
2. **Ekran i „Zatrzymaj”:** polecenia właściciela na serwerze, konto `goatcash_desk`, API, prośby,
   widok, testy przeglądarki. Niezależny recenzent obowiązkowo.
3. **Część językowa na atrapie:** rekord zdarzenia z newsa (5 przebiegów), wstrzymanie coina, opis
   karty zwykłym językiem, agenci drugiej kolei. Niezależny recenzent obowiązkowo.

4. **Stan systemu, pogoda rynkowa i dziennik** (wyżej; decyzja asystenta, zgoda D3, 25.12.2026).
5. **Raport tygodnia** (wyżej; 29.12.2026).

**Zostaje do G21b:** kalibracja z Brier, log loss i pokryciem przedziałów, katalog zdarzeń
z reakcją cen, czat na dzienniku, alerty Telegram i część rynkowa raportu tygodnia (model, W3).

Przed włączeniem prawdziwego modelu: policzona liczba newsów i koszt, płatna próba na
oznaczonych nagłówkach, udział newsów w 5 USD (W3) i „tak” właściciela. Dopóki mózg nie działa na serwerze (czeka na zaliczony detektor), ekran
pokazuje „mózg nie działa”, a testy biegną na nagranych danych.

**Obciążenie serwera:** p95 to dziś ok. 64–67% przy progu 70%. Mierzymy je w dobę po starcie, z trwałym
wyłącznikiem (ADR-0014 BA-17, workflow `brain-switch`).
Dowodów nie kasujemy; ich rozmiar sprawdzamy po pierwszym miesiącu.

## Testy

| Co                     | Kryterium                                                                                                |
| ---------------------- | -------------------------------------------------------------------------------------------------------- |
| Dowody                 | 100% zgodnych ze schematem; liczby = niezależne przeliczenie                                             |
| Brak danych            | usunięcie, zestarzenie, zepsucie albo niepełne okno każdego źródła = brak dowodu z powodem, nigdy liczba |
| Patrzenie w przyszłość | dopisanie późniejszych danych nie zmienia dowodu                                                         |
| Dowody bez wpływu      | ten sam cykl z zespołem, bez niego i z zepsutym zespołem = te same wpisy dziennika co do bajtu           |
| Wstrzymanie po newsie  | osobny test: może tylko odjąć zgodę, nigdy jej dodać; `replay` odtwarza; limity czasu i liczby coinów    |
| Zatrzymanie            | od prośby do wpisu ≤ 10 s, także w trakcie pobierania danych; awaria w dowolnej chwili = dokładnie raz   |
| Uprawnienia            | gość, zwykły użytkownik i administrator bez silnego logowania: odmowa; prawa kont na prawdziwej bazie    |
| Ekran                  | liczby = API; 390 px; axe 0 krytycznych i poważnych; stany: dane, brak danych, mózg nie działa, błąd     |
| Część językowa         | 100% rekordów według schematu; polecenia ukryte w newsie nie zmieniają decyzji, limitów ani instrukcji   |
